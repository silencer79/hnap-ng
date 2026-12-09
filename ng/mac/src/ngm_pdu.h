/* ngm_pdu.h - MAC-PDU nach PE:111: Segmentierung der TAP-Rahmen über Blockgrenzen, Steuerelemente, Füllung, CRC16 des
 * Blocks, Zusammenbau (Einzelheiten im Kopf von ngm_pdu.c) */
#ifndef NGM_PDU_H
#define NGM_PDU_H

#include "ngm_typen.h"

unsigned ngm_tbs_bytes(unsigned stufe);                    /* Blockgröße samt CRC16 (LT:4-18), 0 bei ungültig */
unsigned ngm_nutzlast(unsigned stufe);                     /* TBS − 2 */
uint16_t ngm_crc16_liquid(const uint8_t *d, unsigned n);   /* CRC16 der alten MAC (liquid, fpga/model/hnap_fxp/crc.py) */
void     ngm_block_crc_setzen(uint8_t *blk, unsigned tbs);
int      ngm_block_crc_pruefen(const uint8_t *blk, unsigned tbs);

/* Sender (Segmentschlange) */
void     ngm_sender_init(ngm_sender *s);
int      ngm_sender_ein(ngm_sender *s, const uint8_t *d, unsigned n, uint32_t tag);   /* 1 = aufgenommen */
unsigned ngm_sender_frei(const ngm_sender *s);
uint32_t ngm_sender_bedarf(const ngm_sender *s);           /* Nutzbytes samt 3 Byte Segmentkopf je Rahmen */
void     ngm_sender_leeren(ngm_sender *s, ngm_spur_fn spur, void *arg);
void     ngm_sender_kopf_verwerfen(ngm_sender *s, ngm_spur_fn spur, void *arg);   /* angefangenen Kopfrahmen weg */
void     ngm_sender_sn_null(ngm_sender *s);                /* ab C2: Folgenummer 0 (nach einer Anmeldung, Kopf ngm_pdu.c) */

/* Blockbau: Steuerelemente, dann Daten, dann ngm_bau_ende (Füllung und CRC) */
typedef struct {
    uint8_t *b;
    unsigned tbs, kap, pos;                                /* kap = Nutzlast = tbs − 2 */
} ngm_bau;

void     ngm_bau_start(ngm_bau *bau, uint8_t *blk, unsigned tbs);
int      ngm_bau_se(ngm_bau *bau, unsigned art, const uint8_t *d, unsigned n);   /* Lage der Nutzlast oder −1 */
unsigned ngm_bau_frei(const ngm_bau *bau);
unsigned ngm_bau_daten(ngm_bau *bau, ngm_sender *s, uint32_t blk_id, ngm_spur_fn spur, void *arg);
void     ngm_bau_ende(ngm_bau *bau);
/* Weißung der Nutzlast (Kopf ngm_pdu.c, C1.16): XOR der ersten n Byte mit der festen Folge; zweimal = unverändert.
 * ngm_bau_ende und ngm_block_zerlegen rufen sie selbst – außen nur für Prüfstände. */
void     ngm_block_weissen(uint8_t *d, unsigned n);

/* Zerlegen */
typedef void (*ngm_se_fn)(void *arg, unsigned art, const uint8_t *d, unsigned n);
typedef void (*ngm_rahmen_fn)(void *arg, const uint8_t *d, unsigned n);
void     ngm_empf_init(ngm_empfaenger *e);
/* ab C2, Umordnung über die Folgenummer (C2-Naht §10 H11, Kopf ngm_pdu.c). ngm_empf_umordnen gleich nach ngm_empf_init:
 * an = 1 schaltet sie ein (erwartete Folgenummer 0), sonst bleibt der Empfänger bei C1. ngm_empf_ankunft nennt den
 * Unterrahmen der Blöcke, die danach zerlegt werden; ngm_empf_zeit gibt nach der Frist NGM_UMORDNEN_SF frei (einmal je
 * Unterrahmen mit jetzt = K − 1); ngm_empf_leeren gibt alles Abgelegte in Folge ab (Lücken verloren). */
void     ngm_empf_umordnen(ngm_empfaenger *e, int an);
void     ngm_empf_ankunft(ngm_empfaenger *e, uint32_t sfz);
void     ngm_empf_zeit(ngm_empfaenger *e, uint32_t jetzt, ngm_rahmen_fn r_fn, void *arg);
void     ngm_empf_leeren(ngm_empfaenger *e, ngm_rahmen_fn r_fn, void *arg);
/* Block (tbs Byte samt CRC; die CRC hat das PL geprüft) zerlegen; e = NULL: Datensegmente überspringen.
 * Rückgabe: Zahl der Elemente, −1 bei Formatfehler (dann ist der Rest des Blocks verworfen). */
int      ngm_block_zerlegen(const uint8_t *blk, unsigned tbs, ngm_empfaenger *e, ngm_se_fn se_fn, ngm_rahmen_fn r_fn,
                            void *arg);

#endif
