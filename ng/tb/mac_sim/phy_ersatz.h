/* phy_ersatz.h - PHY-Ersatz des Prüfstands ng/tb/mac_sim: BS-MAC und n UE-MAC im 17-ms-Raster mit denselben Aufrufen
 * wie die Andockschicht (ngm_phy.h). Modell und Zeitachse im Kopf von phy_ersatz.c. */
#ifndef PHY_ERSATZ_H
#define PHY_ERSATZ_H

#include <stdint.h>

#include "ngm_phy.h"
#include "tap_ersatz.h"

#define PE_UE_MAX  40
#define PE_PUNKTE  4

/* C2: Softpuffer eines Pufferplatzes (UE: je DL-Prozess, BS: je Platz 0 … 7) */
typedef struct {
    double   lin;                         /* Summe der linearen SNR der kombinierten Sendungen mit Signal */
    uint8_t  rv_maske;                    /* Bit r = RV r liegt im Puffer */
    uint8_t  n, n_sig;                    /* Dekodieraufträge seit dem Neuanfang; davon mit Signal */
    uint8_t  rausch;                      /* eine Sendung ohne Signal wurde hineinkombiniert (BS) */
    uint8_t  muell;                       /* Verschiedenes kombiniert: nicht mehr dekodierbar */
    uint32_t blk;                         /* Kennung des Blocks im Puffer, 0 = keiner */
    /* ab C2 Teil 2 (Kurven der Messung C2.1, Kopf von phy_ersatz.c): */
    uint8_t  n_rv0;                       /* Sendungen mit Signal und rv 0 (Klasse der RV-Folge) */
    uint8_t  gut;                         /* der Block wurde aus diesem Puffer schon einmal richtig dekodiert */
    double   r_vor;                       /* Restfehlerrate nach den bisherigen Sendungen (1 am Anfang) */
} pe_puffer;

typedef struct {
    int            an;                    /* eingeschaltet */
    ngm_ue        *mac;
    te_ue_arg      tap;
    /* Strecke */
    double         snr_db;                /* Grundwert (Profil 0 und 2) bzw. Versatz zur Rampe (Profil 1) */
    double         ul_versatz_db;
    int            profil;                /* 0 konstant, 1 Rampe über Stützpunkte, 2 Hüllkurve der Strecke, 3 (C3.11)
                                           * periodische Verstärkung mit einstellbarer Periode und einstellbarem Hub */
    unsigned       n_punkte;
    uint32_t       p_sfz[PE_PUNKTE];
    double         p_db[PE_PUNKTE];
    double         huelle_hz, huelle_phase;
    double         laufzeit, drift;       /* doppelte Laufzeit in Abtastwerten, Änderung je Unterrahmen */
    /* Zustand */
    ngm_ue_sendung tx[4];                 /* Sendung je UL-Unterrahmen mod 4 */
    uint32_t       tx_sfz[4];
    uint8_t        tx_ok[4];
    int            tx_ta[4];
    uint16_t       tx_ek[4];
    struct {
        uint8_t  gueltig, stufe;
        uint16_t kennung;
        uint8_t  art, prozess, ndi, rv;   /* C2: Satz-art (1 EK, 2 Rundsendung/Anmeldeantwort), Prozess, NDI, RV des Worts */
    } dl_erw[NGM_SCHLITZE];
    uint32_t       dl_erw_sfz;
    /* Zähler */
    uint64_t       worte_ok, worte_verfehlt, worte_unlesbar, dl_hd_verloren;
    uint64_t       dl_bloecke, dl_gut, ul_bloecke, ul_gut, tau_n, tau_fenster;
    uint64_t       sf_k0, sf_ku;          /* angemeldete Unterrahmen je Klasse (aus der eigenen Sendung, wie das PL) */
    uint64_t       worte_k0, worte_ku;    /* Worte an dieses UE je Klasse (gelesen oder verfehlt) */
    /* ab C2: PL des UE (C2-Naht §3.2, §5.3) */
    uint8_t        pl_b[NGM_HARQ_N], pl_n[NGM_HARQ_N], pl_g[NGM_HARQ_N];   /* NG_HARQ: bekannt, NDI, gilt */
    pe_puffer      komb[NGM_HARQ_N];
    uint8_t        z[3], ok[3], z3n, z3, ok3, e23;      /* Merker der Tonregel */
    uint32_t       sfm, sf3;
    uint8_t        t2_akt;                /* PTT für T2 angefordert: Klasse KT im nächsten Steuerbereich */
    uint8_t        reg_sr, reg_srt1, reg_qart, reg_srton;   /* Register UE_TON im PL */
    uint8_t        ue_ton_da, rs_alt;
    uint32_t       ue_ton_wert;           /* zuletzt geschriebener Wert (die Andockschicht schreibt nur bei Änderung) */
    uint64_t       sf_kt, sf_ktu, worte_kt;
    uint64_t       toene, sr_gesendet, sr_geschrieben, harq_clr;
    uint64_t       dl_doppel;             /* richtige Lieferung eines Blocks, den dieses UE schon richtig hatte */
    /* ab C3.11 (Kopf von phy_ersatz.c): */
    double         schwund_sf, schwund_hub;   /* Profil 3: Periode in Unterrahmen, Hub (1 = Strecke steuer.SCHWUND) */
    uint8_t        sb_gut, sb_offen;      /* Wahrheit: das UE hat einen Systemblock richtig bekommen; dessen ra_offen */
    uint32_t       sb_gut_sfz;            /* … und in welchem Unterrahmen */
    uint32_t       ra_kennung;            /* Kennung des letzten Bursts (aus dem Ring der Anfrage zurückgerechnet) */
    uint8_t        ra_bursts;             /* Bursts dieser Serie (dieselbe Kennung); 0 = keine Serie offen */
    uint8_t        ra_da;                 /* ra_sfz gilt */
    uint32_t       ra_sfz;                /* Unterrahmen des letzten Bursts */
    uint8_t        war_an;                /* seit dem letzten Rücksetzen der MAC schon einmal angemeldet (anlass) */
    uint8_t        an_seit;               /* seit dem letzten Burst angemeldet gewesen (die Serie ist damit zu Ende) */
    /* ab C4 (pe_welt.fein; Kopf phy_ersatz.c): Zeitlage in 1/8 mit Sprung der Epoche, Dämpfung des Senders */
    uint32_t       sprung_sfz;            /* ab diesem Unterrahmen (0 = nie) springt die Epoche um sprung8 */
    int            sprung8;               /* Sprung in 1/8 Abtastwert (+8 = ein Abtastwert später) */
    int            ta8_ist, pegel4_ist;   /* gestellter Zeitvorhalt (1/8) und Dämpfung (0,25 dB) des PL */
    uint8_t        stell_da;              /* NG_STELL_AB scharf: ta8_neu/pegel4_neu ab UL stell_sfz */
    uint32_t       stell_sfz;
    int            ta8_neu, pegel4_neu;
    uint32_t       pegel4_sfz;            /* C4m: Unterrahmen der letzten Änderung von pegel4_ist */
    int            tx_ta8[4], tx_pegel4[4];   /* je UL-Unterrahmen mod 4 */
    uint64_t       zl_sf, zl_gut;         /* angemeldete UL-Unterrahmen ab c4_ab / davon Zeitlage im Soll ± 2/8 */
    /* ab C4b (Sondierung, Format G; Kopf phy_ersatz.c): */
    uint8_t        sond_da;               /* das PL sendet in UL sond_sfz das Sondiersymbol (UE_TON.sond mit ton_en) */
    uint32_t       sond_sfz;
    int            sond_ta8, sond_pegel4; /* Zeitvorhalt und Dämpfung dabei */
    uint64_t       sond_gesendet;         /* gesendete Sondiersymbole (CNT_SOND des UE) */
    uint64_t       worte_ks;              /* Worte an dieses UE im Unterrahmen nach seiner Sondierung (Klasse KS; Fehler) */
    uint64_t       gw_eigen, gw_fremd;    /* gelieferte Treffer Format G der eigenen / (mit pe_welt.gw_fremd) einer fremden Gruppe */
    uint64_t       zl_gut4;               /* angemeldete UL-Unterrahmen ab c4_ab mit Zeitlage im Soll ± 4/8 */
    /* ab C4c (Rastermodell, Kopf phy_ersatz.c; 0 = aus, alles wie C4b): */
    double         raster;                /* Drift des Bruchteils f des UE-Rasters in Abtastwerten je Unterrahmen */
    uint64_t       raster_ausreisser;     /* gelieferte SREF-Ausreißer (tau8 = −14) */
    /* ab C4f (0 = aus): Rauschen der SREF-Zeitlage, Summe dreier Werte in ± raster_rausch Achtel (schwacher Pegel); raster_pl 1 =
     * das Paket meldet den Schritt des Rasters (ngm_sw_paket.raster_dt) im Unterrahmen des Schritts, 2 = einen später */
    int            raster_rausch;
    uint8_t        raster_pl, raster_n_da;
    long           raster_n;              /* ganzer Teil des Rasters beim letzten Paket */
    int8_t         raster_dt_alt;         /* raster_pl 2: der Schritt des vorigen Pakets */
    /* ab C4g (0 = aus, dann meldet der Ersatz wie bisher Ablage 0): UL-Ablage des UE an der BS = abl_hz + lo_kum, die Summe
     * der Frequenzschritte der MAC (ngm_ue_regs.lo_schritt_hz je Lauf, wirksam ab dem nächsten Lauf); die BS misst sie je UL-Paket
     * mit Rauschen (Summe dreier gleichverteilter Werte in ± abl_rausch Hz) */
    double         abl_hz;
    int            abl_rausch, lo_kum;
    uint64_t       abl_sf, abl_gut;       /* UL-Pakete ab c4_ab / davon wahre Ablage im Betrag höchstens 30 Hz */
    /* ab C4e (Kopf phy_ersatz.c "Ausflug"; 0 = aus): */
    unsigned       ausflug;               /* im Mittel jeder ausflug-te Zweierblock von Unterrahmen liegt um ±8/8 oder ±14/8 daneben */
    uint64_t       zl_weit;               /* UL-Unterrahmen ab c4_ab außerhalb der Ausflüge mit |Zeitlage − Soll| > 6/8 */
} pe_ue;

typedef struct {
    int       n_ue;
    ngm_bs   *bs;
    ngm_bs_cfg bs_cfg;                    /* für den Neustart der BS */
    pe_ue     ue[PE_UE_MAX];
    ngm_plan  plan[4];
    uint8_t   plan_ok[4];
    uint64_t  zufall;
    double    mess_db;                    /* Streuung der gemeldeten SNR-Messwerte */
    te_welt  *te;
    void    (*verkehr)(void *arg, uint32_t sfz);
    void    (*bei_plan)(void *arg, const ngm_plan *p, const ngm_plan *vor);
    void     *arg;
    uint64_t  dl_bloecke, ul_erwartet, ul_kollision, ul_ohne_plan, ul_leer;
    uint64_t  crc_falsch_gebaut, dekodier_fehler, ra_gesendet, ra_erkannt, ra_kollision, bs_neustarts;
    /* Blöcke je Stufe beim Ziel-Empfänger (DL: Unicast an ein UE, das das Wort gelesen hat und nicht sendet; UL: genau
     * ein Sender mit richtiger EK und Zeitlage): gesendet und mit falscher Prüfsumme */
    uint64_t  dl_n[NGM_STUFEN], dl_f[NGM_STUFEN], ul_n[NGM_STUFEN], ul_f[NGM_STUFEN];
    /* Stufe gegen die Stufe, die die wahre Strecke trüge (DL: höchste s mit S10 ≤ SNR − 1 dB, UL: höchste s mit
     * S1 ≤ SNR); Index 0 … 4 = Abweichung ≤ −2, −1, 0, +1, ≥ +2 */
    uint64_t  stufe_abw[2][5];
    /* Laufzeit von ngm_bs_tick auf diesem Rechner */
    uint64_t  plan_n;
    double    plan_ns_summe, plan_ns_max;
    uint64_t  inv_lo[36];                 /* Dekoder des Rings: Nutzbit c = Parität(Ring & inv[c]) */
    uint8_t   inv_hi[36];
    /* ab C2 (Kopf von phy_ersatz.c): */
    int       harq, ton;                  /* Schalter des Laufs, wie in den cfg von BS und UE */
    double    p_ton_fa;                   /* Fehlalarm je leerem Ton und Symbol (pe_init: NGM_TON_PFA) */
    double    p_ton_spaet;                /* Anteil der T1-Pakete, die den Tick verfehlen (C2-Naht §8 Z6) */
    int       ton_bezug;                  /* der Rauschbezug der BS steht (eine UL-Referenz mit Signal gab es) */
    pe_puffer bs_komb[NGM_HARQ_PLAETZE];
    ngm_ton_paket spaet;
    int       spaet_da;
    uint64_t  ton_pakete, ton_ohne_bezug, ton_spaet;
    uint64_t  toene_gesendet, toene_verfehlt, ton_fa, fa_quittung, sr_toene;
    uint64_t  komb_muell_dl, komb_muell_ul;   /* Dekodierauftrag über Verschiedenem bzw. über Rauschen (darf nicht vorkommen) */
    uint64_t  rv_fehler;                  /* RV einer Sendung ≠ RV des Worts bzw. des RX_DESC */
    uint64_t  ndi_fehler;                 /* Wiederholung desselben Blocks kam mit umgeschaltetem NDI (das PL begann neu) */
    uint64_t  dl_erst_n, dl_erst_f, ul_erst_n, ul_erst_f;   /* Erstsendungen beim Empfänger: Zahl, davon falsch */
    uint64_t  dl_wdh_n, dl_wdh_f, ul_wdh_n, ul_wdh_f;       /* Wiederholungen beim Empfänger: Zahl, davon falsch */
    uint64_t  dl_doppel;                  /* richtige Lieferungen schon richtig gelieferter Blöcke (verpasste Quittung) */
    uint64_t  jetzt_sym;                  /* Modellzeit der laufenden Lieferung in DL-Symbolen (für Laufzeiten) */
    /* ab C2 Teil 2: Regeln aus der Messung C2.1 (C2-Naht H4, H12), am Plan geprüft – dürfen nicht vorkommen */
    uint64_t  gemischt_fehler;            /* Wort mit Wiederholung und neuem Block über Stufe NGM_GEMISCHT_MAX_STUFE */
    uint64_t  neu_rv_fehler;              /* UL-Schlitz mit RX_DESC.neu = 1 und rv ≠ 0 */
    /* ab C2.13: Störungen der Andockschicht und des PL (Kopf von phy_ersatz.c). Vorgabe 0 = keine – dann wird auch kein
     * Zufallswert gezogen, die Läufe ohne Störung bleiben Zug um Zug gleich. Wirksam ab Unterrahmen stoer_ab. */
    double    p_plan_weg;                 /* Anteil der Pläne ohne COMMIT: ngm_bs_plan_verworfen, nichts wird gesendet */
    double    p_sendung_weg;              /* Anteil der UE-Sendungen ohne COMMIT: ngm_ue_sendung_verworfen */
    double    p_ul_verloren;              /* Anteil der UL-Pakete mit W5.verloren ≠ 0 (das PL der BS verlor den Schlitz) */
    uint32_t  stoer_ab;
    int       drop_da;                    /* ein Plan ohne COMMIT, von dem die MAC erst vor dem nächsten Tick erfährt */
    uint32_t  drop_sfz;
    uint64_t  plaene_weg, sendungen_weg, ul_verloren;
    uint64_t  neu_nach_signal;            /* UL-Wiederholung mit RX_DESC.neu = 1, nachdem der Platz schon eine Sendung mit
                                           * Signal trug (H12: Neuanfang mitten im Block – das Wort muss rv 0 tragen) */
    /* H5, am Plan und am Pufferplatz geprüft – darf nicht vorkommen */
    uint32_t  erst_sfz[NGM_NUTZER_MAX][NGM_HARQ_N];   /* UL: Unterrahmen des letzten Planeintrags mit wdh = 0 je Prozess */
    uint64_t  frist_fehler;               /* Wiederholung später als NGM_HARQ_FRIST_SF nach der Erstsendung des Blocks */
    uint64_t  send_max_fehler;            /* UL: mehr als NGM_HARQ_SEND_MAX Sendungen mit Signal in denselben Pufferplatz */
    /* ab C3.11 (Kopf von phy_ersatz.c, Abschnitt C3). Alle Schalter Vorgabe 0 = Stand C2; dann wird auch kein Zufallswert
     * mehr gezogen als bisher – die Läufe der Teile 5 und 11 bleiben Zug um Zug gleich. */
    int       ra_neu, kode_t3;            /* Schalter des Laufs wie in den cfg von BS und UE */
    int       ohne_sb;                    /* ngm_ue_cfg.ohne_sb: Bursts ohne Systemblock sind dann erlaubt */
    int       ra_thr;                     /* C3.13: SYNC_THR der BS für die Akquisition des RA-Bursts – 0 = Bestand
                                           * 22,4/19,2, 1 = 16,0/12,8 (0x28F64000, Empfehlung C3.2) */
    double    p_sb_verlust;               /* Anteil der Systemblöcke, die ein UE zusätzlich verliert (Paket mit crc_ok = 0) */
    uint32_t  sb_weg_ab, sb_weg_bis;      /* in den Unterrahmen sb_weg_ab … sb_weg_bis − 1 kommt kein Systemblock an */
    double    p_antwort_weg;              /* Anteil der Blöcke an 0xFFFE, die an jedem UE verloren gehen (N9) */
    double    p_ra_falsch;                /* je RA-Fenster ohne Burst: Fehlakquisition, Paket Typ 12 mit crc_ok = 0 */
    double    p_ra_geist;                 /* … Fehlakquisition, deren Block die CRC8 besteht (zufällige Kennung) */
    uint32_t  ra_stoer_bis;               /* Fehlakquisitionen nur vor diesem Unterrahmen (0 = nie) */
    uint32_t  ra_sperre_bis;              /* vor diesem Unterrahmen meldet der Ersatz ngm_sw_paket.ra_sperre = 1 (N3 a) */
    int       ul_leer_max;                /* ngm_bs_cfg.ul_leer_max des Laufs: Frist H5 mit Verlängerung prüfen */
    unsigned  gemischt_max;               /* höchste Stufe, bis zu der ein gemischtes Wort erlaubt ist (pe_init:
                                           * NGM_GEMISCHT_MAX_STUFE; mit ngm_bs_cfg.wdh_gemischt = s + 1: s) */
    uint32_t  bs_start;                   /* Ziel des ersten Ticks der laufenden BS (Anlaufsperre im Systemblock) */
    uint32_t  bs_anlauf;                  /* ihre Anlaufsperre in Unterrahmen */
    int       bs_start_da;
    uint64_t  ra_inv_lo[34], ra_inv_hi[34];   /* Umkehrung des Rings der Anfrage: Blockbit c = Parität(Ring & inv[c]) */
    int       ra_inv_da;
    uint64_t  sb_plaene, sb_gelesen, sb_falsch;   /* Pläne mit Systemblock; Pakete Typ 11 mit crc_ok = 1 / = 0 */
    uint64_t  sb_feld_fehler;             /* Systemblock fehlt, steht außerhalb von SF0 oder trägt falsche Felder/Ring (N1) */
    uint64_t  ra_fenster, ra_pakete;      /* RA-Fenster; Pakete Typ 12 an die BS */
    uint64_t  ra_nicht_gefangen;          /* C3.13: Fenster mit Burst, den die Sync nicht fängt (kein Paket; pe_ra_verpasst) */
    uint64_t  ra_falsch, ra_geister;      /* Fehlakquisitionen ohne / mit bestandener CRC8 */
    uint64_t  ra_ring_fehler;             /* Burst: Ring ≠ Kode der Anfrage, CRC8, Kennung 0, anlass, TIMING_ADVANCE ≠ 0 (N5, N6) */
    uint64_t  ra_ohne_sb;                 /* Burst ohne gültigen Systemblock mit ra_offen = 1 (N3 b) */
    uint64_t  ra_in_sperre;               /* Burst, während die Andockschicht sperrt (N3 a) */
    uint64_t  ra_serie_fehler;            /* Kennung wechselt mitten in der Serie, mehr als NGM_RA_SERIE_MAX Bursts mit
                                           * einer Kennung, oder zwei Bursts näher als NGM_RA_ANTWORT_RAHMEN (N6, N7) */
    uint64_t  antwort_weg;                /* verlorene Blöcke an 0xFFFE (p_antwort_weg) */
    uint64_t  wort_ring_fehler;           /* Ring eines Worts passt nicht zum Kode des Laufs (Länge, Kode T3) */
    uint64_t  zl_n, zl_aussen;            /* Zeitlage gleich nach der Anmeldung in 1/8: gemessen, außerhalb −8 … −1 */
    int       zl_min, zl_max;
    uint64_t  zl_hist[8];                 /* Index Zeitlage + 8 */
    uint32_t  leer_erst[NGM_NUTZER_MAX][NGM_HARQ_N];   /* ul_leer: Gutschrift der Frist je UL-Prozess in Unterrahmen */
    uint32_t  leer_sfz[NGM_NUTZER_MAX][NGM_HARQ_N];    /* … letzter Planeintrag des Prozesses */
    uint8_t   leer_war[NGM_NUTZER_MAX][NGM_HARQ_N];    /* … dessen Schlitz kam ohne Signal */
    uint64_t  ul_ohne_signal;             /* UL-Pakete ohne Signal an die BS (falsche Prüfsumme, SNR unter −6 dB) */
    uint32_t  wort_weg_p, wort_weg_d;     /* Totfenster: in Unterrahmen mit K mod wort_weg_p < wort_weg_d (ab stoer_ab) hört
                                           * kein UE ein Steuerwort (0 = keins) */
    /* ab C4 */
    int       fein;                       /* Schalter fein an BS und UE: Zeitlage in 1/8 über NG_TA/NG_STELL_AB, Dämpfung */
    /* ab C4m (Anmeldung mit leisem Beginn; alles 0 = wie bisher, die Anfrage kommt dann ohne die Dämpfung des UE an): */
    int       ra_leise;                   /* 1 = SNR der Anfrage = Strecke − Dämpfung des UE; anlass[1] wird geprüft */
    double    ra_ueber_db;                /* > 0: eine Anfrage mit SNR darüber übersteuert den Empfänger – kein Paket */
    uint64_t  ra_leise_bursts, ra_laut_bursts;   /* Anfragen mit NGM_RA_LEISE_DB / mit voller Leistung */
    uint64_t  ra_uebersteuert;            /* Fenster, deren stärkste Anfrage über ra_ueber_db lag */
    uint64_t  ra_pegel_fehler;            /* Anfrage weder leise noch voll, oder Leistung im Rahmen davor noch geändert */
    uint32_t  c4_ab;                      /* Zählung zl_sf/zl_gut ab diesem Unterrahmen */
    /* ab C4b (Kopf phy_ersatz.c): */
    int       gw_fremd;                   /* 1 = das PL liefert auch Worte Format G fremder Gruppen (Gegenprobe der MAC) */
    uint64_t  sond_pakete;                /* Pakete Typ 9 an die BS */
    uint64_t  sond_leer;                  /* … ohne Sender (erwartet, aber keiner sondierte: SNR −30 dB) */
    uint64_t  sond_fremd;                 /* … deren Sender nicht der Nutzer laut Plan ist (Fehler) */
    uint64_t  sond_kollision;             /* … mit mehreren Sendern (Fehler) */
    uint64_t  sond_ohne_plan;             /* Sondiersymbol ohne RX_SOND-Eintrag: kein Paket (Fehler) */
    uint64_t  gw_worte;                   /* Worte Format G in den Plänen */
} pe_welt;

int      pe_init(pe_welt *w, uint64_t zufall);     /* Zähler und Dekoder; 0 = Ring vom Rang 36 */
void     pe_unterrahmen(pe_welt *w, uint32_t sfz);
double   pe_snr(const pe_ue *u, uint32_t sfz, int symbol, int ul);
uint64_t pe_dekodieren(const pe_welt *w, const uint8_t ring[NGM_RING_BYTES]);
void     pe_ue_aus(pe_welt *w, int i);              /* ausschalten: offene Sendungen verloren, Schlange verworfen */
void     pe_ue_neustart(pe_welt *w, int i);         /* Software neu: Zustand weg, bleibt eingeschaltet */
int      pe_bs_neustart(pe_welt *w);                /* Software der BS neu: Zustand weg, Anlaufsperre der Vorgabe */
double   pe_zufall(pe_welt *w);
double   pe_gauss(pe_welt *w);
const ngm_plan *pe_plan_von(const pe_welt *w, uint32_t sfz);
double   pe_wort_fehler(unsigned kand, int ku, double snr_db);   /* Fehlerrate eines Steuerworts (Kurven im Kopf) */
double   pe_lt10(unsigned stufe);
double   pe_lt1(unsigned stufe);
/* ab C2 Teil 2: Restfehler eines Blocks nach n empfangenen Sendungen aus den Kurven der Messung C2.1 (Tafeln HQ10/HQ1
 * in phy_ersatz.c). klasse 0 … 4 = RV-Folge (0 rv 0, 2, 3, 1; 1 nur rv 0; 2 rv 0, 0, 2, 3; 3 ohne rv 0; 4 Rauschen im
 * Puffer), n = 1 … 4, snr_db = 10·lg des Mittels der linearen SNR der n Sendungen. */
unsigned pe_komb_klasse(unsigned rv_maske, unsigned n_rv0, int rausch);
double   pe_komb_rest(unsigned klasse, unsigned n, unsigned stufe, double snr_db);
double   pe_hq10(unsigned klasse, unsigned n, unsigned stufe);   /* Es/N0 für 10 % Restfehler; ≥ 90 = nie; außerhalb 1e9 */
double   pe_hq1(unsigned klasse, unsigned n, unsigned stufe);    /* … für 1 % */
/* Verfehlrate eines Tons bei toene Tönen desselben Senders aus den Tafeln der Messung C2.2: im Rauschkanal beim
 * augenblicklichen SNR (so rechnet der Ersatz) bzw. auf der Strecke vom 2026-11-28 beim mittleren SNR */
double   pe_ton_verfehlt(unsigned toene, double snr_db);
double   pe_ton_verfehlt_strecke(unsigned toene, double snr_db);
double   pe_ton_rate(unsigned art);                 /* C2.2: 0 Fehlalarm je leerem Ton, 1/2 falsche Quittung je Ressource E / B, F */
/* Tonregel des UE-PL für ein Tonsymbol (C2-Naht §2.3): liefert die gesendeten Töne als Maske und führt die Merker nach.
 * Außen nur für die Einzelprüfung in main.c (Prüfvektoren C2-Naht §11 Nr. 4 – 6). */
uint64_t pe_ue_ton(pe_ue *u, int t2, int senden);
/* ab C3.11: Fehlerrate eines Steuerworts mit Kode T3 (klasse 0 K0, 1 KU, 2 KT), des Systemblocks und der Anfrage; die
 * Erkennung des RA-Bursts durch die Sync (Kurven und Herkunft im Kopf von phy_ersatz.c) */
double   pe_wort_fehler_t3(unsigned kand, unsigned klasse, double snr_db);
double   pe_sb_fehler(double snr_db);
double   pe_ra_fehler(double snr_db);
double   pe_ra_verpasst(double snr_db);                    /* SYNC_THR des Bestands (Rücksetzwert des PL) */
double   pe_ra_verpasst_satz(unsigned satz, double snr_db);   /* C3.13: 0 = Bestand 22,4/19,2, 1 = 16,0/12,8 (C3.2 Teil R) */
uint64_t pe_ra_dekodieren(const pe_welt *w, const uint8_t ring[NGM_RING_BYTES]);   /* 34 bit; braucht pe_init */

#endif
