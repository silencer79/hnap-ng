/* phy_pl.h - Andockschicht der unveraenderten HNAP-MAC an die PL-PHY (ARCH §2.3, §8, §9; PLAN AP-50)
 *
 * Die MAC (H/mac/mac_*.c, unveraendert) ruft dieselben Funktionen wie mit der Software-PHY auf
 * (H/phy/phy_bs.h:78-82, H/phy/phy_ue.h:100-105) und greift direkt in die Strukturen PhyBS_s/PhyUE_s
 * (ARCH §9, Tabelle "Zugriff der Referenz"). Diese Schicht stellt genau diese Strukturen als Schatten bereit
 * (erstes Element von pl_bs/pl_ue) und spiegelt sie in die Register der PL; Empfangenes kommt aus der RXQ.
 *
 * Dateien: phy_pl_bs.c (BS), phy_pl_ue.c (UE), pl_common.c (gemeinsam: RXQ, Register, Kontext-Handles),
 * pl_tbs.c (get_tbs_size/get_ulctrl_slot_size als Konstantentabelle), pl_fs_shim.c (eigenes
 * ofdmframesync_destroy: Nutzer entfernen ohne MAC-Patch), pl_event_loop.c (Interrupt-Schleife).
 *
 * HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.5-§1.7): die Datenschlitze sind NG-Schlitze mit 15 Stufen. Die MAC
 * arbeitet weiter mit einem "mcs"-Wert, hier ein Index 0 ... 14 in die Index-Tafel (pl_tbs.c); an die PL geht die
 * Stufe (TX_DESC.stufe, USERTAB.ul_stufe, UE_ID.stufe_dl). Datenpakete kommen als RXQ-Pakete 0xA6 mit 5 Kopfworten,
 * Steuerkanäle weiter als 0xA5. Der Bitstrom muss FEATURES[5] (NG) melden, sonst bricht pl_init_common ab.
 *
 * HNAP-NG Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §3, §4; Naht ng/fpga/c1_naht.md §8): zweites Programm hnap_ng
 * (hnap_ng_main.c, Andockschicht phy_ng_bs.c/phy_ng_ue.c ohne Schatten der alten MAC) mit NG_CFG.sw_en = 1: Pakete 0xA7
 * mit sechs Kopfworten, Steuerworte als Ring im TXMEM, SW_TAB, RX_DESC, NG_UE_ID, NG_KTX, Tafel symtab_ng2. Die Typen und
 * Prototypen dazu stehen am Ende dieser Datei (Abschnitt "HNAP-NG Stufe C"); hnap_pl nutzt davon nichts.
 *
 * Meilenstein C2 (ng/fpga/einbau_plan_c.md §5.2 Zeile C2.12; Naht ng/fpga/c2_naht.md §9, §6, §7): Wiederholung (NG_CFG.harq_en)
 * und Töne T1/T2 (NG_CFG.ton_en, Tafel symtab_ng3). Abschnitt "Meilenstein C2" am Ende dieser Datei: Paket 0xA7 Typ 8, UE_TON,
 * NG_TON, NG_HARQ, CNT_TON, CNT_HARQ_KOMB, Musterbetrieb mit Tönen, Zähler der Andockschicht. Alles Neue ist angefügt; mit
 * harq_en = ton_en = 0 (pl_ng_cfg_c1) schreibt und liest die Andockschicht keines der neuen Register und verhält sich wie im
 * Stand C1 (dieselbe Folge der Registerzugriffe, dieselben Zeilen).
 *
 * Meilenstein C3 (ng/fpga/einbau_plan_c.md §5.3 Zeile C3.14; Naht ng/fpga/c3_naht.md §12, §9, §10, §13): Systemblock, Anfrage,
 * NG_SYNC, Steuerworte mit Kode T3, Tafel symtab_ng4. Abschnitt "Meilenstein C3" am Ende dieser Datei. Alles hängt am neuen
 * Schalter pl_cfg.c3 (pl_cfg_default: 0). Mit c3 = 0 – so bauen ng/tb/c1 und ng/tb/c2 die Andockschicht weiter gegen die
 * Stände C1/C2 (NG_RTL) – schreibt und liest die Andockschicht keines der neuen Register, die Worte bleiben im Kode T2 mit
 * SW_TAB.ring_l = 72, und jede Zeile bleibt, wie sie war. ENTSCHEIDUNG (Abweichung von der Naht §12 "Start", Grund ebenda):
 * die Prüfung "nur mit VERSION >= 5.0 und FEATURES[10]" (pl_c3_bitstrom) macht pl_init_common nur mit c3 = 1; das Programm
 * hnap_ng setzt c3 = 1 immer und bricht an jedem älteren Bitstrom ohne Schreibzugriff ab (hnap_ng_main.c). So bleiben die
 * Systemproben ng/tb/c1 und ng/tb/c2 mit der lebenden Andockschicht gegen ng/stand/c2_rtl lauffähig (Naht §1 Nr. 1).
 * C3-Nachtrag (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20", A1/A2): Umschaltung von SYNC_THR am UE
 * (pl_cfg.sync_thr_s3), fester Wert an der BS, Tontafel 4 ohne ra_alt (pl_tontafel) – alles im Abschnitt "Meilenstein C3",
 * Unterabschnitt "C3-Nachtrag", und nur mit c3 wirksam.
 */
#ifndef HNAP_PHY_PL_H
#define HNAP_PHY_PL_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "pl_io.h"
#include "hnap_regs.h"
#include "phy/phy_bs.h"
#include "phy/phy_ue.h"
#include "mac/mac_bs.h"
#include "mac/mac_ue.h"

#ifdef __cplusplus
extern "C" {
#endif

/* IRQ_STATUS-Bits (ARCH §8.2) */
#define PL_IRQ_SF_TICK   (1u << 0)
#define PL_IRQ_RXQ_NE    (1u << 1)
#define PL_IRQ_DLCTRL    (1u << 2)
#define PL_IRQ_RACH      (1u << 3)
#define PL_IRQ_SYNC_GAIN (1u << 4)
#define PL_IRQ_SYNC_LOSS (1u << 5)
#define PL_IRQ_LATE      (1u << 6)
#define PL_IRQ_ERR       (1u << 7)
#define PL_IRQ_FEC_DONE  (1u << 8)
#define PL_IRQ_SMP_TICK  (1u << 9)
#define PL_IRQ_TRIG      (1u << 10)

/* RXQ-Pakettypen (ARCH §8.3) */
enum { PL_PKT_DL_UNI = 0, PL_PKT_DL_BRC = 1, PL_PKT_SYNCINFO = 2, PL_PKT_DLCTRL = 3, PL_PKT_UL_DATA = 4,
       PL_PKT_ULCTRL = 5, PL_PKT_ASSOC = 6, PL_PKT_SYNCEV = 7, PL_PKT_TRACE = 14, PL_PKT_OVF = 15 };

#define PL_PKT_MAXBYTES 4096

/* ------------------------------------------------------------------ HNAP-NG Stufe A */
#define PL_NG_STUFEN   HNAP_TBS_COUNT      /* Stufen 0 ... 14 (ng/sim/stufen.py, ng_regs.yaml txmem.tbs_bytes) */
#define PL_NG_KEINE    0xFFu               /* kein gültiger Index bzw. keine gültige Stufe */

unsigned pl_ng_stufe(unsigned idx);        /* MAC-Index -> Stufe: 0 -> 2, 1 -> 0, 2 -> 1, n >= 3 -> n */
unsigned pl_ng_index(unsigned stufe);      /* Stufe -> MAC-Index (Umkehrung) */
unsigned pl_ng_tbs_bytes(unsigned stufe);  /* Paketgröße in Byte inkl. CRC16 (= TXMEM-Länge), 0 bei ungültig */
int      pl_ng_tafel_pruefen(void);        /* 0 = pl_tbs.c passt zu HNAP_TBS_BYTES_INIT und Tafel ist umkehrbar */

/* Vorgaben für das Gerät (Stand M2, ng/fpga/einbau_m2.md §8): der Sendetiefpass G33 läuft 34 Abtastwerte nach
 * (17 Laufzeit + 17 Auslauf), PTT muss so lange anstehen (einbau_m1.md §5; ng/tb/tx_top Lauf ue). Die Laufzeit vom
 * Kernausgang bis zum Kerneingang beträgt mit Ratenwandlern und G33 35 Abtastwerte je Richtung (18 + 17; ng/tb/m1 Lauf
 * top14: rach_timing = doppelte Streckenlaufzeit bei RX_OFFSET_SMP = UL_OFFSET_SMP = 35); im Kernbetrieb der
 * Prüfstände ohne Ratenwandler 17. Der AD9361 kommt am Gerät dazu: er zeigt sich als rach_timing > 0 (nachmessen:
 * Zeile "[PL BS] RA ..." der BS bzw. TIMING_ADVANCE am UE; Sollbereich 0 ... 32, ARCH §5.2/R4). */
#define PL_DL_RUECKFALL    24u
#define PL_PTT_LEAD        68u
#define PL_PTT_TAIL        34u
#define PL_OFFSET_GERAET   35
/* UE (nach dem Funkversuch M2, ng/funk/m2_2026-11-28 Befund 1): weist die BS dem angemeldeten UE in so vielen
 * empfangenen DLCTRL in Folge nichts zu (kein ULCTRL, kein UL-Schlitz, kein Unicast-DL-Schlitz), kennt sie es nicht mehr
 * (Neustart der BS-Software). Eine BS, die das UE kennt, weist ihm in jedem Rahmen einen ULCTRL-Schlitz zu
 * (H/mac/mac_bs.c:527-531), 24 DLCTRL sind drei Rahmen. Die MAC des UE merkt es selbst erst nach TMR_USER_INACTIVE =
 * 200 Scheduler-Läufen (H/mac/mac_ue.c:202) und gar nicht, solange die neue BS Broadcast sendet (mac_ue.c:288 setzt
 * last_assignment bei jedem empfangenen Kanal, auch Broadcast). */
#define PL_ANMELDUNG_VERLOREN 24u
/* Zeitlage des UL an der BS (tau8 je Paket 0xA6, 1/8 Abtastwert, > 0 = zu spät): Fenster der BS laut Systemprobe
 * (ng/fpga/einbau_m2.md §8) brauchbar -16 ... +8, Mitte -4; gewarnt wird außerhalb -12 ... +4 (Mittel über 10 s).
 * +1 im Zeitvorhalt verschiebt tau um -8 (Funkversuch M2: TA 13/14/15 -> tau +11/+3/-5). */
#define PL_TAU_MITTE      (-4)
#define PL_TAU_WARN_MIN   (-12)
#define PL_TAU_WARN_MAX   4
#define PL_TAU_GUT_MIN    (-16)
#define PL_TAU_GUT_MAX    8
#define PL_TAU_MIN_PAKETE 20u

/* TX_DESC-Byte je Slot {valid, stufe[3:0], rv[1:0], 0} (ARCH §8.2); rv = 0 bis Stufe B */
static inline uint32_t pl_ng_desc_byte(unsigned stufe, unsigned rv)
{
    return HNAP_TX_DESC0_VALID0_MASK | HNAP_FLD_PREP(HNAP_TX_DESC0_STUFE0, stufe) | HNAP_FLD_PREP(HNAP_TX_DESC0_RV0, rv);
}

/* ein RXQ-Paket (ARCH §8.3): 0xA5 (4 Kopfworte, Steuerkanäle), 0xA6 (5 Kopfworte, NG-Datenpakete) oder – nur mit
 * NG_CFG.sw_en = 1 (hnap_ng, Stufe C) – 0xA7 (6 Kopfworte: W0–W4 wie 0xA6, dazu W5; ng/fpga/c1_naht.md §7.5, §7.6) */
typedef struct {
    uint32_t w[6];          /* w[5] nur bei 0xA7, sonst 0 */
    int      ng;            /* 1 = NG-Paket 0xA6 oder 0xA7 */
    unsigned type, userid, mcs, crc_ok, len;
    unsigned frame, sf, slot, kind, parity, flags;
    int32_t  cfo;
    int      timing;        /* s16 (nur 0xA5) */
    unsigned rssi_hi;       /* E[37:22] */
    /* nur 0xA6/0xA7 (sonst stufe = PL_NG_KEINE, Rest 0) */
    unsigned stufe, rv, syn_ok, durchlaeufe;
    int      tau;           /* s16 Zeitlage in 1/8 Abtastwert */
    unsigned sum_yg, sum_yu;/* Mantissen Σ|Y|² gerade/ungerade Träger des REF, gemeinsamer Exponent */
    /* nur 0xA7 (c = 1; sonst alles 0): Felder von W5 (HNAP_RXQ_NG_W5_*). Typ 10: kennung = EK des UE, verloren, maske
     * (gehörte SE); W1.crc_ok = mindestens ein Treffer, W1.durchlaeufe = Zahl der ausgewerteten Kandidaten */
    int      c;
    unsigned kennung, prozess, neu, sendungen, platz, verloren, maske;
    uint8_t  b[PL_PKT_MAXBYTES];
} pl_pkt;

/* Konfiguration (Registerwerte beim Start; Pflichtschritte ARCH §8.2-§8.4 [Stufe 1]) */
typedef struct {
    uint32_t rate_shift;     /* RATE_SHIFT, Betriebswert 0x0E0D (W7: Reset 0) */
    uint32_t ptt;            /* PTT, Betriebswert lead = 68, tail = 34 (PL_PTT_LEAD, PL_PTT_TAIL) */
    unsigned sched_sym;      /* SCHED.SCHED_SYM (40) */
    unsigned latch_lead;     /* SCHED.LATCH_LEAD (>= 2) */
    unsigned smp_tick_n;     /* SCHED.SMP_TICK_N (136) */
    int      rx_offset_smp;  /* RX_OFFSET_SMP (wirkt nur an der BS), Vorgabe PL_OFFSET_GERAET */
    int      ul_offset_smp;  /* UL_OFFSET_SMP (wirkt nur am UE), Vorgabe PL_OFFSET_GERAET */
    int      ta_korr;        /* AP-60 (UE): Zuschlag zum Zeitvorhalt der MAC in Abtastwerten, wirkt erst nach der Anmeldung
                              * (negativ = spaeter senden); ein UL_OFFSET_SMP gleicht die BS dagegen ueber rach_timing aus */
    uint32_t compat;         /* COMPAT */
    uint32_t sync_thr;       /* SYNC_THR, 0 = Resetwert stehen lassen */
    int8_t   rxgain, txgain; /* BS_SYNCINFO (Sync-Info der BS, H/phy/phy_bs.c:135-136) */
    int      set_rf_enable;  /* 1: CTRL.rf_enable selbst setzen (sonst hnap_up.sh) */
    int      check_symtab;   /* 1: SYMTAB gegen die Tabelle symtab_ng1 prüfen und schreiben */
    unsigned rx_ring_trig;   /* RING_CTRL[3:1] (0 = kein Trigger) */
    unsigned dl_rueckfall;   /* UE: nach so vielen Unicast-Paketen 0xA6 der eigenen DL-Stufe in Folge mit falscher
                              * Prüfsumme auf die DL-Stufe vor dem letzten Wechsel zurück (und nach weiteren so vielen
                              * wieder hin), bis ein Paket stimmt; 0 = aus. Vorgabe PL_DL_RUECKFALL (phy_pl_ue.c) */
    uint32_t ng_cfg;         /* NG_CFG, Pflichtschritt (Reset 0); Betriebswert pl_ng_cfg_default() = 0x302 */
    int      ng_muster;      /* BS: -1 aus, sonst Stufe des Prüfmusters in allen DL-Schlitzen (--ng-muster) */
    int      rst_beim_start; /* 1 (Vorgabe): pl_init_common setzt CTRL.rst_tx/rst_rx/rst_tb/rst_fifo einmal, bevor es die
                              * Register schreibt - Neustart der Software ohne neuen Hochlauf (Funkversuch M2 Befund 1).
                              * 0 nur für den Prüfstand (ng/tb/m2, Läufe neu_*_alt: Verhalten bis M2) */
    unsigned anmeldung_verloren; /* UE: so viele DLCTRL in Folge ohne eigene Zuweisung -> Anmeldung verloren, neuer RA
                              * (PL_ANMELDUNG_VERLOREN); 0 = aus */
    unsigned dl_schonfrist;  /* UE: nach einem Wechsel der DL-Stufe so viele DLCTRL lang keine Fehlpakete für die
                              * Rückfallregel zählen. Vorgabe 0: eine Schonfrist hilft nicht (ng/tb/m2 Läufe rf_a … rf_d,
                              * ng/fpga/einbau_m2.md §10); nur für den Prüfstand */
    uint32_t ng_ton;         /* C2, BS: NG_TON {xm, xn, c16}; 0 = Vorgabe 128/36/60 = 0x003C2480 (pl_init_common schreibt das
                              * Register nur, wenn ng_cfg harq_en oder ton_en trägt; hnap_ng --ng-ton) */
    /* ab C3 (angefügt; pl_cfg_default: alles 0 = Verhalten wie C2 – Abschnitt "Meilenstein C3" unten) */
    int      c3;             /* 1 = Programm des Stands C3: Start nur mit pl_c3_bitstrom (VERSION >= 5.0, FEATURES[10]) statt der
                              * Prüfungen auf FEATURES[5]/[7]/[8]; Tafel symtab_ng4; NG_SYNC;
                              * NG_UE_ID = ng_ue_id; ohne die Schreibzugriffe auf BS_SYNCINFO, UE_ID, ASSIGNp, UE_ULCTRL, USERTAB
                              * (c3_naht.md §12 "Start"); Steuerworte mit Kode T3 (Ring 108 bit) */
                             /* C3.20: ra_alt (Stufe 1, "hnap_ng --ra-alt") entfällt */
    uint32_t ng_sync;        /* nur mit c3: NG_SYNC beim Start (0 = Vorgabe pl_ng_sync_wert(16, 4, 1) = 0x0001_0410) */
    uint32_t ng_ue_id;       /* nur mit c3: NG_UE_ID beim Start (vor CTRL, mit sb_lesen; c3_naht.md §12 "Start") */
    unsigned neusuche_sf;    /* nur mit c3, UE: so viele Steuerbereiche in Folge ohne Signal (SREF unter
                              * PL_C3_SIGNAL_MIN_DB oder Paket verloren) -> pl_sync_neu, einmal je Verlust; 0 = nie
                              * (c3_naht.md §12, Y11; hnap_ng --neusuche, Vorgabe dort PL_C3_NEUSUCHE_SF) */
    /* ab C3-Nachtrag (C3.14n, angefügt; pl_cfg_default: 0) */
    int      sync_thr_s3;    /* nur mit c3, UE: 1 = SYNC_THR umschalten (S3, c3_naht.md "Entschieden am 2026-11-29 08:20" A1):
                              * sync_thr = PL_SYNC_THR_FREI beim Start, PL_SYNC_THR_SYNCHRON nach der ersten angenommenen
                              * Akquisition (IRQ_STATUS.sync_gain), PL_SYNC_THR_FREI nach jedem Verlust (sync_loss) und vor
                              * jeder erzwungenen Neusuche (phy_ng_ue.c ue_sync_thr). 0 = sync_thr bleibt fest. Gesetzt von
                              * pl_sync_thr_einstellen (Abschnitt "Meilenstein C3") */
    /* ab C4 (C4.13, angefügt; pl_cfg_default: alles 0 = Stand C3 – Abschnitt "Meilenstein C4") */
    int      c4;             /* 1 = Bitstrom des Stands C4 (pl_c4_bitstrom: VERSION >= 6.0 und FEATURES[9]); 0 = kein Zugriff
                              * auf die Register des Stands C4, alles wie C3 */
    uint32_t ng_ktx_cfg;     /* nur mit c4: NG_KTX_CFG beim Start (0 = Rücksetzwert pl_ng_ktx_cfg_wert(0, 0, 0, 2, 0)) */
    int      fein;           /* nur mit c4, UE mit MAC: ngm_ue_cfg.fein = 1 – Zeitvorhalt nur noch über NG_TA/NG_STELL_AB,
                              * TIMING_ADVANCE wird nach dem Start nicht mehr geschrieben (c4_naht.md §9 ngm_ue_regs.ta) */
    int      mitteln_opt;    /* nur mit c4, UE: 0 = NG_KTX_CFG.mitteln von der MAC (RM1), 1 = fest aus, 2 = fest ein (--mitteln) */
    /* ab C4b (angefügt; pl_cfg_default 0 = Stand C4a – Abschnitt "Meilenstein C4", C4b) */
    unsigned sond_periode;   /* nur mit c4, BS und UE: Sondierperiode P (--sond; 0 = aus): Tafel symtab_ng5 statt symtab_ng4;
                              * BS: RX_SOND je Plan, ngm_bs_cfg.sond_periode */
    int      gruppen;        /* nur mit c4, BS: Format G (--gruppe 1; ngm_bs_cfg.gruppen) */
    /* ab C4c (angefügt; pl_cfg_default 0 = aus) */
    int      ta_dl;          /* nur mit c4 und fein, UE mit MAC: ngm_ue_cfg.ta_dl (--ta-dl 0|1|-1); nur für die Zeile "[UE] C4" */
    /* ab C4d (angefügt; pl_cfg_default 0 = aus) */
    int      sync_eng;       /* nur mit c4, UE mit MAC (--sync-eng 1): Annahmefenster der Synchronisation 1 Abtastwert; es öffnet
                              * sich auf PL_SYNC_FENSTER, sobald zwei Akquisitionen in Folge dieselbe Lage (± 1) außerhalb melden,
                              * bis zur nächsten angenommenen (ue_sync_wache, phy_ng_ue.c) */
} pl_cfg;

void pl_cfg_default(pl_cfg *c);

/* Zaehler der Andockschicht (Diagnose, von pl_event_loop/hnapctl ausgegeben) */
typedef struct {
    uint64_t irq, irq_sf, irq_rxq, irq_dlctrl, irq_late, irq_err, irq_sync_gain, irq_sync_loss;
    uint64_t pkt[16], pkt_crc_bad[16], pkt_bytes;
    uint64_t sched_runs, sched_late_skip, sched_late_abort, commits, commit_retracted;
    uint64_t ctx_bind, ctx_rebind, ctx_delete, ctx_discard, ctx_timeout;
    uint64_t usertab_wr, ra_sent, assoc_ignored_early, assoc_crc_bad, ovf_marks;
    uint32_t err_status_or;
    /* NG-Datenpakete 0xA6 (pl_stats_ng) */
    uint64_t ng_pkt[16], ng_crc_bad[16];     /* je Stufe */
    uint64_t ng_syn_bad, ng_durchl_sum, ng_snr_n, muster_slots;
    unsigned ng_durchl_max;
    double   ng_snr_sum, ng_snr_min, ng_snr_max, ng_snr_last;   /* dB je Datenzelle */
    int      ng_tau_min, ng_tau_max, ng_tau_last;               /* 1/8 Abtastwert */
    double   ng_cfo_sum, ng_cfo_min, ng_cfo_max, ng_cfo_last;   /* Frequenzablage des Schlitzes in Hz (W2) */
    int64_t  ng_tau_sum;                                        /* Summe der Zeitlagen (für das Mittel) */
    uint64_t ng_bytes_ok;                                       /* Nutzbytes der Pakete mit richtiger Prüfsumme */
    uint64_t dl_rueckfall;                                      /* UE: Wechsel der DL-Stufe durch die Rückfallregel */
    uint64_t anmeldung_verloren;                                /* UE: Anmeldung als verloren erkannt (neuer RA) */
    /* BS: Random Access (bs_assoc) */
    uint64_t ra_n;                                              /* RA-Pakete mit richtiger Prüfsumme */
    int      ra_timing_last, ra_timing_min, ra_timing_max;      /* rach_timing in Abtastwerten */
    /* ERR_STATUS getrennt nach Bit (pl_stats_err): Zahl der Interrupt-Durchläufe, in denen das Bit gesetzt war. Mehrere
     * Ereignisse zwischen zwei Lesezugriffen zählen einmal (W1C); genau zählen nur CNT_TX_SAT, CNT_AFIFO_ERR usw. */
    uint64_t err_bit[8];
} pl_stats;

/* Namen der Bits von ERR_STATUS (ng_regs.yaml): 0 late_commit ... 7 budget */
extern const char *const PL_ERR_NAME[8];

/* Merkstand für die Zwischenzeile der NG-Statistik (pl_stats_ng_zeile): Zählerstände beim letzten Aufruf */
typedef struct {
    uint64_t pkt[16], bad[16], durchl, snr_n, syn_bad;
    double   snr_sum, cfo_sum;
    int64_t  tau_sum;
    uint64_t err_bit[8];
} pl_ng_merk;

/* C3.20: die Strukturen pl_bs/pl_ue und ihre Funktionen (Andockschicht der alten MAC, Programm hnap_pl, phy_pl_bs.c,
 * phy_pl_ue.c) sind entfallen; hnap_pl wird nicht mehr gebaut (Makefile). */

/* ------------------------------------------------------------------ gemeinsam (pl_common.c) */
PhyCommon pl_common_alloc(void);                   /* Schatten von PhyCommon_s (siehe pl_tbs.c) */
int      pl_read_pkt(pl_dev *dev, pl_pkt *p, uint32_t *level);   /* 1 = Paket, 0 = leer, -1 = Formatfehler */
void     pl_write_txmem(pl_dev *dev, unsigned par, unsigned slot, const uint8_t *b, unsigned n);
int      pl_init_common(pl_dev *dev, const pl_cfg *cfg, uint32_t role, uint32_t irq_mask);
int      pl_symtab_check(pl_dev *dev, int write_if_diff);  /* 0 = gleich, n = Zahl der Abweichungen */
const char *pl_pkt_type_name(unsigned t);
void     pl_stats_print(const pl_stats *s, const char *who);

/* HNAP-NG (pl_common.c) */
int      pl_ng_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);  /* 1 = FEATURES[5] und VERSION >= 2.0 */
uint32_t pl_ng_cfg_default(void);                  /* bc_stufe = pl_ng_stufe(0), win_en = txlp_en = 1 */
double   pl_ng_snr_db(unsigned sum_yg, unsigned sum_yu);   /* SNR je Datenzelle, NAN ohne Rauschwert */
void     pl_stats_ng(pl_stats *s, const pl_pkt *p);        /* Messwerte eines 0xA6-Pakets in die Statistik */
void     pl_stats_err(pl_stats *s, uint32_t err_status);   /* gelesenes ERR_STATUS: ODER-Merker und Zähler je Bit */
double   pl_ng_cfo_hz(int32_t dtheta);                     /* Frequenzwort (W2) -> Hz bei 256 kS/s */
/* Zwischenzeile "seit dem letzten Aufruf": Pakete je Stufe, falsche Prüfsummen, Durchläufe, SNR, Ablage, Zeitlage.
 * Schreibt eine Zeile ohne Zeilenende nach buf, merkt sich den Stand in m, liefert die Zahl der neuen Pakete. */
unsigned pl_stats_ng_zeile(const pl_stats *s, pl_ng_merk *m, const char *who, char *buf, size_t len);
/* Prüfmuster eines Schlitzes (n Byte inkl. CRC16): Byte 0-3 = Schlitznummer z (MSB zuerst), Byte i = (z + i) & 0xFF
 * für 4 <= i < n - 2, Byte n-2/n-1 = CRC16 über Byte 0 ... n-3 wie die MAC (lchan_calc_crc, LIQUID_CRC_16) */
void     pl_ng_muster(uint8_t *d, unsigned n, uint32_t z);

/* Zeitlage: liegt die Sendezeitbasis (TB_TX) noch vor dem Latch-Punkt des Ziel-Subframes? */
int      pl_tx_before(uint32_t tb_tx_now, uint32_t ref, unsigned last_sym);

/* ================================================================== HNAP-NG Stufe C, Meilenstein C1 (Arbeitspaket C1.10)
 * Naht: ng/fpga/c1_naht.md §7, §8 (verbindlich); Plan ng/fpga/einbau_plan_c.md §3, §4. Alles hier wirkt nur mit
 * NG_CFG.sw_en = 1 (Programm hnap_ng). hnap_pl schreibt sw_en nie und liest auch einen C1-Bitstrom wie bisher (0xA5/0xA6,
 * symtab_ng1); die bestehenden Funktionen oben verhalten sich für 0xA5/0xA6 unverändert. */
#ifndef HNAP_RXQ_C_MAGIC                 /* bis gen_regs_h.py den Abschnitt rxq_c ausgibt (c1_naht.md §8, §9) */
#define HNAP_RXQ_C_MAGIC        0xA7u
#define HNAP_RXQ_C_HEADER_WORDS 6u
#endif
#ifndef HNAP_RXQ_TYPE_SW
#define HNAP_RXQ_TYPE_SW        10u
#endif
enum { PL_VERL_GUELTIG = 0, PL_VERL_FENSTER, PL_VERL_STAU, PL_VERL_AUFTRAG, PL_VERL_DEKODER };
#define PL_VERL_ARTEN     5u
#define PL_RX_DESC_KEIN   0xF000u             /* RX_DESC-Eintrag "kein Empfang" (Stufe 15) */
#define PL_RING_BYTES     16u                 /* Platz je Ring im TXMEM (c1_naht.md §7.2) */
#define PL_RING_L         72u                 /* Ringlänge T2 (SW_TAB.ring_l) */
#define PL_SB_RING_BYTES  24u                 /* C3: Ring des Systemblocks, 192 bit (c3_naht.md §2.2; hier, weil pl_c1_plan ihn
                                               * trägt – die übrigen C3-Namen im Abschnitt "Meilenstein C3") */
#define PL_SW_EINTRAEGE   3u                  /* Einträge je SW_TAB */
#define PL_SW_KANDIDATEN  5u                  /* 0 SE0, 1 SE1, 2 SE2, 3 SE0+SE1 (AL2), 4 SE0+SE1+SE2 (AL3) */
#define PL_SW_TREFFER_MAX 5u
#define PL_SF_SYM         64u                 /* Symbole je Unterrahmen */
#define PL_SF_RAHMEN      8u                  /* Unterrahmen je Rahmen */
#define PL_C1_SCHED_SYM   50u                 /* SCHED.SCHED_SYM für hnap_ng (Plan §1.3 Nr. 6, §3) */

/* ein Treffer der Blindsuche aus dem Paket Typ 10 (c1_naht.md §7.6: Byte 0–3 block[31:0], Byte 4 block[35:32], Byte 5
 * kand, Byte 6 Kennungsart 0 EK, 1 Rundsendung 0xFFFF, 2 Anmeldeantwort 0xFFFE) */
typedef struct { uint64_t block; unsigned kand, art; } pl_sw_treffer;

/* Zähler der PL für C1 (0x180 … 0x194) und die bisherigen, die die C1-Zeilen nennen */
typedef struct {
    uint32_t treffer, leer, verl[4];          /* CNT_SW_TREFFER, CNT_SW_LEER, CNT_VERLOREN_FENSTER/STAU/AUFTRAG/DEKODER */
    uint32_t late, commit_drop, crc_ok, crc_bad;   /* CNT_LATE, CNT_COMMIT_DROP, CNT_CRC_OK_DATA, CNT_CRC_BAD_DATA */
} pl_c1_zaehler;

/* Messwerte von Paketen (SNR aus W4, Ablage aus W2, Zeitlage aus W3); min/max gelten nur bei n > 0 */
typedef struct {
    uint64_t n, snr_n;
    double   snr_sum, snr_min, snr_max;       /* dB je Datenzelle (pl_ng_snr_db) */
    double   hz_sum, hz_min, hz_max;          /* Ablage in Hz (pl_ng_cfo_hz) */
    int64_t  tau_sum;
    int      tau_min, tau_max;                /* 1/8 Abtastwert */
} pl_c1_mess;

uint32_t pl_ng_cfg_c1(void);                  /* pl_ng_cfg_default() | sw_en = 0x312 (c1_naht.md §8) */
int      pl_c1_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[7] und VERSION >= 3.0 */
const uint16_t *pl_symtab_ng2(void);          /* Tafel symtab_ng2 (gen/symtab_ng2.h) oder NULL, wenn sie beim Übersetzen fehlte */
int      pl_symtab_ng2_pruefen(void);         /* Abweichungen von symtab_ng1 + c1_naht.md §1 Nr. 2 (0 = wie verlangt, -1 = keine Tafel) */
int      pl_symtab_check_tafel(pl_dev *dev, const uint16_t *tafel, int write_if_diff);   /* wie pl_symtab_check, Tafel frei */
int      pl_ng_schlitz_da(int ul, unsigned sf, unsigned s);   /* 1 = Datenschlitz s ist im (UL-)Unterrahmen sf vorhanden */
unsigned pl_pkt_sw(const pl_pkt *p, pl_sw_treffer *t, unsigned max);   /* Typ 10: Treffer aus p->b, liefert ihre Zahl */
void     pl_write_ring(pl_dev *dev, unsigned par, unsigned k, const uint8_t ring[PL_RING_BYTES]);   /* 4 Worte ab
                                                * HNAP_TXMEM_OFFSET(par, 3) + 0x1C0 + 0x10·k */
uint32_t pl_sw_tab_wert(unsigned ring_l, const int kand[PL_SW_EINTRAEGE]);   /* kand[k] < 0: Eintrag k ungültig */
void     pl_write_sw_tab(pl_dev *dev, unsigned par, uint32_t wert);
uint16_t pl_rx_desc_wert(unsigned stufe, unsigned rv, unsigned neu, unsigned platz, unsigned nutzer);
void     pl_write_rx_desc(pl_dev *dev, unsigned par, const uint16_t d[4]);   /* d[s] je UL-Schlitz, _LO dann _HI */
void     pl_write_ng_ue_id(pl_dev *dev, unsigned ek, int associated, int bc);   /* NG_UE_ID = {bc, associated, ek} */
unsigned pl_ktx_lesen(pl_dev *dev, int32_t *dtheta);   /* liefert n (NG_KTX_ST); *dtheta = NG_KTX nur bei n >= 1, sonst 0 */
void     pl_ktx_schreiben(pl_dev *dev, int32_t dtheta);   /* setzt n = 1 */
void     pl_ktx_loeschen(pl_dev *dev);        /* NG_KTX_ST = 0x100 (n = 0) */
int32_t  pl_ng_dtheta_hz(double hz);          /* Hz -> Frequenzwort (Umkehrung von pl_ng_cfo_hz), begrenzt auf s32 */
void     pl_c1_zaehler_lesen(pl_dev *dev, pl_c1_zaehler *z);
void     pl_c1_mess_add(pl_c1_mess *m, const pl_pkt *p);   /* Messwerte eines Pakets (W2–W4) hinzunehmen */
/* "SNR x dB, Ablage y Hz (min … max), tau t/8 (min … max)" bzw. "keine Messwerte" */
int      pl_c1_mess_text(const pl_c1_mess *m, char *buf, size_t len);

/* ------------------------------------------------------------------ Musterbetrieb ohne MAC (Plan §4, §5 Luftprobe 1)
 * Muster der Datenschlitze wie --ng-muster (pl_ng_muster, CRC16 wie die MAC), Zahl z (Byte 0–3, MSB zuerst):
 *   z = rahmen[11:0] << 20 | sf << 16 | slot << 12 | richtung << 8 | stufe   (richtung 0 DL, 1 UL; rahmen = Rahmen des
 *   Senders, wird beim Empfang nicht geprüft, weil BS und UE verschieden zählen)
 * Steuerworte (Format Z, c1_naht.md §7.1): R, Maske, Stufe, harq 0, rv 0; NDI = 8 | kand, kand = Kandidat des ersten Worts
 * des Unterrahmens = der eingestellte (Festlegung: der Musterbetrieb trägt ihn in jedem Wort – das UE rechnet damit dieselben
 * Worte wie die BS (pl_c1_worte) und folgt einer Weiterschaltung der BS ohne eigene Uhr; NDI wirkt in C1 nicht, das PL
 * setzt neu = 1), F = 0 (DL) bzw. 1 (UL, 0 dB). Kennung = EK. */
enum { PL_C1_AUS = 0, PL_C1_DL = 1, PL_C1_UL = 2, PL_C1_BEIDE = 3 };
#define PL_C1_NUTZER   2u                     /* Nutzerindex der UL-Musterschlitze an der BS (RX_DESC.nutzer, W5.kennung) */
#define PL_C1_EK       0x1234u                /* Vorgabe der festen Kennung (--ek) */
typedef struct {
    int      art;            /* PL_C1_* */
    unsigned stufe;          /* 0 … 14 */
    int      al;             /* 1 … 3 fest; 0 = Kandidat je Unterrahmen nach Tafel (pl_c1_worte); -1 = UE: folgt dem Wort */
    int      kand;           /* -1 = aus al, sonst fester Kandidat 0 … 4 des (ersten) Worts */
    unsigned ek;             /* Kennung des UE */
    int      ta;             /* UE: TIMING_ADVANCE in Abtastwerten */
    unsigned dl_maske, ul_maske;   /* Schlitze (Bit s); Schlitze, die der Unterrahmen nicht hat, fallen weg */
    /* ab C2 (angefügt; pl_c1_muster_vorgabe setzt alles auf 0 = Musterbetrieb wie C1): Musterbetrieb mit Tönen, Abschnitt
     * "Meilenstein C2" unten */
    int      ton;            /* 0 = ohne Töne; sonst 1 + Quittungsart: 1 E, 2 B, 3 F (PL_C2_TON_E/B/F) */
    unsigned srton;          /* SR-Ton 8 … 43 (--srton, Vorgabe PL_C2_SRTON = 22; hnap_ng ab C3: PL_C3_SRTON = 8); 0 = keiner */
    unsigned sr_n;           /* UE: alle sr_n Unterrahmen UE_TON.sr setzen (--sr N); 0 = nie */
    /* ab C3 (angefügt; pl_c1_muster_vorgabe setzt alles auf 0 = Musterbetrieb wie C2; Abschnitt "Meilenstein C3"): */
    int      sb;             /* 1 = Systemblock: die BS sendet in jedem Rahmen einen (Felder unten, rahmen = laufende Rahmennummer,
                              * ra_offen = 0 – keine Anmeldung), das UE liest ihn (NG_UE_ID.sb_lesen = 1) und zählt
                              * gültig/falsch (Messpunkt "Fehlerrate des Systemblocks", c3_naht.md §12) */
    unsigned zelle;          /* Zellkennung 1 … 255: BS gesendet, UE erwartet (Inhalt abweichend, wenn nicht gleich) */
    unsigned bs_tx, ra_ziel; /* BS: TX1-Dämpfung und RX-Gain der BS in dB, 0 … 63 (aus -t, -g) */
    unsigned b_kode;         /* BS: Rückzugsfaktor B = 2^b_kode, 0 … 3 */
    unsigned anfrage_n;      /* UE: alle anfrage_n Rahmen eine Anfrage (RA-Burst der neuen Anmeldung, Kennung PL_C3_RA_KENNUNG(ek),
                              * anlass 0) im UL-SF0, ausgelöst beim Steuerbereich von DL-SF1 (N4); 0 = nie. Mit dem TIMING_ADVANCE
                              * des Musters (--ta; für rach_timing ohne Vorhalt --ta 0). Die BS zählt jedes Paket Typ 12. */
    /* ab C4 (angefügt; pl_c1_muster_vorgabe: 0 = wie C3; nur mit pl_cfg.c4): */
    unsigned ta8_ein, ta8;   /* UE: 1 = Zeitvorhalt ta8 in 1/8 über NG_TA/NG_STELL_AB statt TIMING_ADVANCE (--ta8) */
    unsigned pegel;          /* UE: NG_PEGEL in 0,25 dB, 0 … 127 (--pegel) */
    unsigned nutzer;         /* BS (C4.16, Prüfstand): RX_DESC.nutzer der UL-Musterschlitze 1 … 63; 0 = PL_C1_NUTZER wie C3 */
} pl_c1_muster;
typedef struct { unsigned r, kand, maske; } pl_c1_wort;

void     pl_c1_muster_vorgabe(pl_c1_muster *m);       /* AUS, Stufe 2, AL 1, kand -1, EK PL_C1_EK, TA 0, Masken 0xF */
unsigned pl_c1_kand_al(unsigned kand);                /* 1, 1, 1, 2, 3; 0 bei ungültig */
unsigned pl_c1_kand_se(unsigned kand);                /* SE-Maske 1, 2, 4, 3, 7 */
/* Steuerworte des Musters für den Unterrahmen K (fortlaufend, K mod 8 = sf): höchstens 2 (DL-Wort R = 0, UL-Wort R = 1),
 * Rückgabe ihre Zahl; *ohne_u2 = 1, wenn das UL-Wort U2 auslässt (damit das UE in K0 bleibt und SE2 hört) */
unsigned pl_c1_worte(const pl_c1_muster *m, uint32_t K, pl_c1_wort w[2], int *ohne_u2);
uint32_t pl_c1_muster_z(unsigned richtung, unsigned rahmen, unsigned sf, unsigned slot, unsigned stufe);
/* Datenpaket gegen das Muster: 0 richtig, 1 Prüfsumme falsch, 2 Bytes ungleich dem Muster ihrer Zahl z, 3 z passt nicht
 * zu Richtung/Unterrahmen/Schlitz/Stufe des Pakets, 4 verloren (len 0); *z = gelesene Zahl (oder 0) */
int      pl_c1_muster_pruefen(const pl_pkt *p, unsigned richtung, uint32_t *z);

/* Statistik einer Seite von hnap_ng (Zeilen alle 10 s, Abschluss) */
typedef struct {
    /* BS */
    uint64_t plaene, plaene_spaet, worte_al[4], worte_kand[PL_SW_KANDIDATEN], worte_dl, worte_ul, dl_schlitze[15];
    uint64_t ul_erteilt[15];
    /* Empfang der Datenschlitze (BS: UL, UE: DL) je Stufe: richtig / Prüfsumme falsch / Muster falsch / verloren */
    uint64_t rx_ok[16], rx_falsch[16], rx_muster[16], rx_verl[16], rx_verl_art[PL_VERL_ARTEN], rx_fremd;
    pl_c1_mess dat, dat_iv;                    /* Messwerte der Datenpakete (gesamt / seit der letzten Zeile); BS im
                                                * Musterbetrieb: nur Pakete mit richtiger Prüfsumme (phy_ng_bs.c) */
    /* UE: Steuerbereich */
    uint64_t sw_pakete, sw_treffer_pakete, sw_verloren, sw_ohne_paket;
    uint64_t sw_ku;                            /* Pakete Typ 10 der Klasse KU (W5.maske = 011: nach eigener U2-Sendung, C1.11) */
    uint64_t treffer, treffer_kand[PL_SW_KANDIDATEN], treffer_art[4], treffer_al[4], soll_al[4], unerwartet, nicht_lesbar;
    uint64_t ul_schlitze[15], ul_spaet, ktx_korr;
    pl_c1_mess sref, sref_iv;                  /* Messwerte der SREF (Paket Typ 10) */
} pl_c1_stat;

/* Plan eines Unterrahmens an der BS (Muster oder MAC) – die Andockschicht schreibt ihn in der Folge c1_naht.md §8 */
typedef struct {
    uint32_t sfz;                             /* Ziel-Unterrahmen K (fortlaufend) */
    struct { int gueltig; unsigned kand; uint32_t nutz; uint16_t kennung; uint8_t ring[PL_RING_BYTES]; } sw[PL_SW_EINTRAEGE];
    uint16_t rx_desc[4];                      /* je UL-Schlitz, PL_RX_DESC_KEIN = kein Empfang */
    struct { int gueltig; unsigned stufe, rv, len; uint32_t z; const uint8_t *daten;
             /* ab C2 (angefügt): der Schlitz ist einer EK zugeteilt (Quittung möglich; 0 = Rundsendung, Anmeldeantwort);
              * Quittungsart des Nutzers beim Planen (PL_QART_*, PL_QART_BEIDE = Wechsel läuft) */
             int ek; unsigned qart; } dl[4];
    /* ab C3 (angefügt; 0 = wie C2): Systemblock des Plans (gilt nur bei K mod 8 = 0; Ring in TXMEM Parität 0, Schlitz 2 ab
     * Byte 448, SW_TAB.sb_valid/sb_l) und Ringlänge der Worte für SW_TAB.ring_l (0 = PL_RING_L = 72, Kode T3: 108) */
    struct { int gueltig; uint64_t nutz; uint8_t ring[PL_SB_RING_BYTES]; } sb;
    unsigned ring_l;
    /* ab C4b (angefügt; 0 = keine Sondierung): erwartete Sondierung in UL K -> RX_SOND<K mod 2> (nur mit pl_cfg.sond_periode) */
    int      sond_gueltig;
    unsigned sond_nutzer;
} pl_c1_plan;

/* ================================================================== HNAP-NG Stufe C, Meilenstein C2 (Arbeitspaket C2.12)
 * Naht: ng/fpga/c2_naht.md §9 (C-Schnittstelle, wörtlich), §6 (Register), §7 (Pakete), §2.3 (Tonregel des UE-PL).
 * Wirksam nur mit NG_CFG.harq_en bzw. ton_en (pl_ng_cfg_c2) an einem Bitstrom mit FEATURES[8] und VERSION >= 4.0
 * (pl_c2_bitstrom). An einem Bitstrom C1 (VERSION 3.0) läuft hnap_ng wie im Stand C1 weiter und sagt das (hnap_ng_main.c).
 * Entscheidungen dieses Abschnitts, wo Plan und Naht die Einzelheit offen lassen:
 *   - pl_write_ue_ton schreibt immer; "nur bei Änderung" führt der Aufrufer (pl_ngue.ue_ton_wr, phy_ng_ue.c).
 *   - Die Quittungsarten heißen hier PL_QART_* (phy_pl.h bindet keine MAC-Kopfdatei ein); phy_ng_*.c prüfen die Gleichheit
 *     mit NGM_QART_* beim Übersetzen.
 *   - Musterbetrieb mit Tönen (hnap_ng --muster ART --ton E|B|F [--srton T] [--sr N]; pl_c1_muster.ton/srton/sr_n,
 *     pl_c1_worte in pl_common.c). harq_en bleibt 0 (das NDI-Feld trägt den Kandidaten). Worte je Unterrahmen:
 *       Art E, B (Quittung in T2, das UE ist danach Klasse KT und hört nur SE2 – C2-Naht §2.5): mit DL-Schlitzen liegt
 *         jedes Wort in SE2 (Kandidat 2, auch bei --al; ein ausdrückliches --kand bleibt). "beide": ein Wort je
 *         Unterrahmen, gerades K DL, ungerades K UL ohne U2 (Regeln (a), (c) des Plans §1.2).
 *       Art F (Quittung in T1): DL nur D0, D1 (Regel (e): wer D2 oder D3 empfängt, sendet in T1 nicht); Kandidaten wie C1.
 *       "dl" mit Tönen: in jedem Unterrahmen mit sf = PL_C2_BEZUG_SF ersetzt ein UL-Wort für U0 das DL-Wort
 *         ("Bezugsschlitz") – ohne eine UL-Referenz erkennt ng_ton_det nichts (Rauschring, ng/sim/ton_fest.py E-T4).
 *     Die BS vergleicht je Tonpaket die erkannten Töne mit dem, was nach ihren eigenen Zuteilungen zu erwarten ist, wenn
 *     das UE jedes Wort trifft und jeden Block richtig empfängt (Regel C2-Naht §2.3): erkannt, verpasst, falsch, dazu die
 *     Pegel. Das UE zählt die Töne, die sein PL gesendet hat (UE_TON[29:16], einmal je Unterrahmen), und rechnet die
 *     Regel aus seinen eigenen Prüfsummen nach ("Tonregel gleich/abweichend").
 *   - "widersprüchlich" im MAC-Betrieb (Sekundenzeile der BS): erkannter Quittungston 0 … 7, zu dessen Ressource die BS
 *     im betreffenden DL-Unterrahmen keinen Schlitz mit einer EK in der passenden Quittungsart zugeteilt hatte, oder
 *     beide Töne 2q und 2q + 1 derselben Ressource zugleich.
 *   - "Sendungen je richtigem Block" = Pakete mit richtiger Prüfsumme nach W5.sendungen + 1 (Zählung des PL, 4 = vier
 *     oder mehr); "Erstsendung" = Pakete mit W5.neu = 1. */
#ifndef HNAP_RXQ_TYPE_TON                /* steht seit C2.5 in hnap_regs.h (8u); Schutz wie HNAP_RXQ_TYPE_SW */
#define HNAP_RXQ_TYPE_TON     8u
#endif
#define PL_VERL_NICHT_HOERBAR 5u         /* W5.verloren des Pakets Typ 10: Klasse KTU (gen_regs_h.py gibt rxq_c nicht aus) */
#define PL_TON_BYTES          52u
#define PL_TON_ZAHL           44u
#define PL_QART_E             0u         /* einzeln (T2) */
#define PL_QART_B             1u         /* gebündelt (T2) */
#define PL_QART_F             2u         /* früh (T1, nur D0/D1) */
#define PL_QART_AUS           3u         /* keine Quittung */
#define PL_QART_BEIDE         4u         /* nur pl_c1_plan.dl[].qart: Wechsel der Quittungsart läuft, T1 und T2 gelten */
#define PL_C2_TON_E           1          /* pl_c1_muster.ton = 1 + Quittungsart */
#define PL_C2_TON_B           2
#define PL_C2_TON_F           3
#define PL_C2_SRTON           22u        /* Vorgabe des SR-Tons im Musterbetrieb (C2-Naht §9, H17) */
#define PL_C2_BEZUG_SF        4u         /* Musterbetrieb "dl" mit Tönen: Unterrahmen des Bezugsschlitzes U0 (Kopf) */
#define PL_NG_TON_C16         128u       /* Vorgaben von NG_TON (C2.2, ng/sim/ergebnis/ton_c2.txt Teil H) */
#define PL_NG_TON_XN          36u
#define PL_NG_TON_XM          60u

typedef struct { unsigned symbol; uint64_t maske; uint8_t pegel[44]; unsigned rausch; } pl_ton;
int      pl_pkt_ton(const pl_pkt *p, pl_ton *t);                /* 1 = Paket Typ 8 mit len 52 zerlegt */
uint32_t pl_ue_ton_wert(int sr, int sr_t1, unsigned qart, unsigned srton);
void     pl_write_ue_ton(pl_dev *dev, uint32_t wert);           /* nur bei Änderung schreiben (führt der Aufrufer, Kopf) */
uint32_t pl_read_ue_ton(pl_dev *dev);                           /* [0] sr noch offen, [29:16] zuletzt gesendete Töne */
void     pl_write_ng_ton(pl_dev *dev, unsigned c16, unsigned xn, unsigned xm);
void     pl_harq_ruecksetzen(pl_dev *dev);                      /* NG_HARQ = 0x8000_0000 */
uint32_t pl_read_ng_harq(pl_dev *dev);
uint32_t pl_ng_cfg_c2(int harq, int ton);                       /* pl_ng_cfg_c1() | harq << 5 | ton << 6: 0x372 mit beiden */
int      pl_c2_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[8] und VERSION >= 4.0 */
const uint16_t *pl_symtab_ng3(void);          /* Tafel symtab_ng3 (gen/symtab_ng3.h) oder NULL, wenn sie beim Übersetzen fehlte */
int      pl_symtab_ng3_pruefen(void);         /* Abweichungen von symtab_ng2 + c2_naht.md §1 Nr. 2 (0 = wie verlangt, -1 = keine Tafel) */
const char *pl_qart_name(unsigned qart);      /* "E", "B", "F", "aus", sonst "?" */

/* Zähler der PL für C2 */
typedef struct { uint32_t ton, komb; } pl_c2_zaehler;          /* CNT_TON 0x198, CNT_HARQ_KOMB 0x19C */
void     pl_c2_zaehler_lesen(pl_dev *dev, pl_c2_zaehler *z);

/* Pegelbytes des Pakets Typ 8 (0,5 dB über dem Rauschen je Platz); min/max gelten nur bei n > 0 */
typedef struct { uint64_t n, sum; unsigned min, max; } pl_c2_pegel;
void     pl_c2_pegel_add(pl_c2_pegel *g, unsigned byte);
int      pl_c2_pegel_text(const pl_c2_pegel *g, char *buf, size_t len);   /* "mittel/min/max a/b/c dB (n)" bzw. "-" */

/* Zähler der Andockschicht für Töne und Wiederholung (BS und UE; Index y: 0 = T1, 1 = T2) */
typedef struct {
    /* BS: Pakete Typ 8 */
    uint64_t ton_pakete[2], ton_verloren[2], ton_ohne_bezug[2];   /* alle; W5.verloren ≠ 0; Rauschbezug 0 */
    uint64_t ton_toene[2];                     /* erkannte Töne (gesetzte Bits der Masken; Gegenstück zu CNT_TON) */
    uint64_t ton_unbekannt[2];                 /* Pakete, zu denen der eigene Plan fehlt (Start) – nicht gewertet */
    uint64_t q_soll[2], q_erkannt[2], q_verpasst[2];   /* Musterbetrieb: erwartete Quittungstöne (Kopf) */
    uint64_t q_falsch[2], s_falsch[2];         /* erkannt, nicht erwartet: Töne 0 … 7 / 8 … 43 (MAC-Betrieb: q_falsch =
                                                * widersprüchlich, q_erkannt = auf zugeteilter Ressource) */
    uint64_t sr_erkannt[2];                    /* SR-Ton bzw. Ton 2q* + 1 (Musterbetrieb) */
    pl_c2_pegel pegel[2], pegel_iv[2];         /* erwartete und erkannte Quittungstöne (gesamt / seit der letzten Zeile) */
    pl_c2_pegel pegel_f[2], pegel_f_iv[2];     /* falsche Töne */
    pl_c2_pegel pegel_sr, pegel_sr_iv;         /* SR-Töne */
    uint64_t rausch_n, rausch_sum, rausch_n_iv, rausch_sum_iv;   /* Rauschbezug RB der Pakete mit RB ≠ 0 */
    /* BS und UE: Datenpakete nach W5 (Kopf) */
    uint64_t sendungen[4];                     /* richtige Pakete nach W5.sendungen */
    uint64_t erst_ok, erst_falsch, wdh_ok, wdh_falsch;   /* W5.neu = 1 / 0, Prüfsumme richtig / falsch */
    /* UE */
    uint64_t sw_kt, sw_ktu;                    /* Pakete Typ 10 mit W5.maske = 100 (KT) / W5.verloren = 5 (KTU) */
    uint64_t ton_gelesen;                      /* Lesungen von UE_TON (je Unterrahmen eine) */
    uint64_t t1_q[4], t2_q[8], t1_sr, t2_sr;   /* gesendete Töne je Tonnummer und eigene SR-Töne (UE_TON[29:16]) */
    uint64_t regel_gleich, regel_abw, regel_offen;   /* Tonregel aus den eigenen Prüfsummen gegen UE_TON; offen = nicht
                                                * nachrechenbar (Vorgänger-Unterrahmen fehlt) */
    uint64_t sr_gesetzt, sr_offen;             /* Schreibzugriffe mit sr = 1; Lesungen mit noch gesetztem sr */
    uint64_t ue_ton_wr_n, harq_clr;            /* Schreibzugriffe auf UE_TON; NG_HARQ.clr */
} pl_c2_stat;

/* ================================================================== HNAP-NG Stufe C, Meilenstein C3 (Arbeitspaket C3.14)
 * Naht: ng/fpga/c3_naht.md §12 (C-Schnittstelle, Namen wörtlich), §9 (Register), §10 Nr. 2, 3 (Pakete Typ 11, 12), §2.2, §2.3
 * (Systemblock, Anfrage), §13 (Anmeldung). Wirksam nur mit pl_cfg.c3 = 1 (Kopf dieser Datei). Entscheidungen dieses
 * Abschnitts, wo Plan und Naht die Einzelheit offen lassen:
 *   - Der Kode der Steuerworte folgt pl_cfg.c3: mit c3 schreibt die Andockschicht im Musterbetrieb Ringe T3
 *     (ngm_dci_ring_t3, 108 bit) und SW_TAB.ring_l = 108; mit der MAC nimmt sie die Ringlänge aus ngm_plan.ring_l (die MAC
 *     wählt den Kode über ngm_bs_cfg.kode_t3, das hnap_ng mit c3 auf 1 setzt). Ohne c3 bleibt alles T2 wie C2.
 *   - Systemblock im Musterbetrieb (pl_c1_muster.sb): Felder aus den Einstellungen der BS (zelle, bs_tx, ra_ziel, b_kode),
 *     rahmen = (K >> 3) & 0xFF, si_stand = sr_periode = 0, ra_offen = 0 (im Musterbetrieb gibt es keine Anmeldung).
 *   - "Inhalt abweichend" am UE (Musterbetrieb und MAC): gültiger Block mit einer anderen Zelle als erwartet (Musterbetrieb:
 *     pl_c1_muster.zelle; MAC: die des ersten gültigen Blocks) oder mit einer Rahmennummer, die gegenüber dem vorigen gültigen
 *     Block nicht um die Zahl der dazwischen liegenden Rahmen (Unterrahmenzähler / 8) weitergezählt hat.
 *   - Die Sendepegelregel des UE (Rahmenregler in hnap_ng_main.c, pl_txgain_rule) nimmt mit c3 bs_txgain = −bs_tx und
 *     bs_rxgain = ra_ziel des letzten gültigen Systemblocks (pl_ngue.bs_txgain/bs_rxgain).
 *   - Erzwungene Neusuche (pl_cfg.neusuche_sf): ohne Signal = Paket Typ 10 fehlt, ist verloren oder hat ein SNR der SREF
 *     unter PL_C3_SIGNAL_MIN_DB (wie NGM_SIGNAL_MIN_DB, ng/mac/src/ngm_bs.c:164); "einmal je Verlust" = danach erst wieder,
 *     wenn ein Steuerbereich mit Signal kam.
 *   - Zeilen: je Seite eigene Zeilen "[BS|UE] C3 …" (pl_ngbs_c3_zeilen, pl_ngue_c3_zeilen; Formate im Kopf von
 *     phy_ng_bs.c bzw. phy_ng_ue.c) mit eigenem Merkstand; die Zeilen von C1 und C2 bleiben Wort für Wort.
 *   - Erstsendungen je Stufe an der BS: die Andockschicht zählt sie aus dem geschriebenen Plan (ngm_dl_eintrag.wdh,
 *     ngm_ul_eintrag.wdh, nur mit COMMIT) – ngm_bs_stat hat dafür kein Feld (c3.14 Bericht, Schnittstellen). */
#ifndef HNAP_RXQ_TYPE_SB                 /* steht seit C3.5 in hnap_regs.h (11u, 12u); Schutz wie HNAP_RXQ_TYPE_SW */
#define HNAP_RXQ_TYPE_SB  11u
#endif
#ifndef HNAP_RXQ_TYPE_RA
#define HNAP_RXQ_TYPE_RA  12u
#endif
#define PL_RING_L_T3      108u                /* Ringlänge T3 der Steuerworte (SW_TAB.ring_l) */
#define PL_SB_L           192u                /* Ringlänge des Systemblocks (SW_TAB.sb_l); PL_SB_RING_BYTES = 24 oben */
#define PL_RA_L           102u                /* Ringlänge der Anfrage (Register 0x084 [6:0]) */
#define PL_SB_BYTES       8u                  /* Nutzbytes Paket Typ 11 */
#define PL_RA_BYTES       5u                  /* Nutzbytes Paket Typ 12 */
#define PL_SYNC_HALT      16u                 /* Vorgaben NG_SYNC (c3_naht.md §9; C3.2 misst sie) */
#define PL_SYNC_FENSTER   4u
#define PL_C3_SRTON       8u                  /* Vorgabe des SR-Tons im Musterbetrieb ab C3: Ton 8 – in Tafel 3 auf Träger k = −6
                                               * (Index 13·t mod 44, c2_naht.md §2.1), in Tafel 4 auf k = −12 (C3.25); in beiden
                                               * Tafeln der erste Ton der Vergabefolge (NGM_SR_FREI bzw. NGM_SR_FREI_K4). Bisher
                                               * 22 auf k = +1 im Rauschbuckel der BS (LP3 Befund 1, c3.11 Bericht B5); in Tafel
                                               * 4 läge 22 auf k = −22 am Bandrand. C3-Nachtrag: bleibt 8 (C3-Naht A2) */
#define PL_C3_NEUSUCHE_SF 24u                 /* Vorgabe der erzwungenen Neusuche (c3_naht.md §12, §11 Y11: 0,41 s) */
#define PL_C3_SIGNAL_MIN_DB (-6.0)            /* "ohne Signal" wie NGM_SIGNAL_MIN_DB (ng/mac/src/ngm_bs.c:164) */
#define PL_ZELLE_VORGABE  1u                  /* Zellkennung, Vorgabe wie ngm_bs_cfg_vorgabe (1 … 255, nie 0) */
#define PL_B_KODE_VORGABE 1u                  /* B = 2 wie bisher fest (ngm_ue.c, N7) */
#define PL_C3_RA_KENNUNG(ek) (0x5A0000u | ((unsigned)(ek) & 0xFFFFu))   /* Musterbetrieb: Anmeldekennung der Anfrage (nie 0) */

typedef struct { uint64_t block; int crc_ok; } pl_sb;
int      pl_pkt_sb(const pl_pkt *p, pl_sb *s);                 /* 1 = Paket Typ 11 mit len 8 zerlegt */
typedef struct { uint64_t block; int crc_ok; int rach_timing; } pl_ra;
int      pl_pkt_ra(const pl_pkt *p, pl_ra *a);                 /* 1 = Paket Typ 12 mit len 5; rach_timing = (int16_t)(w[5] >> 16) */
void     pl_write_sb_ring(pl_dev *dev, const uint8_t ring[PL_SB_RING_BYTES]);   /* 6 Worte ab HNAP_TXMEM_OFFSET(0, 2) + 0x1C0 */
uint32_t pl_sw_tab_wert_c3(unsigned ring_l, const int kand[PL_SW_EINTRAEGE], int sb_valid, unsigned sb_l);
void     pl_write_ue_ra(pl_dev *dev, unsigned ring_l, int send);   /* Register 0x084 = send << 16 | ring_l; vorher pl_write_ring(dev, 0, 0, ring) */
uint32_t pl_ng_sync_wert(unsigned halt, unsigned fenster, int ra_vorw);
void     pl_write_ng_sync(pl_dev *dev, uint32_t wert);
void     pl_sync_neu(pl_dev *dev);                             /* NG_SYNC mit [31] = 1, übrige Felder unverändert */
typedef struct { unsigned frei, zustand, letzte; int dt, dt_abgel; int32_t cfo_roh;
                 uint32_t n_frei, n_abgel, n_verlust, n_det, n_s1fehl; } pl_sync_st;
void     pl_sync_lesen(pl_dev *dev, pl_sync_st *s);            /* SYNC_ST, SYNC_CFO_ROH, 0x15C … 0x16C */
void     pl_write_ng_ue_id_c3(pl_dev *dev, unsigned ek, int associated, int bc, int sb_lesen);
uint32_t pl_ng_ue_id_wert_c3(unsigned ek, int associated, int bc, int sb_lesen);   /* dasselbe als Wert (Musterbetrieb, Start) */
int      pl_c3_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[10] und VERSION >= 5.0 */
const uint16_t *pl_symtab_ng4(void);          /* Tafel symtab_ng4 (gen/symtab_ng4.h, C3.4) oder NULL, wenn sie beim Übersetzen fehlte */
int      pl_symtab_ng4_pruefen(void);         /* Abweichungen von symtab_ng3 + c3_naht.md §2.1 (0 = wie verlangt, -1 = keine Tafel) */
const char *pl_sync_letzte_name(unsigned letzte);   /* SYNC_ST.letzte: 1 "angenommen", 2 "verworfen", 4 "ohne", 0 "-", sonst "?" */
/* "SYNC_ST 0x… (zustand z, frei f, dt d, dt_abgel a, letzte l), CNT_SYNC +n, CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL
 * +a/+b/+c/+d/+e, SYNC_CFO_ROH x Hz" (Zuwachs gegen m und cnt_sync_m; schreibt ohne Zeilenende) */
int      pl_sync_text(const pl_sync_st *s, const pl_sync_st *m, uint32_t cnt_sync, uint32_t cnt_sync_m, char *buf, size_t len);

/* ---- C3-Nachtrag (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20", A1 und A2) ----
 * SYNC_THR (A1, S3): BS fest PL_SYNC_THR_SYNCHRON; UE PL_SYNC_THR_FREI beim Start und nach jedem Verlust, PL_SYNC_THR_SYNCHRON
 * nach der ersten angenommenen Akquisition – umgeschaltet von der Andockschicht des UE (phy_ng_ue.c, Kopf "C3-Nachtrag"),
 * kein RTL. Nur mit c3 (C3.20: ra_alt der Stufe 1 entfällt). hnap_ng --sync-thr 0x… (bzw. c3cfg sync_thr=…) setzt einen festen Wert an BS und UE, ohne Umschaltung.
 * Tontafel (A2): 4 mit c3 (symtab_ng4, schlitz_ton4.hex ab Stufe 2), sonst Tafel 3 – für ngm_bs_cfg.tontafel und für die
 * Anzeigen, die Ton nach Träger umrechnen (Zeilen "TON BS …" mit --ton-spur). */
#define PL_SYNC_THR_FREI      0x5C297D71u     /* 22,4/19,2: Rücksetzwert (HNAP_SYNC_THR_RESET); UE in freier Suche (S3) */
#define PL_SYNC_THR_SYNCHRON  0x28F64000u     /* 16,0/12,8: BS fest; UE nach der ersten Akquisition (Bericht c3.2-sync-messung.md) */
#define PL_TONTAFEL_3     0u                  /* wie NGM_TONTAFEL_3 (ng/mac/src/ngm_tafeln.h): Ton t auf Index (13·t) mod 44 */
#define PL_TONTAFEL_4     4u                  /* wie NGM_TONTAFEL_4: Ton t auf Träger NGM_TON_TRAEGER_K4[t] (Bericht C3.25) */
/* Tontafel des PL nach der Einstellung (C3-Naht A2): 4 mit c3, sonst 0 (C3.20: ohne ra_alt) */
static inline unsigned pl_tontafel(const pl_cfg *c) { return c->c3 ? PL_TONTAFEL_4 : PL_TONTAFEL_3; }
int      pl_ton_traeger(unsigned tontafel, unsigned ton);   /* Träger k des Tons (−22 … +22 ohne 0) in der Tafel; 0 = kein Ton */
/* SYNC_THR der Einstellung c (c->c3 muss schon stehen): fest ≠ 0 → sync_thr = fest, keine Umschaltung;
 * sonst mit c3: BS → PL_SYNC_THR_SYNCHRON; UE → PL_SYNC_THR_FREI und sync_thr_s3 = 1;
 * ohne c3: sync_thr = 0 und sync_thr_s3 = 0 (kein Schreibzugriff, wie C2) */
void     pl_sync_thr_einstellen(pl_cfg *c, int bs, uint32_t fest);
/* Name für die Zeilen: "S3 frei" / "S3 synchron" / "fest 16,0/12,8" / "fest 22,4/19,2" / "fest" (s3 = cfg.sync_thr_s3) */
const char *pl_sync_thr_name(uint32_t wert, int s3);

/* ================================================================== HNAP-NG Stufe C, Meilenstein C4 (Arbeitspaket C4.13)
 * Naht: ng/fpga/c4_naht.md §9 (C-Schnittstelle, Namen wörtlich), §2.6 (Stellzeitpunkt), §3.6 (Befehle an den Kontext), §6
 * (Register), RP5, RM1. Ohne Sondierung und Gruppe (Typ 9, RX_SOND, symtab_ng5, NG_UE_ID[24:20], UE_TON.sond: späteres Paket).
 * Wirksam nur mit pl_cfg.c4 = 1; hnap_ng setzt c4 = pl_c4_bitstrom() – an einem Bitstrom des Stands C3 (VERSION 5.0) bleibt
 * c4 = 0 und jeder Zugriff wie im Stand C3. Entscheidungen dieses Pakets:
 *   - Start (pl_init_common, vor CTRL): NG_KTX_ST.alle, NG_KTX_CFG = cfg.ng_ktx_cfg, BS (role 0) NG_MITTEL = 0, UE (role ≠ 0)
 *     pl_write_stell(0, 0, 0, 0) – Ist-Zeitvorhalt und Ist-Dämpfung überleben einen Neustart der Software (§9 "Start", B10).
 *   - Rahmen für NG_STELL_AB: der 16-bit-Rahmen der Pakete (W1.frame) – der PL-Zähler des UE ist (frame << 3) | sf, fortgesetzt
 *     (phy_ng_ue.c sfz_naechst); der MAC-Zähler stell_sfz wird über den Versatz des MAC-Wegs zurückgerechnet.
 *   - RP5 (pl_ngue_rp5): die MAC hält d4 = 0 … 127; die Andockschicht schreibt NG_PEGEL = d4 − 4 · grob und zieht die grobe
 *     Stufe grob (ganze dB zusätzliche Dämpfung des Funkbausteins, >= 0) einmal je Rahmen nach, wenn der digitale Teil 0 … 48
 *     verlässt; TX1 = (Wert von -t) − grob, also nie über -t. Nur mit -t (fc.tx_fest), sonst grob = 0 und NG_PEGEL = d4. */
#define PL_C4_PEGEL_DIG_MAX  48u              /* RP5/O13: digitale Dämpfung im Regelbetrieb 0 … −12 dB */
#define PL_C4_SH_MAX         2u               /* NG_KTX_CFG.sh_max, Rücksetzwert */
int      pl_c4_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[9] und VERSION >= 6.0 */
uint32_t pl_ng_ktx_cfg_wert(int mitteln, int ktx_bs, int pu_mitte, unsigned sh_max, unsigned tau_sprung);
void     pl_write_ng_mittel(pl_dev *dev, uint64_t maske);
void     pl_ktx_waehlen(pl_dev *dev, unsigned idx);               /* NG_KTX_ST.idx */
void     pl_ktx_hg_neu(pl_dev *dev, unsigned idx);
void     pl_ktx_loeschen_idx(pl_dev *dev, unsigned idx);
void     pl_ktx_alle_loeschen(pl_dev *dev);
uint32_t pl_stell_ab_wert(unsigned frame, unsigned sf);           /* [31] scharf gesetzt */
void     pl_write_stell(pl_dev *dev, unsigned ta8, unsigned pegel, unsigned frame, unsigned sf);   /* NG_TA, NG_PEGEL, dann NG_STELL_AB */
/* ---- C4b, Sondierung und Gruppenbefehl (c4_naht.md §2.2 – §2.4, §6, §7 Nr. 1, §9; Arbeitspaket C4b/B3). Wirksam nur mit
 * pl_cfg.c4 und pl_cfg.sond_periode bzw. gruppen (hnap_ng --sond P, --gruppe 1; ohne beide kein Zugriff auf RX_SOND, UE_TON.sond,
 * NG_UE_ID[24:20] und Tafel symtab_ng4 wie C4a). Entscheidungen dieses Pakets:
 *   - Tafel: mit sond_periode ≠ 0 lädt pl_init_common symtab_ng5 (BS und UE gleich einstellen); BS schreibt RX_SOND = 0 vor CTRL.
 *   - BS je Plan (nach ngm_bs_tick, mit RX_DESC, vor COMMIT): RX_SOND<p> = {valid = plan.sond_gueltig, nutzer} – immer, auch
 *     valid = 0 (so bleibt kein Eintrag eines Plans ohne COMMIT stehen). Das Byte der anderen Parität bleibt (Lesen-Ändern-
 *     Schreiben, pl_write_rx_sond).
 *   - BS, Paket Typ 9 (pl_pkt_sond): nutzer aus W5[21:16], verloren aus W5[6:4]; sfz wie Typ 12 fortgesetzt; → ngm_bs_sondierung.
 *   - UE (ue_register): NG_UE_ID mit gruppe/g_gilt aus ngm_ue_regs; UE_TON.sond einmal je ngm_ue_regs.sond_sfz. Ein Schreib-
 *     zugriff, den allein sond auslöst, trägt sr nach dem Stand des PL (pl_read_ue_ton [0]), B20; ändert sich zugleich der Wert
 *     aus der MAC, geht sond im Schreibzugriff des Werts mit. UE_TON.sond_st wird beim Lesen je Steuerbereich gezählt. */
#ifndef HNAP_RXQ_TYPE_SOND               /* steht seit C4 in hnap_regs.h (9u) */
#define HNAP_RXQ_TYPE_SOND 9u
#endif
const uint16_t *pl_symtab_ng5(void);          /* Tafel symtab_ng5 (gen/symtab_ng5.h) oder NULL, wenn sie beim Übersetzen fehlte */
void     pl_write_rx_sond(pl_dev *dev, unsigned p, int valid, unsigned nutzer);
typedef struct { unsigned nutzer; int verloren; } pl_sond;
int      pl_pkt_sond(const pl_pkt *p, pl_sond *s);                /* 1 = Paket Typ 9 zerlegt */
uint32_t pl_ue_ton_wert_c4(int sr, int sr_t1, unsigned qart, unsigned srton, int sond);
uint32_t pl_ng_ue_id_wert_c4(unsigned ek, int associated, int bc, int sb_lesen, int g_gilt, unsigned gruppe);

/* Zähler der Andockschicht für C4 */
typedef struct {
    uint64_t stell_wr, stell_wirksam;         /* UE: Stellzeitpunkte geschrieben (Betrieb, ohne Start) / als wirksam gesehen */
    uint64_t mitteln_wr, hg_neu_wr;           /* UE: NG_KTX_CFG.mitteln geändert; NG_KTX_ST.hg_neu (AGC-Schritte, MAC) */
    uint64_t lo_zuschlaege, grob_schritte;    /* UE: lo_schritt_hz der MAC übernommen; Schritte der groben Stufe (RP5) */
    uint64_t ktx_befehle, mittel_wr;          /* BS: Befehle an den Kontext (ktx_clr, hg_neu); Schreibzugriffe NG_MITTEL */
    /* ab C4b (Sondierung, Format G; Abschnitt "Meilenstein C4", C4b) */
    uint64_t sond_geplant;                    /* BS: Pläne mit RX_SOND.valid und COMMIT */
    uint64_t sond_pakete, sond_signal, sond_verloren;   /* BS: Pakete Typ 9; davon verloren = 0 mit SNR >= −6 dB; verloren ≠ 0 */
    int64_t  sond_tau_sum;                    /* BS: Summe τ8 und SNR der Pakete mit Signal (Mittel je Zeile) */
    double   sond_snr_sum;
    uint64_t gw_gesendet;                     /* BS: Worte Format G in Plänen mit COMMIT */
    uint64_t sond_wr, sond_st;                /* UE: Schreibzugriffe mit UE_TON.sond; Lesungen mit UE_TON.sond_st = 1 */
    uint64_t gw_treffer;                      /* UE: Treffer mit Kennungsart 3 im Paket Typ 10 */
} pl_c4_stat;

/* Zähler der Andockschicht für C3 (BS und UE) */
typedef struct {
    /* BS: Systemblock (Plan) */
    uint64_t sb_geplant, sb_gesendet, sb_zu;  /* Pläne mit Systemblock; davon mit COMMIT; davon mit ra_offen = 0 */
    /* BS: Anfragen (Paket Typ 12) und alter RA-Burst (0xA5 Typ 6; C3.20: ra_alt bleibt 0, der Burst kommt nicht mehr) */
    uint64_t ra_pakete, ra_gueltig, ra_falsch, ra_verloren, ra_alt;
    uint64_t ra_kennung_fremd;                /* Musterbetrieb: gültige Anfrage mit einer anderen Kennung als PL_C3_RA_KENNUNG(ek) */
    int      ra_timing_last, ra_timing_min, ra_timing_max;   /* rach_timing der Pakete Typ 12 ohne Verlust (min/max: ra_n > 0) */
    uint64_t ra_n;
    pl_c1_mess ra_mess, ra_mess_iv;           /* Messwerte der Referenz UL-SF0/53 (W2–W4) der Pakete ohne Verlust */
    /* BS: Erstsendungen und Wiederholungen je Stufe aus dem geschriebenen Plan (Kopf des Abschnitts) */
    uint64_t dl_erst[15], ul_erst[15], dl_wdh, ul_wdh;
    /* UE: Systemblock (Paket Typ 11) */
    uint64_t sb_pakete, sb_gueltig, sb_falsch, sb_verloren, sb_nicht_hoerbar, sb_abweichend;
    int      sb_da;                           /* 1 = ein gültiger Block wurde gelesen (Felder unten) */
    uint32_t sb_sfz;                          /* Unterrahmen des letzten gültigen Blocks (Zähler der Andockschicht) */
    uint64_t sb_t_us;                         /* pl_time_us beim letzten gültigen Block (Prüfung der Rahmennummer über die Zeit,
                                               * weil die Rahmennummer des UE nach jeder Akquisition neu beginnen kann) */
    uint8_t  sb_zelle, sb_rahmen, sb_bs_tx, sb_ra_ziel, sb_b_kode, sb_ra_offen;
    pl_c1_mess sb_mess, sb_mess_iv;           /* Messwerte der Referenz DL-SF0/49 der Pakete ohne Verlust */
    /* UE: erzwungene Neusuche (pl_cfg.neusuche_sf) */
    uint64_t neusuche;
    unsigned ohne_signal;                     /* Steuerbereiche ohne Signal in Folge */
    int      neusuche_offen;                  /* 1 = in diesem Verlust schon erzwungen */
    /* UE: Anfragen (RA-Burst der neuen Anmeldung, Register 0x084) */
    uint64_t anfragen;
    /* UE, C3-Nachtrag (A1): Schreibzugriffe auf SYNC_THR nach dem Start (Umschaltung S3) auf PL_SYNC_THR_SYNCHRON bzw.
     * PL_SYNC_THR_FREI */
    uint64_t thr_synchron, thr_frei;
} pl_c3_stat;

/* ------------------------------------------------------------------ BS von hnap_ng (phy_ng_bs.c) */
#include "pl_bsagc.h"                         /* C4i: Empfangsverstärkung der BS */
typedef struct pl_ngbs_s pl_ngbs;
struct pl_ngbs_s {
    pl_dev      *dev;
    pl_bsagc     agc;                          /* C4i: an nur mit Funkteil (pl_ngbs_agc), sonst wirkungslos */
    pl_cfg       cfg;                          /* cfg.ng_cfg mit sw_en, cfg.sched_sym = PL_C1_SCHED_SYM */
    pl_c1_muster m;                            /* m.art = PL_C1_AUS: MAC (nur mit HNAP_NG_MAC) */
    pl_c1_muster m_neu;
    int          m_neu_da;                     /* m_neu gilt ab dem nächsten SF_TICK (Weiterschalten, Prüfstand) */
    void        *mac;                          /* ngm_bs * (HNAP_NG_MAC) */
    pl_stats     st;
    pl_c1_stat   c1, merk;                     /* merk: Stand der letzten Zeile */
    pl_c1_zaehler z_merk;
    int          merk_da;
    uint32_t     sfz;                          /* Schnappschuss-Unterrahmen des letzten SF_TICK, fortlaufend */
    int          sfz_da;
    int          run_active, run_ok;
    unsigned     run_par;
    uint32_t     run_snap;
    uint8_t      dl_buf[4][512];
    void       (*haken_plan)(void *arg, pl_ngbs *b, const pl_c1_plan *p, int commit);   /* nach jedem SF_TICK-Lauf */
    void       (*haken_rx)(void *arg, pl_ngbs *b, const pl_pkt *p);                     /* nach jedem Paket */
    void        *haken_arg;
    /* ab C2 (angefügt; Abschnitt "Meilenstein C2" unten) */
    pl_c2_stat   c2, c2_merk;                  /* Zähler der Andockschicht für Töne und Wiederholung; merk: letzte Zeile */
    pl_c2_zaehler z2_merk;
    void       (*haken_spur)(void *arg, const char *zeile);   /* je Tonpaket eine Zeile "TON …" (hnap_ng --ton-spur; NULL = aus) */
    /* ab C3 (angefügt; Abschnitt "Meilenstein C3") */
    pl_c3_stat   c3, c3_merk;                  /* Zähler der Andockschicht für C3; merk: Stand der letzten Zeile "[BS] C3 …" */
    pl_sync_st   sy_merk;                      /* SYNC_ST/Zähler beim letzten Aufruf von pl_ngbs_c3_zeilen */
    uint32_t     cnt_merk[6];                  /* CNT_SYNC, CNT_CRC_OK/BAD_SYNCINFO, CNT_CRC_OK/BAD_RACH, CNT_RACH dabei */
    int          c3_merk_da;
    uint64_t     t0_us;                        /* Zeit beim Start (Zeilen "[BS] C3 <t> s") */
    /* ab C3-Nachtrag (angefügt; Abschnitt "Meilenstein C3", C3-Nachtrag) */
    uint32_t     sync_thr_wr;                  /* von der Andockschicht nach SYNC_THR geschrieben (Start: cfg.sync_thr; 0 = keiner) */
    void       (*haken_thr)(void *arg, uint32_t wert, const char *grund);   /* je Schreibzugriff auf SYNC_THR, grund "start"
                                                                            * (Prüfstand ng/tb/c3; NULL = aus) */
    /* ab C4 (angefügt; Abschnitt "Meilenstein C4") */
    pl_c4_stat   c4, c4_merk;                  /* merk: Stand der letzten Zeile "[BS] C4 …" */
    int          c4_merk_da;
    uint32_t     ktx_neu_merk;                 /* CNT_KTX_NEU dabei */
    uint64_t     mittel_wr;                    /* zuletzt nach NG_MITTEL geschrieben */
    /* ab C4b (angefügt) */
    uint32_t     sond_cnt_merk;                /* CNT_SOND bei der letzten Zeile "[BS] C4 …" */
};
/* mac = ngm_bs * oder NULL (Musterbetrieb); cfg wird übernommen, sw_en gesetzt */
pl_ngbs *pl_ngbs_neu(pl_dev *dev, const pl_cfg *cfg, const pl_c1_muster *m, void *mac);
int      pl_ngbs_start(pl_ngbs *b);
void     pl_ngbs_irq(pl_ngbs *b, uint32_t st);
void     pl_ngbs_muster_setzen(pl_ngbs *b, const pl_c1_muster *m);    /* gilt ab dem nächsten SF_TICK */
void     pl_ngbs_zeile(pl_ngbs *b, char *buf, size_t len);            /* Zeile seit dem letzten Aufruf (liest Zähler) */
void     pl_ngbs_abschluss(pl_ngbs *b, FILE *o);

/* ------------------------------------------------------------------ UE von hnap_ng (phy_ng_ue.c) */
typedef struct pl_ngue_s pl_ngue;
struct pl_ngue_s {
    pl_dev      *dev;
    pl_cfg       cfg;
    pl_c1_muster m;                            /* m.art = PL_C1_AUS: MAC */
    int          kand_gesehen;                 /* m.al < 0: Kandidat aus dem letzten Treffer (NDI), -1 = noch keiner */
    void        *mac;                          /* ngm_ue * (HNAP_NG_MAC) */
    pl_stats     st;
    pl_c1_stat   c1, merk;
    pl_c1_zaehler z_merk;
    int          merk_da;
    int          synced;
    uint32_t     sfz;                          /* Unterrahmen des letzten Pakets Typ 10, fortlaufend */
    int          sfz_da;
    /* Paket Typ 10 des laufenden Unterrahmens (aus der RXQ, ausgewertet beim Interrupt "Steuerbereich") */
    int          sw_da;
    pl_pkt       sw;
    uint32_t     sw_sfz;
    uint32_t     u2_sfz;                       /* letzter UL-Unterrahmen, in dem U2 gesendet wurde */
    int          u2_da;
    unsigned     letzt_sf;                     /* sf des letzten Interrupts "Steuerbereich" */
    int          bs_rxgain, bs_txgain;         /* aus Sync-Info (0xA5 Typ 2) */
    uint32_t     ue_id_wr, ta_wr, ue_rach_wr;
    int          run_active, run_ok;
    unsigned     run_sf, run_par;
    uint8_t      ul_buf[4][512];
    void       (*haken_steuer)(void *arg, pl_ngue *u, uint32_t K, unsigned ul_maske, unsigned stufe, const uint32_t z[4],
                               int commit);    /* nach jedem Interrupt "Steuerbereich" */
    void       (*haken_rx)(void *arg, pl_ngue *u, const pl_pkt *p);
    void        *haken_arg;
    /* ab C2 (angefügt; Abschnitt "Meilenstein C2" unten) */
    pl_c2_stat   c2, c2_merk;
    pl_c2_zaehler z2_merk;
    uint32_t     ue_ton_wr;                    /* zuletzt geschriebener Wert von UE_TON (ohne das Bit sr des Musterbetriebs) */
    void       (*haken_spur)(void *arg, const char *zeile);   /* je Unterrahmen eine Zeile "TON …" (--ton-spur; NULL = aus) */
    /* ab C3 (angefügt; Abschnitt "Meilenstein C3") */
    pl_c3_stat   c3, c3_merk;
    pl_sync_st   sy_merk;
    uint32_t     cnt_merk[6];                  /* CNT_SYNC, CNT_CRC_OK/BAD_SYNCINFO, CNT_CRC_OK/BAD_RACH, CNT_RACH beim letzten Aufruf */
    int          c3_merk_da;
    uint64_t     t0_us;
    void       (*haken_sb)(void *arg, pl_ngue *u, const pl_pkt *p, uint32_t sfz);   /* je Paket Typ 11 (Prüfstand; NULL = aus) */
    /* ab C3-Nachtrag (angefügt; Abschnitt "Meilenstein C3", C3-Nachtrag) */
    uint32_t     sync_thr_wr;                  /* zuletzt nach SYNC_THR geschriebener Wert (Start: cfg.sync_thr; 0 = keiner) */
    void       (*haken_thr)(void *arg, uint32_t wert, const char *grund);   /* je Schreibzugriff auf SYNC_THR, grund "start",
                                                                            * "gain", "loss", "neusuche" (Prüfstand; NULL = aus) */
    /* ab C4 (angefügt; Abschnitt "Meilenstein C4") */
    pl_c4_stat   c4, c4_merk;                  /* merk: Stand der letzten Zeile "[UE] C4 …" */
    int          c4_merk_da;
    uint32_t     ktx_neu_merk;                 /* CNT_KTX_NEU dabei */
    int          stell_da, stell_offen;        /* ein Stellbefehl der MAC geschrieben; noch nicht als wirksam gesehen */
    uint32_t     stell_sfz_wr;                 /* stell_sfz (MAC-Zähler) des zuletzt geschriebenen Stellbefehls */
    unsigned     ta8_wr, pegel_wr;             /* zuletzt geschriebenes NG_TA.soll bzw. NG_PEGEL.soll */
    unsigned     pegel_mac;                    /* d4 der MAC (RP5: grob · 4 + digital) */
    int          grob_db;                      /* RP5: zusätzliche Dämpfung des Funkbausteins in dB (>= 0) */
    int          rx_gain_anz, rx_geregelt, rx_gain_da;   /* C4l: RX-Gain für die Anzeige (pl_ngue_rxgain) */
    uint64_t     rx_schritte;                  /* C4l: Schritte der Empfangsregelung */
    int          mitteln_wr;                   /* zuletzt geschriebenes NG_KTX_CFG.mitteln */
    int          lo_lauf;                      /* lo_schritt_hz der MAC, im laufenden Lauf schon übernommen */
    int          lo_zuschlag_hz;               /* übernommen, vom Rahmenregler noch nicht abgeholt (pl_ngue_lo_zuschlag) */
    /* C4d: Wache über das Annahmefenster der Synchronisation (cfg.sync_eng; ue_sync_wache) */
    struct {
        int      da, offen;                    /* Zählerstände gemerkt; Fenster steht gerade auf PL_SYNC_FENSTER */
        uint32_t cs, ca;                       /* CNT_SYNC, CNT_SYNC_ABGEL beim letzten Aufruf */
        int      d, n;                         /* letzte verworfene Lage; so viele passende in Folge */
        uint64_t geoeffnet, gemerkt;           /* Öffnungen gesamt / beim letzten Bericht */
    } syw;
    struct { int da; uint32_t cs; } rst;       /* C4f (ue_raster_dt, phy_ng_ue.c): Stand von CNT_SYNC beim letzten Paket */
    /* ab C4b (angefügt) */
    int          sond_da;                      /* sond_sfz_wr gilt */
    uint32_t     sond_sfz_wr;                  /* ngm_ue_regs.sond_sfz der zuletzt geschriebenen Sondierung */
    uint32_t     sond_cnt_merk;                /* CNT_SOND bei der letzten Zeile "[UE] C4 …" */
};
pl_ngue *pl_ngue_neu(pl_dev *dev, const pl_cfg *cfg, const pl_c1_muster *m, void *mac);
int      pl_ngue_start(pl_ngue *u);
void     pl_ngue_irq(pl_ngue *u, uint32_t st);
void     pl_ngue_muster_setzen(pl_ngue *u, const pl_c1_muster *m);
/* Ablage für den Rahmenregler: NG_KTX, wenn der Kontext läuft (n >= 1, *aus_ktx = 1), sonst SYNC_CFO */
double   pl_ngue_ablage_hz(pl_ngue *u, int *aus_ktx);
/* nach einem LO-Schritt um hz (LO höher = Empfang um hz tiefer): Kontext Δθ um hz zurücknehmen (Plan §3 NG_KTX);
 * 1 = geschrieben, 0 = Kontext lief nicht (n = 0, dann gilt nach der nächsten Messung ohnehin der neue Wert) */
int      pl_ngue_lo_schritt(pl_ngue *u, double hz);
void     pl_ngue_zeile(pl_ngue *u, char *buf, size_t len);
void     pl_ngue_abschluss(pl_ngue *u, FILE *o);

/* ------------------------------------------------------------------ MAC-Weg der Andockschicht (nur mit HNAP_NG_MAC = 1
 * definiert, phy_ng_bs.c/phy_ng_ue.c; seit C2.12 hier erklärt – hnap_ng_main.c und ng/tb/c1/c1_glue.c wiederholen die
 * ersten vier Prototypen wortgleich) */
void     pl_ngbs_mac_zeile(pl_ngbs *b, char *buf, size_t len);    /* Sekundenzeile der BS (Kopf der Funktion) */
void     pl_ngue_mac_zeile(pl_ngue *u, char *buf, size_t len);
void     pl_ngue_mac_lo(pl_ngue *u, int aktiv, int offen);
void     pl_ngue_mac_einstellen(unsigned bereit_sf, double rest_hz, int sperre_aus);
/* C2, Messpunkt "erzwungene Stufe über der tragenden": die seit dem letzten Aufruf (bzw. Start) häufigste Stufe je
 * Richtung + plus fest einstellen (ngm_bs_stufe_fest, höchstens 14); plus < 0: zurück zum Planer und neu zählen.
 * Rückgabe Bit 0 DL, Bit 1 UL fest gesetzt; *dl, *ul = eingestellte Stufe (−1 = Planer), *t_dl, *t_ul = tragende (−1 =
 * keine Blöcke gesehen) */
int      pl_ngbs_mac_zwang(pl_ngbs *b, int plus, int *dl, int *ul, int *t_dl, int *t_ul);
/* C2: Schalter der Andockschicht, 1 = NG_CFG trägt das Bit (aus cfg.ng_cfg); diese vier sind immer definiert (auch ohne
 * HNAP_NG_MAC) */
int      pl_ngbs_harq(const pl_ngbs *b);
int      pl_ngbs_ton(const pl_ngbs *b);
int      pl_ngue_harq(const pl_ngue *u);
int      pl_ngue_ton(const pl_ngue *u);
/* C3 (Abschnitt "Meilenstein C3"): 1 = cfg.c3; Zeilen "[BS] C3 …" bzw. "[UE] C3 …" seit dem letzten Aufruf, mehrere Zeilen
 * durch '\n' getrennt, ohne Zeilenende am Schluss (Formate im Kopf von phy_ng_bs.c bzw. phy_ng_ue.c); immer definiert, die
 * Zeilen "… C3 MAC …" und "[BS] C3 STUFEN …" nur mit HNAP_NG_MAC und MAC */
int      pl_ngbs_c3(const pl_ngbs *b);
int      pl_ngue_c3(const pl_ngue *u);
void     pl_ngbs_c3_zeilen(pl_ngbs *b, char *buf, size_t len);
void     pl_ngue_c3_zeilen(pl_ngue *u, char *buf, size_t len);
/* C4 (Abschnitt "Meilenstein C4"): 1 = cfg.c4; Zeilen "[BS] C4 …" bzw. "[UE] C4 …" seit dem letzten Aufruf (leer ohne c4;
 * Formate am Abschnitt "Meilenstein C4" am Ende von phy_ng_bs.c bzw. phy_ng_ue.c) */
int      pl_ngbs_c4(const pl_ngbs *b);
int      pl_ngue_c4(const pl_ngue *u);
void     pl_ngbs_c4_zeilen(pl_ngbs *b, char *buf, size_t len);
/* C4i (pl_bsagc.h): Regelung einschalten (gain = Stand des Funkteils); pl_ngbs_agc_holen liefert 1, wenn *gain zu
 * schreiben ist – nach jedem pl_ngbs_irq abfragen */
void     pl_ngbs_agc(pl_ngbs *b, int an, int gain, int gmin, int gmax);
int      pl_ngbs_agc_holen(pl_ngbs *b, int *gain);
void     pl_ngue_c4_zeilen(pl_ngue *u, char *buf, size_t len);
/* UE, Rahmenregler: RP5 einmal je Rahmen (erlaubt = 1 nur mit fester TX1-Obergrenze -t); grob_max = größte grobe Stufe in dB.
 * Rückgabe die grobe Stufe in dB (TX1 = -t − Rückgabe); schreibt bei einem Schritt den Ausgleich über pl_write_stell */
int      pl_ngue_rp5(pl_ngue *u, int erlaubt, int grob_max);
void     pl_ngue_hg_neu(pl_ngue *u);                               /* AGC-Schritt: NG_KTX_ST.hg_neu (nur mit c4) */
void     pl_ngue_rxgain(pl_ngue *u, int gain, int geregelt);       /* C4l: Stand der Empfangsregelung für die Zeile C4 */
int      pl_ngue_lo_zuschlag(pl_ngue *u);                          /* lo_schritt_hz der MAC abholen (Hz, danach 0) */

/* Hilfswerte (ARCH §8.2) */
static inline unsigned pl_tb_frame(uint32_t v) { return (v >> 20) & 0xFFFu; }
static inline unsigned pl_tb_sf(uint32_t v)    { return (v >> 16) & 7u; }
static inline unsigned pl_tb_sym(uint32_t v)   { return (v >> 8) & 63u; }
static inline unsigned pl_tb_smp(uint32_t v)   { return v & 127u; }

#ifdef __cplusplus
}
#endif
#endif
