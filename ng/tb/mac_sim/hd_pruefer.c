/* hd_pruefer.c - unabhängiger Prüfer der BS-Pläne (ng/tb/mac_sim), geschrieben ohne die Planerquellen
 *
 * Grundlage sind nur das Luftformat und die Zeiten des PL, nicht die Klassen oder Regeln des Planers:
 *   - Format Z (PE:68-76) unmittelbar aus den 20 Nutzbit: R = Bit 19, Maske = Bit 18 … 15, Stufe = Bit 14 … 11.
 *   - Kandidaten 0 SE0, 1 SE1, 2 SE2, 3 SE0+1, 4 SE0+1+2 (Plan §3 SW_TAB); SE0 = DL 0, SE1 = DL 1, SREF = DL 2,
 *     SE2 = DL 3 (Plan §1.1). Wer ein Wort lesen soll, braucht die Symbole seines Kandidaten und die SREF.
 *   - Datenschlitze DL ab Symbol 4/19/34/49, UL ab Symbol 0/15/34/49, je 14 Symbole (Referenz + 13 Daten).
 *   - In Unterrahmen 0 braucht jedes angemeldete UE DL 59 … 62 (S0a, S0b, S1, Sync-Info).
 *   - Zeiten in Abtastwerten am Kerneingang des UE, 0 = Beginn von DL-Symbol 0 des Unterrahmens K: Empfangsfenster von
 *     DL-Symbol s = [68s + 2, 68s + 66) (FFT 64, um RUECK = 2 in die Schutzzeit, ng/sim/schlitz_fest.py:34, 172);
 *     UL-Symbol u von UL-Unterrahmen K + d liegt gleichzeitig mit DL-Symbol u + 34 (ARCH:475-476), das UE sendet um den
 *     Vorlauf V = UL_OFFSET_SMP + TIMING_ADVANCE früher: Signal [68(64d + u0 + 34) − V, 68(64d + u1 + 35) − V);
 *     PTT 68 Abtastwerte davor bis 34 danach (fpga_ng/sw/phy_pl.h:69-70).
 *   - Verstoß "Halbduplex": ein gebrauchtes Empfangsfenster schneidet die eigene Sendung (UL K − 1 aus dem Vorplan,
 *     UL K aus dem Plan). Schneidet es nur den PTT-Vor- oder Nachlauf, wird das gezählt, ist aber erlaubt (auf dem
 *     LibreSDR sperrt PTT den Empfang nicht, Plan §1.2). Gebraucht sind die SE der eigenen Worte samt SREF, die eigenen
 *     DL-Schlitze und – seit C1.14 – Wort und Schlitz der Rundsendung (EK 0xFFFF): der Planer sagt zu, sie nur dort zu
 *     senden, wo jeder angemeldete Nutzer hört (ngm_plan.c).
 *   - Planregeln: höchstens 3 Worte, SE nicht doppelt, Kennung bekannt, je Kennung und Richtung ein Wort (Regel f),
 *     jeder belegte Schlitz von genau einem Wort mit gleicher Stufe gedeckt und umgekehrt, Unterrahmen 0 ohne D3, U1, U3,
 *     Anmeldeantwort mit AL3. Töne und Sondierung gibt es in C1 nicht; die Regeln (a), (b), (e) prüft der Prüfer deshalb
 *     über das Halbduplex der Symbole erst, wenn die Pläne sie enthalten (C2).
 *
 * C2, Töne T1 (UL 14) und T2 (UL 30) – nur für Nutzer mit hd_nutzer.ton; Grundlage ist die Regel des UE-PL (C2-Naht
 * ng/fpga/c2_naht.md §2.3, §2.5, §5.3), nicht der Planer. EK-Schlitz = DL-Schlitz mit der EK des Nutzers.
 *   - T2 von UL K − 1 liegt bei DL K/0: Sendung [−V, 68 − V). Das UE fordert dafür die PTT an, wenn seine Art E oder B
 *     ist und es einen EK-Schlitz in D0 … D2 von DL K − 1 oder in D3 von DL K − 2 hatte. Dann liest es im Steuerbereich
 *     von K nur SE2 (job_maske 100, Klasse KT): ein Wort an diesen Nutzer – auch die Rundsendung, die jeder hören soll –
 *     in SE0/SE1 ist HD_KLASSE (SE0 fällt zudem meist in die Sendung selbst: HD_HALBDUPLEX).
 *   - T2 von UL K liegt bei DL K + 1/0: Sendung [68·64 − V, 68·65 − V), wenn Art E/B und EK-Schlitz in D0 … D2 von DL K
 *     oder D3 von DL K − 1. U2 von UL K an denselben Nutzer ist HD_REGEL_A (er läse in K + 1 kein Wort mehr).
 *   - T1 von UL K liegt bei DL K/48: Sendung [68·48 − V, 68·49 − V), wenn Art F und EK-Schlitz in D0/D1 von DL K und in
 *     D2/D3 von DL K nichts für ihn steht. Steht dort doch etwas – ein EK-Schlitz oder die Rundsendung –, sendet das
 *     PL in T1 nichts und die Quittung entfällt: HD_ART_F. (Eine Anforderung in T1 hängt am Verkehr des UE und nicht am
 *     Plan; das PL hält sie selbst zurück, solange in D2/D3 etwas zugeteilt ist.)
 *   - Art B: EK-Schlitz in D3 von DL K − 1 und in D0 … D2 von DL K ist HD_REGEL_G (C2-Naht H9).
 *   Die Tonsendungen zählen wie Datenschlitze als eigene Sendung beim Vergleich mit den gebrauchten Empfangsfenstern.
 *   Mehr als ein DL-Wort je Nutzer und Unterrahmen bleibt HD_DOPPEL (für B/F verlangt es H9, der Planer hält es für alle).
 *
 * C4b, Sondierung und Format G (C4-Naht §2.2, §2.3; Grundlage Luftformat und Zeiten, nicht der Planer):
 *   - Sondierung: nennt der Plan K − 1 einen Nutzer u (sond_gueltig), sendet u in UL K − 1 das Symbol 32 ↔ DL K/2 (SREF):
 *     Sendung [2·68 − V, 3·68 − V). Ein Wort an u oder an die Rundsendung in K ist dann HD_KLASSE ("Klasse KS": ohne SREF
 *     wertet das PL kein Wort aus); die Sendung zählt außerdem beim Vergleich mit den Empfangsfenstern.
 *   - Format G: ein Wort mit Kennung 0xFFF0 + g (g < 14) hat keine Schlitze (Maske und Zuordnung werden nicht geprüft, die
 *     Kennung gilt als bekannt). Jeder Nutzer u = 4g + i, dessen Platz i einen Befehl trägt (≠ 01000), braucht SE und SREF des
 *     Worts wie ein eigenes Wort (Halbduplex, Klasse KT, KS).
 */
#include "hd_pruefer.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#define SYM       68L
#define FENSTER_A 2L
#define FENSTER_E 66L
#define PTT_LEAD  68L
#define PTT_TAIL  34L
#define SREF      2

static const int UL_ANF[4] = { 0, 15, 34, 49 };
static const int DL_ANF[4] = { 4, 19, 34, 49 };
static const int SE_SYM[3] = { 0, 1, 3 };
static const unsigned KAND_SE[5] = { 1, 2, 4, 3, 7 };
static const unsigned KAND_AL[5] = { 1, 1, 1, 2, 3 };

static void verstoss(hd_stat *st, int regel, uint32_t K, const char *fmt, ...)
{
    st->v[regel]++;
    if (st->erster[0]) return;
    char t[180];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(t, sizeof t, fmt, ap);
    va_end(ap);
    snprintf(st->erster, sizeof st->erster, "Unterrahmen %u: %s", (unsigned)K, t);
}

/* C4b: Wort Format G? Liefert g oder −1 */
static int gw_gruppe(uint16_t ken)
{
    return (ken >= NGM_EK_GRUPPE0 && ken < NGM_EK_GRUPPE0 + NGM_GRUPPEN) ? (int)(ken - NGM_EK_GRUPPE0) : -1;
}

/* C4b: trägt das Wort s für den Nutzer u einen Befehl (Format G, Platz u mod 4 der Gruppe u div 4)? */
static int gw_befehl(const ngm_sw_eintrag *s, unsigned u)
{
    int g = gw_gruppe(s->kennung);
    if (g < 0 || u / NGM_GRUPPE_PLAETZE != (unsigned)g) return 0;
    unsigned i = u % NGM_GRUPPE_PLAETZE, v = (s->nutz >> (15u - 5u * i)) & 31u;
    return v != 8u;                                        /* 01000 = kein Befehl */
}

static int nutzer_zu_ek(const hd_nutzer n[NGM_NUTZER_MAX], uint16_t ek)
{
    if (!ek) return -1;
    for (int i = 0; i < (int)NGM_NUTZER_MAX; i++)
        if (n[i].ek == ek) return i;
    return -1;
}

/* C2: hat der Plan q (oder NULL) im Schlitz D_k einen Block mit dieser EK? */
static int ek_dl(const ngm_plan *q, unsigned k, uint16_t ek)
{
    return q && q->dl[k].gueltig && q->dl[k].kennung == ek;
}

void hd_pruefen(hd_stat *st, const ngm_plan *p, const ngm_plan *vor, const hd_nutzer n[NGM_NUTZER_MAX])
{
    hd_pruefen_c2(st, p, vor, NULL, n);
}

void hd_pruefen_c2(hd_stat *st, const ngm_plan *p, const ngm_plan *vor, const ngm_plan *vor2,
                   const hd_nutzer n[NGM_NUTZER_MAX])
{
    uint32_t K = p->sfz;
    int sf0 = (K % 8u) == 0u;
    unsigned se = 0;
    unsigned w_r[NGM_SW_MAX], w_maske[NGM_SW_MAX], w_stufe[NGM_SW_MAX];
    st->plaene++;
    if (vor && vor->sfz != K - 1u) vor = NULL;
    if (vor2 && vor2->sfz != K - 2u) vor2 = NULL;

    /* Worte */
    for (unsigned i = 0; i < NGM_SW_MAX; i++) {
        const ngm_sw_eintrag *s = &p->sw[i];
        w_r[i] = (s->nutz >> 19) & 1u;
        w_maske[i] = (s->nutz >> 15) & 15u;
        w_stufe[i] = (s->nutz >> 11) & 15u;
        if (!s->gueltig) continue;
        st->worte++;
        if (s->kand > 4u) {
            verstoss(st, HD_WORTE, K, "Kandidat %u", (unsigned)s->kand);
            continue;
        }
        if (se & KAND_SE[s->kand]) verstoss(st, HD_WORTE, K, "SE doppelt belegt (Kandidat %u)", (unsigned)s->kand);
        se |= KAND_SE[s->kand];
        st->al[KAND_AL[s->kand]]++;
        if (s->kennung == NGM_EK_ANMELD && s->kand != 4u)
            verstoss(st, HD_ANMELD, K, "Anmeldeantwort mit Kandidat %u statt AL3", (unsigned)s->kand);
        if (s->kennung != NGM_EK_RUND && s->kennung != NGM_EK_ANMELD && gw_gruppe(s->kennung) < 0 &&
            nutzer_zu_ek(n, s->kennung) < 0)
            verstoss(st, HD_KENNUNG, K, "Wort an unbekannte Kennung 0x%04x", (unsigned)s->kennung);
        for (unsigned j = 0; j < i; j++)
            if (p->sw[j].gueltig && p->sw[j].kennung == s->kennung && w_r[j] == w_r[i])
                verstoss(st, HD_DOPPEL, K, "zwei Worte an 0x%04x, R = %u", (unsigned)s->kennung, w_r[i]);
        if (gw_gruppe(s->kennung) >= 0) continue;          /* C4b: Format G hat keine Schlitze (Kopf) */
        if (!w_maske[i]) verstoss(st, HD_ZUORDNUNG, K, "Wort an 0x%04x ohne Schlitz", (unsigned)s->kennung);
        for (unsigned k = 0; k < 4u; k++) {
            if (!((w_maske[i] >> k) & 1u)) continue;
            if (w_r[i] == 0u) {
                const ngm_dl_eintrag *d = &p->dl[k];
                if (!d->gueltig || d->kennung != s->kennung || d->stufe != w_stufe[i])
                    verstoss(st, HD_ZUORDNUNG, K, "DL-Wort an 0x%04x nennt D%u, der Plan hat dort %s", (unsigned)s->kennung,
                             k, d->gueltig ? "anderes" : "nichts");
            } else {
                const ngm_ul_eintrag *u = &p->ul[k];
                if (!u->gueltig || u->nutzer >= NGM_NUTZER_MAX || n[u->nutzer].ek != s->kennung ||
                    u->kennung != s->kennung || u->stufe != w_stufe[i])
                    verstoss(st, HD_ZUORDNUNG, K, "UL-Wort an 0x%04x nennt U%u, der Plan hat dort %s", (unsigned)s->kennung,
                             k, u->gueltig ? "anderes" : "nichts");
            }
        }
    }
    for (unsigned k = 0; k < 4u; k++) {
        if (p->dl[k].gueltig) {
            unsigned c = 0;
            for (unsigned i = 0; i < NGM_SW_MAX; i++)
                if (p->sw[i].gueltig && w_r[i] == 0u && ((w_maske[i] >> k) & 1u) && p->sw[i].kennung == p->dl[k].kennung) c++;
            if (c != 1u) verstoss(st, HD_ZUORDNUNG, K, "D%u von %u Worten gedeckt", k, c);
        }
        if (p->ul[k].gueltig) {
            unsigned c = 0;
            for (unsigned i = 0; i < NGM_SW_MAX; i++)
                if (p->sw[i].gueltig && w_r[i] == 1u && ((w_maske[i] >> k) & 1u) && p->sw[i].kennung == p->ul[k].kennung) c++;
            if (c != 1u) verstoss(st, HD_ZUORDNUNG, K, "U%u von %u Worten gedeckt", k, c);
        }
    }
    if (sf0 && (p->dl[3].gueltig || p->ul[1].gueltig || p->ul[3].gueltig))
        verstoss(st, HD_SF0, K, "Unterrahmen 0 mit D3/U1/U3 (%d/%d/%d)", p->dl[3].gueltig, p->ul[1].gueltig,
                 p->ul[3].gueltig);

    /* Halbduplex je Nutzer */
    for (unsigned u = 0; u < NGM_NUTZER_MAX; u++) {
        if (!n[u].bekannt || !n[u].ek) continue;
        uint16_t ek = n[u].ek;
        long V = n[u].vorlauf;
        uint64_t brauch = 0;
        unsigned worte_u = 0;
        /* C4b: Sondierung in UL K − 1 (Kopf) */
        int ks = vor && vor->sond_gueltig && vor->sond_nutzer == u;
        for (unsigned i = 0; i < NGM_SW_MAX; i++) {
            const ngm_sw_eintrag *s = &p->sw[i];
            int g = s->gueltig && gw_befehl(s, u);         /* C4b: Format G mit Befehl für u */
            if (!s->gueltig || (s->kennung != ek && s->kennung != NGM_EK_RUND && !g) || s->kand > 4u) continue;
            if (s->kennung == ek || g) worte_u++;
            if (ks)
                verstoss(st, HD_KLASSE, K, "Nutzer %u (EK 0x%04x) sondiert in UL %u: Wort an 0x%04x in Klasse KS", u,
                         (unsigned)ek, (unsigned)(K - 1u), (unsigned)s->kennung);
            for (unsigned e = 0; e < 3u; e++)
                if ((KAND_SE[s->kand] >> e) & 1u) brauch |= 1ULL << SE_SYM[e];
            brauch |= 1ULL << SREF;
        }
        for (unsigned k = 0; k < 4u; k++)               /* eigene Schlitze und Rundsendung (jeder Nutzer hört sie) */
            if (p->dl[k].gueltig && (p->dl[k].kennung == ek || p->dl[k].kennung == NGM_EK_RUND))
                for (int s = DL_ANF[k]; s < DL_ANF[k] + 14; s++) brauch |= 1ULL << s;
        if (sf0)
            for (int s = 59; s <= 62; s++) brauch |= 1ULL << s;
        /* C2: Tonsymbole dieses Nutzers nach der Regel des UE-PL (Kopf) */
        int eb = n[u].ton && (n[u].qart == (int)NGM_QART_E || n[u].qart == (int)NGM_QART_B);
        int t2_vor = eb && (ek_dl(vor, 0, ek) || ek_dl(vor, 1, ek) || ek_dl(vor, 2, ek) || ek_dl(vor2, 3, ek));
        int d02 = ek_dl(p, 0, ek) || ek_dl(p, 1, ek) || ek_dl(p, 2, ek);
        int t2_jetzt = eb && (d02 || ek_dl(vor, 3, ek));
        int f_dl = n[u].ton && n[u].qart == (int)NGM_QART_F && (ek_dl(p, 0, ek) || ek_dl(p, 1, ek));
        int e23 = ek_dl(p, 2, ek) || ek_dl(p, 3, ek) || ek_dl(p, 2, NGM_EK_RUND) || ek_dl(p, 3, NGM_EK_RUND);
        int t1_jetzt = f_dl && !e23;
        if (t2_jetzt && p->ul[2].gueltig && p->ul[2].nutzer == u && p->ul[2].kennung == ek)
            verstoss(st, HD_REGEL_A, K, "Nutzer %u (EK 0x%04x) sendet in T2 von UL %u und bekommt U2", u, (unsigned)ek,
                     (unsigned)K);
        if (n[u].ton && n[u].qart == (int)NGM_QART_B && ek_dl(vor, 3, ek) && d02)
            verstoss(st, HD_REGEL_G, K, "Nutzer %u (EK 0x%04x, Art B): D3 im Vorgänger und D0–D2 hier", u, (unsigned)ek);
        if (n[u].ton && n[u].qart == (int)NGM_QART_F && (ek_dl(p, 2, ek) || ek_dl(p, 3, ek)))
            verstoss(st, HD_ART_F, K, "Nutzer %u (EK 0x%04x, Art F) bekommt D2/D3", u, (unsigned)ek);
        else if (f_dl && e23)
            verstoss(st, HD_ART_F, K, "Nutzer %u (EK 0x%04x, Art F): D0/D1 neben einer Rundsendung in D2/D3, T1 bliebe "
                     "leer", u, (unsigned)ek);
        if (t2_vor) {                                       /* Klasse KT: nur SE2 wird ausgewertet */
            st->klasse_kt += worte_u;
            for (unsigned i = 0; i < NGM_SW_MAX; i++) {
                const ngm_sw_eintrag *s = &p->sw[i];
                if (!s->gueltig || (s->kennung != ek && s->kennung != NGM_EK_RUND && !gw_befehl(s, u)) || s->kand > 4u) continue;
                if (s->kand != 2u)
                    verstoss(st, HD_KLASSE, K, "Nutzer %u (EK 0x%04x) sendet in T2 von UL %u: Wort an 0x%04x mit "
                             "Kandidat %u statt SE2", u, (unsigned)ek, (unsigned)(K - 1u), (unsigned)s->kennung,
                             (unsigned)s->kand);
            }
        }
        if (!brauch) continue;
        st->nutzer_geprueft++;
        long sa[12], sb[12];
        int ns = 0;
        if (t2_vor) {                                       /* T2 von UL K − 1 = UL-Symbol 30 ↔ DL K/0 */
            sa[ns] = -V;
            sb[ns] = SYM - V;
            ns++;
            st->t2_sendungen++;
        }
        if (t2_jetzt) {                                     /* T2 von UL K ↔ DL K + 1/0 */
            sa[ns] = SYM * 64L - V;
            sb[ns] = SYM * 65L - V;
            ns++;
        }
        if (ks) {                                           /* C4b: Sondierung UL K − 1 / 32 ↔ DL K/2 */
            sa[ns] = 2L * SYM - V;
            sb[ns] = 3L * SYM - V;
            ns++;
        }
        if (t1_jetzt) {                                     /* T1 von UL K = UL-Symbol 14 ↔ DL K/48 */
            sa[ns] = SYM * 48L - V;
            sb[ns] = SYM * 49L - V;
            ns++;
            st->t1_sendungen++;
        }
        for (int d = -1; d <= 0; d++) {
            const ngm_plan *q = (d < 0) ? vor : p;
            if (!q) continue;
            for (unsigned k = 0; k < 4u; k++) {
                const ngm_ul_eintrag *e = &q->ul[k];
                if (!e->gueltig || e->nutzer != u || e->kennung != ek) continue;
                sa[ns] = SYM * (64L * d + UL_ANF[k] + 34) - V;
                sb[ns] = SYM * (64L * d + UL_ANF[k] + 13 + 35) - V;
                ns++;
            }
        }
        if (vor && vor->ul[2].gueltig && vor->ul[2].nutzer == u && vor->ul[2].kennung == ek) st->klasse_ku += worte_u;
        for (int s = 0; s < 64; s++) {
            if (!((brauch >> s) & 1u)) continue;
            long wa = SYM * s + FENSTER_A, we = SYM * s + FENSTER_E;
            for (int j = 0; j < ns; j++) {
                if (wa < sb[j] && sa[j] < we)
                    verstoss(st, HD_HALBDUPLEX, K, "Nutzer %u (EK 0x%04x, Vorlauf %ld): DL-Symbol %d [%ld, %ld) in der "
                             "eigenen Sendung [%ld, %ld)", u, (unsigned)ek, V, s, wa, we, sa[j], sb[j]);
                else if (wa < sb[j] + PTT_TAIL && sa[j] - PTT_LEAD < we)
                    st->ptt_ueberdeckt++;
            }
        }
    }
}

uint64_t hd_verstoesse(const hd_stat *st)
{
    uint64_t s = 0;
    for (int i = 0; i < HD_REGELN; i++) s += st->v[i];
    return s;
}
