/* ngm_harq.c - HARQ-Buchführung (PE:122-137, Plan §4 ngm_harq.c, §2.2; C2-Naht ng/fpga/c2_naht.md §10 H1 – H5, H12)
 *
 * C1 (ngm_bs_cfg.harq_en = 0) sendet jede Sendung neu (keine Quittung, Plan §5 C1): ein Prozess wird belegt (NDI
 * umgeschaltet, rv 0, eine Sendung) und nach dem Senden gleich wieder frei (ngm_harq_neu, ngm_harq_fertig).
 * Pufferplätze der BS (Plan §2.2): 8 Plätze für die UL-Schlitze eines Umlaufs. In C1 belegt jeder geplante UL-Schlitz
 * einen Platz bis zu seinem Paket; ein Platz, dessen Paket beim Planen von K + 2 nicht da ist, verfällt (Festlegung: das
 * letzte Paket eines UL-Unterrahmens K kommt bei DL K+1/37, der Plan K+2 entsteht bei DL K+1/50). Damit sind höchstens
 * die Plätze der Pläne K+1 und K+2 belegt = 8.
 *
 * C2 (harq_en = 1) – ein Prozess der BS läuft durch die Zustände
 *   frei ─ ngm_harq_start (neuer Block: NDI umschalten, H2) ─▶ wartet ─ Quittung/Prüfsumme richtig ─▶ frei
 *                                                              wartet ─ ohne Erfolg ─▶ fällig ─ ngm_harq_nochmal ─▶ wartet
 *                                                              fällig/wartet ─ Abbruch (H5) ─▶ frei
 * n_s zählt die Sendungen "mit Nachweis" ohne Erfolg (H4); nach NGM_HARQ_SEND_MAX = 4 davon oder mehr als
 * NGM_HARQ_FRIST_SF = 12 Unterrahmen nach der Erstsendung (ngm_harq_frist, geprüft vom Aufrufer vor jedem Plan) wird
 * abgebrochen. Ein Wort belegt für die Schlitze seiner Maske aufsteigend die Prozesse s, s + 1, … (mod 8); ngm_harq_lauf
 * wählt s so, dass jeder Prozess frei ist oder eine fällige Wiederholung derselben Stufe trägt (H1). Festlegungen:
 *   - Unter den möglichen Läufen gewinnt der mit den meisten fälligen Wiederholungen, dann der ohne den Prozess 7 (nur
 *     DL: ein Schlitz der Rundsendung belegt am UE den Pufferplatz 7, H1), dann der, der dem zuletzt vergebenen Prozess
 *     am nächsten folgt (so werden die Prozesse reihum frei und bleiben zusammenhängend).
 *   - RV-Folge nach der Messung C2.1 (C2-Naht H4, ng/sim/ergebnis/harq_fest.txt §4.2; C2 Teil 2): die RV eines Worts nur
 *     aus Wiederholungen ist NGM_RV_FOLGE[pos] seines ersten Blocks (ngm_harq_rv_idx); ein Wort mit einem neuen Block
 *     trägt den RV-Index 0 (Aufrufer, ngm_plan.c). pos = Zahl der verschiedenen RV, die der Empfänger nachweislich hat:
 *     0 bei der Erstsendung und nach jedem Neuanfang des Pufferplatzes (ngm_bs.c, H12); nach einer Sendung mit
 *     Nachweis, deren Wort den Index NGM_RV_FOLGE[pos] trug (der Planer legt ihn in rv_idx ab), pos + 1 (höchstens 3);
 *     ohne Nachweis und nach rv 0 im gemischten Wort bei pos ≥ 1 bleibt pos. Bis C2.7 zählte hier n_s – dann folgte
 *     auf eine Wiederholung im gemischten Wort (rv 0, 0) rv 3 statt rv 2, gemessen 0,45 … 3,16 dB schlechter.
 * Pufferplätze in C2 (H12): ein UL-Block hält seinen Platz von der Erstsendung bis zum richtigen Paket oder Abbruch
 * (ngm_harq.platz, platz_da); ngm_harq_plaetze_verfallen wird dann nicht gerufen.
 * Das UE führt für den UL dieselbe Struktur, benutzt aber nur ndi, bekannt, stufe, len, block, blk_id (H3, ngm_ue.c).
 * C3.11 (Luftprobe 3, Befund 6; nur mit ngm_bs_cfg.ul_leer_max): die BS zählt je UL-Block die Sendungen ohne Signal
 * (n_leer) und die Unterrahmen, um die sie die Frist H5 verlängern (leer_sf); beide setzt ngm_harq_start auf 0, die
 * Regel steht im Kopf von ngm_bs.c. ngm_harq_frist selbst bleibt, wie sie ist – der Aufrufer zieht leer_sf vom Ziel ab.
 */
#include "ngm_harq.h"
#include "ngm_tafeln.h"

#include <string.h>

void ngm_harq_init(ngm_harq_satz *h)
{
    memset(h, 0, sizeof *h);                                /* alle Prozesse frei, NDI 0, unbekannt (H2) */
}

static void ablegen(ngm_harq *p, uint32_t sfz, unsigned stufe, const uint8_t *blk, unsigned len)
{
    p->zustand = NGM_HZ_WARTET;
    p->rv_idx = 0;                                          /* ein neuer Block geht immer mit RV-Index 0 (H4) */
    p->pos = 0;
    p->stufe = (uint8_t)stufe;
    p->versuche = 1;
    p->sfz = sfz;
    if (len > NGM_BLOCK_MAX) len = NGM_BLOCK_MAX;
    p->len = (uint16_t)len;
    if (blk && len) memcpy(p->block, blk, len);
}

int ngm_harq_neu(ngm_harq_satz *h, uint32_t sfz, unsigned stufe, const uint8_t *blk, unsigned len)
{
    for (unsigned i = 0; i < NGM_HARQ_N; i++) {
        unsigned p = (h->naechster + i) % NGM_HARQ_N;
        if (h->p[p].zustand) continue;
        h->p[p].ndi ^= 1u;
        ablegen(&h->p[p], sfz, stufe, blk, len);
        h->naechster = (uint8_t)((p + 1u) % NGM_HARQ_N);
        h->neu++;
        return (int)p;
    }
    return -1;
}

void ngm_harq_belegen(ngm_harq_satz *h, unsigned p, unsigned ndi, uint32_t sfz, unsigned stufe, const uint8_t *blk,
                      unsigned len)
{
    p %= NGM_HARQ_N;
    h->p[p].ndi = (uint8_t)(ndi & 1u);
    ablegen(&h->p[p], sfz, stufe, blk, len);
    h->neu++;
}

unsigned ngm_harq_ndi(const ngm_harq_satz *h, unsigned p)
{
    return h->p[p % NGM_HARQ_N].ndi;
}

void ngm_harq_fertig(ngm_harq_satz *h, unsigned p)
{
    h->p[p % NGM_HARQ_N].zustand = NGM_HZ_FREI;
}

unsigned ngm_harq_offen(const ngm_harq_satz *h)
{
    unsigned n = 0;
    for (unsigned i = 0; i < NGM_HARQ_N; i++) n += h->p[i].zustand ? 1u : 0u;
    return n;
}

/* ------------------------------------------------------------------------------------------------ ab C2 */
int ngm_harq_lauf(const ngm_harq_satz *h, unsigned laenge, int pflicht, unsigned stufe, int gemischt, int p7_zuletzt)
{
    int beste = -1, wert_b = -100000;
    if (laenge < 1u || laenge > NGM_HARQ_N) return -1;
    for (unsigned s = 0; s < NGM_HARQ_N; s++) {
        unsigned wdh = 0, frei = 0;
        int ok = 1, hat = (pflicht < 0) ? 1 : 0, p7 = 0;
        for (unsigned i = 0; i < laenge; i++) {
            unsigned p = (s + i) % NGM_HARQ_N;
            const ngm_harq *q = &h->p[p];
            if (q->zustand == NGM_HZ_FREI) frei++;
            else if (q->zustand == NGM_HZ_FAELLIG && q->stufe == stufe && pflicht >= 0) wdh++;
            else ok = 0;
            if ((int)p == pflicht) hat = 1;
            if (p == NGM_PROZESS_RUND) p7 = 1;
        }
        if (!ok || !hat) continue;
        if (pflicht >= 0 && !gemischt && frei) continue;    /* eigenes Wort: nur Wiederholungen (über NGM_GEMISCHT_MAX_STUFE) */
        int wert = (int)wdh * 100 - ((p7 && p7_zuletzt) ? 10 : 0) -
                   (int)((s + NGM_HARQ_N - (unsigned)h->naechster % NGM_HARQ_N) % NGM_HARQ_N);
        if (wert > wert_b) {
            wert_b = wert;
            beste = (int)s;
        }
    }
    return beste;
}

unsigned ngm_harq_lauf_max(const ngm_harq_satz *h, unsigned hoechstens, int pflicht, unsigned stufe, int gemischt,
                           int p7_zuletzt)
{
    if (hoechstens > NGM_HARQ_N) hoechstens = NGM_HARQ_N;
    for (unsigned l = hoechstens; l >= 1u; l--)
        if (ngm_harq_lauf(h, l, pflicht, stufe, gemischt, p7_zuletzt) >= 0) return l;
    return 0u;
}

int ngm_harq_faellig(const ngm_harq_satz *h)
{
    int beste = -1;
    for (unsigned p = 0; p < NGM_HARQ_N; p++) {
        if (h->p[p].zustand != NGM_HZ_FAELLIG) continue;
        if (beste < 0 || (int32_t)(h->p[p].sfz_erst - h->p[beste].sfz_erst) < 0) beste = (int)p;
    }
    return beste;
}

unsigned ngm_harq_faellige(const ngm_harq_satz *h, unsigned stufe)
{
    unsigned n = 0;
    for (unsigned p = 0; p < NGM_HARQ_N; p++)
        if (h->p[p].zustand == NGM_HZ_FAELLIG && h->p[p].stufe == stufe) n++;
    return n;
}

void ngm_harq_start(ngm_harq_satz *h, unsigned p, uint32_t sfz, unsigned stufe, const uint8_t *blk, unsigned len,
                    uint32_t blk_id)
{
    ngm_harq *q;
    p %= NGM_HARQ_N;
    q = &h->p[p];
    q->ndi = (uint8_t)(q->ndi ^ 1u);                        /* H2: ein neuer Block schaltet das NDI um */
    ablegen(q, sfz, stufe, blk, len);
    q->n_s = 0;
    q->schlitz = 0;
    q->q_symbol = NGM_TON_T2;
    q->qart = q->qart2 = NGM_QART_AUS;
    q->beide = 0;
    q->gezaehlt = 0;
    q->vorab = 0;
    q->spaet = 0;
    q->platz_da = 0;
    q->platz_neu = 0;
    q->signal = 0;
    q->sfz_erst = sfz;
    q->sfz_signal = sfz;
    q->q_sfz = sfz;
    q->blk_id = blk_id;
    q->n_leer = 0;                                          /* C3 (ngm_bs_cfg.ul_leer_max): Sendungen ohne Signal */
    q->leer_sf = 0;
    h->naechster = (uint8_t)((p + 1u) % NGM_HARQ_N);
    h->neu++;
}

void ngm_harq_nochmal(ngm_harq_satz *h, unsigned p, uint32_t sfz)
{
    ngm_harq *q = &h->p[p % NGM_HARQ_N];
    if (q->versuche < 255u) q->versuche++;
    q->sfz = sfz;
    q->zustand = NGM_HZ_WARTET;
    q->vorab = 0;
    q->spaet = 0;
    h->wiederholt++;
}

void ngm_harq_erfolg(ngm_harq_satz *h, unsigned p)
{
    ngm_harq *q = &h->p[p % NGM_HARQ_N];
    if (q->zustand == NGM_HZ_FREI) return;
    q->zustand = NGM_HZ_FREI;
    h->zugestellt++;
}

int ngm_harq_fehlschlag(ngm_harq_satz *h, unsigned p, int nachweis, int wiederholbar)
{
    ngm_harq *q = &h->p[p % NGM_HARQ_N];
    if (q->zustand == NGM_HZ_FREI) return 0;
    if (nachweis) {
        if (q->n_s < 255u) q->n_s++;
        /* H4 (C2.1): der Empfänger hat eine RV mehr, wenn die Sendung den Index der Folge trug; rv 0 im gemischten
         * Wort bei pos ≥ 1 lässt pos stehen */
        if (q->pos < NGM_HARQ_SEND_MAX - 1u && q->rv_idx == NGM_RV_FOLGE[q->pos]) q->pos++;
    }
    if (!wiederholbar || q->n_s >= NGM_HARQ_SEND_MAX) {     /* H5: vier Sendungen mit Nachweis ohne Erfolg */
        q->zustand = NGM_HZ_FREI;
        h->abgebrochen++;
        return 1;
    }
    q->zustand = NGM_HZ_FAELLIG;
    return 0;
}

int ngm_harq_frist(const ngm_harq *q, uint32_t sfz_ziel)
{
    return (int32_t)(sfz_ziel - q->sfz_erst) > (int32_t)NGM_HARQ_FRIST_SF;
}

void ngm_harq_abbrechen(ngm_harq_satz *h, unsigned p)
{
    ngm_harq *q = &h->p[p % NGM_HARQ_N];
    if (q->zustand == NGM_HZ_FREI) return;
    q->zustand = NGM_HZ_FREI;
    h->abgebrochen++;
}

unsigned ngm_harq_rv_idx(const ngm_harq *q)
{
    unsigned n = q->pos;                                    /* H4 (C2.1): nach pos, nicht nach n_s */
    if (n >= NGM_HARQ_SEND_MAX) n = NGM_HARQ_SEND_MAX - 1u;
    return NGM_RV_FOLGE[n];
}

/* ------------------------------------------------------------------------------------------------ Pufferplätze */
void ngm_harq_plaetze_init(ngm_harq_plaetze *pl)
{
    memset(pl, 0, sizeof *pl);
}

int ngm_harq_platz_vergeben(ngm_harq_plaetze *pl, uint32_t sfz)
{
    for (unsigned i = 0; i < NGM_HARQ_PLAETZE; i++) {
        unsigned k = (pl->naechster + i) % NGM_HARQ_PLAETZE;
        if (pl->belegt[k]) continue;
        pl->belegt[k] = 1;
        pl->sfz[k] = sfz;
        pl->naechster = (uint8_t)((k + 1u) % NGM_HARQ_PLAETZE);
        pl->zahl++;
        if (pl->zahl > pl->max) pl->max = pl->zahl;
        pl->vergeben++;
        return (int)k;
    }
    pl->voll++;
    return -1;
}

void ngm_harq_platz_frei(ngm_harq_plaetze *pl, unsigned platz)
{
    if (platz >= NGM_HARQ_PLAETZE || !pl->belegt[platz]) return;
    pl->belegt[platz] = 0;
    pl->zahl--;
    pl->frei++;
}

void ngm_harq_plaetze_verfallen(ngm_harq_plaetze *pl, uint32_t sfz_jetzt)
{
    for (unsigned k = 0; k < NGM_HARQ_PLAETZE; k++)
        if (pl->belegt[k] && (int32_t)(sfz_jetzt - pl->sfz[k]) >= 2) {
            pl->belegt[k] = 0;
            pl->zahl--;
            pl->verfallen++;
        }
}
