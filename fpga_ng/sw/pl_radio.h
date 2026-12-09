/* pl_radio.h - Steuerteil von H/platform/pluto.c fuer den LibreSDR mit PL-PHY (ARCH §2.2, §9; D07 §5)
 *
 * AD9361 ueber sysfs des Treibers ad9361-phy (kein libiio noetig), AGC aus SYNC_RSSI_E, LO-Nachstimmung aus SYNC_CFO,
 * TX-Gain-Regel der Referenz. Die Register der ADI-Kerne (axi_ad9361) setzt allein hnapctl adi-setup (AP-51,
 * docs/11 F3/F4); dieses Modul fasst sie nicht an.
 *
 * Echtzeit (AP-52, docs/11 R5): ein sysfs-Schreibvorgang dauert am Geraet 7 ms bis 1,4 s (docs/11:241). Im
 * SCHED_FIFO-Ereignisfaden von hnap_pl wird deshalb nichts geschrieben; AGC- und LO-Auftraege gehen ueber eine
 * zusammenfassende Warteschlange an den Funkfaden (pl_radio_worker, SCHED_OTHER), wie TETRA T-RX (SCHED_FIFO 20) von
 * T-CTL (Standardvorrang) trennt (TV2 docs/spec/13_SW_ARCHITECTURE.md:52 R-13-28, :625, :841-844).
 */
#ifndef HNAP_PL_RADIO_H
#define HNAP_PL_RADIO_H

#include <pthread.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PL_RADIO_FS_HZ        2048000LL   /* AD9361-Rate: 8 x 256 kS/s (D07 §5.4, R = 8) */
#define PL_RADIO_BW_RX_HZ     1703632LL   /* H/platform/pluto.c:286 bzw. AD9361_256kSPS.ftr */
#define PL_RADIO_BW_TX_HZ     1701126LL
#define PL_RXGAIN_MIN         (-1)
#define PL_RXGAIN_MAX         73
#define PL_TXGAIN_MIN         (-89)
#define PL_TXGAIN_MAX         0

typedef struct {
    char phy_dir[512];                 /* /sys/bus/iio/devices/iio:deviceN des ad9361-phy */
    /* Schreib-Haken (Pruefung, tb/ap52): gesetzt -> jeder Attribut-Schreibvorgang geht hierher statt in die Datei.
     * pl_radio_open setzt beide Felder auf NULL. */
    int  (*wr)(void *ctx, const char *attr, const char *val);
    void  *wr_ctx;
} pl_radio;

/* ---------------------------------------------------------- AD9361 (sysfs), synchron */
int  pl_radio_open(pl_radio *r, const char *sysfs_root);       /* sysfs_root NULL = /sys/bus/iio/devices */
int  pl_radio_load_fir(pl_radio *r, const char *ftr_path);      /* filter_fir_config + FIR an (vor der Rate!) */
int  pl_radio_set_rate(pl_radio *r, long long hz);
int  pl_radio_set_lo(pl_radio *r, long long rx_hz, long long tx_hz);   /* erst RX-LO, dann TX-LO (zwei Schreibvorgaenge) */
int  pl_radio_set_bw(pl_radio *r, long long rx_hz, long long tx_hz);
int  pl_radio_set_manual(pl_radio *r);                          /* in_voltage0_gain_control_mode = manual, einmal beim Start */
int  pl_radio_set_rxgain(pl_radio *r, int db);                  /* nur in_voltage0_hardwaregain */
int  pl_radio_set_txgain(pl_radio *r, int db);                  /* nur TX1 (out_voltage0_hardwaregain), TX2 nie */
int  pl_radio_get_ll(pl_radio *r, const char *attr, long long *v);

/* ---------------------------------------------------------- Funkfaden (AP-52) */
enum { PL_RW_RXGAIN = 0, PL_RW_TXGAIN = 1, PL_RW_LO = 2, PL_RW_KINDS = 3 };

typedef struct {
    unsigned n;                        /* ausgefuehrte Auftraege */
    unsigned err;                      /* davon mit Schreibfehler */
    uint64_t last_ns, max_ns;          /* Dauer der Schreibvorgaenge eines Auftrags (CLOCK_MONOTONIC) */
    unsigned req_seq;                  /* Nummer des zuletzt angenommenen Auftrags (1, 2, ...) */
    unsigned done_seq;                 /* Abschlussnummer: Nummer des zuletzt ausgefuehrten Auftrags (0 = keiner) */
} pl_radio_job_stat;

typedef struct pl_radio_worker {
    pl_radio        *r;
    pthread_t        th;
    pthread_mutex_t  mu;               /* PTHREAD_PRIO_INHERIT */
    pthread_cond_t   cv;
    int              running;
    int              stop;
    /* anstehende Auftraege, je Art einer; ein neuer ueberschreibt den alten derselben Art */
    int              rx_valid, tx_valid, lo_valid;
    int              rx_db, tx_db;
    long long        lo_rx_hz, lo_tx_hz;
    unsigned         pend_seq[PL_RW_KINDS];
    pl_radio_job_stat st[PL_RW_KINDS];
    /* C4p: Auftrag "Breitbandpegel lesen" (in_voltage0_rssi); rssi_seq zählt die gelungenen Lesungen */
    int              rssi_valid;
    double           rssi_db;
    unsigned         rssi_seq, rssi_geholt, rssi_err;
    /* C4o: Auftrag "Abtasttakt" (eigene Felder, PL_RW_KINDS bleibt 3) */
    int              takt_valid, takt_soll;
    struct pl_takt  *takt;
    unsigned         takt_n, takt_err;
} pl_radio_worker;

/* Faden mit PTHREAD_EXPLICIT_SCHED, SCHED_OTHER, Prioritaet 0 starten; 0 = gut, -1 = Fehler (errno gesetzt) */
int  pl_radio_worker_start(pl_radio_worker *w, pl_radio *r);
/* anstehende Auftraege noch ausfuehren, dann beenden und join */
void pl_radio_worker_stop(pl_radio_worker *w);
/* Auftraege: blockieren nur fuer die kurze Sperre, nie fuer einen sysfs-Schreibvorgang */
void pl_radio_req_rxgain(pl_radio_worker *w, int db);
void pl_radio_req_txgain(pl_radio_worker *w, int db);
void pl_radio_req_lo(pl_radio_worker *w, long long rx_hz, long long tx_hz);
void pl_radio_req_lo_tx(pl_radio_worker *w, long long tx_hz);   /* C4c: nur TX-LO (RX-LO bleibt) */

/* ---------------------------------------------------------- Abtasttakt (C4o, Gerät 2026-12-02)
 * LO und Abtasttakt des AD9361 hängen an derselben Referenz (40 MHz). Die Referenzen von BS und UE lagen am Gerät
 * 1,4 ppm auseinander: das Raster des UE sprang alle 2,6 s um einen Abtastwert, rund jeder zehnte Sprung kostete einen
 * UL-Block. Der Abtasttakt kommt aus dem BBPLL (Teiler ganz + Bruchteil / 2 088 960, Register 0x044 und 0x041 … 0x043);
 * ein Schritt des Bruchteils sind hier 0,018 ppm. Geschrieben wird nur der Bruchteil, direkt ins Register (debugfs
 * direct_reg_access) – der Weg über den Treiber (xo_correction, Abtastrate) gleicht den BBPLL neu ab und unterbricht
 * den Takt. Die Regel dazu steht in hnap_ng_main.c. */
#define PL_TAKT_MOD   2088960u         /* Modulus des Bruchteils */
#define PL_TAKT_MAX   1100             /* größte Verstellung in Schritten (rund 20 ppm) */
typedef struct pl_takt {
    int      da;                       /* 1 = Register gelesen, Verstellung möglich */
    char     reg[600];                 /* …/direct_reg_access des ad9361-phy */
    unsigned n_int, frac0;             /* Teiler beim Öffnen (Grundwert) */
    int      ist;                      /* geschriebene Verstellung in Schritten */
    double   ppm_je_schritt;
} pl_takt;
int  pl_takt_open(pl_takt *t, const pl_radio *r);   /* liest den Teiler; 0 = gut, -1 = kein Zugriff (dann ohne Nachführung) */
int  pl_takt_set(pl_takt *t, int schritte);         /* synchron; für den Funkfaden und das Programmende */
void pl_radio_req_takt(pl_radio_worker *w, pl_takt *t, int schritte);

/* C4p: Breitbandpegel des AD9361 (in_voltage0_rssi, dB; größer = schwächer) im Funkfaden lesen lassen;
 * pl_radio_rssi_holen liefert 1 und den Wert, wenn seit dem letzten Aufruf eine neue Lesung fertig ist */
void pl_radio_req_rssi(pl_radio_worker *w);
int  pl_radio_rssi_holen(pl_radio_worker *w, double *db);
/* Zaehler einer Art (PL_RW_*) als Kopie */
void pl_radio_worker_get(pl_radio_worker *w, int kind, pl_radio_job_stat *out);

/* ---------------------------------------------------------- AGC/LO je Frame (Rechnung im Ereignisfaden) */
/* AGC wie H/runtime/client.c:142-153 mit agc_rssi_filt_param 0,25, Schwelle 3 dB, Sollwert -15 dB */
#include "pl_ueagc.h"                  /* C4l: Regel auf den Sollpegel (soll_regel) */
typedef struct {
    int      soll_regel;               /* C4l: 1 = pl_ueagc_schritt statt der Regel aus client.c */
    pl_ueagc ue;
    double rssi;                       /* gefilterter Wert */
    double last_rssi;                  /* Wert bei der letzten Verstellung */
    int    rxgain;
    double filt, threshold, desired;
} pl_agc;

typedef struct {
    int       agc_on, lo_on;
    pl_agc    agc;
    double    cfo_acc;
    int       cfo_n, lo_done;
    long long dl_lo, ul_lo, lo_d;
    /* AP-60: wiederholter LO-Abgleich */
    int       agc_ruhe;                /* Frames seit der letzten AGC-Verstellung */
    int       lo_warte;                /* Frames Pause nach einem Nachstimmen */
    int       lo_runden;               /* Zahl der Nachstimmungen */
    double    lo_rest;                 /* letztes 16-Frame-Mittel der Ablage in Hz */
    double    lo_vor;                  /* C4f: voriges Mittel über PL_LO_REST_HZ, das noch auf Bestätigung wartet (0 = keins) */
    int       tx_max;                  /* AP-60: Obergrenze fuer TX1 aus der AGC-Regel (Wert von -t) */
    int       tx_fest;                 /* AP-60: 1 = TX1 bleibt auf tx_max, die AGC-Regel verstellt ihn nicht */
} pl_frame_ctl;

#define PL_LO_AGC_RUHE  8              /* Frames ohne AGC-Verstellung, bevor die Ablage gemittelt wird */
#define PL_LO_WARTE     8              /* Frames Pause nach einem Nachstimmen (Treiber, PLL, neuer Sync) */
#define PL_LO_REST_HZ   30.0           /* ab diesem gemittelten Rest wird erneut nachgestimmt */
#define PL_LO_SCHRITT_MAX 150.0        /* C4f: größter Schritt je Runde nach der ersten Nachstimmung (Hz) */

void pl_frame_ctl_init(pl_frame_ctl *c, int agc_on, int lo_on, int rxgain, long long dl_lo, long long ul_lo);
/* einmal je Frame nach dem Re-Sync (wie hnap_pl_main.c bis AP-50): Rueckgabe Bit 0 = AGC-Auftrag (RX- und TX-Gain),
 * Bit 1 = LO-Auftrag (nach 16 CFO-Werten, einmal; Ablage in c->lo_d). Blockiert nur fuer die kurze Sperre. */
int  pl_radio_frame_ctl(pl_frame_ctl *c, pl_radio_worker *w, double rssi_db, double cfo_hz, int bs_txgain, int bs_rxgain);

/* ---------------------------------------------------------- Software-Taktwaechter (C6, docs/11:513-519) */
#define PL_LCLK_HZ_SOLL       85899u      /* STAT_LCLK_HZ bei 8,192 MHz (ARCHITEKTUR.md:361) */
#define PL_LCLK_HZ_TOL        9u          /* 100 ppm, wie hnapctl check-clk im Hochlauf (sw/hnap_up.sh:14 der Basis) */
#define PL_CLK_GUARD_US       100000u     /* Raster 100 ms (TV2 docs/spec/01_PLATFORM.md:804, B11) */
typedef struct {
    uint64_t next_us;
} pl_clk_guard;
void pl_clk_guard_init(pl_clk_guard *g, uint64_t now_us);       /* erste Pruefung bei now + 100 ms */
int  pl_clk_guard_due(pl_clk_guard *g, uint64_t now_us);        /* 1 bei now >= next, dann next = now + 100 ms */
int  pl_clk_guard_ok(uint32_t stat_lclk_hz);                    /* 1 fuer SOLL - TOL <= hz <= SOLL + TOL */

/* ---------------------------------------------------------- reine Rechnungen (in tb/ap50 geprueft) */
/* RSSI in dB aus SYNC_RSSI_E (u32 = E[37:6], mittlere Leistung in 2^-30): 10 log10(E 2^-30) = -10 log10(g0) */
double pl_rssi_db(uint32_t sync_rssi_e);
/* CFO in Hz aus SYNC_CFO (s32 delta theta, 2^32 = 2 pi je Abtastwert bei 256 kS/s) */
double pl_cfo_hz(int32_t sync_cfo, double fs_hz);

void pl_agc_init(pl_agc *a, int rxgain);
/* neuer Messwert (je Re-Sync); Rueckgabe 1, wenn rxgain verstellt wurde */
int  pl_agc_update(pl_agc *a, double rssi_db);
/* TX-Gain-Regel txgain = bs_txgain + (rxgain - bs_rxgain) (H/runtime/client.c:333-336), begrenzt */
int  pl_txgain_rule(int bs_txgain, int rxgain, int bs_rxgain);

#ifdef __cplusplus
}
#endif
#endif
