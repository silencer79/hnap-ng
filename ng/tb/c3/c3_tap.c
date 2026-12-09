/* c3_tap.c - TAP-Ersatz mit Rahmenbuch des Prüfstands ng/tb/c3 (Kopie von ng/tb/c2/c2_tap.c, Arbeitspaket C3.14, unverändert bis
 * auf die Kopfdateien c3_tap.h, c3_sim.h). Herkunft: Prüfstand ng/tb/c2 für die MAC-Läufe (Arbeitspaket C2.12, Läufe C2.15)
 *
 * Kopie von ng/tb/c1/c1_tap.c (die Namen c1t_… bleiben). Geändert für C2 (ENTSCHEIDUNG C2.12):
 *   - c1t_spur fängt die Sonderwerte NGM_TAG_BLK_ZUGESTELLT und NGM_TAG_BLK_ABGEBROCHEN ab (Ende eines gehaltenen
 *     Blocks, ngm_typen.h), bevor tag als Rahmenmarke gedeutet wird, und zählt sie je Strömung (Richtung = Bit 2 der
 *     Blockkennung, NGM_BLK_ID). Ein Buch je Block wie in ng/tb/mac_sim/tap_ersatz.c führt dieser Prüfstand nicht: ob
 *     ein Block ankam, sieht hier nur die Gegenseite durch das echte PL.
 *   - "ganz gesendet vor der Grenze -> muss ankommen" gilt mit Wiederholung erst, wenn die Grenze hinter Abbruchfrist
 *     und Umordnungsfrist liegt (je 12 Unterrahmen, NGM_HARQ_FRIST_SF, NGM_UMORDNEN_SF): c2_glue.c nimmt als Grenze
 *     den Tick 26 Unterrahmen vor dem Laufende, die Läufe stellen den Verkehr vorher ab. Ein Rahmen in einem
 *     abgebrochenen Block fehlt zu Recht; run_c2.py lässt "fehlt" deshalb nur zu, wenn Blöcke abgebrochen wurden.
 *
 * Vorlage ng/tb/mac_sim/tap_ersatz.c (dort unverändert), hier für ein UE und ohne Blockstatus: im Prüfstand C1 laufen die
 * Blöcke durch das echte PL, ob ein Block ankam, sieht nur die Gegenseite. Das Rahmenbuch rechnet deshalb je Rahmen
 * mit der Spur der MAC (ngm_spur_fn: Segment in Block / Rahmen ganz gesendet / aus der Schlange verworfen) und dem
 * Takt, zu dem der Rahmen ganz in Blöcke gelegt war.
 * Strömungen: C1T_DL (Netz -> UE), C1T_UL (UE -> Netz). Rahmen (Ethernet, 22 … 1514 Byte) wie tap_ersatz.c: [0..5] Ziel,
 * [6..11] Quelle (UE 02:00:00:00:00:01, Netz 02:00:00:00:01:00), [12..13] 0x88B5, [14..15] Strömung, [16..19]
 * Rahmennummer, [20..21] Länge, ab Byte 22 Zählmuster (Nummer·7 + i) mod 256. Marke an die MAC = Strömung·2^20 + Nummer.
 * Abrechnung (c1t_auswerten, Festlegung C1.15):
 *   abgewiesen / verworfen / nie ganz gesendet -> darf nicht ankommen (sonst "unzulässig")
 *   ganz gesendet vor der Grenze (Laufende − 4 Unterrahmen, c1_glue.c) -> muss genau einmal und unverändert ankommen
 *     (sonst "fehlt" bzw. "doppelt"); nach der Grenze -> "unterwegs", nicht bewertet
 *   bei jeder Ankunft: Inhalt und Länge, Richtung, Ziel und Quelle, Reihenfolge (Nummer steigt je Strömung)
 * Ein Lauf mit Rauschen oder Schwund verliert Blöcke (C1 ohne Wiederholung): dann ist "fehlt" ein Messwert, kein Fehler
 * (run_c1.py entscheidet je Lauf). Mitschrift: TAPTX Strömung Nummer Länge ok, TAPRX Strömung Nummer Länge.
 */
#include "c3_tap.h"
#include "c3_sim.h"
#include "ngm_typen.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define C1T_KOPF 22u

typedef struct {
    uint8_t  zustand;              /* 0 in der Schlange, 1 ganz gesendet, 2 verworfen, 3 abgewiesen */
    uint8_t  empfangen;
    uint64_t t_ende;               /* Takt der Spur mit Ende */
} c1t_rahmen_t;

typedef struct {
    c1t_rahmen_t *r;
    uint32_t      n, kap;
    int64_t       letzte;          /* zuletzt angekommene Nummer, −1 = keine */
    uint64_t      gegeben, angekommen, doppelt, reihenfolge, inhalt, fremd, unzulaessig, bytes;
} c1t_fluss;

static c1t_fluss F[C1T_FLUESSE];
static char g_fehler[200];
static uint64_t blk_ende[C1T_FLUESSE][2];      /* C2: [Strömung][0 zugestellt, 1 abgebrochen] */

static void fehler(const char *text, int f, uint32_t seq)
{
    if (!g_fehler[0]) snprintf(g_fehler, sizeof g_fehler, "%s (Strömung %d, Rahmen %u)", text, f, (unsigned)seq);
}

void c1t_init(void)
{
    for (int f = 0; f < C1T_FLUESSE; f++) {
        free(F[f].r);
        memset(&F[f], 0, sizeof F[f]);
        F[f].letzte = -1;
    }
    g_fehler[0] = 0;
    memset(blk_ende, 0, sizeof blk_ende);
}

void c1t_mac_ue(uint8_t mac[6])
{
    mac[0] = 0x02;
    mac[1] = mac[2] = mac[3] = mac[4] = 0;
    mac[5] = 0x01;
}

void c1t_mac_netz(uint8_t mac[6])
{
    mac[0] = 0x02;
    mac[1] = mac[2] = mac[3] = 0;
    mac[4] = 0x01;
    mac[5] = 0;
}

static c1t_rahmen_t *neuer(c1t_fluss *fl)
{
    if (fl->n == fl->kap) {
        uint32_t neu = fl->kap ? 2u * fl->kap : 1024u;
        c1t_rahmen_t *r = realloc(fl->r, (size_t)neu * sizeof *r);
        if (!r) {
            fprintf(stderr, "c1_tap: kein Speicher\n");
            exit(2);
        }
        memset(r + fl->kap, 0, (size_t)(neu - fl->kap) * sizeof *r);
        fl->r = r;
        fl->kap = neu;
    }
    return &fl->r[fl->n++];
}

uint32_t c1t_rahmen(int fluss, unsigned n, uint8_t *d)
{
    c1t_fluss *fl = &F[fluss & 1];
    const uint32_t seq = fl->n;
    uint8_t ziel[6], quelle[6];
    c1t_rahmen_t *r = neuer(fl);
    r->zustand = 0;
    r->empfangen = 0;
    r->t_ende = 0;
    if (n < C1T_KOPF) n = C1T_KOPF;
    if (n > 1514u) n = 1514u;
    if ((fluss & 1) == C1T_DL) {
        c1t_mac_ue(ziel);
        c1t_mac_netz(quelle);
    } else {
        c1t_mac_netz(ziel);
        c1t_mac_ue(quelle);
    }
    memcpy(d, ziel, 6);
    memcpy(d + 6, quelle, 6);
    d[12] = 0x88;
    d[13] = 0xB5;
    d[14] = 0;
    d[15] = (uint8_t)(fluss & 1);
    d[16] = (uint8_t)(seq >> 24);
    d[17] = (uint8_t)(seq >> 16);
    d[18] = (uint8_t)(seq >> 8);
    d[19] = (uint8_t)seq;
    d[20] = (uint8_t)(n >> 8);
    d[21] = (uint8_t)n;
    for (unsigned i = C1T_KOPF; i < n; i++) d[i] = (uint8_t)(seq * 7u + i);
    fl->gegeben++;
    return ((uint32_t)(fluss & 1) << 20) | (seq & 0xFFFFFu);
}

static c1t_rahmen_t *von_marke(uint32_t tag, int *f)
{
    unsigned fl = tag >> 20;
    uint32_t seq = tag & 0xFFFFFu;
    if (fl >= (unsigned)C1T_FLUESSE || seq >= F[fl].n) return NULL;
    *f = (int)fl;
    return &F[fl].r[seq];
}

void c1t_abgewiesen(uint32_t tag)
{
    int f = 0;
    c1t_rahmen_t *r = von_marke(tag, &f);
    if (r) r->zustand = 3;
}

void c1t_spur(void *arg, uint32_t blk_id, uint32_t tag, int ende)
{
    int f = 0;
    (void)arg;
    if (tag == NGM_TAG_BLK_ZUGESTELLT || tag == NGM_TAG_BLK_ABGEBROCHEN) {   /* C2: Ende eines gehaltenen Blocks (Kopf) */
        blk_ende[(blk_id >> 2) & 1u][tag == NGM_TAG_BLK_ZUGESTELLT ? 0 : 1]++;
        return;
    }
    c1t_rahmen_t *r = von_marke(tag, &f);
    if (!r) {
        fehler("Spur mit unbekannter Marke", (int)(tag >> 20), tag & 0xFFFFFu);
        return;
    }
    if (blk_id == NGM_BLK_VERWORFEN) {
        if (r->zustand != 1) r->zustand = 2;
        return;
    }
    if (ende) {
        r->zustand = 1;
        r->t_ende = sim_cycle();
    }
}

/* Kopf und Muster prüfen: 0 = Rahmen des Prüfstands, −1 fremd, −2 verändert */
static int kopf(const uint8_t *d, unsigned n, int *f, uint32_t *seq)
{
    if (n < C1T_KOPF || d[12] != 0x88 || d[13] != 0xB5 || d[14] != 0 || d[15] > 1u) return -1;
    *f = d[15];
    *seq = ((uint32_t)d[16] << 24) | ((uint32_t)d[17] << 16) | ((uint32_t)d[18] << 8) | d[19];
    if ((((unsigned)d[20] << 8) | d[21]) != n) return -2;
    for (unsigned i = C1T_KOPF; i < n; i++)
        if (d[i] != (uint8_t)(*seq * 7u + i)) return -2;
    return 0;
}

static void ankunft(int soll_fluss, const uint8_t *d, unsigned n)
{
    int f = -1;
    uint32_t seq = 0;
    uint8_t ziel[6], quelle[6];
    const int k = kopf(d, n, &f, &seq);
    c1t_fluss *fs = &F[soll_fluss];
    if (k == -1) {
        fs->fremd++;
        fehler("fremder Rahmen", soll_fluss, 0u);
        sim_log("TAPRX %d - %u fremd", soll_fluss, n);
        return;
    }
    if (k == -2) {
        fs->inhalt++;
        fehler("Rahmen verändert", f, seq);
        sim_log("TAPRX %d %u %u verändert", f, (unsigned)seq, n);
        return;
    }
    if (soll_fluss == C1T_DL) {
        c1t_mac_ue(ziel);
        c1t_mac_netz(quelle);
    } else {
        c1t_mac_netz(ziel);
        c1t_mac_ue(quelle);
    }
    if (f != soll_fluss || memcmp(d, ziel, 6) != 0 || memcmp(d + 6, quelle, 6) != 0) {
        fs->fremd++;
        fehler("Rahmen in der falschen Richtung oder mit falscher Adresse", f, seq);
        sim_log("TAPRX %d %u %u fremd", f, (unsigned)seq, n);
        return;
    }
    if (seq >= fs->n) {
        fs->inhalt++;
        fehler("Rahmennummer nie gegeben", f, seq);
        sim_log("TAPRX %d %u %u nie_gegeben", f, (unsigned)seq, n);
        return;
    }
    c1t_rahmen_t *r = &fs->r[seq];
    if (r->empfangen) {
        fs->doppelt++;
        fehler("Rahmen doppelt", f, seq);
    }
    if (r->empfangen < 255u) r->empfangen++;
    if ((int64_t)seq <= fs->letzte) {
        fs->reihenfolge++;
        fehler("Rahmen außer der Reihe", f, seq);
    } else {
        fs->letzte = (int64_t)seq;
    }
    if (r->zustand != 1) {
        fs->unzulaessig++;
        fehler("angekommen, obwohl abgewiesen, verworfen oder nie ganz gesendet", f, seq);
    }
    fs->angekommen++;
    fs->bytes += n;
    sim_log("TAPRX %d %u %u %u", f, (unsigned)seq, n, (unsigned)r->zustand);
}

void c1t_netz_aus(void *arg, const uint8_t *d, unsigned n)
{
    (void)arg;
    ankunft(C1T_UL, d, n);
}

void c1t_ue_aus(void *arg, const uint8_t *d, unsigned n)
{
    (void)arg;
    ankunft(C1T_DL, d, n);
}

void c1t_auswerten(uint64_t grenze, c1t_erg e[C1T_FLUESSE])
{
    for (int f = 0; f < C1T_FLUESSE; f++) {
        const c1t_fluss *fl = &F[f];
        c1t_erg *x = &e[f];
        memset(x, 0, sizeof *x);
        x->gegeben = fl->gegeben;
        x->angekommen = fl->angekommen;
        x->doppelt = fl->doppelt;
        x->reihenfolge = fl->reihenfolge;
        x->inhalt = fl->inhalt;
        x->fremd = fl->fremd;
        x->unzulaessig = fl->unzulaessig;
        x->bytes = fl->bytes;
        x->blk_zugestellt = blk_ende[f][0];
        x->blk_abgebrochen = blk_ende[f][1];
        for (uint32_t s = 0; s < fl->n; s++) {
            const c1t_rahmen_t *r = &fl->r[s];
            switch (r->zustand) {
            case 3: x->abgewiesen++; break;
            case 2: x->verworfen++; break;
            case 1:
                x->ganz++;
                if (!r->empfangen) {
                    if (r->t_ende < grenze) {
                        x->fehlt++;
                        fehler("ganz gesendet, nicht angekommen", f, s);
                    } else {
                        x->unterwegs++;
                    }
                }
                break;
            default:
                if (!r->empfangen) x->schlange++;
                break;
            }
        }
    }
}

const char *c1t_erster_fehler(void)
{
    return g_fehler;
}
