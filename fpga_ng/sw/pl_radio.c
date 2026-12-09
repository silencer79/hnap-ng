/* pl_radio.c - AD9361-Steuerung ueber sysfs, Funkfaden, AGC/LO-Rechnungen und Taktwaechter fuer den LibreSDR mit
 * PL-PHY (siehe pl_radio.h)
 *
 * Reihenfolge-Falle (D07 §5.5): unter 25 MHz/12 muss das FIR aktiv sein, bevor die Rate gesetzt wird -
 * pl_radio_load_fir() vor pl_radio_set_rate(). Der Hochlauf (sw/hnap_up.sh) macht dasselbe mit der Shell.
 *
 * Funkfaden (AP-52): der Ereignisfaden (SCHED_FIFO) legt Auftraege nur unter einer kurzen Sperre ab; der Funkfaden
 * (SCHED_OTHER, Prioritaet 0) kopiert sie unter der Sperre, gibt sie frei und schreibt dann ohne Sperre in der
 * Reihenfolge rxgain, txgain, RX-LO, TX-LO. Die Sperre ist ein PTHREAD_PRIO_INHERIT-Mutex, damit der Ereignisfaden
 * nie hinter einem verdraengten Funkfaden haengt.
 */
#define _GNU_SOURCE
#include "pl_radio.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

/* ---------------------------------------------------------- sysfs */
static int wr_attr(pl_radio *r, const char *attr, const char *val)
{
    if (r->wr) return r->wr(r->wr_ctx, attr, val);              /* Schreib-Haken (tb/ap52) */
    char fn[640];
    snprintf(fn, sizeof fn, "%s/%s", r->phy_dir, attr);
    FILE *f = fopen(fn, "w");
    if (!f) { fprintf(stderr, "[RADIO] %s: %s\n", fn, strerror(errno)); return -1; }
    int ok = fputs(val, f) >= 0;
    ok = (fclose(f) == 0) && ok;
    if (!ok) fprintf(stderr, "[RADIO] %s <- %s: %s\n", fn, val, strerror(errno));
    return ok ? 0 : -1;
}
static int wr_ll(pl_radio *r, const char *attr, long long v)
{
    char s[64];
    snprintf(s, sizeof s, "%lld", v);
    return wr_attr(r, attr, s);
}
int pl_radio_get_ll(pl_radio *r, const char *attr, long long *v)
{
    char fn[640], s[128];
    snprintf(fn, sizeof fn, "%s/%s", r->phy_dir, attr);
    FILE *f = fopen(fn, "r");
    if (!f) return -1;
    int ok = fgets(s, sizeof s, f) != NULL;
    fclose(f);
    if (!ok) return -1;
    *v = strtoll(s, NULL, 10);
    return 0;
}

/* C4p: Attribut als Zahl mit Nachkommastellen lesen ("71.00 dB") */
static int rd_dbl(pl_radio *r, const char *attr, double *v)
{
    char fn[640], s[128];
    snprintf(fn, sizeof fn, "%s/%s", r->phy_dir, attr);
    FILE *f = fopen(fn, "r");
    if (!f) return -1;
    int ok = fgets(s, sizeof s, f) != NULL;
    fclose(f);
    if (!ok) return -1;
    char *e = NULL;
    *v = strtod(s, &e);
    return e == s ? -1 : 0;
}

int pl_radio_open(pl_radio *r, const char *root)
{
    r->wr = NULL;
    r->wr_ctx = NULL;
    if (!root) root = "/sys/bus/iio/devices";
    DIR *d = opendir(root);
    struct dirent *e;
    if (!d) return -1;
    while ((e = readdir(d)) != NULL) {
        char fn[600], name[64] = "";
        if (strncmp(e->d_name, "iio:device", 10)) continue;
        snprintf(fn, sizeof fn, "%s/%s/name", root, e->d_name);
        FILE *f = fopen(fn, "r");
        if (!f) continue;
        if (fgets(name, sizeof name, f) && !strncmp(name, "ad9361-phy", 10)) {
            fclose(f);
            snprintf(r->phy_dir, sizeof r->phy_dir, "%s/%s", root, e->d_name);
            closedir(d);
            return 0;
        }
        fclose(f);
    }
    closedir(d);
    errno = ENODEV;
    return -1;
}

int pl_radio_load_fir(pl_radio *r, const char *ftr)
{
    char fn[640], buf[8192];
    FILE *in = fopen(ftr, "r");
    if (!in) { fprintf(stderr, "[RADIO] %s: %s\n", ftr, strerror(errno)); return -1; }
    size_t n = fread(buf, 1, sizeof buf, in);
    fclose(in);
    snprintf(fn, sizeof fn, "%s/filter_fir_config", r->phy_dir);
    int fd = open(fn, O_WRONLY);
    if (fd < 0) { fprintf(stderr, "[RADIO] %s: %s\n", fn, strerror(errno)); return -1; }
    ssize_t w = write(fd, buf, n);
    close(fd);
    if (w != (ssize_t)n) return -1;
    return wr_attr(r, "in_out_voltage_filter_fir_en", "1");
}

int pl_radio_set_rate(pl_radio *r, long long hz)
{
    return wr_ll(r, "in_voltage_sampling_frequency", hz) | wr_ll(r, "out_voltage_sampling_frequency", hz);
}
int pl_radio_set_lo(pl_radio *r, long long rx_hz, long long tx_hz)
{
    /* zwei getrennte Schreibvorgaenge in fester Reihenfolge (bei "a | b" waere sie unbestimmt) */
    int e = wr_ll(r, "out_altvoltage0_RX_LO_frequency", rx_hz);
    e |= wr_ll(r, "out_altvoltage1_TX_LO_frequency", tx_hz);
    return e;
}
int pl_radio_set_bw(pl_radio *r, long long rx_hz, long long tx_hz)
{
    return wr_ll(r, "in_voltage_rf_bandwidth", rx_hz) | wr_ll(r, "out_voltage_rf_bandwidth", tx_hz);
}
int pl_radio_set_manual(pl_radio *r)
{
    /* einmal beim Start, nicht bei jeder Verstellung: 7 ms je Schreibvorgang am Geraet (docs/11:241-244) */
    return wr_attr(r, "in_voltage0_gain_control_mode", "manual");
}
int pl_radio_set_rxgain(pl_radio *r, int db)
{
    if (db < PL_RXGAIN_MIN || db > PL_RXGAIN_MAX) return -1;     /* wie pluto_set_rxgain */
    return wr_ll(r, "in_voltage0_hardwaregain", db);
}
int pl_radio_set_txgain(pl_radio *r, int db)
{
    /* TX2 (out_voltage1) wird hier nie geschrieben, er bleibt auf -89 dB aus dem Hochlauf
     * (docs/11:145-146; TV2 docs/spec/13_SW_ARCHITECTURE.md:2078-2079) */
    if (db < PL_TXGAIN_MIN || db > PL_TXGAIN_MAX) return -1;
    return wr_ll(r, "out_voltage0_hardwaregain", db);
}

/* ---------------------------------------------------------- Funkfaden */
static uint64_t mono_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

static void *worker_main(void *arg)
{
    pl_radio_worker *w = (pl_radio_worker *)arg;
    pthread_mutex_lock(&w->mu);
    for (;;) {
        while (!w->stop && !w->rx_valid && !w->tx_valid && !w->lo_valid && !w->takt_valid && !w->rssi_valid)
            pthread_cond_wait(&w->cv, &w->mu);
        if (!w->rx_valid && !w->tx_valid && !w->lo_valid && !w->takt_valid && !w->rssi_valid) break;   /* stop, nichts offen */
        /* Auftraege unter der Sperre kopieren und freigeben */
        int v[PL_RW_KINDS] = { w->rx_valid, w->tx_valid, w->lo_valid };
        unsigned seq[PL_RW_KINDS] = { w->pend_seq[0], w->pend_seq[1], w->pend_seq[2] };
        int rx = w->rx_db, tx = w->tx_db;
        long long lrx = w->lo_rx_hz, ltx = w->lo_tx_hz;
        const int tv = w->takt_valid, ts = w->takt_soll;                 /* C4o */
        pl_takt *const tk = w->takt;
        const int rv = w->rssi_valid;                                    /* C4p */
        w->rx_valid = w->tx_valid = w->lo_valid = w->takt_valid = w->rssi_valid = 0;
        pthread_mutex_unlock(&w->mu);                                    /* sysfs nur ohne Sperre */
        const int trc = (tv && tk) ? pl_takt_set(tk, ts) : 0;
        int rc[PL_RW_KINDS] = { 0, 0, 0 };
        uint64_t dt[PL_RW_KINDS] = { 0, 0, 0 };
        uint64_t t0;
        if (v[PL_RW_RXGAIN]) { t0 = mono_ns(); rc[PL_RW_RXGAIN] = pl_radio_set_rxgain(w->r, rx); dt[PL_RW_RXGAIN] = mono_ns() - t0; }
        if (v[PL_RW_TXGAIN]) { t0 = mono_ns(); rc[PL_RW_TXGAIN] = pl_radio_set_txgain(w->r, tx); dt[PL_RW_TXGAIN] = mono_ns() - t0; }
        if (v[PL_RW_LO])     { t0 = mono_ns(); rc[PL_RW_LO] = lrx < 0 ? wr_ll(w->r, "out_altvoltage1_TX_LO_frequency", ltx) : pl_radio_set_lo(w->r, lrx, ltx);   dt[PL_RW_LO] = mono_ns() - t0; }
        double rdb = 0.0;                                                /* C4p: nach den Schreibaufträgen lesen */
        const int rrc = rv ? rd_dbl(w->r, "in_voltage0_rssi", &rdb) : 0;
        pthread_mutex_lock(&w->mu);                                      /* Ergebnis unter der Sperre eintragen */
        if (tv) { w->takt_n++; if (trc) w->takt_err++; }
        if (rv) { if (rrc) w->rssi_err++; else { w->rssi_db = rdb; w->rssi_seq++; } }
        for (int k = 0; k < PL_RW_KINDS; k++) {
            if (!v[k]) continue;
            pl_radio_job_stat *s = &w->st[k];
            s->n++;
            if (rc[k]) s->err++;
            s->last_ns = dt[k];
            if (dt[k] > s->max_ns) s->max_ns = dt[k];
            s->done_seq = seq[k];
        }
    }
    pthread_mutex_unlock(&w->mu);
    return NULL;
}

int pl_radio_worker_start(pl_radio_worker *w, pl_radio *r)
{
    memset(w, 0, sizeof *w);
    w->r = r;
    pthread_mutexattr_t ma;
    int e = pthread_mutexattr_init(&ma);
    if (e) { errno = e; return -1; }
    e = pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);
    if (!e) e = pthread_mutex_init(&w->mu, &ma);
    pthread_mutexattr_destroy(&ma);
    if (e) { errno = e; return -1; }
    e = pthread_cond_init(&w->cv, NULL);
    if (e) { pthread_mutex_destroy(&w->mu); errno = e; return -1; }

    pthread_attr_t a;
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = 0;
    e = pthread_attr_init(&a);
    if (!e) {
        e = pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);   /* nie den Vorrang des Erzeugers erben */
        if (!e) e = pthread_attr_setschedpolicy(&a, SCHED_OTHER);
        if (!e) e = pthread_attr_setschedparam(&a, &sp);
        if (!e) e = pthread_create(&w->th, &a, worker_main, w);
        pthread_attr_destroy(&a);
    }
    if (e) {
        pthread_cond_destroy(&w->cv);
        pthread_mutex_destroy(&w->mu);
        errno = e;
        return -1;
    }
    w->running = 1;
    return 0;
}

void pl_radio_worker_stop(pl_radio_worker *w)
{
    if (!w->running) return;
    pthread_mutex_lock(&w->mu);
    w->stop = 1;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
    pthread_join(w->th, NULL);
    w->running = 0;
    pthread_cond_destroy(&w->cv);
    pthread_mutex_destroy(&w->mu);
}

void pl_radio_req_rxgain(pl_radio_worker *w, int db)
{
    if (!w || !w->running) return;
    pthread_mutex_lock(&w->mu);
    w->rx_db = db;
    w->rx_valid = 1;
    w->pend_seq[PL_RW_RXGAIN] = ++w->st[PL_RW_RXGAIN].req_seq;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}
void pl_radio_req_txgain(pl_radio_worker *w, int db)
{
    if (!w || !w->running) return;
    pthread_mutex_lock(&w->mu);
    w->tx_db = db;
    w->tx_valid = 1;
    w->pend_seq[PL_RW_TXGAIN] = ++w->st[PL_RW_TXGAIN].req_seq;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}
void pl_radio_req_lo(pl_radio_worker *w, long long rx_hz, long long tx_hz)
{
    if (!w || !w->running) return;
    pthread_mutex_lock(&w->mu);
    w->lo_rx_hz = rx_hz;
    w->lo_tx_hz = tx_hz;
    w->lo_valid = 1;
    w->pend_seq[PL_RW_LO] = ++w->st[PL_RW_LO].req_seq;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}
/* C4c (Gerät 2026-11-30): nur den TX-LO stellen (lo_rx_hz < 0 = RX-LO bleibt, kein Neueinrasten des Empfangs). Wartet
 * schon ein voller Auftrag, bekommt er nur die neue TX-Frequenz. Für den Zuschlag RF3 (hnap_ng_main.c). */
void pl_radio_req_lo_tx(pl_radio_worker *w, long long tx_hz)
{
    if (!w || !w->running) return;
    pthread_mutex_lock(&w->mu);
    if (!w->lo_valid) w->lo_rx_hz = -1;
    w->lo_tx_hz = tx_hz;
    w->lo_valid = 1;
    w->pend_seq[PL_RW_LO] = ++w->st[PL_RW_LO].req_seq;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}

/* C4p: Breitbandpegel (Kopf in pl_radio.h) */
void pl_radio_req_rssi(pl_radio_worker *w)
{
    if (!w || !w->running) return;
    pthread_mutex_lock(&w->mu);
    w->rssi_valid = 1;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}
int pl_radio_rssi_holen(pl_radio_worker *w, double *db)
{
    if (!w || !w->running) return 0;
    pthread_mutex_lock(&w->mu);
    const int neu = w->rssi_seq != w->rssi_geholt;
    w->rssi_geholt = w->rssi_seq;
    *db = w->rssi_db;
    pthread_mutex_unlock(&w->mu);
    return neu;
}

/* ---------------------------------------------------------- Abtasttakt (C4o, Kopf in pl_radio.h) */
static int takt_reg(const pl_takt *t, unsigned reg, int schreiben, unsigned *val)
{
    FILE *f = fopen(t->reg, "w");
    if (!f) return -1;
    int ok = (schreiben ? fprintf(f, "0x%x 0x%x", reg, *val) : fprintf(f, "0x%x", reg)) > 0;
    ok = (fclose(f) == 0) && ok;
    if (!ok) return -1;
    if (schreiben) return 0;
    char s[32];
    f = fopen(t->reg, "r");
    if (!f) return -1;
    ok = fgets(s, sizeof s, f) != NULL;
    fclose(f);
    if (!ok) return -1;
    *val = (unsigned)strtoul(s, NULL, 0);
    return 0;
}

int pl_takt_open(pl_takt *t, const pl_radio *r)
{
    memset(t, 0, sizeof *t);
    const char *n = strrchr(r->phy_dir, '/');
    if (!n) return -1;
    snprintf(t->reg, sizeof t->reg, "/sys/kernel/debug/iio%s/direct_reg_access", n);
    unsigned b1 = 0, b2 = 0, b3 = 0, gi = 0;
    if (takt_reg(t, 0x041, 0, &b1) || takt_reg(t, 0x042, 0, &b2) || takt_reg(t, 0x043, 0, &b3) || takt_reg(t, 0x044, 0, &gi))
        return -1;
    t->frac0 = ((b1 & 0x1Fu) << 16) | ((b2 & 0xFFu) << 8) | (b3 & 0xFFu);
    t->n_int = gi & 0xFFu;
    if (!t->n_int || t->frac0 >= PL_TAKT_MOD || t->frac0 < (unsigned)PL_TAKT_MAX ||
        t->frac0 + (unsigned)PL_TAKT_MAX >= PL_TAKT_MOD) return -1;      /* Verstellung bliebe nicht im Bruchteil */
    t->ppm_je_schritt = 1e6 / ((double)t->n_int * (double)PL_TAKT_MOD + (double)t->frac0);
    t->da = 1;
    return 0;
}

/* schreibt Grundwert + schritte; nur geänderte Bytes, das niedrigste zuerst (der Zwischenstand liegt höchstens 255
 * bzw. 65 535 Schritte daneben und steht einen SPI-Zugriff lang: unter 0,1 Abtastwerten) */
int pl_takt_set(pl_takt *t, int schritte)
{
    if (!t->da) return -1;
    if (schritte > PL_TAKT_MAX) schritte = PL_TAKT_MAX;
    if (schritte < -PL_TAKT_MAX) schritte = -PL_TAKT_MAX;
    const unsigned alt = (unsigned)((int)t->frac0 + t->ist), neu = (unsigned)((int)t->frac0 + schritte);
    int rc = 0;
    for (int k = 0; k < 3 && !rc; k++) {
        unsigned a = (alt >> (8 * k)) & 0xFFu, b = (neu >> (8 * k)) & 0xFFu;
        if (a != b) rc = takt_reg(t, 0x043u - (unsigned)k, 1, &b);
    }
    if (!rc) t->ist = schritte;
    return rc;
}

void pl_radio_req_takt(pl_radio_worker *w, pl_takt *t, int schritte)
{
    if (!w || !w->running || !t || !t->da) return;
    pthread_mutex_lock(&w->mu);
    w->takt = t;
    w->takt_soll = schritte;
    w->takt_valid = 1;
    pthread_cond_signal(&w->cv);
    pthread_mutex_unlock(&w->mu);
}

void pl_radio_worker_get(pl_radio_worker *w, int kind, pl_radio_job_stat *out)
{
    memset(out, 0, sizeof *out);
    if (kind < 0 || kind >= PL_RW_KINDS) return;
    if (!w->running) { *out = w->st[kind]; return; }      /* nach pl_radio_worker_stop: Faden beendet */
    pthread_mutex_lock(&w->mu);
    *out = w->st[kind];
    pthread_mutex_unlock(&w->mu);
}

/* ---------------------------------------------------------- AGC/LO je Frame */
void pl_frame_ctl_init(pl_frame_ctl *c, int agc_on, int lo_on, int rxgain, long long dl_lo, long long ul_lo)
{
    memset(c, 0, sizeof *c);
    c->agc_on = agc_on;
    c->lo_on = lo_on;
    pl_agc_init(&c->agc, rxgain);
    c->dl_lo = dl_lo;
    c->ul_lo = ul_lo;
    c->tx_max = PL_TXGAIN_MAX;         /* hnap_pl_main.c setzt den Wert von -t */
}

int pl_radio_frame_ctl(pl_frame_ctl *c, pl_radio_worker *w, double rssi_db, double cfo_hz, int bs_txgain, int bs_rxgain)
{
    int k = 0;
    /* AGC (H/runtime/client.c:142-153) und TX-Gain-Regel (client.c:333-336) */
    int rxgain_alt = c->agc.rxgain;
    if (c->agc_on && pl_agc_update(&c->agc, rssi_db)) {
        /* AP-60, 2026-11-26: die Regel aus client.c zog TX1 am Geraet von -20 auf 0 dB (RX-Gain 73, BS 40, BS-TX -20).
         * Der Sendepegel darf den mit -t vorgegebenen Wert nie ueberschreiten. */
        int t = pl_txgain_rule(bs_txgain, c->agc.rxgain, bs_rxgain);
        if (t > c->tx_max) t = c->tx_max;
        if (c->tx_fest) t = c->tx_max;             /* AP-60: mit -t bleibt TX1 fest; die Regel setzt gleiche
                                                    * Empfaenger auf beiden Seiten voraus, Board 1 empfaengt 30 dB schwaecher */
        pl_radio_req_rxgain(w, c->agc.rxgain);
        pl_radio_req_txgain(w, t);
        k |= 1;
    }
    /* als Verstellung zaehlt nur ein geaenderter Wert: am Anschlag (73 dB) meldet pl_agc_update weiter 1 */
    if (c->agc.rxgain != rxgain_alt) c->agc_ruhe = 0;
    else if (c->agc_ruhe < 1000000) c->agc_ruhe++;
    /* LO-Abgleich (client.c:302-348): Mittel ueber 16 Frames.
     * AP-60, 2026-11-26: das einmalige Mittel streute am Geraet von Lauf zu Lauf zwischen -728 und -993 Hz, weil es die
     * Frames mitnahm, in denen die AGC die Verstaerkung noch von 40 auf 73 dB hochzog; ab rund 130 Hz Rest brach der
     * Uplink ein (bis 60 % CRC-Fehler). Deshalb: (a) erst messen, wenn die AGC PL_LO_AGC_RUHE Frames lang nichts
     * verstellt hat; (b) nach jedem Nachstimmen PL_LO_WARTE Frames aussetzen; (c) weiter messen und nachstimmen,
     * solange der gemittelte Rest groesser als PL_LO_REST_HZ ist. c->lo_d ist die Summe aller Korrekturen.
     * C4f (Geraet 2026-11-30, ng/funk/c4_2026-11-30/sprung_ue.txt): nach einem Pegelsprung der BS stimmte das UE im
     * Betrieb fuenfmal mit vollem Schritt nach (+47, -119, +229, -384, +690 Hz), jede Runde antwortete mit dem rund
     * 2,7-fachen der Gegenrichtung, danach 110 s Empfang mit -2,2 kHz. Die Ursache der ueberhoehten Antwort ist nicht
     * gefunden (die Anzeige des Kontexts stimmt: Verstimmung von aussen wird 1,0 bis 1,2-fach gelesen). Deshalb nach
     * der ersten Runde: (d) ein Mittel ueber dem Rest gilt erst, wenn das naechste es mit demselben Vorzeichen
     * bestaetigt; (e) Schritt = die Haelfte des kleineren der beiden, hoechstens PL_LO_SCHRITT_MAX. Damit klingt
     * eine bis knapp vierfach ueberhoehte Antwort ab (Rest je Runde mal 1 - g/2; nachgerechnet 2026-12-02 in
     * ng/tb/bsagc/test_lo.c: 2,7-fach nach 3 Schritten unter 10 Hz, 3,5-fach nach 6; bei 4-fach bleibt eine Schwingung
     * von rund 50 Hz stehen, bei 5-fach 75 Hz - begrenzt durch PL_LO_SCHRITT_MAX, sie waechst nicht). Die erste Runde
     * stimmt wie bisher mit dem vollen Mittel nach. */
    if (c->lo_on) {
        if (c->lo_warte > 0) {
            c->lo_warte--;
        } else if (c->agc_on && c->agc_ruhe < PL_LO_AGC_RUHE) {
            c->cfo_acc = 0.0;
            c->cfo_n = 0;
        } else {
            c->cfo_acc += cfo_hz;
            if (++c->cfo_n == 16) {
                double m = c->cfo_acc / 16.0;
                c->cfo_acc = 0.0;
                c->cfo_n = 0;
                c->lo_rest = m;
                double s = m;                               /* erste Runde: volles Mittel */
                int stellen = !c->lo_done;
                if (c->lo_done) {                           /* C4f (Kopf d, e) */
                    if (fabs(m) <= PL_LO_REST_HZ) {
                        c->lo_vor = 0.0;
                    } else if (c->lo_vor == 0.0 || (m > 0.0) != (c->lo_vor > 0.0)) {
                        c->lo_vor = m;
                    } else {
                        s = 0.5 * (fabs(m) < fabs(c->lo_vor) ? m : c->lo_vor);
                        if (s > PL_LO_SCHRITT_MAX) s = PL_LO_SCHRITT_MAX;
                        if (s < -PL_LO_SCHRITT_MAX) s = -PL_LO_SCHRITT_MAX;
                        c->lo_vor = 0.0;
                        stellen = 1;
                    }
                }
                if (stellen) {
                    c->lo_d += (long long)(s < 0 ? s - 0.5 : s + 0.5);
                    pl_radio_req_lo(w, c->dl_lo + c->lo_d, c->ul_lo + c->lo_d);
                    c->lo_done = 1;
                    c->lo_runden++;
                    c->lo_warte = PL_LO_WARTE;
                    k |= 2;
                }
            }
        }
    }
    return k;
}

/* ---------------------------------------------------------- Taktwaechter (C6) */
void pl_clk_guard_init(pl_clk_guard *g, uint64_t now_us)
{
    g->next_us = now_us + PL_CLK_GUARD_US;
}
int pl_clk_guard_due(pl_clk_guard *g, uint64_t now_us)
{
    if (now_us < g->next_us) return 0;
    g->next_us = now_us + PL_CLK_GUARD_US;
    return 1;
}
int pl_clk_guard_ok(uint32_t hz)
{
    return hz >= PL_LCLK_HZ_SOLL - PL_LCLK_HZ_TOL && hz <= PL_LCLK_HZ_SOLL + PL_LCLK_HZ_TOL;
}

/* ---------------------------------------------------------- Rechnungen */
double pl_rssi_db(uint32_t e)
{
    if (e == 0) return -200.0;
    return 10.0 * log10((double)e * pow(2.0, -30));
}

double pl_cfo_hz(int32_t dtheta, double fs_hz)
{
    return (double)dtheta * fs_hz / 4294967296.0;
}

void pl_agc_init(pl_agc *a, int rxgain)
{
    a->filt = 0.25;           /* DEFAULT_AGC_RSSI_FILT_PARAM */
    a->threshold = 3.0;       /* DEFAULT_AGC_CHANGE_THRESHOLD */
    a->desired = -15.0;       /* DEFAULT_AGC_DESIRED_RSSI */
    a->rssi = a->desired;     /* phy_ue_init: rssi = agc_desired_rssi */
    a->last_rssi = a->desired;
    a->rxgain = rxgain;
}

int pl_agc_update(pl_agc *a, double rssi_db)
{
    if (a->soll_regel) {                                                /* C4l (pl_ueagc.h) */
        const int k = pl_ueagc_schritt(&a->ue, &a->rxgain, rssi_db, a->desired, a->threshold, a->filt, PL_RXGAIN_MIN,
                                       PL_RXGAIN_MAX);
        a->rssi = a->ue.mittel;
        if (k) a->last_rssi = a->rssi;
        return k;
    }
    a->rssi = (1.0 - a->filt) * a->rssi + a->filt * rssi_db;            /* H/phy/phy_ue.c:426-427 */
    if (fabs(a->last_rssi - a->rssi) > a->threshold) {                  /* H/runtime/client.c:142-153 */
        int gain_diff = (int)(a->desired - roundf((float)a->rssi));
        a->rxgain += gain_diff;
        if (a->rxgain > PL_RXGAIN_MAX) a->rxgain = PL_RXGAIN_MAX;
        if (a->rxgain < PL_RXGAIN_MIN) a->rxgain = PL_RXGAIN_MIN;
        a->last_rssi = a->rssi;
        return 1;
    }
    return 0;
}

int pl_txgain_rule(int bs_txgain, int rxgain, int bs_rxgain)
{
    int t = bs_txgain + (rxgain - bs_rxgain);
    if (t > PL_TXGAIN_MAX) t = PL_TXGAIN_MAX;
    if (t < PL_TXGAIN_MIN) t = PL_TXGAIN_MIN;
    return t;
}
