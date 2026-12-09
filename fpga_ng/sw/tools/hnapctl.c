/* hnapctl.c - Register- und Statuswerkzeug fuer die HNAP-PL (AP-50, erweitert in AP-51)
 *
 *   hnapctl [-d /dev/uioN|mem] [--force] BEFEHL ...    (-d und --force in beliebiger Reihenfolge vor BEFEHL)
 *     status                          Statusbericht (Register, Zaehler, Messregister; HNAP-NG: FEATURES[5]/[10] und NG_CFG
 *                                     aufgeschlüsselt; M2: Zeilen "NG-Empfang" mit dem Zuwachs der Paketzähler in
 *                                     500 ms und "NG-Rolle" mit Stufe, Zeitvorhalt, Offsets bzw. USERTAB; C1: Zeilen
 *                                     "C1 ..." mit NG_CFG.sw_en, NG_UE_ID, NG_KTX/NG_KTX_ST, SW_TAB, RX_DESC und den
 *                                     Zählern 0x180-0x194 samt Zuwachs - nur, wenn der Bitstrom FEATURES[7] meldet;
 *                                     C2: Zeilen "C2 ..." mit NG_CFG.harq_en/ton_en, UE_TON, NG_HARQ, NG_TON und den
 *                                     Zählern CNT_TON, CNT_HARQ_KOMB samt Zuwachs - nur mit FEATURES[8]; C3: Zeilen
 *                                     "C3 ..." mit NG_SYNC, SYNC_ST, SYNC_CFO_ROH und CNT_SYNC_* samt Zuwachs, sb_lesen,
 *                                     Register 0x084, SW_TAB.sb_valid/sb_l - nur mit FEATURES[10])
 *     rd <REG|offset>                 Register lesen (Name wie ARCH §8.2 oder Byte-Offset)
 *     wr <REG|offset> <wert>          Register schreiben; wert dezimal oder 0x..., 0 ... 0xFFFFFFFF, sonst Exit 2
 *     check-clk [soll] [tol]          STAT_LCLK_HZ (Vorgabe 85899 +- 9) und STAT_STROBE 4/4
 *     rf on|off                       CTRL.rf_enable setzen/loeschen (Rest von CTRL bleibt), danach CTRL zuruecklesen
 *     fec <mcs> <ctrl> <descr> <deintlv> <soft.bin> <nbytes> [out.bin]   FEC-Auftrag (C3.20: entfällt mit Stufe 3, Exit 1)
 *     adi-setup [--dac-sync]          Kernregister der axi_ad9361 wie TETRA (tetra_hal_trx_kerne): erst alle 11
 *                                     schreiben, dann alle 11 zuruecklesen; --dac-sync danach 0x4044 <- 1
 *     adi-dump                        Kernregister nur lesen (Messpunkte M2/M2b)
 *     gesund [soll tol frist_ms raster_ms]   Gesundheitsgatter (Takt, Strobes, lclk_alive, ADC-/DAC-Status),
 *                                     Vorgabe 85899 9 3000 100
 *
 * Gatter: vor jedem Zugriff muss <HNAP_WURZEL>/sys/class/fpga_manager/fpga0/state "operating" sein (R-01-17),
 * sonst Exit 3 ohne Zugriff. adi-setup, adi-dump und gesund verlangen zusaetzlich ID = 0x484E4150, sonst Exit 3
 * ohne jeden ADI-Zugriff. rd/wr in SYMTAB bei CTRL.rst_tx = 1 und in CTX bei CTRL.rst_rx = 1 sind ohne --force
 * gesperrt (Exit 3): dort antwortet niemand, nach XB_TIMEOUT kaeme SLVERR (R11). Nicht abzufangen ist ein
 * belegter CTX (rtl/hnap_ctx_ram.v:174): auch dann kann ein CTX-Zugriff in SLVERR laufen.
 *
 * --force hebt nur diese Fenstersperre auf, nie das fpga0- oder das ID-Gatter.
 *
 * Exit: 0 in Ordnung, 1 Befund oder Geraetefehler, 2 Aufruf, 3 gesperrt.
 * Der Aufruf wird vor jedem Zugriff geprueft (Exit 2), auch der Wert von wr. Ausgenommen sind check-clk und fec:
 * sie lesen ihre Zahlen wie in der Basis ungeprueft mit strtoul/atoi (KORREKTURPLAN AP-51 Aufgabe 9: unveraendert).
 * Pruefhaken, nur fuer Pruefungen ohne Geraet: HNAP_MEM (Datei statt /dev/mem fuer -d mem und die ADI-Kerne),
 * HNAP_WURZEL (Praefix vor /sys/class/fpga_manager/fpga0/state).
 * C1 (HNAP-NG Stufe C, ng/fpga/c1_naht.md §2, §8): rd/wr kennen zusätzlich die Namen der neuen Register (C1_REGS unten;
 * hnap_tools.c bleibt unverändert und kennt nur die bisherigen).
 * C2 (ng/fpga/c2_naht.md §6, §12; Arbeitspaket C2.12): C1_REGS um CNT_TON, CNT_HARQ_KOMB, UE_TON, NG_TON, NG_HARQ erweitert;
 * status_c2 schreibt die Zeilen "C2", "C2-UE", "C2-BS", "C2-Zähler".
 * C3 (ng/fpga/c3_naht.md §9, §12; Arbeitspaket C3.14): C1_REGS um SYNC_CFO_ROH, NG_SYNC, SYNC_ST, CNT_SYNC_FREI … CNT_SYNC_S1FEHL
 * erweitert; status_c3 schreibt – nur mit FEATURES[10] – die Zeilen "C3" (VERSION, FEATURES[5]/[10], Stufe des Abbaus nach
 * c3_naht.md §0 Nr. 5), "C3-Sync" (NG_SYNC und SYNC_ST aufgeschlüsselt, SYNC_CFO_ROH), "C3-Zähler" (CNT_SYNC, CNT_SYNC_FREI/
 * ABGEL/VERLUST/DET/S1FEHL samt Zuwachs in den 500 ms von hnap_status_ng, CNT_CRC_OK/BAD_SYNCINFO, CNT_CRC_OK/BAD_RACH,
 * CNT_RACH), "C3-UE" (NG_UE_ID.sb_lesen, Register 0x084: send, Ringlänge der Anfrage) und "C3-BS" (SW_TAB0/1: sb_valid,
 * sb_l, ring_l). Im Statusbericht prüft hnap_status (hnap_tools.c) jetzt FEATURES[5] oder FEATURES[10] (c3_naht.md §17).
 * C3-Nachtrag (C3.14n): Zeile "C3-Schwelle" mit SYNC_THR (0x28F64000 BS fest bzw. UE synchron, 0x5C297D71 Rücksetzwert bzw. UE
 * in freier Suche – Umschaltung S3 von hnap_ng, c3_naht.md "Entschieden am 2026-11-29 08:20" A1).
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include "hnap_regs.h"
#include "hnap_tools.h"

/* ------------------------------------------------------------------ C1: neue Register (ng_regs.yaml, Stand C1) */
#define R(n) { #n, HNAP_REG_##n }
static const struct { const char *n; uint32_t off; } C1_REGS[] = {
    R(CNT_SW_TREFFER), R(CNT_SW_LEER), R(CNT_VERLOREN_FENSTER), R(CNT_VERLOREN_STAU), R(CNT_VERLOREN_AUFTRAG),
    R(CNT_VERLOREN_DEKODER), R(RX_DESC0_LO), R(RX_DESC0_HI), R(RX_DESC1_LO), R(RX_DESC1_HI), R(SW_TAB0), R(SW_TAB1),
    R(NG_UE_ID), R(NG_KTX), R(NG_KTX_ST),
    R(CNT_TON), R(CNT_HARQ_KOMB), R(UE_TON), R(NG_TON), R(NG_HARQ),          /* C2 */
    R(SYNC_CFO_ROH), R(NG_SYNC), R(SYNC_ST), R(CNT_SYNC_FREI), R(CNT_SYNC_ABGEL), R(CNT_SYNC_VERLUST),   /* C3 */
    R(CNT_SYNC_DET), R(CNT_SYNC_S1FEHL),
    R(NG_KTX_CFG), R(NG_TA), R(NG_PEGEL), R(NG_STELL_AB), R(NG_MITTEL_LO), R(NG_MITTEL_HI), R(CNT_KTX_NEU),   /* C4 */
};
#undef R
#define C1_NREGS (sizeof C1_REGS / sizeof C1_REGS[0])

static int c1_lookup(const char *name)
{
    for (unsigned k = 0; k < C1_NREGS; k++) if (!strcasecmp(name, C1_REGS[k].n)) return (int)C1_REGS[k].off;
    return -1;
}

#define C1_NZ 6
static void c1_zaehler(pl_dev *d, uint32_t z[C1_NZ])
{
    static const uint32_t A[C1_NZ] = { HNAP_REG_CNT_SW_TREFFER, HNAP_REG_CNT_SW_LEER, HNAP_REG_CNT_VERLOREN_FENSTER,
                                       HNAP_REG_CNT_VERLOREN_STAU, HNAP_REG_CNT_VERLOREN_AUFTRAG, HNAP_REG_CNT_VERLOREN_DEKODER };
    for (unsigned k = 0; k < C1_NZ; k++) z[k] = pl_rd(d, A[k]);
}

/* Zeilen "C1 ..." des Statusberichts; z0 = Zählerstand vor dem Warten von hnap_status_ng (ms Millisekunden) */
static void status_c1(pl_dev *d, const uint32_t z0[C1_NZ], unsigned ms)
{
    uint32_t feat = pl_rd(d, HNAP_REG_FEATURES), ver = pl_rd(d, HNAP_REG_VERSION), ng = pl_rd(d, HNAP_REG_NG_CFG);
    if (!(feat & HNAP_FEATURES_SW_MASK)) {
        printf("C1               Bitstrom ohne Steuerworte (FEATURES[7] = 0, VERSION 0x%08x): nur hnap_pl\n", (unsigned)ver);
        return;
    }
    unsigned sw = (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_SW_EN);
    printf("C1               FEATURES[7] = 1, VERSION 0x%08x; NG_CFG.sw_en %u (%s), harq_en %u, ton_en %u\n", (unsigned)ver, sw,
           sw ? "Steuerworte, hnap_ng" : "Stand M2, hnap_pl", (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_HARQ_EN),
           (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_TON_EN));
    uint32_t id = pl_rd(d, HNAP_REG_NG_UE_ID), kst = pl_rd(d, HNAP_REG_NG_KTX_ST), ktx = pl_rd(d, HNAP_REG_NG_KTX);
    unsigned kn = (unsigned)HNAP_FLD_GET(kst, HNAP_NG_KTX_ST_N);
    printf("C1-UE            NG_UE_ID ek 0x%04x associated %u bc %u; Empfangskontext NG_KTX_ST.n %u, NG_KTX %d", (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_EK),
           (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_ASSOCIATED), (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_BC), kn, (int)(int32_t)ktx);
    if (kn) printf(" = %+.1f Hz\n", (double)(int32_t)ktx * 256000.0 / 4294967296.0);
    else printf(" (ohne Vorwissen: Startwert SYNC_CFO)\n");
    printf("C1-BS            SW_TAB0 0x%08x SW_TAB1 0x%08x; RX_DESC0 LO/HI 0x%08x 0x%08x, RX_DESC1 LO/HI 0x%08x 0x%08x\n",
           (unsigned)pl_rd(d, HNAP_REG_SW_TAB0), (unsigned)pl_rd(d, HNAP_REG_SW_TAB1), (unsigned)pl_rd(d, HNAP_REG_RX_DESC0_LO),
           (unsigned)pl_rd(d, HNAP_REG_RX_DESC0_HI), (unsigned)pl_rd(d, HNAP_REG_RX_DESC1_LO),
           (unsigned)pl_rd(d, HNAP_REG_RX_DESC1_HI));
    uint32_t z[C1_NZ];
    c1_zaehler(d, z);
    const int ue = (pl_rd(d, HNAP_REG_ROLE) & 2u) != 0;   /* ROLE [1] role_rx: Endgerät (pl_ue_start/pl_ngue_start 0x3) */
    printf("C1-Zähler        CNT_SW_TREFFER %u (+%u in %u ms), CNT_SW_LEER %u (+%u), CNT_VERLOREN Fenster %u (+%u) Stau %u (+%u) "
           "Auftrag %u (+%u) Dekoder %u (+%u)%s\n", (unsigned)z[0], (unsigned)(z[0] - z0[0]), ms, (unsigned)z[1],
           (unsigned)(z[1] - z0[1]), (unsigned)z[2], (unsigned)(z[2] - z0[2]), (unsigned)z[3], (unsigned)(z[3] - z0[3]),
           (unsigned)z[4], (unsigned)(z[4] - z0[4]), (unsigned)z[5], (unsigned)(z[5] - z0[5]),
           (sw && ue && z[0] == z0[0] && z[1] == z0[1]) ? " -> UE: kein Steuerbereich ausgewertet (ohne Sync?)" : "");
}

/* Zeilen "C2 ..." des Statusberichts (c2_naht.md §6); t0 = CNT_TON, CNT_HARQ_KOMB vor dem Warten (ms Millisekunden) */
static void status_c2(pl_dev *d, const uint32_t t0[2], unsigned ms)
{
    static const char *const ART[4] = { "E", "B", "F", "aus" };
    uint32_t feat = pl_rd(d, HNAP_REG_FEATURES), ver = pl_rd(d, HNAP_REG_VERSION), ng = pl_rd(d, HNAP_REG_NG_CFG);
    if (!(feat & HNAP_FEATURES_TON_HARQ_MASK)) {
        printf("C2               Bitstrom ohne Töne und Wiederholung (FEATURES[8] = 0, VERSION 0x%08x): hnap_ng läuft wie im "
               "Stand C1\n", (unsigned)ver);
        return;
    }
    printf("C2               FEATURES[8] = 1, VERSION 0x%08x; NG_CFG 0x%03x: sw_en %u, harq_en %u, ton_en %u\n", (unsigned)ver,
           (unsigned)ng, (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_SW_EN), (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_HARQ_EN),
           (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_TON_EN));
    uint32_t ut = pl_rd(d, HNAP_REG_UE_TON), nh = pl_rd(d, HNAP_REG_NG_HARQ), nt = pl_rd(d, HNAP_REG_NG_TON);
    printf("C2-UE            UE_TON 0x%08x: sr %u, sr_t1 %u, Quittungsart %s, SR-Ton %u; zuletzt gesendet T2 Töne 0x%02x SR %u, "
           "T1 Töne 0x%x SR %u; NG_HARQ ndi 0x%02x bekannt 0x%02x gilt 0x%02x\n", (unsigned)ut,
           (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_SR), (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_SR_T1),
           ART[HNAP_FLD_GET(ut, HNAP_UE_TON_QART) & 3u], (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_SRTON),
           (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_T2_Q), (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_T2_SR),
           (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_T1_Q), (unsigned)HNAP_FLD_GET(ut, HNAP_UE_TON_T1_SR),
           (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_NDI), (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_BEKANNT),
           (unsigned)HNAP_FLD_GET(nh, HNAP_NG_HARQ_GILT));
    printf("C2-BS            NG_TON 0x%06x: c16 %u (Schwelle c = %.2f), xn %u (Nachbarn -%.1f dB), xm %u (stärkster Ton -%.1f dB); "
           "Vorgabe 0x%06x\n", (unsigned)nt, (unsigned)HNAP_FLD_GET(nt, HNAP_NG_TON_C16),
           (double)HNAP_FLD_GET(nt, HNAP_NG_TON_C16) / 16.0, (unsigned)HNAP_FLD_GET(nt, HNAP_NG_TON_XN),
           (double)HNAP_FLD_GET(nt, HNAP_NG_TON_XN) / 2.0, (unsigned)HNAP_FLD_GET(nt, HNAP_NG_TON_XM),
           (double)HNAP_FLD_GET(nt, HNAP_NG_TON_XM) / 2.0, (unsigned)HNAP_NG_TON_RESET);
    uint32_t t1[2] = { pl_rd(d, HNAP_REG_CNT_TON), pl_rd(d, HNAP_REG_CNT_HARQ_KOMB) };
    printf("C2-Zähler        CNT_TON %u (+%u in %u ms; BS: erkannte Töne, UE: gesendete Töne), CNT_HARQ_KOMB %u (+%u; "
           "Dekodieraufträge mit Kombination)\n", (unsigned)t1[0], (unsigned)(t1[0] - t0[0]), ms, (unsigned)t1[1],
           (unsigned)(t1[1] - t0[1]));
}

/* Zeilen "C3 ..." des Statusberichts (c3_naht.md §9); s0 = CNT_SYNC, CNT_SYNC_FREI … CNT_SYNC_S1FEHL vor dem Warten */
#define C3_NZ 6
static void c3_zaehler(pl_dev *d, uint32_t z[C3_NZ])
{
    static const uint32_t A[C3_NZ] = { HNAP_REG_CNT_SYNC, HNAP_REG_CNT_SYNC_FREI, HNAP_REG_CNT_SYNC_ABGEL,
                                       HNAP_REG_CNT_SYNC_VERLUST, HNAP_REG_CNT_SYNC_DET, HNAP_REG_CNT_SYNC_S1FEHL };
    for (unsigned k = 0; k < C3_NZ; k++) z[k] = pl_rd(d, A[k]);
}

static void status_c3(pl_dev *d, const uint32_t s0[C3_NZ], unsigned ms)
{
    static const char *const LETZTE[8] = { "-", "angenommen", "verworfen", "?", "ohne Akquisition", "?", "?", "?" };
    uint32_t feat = pl_rd(d, HNAP_REG_FEATURES), ver = pl_rd(d, HNAP_REG_VERSION);
    if (!(feat & HNAP_FEATURES_C3_MASK)) {
        printf("C3               Bitstrom ohne Stand C3 (FEATURES[10] = 0, VERSION 0x%08x): hnap_ng des Stands C3 läuft hier "
               "nicht\n", (unsigned)ver);
        return;
    }
    const unsigned f5 = (unsigned)HNAP_FLD_GET(feat, HNAP_FEATURES_NG);
    printf("C3               FEATURES[10] = 1, VERSION 0x%08x, FEATURES 0x%03x: %s\n", (unsigned)ver, (unsigned)feat,
           f5 ? "Stufe 1 oder 2 des Abbaus (FEATURES[5] = 1; Stufe 1 nur mit hnap_ng --ra-alt)" :
                "Stufe 3 (FEATURES[5] = 0: ältere Programme brechen ab)");
    const uint32_t ns = pl_rd(d, HNAP_REG_NG_SYNC), st = pl_rd(d, HNAP_REG_SYNC_ST);
    const int32_t roh = (int32_t)pl_rd(d, HNAP_REG_SYNC_CFO_ROH);
    printf("C3-Sync          NG_SYNC 0x%08x: halt %u Rahmen, fenster %u Abtastwerte, ra_vorw %u; SYNC_ST 0x%07x: zustand %u, "
           "frei %u, dt %+d, dt_abgel %+d, letzte Neusuche %s; SYNC_CFO_ROH %d = %+.1f Hz\n", (unsigned)ns,
           (unsigned)HNAP_FLD_GET(ns, HNAP_NG_SYNC_HALT), (unsigned)HNAP_FLD_GET(ns, HNAP_NG_SYNC_FENSTER),
           (unsigned)HNAP_FLD_GET(ns, HNAP_NG_SYNC_RA_VORW), (unsigned)st, (unsigned)HNAP_FLD_GET(st, HNAP_SYNC_ST_ZUSTAND),
           (unsigned)HNAP_FLD_GET(st, HNAP_SYNC_ST_FREI), (int)(int8_t)HNAP_FLD_GET(st, HNAP_SYNC_ST_DT),
           (int)(int8_t)HNAP_FLD_GET(st, HNAP_SYNC_ST_DT_ABGEL), LETZTE[HNAP_FLD_GET(st, HNAP_SYNC_ST_LETZTE) & 7u], (int)roh,
           (double)roh * 256000.0 / 4294967296.0);
    /* C3-Nachtrag (C3.14n; c3_naht.md "Entschieden am 2026-11-29 08:20", A1): gesetzte Schwelle der Synchronisation */
    const uint32_t thr = pl_rd(d, HNAP_REG_SYNC_THR);
    printf("C3-Schwelle      SYNC_THR 0x%08x: %s (Synchronisation [31:16] %u, Erkennung [15:0] %u, je 64 · Schwelle²)\n",
           (unsigned)thr, thr == 0x28F64000u ? "16,0/12,8 – BS fest bzw. UE synchron (S3)" :
           thr == HNAP_SYNC_THR_RESET ? "22,4/19,2 – Rücksetzwert bzw. UE in freier Suche (S3)" : "eigener Wert (hnap_ng --sync-thr)",
           (unsigned)(thr >> 16), (unsigned)(thr & 0xFFFFu));
    uint32_t z[C3_NZ];
    c3_zaehler(d, z);
    printf("C3-Zähler        CNT_SYNC %u (+%u in %u ms), CNT_SYNC_FREI %u (+%u), ABGEL %u (+%u), VERLUST %u (+%u), DET %u (+%u), "
           "S1FEHL %u (+%u); CNT_CRC_OK/BAD_SYNCINFO %u/%u, CNT_CRC_OK/BAD_RACH %u/%u, CNT_RACH %u (ab Stufe 2: Systemblock, "
           "Anfrage)\n", (unsigned)z[0], (unsigned)(z[0] - s0[0]), ms, (unsigned)z[1], (unsigned)(z[1] - s0[1]), (unsigned)z[2],
           (unsigned)(z[2] - s0[2]), (unsigned)z[3], (unsigned)(z[3] - s0[3]), (unsigned)z[4], (unsigned)(z[4] - s0[4]),
           (unsigned)z[5], (unsigned)(z[5] - s0[5]), (unsigned)pl_rd(d, HNAP_REG_CNT_CRC_OK_SYNCINFO),
           (unsigned)pl_rd(d, HNAP_REG_CNT_CRC_BAD_SYNCINFO), (unsigned)pl_rd(d, HNAP_REG_CNT_CRC_OK_RACH),
           (unsigned)pl_rd(d, HNAP_REG_CNT_CRC_BAD_RACH), (unsigned)pl_rd(d, HNAP_REG_CNT_RACH));
    const uint32_t id = pl_rd(d, HNAP_REG_NG_UE_ID), ra = pl_rd(d, HNAP_REG_UE_RA);    /* C3.20: UE_RA */
    printf("C3-UE            NG_UE_ID 0x%05x: sb_lesen %u; Register 0x084 0x%05x: send %u, Ringlänge der Anfrage %u bit\n",
           (unsigned)id, (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_SB_LESEN), (unsigned)ra,
           (unsigned)HNAP_FLD_GET(ra, HNAP_UE_RA_SEND), (unsigned)HNAP_FLD_GET(ra, HNAP_UE_RA_RING_L));
    const uint32_t t0 = pl_rd(d, HNAP_REG_SW_TAB0), t1 = pl_rd(d, HNAP_REG_SW_TAB1);
    printf("C3-BS            SW_TAB0 0x%08x: sb_valid %u sb_l %u ring_l %u; SW_TAB1 0x%08x: sb_valid %u sb_l %u ring_l %u\n",
           (unsigned)t0, (unsigned)HNAP_FLD_GET(t0, HNAP_SW_TAB0_SB_VALID), (unsigned)HNAP_FLD_GET(t0, HNAP_SW_TAB0_SB_L),
           (unsigned)HNAP_FLD_GET(t0, HNAP_SW_TAB0_RING_L), (unsigned)t1, (unsigned)HNAP_FLD_GET(t1, HNAP_SW_TAB1_SB_VALID),
           (unsigned)HNAP_FLD_GET(t1, HNAP_SW_TAB1_SB_L), (unsigned)HNAP_FLD_GET(t1, HNAP_SW_TAB1_RING_L));
}

static int usage(void)
{
    fprintf(stderr, "hnapctl [-d dev] [--force] BEFEHL ...\n"
                    "  status\n"
                    "  rd REG\n"
                    "  wr REG VAL\n"
                    "  check-clk [SOLL] [TOL]\n"
                    "  rf on|off\n"
                    "  fec MCS CTRL DESCR DEINTLV SOFT.bin NBYTES [OUT.bin]\n"
                    "  adi-setup [--dac-sync]\n"
                    "  adi-dump\n"
                    "  gesund [SOLL TOL FRIST_MS RASTER_MS]\n"
                    "Vorgabe gesund: 85899 9 3000 100. Exit: 0 in Ordnung, 1 Befund oder Geraetefehler, 2 Aufruf,\n"
                    "3 gesperrt (fpga0/state nicht operating, falsche ID, SLVERR-Fenster ohne --force)\n");
    return 2;
}

/* Dezimal- oder 0x-Zahl ohne Vorzeichen, 32 bit; -1 bei Fehler */
static int zahl(const char *s, uint32_t *v)
{
    char *e;
    if (s[0] < '0' || s[0] > '9') return -1;
    errno = 0;
    unsigned long long x = strtoull(s, &e, 0);
    if (*e || errno || x > 0xFFFFFFFFull) return -1;
    *v = (uint32_t)x;
    return 0;
}

/* ID-Gatter der adi-Befehle: 0 = HNAP-Bitstrom */
static int id_gatter(pl_dev *d, const char *cmd)
{
    uint32_t id = pl_rd(d, HNAP_REG_ID);
    if (id == HNAP_ID_RESET) return 0;
    fprintf(stderr, "hnapctl %s: ID 0x%08x statt 0x%08x - kein HNAP-Bitstrom, kein ADI-Zugriff\n", cmd, (unsigned)id,
            (unsigned)HNAP_ID_RESET);
    return -1;
}

static int gesperrt(pl_dev *d, const char *cmd, int off, int force)
{
    uint32_t ctrl = pl_rd(d, HNAP_REG_CTRL);
    if (!hnap_fenster_gesperrt(ctrl, (uint32_t)off) || force) return 0;
    fprintf(stderr, "hnapctl %s 0x%05x: gesperrt - CTRL 0x%08x haelt das Fenster im Reset (rst_tx/rst_rx), der Zugriff "
                    "liefe nach XB_TIMEOUT in SLVERR (R11); --force erzwingt ihn\n", cmd, (unsigned)off, (unsigned)ctrl);
    return 1;
}

int main(int argc, char **argv)
{
    enum { B_STATUS, B_RD, B_WR, B_CLK, B_RF, B_FEC, B_ADI_SETUP, B_ADI_DUMP, B_GESUND } b;
    const char *dev = NULL;
    int force = 0, a = 1;
    while (a < argc) {
        if (!strcmp(argv[a], "-d")) {
            if (a + 1 >= argc) return usage();
            dev = argv[a + 1];
            a += 2;
        } else if (!strcmp(argv[a], "--force")) {
            force = 1;
            a++;
        } else {
            break;
        }
    }
    if (a >= argc) return usage();
    const char *cmd = argv[a];
    int n = argc - a - 1;                   /* Argumente nach dem Befehl */
    char **arg = argv + a + 1;

    /* Aufruf pruefen, bevor irgendetwas angefasst wird (Exit 2); check-clk und fec wie in der Basis */
    int off = -1, rf_on = 0, dac_sync = 0;
    uint32_t wval = 0;
    /* gesund-Vorgaben: 85 899 +- 9 wie check-clk (ARCHITEKTUR.md:361, sw/hnap_up.sh der Basis Zeile 14),
     * Frist 3000 ms / Raster 100 ms wie TETRA B11 (TV2 01_PLATFORM.md:804, tetra_bringup.c:53-55) */
    uint32_t g[4] = { 85899u, 9u, 3000u, 100u };
    if (!strcmp(cmd, "status")) {
        b = B_STATUS;
    } else if (!strcmp(cmd, "rd") && n >= 1) {
        b = B_RD;
        off = c1_lookup(arg[0]);
        if (off < 0) off = hnap_reg_lookup(arg[0]);
        if (off < 0) { fprintf(stderr, "unbekanntes Register %s\n", arg[0]); return 2; }
    } else if (!strcmp(cmd, "wr") && n >= 2) {
        b = B_WR;
        off = c1_lookup(arg[0]);
        if (off < 0) off = hnap_reg_lookup(arg[0]);
        if (off < 0) { fprintf(stderr, "unbekanntes Register %s\n", arg[0]); return 2; }
        if (zahl(arg[1], &wval) != 0) {
            fprintf(stderr, "hnapctl wr: Wert %s ist keine Zahl 0 ... 0xFFFFFFFF (dezimal oder 0x...)\n", arg[1]);
            return 2;
        }
    } else if (!strcmp(cmd, "check-clk")) {
        b = B_CLK;
    } else if (!strcmp(cmd, "rf") && n == 1 && (!strcmp(arg[0], "on") || !strcmp(arg[0], "off"))) {
        b = B_RF;
        rf_on = !strcmp(arg[0], "on");
    } else if (!strcmp(cmd, "fec") && n >= 6) {
        b = B_FEC;
    } else if (!strcmp(cmd, "adi-setup") && (n == 0 || (n == 1 && !strcmp(arg[0], "--dac-sync")))) {
        b = B_ADI_SETUP;
        dac_sync = (n == 1);
    } else if (!strcmp(cmd, "adi-dump") && n == 0) {
        b = B_ADI_DUMP;
    } else if (!strcmp(cmd, "gesund") && n <= 4) {
        b = B_GESUND;
        for (int k = 0; k < n; k++)
            if (zahl(arg[k], &g[k]) != 0) return usage();
        if (g[3] == 0 || g[3] > 0xFFFFFFFFu / 1000u) {           /* raster_ms * 1000 muss in 32 bit passen */
            fprintf(stderr, "hnapctl gesund: RASTER_MS 1 ... %u\n", 0xFFFFFFFFu / 1000u);
            return 2;
        }
    } else {
        return usage();
    }

    /* fpga0-Gatter (R-01-17): vor jedem Zugriff */
    const char *w = getenv("HNAP_WURZEL");
    if (hnap_pl_bereit(w ? w : "") != 0) {
        fprintf(stderr, "hnapctl: %s/sys/class/fpga_manager/fpga0/state ist nicht 'operating' - kein Zugriff auf die PL\n",
                w ? w : "");
        return 3;
    }

    pl_dev *d = pl_open(dev);
    if (!d) { perror("pl_open"); return 1; }
    int rc = 0;
    if (b == B_STATUS) {
        uint32_t z0[C1_NZ] = { 0, 0, 0, 0, 0, 0 }, t0[2] = { 0, 0 }, s0[C3_NZ] = { 0, 0, 0, 0, 0, 0 };
        int c1 = (pl_rd(d, HNAP_REG_FEATURES) & HNAP_FEATURES_SW_MASK) != 0;
        int c2 = (pl_rd(d, HNAP_REG_FEATURES) & HNAP_FEATURES_TON_HARQ_MASK) != 0;
        int c3 = (pl_rd(d, HNAP_REG_FEATURES) & HNAP_FEATURES_C3_MASK) != 0;
        if (c1) c1_zaehler(d, z0);              /* C1: Zählerstand vor den 500 ms von hnap_status_ng */
        if (c2) { t0[0] = pl_rd(d, HNAP_REG_CNT_TON); t0[1] = pl_rd(d, HNAP_REG_CNT_HARQ_KOMB); }   /* C2 ebenso */
        if (c3) c3_zaehler(d, s0);              /* C3 ebenso */
        hnap_status(d, stdout);
        hnap_status_ng(d, stdout, 500);         /* M2: NG-Empfang, Zuwachs der Zähler in 500 ms */
        status_c1(d, z0, 500);                  /* C1: Steuerworte, Kontext, neue Zähler */
        status_c2(d, t0, 500);                  /* C2: Töne, Wiederholung */
        status_c3(d, s0, 500);                  /* C3: Synchronisation, Systemblock, Anfrage */
    } else if (b == B_RD) {
        if (gesperrt(d, cmd, off, force)) rc = 3;
        else printf("0x%08x\n", pl_rd(d, (uint32_t)off));
    } else if (b == B_WR) {
        if (gesperrt(d, cmd, off, force)) rc = 3;
        else pl_wr(d, (uint32_t)off, wval);
    } else if (b == B_CLK) {
        uint32_t soll = (n >= 1) ? (uint32_t)strtoul(arg[0], NULL, 0) : 85899u;
        uint32_t tol = (n >= 2) ? (uint32_t)strtoul(arg[1], NULL, 0) : 9u;
        char msg[256];
        rc = hnap_check_clk(d, soll, tol, msg, sizeof msg) ? 1 : 0;
        printf("%s\n", msg);
    } else if (b == B_RF) {
        uint32_t c = pl_rd(d, HNAP_REG_CTRL);
        if (rf_on) c |= HNAP_CTRL_RF_ENABLE_MASK; else c &= ~HNAP_CTRL_RF_ENABLE_MASK;
        pl_wr(d, HNAP_REG_CTRL, c);
        uint32_t r = pl_rd(d, HNAP_REG_CTRL);
        if ((r & HNAP_CTRL_RF_ENABLE_MASK) != (c & HNAP_CTRL_RF_ENABLE_MASK)) {
            fprintf(stderr, "hnapctl rf %s: CTRL liest 0x%08x zurueck, rf_enable nicht %u\n", rf_on ? "on" : "off",
                    (unsigned)r, (unsigned)rf_on);
            rc = 1;
        }
    } else if (b == B_FEC) {
        static uint8_t soft[4096], out[512];
        FILE *f = fopen(arg[4], "rb");
        if (!f) { perror(arg[4]); pl_close(d); return 1; }
        size_t ns = fread(soft, 1, sizeof soft, f);
        fclose(f);
        unsigned nb = (unsigned)atoi(arg[5]);
        int r = hnap_fec_job(d, (unsigned)atoi(arg[0]), (unsigned)atoi(arg[1]), (unsigned)atoi(arg[2]),
                             (unsigned)atoi(arg[3]), soft, (unsigned)ns, out, nb);
        if (r < 0) { fprintf(stderr, "FEC-Auftrag: keine Antwort\n"); rc = 1; }
        else {
            printf("crc_ok %d\n", r);
            if (n >= 7) { FILE *o = fopen(arg[6], "wb"); if (o) { fwrite(out, 1, nb, o); fclose(o); } }
            else { for (unsigned i = 0; i < nb; i++) printf("%02x", out[i]); printf("\n"); }
        }
    } else {                                /* adi-setup, adi-dump, gesund: ID-Gatter, dann ADI-Kerne */
        hnap_adi adi;
        if (id_gatter(d, cmd) != 0) {
            rc = 3;
        } else if (hnap_adi_open(&adi) != 0) {
            perror("hnapctl: ADI-Kerne abbilden");
            rc = 1;
        } else {
            char msg[1024];
            if (b == B_ADI_SETUP) {
                int abw = hnap_adi_setup(&adi, dac_sync, msg, (int)sizeof msg);
                fputs(msg, abw ? stderr : stdout);
                if (abw) { fprintf(stderr, "hnapctl adi-setup: %d Register weichen ab\n", abw); rc = 1; }
                else printf("adi-setup: alle Register geschrieben und zurueckgelesen, gleich\n");
            } else if (b == B_ADI_DUMP) {
                hnap_adi_dump(&adi, stdout);
            } else {
                int m = hnap_gesund(d, &adi, g[0], g[1], g[2], g[3], msg, (int)sizeof msg);
                printf("gesund %s: %s\n", m ? "NICHT ERFUELLT" : "erfuellt", msg);
                rc = m ? 1 : 0;
            }
            hnap_adi_close(&adi);
        }
    }
    pl_close(d);
    return rc;
}
