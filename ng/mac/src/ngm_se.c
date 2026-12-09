/* ngm_se.c - Steuerelemente (PE:113-118), Meilensteine C1 und C2
 *
 * Kopf 1 Byte {01, Art[5:0]} (ngm_pdu.c), danach die feste Nutzlast (alle Felder MSB zuerst):
 *   1 Pufferstand  UL 1 Byte  Kode c: Obergrenze G(c) der wartenden Bytes; G(0) = 0, G(c) = 16·c für c ≤ 32, darüber je
 *                             16 Kodes eine Verdopplung mit linearer Teilung: c = 32 + 16k + r → (512 + 32r)·2^k
 *                             (Festlegung, PE:115 lässt die Tafel offen; Schritt ≤ 6,25 %, G(255) ≈ 8,1 MB)
 *   2 Kanalgüte    UL 1 Byte  [7:2] DL-SNR in 0,75 dB ab −8 dB (−8 … +39,25; seit der Luftprobe 2, Kommentar an
 *                             ngm_se_kanal_kode – PE:115 nannte 0,5 dB bis +23,5), [1:0] Streuung; Kode 63 heißt
 *                             "+39,25 dB oder mehr" (die BS rechnet dann mit +40 dB, ngm_bs.c); Streuung =
 *                             Spanne der letzten 8 SREF-Werte: 0 < 1 dB, 1 < 2 dB, 2 < 4 dB, 3 sonst (Festlegung)
 *   3 Nachführung  DL 3 Byte  [23:16] TA s8 in 1/8 Abtastwert, [15:10] Leistung s6 in 0,5 dB, [9:0] Frequenz s10 in Hz;
 *                             alle drei relativ (PE:116)
 *   4 Anmeldeantwort DL 8 Byte [63:40] Anmeldekennung, [39:24] EK, [23:15] TA u9 in 1/8, [14:10] Leistung, [9:4] SR-Ton
 *                             (6 bit statt 5, Plan §4 ngm_se.c), [3:2] Quittungsart, [1:0] reserviert (PE:117)
 *   5 Konfiguration DL 4 Byte [31:30] Quittungsart, [29] SR-Periode (0: 1, 1: 2), [28:23] SR-Ton, [22:16] Sondierperiode
 *                             in Unterrahmen (0 = aus), [15:8] Sondierversatz, [7:4] Gruppe, [3:2] Platz in der Gruppe,
 *                             [1:0] reserviert (Festlegung, PE:118 nennt nur die Inhalte); ab C4 [0] g_gilt (C4-Naht §2.4)
 *   6 Abmeldung    beide 0 Byte
 * Anmeldekennung in C1/C2 = {0[23:16], rachuserid[15:8], rach_try_cnt[7:0]} aus dem alten RA-Burst; beide Bytes sind
 * 16 Zufallsbit des UE, je Burst neu (ngm_ue.c, C1.14; Plan §4 ngm_bs.c nannte "+ Versuchszähler").
 *
 * Schlange. C1: ein Element wird "sendungen"-mal in einen Block gelegt (rest), dann entfernt – es gibt keine Quittung.
 * C2 (Plan §4 ngm_se.c, PE:176: "bleibt, bis der Block quittiert ist"), nur für DL-Blöcke, die die BS bis zur Quittung
 * hält (ngm_plan.c): ein gelegtes Element gehört dem Block seines DL-Prozesses (ngm_se_gelegt, Feld prozess = p + 1) und
 * wird so lange keinem weiteren Block angeboten. Quittung → ngm_se_quittiert entfernt es; Abbruch des Blocks (H5) →
 * ngm_se_zurueck macht es wieder wartend. rest zählt dabei nicht. Ohne gehaltenen Block bleibt es beim Ablauf von C1.
 */
#include "ngm_se.h"

#include <math.h>
#include <string.h>

int ngm_se_laenge(unsigned art)
{
    switch (art) {
    case NGM_SE_PUFFER: return 1;
    case NGM_SE_KANAL:  return 1;
    case NGM_SE_NACHF:  return 3;
    case NGM_SE_ANMELD: return 8;
    case NGM_SE_KONFIG: return 4;
    case NGM_SE_ABMELD: return 0;
    default:            return -1;
    }
}

uint32_t ngm_se_puffer_bytes(unsigned kode)
{
    if (kode == 0u) return 0u;
    if (kode > 255u) kode = 255u;
    if (kode <= 32u) return 16u * kode;
    unsigned k = (kode - 32u) / 16u, r = (kode - 32u) % 16u;
    return (512u + 32u * r) << k;
}

uint8_t ngm_se_puffer_kode(uint32_t bytes)
{
    for (unsigned c = 0; c < 256u; c++)
        if (ngm_se_puffer_bytes(c) >= bytes) return (uint8_t)c;
    return 255u;
}

/* Raster 0,75 dB, Bereich -8 ... +39,25 dB. Bis zur Luftprobe 2 (ng/funk/c1_2026-11-28) waren es 0,5 dB und -8 ... +23,5 dB
 * (PE:115): der obere Rand lag unter dem Bedarf der Stufe 14 samt Abstand, jede Meldung ab 23,25 dB kam als "am Rand" an,
 * die BS rechnete dann mit 30 dB und wählte Stufe 14 auch bei 24,6 dB (17 von 32 DL-Blöcken falsch). */
uint8_t ngm_se_kanal_kode(double snr_db, unsigned streuung)
{
    long q = 0;
    if (!isnan(snr_db)) {
        q = lround((snr_db + 8.0) / 0.75);
        if (q < 0) q = 0;
        if (q > 63) q = 63;
    }
    return (uint8_t)(((unsigned)q << 2) | (streuung & 3u));
}

double ngm_se_kanal_snr(unsigned kode)
{
    return (double)((kode >> 2) & 63u) * 0.75 - 8.0;
}

unsigned ngm_se_kanal_streuung(unsigned kode)
{
    return kode & 3u;
}

static int vorzeichen(unsigned v, unsigned bits)
{
    unsigned m = 1u << (bits - 1u);
    v &= (1u << bits) - 1u;
    return (v & m) ? (int)v - (int)(1u << bits) : (int)v;
}

static int begrenzt(int v, int lo, int hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

void ngm_se_nachf_packen(const ngm_se_nachf *x, uint8_t d[3])
{
    unsigned ta = (unsigned)begrenzt(x->ta8, -128, 127) & 0xFFu;
    unsigned pe = (unsigned)begrenzt(x->pegel, -32, 31) & 0x3Fu;
    unsigned fr = (unsigned)begrenzt(x->freq, -512, 511) & 0x3FFu;
    unsigned v = (pe << 10) | fr;
    d[0] = (uint8_t)ta;
    d[1] = (uint8_t)(v >> 8);
    d[2] = (uint8_t)(v & 0xFFu);
}

void ngm_se_nachf_lesen(const uint8_t d[3], ngm_se_nachf *x)
{
    unsigned v = ((unsigned)d[1] << 8) | d[2];
    x->ta8 = vorzeichen(d[0], 8);
    x->pegel = vorzeichen(v >> 10, 6);
    x->freq = vorzeichen(v & 0x3FFu, 10);
}

void ngm_se_anmeld_packen(const ngm_se_anmeld *x, uint8_t d[8])
{
    uint64_t w = ((uint64_t)(x->kennung & 0xFFFFFFu) << 40) | ((uint64_t)x->ek << 24) |
                 ((uint64_t)(x->ta8 & 0x1FFu) << 15) | ((uint64_t)(x->pegel & 0x1Fu) << 10) |
                 ((uint64_t)(x->sr_ton & 0x3Fu) << 4) | ((uint64_t)(x->quittungsart & 3u) << 2) |
                 (uint64_t)((x->pegel >> 5) & 3u);          /* C4m: Leistung[6:5] in den bisher freien Bits [1:0] */
    for (unsigned i = 0; i < 8u; i++) d[i] = (uint8_t)(w >> (56u - 8u * i));
}

void ngm_se_anmeld_lesen(const uint8_t d[8], ngm_se_anmeld *x)
{
    uint64_t w = 0;
    for (unsigned i = 0; i < 8u; i++) w = (w << 8) | d[i];
    x->kennung = (uint32_t)((w >> 40) & 0xFFFFFFu);
    x->ek = (uint16_t)((w >> 24) & 0xFFFFu);
    x->ta8 = (unsigned)((w >> 15) & 0x1FFu);
    x->pegel = (unsigned)((w >> 10) & 0x1Fu) | ((unsigned)(w & 3u) << 5);   /* C4m: 7 bit, 0 … 127 dB */
    x->sr_ton = (unsigned)((w >> 4) & 0x3Fu);
    x->quittungsart = (unsigned)((w >> 2) & 3u);
}

void ngm_se_konfig_packen(const ngm_se_konfig *x, uint8_t d[4])
{
    uint32_t w = ((uint32_t)(x->quittungsart & 3u) << 30) | ((uint32_t)(x->sr_periode & 1u) << 29) |
                 ((uint32_t)(x->sr_ton & 0x3Fu) << 23) | ((uint32_t)(x->sond_periode & 0x7Fu) << 16) |
                 ((uint32_t)(x->sond_versatz & 0xFFu) << 8) | ((uint32_t)(x->gruppe & 15u) << 4) |
                 ((uint32_t)(x->gruppe_platz & 3u) << 2) | (uint32_t)(x->g_gilt & 1u);   /* C4: [0] g_gilt */
    for (unsigned i = 0; i < 4u; i++) d[i] = (uint8_t)(w >> (24u - 8u * i));
}

void ngm_se_konfig_lesen(const uint8_t d[4], ngm_se_konfig *x)
{
    uint32_t w = 0;
    for (unsigned i = 0; i < 4u; i++) w = (w << 8) | d[i];
    x->quittungsart = (w >> 30) & 3u;
    x->sr_periode = (w >> 29) & 1u;
    x->sr_ton = (w >> 23) & 0x3Fu;
    x->sond_periode = (w >> 16) & 0x7Fu;
    x->sond_versatz = (w >> 8) & 0xFFu;
    x->gruppe = (w >> 4) & 15u;
    x->gruppe_platz = (w >> 2) & 3u;
    x->g_gilt = w & 1u;                                     /* C4 (C4-Naht §2.4): 0 in den Elementen der Stände C1 … C3 */
}

/* ------------------------------------------------------------------------------------------------ Schlange */
void ngm_se_schlange_init(ngm_se_schlange *q)
{
    memset(q, 0, sizeof *q);
}

int ngm_se_ein(ngm_se_schlange *q, unsigned art, const uint8_t *d, unsigned n, unsigned sendungen)
{
    int soll = ngm_se_laenge(art);
    if (soll < 0 || (unsigned)soll != n || n > NGM_SE_LEN_MAX || sendungen == 0u) return 0;
    if (q->zahl >= NGM_SE_SCHLANGE) {
        q->voll++;
        return 0;
    }
    ngm_se_eintrag *e = &q->e[q->zahl++];
    e->art = (uint8_t)art;
    e->len = (uint8_t)n;
    e->rest = (uint8_t)(sendungen > 255u ? 255u : sendungen);
    e->jetzt = 0;
    e->prozess = 0;
    if (n) memcpy(e->d, d, n);
    return 1;
}

int ngm_se_wartet(const ngm_se_schlange *q, unsigned art)
{
    for (unsigned i = 0; i < q->zahl; i++)
        if (q->e[i].art == art) return 1;
    return 0;
}

unsigned ngm_se_bytes(const ngm_se_schlange *q)
{
    unsigned b = 0;
    for (unsigned i = 0; i < q->zahl; i++)
        if (!q->e[i].jetzt && !q->e[i].prozess) b += 1u + q->e[i].len;
    return b;
}

unsigned ngm_se_wartend(const ngm_se_schlange *q)
{
    unsigned n = 0;
    for (unsigned i = 0; i < q->zahl; i++)
        if (!q->e[i].prozess) n++;
    return n;
}

unsigned ngm_se_einbauen(ngm_se_schlange *q, ngm_bau *bau)
{
    unsigned zahl = 0;
    for (unsigned i = 0; i < q->zahl; i++) {
        ngm_se_eintrag *e = &q->e[i];
        if (e->jetzt || e->prozess) continue;               /* schon gelegt bzw. unterwegs in einem gehaltenen Block */
        if (ngm_bau_se(bau, e->art, e->d, e->len) >= 0) {
            e->jetzt = 1;
            zahl++;
        }
    }
    return zahl;
}

void ngm_se_runde_ende(ngm_se_schlange *q)
{
    unsigned j = 0;
    for (unsigned i = 0; i < q->zahl; i++) {
        ngm_se_eintrag e = q->e[i];
        if (e.jetzt) {
            e.jetzt = 0;
            if (e.rest) e.rest--;
        }
        if (e.rest) q->e[j++] = e;
    }
    q->zahl = j;
}

/* ------------------------------------------------------------------------------------------------ ab C2 (Kopf) */
unsigned ngm_se_gelegt(ngm_se_schlange *q, unsigned prozess)
{
    unsigned arten = 0;
    for (unsigned i = 0; i < q->zahl; i++) {
        ngm_se_eintrag *e = &q->e[i];
        if (!e->jetzt) continue;
        e->jetzt = 0;
        e->prozess = (uint8_t)((prozess % NGM_HARQ_N) + 1u);
        arten |= 1u << (e->art & 31u);
    }
    return arten;
}

void ngm_se_quittiert(ngm_se_schlange *q, unsigned prozess)
{
    unsigned j = 0, marke = (prozess % NGM_HARQ_N) + 1u;
    for (unsigned i = 0; i < q->zahl; i++) {
        if (q->e[i].prozess == marke) continue;             /* angekommen: Element fertig */
        if (j != i) q->e[j] = q->e[i];
        j++;
    }
    q->zahl = j;
}

void ngm_se_zurueck(ngm_se_schlange *q, unsigned prozess)
{
    unsigned marke = (prozess % NGM_HARQ_N) + 1u;
    for (unsigned i = 0; i < q->zahl; i++)
        if (q->e[i].prozess == marke) q->e[i].prozess = 0;  /* Block abgebrochen: wieder wartend (H5) */
}
