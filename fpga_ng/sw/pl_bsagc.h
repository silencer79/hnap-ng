/* pl_bsagc.h – Empfangsverstärkung der BS (Stand C4i, 2026-12-01)
 *
 * Kevin: ein fester RX-Gain taugt in der Praxis nicht; die BS richtet sich am stärksten Signal aus. Messungen dazu in
 * ng/funk/c4_2026-12-01/ergebnis.txt, Luftprobe 13: Schreiben des Gains über sysfs dauert 7 – 9 ms, Sprünge von 6 dB
 * kosten meist keinen UL-Block (jedes Paket hat seine Referenz), das auf den Eingang bezogene Rauschen ist ab 34 dB
 * flach, Übersteuerung ab 64 dB; die eingebaute Regelung des AD9361 (slow_attack, Vorgabewerte) pumpt und ist unbrauchbar.
 *
 * Die Regel ist eine reine Rechnung (kein Zugriff auf PL oder Funk); die Andockschicht meldet Pakete und den Takt und
 * schreibt den Gain (phy_ng_bs.c, hnap_ng_main.c). Die Leistungsregelung der UE (SNR-Soll) bleibt unberührt.
 *   Eingang je empfangenem Paket: RSSI_E_HI = E[37:22]. E ist die Energie über 64 Abtastwerte (ein Symbol) in 2^-30;
 *   Vollaussteuerung (mittlere Leistung 1 = 16-bit-Abgriff am Anschlag) ist damit 16384, 1 = -42,1 dB. Am Gerät
 *   gegen Rohaufnahmen geprüft (Luftprobe 14); die Annahme "256 = Vollaussteuerung" des ersten Entwurfs war falsch.
 *   - herunter sofort (je Unterrahmen): größter Wert ≥ HOCH (-12 dB) → Gain so weit senken, dass der Pegel bei SOLL
 *     (-20 dB) landet; ab halber Vollaussteuerung (begrenzt, der Wert trägt nicht mehr) 6 dB zusätzlich.
 *   - hinauf langsam (je Rahmen): RUHE Rahmen in Folge kein Paket über TIEF (unter -26 dB, auch: gar kein Paket)
 *     → +AUF dB bis gmax.
 *   - nach jedem Schritt SPERRE Unterrahmen keine Wertung (der Schreibvorgang läuft, Pakete mit altem Gain sind unterwegs).
 *   Dazwischen (-26 … -12 dB) bleibt der Gain stehen. gmax = kleinster Gain mit voller Empfindlichkeit: dort steht die BS,
 *   solange nichts zu stark ankommt; die Regel ist damit ein Übersteuerungsschutz mit langsamer Rückkehr.
 * Fremdsignale (Stand C4p, Gerät 2026-12-02): das PL meldet auch ohne Nutzer laufend Pakete (Töne), ein Träger im
 * Kanal senkt den Gain deshalb schon über die Pakete (64 -> 37 dB in 1 s, danach zurück). Ein Träger neben dem Kanal
 * (+192 kHz, im Durchlass des Funkbausteins, außerhalb des PL-Filters) übersteuerte dagegen den Wandler, ohne dass ein
 * Paket ihn zeigte. Dafür der zweite Eingang pl_bsagc_breit: der Breitbandpegel des AD9361 (in_voltage0_rssi, im
 * Funkfaden gelesen, hnap_ng_main.c). Umrechnung auf die Skala der Pakete: Pegel = Gain − Anzeige + K; gemessen mit
 * einem Träger im Kanal bei Gain 37: Paketpegel −23,0 dB, Anzeige 71 dB, also K = 11 (Rauschen liest sich breitbandig
 * rund 6 dB höher als im Paket, bei Gain 64 −26,6 dB). Herunter wie bei Paketen (≥ HOCH, gleicher Schritt); hinauf nur,
 * wenn auch der Breitbandpegel des Rahmens höchstens BREIT_TIEF (−23 dB) ist – nach einem Schritt herunter auf SOLL
 * (−20 dB) bleibt der Gain also stehen, bis das Fremdsignal weg ist.
 */
#ifndef PL_BSAGC_H
#define PL_BSAGC_H

#include <math.h>
#include <stdint.h>
#include <string.h>

#define PL_BSAGC_VOLL   16384u    /* E[37:22] bei Vollaussteuerung */
#define PL_BSAGC_HOCH    1024u    /* -12,0 dB: ab hier sofort herunter */
#define PL_BSAGC_TIEF      40u    /* bis hier (-26,1 dB) gilt der Pegel als niedrig */
#define PL_BSAGC_SOLL_DB   20     /* Ziel eines Schritts herunter: 20 dB unter Vollaussteuerung */
#define PL_BSAGC_AUF        3     /* dB je Schritt hinauf */
#define PL_BSAGC_RUHE       4u    /* Rahmen in Folge mit niedrigem Pegel vor einem Schritt hinauf (0,54 s) */
#define PL_BSAGC_SPERRE     8u    /* Unterrahmen ohne Wertung nach einem Schritt (ein Rahmen) */
#define PL_BSAGC_GMAX      34     /* Vorgabe der Obergrenze (dB) */
#define PL_BSAGC_GMIN       0     /* Vorgabe der Untergrenze (dB) */
#define PL_BSAGC_BREIT_K_DB 11.0  /* C4p: Paketpegel = Gain − in_voltage0_rssi + K (Kopf) */
#define PL_BSAGC_BREIT_TIEF 82u   /* C4p: −23,0 dB – höchster Breitbandpegel, bei dem der Gain steigen darf */

typedef struct {
    int      an;                  /* 0 = fester Gain, alle Aufrufe wirkungslos */
    int      gain, gmin, gmax;    /* dB */
    unsigned hi_sf;               /* größter Wert seit dem letzten Unterrahmentakt */
    unsigned hi_rahmen;           /* größter Wert im laufenden Rahmen */
    unsigned ruhe;                /* Rahmen in Folge mit niedrigem Pegel */
    unsigned sperre;              /* Unterrahmen bis zur nächsten Wertung */
    int      neu;                 /* 1 = gain ist zu schreiben (pl_bsagc_holen löscht) */
    uint64_t ab, auf, pakete;     /* Schritte herunter/hinauf, gewertete Pakete (gesamt) */
    unsigned hi_max;              /* größter Wert seit der letzten Zustandszeile (pl_bsagc_pegel_db setzt zurück) */
    int      ab_db_max;           /* größter Schritt herunter in dB (gesamt) */
    /* C4p: Breitbandpegel des Funkbausteins (pl_bsagc_breit), Skala wie die Pakete */
    unsigned breit_sf, breit_rahmen;   /* größter Wert seit dem letzten Unterrahmentakt / im laufenden Rahmen */
    unsigned breit_max;                /* größter Wert seit dem letzten Lesen (pl_bsagc_breit_db setzt zurück) */
    uint64_t breit_n, breit_ab;        /* gewertete Lesungen; Schritte herunter, die nur der Breitbandpegel ausgelöst hat */
} pl_bsagc;

static inline int pl_bsagc_grenze(const pl_bsagc *a, int g)
{
    return g < a->gmin ? a->gmin : g > a->gmax ? a->gmax : g;
}

/* gain = Stand des Funkteils beim Start; liegt er außerhalb gmin … gmax, wird der begrenzte Wert zum Schreiben gemeldet */
static inline void pl_bsagc_init(pl_bsagc *a, int an, int gain, int gmin, int gmax)
{
    memset(a, 0, sizeof *a);
    a->an = an;
    a->gmin = gmin;
    a->gmax = gmax < gmin ? gmin : gmax;
    a->gain = an ? pl_bsagc_grenze(a, gain) : gain;
    a->neu = an && a->gain != gain;
}

static inline void pl_bsagc_paket(pl_bsagc *a, unsigned rssi_hi)
{
    if (!a->an || a->sperre) return;
    a->pakete++;
    if (rssi_hi > a->hi_sf) a->hi_sf = rssi_hi;
    if (rssi_hi > a->hi_rahmen) a->hi_rahmen = rssi_hi;
    if (rssi_hi > a->hi_max) a->hi_max = rssi_hi;
}

/* C4p (Kopf): Breitbandpegel des Funkbausteins, gelesen beim Gain a->gain; rssi_db = in_voltage0_rssi */
static inline void pl_bsagc_breit(pl_bsagc *a, double rssi_db)
{
    if (!a->an || a->sperre) return;
    double db = (double)a->gain - rssi_db + PL_BSAGC_BREIT_K_DB;
    if (db > 3.0) db = 3.0;
    if (db < -60.0) db = -60.0;
    const unsigned hi = (unsigned)lrint((double)PL_BSAGC_VOLL * pow(10.0, db / 10.0));
    a->breit_n++;
    if (hi > a->breit_sf) a->breit_sf = hi;
    if (hi > a->breit_rahmen) a->breit_rahmen = hi;
    if (hi > a->breit_max) a->breit_max = hi;
}

/* einmal je Unterrahmen, nach dem Leeren der Empfangsschlange; rahmenanfang = Unterrahmen 0 */
static inline void pl_bsagc_takt(pl_bsagc *a, int rahmenanfang)
{
    if (!a->an) return;
    if (a->sperre) {
        a->sperre--;
        a->hi_sf = a->hi_rahmen = 0;
        a->breit_sf = a->breit_rahmen = 0;
        return;
    }
    int g = a->gain;
    unsigned hi = a->hi_sf;
    const int nur_breit = a->breit_sf >= PL_BSAGC_HOCH && hi < PL_BSAGC_HOCH;   /* C4p */
    if (a->breit_sf > hi) hi = a->breit_sf;
    a->hi_sf = 0;
    a->breit_sf = 0;
    if (nur_breit) a->breit_ab++;
    if (hi >= PL_BSAGC_HOCH) {
        int d = (int)ceil(10.0 * log10((double)hi / (double)PL_BSAGC_VOLL) + (double)PL_BSAGC_SOLL_DB - 1e-9);
        if (hi >= PL_BSAGC_VOLL / 2u) d += 6;
        g -= d;
        a->ruhe = 0;
    } else if (rahmenanfang) {
        if (a->hi_rahmen <= PL_BSAGC_TIEF && a->breit_rahmen <= PL_BSAGC_BREIT_TIEF) {
            if (++a->ruhe >= PL_BSAGC_RUHE) { g += PL_BSAGC_AUF; a->ruhe = 0; }
        } else a->ruhe = 0;
    }
    if (rahmenanfang) a->hi_rahmen = a->breit_rahmen = 0;
    g = pl_bsagc_grenze(a, g);
    if (g == a->gain) return;
    if (g < a->gain) { a->ab++; if (a->gain - g > a->ab_db_max) a->ab_db_max = a->gain - g; }
    else a->auf++;
    a->gain = g;
    a->neu = 1;
    a->sperre = PL_BSAGC_SPERRE;
    a->hi_rahmen = 0;
    a->breit_rahmen = 0;
}

/* 1 = *gain ist in den Funkteil zu schreiben (genau einmal je Änderung) */
static inline int pl_bsagc_holen(pl_bsagc *a, int *gain)
{
    if (!a->an || !a->neu) return 0;
    a->neu = 0;
    *gain = a->gain;
    return 1;
}

/* größter Paketpegel seit dem letzten Aufruf in dB unter Vollaussteuerung; 1 = Wert gültig, 0 = alles unter -42 dB */
static inline int pl_bsagc_pegel_db(pl_bsagc *a, double *db)
{
    const unsigned hi = a->hi_max;
    a->hi_max = 0;
    if (!hi) { *db = -42.1; return 0; }
    *db = 10.0 * log10((double)hi / (double)PL_BSAGC_VOLL);
    return 1;
}

/* C4p: größter Breitbandpegel seit dem letzten Aufruf in dB unter Vollaussteuerung (Skala der Pakete); 0 = keine Lesung */
static inline int pl_bsagc_breit_db(pl_bsagc *a, double *db)
{
    const unsigned hi = a->breit_max;
    a->breit_max = 0;
    if (!hi) { *db = -60.0; return 0; }
    *db = 10.0 * log10((double)hi / (double)PL_BSAGC_VOLL);
    return 1;
}

#endif
