/* tap_ersatz.c - TAP-Ersatz und Rahmenbuch des Prüfstands ng/tb/mac_sim
 *
 * Strömungen: f = i DL (Netz → UE i), f = n + i UL (UE i → Netz), f = 2n Rundsendung (Netz → alle).
 * Rahmen (Ethernet, n = 22 … 1514 Byte): [0..5] Ziel, [6..11] Quelle (UE i: 02:00:00:00:00:i+1, Netz:
 * 02:00:00:00:01:00, Rundsendung ff:ff:ff:ff:ff:ff), [12..13] 0x88B5, [14..15] f, [16..19] Rahmennummer seq, [20..21]
 * Länge, ab Byte 22 Zählmuster (seq·7 + i) mod 256. Marke an die MAC: tag = f·2^20 + seq.
 * Rahmenbuch: die MAC meldet über die Spur je Segment (Block, Rahmen, Ende) bzw. "aus der Schlange verworfen"; der
 * PHY-Ersatz meldet je Block, ob er beim richtigen Empfänger mit richtiger Prüfsumme ankam (te_blk). Die Blöcke einer
 * Strömung kommen in Sendereihenfolge; ein Rahmen belegt die Blöcke erst … letzt seiner Strömung.
 * Abrechnung je Rahmen (te_auswerten):
 *   abgewiesen / aus der Schlange verworfen / nie ganz gesendet → darf nicht ankommen
 *   ganz gesendet, ein Block verloren → darf nicht ankommen (verloren)
 *   ganz gesendet, alle Blöcke gut → muss genau einmal ankommen (sonst "fehlt")
 *   ganz gesendet, ein Block noch unterwegs (Laufende) → unterwegs, nicht bewertet (main.c läuft aus, bis nichts mehr
 *     unterwegs ist, und prüft dann "unterwegs = 0")
 *   ganz gesendet, ein Block der Rundsendung (Ziel war der BS unbekannt) → über die Rundsendung, nicht bewertet
 * Bei der Ankunft: Inhalt und Länge, Ziel und Quelle, Reihenfolge (Nummer steigt), keine Doppel.
 * Rundsendungen werden je UE nur auf Inhalt, Reihenfolge und Doppel geprüft (kein HARQ, Empfang nach bestem Bemühen).
 *
 * C2 (Wiederholung): ein Block, den sein Sender hält, kann mehrmals gesendet werden; er trägt immer die Kennung seiner
 * Erstsendung. Der PHY-Ersatz meldet "gut", sobald eine Sendung beim richtigen Empfänger richtig ankam, und lässt ihn
 * sonst offen. Das Ende meldet die MAC über die Spur (tag = NGM_TAG_BLK_ZUGESTELLT / NGM_TAG_BLK_ABGEBROCHEN): ist der
 * Block dann noch offen, ist er verloren – "zugestellt, aber nie angekommen" ist eine falsche Quittung (gezählt in
 * ende[Richtung][TE_ZU_OFFEN]). Ein abgebrochener, nie angekommener Block ist "aufgegeben" (zählt als verloren); kommt
 * eine Sendung, die beim Abbruch schon unterwegs war, doch noch richtig an (BS neu gestartet, Nutzer entfernt, UE neu
 * angemeldet), gilt er als gut. Jeder Block darf genau ein Ende haben (ende_doppelt). Die Abrechnung der Rahmen bleibt:
 * alle Blöcke gut → muss ankommen, genau einmal und in Reihenfolge; ein Block verloren → darf nicht ankommen.
 * Laufzeit (für die Anforderung per Ton): te_messen(t) vor te_rahmen_bauen merkt die Ankunft am Sender; beim Empfang
 * zählt jetzt_sym − t (jetzt_sym setzt der PHY-Ersatz auf das Ende des Schlitzes, PE:180).
 */
#include "tap_ersatz.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TE_KOPF 22u

static void fehler(te_welt *w, const char *text, int f, uint32_t seq)
{
    if (!w->erster_fehler[0])
        snprintf(w->erster_fehler, sizeof w->erster_fehler, "%s (Strömung %d, Rahmen %u)", text, f, (unsigned)seq);
}

int te_init(te_welt *w, int n_ue, uint32_t sfz_max)
{
    memset(w, 0, sizeof *w);
    w->n_ue = n_ue;
    w->f = calloc((size_t)(2 * n_ue + 1), sizeof *w->f);
    w->blk_kap = ((size_t)sfz_max + 16u) * 8u;
    w->blk_status = calloc(w->blk_kap, 1);
    w->blk_ende = calloc(w->blk_kap, 1);
    w->rund_letzte = calloc((size_t)n_ue, sizeof *w->rund_letzte);
    w->rund_an = calloc((size_t)n_ue, sizeof *w->rund_an);
    if (!w->f || !w->blk_status || !w->blk_ende || !w->rund_letzte || !w->rund_an) return -1;
    for (int f = 0; f < 2 * n_ue + 1; f++) {
        te_fluss *fl = &w->f[f];
        fl->art = (f < n_ue) ? TE_DL : (f < 2 * n_ue ? TE_UL : TE_RUND);
        fl->ue = (f < 2 * n_ue) ? f % n_ue : -1;
        fl->letzte_empf = -1;
    }
    for (int i = 0; i < n_ue; i++) w->rund_letzte[i] = -1;
    return 0;
}

void te_frei(te_welt *w)
{
    if (w->f)
        for (int f = 0; f < 2 * w->n_ue + 1; f++) {
            free(w->f[f].r);
            free(w->f[f].blk);
            free(w->f[f].blk_von);
            free(w->f[f].blk_bis);
        }
    free(w->f);
    free(w->blk_status);
    free(w->blk_ende);
    free(w->rund_letzte);
    free(w->rund_an);
    memset(w, 0, sizeof *w);
}

void te_mac_ue(int ue, uint8_t mac[6])
{
    mac[0] = 0x02;
    mac[1] = mac[2] = mac[3] = mac[4] = 0;
    mac[5] = (uint8_t)(ue + 1);
}

void te_mac_netz(uint8_t mac[6])
{
    mac[0] = 0x02;
    mac[1] = mac[2] = mac[3] = 0;
    mac[4] = 0x01;
    mac[5] = 0;
}

static void platz_rahmen(te_fluss *fl, uint32_t seq)
{
    if (seq < fl->kap) return;
    size_t neu = fl->kap ? 2u * fl->kap : 1024u;
    while (neu <= seq) neu *= 2u;
    te_rahmen *r = realloc(fl->r, neu * sizeof *r);
    if (!r) {
        fprintf(stderr, "tap_ersatz: kein Speicher\n");
        exit(2);
    }
    memset(r + fl->kap, 0, (neu - fl->kap) * sizeof *r);
    fl->r = r;
    fl->kap = neu;
}

static void platz_blk(te_fluss *fl)
{
    if (fl->nb < fl->kapb) return;
    size_t neu = fl->kapb ? 2u * fl->kapb : 1024u;
    uint32_t *b = realloc(fl->blk, neu * sizeof *b);
    uint32_t *v = b ? realloc(fl->blk_von, neu * sizeof *v) : NULL;
    uint32_t *z = v ? realloc(fl->blk_bis, neu * sizeof *z) : NULL;
    if (b) fl->blk = b;                                     /* was schon umgezogen ist, bleibt gültig */
    if (v) fl->blk_von = v;
    if (!z) {
        fprintf(stderr, "tap_ersatz: kein Speicher\n");
        exit(2);
    }
    fl->blk_bis = z;
    fl->kapb = neu;
}

uint32_t te_rahmen_bauen(te_welt *w, int f, unsigned n, uint8_t *d)
{
    te_fluss *fl = &w->f[f];
    uint32_t seq = fl->seq++;
    uint8_t ziel[6], quelle[6];
    platz_rahmen(fl, seq);
    fl->r[seq].erst = fl->r[seq].letzt = -1;
    fl->r[seq].zustand = 0;
    fl->r[seq].empfangen = 0;
    fl->r[seq].messen = w->t_ein_da ? 1u : 0u;              /* C2: Laufzeit messen (te_messen) */
    fl->r[seq].t_ein = w->t_ein;
    w->t_ein_da = 0;
    if (n < TE_KOPF) n = TE_KOPF;
    if (fl->art == TE_DL) {
        te_mac_ue(fl->ue, ziel);
        te_mac_netz(quelle);
    } else if (fl->art == TE_UL) {
        te_mac_netz(ziel);
        te_mac_ue(fl->ue, quelle);
    } else {
        memset(ziel, 0xFF, 6);
        te_mac_netz(quelle);
    }
    memcpy(d, ziel, 6);
    memcpy(d + 6, quelle, 6);
    d[12] = 0x88;
    d[13] = 0xB5;
    d[14] = (uint8_t)((unsigned)f >> 8);
    d[15] = (uint8_t)f;
    d[16] = (uint8_t)(seq >> 24);
    d[17] = (uint8_t)(seq >> 16);
    d[18] = (uint8_t)(seq >> 8);
    d[19] = (uint8_t)seq;
    d[20] = (uint8_t)(n >> 8);
    d[21] = (uint8_t)n;
    for (unsigned i = TE_KOPF; i < n; i++) d[i] = (uint8_t)(seq * 7u + i);
    fl->gesendet++;
    return ((uint32_t)f << 20) | (seq & 0xFFFFFu);
}

static te_rahmen *rahmen_von(te_welt *w, uint32_t tag, te_fluss **flp)
{
    unsigned f = tag >> 20;
    uint32_t seq = tag & 0xFFFFFu;
    if (f >= (unsigned)(2 * w->n_ue + 1) || seq >= w->f[f].seq) return NULL;
    *flp = &w->f[f];
    return &w->f[f].r[seq];
}

void te_rahmen_abgewiesen(te_welt *w, uint32_t tag)
{
    te_fluss *fl = NULL;
    te_rahmen *r = rahmen_von(w, tag, &fl);
    if (!r) return;
    r->zustand = 3;
    fl->abgewiesen++;
}

/* C2: Ende eines gehaltenen Blocks (Kopf) */
static void blk_ende(te_welt *w, uint32_t blk_id, int zugestellt)
{
    unsigned r = (blk_id >> 2) & 1u;                        /* NGM_BLK_ID: Bit 2 = Richtung */
    if (blk_id >= w->blk_kap) return;
    if (w->blk_ende[blk_id]) {
        w->ende_doppelt++;
        fehler(w, "zweites Ende für denselben Block", (int)r, blk_id);
        return;
    }
    w->blk_ende[blk_id] = 1;
    if (w->blk_status[blk_id] == TE_BLK_GUT) {
        w->ende[r][zugestellt ? TE_ZU_GUT : TE_AB_GUT]++;
    } else if (w->blk_status[blk_id] == TE_BLK_OFFEN) {
        w->blk_status[blk_id] = zugestellt ? TE_BLK_VERLOREN : TE_BLK_AUFGEGEBEN;
        w->ende[r][zugestellt ? TE_ZU_OFFEN : TE_AB_OFFEN]++;
    } else {
        w->ende[r][TE_ENDE_SONST]++;
    }
}

void te_spur(void *arg, uint32_t blk_id, uint32_t tag, int ende)
{
    te_welt *w = arg;
    te_fluss *fl = NULL;
    if (tag == NGM_TAG_BLK_ZUGESTELLT || tag == NGM_TAG_BLK_ABGEBROCHEN) {
        blk_ende(w, blk_id, tag == NGM_TAG_BLK_ZUGESTELLT);
        return;
    }
    te_rahmen *r = rahmen_von(w, tag, &fl);
    if (!r) {
        w->inhalt++;
        fehler(w, "Spur mit unbekannter Marke", (int)(tag >> 20), tag & 0xFFFFFu);
        return;
    }
    if (blk_id == NGM_BLK_VERWORFEN) {
        if (r->zustand != 1) r->zustand = 2;
        return;
    }
    uint32_t seq = tag & 0xFFFFFu;
    if (!fl->blk_gueltig || fl->letzter_blk != blk_id) {
        platz_blk(fl);
        fl->blk_von[fl->nb] = fl->blk_bis[fl->nb] = seq;
        fl->blk[fl->nb++] = blk_id;
        fl->letzter_blk = blk_id;
        fl->blk_gueltig = 1;
    }
    int32_t idx = (int32_t)fl->nb - 1;
    if (seq < fl->blk_von[idx]) fl->blk_von[idx] = seq;     /* C3.13: welche Rahmen der Block trägt (te_auswerten) */
    if (seq > fl->blk_bis[idx]) fl->blk_bis[idx] = seq;
    if (r->erst < 0) r->erst = idx;
    r->letzt = idx;
    if (ende) r->zustand = 1;
}

void te_blk(te_welt *w, uint32_t blk_id, int status)
{
    if (blk_id >= w->blk_kap) return;
    if (status == TE_BLK_VERLOREN || w->blk_status[blk_id] == TE_BLK_OFFEN ||
        (status == TE_BLK_GUT && w->blk_status[blk_id] == TE_BLK_AUFGEGEBEN))   /* C2: war beim Abbruch noch unterwegs */
        w->blk_status[blk_id] = (uint8_t)status;
}

void te_blk_nie_gesendet(te_welt *w, uint32_t blk_id)
{
    if (blk_id < w->blk_kap && w->blk_status[blk_id] == TE_BLK_OFFEN) w->blk_status[blk_id] = TE_BLK_VERLOREN;
}

int te_blk_status(const te_welt *w, uint32_t blk_id)
{
    return (blk_id < w->blk_kap) ? (int)w->blk_status[blk_id] : (int)TE_BLK_OFFEN;
}

void te_messen(te_welt *w, uint64_t t_ein_sym)
{
    w->t_ein = t_ein_sym;
    w->t_ein_da = 1;
}

/* Kopf lesen; 0 = Rahmen des Prüfstands */
static int kopf(const uint8_t *d, unsigned n, int *f, uint32_t *seq)
{
    if (n < TE_KOPF || d[12] != 0x88 || d[13] != 0xB5) return -1;
    *f = (d[14] << 8) | d[15];
    *seq = ((uint32_t)d[16] << 24) | ((uint32_t)d[17] << 16) | ((uint32_t)d[18] << 8) | d[19];
    if ((((unsigned)d[20] << 8) | d[21]) != n) return -2;
    for (unsigned i = TE_KOPF; i < n; i++)
        if (d[i] != (uint8_t)(*seq * 7u + i)) return -2;
    return 0;
}

static void empfangen(te_welt *w, int f, uint32_t seq, unsigned n)
{
    te_fluss *fl = &w->f[f];
    if (seq >= fl->seq) {
        w->inhalt++;
        fehler(w, "Rahmennummer nie gesendet", f, seq);
        return;
    }
    te_rahmen *r = &fl->r[seq];
    if (r->empfangen) {
        w->doppelt++;
        fehler(w, "Rahmen doppelt", f, seq);
    }
    if (r->empfangen < 255u) r->empfangen++;
    if ((int64_t)seq <= fl->letzte_empf) {
        w->reihenfolge++;
        fehler(w, "Rahmen außer der Reihe", f, seq);
    } else {
        fl->letzte_empf = (int64_t)seq;
    }
    if (r->zustand != 1) {
        w->unvollstaendig++;
        fehler(w, "Rahmen angekommen, bevor er ganz gesendet war", f, seq);
    }
    fl->angekommen++;
    fl->bytes_an += n;
    if (r->messen && r->empfangen == 1u && w->jetzt_sym >= r->t_ein) {   /* C2: Laufzeit bis zum Ende des Schlitzes */
        uint64_t d = w->jetzt_sym - r->t_ein;
        w->verz_n++;
        w->verz_summe += d;
        if (d > w->verz_max) w->verz_max = d;
    }
}

void te_netz_aus(void *arg, const uint8_t *d, unsigned n)
{
    te_welt *w = arg;
    int f = -1;
    uint32_t seq = 0;
    uint8_t mac[6];
    int k = kopf(d, n, &f, &seq);
    if (k == -2) {
        w->inhalt++;
        fehler(w, "Rahmen am Netz verändert", f, seq);
        return;
    }
    te_mac_netz(mac);
    if (k < 0 || f < w->n_ue || f >= 2 * w->n_ue || memcmp(d, mac, 6) != 0) {
        w->fremd++;
        fehler(w, "fremder Rahmen am Netz", k < 0 ? -1 : f, k < 0 ? 0u : seq);
        return;
    }
    te_mac_ue(w->f[f].ue, mac);
    if (memcmp(d + 6, mac, 6) != 0) {
        w->fremd++;
        fehler(w, "Quelladresse falsch", f, seq);
        return;
    }
    empfangen(w, f, seq, n);
}

void te_ue_aus(void *arg, const uint8_t *d, unsigned n)
{
    te_ue_arg *a = arg;
    te_welt *w = a->w;
    int f = -1;
    uint32_t seq = 0;
    uint8_t mac[6];
    int k = kopf(d, n, &f, &seq);
    if (k == -2) {
        w->inhalt++;
        fehler(w, "Rahmen am UE verändert", f, seq);
        return;
    }
    if (k < 0) {
        w->fremd++;
        fehler(w, "fremder Rahmen am UE", -1, 0u);
        return;
    }
    if (f == 2 * w->n_ue) {
        if (seq >= w->f[f].seq || (int64_t)seq <= w->rund_letzte[a->ue]) {
            w->rund_fehler++;
            fehler(w, "Rundsendung außer der Reihe oder doppelt", f, seq);
            return;
        }
        w->rund_letzte[a->ue] = (int64_t)seq;
        w->rund_an[a->ue]++;
        return;
    }
    te_mac_ue(a->ue, mac);
    if (memcmp(d, mac, 6) != 0) {
        /* nicht an dieses UE: ein Rechner verwirft den Rahmen (die BS sendet Rahmen an unbekannte Ziele als
         * Rundsendung, wie H/mac/mac_bs.c:668-677); das Rahmenbuch wertet ihn beim Ziel-UE */
        w->nicht_fuer_mich++;
        return;
    }
    if (f >= w->n_ue || w->f[f].ue != a->ue) {
        w->fremd++;
        fehler(w, "Rahmen beim falschen UE", f, seq);
        return;
    }
    empfangen(w, f, seq, n);
}

void te_auswerten(const te_welt *w, te_ergebnis *e)
{
    memset(e, 0, sizeof *e);
    for (int f = 0; f < 2 * w->n_ue; f++) {
        const te_fluss *fl = &w->f[f];
        e->gesendet += fl->gesendet;
        e->abgewiesen += fl->abgewiesen;
        e->angekommen += fl->angekommen;
        for (uint32_t s = 0; s < fl->seq; s++) {
            const te_rahmen *r = &fl->r[s];
            if (r->zustand != 1) {
                if (r->zustand == 2) e->verworfen_schlange++;
                else if (r->zustand == 0) e->unterwegs++;
                if (r->empfangen) {
                    e->trotz_verlust++;
                    if (!e->info[0])
                        snprintf(e->info, sizeof e->info, "Strömung %d Rahmen %u: angekommen, aber Zustand %u", f,
                                 (unsigned)s, (unsigned)r->zustand);
                }
                continue;
            }
            int offen = 0, verl = 0, rund = 0;
            for (int32_t i = r->erst; i >= 0 && i <= r->letzt; i++) {
                uint32_t b = fl->blk[i];
                /* C3.13: nur Blöcke, die diesen Rahmen tragen. Nach dem Neustart eines UE senden an der BS der alte
                 * und der neue Nutzereintrag Rahmen derselben Strömung; ihre Blöcke stehen in der Blockfolge
                 * durcheinander. Befund (c3_neustart, MAC_SIM_SAAT = 11, Unterrahmen 525 … 527): Rahmen 64 an die neue
                 * EK lag in den Blöcken 4201 – 4203, 4216, 4217 und kam an; dazwischen standen 4209 und 4211 mit
                 * Rahmen 63 an die alte EK (abgebrochen, zu Recht verloren) und zählten als "angekommen trotz
                 * verlorenem Block". */
                if (s < fl->blk_von[i] || s > fl->blk_bis[i]) continue;
                uint8_t st = (b < w->blk_kap) ? w->blk_status[b] : (uint8_t)TE_BLK_OFFEN;
                if (st == TE_BLK_VERLOREN || st == TE_BLK_AUFGEGEBEN) verl = 1;
                else if (st == TE_BLK_OFFEN) offen = 1;
                else if (st == TE_BLK_RUND) rund = 1;
            }
            if (rund) {
                e->ueber_rund++;
            } else if (verl) {
                if (r->empfangen) {
                    e->trotz_verlust++;
                    if (!e->info[0]) {
                        int l = snprintf(e->info, sizeof e->info, "Strömung %d Rahmen %u: angekommen trotz verlorenem "
                                         "Block, Blöcke", f, (unsigned)s);
                        for (int32_t i = r->erst; i >= 0 && i <= r->letzt && l > 0 && l < (int)sizeof e->info - 24; i++) {
                            if (s < fl->blk_von[i] || s > fl->blk_bis[i]) continue;
                            l += snprintf(e->info + l, sizeof e->info - (size_t)l, " %u:%u", (unsigned)fl->blk[i],
                                          (unsigned)(fl->blk[i] < w->blk_kap ? w->blk_status[fl->blk[i]] : 9u));
                        }
                    }
                } else {
                    e->verloren++;
                }
            } else if (offen) {
                e->unterwegs++;
            } else if (!r->empfangen) {
                e->fehlt++;
            }
        }
    }
    e->doppelt = w->doppelt;
    e->reihenfolge = w->reihenfolge;
    e->inhalt = w->inhalt;
    e->fremd = w->fremd;
    e->unvollstaendig_empfangen = w->unvollstaendig;
    e->rund_gesendet = w->f[2 * w->n_ue].gesendet;
    for (int i = 0; i < w->n_ue; i++) e->rund_angekommen += w->rund_an[i];
    e->rund_fehler = w->rund_fehler;
}

uint64_t te_angekommen(const te_welt *w, int f)
{
    return w->f[f].angekommen;
}
