/* c3_sim.h - Naht zwischen dem Verilator-Rahmen (c3_main.cpp, pl_io_sim.cpp) und der C-Seite des Prüfstands C3
 * (c3_glue.c: hnap_ng im Musterbetrieb und mit MAC, fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c). Reines C. Kopie von
 * ng/tb/c2/c2_sim.h (Arbeitspaket C3.14), unverändert bis auf die Namen: die Einstellungen von C3 (Stufe, Kode, Systemblock,
 * NG_SYNC) stehen wie die von C2 als Aktion im Ablaufplan ("0 0 B c3cfg …", Kopf von c3_glue.c). Herkunft (c2_sim.h):
 * Kopie von ng/tb/c1/c1_sim.h (Arbeitspaket C2.12): glue_cfg ist unverändert – die Einstellungen von C2 (Töne, Wiederholung,
 * Quittungsart, Schwellen) stehen als Aktion "0 0 B c2cfg …" im Ablaufplan (Kopf von c2_glue.c), damit der Rahmen
 * c2_main.cpp keine neuen Schlüssel braucht.
 *
 * Szenario (scen): MUSTER = Instanz 0 BS, Instanz 1 UE, beide mit hnap_ng --muster ART (C1.11). MAC (C1.15/C1.16, nur im
 * Kompilat Vtb_mac mit HNAP_NG_MAC = 1, bau_mac.sh): beide Seiten mit der neuen MAC (ng/mac/src) über die Andockschicht,
 * TAP-Ersatz mit Rahmenbuch c2_tap.c; Aktionen des Ablaufplans dafür im Kopf von c2_glue.c.
 * Ablaufplan (plan = Datei, je Zeile "K SYM WER AKTION ARGUMENTE", ausgeführt beim Sendesymbol (K, SYM) der BS):
 *   WER = B (Koroutine der BS-Software), U (des UE) oder M (sofort, im Rahmen). Aktionen in c2_glue.c.
 */
#ifndef NG_TB_C3_SIM_H
#define NG_TB_C3_SIM_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { SC_MUSTER = 0, SC_MAC = 1 };

typedef struct {
    int  scen;
    int  stufe;             /* Stufe des Musters (hnap_ng --stufe) */
    int  rx_off, ul_off;    /* RX_OFFSET_SMP der BS, UL_OFFSET_SMP des UE */
    int  n_cap;             /* (M2, unbenutzt) */
    int  max_sf;            /* Ende nach so vielen Unterrahmen der BS-Sendezeitbasis */
    int  ptt_tail;          /* PTT.tail beider Seiten (>= 34 mit Sendetiefpass) */
    int  hand;              /* (M2, unbenutzt) */
    int  ta_korr;           /* (M2, unbenutzt) */
    int  rueckfall;         /* (M2, unbenutzt) */
    uint32_t ng_cfg;        /* NG_CFG beider Seiten (hnap_ng: 0x312) */
    int  rst_alt;           /* 1: cfg.rst_beim_start = 0 */
    int  schonfrist;        /* (M2, unbenutzt) */
    /* C1: Musterbetrieb (hnap_ng --muster ART --stufe S --al A --kand K --ek EK, UE --ta N) */
    int  muster;            /* 1 dl, 2 ul, 3 beide (PL_C1_*) */
    int  al;                /* BS: 0 … 3 */
    int  kand;              /* BS: -1 oder 0 … 4 */
    int  ue_al;             /* UE: -1 folgt dem Wort, sonst 0 … 3 */
    int  ue_kand;           /* UE: -1 oder 0 … 4 */
    int  ek;                /* Kennung */
    int  ta;                /* UE: TIMING_ADVANCE */
    char out[512];          /* Präfix der Ausgabedateien */
    char plan[512];         /* Ablaufplan ("" = keiner) */
} glue_cfg;

/* ---------------- vom Rahmen bereitgestellt (c3_main.cpp) ---------------- */
uint64_t sim_cycle(void);                 /* steigende clk-Flanken seit Start */
long     sim_bs_k(void);                  /* laufender Unterrahmen der BS-Sendezeitbasis (Frame*8 + sf), -1 vor Start */
int      sim_bs_sym(void);
long     sim_bs_p(void);                  /* Sendesymbole der BS seit dem Start */
void     sim_request_stop(const char *why);
void     sim_log(const char *fmt, ...);   /* Zeile in die Mitschrift ("<cycle> ...") */
uint32_t sim_rnd(void);                   /* feste Zufallsfolge des Laufs (seed) */
/* Eingriffe (Aktionen M des Ablaufplans); Richtung r: 0 = DL (BS -> UE), 1 = UL */
void     sim_kanal(int r, double esn0_db, double gain_db, double cfo_hz);   /* esn0 >= 100: ohne Rauschen */
void     sim_aus(int r, int on);          /* Richtung stumm (Signal 0, Rauschen bleibt) */
void     sim_pause(int inst, int n);      /* n Abtaststrobes der Instanz aussetzen (tb_lost, tb_restart) */
void     sim_stau(int inst, int on);      /* Paketstrom NG vor der RXQ anhalten */
void     sim_slot_halt(int inst, int on); /* C1.16: ng_rx_slot der Instanz nimmt keinen Schlitzauftrag an (tb_c3.v slot_halt) */
void     sim_schwund(int r, double f_hz, double a1, double am1, double pm1, double am2, double pm2);
void     sim_versatz(int r, int n);       /* C4.16: zusätzliche Verzögerung der Richtung um n ganze Abtastwerte (0 … 15) */
/* TAP-Ersatz von M2 (hier unbenutzt, nur für den Binder des kopierten Rahmens) */
void     glue_tap_rx(int inst, const uint8_t *b, unsigned len);
void     m2_tap_naechster(int inst);

/* ---------------- von der C-Seite bereitgestellt (c3_glue.c) ---------------- */
void glue_init(const glue_cfg *c);
void glue_sw_main(int inst);              /* Koroutine der Software für Instanz inst */
void glue_bs_symbol(long k, int sym);     /* Beginn eines BS-Sendesymbols (Ablaufplan, Ende des Laufs) */
int  glue_stop(void);
void glue_final(void);

#ifdef __cplusplus
}
#endif
#endif
