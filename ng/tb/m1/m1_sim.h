/* m1_sim.h - Naht zwischen dem Verilator-Rahmen (m1_main.cpp, pl_io_sim.cpp) und der C-Seite der Generalprobe M1
 * (m1_glue.c: PS-Software aus fpga_ng/sw mit unveränderter HNAP-MAC). Reines C. Vorlage: fpga_ng/tb/ap50/sim_core.h.
 *
 * Szenarien (scen):
 *   MUSTER  Instanz 0 = BS mit Prüfmuster in allen DL-Schlitzen (pl_cfg.ng_muster = Stufe, wie "hnap_pl -r bs
 *           --ng-muster STUFE"), Instanz 1 = UE mit der unveränderten Software ("hnap_pl -r ue"); das UE nimmt
 *           nebenher Aufnahmen mit hnap_iqcap (wie das Werkzeug iqcap am Gerät).
 *   UL      beide Seiten mit der unveränderten MAC ("hnap_pl -r bs" / "-r ue"); weil das UE in M1 keine DL-Daten
 *           dekodiert, setzt der Prüfstand die Anmeldung am UE von Hand (Nutzernummer, Zeitvorhalt), danach laufen
 *           ULCTRL und UL-Schlitze über die MAC.
 */
#ifndef NG_TB_M1_SIM_H
#define NG_TB_M1_SIM_H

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
    uint32_t ng_cfg;        /* NG_CFG beider Seiten (Betriebswert 0x302) */
    char out[512];          /* Präfix der Ausgabedateien */
} glue_cfg;

/* ---------------- vom Rahmen bereitgestellt (m1_main.cpp) ---------------- */
uint64_t sim_cycle(void);                 /* steigende clk-Flanken seit Start */
long     sim_bs_k(void);                  /* laufender Unterrahmen der BS-Sendezeitbasis (Frame*8 + sf), -1 vor Start */
int      sim_bs_sym(void);
void     sim_request_stop(const char *why);
void     sim_log(const char *fmt, ...);   /* Zeile in die Mitschrift ("<cycle> ...") */
uint32_t sim_rnd(void);                   /* feste Zufallsfolge des Laufs (seed) */

/* ---------------- von der C-Seite bereitgestellt (m1_glue.c) ---------------- */
void glue_init(const glue_cfg *c);
void glue_sw_main(int inst);              /* Koroutine der Software für Instanz inst */
void glue_bs_symbol(long k, int sym);     /* Beginn eines BS-Sendesymbols (Verkehr, Ende des Laufs) */
int  glue_stop(void);
void glue_final(void);

#ifdef __cplusplus
}
#endif
#endif
