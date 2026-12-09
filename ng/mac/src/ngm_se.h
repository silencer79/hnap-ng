/* ngm_se.h - Steuerelemente der neuen MAC (PE:113-118, Plan §4 ngm_se.c); Formate im Kopf von ngm_se.c */
#ifndef NGM_SE_H
#define NGM_SE_H

#include "ngm_typen.h"
#include "ngm_pdu.h"

enum ngm_se_art {
    NGM_SE_PUFFER = 1,      /* UL, 1 Byte */
    NGM_SE_KANAL  = 2,      /* UL, 1 Byte */
    NGM_SE_NACHF  = 3,      /* DL, 3 Byte */
    NGM_SE_ANMELD = 4,      /* DL, 8 Byte */
    NGM_SE_KONFIG = 5,      /* DL, 4 Byte */
    NGM_SE_ABMELD = 6       /* beide, 0 Byte */
};

int      ngm_se_laenge(unsigned art);                      /* Nutzlast in Byte, −1 = unbekannte Art */

uint8_t  ngm_se_puffer_kode(uint32_t bytes);               /* kleinster Kode, dessen Obergrenze ≥ bytes */
uint32_t ngm_se_puffer_bytes(unsigned kode);               /* Obergrenze des Kodes */
uint8_t  ngm_se_kanal_kode(double snr_db, unsigned streuung);
double   ngm_se_kanal_snr(unsigned kode);
unsigned ngm_se_kanal_streuung(unsigned kode);

typedef struct { int ta8, pegel, freq; } ngm_se_nachf;     /* 1/8 Abtastwert, 0,5 dB, 1 Hz; je relativ */
void     ngm_se_nachf_packen(const ngm_se_nachf *x, uint8_t d[3]);
void     ngm_se_nachf_lesen(const uint8_t d[3], ngm_se_nachf *x);

typedef struct {
    uint32_t kennung;                                      /* Anmeldekennung 24 bit */
    uint16_t ek;
    unsigned ta8, pegel, sr_ton, quittungsart;             /* TA 9 bit in 1/8, Leistung 7 (bis C4l 5; die oberen 2 bit
                                                            * stehen in den vorher freien Bits [1:0]), SR-Ton 6, Quittungsart 2 */
} ngm_se_anmeld;
void     ngm_se_anmeld_packen(const ngm_se_anmeld *x, uint8_t d[8]);
void     ngm_se_anmeld_lesen(const uint8_t d[8], ngm_se_anmeld *x);

typedef struct {
    unsigned quittungsart, sr_periode, sr_ton, sond_periode, sond_versatz, gruppe, gruppe_platz;
    unsigned g_gilt;                                       /* ab C4 (C4-Naht §2.4): Bit [0], 1 = Gruppe und Platz gelten */
} ngm_se_konfig;
void     ngm_se_konfig_packen(const ngm_se_konfig *x, uint8_t d[4]);
void     ngm_se_konfig_lesen(const uint8_t d[4], ngm_se_konfig *x);

/* Schlange "bleibt, bis gesendet" (C1: rest Sendungen, Plan §4 ngm_se.c) */
void     ngm_se_schlange_init(ngm_se_schlange *q);
int      ngm_se_ein(ngm_se_schlange *q, unsigned art, const uint8_t *d, unsigned n, unsigned sendungen);
int      ngm_se_wartet(const ngm_se_schlange *q, unsigned art);   /* 1 = ein Element dieser Art steht noch an */
unsigned ngm_se_bytes(const ngm_se_schlange *q);           /* Bytes samt Köpfen, die noch nicht in diesem Lauf liegen */
unsigned ngm_se_einbauen(ngm_se_schlange *q, ngm_bau *bau);  /* alle passenden, noch nicht gelegten Elemente */
void     ngm_se_runde_ende(ngm_se_schlange *q);            /* nach dem Lauf: gelegte Elemente zählen, fertige entfernen */
/* ab C2: Schlange "bleibt, bis der Block quittiert ist" (Kopf ngm_se.c) */
unsigned ngm_se_wartend(const ngm_se_schlange *q);         /* Elemente, die in keinem gehaltenen Block unterwegs sind */
unsigned ngm_se_gelegt(ngm_se_schlange *q, unsigned prozess);   /* die eben gelegten Elemente gehören dem Block dieses
                                                            * DL-Prozesses; liefert die Arten als Maske (Bit Art) */
void     ngm_se_quittiert(ngm_se_schlange *q, unsigned prozess);   /* Block angekommen: seine Elemente entfernen */
void     ngm_se_zurueck(ngm_se_schlange *q, unsigned prozess);     /* Block abgebrochen: seine Elemente warten wieder */

#endif
