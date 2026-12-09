/* hd_pruefer.h - vom Planer unabhängiger Prüfer der BS-Pläne: Halbduplex in den Zeiten des PL und Planregeln
 * (Plan ng/fpga/einbau_plan_c.md §1.2, §3, §4 "Prüfung ohne Gerät" (1)). Rechenweg im Kopf von hd_pruefer.c. */
#ifndef HD_PRUEFER_H
#define HD_PRUEFER_H

#include <stdint.h>

#include "ngm_typen.h"

typedef struct {
    int      bekannt;            /* Nutzerindex gehört gerade einem angemeldeten Endgerät */
    uint16_t ek;                 /* EK des Nutzers an der BS (auch wenn kein Gerät sie hält), 0 = frei */
    int      vorlauf;            /* Vorlauf des Senders in Abtastwerten = UL_OFFSET_SMP + TIMING_ADVANCE */
    /* ab C2 (0 = keine Töne, Prüfung wie C1): */
    int      ton;                /* 1 = das Endgerät sendet Töne nach seiner Quittungsart (UE_TON, ton_en) */
    int      qart;               /* Quittungsart, die das Endgerät gerade hat: NGM_QART_E/B/F/AUS */
} hd_nutzer;

enum {
    HD_WORTE = 0,                /* mehr als 3 Steuerworte, Kandidat ungültig, SE doppelt belegt */
    HD_KENNUNG,                  /* Wort mit unbekannter Kennung */
    HD_DOPPEL,                   /* zwei Worte gleicher Kennung und Richtung (Regel f) */
    HD_ZUORDNUNG,                /* Schlitz ohne Wort, Wort ohne Schlitz, Stufe oder Nutzer verschieden */
    HD_SF0,                      /* D3, U1 oder U3 in Unterrahmen 0 */
    HD_ANMELD,                   /* Anmeldeantwort nicht AL3 */
    HD_HALBDUPLEX,               /* Empfangsfenster in der eigenen Sendung */
    /* ab C2 (Töne T1/T2, C2-Naht §2.3, §2.5, §10 H9, H15): */
    HD_KLASSE,                   /* Wort an einen Nutzer in Klasse KT nicht in SE2 (das PL wertet SE0/SE1 dann nicht aus) */
    HD_REGEL_A,                  /* U2 für einen Nutzer, der in T2 desselben UL-Unterrahmens sendet (wäre danach KTU) */
    HD_REGEL_G,                  /* Art B: D0 … D2 nach D3 im Vorgänger (Bündel über zwei Worte) */
    HD_ART_F,                    /* Art F: D2/D3, oder D0/D1 neben einer Rundsendung in D2/D3 (T1 bliebe leer) */
    HD_REGELN
};

typedef struct {
    uint64_t plaene, worte, nutzer_geprueft;
    uint64_t v[HD_REGELN];
    uint64_t ptt_ueberdeckt;     /* Empfangsfenster nur vom PTT-Vor-/Nachlauf überdeckt (LibreSDR: erlaubt) */
    uint64_t al[4];              /* Worte je Bündelung */
    uint64_t klasse_ku;          /* Worte an Nutzer, die im Vorgänger U2 sendeten */
    char     erster[240];
    uint64_t klasse_kt;          /* C2: Worte an Nutzer, die in T2 des Vorgängers sendeten */
    uint64_t t1_sendungen, t2_sendungen;   /* C2: als Sendung geprüfte Tonsymbole */
} hd_stat;

/* p = Plan K, vor = Plan K − 1 oder NULL; n[i] je Nutzerindex der BS */
void hd_pruefen(hd_stat *st, const ngm_plan *p, const ngm_plan *vor, const hd_nutzer n[NGM_NUTZER_MAX]);
/* C2: dazu vor2 = Plan K − 2 oder NULL (D3 von DL K − 2 wird in T2 von UL K − 1 quittiert) */
void hd_pruefen_c2(hd_stat *st, const ngm_plan *p, const ngm_plan *vor, const ngm_plan *vor2,
                   const hd_nutzer n[NGM_NUTZER_MAX]);
uint64_t hd_verstoesse(const hd_stat *st);

#endif
