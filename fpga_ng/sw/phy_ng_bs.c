/* phy_ng_bs.c - BS-Andockschicht von hnap_ng (HNAP-NG Stufe C, Meilenstein C1, Arbeitspaket C1.10)
 *
 * Ohne Schattenstrukturen der alten MAC (Plan ng/fpga/einbau_plan_c.md §4): je SF_TICK (SCHED.SCHED_SYM = 50, Plan §1.3
 * Nr. 6) entsteht ein Plan für den Ziel-Unterrahmen K = Schnappschuss + 1 (ARCH §2.3) – im Musterbetrieb hier
 * (bs_muster_plan), sonst von der neuen MAC über ngm_phy.h (ngm_bs_tick; nur mit HNAP_NG_MAC = 1 übersetzt, Makefile
 * NG_MAC=1). Die Andockschicht schreibt ihn in der Folge von ng/fpga/c1_naht.md §8: Ringe ins TXMEM (Schlitz 3, Byte
 * 448 + 16·k), SW_TAB<p>, RX_DESC<p> (immer alle vier, sonst gälte der alte Wert weiter), Daten ins TXMEM, TX_DESC<p>,
 * COMMIT[p]; ASSIGNp bleibt 0. Zeitschutz wie phy_pl_bs.c:170-181: geschrieben wird nur, solange TB_TX im Unterrahmen
 * des SCHED_SNAP vor Symbol 64 − LATCH_LEAD − 1 steht (bei LATCH_LEAD 2: bis Symbol 61), vor dem COMMIT wird SCHED_SNAP
 * erneut gelesen. Kein COMMIT: die PL latcht für die Parität nichts (SW_TAB.valid gelöscht, RX_DESC "kein Empfang",
 * c1_naht.md §2), die MAC erfährt es über ngm_bs_plan_verworfen.
 * Empfang (RXQ, erst leeren, dann der Plan – die MAC sieht alle UL-Pakete vor dem Tick):
 *   0xA7 Typ 4 (UL-Daten, auch verlorene Schlitze mit len 0 und W5.verloren) -> Musterprüfung bzw. ngm_bs_paket
 *   0xA5 Typ 6 (RA, alter Burst; Byte 0 rachuserid, Byte 1 Versuch, rach_timing aus W3) -> ngm_bs_ra (C3.20: entfällt, nur gezählt)
 *   0xA5 Typ 15 (Überlaufmarke) -> Zähler
 * Fortlaufender Unterrahmenzähler sfz (ng/mac/src/ngm_typen.h): Rahmen aus SCHED_SNAP (12 bit) bzw. W1 (16 bit, für den
 * Vergleich auf 12 bit gekürzt), fortgesetzt zum zuletzt bekannten Wert hin (Festlegung: eindeutig auf ±2 048 Rahmen).
 * Musterbetrieb: Festlegungen in phy_pl.h (Abschnitt Musterbetrieb) und pl_common.c (pl_c1_worte). Die BS sendet je
 * Unterrahmen die Worte aus pl_c1_worte mit der Kennung m.ek, DL-Schlitze mit dem Zählmuster z = pl_c1_muster_z(0, Rahmen,
 * sf, Schlitz, Stufe), RX_DESC für die erteilten UL-Schlitze mit {Stufe, rv 0, neu 1, Platz 0, Nutzer PL_C1_NUTZER};
 * empfangene UL-Pakete werden mit pl_c1_muster_pruefen gegen das Muster des UE geprüft.
 *
 * MAC-Weg (Arbeitspaket C1.15, nur mit HNAP_NG_MAC = 1; der Musterbetrieb bleibt davon unberührt):
 *   - je SF_TICK: ngm_bs_tick(K) -> Plan -> Schreiben in der Folge der Naht §8 (bs_schreiben). Kein COMMIT gegeben
 *     (Zeitschutz) -> ngm_bs_plan_verworfen(K). Zu spät für den Planer (Tick nach dem Latch-Punkt) -> die MAC wird für K
 *     nicht gefragt (wie phy_pl_bs.c:282-287; die Rahmen bleiben in den Schlangen).
 *   - verworfenes COMMIT (Festlegung C1.15): ein COMMIT, das trotz Zeitschutz nach dem Latch-Punkt ankommt, verwirft die
 *     PL (CNT_COMMIT_DROP, ARCH §8.4). Beim nächsten Tick liest die Andockschicht CNT_COMMIT_DROP; ist er seit dem
 *     vorigen Tick gestiegen, war es das COMMIT des vorigen Plans -> ngm_bs_plan_verworfen(K des vorigen Plans). Die
 *     Rahmen in den nicht gesendeten DL-Blöcken sind verloren (C1 ohne Wiederholung: der Empfänger sieht eine Lücke).
 *   - UL-Pakete 0xA7 Typ 4 (auch len 0/verloren) -> ngm_bs_paket mit sfz aus W1; RA 0xA5 Typ 6 -> ngm_bs_ra. Den Kontext
 *     der alten RA-Suche bindet hnap_ng nicht: der NG-Empfang der BS braucht keinen (RX_DESC statt USERTAB, c1_naht.md
 *     §6.2), die Suche beginnt im nächsten RA-Fenster neu (hnap_slotctl_bs.v:24, 32).
 *   - Statistikzeile je Sekunde pl_ngbs_mac_zeile (Inhalt im Kopf der Funktion), Stufe je Richtung fest oder im Wechsel
 *     über ngm_bs_stufe_fest (hnap_ng_main.c).
 * Zustand des MAC-Wegs: eine BS je Prozess, deshalb in der Datei (BM) statt in pl_ngbs (phy_pl.h bleibt unverändert);
 * pl_ngbs_start setzt ihn zurück (Neustart der Software im Prüfstand ng/tb/c1).
 *
 * Laufzeitmessung (Arbeitspaket C1.16, Plan §1.3 Nr. 6 und §7 Nr. 9: Budget der BS 2,92 ms = 11 Symbole von SF_TICK bei
 * Symbol 50 bis zum letzten Schreibsymbol 61 – bisher nur geschätzt): Rechenzeit je SF_TICK vom Erkennen des Interrupts
 * (Eintritt in pl_ngbs_irq mit IRQ_STATUS.sf_tick) bis nach dem Schreiben von COMMIT, mit pl_time_us (Gerät:
 * CLOCK_MONOTONIC; Prüfstand: simulierte Zeit). Darin liegen das Leeren der RXQ, der Planer und alle Schreibzugriffe.
 * Dazu das Sendesymbol der letzten TB_TX-Lesung vor dem COMMIT – das ist die Lesung des Zeitschutzes, kein zusätzlicher
 * Zugriff; "Symbol − SCHED_SYM" enthält auch die Laufzeit des Interrupts bis zur Software, die die Uhr nicht sieht.
 * Anzeige "Plan µs mittel/max a/b (n COMMIT, spätestens in Symbol s)" als Zuwachs seit der vorigen Zeile in der
 * Sekundenzeile der MAC und – ENTSCHEIDUNG C1.16: auch im Musterbetrieb, weil dort nur die Uhr gelesen wird (kein
 * Registerzugriff mehr oder anders, die Folge der Zugriffe bleibt gleich) – am Ende der Zeile "[BS] C1 …"; die Summe
 * über den Lauf steht im Abschluss. Zustand in der Datei (BZ), pl_ngbs_start setzt ihn zurück.
 *
 * Meilenstein C2 (Arbeitspaket C2.12; Naht ng/fpga/c2_naht.md §9, §7.7, §2.3; phy_pl.h Abschnitt "Meilenstein C2"). Wirkt
 * nur, wenn cfg.ng_cfg harq_en oder ton_en trägt (pl_ngbs_harq, pl_ngbs_ton) – sonst ist jeder Zugriff und jede Zeile wie im
 * Stand C1:
 *   - Pakete 0xA7 Typ 8 (je Tonsymbol T1/T2 eines, auch verlorene mit len 0) -> bs_ton_paket: mit MAC ngm_bs_ton in der
 *     Reihenfolge der RXQ und vor ngm_bs_tick (die RXQ wird vor dem Plan geleert); sfz = UL-Unterrahmen des Tonsymbols aus
 *     W1, fortgesetzt wie bei den Datenpaketen.
 *   - UL-Pakete: W1.rv und W5.{prozess, neu, sendungen, platz} gehen an die MAC (ngm_rx_paket); der Plan trägt rv im
 *     TX_DESC-Byte und rv/neu/platz in RX_DESC (ngm_rx_desc_eintrag) – beides schrieb schon der Stand C1, jetzt mit Inhalt.
 *     Der Block einer Wiederholung steht ganz in ngm_dl_eintrag.daten und wird wie ein neuer geschrieben.
 *   - Buch der eigenen Zuteilungen (BT, die letzten 8 Pläne): je Plan die DL-Schlitze mit EK getrennt nach dem Tonsymbol der
 *     Quittung (T2: Art E, B; T1: Art F, nur D0/D1; Wechsel der Art: beide). Daraus die Quittungsressourcen eines Tonpakets
 *     für UL J: T2 = D0–D2 von DL J und D3 von DL J − 1, T1 = D0, D1 von DL J (c2_naht.md §2.2).
 *   - Musterbetrieb mit Tönen (m.ton): je Tonpaket erwartete Quittungstöne (Regel §2.3 unter der Annahme "jedes Wort
 *     getroffen, jeder Block richtig": Art E Ton 2q je Ressource; Art B/F Ton 2q* der kleinsten Ressource, gleichwertig
 *     2q* + 1 = mit Anforderung; T1 nur, wenn die BS in DL J weder D2 noch D3 zugeteilt hat) gegen die erkannten: erkannt,
 *     verpasst, falsch (Töne 0–7 / 8–43 außer dem SR-Ton m.srton), SR, Pegel. Ein verlorenes Tonpaket und eines ohne
 *     Rauschbezug zählen ihre erwarteten Töne als verpasst (eigene Zähler nennen den Grund). In der Zeile "[BS] C1 …" als
 *     Abschnitt "; C2 Töne …" – ENTSCHEIDUNG: nur im Musterbetrieb; mit MAC steht der Abschnitt "; C2 …" in der
 *     Sekundenzeile "[BS] NG …" (ein Leser der Zwischenstände je Betrieb).
 *   - MAC-Betrieb: Sekundenzeile um Erstfehlerrate, Sendungen je Block, abgebrochene Blöcke (Restfehler), Quittungen
 *     (erkannt, widersprüchlich), Anforderungstöne erweitert (Kopf von pl_ngbs_mac_zeile); pl_ngbs_mac_zwang für den
 *     Messpunkt "erzwungene Stufe über der tragenden".
 *   - haken_spur (hnap_ng --ton-spur, Prüfstand ng/tb/c2): je Tonpaket eine Zeile
 *     "TON BS <J> T<1|2> verloren <v> RB <rb> maske 0x<44 bit> soll 0x<2 hex> plan <0|1> pegel <t>=<byte> …".
 *
 * Meilenstein C3 (Arbeitspaket C3.14; Naht ng/fpga/c3_naht.md §12 "BS je Lauf", §2.2, §10 Nr. 3, §13; phy_pl.h Abschnitt
 * "Meilenstein C3"). Wirkt nur mit cfg.c3 = 1 (pl_ngbs_c3) – sonst ist jeder Zugriff und jede Zeile wie im Stand C2:
 *   - Steuerworte: Musterbetrieb mit Ring T3 (ngm_dci_ring_t3, 108 bit), MAC mit der Ringlänge des Plans (ngm_plan.ring_l);
 *     SW_TAB<p> = pl_sw_tab_wert_c3(ring_l, kand, sb_valid, 192).
 *   - Systemblock (nur Pläne mit K mod 8 = 0, ohne ra_alt): Musterbetrieb bs_muster_sb (Felder aus pl_c1_muster, Kopf von
 *     phy_pl.h), MAC ngm_plan.sb; geschrieben nach den Ringen der Worte und vor SW_TAB: pl_write_sb_ring (TXMEM Parität 0,
 *     Schlitz 2, Byte 448), dann SW_TAB mit sb_valid und sb_l = 192.
 *   - Pakete 0xA7 Typ 12 (Anfrage; auch crc_ok = 0 und verloren ≠ 0) -> bs_anfrage: Zähler, Messwerte der Referenz, mit MAC
 *     ngm_bs_anfrage in der Reihenfolge der RXQ und vor ngm_bs_tick; sfz = Rahmen des RA-Fensters · 8, fortgesetzt wie bei
 *     den Datenpaketen; rach_timing = (int16_t)(W5 >> 16), tau8 aus W3. Pakete 0xA5 Typ 6 (alter RA-Burst) gehen weiter an
 *     ngm_bs_ra; welche Anmeldung gilt, entscheidet die MAC (ngm_bs_cfg.ra_neu; das andere Paket zählt sie als ra_fremd).
 *   - Erstsendungen und Wiederholungen je Stufe (Zeile "[BS] C3 STUFEN …") aus dem geschriebenen Plan, nur mit COMMIT
 *     (ngm_dl_eintrag.wdh / ngm_ul_eintrag.wdh; ngm_bs_stat hat kein solches Feld).
 *   - Zeilen pl_ngbs_c3_zeilen (eigener Merkstand c3_merk/sy_merk/cnt_merk, Zuwachs seit dem letzten Aufruf; hnap_ng: mit
 *     MAC jede Sekunde nach "[BS] NG …", im Musterbetrieb mit der Zeile "[BS] C1 …"), WÖRTLICH:
 *     "[BS] C3 <t> s: SYNC_ST 0x<7 hex> (zustand z, frei f, dt ±d, dt_abgel ±a, letzte angenommen|verworfen|ohne|-),
 *      CNT_SYNC +n, CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL +a/+b/+c/+d/+e, SYNC_CFO_ROH ±x Hz; Systemblock geplant +n
 *      gesendet +n (ra_offen 0 +n), CNT_CRC_OK_SYNCINFO +n; Anfragen Typ 12 +n (gültig +n, falsch +n, verloren +n,
 *      Kennung fremd +n),
 *      rach_timing r (min … max | -), Referenz <SNR …, Ablage …, tau …>; RA alt Typ 6 +n; CNT_CRC_OK/BAD_RACH +a/+b,
 *      CNT_RACH +n"
 *       (Kennung fremd: Musterbetrieb, gültige Anfrage mit einer anderen Kennung als PL_C3_RA_KENNUNG(ek), phy_pl.h;
 *        zustand nach c3_naht.md §3.4: 4 läuft, 5 RA-Suche, 0 Ruhe; dt_abgel = rach_timing außerhalb −16 … +64; die Zähler
 *        0x110, 0x118, 0x11C, 0x124 haben ihre neue Bedeutung erst ab Stufe 2, c3_naht.md §9)
 *     nur mit MAC:
 *     "[BS] C3 MAC <t> s: Systemblöcke +n (zu +n), Anfragen +n (CRC/verloren +n, Anlaufsperre +n, abgewiesen +n, kein Platz
 *      +n, Kennung wiederholt +n, fremd +n), Anmeldungen +n, Frist N10 +n; Abfragen erste +n frei +n; UL ohne Signal Frist
 *      +n Abbruch +n; Worte gemischt über Stufe 2 +n"
 *       (ngm_bs_stat: sb_gesendet, sb_zu, ra_ein, ra_crc, ra_anlauf, ra_verworfen, ra_kein_platz, ra_doppelt, ra_fremd,
 *        anmeldungen, anmeld_frist, abfragen_erst, abfragen_frei, ul_leer_frist, ul_leer_abbruch, worte_gemischt_hoch)
 *     "[BS] C3 STUFEN <t> s: DL-Erstsendungen je Stufe 0–14 n/n/…/n (Wiederholungen +n); UL-Erstsendungen je Stufe 0–14
 *      n/n/…/n (Wiederholungen +n)"   (je 15 Zahlen, Zuwachs)
 *   - Abschluss: Zeile "[BS]   C3 …" mit den Summen (nur mit c3).
 *
 * C3-Nachtrag (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20", A1, A2; phy_pl.h Abschnitt "Meilenstein C3",
 * C3-Nachtrag). Nur mit cfg.c3:
 *   - SYNC_THR: die BS schreibt beim Start cfg.sync_thr (pl_init_common, vor CTRL; hnap_ng: 0x28F64000 = 16,0/12,8, mit
 *     --ra-alt den Rücksetzwert 0x5C297D71, mit --sync-thr den festen Wert) und danach nie wieder – an der BS gibt es keine
 *     Umschaltung. haken_thr meldet den Wert des Starts (grund "start").
 *   - Zeile "[BS] C3 …" bekommt nach dem SYNC_ST-Teil (WÖRTLICH): "; SYNC_THR 0x%08x (%s)" – gelesen aus dem Register, %s =
 *     pl_sync_thr_name ("fest 16,0/12,8", "fest 22,4/19,2", "fest"); der Abschluss "[BS]   C3 …" ebenso.
 *   - Tontafel (A2): mit c3 hängt die Zeile "TON BS …" (--ton-spur) hinter die Pegel " tafel 3|4 traeger t:k …" – je erkanntem
 *     Ton der Träger k in der gewählten Tafel (pl_tontafel, pl_ton_traeger; Tafel 3: (13·t) mod 44, Tafel 4: Bericht C3.25).
 *     Die Zeichen ':' statt '=' halten die Leser der Pegel (ng/tb/c2/run_c2.py tonspur, ng/funk/c2_2026-11-29/spur.py) heil.
 */
#include "phy_pl.h"
#include "ngm_dci.h"                      /* Steuerwort und Ring (ng/mac/src/ngm_dci.c) – auch ohne MAC gebunden */

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef HNAP_NG_MAC
#define HNAP_NG_MAC 0
#endif

_Static_assert(PL_RING_BYTES == NGM_RING_BYTES, "Ringplatz 16 Byte (c1_naht.md §7.2)");
_Static_assert(PL_RING_L == NGM_RING_BITS, "Ringlänge 72 (c1_naht.md §7.2)");
_Static_assert(PL_QART_E == NGM_QART_E && PL_QART_B == NGM_QART_B && PL_QART_F == NGM_QART_F && PL_QART_AUS == NGM_QART_AUS,
               "Quittungsarten (c2_naht.md §2.2)");
_Static_assert(PL_TON_ZAHL == NGM_TON_ZAHL, "44 Töne (c2_naht.md §2.1)");
_Static_assert(PL_RING_L_T3 == NGM_RING_BITS_T3, "Ringlänge T3 108 (c3_naht.md §2.4; NGM_RING_BITS bleibt 72, Bericht C3.11)");
_Static_assert(PL_SB_RING_BYTES == NGM_SB_RING_BYTES && PL_SB_L == NGM_SB_RING_BITS, "Ring des Systemblocks (c3_naht.md §2.2)");
_Static_assert(PL_RA_L == NGM_RA_RING_BITS, "Ring der Anfrage (c3_naht.md §2.3)");

int pl_ngbs_harq(const pl_ngbs *b) { return (b->cfg.ng_cfg & HNAP_NG_CFG_HARQ_EN_MASK) != 0; }
int pl_ngbs_ton(const pl_ngbs *b)  { return (b->cfg.ng_cfg & HNAP_NG_CFG_TON_EN_MASK) != 0; }
int pl_ngbs_c3(const pl_ngbs *b)   { return b->cfg.c3 != 0; }
int pl_ngbs_c4(const pl_ngbs *b)   { return b->cfg.c3 != 0 && b->cfg.c4 != 0; }

/* C3: Erstsendungen je Schlitz des laufenden Plans (Kopf; gesetzt beim Planen, gezählt nach dem COMMIT) */
static struct {
    int      dl[4], ul[4];                    /* 1 = Erstsendung, 2 = Wiederholung, 0 = kein Schlitz */
    unsigned dl_st[4], ul_st[4];
} BE;

/* nächster fortlaufender Unterrahmen zu ref mit (Rahmen mod 2^bits, sf) */
static uint32_t sfz_naechst(uint32_t ref, unsigned rahmen, unsigned bits, unsigned sf)
{
    const uint32_t m = 1u << (bits + 3u);
    const uint32_t v = ((uint32_t)(rahmen & ((1u << bits) - 1u)) << 3) | (sf & 7u);
    const uint32_t d = (v - ref) & (m - 1u);
    return (d >= m / 2u) ? ref + d - m : ref + d;
}

/* ------------------------------------------------------------------ Laufzeitmessung (Kopf, C1.16) */
typedef struct {
    uint64_t n, sum_us;                       /* Zahl der COMMIT, Summe der Zeiten */
    uint64_t max_us;
    unsigned sym_max;                         /* spätestes Sendesymbol der TB_TX-Lesung vor einem COMMIT */
} ng_zeit;
static struct {
    uint64_t t_irq;                           /* pl_time_us beim Eintritt in pl_ngbs_irq mit SF_TICK */
    int      t_da;
    uint32_t tb_letzt;                        /* letzte TB_TX-Lesung des Zeitschutzes */
    ng_zeit  ges, zeile, mac;                 /* seit dem Start, seit der Zeile "[BS] C1 …", seit der Sekundenzeile */
} BZ;

static void zeit_add(ng_zeit *z, uint64_t us, unsigned sym)
{
    z->n++;
    z->sum_us += us;
    if (us > z->max_us) z->max_us = us;
    if (sym > z->sym_max) z->sym_max = sym;
}

/* "Plan µs mittel/max a/b (n COMMIT, spätestens in Symbol s)"; ohne COMMIT "Plan µs mittel/max -/- (0 COMMIT)" */
static void zeit_text(const ng_zeit *z, char *t, size_t len)
{
    if (z->n)
        snprintf(t, len, "Plan µs mittel/max %llu/%llu (%llu COMMIT, spätestens in Symbol %u)",
                 (unsigned long long)((z->sum_us + z->n / 2u) / z->n), (unsigned long long)z->max_us,
                 (unsigned long long)z->n, z->sym_max);
    else
        snprintf(t, len, "Plan µs mittel/max -/- (0 COMMIT)");
}

/* ------------------------------------------------------------------ C2: Buch der eigenen Zuteilungen (Kopf) */
#define BT_PLAENE 8u
static struct {
    struct {
        uint32_t sfz;
        uint8_t  da;                          /* Eintrag gilt für sfz */
        uint8_t  t1, t2;                      /* DL-Schlitze mit EK, deren Quittung in T1 (nur D0/D1) bzw. T2 steht */
        uint8_t  alle;                        /* alle gesendeten DL-Schlitze */
        uint8_t  qart;                        /* Quittungsart des ersten EK-Schlitzes (Musterbetrieb: die eingestellte) */
    } plan[BT_PLAENE];
} BT;

static void bt_merken(const pl_c1_plan *p, int commit)
{
    const unsigned i = p->sfz & (BT_PLAENE - 1u);
    BT.plan[i].sfz = p->sfz;
    BT.plan[i].da = 1;
    BT.plan[i].t1 = BT.plan[i].t2 = BT.plan[i].alle = 0;
    BT.plan[i].qart = (uint8_t)PL_QART_AUS;
    if (!commit) return;                                    /* ohne COMMIT sendet die PL nichts */
    for (unsigned s = 0; s < 4; s++) {
        if (!p->dl[s].gueltig) continue;
        BT.plan[i].alle |= (uint8_t)(1u << s);
        if (!p->dl[s].ek) continue;
        const unsigned q = p->dl[s].qart;
        if (BT.plan[i].qart == PL_QART_AUS) BT.plan[i].qart = (uint8_t)q;
        if (q == PL_QART_E || q == PL_QART_B || q == PL_QART_BEIDE) BT.plan[i].t2 |= (uint8_t)(1u << s);
        if ((q == PL_QART_F || q == PL_QART_BEIDE) && s < 2u) BT.plan[i].t1 |= (uint8_t)(1u << s);
    }
}

/* 1 = der Plan für DL sfz ist bekannt */
static int bt_plan(uint32_t sfz, unsigned *t1, unsigned *t2, unsigned *alle, unsigned *qart)
{
    const unsigned i = sfz & (BT_PLAENE - 1u);
    if (!BT.plan[i].da || BT.plan[i].sfz != sfz) return 0;
    if (t1) *t1 = BT.plan[i].t1;
    if (t2) *t2 = BT.plan[i].t2;
    if (alle) *alle = BT.plan[i].alle;
    if (qart) *qart = BT.plan[i].qart;
    return 1;
}

/* Datenpaket nach W5 (phy_pl.h: Sendungen je richtigem Block, Erstsendung) */
static void c2_w5_zaehlen(pl_c2_stat *c, const pl_pkt *p)
{
    if (p->verloren || !p->len) return;
    if (p->crc_ok) {
        c->sendungen[p->neu ? 0u : (p->sendungen & 3u)]++;
        if (p->neu) c->erst_ok++;
        else c->wdh_ok++;
    } else {
        if (p->neu) c->erst_falsch++;
        else c->wdh_falsch++;
    }
}

#if HNAP_NG_MAC
static void mac_rx_paket(const pl_pkt *p, uint32_t sfz, ngm_rx_paket *r)
{
    memset(r, 0, sizeof *r);
    r->sfz = sfz;
    r->typ = (uint8_t)p->type;
    r->schlitz = (uint8_t)p->slot;
    r->stufe = (uint8_t)p->stufe;
    r->crc_ok = (uint8_t)p->crc_ok;
    r->verloren = (uint8_t)p->verloren;
    r->kennung = (uint16_t)p->kennung;
    r->len = (uint16_t)p->len;
    r->daten = p->b;
    r->snr_db = pl_ng_snr_db(p->sum_yg, p->sum_yu);
    r->tau8 = p->tau;
    r->cfo_hz = pl_ng_cfo_hz(p->cfo);
    r->rv = (uint8_t)p->rv;                                  /* ab C2: W1.rv und W5 (c2_naht.md §7.5) */
    r->prozess = (uint8_t)p->prozess;
    r->neu = (uint8_t)p->neu;
    r->sendungen = (uint8_t)p->sendungen;
    r->platz = (uint8_t)p->platz;
}

/* Zustand des MAC-Wegs (Kopf) */
typedef struct {
    uint32_t      drop_merk;                  /* CNT_COMMIT_DROP beim letzten Tick */
    int           drop_da;
    uint32_t      k_commit;                   /* Ziel des letzten Plans mit COMMIT */
    int           commit_da;                  /* 1 = der letzte Tick hat committet */
    uint64_t      nicht_geschrieben;          /* Pläne ohne COMMIT (Zeitschutz) */
    uint64_t      verworfen_drop;             /* COMMIT von der PL verworfen (CNT_COMMIT_DROP) */
    uint64_t      nicht_gefragt;              /* Tick nach dem Latch-Punkt: MAC für K nicht gefragt */
    uint64_t      worte_al_dl[4], worte_al_ul[4];   /* gesendete Worte je Bündelung und Richtung (Index AL) */
    pl_c1_mess    ul_s;                       /* UL-Pakete mit richtiger Prüfsumme seit der letzten Sekundenzeile */
    /* Merkstand der letzten Sekundenzeile */
    int           merk_da;
    pl_c1_stat    merk;
    pl_c1_zaehler z_merk;
    ngm_bs_stat   m_merk;
    uint64_t      nicht_geschrieben_m, verworfen_drop_m, nicht_gefragt_m, al_dl_m[4], al_ul_m[4];
    uint64_t      t0_us;
    uint64_t      zw_dl[15], zw_ul[15];       /* C2, pl_ngbs_mac_zwang: Stand von dl_schlitze/ul_erteilt beim letzten Aufruf */
} ngbs_mac;
static ngbs_mac BM;
static struct { int da; ngm_bs_stat m; } C3M;              /* C3: Merkstand der MAC-Zähler für "[BS] C3 MAC …" */
static struct { int da; ngm_bs_stat m; } C4M;              /* C4: Merkstand der MAC-Zähler für "[BS] C4 …" */
static struct { int da; ngm_bs_stat m; } C4B;              /* C4b: dasselbe für den Anhang Sondierung/Format G */

void pl_ngbs_mac_zeile(pl_ngbs *b, char *buf, size_t len);     /* hnap_ng_main.c, ng/tb/c1/c1_glue.c; seit C2.12 in phy_pl.h */

/* verworfenes COMMIT des vorigen Plans (Kopf): einmal je Tick vor dem neuen Plan */
static void bs_mac_drop_pruefen(pl_ngbs *b)
{
    const uint32_t d = pl_rd(b->dev, HNAP_REG_CNT_COMMIT_DROP);
    if (BM.drop_da && d != BM.drop_merk && BM.commit_da) {
        ngm_bs_plan_verworfen((ngm_bs *)b->mac, BM.k_commit);
        BM.verworfen_drop++;
        if (BM.verworfen_drop <= 16u || (BM.verworfen_drop & 63u) == 0u)
            printf("[NG BS] COMMIT für Unterrahmen %u von der PL verworfen (CNT_COMMIT_DROP %u -> %u): Plan an die MAC "
                   "zurückgemeldet (%llu-mal)\n", (unsigned)BM.k_commit, (unsigned)BM.drop_merk, (unsigned)d,
                   (unsigned long long)BM.verworfen_drop);
    }
    BM.drop_merk = d;
    BM.drop_da = 1;
    BM.commit_da = 0;
}
#endif

/* ------------------------------------------------------------------ Grundfunktionen */
pl_ngbs *pl_ngbs_neu(pl_dev *dev, const pl_cfg *cfg, const pl_c1_muster *m, void *mac)
{
    pl_ngbs *b = calloc(1, sizeof *b);
    if (!b) return NULL;
    b->dev = dev;
    if (cfg) b->cfg = *cfg;
    else {
        pl_cfg_default(&b->cfg);
        b->cfg.sched_sym = PL_C1_SCHED_SYM;
    }
    b->cfg.ng_cfg |= HNAP_NG_CFG_SW_EN_MASK;
    if (m) b->m = *m;
    else pl_c1_muster_vorgabe(&b->m);
    /* C2: Musterbetrieb mit Tönen braucht ton_en (und bleibt bei harq_en = 0, c2_naht.md §9) */
    if (b->m.art != PL_C1_AUS && b->m.ton) b->cfg.ng_cfg |= HNAP_NG_CFG_TON_EN_MASK;
    b->mac = mac;
    return b;
}

int pl_ngbs_start(pl_ngbs *b)
{
    if (b->m.art == PL_C1_AUS && !b->mac) {
        fprintf(stderr, "[NG BS] weder Musterbetrieb noch MAC (hnap_ng ohne NG_MAC=1 übersetzt?)\n");
        return -1;
    }
    memset(&BZ, 0, sizeof BZ);                              /* Laufzeitmessung (Kopf) */
    memset(&BT, 0, sizeof BT);                              /* C2: Buch der Zuteilungen */
    memset(&BE, 0, sizeof BE);                              /* C3: Erstsendungen des laufenden Plans */
    memset(&b->c3, 0, sizeof b->c3);                        /* C3: Zähler (auch beim Neustart der Software im Prüfstand) */
    memset(&b->c4, 0, sizeof b->c4);                        /* C4: Zähler; pl_init_common schreibt NG_MITTEL = 0 */
    b->mittel_wr = 0;
    b->sync_thr_wr = 0;                                     /* C3-Nachtrag: pl_init_common schreibt SYNC_THR (nur ≠ 0) */
#if HNAP_NG_MAC
    memset(&BM, 0, sizeof BM);                              /* auch beim Neustart der Software (Prüfstand) */
#endif
    int r = pl_init_common(b->dev, &b->cfg, 0x0u, PL_IRQ_SF_TICK | PL_IRQ_RXQ_NE | PL_IRQ_RACH | PL_IRQ_LATE | PL_IRQ_ERR);
    if (r == 0) {
        if (b->cfg.sync_thr) {                              /* C3-Nachtrag (Kopf): Wert des Starts, keine Umschaltung */
            b->sync_thr_wr = b->cfg.sync_thr;
            if (b->haken_thr) b->haken_thr(b->haken_arg, b->cfg.sync_thr, "start");
        }
        pl_c1_zaehler_lesen(b->dev, &b->z_merk);            /* Zeilen zählen ab dem Start (Zähler laufen seit dem Laden) */
        b->merk_da = 1;
        if (pl_ngbs_harq(b) || pl_ngbs_ton(b)) pl_c2_zaehler_lesen(b->dev, &b->z2_merk);   /* C2: CNT_TON, CNT_HARQ_KOMB */
        b->t0_us = pl_time_us(b->dev);                      /* C3: Zeit der Zeilen "[BS] C3 <t> s" (nur die Uhr) */
        b->c3_merk_da = 0;
        if (pl_ngbs_c3(b)) {                                /* C3: Zeilen zählen ab dem Start (nur Lesezugriffe) */
            pl_sync_lesen(b->dev, &b->sy_merk);
            b->cnt_merk[0] = pl_rd(b->dev, HNAP_REG_CNT_SYNC);
            b->cnt_merk[1] = pl_rd(b->dev, HNAP_REG_CNT_CRC_OK_SYNCINFO);
            b->cnt_merk[2] = pl_rd(b->dev, HNAP_REG_CNT_CRC_BAD_SYNCINFO);
            b->cnt_merk[3] = pl_rd(b->dev, HNAP_REG_CNT_CRC_OK_RACH);
            b->cnt_merk[4] = pl_rd(b->dev, HNAP_REG_CNT_CRC_BAD_RACH);
            b->cnt_merk[5] = pl_rd(b->dev, HNAP_REG_CNT_RACH);
            memset(&b->c3_merk, 0, sizeof b->c3_merk);
            b->c3_merk_da = 1;
        }
        b->c4_merk_da = 0;
        if (pl_ngbs_c4(b)) {                                /* C4: Zeilen zählen ab dem Start */
            b->ktx_neu_merk = pl_rd(b->dev, HNAP_REG_CNT_KTX_NEU);
            memset(&b->c4_merk, 0, sizeof b->c4_merk);
            b->c4_merk_da = 1;
            if (b->cfg.sond_periode || b->cfg.gruppen) b->sond_cnt_merk = pl_rd(b->dev, HNAP_REG_CNT_SOND);   /* C4b */
        }
#if HNAP_NG_MAC
        if (b->m.art == PL_C1_AUS && b->mac) {
            BM.z_merk = b->z_merk;
            BM.drop_merk = b->z_merk.commit_drop;
            BM.drop_da = 1;
            ngm_bs_statistik((const ngm_bs *)b->mac, &BM.m_merk);
            BM.t0_us = pl_time_us(b->dev);
            BM.merk_da = 1;
            C3M.m = BM.m_merk;                              /* C3: "[BS] C3 MAC …" ab dem Start */
            C3M.da = 1;
            C4M.m = BM.m_merk;                              /* C4: "[BS] C4 …" ab dem Start */
            C4M.da = 1;
            C4B.m = BM.m_merk;                              /* C4b */
            C4B.da = 1;
        }
#endif
    }
    return r;
}

void pl_ngbs_muster_setzen(pl_ngbs *b, const pl_c1_muster *m)
{
    b->m_neu = *m;
    if (!pl_ngbs_ton(b)) b->m_neu.ton = 0;                  /* C2: ton_en lässt sich im Lauf nicht einschalten (nur bei tb_run = 0) */
    b->m_neu_da = 1;
}

/* ------------------------------------------------------------------ Zeitschutz (wie phy_pl_bs.c:168-182) */
static unsigned bs_last_sym(const pl_ngbs *b) { return PL_SF_SYM - b->cfg.latch_lead - 1u; }

static int bs_run_check(pl_ngbs *b)
{
    if (!b->run_active || !b->run_ok) return 0;
    uint32_t now = pl_rd(b->dev, HNAP_REG_TB_TX);
    BZ.tb_letzt = now;                                       /* Laufzeitmessung: Symbol der letzten Lesung (Kopf) */
    if (!pl_tx_before(now, b->run_snap, bs_last_sym(b))) {
        b->run_ok = 0;
        b->st.sched_late_abort++;
        return 0;
    }
    return 1;
}

/* Plan schreiben (c1_naht.md §8); 1 = COMMIT gegeben */
static int bs_schreiben(pl_ngbs *b, const pl_c1_plan *p)
{
    const unsigned par = p->sfz & 1u;
    int kand[PL_SW_EINTRAEGE];
    uint32_t desc = 0;
    for (unsigned k = 0; k < PL_SW_EINTRAEGE; k++) {
        kand[k] = -1;
        if (!p->sw[k].gueltig) continue;
        if (!bs_run_check(b)) return 0;
        pl_write_ring(b->dev, par, k, p->sw[k].ring);
        kand[k] = (int)p->sw[k].kand;
    }
    /* C3: Systemblock nur in Plänen mit K mod 8 = 0 (Parität 0): Ring vor SW_TAB (Kopf; c3_naht.md §12 "BS je Lauf") */
    const int sb = p->sb.gueltig && (p->sfz % PL_SF_RAHMEN) == 0u;
    if (sb) {
        if (!bs_run_check(b)) return 0;
        pl_write_sb_ring(b->dev, p->sb.ring);
    }
    if (!bs_run_check(b)) return 0;
    pl_write_sw_tab(b->dev, par, pl_sw_tab_wert_c3(p->ring_l ? p->ring_l : PL_RING_L, kand, sb, PL_SB_L));
    pl_write_rx_desc(b->dev, par, p->rx_desc);
    if (pl_ngbs_c4(b) && b->cfg.sond_periode)                /* C4b: RX_SOND<p> immer, auch valid = 0 (phy_pl.h) */
        pl_write_rx_sond(b->dev, par, p->sond_gueltig, p->sond_nutzer);
    for (unsigned s = 0; s < 4; s++) {
        if (!p->dl[s].gueltig || !p->dl[s].daten || p->dl[s].len == 0) continue;
        if (!bs_run_check(b)) return 0;
        pl_write_txmem(b->dev, par, s, p->dl[s].daten, p->dl[s].len);
        desc |= pl_ng_desc_byte(p->dl[s].stufe, p->dl[s].rv) << (8u * s);
    }
    if (!bs_run_check(b)) return 0;
    pl_wr(b->dev, par ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, desc);
    /* vor dem COMMIT SCHED_SNAP erneut lesen (ARCH §8.4) und die Zeitlage prüfen */
    if (pl_rd(b->dev, HNAP_REG_SCHED_SNAP) != b->run_snap || !bs_run_check(b)) {
        if (b->run_ok) { b->run_ok = 0; b->st.sched_late_abort++; }
        return 0;
    }
    pl_wr(b->dev, HNAP_REG_COMMIT, 1u << par);
    b->st.commits++;
    if (BZ.t_da) {                                           /* Laufzeitmessung: Interrupt SF_TICK bis COMMIT (Kopf) */
        const uint64_t us = pl_time_us(b->dev) - BZ.t_irq;
        const unsigned sym = pl_tb_sym(BZ.tb_letzt);
        zeit_add(&BZ.ges, us, sym);
        zeit_add(&BZ.zeile, us, sym);
        zeit_add(&BZ.mac, us, sym);
        BZ.t_da = 0;
    }
    return 1;
}

/* ------------------------------------------------------------------ Musterbetrieb */
static void bs_muster_plan(pl_ngbs *b, uint32_t K, pl_c1_plan *p)
{
    const pl_c1_muster *m = &b->m;
    pl_c1_wort w[2];
    const unsigned n = pl_c1_worte(m, K, w, NULL), sf = K % PL_SF_RAHMEN, st = m->stufe & 15u;
    const unsigned len = pl_ng_tbs_bytes(st);
    for (unsigned i = 0; i < n && i < PL_SW_EINTRAEGE; i++) {
        ngm_sw d;
        memset(&d, 0, sizeof d);
        d.r = (uint8_t)w[i].r;
        d.maske = (uint8_t)w[i].maske;
        d.stufe = (uint8_t)st;
        d.harq = 0;
        d.ndi = (uint8_t)(8u | (w[0].kand & 7u));          /* eingestellter Kandidat = der des ersten Worts (phy_pl.h) */
        d.rv = 0;
        d.f = (uint8_t)(w[i].r ? 1u : 0u);
        const uint32_t nutz = ngm_dci_pack(&d);
        p->sw[i].gueltig = 1;
        p->sw[i].kand = w[i].kand;
        p->sw[i].nutz = nutz;
        p->sw[i].kennung = (uint16_t)m->ek;
        if (pl_ngbs_c3(b)) (void)ngm_dci_ring_t3(ngm_dci_block(nutz, (uint16_t)m->ek), p->sw[i].ring);   /* C3: Kode T3 */
        else (void)ngm_dci_ring(ngm_dci_block(nutz, (uint16_t)m->ek), p->sw[i].ring);
        for (unsigned s = 0; s < 4; s++) {
            if (!((w[i].maske >> s) & 1u)) continue;
            if (w[i].r == 0) {
                if (len == 0 || len > sizeof b->dl_buf[s]) continue;
                const uint32_t z = pl_c1_muster_z(0, K >> 3, sf, s, st);
                pl_ng_muster(b->dl_buf[s], len, z);
                p->dl[s].gueltig = 1;
                p->dl[s].stufe = st;
                p->dl[s].rv = 0;
                p->dl[s].len = len;
                p->dl[s].z = z;
                p->dl[s].daten = b->dl_buf[s];
                p->dl[s].ek = 1;                             /* C2: jeder Musterschlitz gehört der EK */
                p->dl[s].qart = m->ton ? (unsigned)(m->ton - 1) : PL_QART_AUS;
                BE.dl[s] = 1;                                /* C3: im Musterbetrieb ist jeder Schlitz eine Erstsendung */
                BE.dl_st[s] = st;
            } else {
                p->rx_desc[s] = pl_rx_desc_wert(st, 0, 1, 0, m->nutzer ? m->nutzer : PL_C1_NUTZER);   /* C4.16: m.nutzer */
                BE.ul[s] = 1;
                BE.ul_st[s] = st;
            }
        }
    }
    if (pl_ngbs_c3(b)) {
        p->ring_l = PL_RING_L_T3;                            /* C3: Steuerworte mit Kode T3 (Kopf) */
        if (m->sb && sf == 0u) {                             /* C3: Systemblock in jedem Rahmen (phy_pl.h, Abschnitt C3) */
            ngm_sb s;
            memset(&s, 0, sizeof s);
            s.rahmen = (uint8_t)((K >> 3) & 0xFFu);
            s.zelle = (uint8_t)m->zelle;
            s.bs_tx = (uint8_t)(m->bs_tx & 63u);
            s.ra_ziel = (uint8_t)(m->ra_ziel & 63u);
            s.b_kode = (uint8_t)(m->b_kode & 3u);
            s.ra_offen = 0;                                  /* Musterbetrieb: keine Anmeldung */
            p->sb.gueltig = 1;
            p->sb.nutz = ngm_sb_pack(&s);
            (void)ngm_sb_ring(ngm_sb_block(p->sb.nutz), p->sb.ring);
        }
    }
}

#if HNAP_NG_MAC
static void bs_mac_plan(pl_ngbs *b, uint32_t K, pl_c1_plan *p)
{
    static ngm_plan np;
    memset(&np, 0, sizeof np);
    ngm_bs_tick((ngm_bs *)b->mac, K, &np);
    if (pl_ngbs_c4(b)) {                                     /* C4 (c4_naht.md §9 "BS je Lauf"): vor dem Schreiben des Plans */
        const uint64_t bef = np.ktx_clr | np.hg_neu;
        for (unsigned u = 0; u < 64u; u++) {
            if (!((bef >> u) & 1u)) continue;
            uint32_t v = HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, u);  /* ein Schreibwort je Nutzer: clr vor hg_neu (§3.6 c) */
            if ((np.ktx_clr >> u) & 1u) v |= HNAP_NG_KTX_ST_CLR_MASK;
            if ((np.hg_neu >> u) & 1u) v |= HNAP_NG_KTX_ST_HG_NEU_MASK;
            pl_wr(b->dev, HNAP_REG_NG_KTX_ST, v);
            b->c4.ktx_befehle++;
        }
        if (bef) pl_ktx_waehlen(b->dev, 0u);                 /* Lesen von NG_KTX wieder auf Verbindung 0 */
        if (np.mitteln != b->mittel_wr) {
            pl_write_ng_mittel(b->dev, np.mitteln);
            b->mittel_wr = np.mitteln;
            b->c4.mittel_wr++;
        }
    }
    for (unsigned k = 0; k < PL_SW_EINTRAEGE && k < NGM_SW_MAX; k++) {
        if (!np.sw[k].gueltig) continue;
        p->sw[k].gueltig = 1;
        p->sw[k].kand = np.sw[k].kand;
        p->sw[k].nutz = np.sw[k].nutz;
        p->sw[k].kennung = np.sw[k].kennung;
        memcpy(p->sw[k].ring, np.sw[k].ring, PL_RING_BYTES);
    }
    /* C3: Ringlänge der Worte und Systemblock des Plans (ngm_phy.h; mit kode_t3 = ra_neu = 0 wie C2: 72, keiner) */
    p->ring_l = np.ring_l;
    p->sond_gueltig = np.sond_gueltig;                       /* C4b: RX_SOND (bs_schreiben) */
    p->sond_nutzer = np.sond_nutzer;
    if (np.sb.gueltig) {
        p->sb.gueltig = 1;
        p->sb.nutz = np.sb.nutz;
        memcpy(p->sb.ring, np.sb.ring, PL_SB_RING_BYTES);
    }
    for (unsigned s = 0; s < 4; s++) {
        if (np.ul[s].gueltig) {                              /* C3: Erstsendung oder Wiederholung (Kopf) */
            BE.ul[s] = np.ul[s].wdh ? 2 : 1;
            BE.ul_st[s] = np.ul[s].stufe;
        }
        if (np.dl[s].gueltig) {
            BE.dl[s] = np.dl[s].wdh ? 2 : 1;
            BE.dl_st[s] = np.dl[s].stufe;
        }
        p->rx_desc[s] = ngm_rx_desc_eintrag(&np.ul[s]);
        if (!np.dl[s].gueltig) continue;
        p->dl[s].gueltig = 1;
        p->dl[s].stufe = np.dl[s].stufe;
        p->dl[s].rv = np.dl[s].rv;
        p->dl[s].len = np.dl[s].len;
        p->dl[s].z = np.dl[s].blk_id;
        p->dl[s].daten = np.dl[s].daten;
        /* C2: Schlitz an eine EK (Quittung möglich) und Quittungsart des Nutzers beim Planen - für das Buch BT */
        p->dl[s].ek = (np.dl[s].nutzer != NGM_NUTZER_KEIN);
        p->dl[s].qart = PL_QART_AUS;
        if (p->dl[s].ek && pl_ngbs_ton(b)) {
            unsigned qa = NGM_QART_AUS, we = 0;
            if (ngm_bs_nutzer_c2((const ngm_bs *)b->mac, np.dl[s].nutzer, NULL, &qa, NULL, &we) == 0)
                p->dl[s].qart = we ? PL_QART_BEIDE : qa;
        }
    }
}
#endif

/* Statistik eines geschriebenen Plans (Muster und MAC) */
static void bs_plan_zaehlen(pl_ngbs *b, const pl_c1_plan *p)
{
    pl_c1_stat *c = &b->c1;
    c->plaene++;
    for (unsigned k = 0; k < PL_SW_EINTRAEGE; k++) {
        if (!p->sw[k].gueltig) continue;
        unsigned al = pl_c1_kand_al(p->sw[k].kand);
        c->worte_al[al <= 3u ? al : 0u]++;
        if (p->sw[k].kand < PL_SW_KANDIDATEN) c->worte_kand[p->sw[k].kand]++;
        if ((p->sw[k].nutz >> 19) & 1u) c->worte_ul++;
        else c->worte_dl++;
    }
    for (unsigned s = 0; s < 4; s++) {
        if (p->dl[s].gueltig && p->dl[s].stufe < 15u) c->dl_schlitze[p->dl[s].stufe]++;
        unsigned su = (p->rx_desc[s] >> 12) & 15u;
        if (su < 15u) c->ul_erteilt[su]++;
    }
}

static void bs_tick(pl_ngbs *b)
{
    static pl_c1_plan p;
    const uint32_t snap = pl_rd(b->dev, HNAP_REG_SCHED_SNAP), now = pl_rd(b->dev, HNAP_REG_TB_TX);
    b->st.irq_sf++;
    b->sfz = b->sfz_da ? sfz_naechst(b->sfz, pl_tb_frame(snap), 12, pl_tb_sf(snap))
                       : (((uint32_t)pl_tb_frame(snap) << 3) | pl_tb_sf(snap));
    b->sfz_da = 1;
    pl_bsagc_takt(&b->agc, (b->sfz & 7u) == 0u);            /* C4i: alles Empfangene ist schon gewertet */
    const uint32_t K = b->sfz + 1u;
    if (b->m_neu_da) { b->m = b->m_neu; b->m_neu_da = 0; }
#if HNAP_NG_MAC
    const int mit_mac = (b->m.art == PL_C1_AUS && b->mac != NULL);
    if (mit_mac) bs_mac_drop_pruefen(b);                    /* COMMIT des vorigen Plans verworfen? (Kopf) */
#endif
    memset(&p, 0, sizeof p);
    memset(&BE, 0, sizeof BE);                              /* C3: Erstsendungen dieses Plans */
    p.sfz = K;
    for (unsigned s = 0; s < 4; s++) p.rx_desc[s] = PL_RX_DESC_KEIN;
    if (!pl_tx_before(now, snap, bs_last_sym(b))) {
        /* nach dem Latch-Punkt: nichts schreiben, die MAC nicht fragen; die PL meldet late_commit selbst (CNT_LATE) */
        b->st.sched_late_skip++;
        b->c1.plaene_spaet++;
#if HNAP_NG_MAC
        if (mit_mac) BM.nicht_gefragt++;
#endif
        if (pl_ngbs_ton(b)) bt_merken(&p, 0);                /* C2: für K nichts gesendet */
        if (b->haken_plan) b->haken_plan(b->haken_arg, b, &p, 0);
        return;
    }
    b->run_active = 1;
    b->run_ok = 1;
    b->run_par = K & 1u;
    b->run_snap = snap;
    if (b->m.art != PL_C1_AUS) bs_muster_plan(b, K, &p);
#if HNAP_NG_MAC
    else if (b->mac) bs_mac_plan(b, K, &p);
#endif
    const int commit = bs_schreiben(b, &p);
    b->run_active = 0;
    b->st.sched_runs++;
    if (pl_ngbs_ton(b)) bt_merken(&p, commit);              /* C2: Zuteilungen für die Auswertung der Tonpakete */
    if (pl_ngbs_c3(b)) {                                    /* C3: Systemblock und Erstsendungen je Stufe (Kopf) */
        const int sb = p.sb.gueltig && (K % PL_SF_RAHMEN) == 0u;
        if (sb) {
            b->c3.sb_geplant++;
            if (commit) b->c3.sb_gesendet++;
            if (commit && !((p.sb.nutz >> 13) & 1u)) b->c3.sb_zu++;   /* ra_offen = Nutzbit 13 (c3_naht.md §2.2) */
        }
        for (unsigned s = 0; s < 4 && commit; s++) {
            if (BE.dl[s] == 1 && BE.dl_st[s] < 15u) b->c3.dl_erst[BE.dl_st[s]]++;
            if (BE.dl[s] == 2) b->c3.dl_wdh++;
            if (BE.ul[s] == 1 && BE.ul_st[s] < 15u) b->c3.ul_erst[BE.ul_st[s]]++;
            if (BE.ul[s] == 2) b->c3.ul_wdh++;
        }
    }
    if (commit) {
        bs_plan_zaehlen(b, &p);
        if (pl_ngbs_c4(b)) {                                /* C4b: Sondierungen und Worte Format G mit COMMIT */
            if (p.sond_gueltig) b->c4.sond_geplant++;
            for (unsigned k = 0; k < PL_SW_EINTRAEGE; k++)
                if (p.sw[k].gueltig && p.sw[k].kennung >= 0xFFF0u && p.sw[k].kennung <= 0xFFFDu) b->c4.gw_gesendet++;
        }
#if HNAP_NG_MAC
        if (mit_mac) {
            BM.commit_da = 1;
            BM.k_commit = K;
            for (unsigned k = 0; k < PL_SW_EINTRAEGE; k++) {
                if (!p.sw[k].gueltig) continue;
                const unsigned al = pl_c1_kand_al(p.sw[k].kand) & 3u;
                if ((p.sw[k].nutz >> 19) & 1u) BM.worte_al_ul[al]++;
                else BM.worte_al_dl[al]++;
            }
        }
#endif
    } else {
        b->c1.plaene_spaet++;
#if HNAP_NG_MAC
        if (mit_mac) {
            ngm_bs_plan_verworfen((ngm_bs *)b->mac, K);
            BM.nicht_geschrieben++;
        }
#endif
    }
    if (b->haken_plan) b->haken_plan(b->haken_arg, b, &p, commit);
}

/* ------------------------------------------------------------------ Empfang */
static void bs_ul_paket(pl_ngbs *b, const pl_pkt *p)
{
    pl_c1_stat *c = &b->c1;
    const unsigned st = p->stufe & 15u;
    c2_w5_zaehlen(&b->c2, p);                                /* C2: Sendungen je Block, Erstsendung (nur Zähler) */
    if (p->verloren) {
        c->rx_verl[st]++;
        c->rx_verl_art[p->verloren < PL_VERL_ARTEN ? p->verloren : 0u]++;      /* [0]: unbekannte Ursache */
    } else {
        /* Messpunkt (d): Ablage W2 an der BS. Entscheidung C1.11: im Musterbetrieb gehen nur Pakete mit richtiger Prüfsumme
         * in die Messwerte - die BS empfängt jeden erteilten UL-Schlitz, auch wenn das UE ihn nicht gesendet hat (nicht
         * synchron, Wort verfehlt); ein solcher Schlitz trägt nur Rauschen und verfälschte Mittel, Kleinst- und Größtwert. */
        if (b->m.art == PL_C1_AUS || p->crc_ok) {
            pl_c1_mess_add(&c->dat, p);
            pl_c1_mess_add(&c->dat_iv, p);
        }
        if (b->m.art != PL_C1_AUS) {
            int e = pl_c1_muster_pruefen(p, 1, NULL);
            if (p->kennung != (b->m.nutzer ? b->m.nutzer : PL_C1_NUTZER)) c->rx_fremd++;   /* C4.16: m.nutzer */
            if (e == 0) c->rx_ok[st]++;
            else if (e == 1) c->rx_falsch[st]++;
            else c->rx_muster[st]++;
        } else {
            if (p->crc_ok) c->rx_ok[st]++;
            else c->rx_falsch[st]++;
        }
    }
#if HNAP_NG_MAC
    if (b->m.art == PL_C1_AUS && b->mac) {
        ngm_rx_paket r;
        if (!p->verloren && p->crc_ok && p->len) pl_c1_mess_add(&BM.ul_s, p);   /* Sekundenzeile: Zeitlage, Ablage, SNR */
        mac_rx_paket(p, sfz_naechst(b->sfz, p->frame, 12, p->sf), &r);
        ngm_bs_paket((ngm_bs *)b->mac, &r);
    }
#endif
}

/* C2: Paket 0xA7 Typ 8, je Tonsymbol eines (Kopf der Datei) */
static void bs_ton_paket(pl_ngbs *b, const pl_pkt *p)
{
    pl_c2_stat *c = &b->c2;
    pl_ton t;
    const int da = pl_pkt_ton(p, &t);
    const unsigned y = t.symbol & 1u;
    const uint32_t J = b->sfz_da ? sfz_naechst(b->sfz, p->frame, 12, p->sf) : (((uint32_t)p->frame << 3) | p->sf);
    const int muster = (b->m.art != PL_C1_AUS);
    unsigned z1 = 0, z2 = 0, alle = 0, z2v = 0, qart = PL_QART_AUS, S = 0;
    int bek = bt_plan(J, &z1, &z2, &alle, &qart);
    if (bek && y == 1u) bek = bt_plan(J - 1u, NULL, &z2v, NULL, NULL);
    if (y == 1u) S = (z2 & 7u) | (z2v & 8u);                 /* T2: D0–D2 von DL J, D3 von DL J − 1 */
    else S = (muster && (alle & 0xCu)) ? 0u : (z1 & 3u);     /* T1: D0, D1 von DL J; ein UE mit D2/D3 sendet in T1 nicht */
    const uint64_t m = t.maske;
    uint64_t soll = 0, verbraucht = 0;
    c->ton_pakete[y]++;
    if (p->verloren) c->ton_verloren[y]++;
    else if (!da || t.rausch == 0u) c->ton_ohne_bezug[y]++;
    c->ton_toene[y] += (uint64_t)__builtin_popcountll(m);
    if (da && t.rausch) {
        c->rausch_n++;
        c->rausch_sum += t.rausch;
        c->rausch_n_iv++;
        c->rausch_sum_iv += t.rausch;
    }
    if (!bek) {
        c->ton_unbekannt[y]++;                               /* eigener Plan fehlt (Start, Neustart): nicht gewertet */
    } else if (muster && b->m.ton) {
        /* Musterbetrieb: erwartete Quittungstöne gegen die erkannten (Kopf der Datei) */
        uint64_t alt = 0;
        const uint64_t srb = (b->m.srton >= 8u && b->m.srton < PL_TON_ZAHL) ? (((uint64_t)1) << b->m.srton) : 0u;
        if (qart == PL_QART_E) {
            for (unsigned q = 0; q < 4u; q++)
                if ((S >> q) & 1u) soll |= ((uint64_t)1) << (2u * q);
        } else if (S) {
            const unsigned qs = (unsigned)__builtin_ctz(S);
            soll = ((uint64_t)1) << (2u * qs);
            alt = ((uint64_t)1) << (2u * qs + 1u);
        }
        for (unsigned tn = 0; tn < 8u; tn++) {
            if (!((soll >> tn) & 1u)) continue;
            c->q_soll[y]++;
            if ((m >> tn) & 1u) {
                c->q_erkannt[y]++;
                pl_c2_pegel_add(&c->pegel[y], t.pegel[tn]);
                pl_c2_pegel_add(&c->pegel_iv[y], t.pegel[tn]);
                verbraucht |= ((uint64_t)1) << tn;
            } else if (alt && ((m >> (tn + 1u)) & 1u)) {     /* Art B/F: Ton 2q* + 1 = richtig und Anforderung */
                c->q_erkannt[y]++;
                c->sr_erkannt[y]++;
                pl_c2_pegel_add(&c->pegel[y], t.pegel[tn + 1u]);
                pl_c2_pegel_add(&c->pegel_iv[y], t.pegel[tn + 1u]);
                verbraucht |= alt;
            } else {
                c->q_verpasst[y]++;
            }
        }
        if (m & srb) {
            c->sr_erkannt[y]++;
            pl_c2_pegel_add(&c->pegel_sr, t.pegel[b->m.srton]);
            pl_c2_pegel_add(&c->pegel_sr_iv, t.pegel[b->m.srton]);
            verbraucht |= srb;
        }
        for (unsigned tn = 0; tn < PL_TON_ZAHL; tn++) {
            if (!(((m & ~verbraucht) >> tn) & 1u)) continue;
            if (tn < 8u) c->q_falsch[y]++;
            else c->s_falsch[y]++;
            pl_c2_pegel_add(&c->pegel_f[y], t.pegel[tn]);
            pl_c2_pegel_add(&c->pegel_f_iv[y], t.pegel[tn]);
        }
    } else if (!muster) {
        /* MAC-Betrieb: Quittungstöne auf zugeteilten Ressourcen = erkannt, sonst widersprüchlich (phy_pl.h) */
        for (unsigned q = 0; q < 4u; q++)
            if ((S >> q) & 1u) soll |= ((uint64_t)3) << (2u * q);
        for (unsigned tn = 0; tn < PL_TON_ZAHL; tn++) {
            if (!((m >> tn) & 1u)) continue;
            if (tn >= 8u) {                                  /* SR-Töne der Nutzer (oder Fehlalarm; das weiß nur die MAC) */
                c->sr_erkannt[y]++;
                pl_c2_pegel_add(&c->pegel_sr, t.pegel[tn]);
                pl_c2_pegel_add(&c->pegel_sr_iv, t.pegel[tn]);
            } else if (((S >> (tn >> 1)) & 1u) && ((m >> (tn & ~1u)) & 3u) != 3u) {
                c->q_erkannt[y]++;
                pl_c2_pegel_add(&c->pegel[y], t.pegel[tn]);
                pl_c2_pegel_add(&c->pegel_iv[y], t.pegel[tn]);
            } else {
                c->q_falsch[y]++;
                pl_c2_pegel_add(&c->pegel_f[y], t.pegel[tn]);
                pl_c2_pegel_add(&c->pegel_f_iv[y], t.pegel[tn]);
            }
        }
    }
    if (b->haken_spur) {
        char z[1024];                                        /* C3-Nachtrag: 640 → 1024 für den Teil "tafel … traeger …" */
        size_t w = 0;
        int r = snprintf(z, sizeof z, "TON BS %u T%u verloren %u RB %u maske 0x%011llx soll 0x%02x plan %d pegel", (unsigned)J,
                         y + 1u, p->verloren, t.rausch, (unsigned long long)m, (unsigned)(soll & 0xFFu), bek);
        w = (r < 0) ? 0 : (size_t)r;
        for (unsigned tn = 0; tn < PL_TON_ZAHL && w + 12u < sizeof z; tn++) {
            if (!((m >> tn) & 1u)) continue;
            r = snprintf(z + w, sizeof z - w, " %u=%u", tn, (unsigned)t.pegel[tn]);
            if (r > 0) w += (size_t)r;
        }
        if (pl_ngbs_c3(b) && w + 20u < sizeof z) {           /* C3-Nachtrag (Kopf): Ton → Träger k in der gewählten Tafel */
            const unsigned tafel = pl_tontafel(&b->cfg);
            r = snprintf(z + w, sizeof z - w, " tafel %u traeger", tafel == PL_TONTAFEL_4 ? 4u : 3u);
            if (r > 0) w += (size_t)r;
            for (unsigned tn = 0; tn < PL_TON_ZAHL && w + 12u < sizeof z; tn++) {
                if (!((m >> tn) & 1u)) continue;
                r = snprintf(z + w, sizeof z - w, " %u:%+d", tn, pl_ton_traeger(tafel, tn));
                if (r > 0) w += (size_t)r;
            }
        }
        b->haken_spur(b->haken_arg, z);
    }
#if HNAP_NG_MAC
    if (!muster && b->mac) {
        ngm_ton_paket nt;
        memset(&nt, 0, sizeof nt);
        nt.sfz = J;
        nt.symbol = (uint8_t)y;                              /* NGM_TON_T1 = 0, NGM_TON_T2 = 1 = W1.slot */
        nt.verloren = (uint8_t)p->verloren;
        nt.maske = m;
        memcpy(nt.pegel, t.pegel, NGM_TON_ZAHL);
        nt.rausch = (uint16_t)t.rausch;
        ngm_bs_ton((ngm_bs *)b->mac, &nt);
    }
#endif
}

/* C3: Paket 0xA7 Typ 12 "Anfrage" (Kopf); je RA-Akquisition im zulässigen Bereich eines, auch crc_ok = 0 und verloren ≠ 0 */
static void bs_anfrage(pl_ngbs *b, const pl_pkt *p)
{
    pl_c3_stat *c = &b->c3;
    pl_ra a;
    const int da = pl_pkt_ra(p, &a);
    c->ra_pakete++;
    if (p->verloren || !da) {
        c->ra_verloren++;
    } else {
        if (a.crc_ok) c->ra_gueltig++;
        else c->ra_falsch++;
        if (a.crc_ok && b->m.art != PL_C1_AUS && ((ngm_ra_nutz(a.block) >> 2) & 0xFFFFFFu) != PL_C3_RA_KENNUNG(b->m.ek))
            c->ra_kennung_fremd++;                           /* Musterbetrieb: Kennung des Musters (phy_pl.h) */
        if (c->ra_n == 0 || a.rach_timing < c->ra_timing_min) c->ra_timing_min = a.rach_timing;
        if (c->ra_n == 0 || a.rach_timing > c->ra_timing_max) c->ra_timing_max = a.rach_timing;
        c->ra_timing_last = a.rach_timing;
        c->ra_n++;
        pl_c1_mess_add(&c->ra_mess, p);
        pl_c1_mess_add(&c->ra_mess_iv, p);
    }
#if HNAP_NG_MAC
    if (b->m.art == PL_C1_AUS && b->mac) {
        ngm_ra_paket r;
        memset(&r, 0, sizeof r);
        r.sfz = sfz_naechst(b->sfz, p->frame, 12, p->sf);
        r.crc_ok = (uint8_t)(da && a.crc_ok ? 1u : 0u);
        r.verloren = (uint8_t)p->verloren;
        r.block = a.block;
        r.rach_timing = (int16_t)(p->w[5] >> 16);
        r.tau8 = p->tau;
        r.snr_db = pl_ng_snr_db(p->sum_yg, p->sum_yu);
        r.cfo_hz = pl_ng_cfo_hz(p->cfo);
        if (c->ra_pakete <= 32u || (c->ra_pakete & 63u) == 0u)
            printf("[NG BS] Anfrage: Rahmen %u, crc_ok %u, verloren %u, rach_timing %d Abtastwerte, tau %+d/8, SNR %.1f dB, "
                   "Ablage %+.0f Hz, block 0x%09llx (%llu. Paket Typ 12)\n", (unsigned)p->frame, (unsigned)r.crc_ok,
                   (unsigned)r.verloren, r.rach_timing, r.tau8, r.snr_db, r.cfo_hz, (unsigned long long)r.block,
                   (unsigned long long)c->ra_pakete);
        ngm_bs_anfrage((ngm_bs *)b->mac, &r);
    }
#endif
}

/* C4b: Paket 0xA7 Typ 9 "Sondierung" (phy_pl.h, "Meilenstein C4", C4b); je gültigem RX_SOND-Eintrag eines */
static void bs_sond(pl_ngbs *b, const pl_pkt *p)
{
    pl_c4_stat *c = &b->c4;
    pl_sond so;
    if (!pl_pkt_sond(p, &so)) return;
    const double snr = pl_ng_snr_db(p->sum_yg, p->sum_yu);
    c->sond_pakete++;
    if (so.verloren) {
        c->sond_verloren++;
    } else if (!isnan(snr) && snr >= PL_C3_SIGNAL_MIN_DB) {
        c->sond_signal++;
        c->sond_tau_sum += p->tau;
        c->sond_snr_sum += snr;
    }
#if HNAP_NG_MAC
    if (b->m.art == PL_C1_AUS && b->mac) {
        ngm_sond_paket sp;
        memset(&sp, 0, sizeof sp);
        sp.sfz = sfz_naechst(b->sfz, p->frame, 12, p->sf);
        sp.nutzer = (uint8_t)so.nutzer;
        sp.verloren = (uint8_t)so.verloren;
        sp.snr_db = so.verloren ? NAN : snr;
        sp.tau8 = so.verloren ? 0 : p->tau;
        sp.cfo_hz = so.verloren ? 0.0 : pl_ng_cfo_hz(p->cfo);
        ngm_bs_sondierung((ngm_bs *)b->mac, &sp);
    }
#endif
}

static void bs_ra(pl_ngbs *b, const pl_pkt *p)
{
    if (pl_ngbs_c3(b)) b->c3.ra_alt++;                      /* C3: alter RA-Burst (Stufe 1; C3.20: kommt nicht mehr) */
    if (!p->crc_ok || p->len < 2) { b->st.assoc_crc_bad++; return; }
    if (b->st.ra_n == 0 || p->timing < b->st.ra_timing_min) b->st.ra_timing_min = p->timing;
    if (b->st.ra_n == 0 || p->timing > b->st.ra_timing_max) b->st.ra_timing_max = p->timing;
    b->st.ra_timing_last = p->timing;
    b->st.ra_n++;
    /* C3.20: an die MAC geht der alte RA-Burst nicht mehr (ngm_bs_ra entfällt; ab Stufe 3 sendet das PL kein 0xA5 Typ 6) */
}

static void bs_leeren(pl_ngbs *b)
{
    static pl_pkt p;
    uint32_t lvl = pl_rd(b->dev, HNAP_REG_RXQ_LEVEL);
    while (lvl) {
        int r = pl_read_pkt(b->dev, &p, &lvl);
        if (r < 0) { fprintf(stderr, "[NG BS] RXQ: Paketanfang fehlt (W0 0x%08x)\n", p.w[0]); break; }
        if (r == 0) break;
        b->st.pkt[p.type & 15u]++;
        if (!p.crc_ok) b->st.pkt_crc_bad[p.type & 15u]++;
        b->st.pkt_bytes += p.len;
        pl_stats_ng(&b->st, &p);                        /* 0xA6/0xA7-Datenpakete: Stufe, Durchläufe, SNR, tau */
        /* C4i: Pegel jedes Pakets, das von einem UE stammt (W3 trägt bei allen die mittlere Leistung E[37:22]) */
        if (p.type == PL_PKT_UL_DATA || p.type == HNAP_RXQ_TYPE_TON || p.type == HNAP_RXQ_TYPE_SOND ||
            p.type == HNAP_RXQ_TYPE_RA || p.type == PL_PKT_ASSOC) pl_bsagc_paket(&b->agc, p.rssi_hi);
        if (p.c && p.type == PL_PKT_UL_DATA) bs_ul_paket(b, &p);
        else if (p.c && p.type == HNAP_RXQ_TYPE_TON) bs_ton_paket(b, &p);     /* C2: Tonsymbol T1/T2 */
        else if (p.c && p.type == HNAP_RXQ_TYPE_RA) bs_anfrage(b, &p);        /* C3: Anfrage (Kopf) */
        else if (p.c && p.type == HNAP_RXQ_TYPE_SOND) bs_sond(b, &p);         /* C4b: Sondierung */
        else if (!p.ng && p.type == PL_PKT_ASSOC) bs_ra(b, &p);
        else if (!p.ng && p.type == PL_PKT_OVF) b->st.ovf_marks++;
        if (b->haken_rx) b->haken_rx(b->haken_arg, b, &p);
        if (!lvl) lvl = pl_rd(b->dev, HNAP_REG_RXQ_LEVEL);
    }
}

/* C4i: Empfangsverstärkung (pl_bsagc.h) */
void pl_ngbs_agc(pl_ngbs *b, int an, int gain, int gmin, int gmax) { pl_bsagc_init(&b->agc, an, gain, gmin, gmax); }
int pl_ngbs_agc_holen(pl_ngbs *b, int *gain) { return pl_bsagc_holen(&b->agc, gain); }

void pl_ngbs_irq(pl_ngbs *b, uint32_t st)
{
    if (st & PL_IRQ_SF_TICK) {                               /* Laufzeitmessung: Beginn (Kopf); nur die Uhr */
        BZ.t_irq = pl_time_us(b->dev);
        BZ.t_da = 1;
    }
    b->st.irq++;
    pl_wr(b->dev, HNAP_REG_IRQ_STATUS, st & ~PL_IRQ_RXQ_NE);     /* Pulsquellen quittieren */
    if (st & (PL_IRQ_LATE | PL_IRQ_ERR)) {
        uint32_t e = pl_rd(b->dev, HNAP_REG_ERR_STATUS);
        pl_wr(b->dev, HNAP_REG_ERR_STATUS, e);
        pl_stats_err(&b->st, e);
        if (st & PL_IRQ_LATE) b->st.irq_late++;
        if (st & PL_IRQ_ERR) b->st.irq_err++;
    }
    /* erst alles Empfangene, dann der Plan (die MAC sieht alle UL-Pakete vor dem Tick, ngm_phy.h) */
    if (st & PL_IRQ_RXQ_NE) { b->st.irq_rxq++; bs_leeren(b); }
    if (st & PL_IRQ_SF_TICK) bs_tick(b);
    if (st & PL_IRQ_RXQ_NE) {
        bs_leeren(b);
        pl_wr(b->dev, HNAP_REG_IRQ_STATUS, PL_IRQ_RXQ_NE);      /* Pegelquelle: erst leeren, dann löschen */
    }
}

/* ------------------------------------------------------------------ Statistik */
static const char *art_name(int art)
{
    static const char *const N[4] = { "aus", "dl", "ul", "beide" };
    return (art >= 0 && art < 4) ? N[art] : "?";
}

static size_t anh(char *buf, size_t len, size_t w, const char *fmt, ...) __attribute__((format(printf, 4, 5)));
static size_t anh(char *buf, size_t len, size_t w, const char *fmt, ...)
{
    if (w >= len) return w;
    va_list ap;
    va_start(ap, fmt);
    int r = vsnprintf(buf + w, len - w, fmt, ap);
    va_end(ap);
    return (r < 0) ? len : w + (size_t)r;
}

/* Empfang je Stufe "s:richtig/falsch/verloren" (falsch = Prüfsumme falsch + Muster falsch) seit merk */
static size_t je_stufe(char *buf, size_t len, size_t w, const pl_c1_stat *s, const pl_c1_stat *m)
{
    int any = 0;
    for (unsigned k = 0; k < 16; k++) {
        uint64_t ok = s->rx_ok[k] - (m ? m->rx_ok[k] : 0), fa = s->rx_falsch[k] + s->rx_muster[k] -
                      (m ? m->rx_falsch[k] + m->rx_muster[k] : 0), ve = s->rx_verl[k] - (m ? m->rx_verl[k] : 0);
        if (ok || fa || ve) {
            w = anh(buf, len, w, " %u:%llu/%llu/%llu", k, (unsigned long long)ok, (unsigned long long)fa, (unsigned long long)ve);
            any = 1;
        }
    }
    if (!any) w = anh(buf, len, w, " keine");
    return w;
}

/* ------------------------------------------------------------------ C2: Texte der Zeilen */
#define D64(f) ((unsigned long long)(s->f - m->f))

/* Zwischenstände "seit der letzten Zeile" löschen und den Merkstand nachziehen (ein Leser je Betrieb, Kopf der Datei) */
static void c2_merk_nachziehen(pl_ngbs *b, const pl_c2_zaehler *z2)
{
    for (unsigned y = 0; y < 2u; y++) {
        memset(&b->c2.pegel_iv[y], 0, sizeof b->c2.pegel_iv[y]);
        memset(&b->c2.pegel_f_iv[y], 0, sizeof b->c2.pegel_f_iv[y]);
    }
    memset(&b->c2.pegel_sr_iv, 0, sizeof b->c2.pegel_sr_iv);
    b->c2.rausch_n_iv = 0;
    b->c2.rausch_sum_iv = 0;
    b->c2_merk = b->c2;
    b->z2_merk = *z2;
}

/* Rauschbezug: Mittel der RB der Tonpakete seit der letzten Zeile; RB = 256·log2(σ²) + 32 768 (ng/sim/ton_fest.py E-T10) */
static size_t rb_text(char *buf, size_t len, size_t w, const pl_c2_stat *s)
{
    if (!s->rausch_n_iv) return anh(buf, len, w, "Rauschbezug -");
    const double rb = (double)s->rausch_sum_iv / (double)s->rausch_n_iv;
    return anh(buf, len, w, "Rauschbezug RB %.0f (10·lg σ² = %.1f dB)", rb, (rb - 32768.0) / 256.0 * 3.0103);
}

/* Musterbetrieb mit Tönen, Abschnitt der Zeile "[BS] C1 …" (alles Zuwachs seit der vorigen Zeile):
 *   "; C2 Töne Art a SR-Ton t: T1 Pakete +n (verloren +n, ohne Rauschbezug +n, ohne Plan +n) Soll +s erkannt +e verpasst +v
 *    falsch +q/+r SR +n Pegel <erkannte Quittungstöne>, falsche <…>; T2 …; SR-Pegel <…>; Rauschbezug RB r (…); CNT_TON +n
 *    (Tonpakete: +n Töne)"
 *   Soll/erkannt/verpasst = erwartete Quittungstöne nach den eigenen Zuteilungen (Kopf der Datei); falsch +q/+r = erkannte,
 *   nicht erwartete Töne 0–7 / 8–43 (ohne den SR-Ton); Pegel = Pegelbytes in dB über dem Rauschen je Platz. */
static size_t c2_muster_text(pl_ngbs *b, char *buf, size_t len, size_t w, const pl_c2_zaehler *z2)
{
    const pl_c2_stat *s = &b->c2, *m = &b->c2_merk;
    char g1[64], g2[64];
    w = anh(buf, len, w, "; C2 Töne Art %s SR-Ton %u:", b->m.ton ? pl_qart_name((unsigned)(b->m.ton - 1)) : "aus", b->m.srton);
    for (unsigned y = 0; y < 2u; y++) {
        pl_c2_pegel_text(&s->pegel_iv[y], g1, sizeof g1);
        pl_c2_pegel_text(&s->pegel_f_iv[y], g2, sizeof g2);
        w = anh(buf, len, w, " T%u Pakete +%llu (verloren +%llu, ohne Rauschbezug +%llu, ohne Plan +%llu) Soll +%llu erkannt +%llu "
                "verpasst +%llu falsch +%llu/+%llu SR +%llu Pegel %s, falsche %s;", y + 1u, D64(ton_pakete[y]), D64(ton_verloren[y]),
                D64(ton_ohne_bezug[y]), D64(ton_unbekannt[y]), D64(q_soll[y]), D64(q_erkannt[y]), D64(q_verpasst[y]),
                D64(q_falsch[y]), D64(s_falsch[y]), D64(sr_erkannt[y]), g1, g2);
    }
    pl_c2_pegel_text(&s->pegel_sr_iv, g1, sizeof g1);
    w = anh(buf, len, w, " SR-Pegel %s; ", g1);
    w = rb_text(buf, len, w, s);
    w = anh(buf, len, w, "; CNT_TON +%u (Tonpakete: +%llu Töne)", z2->ton - b->z2_merk.ton,
            (unsigned long long)(s->ton_toene[0] + s->ton_toene[1] - m->ton_toene[0] - m->ton_toene[1]));
    return w;
}

void pl_ngbs_zeile(pl_ngbs *b, char *buf, size_t len)
{
    pl_c1_zaehler z;
    char mt[200];
    pl_c1_zaehler_lesen(b->dev, &z);
    if (!b->merk_da) { memset(&b->merk, 0, sizeof b->merk); memset(&b->z_merk, 0, sizeof b->z_merk); b->merk_da = 1; }
    const pl_c1_stat *s = &b->c1, *m = &b->merk;
    const pl_c1_zaehler *zm = &b->z_merk;
    size_t w = 0;
    if (len) buf[0] = 0;
    if (b->m.art != PL_C1_AUS) {
        if (b->m.kand >= 0) w = anh(buf, len, w, "[BS] C1 Muster %s Stufe %u Kandidat %d (AL%u)", art_name(b->m.art), b->m.stufe,
                                     b->m.kand, pl_c1_kand_al((unsigned)b->m.kand));
        else if (b->m.al == 0) w = anh(buf, len, w, "[BS] C1 Muster %s Stufe %u Kandidat je Unterrahmen (Tafel)",
                                       art_name(b->m.art), b->m.stufe);
        else w = anh(buf, len, w, "[BS] C1 Muster %s Stufe %u AL%d", art_name(b->m.art), b->m.stufe, b->m.al);
    } else {
        w = anh(buf, len, w, "[BS] C1 MAC");
    }
    uint64_t n_dl = 0, n_mu = 0;
    for (unsigned k = 0; k < 15; k++) n_dl += s->dl_schlitze[k] - m->dl_schlitze[k];
    for (unsigned k = 0; k < 16; k++) n_mu += s->rx_muster[k] - m->rx_muster[k];
    w = anh(buf, len, w, ": Pläne +%llu (zu spät +%llu); Worte AL1 +%llu AL2 +%llu AL3 +%llu (DL +%llu, UL +%llu); "
            "DL-Schlitze +%llu; UL Stufe:richtig/falsch/verloren",
            (unsigned long long)(s->plaene - m->plaene), (unsigned long long)(s->plaene_spaet - m->plaene_spaet),
            (unsigned long long)(s->worte_al[1] - m->worte_al[1]), (unsigned long long)(s->worte_al[2] - m->worte_al[2]),
            (unsigned long long)(s->worte_al[3] - m->worte_al[3]), (unsigned long long)(s->worte_dl - m->worte_dl),
            (unsigned long long)(s->worte_ul - m->worte_ul), (unsigned long long)n_dl);
    w = je_stufe(buf, len, w, s, m);
    pl_c1_mess_text(&s->dat_iv, mt, sizeof mt);
    w = anh(buf, len, w, "; Muster falsch +%llu, fremd +%llu; UL (%llu Pakete mit richtiger Prüfsumme) %s", (unsigned long long)n_mu,
            (unsigned long long)(s->rx_fremd - m->rx_fremd), (unsigned long long)s->dat_iv.n, mt);
    w = anh(buf, len, w, "; PL CNT_VERLOREN F/S/A/D +%u/+%u/+%u/+%u, CNT_LATE +%u, CNT_COMMIT_DROP +%u, "
            "CNT_CRC_OK/BAD_DATA +%u/+%u", z.verl[0] - zm->verl[0], z.verl[1] - zm->verl[1], z.verl[2] - zm->verl[2],
            z.verl[3] - zm->verl[3], z.late - zm->late, z.commit_drop - zm->commit_drop, z.crc_ok - zm->crc_ok,
            z.crc_bad - zm->crc_bad);
    zeit_text(&BZ.zeile, mt, sizeof mt);                    /* Laufzeit Interrupt SF_TICK bis COMMIT seit der vorigen Zeile */
    w = anh(buf, len, w, "; %s", mt);
    if (b->m.art != PL_C1_AUS && pl_ngbs_ton(b)) {          /* C2: Musterbetrieb mit Tönen (mit MAC: Sekundenzeile) */
        pl_c2_zaehler z2;
        pl_c2_zaehler_lesen(b->dev, &z2);
        w = c2_muster_text(b, buf, len, w, &z2);
        c2_merk_nachziehen(b, &z2);
    }
    (void)w;
    memset(&BZ.zeile, 0, sizeof BZ.zeile);
    b->merk = b->c1;
    b->z_merk = z;
    memset(&b->c1.dat_iv, 0, sizeof b->c1.dat_iv);
}

void pl_ngbs_abschluss(pl_ngbs *b, FILE *o)
{
    const pl_c1_stat *s = &b->c1;
    char t[1024], mt[200];
    size_t w = 0;
    pl_c1_zaehler z;
    pl_c1_zaehler_lesen(b->dev, &z);
    fprintf(o, "[BS] C1 Abschluss: Pläne %llu, zu spät %llu; Worte AL1 %llu AL2 %llu AL3 %llu (DL %llu, UL %llu), je Kandidat "
            "SE0 %llu SE1 %llu SE2 %llu SE0+1 %llu SE0+1+2 %llu\n", (unsigned long long)s->plaene,
            (unsigned long long)s->plaene_spaet, (unsigned long long)s->worte_al[1], (unsigned long long)s->worte_al[2],
            (unsigned long long)s->worte_al[3], (unsigned long long)s->worte_dl, (unsigned long long)s->worte_ul,
            (unsigned long long)s->worte_kand[0], (unsigned long long)s->worte_kand[1], (unsigned long long)s->worte_kand[2],
            (unsigned long long)s->worte_kand[3], (unsigned long long)s->worte_kand[4]);
    t[0] = 0;
    for (unsigned k = 0; k < 15; k++)
        if (s->dl_schlitze[k] || s->ul_erteilt[k])
            w = anh(t, sizeof t, w, " %u:%llu/%llu", k, (unsigned long long)s->dl_schlitze[k], (unsigned long long)s->ul_erteilt[k]);
    fprintf(o, "[BS]   gesendete DL-Schlitze/erteilte UL-Schlitze je Stufe:%s\n", w ? t : " keine");
    w = 0;
    t[0] = 0;
    for (unsigned k = 0; k < 16; k++)
        if (s->rx_ok[k] || s->rx_falsch[k] || s->rx_muster[k] || s->rx_verl[k])
            w = anh(t, sizeof t, w, " %u:%llu/%llu/%llu/%llu", k, (unsigned long long)s->rx_ok[k],
                    (unsigned long long)s->rx_falsch[k], (unsigned long long)s->rx_muster[k], (unsigned long long)s->rx_verl[k]);
    fprintf(o, "[BS]   UL je Stufe richtig/Prüfsumme falsch/Muster falsch/verloren:%s; verloren je Ursache "
            "Fenster/Stau/Auftrag/Dekoder/unbekannt %llu/%llu/%llu/%llu/%llu; fremder Nutzer %llu\n", w ? t : " keine",
            (unsigned long long)s->rx_verl_art[1], (unsigned long long)s->rx_verl_art[2], (unsigned long long)s->rx_verl_art[3],
            (unsigned long long)s->rx_verl_art[4], (unsigned long long)s->rx_verl_art[0], (unsigned long long)s->rx_fremd);
    pl_c1_mess_text(&s->dat, mt, sizeof mt);
    fprintf(o, "[BS]   UL-Pakete (Messwerte; im Musterbetrieb nur die mit richtiger Prüfsumme, %llu): %s\n",
            (unsigned long long)s->dat.n, mt);
    fprintf(o, "[BS]   PL (seit dem Laden des Bitstroms): CNT_VERLOREN F/S/A/D %u/%u/%u/%u, CNT_LATE %u, CNT_COMMIT_DROP %u, "
            "CNT_CRC_OK/BAD_DATA %u/%u\n", z.verl[0], z.verl[1], z.verl[2], z.verl[3], z.late, z.commit_drop, z.crc_ok,
            z.crc_bad);
    zeit_text(&BZ.ges, mt, sizeof mt);
    fprintf(o, "[BS]   Laufzeit vom Interrupt SF_TICK bis zum COMMIT über den Lauf: %s; SCHED_SYM %u, Grenze Symbol %u, "
            "Budget %u Symbole = %.2f ms\n", mt, b->cfg.sched_sym, bs_last_sym(b),
            bs_last_sym(b) > b->cfg.sched_sym ? bs_last_sym(b) - b->cfg.sched_sym : 0u,
            (bs_last_sym(b) > b->cfg.sched_sym ? (double)(bs_last_sym(b) - b->cfg.sched_sym) : 0.0) * 68.0 / 256.0);
    if (pl_ngbs_ton(b) || pl_ngbs_harq(b)) {                /* C2: Summen über den Lauf */
        const pl_c2_stat *c = &b->c2;
        pl_c2_zaehler z2;
        char g1[64], g2[64];
        pl_c2_zaehler_lesen(b->dev, &z2);
        fprintf(o, "[BS]   C2 (harq_en %d, ton_en %d): CNT_TON %u, CNT_HARQ_KOMB %u (seit dem Laden des Bitstroms); UL-Pakete "
                "Erstsendung richtig/falsch %llu/%llu, Wiederholung richtig/falsch %llu/%llu, Sendungen je richtigem Block "
                "1/2/3/4 %llu/%llu/%llu/%llu\n", pl_ngbs_harq(b), pl_ngbs_ton(b), z2.ton, z2.komb,
                (unsigned long long)c->erst_ok, (unsigned long long)c->erst_falsch, (unsigned long long)c->wdh_ok,
                (unsigned long long)c->wdh_falsch, (unsigned long long)c->sendungen[0], (unsigned long long)c->sendungen[1],
                (unsigned long long)c->sendungen[2], (unsigned long long)c->sendungen[3]);
        for (unsigned y = 0; y < 2u && pl_ngbs_ton(b); y++) {
            pl_c2_pegel_text(&c->pegel[y], g1, sizeof g1);
            pl_c2_pegel_text(&c->pegel_f[y], g2, sizeof g2);
            fprintf(o, "[BS]   C2 Tonsymbol T%u: Pakete %llu (verloren %llu, ohne Rauschbezug %llu, ohne Plan %llu), erkannte Töne "
                    "%llu; Quittungstöne Soll %llu erkannt %llu verpasst %llu, falsch %llu (Töne 0-7) / %llu (Töne 8-43), SR "
                    "%llu; Pegel der Quittungstöne %s, der falschen %s\n", y + 1u, (unsigned long long)c->ton_pakete[y],
                    (unsigned long long)c->ton_verloren[y], (unsigned long long)c->ton_ohne_bezug[y],
                    (unsigned long long)c->ton_unbekannt[y], (unsigned long long)c->ton_toene[y],
                    (unsigned long long)c->q_soll[y], (unsigned long long)c->q_erkannt[y], (unsigned long long)c->q_verpasst[y],
                    (unsigned long long)c->q_falsch[y], (unsigned long long)c->s_falsch[y], (unsigned long long)c->sr_erkannt[y],
                    g1, g2);
        }
        if (pl_ngbs_ton(b)) {
            pl_c2_pegel_text(&c->pegel_sr, g1, sizeof g1);
            fprintf(o, "[BS]   C2 SR-Töne: Pegel %s; Rauschbezug RB im Mittel %.0f über %llu Tonpakete (0 = keiner)\n", g1,
                    c->rausch_n ? (double)c->rausch_sum / (double)c->rausch_n : 0.0, (unsigned long long)c->rausch_n);
        }
    }
    if (pl_ngbs_c3(b)) {                                    /* C3: Summen über den Lauf (Kopf) */
        const pl_c3_stat *c = &b->c3;
        pl_sync_st sy;
        char rt[64];
        pl_sync_lesen(b->dev, &sy);
        pl_c1_mess_text(&c->ra_mess, mt, sizeof mt);
        if (c->ra_n) snprintf(rt, sizeof rt, "%d … %d", c->ra_timing_min, c->ra_timing_max);
        else snprintf(rt, sizeof rt, "-");
        const uint32_t thr = pl_rd(b->dev, HNAP_REG_SYNC_THR);   /* C3-Nachtrag (Kopf) */
        fprintf(o, "[BS]   C3 (ra_alt %d): Systemblöcke geplant %llu, gesendet %llu (ra_offen 0: %llu); Anfragen Typ 12 %llu (gültig "
                "%llu, falsch %llu, verloren %llu), rach_timing %s, Referenz %s; RA alt Typ 6 %llu; SYNC_CFO_ROH %+.0f Hz, "
                "CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL %u/%u/%u/%u/%u (seit dem Laden des Bitstroms); SYNC_THR 0x%08x (%s)\n",
                0,                                       /* C3.20: --ra-alt entfällt, Format der Zeile bleibt */
                (unsigned long long)c->sb_geplant, (unsigned long long)c->sb_gesendet, (unsigned long long)c->sb_zu,
                (unsigned long long)c->ra_pakete, (unsigned long long)c->ra_gueltig, (unsigned long long)c->ra_falsch,
                (unsigned long long)c->ra_verloren, rt, mt, (unsigned long long)c->ra_alt, pl_ng_cfo_hz(sy.cfo_roh),
                (unsigned)sy.n_frei, (unsigned)sy.n_abgel, (unsigned)sy.n_verlust, (unsigned)sy.n_det, (unsigned)sy.n_s1fehl,
                (unsigned)thr, pl_sync_thr_name(thr, b->cfg.sync_thr_s3));
    }
}

/* ------------------------------------------------------------------ C3: Zeilen "[BS] C3 …" (Formate im Kopf der Datei) */
#if HNAP_NG_MAC
#define DMC3(f) ((unsigned long long)(ms.f - mm->f))         /* Zuwachs eines MAC-Zählers (C3; DM steht erst weiter unten) */

/* 15 Zahlen "a/b/…/o" (Zuwachs je Stufe 0 … 14) */
static size_t c3_stufen(char *buf, size_t len, size_t w, const uint64_t *a, const uint64_t *m)
{
    for (unsigned k = 0; k < 15u; k++) w = anh(buf, len, w, "%s%llu", k ? "/" : "", (unsigned long long)(a[k] - m[k]));
    return w;
}
#endif

void pl_ngbs_c3_zeilen(pl_ngbs *b, char *buf, size_t len)
{
    pl_sync_st sy;
    uint32_t cn[6];
    char st[400], mt[200], rt[64];
    size_t w = 0;
    if (len) buf[0] = 0;
    if (!pl_ngbs_c3(b)) return;
    pl_sync_lesen(b->dev, &sy);
    cn[0] = pl_rd(b->dev, HNAP_REG_CNT_SYNC);
    cn[1] = pl_rd(b->dev, HNAP_REG_CNT_CRC_OK_SYNCINFO);
    cn[2] = pl_rd(b->dev, HNAP_REG_CNT_CRC_BAD_SYNCINFO);
    cn[3] = pl_rd(b->dev, HNAP_REG_CNT_CRC_OK_RACH);
    cn[4] = pl_rd(b->dev, HNAP_REG_CNT_CRC_BAD_RACH);
    cn[5] = pl_rd(b->dev, HNAP_REG_CNT_RACH);
    if (!b->c3_merk_da) {                                   /* erster Aufruf: Zuwachs ab hier */
        memset(&b->c3_merk, 0, sizeof b->c3_merk);
        b->sy_merk = sy;
        memcpy(b->cnt_merk, cn, sizeof b->cnt_merk);
        b->c3_merk_da = 1;
#if HNAP_NG_MAC
        C3M.da = 0;
#endif
    }
    const pl_c3_stat *s = &b->c3, *m = &b->c3_merk;
    const double t = (double)(pl_time_us(b->dev) - b->t0_us) / 1e6;
    pl_sync_text(&sy, &b->sy_merk, cn[0], b->cnt_merk[0], st, sizeof st);
    pl_c1_mess_text(&s->ra_mess_iv, mt, sizeof mt);
    if (s->ra_n > m->ra_n) snprintf(rt, sizeof rt, "%d (%d … %d)", s->ra_timing_last, s->ra_timing_min, s->ra_timing_max);
    else snprintf(rt, sizeof rt, "-");
    const uint32_t thr = pl_rd(b->dev, HNAP_REG_SYNC_THR);  /* C3-Nachtrag (Kopf): gesetzte Schwelle */
    w = anh(buf, len, w, "[BS] C3 %.0f s: %s; SYNC_THR 0x%08x (%s); Systemblock geplant +%llu gesendet +%llu (ra_offen 0 +%llu), "
            "CNT_CRC_OK_SYNCINFO "
            "+%u; Anfragen Typ 12 +%llu (gültig +%llu, falsch +%llu, verloren +%llu, Kennung fremd +%llu), rach_timing %s, Referenz "
            "%s; RA alt Typ 6 +%llu; CNT_CRC_OK/BAD_RACH +%u/+%u, CNT_RACH +%u", t, st, (unsigned)thr,
            pl_sync_thr_name(thr, b->cfg.sync_thr_s3), D64(sb_geplant), D64(sb_gesendet),
            D64(sb_zu), cn[1] - b->cnt_merk[1], D64(ra_pakete), D64(ra_gueltig), D64(ra_falsch), D64(ra_verloren),
            D64(ra_kennung_fremd), rt, mt, D64(ra_alt),
            cn[3] - b->cnt_merk[3], cn[4] - b->cnt_merk[4], cn[5] - b->cnt_merk[5]);
#if HNAP_NG_MAC
    if (b->m.art == PL_C1_AUS && b->mac) {
        ngm_bs_stat ms;
        ngm_bs_statistik((const ngm_bs *)b->mac, &ms);
        if (!C3M.da) { C3M.m = ms; C3M.da = 1; }
        const ngm_bs_stat *mm = &C3M.m;
        w = anh(buf, len, w, "\n[BS] C3 MAC %.0f s: Systemblöcke +%llu (zu +%llu), Anfragen +%llu (CRC/verloren +%llu, Anlaufsperre "
                "+%llu, abgewiesen +%llu, kein Platz +%llu, Kennung wiederholt +%llu, fremd +%llu), Anmeldungen +%llu, Frist N10 "
                "+%llu; Abfragen erste +%llu frei +%llu; UL ohne Signal Frist +%llu Abbruch +%llu; Worte gemischt über Stufe 2 +%llu",
                t, DMC3(sb_gesendet), DMC3(sb_zu), DMC3(ra_ein), DMC3(ra_crc), DMC3(ra_anlauf), DMC3(ra_verworfen),
                DMC3(ra_kein_platz), DMC3(ra_doppelt), DMC3(ra_fremd), DMC3(anmeldungen), DMC3(anmeld_frist),
                DMC3(abfragen_erst), DMC3(abfragen_frei), DMC3(ul_leer_frist), DMC3(ul_leer_abbruch), DMC3(worte_gemischt_hoch));
        w = anh(buf, len, w, "\n[BS] C3 STUFEN %.0f s: DL-Erstsendungen je Stufe 0–14 ", t);
        w = c3_stufen(buf, len, w, s->dl_erst, m->dl_erst);
        w = anh(buf, len, w, " (Wiederholungen +%llu); UL-Erstsendungen je Stufe 0–14 ", D64(dl_wdh));
        w = c3_stufen(buf, len, w, s->ul_erst, m->ul_erst);
        w = anh(buf, len, w, " (Wiederholungen +%llu)", D64(ul_wdh));
        C3M.m = ms;
    }
#endif
    (void)w;
    b->c3_merk = b->c3;
    memset(&b->c3.ra_mess_iv, 0, sizeof b->c3.ra_mess_iv);
    b->sy_merk = sy;
    memcpy(b->cnt_merk, cn, sizeof b->cnt_merk);
}

#if HNAP_NG_MAC
/* ------------------------------------------------------------------ Sekundenzeile des MAC-Wegs (C1.15) */
/* Zuwachs je Stufe seit dem Merkstand: " s:n" für jede Stufe mit Zuwachs, sonst " -" */
static size_t liste_stufen(char *buf, size_t len, size_t w, const uint64_t *a, const uint64_t *m)
{
    int any = 0;
    for (unsigned k = 0; k < 15u; k++) {
        const uint64_t d = a[k] - m[k];
        if (!d) continue;
        w = anh(buf, len, w, " %u:%llu", k, (unsigned long long)d);
        any = 1;
    }
    if (!any) w = anh(buf, len, w, " -");
    return w;
}

/* Eine Zeile über die Zeit seit dem letzten Aufruf (hnap_ng: jede Sekunde) mit allem, was die Messpunkte (f)–(k) der
 * Luftprobe 2 brauchen (Plan §5, C1):
 *   "[BS] NG <t> s: Nutzer n [i: EK e ΔSW d ΔUL d TA t/8] …"  angemeldete Nutzer (f, i) mit den Schleifen der Bündelung
 *       und der UL-Stufe und dem Zeitvorhalt, den die BS dem UE zuschreibt
 *   "Worte DL +n (AL1/2/3 +a/+b/+c), UL +n (…), KU +n, Anmeldeantwort +n, rund +n"   gesendete Steuerworte je Richtung
 *       und Bündelung (g), Worte an UE der Klasse KU
 *   "DL-Blöcke je Stufe s:n …", "UL-Zuteilung je Stufe s:n …"   Stufe je Richtung (g, h)
 *   "UL gut/falsch/verloren je Stufe s:a/b/c … (ohne Signal +n)"   UL-Blöcke an der BS (g, h); ohne Signal = das UE hat
 *       das Wort verfehlt
 *   "CNT_VERLOREN F/S/A/D +a/+b/+c/+d, CNT_LATE +n, CNT_COMMIT_DROP +n; Pläne ohne COMMIT +n, verworfen +n, MAC nicht
 *       gefragt +n"   (k)
 *   "UL SNR …, Ablage …, tau …"   Messwerte der UL-Pakete mit richtiger Prüfsumme (W4, W2, W3; i)
 *   "TA-Befehle +n; RA +n (rach_timing r), Anmeldungen +n (gesamt n), entfernt +n"   Zeitlage (i), Anmeldung (f)
 *   "Rahmen UL→Netz +n (verworfen +n), Netz→DL +n (rund +n, abgewiesen +n)"   TAP (f, g)
 *   "Plan µs mittel/max a/b (n COMMIT, spätestens in Symbol s)"   Rechenzeit vom Interrupt SF_TICK bis zum COMMIT (k;
 *       Budget 2,92 ms bei SCHED_SYM 50, Grenze Symbol 61; Kopf der Datei, C1.16)
 * C2 (nur mit harq_en oder ton_en; Messpunkte der Luftprobe 3, Plan §5.2 C2.18), angefügt als "; C2 harq_en h ton_en t: …":
 *   "[i: ΔDL d Art a SR-Ton t]"   je Nutzer: äußere DL-Schleife, Quittungsart ("(Wechsel)" = Wechsel läuft), SR-Ton
 *   "DL-Blöcke neu +n Wdh +n quittiert +n abgebrochen +n, ohne Nachweis +n, Worte ganz ohne Ton +n, offen n"   gehaltene
 *       DL-Blöcke der MAC: abgebrochen = Restfehler nach HARQ (d); ohne Nachweis = Sendung ohne Ton zu ihrem Wort (h)
 *   "DL-Erstsendung richtig/falsch +a/+b (Erstfehler x %)"   Wertungen der äußeren DL-Schleife aus den Tönen (d, Soll 10 %)
 *   "UL-Blöcke neu +n Wdh +n zugestellt +n abgebrochen +n, Neuanfang +n, kein Paket +n, offen n"   UL-Blöcke der MAC
 *   "UL-Erstsendung richtig/falsch +a/+b (Erstfehler x %)"   äußere UL-Schleife aus den Prüfsummen (d)
 *   "UL-Sendungen je richtigem Block 1/2/3/4 +a/+b/+c/+d (W5: Erstsendung +a/+b, Wiederholung +c/+d richtig/falsch)"
 *       UL-Pakete nach W5.sendungen + 1 bzw. W5.neu (Zählung des PL; 4 = vier oder mehr)
 *   "Worte je RV-Index +a/+b/+c/+d, nur Wiederholung +n, an KT +n"   gesendete Steuerworte
 *   "Quittungstöne T1/T2 erkannt +a/+b, widersprüchlich +c/+d, unter der Pegelprobe +n"   erkannt = Quittungston auf einer
 *       Ressource, die die BS einer EK zugeteilt hatte; widersprüchlich = ohne solche Zuteilung oder Ton 2q und 2q + 1
 *       zugleich (phy_pl.h); unter der Pegelprobe = von der MAC verworfen (H17)
 *   "Tonpakete T1/T2 +a/+b (verloren +n, ohne Rauschbezug +n; MAC: ungültig +n, einen Tick später +n)", "Pegel der
 *       Quittungstöne T1 … T2 …", "falsche …"   Pegelbytes in dB über dem Rauschen je Platz (b)
 *   "Töne 8–43 +n (Pegel …), SR erkannt +n, SR-Zuteilungen +n"   Anforderungstöne (f)
 *   "Quittungsart E/B/F/aus e/b/f/a, Wechsel +n (fertig +n, Auffrischung +n)"   angemeldete Nutzer je Art
 *   "Umordnung UL doppelt +n abgelegt +n Frist +n; Pufferplätze n (max n, voll +n)"
 *   "CNT_TON +n, CNT_HARQ_KOMB +n; Rauschbezug RB r (…)"   Zähler der PL (i), Rauschbezug der Tonerkennung
 */
#define DM(f) ((unsigned long long)(ms->f - mm->f))

static size_t erstfehler(char *buf, size_t len, size_t w, uint64_t ok, uint64_t falsch)
{
    if (ok + falsch) return anh(buf, len, w, " (Erstfehler %.1f %%)", 100.0 * (double)falsch / (double)(ok + falsch));
    return anh(buf, len, w, " (Erstfehler -)");
}

static size_t c2_mac_text(pl_ngbs *b, char *buf, size_t len, size_t w, const ngm_bs_stat *ms, const ngm_bs_stat *mm,
                          const pl_c2_zaehler *z2)
{
    const pl_c2_stat *s = &b->c2, *m = &b->c2_merk;
    const ngm_bs *mac = (const ngm_bs *)b->mac;
    char g1[64], g2[64];
    unsigned gezeigt = 0;
    w = anh(buf, len, w, "; C2 harq_en %d ton_en %d:", pl_ngbs_harq(b), pl_ngbs_ton(b));
    for (unsigned i = 0; i < 64u && gezeigt < 4u; i++) {
        double ddl = 0.0;
        unsigned qa = 0, st = 0, we = 0;
        if (ngm_bs_nutzer_c2(mac, i, &ddl, &qa, &st, &we) != 0) continue;
        w = anh(buf, len, w, " [%u: ΔDL %+.1f Art %s%s SR-Ton %u]", i, ddl, pl_qart_name(qa), we ? " (Wechsel)" : "", st);
        gezeigt++;
    }
    w = anh(buf, len, w, " DL-Blöcke neu +%llu Wdh +%llu quittiert +%llu abgebrochen +%llu, ohne Nachweis +%llu, Worte ganz "
            "ohne Ton +%llu, offen %u; DL-Erstsendung richtig/falsch +%llu/+%llu", DM(dl_neu), DM(dl_wdh), DM(dl_quittiert),
            DM(dl_abgebrochen), DM(dl_ohne_nachweis), DM(dl_worte_verfehlt), ms->dl_offen, DM(dl_erst_ok), DM(dl_erst_falsch));
    w = erstfehler(buf, len, w, ms->dl_erst_ok - mm->dl_erst_ok, ms->dl_erst_falsch - mm->dl_erst_falsch);
    w = anh(buf, len, w, "; UL-Blöcke neu +%llu Wdh +%llu zugestellt +%llu abgebrochen +%llu, Neuanfang +%llu, kein Paket "
            "+%llu, offen %u; UL-Erstsendung richtig/falsch +%llu/+%llu", DM(ul_neu), DM(ul_wdh), DM(ul_zugestellt),
            DM(ul_abgebrochen), DM(ul_neuanfang), DM(ul_kein_paket), ms->ul_offen, DM(ul_erst_ok), DM(ul_erst_falsch));
    w = erstfehler(buf, len, w, ms->ul_erst_ok - mm->ul_erst_ok, ms->ul_erst_falsch - mm->ul_erst_falsch);
    w = anh(buf, len, w, "; UL-Sendungen je richtigem Block 1/2/3/4 +%llu/+%llu/+%llu/+%llu (W5: Erstsendung +%llu/+%llu, "
            "Wiederholung +%llu/+%llu richtig/falsch)", D64(sendungen[0]), D64(sendungen[1]), D64(sendungen[2]),
            D64(sendungen[3]), D64(erst_ok), D64(erst_falsch), D64(wdh_ok), D64(wdh_falsch));
    w = anh(buf, len, w, "; Worte je RV-Index +%llu/+%llu/+%llu/+%llu, nur Wiederholung +%llu, an KT +%llu", DM(rv_idx[0]),
            DM(rv_idx[1]), DM(rv_idx[2]), DM(rv_idx[3]), DM(worte_wdh), DM(worte_kt));
    if (pl_ngbs_ton(b)) {
        w = anh(buf, len, w, "; Quittungstöne T1/T2 erkannt +%llu/+%llu, widersprüchlich +%llu/+%llu, unter der Pegelprobe "
                "+%llu; Tonpakete T1/T2 +%llu/+%llu (verloren +%llu, ohne Rauschbezug +%llu; MAC: ungültig +%llu, einen Tick "
                "später +%llu)", D64(q_erkannt[0]), D64(q_erkannt[1]), D64(q_falsch[0]), D64(q_falsch[1]),
                DM(ton_pegel_verworfen), D64(ton_pakete[0]), D64(ton_pakete[1]),
                (unsigned long long)(s->ton_verloren[0] + s->ton_verloren[1] - m->ton_verloren[0] - m->ton_verloren[1]),
                (unsigned long long)(s->ton_ohne_bezug[0] + s->ton_ohne_bezug[1] - m->ton_ohne_bezug[0] - m->ton_ohne_bezug[1]),
                DM(ton_ungueltig), DM(ton_spaet));
        pl_c2_pegel_text(&s->pegel_iv[0], g1, sizeof g1);
        pl_c2_pegel_text(&s->pegel_iv[1], g2, sizeof g2);
        w = anh(buf, len, w, "; Pegel der Quittungstöne T1 %s T2 %s", g1, g2);
        pl_c2_pegel_text(&s->pegel_f_iv[0], g1, sizeof g1);
        pl_c2_pegel_text(&s->pegel_f_iv[1], g2, sizeof g2);
        w = anh(buf, len, w, ", falsche T1 %s T2 %s", g1, g2);
        pl_c2_pegel_text(&s->pegel_sr_iv, g1, sizeof g1);
        w = anh(buf, len, w, "; Töne 8–43 +%llu (Pegel %s), SR erkannt +%llu, SR-Zuteilungen +%llu",
                (unsigned long long)(s->sr_erkannt[0] + s->sr_erkannt[1] - m->sr_erkannt[0] - m->sr_erkannt[1]), g1,
                DM(sr_erkannt), DM(sr_zuteilungen));
        w = anh(buf, len, w, "; Quittungsart E/B/F/aus %u/%u/%u/%u, Wechsel +%llu (fertig +%llu, Auffrischung +%llu)",
                ms->nutzer_art[0], ms->nutzer_art[1], ms->nutzer_art[2], ms->nutzer_art[3], DM(qart_wechsel),
                DM(qart_wechsel_fertig), DM(qart_auffrischung));
    }
    w = anh(buf, len, w, "; Umordnung UL doppelt +%llu abgelegt +%llu Frist +%llu; Pufferplätze %u (max %u, voll +%llu)",
            DM(seg_ul_doppelt), DM(seg_ul_abgelegt), DM(ul_umordnen_frist), ms->harq_plaetze, ms->harq_plaetze_max,
            DM(harq_voll));
    w = anh(buf, len, w, "; CNT_TON +%u, CNT_HARQ_KOMB +%u; ", z2->ton - b->z2_merk.ton, z2->komb - b->z2_merk.komb);
    w = rb_text(buf, len, w, s);
    return w;
}

/* C2, Messpunkt "erzwungene Stufe über der tragenden" (phy_pl.h): tragend = die seit dem letzten Aufruf häufigste Stufe der
 * gesendeten DL-Blöcke bzw. der erteilten UL-Schlitze (Zähler dl_schlitze, ul_erteilt dieser Datei) */
int pl_ngbs_mac_zwang(pl_ngbs *b, int plus, int *dl, int *ul, int *t_dl, int *t_ul)
{
    int td = -1, tu = -1, fd = -1, fu = -1, r = 0;
    uint64_t md = 0, mu = 0;
    if (b->mac) {
        for (unsigned k = 0; k < 15u; k++) {
            const uint64_t d = b->c1.dl_schlitze[k] - BM.zw_dl[k], u = b->c1.ul_erteilt[k] - BM.zw_ul[k];
            if (d > md) { md = d; td = (int)k; }
            if (u > mu) { mu = u; tu = (int)k; }
        }
        memcpy(BM.zw_dl, b->c1.dl_schlitze, sizeof BM.zw_dl);
        memcpy(BM.zw_ul, b->c1.ul_erteilt, sizeof BM.zw_ul);
        if (plus >= 0) {
            if (td >= 0) { fd = td + plus > 14 ? 14 : td + plus; r |= 1; }
            if (tu >= 0) { fu = tu + plus > 14 ? 14 : tu + plus; r |= 2; }
        }
        ngm_bs_stufe_fest((ngm_bs *)b->mac, fd >= 0 ? (unsigned)fd + 1u : 0u, fu >= 0 ? (unsigned)fu + 1u : 0u);
    }
    if (dl) *dl = fd;
    if (ul) *ul = fu;
    if (t_dl) *t_dl = td;
    if (t_ul) *t_ul = tu;
    return r;
}

void pl_ngbs_mac_zeile(pl_ngbs *b, char *buf, size_t len)
{
    pl_c1_zaehler z;
    ngm_bs_stat ms;
    char mt[200];
    size_t w = 0;
    if (len) buf[0] = 0;
    if (!b->mac) return;
    const ngm_bs *mac = (const ngm_bs *)b->mac;
    pl_c1_zaehler_lesen(b->dev, &z);
    ngm_bs_statistik(mac, &ms);
    if (!BM.merk_da) {
        memset(&BM.merk, 0, sizeof BM.merk);
        BM.z_merk = z;
        BM.m_merk = ms;
        BM.t0_us = pl_time_us(b->dev);
        BM.merk_da = 1;
    }
    const pl_c1_stat *s = &b->c1, *m = &BM.merk;
    const pl_c1_zaehler *zm = &BM.z_merk;
    const ngm_bs_stat *mm = &BM.m_merk;
    w = anh(buf, len, w, "[BS] NG %.0f s: Nutzer %u", (double)(pl_time_us(b->dev) - BM.t0_us) / 1e6, ms.nutzer);
    unsigned gezeigt = 0;
    for (unsigned i = 0; i < 64u && gezeigt < 4u; i++) {
        double dsw = 0.0, dul = 0.0;
        int ta8 = 0;
        if (ngm_bs_nutzer_info(mac, i, &dsw, &dul, &ta8) != 0) continue;
        w = anh(buf, len, w, " [%u: EK %04x ΔSW %+.1f ΔUL %+.1f TA %d/8]", i, (unsigned)ngm_bs_nutzer_ek(mac, i), dsw, dul,
                ta8);
        gezeigt++;
    }
    w = anh(buf, len, w, "; Worte DL +%llu (AL1/2/3 +%llu/+%llu/+%llu), UL +%llu (AL1/2/3 +%llu/+%llu/+%llu), KU +%llu, "
            "Anmeldeantwort +%llu, rund +%llu",
            (unsigned long long)(BM.worte_al_dl[1] + BM.worte_al_dl[2] + BM.worte_al_dl[3] - BM.al_dl_m[1] - BM.al_dl_m[2] -
                                 BM.al_dl_m[3]),
            (unsigned long long)(BM.worte_al_dl[1] - BM.al_dl_m[1]), (unsigned long long)(BM.worte_al_dl[2] - BM.al_dl_m[2]),
            (unsigned long long)(BM.worte_al_dl[3] - BM.al_dl_m[3]),
            (unsigned long long)(BM.worte_al_ul[1] + BM.worte_al_ul[2] + BM.worte_al_ul[3] - BM.al_ul_m[1] - BM.al_ul_m[2] -
                                 BM.al_ul_m[3]),
            (unsigned long long)(BM.worte_al_ul[1] - BM.al_ul_m[1]), (unsigned long long)(BM.worte_al_ul[2] - BM.al_ul_m[2]),
            (unsigned long long)(BM.worte_al_ul[3] - BM.al_ul_m[3]), (unsigned long long)(ms.worte_ku - mm->worte_ku),
            (unsigned long long)(ms.worte_anmeld - mm->worte_anmeld), (unsigned long long)(ms.worte_rund - mm->worte_rund));
    w = anh(buf, len, w, "; DL-Blöcke je Stufe");
    w = liste_stufen(buf, len, w, s->dl_schlitze, m->dl_schlitze);
    w = anh(buf, len, w, "; UL-Zuteilung je Stufe");
    w = liste_stufen(buf, len, w, s->ul_erteilt, m->ul_erteilt);
    w = anh(buf, len, w, "; UL gut/falsch/verloren je Stufe");
    w = je_stufe(buf, len, w, s, m);
    w = anh(buf, len, w, " (ohne Signal +%llu)", (unsigned long long)(ms.ul_ohne_signal - mm->ul_ohne_signal));
    w = anh(buf, len, w, "; CNT_VERLOREN F/S/A/D +%u/+%u/+%u/+%u, CNT_LATE +%u, CNT_COMMIT_DROP +%u; Pläne ohne COMMIT +%llu, "
            "verworfen +%llu, MAC nicht gefragt +%llu", z.verl[0] - zm->verl[0], z.verl[1] - zm->verl[1],
            z.verl[2] - zm->verl[2], z.verl[3] - zm->verl[3], z.late - zm->late, z.commit_drop - zm->commit_drop,
            (unsigned long long)(BM.nicht_geschrieben - BM.nicht_geschrieben_m),
            (unsigned long long)(BM.verworfen_drop - BM.verworfen_drop_m),
            (unsigned long long)(BM.nicht_gefragt - BM.nicht_gefragt_m));
    pl_c1_mess_text(&BM.ul_s, mt, sizeof mt);
    w = anh(buf, len, w, "; UL %s", mt);
    w = anh(buf, len, w, "; TA-Befehle +%llu; RA +%llu (rach_timing %d), Anmeldungen +%llu (gesamt %llu), entfernt +%llu",
            (unsigned long long)(ms.ta_befehle - mm->ta_befehle), (unsigned long long)(ms.ra_ein - mm->ra_ein),
            b->st.ra_timing_last, (unsigned long long)(ms.anmeldungen - mm->anmeldungen), (unsigned long long)ms.anmeldungen,
            (unsigned long long)(ms.inaktiv_entfernt + ms.abmeldungen - mm->inaktiv_entfernt - mm->abmeldungen));
    w = anh(buf, len, w, "; Rahmen UL→Netz +%llu (verworfen +%llu), Netz→DL +%llu (rund +%llu, abgewiesen +%llu)",
            (unsigned long long)(ms.rahmen_ul_ok - mm->rahmen_ul_ok),
            (unsigned long long)(ms.rahmen_ul_verworfen - mm->rahmen_ul_verworfen),
            (unsigned long long)(ms.rahmen_dl_ein - mm->rahmen_dl_ein), (unsigned long long)(ms.rahmen_rund_ein - mm->rahmen_rund_ein),
            (unsigned long long)(ms.rahmen_dl_abgewiesen - mm->rahmen_dl_abgewiesen));
    zeit_text(&BZ.mac, mt, sizeof mt);                      /* Laufzeit Interrupt SF_TICK bis COMMIT (C1.16) */
    w = anh(buf, len, w, "; %s", mt);
    if (pl_ngbs_harq(b) || pl_ngbs_ton(b)) {                /* C2 (Kopf der Funktion) */
        pl_c2_zaehler z2;
        pl_c2_zaehler_lesen(b->dev, &z2);
        w = c2_mac_text(b, buf, len, w, &ms, mm, &z2);
        c2_merk_nachziehen(b, &z2);
    }
    (void)w;
    memset(&BZ.mac, 0, sizeof BZ.mac);
    BM.merk = b->c1;
    BM.z_merk = z;
    BM.m_merk = ms;
    BM.nicht_geschrieben_m = BM.nicht_geschrieben;
    BM.verworfen_drop_m = BM.verworfen_drop;
    BM.nicht_gefragt_m = BM.nicht_gefragt;
    memcpy(BM.al_dl_m, BM.worte_al_dl, sizeof BM.al_dl_m);
    memcpy(BM.al_ul_m, BM.worte_al_ul, sizeof BM.al_ul_m);
    memset(&BM.ul_s, 0, sizeof BM.ul_s);
}
#endif

/* ================================================================== Meilenstein C4 (C4.13; phy_pl.h Abschnitt "Meilenstein C4")
 * Wirkt nur mit cfg.c4 = 1 (pl_ngbs_c4). Start: pl_init_common (NG_KTX_ST.alle, NG_KTX_CFG mit ktx_bs/pu_mitte, NG_MITTEL = 0).
 * Je Lauf mit MAC (bs_mac_plan, nach ngm_bs_tick, vor dem Plan): je Bit von plan.ktx_clr | plan.hg_neu ein Schreibwort
 * NG_KTX_ST {idx, clr, hg_neu}, danach idx 0; NG_MITTEL bei Änderung. Zeile pl_ngbs_c4_zeilen (Zuwachs), WÖRTLICH:
 *   "[BS] C4 <t> s: NG_KTX_CFG 0x<3 hex> (ktx_bs <0|1>, pu_mitte <0|1>, sh_max <n>), NG_MITTEL 0x<16 hex> (geschrieben +<n>),
 *    Kontextbefehle +<n>, CNT_KTX_NEU +<n>"
 *   mit MAC dazu "; MAC ta_befehle8 +<n> tpc_schritte +<n> pegel_elemente +<n> freq_befehle +<n> hg_neu_befehle +<n>"
 * C4b, nur mit --sond bzw. --gruppe angehängt: "; Sondierung P <p>: geplant +<n> Pakete +<n> mit Signal +<n> verloren +<n>
 *   (τ <t>/8, SNR <s> dB), CNT_SOND +<n>; Gruppenworte gesendet +<n>" und mit MAC "; MAC sond_gehoert +<n> sond_stumm +<n>
 *   gw_gesendet +<n> gw_ta +<n> gw_tpc +<n>" (τ/SNR: Mittel der Pakete mit Signal seit der letzten Zeile, "-" ohne) */
void pl_ngbs_c4_zeilen(pl_ngbs *b, char *buf, size_t len)
{
    size_t w = 0;
    if (len) buf[0] = 0;
    if (!pl_ngbs_c4(b)) return;
    const uint32_t kc = pl_rd(b->dev, HNAP_REG_NG_KTX_CFG), kn = pl_rd(b->dev, HNAP_REG_CNT_KTX_NEU);
    const uint64_t mi = ((uint64_t)pl_rd(b->dev, HNAP_REG_NG_MITTEL_HI) << 32) | pl_rd(b->dev, HNAP_REG_NG_MITTEL_LO);
    if (!b->c4_merk_da) {
        memset(&b->c4_merk, 0, sizeof b->c4_merk);
        b->ktx_neu_merk = kn;
        b->c4_merk_da = 1;
    }
    const pl_c4_stat *s = &b->c4, *m = &b->c4_merk;
    const double t = (double)(pl_time_us(b->dev) - b->t0_us) / 1e6;
    w = anh(buf, len, w, "[BS] C4 %.0f s: NG_KTX_CFG 0x%03x (ktx_bs %u, pu_mitte %u, sh_max %u), NG_MITTEL 0x%016llx (geschrieben "
            "+%llu), Kontextbefehle +%llu, CNT_KTX_NEU +%u", t, (unsigned)kc, (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_KTX_BS),
            (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_PU_MITTE), (unsigned)HNAP_FLD_GET(kc, HNAP_NG_KTX_CFG_SH_MAX),
            (unsigned long long)mi, D64(mittel_wr), D64(ktx_befehle), kn - b->ktx_neu_merk);
#if HNAP_NG_MAC
    if (b->m.art == PL_C1_AUS && b->mac) {
        ngm_bs_stat ms;
        ngm_bs_statistik((const ngm_bs *)b->mac, &ms);
        if (!C4M.da) { C4M.m = ms; C4M.da = 1; }
        const ngm_bs_stat *mm = &C4M.m;
        w = anh(buf, len, w, "; MAC ta_befehle8 +%llu tpc_schritte +%llu pegel_elemente +%llu freq_befehle +%llu hg_neu_befehle +%llu",
                DMC3(ta_befehle8), DMC3(tpc_schritte), DMC3(pegel_elemente), DMC3(freq_befehle), DMC3(hg_neu_befehle));
        C4M.m = ms;
    }
#endif
    if (b->agc.an) {                                        /* C4i: Empfangsverstärkung */
        double pg;
        const int da = pl_bsagc_pegel_db(&b->agc, &pg);
        w = anh(buf, len, w, "; RX-Gain %d dB (geregelt %d … %d; Schritte ab %llu auf %llu, größter ab %d dB), Paketpegel max "
                "%s%.1f dB", b->agc.gain, b->agc.gmin, b->agc.gmax, (unsigned long long)b->agc.ab,
                (unsigned long long)b->agc.auf, b->agc.ab_db_max, da ? "" : "unter ", pg);
    }
    if (b->cfg.sond_periode || b->cfg.gruppen) {            /* C4b (Kopf des Abschnitts) */
        const uint32_t cs = pl_rd(b->dev, HNAP_REG_CNT_SOND);
        const uint64_t ns = s->sond_signal - m->sond_signal;
        char ts[64];
        if (ns) snprintf(ts, sizeof ts, "τ %+.1f/8, SNR %.1f dB", (double)(s->sond_tau_sum - m->sond_tau_sum) / (double)ns,
                         (s->sond_snr_sum - m->sond_snr_sum) / (double)ns);
        else snprintf(ts, sizeof ts, "τ -, SNR -");
        w = anh(buf, len, w, "; Sondierung P %u: geplant +%llu Pakete +%llu mit Signal +%llu verloren +%llu (%s), CNT_SOND +%u; "
                "Gruppenworte gesendet +%llu", b->cfg.sond_periode, D64(sond_geplant), D64(sond_pakete), D64(sond_signal),
                D64(sond_verloren), ts, cs - b->sond_cnt_merk, D64(gw_gesendet));
        b->sond_cnt_merk = cs;
#if HNAP_NG_MAC
        if (b->m.art == PL_C1_AUS && b->mac) {
            ngm_bs_stat ms;
            ngm_bs_statistik((const ngm_bs *)b->mac, &ms);
            if (!C4B.da) { C4B.m = ms; C4B.da = 1; }
            const ngm_bs_stat *mm = &C4B.m;
            w = anh(buf, len, w, "; MAC sond_gehoert +%llu sond_stumm +%llu gw_gesendet +%llu gw_ta +%llu gw_tpc +%llu",
                    DMC3(sond_gehoert), DMC3(sond_stumm), DMC3(gw_gesendet), DMC3(gw_ta), DMC3(gw_tpc));
            C4B.m = ms;
        }
#endif
    }
    (void)w;
    b->c4_merk = b->c4;
    b->ktx_neu_merk = kn;
}
