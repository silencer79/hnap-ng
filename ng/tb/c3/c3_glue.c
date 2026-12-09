/* c3_glue.c - C-Seite des Prüfstands C3 (ng/tb/c3, Arbeitspaket C3.14, Läufe C3.16, C3.18; Kopie von ng/tb/c2/c2_glue.c, dort
 * unverändert). Neu gegenüber c2_glue.c:
 *   Einstellung von C3 über den Ablaufplan, Zeile "0 0 B c3cfg SCHLÜSSEL=WERT …" (gelesen vor dem Anlegen von Andockschicht und
 *   MAC, in beiden Szenarien; ohne die Zeile gelten die Vorgaben der Stufe aus C3_STUFE, bau.sh):
 *     c3=0|1          pl_cfg.c3 (Vorgabe 1: Programm des Stands C3, Start nur mit VERSION >= 5.0 und FEATURES[10], Kode T3)
 *     ra_alt=0|1      Stufe 1 ("hnap_ng --ra-alt": symtab_ng3, alter RA-Burst, kein Systemblock); Vorgabe 1 mit C3_STUFE 1,
 *                     sonst 0
 *     sb=0|1          Musterbetrieb: Systemblock senden/lesen (Vorgabe 1; wirkt nur ohne ra_alt)
 *     zelle=N bs_tx=N ra_ziel=N b_kode=N   Felder des Systemblocks (Vorgabe 1, 10, 22, 1 – die Einstellung der Luftproben:
 *                     BS -t -10, -g 22)
 *     gemischt=N abfrage_frei=N ul_leer=N   MAC der BS (ngm_bs_cfg.wdh_gemischt, abfrage_frei, ul_leer_max; Vorgabe 0)
 *     halt=N fenster=N ra_vorw=0|1          NG_SYNC (Vorgabe 16, 4, 1)
 *     neusuche=N      UE: erzwungene Neusuche nach N Steuerbereichen ohne Signal (Vorgabe PL_C3_NEUSUCHE_SF; 0 = nie)
 *     anfrage=N       UE, Musterbetrieb: alle N Rahmen eine Anfrage (pl_c1_muster.anfrage_n, hnap_ng --anfrage; Vorgabe 0)
 *     C3-Nachtrag (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20"):
 *     sync_thr=HEX    SYNC_THR fest an BS und UE (hnap_ng --sync-thr; ≠ 0), ohne Umschaltung. Ohne den Schlüssel (oder 0) wie
 *                     hnap_ng (pl_sync_thr_einstellen): c3 ohne ra_alt – BS 0x28F64000, UE 0x5C297D71 mit Umschaltung S3
 *                     (A1); ra_alt – beide den Rücksetzwert 0x5C297D71; c3 = 0 – kein Schreibzugriff
 *     schleife=N erstfehler=N kg_glatt=N   MAC der BS (ngm_bs_cfg.schleife_teiler, erstfehler_ziel, kg_glatt; Vorgabe 0 wie
 *                     gemischt/abfrage_frei/ul_leer – die Läufe setzen die Werte des Stands C3 selbst, damit die Szenarien von
 *                     ng/tb/c2 vergleichbar bleiben; hnap_ng hat dagegen die Vorgaben des Stands C3)
 *     Tontafel der MAC wie hnap_ng: ngm_bs_cfg.tontafel = pl_tontafel (4 mit c3 ohne ra_alt, sonst 0; A2)
 *   Die Vorgabe des SR-Tons im Musterbetrieb ist PL_C3_SRTON (8) statt 22 (Luftprobe 3 Befund 1); c2cfg srton=T stellt ihn ein.
 *   Mitschrift zusätzlich:
 *     SYNCTHR inst wert grund kk=N  je Schreibzugriff der Andockschicht auf SYNC_THR (haken_thr; grund start, gain, loss,
 *                                   neusuche; kk = Sendesymbole der BS / 64) – C3-Nachtrag
 *     GLUETHR sync_thr_bs=… sync_thr_ue=… s3_ue=0|1 tontafel=0|4   die Einstellung beider Seiten (C3-Nachtrag)
 *     C3CFG schlüssel=wert …        die gelesene Einstellung; GLUEC3 Tafel und Abweichung von symtab_ng4 gegen die Naht §2.1
 *     BSSB K commit gueltig nutz ring_l     je SF_TICK der BS: Systemblock des Plans (Nutzbit hex) und Ringlänge der Worte
 *     SBK inst k_pl crc_ok verloren len     je Paket Typ 11 am UE: Unterrahmenzähler der Andockschicht (haken_sb)
 *     C3STAT inst schlüssel=wert …   Zähler pl_c3_stat am Laufende (mehrere Zeilen, run_c3.py fügt sie zusammen)
 *     C3ZEILE inst <Zeile>           die Zeilen pl_ngbs_c3_zeilen/pl_ngue_c3_zeilen über den ganzen Lauf (je Zeile eine)
 *     REG auch für 0x084, 0x148, 0x154, 0x158, 0x15C … 0x16C und (C3-Nachtrag) 0x07C SYNC_THR; SYMTAB mit tafel=ng4 bzw. ng3 (C3)
 *     MACSTAT 0|1 mit den Zählern der MAC ab C3 (eigene Zeile)
 * Herkunft (c2_glue.c):
 * c2_glue.c - C-Seite des Prüfstands C2 (ng/tb/c2, Arbeitspaket C2.12, Läufe C2.15; Kopie von ng/tb/c1/c1_glue.c mit den
 * Erweiterungen für Töne und Wiederholung). Neu gegenüber c1_glue.c:
 *   Einstellung von C2 über den Ablaufplan, Zeile "0 0 B c2cfg SCHLÜSSEL=WERT …" (gelesen vor dem Anlegen von Andockschicht
 *   und MAC; ohne die Zeile ist alles wie im Stand C1: NG_CFG aus glue_cfg, keine Töne, keine Wiederholung):
 *     ton=E|B|F      Musterbetrieb mit Tönen an BS und UE (hnap_ng --ton), srton=T (Vorgabe 22), sr=N (UE: --sr N)
 *     harq=0|1       MAC: Wiederholung (ngm_*_cfg.harq_en, NG_CFG.harq_en); toene=0|1 MAC: Töne (ton_en)
 *     quittung=E|B|F|aus   MAC, BS: Quittungsart fest (hnap_ng --quittung); sr_aus=1 (--kein-sr)
 *     ng_ton=HEX     NG_TON der BS (Vorgabe 0 = 128/36/60)
 *     ton_en=1       Musterbetrieb: NG_CFG.ton_en ohne --ton (Typ 13 der Tafel aktiv, UE mit Quittungsart "aus")
 *   Aktionen des Ablaufplans dazu:
 *     B|U ton ART [SRTON]   Musterbetrieb: Quittungsart ab jetzt (BS: ab dem nächsten SF_TICK); ton_en bleibt
 *     U sr N                Musterbetrieb: Anforderung alle N Unterrahmen (0 = aus)
 *     B zwang N             MAC: pl_ngbs_mac_zwang(N) – häufigste Stufe seit dem letzten Aufruf + N fest (N < 0: Planer);
 *                           Zeile ZWANG kk plus rc dl ul t_dl t_ul
 *   Mitschrift zusätzlich:
 *     TONSPUR inst TON BS|UE …      je Tonpaket der BS bzw. je Steuerbereich des UE (haken_spur, phy_ng_bs.c/phy_ng_ue.c)
 *     C2STAT inst schlüssel=wert …   Zähler pl_c2_stat der Andockschicht am Laufende (alle Felder, Felder mit Index als
 *                                    name0, name1, …), dazu harq, ton (Schalter aus NG_CFG)
 *     C2CFG schlüssel=wert …         die gelesene Einstellung
 *     REG auch für 0x198, 0x19C (CNT_TON, CNT_HARQ_KOMB), 0x1E0 (UE_TON), 0x1F0 (NG_TON), 0x1F4 (NG_HARQ)
 *     MACSTAT 0|1 mit den Zählern der MAC ab C2, TAPERG mit blk_zugestellt/blk_abgebrochen
 *   Rahmenbuch: Grenze 26 Ticks vor dem Laufende statt 4 (Abbruchfrist und Umordnungsfrist der Wiederholung, c2_tap.c).
 * Herkunft (c1_glue.c):
 * C-Seite des Prüfstands C1 (ng/tb/c1, Arbeitspaket C1.10, abgeleitet von ng/tb/m2/m2_glue.c): startet hnap_ng im
 * Musterbetrieb (fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c – dieselben Funktionen wie das Programm, ohne dessen main) als Koroutine
 * je Kern und führt den Ablaufplan aus. Bewertet wird hier nichts: alles Beobachtete geht in die Mitschrift (sim_log),
 * run_c1.py prüft.
 *
 * Einstellung wie "hnap_ng -r bs --muster ART --stufe S --al A [--kand K] --ek EK" bzw. "hnap_ng -r ue --muster ART [--al A]
 * [--kand K] --ek EK --ta N" (glue_cfg aus c1_main.cpp); pl_cfg wie in hnap_ng_main.c (NG_CFG 0x312, SCHED_SYM 50, PTT lead 68),
 * nur die Offsets des Kerns ohne Ratenwandler (17) und PTT.tail aus glue_cfg.
 * Ablaufplan (Datei plan=, je Zeile "K SYM WER AKTION ARGUMENTE"; ausgeführt, sobald die BS ihr Sendesymbol (K, SYM) beginnt –
 * WER = B/U in der Koroutine der jeweiligen Software, spätestens rund 4 Symbole später (Warteschleife 1 ms), M sofort):
 *   B muster ART STUFE AL KAND    Musterbetrieb der BS ab dem nächsten SF_TICK (wie --schritt von hnap_ng), ART dl|ul|beide
 *   U muster ART AL KAND          Erwartung des UE (AL -1 = folgt dem Wort), EK und TA bleiben
 *   U ktx_schritt HZ              wie nach einem LO-Schritt um HZ: pl_ngue_lo_schritt (Δθ des Kontexts um HZ zurück)
 *   B|U wr A V                    Registerzugriff an der Software vorbei, hex
 *   M kanal R E G F | aus R 0|1 | pause I N | stau I 0|1 | schwund R F A1 AM1 PM1 AM2 PM2   wie ng/tb/m2 (c1_main.cpp)
 *   M slot I 0|1                  C1.16, Lauf verlust: der Schlitzablauf ng_rx_slot der Instanz I nimmt keinen Auftrag an
 *                                 (tb_c1.v slot_halt; Zeile SLOTHALT der Mitschrift) - ein angeordneter Auftrag verfällt,
 *                                 ein zu spät angenommener verliert sein Referenzfenster
 * Mitschrift (zusätzlich zu den Zeilen des Rahmens):
 *   PKT inst c type userid crc_ok len frame sf slot W0 W1 W2 W3 W4 W5 bytes   je RXQ-Paket (W5 = 0 außer bei 0xA7)
 *   BSPLAN K commit k0 n0 k1 n1 k2 n2 rxd0 rxd1 rxd2 rxd3 z0 z1 z2 z3 l0 l1 l2 l3   je SF_TICK der BS (k = Kandidat oder -1,
 *          n = 20 Nutzbit hex, rxd = RX_DESC je UL-Schlitz hex, z = Musterzahl hex, l = Länge der DL-Schlitze, 0 = keiner)
 *   UESTEUER K sf maske stufe commit z0 z1 z2 z3   je Interrupt "Steuerbereich" am UE (K = fortlaufender Unterrahmen des UE)
 *   C1STAT inst schluessel=wert …, C1ZEILE inst <Zeile von hnap_ng über den ganzen Lauf>, C1ABSCHLUSS inst <Abschlusszeile>,
 *   REG inst adr wert, SYMTAB inst diff=n (gegen symtab_ng2), SWSTART inst rolle rc, KTXSCHRITT hz ok
 *
 * Szenario MAC (scen=mac, Arbeitspaket C1.15 für die Läufe von C1.16; nur im Kompilat Vtb_mac, übersetzt mit
 * HNAP_NG_MAC = 1 samt ng/mac/src und c1_tap.c, bau_mac.sh): beide Seiten wie "hnap_ng -r bs|ue" ohne --muster mit der
 * neuen MAC, TAP-Ersatz mit Rahmenbuch (c1_tap.c). Fristen der MAC für den Prüfstand verkürzt (Vorgabe hier, Aktion
 * maccfg): Anlaufsperre der BS 16 Unterrahmen (Gerät 120), Anmeldung verloren am UE nach 40 (Gerät 100), Nutzer an der
 * BS entfernt nach 60 (Gerät 200), Sperre der Anmeldung 8 Unterrahmen "bereit" (Gerät 16). Zusätzliche Aktionen:
 *   B maccfg ANLAUF VERLOREN INAKTIV BEREIT   Fristen (nur Zeile "0 0", gelesen vor dem Anlegen der MAC)
 *   B verkehr N L1 L2 [P]   ab jetzt alle P Unterrahmen (Vorgabe 1) N Rahmen von L1 … L2 Byte vom Netz an das UE (nur,
 *                           wenn das UE angemeldet ist und die BS seine Adresse dem aktuellen Nutzer zuordnet); N = 0 aus
 *   U verkehr N L1 L2 [P]   dasselbe vom UE ans Netz; nach jeder Anmeldung schickt das UE einmal einen Grußrahmen von
 *                           60 Byte (lehrt die BS die Adresse, wie ng/tb/mac_sim)
 *   B stufe D U             feste Stufe im DL/UL (−1 = Planer) ab dem nächsten Tick (ngm_bs_stufe_fest)
 *   B wechsel 0|1           in jedem Tick andere Stufen je Richtung: DL (7K + 3) mod 15, UL (11K + 5) mod 15
 *   B|U neustart P          Neustart der Software dieser Seite wie m2_glue.c: CTRL = CTRL & rf_enable, P µs Pause, alte
 *                           MAC freigeben (wartende Rahmen: Spur "verworfen"), neue MAC und Andockschicht, Start
 * Mitschrift zusätzlich: UEMAC kk K angemeldet ek ta (je Steuerbereich), WECHSEL K dl ul, TAPTX Strömung Nummer Länge ok,
 *   TAPRX … (c1_tap.c), MACCFG …, SWSTOP inst, MACZEILE inst <Sekundenzeile über den Lauf>, am Ende MACSTAT 0|1
 *   schluessel=wert …, TAPERG dl|ul schluessel=wert …, TAPFEHL <erster Fehler> (kk = Sendesymbole der BS / 64, läuft
 *   über einen Neustart weiter).
 */
#define _GNU_SOURCE
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "c3_sim.h"
#include "phy_pl.h"

#ifndef HNAP_NG_MAC
#define HNAP_NG_MAC 0
#endif
#if HNAP_NG_MAC
#include "c3_tap.h"
#include "ngm_phy.h"
#endif

static glue_cfg G;
static int g_stop;
static pl_ngbs *BS;
static pl_ngue *UE;

/* Einstellung von C2 aus der Planzeile "0 0 B c2cfg …" (Kopf) */
static struct {
    int      da;                 /* Zeile c2cfg gelesen */
    int      ton;                /* Musterbetrieb: 0 oder PL_C2_TON_E/B/F */
    unsigned srton, sr_n;
    int      ton_en;             /* Musterbetrieb: NG_CFG.ton_en ohne --ton */
    int      harq, toene;        /* MAC: harq_en, ton_en */
    int      quittung;           /* MAC, BS: -1 = Regel (h), sonst PL_QART_* */
    int      sr_aus;
    uint32_t ng_ton;
} C2 = { 0, 0, PL_C3_SRTON, 0, 0, 0, 0, -1, 0, 0 };   /* C3: SR-Ton-Vorgabe 8 (Kopf) */

#ifndef C3_STUFE
#define C3_STUFE 1
#endif
/* Einstellung von C3 aus der Planzeile "0 0 B c3cfg …" (Kopf) */
static struct {
    int      da, c3, ra_alt, sb;
    unsigned zelle, bs_tx, ra_ziel, b_kode, gemischt, abfrage_frei, ul_leer, halt, fenster, ra_vorw, neusuche, anfrage;
    uint32_t sync_thr;                                       /* C3-Nachtrag: 0 = wie hnap_ng (S3), sonst fest (Kopf) */
    unsigned schleife, erstfehler, kg_glatt;                 /* C3-Nachtrag: MAC der BS, Vorgabe 0 (Kopf) */
} C3 = { 0, 1, C3_STUFE < 2, 1, PL_ZELLE_VORGABE, 10, 22, PL_B_KODE_VORGABE, 0, 0, 0, PL_SYNC_HALT, PL_SYNC_FENSTER, 1,
         PL_C3_NEUSUCHE_SF, 0, 0u, 0u, 0u, 0u };

/* C4.16: Einstellung von C4 aus derselben Planzeile c3cfg (Kopf "C4.16"); ohne c4=1 bleibt pl_cfg.c4 = 0 wie im Stand C3 */
static struct {
    int      c4, mitteln, fein;      /* mitteln −1 = ohne --mitteln */
    unsigned tau_sprung, ktx_bs, pu_mitte, ul_snr_soll, ta8, ta8_ein, pegel, nutzer;
    unsigned sond, gruppe;           /* C4b: wie hnap_ng --sond P (BS und UE), --gruppe 0|1 (BS) */
    unsigned ra_leise;               /* C4m: wie hnap_ng --ra-leise 0|1 (UE; Schlüssel ra_leise der Zeile c3cfg) */
} C4 = { 0, -1, 0, 0u, 0u, 0u, 0u, 0u, 0u, 0u, PL_C1_NUTZER, 0u, 0u, 0u };

static int ton_aus_text(const char *t)
{
    if (!strcmp(t, "E") || !strcmp(t, "e")) return PL_C2_TON_E;
    if (!strcmp(t, "B") || !strcmp(t, "b")) return PL_C2_TON_B;
    if (!strcmp(t, "F") || !strcmp(t, "f")) return PL_C2_TON_F;
    return 0;
}

static void spur_bs(void *arg, const char *z) { (void)arg; sim_log("TONSPUR 0 %s", z); }
static void spur_ue(void *arg, const char *z) { (void)arg; sim_log("TONSPUR 1 %s", z); }
/* C3-Nachtrag: je Schreibzugriff der Andockschicht auf SYNC_THR eine Zeile (Kopf) */
static void thr_bs(void *arg, uint32_t wert, const char *grund)
{
    (void)arg;
    sim_log("SYNCTHR 0 %08x %s kk=%ld", (unsigned)wert, grund, sim_bs_p() / 64);
}
static void thr_ue(void *arg, uint32_t wert, const char *grund)
{
    (void)arg;
    sim_log("SYNCTHR 1 %08x %s kk=%ld", (unsigned)wert, grund, sim_bs_p() / 64);
}

#if HNAP_NG_MAC
/* MAC-Weg der Andockschicht (phy_ng_bs.c, phy_ng_ue.c; dort definiert, phy_pl.h bleibt unverändert) */
void pl_ngbs_mac_zeile(pl_ngbs *b, char *buf, size_t len);
void pl_ngue_mac_zeile(pl_ngue *u, char *buf, size_t len);
void pl_ngue_mac_einstellen(unsigned bereit_sf, double rest_hz, int sperre_aus);

static ngm_bs *BSMAC;
static ngm_ue *UEMAC;
static pl_cfg CB, CU;                       /* pl_cfg beider Seiten (auch für den Neustart) */
static pl_c1_muster MB, MU;
static unsigned M_ANLAUF = 16, M_VERLOREN = 40, M_INAKTIV = 60, M_BEREIT = 8;   /* Fristen (Kopf) */
static uint32_t ue_zufall = 0x2468ACE1u;
static long neustart_soll[2] = { -1, -1 };  /* Pause des Neustarts in µs, −1 = keiner */
static int wechsel_an;
static struct { int n, l1, l2, p; } VK[2];  /* Verkehr: 0 = BS (DL), 1 = UE (UL) */
static long verkehr_kk[2] = { -1, -1 };
static unsigned gruss_ek;                   /* EK, für die der Grußrahmen gesendet ist (0 = keiner) */
#define TICK_RING 64u
#define TICK_GRENZE 26u                     /* Rahmenbuch: Grenze so viele Ticks vor dem Laufende (c2_tap.c) */
static uint64_t tick_t[TICK_RING];          /* Takte der letzten Ticks der BS (Grenze des Rahmenbuchs) */
static unsigned n_tick;
static uint8_t tap_buf[1600];
#endif

/* ------------------------------------------------------------------ Mitschrift */
static void log_pkt(int inst, const pl_pkt *p)
{
    static char hex[2 * 4096 + 1];
    static const char *H = "0123456789abcdef";
    unsigned n = p->len > 4096 ? 4096 : p->len;
    for (unsigned i = 0; i < n; i++) { hex[2 * i] = H[p->b[i] >> 4]; hex[2 * i + 1] = H[p->b[i] & 15]; }
    hex[2 * n] = 0;
    sim_log("PKT %d %d %u %u %u %u %u %u %u %08x %08x %08x %08x %08x %08x %s", inst, p->c, p->type, p->userid, p->crc_ok,
            p->len, p->frame, p->sf, p->slot, p->w[0], p->w[1], p->w[2], p->w[3], p->w[4], p->w[5], n ? hex : "-");
}

static void bs_haken_plan(void *arg, pl_ngbs *b, const pl_c1_plan *p, int commit)
{
    (void)arg;
    int k[3];
    for (unsigned i = 0; i < 3; i++) k[i] = p->sw[i].gueltig ? (int)p->sw[i].kand : -1;
    sim_log("BSPLAN %u %d %d %05x %d %05x %d %05x %04x %04x %04x %04x %08x %08x %08x %08x %u %u %u %u", p->sfz, commit,
            k[0], p->sw[0].nutz, k[1], p->sw[1].nutz, k[2], p->sw[2].nutz, p->rx_desc[0], p->rx_desc[1], p->rx_desc[2],
            p->rx_desc[3], p->dl[0].gueltig ? p->dl[0].z : 0u, p->dl[1].gueltig ? p->dl[1].z : 0u,
            p->dl[2].gueltig ? p->dl[2].z : 0u, p->dl[3].gueltig ? p->dl[3].z : 0u, p->dl[0].gueltig ? p->dl[0].len : 0u,
            p->dl[1].gueltig ? p->dl[1].len : 0u, p->dl[2].gueltig ? p->dl[2].len : 0u, p->dl[3].gueltig ? p->dl[3].len : 0u);
    if (b->cfg.c4)                                            /* C4.16: NG_KTX_ST (m der gewählten Verbindung), CNT_KTX_NEU */
        sim_log("C4KTX 0 %ld %08x %u", sim_bs_p() / 64, (unsigned)pl_rd(b->dev, HNAP_REG_NG_KTX_ST),
                (unsigned)pl_rd(b->dev, HNAP_REG_CNT_KTX_NEU));
    if (b->cfg.c3)                                            /* C3: Systemblock und Ringlänge des Plans (Kopf) */
        sim_log("BSSB %u %d %d %012llx %u", p->sfz, commit, p->sb.gueltig && (p->sfz % 8u) == 0u,
                (unsigned long long)p->sb.nutz, p->ring_l ? p->ring_l : 72u);
#if HNAP_NG_MAC
    if (G.scen == SC_MAC) {
        tick_t[n_tick % TICK_RING] = sim_cycle();
        n_tick++;
        if (wechsel_an && BSMAC) {                          /* Aktion wechsel: Stufen für den nächsten Plan */
            const unsigned dl = (7u * (p->sfz + 1u) + 3u) % 15u, ul = (11u * (p->sfz + 1u) + 5u) % 15u;
            ngm_bs_stufe_fest(BSMAC, dl + 1u, ul + 1u);
            sim_log("WECHSEL %u %u %u", p->sfz + 1u, dl, ul);
        }
    }
#endif
}

static void bs_haken_rx(void *arg, pl_ngbs *b, const pl_pkt *p)
{
    (void)arg; (void)b;
    log_pkt(0, p);
}

static void ue_haken_steuer(void *arg, pl_ngue *u, uint32_t K, unsigned maske, unsigned stufe, const uint32_t z[4], int commit)
{
    (void)arg;
    sim_log("UESTEUER %u %u %x %u %d %08x %08x %08x %08x", K, u->letzt_sf, maske, stufe, commit, z[0], z[1], z[2], z[3]);
    if (u->cfg.c4)                                            /* C4.16: NG_KTX_ST (m der Verbindung 0), CNT_KTX_NEU, NG_TA, NG_PEGEL */
        sim_log("C4KTX 1 %ld %08x %u %08x %08x", sim_bs_p() / 64, (unsigned)pl_rd(u->dev, HNAP_REG_NG_KTX_ST),
                (unsigned)pl_rd(u->dev, HNAP_REG_CNT_KTX_NEU), (unsigned)pl_rd(u->dev, HNAP_REG_NG_TA),
                (unsigned)pl_rd(u->dev, HNAP_REG_NG_PEGEL));
#if HNAP_NG_MAC
    if (G.scen == SC_MAC && UEMAC) {
        ngm_ue_regs rg;
        memset(&rg, 0, sizeof rg);
        ngm_ue_register(UEMAC, &rg);
        sim_log("UEMAC %ld %u %u %04x %d", sim_bs_p() / 64, K, (unsigned)rg.angemeldet, (unsigned)rg.ek, rg.ta);
    }
#endif
}

static void ue_haken_rx(void *arg, pl_ngue *u, const pl_pkt *p)
{
    (void)arg; (void)u;
    log_pkt(1, p);
}

/* ------------------------------------------------------------------ Ablaufplan (wie ng/tb/m2/m2_glue.c) */
#define PLAN_MAX 512
typedef struct {
    long p;                 /* K*64 + SYM */
    char wer, akt[24], a[4][32], rest[160];
    int  na, faellig, fertig;
} plan_t;
static plan_t PLAN[PLAN_MAX];
static int n_plan;

static void plan_lies(const char *pfad)
{
    FILE *f = fopen(pfad, "r");
    char z[256];
    if (!f) { sim_log("PLANERR %s", pfad); sim_request_stop("plan"); return; }
    while (fgets(z, sizeof z, f) && n_plan < PLAN_MAX) {
        plan_t *e = &PLAN[n_plan];
        long k;
        int sym;
        if (z[0] == '#' || z[0] == '\n') continue;
        memset(e, 0, sizeof *e);
        int n = sscanf(z, "%ld %d %c %23s %31s %31s %31s %31s", &k, &sym, &e->wer, e->akt, e->a[0], e->a[1], e->a[2], e->a[3]);
        if (n < 4) { sim_log("PLANERR Zeile %s", z); sim_request_stop("plan"); break; }
        e->p = k * 64 + sym;
        e->na = n - 4;
        const char *q = strstr(z, e->akt);
        snprintf(e->rest, sizeof e->rest, "%s", q ? q + strlen(e->akt) : "");
        n_plan++;
    }
    fclose(f);
    sim_log("PLANGELESEN %d", n_plan);
}

static void plan_m(const plan_t *e)
{
    if (!strcmp(e->akt, "kanal")) sim_kanal(atoi(e->a[0]), atof(e->a[1]), atof(e->a[2]), atof(e->a[3]));
    else if (!strcmp(e->akt, "aus")) sim_aus(atoi(e->a[0]), atoi(e->a[1]));
    else if (!strcmp(e->akt, "pause")) sim_pause(atoi(e->a[0]), atoi(e->a[1]));
    else if (!strcmp(e->akt, "stau")) sim_stau(atoi(e->a[0]), atoi(e->a[1]));
    else if (!strcmp(e->akt, "slot")) sim_slot_halt(atoi(e->a[0]), atoi(e->a[1]));
    else if (!strcmp(e->akt, "versatz")) sim_versatz(atoi(e->a[0]), atoi(e->a[1]));   /* C4.16 */
    else if (!strcmp(e->akt, "schwund")) {
        double v[7] = { 0, 0, 0, 0, 0, 0, 0 };
        sscanf(e->rest, "%lf %lf %lf %lf %lf %lf %lf", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6]);
        sim_schwund((int)v[0], v[1], v[2], v[3], v[4], v[5], v[6]);
    }
    else sim_log("PLANERR Aktion M %s", e->akt);
}

static int art_aus(const char *s)
{
    if (!strcmp(s, "dl")) return PL_C1_DL;
    if (!strcmp(s, "ul")) return PL_C1_UL;
    if (!strcmp(s, "beide")) return PL_C1_BEIDE;
    return -1;
}

static void plan_exec(int inst, pl_dev *d)
{
    for (int i = 0; i < n_plan; i++) {
        plan_t *e = &PLAN[i];
        if (!e->faellig || e->fertig || e->wer != (inst ? 'U' : 'B')) continue;
        e->fertig = 1;
        if (!strcmp(e->akt, "wr")) {
            pl_wr(d, (uint32_t)strtoul(e->a[0], NULL, 16), (uint32_t)strtoul(e->a[1], NULL, 16));
        } else if (!inst && !strcmp(e->akt, "muster") && e->na >= 4 && art_aus(e->a[0]) > 0) {
            pl_c1_muster m = BS->m;
            m.art = art_aus(e->a[0]);
            m.stufe = (unsigned)atoi(e->a[1]);
            m.al = atoi(e->a[2]);
            m.kand = atoi(e->a[3]);
            pl_ngbs_muster_setzen(BS, &m);
        } else if (inst && !strcmp(e->akt, "muster") && e->na >= 3 && art_aus(e->a[0]) > 0) {
            pl_c1_muster m = UE->m;
            m.art = art_aus(e->a[0]);
            m.al = atoi(e->a[1]);
            m.kand = atoi(e->a[2]);
            pl_ngue_muster_setzen(UE, &m);
        } else if (!strcmp(e->akt, "ton") && e->na >= 1 && ton_aus_text(e->a[0]) > 0 && G.scen != SC_MAC) {
            /* C2: Quittungsart im Lauf wechseln (ton_en bleibt, pl_ng*_muster_setzen) */
            pl_c1_muster m = inst ? UE->m : BS->m;
            m.ton = ton_aus_text(e->a[0]);
            if (e->na >= 2) m.srton = (unsigned)atoi(e->a[1]);
            if (inst) pl_ngue_muster_setzen(UE, &m);
            else pl_ngbs_muster_setzen(BS, &m);
        } else if (inst && !strcmp(e->akt, "sr") && e->na >= 1 && G.scen != SC_MAC) {
            pl_c1_muster m = UE->m;                              /* C2: Anforderung alle N Unterrahmen */
            m.sr_n = (unsigned)atoi(e->a[0]);
            pl_ngue_muster_setzen(UE, &m);
        } else if (!strcmp(e->akt, "c2cfg") || !strcmp(e->akt, "c3cfg")) {
            ;                                                    /* C2, C3: schon vor dem Start gelesen (c2cfg_lesen, c3cfg_lesen) */
        } else if (inst && !strcmp(e->akt, "stell") && e->na >= 2 && UE->cfg.c4) {
            /* C4.16, Musterbetrieb: Zeitvorhalt (1/8) und Dämpfung (0,25 dB) wie --ta8/--pegel, sofort fällig (pl_ngue_start) */
            UE->m.ta8_ein = 1;
            UE->m.ta8 = (unsigned)atoi(e->a[0]);
            UE->m.pegel = (unsigned)atoi(e->a[1]);
            UE->ta8_wr = UE->m.ta8;
            UE->pegel_wr = UE->m.pegel;
            pl_write_stell(d, UE->ta8_wr, UE->pegel_wr, 0u, 0u);
            UE->stell_offen = 1;
            UE->c4.stell_wr++;
            sim_log("STELL %ld %u %u", sim_bs_p() / 64, UE->ta8_wr, UE->pegel_wr);
        } else if (!inst && !strcmp(e->akt, "mittel") && e->na >= 1 && BS->cfg.c4) {
            const uint64_t mk = strtoull(e->a[0], NULL, 16);      /* C4.16: NG_MITTEL wie bs_mac_plan */
            pl_write_ng_mittel(d, mk);
            BS->mittel_wr = mk;
            BS->c4.mittel_wr++;
            sim_log("MITTEL %ld %016llx", sim_bs_p() / 64, (unsigned long long)mk);
        } else if (!inst && !strcmp(e->akt, "ktx") && e->na >= 2 && BS->cfg.c4) {
            const unsigned ix = (unsigned)atoi(e->a[0]);          /* C4.16: Befehl an den Kontext der Verbindung ix */
            if (!strcmp(e->a[1], "hg_neu")) { pl_ktx_hg_neu(d, ix); BS->c4.ktx_befehle++; }
            else if (!strcmp(e->a[1], "clr")) { pl_ktx_loeschen_idx(d, ix); BS->c4.ktx_befehle++; }
            else pl_ktx_waehlen(d, ix);
            sim_log("KTXBEF %ld %u %s", sim_bs_p() / 64, ix, e->a[1]);
        } else if (inst && !strcmp(e->akt, "ktx_schritt") && e->na >= 1) {
            double hz = atof(e->a[0]);
            int ok = pl_ngue_lo_schritt(UE, hz);
            sim_log("KTXSCHRITT %.3f %d", hz, ok);
#if HNAP_NG_MAC
        } else if (G.scen == SC_MAC && !strcmp(e->akt, "verkehr") && e->na >= 3) {
            VK[inst].n = atoi(e->a[0]);
            VK[inst].l1 = atoi(e->a[1]);
            VK[inst].l2 = atoi(e->a[2]);
            VK[inst].p = (e->na >= 4 && atoi(e->a[3]) > 0) ? atoi(e->a[3]) : 1;
        } else if (G.scen == SC_MAC && !inst && !strcmp(e->akt, "stufe") && e->na >= 2 && BSMAC) {
            const int dl = atoi(e->a[0]), ul = atoi(e->a[1]);
            ngm_bs_stufe_fest(BSMAC, dl >= 0 ? (unsigned)dl + 1u : 0u, ul >= 0 ? (unsigned)ul + 1u : 0u);
        } else if (G.scen == SC_MAC && !inst && !strcmp(e->akt, "zwang") && e->na >= 1 && BSMAC) {
            int dl = -1, ul = -1, tdl = -1, tul = -1;            /* C2: erzwungene Stufe über der tragenden */
            const int rc = pl_ngbs_mac_zwang(BS, atoi(e->a[0]), &dl, &ul, &tdl, &tul);
            sim_log("ZWANG %ld %d %d %d %d %d %d", sim_bs_p() / 64, atoi(e->a[0]), rc, dl, ul, tdl, tul);
        } else if (G.scen == SC_MAC && !inst && !strcmp(e->akt, "wechsel") && e->na >= 1 && BSMAC) {
            wechsel_an = atoi(e->a[0]) != 0;
            if (!wechsel_an) ngm_bs_stufe_fest(BSMAC, 0u, 0u);
        } else if (G.scen == SC_MAC && !strcmp(e->akt, "neustart") && e->na >= 1) {
            neustart_soll[inst] = atol(e->a[0]);                   /* ausgeführt in glue_sw_main */
#endif
        } else {
            sim_log("PLANERR Aktion %c %s", e->wer, e->akt);
            continue;
        }
        sim_log("PLAN %ld %c %s %s %s %s %s bs_p=%ld", e->p, e->wer, e->akt, e->a[0], e->a[1], e->a[2], e->a[3], sim_bs_p());
    }
}

int glue_stop(void) { return g_stop; }

/* C2: Planzeile "0 0 B c2cfg SCHLÜSSEL=WERT …" (Kopf); der Plan muss schon gelesen sein */
static void c2cfg_lesen(void)
{
    for (int i = 0; i < n_plan; i++) {
        plan_t *e = &PLAN[i];
        char tmp[sizeof e->rest];
        if (strcmp(e->akt, "c2cfg") != 0) continue;
        snprintf(tmp, sizeof tmp, "%s", e->rest);
        for (char *t = strtok(tmp, " \t\r\n"); t; t = strtok(NULL, " \t\r\n")) {
            char *w = strchr(t, '=');
            if (!w) { sim_log("PLANERR c2cfg %s", t); continue; }
            *w++ = 0;
            if (!strcmp(t, "ton")) C2.ton = ton_aus_text(w);
            else if (!strcmp(t, "srton")) C2.srton = (unsigned)atoi(w);
            else if (!strcmp(t, "sr")) C2.sr_n = (unsigned)atoi(w);
            else if (!strcmp(t, "ton_en")) C2.ton_en = atoi(w) != 0;
            else if (!strcmp(t, "harq")) C2.harq = atoi(w) != 0;
            else if (!strcmp(t, "toene")) C2.toene = atoi(w) != 0;
            else if (!strcmp(t, "quittung")) C2.quittung = !strcmp(w, "aus") ? (int)PL_QART_AUS : ton_aus_text(w) - 1;
            else if (!strcmp(t, "sr_aus")) C2.sr_aus = atoi(w) != 0;
            else if (!strcmp(t, "ng_ton")) C2.ng_ton = (uint32_t)strtoul(w, NULL, 16);
            else sim_log("PLANERR c2cfg %s", t);
        }
        C2.da = 1;
        e->faellig = 1;
        e->fertig = 1;
    }
    sim_log("C2CFG da=%d ton=%d srton=%u sr=%u ton_en=%d harq=%d toene=%d quittung=%d sr_aus=%d ng_ton=%06x", C2.da, C2.ton,
            C2.srton, C2.sr_n, C2.ton_en, C2.harq, C2.toene, C2.quittung, C2.sr_aus, (unsigned)C2.ng_ton);
}

/* C3: Planzeile "0 0 B c3cfg …" (Kopf); der Plan muss schon gelesen sein */
static void c3cfg_lesen(void)
{
    for (int i = 0; i < n_plan; i++) {
        plan_t *e = &PLAN[i];
        char tmp[sizeof e->rest];
        if (strcmp(e->akt, "c3cfg") != 0) continue;
        snprintf(tmp, sizeof tmp, "%s", e->rest);
        for (char *t = strtok(tmp, " \t\r\n"); t; t = strtok(NULL, " \t\r\n")) {
            char *w = strchr(t, '=');
            if (!w) { sim_log("PLANERR c3cfg %s", t); continue; }
            *w++ = 0;
            const unsigned v = (unsigned)strtoul(w, NULL, 0);
            if (!strcmp(t, "c3")) C3.c3 = v != 0;
            else if (!strcmp(t, "ra_alt")) C3.ra_alt = v != 0;
            else if (!strcmp(t, "sb")) C3.sb = v != 0;
            else if (!strcmp(t, "zelle")) C3.zelle = v;
            else if (!strcmp(t, "bs_tx")) C3.bs_tx = v;
            else if (!strcmp(t, "ra_ziel")) C3.ra_ziel = v;
            else if (!strcmp(t, "b_kode")) C3.b_kode = v;
            else if (!strcmp(t, "gemischt")) C3.gemischt = v;
            else if (!strcmp(t, "abfrage_frei")) C3.abfrage_frei = v;
            else if (!strcmp(t, "ul_leer")) C3.ul_leer = v;
            else if (!strcmp(t, "halt")) C3.halt = v;
            else if (!strcmp(t, "fenster")) C3.fenster = v;
            else if (!strcmp(t, "ra_vorw")) C3.ra_vorw = v;
            else if (!strcmp(t, "neusuche")) C3.neusuche = v;
            else if (!strcmp(t, "anfrage")) C3.anfrage = v;
            else if (!strcmp(t, "sync_thr")) C3.sync_thr = (uint32_t)v;          /* C3-Nachtrag (Kopf) */
            else if (!strcmp(t, "schleife")) C3.schleife = v;
            else if (!strcmp(t, "erstfehler")) C3.erstfehler = v;
            else if (!strcmp(t, "kg_glatt")) C3.kg_glatt = v;
            else if (!strcmp(t, "c4")) C4.c4 = v != 0;                         /* C4.16 (Kopf) */
            else if (!strcmp(t, "mitteln")) C4.mitteln = (int)strtol(w, NULL, 0);
            else if (!strcmp(t, "fein")) C4.fein = v != 0;
            else if (!strcmp(t, "tau_sprung")) C4.tau_sprung = v;
            else if (!strcmp(t, "ktx_bs")) C4.ktx_bs = v;
            else if (!strcmp(t, "pu_mitte")) C4.pu_mitte = v;
            else if (!strcmp(t, "ul_snr_soll")) C4.ul_snr_soll = v;
            else if (!strcmp(t, "ta8")) { C4.ta8 = v; C4.ta8_ein = 1; }
            else if (!strcmp(t, "pegel")) C4.pegel = v;
            else if (!strcmp(t, "nutzer")) C4.nutzer = v;
            else if (!strcmp(t, "sond")) C4.sond = v;                          /* C4b */
            else if (!strcmp(t, "gruppe")) C4.gruppe = v != 0;
            else if (!strcmp(t, "ra_leise")) C4.ra_leise = v != 0;           /* C4m */
            else sim_log("PLANERR c3cfg %s", t);
        }
        C3.da = 1;
        e->faellig = 1;
        e->fertig = 1;
    }
    sim_log("C3CFG da=%d stufe=%d c3=%d ra_alt=%d sb=%d zelle=%u bs_tx=%u ra_ziel=%u b_kode=%u gemischt=%u abfrage_frei=%u "
            "ul_leer=%u halt=%u fenster=%u ra_vorw=%u neusuche=%u anfrage=%u sync_thr=%08x schleife=%u erstfehler=%u kg_glatt=%u",
            C3.da, C3_STUFE, C3.c3, C3.ra_alt, C3.sb, C3.zelle, C3.bs_tx, C3.ra_ziel, C3.b_kode, C3.gemischt, C3.abfrage_frei,
            C3.ul_leer, C3.halt, C3.fenster, C3.ra_vorw, C3.neusuche, C3.anfrage, (unsigned)C3.sync_thr, C3.schleife,
            C3.erstfehler, C3.kg_glatt);
    if (C4.c4)
        sim_log("C4CFG c4=%d mitteln=%d fein=%d tau_sprung=%u ktx_bs=%u pu_mitte=%u ul_snr_soll=%u ta8=%u ta8_ein=%u pegel=%u "
                "nutzer=%u sond=%u gruppe=%u ra_leise=%u", C4.c4, C4.mitteln, C4.fein, C4.tau_sprung, C4.ktx_bs, C4.pu_mitte, C4.ul_snr_soll,
                C4.ta8, C4.ta8_ein, C4.pegel, C4.nutzer, C4.sond, C4.gruppe, C4.ra_leise);
}

/* C3: Einstellung auf pl_cfg und Musterbetrieb beider Seiten (wie hnap_ng_main.c mit c3 = 1) */
static void c3_anwenden(pl_cfg *cb, pl_cfg *cu, pl_c1_muster *mb, pl_c1_muster *mu)
{
    cb->c3 = cu->c3 = C3.c3;
    /* C3.20: pl_cfg.ra_alt entfällt (hnap_ng --ra-alt); der Schlüssel ra_alt der Pläne wirkt nur noch hier im Prüfstand */
    cb->ng_sync = cu->ng_sync = pl_ng_sync_wert(C3.halt, C3.fenster, (int)C3.ra_vorw);
    cb->neusuche_sf = 0;
    cu->neusuche_sf = C3.ra_alt ? 0u : C3.neusuche;
    mb->sb = mu->sb = (C3.c3 && !C3.ra_alt && C3.sb) ? 1 : 0;
    mb->zelle = mu->zelle = C3.zelle;
    mb->bs_tx = mu->bs_tx = C3.bs_tx;
    mb->ra_ziel = mu->ra_ziel = C3.ra_ziel;
    mb->b_kode = mu->b_kode = C3.b_kode;
    mu->anfrage_n = (C3.c3 && !C3.ra_alt) ? C3.anfrage : 0u;
    pl_sync_thr_einstellen(cb, 1, C3.sync_thr);              /* C3-Nachtrag (Kopf): wie hnap_ng – BS fest, UE mit S3 */
    pl_sync_thr_einstellen(cu, 0, C3.sync_thr);
    if (C4.c4 && C3.c3) {                                    /* C4.16: wie hnap_ng_main.c an einem Bitstrom C4 (Kopf) */
        cb->c4 = cu->c4 = 1;
        cb->ng_ktx_cfg = pl_ng_ktx_cfg_wert(0, (int)C4.ktx_bs, (int)C4.pu_mitte, PL_C4_SH_MAX, 0u);
        cu->ng_ktx_cfg = pl_ng_ktx_cfg_wert(C4.mitteln == 1, 0, 0, PL_C4_SH_MAX, C4.tau_sprung);
        cu->fein = C4.fein;
        cu->mitteln_opt = C4.mitteln < 0 ? 0 : C4.mitteln + 1;
        mu->ta8_ein = C4.ta8_ein;
        mu->ta8 = C4.ta8;
        mu->pegel = C4.pegel;
        mb->nutzer = C4.nutzer == PL_C1_NUTZER ? 0u : C4.nutzer;
        cb->sond_periode = cu->sond_periode = C4.sond;       /* C4b: wie hnap_ng_main.c (Tafel symtab_ng5, RX_SOND) */
        cb->gruppen = (int)C4.gruppe;
    }
}

/* C3: je Paket Typ 11 am UE (haken_sb) */
static void ue_haken_sb(void *arg, pl_ngue *u, const pl_pkt *p, uint32_t sfz)
{
    (void)arg; (void)u;
    sim_log("SBK 1 %u %u %u %u", (unsigned)sfz, p->crc_ok, p->verloren, p->len);
}

#if HNAP_NG_MAC
/* ------------------------------------------------------------------ Szenario MAC (Kopf) */
static ngm_bs *mac_bs_neu(void)
{
    ngm_bs_cfg c;
    ngm_bs_cfg_vorgabe(&c);
    c.tap_aus = c1t_netz_aus;
    c.tap_arg = NULL;
    c.spur = c1t_spur;
    c.spur_arg = NULL;
    c.anlauf_sf = M_ANLAUF;
    c.inaktiv_sf = M_INAKTIV;
    c.harq_en = (uint8_t)C2.harq;                             /* C2 (c2cfg): wie NG_CFG und wie am UE */
    c.ton_en = (uint8_t)C2.toene;
    c.quittungsart_fest = (uint8_t)((C2.toene && C2.quittung >= 0) ? C2.quittung + 1 : 0);
    c.sr_aus = (uint8_t)C2.sr_aus;
    c.ra_neu = (uint8_t)((C3.c3 && !C3.ra_alt) ? 1 : 0);    /* C3 (c3cfg; hnap_ng_main.c, Bericht C3.11 ABWEICHUNG 2) */
    c.kode_t3 = (uint8_t)(C3.c3 ? 1 : 0);
    c.zelle = (uint8_t)C3.zelle;
    c.bs_tx = (uint8_t)C3.bs_tx;
    c.ra_ziel = (uint8_t)C3.ra_ziel;
    c.b_kode = (uint8_t)C3.b_kode;
    c.wdh_gemischt = (uint8_t)C3.gemischt;
    c.abfrage_frei = (uint8_t)C3.abfrage_frei;
    c.ul_leer_max = (uint8_t)C3.ul_leer;
    c.schleife_teiler = (uint8_t)C3.schleife;                /* C3-Nachtrag (Kopf; Vorgabe 0 hier, nicht die von hnap_ng) */
    c.erstfehler_ziel = (uint8_t)C3.erstfehler;
    c.kg_glatt = (uint8_t)C3.kg_glatt;
    c.tontafel = (uint8_t)pl_tontafel(&CB);                  /* C3-Nachtrag (A2): wie hnap_ng – 4 mit c3 ohne ra_alt */
    if (CB.c4) {                                              /* C4.16: wie hnap_ng_main.c (ohne Bitstrom C4 alles 0) */
        c.fein = (uint8_t)C4.fein;
        c.ul_snr_soll = (uint8_t)C4.ul_snr_soll;
        c.ktx_bs = (uint8_t)C4.ktx_bs;
        c.sond_periode = (uint8_t)C4.sond;                   /* C4b: wie hnap_ng_main.c */
        c.gruppen = (uint8_t)(C4.gruppe ? 1 : 0);
    }
    return ngm_bs_neu(&c);
}

static ngm_ue *mac_ue_neu(void)
{
    ngm_ue_cfg c;
    ngm_ue_cfg_vorgabe(&c);
    c.tap_aus = c1t_ue_aus;
    c.tap_arg = NULL;
    c.spur = c1t_spur;
    c.spur_arg = NULL;
    ue_zufall = ue_zufall * 1664525u + 1013904223u;          /* je Anlegen (Neustart) eine andere Folge */
    c.zufall = ue_zufall | 1u;
    c.verloren_sf = M_VERLOREN;
    c.harq_en = (uint8_t)C2.harq;                             /* C2 (c2cfg) */
    c.ton_en = (uint8_t)C2.toene;
    c.ra_neu = (uint8_t)((C3.c3 && !C3.ra_alt) ? 1 : 0);    /* C3 (c3cfg) */
    if (CU.c4) c.fein = (uint8_t)C4.fein;                     /* C4.16 */
    if (CU.c4) c.ra_leise = (uint8_t)C4.ra_leise;             /* C4m: Anmeldung mit leisem Beginn */
    return ngm_ue_neu(&c);
}

static void mac_aufbau(const pl_cfg *cb, const pl_cfg *cu, const pl_c1_muster *mb, const pl_c1_muster *mu)
{
    /* C3: der Plan ist schon gelesen (glue_init, Zeile c3cfg) */
    for (int i = 0; i < n_plan; i++) {                        /* Fristen vor dem Anlegen der MAC (Aktion maccfg) */
        plan_t *e = &PLAN[i];
        if (e->wer != 'B' || strcmp(e->akt, "maccfg") != 0 || e->na < 4) continue;
        M_ANLAUF = (unsigned)atoi(e->a[0]);
        M_VERLOREN = (unsigned)atoi(e->a[1]);
        M_INAKTIV = (unsigned)atoi(e->a[2]);
        M_BEREIT = (unsigned)atoi(e->a[3]);
        e->faellig = 1;
        e->fertig = 1;
    }
    c2cfg_lesen();                                            /* C2: Wiederholung, Töne, Quittungsart (Kopf) */
    CB = *cb;
    CU = *cu;
    if (C2.da) {
        CB.ng_cfg = pl_ng_cfg_c2(C2.harq, C2.toene);          /* wie hnap_ng_main.c an einem Bitstrom C2 */
        CU.ng_cfg = CB.ng_cfg;
        CB.ng_ton = C2.ng_ton;
    }
    MB = *mb;
    MU = *mu;
    MB.art = PL_C1_AUS;                                       /* ohne --muster: neue MAC */
    MU.art = PL_C1_AUS;
    MB.ton = MU.ton = 0;
    c1t_init();
    ue_zufall ^= sim_rnd();
    pl_ngue_mac_einstellen(M_BEREIT, 0.0, 0);
    BSMAC = mac_bs_neu();
    UEMAC = mac_ue_neu();
    if (!BSMAC || !UEMAC) {
        sim_log("GLUEERR MAC nicht anzulegen");
        sim_request_stop("mac");
    }
    BS = pl_ngbs_neu(NULL, &CB, &MB, BSMAC);                 /* mac = NULL: pl_ngbs_start meldet den Fehler */
    UE = pl_ngue_neu(NULL, &CU, &MU, UEMAC);
    BS->haken_plan = bs_haken_plan;
    BS->haken_rx = bs_haken_rx;
    BS->haken_spur = spur_bs;
    UE->haken_steuer = ue_haken_steuer;
    UE->haken_rx = ue_haken_rx;
    UE->haken_spur = spur_ue;
    UE->haken_sb = ue_haken_sb;                               /* C3 */
    BS->haken_thr = thr_bs;                                   /* C3-Nachtrag */
    UE->haken_thr = thr_ue;
    sim_log("MACCFG anlauf=%u verloren=%u inaktiv=%u bereit=%u", M_ANLAUF, M_VERLOREN, M_INAKTIV, M_BEREIT);
    sim_log("GLUE scen=%d muster=0 stufe=%d ng_cfg=%03x sched_sym=%u ptt=%08x rx_off=%d ul_off=%d symtab_ng2=%d ng2_abw=%d",
            G.scen, G.stufe, (unsigned)CB.ng_cfg, CB.sched_sym, (unsigned)CB.ptt, G.rx_off, G.ul_off,
            pl_symtab_ng2() != NULL, pl_symtab_ng2_pruefen());
}

/* Neustart der Software einer Seite (Aktion neustart, wie m2_glue.c sw_neustart) */
static void mac_neustart(int inst, pl_dev *d)
{
    const long pause = neustart_soll[inst];
    int rc;
    neustart_soll[inst] = -1;
    sim_log("SWSTOP %d kk=%ld bs_k=%ld", inst, sim_bs_p() / 64, sim_bs_k());
    pl_wr(d, HNAP_REG_CTRL, pl_rd(d, HNAP_REG_CTRL) & HNAP_CTRL_RF_ENABLE_MASK);   /* = Ende von hnap_ng_main.c */
    if (pause > 0) pl_sleep_us(d, (uint32_t)pause);
    if (inst == 0) {
        ngm_bs_frei(BSMAC);                                   /* wartende DL-Rahmen: Spur "verworfen" */
        BSMAC = mac_bs_neu();
        wechsel_an = 0;
        BS = pl_ngbs_neu(d, &CB, &MB, BSMAC);                 /* die alte Andockschicht bleibt liegen (Prozessende) */
        BS->haken_plan = bs_haken_plan;
        BS->haken_rx = bs_haken_rx;
        BS->haken_spur = spur_bs;
        BS->haken_thr = thr_bs;                               /* C3-Nachtrag */
        rc = pl_ngbs_start(BS);
    } else {
        ngm_ue_frei(UEMAC);
        UEMAC = mac_ue_neu();
        gruss_ek = 0;
        UE = pl_ngue_neu(d, &CU, &MU, UEMAC);
        UE->haken_steuer = ue_haken_steuer;
        UE->haken_rx = ue_haken_rx;
        UE->haken_spur = spur_ue;
        UE->haken_sb = ue_haken_sb;                           /* C3 */
        UE->haken_thr = thr_ue;                               /* C3-Nachtrag */
        rc = pl_ngue_start(UE);
    }
    sim_log("SWSTART %d %s %d neu kk=%ld", inst, inst ? "ue" : "bs", rc, sim_bs_p() / 64);
    if (rc < 0) sim_request_stop("neustart");
}

/* Verkehr am TAP-Ersatz (Aktion verkehr, Grußrahmen des UE), einmal je Unterrahmen der BS-Sendezeit */
static void verkehr_takt(int inst)
{
    const long kk = sim_bs_p() / 64;
    ngm_ue_regs rg;
    uint8_t ue_adr[6];
    if (!BSMAC || !UEMAC || kk == verkehr_kk[inst]) return;
    verkehr_kk[inst] = kk;
    memset(&rg, 0, sizeof rg);
    ngm_ue_register(UEMAC, &rg);
    if (inst == 1 && !rg.angemeldet) gruss_ek = 0;           /* nach jeder neuen Anmeldung wieder grüßen (auch gleiche EK) */
    if (inst == 1 && rg.angemeldet && rg.ek != gruss_ek && ngm_ue_platz(UEMAC) > 0u) {
        const uint32_t tag = c1t_rahmen(C1T_UL, 60u, tap_buf);
        const int ok = ngm_ue_tap_ein(UEMAC, tap_buf, 60u, tag);
        if (!ok) c1t_abgewiesen(tag);
        sim_log("TAPTX %d %u 60 %d gruss", C1T_UL, (unsigned)(tag & 0xFFFFFu), ok);
        gruss_ek = rg.ek;
    }
    if (VK[inst].n <= 0 || VK[inst].p <= 0 || kk % VK[inst].p != 0) return;
    c1t_mac_ue(ue_adr);
    if (inst == 0) {                                          /* DL erst, wenn die BS das Ziel dem aktuellen Nutzer zuordnet */
        if (!rg.angemeldet) return;
        const int idx = ngm_bs_ziel_nutzer(BSMAC, ue_adr);
        if (idx < 0 || ngm_bs_nutzer_ek(BSMAC, (unsigned)idx) != (int)rg.ek) return;
    }
    for (int i = 0; i < VK[inst].n; i++) {
        if (inst == 0 ? ngm_bs_platz(BSMAC, ue_adr) == 0u : ngm_ue_platz(UEMAC) == 0u) break;
        const int span = VK[inst].l2 - VK[inst].l1 + 1;
        int len = VK[inst].l1 + (span > 1 ? (int)(sim_rnd() % (uint32_t)span) : 0);
        if (len < 22) len = 22;
        if (len > 1514) len = 1514;
        const int fluss = inst == 0 ? C1T_DL : C1T_UL;
        const uint32_t tag = c1t_rahmen(fluss, (unsigned)len, tap_buf);
        const int ok = inst == 0 ? ngm_bs_tap_ein(BSMAC, tap_buf, (unsigned)len, tag)
                                 : ngm_ue_tap_ein(UEMAC, tap_buf, (unsigned)len, tag);
        if (!ok) c1t_abgewiesen(tag);
        sim_log("TAPTX %d %u %d %d", fluss, (unsigned)(tag & 0xFFFFFu), len, ok);
    }
}
#endif

/* ------------------------------------------------------------------ Initialisierung */
void glue_init(const glue_cfg *c)
{
    G = *c;
    pl_cfg cb, cu;
    pl_c1_muster mb, mu;
    pl_cfg_default(&cb);
    sim_log("SWVORGABE ptt=%08x rx_off=%d ul_off=%d", (unsigned)cb.ptt, cb.rx_offset_smp, cb.ul_offset_smp);
    cb.sched_sym = PL_C1_SCHED_SYM;                           /* wie hnap_ng_main.c */
    cb.ng_cfg = G.ng_cfg;                                     /* 0x312 = pl_ng_cfg_c1() */
    cb.rx_offset_smp = G.rx_off;
    cb.ul_offset_smp = G.ul_off;
    if (G.ptt_tail >= 0) cb.ptt = 68u | ((uint32_t)G.ptt_tail << 12);
    if (G.rst_alt) cb.rst_beim_start = 0;
    cu = cb;
    pl_c1_muster_vorgabe(&mb);
    mb.art = G.muster;
    mb.stufe = (unsigned)G.stufe;
    mb.al = G.al;
    mb.kand = G.kand;
    mb.ek = (unsigned)G.ek;
    mu = mb;
    mu.al = G.ue_al;
    mu.kand = G.ue_kand;
    mu.ta = G.ta;
    if (G.plan[0]) plan_lies(G.plan);                         /* C2, C3: der Plan vor dem Anlegen (Zeilen c2cfg, c3cfg, Kopf) */
    c3cfg_lesen();
    c3_anwenden(&cb, &cu, &mb, &mu);                          /* C3: pl_cfg.c3, ra_alt, NG_SYNC, Neusuche, Systemblock (Kopf) */
    sim_log("GLUEC3 c3=%d ra_alt=%d tafel=%s symtab_ng3=%d symtab_ng4=%d ng4_abw=%d ng_sync=%08x neusuche=%u sb=%d",
            cb.c3, C3.ra_alt, !cb.c3 ? "-" : C3.ra_alt ? "ng3" : "ng4", pl_symtab_ng3() != NULL, pl_symtab_ng4() != NULL,
            pl_symtab_ng4_pruefen(), (unsigned)cb.ng_sync, cu.neusuche_sf, mb.sb);
    sim_log("GLUETHR sync_thr_bs=%08x sync_thr_ue=%08x s3_ue=%d tontafel=%u", (unsigned)cb.sync_thr, (unsigned)cu.sync_thr,
            cu.sync_thr_s3, pl_tontafel(&cb));                /* C3-Nachtrag (Kopf) */
#if HNAP_NG_MAC
    if (G.scen == SC_MAC) {                                   /* neue MAC statt Musterbetrieb (Kopf) */
        mac_aufbau(&cb, &cu, &mb, &mu);
        return;
    }
#else
    if (G.scen == SC_MAC) {
        sim_log("GLUEERR scen=mac braucht das Kompilat Vtb_mac (HNAP_NG_MAC = 1, bau_mac.sh)");
        sim_request_stop("mac");
    }
#endif
    c2cfg_lesen();
    if (C2.da) {
        const int ton = (C2.ton != 0) || C2.ton_en;
        cb.ng_cfg = pl_ng_cfg_c2(0, ton);                     /* Musterbetrieb: harq_en bleibt 0 (c2_naht.md §9) */
        cu.ng_cfg = cb.ng_cfg;
        cb.ng_ton = C2.ng_ton;
        mb.ton = mu.ton = C2.ton;
        mb.srton = mu.srton = C2.ton ? C2.srton : 0u;
        mu.sr_n = C2.ton ? C2.sr_n : 0u;
    }
    BS = pl_ngbs_neu(NULL, &cb, &mb, NULL);
    UE = pl_ngue_neu(NULL, &cu, &mu, NULL);
    BS->haken_plan = bs_haken_plan;
    BS->haken_rx = bs_haken_rx;
    BS->haken_spur = spur_bs;
    UE->haken_steuer = ue_haken_steuer;
    UE->haken_rx = ue_haken_rx;
    UE->haken_spur = spur_ue;
    UE->haken_sb = ue_haken_sb;                               /* C3 */
    BS->haken_thr = thr_bs;                                   /* C3-Nachtrag */
    UE->haken_thr = thr_ue;
    sim_log("GLUE scen=%d muster=%d stufe=%d al=%d kand=%d ue_al=%d ue_kand=%d ek=%04x ta=%d ng_cfg=%03x sched_sym=%u ptt=%08x "
            "rx_off=%d ul_off=%d tbs=%u symtab_ng2=%d ng2_abw=%d", G.scen, G.muster, G.stufe, G.al, G.kand, G.ue_al, G.ue_kand,
            G.ek, G.ta, (unsigned)cb.ng_cfg, cb.sched_sym, (unsigned)cb.ptt, G.rx_off, G.ul_off,
            pl_ng_tbs_bytes((unsigned)G.stufe), pl_symtab_ng2() != NULL, pl_symtab_ng2_pruefen());
    sim_log("GLUEC2 ng_cfg_bs=%03x ng_cfg_ue=%03x ton=%d srton=%u sr=%u symtab_ng3=%d ng3_abw=%d", (unsigned)BS->cfg.ng_cfg,
            (unsigned)UE->cfg.ng_cfg, mb.ton, mb.srton, mu.sr_n, pl_symtab_ng3() != NULL, pl_symtab_ng3_pruefen());
}

/* ------------------------------------------------------------------ Software je Instanz (Koroutine) */
static void stat_log(int inst, const pl_c1_stat *s, const pl_stats *st)
{
    uint64_t ok = 0, fa = 0, mu = 0, ve = 0, ul = 0;
    for (unsigned k = 0; k < 16; k++) { ok += s->rx_ok[k]; fa += s->rx_falsch[k]; mu += s->rx_muster[k]; ve += s->rx_verl[k]; }
    for (unsigned k = 0; k < 15; k++) ul += s->ul_schlitze[k];
    sim_log("C1STAT %d plaene=%llu plaene_spaet=%llu worte_al1=%llu worte_al2=%llu worte_al3=%llu worte_dl=%llu worte_ul=%llu "
            "rx_ok=%llu rx_falsch=%llu rx_muster=%llu rx_verl=%llu rx_fremd=%llu verl_f=%llu verl_s=%llu verl_a=%llu verl_d=%llu "
            "verl_x=%llu sw_pakete=%llu sw_treffer_pakete=%llu sw_verloren=%llu sw_ohne_paket=%llu treffer=%llu treffer_al1=%llu "
            "treffer_al2=%llu treffer_al3=%llu soll_al1=%llu soll_al2=%llu soll_al3=%llu unerwartet=%llu nicht_lesbar=%llu "
            "ul_schlitze=%llu ul_spaet=%llu ktx_korr=%llu commits=%llu late_skip=%llu late_abort=%llu irq_late=%llu irq_err=%llu "
            "err_or=%02x ovf=%llu sync_gain=%llu sync_loss=%llu dlctrl=%llu sw_ku=%llu", inst,
            (unsigned long long)s->plaene, (unsigned long long)s->plaene_spaet, (unsigned long long)s->worte_al[1],
            (unsigned long long)s->worte_al[2], (unsigned long long)s->worte_al[3], (unsigned long long)s->worte_dl,
            (unsigned long long)s->worte_ul, (unsigned long long)ok, (unsigned long long)fa, (unsigned long long)mu,
            (unsigned long long)ve, (unsigned long long)s->rx_fremd, (unsigned long long)s->rx_verl_art[1],
            (unsigned long long)s->rx_verl_art[2], (unsigned long long)s->rx_verl_art[3], (unsigned long long)s->rx_verl_art[4],
            (unsigned long long)s->rx_verl_art[0], (unsigned long long)s->sw_pakete, (unsigned long long)s->sw_treffer_pakete,
            (unsigned long long)s->sw_verloren, (unsigned long long)s->sw_ohne_paket, (unsigned long long)s->treffer,
            (unsigned long long)s->treffer_al[1], (unsigned long long)s->treffer_al[2], (unsigned long long)s->treffer_al[3],
            (unsigned long long)s->soll_al[1], (unsigned long long)s->soll_al[2], (unsigned long long)s->soll_al[3],
            (unsigned long long)s->unerwartet, (unsigned long long)s->nicht_lesbar, (unsigned long long)ul,
            (unsigned long long)s->ul_spaet, (unsigned long long)s->ktx_korr, (unsigned long long)st->commits,
            (unsigned long long)st->sched_late_skip, (unsigned long long)st->sched_late_abort, (unsigned long long)st->irq_late,
            (unsigned long long)st->irq_err, st->err_status_or, (unsigned long long)st->ovf_marks,
            (unsigned long long)st->irq_sync_gain, (unsigned long long)st->irq_sync_loss, (unsigned long long)st->irq_dlctrl,
            (unsigned long long)s->sw_ku);
}

/* C2: Zähler pl_c2_stat der Andockschicht (mehrere Zeilen C2STAT je Instanz, run_c2.py fügt sie zusammen) */
#define U(x) ((unsigned long long)(x))
static void c2stat_log(int inst, const pl_c2_stat *c, int harq, int ton)
{
    sim_log("C2STAT %d harq=%d ton=%d ton_pakete0=%llu ton_pakete1=%llu ton_verloren0=%llu ton_verloren1=%llu "
            "ton_ohne_bezug0=%llu ton_ohne_bezug1=%llu ton_toene0=%llu ton_toene1=%llu ton_unbekannt0=%llu ton_unbekannt1=%llu",
            inst, harq, ton, U(c->ton_pakete[0]), U(c->ton_pakete[1]), U(c->ton_verloren[0]), U(c->ton_verloren[1]),
            U(c->ton_ohne_bezug[0]), U(c->ton_ohne_bezug[1]), U(c->ton_toene[0]), U(c->ton_toene[1]), U(c->ton_unbekannt[0]),
            U(c->ton_unbekannt[1]));
    sim_log("C2STAT %d q_soll0=%llu q_soll1=%llu q_erkannt0=%llu q_erkannt1=%llu q_verpasst0=%llu q_verpasst1=%llu "
            "q_falsch0=%llu q_falsch1=%llu s_falsch0=%llu s_falsch1=%llu sr_erkannt0=%llu sr_erkannt1=%llu", inst,
            U(c->q_soll[0]), U(c->q_soll[1]), U(c->q_erkannt[0]), U(c->q_erkannt[1]), U(c->q_verpasst[0]), U(c->q_verpasst[1]),
            U(c->q_falsch[0]), U(c->q_falsch[1]), U(c->s_falsch[0]), U(c->s_falsch[1]), U(c->sr_erkannt[0]),
            U(c->sr_erkannt[1]));
    sim_log("C2STAT %d pegel_n0=%llu pegel_n1=%llu pegel_sum0=%llu pegel_sum1=%llu pegel_min0=%u pegel_min1=%u pegel_max0=%u "
            "pegel_max1=%u pegelf_n0=%llu pegelf_n1=%llu pegelf_max0=%u pegelf_max1=%u pegelsr_n=%llu pegelsr_sum=%llu "
            "rausch_n=%llu rausch_sum=%llu", inst, U(c->pegel[0].n), U(c->pegel[1].n), U(c->pegel[0].sum), U(c->pegel[1].sum),
            c->pegel[0].min, c->pegel[1].min, c->pegel[0].max, c->pegel[1].max, U(c->pegel_f[0].n), U(c->pegel_f[1].n),
            c->pegel_f[0].max, c->pegel_f[1].max, U(c->pegel_sr.n), U(c->pegel_sr.sum), U(c->rausch_n), U(c->rausch_sum));
    sim_log("C2STAT %d sendungen0=%llu sendungen1=%llu sendungen2=%llu sendungen3=%llu erst_ok=%llu erst_falsch=%llu wdh_ok=%llu "
            "wdh_falsch=%llu sw_kt=%llu sw_ktu=%llu ton_gelesen=%llu regel_gleich=%llu regel_abw=%llu regel_offen=%llu "
            "sr_gesetzt=%llu sr_offen=%llu ue_ton_wr_n=%llu harq_clr=%llu", inst, U(c->sendungen[0]), U(c->sendungen[1]),
            U(c->sendungen[2]), U(c->sendungen[3]), U(c->erst_ok), U(c->erst_falsch), U(c->wdh_ok), U(c->wdh_falsch), U(c->sw_kt),
            U(c->sw_ktu), U(c->ton_gelesen), U(c->regel_gleich), U(c->regel_abw), U(c->regel_offen), U(c->sr_gesetzt),
            U(c->sr_offen), U(c->ue_ton_wr_n), U(c->harq_clr));
    sim_log("C2STAT %d t1_q0=%llu t1_q1=%llu t1_q2=%llu t1_q3=%llu t1_sr=%llu t2_q0=%llu t2_q1=%llu t2_q2=%llu t2_q3=%llu "
            "t2_q4=%llu t2_q5=%llu t2_q6=%llu t2_q7=%llu t2_sr=%llu", inst, U(c->t1_q[0]), U(c->t1_q[1]), U(c->t1_q[2]),
            U(c->t1_q[3]), U(c->t1_sr), U(c->t2_q[0]), U(c->t2_q[1]), U(c->t2_q[2]), U(c->t2_q[3]), U(c->t2_q[4]), U(c->t2_q[5]),
            U(c->t2_q[6]), U(c->t2_q[7]), U(c->t2_sr));
}

/* C3: Zähler pl_c3_stat der Andockschicht (mehrere Zeilen C3STAT je Instanz, run_c3.py fügt sie zusammen) */
static void c3stat_log(int inst, const pl_c3_stat *c, int c3, int ra_alt)
{
    char t[1200];
    size_t w = 0;
    sim_log("C3STAT %d c3=%d ra_alt=%d sb_geplant=%llu sb_gesendet=%llu sb_zu=%llu ra_pakete=%llu ra_gueltig=%llu ra_falsch=%llu "
            "ra_verloren=%llu ra_alt_typ6=%llu ra_n=%llu ra_timing_min=%d ra_timing_max=%d dl_wdh=%llu ul_wdh=%llu "
            "ra_kennung_fremd=%llu", inst, c3, ra_alt, U(c->sb_geplant), U(c->sb_gesendet), U(c->sb_zu), U(c->ra_pakete),
            U(c->ra_gueltig), U(c->ra_falsch), U(c->ra_verloren), U(c->ra_alt), U(c->ra_n), c->ra_timing_min, c->ra_timing_max,
            U(c->dl_wdh), U(c->ul_wdh), U(c->ra_kennung_fremd));
    sim_log("C3STAT %d sb_pakete=%llu sb_gueltig=%llu sb_falsch=%llu sb_verloren=%llu sb_nicht_hoerbar=%llu sb_abweichend=%llu "
            "sb_da=%d sb_zelle=%u sb_rahmen=%u sb_bs_tx=%u sb_ra_ziel=%u sb_b_kode=%u sb_ra_offen=%u neusuche=%llu anfragen=%llu "
            "thr_synchron=%llu thr_frei=%llu",
            inst, U(c->sb_pakete), U(c->sb_gueltig), U(c->sb_falsch), U(c->sb_verloren), U(c->sb_nicht_hoerbar),
            U(c->sb_abweichend), c->sb_da, (unsigned)c->sb_zelle, (unsigned)c->sb_rahmen, (unsigned)c->sb_bs_tx,
            (unsigned)c->sb_ra_ziel, (unsigned)c->sb_b_kode, (unsigned)c->sb_ra_offen, U(c->neusuche), U(c->anfragen),
            U(c->thr_synchron), U(c->thr_frei));
    t[0] = 0;
    for (unsigned k = 0; k < 15u; k++) {
        int r = snprintf(t + w, sizeof t - w, " dl_erst%u=%llu ul_erst%u=%llu", k, U(c->dl_erst[k]), k, U(c->ul_erst[k]));
        if (r > 0 && (size_t)r < sizeof t - w) w += (size_t)r;
    }
    sim_log("C3STAT %d%s", inst, t);
}

static void final_dump(pl_dev *d, int inst)
{
    static const uint32_t regs[] = { HNAP_REG_VERSION, HNAP_REG_FEATURES, HNAP_REG_STATUS, HNAP_REG_ERR_STATUS,
        HNAP_REG_COMMIT_STATUS, HNAP_REG_TIMING_ADVANCE, HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_PTT, HNAP_REG_SCHED,
        HNAP_REG_NG_CFG, HNAP_REG_ROLE, HNAP_REG_CTRL, HNAP_REG_UE_DLCTRL, HNAP_REG_NG_UE_ID, HNAP_REG_NG_KTX, HNAP_REG_NG_KTX_ST,
        HNAP_REG_SW_TAB0, HNAP_REG_SW_TAB1, HNAP_REG_RX_DESC0_LO, HNAP_REG_RX_DESC0_HI, HNAP_REG_RX_DESC1_LO,
        HNAP_REG_RX_DESC1_HI };
    for (unsigned k = 0; k < sizeof regs / sizeof regs[0]; k++) sim_log("REG %d %03x %08x", inst, regs[k], pl_rd(d, regs[k]));
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= 0x13Cu; a += 4)   /* C3.20: bis 0x13C (CNT_VIT_QMAX entfallen, liest 0) */ sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    for (uint32_t a = HNAP_REG_CNT_SW_TREFFER; a <= HNAP_REG_CNT_VERLOREN_DEKODER; a += 4)
        sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    /* C2: CNT_TON, CNT_HARQ_KOMB, UE_TON, NG_TON, NG_HARQ (der Kern von ng/tb/c2 ist immer der Stand C2) */
    {
        static const uint32_t c2r[] = { HNAP_REG_CNT_TON, HNAP_REG_CNT_HARQ_KOMB, HNAP_REG_UE_TON, HNAP_REG_NG_TON,
                                        HNAP_REG_NG_HARQ };
        for (unsigned k = 0; k < sizeof c2r / sizeof c2r[0]; k++) sim_log("REG %d %03x %08x", inst, c2r[k], pl_rd(d, c2r[k]));
    }
    /* C3: Register 0x084, SYNC_CFO_ROH, NG_SYNC, SYNC_ST, CNT_SYNC_FREI … CNT_SYNC_S1FEHL (der Kern ist der Stand C3) */
    {
        static const uint32_t c3r[] = { HNAP_REG_UE_RA, HNAP_REG_SYNC_CFO_ROH, HNAP_REG_NG_SYNC, HNAP_REG_SYNC_ST,
                                        HNAP_REG_CNT_SYNC_FREI, HNAP_REG_CNT_SYNC_ABGEL, HNAP_REG_CNT_SYNC_VERLUST,
                                        HNAP_REG_CNT_SYNC_DET, HNAP_REG_CNT_SYNC_S1FEHL,
                                        HNAP_REG_SYNC_THR };   /* C3-Nachtrag: gesetzte Schwelle am Laufende */
        for (unsigned k = 0; k < sizeof c3r / sizeof c3r[0]; k++) sim_log("REG %d %03x %08x", inst, c3r[k], pl_rd(d, c3r[k]));
    }
    const int ton = inst ? pl_ngue_ton(UE) : pl_ngbs_ton(BS);
    const pl_cfg *cf = inst ? &UE->cfg : &BS->cfg;
    const uint16_t *taf = cf->c3 ? (C3.ra_alt ? pl_symtab_ng3() : pl_symtab_ng4()) : (ton ? pl_symtab_ng3() : pl_symtab_ng2());
    sim_log("SYMTAB %d diff=%d tafel=%s", inst, pl_symtab_check_tafel(d, taf, 0),
            cf->c3 ? (C3.ra_alt ? "ng3" : "ng4") : (ton ? "ng3" : "ng2"));
}

/* mehrzeilige Ausgabe einer Funktion mit FILE * in die Mitschrift */
static void zeilen_log(const char *art, int inst, int bs)
{
    char *buf = NULL;
    size_t n = 0;
    FILE *o = open_memstream(&buf, &n);
    if (!o) return;
    if (bs) pl_ngbs_abschluss(BS, o);
    else pl_ngue_abschluss(UE, o);
    fclose(o);
    for (char *z = strtok(buf, "\n"); z; z = strtok(NULL, "\n")) sim_log("%s %d %s", art, inst, z);
    free(buf);
}

void glue_sw_main(int inst)
{
    pl_dev *d = pl_open(inst ? "sim1" : "sim0");
    if (inst == 0) BS->dev = d;
    else UE->dev = d;
    /* vor dem Start: Tafel der PL (ROM-Vorgabe symtab_ng1 des Kerns) gegen symtab_ng2 */
    sim_log("SYMTAB0 %d diff=%d", inst, pl_symtab_check_tafel(d, (inst ? UE->cfg.c3 : BS->cfg.c3) ?
            (C3.ra_alt ? pl_symtab_ng3() : pl_symtab_ng4()) : pl_symtab_ng2(), 0));
    int rc = inst ? pl_ngue_start(UE) : pl_ngbs_start(BS);
    sim_log("SWSTART %d %s %d", inst, inst ? "ue" : "bs", rc);
    if (rc < 0) { sim_request_stop("start"); return; }
    while (!g_stop) {
        int r = pl_wait_irq(d, 1);                     /* 1 ms: fällige Aktionen des Ablaufplans zeitnah ausführen */
        plan_exec(inst, d);
#if HNAP_NG_MAC
        if (G.scen == SC_MAC && neustart_soll[inst] >= 0) { mac_neustart(inst, d); continue; }
#endif
        if (r > 0) {
            uint32_t st = pl_rd(d, HNAP_REG_IRQ_STATUS);
            if (inst == 0) pl_ngbs_irq(BS, st);
            else pl_ngue_irq(UE, st);
        }
#if HNAP_NG_MAC
        if (G.scen == SC_MAC) verkehr_takt(inst);
#endif
    }
    final_dump(d, inst);
    char z[4096];
    if (inst == 0) {
        pl_ngbs_zeile(BS, z, sizeof z);                /* Zeile von hnap_ng über den ganzen Lauf (merk = Start) */
        sim_log("C1ZEILE 0 %s", z);
        zeilen_log("C1ABSCHLUSS", 0, 1);
        stat_log(0, &BS->c1, &BS->st);
        c2stat_log(0, &BS->c2, pl_ngbs_harq(BS), pl_ngbs_ton(BS));
    } else {
        pl_ngue_zeile(UE, z, sizeof z);
        sim_log("C1ZEILE 1 %s", z);
        zeilen_log("C1ABSCHLUSS", 1, 0);
        stat_log(1, &UE->c1, &UE->st);
        c2stat_log(1, &UE->c2, pl_ngue_harq(UE), pl_ngue_ton(UE));
    }
    /* C3: Zeilen über den ganzen Lauf (Merkstand vom Start) und Zähler der Andockschicht (Kopf) */
    if (inst == 0) pl_ngbs_c3_zeilen(BS, z, sizeof z);
    else pl_ngue_c3_zeilen(UE, z, sizeof z);
    for (char *t = strtok(z, "\n"); t; t = strtok(NULL, "\n")) sim_log("C3ZEILE %d %s", inst, t);
    c3stat_log(inst, inst ? &UE->c3 : &BS->c3, inst ? UE->cfg.c3 : BS->cfg.c3, C3.ra_alt);   /* C3.20: pl_cfg.ra_alt entfällt */
    z[0] = 0;                                                 /* C4.16: Zeilen "[BS] C4 …" / "[UE] C4 …" (leer ohne c4) */
    if (inst == 0) pl_ngbs_c4_zeilen(BS, z, sizeof z);
    else pl_ngue_c4_zeilen(UE, z, sizeof z);
    for (char *t = strtok(z, "\n"); t; t = strtok(NULL, "\n")) sim_log("C4ZEILE %d %s", inst, t);
#if HNAP_NG_MAC
    if (G.scen == SC_MAC) {                            /* Sekundenzeile des MAC-Wegs über den Lauf (seit dem letzten Start) */
        if (inst == 0) pl_ngbs_mac_zeile(BS, z, sizeof z);
        else pl_ngue_mac_zeile(UE, z, sizeof z);
        sim_log("MACZEILE %d %s", inst, z);
    }
#endif
}

/* ------------------------------------------------------------------ BS-Symboltakt */
void glue_bs_symbol(long k, int sym)
{
    long p = sim_bs_p();
    if (p == 0) sim_log("PLAN0 %ld %d", k, sym);            /* erstes Sendesymbol der BS: muss (0, 0) sein */
    for (int i = 0; i < n_plan; i++) {
        plan_t *e = &PLAN[i];
        if (e->faellig || e->p > p) continue;
        e->faellig = 1;
        if (e->wer == 'M') {
            e->fertig = 1;
            plan_m(e);
            sim_log("PLAN %ld M %s %s %s %s %s bs_p=%ld", e->p, e->akt, e->a[0], e->a[1], e->a[2], e->a[3], p);
        }
    }
    if (p >= (long)G.max_sf * 64) g_stop = 1;
    if (g_stop) sim_request_stop("ende");
}

void glue_final(void)
{
    for (int i = 0; i < n_plan; i++)
        if (!PLAN[i].fertig) sim_log("PLANOFFEN %ld %c %s", PLAN[i].p, PLAN[i].wer, PLAN[i].akt);
#if HNAP_NG_MAC
    if (G.scen == SC_MAC) {
        /* Rahmenbuch: ganz gesendet bis TICK_GRENZE Ticks vor dem Laufende -> muss angekommen sein (c2_tap.c) */
        c1t_erg e[C1T_FLUESSE];
        const uint64_t grenze = (n_tick >= TICK_GRENZE + 1u) ? tick_t[(n_tick - TICK_GRENZE - 1u) % TICK_RING] : 0u;
        c1t_auswerten(grenze, e);
        for (int f = 0; f < C1T_FLUESSE; f++)
            sim_log("TAPERG %s gegeben=%llu abgewiesen=%llu verworfen=%llu ganz=%llu angekommen=%llu fehlt=%llu unterwegs=%llu "
                    "schlange=%llu doppelt=%llu reihenfolge=%llu inhalt=%llu fremd=%llu unzulaessig=%llu bytes=%llu grenze=%llu "
                    "blk_zugestellt=%llu blk_abgebrochen=%llu",
                    f == C1T_DL ? "dl" : "ul", (unsigned long long)e[f].gegeben, (unsigned long long)e[f].abgewiesen,
                    (unsigned long long)e[f].verworfen, (unsigned long long)e[f].ganz, (unsigned long long)e[f].angekommen,
                    (unsigned long long)e[f].fehlt, (unsigned long long)e[f].unterwegs, (unsigned long long)e[f].schlange,
                    (unsigned long long)e[f].doppelt, (unsigned long long)e[f].reihenfolge, (unsigned long long)e[f].inhalt,
                    (unsigned long long)e[f].fremd, (unsigned long long)e[f].unzulaessig, (unsigned long long)e[f].bytes,
                    (unsigned long long)grenze, (unsigned long long)e[f].blk_zugestellt,
                    (unsigned long long)e[f].blk_abgebrochen);
        if (c1t_erster_fehler()[0]) sim_log("TAPFEHL %s", c1t_erster_fehler());
        if (BSMAC) {
            ngm_bs_stat s;
            uint64_t ok = 0, fa = 0;
            ngm_bs_statistik(BSMAC, &s);
            for (unsigned k = 0; k < NGM_STUFEN; k++) { ok += s.ul_ok[k]; fa += s.ul_falsch[k]; }
            sim_log("MACSTAT 0 ticks=%llu plaene_verworfen=%llu nutzer=%u anmeldungen=%llu ra_ein=%llu ra_anlauf=%llu "
                    "ra_verworfen=%llu ul_ok=%llu ul_falsch=%llu ul_ohne_signal=%llu ul_verloren=%llu ul_unerwartet=%llu "
                    "ul_fremd=%llu inaktiv_entfernt=%llu abmeldungen=%llu worte_dl=%llu worte_ul=%llu worte_ku=%llu "
                    "worte_anmeld=%llu ta_befehle=%llu rahmen_ul_ok=%llu rahmen_ul_verworfen=%llu rahmen_dl_ein=%llu "
                    "rahmen_dl_abgewiesen=%llu zuteilung_ohne_schlitz=%llu rach_timing=%d",
                    (unsigned long long)s.ticks, (unsigned long long)s.plaene_verworfen, s.nutzer,
                    (unsigned long long)s.anmeldungen, (unsigned long long)s.ra_ein, (unsigned long long)s.ra_anlauf,
                    (unsigned long long)s.ra_verworfen, (unsigned long long)ok, (unsigned long long)fa,
                    (unsigned long long)s.ul_ohne_signal, (unsigned long long)s.ul_verloren,
                    (unsigned long long)s.ul_unerwartet, (unsigned long long)s.ul_fremd,
                    (unsigned long long)s.inaktiv_entfernt, (unsigned long long)s.abmeldungen,
                    (unsigned long long)s.worte_dl, (unsigned long long)s.worte_ul, (unsigned long long)s.worte_ku,
                    (unsigned long long)s.worte_anmeld, (unsigned long long)s.ta_befehle,
                    (unsigned long long)s.rahmen_ul_ok, (unsigned long long)s.rahmen_ul_verworfen,
                    (unsigned long long)s.rahmen_dl_ein, (unsigned long long)s.rahmen_dl_abgewiesen,
                    (unsigned long long)s.zuteilung_ohne_schlitz, BS ? BS->st.ra_timing_last : -1);
            /* C2: Zähler der MAC ab C2 (ngm_phy.h) */
            sim_log("MACSTAT 0 ton_pakete=%llu ton_ungueltig=%llu ton_spaet=%llu dl_neu=%llu dl_wdh=%llu dl_quittiert=%llu "
                    "dl_abgebrochen=%llu dl_ohne_nachweis=%llu dl_erst_ok=%llu dl_erst_falsch=%llu dl_worte_verfehlt=%llu "
                    "ul_neu=%llu ul_wdh=%llu ul_zugestellt=%llu ul_abgebrochen=%llu ul_erst_ok=%llu ul_erst_falsch=%llu "
                    "ul_kein_paket=%llu ul_neuanfang=%llu", U(s.ton_pakete), U(s.ton_ungueltig), U(s.ton_spaet), U(s.dl_neu),
                    U(s.dl_wdh), U(s.dl_quittiert), U(s.dl_abgebrochen), U(s.dl_ohne_nachweis), U(s.dl_erst_ok),
                    U(s.dl_erst_falsch), U(s.dl_worte_verfehlt), U(s.ul_neu), U(s.ul_wdh), U(s.ul_zugestellt),
                    U(s.ul_abgebrochen), U(s.ul_erst_ok), U(s.ul_erst_falsch), U(s.ul_kein_paket), U(s.ul_neuanfang));
            sim_log("MACSTAT 0 sr_erkannt=%llu sr_zuteilungen=%llu qart_wechsel=%llu qart_wechsel_fertig=%llu "
                    "qart_auffrischung=%llu worte_kt=%llu worte_wdh=%llu rv_idx0=%llu rv_idx1=%llu rv_idx2=%llu rv_idx3=%llu "
                    "seg_ul_doppelt=%llu seg_ul_abgelegt=%llu ul_umordnen_frist=%llu art_e=%u art_b=%u art_f=%u art_aus=%u "
                    "dl_offen=%u ul_offen=%u ton_pegel_verworfen=%llu harq_plaetze_max=%u harq_voll=%llu", U(s.sr_erkannt),
                    U(s.sr_zuteilungen), U(s.qart_wechsel), U(s.qart_wechsel_fertig), U(s.qart_auffrischung), U(s.worte_kt),
                    U(s.worte_wdh), U(s.rv_idx[0]), U(s.rv_idx[1]), U(s.rv_idx[2]), U(s.rv_idx[3]), U(s.seg_ul_doppelt),
                    U(s.seg_ul_abgelegt), U(s.ul_umordnen_frist), s.nutzer_art[0], s.nutzer_art[1], s.nutzer_art[2],
                    s.nutzer_art[3], s.dl_offen, s.ul_offen, U(s.ton_pegel_verworfen), s.harq_plaetze_max, U(s.harq_voll));
            /* C3: Zähler der MAC ab C3 (ngm_phy.h; die Anfragen zählen in ra_ein, ra_anlauf, ra_verworfen, ra_kein_platz,
             * ra_doppelt mit) */
            sim_log("MACSTAT 0 sb_gesendet=%llu sb_zu=%llu ra_crc=%llu ra_fremd=%llu ra_doppelt=%llu ra_kein_platz=%llu "
                    "anmeld_frist=%llu abfragen_erst=%llu abfragen_frei=%llu ul_leer_frist=%llu ul_leer_abbruch=%llu "
                    "worte_gemischt_hoch=%llu", U(s.sb_gesendet), U(s.sb_zu), U(s.ra_crc), U(s.ra_fremd), U(s.ra_doppelt),
                    U(s.ra_kein_platz), U(s.anmeld_frist), U(s.abfragen_erst), U(s.abfragen_frei), U(s.ul_leer_frist),
                    U(s.ul_leer_abbruch), U(s.worte_gemischt_hoch));
            sim_log("MACSTAT 0 ra_leise=%llu", U(s.ra_leise));                        /* C4m */
        }
        if (UEMAC) {
            ngm_ue_stat s;
            ngm_ue_statistik(UEMAC, &s);
            sim_log("MACSTAT 1 steuer=%llu treffer_ek=%llu treffer_rund=%llu treffer_anmeld=%llu worte_dl=%llu worte_ul=%llu "
                    "ul_bloecke=%llu dl_ok=%llu dl_falsch=%llu dl_fremd=%llu dl_verloren=%llu ra_gesendet=%llu anmeldungen=%llu "
                    "anmeldung_verloren=%llu nachfuehrungen=%llu kg_meldungen=%llu rahmen_dl_ok=%llu rahmen_dl_verworfen=%llu "
                    "rahmen_ul_ein=%llu rahmen_ul_abgewiesen=%llu sendungen_verworfen=%llu se_fehler=%llu",
                    (unsigned long long)s.steuer, (unsigned long long)s.treffer_ek, (unsigned long long)s.treffer_rund,
                    (unsigned long long)s.treffer_anmeld, (unsigned long long)s.worte_dl, (unsigned long long)s.worte_ul,
                    (unsigned long long)s.ul_bloecke, (unsigned long long)s.dl_ok, (unsigned long long)s.dl_falsch,
                    (unsigned long long)s.dl_fremd, (unsigned long long)s.dl_verloren, (unsigned long long)s.ra_gesendet,
                    (unsigned long long)s.anmeldungen, (unsigned long long)s.anmeldung_verloren,
                    (unsigned long long)s.nachfuehrungen, (unsigned long long)s.kg_meldungen,
                    (unsigned long long)s.rahmen_dl_ok, (unsigned long long)s.rahmen_dl_verworfen,
                    (unsigned long long)s.rahmen_ul_ein, (unsigned long long)s.rahmen_ul_abgewiesen,
                    (unsigned long long)s.sendungen_verworfen, (unsigned long long)s.se_fehler);
            /* C2: Zähler der MAC ab C2 (ngm_phy.h) */
            sim_log("MACSTAT 1 ul_neu=%llu ul_wdh=%llu ul_stufe_abweichung=%llu ul_worte_ueberdeckt=%llu dl_doppelt=%llu "
                    "dl_ohne_wort=%llu dl_nie_richtig=%llu dl_w5_abweichung=%llu sr_gesetzt=%llu konfig=%llu seg_dl_doppelt=%llu "
                    "seg_dl_abgelegt=%llu dl_umordnen_frist=%llu", U(s.ul_neu), U(s.ul_wdh), U(s.ul_stufe_abweichung),
                    U(s.ul_worte_ueberdeckt), U(s.dl_doppelt), U(s.dl_ohne_wort), U(s.dl_nie_richtig), U(s.dl_w5_abweichung),
                    U(s.sr_gesetzt), U(s.konfig), U(s.seg_dl_doppelt), U(s.seg_dl_abgelegt), U(s.dl_umordnen_frist));
            /* C3: Zähler der MAC ab C3 (ngm_phy.h) */
            sim_log("MACSTAT 1 sb_gelesen=%llu sb_falsch=%llu sb_verloren=%llu ra_serien=%llu ra_gesperrt=%llu zellwechsel=%llu",
                    U(s.sb_gelesen), U(s.sb_falsch), U(s.sb_verloren), U(s.ra_serien), U(s.ra_gesperrt), U(s.zellwechsel));
            sim_log("MACSTAT 1 ra_leise=%llu", U(s.ra_leise));                        /* C4m */
        }
    }
#endif
}
