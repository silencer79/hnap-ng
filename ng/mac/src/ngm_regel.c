/* ngm_regel.c - Zeitlage-Regelung der BS je Nutzer (Plan §4 ngm_regel.c, §6 Zeile 1), Meilenstein C1
 *
 * Messgröße: tau8 aus W3 jedes UL-Pakets mit richtiger Prüfsumme (1/8 Abtastwert, > 0 = Signal zu spät). Filter mit
 * Gewicht 1/4 (Plan §4). C1: Stellbefehl ±8/8 (ein ganzer Abtastwert), sobald das Mittel das Fenster −8 … 0 um das Soll
 * −4 verlässt (Plan §6: "hält den Mittelwert in −8 … 0"); +1 im Zeitvorhalt verschiebt tau um −8 (phy_pl.h:81), also
 * Schritt +8, wenn das Mittel über 0 liegt. Nach einem Befehl (Festlegung): das Mittel wird um den erwarteten Sprung
 * verschoben, NGM_REGEL_SPERRE Unterrahmen lang wird nicht gemessen (der Befehl wirkt erst, wenn der Block angekommen ist
 * und das UE gestellt hat, PE:157), und der nächste Befehl braucht wieder NGM_REGEL_MIN_N Messungen.
 * Der Zeitvorhalt bleibt in 0 … NGM_TA_MAX ganzen Abtastwerten (ngm_typen.h). C4: Schritte von 1/8 ab 2/8 Fehler.
 * Leistung (Feld F der UL-Steuerworte) und Frequenz kommen in C4; C1 sendet TPC "0 dB".
 * C2.13: ngm_regel_warten verwirft Mittel und Messzahl, solange ein Stellbefehl noch nicht beim UE angekommen ist (mit
 * Wiederholung bleibt das Element bis zur Quittung in der Schlange, ngm_bs.c) – die Messungen gelten bis dahin dem
 * alten Zeitvorhalt, und ein Befehl aus ihnen käme zum unterwegs befindlichen dazu.
 * C3 (C3-Naht §2.5, §13 N8): ngm_ta9 bildet den Zeitvorhalt der Anmeldung in Achteln, TA9 = 8·rach_timing + τ8 − Soll
 * (Soll −4/8 = NGM_TAU_SOLL). Das UE stellt in C3 den nächsten ganzen Abtastwert, (TA9 + 4) >> 3
 * (ngm_regel_ta_abtastwerte); die Zeitlage nach der Anmeldung ist damit TA9 − 4 − 8·TIMING_ADVANCE ∈ −8 … −1 Achtel,
 * gleich welchen Akzeptanzindex die Sync meldet (Rechenbeispiele C3-Naht §15 Nr. 6: rach_timing 14 mit τ8 +3 und 15 mit
 * −5 geben beide TA9 = 119 und TIMING_ADVANCE 15).
 * C4 (C4-Naht §2.6, §9, §10; Arbeitspaket C4.11; nur mit ngm_bs_cfg.fein, sonst gilt alles oben unverändert):
 *   RZ  ngm_regel_befehl8: Schritt s = round(Mittel − Soll) in Achteln (± 127) ab |Mittel − Soll| > NGM_TAU_TOTBAND und
 *       NGM_REGEL_MIN_N Messungen; über 12/8 (Sprung der Epoche, RZ5) sofort. C4e (ABWEICHUNG von C4-Naht §10 RZ5,
 *       Luftprobe 7): "sofort" heißt nicht mehr "nach einer Messung" – ngm_regel_messung8 hält eine Messung, die um mehr
 *       als NGM_REGEL_GROB vom Mittel (ohne Mittel: vom Soll) abliegt, zurück, bis eine Reihe solcher Messungen, die
 *       zueinander passen (± NGM_REGEL_GROB_PASST), von der ersten bis zur letzten NGM_REGEL_GROB_SF Unterrahmen
 *       überspannt (Zeit, nicht Anzahl: ein voller UL-Unterrahmen liefert mehrere Messungen, die Sondierung nur eine
 *       alle P Unterrahmen); dann beginnt das Mittel dort neu und RZ2/RZ5 stellen. Grund: die
 *       Synchronisation des UE greift für ein bis zwei Unterrahmen um einen oder zwei Abtastwerte daneben, das UE gleicht
 *       das selbst aus (ta_dl), und ein Schritt der BS aus einer solchen Messung wirkt erst, wenn das UL schon zurück
 *       ist (gemessen: Zeitvorhalt +31/8, danach 4 s kein richtiges UL-Paket). Der Zeitvorhalt bleibt in
 *       0 … 8·NGM_TA_MAX (der Schritt wird am Rand gekürzt). Sperre wie C1 NGM_REGEL_SPERRE Unterrahmen (FESTLEGUNG: die BS
 *       kennt den Sendezeitpunkt des Elements beim Befehl noch nicht; mit Wiederholung stellt ngm_bs.c die Sperre nach der
 *       Quittung über ngm_regel_wirksam nach).
 *   RP  ngm_pegel: UL-SNR mit Gewicht 1/4; Feld F je UL-Wort (Fehler e = Soll − Mittel: ≥ 3 → +3 dB, ≥ 1 → +1 dB,
 *       ≤ −1 → −1 dB; Werte und ein verworfener Versuch in ngm_regel.h); |e| > 6 dB → Element in 0,5 dB (± 16 dB). Ein Schritt verschiebt das Mittel sofort und sperrt die
 *       Messungen bis einschließlich UL n + 2. FESTLEGUNG: die BS führt d4 mit und befiehlt am Anschlag (0 bzw.
 *       NGM_PEGEL_MAX) keinen Schritt in diese Richtung – sonst liefe das Mittel einem wirkungslosen Befehl nach (RP4).
 *   RF  ngm_freq: UL-Ablage gemittelt über die Messungen seit dem letzten Befehl (gleichgewichtet bis 32, danach Gewicht
 *       1/32; C4g, vorher Gewicht 1/8); ab 64 Messungen (vorher 16) und |Mittel| > 30 Hz Schritt −round(Mittel)
 *       (± 511 Hz, Feldbreite s10), danach 16 Unterrahmen keine Messung und das Mittel beginnt neu.
 *   RG  ngm_regel_befehl8_g: wie ngm_regel_befehl8, Schritt aber auf −4 … +3 Achtel begrenzt (ein Platz im Format G; größere
 *       Fehler in mehreren Schritten, C4-Naht §10 RZ2). Die Sperre setzt der Aufrufer über ngm_regel_wirksam (UL n + 2).
 */
#include "ngm_regel.h"

#include <math.h>

void ngm_regel_init(ngm_zeitlage *z, int ta8)
{
    z->gueltig = 0;
    z->mittel = 0.0;
    z->n = 0;
    z->sperre_bis = 0;
    z->ta8 = ta8;
    z->befehle = 0;
    z->kand = 0;
    z->kand_n = 0;
    z->kand_sfz = 0;
}

void ngm_regel_messung(ngm_zeitlage *z, uint32_t sfz, int tau8)
{
    if (z->befehle && (int32_t)(sfz - z->sperre_bis) < 0) return;
    if (!z->gueltig) {
        z->mittel = (double)tau8;
        z->gueltig = 1;
    } else {
        z->mittel += ((double)tau8 - z->mittel) * 0.25;
    }
    z->n++;
}

int ngm_regel_befehl(ngm_zeitlage *z, uint32_t sfz)
{
    if (!z->gueltig || z->n < NGM_REGEL_MIN_N) return 0;
    int schritt = 0;
    if (z->mittel > (double)NGM_TAU_FENSTER_HI) schritt = 8;
    else if (z->mittel < (double)NGM_TAU_FENSTER_LO) schritt = -8;
    if (!schritt) return 0;
    int neu = z->ta8 + schritt;
    if (neu < 0 || neu > NGM_TA_MAX * 8) return 0;
    z->ta8 = neu;
    z->mittel -= (double)schritt;
    z->n = 0;
    z->sperre_bis = sfz + NGM_REGEL_SPERRE;
    z->befehle++;
    return schritt;
}

void ngm_regel_warten(ngm_zeitlage *z)
{
    z->gueltig = 0;                                         /* das Mittel beginnt mit der nächsten Messung neu */
    z->n = 0;
    z->kand_n = 0;
}

int ngm_regel_ta_abtastwerte(int ta8)
{
    int t = (ta8 >= 0) ? (ta8 + 4) / 8 : 0;
    if (t > NGM_TA_MAX) t = NGM_TA_MAX;
    return t;
}

int ngm_ta9(int rach_timing, int tau8)
{
    int ta9 = 8 * rach_timing + tau8 - NGM_TAU_SOLL;       /* C3-Naht §2.5: L8 − Soll */
    if (ta9 < 0 || ta9 > 8 * NGM_TA_MAX) return -1;
    return ta9;
}

/* ------------------------------------------------------------------------------------------------ C4: Zeitlage in 1/8 */
void ngm_regel_wirksam(ngm_zeitlage *z, uint32_t sfz_ab)
{
    z->sperre_bis = sfz_ab + 1u;
}

/* C4e (Kopf RZ): Messung für die Regel in 1/8 – einzelne weit abliegende Werte gehen nicht ins Mittel */
void ngm_regel_messung8(ngm_zeitlage *z, uint32_t sfz, int tau8)
{
    if (z->befehle && (int32_t)(sfz - z->sperre_bis) < 0) return;
    const double bezug = z->gueltig ? z->mittel : (double)NGM_TAU_SOLL;
    if (fabs((double)tau8 - bezug) > (double)NGM_REGEL_GROB) {
        const int d = tau8 - z->kand;
        if (!z->kand_n || d > NGM_REGEL_GROB_PASST || d < -NGM_REGEL_GROB_PASST) {
            z->kand_n = 0;                                  /* neue Reihe */
            z->kand_sfz = sfz;
        }
        z->kand_n++;
        z->kand = tau8;
        if ((int32_t)(sfz - z->kand_sfz) < NGM_REGEL_GROB_SF) return;   /* noch nicht bestätigt: die Messung zählt nicht */
        z->gueltig = 0;                                     /* Sprung der Epoche: das Mittel beginnt hier neu */
    }
    z->kand_n = 0;
    ngm_regel_messung(z, sfz, tau8);
}

/* RZ2, RZ5 mit den Grenzen des Wegs: Nachführungs-Element ±127, Format G −4 … +3 (C4b, RG) */
static int befehl8_grenzen(ngm_zeitlage *z, uint32_t sfz, long lo, long hi)
{
    if (!z->gueltig || z->n == 0u) return 0;
    double e = z->mittel - (double)NGM_TAU_SOLL;
    int grob = fabs(e) > 12.0;                              /* RZ5: Sprung der Epoche, sofort */
    if (!grob && (z->n < NGM_REGEL_MIN_N || fabs(e) <= (double)NGM_TAU_TOTBAND)) return 0;
    long s = lround(e);
    if (s > hi) s = hi;
    if (s < lo) s = lo;
    int neu = z->ta8 + (int)s;
    if (neu < 0) neu = 0;
    if (neu > NGM_TA_MAX * 8) neu = NGM_TA_MAX * 8;
    int schritt = neu - z->ta8;
    if (!schritt) return 0;
    z->ta8 = neu;
    z->mittel -= (double)schritt;
    z->n = 0;
    z->kand_n = 0;
    z->sperre_bis = sfz + NGM_REGEL_SPERRE;
    z->befehle++;
    return schritt;
}

int ngm_regel_befehl8(ngm_zeitlage *z, uint32_t sfz)
{
    return befehl8_grenzen(z, sfz, -127, 127);
}

int ngm_regel_befehl8_g(ngm_zeitlage *z, uint32_t sfz)
{
    return befehl8_grenzen(z, sfz, -4, 3);
}

/* ------------------------------------------------------------------------------------------------ C4: Leistung */
void ngm_pegel_init(ngm_pegel *p, double soll_db, int daempfung4)
{
    p->gueltig = 0;
    p->mittel = 0.0;
    p->soll = soll_db;
    p->n = 0;
    p->sperre_bis = 0;
    p->daempfung4 = daempfung4 < 0 ? 0 : (daempfung4 > NGM_PEGEL_MAX ? NGM_PEGEL_MAX : daempfung4);
    p->befehle = 0;
}

void ngm_pegel_messung(ngm_pegel *p, uint32_t sfz, double snr_db)
{
    if (isnan(snr_db)) return;
    if (p->befehle && (int32_t)(sfz - p->sperre_bis) < 0) return;
    p->mittel = p->gueltig ? p->mittel + (snr_db - p->mittel) * NGM_PEGEL_GEWICHT : snr_db;
    p->gueltig = 1;
    p->n++;
}

/* schritt4 in 0,25 dB, positiv = lauter (d4 kleiner); am Anschlag gekürzt */
void ngm_pegel_wirksam(ngm_pegel *p, uint32_t sfz_ab, int schritt4)
{
    int neu = p->daempfung4 - schritt4;
    if (neu < 0) neu = 0;
    if (neu > NGM_PEGEL_MAX) neu = NGM_PEGEL_MAX;
    p->mittel += 0.25 * (double)(p->daempfung4 - neu);
    p->daempfung4 = neu;
    p->sperre_bis = sfz_ab + 1u;
    p->befehle++;
}

int ngm_tpc_db(unsigned tpc)
{
    static const int db[4] = { -1, 0, 1, 3 };
    return db[tpc & 3u];
}

unsigned ngm_pegel_tpc(ngm_pegel *p, uint32_t sfz)
{
    if (!p->gueltig || p->soll <= 0.0) return 1u;
    double e = p->soll - p->mittel;
    unsigned kode = (e >= 3.0) ? 3u : ((e >= NGM_PEGEL_AUF_DB) ? 2u : ((e <= -NGM_PEGEL_AB_DB) ? 0u : 1u));
    if (kode == 1u) return 1u;
    if (kode >= 2u && p->daempfung4 == 0) return 1u;        /* am Anschlag "laut": kein Schritt (Kopf) */
    if (kode == 0u && p->daempfung4 >= NGM_PEGEL_MAX) return 1u;
    ngm_pegel_wirksam(p, sfz + NGM_STELL_VORLAUF_SF, 4 * ngm_tpc_db(kode));
    return kode;
}

int ngm_pegel_element(ngm_pegel *p, uint32_t sfz)
{
    if (!p->gueltig || p->soll <= 0.0) return 0;
    double e = p->soll - p->mittel;
    if (fabs(e) <= 6.0) return 0;
    long h = lround(2.0 * e);                               /* 0,5 dB, positiv = lauter */
    if (h > 31) h = 31;
    if (h < -32) h = -32;
    int neu = p->daempfung4 - 2 * (int)h;
    if (neu < 0) neu = 0;
    if (neu > NGM_PEGEL_MAX) neu = NGM_PEGEL_MAX;
    int halb = (p->daempfung4 - neu) / 2;
    if (!halb) return 0;
    ngm_pegel_wirksam(p, sfz + NGM_REGEL_SPERRE - 1u, 2 * halb);
    return halb;
}

unsigned ngm_anfang_daempfung(double snr_ra_db, double soll_db, unsigned anfrage_db)
{
    const long max = NGM_PEGEL_MAX / 4;
    if (soll_db <= 0.0) return 0u;
    if (isnan(snr_ra_db)) return anfrage_db > (unsigned)max ? (unsigned)max : anfrage_db;   /* erkannt: Leistung halten */
    long d = lround(snr_ra_db - soll_db) + (long)anfrage_db;
    return d < 0 ? 0u : (d > max ? (unsigned)max : (unsigned)d);
}

/* ------------------------------------------------------------------------------------------------ C4: Frequenz */
/* C4g (ABWEICHUNG von C4-Naht §10 RF; Gerät 2026-11-30, ng/funk/c4_2026-11-30/pendel_bs.txt): die Ablage je UL-Paket
 * streut am Gerät um ± 60 Hz (Schätzung ohne Kontext), und die Regel mit Gewicht 1/8 ab 16 Messungen stellte bei einer
 * wahren Ablage von 10 … 20 Hz, sobald das Rauschen das Mittel über 30 Hz hob – mit dem vollen verrauschten Mittel. Der
 * Schritt überkorrigierte, und die BS pendelte jede Sekunde um ± 31 Hz; jeder Schritt kostet das UE einen Stellvorgang am
 * Sende-LO (ein bis zwei falsche UL-Schlitze). Jetzt: Mittel über die Messungen seit dem letzten Befehl, gleichgewichtet
 * bis NGM_FREQ_FENSTER, danach Gewicht 1/NGM_FREQ_FENSTER; ein Befehl erst ab NGM_FREQ_MIN_N Messungen. Mit 30 Hz
 * Streuung je Paket streut das Mittel dann um 4 Hz. */
void ngm_freq_messung(ngm_freq *f, uint32_t sfz, double cfo_hz)
{
    if (isnan(cfo_hz)) return;
    if (f->befehle && (int32_t)(sfz - f->sperre_bis) < 0) return;
    const double g = f->n < NGM_FREQ_FENSTER ? 1.0 / (double)(f->n + 1u) : 1.0 / (double)NGM_FREQ_FENSTER;
    f->mittel = (f->gueltig && f->n) ? f->mittel + (cfo_hz - f->mittel) * g : cfo_hz;
    f->gueltig = 1;
    f->n++;
}

int ngm_freq_befehl(ngm_freq *f, uint32_t sfz)
{
    if (!f->gueltig || f->n < NGM_FREQ_MIN_N || fabs(f->mittel) <= 30.0) return 0;
    long s = -lround(f->mittel);
    if (s > 511) s = 511;
    if (s < -512) s = -512;
    f->mittel += (double)s;
    f->n = 0;
    f->sperre_bis = sfz + 16u;
    f->befehle++;
    return (int)s;
}
