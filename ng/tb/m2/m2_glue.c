/* m2_glue.c - C-Seite des Prüfstands M2 (abgeleitet von ng/tb/m1/m1_glue.c): startet die PS-Software (fpga_ng/sw) als
 * Koroutine je Kern und steuert die Szenarien. Bewertet wird hier nichts: alles Beobachtete geht in die Mitschrift
 * (sim_log), run_m2.py prüft.
 *
 * Neu gegenüber m1_glue.c: der Ablaufplan (Datei plan=, je Zeile "K SYM WER AKTION ARGUMENTE"; ausgeführt, sobald die
 * BS ihr Sendesymbol (K, SYM) beginnt - WER = B/U in der Koroutine der jeweiligen Software, spätestens rund 4 Symbole
 * später (Warteschleife 1 ms), WER = M sofort):
 *   B dlidx I        MAC der BS: DL-Index des Nutzers 2 (wirkt im nächsten Scheduler-Lauf, also für den Unterrahmen
 *                    nach dem nächsten SF_TICK)
 *   B ulidx I        MAC der BS: UL-Index des Nutzers 2 und sofort USERTAB (pl_bs_sync_usertab)
 *   U dlidx I        MAC des UE: DL-Index und sofort UE_ID.stufe_dl (phy_ue_set_mcs_dl)
 *   U ulidx I        MAC des UE: UL-Index (wirkt im nächsten Scheduler-Lauf des UE)
 *   B|U wr A V       Registerzugriff an der Software vorbei (USERTAB, UE_ID, NG_CFG, CTX_CMD, CTRL ...), hex
 *   B|U verkehr N L  je Unterrahmen N Rahmen zu L Byte an den Nutzer 2 bzw. an die BS (Vorgabe 1 × 60 wie ng/tb/m1)
 *   B rundruf N L    je Unterrahmen N Rahmen zu L Byte an alle (Broadcast-Schlitze, MAC-Index 0)
 *   B setmcs dl|ul I der echte Stufenwechsel der MAC (mac_bs_set_mcs: Nachricht an das UE, Quittung)
 *   M kanal R E G F  Kanal der Richtung R (0 DL, 1 UL): Es/N0 E dB (>= 100: ohne Rauschen), Pegel G dB, Ablage F Hz
 *   M aus R 0|1      Richtung stumm
 *   M pause I N      N Abtaststrobes der Instanz I aussetzen
 *   M stau I 0|1     Paketstrom 0xA6 der Instanz I vor der RXQ anhalten
 *   M stau I 2|3     Arbiter-Probe (einmalig): 0xA6 anhalten, bis ein altes Paket läuft (2: das NG-Wort wartet auf
 *                    dessen Ende) bzw. bis zum DLCTRL-Ergebnis (3: das DLCTRL-Paket trifft in das laufende NG-Paket)
 *   B|U tap N A B [P]  Systemprobe: je Unterrahmen (mit P: je P-tem) N Rahmen mit Längen A ... B Byte (18 ... 1514) an den
 *                    Nutzer 2 bzw. an die BS; jeder Rahmen trägt Richtung, laufende Nummer und eine daraus berechnete
 *                    Bytefolge. Die MAC (mit MAC_ENABLE_TAP_DEV wie im Programm hnap_pl) liefert empfangene Rahmen an
 *                    tap_send (m2_tap.c), dort wird Byte für Byte verglichen: Zeilen TAPTX (übergeben) und TAPRX
 *                    (abgeliefert, mit Nummer, Länge und Ergebnis des Vergleichs)
 *   U reqmcs dl|ul I Stufenanfrage des UE wie "hnap_pl -m/-u" (mac_ue_req_mcs_change mit dem Index I)
 *   M schwund R F A1 AM1 PM1 AM2 PM2   periodische komplexe Verstärkung der Richtung R mit F Hz (m2_sim.h), F = 0: aus
 *   B|U neustart P   Neustart der Software dieser Seite ohne neuen Hochlauf, der Kern läuft weiter (Funkversuch M2
 *                    Befund 1): wie das Ende von hnap_pl CTRL = CTRL & rf_enable (Sender, Zeitbasis, Empfänger aus),
 *                    P Mikrosekunden Pause, dann neue MAC (mac_*_init) und neue Andockschicht (pl_*_create, pl_*_start)
 *                    wie ein neuer Programmstart; die alten Objekte bleiben liegen (wie beim Prozessende nicht
 *                    freigegeben). Zeilen SWSTOP und SWSTART.
 *   U ackverlust N   beim nächsten Wechsel der DL-Stufe des UE (Nachricht dl_mcs_info) den UL N Unterrahmen stumm
 *                    schalten: die Quittung geht verloren (Lauf rf_c/rf_d, Rückfallregel)
 * Rahmen der BS (Aktionen verkehr, tap) gehen an den Nutzer, als der das UE gerade angemeldet ist (nach einem Neustart
 * des UE eine neue Nummer), sonst an Nutzer 2.
 * Die Stufen der MAC sind Indizes der Index-Tafel (fpga_ng/sw/pl_tbs.c: 0 -> Stufe 2, 1 -> 0, 2 -> 1, n -> n).
 *
 * MUSTER  BS: pl_bs mit cfg.ng_muster = Stufe - genau das, was "hnap_pl -r bs --ng-muster STUFE" einstellt
 *             (hnap_pl_main.c: cfg.ng_muster, ohne TAP); der RA-Empfang und die MAC laufen dabei mit.
 *         UE: pl_ue mit der unveränderten MAC ("hnap_pl -r ue"): Sync, DLCTRL, Sync-Info, RA in jedem Rahmen (die
 *             Anmeldung kommt nie zustande, weil das UE in M1 keine DL-Daten dekodiert). Daneben n_cap Aufnahmen mit
 *             hnap_iqcap (fpga_ng/sw/tools/hnap_tools.c, wie das Werkzeug iqcap) im Textformat von iqcap nach
 *             <out>.iqcap.txt.
 * UL      BS und UE mit der unveränderten MAC ohne Prüfmuster. Sobald die BS den Nutzer aus dem RA-Burst angelegt
 *         und seinen Kontext gebunden hat, setzt der Prüfstand am UE die Anmeldung von Hand (is_associated, userid,
 *         timing_advance = Wert der BS) - Ersatz für den Associate-Response, den das UE in M1 nicht dekodieren kann.
 *         Danach erzeugt der Prüfstand Verkehr in beiden Richtungen; die MAC der BS teilt ULCTRL und UL-Schlitze zu,
 *         das UE sendet ULCTRL (alt) und UL-Schlitze (NG, Typ 11/12), die BS muss ULCTRL dekodieren und die
 *         NG-Symbole überspringen.
 */
#define _GNU_SOURCE
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "m2_sim.h"
#include "phy_pl.h"
#include "pl_event_loop.h"
#include "tools/hnap_tools.h"

static glue_cfg G;
static int g_stop;
static MacBS mbs;
static MacUE mue;
static pl_bs *BS;
static pl_ue *UE;
static pl_cfg G_cb, G_cu;                /* Konfiguration beider Seiten (auch für einen Neustart) */
static long neustart_soll[2] = { -1, -1 };    /* Pause des Neustarts in µs, -1 = keiner */
static long ack_n = -1, ack_bis = -1;    /* Aktion ackverlust: Unterrahmen stumm; UL stumm bis zu diesem K */
static int ue_dl_alt = -1;               /* zuletzt gesehener DL-Index des UE (Zeilen UEDL) */

/* Nutzer, an den die BS Rahmen schickt: der, als der das UE angemeldet ist (nach einem Neustart des UE eine neue
 * Nummer), sonst 2 - in allen Läufen ohne Neustart also immer 2 */
static int ziel_uid(void)
{
    if (mue && mue->is_associated && mue->userid >= 2 && mue->userid < MAX_USER) return mue->userid;
    return 2;
}
extern unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;

static int last_assoc = -1, last_users = -1;
static int hand_assoc_done;
static long traffic_ue_pend, traffic_bs_pend, traffic_ue_n, traffic_bs_n;
static uint32_t tr_state = 0x1234ABCDu;
static int caps_done;
static uint64_t next_cap_us;
static long verkehr_bs_n = 1, verkehr_bs_len = 60, verkehr_ue_n = 1, verkehr_ue_len = 60, rundruf_n = 0, rundruf_len = 60;
static long rundruf_pend, rundruf_cnt;

/* ------------------------------------------------------------------ Rahmen am TAP-Ersatz (Systemprobe) */
/* Richtung r: 0 = DL (BS -> UE), 1 = UL. Rahmen: Byte 0-5 Ziel 02:48:4E:47:<r>:02, 6-11 Quelle, 12-13 Länge,
 * 14-17 laufende Nummer (MSB zuerst), ab 18 eine Folge aus (Richtung, Nummer). Die ersten vier Bytes sind als Zahl
 * nie klein (MAC_TEST_DELAY der Referenz deutet sie als Unterrahmennummer, H/mac/mac_ue.c:152-155). */
#define TAP_MIN 18u
#define TAP_MAX 1514u
static long tap_n[2], tap_pend[2], tap_lmin[2] = { 60, 60 }, tap_lmax[2] = { 60, 60 }, tap_per[2] = { 1, 1 };
static uint32_t tap_seq[2], tap_lstate[2] = { 0x2545F491u, 0x9E3779B9u };
static unsigned long tap_tx_n[2], tap_rx_n[2], tap_rx_bad[2], tap_voll[2];

static void tap_fuelle(uint8_t *d, unsigned len, int r, uint32_t seq)
{
    static const uint8_t kopf[4] = { 0x02, 0x48, 0x4E, 0x47 };
    memcpy(d, kopf, 4);
    d[4] = (uint8_t)r; d[5] = 0x02;
    memcpy(d + 6, kopf, 4);
    d[10] = (uint8_t)(0x10 + r); d[11] = 0x01;
    d[12] = (uint8_t)(len >> 8); d[13] = (uint8_t)len;
    d[14] = (uint8_t)(seq >> 24); d[15] = (uint8_t)(seq >> 16); d[16] = (uint8_t)(seq >> 8); d[17] = (uint8_t)seq;
    uint32_t x = 0x9E3779B9u ^ (seq * 2654435761u) ^ (r ? 0x5BD1E995u : 0u);
    if (!x) x = 1;
    for (unsigned i = TAP_MIN; i < len; i++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        d[i] = (uint8_t)(x >> 11);
    }
}

/* Länge des nächsten Rahmens: jede achte die größte, jede achte die kleinste, sonst gleichverteilt dazwischen */
static unsigned tap_laenge(int r)
{
    uint32_t s = tap_seq[r];
    if ((s & 7u) == 3u) return (unsigned)tap_lmax[r];
    if ((s & 7u) == 6u) return (unsigned)tap_lmin[r];
    tap_lstate[r] ^= tap_lstate[r] << 13; tap_lstate[r] ^= tap_lstate[r] >> 17; tap_lstate[r] ^= tap_lstate[r] << 5;
    return (unsigned)(tap_lmin[r] + (long)(tap_lstate[r] % (uint32_t)(tap_lmax[r] - tap_lmin[r] + 1)));
}

/* fällige Rahmen der Richtung r an die MAC (in der Koroutine der sendenden Seite, vor deren Scheduler-Lauf) */
static void tap_sende(int r)
{
    while (tap_pend[r] > 0) {
        unsigned len = tap_laenge(r);
        MacDataFrame fr = dataframe_create(len);
        tap_fuelle(fr->data, len, r, tap_seq[r]);
        int z = ziel_uid();
        int ok = r ? mac_ue_add_txdata(mue, fr) : (mbs->UE[z] ? mac_bs_add_txdata(mbs, (uint8_t)z, fr) : 0);
        if (!ok) {                                   /* Warteschlange voll: später noch einmal, Nummer bleibt */
            dataframe_destroy(fr);
            tap_voll[r]++;
            if (tap_pend[r] > 64) tap_pend[r] = 64;
            break;
        }
        sim_log("TAPTX %d %u %u", r ? 1 : 0, tap_seq[r], len);
        tap_seq[r]++;
        tap_tx_n[r]++;
        tap_pend[r]--;
    }
}

/* von der MAC der Instanz inst abgeliefert (tap_send in m2_tap.c): Byte für Byte gegen den gesendeten Rahmen */
void glue_tap_rx(int inst, const uint8_t *b, unsigned len)
{
    static uint8_t soll[TAP_MAX];
    int r = inst ? 0 : 1;                            /* das UE (1) empfängt DL-Rahmen, die BS UL-Rahmen */
    if (len < TAP_MIN || len > TAP_MAX || b[0] != 0x02 || b[1] != 0x48 || b[2] != 0x4E || b[3] != 0x47) {
        sim_log("TAPRX %d - %u fremd", inst, len);   /* Rahmen der Aktionen verkehr/rundruf (ohne Nummer) */
        return;
    }
    uint32_t seq = (uint32_t)b[14] << 24 | (uint32_t)b[15] << 16 | (uint32_t)b[16] << 8 | b[17];
    tap_fuelle(soll, len, r, seq);
    int ok = b[4] == (uint8_t)r && (((unsigned)b[12] << 8) | b[13]) == len && memcmp(soll, b, len) == 0;
    tap_rx_n[r]++;
    if (!ok) tap_rx_bad[r]++;
    sim_log("TAPRX %d %u %u %d", inst, seq, len, ok);
}

/* ------------------------------------------------------------------ Ablaufplan */
#define PLAN_MAX 512
typedef struct {
    long p;                 /* K*64 + SYM */
    char wer, akt[24], a[4][32], rest[160];        /* rest: alle Argumente als Text (Aktionen mit mehr als vier) */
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
        {                                               /* Text hinter dem Aktionsnamen */
            const char *q = strstr(z, e->akt);
            snprintf(e->rest, sizeof e->rest, "%s", q ? q + strlen(e->akt) : "");
        }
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
    else if (!strcmp(e->akt, "schwund")) {
        double v[7] = { 0, 0, 0, 0, 0, 0, 0 };           /* R F A1 AM1 PM1 AM2 PM2 (a[] fasst vier, der Rest in rest) */
        sscanf(e->rest, "%lf %lf %lf %lf %lf %lf %lf", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6]);
        sim_schwund((int)v[0], v[1], v[2], v[3], v[4], v[5], v[6]);
    }
    else sim_log("PLANERR Aktion M %s", e->akt);
}

/* fällige Aktionen der Instanz in deren Koroutine ausführen */
static void plan_exec(int inst, pl_dev *d)
{
    for (int i = 0; i < n_plan; i++) {
        plan_t *e = &PLAN[i];
        if (!e->faellig || e->fertig || e->wer != (inst ? 'U' : 'B')) continue;
        e->fertig = 1;
        if (!strcmp(e->akt, "wr")) {
            pl_wr(d, (uint32_t)strtoul(e->a[0], NULL, 16), (uint32_t)strtoul(e->a[1], NULL, 16));
        } else if (!strcmp(e->akt, "verkehr")) {
            if (inst) { verkehr_ue_n = atol(e->a[0]); verkehr_ue_len = atol(e->a[1]); }
            else { verkehr_bs_n = atol(e->a[0]); verkehr_bs_len = atol(e->a[1]); }
        } else if (!strcmp(e->akt, "tap")) {
            int r = inst ? 1 : 0;
            long a = atol(e->a[1]), b = atol(e->a[2]);
            if (a < (long)TAP_MIN || b > (long)TAP_MAX || a > b) { sim_log("PLANERR tap %ld %ld", a, b); continue; }
            tap_n[r] = atol(e->a[0]); tap_lmin[r] = a; tap_lmax[r] = b;
            tap_per[r] = (e->na >= 4 && atol(e->a[3]) > 0) ? atol(e->a[3]) : 1;     /* nur jeden P-ten Unterrahmen */
            if (tap_n[r] == 0) tap_pend[r] = 0;
        } else if (inst && !strcmp(e->akt, "reqmcs")) {
            mac_ue_req_mcs_change(mue, (uint)atoi(e->a[1]), !strcmp(e->a[0], "ul") ? 1 : 0);   /* wie hnap_pl -m/-u */
        } else if (!strcmp(e->akt, "neustart")) {
            neustart_soll[inst] = atol(e->a[0]);                   /* ausgeführt in glue_sw_main */
        } else if (inst && !strcmp(e->akt, "ackverlust")) {
            ack_n = atol(e->a[0]);                                 /* scharf: beim nächsten DL-Wechsel (glue_sw_main) */
        } else if (!inst && !strcmp(e->akt, "rundruf")) {
            rundruf_n = atol(e->a[0]);
            rundruf_len = atol(e->a[1]);
        } else if (!inst && !strcmp(e->akt, "dlidx")) {
            if (mbs->UE[2]) mbs->UE[2]->dl_mcs = (uint8_t)atoi(e->a[0]);
        } else if (!inst && !strcmp(e->akt, "ulidx")) {
            if (mbs->UE[2]) { mbs->UE[2]->ul_mcs = (uint8_t)atoi(e->a[0]); pl_bs_sync_usertab(BS); }
        } else if (!inst && !strcmp(e->akt, "setmcs")) {
            if (mbs->UE[2]) mac_bs_set_mcs(mbs, 2, (uint)atoi(e->a[1]), !strcmp(e->a[0], "ul") ? UL : DL);
        } else if (inst && !strcmp(e->akt, "dlidx")) {
            mue->dl_mcs = (uint8_t)atoi(e->a[0]);
            phy_ue_set_mcs_dl(mue->phy, mue->dl_mcs);
        } else if (inst && !strcmp(e->akt, "ulidx")) {
            mue->ul_mcs = (uint8_t)atoi(e->a[0]);
        } else {
            sim_log("PLANERR Aktion %c %s", e->wer, e->akt);
            continue;
        }
        sim_log("PLAN %ld %c %s %s %s %s %s bs_p=%ld", e->p, e->wer, e->akt, e->a[0], e->a[1], e->a[2], e->a[3], sim_bs_p());
    }
}

static uint32_t tr_rnd(void)
{
    tr_state ^= tr_state << 13;
    tr_state ^= tr_state >> 17;
    tr_state ^= tr_state << 5;
    return tr_state;
}

int glue_stop(void) { return g_stop; }

static void log_users(void)
{
    if (!mbs) return;
    int n = 0;
    for (int u = 0; u < MAX_USER; u++) if (mbs->UE[u]) n++;
    if (n != last_users) {
        char b[256] = "";
        int p = 0;
        for (int u = 0; u < MAX_USER; u++)
            if (mbs->UE[u]) p += snprintf(b + p, sizeof b - (size_t)p, " %d:%u", u, mbs->UE[u]->timingadvance);
        sim_log("BSUSERS %ld %d%s", sim_bs_k(), n, b);
        last_users = n;
    }
}
static void log_assoc(void)
{
    if (!mue) return;
    if ((int)mue->is_associated != last_assoc) {
        last_assoc = mue->is_associated;
        sim_log("UEASSOC %ld %d %d %u", sim_bs_k(), mue->is_associated, mue->userid, mue->timing_advance);
    }
}

static void log_pkt(int inst, const pl_pkt *p)
{
    static char hex[2 * 4096 + 1];
    static const char *H = "0123456789abcdef";
    unsigned n = p->len > 4096 ? 4096 : p->len;
    for (unsigned i = 0; i < n; i++) { hex[2 * i] = H[p->b[i] >> 4]; hex[2 * i + 1] = H[p->b[i] & 15]; }
    hex[2 * n] = 0;
    sim_log("PKT %d %d %u %u %u %u %u %u %u %08x %08x %08x %08x %08x %s", inst, p->ng, p->type, p->userid, p->crc_ok,
            p->len, p->frame, p->sf, p->slot, p->w[0], p->w[1], p->w[2], p->w[3], p->w[4], n ? hex : "-");
}

/* ------------------------------------------------------------------ Haken der Andockschicht */
static void bs_pre_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg;
    long K = (long)((b->run_snap >> 20) & 0xFFFu) * 8 + (long)((b->run_snap >> 16) & 7u) + 1;
    sim_log("BSSCHED %ld %u %u %08x %llu", K, k_sf, b->muster_n, b->run_snap, (unsigned long long)b->st.commits);
    while (traffic_bs_pend > 0) {
        traffic_bs_pend--;
        int z = ziel_uid();
        if (mbs->UE[z]) {
            MacDataFrame fr = dataframe_create((uint)verkehr_bs_len);
            for (long i = 0; i < verkehr_bs_len; i++) fr->data[i] = (uint8_t)tr_rnd();
            if (!mac_bs_add_txdata(mbs, (uint8_t)z, fr)) { dataframe_destroy(fr); traffic_bs_pend = 0; }   /* Warteschlange voll */
            else traffic_bs_n++;
        }
    }
    tap_sende(0);
    while (rundruf_pend > 0) {
        rundruf_pend--;
        MacDataFrame fr = dataframe_create((uint)rundruf_len);
        for (long i = 0; i < rundruf_len; i++) fr->data[i] = (uint8_t)tr_rnd();
        if (!mac_bs_add_txdata(mbs, USER_BROADCAST, fr)) { dataframe_destroy(fr); rundruf_pend = 0; }
        else rundruf_cnt++;
    }
}
static void bs_post_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg;
    sim_log("BSSCHEDEND %u %d %u %llu %llu %llu", k_sf, b->run_ok, b->muster_n, (unsigned long long)b->st.commits,
            (unsigned long long)b->st.sched_late_skip, (unsigned long long)b->st.sched_late_abort);
}
static void bs_post_rx(void *arg, pl_bs *b, const pl_pkt *p)
{
    (void)arg; (void)b;
    log_pkt(0, p);
    log_users();
}
static void ue_pre_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg;
    uint32_t dlc = pl_rd(u->dev, HNAP_REG_UE_DLCTRL);
    sim_log("UESCHED %u %08x assoc=%d userid=%d ta=%u", sf, dlc, mue->is_associated, u->phy.userid, mue->timing_advance);
    while (traffic_ue_pend > 0) {
        traffic_ue_pend--;
        MacDataFrame fr = dataframe_create((uint)verkehr_ue_len);
        for (long i = 0; i < verkehr_ue_len; i++) fr->data[i] = (uint8_t)tr_rnd();
        if (!mac_ue_add_txdata(mue, fr)) { dataframe_destroy(fr); traffic_ue_pend = 0; }          /* Warteschlange voll */
        else traffic_ue_n++;
    }
    if (mue->is_associated) tap_sende(1);
}
static void ue_post_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg;
    sim_log("UESCHEDEND %u %d %08x %08x %llu", sf, u->run_ok, u->run_desc, u->run_ulctrl, (unsigned long long)u->st.commits);
}
static void ue_post_rx(void *arg, pl_ue *u, const pl_pkt *p)
{
    (void)arg; (void)u;
    log_pkt(1, p);
    log_assoc();
}

/* ------------------------------------------------------------------ Initialisierung */
/* neue MAC und Andockschicht der Seite (Programmstart bzw. Neustart; dev = NULL beim ersten Start) */
static void neu_bs(pl_dev *dev)
{
    mbs = mac_bs_init();
    BS = pl_bs_create(dev, mbs, &G_cb);
    mac_bs_set_phy_interface(mbs, pl_bs_phy(BS));
    BS->hook_pre_sched = bs_pre_sched;
    BS->hook_post_sched = bs_post_sched;
    BS->hook_post_rx = bs_post_rx;
}
static void neu_ue(pl_dev *dev)
{
    mue = mac_ue_init();
    UE = pl_ue_create(dev, mue, &G_cu);
    mac_ue_set_phy_interface(mue, pl_ue_phy(UE));
    UE->hook_pre_sched = ue_pre_sched;
    UE->hook_post_sched = ue_post_sched;
    UE->hook_post_rx = ue_post_rx;
}

void glue_init(const glue_cfg *c)
{
    G = *c;
    srand(1);                        /* rand() in lchan_calc_crc / rachuserid wie die Referenz */
    global_log_level = WARN;
    samplerate = 256000;             /* keine Referenz-PHY im Programm (wie ap50, Variante pp) */
    nfft = 64;
    cp_len = 4;
    pl_cfg cb, cu;
    pl_cfg_default(&cb);
    /* wie hnap_pl: beide Rollen bekommen beide Offsets (RX_OFFSET_SMP wirkt nur an der BS, UL_OFFSET_SMP nur am UE);
     * die Vorgabe der Software gilt für das Gerät (35), der Kern ohne Ratenwandler braucht 17 */
    sim_log("SWVORGABE ptt=%08x rx_off=%d ul_off=%d", (unsigned)cb.ptt, cb.rx_offset_smp, cb.ul_offset_smp);
    cb.rx_offset_smp = G.rx_off;
    cb.ul_offset_smp = G.ul_off;
    cb.ng_muster = (G.scen == SC_MUSTER) ? G.stufe : -1;      /* = hnap_pl --ng-muster STUFE */
    cb.ng_cfg = G.ng_cfg;                                     /* Betriebswert 0x302 = pl_ng_cfg_default() */
    if (G.rst_alt) cb.rst_beim_start = 0;                     /* Startfolge bis M2 (Läufe neu_*_alt) */
    cu = cb;
    cu.ng_muster = -1;
    cu.ta_korr = G.ta_korr;                                   /* = hnap_pl --ta-korr N */
    if (G.rueckfall >= 0) cu.dl_rueckfall = (unsigned)G.rueckfall;   /* sonst die Vorgabe der Software */
    if (G.schonfrist >= 0) cu.dl_schonfrist = (unsigned)G.schonfrist;
    if (G.ptt_tail >= 0) cu.ptt = 68u | ((uint32_t)G.ptt_tail << 12);   /* PTT.tail >= 34 mit G33 (einbau_m1.md §5) */
    G_cb = cb;
    G_cu = cu;
    neu_bs(NULL);
    neu_ue(NULL);
    sim_log("GLUE scen=%d stufe=%d ng_cfg=%03x bs_ptt=%08x ue_ptt=%08x rx_off=%d ul_off=%d index=%u tbs=%u hand=%d "
            "rst_beim_start=%d dl_schonfrist=%u anmeldung_verloren=%u", G.scen,
            G.stufe, (unsigned)cb.ng_cfg, (unsigned)cb.ptt, (unsigned)cu.ptt, G.rx_off, G.ul_off,
            pl_ng_index((unsigned)G.stufe), pl_ng_tbs_bytes((unsigned)G.stufe), G.hand, cb.rst_beim_start, cu.dl_schonfrist,
            cu.anmeldung_verloren);
    if (G.plan[0]) plan_lies(G.plan);
}

/* ------------------------------------------------------------------ Software je Instanz (Koroutine) */
static void status_ng(pl_dev *d, int inst);
static void final_dump(pl_dev *d, int inst)
{
    static const uint32_t regs[] = { HNAP_REG_VERSION, HNAP_REG_FEATURES, HNAP_REG_STATUS, HNAP_REG_ERR_STATUS,
        HNAP_REG_COMMIT_STATUS, HNAP_REG_UE_ID, HNAP_REG_TIMING_ADVANCE, HNAP_REG_UE_RACH, HNAP_REG_UE_SYNCINFO,
        HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_SYNC_T, HNAP_REG_LAT_LOOP, HNAP_REG_RATE_SHIFT, HNAP_REG_PTT,
        HNAP_REG_SCHED, HNAP_REG_NG_CFG, HNAP_REG_ROLE, HNAP_REG_CTRL };
    for (unsigned k = 0; k < sizeof regs / sizeof regs[0]; k++) sim_log("REG %d %03x %08x", inst, regs[k], pl_rd(d, regs[k]));
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= HNAP_REG_CNT_VIT_QMAX; a += 4) sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    for (unsigned u = 0; u < 16; u++) sim_log("USERTAB %d %u %08x", inst, u, pl_rd(d, HNAP_WIN_USERTAB_OFFSET + 4 * u));
    int ndiff = 0;
    ndiff = pl_symtab_check(d, 0);
    sim_log("SYMTAB %d diff=%d", inst, ndiff);
    status_ng(d, inst);
}

/* eine Aufnahme wie das Werkzeug iqcap (fpga_ng/sw/tools/iqcap.c): Ring einfrieren, 8192 Werte lesen, Textformat */
static void aufnahme(pl_dev *d)
{
    static int16_t ci[8192], cq[8192];
    uint16_t t0 = 0;
    char fn[600];
    int n = hnap_iqcap(d, 0, 1000, ci, cq, 8192, &t0);
    snprintf(fn, sizeof fn, "%s.iqcap.txt", G.out);
    FILE *o = fopen(fn, caps_done ? "a" : "w");
    if (!o) { sim_log("CAPERR %s", fn); return; }
    fprintf(o, "# t0=%u len=%d\n", t0, n);
    for (int k = 0; k < n; k++) fprintf(o, "%d %d\n", ci[k], cq[k]);
    fclose(o);
    sim_log("CAP %d t0=%u n=%d bs_k=%ld bs_sym=%d", caps_done, t0, n, sim_bs_k(), sim_bs_sym());
    caps_done++;
}

/* Statistik der Software über die Pakete 0xA6 (pl_stats_ng) */
static void plng(int inst, const pl_stats *s)
{
    for (unsigned k = 0; k < 16; k++)
        if (s->ng_pkt[k]) sim_log("PLNG %d %u %llu %llu", inst, k, (unsigned long long)s->ng_pkt[k], (unsigned long long)s->ng_crc_bad[k]);
    sim_log("PLNGSUM %d syn_bad=%llu durchl_sum=%llu durchl_max=%u tau_min=%d tau_max=%d snr_n=%llu snr_min=%.2f snr_max=%.2f "
            "snr_sum=%.3f cfo_sum=%.3f cfo_min=%.3f cfo_max=%.3f tau_sum=%lld bytes_ok=%llu",
            inst, (unsigned long long)s->ng_syn_bad, (unsigned long long)s->ng_durchl_sum, s->ng_durchl_max, s->ng_tau_min,
            s->ng_tau_max, (unsigned long long)s->ng_snr_n, s->ng_snr_n ? s->ng_snr_min : 0.0, s->ng_snr_n ? s->ng_snr_max : 0.0,
            s->ng_snr_sum, s->ng_cfo_sum, s->ng_cfo_min, s->ng_cfo_max, (long long)s->ng_tau_sum,
            (unsigned long long)s->ng_bytes_ok);
    /* die Ausgaben, die man am Gerät sieht: Zwischenzeile von hnap_pl (hier über den ganzen Lauf) und hnapctl status */
    pl_ng_merk mk;
    char z[512];
    memset(&mk, 0, sizeof mk);
    pl_stats_ng_zeile(s, &mk, inst ? "UE" : "BS", z, sizeof z);
    sim_log("NGZEILE %d %s", inst, z);
}

static void status_ng(pl_dev *d, int inst)
{
    char *buf = NULL;
    size_t n = 0;
    FILE *o = open_memstream(&buf, &n);
    if (!o) return;
    hnap_status_ng(d, o, 0);
    fclose(o);
    for (char *z = strtok(buf, "\n"); z; z = strtok(NULL, "\n")) sim_log("STATUSNG %d %s", inst, z);
    free(buf);
}

/* Neustart der Software einer Seite (Aktion neustart): Ende wie hnap_pl, Pause, Start wie ein neues Programm */
static void sw_neustart(int inst, pl_dev *d)
{
    long pause = neustart_soll[inst];
    neustart_soll[inst] = -1;
    sim_log("SWSTOP %d bs_k=%ld bs_sym=%d cnt_sync=%u ok=%u bad=%u afifo=%u", inst, sim_bs_k(), sim_bs_sym(),
            pl_rd(d, HNAP_REG_CNT_SYNC), pl_rd(d, HNAP_REG_CNT_CRC_OK_DATA), pl_rd(d, HNAP_REG_CNT_CRC_BAD_DATA),
            pl_rd(d, HNAP_REG_CNT_AFIFO_ERR));
    pl_wr(d, HNAP_REG_CTRL, pl_rd(d, HNAP_REG_CTRL) & HNAP_CTRL_RF_ENABLE_MASK);   /* = Ende von hnap_pl_main.c */
    pl_sleep_us(d, (uint32_t)pause);
    m2_tap_naechster(inst);
    if (inst == 0) { neu_bs(d); last_users = -1; }
    else { neu_ue(d); ue_dl_alt = -1; }
    int rc = inst ? pl_ue_start(UE) : pl_bs_start(BS);
    sim_log("SWSTART %d %s %d neu bs_k=%ld cnt_sync=%u", inst, inst ? "ue" : "bs", rc, sim_bs_k(), pl_rd(d, HNAP_REG_CNT_SYNC));
    if (rc < 0) sim_request_stop("neustart");
}

void glue_sw_main(int inst)
{
    pl_dev *d = pl_open(inst ? "sim1" : "sim0");
    if (inst == 0) BS->dev = d;
    else UE->dev = d;
    /* vor dem Start: steht in der PL schon die Tafel der Software (ROM-Vorgabe symtab_ng1 des Kerns)? */
    sim_log("SYMTAB0 %d diff=%d", inst, pl_symtab_check(d, 0));
    int rc = inst ? pl_ue_start(UE) : pl_bs_start(BS);
    sim_log("SWSTART %d %s %d", inst, inst ? "ue" : "bs", rc);
    if (rc < 0) { sim_request_stop("start"); return; }
    while (!g_stop) {
        int r = pl_wait_irq(d, 1);                     /* 1 ms: fällige Aktionen des Ablaufplans zeitnah ausführen */
        plan_exec(inst, d);
        if (neustart_soll[inst] >= 0) { sw_neustart(inst, d); continue; }
        if (r > 0) {
            uint32_t st = pl_rd(d, HNAP_REG_IRQ_STATUS);
            if (inst == 0) pl_bs_handle_irq(BS, st);
            else pl_ue_handle_irq(UE, st);
            log_users();
            log_assoc();
        }
        if (inst == 1 && (int)UE->phy.mcs_dl != ue_dl_alt) {
            /* DL-Stufe des UE gewechselt (Nachricht dl_mcs_info oder Rückfallregel) */
            sim_log("UEDL %ld %d %u %u", sim_bs_k(), ue_dl_alt, UE->phy.mcs_dl, pl_ng_stufe(UE->phy.mcs_dl));
            if (ack_n >= 0 && ue_dl_alt >= 0) {        /* Aktion ackverlust: die Quittung dieses Wechsels geht verloren */
                sim_aus(1, 1);
                ack_bis = sim_bs_k() + ack_n;
                sim_log("ACKVERLUST %ld bis %ld", sim_bs_k(), ack_bis);
                ack_n = -1;
            }
            ue_dl_alt = (int)UE->phy.mcs_dl;
        }
        pl_ue *u = inst ? UE : NULL;
        if (u && G.scen == SC_UL && G.hand && !hand_assoc_done && mbs->UE[2] && BS->st.ctx_bind > 0) {
            /* Ersatz für den Associate-Response (H/mac/mac_ue.c:67-90), den das UE in M1 nicht dekodieren kann */
            mue->is_associated = 1;
            mue->userid = 2;
            mue->timing_advance = mbs->UE[2]->timingadvance;
            mue->phy->userid = mue->userid;
            hand_assoc_done = 1;
            sim_log("HANDASSOC %ld userid=2 ta=%u", sim_bs_k(), mue->timing_advance);
            log_assoc();
        }
        if (u && G.scen == SC_MUSTER && caps_done < G.n_cap && u->synced) {
            uint64_t now = pl_time_us(d);
            if (!next_cap_us) next_cap_us = now + 150000u + (sim_rnd() % 30000u);    /* erst wenn die BS Muster sendet */
            else if (now >= next_cap_us) {
                aufnahme(d);
                next_cap_us = pl_time_us(d) + 35000u + (sim_rnd() % 40000u);         /* >= 32 ms: neuer Ringinhalt */
            }
        }
    }
    final_dump(d, inst);
    pl_bs *b = inst ? NULL : BS;
    pl_ue *u = inst ? UE : NULL;
    {
        pl_stats *s = b ? &b->st : &u->st;               /* ERR_STATUS je Bit (pl_stats_err) */
        sim_log("PLERR %d %llu %llu %llu %llu %llu %llu %llu %llu anmeldung_verloren=%llu", inst,
                (unsigned long long)s->err_bit[0], (unsigned long long)s->err_bit[1], (unsigned long long)s->err_bit[2],
                (unsigned long long)s->err_bit[3], (unsigned long long)s->err_bit[4], (unsigned long long)s->err_bit[5],
                (unsigned long long)s->err_bit[6], (unsigned long long)s->err_bit[7], (unsigned long long)s->anmeldung_verloren);
    }
    if (b) {
        char t[1024];                                    /* Zeitlage je Nutzer über den ganzen Lauf (hnap_pl: je 10 s) */
        unsigned n = pl_bs_tau_pruefen(b, t, sizeof t);
        sim_log("TAUWARN %d %u", inst, n);
        for (char *z = strtok(t, "\n"); z; z = strtok(NULL, "\n")) sim_log("TAUZEILE %d %s", inst, z);
    }
    if (b) {
        sim_log("PLSTAT %d bs irq=%llu sched=%llu skip=%llu abort=%llu commits=%llu muster=%llu bind=%llu rebind=%llu del=%llu "
                "disc=%llu tmo=%llu ut_wr=%llu assoc_early=%llu assoc_crcbad=%llu irq_late=%llu irq_err=%llu err_or=%02x ovf=%llu",
                inst, (unsigned long long)b->st.irq, (unsigned long long)b->st.sched_runs,
                (unsigned long long)b->st.sched_late_skip, (unsigned long long)b->st.sched_late_abort,
                (unsigned long long)b->st.commits, (unsigned long long)b->st.muster_slots,
                (unsigned long long)b->st.ctx_bind, (unsigned long long)b->st.ctx_rebind,
                (unsigned long long)b->st.ctx_delete, (unsigned long long)b->st.ctx_discard,
                (unsigned long long)b->st.ctx_timeout, (unsigned long long)b->st.usertab_wr,
                (unsigned long long)b->st.assoc_ignored_early, (unsigned long long)b->st.assoc_crc_bad,
                (unsigned long long)b->st.irq_late, (unsigned long long)b->st.irq_err, b->st.err_status_or,
                (unsigned long long)b->st.ovf_marks);
        for (unsigned t = 0; t < 16; t++)
            if (b->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)b->st.pkt[t], (unsigned long long)b->st.pkt_crc_bad[t]);
        plng(inst, &b->st);
    }
    if (u) {
        sim_log("PLSTAT %d ue irq=%llu sched=%llu skip=%llu abort=%llu commits=%llu ra=%llu irq_late=%llu irq_err=%llu err_or=%02x "
                "sync_gain=%llu sync_loss=%llu dlctrl=%llu bs_rxgain=%d bs_txgain=%d caps=%d ovf=%llu", inst,
                (unsigned long long)u->st.irq, (unsigned long long)u->st.sched_runs,
                (unsigned long long)u->st.sched_late_skip, (unsigned long long)u->st.sched_late_abort,
                (unsigned long long)u->st.commits, (unsigned long long)u->st.ra_sent, (unsigned long long)u->st.irq_late,
                (unsigned long long)u->st.irq_err, u->st.err_status_or, (unsigned long long)u->st.irq_sync_gain,
                (unsigned long long)u->st.irq_sync_loss, (unsigned long long)u->st.irq_dlctrl, u->phy.bs_rxgain,
                u->phy.bs_txgain, caps_done, (unsigned long long)u->st.ovf_marks);
        for (unsigned t = 0; t < 16; t++)
            if (u->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)u->st.pkt[t], (unsigned long long)u->st.pkt_crc_bad[t]);
        sim_log("RUECKFALL %d %llu n=%u", inst, (unsigned long long)u->st.dl_rueckfall, u->cfg.dl_rueckfall);
        plng(inst, &u->st);
    }
}

/* ------------------------------------------------------------------ BS-Symboltakt */
void glue_bs_symbol(long k, int sym)
{
    /* Verkehr (nur UL-Szenario, nach der Anmeldung): je Unterrahmen ein 60-Byte-Rahmen je Richtung; übergeben wird er
     * in den Scheduler-Haken der jeweiligen Seite (in deren Koroutine) */
    long p = sim_bs_p();
    if (p == 0) sim_log("PLAN0 %ld %d", k, sym);            /* erstes Sendesymbol der BS: muss (0, 0) sein */
    if (ack_bis >= 0 && k >= ack_bis) { sim_aus(1, 0); sim_log("ACKVERLUST_ENDE %ld", k); ack_bis = -1; }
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
    if (G.scen == SC_UL && (hand_assoc_done || (!G.hand && mue && mue->is_associated)) && sym == 10) {
        traffic_ue_pend += verkehr_ue_n;
        traffic_bs_pend += verkehr_bs_n;
        rundruf_pend += rundruf_n;
        for (int r = 0; r < 2; r++)
            if (k % tap_per[r] == 0) tap_pend[r] += tap_n[r];
    }
    if (p >= (long)G.max_sf * 64) g_stop = 1;
    if (g_stop) sim_request_stop("ende");
}

void glue_final(void)
{
    sim_log("TRAFFIC ue_frames=%ld bs_frames=%ld rundruf=%ld", traffic_ue_n, traffic_bs_n, rundruf_cnt);
    sim_log("TAPSUM dl_tx=%lu dl_rx=%lu dl_falsch=%lu dl_voll=%lu ul_tx=%lu ul_rx=%lu ul_falsch=%lu ul_voll=%lu", tap_tx_n[0],
            tap_rx_n[0], tap_rx_bad[0], tap_voll[0], tap_tx_n[1], tap_rx_n[1], tap_rx_bad[1], tap_voll[1]);
    for (int i = 0; i < n_plan; i++)
        if (!PLAN[i].fertig) sim_log("PLANOFFEN %ld %c %s", PLAN[i].p, PLAN[i].wer, PLAN[i].akt);
    if (mbs) for (int u = 0; u < MAX_USER; u++)
        if (mbs->UE[u]) sim_log("FINAL bs_user%d succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u ta=%u", u,
                                mbs->UE[u]->stats.chan_rx_succ, mbs->UE[u]->stats.chan_rx_fail, mbs->UE[u]->stats.bytes_rx,
                                mbs->UE[u]->stats.bytes_tx, mbs->UE[u]->ul_mcs, mbs->UE[u]->dl_mcs, mbs->UE[u]->timingadvance);
    if (mue) sim_log("FINAL ue assoc=%d userid=%d ta=%u succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u",
                     mue->is_associated, mue->userid, mue->timing_advance, mue->stats.chan_rx_succ, mue->stats.chan_rx_fail,
                     mue->stats.bytes_rx, mue->stats.bytes_tx, mue->ul_mcs, mue->dl_mcs);
}
