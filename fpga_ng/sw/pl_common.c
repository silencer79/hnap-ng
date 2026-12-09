/* pl_common.c - gemeinsame Teile der Andockschicht (AP-50): Startfolge, RXQ, TXMEM, Zeitlage, Diagnose
 *
 * Pflichten der Software aus ARCH §8.2-§8.4 und PLAN AP-50 [Stufe 1]:
 *   RATE_SHIFT = 0x0E0D und PTT setzen (beide Reset 0), bevor rx_enable/tx_enable gesetzt werden; LATCH_LEAD >= 2;
 *   PTT.lead/LATCH_LEAD nur bei ruhendem Sender aendern (hier: nur vor tb_run); SYMTAB nur bei tb_run = 0 schreiben
 *   und nach einem Soft-Reset nicht als Vorgabe voraussetzen (hier: bei jedem Start geschrieben);
 *   IRQ_STATUS.RXQ_NE ist eine Pegelquelle (erst RXQ leeren, dann loeschen); RXQ_DATA liefert bei leerer RXQ 0;
 *   die Ueberlaufmarke (type 15) hat 4 Worte.
 *
 * HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.5, §1.6, §5 Nr. 9/10):
 *   - Start nur mit NG-Bitstrom (FEATURES[5] = 1 und VERSION >= 0x0002_0000), sonst Abbruch vor dem ersten
 *     Schreibzugriff: ein HNAP-Bitstrom würde die 4-bit-Stufen als alte MCS deuten und falsch senden.
 *   - NG_CFG (Reset 0) ist Pflichtschritt wie RATE_SHIFT: vor rx_enable/tx_enable schreiben und zurücklesen.
 *   - SYMTAB = symtab_ng1 (NG_REF/NG_DATA in den Datenschlitzen, tools/gen_symtab_ng.py).
 *   - RXQ: 0xA5 (4 Kopfworte, Steuerkanäle) und 0xA6 (5 Kopfworte, NG-Datenpakete) werden am ersten Kopfbyte
 *     unterschieden; Messwerte der 0xA6-Pakete gehen über pl_stats_ng in die Statistik.
 * Nach dem Funkversuch M2 (ng/funk/m2_2026-11-28, ng/fpga/einbau_m2.md §10):
 *   - Start mit einem Teil-Reset (CTRL.rst_tx/rst_rx/rst_tb/rst_fifo, cfg.rst_beim_start): ein Neustart der Software
 *     ohne neuen Hochlauf findet wieder Synchronisation und Anmeldung (Befund 1).
 *   - ERR_STATUS wird je Bit gezählt (pl_stats_err); die NG-Zeile nennt die Bits seit der letzten Zeile (Befund 4: die
 *     "err N" der Statistikzeile waren ERR-Interrupts, alle mit tx_sat, kein budget).
 * HNAP-NG Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §3, §4; Naht ng/fpga/c1_naht.md §7, §8; nur mit
 * NG_CFG.sw_en = 1, also nur hnap_ng – für hnap_pl ändert sich nichts):
 *   - pl_init_common erkennt sw_en an cfg->ng_cfg[4]: dann muss der Bitstrom FEATURES[7] und VERSION >= 0x0003_0000 melden
 *     (sonst Abbruch vor dem ersten Schreibzugriff), SYMTAB wird symtab_ng2 (gen/symtab_ng2.h, Arbeitspaket C1.3), und vor
 *     tb_run stehen NG_UE_ID = 0, SW_TAB0/1 = 0, RX_DESC = 0xF000F000 (kein Empfang), NG_KTX_ST.clr (Kontext n = 0).
 *     Fehlte gen/symtab_ng2.h beim Übersetzen (__has_include), bricht nur der Start mit sw_en = 1 ab.
 *   - pl_read_pkt liest 0xA7 mit sechs Kopfworten (W5 in p->kennung … p->maske); für 0xA5/0xA6 sind die neuen Felder 0.
 *     pl_stats_ng übergeht Pakete Typ 10 und verlorene Schlitze (len 0), sie haben keine Messwerte eines Datenschlitzes.
 *   - Ringe, SW_TAB, RX_DESC, NG_UE_ID, NG_KTX (c1_naht.md §8), Zähler 0x180–0x194 (pl_c1_zaehler_lesen), Musterbetrieb
 *     (pl_c1_worte, pl_c1_muster_z, pl_c1_muster_pruefen; Festlegungen im Kopf der Funktionen und in phy_pl.h).
 * Meilenstein C2 (Arbeitspaket C2.12; Naht ng/fpga/c2_naht.md §9, wirkt nur mit NG_CFG.harq_en oder ton_en):
 *   - pl_init_common: trägt cfg->ng_cfg harq_en oder ton_en, muss der Bitstrom FEATURES[8] und VERSION >= 0x0004_0000 melden
 *     (sonst Abbruch vor dem ersten Schreibzugriff – hnap_ng fragt vorher selbst und fällt auf den Stand C1 zurück). Mit
 *     ton_en wird die Tafel symtab_ng3 geladen (gen/symtab_ng3.h, T1/T2 als Typ 13), sonst symtab_ng2. Vor CTRL stehen dann
 *     UE_TON = 0, NG_TON = cfg->ng_ton bzw. die Vorgabe 128/36/60 (C2.2) und – mit harq_en – NG_HARQ.clr.
 *     ENTSCHEIDUNG: ohne die beiden Schalter fasst pl_init_common keines der neuen Register an (Folge der Zugriffe wie C1).
 *   - Paket 0xA7 Typ 8 (Ton): pl_read_pkt liest es wie jedes 0xA7-Paket, pl_pkt_ton zerlegt die 52 Nutzbytes; pl_stats_ng
 *     übergeht es (keine Messwerte eines Datenschlitzes).
 *   - Musterbetrieb mit Tönen: pl_c1_worte (Festlegungen im Kopf der Funktion und in phy_pl.h, Abschnitt "Meilenstein C2").
 * Meilenstein C3 (Arbeitspaket C3.14; Naht ng/fpga/c3_naht.md §12, §9; wirkt nur mit cfg->c3 = 1, phy_pl.h Abschnitt
 * "Meilenstein C3"):
 *   - pl_init_common: mit c3 gilt statt der Prüfungen auf FEATURES[5]/[7]/[8] allein pl_c3_bitstrom (VERSION >= 0x0005_0000 und
 *     FEATURES[10]) – mit Stufe 3 ist FEATURES[5] = 0, jedes ältere Programm bricht dort ab (c3_naht.md §0 Nr. 5). Sonst Abbruch
 *     vor dem ersten Schreibzugriff. Tafel: symtab_ng4 (gen/symtab_ng4.h, C3.4; C3.20: ra_alt mit symtab_ng3 entfällt).
 *     Vor CTRL stehen dann zusätzlich NG_SYNC = cfg->ng_sync (0: Vorgabe 0x0001_0410) und NG_UE_ID = cfg->ng_ue_id (mit
 *     sb_lesen). Die Schreibzugriffe auf BS_SYNCINFO, UE_ID, ASSIGNp, UE_ULCTRL und USERTAB entfallen (c3_naht.md §12
 *     "Start"; die Register werden mit Stufe 3 wirkungslos). Ohne c3 ist die Folge der Zugriffe Wort für Wort wie C2, außer
 *     dass C3.20 die Schreibzugriffe auf die mit Stufe 3 entfallenen Register auch dort gestrichen hat (ihre Namen gibt es in
 *     hnap_regs.h nicht mehr); 0x084 heißt UE_RA.
 *   - Pakete 0xA7 Typ 11 und 12 liest pl_read_pkt wie jedes 0xA7-Paket; pl_pkt_sb/pl_pkt_ra zerlegen sie, pl_stats_ng
 *     übergeht sie (keine Messwerte eines Datenschlitzes).
 */
#include "phy_pl.h"
#include "gen/symtab_ng1.h"
/* symtab_ng2 entsteht in Arbeitspaket C1.3 (fpga_ng/tools/gen_symtab_ng2.py -> sw/gen/symtab_ng2.h, Format wie symtab_ng1.h,
 * Feld hnap_symtab_ng2[256]); ohne die Datei baut hnap_pl unverändert, hnap_ng bricht beim Start mit sw_en = 1 ab */
#if defined(__has_include)
#if __has_include("gen/symtab_ng2.h")
#include "gen/symtab_ng2.h"
#define PL_HAT_SYMTAB_NG2 1
#endif
/* symtab_ng3 (C2.5, fpga_ng/tools/gen_symtab_ng3.py -> sw/gen/symtab_ng3.h, Feld hnap_symtab_ng3[256]) ebenso: ohne die
 * Datei bricht nur der Start mit ton_en = 1 ab */
#if __has_include("gen/symtab_ng3.h")
#include "gen/symtab_ng3.h"
#define PL_HAT_SYMTAB_NG3 1
#endif
/* symtab_ng4 (C3.4, fpga_ng/tools/gen_symtab_ng4.py -> sw/gen/symtab_ng4.h, Feld hnap_symtab_ng4[256] nach dem Muster von
 * symtab_ng3.h) ebenso: ohne die Datei bricht nur der Start mit c3 = 1 ab */
#if __has_include("gen/symtab_ng4.h")
#include "gen/symtab_ng4.h"
#define PL_HAT_SYMTAB_NG4 1
#endif
/* symtab_ng5 (C4, fpga_ng/tools/gen_symtab_ng5.py -> sw/gen/symtab_ng5.h, Feld hnap_symtab_ng5[256]) ebenso: ohne die Datei
 * bricht nur der Start mit c4 und Sondierung (pl_cfg.sond_periode) ab */
#if __has_include("gen/symtab_ng5.h")
#include "gen/symtab_ng5.h"
#define PL_HAT_SYMTAB_NG5 1
#endif
#endif

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void pl_cfg_default(pl_cfg *c)
{
    memset(c, 0, sizeof *c);
    c->rate_shift = 0x0E0Du;          /* rx 13, tx 14 (ARCH §4.2, §17 W7) */
    /* lead = 68 (ARCH §5.2.2); tail = 34: Auslauf des Sendetiefpasses G33 (txlp_en = 1, einbau_m1.md §5) */
    c->ptt = HNAP_FLD_PREP(HNAP_PTT_LEAD, PL_PTT_LEAD) | HNAP_FLD_PREP(HNAP_PTT_TAIL, PL_PTT_TAIL);
    c->sched_sym = 40;
    c->latch_lead = 2;
    c->smp_tick_n = 136;
    /* Laufzeit Kernausgang -> Kerneingang am Gerät: 18 (Ratenwandler) + 17 (G33) Abtastwerte je Richtung; damit ist
     * rach_timing = doppelte Laufzeit von AD9361 und Strecke (>= 0). RX_OFFSET_SMP wirkt nur an der BS, UL_OFFSET_SMP
     * nur am UE (rtl/hnap_timebase.v:75-76); beide Rollen bekommen beide Werte. */
    c->rx_offset_smp = PL_OFFSET_GERAET;
    c->ul_offset_smp = PL_OFFSET_GERAET;
    c->ta_korr = 0;
    c->compat = 0;
    c->sync_thr = 0;
    c->rxgain = -128;                 /* wie phy_bs_init (H/phy/phy_bs.c:83-84) */
    c->txgain = -128;
    c->set_rf_enable = 1;
    c->check_symtab = 1;
    c->dl_rueckfall = PL_DL_RUECKFALL;
    c->ng_cfg = pl_ng_cfg_default();  /* 0x302 (einbau_plan.md §5 Nr. 10) */
    c->ng_muster = -1;
    c->rst_beim_start = 1;
    c->anmeldung_verloren = PL_ANMELDUNG_VERLOREN;
    c->dl_schonfrist = 0;
    c->ng_ton = 0;                    /* C2: 0 = Vorgabe 128/36/60 (nur mit harq_en/ton_en geschrieben) */
    c->c3 = 0;                        /* C3: 0 = Verhalten wie C2 (phy_pl.h, Abschnitt "Meilenstein C3") */
    c->ng_sync = 0;
    c->ng_ue_id = 0;
    c->neusuche_sf = 0;
    c->sync_thr_s3 = 0;               /* C3-Nachtrag: keine Umschaltung von SYNC_THR (pl_sync_thr_einstellen) */
    c->c4 = 0;                        /* C4: 0 = Stand C3, kein Zugriff auf die neuen Register (phy_pl.h, "Meilenstein C4") */
    c->ng_ktx_cfg = 0;
    c->fein = 0;
    c->mitteln_opt = 0;
    c->sond_periode = 0;              /* C4b: 0 = keine Sondierung, Tafel symtab_ng4 (phy_pl.h, "Meilenstein C4", C4b) */
    c->gruppen = 0;
}

const char *const PL_ERR_NAME[8] = { "late_commit", "rxq_ovf", "afifo_rx_ovf", "afifo_tx_unf", "tx_sat", "ring_ovr",
                                     "lclk_stopped", "budget" };

void pl_stats_err(pl_stats *s, uint32_t e)
{
    s->err_status_or |= e;
    for (unsigned b = 0; b < 8; b++)
        if ((e >> b) & 1u) s->err_bit[b]++;
}

uint32_t pl_ng_cfg_default(void)
{
    return HNAP_FLD_PREP(HNAP_NG_CFG_BC_STUFE, pl_ng_stufe(0)) | HNAP_NG_CFG_WIN_EN_MASK | HNAP_NG_CFG_TXLP_EN_MASK;
}

int pl_ng_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version)
{
    uint32_t f = pl_rd(dev, HNAP_REG_FEATURES), v = pl_rd(dev, HNAP_REG_VERSION);
    if (features) *features = f;
    if (version) *version = v;
    return (f & HNAP_FEATURES_NG_MASK) != 0 && (v >> 16) >= 0x0002u;
}

/* Startfolge; role = ROLE ([0] role_tx, [1] role_rx). Der Sender/Empfaenger startet erst mit dem letzten
 * Schreibzugriff auf CTRL. */
int pl_init_common(pl_dev *dev, const pl_cfg *cfg, uint32_t role, uint32_t irq_mask)
{
    uint32_t id = pl_rd(dev, HNAP_REG_ID);
    if (id != HNAP_ID_RESET) {
        fprintf(stderr, "[PL] ID 0x%08x statt 0x%08x - kein HNAP-Bitstrom?\n", id, HNAP_ID_RESET);
        return -1;
    }
    uint32_t feat, ver;
    /* C3 (Kopf): mit cfg->c3 allein der Stand C3 (VERSION >= 5.0, FEATURES[10]) - FEATURES[5] ist ab Stufe 3 gelöscht */
    const int c3 = cfg->c3 != 0;
    const int c4 = c3 && cfg->c4 != 0;                                      /* C4 nur auf dem Stand C3 (phy_pl.h) */
    if (c4 && !pl_c4_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[PL] cfg.c4 = 1, aber der Bitstrom meldet VERSION 0x%08x, FEATURES 0x%08x (nötig >= 0x00060000 und "
                        "FEATURES[9]) - Abbruch ohne Schreibzugriff\n", ver, feat);
        return -1;
    }
    if (c3 && !pl_c3_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[PL] Programm des Stands C3 verlangt VERSION >= 0x00050000 und FEATURES[10] (c3), der Bitstrom meldet "
                        "VERSION 0x%08x, FEATURES 0x%08x - Abbruch ohne Schreibzugriff (Bitstrom und Programme des Stands C2: "
                        "ng/stand/c2_bau, ng/stand/c2_sw)\n", ver, feat);
        return -1;
    }
    if (c3 && !(cfg->ng_cfg & HNAP_NG_CFG_SW_EN_MASK)) {
        fprintf(stderr, "[PL] Stand C3 ohne NG_CFG.sw_en (NG_CFG 0x%08x) - Abbruch ohne Schreibzugriff\n", cfg->ng_cfg);
        return -1;
    }
    const int sond = c4 && cfg->sond_periode != 0;                          /* C4b: Sondierung mit symtab_ng5 (phy_pl.h) */
    const uint16_t *tafel_c3 = c3 ? (sond ? pl_symtab_ng5() : pl_symtab_ng4()) : NULL;   /* C3.20: ohne ra_alt (symtab_ng3) */
    if (c3 && !tafel_c3) {
        fprintf(stderr, "[PL] Stand C3 braucht die Tafel %s (sw/gen/%s.h fehlte beim Übersetzen) - Abbruch\n",
                sond ? "symtab_ng5" : "symtab_ng4", sond ? "symtab_ng5" : "symtab_ng4");
        return -1;
    }
    if (c3 && !sond && pl_symtab_ng4_pruefen() != 0)
        fprintf(stderr, "[PL] Warnung: symtab_ng4 weicht an %d Stellen von symtab_ng3 + c3_naht.md §2.1 ab (geladen wird sie "
                        "trotzdem)\n", pl_symtab_ng4_pruefen());
    if (!c3 && !pl_ng_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[PL] Bitstrom ohne HNAP-NG-Datenschlitz (FEATURES 0x%08x, Bit 5 = %u; VERSION 0x%08x, nötig "
                        ">= 0x00020000): diese Software sendet nur NG-Schlitze - Abbruch ohne Schreibzugriff\n",
                feat, (unsigned)HNAP_FLD_GET(feat, HNAP_FEATURES_NG), ver);
        return -1;
    }
    /* C1 (hnap_ng): Steuerworte nur mit einem Bitstrom, der sie kann (Plan §5.1 C1.10); sonst Abbruch vor dem ersten
     * Schreibzugriff - ein M2-Bitstrom kennt die Register 0x180 ff. nicht */
    const int c1 = (cfg->ng_cfg & HNAP_NG_CFG_SW_EN_MASK) != 0;
    if (c1 && !c3 && !pl_c1_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[PL] NG_CFG.sw_en = 1 verlangt FEATURES[7] (Steuerworte) und VERSION >= 0x00030000, der Bitstrom "
                        "meldet FEATURES 0x%08x, VERSION 0x%08x - Abbruch ohne Schreibzugriff (mit diesem Bitstrom hnap_pl "
                        "benutzen)\n", feat, ver);
        return -1;
    }
    if (c1 && !c3 && !pl_symtab_ng2()) {
        fprintf(stderr, "[PL] NG_CFG.sw_en = 1 braucht die Tafel symtab_ng2 (sw/gen/symtab_ng2.h fehlte beim Übersetzen) - "
                        "Abbruch\n");
        return -1;
    }
    if (c1 && !c3 && pl_symtab_ng2_pruefen() != 0)
        fprintf(stderr, "[PL] Warnung: symtab_ng2 weicht an %d Stellen von symtab_ng1 + c1_naht.md §1 Nr. 2 ab "
                        "(geladen wird sie trotzdem)\n", pl_symtab_ng2_pruefen());
    /* C2 (hnap_ng mit Wiederholung oder Tönen): nur mit sw_en und einem Bitstrom, der beides kann (Plan §5.2 C2.12); ein
     * Bitstrom C1 kennt die Register 0x198, 0x19C, 0x1E0, 0x1F0, 0x1F4 und den Typ 13 der Symboltafel nicht */
    const uint32_t c2_bits = cfg->ng_cfg & (HNAP_NG_CFG_HARQ_EN_MASK | HNAP_NG_CFG_TON_EN_MASK);
    const int c2_ton = (c2_bits & HNAP_NG_CFG_TON_EN_MASK) != 0;
    if (c2_bits && !c1) {
        fprintf(stderr, "[PL] NG_CFG 0x%08x: harq_en/ton_en wirken nur mit sw_en = 1 - Abbruch ohne Schreibzugriff\n",
                cfg->ng_cfg);
        return -1;
    }
    if (c2_bits && !c3 && !pl_c2_bitstrom(dev, &feat, &ver)) {
        fprintf(stderr, "[PL] NG_CFG.harq_en/ton_en verlangen FEATURES[8] (Töne, Wiederholung) und VERSION >= 0x00040000, der "
                        "Bitstrom meldet FEATURES 0x%08x, VERSION 0x%08x - Abbruch ohne Schreibzugriff (hnap_ng ohne diese "
                        "Schalter läuft an diesem Bitstrom wie im Stand C1)\n", feat, ver);
        return -1;
    }
    if (c2_ton && !c3 && !pl_symtab_ng3()) {
        fprintf(stderr, "[PL] NG_CFG.ton_en = 1 braucht die Tafel symtab_ng3 (sw/gen/symtab_ng3.h fehlte beim Übersetzen) - "
                        "Abbruch\n");
        return -1;
    }
    if (c2_ton && !c3 && pl_symtab_ng3_pruefen() != 0)
        fprintf(stderr, "[PL] Warnung: symtab_ng3 weicht an %d Stellen von symtab_ng2 + c2_naht.md §1 Nr. 2 ab "
                        "(geladen wird sie trotzdem)\n", pl_symtab_ng3_pruefen());
    if (pl_ng_tafel_pruefen() != 0) {
        fprintf(stderr, "[PL] Paketgrößen in sw/pl_tbs.c passen nicht zu HNAP_TBS_BYTES_INIT (ng_regs.yaml) - Abbruch\n");
        return -1;
    }
    if (cfg->ng_cfg & ~(HNAP_NG_CFG_BC_STUFE_MASK | HNAP_NG_CFG_WIN_EN_MASK | HNAP_NG_CFG_TXLP_EN_MASK |
                        (c1 ? HNAP_NG_CFG_SW_EN_MASK | HNAP_NG_CFG_HARQ_EN_MASK | HNAP_NG_CFG_TON_EN_MASK : 0u))) {
        fprintf(stderr, "[PL] NG_CFG 0x%08x setzt undefinierte Bits\n", cfg->ng_cfg);
        return -1;
    }
    if (cfg->latch_lead < 2) {
        fprintf(stderr, "[PL] LATCH_LEAD %u < 2 unzulaessig (ARCH §5.2.1)\n", cfg->latch_lead);
        return -1;
    }
    /* Zeitbasis, Sender, Empfaenger anhalten; rf_enable bleibt, wie es hnap_up.sh gesetzt hat */
    uint32_t rf = pl_rd(dev, HNAP_REG_CTRL) & HNAP_CTRL_RF_ENABLE_MASK;
    if (cfg->set_rf_enable) rf = HNAP_CTRL_RF_ENABLE_MASK;
    pl_wr(dev, HNAP_REG_CTRL, rf);
    pl_wr(dev, HNAP_REG_IRQ_ENABLE, 0);
    if (cfg->rst_beim_start) {
        /* Neustart der Software ohne neuen Hochlauf (Funkversuch M2, Befund 1): das Ende des vorigen Programms hat nur
         * tb_run/tx_enable/rx_enable gelöscht. Die Zeitbasis beginnt beim nächsten tb_run wieder bei t_abs = 0, ohne
         * tb_restart-Puls (hnap_timebase.v:187, 374-379: tb_restart nur nach tb_lost). Die Empfangskette behält aber
         * ihren Zustand: eine Ablaufsteuerung, die beim Anhalten auf ein Fensterende wartete (hnap_slotctl.v:583-587
         * I_WWIN, hnap_slotctl_bs.v:632-636 B_WWIN, ng_rx_slot nach dem Schlitzauftrag), wartet auf einen Abtastwert mit
         * der alten Nummer, bis t_abs ihn wieder erreicht - so lange, wie das vorige Programm lief. Am UE zählt dann
         * CNT_SYNC nicht mehr, es kommt kein DLCTRL und keine Anmeldung. Hier deshalb einmal alle Teil-Resets
         * (ng_core.v:285-287, ng_top.v:164): Empfangskette, RXQ und Kontexte (rst_rx), Sendekette (rst_tx), Zeitbasis
         * (rst_tb), Async-FIFOs und Ratenwandler (rst_fifo, wie ein Wechsel von rf_enable in hnap_up.sh). Während
         * rst_tx/rst_rx stehen, werden SYMTAB und CTX nicht angefasst (SLVERR, ARCH §16.2 Nr. 47). */
        pl_wr(dev, HNAP_REG_CTRL, rf | HNAP_CTRL_RST_TX_MASK | HNAP_CTRL_RST_RX_MASK | HNAP_CTRL_RST_TB_MASK |
                                  HNAP_CTRL_RST_FIFO_MASK);
        (void)pl_rd(dev, HNAP_REG_CTRL);              /* Schreibzugriff abgeschlossen: der Reset lag mindestens an */
        pl_wr(dev, HNAP_REG_CTRL, rf);
    }
    if (cfg->check_symtab) {
        if (c3) pl_symtab_check_tafel(dev, tafel_c3, 1);             /* C3: symtab_ng4 (Kopf) */
        else if (c2_ton) pl_symtab_check_tafel(dev, pl_symtab_ng3(), 1);  /* dazu T1/T2 als Typ 13 (c2_naht.md §1 Nr. 2) */
        else if (c1) pl_symtab_check_tafel(dev, pl_symtab_ng2(), 1); /* Art-Bits der Steuer-Symbole (c1_naht.md §1 Nr. 2) */
        else pl_symtab_check(dev, 1);
    }
    pl_wr(dev, HNAP_REG_RATE_SHIFT, cfg->rate_shift);
    pl_wr(dev, HNAP_REG_NG_CFG, cfg->ng_cfg);          /* Pflichtschritt (Reset 0), vor rx_enable/tx_enable */
    uint32_t ng_rb = pl_rd(dev, HNAP_REG_NG_CFG);
    if (ng_rb != cfg->ng_cfg) {
        fprintf(stderr, "[PL] NG_CFG geschrieben 0x%08x, gelesen 0x%08x - Abbruch (Sender und Empfänger bleiben aus)\n",
                cfg->ng_cfg, ng_rb);
        return -1;
    }
    pl_wr(dev, HNAP_REG_ROLE, role);
    pl_wr(dev, HNAP_REG_COMPAT, cfg->compat);
    pl_wr(dev, HNAP_REG_RX_OFFSET_SMP, (uint32_t)cfg->rx_offset_smp & 0xFFFFu);
    pl_wr(dev, HNAP_REG_UL_OFFSET_SMP, (uint32_t)cfg->ul_offset_smp & 0xFFFFu);
    pl_wr(dev, HNAP_REG_TIMING_ADVANCE, 0);
    pl_wr(dev, HNAP_REG_PTT, cfg->ptt);
    pl_wr(dev, HNAP_REG_SCHED, HNAP_FLD_PREP(HNAP_SCHED_SCHED_SYM, cfg->sched_sym) |
                               HNAP_FLD_PREP(HNAP_SCHED_LATCH_LEAD, cfg->latch_lead) |
                               HNAP_FLD_PREP(HNAP_SCHED_SMP_TICK_N, cfg->smp_tick_n));
    if (cfg->sync_thr) pl_wr(dev, HNAP_REG_SYNC_THR, cfg->sync_thr);
    /* C3.20: BS_SYNCINFO, UE_ID (nur ohne c3) und UE_ULCTRL, ASSIGNp, USERTAB entfallen (Stufe 3, Kopf) */
    pl_wr(dev, HNAP_REG_UE_RA, 0);                      /* C3: 0x084 (Anfrage; C3.20: Name UE_RA, war UE_RACH) */
    pl_wr(dev, HNAP_REG_TX_DESC0, 0);
    pl_wr(dev, HNAP_REG_TX_DESC1, 0);
    if (c3) {
        /* C3 (c3_naht.md §12 "Start", vor CTRL): Freilauf und Fenster der Synchronisation, Vorwissen der Anfrage (BS) */
        pl_write_ng_sync(dev, cfg->ng_sync ? cfg->ng_sync : pl_ng_sync_wert(PL_SYNC_HALT, PL_SYNC_FENSTER, 1));
    }
    if (c1) {
        /* C1: kein Steuerwort, kein UL-Empfang, keine Kennung, Kontext ohne Vorwissen, bis die Andockschicht schreibt
         * (RX_DESC-Reset 0xF000F000 und "ohne COMMIT = Stufe 15", c1_naht.md §2); C3: NG_UE_ID mit sb_lesen (Kopf) */
        static const uint16_t kein[4] = { PL_RX_DESC_KEIN, PL_RX_DESC_KEIN, PL_RX_DESC_KEIN, PL_RX_DESC_KEIN };
        pl_wr(dev, HNAP_REG_NG_UE_ID, c3 ? cfg->ng_ue_id : 0u);
        pl_write_sw_tab(dev, 0, 0);
        pl_write_sw_tab(dev, 1, 0);
        pl_write_rx_desc(dev, 0, kein);
        pl_write_rx_desc(dev, 1, kein);
        pl_ktx_loeschen(dev);
    }
    if (c2_bits) {
        /* C2 (c2_naht.md §9 "Start", alles vor CTRL): keine Anforderung, Quittungsart E bis die Andockschicht schreibt;
         * Schwellen der Tonerkennung (wirken nur an der BS); DL-Prozesse des UE unbekannt (wirkt nur am UE) */
        pl_write_ue_ton(dev, 0);
        if (cfg->ng_ton)
            pl_write_ng_ton(dev, HNAP_FLD_GET(cfg->ng_ton, HNAP_NG_TON_C16), HNAP_FLD_GET(cfg->ng_ton, HNAP_NG_TON_XN),
                            HNAP_FLD_GET(cfg->ng_ton, HNAP_NG_TON_XM));
        else
            pl_write_ng_ton(dev, PL_NG_TON_C16, PL_NG_TON_XN, PL_NG_TON_XM);
        if (c2_bits & HNAP_NG_CFG_HARQ_EN_MASK) pl_harq_ruecksetzen(dev);
    }
    if (c4) {
        /* C4 (c4_naht.md §9 "Start", alles vor CTRL): alle Kontexte löschen, NG_KTX_CFG; BS keine Mittelung; UE Ist-Zeitvorhalt
         * und Ist-Dämpfung ausdrücklich auf 0 – sofort fällig, (frame 0, sf 0) nach rst_tb (B10) */
        pl_ktx_alle_loeschen(dev);
        pl_wr(dev, HNAP_REG_NG_KTX_CFG, cfg->ng_ktx_cfg ? cfg->ng_ktx_cfg : pl_ng_ktx_cfg_wert(0, 0, 0, PL_C4_SH_MAX, 0u));
        if (role == 0u) pl_write_ng_mittel(dev, 0u);
        else pl_write_stell(dev, 0u, 0u, 0u, 0u);
        if (sond && role == 0u) pl_wr(dev, HNAP_REG_RX_SOND, 0u);   /* C4b: keine Sondierung erwartet, bis der Plan schreibt */
    }
    pl_wr(dev, HNAP_REG_RING_CTRL, HNAP_FLD_PREP(HNAP_RING_CTRL_TRIGGER, cfg->rx_ring_trig));
    pl_wr(dev, HNAP_REG_ERR_STATUS, 0xFFFFFFFFu);      /* W1C */
    pl_wr(dev, HNAP_REG_IRQ_STATUS, 0xFFFFFFFFu);
    pl_wr(dev, HNAP_REG_IRQ_ENABLE, irq_mask);
    pl_wr(dev, HNAP_REG_CTRL, rf | HNAP_CTRL_TB_RUN_MASK | HNAP_CTRL_TX_ENABLE_MASK | HNAP_CTRL_RX_ENABLE_MASK);
    return 0;
}

/* SYMTAB gegen die Tabelle symtab_ng1 pruefen (gelesen wird die Empfangs-Instanz, ARCH §17 W2) und bei
 * write_if_diff an beide Instanzen schreiben. Nur bei tb_run = 0 und rst_tx = 0 zulaessig. */
int pl_symtab_check(pl_dev *dev, int write_if_diff)
{
    int ndiff = 0;
    for (unsigned a = 0; a < 256; a++)
        if ((pl_rd(dev, HNAP_WIN_SYMTAB_OFFSET + 4 * a) & 0xFFFu) != hnap_symtab_ng1[a]) ndiff++;
    if (write_if_diff) {
        /* immer schreiben: die Sende-Instanz ist nicht lesbar und kann nach einem Soft-Reset abweichen */
        for (unsigned a = 0; a < 256; a++) pl_wr(dev, HNAP_WIN_SYMTAB_OFFSET + 4 * a, hnap_symtab_ng1[a]);
    }
    return ndiff;
}

void pl_write_txmem(pl_dev *dev, unsigned par, unsigned slot, const uint8_t *b, unsigned n)
{
    uint32_t base = HNAP_TXMEM_OFFSET(par, slot);
    for (unsigned i = 0; i < n; i += 4) {
        uint32_t w = 0;
        for (unsigned j = 0; j < 4 && i + j < n; j++) w |= (uint32_t)b[i + j] << (8 * j);
        pl_wr(dev, base + i, w);
    }
}

/* ein Paket lesen (ARCH §8.3); *level = RXQ_LEVEL (Worte vollstaendiger Pakete), wird heruntergezaehlt.
 * Das erste Kopfbyte entscheidet: 0xA5 = 4 Kopfworte (Steuerkanäle, Überlaufmarke, TRACE), 0xA6 = 5 Kopfworte
 * (NG-Datenpakete), 0xA7 = 6 Kopfworte (nur mit NG_CFG.sw_en = 1: W0–W4 wie 0xA6, W5; Datenpakete samt verlorener
 * Schlitze mit len 0, Typ 10 Steuerworte). Ein Paket steht immer vollständig in der RXQ (RXQ_LEVEL zählt nur ganze
 * Pakete). */
int pl_read_pkt(pl_dev *dev, pl_pkt *p, uint32_t *level)
{
    if (*level < HNAP_RXQ_HEADER_WORDS) return 0;
    p->w[0] = pl_rd(dev, HNAP_REG_RXQ_DATA);
    unsigned magic = p->w[0] >> 24, nh;
    if (magic == HNAP_RXQ_MAGIC) nh = HNAP_RXQ_HEADER_WORDS;
    else if (magic == HNAP_RXQ_NG_MAGIC) nh = HNAP_RXQ_NG_HEADER_WORDS;
    else if (magic == HNAP_RXQ_C_MAGIC) nh = HNAP_RXQ_C_HEADER_WORDS;
    else { *level = 0; return -1; }
    if (*level < nh) { *level = 0; return -1; }
    for (unsigned i = 1; i < nh; i++) p->w[i] = pl_rd(dev, HNAP_REG_RXQ_DATA);
    p->ng = (magic == HNAP_RXQ_NG_MAGIC || magic == HNAP_RXQ_C_MAGIC);
    p->c = (magic == HNAP_RXQ_C_MAGIC);
    if (p->c) {
        p->kennung   = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_KENNUNG);
        p->prozess   = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_PROZESS);
        p->neu       = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_NEU);
        p->sendungen = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_SENDUNGEN);
        p->platz     = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_PLATZ);
        p->verloren  = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_VERLOREN);
        p->maske     = HNAP_FLD_GET(p->w[5], HNAP_RXQ_NG_W5_MASKE);
    } else {
        p->w[5] = 0;
        p->kennung = p->prozess = p->neu = p->sendungen = p->platz = p->verloren = p->maske = 0;
    }
    if (!p->ng) {
        p->type   = (p->w[0] >> 20) & 15u;
        p->userid = (p->w[0] >> 16) & 15u;
        p->mcs    = (p->w[0] >> 13) & 7u;
        p->crc_ok = (p->w[0] >> 12) & 1u;
        p->len    = p->w[0] & 0xFFFu;
        p->frame  = (p->w[1] >> 16) & 0xFFFFu;
        p->sf     = (p->w[1] >> 13) & 7u;
        p->slot   = (p->w[1] >> 11) & 3u;
        p->kind   = (p->w[1] >> 8) & 7u;
        p->parity = (p->w[1] >> 7) & 1u;
        p->flags  = p->w[1] & 0x7Fu;
        p->cfo    = (int32_t)p->w[2];
        p->timing = (int16_t)(p->w[3] >> 16);
        p->rssi_hi = p->w[3] & 0xFFFFu;
        p->w[4]   = 0;
        p->stufe  = PL_NG_KEINE;
        p->rv = p->syn_ok = p->durchlaeufe = 0;
        p->tau = 0;
        p->sum_yg = p->sum_yu = 0;
    } else {
        p->type   = HNAP_FLD_GET(p->w[0], HNAP_RXQ_NG_W0_TYPE);
        p->userid = HNAP_FLD_GET(p->w[0], HNAP_RXQ_NG_W0_USERID);
        p->stufe  = HNAP_FLD_GET(p->w[0], HNAP_RXQ_NG_W0_STUFE);
        p->len    = HNAP_FLD_GET(p->w[0], HNAP_RXQ_NG_W0_LEN);
        p->frame  = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_FRAME);
        p->sf     = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_SF);
        p->slot   = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_SLOT);
        p->rv     = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_RV);
        p->crc_ok = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_CRC_OK);
        p->parity = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_PARITY);
        p->syn_ok = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_SYN_OK);
        p->durchlaeufe = HNAP_FLD_GET(p->w[1], HNAP_RXQ_NG_W1_DURCHLAEUFE);
        p->cfo    = (int32_t)p->w[2];
        p->tau    = (int16_t)HNAP_FLD_GET(p->w[3], HNAP_RXQ_NG_W3_TAU);
        p->rssi_hi = HNAP_FLD_GET(p->w[3], HNAP_RXQ_NG_W3_RSSI_E_HI);
        p->sum_yg = HNAP_FLD_GET(p->w[4], HNAP_RXQ_NG_W4_SUM_YG);
        p->sum_yu = HNAP_FLD_GET(p->w[4], HNAP_RXQ_NG_W4_SUM_YU);
        p->mcs    = 0;
        p->kind   = HNAP_RXQ_KIND_BYTES;
        p->flags  = 0;
        p->timing = 0;
    }
    unsigned nw = (!p->ng && p->type == PL_PKT_OVF) ? 0 : (p->len + 3) / 4;
    for (unsigned i = 0; i < nw; i++) {
        uint32_t w = pl_rd(dev, HNAP_REG_RXQ_DATA);
        for (unsigned j = 0; j < 4 && 4 * i + j < p->len; j++) p->b[4 * i + j] = (uint8_t)(w >> (8 * j));
    }
    *level = (*level > nh + nw) ? *level - nh - nw : 0;
    return 1;
}

/* SNR je Datenzelle aus dem REF (ARCH §8.3 [NG]): (G - U)/(2 U), G = Σ|Y|² der 22 geraden (REF-)Träger, U = Σ|Y|² der
 * 22 ungeraden (nur Rauschen); das REF trägt je geradem Träger die doppelte Leistung einer Datenzelle. Beide
 * Mantissen haben denselben Exponenten. Untergrenze -30 dB; NAN, wenn kein Rauschwert vorliegt (U = 0). */
double pl_ng_snr_db(unsigned sum_yg, unsigned sum_yu)
{
    if (sum_yu == 0) return NAN;
    double lin = ((double)sum_yg - (double)sum_yu) / (2.0 * (double)sum_yu);
    if (lin < 1e-3) lin = 1e-3;
    return 10.0 * log10(lin);
}

double pl_ng_cfo_hz(int32_t dtheta)
{
    return (double)dtheta * 256000.0 / 4294967296.0;     /* wie pl_cfo_hz (pl_radio.c) und ng/sim/schlitz_fest.ablage_hz */
}

void pl_stats_ng(pl_stats *s, const pl_pkt *p)
{
    if (!p->ng) return;
    /* 0xA7 (nur hnap_ng): Paket Typ 10, Paket Typ 8 (Ton, C2) und verlorene Schlitze (len 0, W2–W4 = 0) tragen keine
     * Messwerte eines Schlitzes; C3: ebenso die Pakete Typ 11 (Systemblock) und 12 (Anfrage) */
    if (p->c && (p->type == HNAP_RXQ_TYPE_SW || p->type == HNAP_RXQ_TYPE_TON || p->type == HNAP_RXQ_TYPE_SB ||
                 p->type == HNAP_RXQ_TYPE_RA || p->verloren != 0)) return;
    unsigned st = p->stufe & 15u;
    uint64_t n_vor = 0;
    for (unsigned k = 0; k < 16; k++) n_vor += s->ng_pkt[k];
    s->ng_pkt[st]++;
    if (!p->crc_ok) s->ng_crc_bad[st]++;
    else s->ng_bytes_ok += p->len;
    if (!p->syn_ok) s->ng_syn_bad++;
    s->ng_durchl_sum += p->durchlaeufe;
    if (p->durchlaeufe > s->ng_durchl_max) s->ng_durchl_max = p->durchlaeufe;
    if (n_vor == 0 || p->tau < s->ng_tau_min) s->ng_tau_min = p->tau;
    if (n_vor == 0 || p->tau > s->ng_tau_max) s->ng_tau_max = p->tau;
    s->ng_tau_last = p->tau;
    s->ng_tau_sum += p->tau;
    double hz = pl_ng_cfo_hz(p->cfo);
    if (n_vor == 0 || hz < s->ng_cfo_min) s->ng_cfo_min = hz;
    if (n_vor == 0 || hz > s->ng_cfo_max) s->ng_cfo_max = hz;
    s->ng_cfo_sum += hz;
    s->ng_cfo_last = hz;
    double snr = pl_ng_snr_db(p->sum_yg, p->sum_yu);
    if (!isnan(snr)) {
        if (s->ng_snr_n == 0 || snr < s->ng_snr_min) s->ng_snr_min = snr;
        if (s->ng_snr_n == 0 || snr > s->ng_snr_max) s->ng_snr_max = snr;
        s->ng_snr_sum += snr;
        s->ng_snr_last = snr;
        s->ng_snr_n++;
    }
}

unsigned pl_stats_ng_zeile(const pl_stats *s, pl_ng_merk *m, const char *who, char *buf, size_t len)
{
    uint64_t n = 0, bad = 0, ges = 0, ges_bad = 0;
    char je[160] = "";
    size_t pj = 0;
    for (unsigned k = 0; k < 16; k++) {
        uint64_t dn = s->ng_pkt[k] - m->pkt[k], db = s->ng_crc_bad[k] - m->bad[k];
        n += dn;
        bad += db;
        ges += s->ng_pkt[k];
        ges_bad += s->ng_crc_bad[k];
        if (dn && pj < sizeof je)
            pj += (size_t)snprintf(je + pj, sizeof je - pj, " %u:%llu/%llu", k, (unsigned long long)dn, (unsigned long long)db);
    }
    int w;
    if (n == 0) {
        w = snprintf(buf, len, "[%s] NG: kein Paket 0xA6 seit der letzten Zeile (gesamt %llu, Prüfsumme falsch %llu)", who,
                     (unsigned long long)ges, (unsigned long long)ges_bad);
    } else {
        uint64_t nsnr = s->ng_snr_n - m->snr_n;
        w = snprintf(buf, len, "[%s] NG: +%llu Pakete 0xA6, Prüfsumme falsch %llu, Syndrom verfehlt %llu; Stufe:Zahl/falsch%s; "
                     "Durchläufe %.1f", who, (unsigned long long)n, (unsigned long long)bad,
                     (unsigned long long)(s->ng_syn_bad - m->syn_bad), je, (double)(s->ng_durchl_sum - m->durchl) / (double)n);
        if (w > 0 && (size_t)w < len && nsnr)
            w += snprintf(buf + w, len - (size_t)w, ", SNR %.1f dB", (s->ng_snr_sum - m->snr_sum) / (double)nsnr);
        if (w > 0 && (size_t)w < len)
            w += snprintf(buf + w, len - (size_t)w, ", Ablage %+.0f Hz, tau %+.1f/8; gesamt %llu (falsch %llu)",
                          (s->ng_cfo_sum - m->cfo_sum) / (double)n, (double)(s->ng_tau_sum - m->tau_sum) / (double)n,
                          (unsigned long long)ges, (unsigned long long)ges_bad);
    }
    /* ERR_STATUS je Bit seit der letzten Zeile (Interrupt-Durchläufe mit gesetztem Bit; budget fasst alle verlorenen
     * NG-Schlitze, Sende- und Ratenwandler-Budgets zusammen - das Register unterscheidet sie nicht) */
    if (w > 0 && (size_t)w < len) {
        int any = 0;
        w += snprintf(buf + w, len - (size_t)w, "; ERR_STATUS seit der letzten Zeile:");
        for (unsigned b = 0; b < 8 && w > 0 && (size_t)w < len; b++) {
            uint64_t d = s->err_bit[b] - m->err_bit[b];
            if (d) { w += snprintf(buf + w, len - (size_t)w, " %s %llu", PL_ERR_NAME[b], (unsigned long long)d); any = 1; }
        }
        if (!any && w > 0 && (size_t)w < len) snprintf(buf + w, len - (size_t)w, " keins");
    }
    for (unsigned b = 0; b < 8; b++) m->err_bit[b] = s->err_bit[b];
    for (unsigned k = 0; k < 16; k++) { m->pkt[k] = s->ng_pkt[k]; m->bad[k] = s->ng_crc_bad[k]; }
    m->durchl = s->ng_durchl_sum;
    m->snr_n = s->ng_snr_n;
    m->snr_sum = s->ng_snr_sum;
    m->cfo_sum = s->ng_cfo_sum;
    m->tau_sum = s->ng_tau_sum;
    m->syn_bad = s->ng_syn_bad;
    return (unsigned)n;
}

void pl_ng_muster(uint8_t *d, unsigned n, uint32_t z)
{
    if (n < 6) return;
    d[0] = (uint8_t)(z >> 24);
    d[1] = (uint8_t)(z >> 16);
    d[2] = (uint8_t)(z >> 8);
    d[3] = (uint8_t)z;
    for (unsigned i = 4; i < n - 2; i++) d[i] = (uint8_t)(z + i);
    unsigned crc = crc_generate_key(LIQUID_CRC_16, d, n - 2);
    d[n - 2] = (uint8_t)(crc >> 8);              /* oberes Byte zuerst, wie lchan_calc_crc (H/mac/mac_channels.c:117-119) */
    d[n - 1] = (uint8_t)crc;
}

/* Liegt die Sendezeitbasis now noch im Subframe von ref (gleicher Frame/Subframe) und vor Symbol last_sym?
 * (Frame-Nummern sind 12 bit, die Pruefung vergleicht nur Gleichheit.) */
int pl_tx_before(uint32_t now, uint32_t ref, unsigned last_sym)
{
    return pl_tb_frame(now) == pl_tb_frame(ref) && pl_tb_sf(now) == pl_tb_sf(ref) && pl_tb_sym(now) < last_sym;
}

const char *pl_pkt_type_name(unsigned t)
{
    static const char *n[16] = { "dl_uni", "dl_brc", "syncinfo", "dlctrl", "ul_data", "ulctrl", "assoc_req",
                                 "sync_ev", "ton", "t9", "t10", "t11", "t12", "t13", "trace", "ovf_mark" };
    return n[t & 15];
}

void pl_stats_print(const pl_stats *s, const char *who)
{
    printf("[%s] irq %llu (sf %llu rxq %llu dlctrl %llu late %llu err %llu sync+ %llu sync- %llu) sched %llu "
           "late_skip %llu late_abort %llu commits %llu ctx bind %llu rebind %llu del %llu disc %llu tmo %llu "
           "err_or 0x%02x\n", who,
           (unsigned long long)s->irq, (unsigned long long)s->irq_sf, (unsigned long long)s->irq_rxq,
           (unsigned long long)s->irq_dlctrl, (unsigned long long)s->irq_late, (unsigned long long)s->irq_err,
           (unsigned long long)s->irq_sync_gain, (unsigned long long)s->irq_sync_loss,
           (unsigned long long)s->sched_runs, (unsigned long long)s->sched_late_skip,
           (unsigned long long)s->sched_late_abort, (unsigned long long)s->commits,
           (unsigned long long)s->ctx_bind, (unsigned long long)s->ctx_rebind, (unsigned long long)s->ctx_delete,
           (unsigned long long)s->ctx_discard, (unsigned long long)s->ctx_timeout, s->err_status_or);
    if (s->err_status_or) {
        /* "err" oben zählt ERR-Interrupts; welche Merker sie trugen (Befund 4 des Funkversuchs M2: alle tx_sat) */
        printf("[%s]   ERR_STATUS je Bit (Interrupts mit gesetztem Bit):", who);
        for (unsigned b = 0; b < 8; b++)
            if (s->err_bit[b]) printf(" %s %llu", PL_ERR_NAME[b], (unsigned long long)s->err_bit[b]);
        printf("\n");
    }
    if (s->anmeldung_verloren)
        printf("[%s]   Anmeldung %llu-mal als verloren erkannt (BS wies das UE nicht mehr zu) - neu angemeldet\n", who,
               (unsigned long long)s->anmeldung_verloren);
    for (unsigned t = 0; t < 16; t++)
        if (s->pkt[t]) printf("[%s]   %-10s %llu (CRC schlecht %llu)\n", who, pl_pkt_type_name(t),
                              (unsigned long long)s->pkt[t], (unsigned long long)s->pkt_crc_bad[t]);
    uint64_t n = 0;
    for (unsigned k = 0; k < 16; k++) n += s->ng_pkt[k];
    if (s->muster_slots) printf("[%s]   NG-Prüfmuster: %llu Schlitze beauftragt\n", who, (unsigned long long)s->muster_slots);
    if (s->ra_n || s->assoc_ignored_early)
        printf("[%s]   RA: %llu angenommen, rach_timing zuletzt %d (min %d, max %d) Abtastwerte; %llu verworfen, weil "
               "rach_timing < 0 (dann RX_OFFSET_SMP/UL_OFFSET_SMP verkleinern)\n", who, (unsigned long long)s->ra_n,
               s->ra_timing_last, s->ra_timing_min, s->ra_timing_max, (unsigned long long)s->assoc_ignored_early);
    if (s->dl_rueckfall)
        printf("[%s]   DL-Stufe %llu-mal durch die Rückfallregel gewechselt (Pakete der eigenen Stufe in Folge falsch)\n",
               who, (unsigned long long)s->dl_rueckfall);
    if (!n) {
        printf("[%s]   NG-Datenpakete 0: kein Schlitz zugewiesen oder kein Empfang\n", who);
        return;
    }
    printf("[%s]   NG-Datenpakete %llu:", who, (unsigned long long)n);
    for (unsigned k = 0; k < 16; k++)
        if (s->ng_pkt[k]) printf(" Stufe %u %llu (CRC schlecht %llu)", k, (unsigned long long)s->ng_pkt[k],
                                 (unsigned long long)s->ng_crc_bad[k]);
    printf("\n[%s]   NG Syndrom verfehlt %llu, Durchläufe Mittel %.2f Max %u, tau zuletzt %d/8 (min %d, max %d)\n", who,
           (unsigned long long)s->ng_syn_bad, (double)s->ng_durchl_sum / (double)n, s->ng_durchl_max, s->ng_tau_last,
           s->ng_tau_min, s->ng_tau_max);
    if (s->ng_snr_n)
        printf("[%s]   NG SNR je Datenzelle zuletzt %.1f dB, Mittel %.1f dB (min %.1f, max %.1f, %llu Werte)\n", who,
               s->ng_snr_last, s->ng_snr_sum / (double)s->ng_snr_n, s->ng_snr_min, s->ng_snr_max,
               (unsigned long long)s->ng_snr_n);
    printf("[%s]   NG Ablage zuletzt %+.0f Hz, Mittel %+.0f Hz (min %+.0f, max %+.0f); Nutzbytes mit richtiger Prüfsumme "
           "%llu\n", who, s->ng_cfo_last, s->ng_cfo_sum / (double)n, s->ng_cfo_min, s->ng_cfo_max,
           (unsigned long long)s->ng_bytes_ok);
}

/* ==================================================================================== HNAP-NG Stufe C, Meilenstein C1 */
uint32_t pl_ng_cfg_c1(void)
{
    return pl_ng_cfg_default() | HNAP_NG_CFG_SW_EN_MASK;           /* 0x312 (c1_naht.md §8) */
}

/* VERSION [31:24] major, [23:16] minor (ng_regs.yaml); "3.0" = 0x0003_0000 wie in pl_ng_bitstrom ">= 0x0002_0000" */
int pl_c1_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version)
{
    uint32_t f = pl_rd(dev, HNAP_REG_FEATURES), v = pl_rd(dev, HNAP_REG_VERSION);
    if (features) *features = f;
    if (version) *version = v;
    return (f & HNAP_FEATURES_NG_MASK) != 0 && (f & HNAP_FEATURES_SW_MASK) != 0 && (v >> 16) >= 0x0003u;
}

const uint16_t *pl_symtab_ng2(void)
{
#ifdef PL_HAT_SYMTAB_NG2
    return hnap_symtab_ng2;
#else
    return NULL;
#endif
}

/* symtab_ng2 = symtab_ng1 bis auf DL und DL-SF0, Symbol 0–3: SE0 0xC09, SE1 0xC41, SREF 0xB01, SE2 0xC85 (c1_naht.md §1
 * Nr. 2, Festlegung der Naht) */
int pl_symtab_ng2_pruefen(void)
{
    static const uint16_t STEUER[4] = { 0xC09u, 0xC41u, 0xB01u, 0xC85u };
    const uint16_t *t = pl_symtab_ng2();
    int n = 0;
    if (!t) return -1;
    for (unsigned a = 0; a < 256; a++) {
        unsigned T = a / 64u, sym = a % 64u;
        uint16_t soll = (T <= 1u && sym < 4u) ? STEUER[sym] : hnap_symtab_ng1[a];
        if ((t[a] & 0xFFFu) != soll) n++;
    }
    return n;
}

/* wie pl_symtab_check, mit frei gewählter Tafel (Lesen aus der Empfangs-Instanz, Schreiben an beide) */
int pl_symtab_check_tafel(pl_dev *dev, const uint16_t *tafel, int write_if_diff)
{
    int ndiff = 0;
    if (!tafel) return -1;
    for (unsigned a = 0; a < 256; a++)
        if ((pl_rd(dev, HNAP_WIN_SYMTAB_OFFSET + 4 * a) & 0xFFFu) != tafel[a]) ndiff++;
    if (write_if_diff)
        for (unsigned a = 0; a < 256; a++) pl_wr(dev, HNAP_WIN_SYMTAB_OFFSET + 4 * a, tafel[a]);
    return ndiff;
}

/* Datenschlitz s im Unterrahmen sf vorhanden? Nachgeschlagen am NG_REF des Schlitzes (Typ 11, Art 0, slot = s) in
 * symtab_ng1; die Datenschlitze sind in symtab_ng2 gleich (c1_naht.md §1 Nr. 2). Ergebnis aus der Tafel: DL-SF0 hat kein
 * D3 (Systemblock-Lage), UL-SF0 kein U3 (RA-Fenster). Erste Symbole: DL 4, 19, 34, 49; UL 0, 15, 34, 49. */
int pl_ng_schlitz_da(int ul, unsigned sf, unsigned s)
{
    static const uint8_t QREF_DL[4] = { 4, 19, 34, 49 }, QREF_UL[4] = { 0, 15, 34, 49 };
    if (s > 3u) return 0;
    unsigned T = (ul ? 2u : 0u) + ((sf % PL_SF_RAHMEN) == 0u ? 1u : 0u);
    uint16_t e = hnap_symtab_ng1[T * 64u + (ul ? QREF_UL[s] : QREF_DL[s])];
    return ((e >> 8) & 15u) == 11u && ((e >> 6) & 3u) == s && (e & 3u) == 0u;
}

unsigned pl_pkt_sw(const pl_pkt *p, pl_sw_treffer *t, unsigned max)
{
    if (!p->c || p->type != HNAP_RXQ_TYPE_SW) return 0;
    unsigned n = p->len / 8u;
    if (n > max) n = max;
    for (unsigned i = 0; i < n; i++) {
        const uint8_t *b = p->b + 8u * i;
        t[i].block = (uint64_t)b[0] | ((uint64_t)b[1] << 8) | ((uint64_t)b[2] << 16) | ((uint64_t)b[3] << 24) |
                     ((uint64_t)(b[4] & 15u) << 32);
        t[i].kand = b[5] & 7u;
        t[i].art = b[6] & 3u;
    }
    return n;
}

void pl_write_ring(pl_dev *dev, unsigned par, unsigned k, const uint8_t ring[PL_RING_BYTES])
{
    uint32_t base = HNAP_TXMEM_OFFSET(par & 1u, 3u) + 0x1C0u + 0x10u * k;
    for (unsigned i = 0; i < PL_RING_BYTES; i += 4)
        pl_wr(dev, base + i, (uint32_t)ring[i] | ((uint32_t)ring[i + 1] << 8) | ((uint32_t)ring[i + 2] << 16) |
                             ((uint32_t)ring[i + 3] << 24));
}

uint32_t pl_sw_tab_wert(unsigned ring_l, const int kand[PL_SW_EINTRAEGE])
{
    uint32_t w = HNAP_FLD_PREP(HNAP_SW_TAB0_RING_L, ring_l);
    for (unsigned k = 0; k < PL_SW_EINTRAEGE; k++)
        if (kand[k] >= 0 && kand[k] <= 7) w |= (8u | (uint32_t)kand[k]) << (4u * k);
    return w;
}

void pl_write_sw_tab(pl_dev *dev, unsigned par, uint32_t wert)
{
    pl_wr(dev, (par & 1u) ? HNAP_REG_SW_TAB1 : HNAP_REG_SW_TAB0, wert);
}

uint16_t pl_rx_desc_wert(unsigned stufe, unsigned rv, unsigned neu, unsigned platz, unsigned nutzer)
{
    return (uint16_t)(((stufe & 15u) << 12) | ((rv & 3u) << 10) | ((neu & 1u) << 9) | ((platz & 7u) << 6) | (nutzer & 63u));
}

void pl_write_rx_desc(pl_dev *dev, unsigned par, const uint16_t d[4])
{
    uint32_t lo = (uint32_t)d[0] | ((uint32_t)d[1] << 16), hi = (uint32_t)d[2] | ((uint32_t)d[3] << 16);
    pl_wr(dev, (par & 1u) ? HNAP_REG_RX_DESC1_LO : HNAP_REG_RX_DESC0_LO, lo);
    pl_wr(dev, (par & 1u) ? HNAP_REG_RX_DESC1_HI : HNAP_REG_RX_DESC0_HI, hi);
}

void pl_write_ng_ue_id(pl_dev *dev, unsigned ek, int associated, int bc)
{
    pl_wr(dev, HNAP_REG_NG_UE_ID, HNAP_FLD_PREP(HNAP_NG_UE_ID_EK, ek) | HNAP_FLD_PREP(HNAP_NG_UE_ID_ASSOCIATED, associated ? 1u : 0u) |
                                  HNAP_FLD_PREP(HNAP_NG_UE_ID_BC, bc ? 1u : 0u));
}

unsigned pl_ktx_lesen(pl_dev *dev, int32_t *dtheta)
{
    unsigned n = HNAP_FLD_GET(pl_rd(dev, HNAP_REG_NG_KTX_ST), HNAP_NG_KTX_ST_N);
    if (dtheta) *dtheta = n ? (int32_t)pl_rd(dev, HNAP_REG_NG_KTX) : 0;
    return n;
}

void pl_ktx_schreiben(pl_dev *dev, int32_t dtheta)
{
    pl_wr(dev, HNAP_REG_NG_KTX, (uint32_t)dtheta);
}

void pl_ktx_loeschen(pl_dev *dev)
{
    pl_wr(dev, HNAP_REG_NG_KTX_ST, HNAP_NG_KTX_ST_CLR_MASK);
}

int32_t pl_ng_dtheta_hz(double hz)
{
    double v = hz * 4294967296.0 / 256000.0;                /* Umkehrung von pl_ng_cfo_hz */
    if (v > 2147483647.0) v = 2147483647.0;
    if (v < -2147483648.0) v = -2147483648.0;
    return (int32_t)llround(v);
}

void pl_c1_zaehler_lesen(pl_dev *dev, pl_c1_zaehler *z)
{
    z->treffer = pl_rd(dev, HNAP_REG_CNT_SW_TREFFER);
    z->leer = pl_rd(dev, HNAP_REG_CNT_SW_LEER);
    z->verl[0] = pl_rd(dev, HNAP_REG_CNT_VERLOREN_FENSTER);
    z->verl[1] = pl_rd(dev, HNAP_REG_CNT_VERLOREN_STAU);
    z->verl[2] = pl_rd(dev, HNAP_REG_CNT_VERLOREN_AUFTRAG);
    z->verl[3] = pl_rd(dev, HNAP_REG_CNT_VERLOREN_DEKODER);
    z->late = pl_rd(dev, HNAP_REG_CNT_LATE);
    z->commit_drop = pl_rd(dev, HNAP_REG_CNT_COMMIT_DROP);
    z->crc_ok = pl_rd(dev, HNAP_REG_CNT_CRC_OK_DATA);
    z->crc_bad = pl_rd(dev, HNAP_REG_CNT_CRC_BAD_DATA);
}

void pl_c1_mess_add(pl_c1_mess *m, const pl_pkt *p)
{
    double hz = pl_ng_cfo_hz(p->cfo), snr = pl_ng_snr_db(p->sum_yg, p->sum_yu);
    if (m->n == 0 || hz < m->hz_min) m->hz_min = hz;
    if (m->n == 0 || hz > m->hz_max) m->hz_max = hz;
    if (m->n == 0 || p->tau < m->tau_min) m->tau_min = p->tau;
    if (m->n == 0 || p->tau > m->tau_max) m->tau_max = p->tau;
    m->hz_sum += hz;
    m->tau_sum += p->tau;
    m->n++;
    if (!isnan(snr)) {
        if (m->snr_n == 0 || snr < m->snr_min) m->snr_min = snr;
        if (m->snr_n == 0 || snr > m->snr_max) m->snr_max = snr;
        m->snr_sum += snr;
        m->snr_n++;
    }
}

int pl_c1_mess_text(const pl_c1_mess *m, char *buf, size_t len)
{
    if (!len) return 0;
    if (m->n == 0) return snprintf(buf, len, "keine Messwerte");
    int w = 0;
    if (m->snr_n)
        w = snprintf(buf, len, "SNR %.1f dB (%.1f … %.1f), ", m->snr_sum / (double)m->snr_n, m->snr_min, m->snr_max);
    else
        w = snprintf(buf, len, "SNR -, ");
    if (w < 0 || (size_t)w >= len) return w;
    return w + snprintf(buf + w, len - (size_t)w, "Ablage %+.0f Hz (%+.0f … %+.0f), tau %+.1f/8 (%d … %d)",
                        m->hz_sum / (double)m->n, m->hz_min, m->hz_max, (double)m->tau_sum / (double)m->n, m->tau_min,
                        m->tau_max);
}

/* ------------------------------------------------------------------------------------ Musterbetrieb (Kopf in phy_pl.h) */
void pl_c1_muster_vorgabe(pl_c1_muster *m)
{
    memset(m, 0, sizeof *m);
    m->art = PL_C1_AUS;
    m->stufe = 2;
    m->al = 1;
    m->kand = -1;
    m->ek = PL_C1_EK;
    m->ta = 0;
    m->dl_maske = 0xFu;
    m->ul_maske = 0xFu;
}

unsigned pl_c1_kand_al(unsigned kand)
{
    static const uint8_t AL[PL_SW_KANDIDATEN] = { 1, 1, 1, 2, 3 };
    return kand < PL_SW_KANDIDATEN ? AL[kand] : 0u;
}

unsigned pl_c1_kand_se(unsigned kand)
{
    static const uint8_t SE[PL_SW_KANDIDATEN] = { 1, 2, 4, 3, 7 };
    return kand < PL_SW_KANDIDATEN ? SE[kand] : 0u;
}

/* Festlegungen des Musterbetriebs (Plan §1.2: K0 hört alle fünf Kandidaten, KU – wer U2 sendet – nur SE0, SE1, SE0+SE1):
 *   Kandidat des ersten Worts: m->kand, sonst aus m->al: AL1 -> SE0 (0), AL2 -> SE0+SE1 (3), AL3 -> alle (4); al = 0:
 *     je Unterrahmen sf aus einer Tafel – ohne UL ROT_K0 (AL1 dreimal: SE0, SE1, SE2; AL2 zweimal; AL3 dreimal je Rahmen),
 *     mit UL ROT_KU (nur Kandidaten, die KU hört: AL1 viermal, AL2 viermal).
 *   dl:    ein DL-Wort (R = 0) mit allen DL-Schlitzen des Unterrahmens.
 *   ul:    ein UL-Wort (R = 1) mit allen UL-Schlitzen (Klasse KU, Messpunkt c). Liegt das Wort in SE2 (Kandidat 2 oder 4),
 *          fällt U2 weg, damit das UE in K0 bleibt und SE2 im nächsten Unterrahmen hört (*ohne_u2).
 *   beide: AL1 – DL-Wort im gewählten SE, UL-Wort im nächsten freien von SE0, SE1 (bei Kandidat 2 ohne U2);
 *          AL2/AL3 – ein Wort je Unterrahmen, gerades K DL, ungerades K UL (zwei Worte mit AL2 bräuchten SE2, das KU nicht
 *          hört); bei AL3 ohne U2.
 * C2, Musterbetrieb mit Tönen (m->ton ≠ 0; Festlegungen C2.12, phy_pl.h Abschnitt "Meilenstein C2"; m->ton = 0: wie oben):
 *   Art E, B: wer in T2 quittiert, ist im nächsten Steuerbereich Klasse KT und hört nur SE2 (C2-Naht §2.5). Sendet die BS
 *          DL-Schlitze (dl, beide), liegt deshalb jedes Wort in SE2 (Kandidat 2), wenn kein Kandidat ausdrücklich gesetzt
 *          ist. beide: ein Wort je Unterrahmen, gerades K DL, ungerades K UL ohne U2 (KT bekommt höchstens ein Wort, wer in
 *          T2 sendet, bekommt U2 nicht – Regeln (c), (a) des Plans §1.2).
 *   Art F:    DL nur D0, D1 (Regel (e): mit D2 oder D3 bleibt T1 leer); Kandidaten wie ohne Töne.
 *   dl:       im Unterrahmen sf = PL_C2_BEZUG_SF statt des DL-Worts ein UL-Wort für U0 (Bezugsschlitz für den Rauschring
 *          der Tonerkennung; ohne UL-Referenz bleibt das Tonpaket ohne Rauschbezug und ohne Töne). */
static const uint8_t ROT_K0[PL_SF_RAHMEN] = { 0, 3, 4, 1, 3, 4, 2, 4 };
static const uint8_t ROT_KU[PL_SF_RAHMEN] = { 0, 3, 1, 3, 0, 3, 1, 3 };

unsigned pl_c1_worte(const pl_c1_muster *m, uint32_t K, pl_c1_wort w[2], int *ohne_u2)
{
    const unsigned sf = K % PL_SF_RAHMEN;
    const int dl = (m->art == PL_C1_DL || m->art == PL_C1_BEIDE), ul = (m->art == PL_C1_UL || m->art == PL_C1_BEIDE);
    const int ton_t2 = (m->ton == PL_C2_TON_E || m->ton == PL_C2_TON_B), ton_t1 = (m->ton == PL_C2_TON_F);
    unsigned dm = 0, um = 0, k1, n = 0;
    for (unsigned s = 0; s < 4; s++) {
        if (((m->dl_maske >> s) & 1u) && pl_ng_schlitz_da(0, sf, s)) dm |= 1u << s;
        if (((m->ul_maske >> s) & 1u) && pl_ng_schlitz_da(1, sf, s)) um |= 1u << s;
    }
    if (ton_t1) dm &= 3u;                                    /* C2, Art F: nur D0, D1 (Kopf) */
    if (m->kand >= 0 && m->kand < (int)PL_SW_KANDIDATEN) k1 = (unsigned)m->kand;
    else if (ton_t2 && dl) k1 = 2u;                          /* C2, Art E/B: Klasse KT hört nur SE2 (Kopf) */
    else if (m->al == 0) k1 = ul ? ROT_KU[sf] : ROT_K0[sf];
    else if (m->al == 2) k1 = 3u;
    else if (m->al == 3) k1 = 4u;
    else k1 = 0u;
    int o2 = 0;
    unsigned kd = k1, ku = k1;
    int mit_dl = dl, mit_ul = ul;
    if (m->ton && dl && !ul) {
        if (sf == PL_C2_BEZUG_SF) {                          /* C2, dl mit Tönen: Bezugsschlitz U0 statt des DL-Worts (Kopf) */
            mit_dl = 0;
            mit_ul = 1;
            um = pl_ng_schlitz_da(1, sf, 0) ? 1u : 0u;
        }
    } else if (dl && ul && ton_t2) {                         /* C2, Art E/B: ein Wort je Unterrahmen, UL ohne U2 (Kopf) */
        o2 = 1;
        mit_dl = (K & 1u) == 0u;
        mit_ul = !mit_dl;
    } else if (dl && ul) {
        if (pl_c1_kand_al(k1) == 1u) {
            ku = (k1 == 0u) ? 1u : 0u;
            o2 = (k1 == 2u);
        } else {
            o2 = (pl_c1_kand_se(k1) & 4u) != 0u;
            mit_dl = (K & 1u) == 0u;
            mit_ul = !mit_dl;
        }
    } else if (ul) {
        o2 = (pl_c1_kand_se(k1) & 4u) != 0u;
    }
    if (o2) um &= ~4u;
    if (ohne_u2) *ohne_u2 = o2 && ul;
    if (mit_dl && dm) { w[n].r = 0; w[n].kand = kd; w[n].maske = dm; n++; }
    if (mit_ul && um) { w[n].r = 1; w[n].kand = ku; w[n].maske = um; n++; }
    return n;
}

uint32_t pl_c1_muster_z(unsigned richtung, unsigned rahmen, unsigned sf, unsigned slot, unsigned stufe)
{
    return ((uint32_t)(rahmen & 0xFFFu) << 20) | ((uint32_t)(sf & 7u) << 16) | ((uint32_t)(slot & 3u) << 12) |
           ((uint32_t)(richtung & 1u) << 8) | (uint32_t)(stufe & 15u);
}

int pl_c1_muster_pruefen(const pl_pkt *p, unsigned richtung, uint32_t *zp)
{
    uint8_t soll[512];
    if (zp) *zp = 0;
    if (p->len == 0) return 4;
    if (p->len < 6u || p->len > sizeof soll) return p->crc_ok ? 2 : 1;
    uint32_t z = ((uint32_t)p->b[0] << 24) | ((uint32_t)p->b[1] << 16) | ((uint32_t)p->b[2] << 8) | (uint32_t)p->b[3];
    if (zp) *zp = z;
    if (!p->crc_ok) return 1;
    pl_ng_muster(soll, p->len, z);
    if (memcmp(soll, p->b, p->len) != 0) return 2;
    if (((z >> 16) & 7u) != p->sf || ((z >> 12) & 3u) != p->slot || ((z >> 8) & 1u) != (richtung & 1u) ||
        (z & 15u) != (p->stufe & 15u))
        return 3;
    return 0;
}

/* ==================================================================================== HNAP-NG Stufe C, Meilenstein C2 */
uint32_t pl_ng_cfg_c2(int harq, int ton)
{
    return pl_ng_cfg_c1() | (harq ? HNAP_NG_CFG_HARQ_EN_MASK : 0u) | (ton ? HNAP_NG_CFG_TON_EN_MASK : 0u);   /* 0x372 mit beiden */
}

/* "4.0" = 0x0004_0000 wie pl_c1_bitstrom; FEATURES[8] ton_harq (c2_naht.md §1 Nr. 4) */
int pl_c2_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version)
{
    uint32_t f = pl_rd(dev, HNAP_REG_FEATURES), v = pl_rd(dev, HNAP_REG_VERSION);
    if (features) *features = f;
    if (version) *version = v;
    return (f & HNAP_FEATURES_NG_MASK) != 0 && (f & HNAP_FEATURES_SW_MASK) != 0 && (f & HNAP_FEATURES_TON_HARQ_MASK) != 0 &&
           (v >> 16) >= 0x0004u;
}

const uint16_t *pl_symtab_ng3(void)
{
#ifdef PL_HAT_SYMTAB_NG3
    return hnap_symtab_ng3;
#else
    return NULL;
#endif
}

/* symtab_ng3 = symtab_ng2 bis auf UL und UL-SF0 (T = 2, 3), Symbol 14: 0xD0C (T1) und Symbol 30: 0xD4C (T2) – c2_naht.md §1
 * Nr. 2 (Festlegung der Naht) */
int pl_symtab_ng3_pruefen(void)
{
    const uint16_t *t3 = pl_symtab_ng3(), *t2 = pl_symtab_ng2();
    int n = 0;
    if (!t3 || !t2) return -1;
    for (unsigned a = 0; a < 256; a++) {
        unsigned T = a / 64u, sym = a % 64u;
        uint16_t soll = (uint16_t)(t2[a] & 0xFFFu);
        if (T >= 2u && sym == 14u) soll = 0xD0Cu;
        if (T >= 2u && sym == 30u) soll = 0xD4Cu;
        if ((t3[a] & 0xFFFu) != soll) n++;
    }
    return n;
}

/* Paket 0xA7 Typ 8 (c2_naht.md §7.7): Byte 0–5 Maske (Bit t mod 8 von Byte t div 8 = Ton t erkannt), Byte 6 + t Pegel des
 * Tons t, Byte 50/51 Rauschbezug (niederwertiges Byte zuerst). t->symbol = W1.slot (0 = T1, 1 = T2) auch beim verlorenen
 * Paket (len 0, Rückgabe 0, Rest von *t ist 0). */
int pl_pkt_ton(const pl_pkt *p, pl_ton *t)
{
    memset(t, 0, sizeof *t);
    if (!p->c || p->type != HNAP_RXQ_TYPE_TON) return 0;
    t->symbol = p->slot & 1u;
    if (p->len != PL_TON_BYTES) return 0;
    for (unsigned i = 0; i < 6u; i++) t->maske |= (uint64_t)p->b[i] << (8u * i);
    t->maske &= (((uint64_t)1) << PL_TON_ZAHL) - 1u;
    memcpy(t->pegel, p->b + 6, PL_TON_ZAHL);
    t->rausch = (unsigned)p->b[50] | ((unsigned)p->b[51] << 8);
    return 1;
}

/* UE_TON [0] sr, [1] sr_t1, [5:4] qart, [13:8] srton (c2_naht.md §6; §11 Nr. 4: Art E, SR-Ton 22, sr -> 0x1603) */
uint32_t pl_ue_ton_wert(int sr, int sr_t1, unsigned qart, unsigned srton)
{
    return HNAP_FLD_PREP(HNAP_UE_TON_SR, sr ? 1u : 0u) | HNAP_FLD_PREP(HNAP_UE_TON_SR_T1, sr_t1 ? 1u : 0u) |
           HNAP_FLD_PREP(HNAP_UE_TON_QART, qart) | HNAP_FLD_PREP(HNAP_UE_TON_SRTON, srton);
}

void pl_write_ue_ton(pl_dev *dev, uint32_t wert)
{
    pl_wr(dev, HNAP_REG_UE_TON, wert & (HNAP_UE_TON_SR_MASK | HNAP_UE_TON_SR_T1_MASK | HNAP_UE_TON_QART_MASK |
                                        HNAP_UE_TON_SRTON_MASK | HNAP_UE_TON_SOND_MASK));   /* C4b: + sond (rwhc) */
}

uint32_t pl_read_ue_ton(pl_dev *dev)
{
    return pl_rd(dev, HNAP_REG_UE_TON);
}

void pl_write_ng_ton(pl_dev *dev, unsigned c16, unsigned xn, unsigned xm)
{
    pl_wr(dev, HNAP_REG_NG_TON, HNAP_FLD_PREP(HNAP_NG_TON_C16, c16) | HNAP_FLD_PREP(HNAP_NG_TON_XN, xn) |
                                HNAP_FLD_PREP(HNAP_NG_TON_XM, xm));
}

void pl_harq_ruecksetzen(pl_dev *dev)
{
    pl_wr(dev, HNAP_REG_NG_HARQ, HNAP_NG_HARQ_CLR_MASK);       /* 0x8000_0000: alle DL-Prozesse unbekannt */
}

uint32_t pl_read_ng_harq(pl_dev *dev)
{
    return pl_rd(dev, HNAP_REG_NG_HARQ);
}

const char *pl_qart_name(unsigned qart)
{
    static const char *const N[4] = { "E", "B", "F", "aus" };
    return qart < 4u ? N[qart] : "?";
}

void pl_c2_zaehler_lesen(pl_dev *dev, pl_c2_zaehler *z)
{
    z->ton = pl_rd(dev, HNAP_REG_CNT_TON);
    z->komb = pl_rd(dev, HNAP_REG_CNT_HARQ_KOMB);
}

void pl_c2_pegel_add(pl_c2_pegel *g, unsigned byte)
{
    if (g->n == 0 || byte < g->min) g->min = byte;
    if (g->n == 0 || byte > g->max) g->max = byte;
    g->sum += byte;
    g->n++;
}

/* Pegelbytes in dB (ein Schritt = 0,5 dB über dem Rauschen je Platz) */
int pl_c2_pegel_text(const pl_c2_pegel *g, char *buf, size_t len)
{
    if (!len) return 0;
    if (g->n == 0) return snprintf(buf, len, "-");
    return snprintf(buf, len, "mittel/min/max %.1f/%.1f/%.1f dB (%llu)", 0.5 * (double)g->sum / (double)g->n,
                    0.5 * (double)g->min, 0.5 * (double)g->max, (unsigned long long)g->n);
}

/* ==================================================================================== HNAP-NG Stufe C, Meilenstein C3 */
/* Paket 0xA7 Typ 11 (c3_naht.md §10 Nr. 2): Byte b = block[8b + 7 : 8b], b = 0 … 7, auch bei falscher Prüfsumme; crc_ok = W1.crc_ok
 * (0 auch beim Block aus lauter Nullen, §0 Nr. 20). Verlorenes Paket (len 0): Rückgabe 0, *s = 0. */
int pl_pkt_sb(const pl_pkt *p, pl_sb *s)
{
    memset(s, 0, sizeof *s);
    if (!p->c || p->type != HNAP_RXQ_TYPE_SB || p->len != PL_SB_BYTES) return 0;
    for (unsigned b = 0; b < PL_SB_BYTES; b++) s->block |= (uint64_t)p->b[b] << (8u * b);
    s->crc_ok = p->crc_ok ? 1 : 0;
    return 1;
}

/* Paket 0xA7 Typ 12 (c3_naht.md §10 Nr. 3, §0 Nr. 6): Byte 0 … 3 = block[7:0] … block[31:24], Byte 4 = {6'd0, block[33:32]};
 * rach_timing = W5[31:16] (s16). rach_timing wird auch beim verlorenen Paket gesetzt (W5 trägt es immer). */
int pl_pkt_ra(const pl_pkt *p, pl_ra *a)
{
    memset(a, 0, sizeof *a);
    if (!p->c || p->type != HNAP_RXQ_TYPE_RA) return 0;
    a->rach_timing = (int16_t)(p->w[5] >> 16);
    if (p->len != PL_RA_BYTES) return 0;
    for (unsigned b = 0; b < 4u; b++) a->block |= (uint64_t)p->b[b] << (8u * b);
    a->block |= (uint64_t)(p->b[4] & 3u) << 32;
    a->crc_ok = p->crc_ok ? 1 : 0;
    return 1;
}

/* Ring des Systemblocks: 24 Byte = 6 Worte ab TXMEM Parität 0, Schlitz 2, Byte 448 (Fensteroffset 0x5C0; c3_naht.md §2.2) */
void pl_write_sb_ring(pl_dev *dev, const uint8_t ring[PL_SB_RING_BYTES])
{
    const uint32_t base = HNAP_TXMEM_OFFSET(0u, 2u) + 0x1C0u;
    for (unsigned i = 0; i < PL_SB_RING_BYTES; i += 4)
        pl_wr(dev, base + i, (uint32_t)ring[i] | ((uint32_t)ring[i + 1] << 8) | ((uint32_t)ring[i + 2] << 16) |
                             ((uint32_t)ring[i + 3] << 24));
}

/* SW_TAB<p> = {sb_l[7:0], 0, ring_l[6:0], 3'b0, sb_valid, Einträge[11:0]} (c3_naht.md §9, §15 Nr. 5: 0xC06C100C mit einem
 * AL3-Wort und Systemblock); sb_l wird nur mit sb_valid eingetragen. Mit sb_valid = 0 gleich pl_sw_tab_wert. */
uint32_t pl_sw_tab_wert_c3(unsigned ring_l, const int kand[PL_SW_EINTRAEGE], int sb_valid, unsigned sb_l)
{
    uint32_t w = pl_sw_tab_wert(ring_l, kand);
    if (sb_valid) w |= HNAP_SW_TAB0_SB_VALID_MASK | HNAP_FLD_PREP(HNAP_SW_TAB0_SB_L, sb_l);
    return w;
}

/* Register 0x084 (bis Stufe 2 UE_RACH, ab Stufe 3 UE_RA): [16] send, [6:0] Ringlänge der Anfrage (c3_naht.md §2.3: 0x0001_0066) */
void pl_write_ue_ra(pl_dev *dev, unsigned ring_l, int send)
{
    pl_wr(dev, HNAP_REG_UE_RA, (send ? HNAP_UE_RA_SEND_MASK : 0u) | HNAP_FLD_PREP(HNAP_UE_RA_RING_L, ring_l));   /* C3.20 */
}

/* NG_SYNC {neu [31], ra_vorw [16], fenster [13:8], halt [4:0]} (c3_naht.md §9; Reset 0x0001_0410 = 16, 4, 1) */
uint32_t pl_ng_sync_wert(unsigned halt, unsigned fenster, int ra_vorw)
{
    return HNAP_FLD_PREP(HNAP_NG_SYNC_HALT, halt) | HNAP_FLD_PREP(HNAP_NG_SYNC_FENSTER, fenster) |
           HNAP_FLD_PREP(HNAP_NG_SYNC_RA_VORW, ra_vorw ? 1u : 0u);
}

void pl_write_ng_sync(pl_dev *dev, uint32_t wert)
{
    pl_wr(dev, HNAP_REG_NG_SYNC, wert & ~HNAP_NG_SYNC_NEU_MASK);
}

/* freie Neusuche am UE: NG_SYNC mit [31] = 1 (Puls, braucht WSTRB[3] – pl_wr schreibt immer alle vier Bytes), die übrigen
 * Felder wie gelesen (das Bit liest 0) */
void pl_sync_neu(pl_dev *dev)
{
    const uint32_t v = pl_rd(dev, HNAP_REG_NG_SYNC) & (HNAP_NG_SYNC_HALT_MASK | HNAP_NG_SYNC_FENSTER_MASK |
                                                       HNAP_NG_SYNC_RA_VORW_MASK);
    pl_wr(dev, HNAP_REG_NG_SYNC, v | HNAP_NG_SYNC_NEU_MASK);
}

static int pl_s8(uint32_t v) { return (int)(int8_t)(uint8_t)(v & 0xFFu); }

void pl_sync_lesen(pl_dev *dev, pl_sync_st *s)
{
    const uint32_t st = pl_rd(dev, HNAP_REG_SYNC_ST);
    s->frei = HNAP_FLD_GET(st, HNAP_SYNC_ST_FREI);
    s->zustand = HNAP_FLD_GET(st, HNAP_SYNC_ST_ZUSTAND);
    s->dt = pl_s8(HNAP_FLD_GET(st, HNAP_SYNC_ST_DT));
    s->dt_abgel = pl_s8(HNAP_FLD_GET(st, HNAP_SYNC_ST_DT_ABGEL));
    s->letzte = HNAP_FLD_GET(st, HNAP_SYNC_ST_LETZTE);
    s->cfo_roh = (int32_t)pl_rd(dev, HNAP_REG_SYNC_CFO_ROH);
    s->n_frei = pl_rd(dev, HNAP_REG_CNT_SYNC_FREI);
    s->n_abgel = pl_rd(dev, HNAP_REG_CNT_SYNC_ABGEL);
    s->n_verlust = pl_rd(dev, HNAP_REG_CNT_SYNC_VERLUST);
    s->n_det = pl_rd(dev, HNAP_REG_CNT_SYNC_DET);
    s->n_s1fehl = pl_rd(dev, HNAP_REG_CNT_SYNC_S1FEHL);
}

uint32_t pl_ng_ue_id_wert_c3(unsigned ek, int associated, int bc, int sb_lesen)
{
    return HNAP_FLD_PREP(HNAP_NG_UE_ID_EK, ek) | HNAP_FLD_PREP(HNAP_NG_UE_ID_ASSOCIATED, associated ? 1u : 0u) |
           HNAP_FLD_PREP(HNAP_NG_UE_ID_BC, bc ? 1u : 0u) | HNAP_FLD_PREP(HNAP_NG_UE_ID_SB_LESEN, sb_lesen ? 1u : 0u);
}

/* NG_UE_ID = {sb_lesen [18], bc [17], associated [16], ek [15:0]} (c3_naht.md §15 Nr. 5: 0x0005_1234) */
void pl_write_ng_ue_id_c3(pl_dev *dev, unsigned ek, int associated, int bc, int sb_lesen)
{
    pl_wr(dev, HNAP_REG_NG_UE_ID, pl_ng_ue_id_wert_c3(ek, associated, bc, sb_lesen));
}

/* "5.0" = 0x0005_0000 wie pl_c2_bitstrom; FEATURES[10] c3 (c3_naht.md §0 Nr. 5). FEATURES[5] wird nicht verlangt: Stufe 3
 * löscht es (Endwert 0x59B), damit ältere Programme ohne Schreibzugriff abbrechen. */
int pl_c3_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version)
{
    uint32_t f = pl_rd(dev, HNAP_REG_FEATURES), v = pl_rd(dev, HNAP_REG_VERSION);
    if (features) *features = f;
    if (version) *version = v;
    return (f & HNAP_FEATURES_C3_MASK) != 0 && (v >> 16) >= 0x0005u;
}

const uint16_t *pl_symtab_ng4(void)
{
#ifdef PL_HAT_SYMTAB_NG4
    return hnap_symtab_ng4;
#else
    return NULL;
#endif
}

/* symtab_ng4 = symtab_ng3 bis auf genau 25 Worte (c3_naht.md §2.1; Adresse T·64 + Symbol, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0):
 * DL und DL-SF0 18/33/48 -> 0x000; DL-SF0 49 -> 0xB0A, 50 … 57 -> 0xC02, 58 -> 0xC06, 62 -> 0x000; UL und UL-SF0 32 -> 0x000;
 * UL-SF0 53 -> 0xB0B, 54 … 56 -> 0xC03, 57 -> 0xC07, 58 -> 0xA04 */
int pl_symtab_ng4_pruefen(void)
{
    const uint16_t *t4 = pl_symtab_ng4(), *t3 = pl_symtab_ng3();
    int n = 0;
    if (!t4 || !t3) return -1;
    for (unsigned a = 0; a < 256; a++) {
        const unsigned T = a / 64u, sym = a % 64u;
        int soll = (int)(t3[a] & 0xFFFu);
        if (T <= 1u && (sym == 18u || sym == 33u || sym == 48u)) soll = 0x000;
        if (T == 1u && sym == 49u) soll = 0xB0A;
        if (T == 1u && sym >= 50u && sym <= 57u) soll = 0xC02;
        if (T == 1u && sym == 58u) soll = 0xC06;
        if (T == 1u && sym == 62u) soll = 0x000;
        if (T >= 2u && sym == 32u) soll = 0x000;
        if (T == 3u && sym == 53u) soll = 0xB0B;
        if (T == 3u && sym >= 54u && sym <= 56u) soll = 0xC03;
        if (T == 3u && sym == 57u) soll = 0xC07;
        if (T == 3u && sym == 58u) soll = 0xA04;
        if ((int)(t4[a] & 0xFFFu) != soll) n++;
    }
    return n;
}

const char *pl_sync_letzte_name(unsigned letzte)
{
    switch (letzte) {
    case 0u: return "-";
    case 1u: return "angenommen";
    case 2u: return "verworfen";
    case 4u: return "ohne";
    default: return "?";
    }
}

int pl_sync_text(const pl_sync_st *s, const pl_sync_st *m, uint32_t cnt_sync, uint32_t cnt_sync_m, char *buf, size_t len)
{
    if (!len) return 0;
    const uint32_t roh = (s->frei & 31u) | ((s->zustand & 7u) << 5) | (((uint32_t)s->dt & 0xFFu) << 8) |
                         (((uint32_t)s->dt_abgel & 0xFFu) << 16) | ((s->letzte & 7u) << 24);
    return snprintf(buf, len, "SYNC_ST 0x%07x (zustand %u, frei %u, dt %+d, dt_abgel %+d, letzte %s), CNT_SYNC +%u, "
                    "CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL +%u/+%u/+%u/+%u/+%u, SYNC_CFO_ROH %+.0f Hz", (unsigned)roh,
                    s->zustand, s->frei, s->dt, s->dt_abgel, pl_sync_letzte_name(s->letzte), (unsigned)(cnt_sync - cnt_sync_m),
                    (unsigned)(s->n_frei - m->n_frei), (unsigned)(s->n_abgel - m->n_abgel),
                    (unsigned)(s->n_verlust - m->n_verlust), (unsigned)(s->n_det - m->n_det),
                    (unsigned)(s->n_s1fehl - m->n_s1fehl), pl_ng_cfo_hz(s->cfo_roh));
}

/* ------------------------------------------------------------------ C3-Nachtrag (C3.14n; phy_pl.h, Abschnitt "Meilenstein C3",
 * C3-Nachtrag; c3_naht.md "Entschieden am 2026-11-29 08:20", A1 und A2) */
/* Tafel 4 der Töne: Ton t → Träger k, wörtlich aus dem Bericht C3.25 (gleich NGM_TON_TRAEGER_K4 in ng/mac/src/ngm_tafeln.c und
 * TON_K4 in ng/sim/ton_fest.py; eigene Abschrift, weil der Musterbetrieb aus ng/mac/src nur ngm_dci.c bindet) */
static const int8_t PL_TON_K4[PL_TON_ZAHL] = { -15, -16, 8, 7, -8, -7, 15, 16, -12, 12, -19, 19, -21, 21, -10, 10, -5, 5, -11,
                                               11, -20, 20, -22, 22, -13, 13, -18, 18, -4, 4, -17, 17, -14, 14, -9, 9, -6, 6,
                                               -3, 3, -2, 2, -1, 1 };

int pl_ton_traeger(unsigned tontafel, unsigned ton)
{
    if (ton >= PL_TON_ZAHL) return 0;
    if (tontafel == PL_TONTAFEL_4) return (int)PL_TON_K4[ton];
    const int i = (int)((13u * ton) % PL_TON_ZAHL);          /* Tafel 3: Index (13·t) mod 44, c2_naht.md §2.1 */
    return i < 22 ? i - 22 : i - 21;
}

void pl_sync_thr_einstellen(pl_cfg *c, int bs, uint32_t fest)
{
    c->sync_thr_s3 = 0;
    if (fest) c->sync_thr = fest;                            /* hnap_ng --sync-thr: fest an BS und UE, ohne Umschaltung */
    else if (!c->c3) c->sync_thr = 0;                        /* Stand C2: SYNC_THR nicht anfassen */
    else if (bs) c->sync_thr = PL_SYNC_THR_SYNCHRON;         /* A1: BS fest 16,0/12,8 */
    else {
        c->sync_thr = PL_SYNC_THR_FREI;                      /* A1: UE beginnt in freier Suche mit 22,4/19,2 */
        c->sync_thr_s3 = 1;
    }
}

const char *pl_sync_thr_name(uint32_t wert, int s3)
{
    if (s3) return wert == PL_SYNC_THR_SYNCHRON ? "S3 synchron" : wert == PL_SYNC_THR_FREI ? "S3 frei" : "S3 ?";
    return wert == PL_SYNC_THR_SYNCHRON ? "fest 16,0/12,8" : wert == PL_SYNC_THR_FREI ? "fest 22,4/19,2" : "fest";
}

/* ================================================================== Meilenstein C4 (C4.13; phy_pl.h Abschnitt "Meilenstein C4") */
/* "6.0" = 0x0006_0000 wie pl_c3_bitstrom; FEATURES[9] stell (c4_naht.md §9 "Start") */
int pl_c4_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version)
{
    uint32_t f = pl_rd(dev, HNAP_REG_FEATURES), v = pl_rd(dev, HNAP_REG_VERSION);
    if (features) *features = f;
    if (version) *version = v;
    return (f & HNAP_FEATURES_STELL_MASK) != 0 && (v >> 16) >= 0x0006u;
}

uint32_t pl_ng_ktx_cfg_wert(int mitteln, int ktx_bs, int pu_mitte, unsigned sh_max, unsigned tau_sprung)
{
    return HNAP_FLD_PREP(HNAP_NG_KTX_CFG_MITTELN, mitteln ? 1u : 0u) | HNAP_FLD_PREP(HNAP_NG_KTX_CFG_KTX_BS, ktx_bs ? 1u : 0u) |
           HNAP_FLD_PREP(HNAP_NG_KTX_CFG_PU_MITTE, pu_mitte ? 1u : 0u) | HNAP_FLD_PREP(HNAP_NG_KTX_CFG_SH_MAX, sh_max & 3u) |
           HNAP_FLD_PREP(HNAP_NG_KTX_CFG_TAU_SPRUNG, tau_sprung & 15u);
}

void pl_write_ng_mittel(pl_dev *dev, uint64_t maske)
{
    pl_wr(dev, HNAP_REG_NG_MITTEL_LO, (uint32_t)maske);
    pl_wr(dev, HNAP_REG_NG_MITTEL_HI, (uint32_t)(maske >> 32));
}

/* NG_KTX_ST schreiben (Maske 0x003F_0700): idx und höchstens die Befehlsbits; ohne Befehlsbit wählt es nur die Verbindung */
void pl_ktx_waehlen(pl_dev *dev, unsigned idx)
{
    pl_wr(dev, HNAP_REG_NG_KTX_ST, HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, idx & 63u));
}

void pl_ktx_hg_neu(pl_dev *dev, unsigned idx)
{
    pl_wr(dev, HNAP_REG_NG_KTX_ST, HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, idx & 63u) | HNAP_NG_KTX_ST_HG_NEU_MASK);
}

void pl_ktx_loeschen_idx(pl_dev *dev, unsigned idx)
{
    pl_wr(dev, HNAP_REG_NG_KTX_ST, HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, idx & 63u) | HNAP_NG_KTX_ST_CLR_MASK);
}

void pl_ktx_alle_loeschen(pl_dev *dev)
{
    pl_wr(dev, HNAP_REG_NG_KTX_ST, HNAP_NG_KTX_ST_ALLE_MASK);   /* idx 0; 128 Schreibtakte (§3.6 d) */
}

uint32_t pl_stell_ab_wert(unsigned frame, unsigned sf)
{
    return HNAP_NG_STELL_AB_SCHARF_MASK | HNAP_FLD_PREP(HNAP_NG_STELL_AB_FRAME, frame & 0xFFFFu) |
           HNAP_FLD_PREP(HNAP_NG_STELL_AB_SF, sf & 7u);
}

void pl_write_stell(pl_dev *dev, unsigned ta8, unsigned pegel, unsigned frame, unsigned sf)
{
    pl_wr(dev, HNAP_REG_NG_TA, HNAP_FLD_PREP(HNAP_NG_TA_SOLL, ta8 & 0xFFFFu));
    pl_wr(dev, HNAP_REG_NG_PEGEL, HNAP_FLD_PREP(HNAP_NG_PEGEL_SOLL, pegel > 127u ? 127u : pegel));
    pl_wr(dev, HNAP_REG_NG_STELL_AB, pl_stell_ab_wert(frame, sf));
}

/* ---- C4b, Sondierung und Gruppenbefehl (phy_pl.h Abschnitt "Meilenstein C4", C4b) ---- */
const uint16_t *pl_symtab_ng5(void)
{
#ifdef PL_HAT_SYMTAB_NG5
    return hnap_symtab_ng5;
#else
    return NULL;
#endif
}

/* RX_SOND: je Parität p ein Byte {valid[7], nutzer[5:0]} in [8p+7 : 8p]; das andere Byte bleibt (Lesen-Ändern-Schreiben) */
void pl_write_rx_sond(pl_dev *dev, unsigned p, int valid, unsigned nutzer)
{
    const uint32_t m0 = HNAP_RX_SOND_NUTZER0_MASK | HNAP_RX_SOND_VALID0_MASK;
    const uint32_t b = (nutzer & 63u) | (valid ? 0x80u : 0u);
    uint32_t v = pl_rd(dev, HNAP_REG_RX_SOND) & (HNAP_RX_SOND_NUTZER0_MASK | HNAP_RX_SOND_VALID0_MASK |
                                                 HNAP_RX_SOND_NUTZER1_MASK | HNAP_RX_SOND_VALID1_MASK);
    const unsigned sh = (p & 1u) ? 8u : 0u;
    v = (v & ~(m0 << sh)) | (b << sh);
    pl_wr(dev, HNAP_REG_RX_SOND, v);
}

/* Paket 0xA7 Typ 9 (c4_naht.md §7 Nr. 1): W5 = {10'd0, nutzer[5:0], 9'd0, verloren[2:0], 4'd0}; keine Nutzdaten */
int pl_pkt_sond(const pl_pkt *p, pl_sond *s)
{
    memset(s, 0, sizeof *s);
    if (!p->c || p->type != HNAP_RXQ_TYPE_SOND) return 0;
    s->nutzer = HNAP_FLD_GET(p->w[5], HNAP_RXQ_C_W5_SOND_NUTZER);
    s->verloren = (int)p->verloren;
    return 1;
}

uint32_t pl_ue_ton_wert_c4(int sr, int sr_t1, unsigned qart, unsigned srton, int sond)
{
    return pl_ue_ton_wert(sr, sr_t1, qart, srton) | (sond ? HNAP_UE_TON_SOND_MASK : 0u);
}

uint32_t pl_ng_ue_id_wert_c4(unsigned ek, int associated, int bc, int sb_lesen, int g_gilt, unsigned gruppe)
{
    uint32_t v = pl_ng_ue_id_wert_c3(ek, associated, bc, sb_lesen);
    if (g_gilt) v |= HNAP_FLD_PREP(HNAP_NG_UE_ID_GRUPPE, gruppe & 15u) | HNAP_NG_UE_ID_G_GILT_MASK;
    return v;
}
