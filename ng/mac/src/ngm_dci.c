/* ngm_dci.c - Steuerwort Format Z (PE:66-76), CRC16 ⊕ Kennung, Kode T2 umlaufend und Ratenanpassung zum Ring,
 *             bitgleich zu ng/sim/steuer.py (SP); Wahl des Kandidaten; Bitlagen der Naht PS/PL an einer Stelle.
 *
 * Steuerwort (Plan §2.3): 20 Nutzbit + CRC16 (0x1021, Register 0 am Anfang, Nutzbit MSB zuerst, SP:169-177), die 16
 * Prüfbit XOR Kennung des Empfängers = 36 bit (SP:180-182). Als Zahl: Nutzbit 0 (zuerst gesendet) = Bit 35 des Blocks.
 * Format Z, Nutzbit 0 … 19 = Bit 19 … 0 der Nutzzahl in der Reihenfolge der Tabelle PE:68-76:
 *   [19] R, [18:15] Maske (Bit 15 + k = Schlitz k), [14:11] Stufe, [10:8] HARQ, [7:4] NDI (Bit 4 + k), [3:2] RV-Index,
 *   [1:0] F – so auch ng/fpga/c1_naht.md §7.1. Namen der C-Schnittstelle (ngm_sw, ngm_dci_pack/unpack/block/kennung/
 *   ring) nach c1_naht.md §8.
 * Kode T2 (SP:30-35): Generatoren 0x6D/0x4F (neuestes Bit = Bit 0), Schieberegister startet mit den letzten 6 Bits.
 * Ring (SP:36-44, rm_index(2, 36, 72)): 72 Kodebit, Ringplatz j ← Kodebit RING_W[j] (Strom i, Bit k = i·36 + k); das
 * ist die Tafel sw_perm des PL (Plan §2.1 Nr. 1). Gesendet wird e_j = Ring[j mod 72], j = 0 … 80·AL − 1 (Plan §2.1
 * Nr. 2) – gleich SP anpassen(…, 80·AL). Prüfvektoren: ng/tb/mac_sim/dci_vektoren.txt (aus SP erzeugt, darin die zwei
 * Vektoren aus c1_naht.md §7.2). Ein Ring belegt NGM_RING_BYTES = 16 Byte, Bytes 9 … 15 sind 0 (c1_naht.md §7.2).
 *
 * Bündelung: 1-%-Schwellen je Klasse, gemessen in der neuen Lage (C1.1, ng/sim/ergebnis/steuer_c.txt FOLGERUNGEN 3:
 * T2 fest, (ii-n) = Ablage über Unterrahmen nachgeführt, auf 0,1 dB aufgerundet): K0 AL1 +3,5 (schlechtestes SE: SE2
 * +3,41), AL2 +0,7, AL3 −0,8; KU AL1 +3,3, AL2 +0,8; KT AL1 (SE2) +3,4 dB. Sie ersetzen die Werte der Entwurfslage
 * aus Plan §2.3 (+3,29/+0,42/−0,98, einbau_plan_c.md:134). Regel §1.2 (d) für U2 (Klasse KU) damit ab +0,8 dB
 * (NGM_SCHWELLE_KU_DB, Plan nannte +0,4 – steuer_c.txt FOLGERUNGEN 2: KU mit AL2 braucht +0,75 dB).
 * Lesbar je Klasse (Plan §1.2, neue Lage): K0 alle, KU SE0/SE1/SE0+1, KT nur SE2, KTU/KS nichts.
 * Reihenfolge bei der Wahl (Festlegung): AL1 erst in SE2, dann SE1, dann SE0 – SE0 + SE1 bleiben so am längsten frei
 * für AL2 und für Nutzer in KU, die SE2 nicht hören.
 *
 * Naht (ng/fpga/c1_naht.md §7; die Andockschicht hat dafür eigene Funktionen pl_*, c1_naht.md §8 – die hier sind
 * dieselben Lagen für Prüfstände und Gegenproben):
 *   SW_TAB<p>: Eintrag k in [4k+3:4k] = {valid, kand[2:0]}, [22:16] Ringlänge 72 (§7.3).
 *   Ring k im TXMEM der Parität p ab Byte 448 + 16·k von Schlitz 3 = Offset p·0x800 + 0x7C0 + 0x10·k, Ringbit j = Bit
 *     (j mod 8) von Byte (j div 8) (§7.2).
 *   RX_DESC<p>_LO = Schlitz 0 in [15:0], Schlitz 1 in [31:16]; _HI = Schlitz 2, 3; je {stufe[15:12] (15 = kein Empfang),
 *     rv[11:10], neu[9], platz[8:6], nutzer[5:0]} (§7.4).
 *   Treffer im Paket Typ 10, 8 Byte: Byte 0–4 = block[35:0] (Byte 0 niederwertig), Byte 5 = kand, Byte 6 = Kennungsart,
 *     Byte 7 = 0 (§7.6) – als 64-bit-Wort mit Byte 0 niederwertig: [35:0] block, [42:40] kand, [49:48] Kennungsart.
 *   W5 {kennung[31:16], prozess[15:13], neu[12], sendungen[11:10], platz[9:7], verloren[6:4], 0, maske[2:0]} (§7.5).
 *
 * C3 (C3-Naht ng/fpga/c3_naht.md §1 Nr. 5, §2.2 – §2.4, §10, §12, §13 N14; Arbeitspaket C3.11):
 *   Kode T3 = Faltungskode K = 7, Rate 1/3, umlaufend, Polynome 0x6D, 0x4F, 0x57 (neuestes Bit = Bit 0; SP:249-274) für
 *   drei Blockarten: Steuerwort (36 bit, Ring 108), Systemblock (64 bit, Ring 192), Anfrage (34 bit, Ring 102). Ring =
 *   Strom 0, Strom 1, Strom 2, jeder durch den Teilblock-Verschachteler für D = K (t3_folge = SP teilblock, aus P_TB
 *   gerechnet statt als Tafel): Ringplatz von Kodebit k des Stroms i = perm_K[k] + i·K (C3-Naht §10 Nr. 5; die drei
 *   Tafeln und ihre Prüfsummen rechnet ngm_dci_selbsttest_c3 nach). Der Ring T3 eines Steuerworts beginnt mit seinem
 *   Ring T2 (dieselben ersten 72 bit). Mit python3 gegen ng/sim/steuer.py (kodiere "T3", anpassen) und gegen alle
 *   Vektoren der C3-Naht §15 Nr. 1 – 4 nachgerechnet (2026-11-29, je 300 Zufallsblöcke; Skript flüchtig im Scratchpad).
 *   ABWEICHUNG von C3-Naht §12 ("ngm_dci_ring: Prototyp bleibt; jetzt T3, liefert L = 108"): ngm_dci_ring bleibt der
 *   Kode T2 mit L = 72, der Kode T3 heißt ngm_dci_ring_t3. Grund im Kopf von ngm_typen.h (die Andockschicht des Stands
 *   C2 muss unverändert übersetzen und laufen); der Planer wählt nach ngm_bs_cfg.kode_t3.
 *   Systemblock (§2.2): 48 Nutzbit {rahmen[47:40], zelle[39:32], bs_tx[31:26], ra_ziel[25:20], b_kode[19:18],
 *   si_stand[17:15], sr_periode[14], ra_offen[13], 0[12:0]}, block[63:0] = {Nutzbit, CRC16 (0x1021, Register 0, MSB
 *   zuerst, ohne Verknüpfung)}; Kodebit-Eingang t = block[63 − t].
 *   Anfrage (§2.3): 26 Nutzbit {kennung[25:2], anlass[1:0]}, block[33:0] = {Nutzbit, CRC8 (0x9B, Register 0, MSB zuerst)}.
 *   Gültig ⇔ Prüfsumme stimmt UND block ≠ 0 (§0 Nr. 20: der Dekoder liefert bei Stille den Block aus lauter Nullen, und
 *   der besteht beide Prüfsummen) – ngm_sb_pruefen, ngm_ra_pruefen.
 *   Bündelung (N14): zwei benannte Tafeln – AL_SCHWELLE_T2 (Stand C2, unverändert) und AL_SCHWELLE_T3 ("T3 fest",
 *   seit C3.13 die direkt in (ii-n) gemessenen Werte von C3.3, ng/sim/ergebnis/steuer_c3.txt Teil 3, Initialisierer
 *   wörtlich aus ng/stand/c3_teil1_berichte/c3.3-formen.md; davor die Ableitung von C3.1 mit 3,1/0,0/−1,6, 3,1,
 *   3,0/0,1). Welche gilt, wählt ngm_bs_cfg.kode_t3 über ngm_al_schwelle_kode/ngm_al_bedarf_kode; die Regel
 *   §1.2 (d) für U2 nimmt den Planer aus derselben Tafel (KU/AL2: T2 +0,8 dB, T3 +0,1 dB).
 *   SW_TAB<p> ab C3 (§9, §15 Nr. 5): dazu [12] sb_valid und [31:24] sb_l = 192, wenn der Plan einen Systemblock trägt;
 *   [22:16] = ngm_plan.ring_l (72 oder 108).
 */
#include "ngm_dci.h"

#include <string.h>

/* SP rm_index(2, 36, 72) (ng/sim/steuer.py:249-259), ausgegeben mit python3 am 2026-11-28; ngm_dci_selbsttest rechnet
 * dieselbe Tafel aus dem Teilblock-Verschachteler nach */
static const uint8_t RING_W[NGM_RING_BITS] = {
     5, 21, 13, 29,  9, 25, 17,  1, 33,  7, 23, 15, 31, 11, 27, 19,  3, 35,  4, 20, 12, 28,  8, 24,
    16,  0, 32,  6, 22, 14, 30, 10, 26, 18,  2, 34, 41, 57, 49, 65, 45, 61, 53, 37, 69, 43, 59, 51,
    67, 47, 63, 55, 39, 71, 40, 56, 48, 64, 44, 60, 52, 36, 68, 42, 58, 50, 66, 46, 62, 54, 38, 70 };

/* Spaltentausch des Teilblock-Verschachtelers (TS 36.212 §5.1.4.2.1, SP:236-237) */
static const uint8_t P_TB[32] = { 1, 17, 9, 25, 5, 21, 13, 29, 3, 19, 11, 27, 7, 23, 15, 31,
                                  0, 16, 8, 24, 4, 20, 12, 28, 2, 18, 10, 26, 6, 22, 14, 30 };

/* 1-%-Schwellen T2 fest (ii-n) der neuen Lage in dB, [Klasse K0, KT, KU][AL] (steuer_c.txt FOLGERUNGEN 3);
 * NGM_NICHT_LESBAR = die Klasse liest diese Bündelung nicht. Gilt für ngm_bs_cfg.kode_t3 = 0 (Stand C2). */
#define NGM_NICHT_LESBAR 1e9
static const double AL_SCHWELLE_T2[3][4] = {
    { 0.0, 3.5, 0.7, -0.8 },                                          /* K0 */
    { 0.0, 3.4, NGM_NICHT_LESBAR, NGM_NICHT_LESBAR },                 /* KT: nur SE2 */
    { 0.0, 3.3, 0.8, NGM_NICHT_LESBAR },                              /* KU: SE0, SE1, SE0+1 */
};
/* 1-%-Schwellen T3 fest (ii-n) der neuen Lage in dB, [Klasse K0, KT, KU][AL] – direkt gemessen in C3.3
 * (ng/sim/ergebnis/steuer_c3.txt Teil 3). Maßgebend je Zeile: K0 AL1 = AL1 SE2 +3,11, K0 AL2 −0,07, K0 AL3 −1,59,
 * KT AL1 +3,04, KU AL1 = AL1 SE0 +2,89, KU AL2 +0,08 (auf 0,1 dB aufgerundet). Gilt für ngm_bs_cfg.kode_t3 = 1.
 * Eingetragen in C3.13 (Initialisierer wörtlich aus ng/stand/c3_teil1_berichte/c3.3-formen.md); gegen die Ableitung
 * von C3.1 (tbv_c3.txt N14) ändern sich K0 AL1 3,1 → 3,2, K0 AL3 −1,6 → −1,5 und KU AL1 3,0 → 2,9. */
static const double AL_SCHWELLE_T3[3][4] = {
    { 0.0, 3.2, 0.0, -1.5 },                                          /* K0 */
    { 0.0, 3.1, NGM_NICHT_LESBAR, NGM_NICHT_LESBAR },                 /* KT: nur SE2 */
    { 0.0, 2.9, 0.1, NGM_NICHT_LESBAR },                              /* KU: SE0, SE1, SE0+1 */
};

uint32_t ngm_dci_pack(const ngm_sw *d)
{
    return ((uint32_t)(d->r & 1u) << 19) | ((uint32_t)(d->maske & 15u) << 15) | ((uint32_t)(d->stufe & 15u) << 11) |
           ((uint32_t)(d->harq & 7u) << 8) | ((uint32_t)(d->ndi & 15u) << 4) | ((uint32_t)(d->rv & 3u) << 2) |
           (uint32_t)(d->f & 3u);
}

void ngm_dci_unpack(uint32_t nutz, ngm_sw *d)
{
    d->r     = (uint8_t)((nutz >> 19) & 1u);
    d->maske = (uint8_t)((nutz >> 15) & 15u);
    d->stufe = (uint8_t)((nutz >> 11) & 15u);
    d->harq  = (uint8_t)((nutz >> 8) & 7u);
    d->ndi   = (uint8_t)((nutz >> 4) & 15u);
    d->rv    = (uint8_t)((nutz >> 2) & 3u);
    d->f     = (uint8_t)(nutz & 3u);
}

uint16_t ngm_dci_crc16(uint32_t nutz)
{
    uint32_t reg = 0;
    for (int t = 19; t >= 0; t--) {
        uint32_t fb = ((reg >> 15) ^ (nutz >> (unsigned)t)) & 1u;
        reg = ((reg << 1) & 0xFFFFu) ^ (fb ? 0x1021u : 0u);
    }
    return (uint16_t)reg;
}

uint64_t ngm_dci_block(uint32_t nutz, uint16_t kennung)
{
    nutz &= 0xFFFFFu;
    return ((uint64_t)nutz << 16) | (uint64_t)(uint16_t)(ngm_dci_crc16(nutz) ^ kennung);
}

uint32_t ngm_dci_nutz(uint64_t block)
{
    return (uint32_t)((block >> 16) & 0xFFFFFu);
}

uint16_t ngm_dci_kennung(uint64_t block)
{
    return (uint16_t)(ngm_dci_crc16(ngm_dci_nutz(block)) ^ (uint16_t)(block & 0xFFFFu));
}

static unsigned paritaet7(unsigned x)
{
    x &= 0x7Fu;
    x ^= x >> 4;
    x ^= x >> 2;
    x ^= x >> 1;
    return x & 1u;
}

void ngm_dci_kodieren(uint64_t block, uint8_t strom[2][36])
{
    unsigned b[36], zust = 0;
    for (unsigned t = 0; t < 36u; t++) b[t] = (unsigned)((block >> (35u - t)) & 1u);
    for (unsigned j = 0; j < 6u; j++) zust = (zust << 1) | b[30u + j];        /* letzte 6 Nutzbit (SP:224-225) */
    for (unsigned t = 0; t < 36u; t++) {
        unsigned sr = ((zust << 1) | b[t]) & 0x7Fu;
        strom[0][t] = (uint8_t)paritaet7(sr & 0x6Du);
        strom[1][t] = (uint8_t)paritaet7(sr & 0x4Fu);
        zust = sr & 0x3Fu;
    }
}

unsigned ngm_dci_ring(uint64_t block, uint8_t ring[NGM_RING_BYTES])
{
    uint8_t s[2][36];
    ngm_dci_kodieren(block, s);
    memset(ring, 0, NGM_RING_BYTES);
    for (unsigned j = 0; j < NGM_RING_BITS; j++) {
        unsigned w = RING_W[j];
        if (s[w / 36u][w % 36u]) ring[j >> 3] |= (uint8_t)(1u << (j & 7u));
    }
    return NGM_RING_BITS;
}

unsigned ngm_dci_ringbit(const uint8_t ring[NGM_RING_BYTES], unsigned j)
{
    j %= NGM_RING_BITS;
    return (unsigned)(ring[j >> 3] >> (j & 7u)) & 1u;
}

const uint8_t *ngm_dci_ring_index(void)
{
    return RING_W;
}

int ngm_dci_selbsttest(void)
{
    /* Teilblock-Verschachteler für D = 36: R = 2 Zeilen à 32, 28 Füllstellen vorn, zeilenweise geschrieben, Spalten nach
     * P_TB getauscht, spaltenweise gelesen (SP:241-246); Ring = Strom 0, dann Strom 1, Füllstellen übersprungen */
    int y[64];
    unsigned n = 0, fehler = 0;
    for (unsigned i = 0; i < 64u; i++) y[i] = (i < 28u) ? -1 : (int)(i - 28u);
    for (unsigned st = 0; st < 2u; st++)
        for (unsigned c = 0; c < 32u; c++)
            for (unsigned r = 0; r < 2u; r++) {
                int v = y[32u * r + P_TB[c]];
                if (v < 0) continue;
                if (n >= NGM_RING_BITS || RING_W[n] != st * 36u + (unsigned)v) fehler++;
                n++;
            }
    return (n == NGM_RING_BITS && fehler == 0) ? 0 : 1;
}

/* ------------------------------------------------------------------------------------------------ C3: Kode T3 */
#define T3_K_MAX 64u                                        /* längster Block: Systemblock */

/* Ausgabefolge des Teilblock-Verschachtelers für die K Kodebit eines Stroms (SP:283-288): Ringplatz m des Stroms ←
 * Kodebit v[m]; R = ⌈K/32⌉ Zeilen, R·32 − K Füllstellen vorn, zeilenweise geschrieben, Spalten nach P_TB getauscht,
 * spaltenweise gelesen, Füllstellen übersprungen. Liefert die Zahl der Einträge (= K). */
static unsigned t3_folge(unsigned K, uint8_t v[T3_K_MAX])
{
    unsigned R = (K + 31u) / 32u, fuell = R * 32u - K, n = 0;
    for (unsigned c = 0; c < 32u; c++)
        for (unsigned r = 0; r < R; r++) {
            unsigned i = 32u * r + P_TB[c];
            if (i < fuell || n >= T3_K_MAX) continue;
            v[n++] = (uint8_t)(i - fuell);
        }
    return n;
}

/* Block mit K bit (Bit K − 1 geht zuerst in den Kodierer) → Ring mit 3·K bit in bytes Byte (Rest 0); liefert die
 * Ringlänge, 0 bei unzulässigem K */
static unsigned t3_ring(uint64_t block, unsigned K, uint8_t *ring, unsigned bytes)
{
    uint8_t s3[3][T3_K_MAX], v[T3_K_MAX];
    unsigned zust = 0;
    memset(ring, 0, bytes);
    memset(s3, 0, sizeof s3);
    memset(v, 0, sizeof v);
    if (K < 6u || K > T3_K_MAX || 3u * K > 8u * bytes || t3_folge(K, v) != K) return 0u;
    for (unsigned j = 0; j < 6u; j++) zust = (zust << 1) | (unsigned)((block >> (5u - j)) & 1u);   /* die letzten 6 Blockbit */
    for (unsigned t = 0; t < K; t++) {
        unsigned reg = ((zust << 1) | (unsigned)((block >> (K - 1u - t)) & 1u)) & 0x7Fu;
        s3[0][t] = (uint8_t)paritaet7(reg & 0x6Du);
        s3[1][t] = (uint8_t)paritaet7(reg & 0x4Fu);
        s3[2][t] = (uint8_t)paritaet7(reg & 0x57u);
        zust = reg & 0x3Fu;
    }
    for (unsigned i = 0; i < 3u; i++)
        for (unsigned m = 0; m < K; m++)
            if (s3[i][v[m] & 63u]) {
                unsigned j = i * K + m;
                ring[j >> 3] |= (uint8_t)(1u << (j & 7u));
            }
    return 3u * K;
}

/* Prüfbits über die n Nutzbit von nutz (höchstwertiges zuerst), Polynom poly der Breite w, Register 0 (SP:211-219) */
static unsigned crc_msb(uint64_t nutz, unsigned n, unsigned poly, unsigned w)
{
    unsigned reg = 0, maske = (1u << w) - 1u;
    for (unsigned t = n; t-- > 0u;) {
        unsigned fb = ((reg >> (w - 1u)) ^ (unsigned)(nutz >> t)) & 1u;
        reg = ((reg << 1) & maske) ^ (fb ? poly : 0u);
    }
    return reg;
}

unsigned ngm_dci_ring_t3(uint64_t block, uint8_t ring[NGM_RING_BYTES])
{
    return t3_ring(block & 0xFFFFFFFFFULL, 36u, ring, NGM_RING_BYTES);
}

unsigned ngm_t3_ringbit(const uint8_t *ring, unsigned l, unsigned j)
{
    if (l == 0u) return 0u;
    j %= l;
    return (unsigned)(ring[j >> 3] >> (j & 7u)) & 1u;
}

/* ---- Systemblock (C3-Naht §2.2) */
uint64_t ngm_sb_pack(const ngm_sb *s)
{
    return ((uint64_t)s->rahmen << 40) | ((uint64_t)s->zelle << 32) | ((uint64_t)(s->bs_tx & 63u) << 26) |
           ((uint64_t)(s->ra_ziel & 63u) << 20) | ((uint64_t)(s->b_kode & 3u) << 18) |
           ((uint64_t)(s->si_stand & 7u) << 15) | ((uint64_t)(s->sr_periode & 1u) << 14) |
           ((uint64_t)(s->ra_offen & 1u) << 13);
}

void ngm_sb_unpack(uint64_t nutz, ngm_sb *s)
{
    s->rahmen     = (uint8_t)((nutz >> 40) & 0xFFu);
    s->zelle      = (uint8_t)((nutz >> 32) & 0xFFu);
    s->bs_tx      = (uint8_t)((nutz >> 26) & 63u);
    s->ra_ziel    = (uint8_t)((nutz >> 20) & 63u);
    s->b_kode     = (uint8_t)((nutz >> 18) & 3u);
    s->si_stand   = (uint8_t)((nutz >> 15) & 7u);
    s->sr_periode = (uint8_t)((nutz >> 14) & 1u);
    s->ra_offen   = (uint8_t)((nutz >> 13) & 1u);
}

uint64_t ngm_sb_block(uint64_t nutz)
{
    nutz &= 0xFFFFFFFFFFFFULL;
    return (nutz << 16) | (uint64_t)crc_msb(nutz, 48u, 0x1021u, 16u);
}

uint64_t ngm_sb_nutz(uint64_t block)
{
    return block >> 16;
}

int ngm_sb_pruefen(uint64_t block)
{
    return block != 0u && crc_msb(block >> 16, 48u, 0x1021u, 16u) == (unsigned)(block & 0xFFFFu);
}

unsigned ngm_sb_ring(uint64_t block, uint8_t ring[NGM_SB_RING_BYTES])
{
    return t3_ring(block, 64u, ring, NGM_SB_RING_BYTES);
}

/* ---- Anfrage (C3-Naht §2.3) */
uint32_t ngm_ra_pack(uint32_t kennung24, unsigned anlass)
{
    return ((kennung24 & 0xFFFFFFu) << 2) | (uint32_t)(anlass & 3u);
}

void ngm_ra_unpack(uint32_t nutz, uint32_t *kennung24, unsigned *anlass)
{
    if (kennung24) *kennung24 = (nutz >> 2) & 0xFFFFFFu;
    if (anlass) *anlass = nutz & 3u;
}

uint64_t ngm_ra_block(uint32_t nutz)
{
    nutz &= 0x3FFFFFFu;
    return ((uint64_t)nutz << 8) | (uint64_t)crc_msb(nutz, 26u, 0x9Bu, 8u);
}

uint32_t ngm_ra_nutz(uint64_t block)
{
    return (uint32_t)((block >> 8) & 0x3FFFFFFu);
}

int ngm_ra_pruefen(uint64_t block)
{
    block &= 0x3FFFFFFFFULL;
    return block != 0u && crc_msb(block >> 8, 26u, 0x9Bu, 8u) == (unsigned)(block & 0xFFu);
}

unsigned ngm_ra_ring(uint64_t block, uint8_t ring[NGM_RING_BYTES])
{
    return t3_ring(block & 0x3FFFFFFFFULL, 34u, ring, NGM_RING_BYTES);
}

/* Tafeln perm_K (Kodebit → Ringplatz im Strom) gegen die Prüfsummen der C3-Naht §15 Nr. 4, Ring T3 = Ring T2 in den
 * ersten 72 bit, erster Vektor der Naht §15 Nr. 1, Block aus lauter Nullen ungültig; 0 = alles stimmt */
int ngm_dci_selbsttest_c3(void)
{
    static const struct {
        unsigned K, summe;
    } S[3] = { { 36u, 15759u }, { 64u, 6621u }, { 34u, 16758u } };
    static const uint8_t R1[NGM_RING_LEN_T3] = { 0xa9, 0x52, 0xde, 0xf8, 0x37, 0x1b, 0xee, 0xcc, 0x1c, 0x61, 0x7a, 0x89,
                                                 0x69, 0x03 };
    uint8_t t2[NGM_RING_BYTES], t3[NGM_RING_BYTES];
    uint64_t b = ngm_dci_block(0x8A153u, 0x1234u);
    unsigned fehler = 0;
    for (unsigned a = 0; a < 3u; a++) {
        uint8_t v[T3_K_MAX], perm[T3_K_MAX];
        unsigned K = S[a].K;
        unsigned long summe = 0;
        memset(v, 0, sizeof v);
        memset(perm, 0, sizeof perm);
        if (t3_folge(K, v) != K) {
            fehler++;
            continue;
        }
        for (unsigned m = 0; m < K; m++) perm[v[m] & 63u] = (uint8_t)m;
        for (unsigned c = 0; c < 3u * K; c++) summe += (unsigned long)((unsigned)perm[c % K] + (c / K) * K) * (c + 1u);
        if (summe % 65521ul != S[a].summe) fehler++;
    }
    if (ngm_dci_ring(b, t2) != NGM_RING_BITS || ngm_dci_ring_t3(b, t3) != NGM_RING_BITS_T3) fehler++;
    if (memcmp(t2, t3, NGM_RING_LEN) != 0 || memcmp(t3, R1, NGM_RING_LEN_T3) != 0 || t3[14] != 0u || t3[15] != 0u) fehler++;
    if (ngm_sb_pruefen(0u) || ngm_ra_pruefen(0u) || !ngm_sb_pruefen(ngm_sb_block(1u)) || !ngm_ra_pruefen(ngm_ra_block(1u)))
        fehler++;
    return fehler ? 1 : 0;
}

/* ------------------------------------------------------------------------------------------------ Bündelung */
unsigned ngm_kand_al(unsigned kand)
{
    static const uint8_t AL[NGM_KAND_ZAHL] = { 1, 1, 1, 2, 3 };
    return (kand < NGM_KAND_ZAHL) ? AL[kand] : 0u;
}

unsigned ngm_kand_se_maske(unsigned kand)
{
    static const uint8_t M[NGM_KAND_ZAHL] = { 1, 2, 4, 3, 7 };
    return (kand < NGM_KAND_ZAHL) ? M[kand] : 0u;
}

unsigned ngm_klasse_lesbar(unsigned klasse)
{
    switch (klasse) {
    case NGM_K0: return 0x1Fu;
    case NGM_KT: return 1u << NGM_KAND_SE2;
    case NGM_KU: return (1u << NGM_KAND_SE0) | (1u << NGM_KAND_SE1) | (1u << NGM_KAND_SE01);
    default:     return 0u;                                  /* KTU, KS: kein Wort (Plan §1.2) */
    }
}

double ngm_al_schwelle(unsigned klasse, unsigned al)
{
    return (klasse <= NGM_KU && al >= 1u && al <= 3u) ? AL_SCHWELLE_T2[klasse][al] : NGM_NICHT_LESBAR;
}

unsigned ngm_al_bedarf(double snr_eff_db, unsigned klasse)
{
    for (unsigned al = 1; al <= 3u; al++)
        if (ngm_al_schwelle(klasse, al) <= snr_eff_db) return al;   /* NAN: kein Vergleich wahr → 3 */
    return 3u;
}

/* C3 (N14): dieselben zwei Fragen für den Kode der Steuerworte, NGM_KODE_T2 oder NGM_KODE_T3 (ngm_bs_cfg.kode_t3) */
double ngm_al_schwelle_kode(unsigned kode, unsigned klasse, unsigned al)
{
    if (kode != NGM_KODE_T3) return ngm_al_schwelle(klasse, al);
    return (klasse <= NGM_KU && al >= 1u && al <= 3u) ? AL_SCHWELLE_T3[klasse][al] : NGM_NICHT_LESBAR;
}

unsigned ngm_al_bedarf_kode(unsigned kode, double snr_eff_db, unsigned klasse)
{
    for (unsigned al = 1; al <= 3u; al++)
        if (ngm_al_schwelle_kode(kode, klasse, al) <= snr_eff_db) return al;   /* NAN: kein Vergleich wahr → 3 */
    return 3u;
}

int ngm_kand_waehlen(unsigned se_frei, unsigned klasse, unsigned al_min)
{
    static const uint8_t FOLGE[NGM_KAND_ZAHL] = { NGM_KAND_SE2, NGM_KAND_SE1, NGM_KAND_SE0, NGM_KAND_SE01,
                                                  NGM_KAND_SE012 };
    unsigned lesbar = ngm_klasse_lesbar(klasse);
    if (al_min < 1u) al_min = 1u;
    for (unsigned i = 0; i < NGM_KAND_ZAHL; i++) {
        unsigned k = FOLGE[i], m = ngm_kand_se_maske(k);
        if (ngm_kand_al(k) < al_min || !((lesbar >> k) & 1u)) continue;
        if ((se_frei & m) == m) return (int)k;
    }
    return -1;
}

/* ------------------------------------------------------------------------------------------------ Naht */
uint32_t ngm_sw_tab_wort(const ngm_plan *p)
{
    uint32_t w = (uint32_t)((p->ring_l ? p->ring_l : NGM_RING_BITS) & 0x7Fu) << 16;   /* C3: 72 oder 108 (Kopf) */
    for (unsigned k = 0; k < NGM_SW_MAX; k++)
        if (p->sw[k].gueltig) w |= (8u | (p->sw[k].kand & 7u)) << (4u * k);
    if (p->sb.gueltig) w |= (1u << 12) | ((uint32_t)NGM_SB_RING_BITS << 24);          /* C3: sb_valid, sb_l = 192 */
    return w;
}

uint32_t ngm_sw_ring_adresse(unsigned par, unsigned k)
{
    return (par & 1u) * 0x800u + 0x7C0u + 0x10u * k;
}

uint16_t ngm_rx_desc_eintrag(const ngm_ul_eintrag *e)
{
    if (!e->gueltig) return (uint16_t)(NGM_STUFE_KEINE << 12);
    return (uint16_t)(((e->stufe & 15u) << 12) | ((e->rv & 3u) << 10) | ((e->neu & 1u) << 9) | ((e->platz & 7u) << 6) |
                      (e->nutzer & 63u));
}

uint32_t ngm_rx_desc_lo(const ngm_plan *p)
{
    return (uint32_t)ngm_rx_desc_eintrag(&p->ul[0]) | ((uint32_t)ngm_rx_desc_eintrag(&p->ul[1]) << 16);
}

uint32_t ngm_rx_desc_hi(const ngm_plan *p)
{
    return (uint32_t)ngm_rx_desc_eintrag(&p->ul[2]) | ((uint32_t)ngm_rx_desc_eintrag(&p->ul[3]) << 16);
}

void ngm_treffer_aus_bytes(const uint8_t b[8], ngm_treffer *t)
{
    uint64_t w = 0;
    for (unsigned i = 0; i < 8u; i++) w |= (uint64_t)b[i] << (8u * i);
    t->block = w & 0xFFFFFFFFFULL;
    t->kand  = (uint8_t)((w >> 40) & 7u);
    t->art   = (uint8_t)((w >> 48) & 3u);
}

void ngm_treffer_in_bytes(const ngm_treffer *t, uint8_t b[8])
{
    uint64_t w = (t->block & 0xFFFFFFFFFULL) | ((uint64_t)(t->kand & 7u) << 40) | ((uint64_t)(t->art & 3u) << 48);
    for (unsigned i = 0; i < 8u; i++) b[i] = (uint8_t)(w >> (8u * i));
}

void ngm_w5_zerlegen(uint32_t w5, ngm_w5 *f)
{
    f->kennung   = (uint16_t)(w5 >> 16);
    f->prozess   = (uint8_t)((w5 >> 13) & 7u);
    f->neu       = (uint8_t)((w5 >> 12) & 1u);
    f->sendungen = (uint8_t)((w5 >> 10) & 3u);
    f->platz     = (uint8_t)((w5 >> 7) & 7u);
    f->verloren  = (uint8_t)((w5 >> 4) & 7u);
    f->maske     = (uint8_t)(w5 & 7u);
}

/* ------------------------------------------------------------------------------------------------ C4 (C4-Naht §2.3, §2.4) */
/* Format G: Platz i in n[19 − 5i : 15 − 5i] = {tpc[1:0], ta[2:0]} (ta s3 in 1/8, −4 … +3); "kein Befehl" = 01000 */
uint32_t ngm_gw_pack(const ngm_gw *g)
{
    uint32_t n = 0;
    for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) {
        int ta = g->ta[i] < -4 ? -4 : (g->ta[i] > 3 ? 3 : g->ta[i]);
        uint32_t v = ((uint32_t)(g->tpc[i] & 3u) << 3) | ((uint32_t)ta & 7u);
        n |= v << (15u - 5u * i);
    }
    return n;
}

void ngm_gw_unpack(uint32_t n, ngm_gw *g)
{
    for (unsigned i = 0; i < NGM_GRUPPE_PLAETZE; i++) {
        unsigned v = (n >> (15u - 5u * i)) & 31u, t = v & 7u;
        g->tpc[i] = (uint8_t)(v >> 3);
        g->ta[i] = (int8_t)(t >= 4u ? (int)t - 8 : (int)t);
    }
}

uint16_t ngm_gruppe_kennung(unsigned g)
{
    return g < NGM_GRUPPEN ? (uint16_t)(NGM_EK_GRUPPE0 + g) : 0u;
}

/* Naht §2.4: gültig sind nur P = 1, 2, 4, … 64 und V < P; das UE sondiert in UL m, wenn K_BS(m) mod P = V */
int ngm_sond_faellig(unsigned k_bs, unsigned periode, unsigned versatz)
{
    if (periode == 0u || periode > 64u || (periode & (periode - 1u)) != 0u || versatz >= periode) return 0;
    return (k_bs % periode) == versatz;
}
