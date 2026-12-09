/* sim_core.h - Naht zwischen dem Verilator-Rahmen (ap50_main.cpp, pl_io_sim.cpp) und der C-Seite der
 * Kosimulation (cosim_glue.c, PS-Software sw/, unveraenderte HNAP-Quellen). Reines C.
 *
 * Betriebsarten (mode):
 *   PP  Instanz 0 = PL-BS, Instanz 1 = PL-UE; Kanal DAC -> ADC bei 2,048 MS/s (tb/common/chan_model)
 *   PR  Instanz 0 = PL-BS, Gegenstelle unveraenderte C-Referenz UE (phy_ue.c + mac_ue.c) ueber Ratenwandler
 *   RP  Gegenstelle unveraenderte C-Referenz BS (phy_bs.c + mac_bs.c, Scheduler wie test_mac), Instanz 0 = PL-UE
 */
#ifndef AP50_SIM_CORE_H
#define AP50_SIM_CORE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { MODE_PP = 0, MODE_PR = 1, MODE_RP = 2 };

typedef struct {
    int  mode;
    int  scen;              /* Szenario (cosim_glue.c, SC_*) */
    int  mcs;               /* MCS beider Richtungen (fest gesetzt wie test_mac.c:88-99) */
    int  nsf;               /* Messfenster in Subframes ab dem Ursprung */
    long origin_g;          /* globales BS-Symbol von g_rel = 0 */
    int  sched_sym, latch_lead;
    int  rx_off, ul_off;
    int  par1, par2, par3;  /* szenarioabhaengig */
    int  max_sf;            /* Abbruch nach so vielen Subframes ab Ursprung */
    char out[512];          /* Mitschrift */
} glue_cfg;

/* ---------------- vom Rahmen bereitgestellt (ap50_main.cpp) ---------------- */
uint64_t sim_cycle(void);                 /* steigende clk-Flanken seit Start */
long     sim_bs_g_abs(void);              /* laufendes BS-Sendesymbol (PP/PR: Instanz 0; RP: Referenz-BS) */
int      sim_bs_smp(void);                /* Abtastwert im Symbol */
void     sim_set_ul_cut(int on);          /* PP: UL-Kanal (UE -> BS) unterbrechen */
void     sim_request_stop(const char *why);
void     sim_log(const char *fmt, ...);   /* Zeile in die Mitschrift ("<cycle> ...") */
/* Empfangsabtastwert (256 kS/s am Kern, ant_*) mit Index t_abs[15:0], wie ihn der Rahmen bei tb_stb gesehen hat;
 * 0, wenn nicht (mehr) vorhanden */
int      sim_ant_lookup(int inst, uint16_t t16, int16_t *i, int16_t *q);

/* ---------------- von der C-Seite bereitgestellt (cosim_glue.c) ---------------- */
void glue_init(const glue_cfg *c);
void glue_sw_main(int inst);              /* Koroutine der Software fuer Instanz inst */
void glue_bs_symbol(long g_abs);          /* Beginn von BS-Sendesymbol g_abs (Verkehr, feste MCS, Szenario) */
void glue_ref_bs_tx(int16_t *i, int16_t *q);              /* RP: ein Symbol der Referenz-BS (68 x I12) */
void glue_ref_bs_rx(const int16_t *i, const int16_t *q);  /* RP: ein Symbol zur Referenz-BS */
void glue_ref_ue_step(const int16_t *i, const int16_t *q, int16_t *oi, int16_t *oq);  /* PR */
void glue_snapshot(int side);             /* 0 BS-Statistik, 1 UE-Statistik */
int  glue_stop(void);                     /* Software soll aufhoeren */
void glue_final(void);

#ifdef __cplusplus
}
#endif
#endif
