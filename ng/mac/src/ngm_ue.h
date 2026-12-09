/* ngm_ue.h - Zustand der UE-MAC (innen; die Andockschicht sieht nur ngm_phy.h). Abläufe im Kopf von ngm_ue.c. */
#ifndef NGM_UE_H
#define NGM_UE_H

#include "ngm_phy.h"
#include "ngm_se.h"

#define NGM_RA_B              2u     /* Rückzugsfaktor B (PE:174) der alten Anmeldung (cfg.ra_neu = 0) und der neuen ohne
                                      * Systemblock (cfg.ohne_sb); sonst B = 2^b_kode aus dem Systemblock (N2, N7).
                                      * NGM_RA_ANTWORT_RAHMEN steht seit C3 in ngm_typen.h */

struct ngm_ue_s {
    ngm_ue_cfg      cfg;
    uint32_t        zufall;
    int             angemeldet;
    uint16_t        ek;
    int             ta8;                  /* Zeitvorhalt in 1/8 Abtastwert */
    uint8_t         ra_versuch;           /* Zahl der Bursts dieser Anmeldeserie (Zurückweichen) */
    uint32_t        ra_letzte;            /* Anmeldekennung des zuletzt gesendeten Bursts: alte Anmeldung 16 Zufallsbit je
                                           * Burst, neue (cfg.ra_neu) 24 bit je Anmeldeserie (N6) */
    int             ra_offen, ra_wartet;
    uint32_t        ra_naechste;          /* frühester Unterrahmen des nächsten Bursts */
    uint32_t        letztes_wort;         /* Unterrahmen des letzten Steuerworts mit eigener EK */
    int             abmelden;             /* Abmeldung läuft bzw. abgemeldet: kein neuer RA */
    ngm_sender      ul;
    ngm_empfaenger  dl, rund;
    ngm_harq_satz   harq_ul;
    ngm_se_schlange se;
    /* Kanalgüte */
    double          snr_mittel;
    int             snr_ok;
    double          snr_verlauf[8];
    unsigned        snr_n;
    double          kg_gemeldet;
    int             kg_ok, kg_angefordert;
    uint32_t        kg_sfz, dl_verkehr_sfz;
    ngm_se_konfig   konfig;
    int             konfig_ok;
    /* laufendes Zerlegen */
    uint16_t        zerleg_kennung;
    uint32_t        zerleg_sfz;
    ngm_ue_stat     st;
    /* ab C2 (Abläufe im Kopf von ngm_ue.c; ohne harq_en/ton_en unbenutzt): */
    uint8_t         quittungsart, sr_ton; /* aus der Anmeldeantwort bzw. dem Element Konfiguration (NGM_QART_*, 8 … 43) */
    uint8_t         sr_pegel;             /* ngm_ue_regs.sr: Anforderung steht (H13) */
    uint8_t         harq_rs;              /* > 0: ngm_ue_regs.harq_ruecksetzen = 1; je ngm_ue_steuer um 1 herunter */
    uint8_t         ul_wort_da;
    uint32_t        sr_seit;              /* Unterrahmen, in dem sr gesetzt wurde */
    uint32_t        ul_wort_sfz;          /* Unterrahmen des letzten UL-Worts */
    struct {                              /* DL-Worte der letzten vier Unterrahmen (Platz sfz mod 4): Prozess und NDI */
        uint32_t    sfz;                  /* je Schlitz, für die Pakete dieses Unterrahmens (H7) */
        uint8_t     da;
        uint8_t     gueltig[NGM_SCHLITZE], prozess[NGM_SCHLITZE], ndi[NGM_SCHLITZE];
    } dl_wort[4];
    uint8_t         gel_ok[NGM_HARQ_N], gel_ndi[NGM_HARQ_N];   /* je DL-Prozess: NDI des zuletzt gelieferten Blocks (H7) */
    uint8_t         w_bek[NGM_HARQ_N], w_ndi[NGM_HARQ_N], w_ok[NGM_HARQ_N];   /* NDI des laufenden Blocks; war er schon
                                                                 * einmal richtig? (H8) */
    /* ab C3 (C3-Naht §13 N2 – N7, N11; nur mit cfg.ra_neu, Abläufe im Kopf von ngm_ue.c): */
    uint8_t         sb_da;                /* ein Systemblock ist übernommen: sb, sb_sfz, rahmen_versatz gelten */
    ngm_sb          sb;                   /* sein Inhalt (N2) */
    uint32_t        sb_sfz;               /* sein Unterrahmen (Alter für NGM_SB_GILT_RAHMEN) */
    uint8_t         rahmen_versatz;       /* (Rahmennummer der BS − Rahmen des UE) mod 256, für C4 (N2) */
    uint8_t         zelle_an;             /* Zellkennung, bei der das UE angemeldet ist; 0 = nicht bekannt (N2) */
    uint8_t         ra_serie;             /* Bursts der laufenden Anmeldeserie mit der Kennung ra_letzte; 0 = keine (N6) */
    uint8_t         war_angemeldet;       /* seit dem Programmstart schon einmal angemeldet: anlass = 1 (N6) */
    /* ab C4m (cfg.ra_leise; Kopf ngm_ue.c "ra_leise"): */
    uint8_t         ra_leise_naechste;    /* 1 = die nächste Anfrage geht leise hinaus */
    uint8_t         ra_pegel_da;          /* 1 = die Leistung für die nächste Anfrage ist gestellt */
    uint32_t        ra_frei_ab;           /* frühester Unterrahmen der nächsten Anfrage nach dem Stellen */
    /* ab C4 (C4-Naht §2.5, §2.6, §10 RZ4, RP4, RF3, RM1; nur mit cfg.fein, Kopf ngm_ue.c): */
    int             pegel4;               /* Dämpfung d4 in 0,25 dB (0 … NGM_PEGEL_MAX), gestellt mit ta8 */
    uint8_t         stell;                /* ngm_ue_regs.stell in diesem Lauf */
    uint32_t        stell_sfz;
    struct {                              /* Befehle aus DL n (Platz n mod 4), summiert, gestellt im Lauf von DL n + 2 */
        uint8_t     da;
        uint32_t    sfz;
        int         ta8, pegel4;
    } offen[4];
    int             lo_schritt;           /* ngm_ue_regs.lo_schritt_hz in diesem Lauf */
    uint8_t         mitteln;              /* RM1 */
    uint32_t        sfz_jetzt;            /* Unterrahmen des letzten ngm_ue_steuer */
    /* ab C4b (Sondierung und Gruppe; Kopf ngm_ue.c): */
    uint8_t         sond;                 /* ngm_ue_regs.sond in diesem Lauf */
    uint8_t         sond_da;              /* sond_sfz gilt */
    uint32_t        sond_sfz;             /* UL-Unterrahmen der letzten Sondierung */
    /* ab C4c (cfg.ta_dl mit cfg.fein; Kopf ngm_ue.c "ta_dl"): Schätzer der eigenen DL-Zeitlage, Werte in 1/16 Achtel (Q4) */
    uint8_t         dl_da;                /* dl_q gilt (erste SREF gesehen) */
    int             dl_q;                 /* Schätzwert der DL-Zeitlage (tau8 der SREF, geglättet, Sprünge übernommen) */
    uint8_t         dl_burst_da;          /* dl_burst_q gilt */
    int             dl_burst_q;           /* Schätzwert beim zuletzt gesendeten RA-Burst */
    uint8_t         dl_ref_da;            /* dl_ref_q gilt (angemeldet) */
    int             dl_ref_q;             /* schätz_ref: Schätzwert beim Burst, auf den die Anmeldung kam */
    int             dl_a8;                /* angewandtes a = round(schätz − schätz_ref) in Achteln; NG_TA = ta8 − s·a */
    int8_t          dl_sprung_r;          /* Richtung des zuletzt übernommenen Sprungs (+1/−1; 0 = noch keiner) */
    uint32_t        dl_sprung_sfz;        /* … und sein Unterrahmen */
    int8_t          dl_kand;              /* Sprungkandidat aus der letzten SREF, wartet auf Bestätigung (+1/−1; 0 = keiner) */
    uint8_t         dl_weg_n;             /* verworfene Werte in Folge, die zueinander passen */
    int             dl_weg_q;             /* der letzte davon */
    uint32_t        dl_weg_sfz;           /* C4f: Unterrahmen des letzten verworfenen Werts */
};

#endif
