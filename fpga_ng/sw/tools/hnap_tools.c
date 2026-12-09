/* hnap_tools.c - Logik von hnapctl, iqcap, iqplay (siehe hnap_tools.h); Register und Fenster nach ARCH §8,
 * Ringe/FEC-Job nach docs/abweichungen/ap32.md §2, §4; ADI-Kerne, Gatter und SLVERR-Schutz nach AP-51
 * (docs/abweichungen/ap51.md). HNAP_MEM (hnap_adi_open) gibt es nur fuer Pruefungen ohne Geraet. */
#include "hnap_tools.h"
#include "hnap_regs.h"

#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <unistd.h>

#define R(n) { #n, HNAP_REG_##n }
static const struct { const char *n; uint32_t off; } REGS[] = {
    R(ID), R(VERSION), R(FEATURES), R(SCRATCH), R(CTRL), R(ROLE), R(STATUS), R(COMPAT), R(RXSEL), R(LOOP_DELAY),
    R(LOOP_CFO), R(LOOP_GAIN), R(RATE_SHIFT), R(IRQ_STATUS), R(IRQ_ENABLE), R(ERR_STATUS), R(SCHED_SNAP), R(TB_TX),
    R(TB_RX), R(T_ABS_LO), R(T_ABS_HI), R(TB_SET_EPOCH_LO), R(TB_SET_EPOCH_HI), R(RX_OFFSET_SMP), R(UL_OFFSET_SMP),
    /* C3.20 (Stufe 3): ohne UE_ID, BS_SYNCINFO, UE_SYNCINFO, ASSIGNp, UE_ULCTRL, UE_DLCTRL_RAW0/1, CTX_CMD, FEC_JOB,
     * CNT_CRC_OK/BAD_CTRL, CNT_VIT_QMAX; 0x084 heißt UE_RA */
    R(TIMING_ADVANCE), R(SCHED), R(PTT), R(SYNC_THR), R(UE_RA),
    R(TX_DESC0), R(TX_DESC1), R(COMMIT),
    R(COMMIT_STATUS), R(UE_DLCTRL), R(RXQ_LEVEL), R(RXQ_DATA),
    R(RING_CTRL), R(RING_WPTR), R(TRACE_SEL), R(SYNC_CFO), R(SYNC_RSSI_E), R(SYNC_T), R(LAT_LOOP),
    R(CNT_CRC_OK_DATA), R(CNT_CRC_BAD_DATA), R(CNT_CRC_OK_SYNCINFO),
    R(CNT_CRC_BAD_SYNCINFO), R(CNT_CRC_OK_RACH), R(CNT_CRC_BAD_RACH), R(CNT_SYNC), R(CNT_RACH), R(CNT_LATE),
    R(CNT_COMMIT_DROP), R(CNT_RXQ_OVF), R(CNT_AFIFO_ERR), R(CNT_TX_SAT), R(STAT_LCLK_HZ),
    R(STAT_STROBE), R(NG_CFG),
    R(NG_KTX_CFG), R(NG_TA), R(NG_PEGEL), R(NG_STELL_AB), R(NG_MITTEL_LO), R(NG_MITTEL_HI), R(CNT_KTX_NEU),   /* C4 */
};
#undef R
#define NREGS (sizeof REGS / sizeof REGS[0])

int hnap_reg_lookup(const char *name)
{
    for (unsigned k = 0; k < NREGS; k++) if (!strcasecmp(name, REGS[k].n)) return (int)REGS[k].off;
    char *e;
    long v = strtol(name, &e, 0);
    if (*name && !*e && v >= 0 && v < (long)HNAP_SIZE && !(v & 3)) return (int)v;
    return -1;
}

const char *hnap_reg_name(uint32_t off)
{
    for (unsigned k = 0; k < NREGS; k++) if (REGS[k].off == off) return REGS[k].n;
    return "?";
}

void hnap_status(pl_dev *d, FILE *o)
{
    static const uint32_t show[] = {
        HNAP_REG_ID, HNAP_REG_VERSION, HNAP_REG_FEATURES, HNAP_REG_CTRL, HNAP_REG_ROLE, HNAP_REG_STATUS,
        HNAP_REG_ERR_STATUS, HNAP_REG_IRQ_STATUS, HNAP_REG_IRQ_ENABLE, HNAP_REG_RATE_SHIFT, HNAP_REG_PTT,
        HNAP_REG_SCHED, HNAP_REG_COMMIT_STATUS, HNAP_REG_TB_TX, HNAP_REG_TB_RX, HNAP_REG_UE_RA,     /* C3.20 */
        HNAP_REG_TIMING_ADVANCE, HNAP_REG_UE_DLCTRL, HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E,
        HNAP_REG_SYNC_T, HNAP_REG_LAT_LOOP, HNAP_REG_RXQ_LEVEL, HNAP_REG_STAT_LCLK_HZ, HNAP_REG_STAT_STROBE,
        HNAP_REG_NG_CFG };
    for (unsigned k = 0; k < sizeof show / sizeof show[0]; k++)
        fprintf(o, "%-16s 0x%03x = 0x%08x\n", hnap_reg_name(show[k]), show[k], pl_rd(d, show[k]));
    /* HNAP-NG (einbau_plan.md §5 Nr. 10): NG_CFG hat Reset 0 (W1/G33 aus) - aufgeschlüsselt anzeigen.
     * C3 (c3_naht.md §0 Nr. 5, §17): mit Stufe 3 ist FEATURES[5] gelöscht, der Bitstrom C3 meldet NG über FEATURES[10] */
    uint32_t feat = pl_rd(d, HNAP_REG_FEATURES), ver = pl_rd(d, HNAP_REG_VERSION), ng = pl_rd(d, HNAP_REG_NG_CFG);
    int ng_ok = ((feat & HNAP_FEATURES_NG_MASK) || (feat & HNAP_FEATURES_C3_MASK)) && (ver >> 16) >= 0x0002u;
    fprintf(o, "NG               %s (FEATURES[5] = %u, FEATURES[10] = %u, VERSION 0x%08x); NG_CFG bc_stufe %u win_en %u txlp_en %u%s\n",
            ng_ok ? "ja" : "nein - Bitstrom ohne NG-Datenschlitz", (unsigned)HNAP_FLD_GET(feat, HNAP_FEATURES_NG),
            (unsigned)HNAP_FLD_GET(feat, HNAP_FEATURES_C3),
            (unsigned)ver, (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_BC_STUFE), (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_WIN_EN),
            (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_TXLP_EN),
            (ng_ok && ng == 0) ? " (Resetwert: Pflichtschritt von hnap_pl fehlt)" : "");
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= HNAP_REG_CNT_TX_SAT; a += 4) {
        if (a == 0x108u || a == 0x10Cu) continue;      /* C3.20: CNT_CRC_OK/BAD_CTRL entfallen (Stufe 3), ebenso 0x13C */
        fprintf(o, "%-16s 0x%03x = %u\n", hnap_reg_name(a), a, pl_rd(d, a));
    }
}

/* M2: NG-Empfang aus den Registern der PL (hnap_status selbst bleibt unverändert). Die Zähler CNT_CRC_OK_DATA und
 * CNT_CRC_BAD_DATA bekommen je Paket 0xA6 genau einen Puls (ng/tb/m2 K3); warte_ms > 0 liest sie zweimal und zeigt den
 * Zuwachs - so sieht man am Gerät, ob gerade NG-Pakete ankommen. Die Messwerte je Paket (Stufe, Durchläufe, SNR, Ablage,
 * Zeitlage) stehen im Log von hnap_pl (Zeilen "NG: ..."). */
void hnap_status_ng(pl_dev *d, FILE *o, unsigned warte_ms)
{
    uint32_t role = pl_rd(d, HNAP_REG_ROLE), ptt = pl_rd(d, HNAP_REG_PTT);
    uint32_t ok0 = pl_rd(d, HNAP_REG_CNT_CRC_OK_DATA), bad0 = pl_rd(d, HNAP_REG_CNT_CRC_BAD_DATA);
    int ue = (role & HNAP_ROLE_ROLE_RX_MASK) != 0;
    fprintf(o, "NG-Empfang       %u Pakete 0xA6 mit richtiger Prüfsumme, %u mit falscher (CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA)%s\n",
            (unsigned)ok0, (unsigned)bad0, (ok0 | bad0) ? "" : " - noch kein NG-Schlitz empfangen");
    if (warte_ms) {
        pl_sleep_us(d, warte_ms * 1000u);
        uint32_t ok1 = pl_rd(d, HNAP_REG_CNT_CRC_OK_DATA), bad1 = pl_rd(d, HNAP_REG_CNT_CRC_BAD_DATA);
        fprintf(o, "NG-Empfang       in %u ms: +%u richtig, +%u falsch -> %s\n", warte_ms, (unsigned)(ok1 - ok0),
                (unsigned)(bad1 - bad0), (ok1 != ok0) ? "NG-Pakete kommen an" :
                (bad1 != bad0) ? "Schlitze werden empfangen, aber nicht dekodiert" : "kein NG-Paket in dieser Zeit");
    }
    if (ue) {
        uint32_t id = pl_rd(d, HNAP_REG_NG_UE_ID), ng = pl_rd(d, HNAP_REG_NG_CFG);   /* C3.20: NG_UE_ID statt UE_ID */
        fprintf(o, "NG-Rolle UE      NG_UE_ID ek 0x%04x associated %u, Broadcast bc_stufe %u; TIMING_ADVANCE %u, "
                   "UL_OFFSET_SMP %d, PTT lead %u tail %u%s\n", (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_EK),
                (unsigned)HNAP_FLD_GET(id, HNAP_NG_UE_ID_ASSOCIATED),
                (unsigned)HNAP_FLD_GET(ng, HNAP_NG_CFG_BC_STUFE), (unsigned)pl_rd(d, HNAP_REG_TIMING_ADVANCE),
                (int)(int16_t)pl_rd(d, HNAP_REG_UL_OFFSET_SMP), (unsigned)HNAP_FLD_GET(ptt, HNAP_PTT_LEAD),
                (unsigned)HNAP_FLD_GET(ptt, HNAP_PTT_TAIL),
                HNAP_FLD_GET(ptt, HNAP_PTT_TAIL) < 34u ? " (tail < 34: Auslauf des Sendetiefpasses abgeschnitten)" : "");
    } else {
        /* C3.20: die USERTAB gibt es mit Stufe 3 nicht mehr (Nutzer kennt nur die MAC) */
        fprintf(o, "NG-Rolle BS      RX_OFFSET_SMP %d\n", (int)(int16_t)pl_rd(d, HNAP_REG_RX_OFFSET_SMP));
    }
}

int hnap_check_clk(pl_dev *d, uint32_t soll, uint32_t tol, char *msg, int len)
{
    uint32_t id = pl_rd(d, HNAP_REG_ID), hz = pl_rd(d, HNAP_REG_STAT_LCLK_HZ), sb = pl_rd(d, HNAP_REG_STAT_STROBE);
    unsigned adc = sb & 0xFF, dac = (sb >> 8) & 0xFF;
    int bad = 0;
    if (id != HNAP_ID_RESET) bad |= 1;
    if (hz + tol < soll || hz > soll + tol) bad |= 2;
    if (adc != 4 || dac != 4) bad |= 4;
    snprintf(msg, (size_t)len, "ID 0x%08x%s, STAT_LCLK_HZ %u (Soll %u +- %u)%s, STAT_STROBE adc %u dac %u phase %u%s",
             id, (bad & 1) ? " FALSCH" : "", hz, soll, tol, (bad & 2) ? " FALSCH" : "", adc, dac, (sb >> 16) & 3,
             (bad & 4) ? " FALSCH (Soll 4/4)" : "");
    return bad;
}

int hnap_iqcap(pl_dev *d, unsigned trig, int timeout_ms, int16_t *oi, int16_t *oq, unsigned n, uint16_t *t0)
{
    if (n > 8192) n = 8192;
    if (trig == 0) {
        pl_wr(d, HNAP_REG_RING_CTRL, HNAP_RING_CTRL_FREEZE_MASK);                    /* sofort einfrieren */
    } else {
        pl_wr(d, HNAP_REG_RING_CTRL, 0);
        pl_wr(d, HNAP_REG_IRQ_STATUS, 1u << HNAP_IRQ_STATUS_TRIG_LSB);
        pl_wr(d, HNAP_REG_RING_CTRL, HNAP_FLD_PREP(HNAP_RING_CTRL_TRIGGER, trig));   /* scharf */
        uint64_t t_end = pl_time_us(d) + (uint64_t)(timeout_ms < 0 ? 0 : timeout_ms) * 1000u;
        while (!(pl_rd(d, HNAP_REG_IRQ_STATUS) & (1u << HNAP_IRQ_STATUS_TRIG_LSB))) {
            if (timeout_ms >= 0 && pl_time_us(d) > t_end) { pl_wr(d, HNAP_REG_RING_CTRL, 0); return -1; }
            pl_sleep_us(d, 200);
        }
        pl_wr(d, HNAP_REG_IRQ_STATUS, 1u << HNAP_IRQ_STATUS_TRIG_LSB);
    }
    uint32_t wp = pl_rd(d, HNAP_REG_RING_WPTR);
    uint32_t tw = (wp >> 16) & 0xFFFFu;                         /* Index des letzten Werts + 1 */
    uint32_t first = (tw - n) & 0xFFFFu;
    for (unsigned k = 0; k < n; k++) {
        uint32_t w = pl_rd(d, HNAP_WIN_RXRING_OFFSET + 4 * ((first + k) & 8191u));
        oi[k] = (int16_t)(w >> 16);
        oq[k] = (int16_t)(w & 0xFFFFu);
    }
    if (t0) *t0 = (uint16_t)first;
    pl_wr(d, HNAP_REG_RING_CTRL, 0);                            /* weiterlaufen */
    return (int)n;
}

int hnap_iqplay(pl_dev *d, int mode, const int16_t *ii, const int16_t *qq, unsigned n, unsigned lead)
{
    if (lead < 64 || lead > 4096) lead = 1024;
    /* Ring vorher loeschen, damit vor dem ersten Wert nichts Altes abgespielt wird */
    for (unsigned a = 0; a < 8192; a++) pl_wr(d, HNAP_WIN_TXRING_OFFSET + 4 * a, 0);
    uint32_t now = pl_rd(d, HNAP_REG_T_ABS_LO);
    (void)pl_rd(d, HNAP_REG_T_ABS_HI);
    uint32_t s0 = now + lead;
    unsigned k = 0;
    /* Vorrat bis knapp unter die Ringgroesse */
    for (; k < n && k + lead < 8000; k++)
        pl_wr(d, HNAP_WIN_TXRING_OFFSET + 4 * ((s0 + k) & 8191u), ((uint32_t)(uint16_t)ii[k] << 16) | (uint16_t)qq[k]);
    if (mode == 1) pl_wr(d, HNAP_REG_RING_CTRL, HNAP_RING_CTRL_TX_RING_PLAY_MASK);
    else pl_wr(d, HNAP_REG_RXSEL, HNAP_FLD_PREP(HNAP_RXSEL_RX_SRC, 2));
    while (k < n) {
        uint32_t t = pl_rd(d, HNAP_REG_T_ABS_LO);
        (void)pl_rd(d, HNAP_REG_T_ABS_HI);
        while (k < n && (int32_t)(s0 + k - t) < 8000) {
            pl_wr(d, HNAP_WIN_TXRING_OFFSET + 4 * ((s0 + k) & 8191u), ((uint32_t)(uint16_t)ii[k] << 16) | (uint16_t)qq[k]);
            k++;
        }
        if ((int32_t)(s0 + k - t) <= 0) return -1;              /* zu langsam: Unterlauf */
        pl_sleep_us(d, 2000);
    }
    /* warten, bis der letzte Wert verbraucht ist, dann aus */
    for (;;) {
        uint32_t t = pl_rd(d, HNAP_REG_T_ABS_LO);
        (void)pl_rd(d, HNAP_REG_T_ABS_HI);
        if ((int32_t)(t - (s0 + n)) > 0) break;
        pl_sleep_us(d, 1000);
    }
    if (mode == 1) pl_wr(d, HNAP_REG_RING_CTRL, 0);
    else pl_wr(d, HNAP_REG_RXSEL, 0);
    return (int)(s0 & 0xFFFFu);
}

int hnap_fec_job(pl_dev *d, unsigned mcs, unsigned ctrl_kind, unsigned descr, unsigned deintlv,
                 const uint8_t *soft, unsigned nsoft, uint8_t *out, unsigned nbytes)
{
    /* C3.20: FEC_JOB und die Fenster FEC_IN/FEC_OUT entfallen mit Stufe 3 (der Dekoder des alten Empfangs ist entfernt) */
    (void)d; (void)mcs; (void)ctrl_kind; (void)descr; (void)deintlv; (void)soft; (void)nsoft; (void)out; (void)nbytes;
    return -1;
}

/* ====================================================================================== AP-51 */

/* Text an msg anhaengen (msg ist immer abgeschlossen; was nicht passt, faellt weg) */
static void __attribute__((format(printf, 3, 4))) anhaengen(char *msg, int len, const char *fmt, ...)
{
    if (!msg || len <= 0) return;
    size_t n = strlen(msg);
    if (n + 1 >= (size_t)len) return;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg + n, (size_t)len - n, fmt, ap);
    va_end(ap);
}

/* ---------------------------------------------------------------- fpga0-Gatter */
int hnap_pl_bereit(const char *wurzel)
{
    char pfad[4096], zustand[32];
    int k = snprintf(pfad, sizeof pfad, "%s/sys/class/fpga_manager/fpga0/state", wurzel ? wurzel : "");
    if (k < 0 || (size_t)k >= sizeof pfad) return -1;
    int fd = open(pfad, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, zustand, sizeof zustand - 1u);
    close(fd);
    if (n <= 0) return -1;
    if (zustand[n - 1] == '\n') n--;
    zustand[n] = '\0';
    return strcmp(zustand, "operating") == 0 ? 0 : -1;
}

/* ---------------------------------------------------------------- ADI-Kerne axi_ad9361 */
/* Satz mit Schreibwert aus TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979, in Tabellenreihenfolge (Empfangskern vor
 * Sendekern, TV2 01_PLATFORM.md:800-801). Nicht im Satz: 0x005C/0x405C (nur lesen), IQ-Korrektur 0x0414/0x0454
 * (R1: ohne Koeffizienten kaemen Nullen), DAC-Kanaele 2/3 0x4498/0x44D8 (dac_data_i1/q1 liegen auf 0:
 * board/scripts/create_bd.tcl, Abschnitt "Datenpfad zur IP (D07 §9.3)"). */
static const struct { uint32_t off, soll; } ADI_SATZ[] = {
    { 0x0040, 0x00000003u },   /* TRX_ADC_RSTN: RESETN, MMCM_RESETN (F3) */
    { 0x0044, 0x00000000u },   /* TRX_ADC_CNTRL: R1_MODE = 0 (2R2T) */
    { 0x0400, 0x00000051u },   /* TRX_ADC_CHAN0_CNTRL: ENABLE, DFMT_ENABLE, DFMT_SE, ohne IQ-Korrektur (R1) */
    { 0x0440, 0x00000051u },   /* TRX_ADC_CHAN1_CNTRL */
    { 0x0480, 0x00000051u },   /* TRX_ADC_CHAN2_CNTRL (RX2 I, wie TETRA) */
    { 0x04C0, 0x00000051u },   /* TRX_ADC_CHAN3_CNTRL (RX2 Q, wie TETRA) */
    { 0x4040, 0x00000003u },   /* TRX_DAC_RSTN (F3) */
    { 0x4048, 0x00000000u },   /* TRX_DAC_CNTRL_2: R1_MODE = 0 (2R2T) */
    { 0x404C, 0x00000003u },   /* TRX_DAC_RATECNTRL: RATE = 3 */
    { 0x4418, 0x00000002u },   /* TRX_DAC_CHAN0_DATA_SEL: Daten aus der Fabric */
    { 0x4458, 0x00000002u },   /* TRX_DAC_CHAN1_DATA_SEL */
};
#define N_ADI_SATZ ((unsigned)(sizeof ADI_SATZ / sizeof ADI_SATZ[0]))
#define ADI_DAC_SYNC   0x4044u   /* DAC-Sync, Bit 0 (ARCHITEKTUR.md:312-313, D07 O15) */
#define ADI_ADC_STATUS 0x005Cu   /* TRX_ADC_STATUS, [0] STATUS (TV2 07:1969) */
#define ADI_DAC_STATUS 0x405Cu   /* TRX_DAC_STATUS, [0] STATUS (TV2 07:1977) */

/* Messpunkte M2/M2b (docs/11:882; Koeffizienten nach R1, docs/11:186-187) */
static const uint32_t ADI_DUMP[] = {
    0x0040, 0x0044, 0x005C, 0x0400, 0x0414, 0x0440, 0x0454, 0x0480, 0x04C0,
    0x4040, 0x4044, 0x4048, 0x404C, 0x405C, 0x4418, 0x4458,
};

static uint32_t adi_map_rd(void *ctx, uint32_t off) { return ((hnap_adi *)ctx)->map[off >> 2]; }
static void adi_map_wr(void *ctx, uint32_t off, uint32_t val) { ((hnap_adi *)ctx)->map[off >> 2] = val; }

int hnap_adi_open(hnap_adi *a)
{
    const char *pfad = getenv("HNAP_MEM");      /* nur fuer Pruefungen ohne Geraet */
    a->map = NULL;
    a->fd = open((pfad && *pfad) ? pfad : "/dev/mem", O_RDWR | O_SYNC);
    if (a->fd < 0) return -1;
    void *m = mmap(NULL, HNAP_ADI_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, a->fd, (off_t)HNAP_ADI_BASE);
    if (m == MAP_FAILED) { int e = errno; close(a->fd); a->fd = -1; errno = e; return -1; }
    a->map = (volatile uint32_t *)m;
    a->rd = adi_map_rd;
    a->wr = adi_map_wr;
    a->ctx = a;
    return 0;
}

void hnap_adi_close(hnap_adi *a)
{
    if (a->map) munmap((void *)a->map, HNAP_ADI_SIZE);
    if (a->fd >= 0) close(a->fd);
    a->map = NULL;
    a->fd = -1;
}

int hnap_adi_setup(hnap_adi *a, int dac_sync, char *msg, int len)
{
    unsigned i;
    int abw = 0;
    if (msg && len > 0) msg[0] = '\0';
    /* Erst alle schreiben, dann alle lesen (tetra_hal_trx_kerne, TV2/sw/hal/tetra_hal.c:400-415) */
    for (i = 0; i < N_ADI_SATZ; i++)
        a->wr(a->ctx, ADI_SATZ[i].off, ADI_SATZ[i].soll);
    for (i = 0; i < N_ADI_SATZ; i++) {
        uint32_t ist = a->rd(a->ctx, ADI_SATZ[i].off);
        if (ist != ADI_SATZ[i].soll) {
            abw++;
            anhaengen(msg, len, "0x%08x soll 0x%08x ist 0x%08x\n", (unsigned)(HNAP_ADI_BASE + ADI_SATZ[i].off),
                      (unsigned)ADI_SATZ[i].soll, (unsigned)ist);
        }
    }
    if (abw == 0 && dac_sync) {
        a->wr(a->ctx, ADI_DAC_SYNC, 0x1u);
        anhaengen(msg, len, "0x%08x DAC-Sync geschrieben 0x00000001, gelesen 0x%08x (nur gemeldet, D07 O15)\n",
                  (unsigned)(HNAP_ADI_BASE + ADI_DAC_SYNC), (unsigned)a->rd(a->ctx, ADI_DAC_SYNC));
    }
    return abw;
}

void hnap_adi_dump(hnap_adi *a, FILE *o)
{
    for (unsigned i = 0; i < sizeof ADI_DUMP / sizeof ADI_DUMP[0]; i++)
        fprintf(o, "0x%04x = 0x%08x\n", (unsigned)ADI_DUMP[i], (unsigned)a->rd(a->ctx, ADI_DUMP[i]));
}

/* ---------------------------------------------------------------- Gesundheitsgatter (C3) */
int hnap_gesund(pl_dev *d, hnap_adi *a, uint32_t soll, uint32_t tol, uint32_t frist_ms, uint32_t raster_ms,
                char *msg, int len)
{
    unsigned runde = 0;
    for (uint64_t t = 0;; t += raster_ms) {
        char clk[256];
        int m = 0;
        runde++;
        if (hnap_check_clk(d, soll, tol, clk, (int)sizeof clk) != 0) m |= 1;
        uint32_t st = pl_rd(d, HNAP_REG_STATUS);
        if (!(st & HNAP_STATUS_LCLK_ALIVE_MASK)) m |= 2;
        uint32_t adc = a->rd(a->ctx, ADI_ADC_STATUS);
        if (!(adc & 1u)) m |= 4;
        uint32_t dac = a->rd(a->ctx, ADI_DAC_STATUS);
        if (!(dac & 1u)) m |= 8;
        if (msg && len > 0)
            snprintf(msg, (size_t)len, "Runde %u bei %llu ms (Frist %u ms, Raster %u ms): %s; STATUS 0x%08x lclk_alive %u%s; "
                     "ADI 0x005C = 0x%08x%s; ADI 0x405C = 0x%08x%s; Maske %d",
                     runde, (unsigned long long)t, (unsigned)frist_ms, (unsigned)raster_ms, clk, (unsigned)st,
                     (unsigned)(st & HNAP_STATUS_LCLK_ALIVE_MASK), (m & 2) ? " FALSCH" : "", (unsigned)adc,
                     (m & 4) ? " FALSCH (Bit 0 = 0)" : "", (unsigned)dac, (m & 8) ? " FALSCH (Bit 0 = 0)" : "", m);
        if (m == 0) return 0;
        if (raster_ms == 0 || t >= frist_ms) return m;
        pl_sleep_us(d, raster_ms * 1000u);
    }
}

/* ---------------------------------------------------------------- SLVERR-Fenster (R11) */
int hnap_fenster_gesperrt(uint32_t ctrl, uint32_t off)
{
    if (off >= HNAP_WIN_SYMTAB_OFFSET && off <= HNAP_WIN_SYMTAB_OFFSET + HNAP_WIN_SYMTAB_SIZE - 1u && (ctrl & HNAP_CTRL_RST_TX_MASK))
        return 1;
    /* C3.20: das Fenster CTX entfällt mit Stufe 3 (beantwortet die Lücke, nie SLVERR) */
    return 0;
}
