/* c3_tap.h - TAP-Ersatz mit Rahmenbuch des Prüfstands ng/tb/c3 (Kopie von ng/tb/c2/c2_tap.h, C3.14); Herkunft ng/tb/c2 (Arbeitspaket C2.12, Läufe C2.15;
 * Kopie von ng/tb/c1/c1_tap.h, die Namen c1t_… bleiben). Neu: die Blockenden der Wiederholung (c1t_erg.blk_zugestellt,
 * blk_abgebrochen). Einzelheiten im Kopf von c3_tap.c. Reines C.
 */
#ifndef NG_TB_C3_TAP_H
#define NG_TB_C3_TAP_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { C1T_DL = 0, C1T_UL = 1, C1T_FLUESSE = 2 };     /* DL: Netz -> UE, UL: UE -> Netz */

typedef struct {
    uint64_t gegeben;          /* an die MAC übergeben (ngm_*_tap_ein) */
    uint64_t abgewiesen;       /* von der MAC abgewiesen (Schlange voll) */
    uint64_t verworfen;        /* aus der Schlange verworfen (Spur NGM_BLK_VERWORFEN: Neustart, Anmeldung, Nutzer weg) */
    uint64_t ganz;             /* ganz in Blöcke gelegt (Spur mit Ende) */
    uint64_t angekommen;       /* Ankünfte mit richtigem Inhalt */
    uint64_t fehlt;            /* ganz gesendet vor der Grenze, nicht angekommen */
    uint64_t unterwegs;        /* ganz gesendet nach der Grenze, nicht angekommen (Laufende, nicht bewertet) */
    uint64_t schlange;         /* noch in der Schlange (nie ganz gesendet), nicht angekommen */
    uint64_t doppelt;          /* ein Rahmen zweimal angekommen */
    uint64_t reihenfolge;      /* Rahmennummer nicht größer als die zuletzt angekommene */
    uint64_t inhalt;           /* Länge, Muster oder Kopf verändert */
    uint64_t fremd;            /* falsche Richtung, Ziel- oder Quelladresse */
    uint64_t unzulaessig;      /* angekommen, obwohl abgewiesen, verworfen oder nie ganz gesendet */
    uint64_t bytes;            /* Bytes der richtig angekommenen Rahmen */
    /* C2 (Wiederholung): Enden gehaltener Blöcke des Senders dieser Strömung (Spur NGM_TAG_BLK_ZUGESTELLT / _ABGEBROCHEN;
     * DL = Blöcke der BS, UL = Blöcke des UE – das UE meldet jedes Ende als abgebrochen, Bericht C2.7) */
    uint64_t blk_zugestellt, blk_abgebrochen;
} c1t_erg;

void        c1t_init(void);
void        c1t_mac_ue(uint8_t mac[6]);                /* 02:00:00:00:00:01 */
void        c1t_mac_netz(uint8_t mac[6]);              /* 02:00:00:00:01:00 */
uint32_t    c1t_rahmen(int fluss, unsigned n, uint8_t *d);     /* Rahmen mit n Byte (22 … 1514) bauen; Marke */
void        c1t_abgewiesen(uint32_t tag);
void        c1t_spur(void *arg, uint32_t blk_id, uint32_t tag, int ende);   /* ngm_spur_fn */
void        c1t_netz_aus(void *arg, const uint8_t *d, unsigned n);           /* ngm_tap_fn der BS (UL-Rahmen ans Netz) */
void        c1t_ue_aus(void *arg, const uint8_t *d, unsigned n);             /* ngm_tap_fn des UE (DL-Rahmen) */
/* Abrechnung: grenze = Takt, vor dem ganz gesendete Rahmen angekommen sein müssen */
void        c1t_auswerten(uint64_t grenze, c1t_erg e[C1T_FLUESSE]);
const char *c1t_erster_fehler(void);                  /* "" = keiner */

#ifdef __cplusplus
}
#endif
#endif
