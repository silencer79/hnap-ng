/* m2_sim.h - Naht zwischen dem Verilator-Rahmen (m2_main.cpp, pl_io_sim.cpp) und der C-Seite des Prüfstands M2
 * (m2_glue.c: PS-Software aus fpga_ng/sw mit unveränderter HNAP-MAC). Reines C. Abgeleitet von ng/tb/m1/m1_sim.h.
 *
 * Szenarien (scen):
 *   MUSTER  wie ng/tb/m1: Instanz 0 = BS mit Prüfmuster in allen DL-Schlitzen (ohne Zuweisung), Instanz 1 = UE.
 *   UL      beide Seiten mit der unveränderten MAC. hand = 1: der Prüfstand setzt die Anmeldung am UE von Hand
 *           (Nutzernummer, Zeitvorhalt), sobald die BS den Kontext gebunden hat (wie ng/tb/m1); hand = 0: der echte
 *           Ablauf der MAC (Associate-Response über einen Broadcast-Schlitz).
 * Ablaufplan (plan = Datei, je Zeile "K SYM WER AKTION ARGUMENTE", ausgeführt beim Sendesymbol (K, SYM) der BS):
 *   WER = B (in der Koroutine der BS-Software), U (in der des UE) oder M (sofort, im Rahmen). Aktionen in m2_glue.c.
 */
#ifndef NG_TB_M2_SIM_H
#define NG_TB_M2_SIM_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { SC_MUSTER = 0, SC_UL = 1 };

typedef struct {
    int  scen;
    int  stufe;             /* Stufe des Prüfmusters (MUSTER) */
    int  rx_off, ul_off;    /* RX_OFFSET_SMP der BS, UL_OFFSET_SMP des UE */
    int  n_cap;             /* MUSTER: Zahl der iqcap-Aufnahmen des UE */
    int  max_sf;            /* Ende nach so vielen Unterrahmen der BS-Sendezeitbasis */
    int  ptt_tail;          /* UE: PTT.tail (>= 34 mit Sendetiefpass) */
    int  hand;              /* UL: Anmeldung von Hand (1) oder echter Ablauf (0) */
    int  ta_korr;           /* UE: Zuschlag zum Zeitvorhalt wie "hnap_pl --ta-korr N" (negativ = später senden) */
    int  rueckfall;         /* UE: cfg.dl_rueckfall (-1 = Vorgabe der Software, 0 = aus) */
    uint32_t ng_cfg;        /* NG_CFG beider Seiten (Betriebswert 0x302) */
    int  rst_alt;           /* 1: cfg.rst_beim_start = 0 auf beiden Seiten (Startfolge bis M2, Läufe neu_*_alt) */
    int  schonfrist;        /* UE: cfg.dl_schonfrist (-1 = Vorgabe der Software) */
    char out[512];          /* Präfix der Ausgabedateien */
    char plan[512];         /* Ablaufplan ("" = keiner) */
} glue_cfg;

/* ---------------- vom Rahmen bereitgestellt (m2_main.cpp) ---------------- */
uint64_t sim_cycle(void);                 /* steigende clk-Flanken seit Start */
long     sim_bs_k(void);                  /* laufender Unterrahmen der BS-Sendezeitbasis (Frame*8 + sf), -1 vor Start */
int      sim_bs_sym(void);
long     sim_bs_p(void);                  /* Sendesymbole der BS seit dem Start (läuft über einen Neustart weiter) */
void     sim_request_stop(const char *why);
void     sim_log(const char *fmt, ...);   /* Zeile in die Mitschrift ("<cycle> ...") */
uint32_t sim_rnd(void);                   /* feste Zufallsfolge des Laufs (seed) */
/* Eingriffe (Aktionen M des Ablaufplans); Richtung r: 0 = DL (BS -> UE), 1 = UL */
void     sim_kanal(int r, double esn0_db, double gain_db, double cfo_hz);   /* esn0 >= 100: ohne Rauschen */
void     sim_aus(int r, int on);          /* Richtung stumm (Signal 0, Rauschen bleibt) */
void     sim_pause(int inst, int n);      /* n Abtaststrobes der Instanz aussetzen (tb_lost, tb_restart) */
void     sim_stau(int inst, int on);      /* Paketstrom 0xA6 vor der RXQ anhalten */
/* periodische komplexe Verstärkung der Richtung r (Streckenmodell, ng/funk/m1_2026-11-27): mit phi = 2 pi f t
 * g = (1 + a1 e^{j phi} + am1 e^{j(pm1 - phi)} + am2 e^{j(pm2 - 2 phi)}) / Effektivwert; f = 0: aus */
void     sim_schwund(int r, double f_hz, double a1, double am1, double pm1, double am2, double pm2);
/* TAP-Ersatz (m2_tap.c -> m2_glue.c): ein von der MAC der Instanz inst abgelieferter Rahmen */
void     glue_tap_rx(int inst, const uint8_t *b, unsigned len);
/* TAP-Ersatz: der nächste Aufruf von tap_init gehört der Instanz inst (Neustart der Software einer Seite) */
void     m2_tap_naechster(int inst);

/* ---------------- von der C-Seite bereitgestellt (m2_glue.c) ---------------- */
void glue_init(const glue_cfg *c);
void glue_sw_main(int inst);              /* Koroutine der Software für Instanz inst */
void glue_bs_symbol(long k, int sym);     /* Beginn eines BS-Sendesymbols (Verkehr, Ablaufplan, Ende des Laufs) */
int  glue_stop(void);
void glue_final(void);

#ifdef __cplusplus
}
#endif
#endif
