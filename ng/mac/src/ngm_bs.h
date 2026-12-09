/* ngm_bs.h - Zustand der BS-MAC (innen; die Andockschicht sieht nur ngm_phy.h). Abläufe im Kopf von ngm_bs.c. */
#ifndef NGM_BS_H
#define NGM_BS_H

#include "ngm_phy.h"
#include "ngm_se.h"

typedef struct {
    ngm_se_anmeld a;
    uint32_t      sfz;                     /* Unterrahmen des RA-Pakets */
} ngm_anmeld_eintrag;

struct ngm_bs_s {
    ngm_bs_cfg         cfg;
    ngm_nutzer         n[NGM_NUTZER_MAX];
    ngm_sender         rund;               /* Rundsendung (Ziel unbekannt oder Gruppenadresse) */
    ngm_anmeld_eintrag anmeld[NGM_ANMELD_SCHLANGE];
    unsigned           anmeld_n;
    ngm_plan           hist[4];            /* Pläne nach Ziel-Unterrahmen mod 4 (Klassen, Zuordnung der UL-Pakete) */
    uint8_t            hist_ok[4];
    ngm_harq_plaetze   plaetze;
    uint16_t           ek_naechste;
    unsigned           rr;                 /* Reihum-Zeiger 0 … 128: (Nutzer u, Richtung r) = 2u + r, 128 Rundsendung */
    uint32_t           sfz;                /* Ziel des letzten Ticks */
    uint32_t           start_sfz;          /* Ziel des ersten Ticks (Anlaufsperre der Anmeldung, Kopf ngm_bs.c) */
    uint8_t            gestartet;
    ngm_bs_stat        st;
    /* ab C2: die Tonpakete der letzten vier UL-Unterrahmen, Platz (sfz mod 4)·2 + Symbol */
    ngm_ton_paket      ton[8];
    uint8_t            ton_da[8];
    /* ab C3.11 (cfg.abfrage_frei, Kopf ngm_plan.c): nächster Nutzer der freien Abfrage reihum */
    unsigned           rr_frei;
    /* ab C4 (cfg.fein; RM2): Nutzerindizes, deren Kontext mit dem nächsten Plan gelöscht wird (ngm_plan.ktx_clr) */
    uint64_t           ktx_clr_offen;
    /* ab C4b (cfg.gruppen, Kopf ngm_bs.c): nächste Gruppe für das Wort Format G reihum */
    unsigned           rr_gruppe;
};

/* für ngm_plan.c */
const ngm_plan *ngm_bs_plan_von(const ngm_bs *bs, uint32_t sfz);
/* ab C2: 1 = die BS hält die DL-Blöcke dieses Nutzers bis zur Quittung (harq_en, ton_en, Quittungsart nicht "aus");
 * dann gilt für ihn auch die äußere DL-Schleife (H14) */
int             ngm_bs_dl_haelt(const ngm_bs *bs, const ngm_nutzer *n);
/* ab C3 (N10): die Anmeldeantwort an die EK ek steht im Plan für den Ziel-Unterrahmen K (Beginn der Frist) */
void            ngm_bs_antwort_gesendet(ngm_bs *bs, uint16_t ek, uint32_t K);
/* ab C4b (Kopf ngm_bs.c): gültige Sondierperiode aus cfg.sond_periode (0 = keine Sondierung); Format G eingeschaltet
 * (cfg.gruppen mit cfg.fein); Nutzer kennt Plan und Gruppe (Konfigurations-Element eingereiht und aus der Schlange);
 * Nutzer ohne Verkehr (keine Daten, keine Elemente, kein Pufferstand, kein offener Block) */
unsigned        ngm_bs_sond_periode(const ngm_bs *bs);
int             ngm_bs_gruppen(const ngm_bs *bs);
int             ngm_bs_konfig_da(const ngm_nutzer *n);
int             ngm_bs_ruhend(const ngm_nutzer *n);

#endif
