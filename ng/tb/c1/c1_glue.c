/* c1_glue.c - C-Seite des Prüfstands C1 (ng/tb/c1, Arbeitspaket C1.10, abgeleitet von ng/tb/m2/m2_glue.c): startet hnap_ng im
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

#include "c1_sim.h"
#include "phy_pl.h"

#ifndef HNAP_NG_MAC
#define HNAP_NG_MAC 0
#endif
#if HNAP_NG_MAC
#include "c1_tap.h"
#include "ngm_phy.h"
#endif

static glue_cfg G;
static int g_stop;
static pl_ngbs *BS;
static pl_ngue *UE;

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
static uint64_t tick_t[8];                  /* Takte der letzten Ticks der BS (Grenze des Rahmenbuchs) */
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
    (void)arg; (void)b;
    int k[3];
    for (unsigned i = 0; i < 3; i++) k[i] = p->sw[i].gueltig ? (int)p->sw[i].kand : -1;
    sim_log("BSPLAN %u %d %d %05x %d %05x %d %05x %04x %04x %04x %04x %08x %08x %08x %08x %u %u %u %u", p->sfz, commit,
            k[0], p->sw[0].nutz, k[1], p->sw[1].nutz, k[2], p->sw[2].nutz, p->rx_desc[0], p->rx_desc[1], p->rx_desc[2],
            p->rx_desc[3], p->dl[0].gueltig ? p->dl[0].z : 0u, p->dl[1].gueltig ? p->dl[1].z : 0u,
            p->dl[2].gueltig ? p->dl[2].z : 0u, p->dl[3].gueltig ? p->dl[3].z : 0u, p->dl[0].gueltig ? p->dl[0].len : 0u,
            p->dl[1].gueltig ? p->dl[1].len : 0u, p->dl[2].gueltig ? p->dl[2].len : 0u, p->dl[3].gueltig ? p->dl[3].len : 0u);
#if HNAP_NG_MAC
    if (G.scen == SC_MAC) {
        tick_t[n_tick % 8u] = sim_cycle();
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
    return ngm_ue_neu(&c);
}

static void mac_aufbau(const pl_cfg *cb, const pl_cfg *cu, const pl_c1_muster *mb, const pl_c1_muster *mu)
{
    if (G.plan[0]) plan_lies(G.plan);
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
    CB = *cb;
    CU = *cu;
    MB = *mb;
    MU = *mu;
    MB.art = PL_C1_AUS;                                       /* ohne --muster: neue MAC */
    MU.art = PL_C1_AUS;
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
    UE->haken_steuer = ue_haken_steuer;
    UE->haken_rx = ue_haken_rx;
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
        rc = pl_ngbs_start(BS);
    } else {
        ngm_ue_frei(UEMAC);
        UEMAC = mac_ue_neu();
        gruss_ek = 0;
        UE = pl_ngue_neu(d, &CU, &MU, UEMAC);
        UE->haken_steuer = ue_haken_steuer;
        UE->haken_rx = ue_haken_rx;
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
    BS = pl_ngbs_neu(NULL, &cb, &mb, NULL);
    UE = pl_ngue_neu(NULL, &cu, &mu, NULL);
    BS->haken_plan = bs_haken_plan;
    BS->haken_rx = bs_haken_rx;
    UE->haken_steuer = ue_haken_steuer;
    UE->haken_rx = ue_haken_rx;
    sim_log("GLUE scen=%d muster=%d stufe=%d al=%d kand=%d ue_al=%d ue_kand=%d ek=%04x ta=%d ng_cfg=%03x sched_sym=%u ptt=%08x "
            "rx_off=%d ul_off=%d tbs=%u symtab_ng2=%d ng2_abw=%d", G.scen, G.muster, G.stufe, G.al, G.kand, G.ue_al, G.ue_kand,
            G.ek, G.ta, (unsigned)cb.ng_cfg, cb.sched_sym, (unsigned)cb.ptt, G.rx_off, G.ul_off,
            pl_ng_tbs_bytes((unsigned)G.stufe), pl_symtab_ng2() != NULL, pl_symtab_ng2_pruefen());
    if (G.plan[0]) plan_lies(G.plan);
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

static void final_dump(pl_dev *d, int inst)
{
    static const uint32_t regs[] = { HNAP_REG_VERSION, HNAP_REG_FEATURES, HNAP_REG_STATUS, HNAP_REG_ERR_STATUS,
        HNAP_REG_COMMIT_STATUS, HNAP_REG_TIMING_ADVANCE, HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_PTT, HNAP_REG_SCHED,
        HNAP_REG_NG_CFG, HNAP_REG_ROLE, HNAP_REG_CTRL, HNAP_REG_UE_DLCTRL, HNAP_REG_NG_UE_ID, HNAP_REG_NG_KTX, HNAP_REG_NG_KTX_ST,
        HNAP_REG_SW_TAB0, HNAP_REG_SW_TAB1, HNAP_REG_RX_DESC0_LO, HNAP_REG_RX_DESC0_HI, HNAP_REG_RX_DESC1_LO,
        HNAP_REG_RX_DESC1_HI };
    for (unsigned k = 0; k < sizeof regs / sizeof regs[0]; k++) sim_log("REG %d %03x %08x", inst, regs[k], pl_rd(d, regs[k]));
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= HNAP_REG_CNT_VIT_QMAX; a += 4) sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    for (uint32_t a = HNAP_REG_CNT_SW_TREFFER; a <= HNAP_REG_CNT_VERLOREN_DEKODER; a += 4)
        sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    sim_log("SYMTAB %d diff=%d", inst, pl_symtab_check_tafel(d, pl_symtab_ng2(), 0));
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
    sim_log("SYMTAB0 %d diff=%d", inst, pl_symtab_check_tafel(d, pl_symtab_ng2(), 0));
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
    } else {
        pl_ngue_zeile(UE, z, sizeof z);
        sim_log("C1ZEILE 1 %s", z);
        zeilen_log("C1ABSCHLUSS", 1, 0);
        stat_log(1, &UE->c1, &UE->st);
    }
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
        /* Rahmenbuch: ganz gesendet bis 4 Ticks vor dem Laufende -> muss angekommen sein (c1_tap.c) */
        c1t_erg e[C1T_FLUESSE];
        const uint64_t grenze = (n_tick >= 5u) ? tick_t[(n_tick - 5u) % 8u] : 0u;
        c1t_auswerten(grenze, e);
        for (int f = 0; f < C1T_FLUESSE; f++)
            sim_log("TAPERG %s gegeben=%llu abgewiesen=%llu verworfen=%llu ganz=%llu angekommen=%llu fehlt=%llu unterwegs=%llu "
                    "schlange=%llu doppelt=%llu reihenfolge=%llu inhalt=%llu fremd=%llu unzulaessig=%llu bytes=%llu grenze=%llu",
                    f == C1T_DL ? "dl" : "ul", (unsigned long long)e[f].gegeben, (unsigned long long)e[f].abgewiesen,
                    (unsigned long long)e[f].verworfen, (unsigned long long)e[f].ganz, (unsigned long long)e[f].angekommen,
                    (unsigned long long)e[f].fehlt, (unsigned long long)e[f].unterwegs, (unsigned long long)e[f].schlange,
                    (unsigned long long)e[f].doppelt, (unsigned long long)e[f].reihenfolge, (unsigned long long)e[f].inhalt,
                    (unsigned long long)e[f].fremd, (unsigned long long)e[f].unzulaessig, (unsigned long long)e[f].bytes,
                    (unsigned long long)grenze);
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
        }
    }
#endif
}
