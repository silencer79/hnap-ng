/* tap_ersatz.h - TAP-Ersatz des Prüfstands ng/tb/mac_sim: Rahmen mit Zählmuster je Strömung, Rahmenbuch über die Spur
 * der MAC (welcher Rahmen liegt in welchem Block) und Abrechnung "jeder Rahmen genau einmal und in Reihenfolge oder als
 * verworfen gezählt" (Plan ng/fpga/einbau_plan_c.md §4 "Prüfung ohne Gerät" (1)). Einzelheiten im Kopf von tap_ersatz.c.
 */
#ifndef TAP_ERSATZ_H
#define TAP_ERSATZ_H

#include <stddef.h>
#include <stdint.h>

#include "ngm_phy.h"

enum { TE_DL = 0, TE_UL = 1, TE_RUND = 2 };
enum { TE_BLK_OFFEN = 0, TE_BLK_GUT = 1, TE_BLK_VERLOREN = 2, TE_BLK_RUND = 3,     /* RUND: Block der Rundsendung */
       TE_BLK_AUFGEGEBEN = 4 };  /* C2: vom Sender abgebrochen, nie angekommen – verloren, außer eine Sendung, die beim
                                  * Abbruch schon unterwegs war (Neustart, Nutzer entfernt), kommt noch richtig an */
/* C2, Ende eines gehaltenen Blocks (Meldung der MAC über die Spur) gegen die Wahrheit des PHY-Ersatzes:
 * zugestellt und wirklich angekommen / zugestellt gemeldet, aber nie angekommen (falsche Quittung: Block verloren) /
 * abgebrochen, obwohl angekommen (alle Quittungen verpasst; UE: Prozess neu vergeben nach Zustellung) / abgebrochen und
 * nie angekommen (Block verloren) / Block war schon als verloren gebucht */
enum { TE_ZU_GUT = 0, TE_ZU_OFFEN = 1, TE_AB_GUT = 2, TE_AB_OFFEN = 3, TE_ENDE_SONST = 4, TE_ENDE_FAELLE = 5 };

typedef struct {
    int32_t  erst, letzt;        /* Indizes in die Blockfolge der Strömung, −1 = noch kein Segment */
    uint8_t  zustand;            /* 0 in der Schlange, 1 ganz gesendet, 2 aus der Schlange verworfen, 3 abgewiesen */
    uint8_t  empfangen;          /* Zahl der Ankünfte */
    uint8_t  messen;             /* C2: Laufzeit dieses Rahmens messen (t_ein gilt) */
    uint64_t t_ein;              /* C2: Ankunft am Sender in DL-Symbolen (K·64 + Symbol) */
} te_rahmen;

typedef struct {
    int        art, ue;
    uint32_t   seq;              /* nächste Rahmennummer */
    te_rahmen *r;
    size_t     kap;
    uint32_t  *blk;              /* Blockfolge der Strömung (blk_id) */
    uint32_t  *blk_von, *blk_bis; /* C3.13: erster und letzter Rahmen (Folgenummer) mit einem Segment in diesem Block */
    size_t     nb, kapb;
    uint32_t   letzter_blk;
    int        blk_gueltig;
    int64_t    letzte_empf;
    double     guthaben;
    uint64_t   gesendet, abgewiesen, angekommen, bytes_an;
} te_fluss;

typedef struct {
    uint64_t gesendet, abgewiesen, angekommen, verloren, unterwegs, verworfen_schlange;
    uint64_t fehlt, trotz_verlust, doppelt, reihenfolge, inhalt, fremd, unvollstaendig_empfangen;
    uint64_t ueber_rund;         /* Unicast-Rahmen, die (Ziel unbekannt) über die Rundsendung gingen: nicht bewertet */
    char     info[200];          /* erster Rahmen, der trotz Verlust ankam (Diagnose) */
    uint64_t rund_gesendet, rund_angekommen, rund_fehler;
} te_ergebnis;

typedef struct {
    int        n_ue;
    te_fluss  *f;                /* 2·n_ue + 1: DL zu UE i (i), UL von UE i (n + i), Rundsendung (2n) */
    uint8_t   *blk_status;       /* je blk_id */
    size_t     blk_kap;
    int64_t   *rund_letzte;      /* je UE letzte angekommene Rundsendung */
    uint64_t  *rund_an;
    uint64_t   fremd, doppelt, reihenfolge, inhalt, unvollstaendig, rund_fehler, nicht_fuer_mich;
    char       erster_fehler[200];
    /* ab C2: Ende gehaltener Blöcke über die Spur (NGM_TAG_BLK_*), [Richtung 0 DL / 1 UL][Fall] */
    uint8_t   *blk_ende;         /* je blk_id: Ende schon gemeldet */
    uint64_t   ende[2][TE_ENDE_FAELLE];
    uint64_t   ende_doppelt;     /* zweites Ende für denselben Block */
    /* Laufzeit UL: Ankunft am UE (te_messen vor te_rahmen_bauen) bis Ende des Schlitzes, in dem der Rahmen ankam */
    uint64_t   jetzt_sym;        /* Modellzeit der laufenden Lieferung (phy_ersatz.c) */
    uint64_t   t_ein;            /* für den nächsten gebauten Rahmen */
    int        t_ein_da;
    uint64_t   verz_n, verz_summe, verz_max;
} te_welt;

typedef struct {                 /* Rückruf-Argument der TAP-Ausgabe eines UE */
    te_welt *w;
    int      ue;
} te_ue_arg;

int      te_init(te_welt *w, int n_ue, uint32_t sfz_max);
void     te_frei(te_welt *w);
void     te_mac_ue(int ue, uint8_t mac[6]);
void     te_mac_netz(uint8_t mac[6]);
/* Rahmen der Strömung f mit n Byte bauen (n ≥ 22); liefert die Marke (tag) */
uint32_t te_rahmen_bauen(te_welt *w, int f, unsigned n, uint8_t *d);
void     te_rahmen_abgewiesen(te_welt *w, uint32_t tag);
void     te_spur(void *arg, uint32_t blk_id, uint32_t tag, int ende);    /* ngm_spur_fn, arg = te_welt* */
void     te_blk(te_welt *w, uint32_t blk_id, int status);
void     te_blk_nie_gesendet(te_welt *w, uint32_t blk_id);   /* Block eines ausgeschalteten Senders: verloren, wenn
                                                               * er noch nicht ausgeliefert (offen) ist */
int      te_blk_status(const te_welt *w, uint32_t blk_id);   /* TE_BLK_*; außerhalb des Buchs TE_BLK_OFFEN */
void     te_messen(te_welt *w, uint64_t t_ein_sym);          /* C2: der nächste gebaute Rahmen wird gemessen */
void     te_netz_aus(void *arg, const uint8_t *d, unsigned n);           /* BS → Netz, arg = te_welt* */
void     te_ue_aus(void *arg, const uint8_t *d, unsigned n);             /* UE → Rechner, arg = te_ue_arg* */
void     te_auswerten(const te_welt *w, te_ergebnis *e);
uint64_t te_angekommen(const te_welt *w, int f);

#endif
