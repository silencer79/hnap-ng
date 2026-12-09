/* ngm_pdu.c - MAC-PDU der neuen MAC (PE:111, Plan §4 ngm_pdu.c), Meilensteine C1 und C2
 *
 * Block = TBS Byte der Stufe (LT:4-18, gleich fpga_ng/sw/pl_tbs.c:29-31) = Nutzlast (TBS − 2) + CRC16. Die CRC ist die
 * der alten MAC (liquid: 32-bit-Register mit Start ~0, Polynom 0xA001 gespiegelt, Schluss ~0, fpga/model/hnap_fxp/
 * crc.py), über die ersten TBS − 2 Byte, höherwertiges Byte zuerst in den letzten zwei Byte (fpga_ng/sw/pl_common.c:
 * 359-370) – das PL prüft genau diese (crc_ok, ng_rxq_pack).
 * Elemente der Nutzlast, je mit Kopf; das erste Byte trägt in [7:6] den Typ (PE:111):
 *   00 Datensegment, Kopf 3 Byte = 24 bit {Typ[23:22] = 00, Folgenummer[21:12], Anfang[11], Ende[10], Länge[9:0]},
 *      danach Länge Byte (1 … 1023)
 *   01 Steuerelement, Kopf 1 Byte {01, Art[5:0]}, danach die feste Länge der Art (ngm_se.c)
 *   11 Füllung: ein Byte 0xC0, Rest des Blocks 0 (Festlegung: PE nennt "Typ 11 = Füllung mit Nullen"; ein Nullbyte
 *      allein wäre ein Datensegmentkopf, deshalb die Marke 0xC0 vorweg)
 *   10 reserviert (Formatfehler)
 * Festlegungen über PE hinaus:
 *   - Die Folgenummer zählt Segmente (nicht Rahmen) je Sender, mod 1024. Der Empfänger erkennt damit jede Lücke; ein
 *     angefangener Rahmen mit Lücke wird verworfen und gezählt (C1: keine Umordnung, Plan §4 ngm_pdu.c). Ganze Rahmen,
 *     die vollständig in verlorenen Blöcken lagen, sieht der Empfänger nicht; der Prüfstand zählt sie über die Spur.
 *   - Ein Segment wird nur angelegt, wenn mindestens 1 Datenbyte passt (4 Byte frei).
 *   - Steuerelemente stehen vor den Daten (Blockbau in dieser Reihenfolge).
 *   - Weißung der Nutzlast (ENTSCHEIDUNG Arbeitspaket C1.16, über PE hinaus; Luftformat der Blöcke): ngm_bau_ende legt über
 *     die fertige Nutzlast (TBS − 2 Byte: Elemente und Füllung) eine feste Pseudozufallsfolge (XOR, ngm_block_weissen:
 *     xorshift32 mit den Schritten 13, 17, 5 und dem Startwert 0x2545F491, je Byte ein Schritt und davon die Bits
 *     [31:24]; die ersten acht Byte der Folge sind e1 8b 64 00 f2 fe 8a 12, Tafel WEISS in dieser Datei) und rechnet die
 *     CRC16 über die geweißten Bytes; ngm_block_zerlegen nimmt die Folge wieder ab. Das PL sieht nur Bytes und prüft die CRC wie bisher. Grund (gefunden in ng/tb/c1, Lauf neustart_bs,
 *     Mitschrift vom 2026-11-28): die NG-Schlitze werden im PL nicht verwürfelt (einbau_m2.md Befund 5). Eine Nutzlast
 *     mit Struktur – Zählfolgen wie die Prüfrahmen und die Daten von ping, Füllung mit Nullen – legt in 256QAM (ein Byte
 *     je Zelle) die 40 Zellen eines Symbols in denselben Quadranten: das Symbol wird im Zeitbereich ein einzelner hoher
 *     Wert, der Sender begrenzt ihn (ERR_STATUS.tx_sat, CNT_TX_SAT), und ein einziger begrenzter Wert hat dort ohne
 *     Rauschen einen Block der Stufe 14 falsch gemacht (20 Durchläufe, 4 Rahmen verloren). Mit der Weißung sind die
 *     Zellen unabhängig von der Nutzlast gleichverteilt. Beide Seiten müssen denselben Stand haben (hnap_ng_mac der BS
 *     und des UE aus demselben Bau); der Musterbetrieb und hnap_pl sind nicht betroffen.
 *     Ab C2: die Weißung gehört zum Block, nicht zur Sendung – eine Wiederholung sendet dieselben geweißten Bytes
 *     (der Sender hält den fertigen Block, ngm_harq.block).
 *
 * C2, Umordnung am Empfänger (C2-Naht ng/fpga/c2_naht.md §10 H11; ersetzt "eine Lücke verwirft den Rahmen", sobald
 * ngm_empf_umordnen(e, 1) gerufen ist – ohne das bleibt der Empfänger beim Verhalten von C1):
 *   - Folgenummer = erwartete → verarbeiten und die Ablage nachziehen; 0 < (SN − erwartete) mod 1024 < 512 → ablegen mit
 *     dem Ankunfts-Unterrahmen (ngm_empf_ankunft vor ngm_block_zerlegen); sonst verwerfen (Doppel, gezählt).
 *   - Liegt das älteste abgelegte Segment länger als NGM_UMORDNEN_SF = 12 Unterrahmen (ngm_empf_zeit), gelten die
 *     fehlenden Folgenummern bis zu ihm als verloren: die abgelegten Segmente bis zu ihm gehen in Folge in den
 *     Zusammenbau, der eine Lücke wie in C1 behandelt (Rahmen verworfen und gezählt); danach wird nachgezogen.
 *   - Ablage NGM_ABLAGE = 64 Segmente; voll → das älteste wird freigegeben wie nach Fristablauf.
 *   Festlegungen über die Naht hinaus:
 *   - Mit der Umordnung erwartet der Empfänger als erste Folgenummer 0: nach einer Anmeldung beginnen beide Sender neu
 *     (BS: neuer Nutzer; UE: ngm_sender_sn_null in ngm_ue.c). Sonst gälte ein Block, der die erste Sendung verliert und
 *     erst als Wiederholung ankommt, hinter seinem Nachfolger als Doppel.
 *   - Uhr der Frist: der Aufrufer ruft ngm_empf_zeit einmal je Unterrahmen mit jetzt = K − 1 (K = Unterrahmen des
 *     Steuerbereichs am UE bzw. Ziel des Ticks an der BS). Freigegeben wird also frühestens in K = Ankunft + 14; bis
 *     dahin sind die Pakete aller Unterrahmen bis Ankunft + 12 da (das Paket von D3 kommt nach dem Steuerbereich des
 *     Folge-Unterrahmens, U3 von UL K − 2 vor dem Tick für K; Plan §1.3 Nr. 4, 5), und der Sender sendet einen Block
 *     nach H5 nicht später als 12 Unterrahmen nach dessen Erstsendung, die nie nach der Ankunft eines späteren
 *     Segments liegt.
 *   - Ein abgelegtes Segment wird nie überschrieben; dieselbe Folgenummer ein zweites Mal ist ein Doppel.
 */
#include "ngm_pdu.h"
#include "ngm_se.h"

#include <string.h>

static const uint16_t TBS[NGM_STUFEN] = { 26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433 };

unsigned ngm_tbs_bytes(unsigned stufe)
{
    return (stufe < NGM_STUFEN) ? TBS[stufe] : 0u;
}

unsigned ngm_nutzlast(unsigned stufe)
{
    return (stufe < NGM_STUFEN) ? (unsigned)TBS[stufe] - 2u : 0u;
}

uint16_t ngm_crc16_liquid(const uint8_t *d, unsigned n)
{
    uint32_t key = 0xFFFFFFFFu;
    for (unsigned i = 0; i < n; i++) {
        key ^= d[i];
        for (unsigned j = 0; j < 8u; j++) key = (key >> 1) ^ ((key & 1u) ? 0xA001u : 0u);
    }
    return (uint16_t)(~key & 0xFFFFu);
}

void ngm_block_crc_setzen(uint8_t *blk, unsigned tbs)
{
    if (tbs < 2u) return;
    uint16_t c = ngm_crc16_liquid(blk, tbs - 2u);
    blk[tbs - 2u] = (uint8_t)(c >> 8);
    blk[tbs - 1u] = (uint8_t)(c & 0xFFu);
}

int ngm_block_crc_pruefen(const uint8_t *blk, unsigned tbs)
{
    if (tbs < 2u) return 0;
    uint16_t c = ngm_crc16_liquid(blk, tbs - 2u);
    return blk[tbs - 2u] == (uint8_t)(c >> 8) && blk[tbs - 1u] == (uint8_t)(c & 0xFFu);
}

/* ------------------------------------------------------------------------------------------------ Weißung (Kopf) */
static uint8_t WEISS[NGM_BLOCK_MAX];
static int weiss_da;

static void weiss_tafel(void)
{
    uint32_t x = 0x2545F491u;                               /* xorshift32 (13, 17, 5), fester Startwert (Kopf) */
    for (unsigned i = 0; i < NGM_BLOCK_MAX; i++) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        WEISS[i] = (uint8_t)(x >> 24);
    }
    weiss_da = 1;
}

void ngm_block_weissen(uint8_t *d, unsigned n)
{
    if (!weiss_da) weiss_tafel();
    if (n > NGM_BLOCK_MAX) n = NGM_BLOCK_MAX;
    for (unsigned i = 0; i < n; i++) d[i] ^= WEISS[i];
}

/* ------------------------------------------------------------------------------------------------ Sender */
void ngm_sender_init(ngm_sender *s)
{
    s->kopf = 0;
    s->zahl = 0;
    s->off = 0;
    s->sn = 0;
    s->bytes = 0;
    s->ein = s->abgewiesen = s->gesendet = s->verworfen = 0;
}

int ngm_sender_ein(ngm_sender *s, const uint8_t *d, unsigned n, uint32_t tag)
{
    if (n == 0u || n > NGM_RAHMEN_MAX || s->zahl >= NGM_SCHLANGE) {
        s->abgewiesen++;
        return 0;
    }
    ngm_rahmen *r = &s->r[(s->kopf + s->zahl) % NGM_SCHLANGE];
    memcpy(r->d, d, n);
    r->len = (uint16_t)n;
    r->tag = tag;
    s->zahl++;
    s->bytes += n;
    s->ein++;
    return 1;
}

unsigned ngm_sender_frei(const ngm_sender *s)
{
    return NGM_SCHLANGE - s->zahl;
}

uint32_t ngm_sender_bedarf(const ngm_sender *s)
{
    return s->bytes + 3u * s->zahl;
}

void ngm_sender_leeren(ngm_sender *s, ngm_spur_fn spur, void *arg)
{
    while (s->zahl) {
        ngm_rahmen *r = &s->r[s->kopf];
        if (spur) spur(arg, NGM_BLK_VERWORFEN, r->tag, 1);
        s->kopf = (s->kopf + 1u) % NGM_SCHLANGE;
        s->zahl--;
        s->verworfen++;
    }
    s->off = 0;
    s->bytes = 0;
}

void ngm_sender_sn_null(ngm_sender *s)
{
    s->sn = 0;
}

void ngm_sender_kopf_verwerfen(ngm_sender *s, ngm_spur_fn spur, void *arg)
{
    if (!s->zahl || !s->off) return;
    ngm_rahmen *r = &s->r[s->kopf];
    if (spur) spur(arg, NGM_BLK_VERWORFEN, r->tag, 1);
    s->bytes -= (uint32_t)r->len - s->off;
    s->kopf = (s->kopf + 1u) % NGM_SCHLANGE;
    s->zahl--;
    s->off = 0;
    s->verworfen++;
}

/* ------------------------------------------------------------------------------------------------ Blockbau */
void ngm_bau_start(ngm_bau *bau, uint8_t *blk, unsigned tbs)
{
    bau->b = blk;
    bau->tbs = tbs;
    bau->kap = (tbs >= 2u) ? tbs - 2u : 0u;
    bau->pos = 0;
}

unsigned ngm_bau_frei(const ngm_bau *bau)
{
    return bau->kap - bau->pos;
}

int ngm_bau_se(ngm_bau *bau, unsigned art, const uint8_t *d, unsigned n)
{
    if (art == 0u || art > 63u || bau->pos + 1u + n > bau->kap) return -1;
    bau->b[bau->pos++] = (uint8_t)(0x40u | art);
    int lage = (int)bau->pos;
    if (n) memcpy(bau->b + bau->pos, d, n);
    bau->pos += n;
    return lage;
}

unsigned ngm_bau_daten(ngm_bau *bau, ngm_sender *s, uint32_t blk_id, ngm_spur_fn spur, void *arg)
{
    unsigned summe = 0;
    while (s->zahl && bau->pos + 4u <= bau->kap) {
        ngm_rahmen *r = &s->r[s->kopf];
        unsigned rest = (unsigned)r->len - s->off, platz = bau->kap - bau->pos - 3u;
        unsigned n = (rest < platz) ? rest : platz;
        if (n > 1023u) n = 1023u;
        unsigned anfang = (s->off == 0u) ? 1u : 0u, ende = (s->off + n == (unsigned)r->len) ? 1u : 0u;
        uint8_t *h = bau->b + bau->pos;
        h[0] = (uint8_t)((s->sn >> 4) & 0x3Fu);
        h[1] = (uint8_t)(((s->sn & 15u) << 4) | (anfang << 3) | (ende << 2) | ((n >> 8) & 3u));
        h[2] = (uint8_t)(n & 0xFFu);
        memcpy(h + 3, r->d + s->off, n);
        bau->pos += 3u + n;
        summe += n;
        s->sn = (uint16_t)((s->sn + 1u) & 0x3FFu);
        s->off += n;
        s->bytes -= n;
        if (spur) spur(arg, blk_id, r->tag, (int)ende);
        if (ende) {
            s->kopf = (s->kopf + 1u) % NGM_SCHLANGE;
            s->zahl--;
            s->off = 0;
            s->gesendet++;
        }
    }
    return summe;
}

void ngm_bau_ende(ngm_bau *bau)
{
    if (bau->pos < bau->kap) {
        bau->b[bau->pos] = 0xC0u;
        memset(bau->b + bau->pos + 1u, 0, bau->kap - bau->pos - 1u);
    }
    bau->pos = bau->kap;
    ngm_block_weissen(bau->b, bau->kap);                    /* Weißung der Nutzlast, dann die CRC darüber (Kopf) */
    ngm_block_crc_setzen(bau->b, bau->tbs);
}

/* ------------------------------------------------------------------------------------------------ Zusammenbau */
void ngm_empf_init(ngm_empfaenger *e)
{
    e->fuell = 0;
    e->sn_gueltig = 0;
    e->im_rahmen = 0;
    e->ueberspringen = 0;
    e->anfang_fehlt = 0;
    e->sn_erw = 0;
    e->rahmen_ok = e->rahmen_verworfen = e->seg_verloren = e->fehler = 0;
    e->umordnen = 0;
    e->abl_n = 0;
    e->jetzt = 0;
    e->seg_doppelt = e->seg_abgelegt = e->frist_abgelaufen = e->ablage_voll = 0;
    for (unsigned i = 0; i < NGM_ABLAGE; i++) e->abl[i].belegt = 0;
}

void ngm_empf_umordnen(ngm_empfaenger *e, int an)
{
    e->umordnen = an ? 1u : 0u;
    if (an) {                                               /* erste Folgenummer nach einer Anmeldung: 0 (Kopf) */
        e->sn_gueltig = 1;
        e->sn_erw = 0;
    }
}

void ngm_empf_ankunft(ngm_empfaenger *e, uint32_t sfz)
{
    e->jetzt = sfz;
}

/* ein Segment; Zustände: im_rahmen (Rahmen wird gebaut), ueberspringen (Rest eines schon gezählten verworfenen
 * Rahmens), anfang_fehlt (nach einer Lücke außerhalb eines Rahmens: der nächste Rahmen ohne Anfang wird beim Ende
 * gezählt) */
static void segment(ngm_empfaenger *e, unsigned sn, unsigned anfang, unsigned ende, const uint8_t *d, unsigned n,
                     ngm_rahmen_fn r_fn, void *arg)
{
    if (e->sn_gueltig && sn != e->sn_erw) {
        e->seg_verloren += (sn - e->sn_erw) & 0x3FFu;
        if (e->im_rahmen) {
            e->rahmen_verworfen++;
            e->im_rahmen = 0;
            e->ueberspringen = 1;
        } else {
            e->ueberspringen = 0;
            e->anfang_fehlt = 1;
        }
    }
    e->sn_gueltig = 1;
    e->sn_erw = (uint16_t)((sn + 1u) & 0x3FFu);
    if (anfang) {
        if (e->im_rahmen) {                                 /* Ende fehlte ohne Lücke: Fehler des Senders */
            e->rahmen_verworfen++;
            e->fehler++;
        }
        e->im_rahmen = 1;
        e->fuell = 0;
        e->ueberspringen = 0;
        e->anfang_fehlt = 0;
    } else if (!e->im_rahmen) {
        if (ende) {                                         /* Rahmen ohne Anfang ist zu Ende */
            if (!e->ueberspringen) e->rahmen_verworfen++;
            e->ueberspringen = 0;
            e->anfang_fehlt = 0;
        }
        return;
    }
    if (e->fuell + n > NGM_RAHMEN_MAX) {
        e->rahmen_verworfen++;
        e->fehler++;
        e->im_rahmen = 0;
        e->ueberspringen = ende ? 0u : 1u;
        return;
    }
    memcpy(e->d + e->fuell, d, n);
    e->fuell += n;
    if (ende) {
        e->im_rahmen = 0;
        e->rahmen_ok++;
        if (r_fn) r_fn(arg, e->d, e->fuell);
        e->fuell = 0;
    }
}

/* ------------------------------------------------------------------------------------------------ Umordnung (H11) */
static int ablage_suchen(const ngm_empfaenger *e, unsigned sn)
{
    for (unsigned i = 0; i < NGM_ABLAGE; i++)
        if (e->abl[i].belegt && e->abl[i].sn == sn) return (int)i;
    return -1;
}

static void ablage_abgeben(ngm_empfaenger *e, unsigned i, ngm_rahmen_fn r_fn, void *arg)
{
    ngm_ablage_seg *s = &e->abl[i];
    s->belegt = 0;
    e->abl_n--;
    segment(e, s->sn, s->anfang, s->ende, s->d, s->len, r_fn, arg);
}

/* abgelegte Segmente abgeben, solange das mit der erwarteten Folgenummer da ist */
static void ablage_nachziehen(ngm_empfaenger *e, ngm_rahmen_fn r_fn, void *arg)
{
    while (e->abl_n) {
        int i = ablage_suchen(e, e->sn_erw);
        if (i < 0) break;
        ablage_abgeben(e, (unsigned)i, r_fn, arg);
    }
}

/* alle abgelegten Segmente mit Abstand ≤ bis zur erwarteten Folgenummer in Folge abgeben (was dazwischen fehlt, zählt
 * der Zusammenbau als verloren), dann nachziehen */
static void ablage_bis(ngm_empfaenger *e, unsigned bis, ngm_rahmen_fn r_fn, void *arg)
{
    unsigned basis = e->sn_erw;
    for (;;) {
        int beste = -1;
        unsigned ab_b = 0;
        for (unsigned i = 0; i < NGM_ABLAGE; i++) {
            if (!e->abl[i].belegt) continue;
            unsigned ab = ((unsigned)e->abl[i].sn - basis) & 0x3FFu;
            if (ab > bis) continue;
            if (beste < 0 || ab < ab_b) {
                beste = (int)i;
                ab_b = ab;
            }
        }
        if (beste < 0) break;
        ablage_abgeben(e, (unsigned)beste, r_fn, arg);
    }
    ablage_nachziehen(e, r_fn, arg);
}

static int ablage_aelteste(const ngm_empfaenger *e, uint32_t jetzt)
{
    int beste = -1;
    int32_t alter_b = 0;
    for (unsigned i = 0; i < NGM_ABLAGE; i++) {
        if (!e->abl[i].belegt) continue;
        int32_t alter = (int32_t)(jetzt - e->abl[i].sfz);
        if (beste < 0 || alter > alter_b) {
            beste = (int)i;
            alter_b = alter;
        }
    }
    return beste;
}

/* die Lücken bis zum abgelegten Segment i gelten als verloren */
static void ablage_freigeben(ngm_empfaenger *e, unsigned i, ngm_rahmen_fn r_fn, void *arg)
{
    ablage_bis(e, ((unsigned)e->abl[i].sn - (unsigned)e->sn_erw) & 0x3FFu, r_fn, arg);
}

void ngm_empf_zeit(ngm_empfaenger *e, uint32_t jetzt, ngm_rahmen_fn r_fn, void *arg)
{
    while (e->abl_n) {
        int i = ablage_aelteste(e, jetzt);
        if (i < 0 || (int32_t)(jetzt - e->abl[i].sfz) <= (int32_t)NGM_UMORDNEN_SF) break;   /* Frist H11 */
        e->frist_abgelaufen++;
        ablage_freigeben(e, (unsigned)i, r_fn, arg);
    }
}

void ngm_empf_leeren(ngm_empfaenger *e, ngm_rahmen_fn r_fn, void *arg)
{
    if (e->abl_n) ablage_bis(e, 0x3FFu, r_fn, arg);
}

/* ein Segment aus einem Block: ohne Umordnung gleich in den Zusammenbau (C1), sonst nach H11 */
static void segment_ein(ngm_empfaenger *e, unsigned sn, unsigned anfang, unsigned ende, const uint8_t *d, unsigned n,
                        ngm_rahmen_fn r_fn, void *arg)
{
    if (!e->umordnen) {
        segment(e, sn, anfang, ende, d, n, r_fn, arg);
        return;
    }
    unsigned ab = (sn - (unsigned)e->sn_erw) & 0x3FFu;
    if (ab != 0u && e->abl_n >= NGM_ABLAGE && ab < 512u && ablage_suchen(e, sn) < 0) {
        int i = ablage_aelteste(e, e->jetzt);               /* Ablage voll: das älteste freigeben wie nach Fristablauf */
        e->ablage_voll++;
        if (i >= 0) ablage_freigeben(e, (unsigned)i, r_fn, arg);
        ab = (sn - (unsigned)e->sn_erw) & 0x3FFu;           /* die erwartete Folgenummer ist weitergerückt */
    }
    if (ab == 0u) {                                         /* in Folge: verarbeiten und die Ablage nachziehen */
        segment(e, sn, anfang, ende, d, n, r_fn, arg);
        ablage_nachziehen(e, r_fn, arg);
        return;
    }
    if (ab >= 512u || n > NGM_BLOCK_MAX || ablage_suchen(e, sn) >= 0) {
        e->seg_doppelt++;                                   /* hinter der erwarteten oder schon abgelegt: Doppel */
        return;
    }
    for (unsigned i = 0; i < NGM_ABLAGE; i++) {
        ngm_ablage_seg *s = &e->abl[i];
        if (s->belegt) continue;
        s->belegt = 1;
        s->anfang = (uint8_t)anfang;
        s->ende = (uint8_t)ende;
        s->sn = (uint16_t)sn;
        s->len = (uint16_t)n;
        s->sfz = e->jetzt;
        memcpy(s->d, d, n);
        e->abl_n++;
        e->seg_abgelegt++;
        return;
    }
    e->seg_doppelt++;                                       /* kein Platz (kommt nach dem Freigeben nicht vor) */
}

int ngm_block_zerlegen(const uint8_t *blk, unsigned tbs, ngm_empfaenger *e, ngm_se_fn se_fn, ngm_rahmen_fn r_fn,
                       void *arg)
{
    unsigned n = (tbs >= 2u) ? tbs - 2u : 0u, pos = 0;
    int zahl = 0;
    uint8_t klar[NGM_BLOCK_MAX];
    if (n > NGM_BLOCK_MAX) return -1;
    memcpy(klar, blk, n);                                   /* Weißung abnehmen (Kopf); die Rückrufe bekommen Klartext */
    ngm_block_weissen(klar, n);
    blk = klar;
    while (pos < n) {
        unsigned typ = (unsigned)blk[pos] >> 6;
        if (typ == 3u) break;                               /* Füllung */
        if (typ == 0u) {
            if (pos + 3u > n) return -1;
            unsigned sn = (((unsigned)blk[pos] & 0x3Fu) << 4) | ((unsigned)blk[pos + 1u] >> 4);
            unsigned an = ((unsigned)blk[pos + 1u] >> 3) & 1u, en = ((unsigned)blk[pos + 1u] >> 2) & 1u;
            unsigned l = (((unsigned)blk[pos + 1u] & 3u) << 8) | (unsigned)blk[pos + 2u];
            if (l == 0u || pos + 3u + l > n) return -1;
            if (e) segment_ein(e, sn, an, en, blk + pos + 3u, l, r_fn, arg);
            pos += 3u + l;
            zahl++;
        } else if (typ == 1u) {
            unsigned art = (unsigned)blk[pos] & 0x3Fu;
            int len = ngm_se_laenge(art);
            if (len < 0 || pos + 1u + (unsigned)len > n) return -1;
            if (se_fn) se_fn(arg, art, blk + pos + 1u, (unsigned)len);
            pos += 1u + (unsigned)len;
            zahl++;
        } else {
            return -1;
        }
    }
    return zahl;
}
