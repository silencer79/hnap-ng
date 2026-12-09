/*
 * hnap_vecdump.c - Vektor-Dump-Harness für die HNAP4PlutoSDR-C-Referenz
 *
 * Eigenständiges Programm (gehört NICHT zu den HNAP-Quellen). Es linkt gegen die
 * unveränderten HNAP-Quellen (phy_*.c, mac_*.c, platform_simulation.c, log.c,
 * ringbuf.c) und gegen libliquid (HNAP-Fork). Die Zwischenstufen werden NICHT
 * nachgerechnet, sondern mit GNU-ld "--wrap" direkt an den liquid-Aufrufen
 * abgegriffen, die der HNAP-Code selbst ausführt (fec_encode, interleaver_encode,
 * liquid_repack_bytes, scramble_data, ofdmframegen_*). Der IFFT-Eingang wird über
 * einen Struct-Spiegel von liquids ofdmframegen_s gelesen.
 *
 * Modi:
 *   tables <outdir>                      Konstanten/Tabellen (Konstellationen, S0/S1, Pilot-PN, Interleaver-Permutation)
 *   dl     <outdir> [--mcs N|mix] [--nsf N] [--seed S] [--noloop]
 *                                        BS-TX (Downlink), optional Loopback in den UE-Empfänger
 *   ul     <outdir> [--mcs N|mix] [--nsf N] [--seed S]
 *                                        UE-TX (Uplink) eines assoziierten Clients (userid 2)
 *   rach   <outdir>                      UE-TX des Association-Requests (RA-Slot, Subframe 0)
 *   loop   <outdir> [--mcs N] [--nsf N] [--seed S]
 *                                        geschlossene Schleife BS<->UE mit echtem MAC (RACH, Assoziierung,
 *                                        UL/DL-Daten), idealer Kanal; dumpt die BS-Empfangsstufen
 *
 * Dateiformat: siehe ../../docs/09_referenz_build.md, Abschnitt "Vektorformat".
 *
 * AP-H1 (Erweiterung, siehe ../../docs/abweichungen/aph1.md). Alle Erweiterungen sind Zusatz-Modi bzw.
 * Zusatz-Optionen; ohne sie ist die Ausgabe der Modi tables/dl/ul/rach/loop unverändert (238 SHA-256-Summen).
 *   inject <outdir> --in <i12.txt> [--side ue|bs] [--assign dl_assign.txt] [--expect s1_fecin_bytes.txt]
 *                   [--mcs N] [--user U] [--delay D] [--nsf N]
 *                                        I12-Datei in phy_ue_do_rx (ue) bzw. phy_bs_rx_symbol (bs) einspeisen
 *   synctest  <outdir> [--nlead N]       ofdmframesync allein: Vorlauflängen x {ideal, CFO, Pegel} + SEEK-Raster
 *   vitstress <outdir> [--nblk N]        gestörte Softbit-Blöcke -> fec_decode_soft, Vergleich mit vit_model
 *   demap     <outdir> [--npts N]        Punkte -> modem_demodulate_soft je Modulation
 * Zusatz-Optionen für dl/loop/inject:
 *   --delay D --cfo W --gain G --snr S --chseed X --chphase P   Kanal (Verzögerung in Abtastwerten, CFO in
 *                                        rad/Abtastwert, Pegel linear, AWGN mit festem Seed)
 *   --syncdump                           Zwischenwerte von ofdmframesync (q0_sync_events.txt, q1..q3)
 *   --ext                                loop: TX-Stufen beider Seiten, Kanal<->Slot in den Kopfzeilen, UE-RX-Stufen
 *   --lean                               dl: nur r0/r4/r5/s0/s1-Bytes/cfg/dl_assign/summary schreiben
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include <complex.h>
#include <sys/stat.h>
#include <malloc.h>
#include <unistd.h>
#include <liquid/liquid.h>

#include "phy/phy_config.h"
#include "phy/phy_common.h"
#include "phy/phy_bs.h"
#include "phy/phy_ue.h"
#include "mac/mac_ue.h"
#include "mac/mac_bs.h"
#include "mac/mac_common.h"
#include "mac/mac_channels.h"
#include "platform/platform_simulation.h"
#include "util/log.h"

/* AP-H1: Schalter der Erweiterungen (alle 0 = Verhalten wie vor AP-H1) */
static int g_ext = 0, g_syncdump = 0, g_lean = 0;
static char g_tag[80];                 /* Kontext des laufenden phy_map_*-Aufrufs (Kanal <-> Slot) */
static PhyCommon g_bs_c, g_ue_c;       /* für die Zuordnung der RX-Abgriffe zu Slots (nur --ext/inject) */
static unsigned g_cb_sf = 0; static int g_cb_sf_valid = 0;   /* Subframe-Zuordnung im DL-Callback bei Kanalverzögerung */

/* ------------------------------------------------------------------ */
/* Spiegel der opaken liquid-Structs (liquid-dsp/src/multichannel/src/ofdmframegen.c:43-78,
 * liquid-dsp/src/fec/src/interleaver.c:68-76). FFT_PLAN ist in beiden Build-Varianten ein Zeiger. */
struct ofdmframegen_mirror {
    unsigned int M; unsigned int cp_len; unsigned char *p;
    unsigned int taper_len; float *taper; float complex *postfix;
    unsigned int M_null, M_pilot, M_data, M_S0, M_S1;
    float g_data;
    void *ifft; float complex *X; float complex *x;
    float complex *S0, *s0, *S1, *s1;
    void *ms_pilot;
};
struct interleaver_mirror { unsigned int n, M, N, depth; };

/* ------------------------------------------------------------------ */
/* Capture-Queue für die --wrap-Abgriffe                                */
enum { C_FEC_ENC, C_INTLV_ENC, C_REPACK, C_SCRAMBLE, C_SYM_PILOT, C_SYM_NOPILOT,
       C_S0A, C_S0B, C_S1, C_FG_RESET, C_INTLV_DEC_SOFT, C_FEC_DEC_SOFT, C_UNSCRAMBLE };
typedef struct {
    int kind;
    void *obj;
    unsigned int n_in, n_out;
    uint8_t *in, *out;            /* Byte-Stufen */
    float complex xin[64], X[64], y[68];   /* Symbol-Stufen (nfft=64, cp=4 fest geprüft) */
    unsigned int a, b;            /* Zusatz (bps etc.) */
    char tag[80];                 /* AP-H1: Kontext (kind/slot/mcs/user) aus dem phy_map_*-Wrap */
    unsigned int rs_bs, rsf_bs, rs_ue, rsf_ue;   /* AP-H1: RX-Zähler beider Seiten zum Abgriffzeitpunkt */
} cap_t;
#define CAP_MAX 4096
static cap_t capq[CAP_MAX];
static int capn = 0;
static int cap_enable = 0;

static cap_t *cap_new(int kind, void *obj)
{
    if (capn >= CAP_MAX) { fprintf(stderr, "capture queue overflow\n"); exit(2); }
    cap_t *c = &capq[capn++];
    memset(c, 0, sizeof(*c));
    c->kind = kind; c->obj = obj;
    memcpy(c->tag, g_tag, sizeof c->tag);
    if (g_bs_c) { c->rs_bs = g_bs_c->rx_symbol; c->rsf_bs = g_bs_c->rx_subframe; }
    if (g_ue_c) { c->rs_ue = g_ue_c->rx_symbol; c->rsf_ue = g_ue_c->rx_subframe; }
    return c;
}
static uint8_t *dup8(const uint8_t *p, unsigned n)
{
    uint8_t *r = malloc(n ? n : 1); memcpy(r, p, n); return r;
}
static void cap_clear(void)
{
    for (int i = 0; i < capn; i++) { free(capq[i].in); free(capq[i].out); }
    capn = 0;
}

/* Registrierung der fec-Objekte -> Schema (für Länge der Softbit-Puffer) */
static struct { fec q; fec_scheme fs; } fecreg[64];
static int nfecreg = 0;
static void fec_register(fec q, fec_scheme fs) { fecreg[nfecreg].q = q; fecreg[nfecreg++].fs = fs; }
static fec_scheme fec_lookup(fec q)
{
    for (int i = 0; i < nfecreg; i++) if (fecreg[i].q == q) return fecreg[i].fs;
    fprintf(stderr, "fec object not registered\n"); exit(2);
}

/* ---- wraps -------------------------------------------------------- */
void __real_fec_encode(fec, unsigned int, unsigned char *, unsigned char *);
void __wrap_fec_encode(fec q, unsigned int n, unsigned char *dec, unsigned char *enc)
{
    __real_fec_encode(q, n, dec, enc);
    if (!cap_enable) return;
    cap_t *c = cap_new(C_FEC_ENC, q);
    c->n_in = n; c->in = dup8(dec, n);
    c->n_out = fec_get_enc_msg_length(fec_lookup(q), n); c->out = dup8(enc, c->n_out);
}
void __real_fec_decode_soft(fec, unsigned int, unsigned char *, unsigned char *);
void __wrap_fec_decode_soft(fec q, unsigned int n, unsigned char *enc, unsigned char *dec)
{
    cap_t *c = NULL;
    if (cap_enable) {
        c = cap_new(C_FEC_DEC_SOFT, q);
        c->n_in = 8 * fec_get_enc_msg_length(fec_lookup(q), n); c->in = dup8(enc, c->n_in);
    }
    __real_fec_decode_soft(q, n, enc, dec);
    if (c) { c->n_out = n; c->out = dup8(dec, n); }
}
void __real_interleaver_encode(interleaver, unsigned char *, unsigned char *);
void __wrap_interleaver_encode(interleaver q, unsigned char *dec, unsigned char *enc)
{
    __real_interleaver_encode(q, dec, enc);
    if (!cap_enable) return;
    unsigned n = ((struct interleaver_mirror *)q)->n;
    cap_t *c = cap_new(C_INTLV_ENC, q);
    c->n_in = n; c->in = dup8(dec, n); c->n_out = n; c->out = dup8(enc, n);
}
void __real_interleaver_decode_soft(interleaver, unsigned char *, unsigned char *);
void __wrap_interleaver_decode_soft(interleaver q, unsigned char *enc, unsigned char *dec)
{
    __real_interleaver_decode_soft(q, enc, dec);
    if (!cap_enable) return;
    unsigned n = 8 * ((struct interleaver_mirror *)q)->n;
    cap_t *c = cap_new(C_INTLV_DEC_SOFT, q);
    c->n_in = n; c->in = dup8(enc, n); c->n_out = n; c->out = dup8(dec, n);
}
void __real_liquid_repack_bytes(unsigned char *, unsigned int, unsigned int, unsigned char *,
                                unsigned int, unsigned int, unsigned int *);
void __wrap_liquid_repack_bytes(unsigned char *in, unsigned int ibps, unsigned int ilen,
                                unsigned char *out, unsigned int obps, unsigned int olen, unsigned int *nw)
{
    __real_liquid_repack_bytes(in, ibps, ilen, out, obps, olen, nw);
    if (!cap_enable) return;
    cap_t *c = cap_new(C_REPACK, NULL);
    c->n_in = ilen; c->in = dup8(in, ilen);
    /* *nw = ceil(ilen*ibps/obps); ein unvollständiges letztes Symbol wird mit Nullbits
     * aufgefüllt (liquid-dsp/src/utility/src/pack_bytes.c:331-338) */
    c->n_out = *nw; c->out = dup8(out, c->n_out);
    c->a = obps; c->b = olen;
}
void __real_scramble_data(unsigned char *, unsigned int);
void __wrap_scramble_data(unsigned char *x, unsigned int n)
{
    cap_t *c = NULL;
    if (cap_enable) { c = cap_new(C_SCRAMBLE, NULL); c->n_in = n; c->in = dup8(x, n); }
    __real_scramble_data(x, n);
    if (c) { c->n_out = n; c->out = dup8(x, n); }
}
void __real_unscramble_data(unsigned char *, unsigned int);
void __wrap_unscramble_data(unsigned char *x, unsigned int n)
{
    cap_t *c = NULL;
    if (cap_enable) { c = cap_new(C_UNSCRAMBLE, NULL); c->n_in = n; c->in = dup8(x, n); }
    __real_unscramble_data(x, n);
    if (c) { c->n_out = n; c->out = dup8(x, n); }
}
static void cap_sym(int kind, ofdmframegen q, float complex *x, float complex *y)
{
    struct ofdmframegen_mirror *m = (struct ofdmframegen_mirror *)q;
    cap_t *c = cap_new(kind, q);
    for (unsigned k = 0; k < 64; k++) {
        float complex v = 0;
        if (kind == C_SYM_PILOT)   { if (m->p[k] == OFDMFRAME_SCTYPE_DATA) v = x[k]; }
        else if (kind == C_SYM_NOPILOT) { if (m->p[k] != OFDMFRAME_SCTYPE_NULL) v = x[k]; }
        c->xin[k] = v;                 /* nur die Bins, die liquid wirklich liest */
        if (kind == C_SYM_PILOT || kind == C_SYM_NOPILOT) c->X[k] = m->X[k];
        else if (kind == C_S1) c->X[k] = m->S1[k] / sqrtf((float)m->M_S1);
        else                   c->X[k] = m->S0[k] / sqrtf((float)m->M_S0);
    }
    memcpy(c->y, y, sizeof(float complex) * 68);
}
void __real_ofdmframegen_writesymbol(ofdmframegen, float complex *, float complex *);
void __wrap_ofdmframegen_writesymbol(ofdmframegen q, float complex *x, float complex *y)
{
    __real_ofdmframegen_writesymbol(q, x, y);
    if (cap_enable) cap_sym(C_SYM_PILOT, q, x, y);
}
void __real_ofdmframegen_writesymbol_nopilot(ofdmframegen, float complex *, float complex *);
void __wrap_ofdmframegen_writesymbol_nopilot(ofdmframegen q, float complex *x, float complex *y)
{
    __real_ofdmframegen_writesymbol_nopilot(q, x, y);
    if (cap_enable) cap_sym(C_SYM_NOPILOT, q, x, y);
}
void __real_ofdmframegen_write_S0a(ofdmframegen, float complex *);
void __wrap_ofdmframegen_write_S0a(ofdmframegen q, float complex *y)
{ __real_ofdmframegen_write_S0a(q, y); if (cap_enable) cap_sym(C_S0A, q, NULL, y); }
void __real_ofdmframegen_write_S0b(ofdmframegen, float complex *);
void __wrap_ofdmframegen_write_S0b(ofdmframegen q, float complex *y)
{ __real_ofdmframegen_write_S0b(q, y); if (cap_enable) cap_sym(C_S0B, q, NULL, y); }
void __real_ofdmframegen_write_S1(ofdmframegen, float complex *);
void __wrap_ofdmframegen_write_S1(ofdmframegen q, float complex *y)
{ __real_ofdmframegen_write_S1(q, y); if (cap_enable) cap_sym(C_S1, q, NULL, y); }
void __real_ofdmframegen_reset(ofdmframegen);
void __wrap_ofdmframegen_reset(ofdmframegen q)
{ __real_ofdmframegen_reset(q); if (cap_enable) cap_new(C_FG_RESET, q); }

/* ------------------------------------------------------------------ */
/* Hilfen                                                              */
static uint32_t prng_state = 0x1234ABCDu;
static uint32_t prng(void)             /* xorshift32, plattformunabhängig */
{
    uint32_t x = prng_state;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return prng_state = x;
}
static char outdir[512];
static FILE *fopen_out(const char *name)
{
    char p[768];
    snprintf(p, sizeof p, "%s/%s", outdir, name);
    FILE *f = fopen(p, "w");
    if (!f) { perror(p); exit(2); }
    return f;
}
static FILE *fopen_heavy(const char *name)      /* AP-H1 --lean: große Stufen-Dateien weglassen */
{
    if (!g_lean) return fopen_out(name);
    FILE *f = fopen("/dev/null", "w");
    if (!f) { perror("/dev/null"); exit(2); }
    return f;
}
static void wr_bytes(FILE *f, const char *hdr, const uint8_t *d, unsigned n)
{
    fprintf(f, "# %s len=%u\n", hdr, n);
    for (unsigned i = 0; i < n; i++) fprintf(f, "%02x\n", d[i]);
}
static void wr_bits(FILE *f, const char *hdr, const uint8_t *d, unsigned nbytes)
{
    fprintf(f, "# %s len=%u\n", hdr, nbytes * 8);
    for (unsigned i = 0; i < nbytes; i++)
        for (int b = 7; b >= 0; b--) fprintf(f, "%d\n", (d[i] >> b) & 1);
}
static void wr_dec(FILE *f, const char *hdr, const uint8_t *d, unsigned n)
{
    fprintf(f, "# %s len=%u\n", hdr, n);
    for (unsigned i = 0; i < n; i++) fprintf(f, "%u\n", d[i]);
}
static void wr_cplx(FILE *f, const char *hdr, const float complex *d, unsigned n)
{
    fprintf(f, "# %s len=%u\n", hdr, n);
    for (unsigned i = 0; i < n; i++) fprintf(f, "%.9e %.9e\n", crealf(d[i]), cimagf(d[i]));
}
/* Skalierung exakt wie HNAP4PlutoSDR/src/platform/pluto.c:219-220; I12/Q12 = obere 12 Bit
 * (axi_ad9361_tx_channel.v:284 dma_data[15:4]) */
static void wr_i16(FILE *f, const char *hdr, const float complex *d, unsigned n)
{
    fprintf(f, "# %s len=%u\n", hdr, n);
    for (unsigned i = 0; i < n; i++) {
        int16_t vi = (int16_t)(8196.0 * creal(d[i]));
        int16_t vq = (int16_t)(8196.0 * cimag(d[i]));
        fprintf(f, "%d %d %d %d\n", vi, vq, vi >> 4, vq >> 4);
    }
}
/* unabhängige Kontrolle: naive IDFT (double), unnormiert, exp(+j2*pi*k*n/N) */
static double idft_check(const float complex *X, const float complex *y)
{
    double maxerr = 0;
    for (int n = 0; n < 64; n++) {
        double complex acc = 0;
        for (int k = 0; k < 64; k++) acc += (double complex)X[k] * cexp(I * 2.0 * M_PI * k * n / 64.0);
        double e = cabs(acc - (double complex)y[4 + n]);
        if (e > maxerr) maxerr = e;
        if (n >= 60) { e = cabs(acc - (double complex)y[n - 60]); if (e > maxerr) maxerr = e; }
    }
    return maxerr;
}

/* ================================================================== */
/* AP-H1: Kanalmodell (Verzögerung, CFO, Pegel, AWGN mit festem Seed)  */
/*   y[n] = gain * x[n - delay] * exp(j*(cfo*n + phase)) + w[n],  x[<0] = 0
 *   w[n] komplex gaußverteilt, E|w|^2 = gain^2 * 10^(-snr/10)  (Bezugsleistung 1,0 = voll belegtes
 *   OFDM-Symbol, D09 §10 Nr. 11). n zählt ab dem ersten Abtastwert des Stroms. Rechnung in double,
 *   Ergebnis float; danach 12-Bit-Quantisierung wie pluto.c mit Sättigung (quant12c).               */
#define CH_MAXDELAY 4096
typedef struct {
    int active, delay; double cfo, phase, gain, snr_db, sigma; uint32_t rng;
    unsigned long n, clip; float complex fifo[CH_MAXDELAY]; int wp;
} chan_t;
static struct { int set, delay; double cfo, phase, gain, snr_db; uint32_t seed; } chopt = { 0, 0, 0.0, 0.0, 1.0, 1e9, 0x0C0FFEE1u };
static uint32_t xs32(uint32_t *s) { uint32_t x = *s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
static double xs_uniform(uint32_t *s) { return (xs32(s) + 0.5) / 4294967296.0; }        /* (0,1) */
static void xs_gauss2(uint32_t *s, double *a, double *b)                                /* Box-Muller */
{
    double u1 = xs_uniform(s), u2 = xs_uniform(s), r = sqrt(-2.0 * log(u1));
    *a = r * cos(2.0 * M_PI * u2); *b = r * sin(2.0 * M_PI * u2);
}
static void chan_init(chan_t *c, uint32_t seed_off)
{
    memset(c, 0, sizeof *c);
    c->active = chopt.set; c->delay = chopt.delay; c->cfo = chopt.cfo; c->phase = chopt.phase;
    c->gain = chopt.gain; c->snr_db = chopt.snr_db;
    c->sigma = (chopt.snr_db < 200.0) ? chopt.gain * sqrt(0.5 * pow(10.0, -chopt.snr_db / 10.0)) : 0.0;
    c->rng = chopt.seed + seed_off; if (c->rng == 0) c->rng = 1;
}
static void chan_apply(chan_t *c, const float complex *in, float complex *out, int n)
{
    for (int i = 0; i < n; i++) {
        double complex x;
        if (c->delay > 0) { x = c->fifo[c->wp]; c->fifo[c->wp] = in[i]; c->wp = (c->wp + 1) % c->delay; }
        else x = in[i];
        double ph = c->cfo * (double)c->n + c->phase;
        double complex y = c->gain * x * (cos(ph) + I * sin(ph));
        if (c->sigma > 0) { double a, b; xs_gauss2(&c->rng, &a, &b); y += c->sigma * (a + I * b); }
        out[i] = (float complex)y; c->n++;
    }
}
/* wie quant12()/pluto.c:219-220, aber mit Sättigung auf int16 statt Überlauf des Casts */
static void quant12c(const float complex *in, float complex *out, FILE *f, const char *hdr, unsigned long *clip)
{
    if (f) fprintf(f, "# %s len=68\n", hdr);
    for (int i = 0; i < 68; i++) {
        double a = 8196.0 * creal(in[i]), b = 8196.0 * cimag(in[i]);
        if (!(a > -32769.0)) { a = -32768.0; (*clip)++; } else if (!(a < 32768.0)) { a = 32767.0; (*clip)++; }
        if (!(b > -32769.0)) { b = -32768.0; (*clip)++; } else if (!(b < 32768.0)) { b = 32767.0; (*clip)++; }
        int vi = ((int16_t)a) >> 4, vq = ((int16_t)b) >> 4;
        out[i] = vi / 2048.0 + _Complex_I * (vq / 2048.0);
        if (f) fprintf(f, "%d %d\n", vi, vq);
    }
}
static void chan_write_cfg(char *buf, size_t n)
{
    if (!chopt.set) { buf[0] = 0; return; }
    snprintf(buf, n, "channel_delay %d\nchannel_cfo %.9e\nchannel_phase %.9e\nchannel_gain %.9e\nchannel_snr_db %.6f\nchannel_seed 0x%08x\n",
             chopt.delay, chopt.cfo, chopt.phase, chopt.gain, chopt.snr_db, chopt.seed);
}

/* ================================================================== */
/* AP-H1: Kontext-Wraps (Kanal <-> Slot)                               */
int __real_phy_map_dlslot(PhyBS, LogicalChannel, uint, uint8_t, uint, uint);
int __wrap_phy_map_dlslot(PhyBS phy, LogicalChannel chan, uint subframe, uint8_t slot_nr, uint userid, uint mcs)
{
    snprintf(g_tag, sizeof g_tag, "kind=dlslot slot=%u mcs=%u user=%u tsf=%u", slot_nr, mcs, userid, subframe);
    int r = __real_phy_map_dlslot(phy, chan, subframe, slot_nr, userid, mcs);
    g_tag[0] = 0; return r;
}
void __real_phy_map_dlctrl(PhyBS, uint);
void __wrap_phy_map_dlctrl(PhyBS phy, uint subframe)
{
    snprintf(g_tag, sizeof g_tag, "kind=dlctrl tsf=%u", subframe);
    __real_phy_map_dlctrl(phy, subframe);
    g_tag[0] = 0;
}
int __real_phy_map_ulslot(PhyUE, LogicalChannel, uint, uint8_t, uint);
int __wrap_phy_map_ulslot(PhyUE phy, LogicalChannel chan, uint subframe, uint8_t slot_nr, uint mcs)
{
    snprintf(g_tag, sizeof g_tag, "kind=ulslot slot=%u mcs=%u tsf=%u", slot_nr, mcs, subframe);
    int r = __real_phy_map_ulslot(phy, chan, subframe, slot_nr, mcs);
    g_tag[0] = 0; return r;
}
int __real_phy_map_ulctrl(PhyUE, LogicalChannel, uint, uint8_t);
int __wrap_phy_map_ulctrl(PhyUE phy, LogicalChannel chan, uint subframe, uint8_t slot_nr)
{
    snprintf(g_tag, sizeof g_tag, "kind=ulctrl slot=%u mcs=0 tsf=%u", slot_nr, subframe);
    int r = __real_phy_map_ulctrl(phy, chan, subframe, slot_nr);
    g_tag[0] = 0; return r;
}

/* ================================================================== */
/* AP-H1: Dump der ofdmframesync-Zwischenwerte über Struct-Spiegel     */
/* Spiegel von liquid-dsp/src/multichannel/src/ofdmframesync.c:44-131 (DEBUG_OFDMFRAMESYNC 0,
 * OFDMFRAMESYNC_ENABLE_SQUELCH 0) und liquid-dsp/src/nco/src/nco.c:38-47. Wird beim Anlegen geprüft. */
struct ofdmframesync_mirror {
    unsigned int M, M2, cp_len; unsigned char *p;
    unsigned int M_null, M_pilot, M_data, M_S0, M_S1;
    float g_data, g_S0, g_S1;
    void *fft; float complex *X, *x; windowcf input_buffer;
    float complex *S0, *s0, *S1, *s1;
    float g0; float complex *G0a, *G0b, *G1, *G, *B, *R;
    int state;
    nco_crcf nco_rx; msequence ms_pilot;
    float phi_prime, p1_prime, g_prime, g1_prime;
    unsigned int first_pilots_received, last_pilot;
    unsigned int timer, num_symbols, backoff;
    float complex s_hat_0, s_hat_1;
    float plcp_detect_thresh, plcp_sync_thresh;
    ofdmframesync_callback callback; void *userdata;
};
struct nco_mirror { int type; float sintab[1024]; uint32_t theta, d_theta; float alpha, beta; };
enum { FS_SEEK = 0, FS_S0A, FS_S0B, FS_S1, FS_RX };

typedef struct { ofdmframesync fs; ofdmframesync_callback cb; void *ud; int id, used; unsigned acq; } fsreg_t;
#define FSREG_MAX 64
static fsreg_t fsreg[FSREG_MAX];
static int fsreg_n = 0;
static FILE *f_sd_ev, *f_sd_x, *f_sd_g, *f_sd_r;
static const float complex *g_feed_ptr = NULL; static long g_feed_abs = 0; static unsigned g_feed_len = 0;
static long g_sd_abs = -1; static int g_sd_pilot = -1;
static const char *(*g_sd_role)(ofdmframesync) = NULL;
static char g_sd_rolebuf[32];

static void sd_open(void)
{
    if (!g_syncdump) return;
    f_sd_ev = fopen_out("q0_sync_events.txt");
    f_sd_x = fopen_out("q1_sync_s1fft.txt"); f_sd_g = fopen_out("q2_sync_G.txt"); f_sd_r = fopen_out("q3_sync_R.txt");
    fprintf(f_sd_ev, "# ofdmframesync-Zwischenwerte (Struct-Spiegel). abs = Index des Abtastwerts im Eingangsstrom des Empfaengers\n"
                     "# (nach dessen Einschieben ausgewertet); fs = Objektnummer; role = ue|rach|user<N>|run<N>.\n"
                     "# ev=seek|detect|s0a|s0b|s1|sym|reset|reset_soft|set_cfo. Felder siehe docs/abweichungen/aph1.md.\n");
}
static void sd_close(void)
{
    if (!g_syncdump || !f_sd_ev) return;
    fclose(f_sd_ev); fclose(f_sd_x); fclose(f_sd_g); fclose(f_sd_r); f_sd_ev = NULL;
}
static void sd_feed(const float complex *p, long abs0, unsigned len) { g_feed_ptr = p; g_feed_abs = abs0; g_feed_len = len; }
static long sd_absidx(const float complex *p)
{
    if (!g_feed_ptr || p < g_feed_ptr || p >= g_feed_ptr + g_feed_len) return -1;
    return g_feed_abs + (long)(p - g_feed_ptr);
}
static fsreg_t *sd_find(ofdmframesync q)
{
    for (int i = 0; i < fsreg_n; i++) if (fsreg[i].used && fsreg[i].fs == q) return &fsreg[i];
    fprintf(stderr, "syncdump: unbekanntes ofdmframesync-Objekt\n"); exit(2);
}
static const char *sd_role(ofdmframesync q) { const char *r = g_sd_role ? g_sd_role(q) : NULL; return r ? r : "fs"; }
static uint32_t sd_dtheta(struct ofdmframesync_mirror *m) { return ((struct nco_mirror *)m->nco_rx)->d_theta; }
static void sd_hdr(fsreg_t *e, const char *ev)
{
    fprintf(f_sd_ev, "abs=%ld fs=%d role=%s ev=%s", g_sd_abs, e->id, sd_role(e->fs), ev);
}
/* Trampolin: wird von liquid nach rxsymbol()/rxsymbol_nopilot() gerufen, vor dem HNAP-Callback */
static int sd_trampoline(float complex *X, unsigned char *p, unsigned int M, void *ud)
{
    fsreg_t *e = (fsreg_t *)ud;
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)e->fs;
    if (f_sd_ev) {
        sd_hdr(e, "sym");
        fprintf(f_sd_ev, " pilot=%d nsym=%u p0=%.9e p1=%.9e gain=%.9e gain1=%.9e dtheta=0x%08x cfo=%.9e last_pilot=%u\n",
                g_sd_pilot, m->num_symbols, m->phi_prime, m->p1_prime, m->g_prime, m->g1_prime,
                sd_dtheta(m), ofdmframesync_get_cfo(e->fs), m->last_pilot);
    }
    return e->cb ? e->cb(X, p, M, e->ud) : 0;
}
ofdmframesync __real_ofdmframesync_create(unsigned int, unsigned int, unsigned int, unsigned char *, ofdmframesync_callback, void *);
ofdmframesync __wrap_ofdmframesync_create(unsigned int M, unsigned int cp, unsigned int taper, unsigned char *p,
                                          ofdmframesync_callback cb, void *ud)
{
    if (!g_syncdump) return __real_ofdmframesync_create(M, cp, taper, p, cb, ud);
    static int next_id = 0;
    fsreg_t *e = NULL;
    for (int i = 0; i < fsreg_n; i++) if (!fsreg[i].used) { e = &fsreg[i]; break; }
    if (!e) {
        if (fsreg_n >= FSREG_MAX) { fprintf(stderr, "syncdump: zu viele ofdmframesync-Objekte\n"); exit(2); }
        e = &fsreg[fsreg_n++];
    }
    e->cb = cb; e->ud = ud; e->id = next_id++; e->used = 1; e->acq = 0;
    e->fs = __real_ofdmframesync_create(M, cp, taper, p, sd_trampoline, e);
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)e->fs;
    struct nco_mirror *nc = (struct nco_mirror *)m->nco_rx;
    if (m->M != 64 || m->M2 != 32 || m->cp_len != 4 || memcmp(m->p, p, 64) != 0 || m->M_pilot != 8 || m->M_data != 32 || m->M_null != 24 ||
        m->state != FS_SEEK || m->timer != 0 || m->backoff != 0 || m->plcp_detect_thresh != 0.35f || m->plcp_sync_thresh != 0.30f ||
        m->callback != sd_trampoline || m->userdata != (void *)e || nc->type != LIQUID_NCO || nc->d_theta != 0 ||
        fabsf(nc->sintab[256] - 1.0f) > 1e-6f || m->g_prime != 1.0f) {
        fprintf(stderr, "syncdump: Struct-Spiegel passt nicht zu libliquid (ofdmframesync_s / nco_crcf_s): M=%u M2=%u cp=%u Mp=%u Md=%u Mn=%u st=%d timer=%u bo=%u th=%g/%g cb=%d ud=%d nco=%d dth=%u sin=%g gp=%g\n",
                m->M, m->M2, m->cp_len, m->M_pilot, m->M_data, m->M_null, m->state, m->timer, m->backoff, m->plcp_detect_thresh, m->plcp_sync_thresh,
                m->callback == sd_trampoline, m->userdata == (void *)e, nc->type, nc->d_theta, nc->sintab[256], m->g_prime); exit(2);
    }
    return e->fs;
}
void __real_ofdmframesync_set_cb(ofdmframesync, ofdmframesync_callback, void *);
void __wrap_ofdmframesync_set_cb(ofdmframesync q, ofdmframesync_callback cb, void *ud)
{
    if (!g_syncdump) { __real_ofdmframesync_set_cb(q, cb, ud); return; }
    fsreg_t *e = sd_find(q); e->cb = cb; e->ud = ud;     /* Trampolin bleibt eingehängt */
}
void __real_ofdmframesync_destroy(ofdmframesync);
void __wrap_ofdmframesync_destroy(ofdmframesync q)
{
    if (g_syncdump) sd_find(q)->used = 0;
    __real_ofdmframesync_destroy(q);
}
void __real_ofdmframesync_reset(ofdmframesync);
void __wrap_ofdmframesync_reset(ofdmframesync q)
{
    if (g_syncdump && f_sd_ev) {
        fsreg_t *e = sd_find(q); struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)q;
        sd_hdr(e, "reset"); fprintf(f_sd_ev, " dtheta=0x%08x cfo=%.9e g0=%.9e\n", sd_dtheta(m), ofdmframesync_get_cfo(q), m->g0);
    }
    __real_ofdmframesync_reset(q);
}
void __real_ofdmframesync_reset_soft(ofdmframesync);
void __wrap_ofdmframesync_reset_soft(ofdmframesync q)
{
    if (g_syncdump && f_sd_ev) { sd_hdr(sd_find(q), "reset_soft"); fprintf(f_sd_ev, "\n"); }
    __real_ofdmframesync_reset_soft(q);
}
void __real_ofdmframesync_set_cfo(ofdmframesync, float);
void __wrap_ofdmframesync_set_cfo(ofdmframesync q, float cfo)
{
    __real_ofdmframesync_set_cfo(q, cfo);
    if (g_syncdump && f_sd_ev) {
        sd_hdr(sd_find(q), "set_cfo");
        fprintf(f_sd_ev, " val=%.9e dtheta=0x%08x\n", cfo, sd_dtheta((struct ofdmframesync_mirror *)q));
    }
}
typedef struct { int state; unsigned timer, num_symbols; } sd_pre_t;
static void sd_pre(ofdmframesync q, sd_pre_t *pre)
{
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)q;
    pre->state = m->state; pre->timer = m->timer; pre->num_symbols = m->num_symbols;
}
static void sd_wr64(FILE *f, fsreg_t *e, const float complex *d, int zero_null)
{
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)e->fs;
    fprintf(f, "# abs=%ld fs=%d role=%s acq=%u len=64\n", g_sd_abs, e->id, sd_role(e->fs), e->acq);
    for (int k = 0; k < 64; k++) {
        float complex v = (zero_null && m->p[k] == OFDMFRAME_SCTYPE_NULL) ? 0 : d[k];
        fprintf(f, "%.9e %.9e\n", crealf(v), cimagf(v));
    }
}
/* nach dem Einschieben eines Abtastwerts: Zustandsübergang auswerten und protokollieren.
 * "nachgerechnet" = im Harness mit derselben Formel in float aus den Struct-Feldern bestimmt
 * (die lokalen Variablen von liquid sind nicht abgreifbar); Entscheidungen stammen aus dem Zustand. */
static void sd_post(fsreg_t *e, const sd_pre_t *pre)
{
    ofdmframesync q = e->fs;
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)q;
    float complex *rc;
    if (!f_sd_ev) return;
    switch (pre->state) {
    case FS_SEEK:
        if (m->state == FS_S0A || pre->timer + 1 >= m->M) {      /* Auswertung im 64er-Raster */
            windowcf_read(m->input_buffer, &rc);
            float E = 0.0f;
            for (unsigned i = m->cp_len; i < m->M + m->cp_len; i++) E += crealf(rc[i]) * crealf(rc[i]) + cimagf(rc[i]) * cimagf(rc[i]);
            float complex s = 0.0f;
            for (unsigned i = 0; i < m->M; i += 2) s += m->G0a[(i + 2) % m->M] * conjf(m->G0a[i]);
            s /= m->M_S0; s *= m->g0;
            float tau = cargf(s) * (float)(m->M2) / (2 * M_PI);
            sd_hdr(e, m->state == FS_S0A ? "detect" : "seek");
            fprintf(f_sd_ev, " E=%.9e g0=%.9e s_hat=%.9e,%.9e s_abs=%.9e tau_hat=%.9e", E, m->g0, crealf(s), cimagf(s), cabsf(s), tau);
            if (m->state == FS_S0A) fprintf(f_sd_ev, " dt=%d timer=%u", (int)roundf(tau), m->timer);
            fprintf(f_sd_ev, "\n");
        }
        break;
    case FS_S0A:
        if (m->state == FS_S0B) {
            sd_hdr(e, "s0a");
            fprintf(f_sd_ev, " s_hat_0=%.9e,%.9e\n", crealf(m->s_hat_0), cimagf(m->s_hat_0));
        }
        break;
    case FS_S0B:
        if (m->state == FS_S1) {
            windowcf_read(m->input_buffer, &rc);
            float tau_prime = cargf(m->s_hat_0 + m->s_hat_1) * (float)(m->M2) / (2 * M_PI);
            float complex t0 = 0.0f;
            for (unsigned i = 0; i < m->M2; i++) t0 += conjf(rc[i]) * m->s0[i] * rc[i + m->M2] * conjf(m->s0[i + m->M2]);
            float nu_hat = cargf(t0) / (float)(m->M2);
            sd_hdr(e, "s0b");
            fprintf(f_sd_ev, " s_hat_1=%.9e,%.9e tau=%.9e dtau=%d timer=%u t0=%.9e,%.9e nu_hat=%.9e dtheta=0x%08x cfo=%.9e\n",
                    crealf(m->s_hat_1), cimagf(m->s_hat_1), tau_prime, (int)roundf(tau_prime), m->timer,
                    crealf(t0), cimagf(t0), nu_hat, sd_dtheta(m), ofdmframesync_get_cfo(q));
        }
        break;
    case FS_S1:
        if (pre->timer == 1) {                                   /* S1-Versuch */
            int acq = (m->state == FS_RX);
            float gain = sqrtf(m->M_S1) / (float)(m->M);
            float complex Gr[64], g_hat = 0.0f;
            for (unsigned i = 0; i < 64; i++) Gr[i] = (m->p[i] != OFDMFRAME_SCTYPE_NULL) ? m->X[i] * conjf(m->S1[i]) * gain : 0.0f;
            for (unsigned i = 0; i < 64; i++) g_hat += Gr[(i + 1) % 64] * conjf(Gr[i]);
            g_hat /= m->M_S1; g_hat *= m->g0;
            sd_hdr(e, "s1");
            fprintf(f_sd_ev, " try=%u acq=%d g_hat=%.9e,%.9e g_abs=%.9e g_arg=%.9e g0=%.9e reset=%d",
                    pre->num_symbols + 1, acq, crealf(g_hat), cimagf(g_hat), cabsf(g_hat), cargf(g_hat), m->g0,
                    (!acq && m->state == FS_SEEK));
            if (acq) {
                fprintf(f_sd_ev, " acqno=%u dtheta=0x%08x", e->acq, sd_dtheta(m));
                sd_wr64(f_sd_x, e, m->X, 0);          /* rohe S1-FFT (unnormiert) */
                sd_wr64(f_sd_g, e, m->G, 0);          /* G nach Skalierung und Polynom-Glättung */
                sd_wr64(f_sd_r, e, m->R, 1);          /* R = 1/G; NULL-Träger (in C inf/NaN) als 0 */
                e->acq++;
            }
            fprintf(f_sd_ev, "\n");
        }
        break;
    default: break;
    }
}
static void sd_exec(ofdmframesync q, float complex *x, unsigned n, int pilot,
                    void (*real)(ofdmframesync, float complex *, unsigned int))
{
    fsreg_t *e = sd_find(q); sd_pre_t pre;
    for (unsigned i = 0; i < n; i++) {
        sd_pre(q, &pre); g_sd_abs = sd_absidx(x + i); g_sd_pilot = pilot;
        real(q, x + i, 1);
        sd_post(e, &pre);
    }
    g_sd_pilot = -1;
}
void __real_ofdmframesync_execute(ofdmframesync, float complex *, unsigned int);
void __wrap_ofdmframesync_execute(ofdmframesync q, float complex *x, unsigned int n)
{
    if (!g_syncdump) { __real_ofdmframesync_execute(q, x, n); return; }
    sd_exec(q, x, n, 1, __real_ofdmframesync_execute);
}
void __real_ofdmframesync_execute_nopilot(ofdmframesync, float complex *, unsigned int);
void __wrap_ofdmframesync_execute_nopilot(ofdmframesync q, float complex *x, unsigned int n)
{
    if (!g_syncdump) { __real_ofdmframesync_execute_nopilot(q, x, n); return; }
    sd_exec(q, x, n, 0, __real_ofdmframesync_execute_nopilot);
}
/* find_data_start abtastwertweise nachgebildet (ofdmframesync.c:411-461): identisches Verhalten inkl. des
 * doppelt eingeschobenen Abtastwerts nach der Akquisition (D04 §4.8). */
int __real_ofdmframesync_find_data_start(ofdmframesync, float complex *, unsigned int);
int __wrap_ofdmframesync_find_data_start(ofdmframesync q, float complex *x, unsigned int n)
{
    if (!g_syncdump) return __real_ofdmframesync_find_data_start(q, x, n);
    struct ofdmframesync_mirror *m = (struct ofdmframesync_mirror *)q;
    fsreg_t *e = sd_find(q); sd_pre_t pre;
    for (unsigned i = 0; i < n; i++) {
        if (m->state == FS_RX) {
            int r = __real_ofdmframesync_find_data_start(q, x + i, 1);   /* mischt + schiebt x[i], liefert 0 */
            if (r != 0) { fprintf(stderr, "syncdump: find_data_start-Nachbildung inkonsistent\n"); exit(2); }
            return (int)i;
        }
        sd_pre(q, &pre); g_sd_abs = sd_absidx(x + i);
        __real_ofdmframesync_find_data_start(q, x + i, 1);
        sd_post(e, &pre);
    }
    return (m->state == FS_RX) ? (int)n : -1;
}

/* Stufen-Dateien */
static FILE *f_pre, *f_mac, *f_macb, *f_fec, *f_fecb, *f_il, *f_ilb, *f_sym;
static FILE *f_map, *f_X, *f_t, *f_ti, *f_alloc;
static FILE *f_rxf, *f_llr, *f_dei, *f_dec, *f_rxres;
static double g_idft_maxerr = 0;
static double g_peak = 0, g_pwr = 0; static unsigned long g_pwr_n = 0;
static unsigned long g_clip = 0;

static void open_tx_files(void)
{
    f_pre  = fopen_out("s0_prescramble_bytes.txt");
    f_mac  = fopen_out("s1_fecin_bytes.txt");
    f_macb = fopen_heavy("s1_fecin_bits.txt");
    f_fec  = fopen_heavy("s2_fecout_bytes.txt");
    f_fecb = fopen_heavy("s2_fecout_bits.txt");
    f_il   = fopen_heavy("s3_intlv_bytes.txt");
    f_ilb  = fopen_heavy("s3_intlv_bits.txt");
    f_sym  = fopen_heavy("s4_modsym.txt");
    f_map  = fopen_heavy("s5_map_freq.txt");
    f_X    = fopen_heavy("s6_ifft_in.txt");
    f_t    = fopen_heavy("s7_time_f.txt");
    f_ti   = fopen_heavy("s7_time_i16.txt");
}
static void close_tx_files(void)
{
    fclose(f_pre); fclose(f_mac); fclose(f_macb); fclose(f_fec); fclose(f_fecb);
    fclose(f_il); fclose(f_ilb); fclose(f_sym); fclose(f_map); fclose(f_X); fclose(f_t); fclose(f_ti);
}

/* schreibt die Byte-Stufen eines Kanal-Abgriffs (fec_encode [+interleaver] + repack) */
static void flush_chan_caps(const char *ctx)
{
    char h[256];
    for (int i = 0; i < capn; i++) {
        cap_t *c = &capq[i];
        switch (c->kind) {
        case C_SCRAMBLE:
            snprintf(h, sizeof h, "%s stage=prescramble", ctx); wr_bytes(f_pre, h, c->in, c->n_in); break;
        case C_FEC_ENC:
            snprintf(h, sizeof h, "%s stage=fec_in", ctx);
            wr_bytes(f_mac, h, c->in, c->n_in); wr_bits(f_macb, h, c->in, c->n_in);
            snprintf(h, sizeof h, "%s stage=fec_out", ctx);
            wr_bytes(f_fec, h, c->out, c->n_out); wr_bits(f_fecb, h, c->out, c->n_out);
            break;
        case C_INTLV_ENC:
            snprintf(h, sizeof h, "%s stage=intlv_out", ctx);
            wr_bytes(f_il, h, c->out, c->n_out); wr_bits(f_ilb, h, c->out, c->n_out);
            break;
        case C_REPACK:
            snprintf(h, sizeof h, "%s stage=modsym bps=%u", ctx, c->a);
            wr_dec(f_sym, h, c->out, c->n_out);
            break;
        default: break;
        }
    }
    cap_clear();
}
static const char *symkind(int k)
{
    switch (k) {
    case C_SYM_PILOT: return "pilot"; case C_SYM_NOPILOT: return "nopilot";
    case C_S0A: return "S0a"; case C_S0B: return "S0b"; case C_S1: return "S1";
    } return "?";
}
/* schreibt die Symbol-Stufen; Rückgabe: 1 falls ein Symbol erzeugt wurde */
static int flush_sym_caps(const char *ctx, const float complex *tbuf, int written)
{
    char h[256]; int got = 0, reset = 0;
    for (int i = 0; i < capn; i++) if (capq[i].kind == C_FG_RESET) reset = 1;
    for (int i = 0; i < capn; i++) {
        cap_t *c = &capq[i];
        if (c->kind < C_SYM_PILOT || c->kind > C_S1) continue;
        snprintf(h, sizeof h, "%s type=%s pn_reset=%d", ctx, symkind(c->kind), reset);
        wr_cplx(f_map, h, c->xin, 64);
        wr_cplx(f_X, h, c->X, 64);
        wr_cplx(f_t, h, c->y, 68);
        wr_i16(f_ti, h, c->y, 68);
        if (c->kind == C_SYM_PILOT || c->kind == C_SYM_NOPILOT) {
            double e = idft_check(c->X, c->y); if (e > g_idft_maxerr) g_idft_maxerr = e;
        }
        for (int n = 0; n < 68; n++) {
            double a = fabs(creal(c->y[n])), b = fabs(cimag(c->y[n]));
            if (a > g_peak) g_peak = a;
            if (b > g_peak) g_peak = b;
            if (a >= 32767.0 / 8196.0 || b >= 32767.0 / 8196.0) g_clip++;
            g_pwr += a * a + b * b; g_pwr_n++;
        }
        got = 1;
    }
    if (!got) {
        float complex z[68]; memset(z, 0, sizeof z);
        float complex zz[64]; memset(zz, 0, sizeof zz);
        /* written==1: HNAP hat Nullen geschrieben (memset); written==0: Puffer NICHT beschrieben
         * (phy_ue.c:519-521, 532-533 -> es bleibt der alte Pufferinhalt stehen!) */
        snprintf(h, sizeof h, "%s type=%s pn_reset=%d", ctx, written ? "zero" : "unwritten", reset);
        wr_cplx(f_map, h, zz, 64); wr_cplx(f_X, h, zz, 64);
        wr_cplx(f_t, h, written ? tbuf : z, 68); wr_i16(f_ti, h, written ? tbuf : z, 68);
    }
    cap_clear();
    return got;
}

static void must_cfg(void)
{
    if (nfft != 64 || cp_len != 4) { fprintf(stderr, "harness erwartet nfft=64 cp_len=4\n"); exit(2); }
}
static void register_common(PhyCommon c)
{
    fec_register(c->fec_ctrl, LIQUID_FEC_CONV_V27);
    for (int m = 0; m < NUM_MCS_SCHEMES; m++) fec_register(c->mcs_fec[m], c->mcs_fec_scheme[m]);
}
static const char *fecname(fec_scheme s) { return s == LIQUID_FEC_CONV_V27 ? "V27(r=1/2)" : "V27P34(r=3/4)"; }

static void write_cfg(PhyCommon c, ofdmframegen fg, const char *mode, const char *extra)
{
    struct ofdmframegen_mirror *m = (struct ofdmframegen_mirror *)fg;
    FILE *f = fopen_out("cfg.txt");
    fprintf(f, "mode %s\n%s", mode, extra);
    fprintf(f, "nfft %d\ncp_len %d\nsamplerate %d\n", nfft, cp_len, samplerate);
    fprintf(f, "num_data_sc %d\nnum_pilot_sc %d\npilot_symbols_per_slot %d\n", num_data_sc, num_pilot_sc, pilot_symbols_per_slot);
    fprintf(f, "SUBFRAME_LEN %d\nFRAME_LEN %d\nSLOT_LEN %d\nNUM_SLOT %d\nDLCTRL_LEN %d\nSYNC_SYMBOLS %d\nDL_UL_SHIFT %d\n",
            SUBFRAME_LEN, FRAME_LEN, SLOT_LEN, NUM_SLOT, DLCTRL_LEN, SYNC_SYMBOLS, DL_UL_SHIFT);
    fprintf(f, "g_data %.9e\nM_null %u\nM_pilot %u\nM_data %u\nM_S0 %u\nM_S1 %u\ntaper_len %u\n",
            m->g_data, m->M_null, m->M_pilot, m->M_data, m->M_S0, m->M_S1, m->taper_len);
    fprintf(f, "subcarrier_alloc");
    for (int i = 0; i < nfft; i++) fprintf(f, " %d", c->pilot_sc[i]);
    fprintf(f, "\npilot_symbols_tx");
    for (int i = 0; i < SUBFRAME_LEN; i++) fprintf(f, " %d", c->pilot_symbols_tx[i]);
    fprintf(f, "\npilot_symbols_rx");
    for (int i = 0; i < SUBFRAME_LEN; i++) fprintf(f, " %d", c->pilot_symbols_rx[i]);
    fprintf(f, "\nulctrl_tbs_bits %d\n", get_ulctrl_slot_size(c));
    fprintf(f, "# mcs bps fec tbs_bytes enc_bytes intlv_n intlv_M intlv_N intlv_depth nsym_needed\n");
    for (int i = 0; i < NUM_MCS_SCHEMES; i++) {
        unsigned tb = get_tbs_size(c, i) / 8;
        unsigned en = fec_get_enc_msg_length(c->mcs_fec_scheme[i], tb);
        unsigned bps = modem_get_bps(c->mcs_modem[i]);
        struct interleaver_mirror *il = (struct interleaver_mirror *)c->mcs_interlvr[i];
        fprintf(f, "mcs %d %u %s %u %u %u %u %u %u %u\n", i, bps, fecname(c->mcs_fec_scheme[i]), tb, en,
                il->n, il->M, il->N, il->depth, (unsigned)ceil(en * 8.0 / bps));
    }
    fclose(f);
}

/* ================================================================== */
/* tables                                                              */
static int do_tables(void)
{
    char n[64];
    PhyBS bs = phy_bs_init();
    PhyCommon c = bs->common;
    struct ofdmframegen_mirror *m = (struct ofdmframegen_mirror *)bs->fg;
    write_cfg(c, bs->fg, "tables", "");
    /* Konstellationen */
    const char *names[4] = { "qpsk", "qam16", "qam64", "qam256" }; int mcsidx[4] = { 0, 2, 4, 6 };
    for (int t = 0; t < 4; t++) {
        modem md = c->mcs_modem[mcsidx[t]]; unsigned bps = modem_get_bps(md);
        snprintf(n, sizeof n, "const_%s.txt", names[t]); FILE *f = fopen_out(n);
        fprintf(f, "# Konstellation %s bps=%u: Zeile i = modem_modulate(symbol i) als 're im'\n", names[t], bps);
        for (unsigned s = 0; s < (1u << bps); s++) {
            float complex y; modem_modulate(md, s, &y);
            fprintf(f, "%.9e %.9e\n", crealf(y), cimagf(y));
        }
        fclose(f);
    }
    /* Präambeln */
    FILE *f = fopen_out("S0_freq.txt"); wr_cplx(f, "S0[k] k=0..63 (FFT-Reihenfolge, k=0 DC), unskaliert", m->S0, 64); fclose(f);
    f = fopen_out("S1_freq.txt"); wr_cplx(f, "S1[k] k=0..63 (FFT-Reihenfolge), unskaliert", m->S1, 64); fclose(f);
    f = fopen_out("s0_time.txt"); wr_cplx(f, "s0[n] = ifft(S0)/sqrt(M_S0), n=0..63", m->s0, 64); fclose(f);
    f = fopen_out("s1_time.txt"); wr_cplx(f, "s1[n] = ifft(S1)/sqrt(M_S1), n=0..63", m->s1, 64); fclose(f);
    /* Pilot-PN */
    msequence ms = msequence_create_default(8);
    f = fopen_out("pilot_pn.txt");
    fprintf(f, "# msequence_create_default(8): 510 Bits ab Reset (Periode 255); Pilotwert = bit ? +g_data : -g_data\n");
    for (int i = 0; i < 510; i++) fprintf(f, "%u\n", msequence_advance(ms));
    fclose(f); msequence_destroy(ms);
    /* Reihenfolge, in der writesymbol die PN-Bits auf die Pilot-Bins verteilt (i=0..63, k=(i+32)%64) */
    f = fopen_out("pilot_bin_order.txt");
    fprintf(f, "# Pilot-Bins k in der Reihenfolge, in der ofdmframegen_writesymbol PN-Bits verbraucht\n");
    for (int i = 0; i < 64; i++) { int k = (i + 32) % 64; if (c->pilot_sc[k] == OFDMFRAME_SCTYPE_PILOT) fprintf(f, "%d\n", k); }
    fclose(f);
    /* Reihenfolge der Datenträger je Symboltyp (phy_mod: i=0..63 aufsteigend) */
    f = fopen_out("data_bin_order.txt");
    fprintf(f, "# Spalte1: Bin k (aufsteigend, phy_mod), Spalte2: 1 = in Pilot-Symbol belegt (nur DATA), Spalte3: 1 = in Nicht-Pilot-Symbol belegt (DATA+PILOT)\n");
    for (int k = 0; k < 64; k++) if (c->pilot_sc[k] != OFDMFRAME_SCTYPE_NULL)
        fprintf(f, "%d %d 1\n", k, c->pilot_sc[k] == OFDMFRAME_SCTYPE_DATA);
    fclose(f);
    /* Interleaver-Bitpermutation je MCS */
    for (int i = 0; i < NUM_MCS_SCHEMES; i++) {
        unsigned nb = ((struct interleaver_mirror *)c->mcs_interlvr[i])->n;
        uint8_t *a = calloc(nb, 1), *b = calloc(nb, 1);
        snprintf(n, sizeof n, "intlv_perm_mcs%d.txt", i); f = fopen_out(n);
        fprintf(f, "# Interleaver MCS %d, n=%u Bytes: Zeile i (Eingangsbit i, MSB-first) -> Ausgangsbit-Index\n", i, nb);
        for (unsigned bit = 0; bit < 8 * nb; bit++) {
            memset(a, 0, nb); a[bit / 8] = 0x80 >> (bit % 8);
            interleaver_encode(c->mcs_interlvr[i], a, b);
            int found = -1, cnt = 0;
            for (unsigned j = 0; j < 8 * nb; j++) if (b[j / 8] & (0x80 >> (j % 8))) { found = j; cnt++; }
            if (cnt != 1) { fprintf(stderr, "interleaver ist keine Bitpermutation?!\n"); exit(2); }
            fprintf(f, "%d\n", found);
        }
        fclose(f); free(a); free(b);
    }
    /* Scrambler-Maske */
    f = fopen_out("scramble_mask.txt");
    uint8_t z[16]; memset(z, 0, sizeof z); scramble_data(z, 16);
    fprintf(f, "# scramble_data() auf 16 Nullbytes = XOR-Maske je Byteposition\n");
    for (int i = 0; i < 16; i++) fprintf(f, "%02x\n", z[i]);
    fclose(f);
    printf("tables: ok -> %s\n", outdir);
    return 0;
}

/* ================================================================== */
/* DL                                                                  */
#define MAXSF 64
static uint8_t  exp_data[MAXSF][4][320];
static unsigned exp_len[MAXSF][4];
static int      exp_mcs[MAXSF][4];     /* -1 = Slot unbenutzt */
static uint8_t  exp_user[MAXSF][4];
static int rx_ok = 0, rx_fail = 0, rx_cb_calls = 0;
static unsigned long g_fed = 0;        /* Index des gerade eingespeisten DL-Symbols */
static PhyUE g_ue;

static void my_mac_rx_cb(struct MacUE_s *mac, LogicalChannel chan, uint is_broadcast)
{
    (void)mac;
    unsigned sf = g_cb_sf_valid ? g_cb_sf : g_fed / SUBFRAME_LEN;
    int slot = ((int)g_ue->common->rx_symbol - (DLCTRL_LEN + 1 + SLOT_LEN + 1)) / (SLOT_LEN + 1);
    int crc = lchan_verify_crc(chan);
    int match = (slot >= 0 && slot < 4 && exp_mcs[sf][slot] >= 0 && exp_len[sf][slot] == chan->payload_len &&
                 memcmp(exp_data[sf][slot], chan->data, chan->payload_len) == 0);
    rx_cb_calls++;
    if (match && crc) rx_ok++; else rx_fail++;
    fprintf(f_rxres, "sf=%u slot=%d brcst=%u len=%u crc_ok=%d payload_match=%d\n", sf, slot, is_broadcast, chan->payload_len, crc, match);
    lchan_destroy(chan);
}

static const char *sd_role_ue(ofdmframesync q) { (void)q; return "ue"; }

static int do_dl(int mcs_fixed, int nsf, int loop)
{
    char ctx[160], extra[640];
    static float complex tx[MAXSF * 64][68];
    PhyBS bs = phy_bs_init();
    PhyCommon c = bs->common;
    register_common(c);
    snprintf(extra, sizeof extra, "mcs_mode %s\nnsf %d\nseed 0x%08x\n", mcs_fixed < 0 ? "mix" : "fixed", nsf, prng_state);
    chan_write_cfg(extra + strlen(extra), sizeof extra - strlen(extra));     /* AP-H1: leer ohne Kanal */
    write_cfg(c, bs->fg, "dl", extra);
    open_tx_files();
    FILE *f_asg = fopen_out("dl_assign.txt");
    fprintf(f_asg, "# sf  dd0 dd1 dd2 dd3  ud0 ud1 ud2 ud3  uc0 uc1   mcs0 mcs1 mcs2 mcs3 (-1 = Slot leer)\n");

    for (int n = 0; n < nsf; n++) {
        int sfi = n % FRAME_LEN;
        uint8_t dd[4] = { 0, 0, 0, 0 }, ud[4], uc[2];
        int nslots = (sfi == 0) ? 3 : 4;         /* Slot 3 in Subframe 0 = Sync (mac_bs.c:526) */
        cap_clear(); cap_enable = 1;
        for (int s = 0; s < 4; s++) exp_mcs[n][s] = -1;
        for (int s = 0; s < nslots; s++) {
            int brc = (mcs_fixed < 0 && sfi == 4 && s == 2);
            int mcs = brc ? 0 : (mcs_fixed < 0 ? (n * 4 + s) % NUM_MCS_SCHEMES : mcs_fixed);
            uint8_t uid = brc ? USER_BROADCAST : 2;
            unsigned tb = get_tbs_size(c, mcs) / 8;
            LogicalChannel ch = lchan_create(tb, CRC16);
            for (unsigned i = 0; i < tb - 2; i++) ch->data[i] = prng() & 0xFF;
            ch->writepos = tb;                 /* kein rand()-Padding in lchan_calc_crc */
            lchan_calc_crc(ch);
            memcpy(exp_data[n][s], ch->data, tb); exp_len[n][s] = tb; exp_mcs[n][s] = mcs; exp_user[n][s] = uid;
            if (phy_map_dlslot(bs, ch, n % 2, s, uid, mcs) != 0) { fprintf(stderr, "phy_map_dlslot failed\n"); exit(2); }
            lchan_destroy(ch);
            dd[s] = uid;
            snprintf(ctx, sizeof ctx, "sf=%d kind=dlslot slot=%d mcs=%d user=%d", n, s, mcs, uid);
            flush_chan_caps(ctx);
        }
        for (int s = 0; s < 4; s++) ud[s] = prng() & 0xF;
        for (int s = 0; s < 2; s++) uc[s] = prng() & 0xF;
        phy_assign_dlctrl_dd(bs, dd);
        phy_assign_dlctrl_ud(bs, n % 2, ud);
        phy_assign_dlctrl_uc(bs, n % 2, uc);
        phy_map_dlctrl(bs, n % 2);
        snprintf(ctx, sizeof ctx, "sf=%d kind=dlctrl", n);
        flush_chan_caps(ctx);
        fprintf(f_asg, "%d  %d %d %d %d  %d %d %d %d  %d %d   %d %d %d %d\n", n, dd[0], dd[1], dd[2], dd[3],
                ud[0], ud[1], ud[2], ud[3], uc[0], uc[1], exp_mcs[n][0], exp_mcs[n][1], exp_mcs[n][2], exp_mcs[n][3]);

        for (int sym = 0; sym < SUBFRAME_LEN; sym++) {
            if ((int)c->tx_subframe != sfi || (int)c->tx_symbol != sym) { fprintf(stderr, "tx counter mismatch\n"); exit(2); }
            phy_bs_write_symbol(bs, tx[n * 64 + sym]);
            /* Sync-Info-Symbol: Kanal-Stufen (scramble, fec, repack) fallen hier an */
            int has_chan = 0;
            for (int i = 0; i < capn; i++) if (capq[i].kind == C_FEC_ENC) has_chan = 1;
            snprintf(ctx, sizeof ctx, "sf=%d sym=%d%s", n, sym, has_chan ? " syncinfo=1" : "");
            if (has_chan) {
                /* Byte-Stufen zuerst schreiben, Symbol-Captures behalten */
                char h[200]; snprintf(h, sizeof h, "sf=%d kind=syncinfo sym=%d", n, sym);
                cap_t keep[8]; int nk = 0;
                for (int i = 0; i < capn; i++) if (capq[i].kind >= C_SYM_PILOT && capq[i].kind <= C_FG_RESET) keep[nk++] = capq[i];
                int total = capn; capn = 0;
                for (int i = 0; i < total; i++) if (!(capq[i].kind >= C_SYM_PILOT && capq[i].kind <= C_FG_RESET)) capq[capn++] = capq[i];
                flush_chan_caps(h);
                for (int i = 0; i < nk; i++) capq[capn++] = keep[i];
            }
            flush_sym_caps(ctx, tx[n * 64 + sym], 1);
        }
    }
    cap_enable = 0;
    fclose(f_asg); close_tx_files();

    FILE *fs = fopen_out("summary.txt");
    fprintf(fs, "idft_check_max_abs_err %.3e\n", g_idft_maxerr);
    fprintf(fs, "time_peak_abs_component %.6f\n", g_peak);
    fprintf(fs, "time_mean_power_per_sample %.6f\n", g_pwr / (double)g_pwr_n);
    fprintf(fs, "samples_ge_int16_fullscale %lu\n", g_clip);

    if (loop) {
        /* ---- Loopback: BS-TX -> ideal (I12-Quantisierung wie DAC/ADC) -> UE-RX ---- */
        f_rxf = fopen_heavy("r1_rxfreq.txt"); f_llr = fopen_heavy("r2_llr.txt"); f_dei = fopen_heavy("r3_fecin_soft.txt");
        f_dec = fopen_out("r4_dec_bytes.txt"); f_rxres = fopen_out("r5_result.txt");
        FILE *f_rxin = fopen_out("r0_rxin_i12.txt");
        PhyUE ue = phy_ue_init(); g_ue = ue;
        MacUE mue = mac_ue_init();
        platform pf = platform_init_simulation(nfft + cp_len, 100, 0);
        register_common(ue->common);
        phy_ue_set_mac_interface(ue, my_mac_rx_cb, mue);
        mac_ue_set_phy_interface(mue, ue);
        phy_ue_set_platform_interface(ue, pf);
        ue->userid = 2;
        chan_t dlch; chan_init(&dlch, 0);            /* AP-H1: Kanal zwischen BS-TX und UE-RX (nur mit Kanal-Optionen) */
        g_sd_role = sd_role_ue; sd_open();
        cap_clear(); cap_enable = 1;
        unsigned last_rxsym = ue->common->rx_symbol, last_rxsf = ue->common->rx_subframe;
        int was_synced = 0;
        for (g_fed = 0; g_fed < (unsigned long)nsf * 64; g_fed++) {
            unsigned n = g_fed / 64, sym = g_fed % 64;
            float complex rx[68];
            if (dlch.active) {
                /* AP-H1: Kanal, dann 12-Bit-Quantisierung; MCS und Soll-Subframe folgen dem verzögerten Signal */
                float complex y[68]; char hh[64];
                snprintf(hh, sizeof hh, "sf=%u sym=%u", n, sym);
                chan_apply(&dlch, tx[g_fed], y, 68);
                quant12c(y, rx, f_rxin, hh, &dlch.clip);
                long td = (long)g_fed * 68 + 67 - dlch.delay;     /* TX-Index des letzten eingespeisten Abtastwerts */
                if (td >= 0) {
                    unsigned nd = (unsigned)(td / 68) / 64, sd = (unsigned)(td / 68) % 64;
                    g_cb_sf = nd; g_cb_sf_valid = 1;
                    if (sd >= 4) { int s = (sd - 4) / 15; if (s > 3) s = 3; if (exp_mcs[nd][s] >= 0 && exp_user[nd][s] == 2) ue->mcs_dl = exp_mcs[nd][s]; }
                }
            } else {
            fprintf(f_rxin, "# sf=%u sym=%u len=68\n", n, sym);
            for (int i = 0; i < 68; i++) {
                int vi = ((int16_t)(8196.0 * creal(tx[g_fed][i]))) >> 4;
                int vq = ((int16_t)(8196.0 * cimag(tx[g_fed][i]))) >> 4;
                rx[i] = vi / 2048.0 + _Complex_I * (vq / 2048.0);   /* pluto.c:264 */
                fprintf(f_rxin, "%d %d\n", vi, vq);
            }
            if (sym >= 4) { int s = (sym - 4) / 15; if (s > 3) s = 3; if (exp_mcs[n][s] >= 0 && exp_user[n][s] == 2) ue->mcs_dl = exp_mcs[n][s]; }
            }
            int synced_before = ofdmframesync_is_synced(ue->fs);
            if (!synced_before) { last_rxsym = ~0u; }            /* Zähler springt beim Sync (phy_ue.c:153) */
            sd_feed(rx, (long)g_fed * 68, 68);
            phy_ue_do_rx(ue, rx, nfft + cp_len);
            int synced = ofdmframesync_is_synced(ue->fs);
            if (!synced_before) { last_rxsym = ue->common->rx_symbol; last_rxsf = ue->common->rx_subframe; }
            if (synced && !was_synced)
                fprintf(f_rxres, "sync acquired while feeding sf=%u sym=%u rx_offset=%d cfo=%.6e rad/sample\n", n, sym, ue->rx_offset, ofdmframesync_get_cfo(ue->fs));
            was_synced = synced;
            /* neue Frequenzbereichssymbole? (Callback hat rx_symbol erhöht) */
            if (ue->common->rx_symbol != last_rxsym || ue->common->rx_subframe != last_rxsf) {
                unsigned rs = last_rxsym, rsf = last_rxsf;   /* Index des gerade empfangenen Symbols */
                char h[160]; snprintf(h, sizeof h, "fed_sf=%u fed_sym=%u rx_subframe=%u rx_symbol=%u", n, sym, rsf, rs);
                if (rs < SUBFRAME_LEN) wr_cplx(f_rxf, h, ue->common->rxdata_f[rs], 64);
                last_rxsym = ue->common->rx_symbol; last_rxsf = ue->common->rx_subframe;
            }
            for (int i = 0; i < capn; i++) {
                cap_t *cc = &capq[i]; char h[160];
                snprintf(h, sizeof h, "fed_sf=%u fed_sym=%u", n, sym);
                if (cc->kind == C_INTLV_DEC_SOFT) { char h2[200]; snprintf(h2, sizeof h2, "%s stage=llr_demod(=deinterleaver_in)", h); wr_dec(f_llr, h2, cc->in, cc->n_in); }
                if (cc->kind == C_FEC_DEC_SOFT) {
                    char h2[200]; snprintf(h2, sizeof h2, "%s stage=viterbi_in_soft dec_len=%u", h, cc->n_out); wr_dec(f_dei, h2, cc->in, cc->n_in);
                    snprintf(h2, sizeof h2, "%s stage=viterbi_out", h); wr_bytes(f_dec, h2, cc->out, cc->n_out);
                }
            }
            cap_clear();
        }
        cap_enable = 0;
        int expected = 0;
        for (int n = 1; n < nsf; n++) for (int s = 0; s < 4; s++) if (exp_mcs[n][s] >= 0) expected++;
        fprintf(f_rxres, "slots_decoded_ok %d\nslots_failed %d\ncallbacks %d\nslots_sent_after_sf0 %d\n", rx_ok, rx_fail, rx_cb_calls, expected);
        fprintf(fs, "loopback_slots_ok %d\nloopback_slots_failed %d\nloopback_slots_sent_after_sf0 %d\n", rx_ok, rx_fail, expected);
        if (dlch.active) fprintf(fs, "channel_clipped_components %lu\nchannel_samples %lu\n", dlch.clip, dlch.n);
        sd_close();
        fclose(f_rxf); fclose(f_llr); fclose(f_dei); fclose(f_dec); fclose(f_rxres); fclose(f_rxin);
        printf("dl: loopback ok=%d fail=%d (gesendet nach sf0: %d)\n", rx_ok, rx_fail, expected);
    }
    fclose(fs);
    printf("dl: %d Subframes, idft maxerr %.3e, peak %.4f, mean pwr %.4f, clip %lu -> %s\n", nsf, g_idft_maxerr, g_peak,
           g_pwr / (double)g_pwr_n, g_clip, outdir);
    return 0;
}

/* ================================================================== */
/* UL                                                                  */
static void ue_dummy_cb(struct MacUE_s *m, LogicalChannel c, uint b) { (void)m; (void)b; lchan_destroy(c); }

static void ul_schedule(PhyUE ue, int n, int mcs_fixed)
{
    char ctx[160];
    PhyCommon c = ue->common;
    int sfi = n % FRAME_LEN;
    phy_ue_reset_symbol_allocation(ue, n % 2);        /* wie mac_ue.c:209 */
    for (int s = 0; s < 4; s++) {
        /* BS-Scheduler vergibt in Subframe 0 weder Slot 1 (Sync, mac_bs.c:490) noch Slot 3 (RA, mac_bs.c:603) */
        if (sfi == 0 && (s == 1 || s == 3)) continue;
        if (mcs_fixed < 0 && sfi == 3 && s == 1) continue;   /* im Mix-Modus eine Lücke für PTT-Flanken */
        int mcs = mcs_fixed < 0 ? (n * 4 + s) % NUM_MCS_SCHEMES : mcs_fixed;
        unsigned tb = get_tbs_size(c, mcs) / 8;
        LogicalChannel ch = lchan_create(tb, CRC16);
        for (unsigned i = 0; i < tb - 2; i++) ch->data[i] = prng() & 0xFF;
        ch->writepos = tb; lchan_calc_crc(ch);
        if (phy_map_ulslot(ue, ch, n, s, mcs) != 0) { fprintf(stderr, "phy_map_ulslot failed\n"); exit(2); }
        lchan_destroy(ch);
        snprintf(ctx, sizeof ctx, "sf=%d kind=ulslot slot=%d mcs=%d", n, s, mcs);
        flush_chan_caps(ctx);
    }
    int cs = (sfi == 1) ? 0 : (sfi == 5 ? 1 : -1);        /* ULCTRL-Slot 0 in sf 1, Slot 1 in sf 5 */
    if (cs >= 0) {
        unsigned tb = get_ulctrl_slot_size(c) / 8;
        LogicalChannel ch = lchan_create(tb, CRC8);
        for (unsigned i = 0; i < tb - 1; i++) ch->data[i] = prng() & 0xFF;
        ch->writepos = tb; lchan_calc_crc(ch);
        phy_map_ulctrl(ue, ch, n, cs);
        lchan_destroy(ch);
        snprintf(ctx, sizeof ctx, "sf=%d kind=ulctrl slot=%d mcs=0", n, cs);
        flush_chan_caps(ctx);
    }
}

static int do_ul(int mcs_fixed, int nsf, int rach)
{
    char ctx[160], extra[256];
    float complex tbuf[68];
    PhyUE ue = phy_ue_init();
    MacUE mue = mac_ue_init();
    platform pf = platform_init_simulation(nfft + cp_len, 100, 0);
    PhyCommon c = ue->common;
    register_common(c);
    phy_ue_set_mac_interface(ue, ue_dummy_cb, mue);
    mac_ue_set_phy_interface(mue, ue);
    phy_ue_set_platform_interface(ue, pf);
    /* Zustand, den sonst RX-Sync + Assoziierung herstellen (phy_ue.c:159-161, mac_ue.c:80-90) */
    c->tx_active = 1; c->tx_symbol = 0; c->tx_subframe = 0;
    if (!rach) { mue->is_associated = 1; mue->userid = 2; ue->userid = 2; }
    snprintf(extra, sizeof extra, "mcs_mode %s\nnsf %d\nseed 0x%08x\nrach %d\n", mcs_fixed < 0 ? "mix" : "fixed", nsf, prng_state, rach);
    write_cfg(c, ue->fg, rach ? "rach" : "ul", extra);
    open_tx_files();
    f_alloc = fopen_out("ul_symbol_alloc.txt");
    fprintf(f_alloc, "# sf sym alloc(0=NOT_USED 1=DATA 2=PTT_UP 3=PTT_DOWN, phy_config.h:74) written(1=Puffer beschrieben)\n");
    cap_clear(); cap_enable = 1;
    if (!rach) ul_schedule(ue, 0, mcs_fixed);
    for (int n = 0; n < nsf; n++) {
        for (int sym = 0; sym < SUBFRAME_LEN; sym++) {
            /* UE-Scheduler läuft nach Empfang des DLCTRL des folgenden DL-Subframes, d.h. bei
             * tx_symbol ~ DLCTRL_LEN - (DL_UL_SHIFT-1) mod 64 = 33 des vorherigen UL-Subframes */
            if (!rach && sym == 33) ul_schedule(ue, n + 1, mcs_fixed);
            for (int i = 0; i < 68; i++) tbuf[i] = NAN + NAN * _Complex_I;
            int alloc = ue->ul_symbol_alloc[n % 2][sym];
            phy_ue_write_symbol(ue, tbuf);
            int written = !isnan(crealf(tbuf[0]));
            fprintf(f_alloc, "%d %d %d %d\n", n, sym, rach ? -1 : alloc, written);
            int has_chan = 0;
            for (int i = 0; i < capn; i++) if (capq[i].kind == C_FEC_ENC) has_chan = 1;
            if (has_chan) {
                char h[200]; snprintf(h, sizeof h, "sf=%d kind=rach sym=%d rachuserid=%d try=%d", n, sym, ue->rachuserid, ue->rach_try_cnt - 1);
                cap_t keep[8]; int nk = 0;
                for (int i = 0; i < capn; i++) if (capq[i].kind >= C_SYM_PILOT && capq[i].kind <= C_FG_RESET) keep[nk++] = capq[i];
                int total = capn; capn = 0;
                for (int i = 0; i < total; i++) if (!(capq[i].kind >= C_SYM_PILOT && capq[i].kind <= C_FG_RESET)) capq[capn++] = capq[i];
                flush_chan_caps(h);
                for (int i = 0; i < nk; i++) capq[capn++] = keep[i];
            }
            snprintf(ctx, sizeof ctx, "sf=%d sym=%d alloc=%d", n, sym, rach ? -1 : alloc);
            flush_sym_caps(ctx, tbuf, written);
        }
    }
    cap_enable = 0;
    close_tx_files(); fclose(f_alloc);
    FILE *fs = fopen_out("summary.txt");
    fprintf(fs, "idft_check_max_abs_err %.3e\ntime_peak_abs_component %.6f\nsamples_ge_int16_fullscale %lu\n", g_idft_maxerr, g_peak, g_clip);
    fclose(fs);
    printf("%s: %d Subframes, idft maxerr %.3e, peak %.4f, clip %lu -> %s\n", rach ? "rach" : "ul", nsf, g_idft_maxerr, g_peak, g_clip, outdir);
    return 0;
}


/* ================================================================== */
/* loop: geschlossene Schleife BS <-> UE mit echtem MAC (wie test_mac.c:130-203, aber idealer Kanal) */
static int in_set_fec(PhyCommon c, void *q)
{
    if (q == (void *)c->fec_ctrl) return 1;
    for (int m = 0; m < NUM_MCS_SCHEMES; m++) if (q == (void *)c->mcs_fec[m]) return 1;
    return 0;
}
static int in_set_il(PhyCommon c, void *q)
{
    for (int m = 0; m < NUM_MCS_SCHEMES; m++) if (q == (void *)c->mcs_interlvr[m]) return 1;
    return 0;
}
static void quant12(const float complex *in, float complex *out, FILE *f, const char *hdr)
{
    if (f) fprintf(f, "# %s len=68\n", hdr);
    for (int i = 0; i < 68; i++) {
        int vi = ((int16_t)(8196.0 * creal(in[i]))) >> 4;
        int vq = ((int16_t)(8196.0 * cimag(in[i]))) >> 4;
        out[i] = vi / 2048.0 + _Complex_I * (vq / 2048.0);
        if (f) fprintf(f, "%d %d\n", vi, vq);
    }
}
/* ------------------------------------------------------------------ */
/* AP-H1: Hilfen für loop --ext und inject                             */
typedef struct { FILE *pre, *mac, *macb, *fec, *fecb, *il, *ilb, *sym, *map, *X, *t, *ti; } txset_t;
static txset_t tx_bs, tx_ue;
static FILE *lx_a0, *lx_ullr, *lx_udei, *lx_udec, *lx_i5;
static FILE *fopen_pfx(const char *pfx, const char *name)
{
    char n[128]; snprintf(n, sizeof n, "%s%s", pfx, name); return fopen_out(n);
}
static void txset_open(txset_t *t, const char *pfx)
{
    t->pre = fopen_pfx(pfx, "s0_prescramble_bytes.txt");
    t->mac = fopen_pfx(pfx, "s1_fecin_bytes.txt");   t->macb = fopen_pfx(pfx, "s1_fecin_bits.txt");
    t->fec = fopen_pfx(pfx, "s2_fecout_bytes.txt");  t->fecb = fopen_pfx(pfx, "s2_fecout_bits.txt");
    t->il  = fopen_pfx(pfx, "s3_intlv_bytes.txt");   t->ilb  = fopen_pfx(pfx, "s3_intlv_bits.txt");
    t->sym = fopen_pfx(pfx, "s4_modsym.txt");        t->map  = fopen_pfx(pfx, "s5_map_freq.txt");
    t->X   = fopen_pfx(pfx, "s6_ifft_in.txt");       t->t    = fopen_pfx(pfx, "s7_time_f.txt");
    t->ti  = fopen_pfx(pfx, "s7_time_i16.txt");
}
static void txset_close(txset_t *t)
{
    fclose(t->pre); fclose(t->mac); fclose(t->macb); fclose(t->fec); fclose(t->fecb); fclose(t->il); fclose(t->ilb);
    fclose(t->sym); fclose(t->map); fclose(t->X); fclose(t->t); fclose(t->ti);
}
static void txset_chan(txset_t *t, const cap_t *c, const char *ctx)
{
    char h[400];
    switch (c->kind) {
    case C_SCRAMBLE:
        snprintf(h, sizeof h, "%s stage=prescramble", ctx); wr_bytes(t->pre, h, c->in, c->n_in); break;
    case C_FEC_ENC:
        snprintf(h, sizeof h, "%s stage=fec_in", ctx);
        wr_bytes(t->mac, h, c->in, c->n_in); wr_bits(t->macb, h, c->in, c->n_in);
        snprintf(h, sizeof h, "%s stage=fec_out", ctx);
        wr_bytes(t->fec, h, c->out, c->n_out); wr_bits(t->fecb, h, c->out, c->n_out);
        break;
    case C_INTLV_ENC:
        snprintf(h, sizeof h, "%s stage=intlv_out", ctx);
        wr_bytes(t->il, h, c->out, c->n_out); wr_bits(t->ilb, h, c->out, c->n_out);
        break;
    case C_REPACK:
        snprintf(h, sizeof h, "%s stage=modsym bps=%u", ctx, c->a);
        wr_dec(t->sym, h, c->out, c->n_out);
        break;
    default: break;
    }
}
/* ein Datensatz je Schleifendurchlauf; c == NULL: kein Symbol erzeugt, tbuf = tatsächlicher Pufferinhalt */
static void txset_sym(txset_t *t, const cap_t *c, const char *ctx, const char *type, int reset, const float complex *tbuf)
{
    char h[400];
    snprintf(h, sizeof h, "%s type=%s pn_reset=%d", ctx, c ? symkind(c->kind) : type, reset);
    if (c) {
        wr_cplx(t->map, h, c->xin, 64); wr_cplx(t->X, h, c->X, 64); wr_cplx(t->t, h, c->y, 68); wr_i16(t->ti, h, c->y, 68);
    } else {
        float complex zz[64]; memset(zz, 0, sizeof zz);
        wr_cplx(t->map, h, zz, 64); wr_cplx(t->X, h, zz, 64); wr_cplx(t->t, h, tbuf, 68); wr_i16(t->ti, h, tbuf, 68);
    }
}
static int mcs_from_len(PhyCommon c, unsigned bytes, int enc)
{
    for (int m = 0; m < NUM_MCS_SCHEMES; m++) {
        unsigned tb = get_tbs_size(c, m) / 8;
        if ((enc ? fec_get_enc_msg_length(c->mcs_fec_scheme[m], tb) : tb) == bytes) return m;
    }
    return -1;
}
/* Kanalart/Slot eines BS-RX-Abgriffs aus dem BS-Symbolzähler zum Abgriffzeitpunkt (phy_bs.c:452-512, 400-447) */
static void bs_rx_kind(const cap_t *c, PhyBS bs, char *k, size_t n)
{
    unsigned rs = c->rs_bs, rsf = c->rsf_bs;
    int isfec = (c->kind == C_FEC_DEC_SOFT);
    unsigned bytes = isfec ? c->n_out : c->n_in / 8;
    int slot = (rs == 13) ? 0 : (rs == 28) ? 1 : (rs == 47) ? 2 : (rs == 62) ? 3 : -1;
    char a[160];
    if (isfec && bytes == 3) {
        if (rs == 30 || rs == 32)
            snprintf(a, sizeof a, "kind=ulctrl slot=%u mcs=0 user=%u", (rs - 30) / 2, bs->ulctrl_assignments[rsf % 2][(rs - 30) / 2]);
        else
            snprintf(a, sizeof a, "kind=rach mcs=0 rach_timing=%d", bs->rach_timing);
    } else if (slot >= 0) {
        snprintf(a, sizeof a, "kind=ulslot slot=%d mcs=%d user=%u", slot, mcs_from_len(bs->common, bytes, !isfec), bs->ulslot_assignments[rsf % 2][slot]);
    } else snprintf(a, sizeof a, "kind=unknown");
    snprintf(k, n, "%s bs_rx_subframe=%u bs_rx_symbol=%u", a, rsf, rs);
}
/* dito UE: rx_symbol ist im Callback bereits erhöht (phy_ue.c:361-405): DLCTRL bei 2, Slot s bei 18+15s,
 * Sync-Info bei 63 in Subframe 0 */
static void ue_rx_kind(const cap_t *c, PhyUE ue, char *k, size_t n)
{
    unsigned rs = c->rs_ue, rsf = c->rsf_ue;
    int isfec = (c->kind == C_FEC_DEC_SOFT);
    unsigned bytes = isfec ? c->n_out : c->n_in / 8;
    char a[160];
    if (rs == DLCTRL_LEN) snprintf(a, sizeof a, "kind=dlctrl");
    else if (rs == DLCTRL_LEN + 1 + (SLOT_LEN + 1) * 4 && rsf == 0) snprintf(a, sizeof a, "kind=syncinfo");
    else if (rs >= DLCTRL_LEN + 1 + (SLOT_LEN + 1) && (rs - (DLCTRL_LEN + 1 + (SLOT_LEN + 1))) % (SLOT_LEN + 1) == 0 && rs < SUBFRAME_LEN)
        snprintf(a, sizeof a, "kind=dlslot slot=%u mcs=%d", (rs - (DLCTRL_LEN + 1 + (SLOT_LEN + 1))) / (SLOT_LEN + 1), mcs_from_len(ue->common, bytes, !isfec));
    else snprintf(a, sizeof a, "kind=unknown");
    snprintf(k, n, "%s ue_rx_subframe=%u ue_rx_symbol=%u", a, rsf, rs);
}
static const char *tail2(const char *p)        /* letzte zwei Pfadkomponenten */
{
    if (!p) return "-";
    const char *a = strrchr(p, '/'); if (!a) return p;
    const char *b = a; while (b > p && b[-1] != '/') b--;
    return b;
}
static int crc_of_dec(const uint8_t *d, unsigned n)       /* wie lchan_verify_crc (mac_channels.c:127-137) */
{
    if (n == 3) return crc_validate_message(LIQUID_CRC_8, (unsigned char *)d, 2, d[2]);
    if (n == 6) return crc_validate_message(LIQUID_CRC_8, (unsigned char *)d, 5, d[5]);
    return crc_validate_message(LIQUID_CRC_16, (unsigned char *)d, n - 2, ((unsigned)d[n - 2] << 8) | d[n - 1]);
}
static void wr_hexline(FILE *f, const uint8_t *d, unsigned n) { for (unsigned i = 0; i < n; i++) fprintf(f, "%02x", d[i]); }

static PhyUE l_ue; static PhyBS l_bs; static MacBS l_mbs;
static const char *sd_role_loop(ofdmframesync q)
{
    if (l_ue && q == l_ue->fs) return "ue";
    if (l_bs && q == l_bs->fs_rach) return "rach";
    if (l_mbs) for (int u = 0; u < MAX_USER; u++) if (l_mbs->UE[u] && l_mbs->UE[u]->fs == q) { snprintf(g_sd_rolebuf, sizeof g_sd_rolebuf, "user%d", u); return g_sd_rolebuf; }
    return "bs";
}
/* I12-Datei laden: Kopfzeilen (#) werden übersprungen, jede Datenzeile "I Q" */
static long load_i12(const char *fn, int16_t **pi, int16_t **pq)
{
    FILE *f = fopen(fn, "r"); if (!f) { perror(fn); exit(2); }
    long cap = 1 << 16, n = 0; int16_t *vi = malloc(cap * sizeof *vi), *vq = malloc(cap * sizeof *vq);
    char line[256]; long ln = 0;
    while (fgets(line, sizeof line, f)) {
        ln++;
        if (line[0] == '#' || line[0] == '\n') continue;
        int a, b;
        if (sscanf(line, "%d %d", &a, &b) != 2 || a < -2048 || a > 2047 || b < -2048 || b > 2047) {
            fprintf(stderr, "%s:%ld: keine gueltige I12-Zeile\n", fn, ln); exit(2);
        }
        if (n == cap) { cap *= 2; vi = realloc(vi, cap * sizeof *vi); vq = realloc(vq, cap * sizeof *vq); }
        vi[n] = a; vq[n] = b; n++;
    }
    fclose(f); *pi = vi; *pq = vq; return n;
}

/* Abgriffe eines Schleifendurchlaufs im --ext-Format einsortieren */
static void loop_ext_flush(unsigned sf, unsigned sym, PhyUE ue, PhyBS bs, FILE *f_uenc, FILE *f_benc,
                           FILE *f_bllr, FILE *f_bdei, FILE *f_bdec,
                           const float complex *bs_txbuf, unsigned bs_txsf, unsigned bs_txsym,
                           int ue_tx_ran, int ue_tx_changed, const float complex *ue_txbuf, unsigned ue_txsf, unsigned ue_txsym)
{
    char ctx[300], h[400], k[240], dflt[2][64];
    int last_side = 0, bs_reset = 0, ue_reset = 0;
    const cap_t *bs_symc = NULL, *ue_symc = NULL;
    snprintf(dflt[0], sizeof dflt[0], "kind=syncinfo");
    snprintf(dflt[1], sizeof dflt[1], "kind=rach rachuserid=%d try=%d", ue->rachuserid, ue->rach_try_cnt - 1);
    for (int i = 0; i < capn; i++) if (capq[i].kind == C_FG_RESET) { if (capq[i].obj == (void *)ue->fg) ue_reset = 1; else bs_reset = 1; }
    for (int i = 0; i < capn; i++) {
        const cap_t *c = &capq[i];
        int side;
        switch (c->kind) {
        case C_SCRAMBLE:
            snprintf(ctx, sizeof ctx, "sf=%u sym=%u %s", sf, sym, c->tag[0] ? c->tag : dflt[0]);
            txset_chan(&tx_bs, c, ctx); break;
        case C_FEC_ENC:
            side = in_set_fec(ue->common, c->obj); last_side = side;
            snprintf(ctx, sizeof ctx, "sf=%u sym=%u %s", sf, sym, c->tag[0] ? c->tag : dflt[side]);
            txset_chan(side ? &tx_ue : &tx_bs, c, ctx);
            snprintf(h, sizeof h, "%s stage=fec_in", ctx);
            wr_bytes(side ? f_uenc : f_benc, h, c->in, c->n_in);
            break;
        case C_INTLV_ENC:
            side = in_set_il(ue->common, c->obj);
            snprintf(ctx, sizeof ctx, "sf=%u sym=%u %s", sf, sym, c->tag[0] ? c->tag : dflt[side]);
            txset_chan(side ? &tx_ue : &tx_bs, c, ctx); break;
        case C_REPACK:
            snprintf(ctx, sizeof ctx, "sf=%u sym=%u %s", sf, sym, c->tag[0] ? c->tag : dflt[last_side]);
            txset_chan(last_side ? &tx_ue : &tx_bs, c, ctx); break;
        case C_SYM_PILOT: case C_SYM_NOPILOT: case C_S0A: case C_S0B: case C_S1:
            if (c->obj == (void *)ue->fg) ue_symc = c; else bs_symc = c;
            break;
        case C_INTLV_DEC_SOFT:
            if (in_set_il(bs->common, c->obj)) {
                bs_rx_kind(c, bs, k, sizeof k);
                snprintf(h, sizeof h, "sf=%u sym=%u %s stage=llr_demod(=deinterleaver_in)", sf, sym, k); wr_dec(f_bllr, h, c->in, c->n_in);
            } else {
                ue_rx_kind(c, ue, k, sizeof k);
                snprintf(h, sizeof h, "sf=%u sym=%u %s stage=llr_demod(=deinterleaver_in)", sf, sym, k); wr_dec(lx_ullr, h, c->in, c->n_in);
            }
            break;
        case C_FEC_DEC_SOFT: {
            int isbs = in_set_fec(bs->common, c->obj);
            if (isbs) bs_rx_kind(c, bs, k, sizeof k); else ue_rx_kind(c, ue, k, sizeof k);
            snprintf(h, sizeof h, "sf=%u sym=%u %s stage=viterbi_in_soft dec_len=%u", sf, sym, k, c->n_out);
            wr_dec(isbs ? f_bdei : lx_udei, h, c->in, c->n_in);
            snprintf(h, sizeof h, "sf=%u sym=%u %s stage=viterbi_out", sf, sym, k);
            wr_bytes(isbs ? f_bdec : lx_udec, h, c->out, c->n_out);
            break; }
        default: break;
        }
    }
    snprintf(ctx, sizeof ctx, "sf=%u sym=%u tx_subframe=%u tx_symbol=%u", sf, sym, bs_txsf, bs_txsym);
    txset_sym(&tx_bs, bs_symc, ctx, "zero", bs_reset, bs_txbuf);
    if (ue_tx_ran) {
        snprintf(ctx, sizeof ctx, "sf=%u sym=%u tx_subframe=%u tx_symbol=%u", sf, sym, ue_txsf, ue_txsym);
        txset_sym(&tx_ue, ue_symc, ctx, ue_tx_changed ? "zero" : "unwritten", ue_reset, ue_txbuf);
    }
}

static int do_loop(int mcs, int nsf, const char *inj_file)
{
    char h[256], extra[800];
    int buflen = nfft + cp_len;
    platform pbs = platform_init_simulation(buflen, 100, 0), pue = platform_init_simulation(buflen, 100, 0);
    PhyUE ue = phy_ue_init(); PhyBS bs = phy_bs_init();
    MacUE mue = mac_ue_init(); MacBS mbs = mac_bs_init();
    (void)pbs;
    phy_ue_set_mac_interface(ue, mac_ue_rx_channel, mue);
    mac_ue_set_phy_interface(mue, ue);
    phy_ue_set_platform_interface(ue, pue);
    phy_bs_set_mac_interface(bs, mbs);
    mac_bs_set_phy_interface(mbs, bs);
    register_common(bs->common); register_common(ue->common);
    snprintf(extra, sizeof extra, "mcs %d\nnsf %d\nseed 0x%08x\n", mcs < 0 ? 0 : mcs, nsf, prng_state);
    /* AP-H1: Zusatzzeilen nur mit Erweiterungs-Optionen */
    if (g_ext) snprintf(extra + strlen(extra), sizeof extra - strlen(extra), "ext 1\n");
    if (inj_file) snprintf(extra + strlen(extra), sizeof extra - strlen(extra), "inject_side bs\ninject_in %s\n", tail2(inj_file));
    chan_write_cfg(extra + strlen(extra), sizeof extra - strlen(extra));
    write_cfg(bs->common, bs->fg, inj_file ? "inject" : "loop", extra);
    if (mcs < 0) mcs = 0;
    int16_t *inj_i = NULL, *inj_q = NULL; long inj_n = 0;
    if (inj_file) {
        inj_n = load_i12(inj_file, &inj_i, &inj_q);
        if (inj_n < (long)nsf * 64 * 68) { nsf = (int)(inj_n / (64 * 68)); }
        if (nsf < 1) { fprintf(stderr, "inject: %s enthaelt weniger als einen Subframe\n", inj_file); exit(2); }
        lx_i5 = fopen_out("i5_channels.txt");
    }
    if (g_ext || inj_file) { g_bs_c = bs->common; g_ue_c = ue->common; }
    l_ue = inj_file ? NULL : ue; l_bs = bs; l_mbs = mbs; g_sd_role = sd_role_loop; sd_open();
    chan_t dch, uch; chan_init(&dch, 0); chan_init(&uch, 1);
    if (g_ext) {
        txset_open(&tx_bs, "bs_"); txset_open(&tx_ue, "ue_");
        lx_a0 = fopen_out("a0_ue_rxin_i12.txt"); lx_ullr = fopen_out("a2_ue_llr.txt");
        lx_udei = fopen_out("a3_ue_fecin_soft.txt"); lx_udec = fopen_out("a4_ue_dec_bytes.txt");
    }
    float complex ul_prev[68], chtmp[68];
    unsigned inj_ok = 0, inj_fail = 0, inj_ok_kind[3] = { 0, 0, 0 }, inj_fail_kind[3] = { 0, 0, 0 };

    FILE *f_ev = fopen_out("events.txt");
    FILE *f_ulin = fopen_out("b0_bs_rxin_i12.txt"), *f_brf = fopen_out("b1_bs_rxfreq.txt");
    FILE *f_bllr = fopen_out("b2_bs_llr.txt"), *f_bdei = fopen_out("b3_bs_fecin_soft.txt"), *f_bdec = fopen_out("b4_bs_dec_bytes.txt");
    FILE *f_uenc = fopen_out("u1_ue_fecin_bytes.txt"), *f_benc = fopen_out("d1_bs_fecin_bytes.txt");

    float complex dl[68], dlq[68], ul_tx[68], out[68], ulq[68];
    memset(ul_tx, 0, sizeof ul_tx);
    int offset = 0, tx_shift = 0, num_samples = buflen;
    int was_assoc = 0, had_user = 0, was_sync = 0;
    unsigned pkt = 0, last_ms = 0;
    cap_clear(); cap_enable = 1;
    for (unsigned long g = 0; g < (unsigned long)nsf * 64; g++) {
        unsigned sf = g / 64, sym = g % 64;
        unsigned now_ms = (unsigned)(1000.0 * g * buflen / samplerate);
        /* MCS hart setzen wie test_mac.c:92-98 */
        if (mbs->UE[2]) { mbs->UE[2]->dl_mcs = mcs; mbs->UE[2]->ul_mcs = mcs; }
        ue->mcs_dl = mcs; mue->dl_mcs = mcs; mue->ul_mcs = mcs;
        /* Verkehr: alle >20 ms ein 62-Byte-Rahmen je Richtung (xorshift-Daten) */
        if (now_ms - last_ms > 20) {
            last_ms = now_ms;
            MacDataFrame fr = dataframe_create(62);
            for (int i = 0; i < 62; i++) fr->data[i] = prng() & 0xFF;
            if (!mac_ue_add_txdata(mue, fr)) dataframe_destroy(fr);
            if (mbs->UE[2]) {
                fr = dataframe_create(62);
                for (int i = 0; i < 62; i++) fr->data[i] = prng() & 0xFF;
                if (!mac_bs_add_txdata(mbs, 2, fr)) dataframe_destroy(fr);
            }
            pkt++;
        }
        if (bs->common->tx_symbol == 0) mac_bs_run_scheduler(mbs);
        unsigned bs_txsf = bs->common->tx_subframe, bs_txsym = bs->common->tx_symbol, ue_txsf = 0, ue_txsym = 0;
        int ue_tx_ran = 0, ue_tx_changed = 0;
        phy_bs_write_symbol(bs, dl);
        if (g_ext || dch.active) {
            /* AP-H1: optional Kanal im Downlink; UE-Eingang als a0 */
            snprintf(h, sizeof h, "sf=%u sym=%u", sf, sym);
            if (dch.active) { chan_apply(&dch, dl, chtmp, 68); quant12c(chtmp, dlq, lx_a0, h, &dch.clip); }
            else quant12(dl, dlq, lx_a0, h);
        } else
        quant12(dl, dlq, NULL, NULL);
        memset(out, 0, sizeof out);
        sd_feed(dlq, (long)g * 68, 68);
        if (inj_file) {
            /* AP-H1 inject --side bs: kein UE; das UL-Signal kommt aus der Datei */
        } else if (!ue->has_synced_once) {
            offset = phy_ue_initial_sync(ue, dlq, buflen);
            if (offset > 0) {
                phy_ue_do_rx(ue, dlq + offset, buflen - offset);
                ue->rx_offset = offset;
                offset = -ue->rx_offset; tx_shift = ue->rx_offset; num_samples = buflen - tx_shift;
                fprintf(f_ev, "sf=%u sym=%u UE initial sync: rx_offset=%d\n", sf, sym, ue->rx_offset);
            }
        } else {
            phy_ue_do_rx(ue, dlq, buflen);
            if (ue->common->rx_symbol == DLCTRL_LEN) mac_ue_run_scheduler(mue);
            memcpy(out, ul_tx + num_samples, tx_shift * sizeof(float complex));
            if (g_ext) { memcpy(ul_prev, ul_tx, sizeof ul_prev); ue_txsf = ue->common->tx_subframe; ue_txsym = ue->common->tx_symbol; ue_tx_ran = 1; }
            phy_ue_write_symbol(ue, ul_tx);
            if (g_ext) ue_tx_changed = (memcmp(ul_prev, ul_tx, sizeof ul_prev) != 0);
            memcpy(out + tx_shift, ul_tx, num_samples * sizeof(float complex));
            if (ue->common->tx_symbol == 29 && ue->common->tx_subframe == 0) {     /* test_mac.c:178-198 */
                int new_offset = (int)mue->timing_advance - ue->rx_offset;
                int diff = new_offset - offset;
                if (abs(diff) > 0) {
                    fprintf(f_ev, "sf=%u sym=%u UE adapt tx offset: diff=%d old tx_shift=%d timing_advance=%u\n", sf, sym, diff, tx_shift, mue->timing_advance);
                    while (tx_shift - diff < 0) { ue->common->tx_symbol += 1; diff -= buflen; }
                    while (tx_shift - diff >= buflen) { ue->common->tx_symbol -= 1; diff += buflen; }
                    tx_shift = tx_shift - diff; offset = new_offset; num_samples = buflen - tx_shift;
                }
            }
        }
        /* BS RX */
        unsigned rsf = bs->common->rx_subframe, rs = bs->common->rx_symbol;
        unsigned uid = bs->ul_symbol_alloc[rsf % 2][rs];
        snprintf(h, sizeof h, "sf=%u sym=%u bs_rx_subframe=%u bs_rx_symbol=%u alloc_user=%u", sf, sym, rsf, rs, uid);
        if (inj_file) {
            fprintf(f_ulin, "# %s len=68\n", h);
            for (int i = 0; i < 68; i++) {
                int vi = inj_i[g * 68 + i], vq = inj_q[g * 68 + i];
                ulq[i] = vi / 2048.0 + _Complex_I * (vq / 2048.0);
                fprintf(f_ulin, "%d %d\n", vi, vq);
            }
        } else if (uch.active) { chan_apply(&uch, out, chtmp, 68); quant12c(chtmp, ulq, f_ulin, h, &uch.clip); }
        else
        quant12(out, ulq, f_ulin, h);
        sd_feed(ulq, (long)g * 68, 68);
        float complex saved = bs->common->rxdata_f[rs][0];
        bs->common->rxdata_f[rs][0] = NAN;
        int rach_before = (bs->fs_rach != NULL) ? ofdmframesync_is_synced(bs->fs_rach) : 0;
        phy_bs_rx_symbol(bs, ulq);
        if (isnan(crealf(bs->common->rxdata_f[rs][0]))) bs->common->rxdata_f[rs][0] = saved;
        else wr_cplx(f_brf, h, bs->common->rxdata_f[rs], 64);
        if (!rach_before && bs->fs_rach && ofdmframesync_is_synced(bs->fs_rach))
            fprintf(f_ev, "sf=%u sym=%u BS RACH preamble detected: rach_timing=%d\n", sf, sym, bs->rach_timing);
        /* Ereignisse */
        if (!was_sync && ue->has_synced_once) { was_sync = 1; fprintf(f_ev, "sf=%u sym=%u UE has_synced_once\n", sf, sym); }
        if (!had_user && mbs->UE[2]) { had_user = 1; fprintf(f_ev, "sf=%u sym=%u BS added user 2 (timingadvance=%u)\n", sf, sym, mbs->UE[2]->timingadvance); }
        if (!was_assoc && mue->is_associated) { was_assoc = 1; fprintf(f_ev, "sf=%u sym=%u UE associated userid=%d timing_advance=%u\n", sf, sym, mue->userid, mue->timing_advance); }
        /* AP-H1 inject: CRC je dekodiertem BS-Kanal */
        if (inj_file) for (int i = 0; i < capn; i++) {
            cap_t *c = &capq[i]; char k[240];
            if (c->kind != C_FEC_DEC_SOFT || !in_set_fec(bs->common, c->obj)) continue;
            int crc = crc_of_dec(c->out, c->n_out);
            bs_rx_kind(c, bs, k, sizeof k);
            int ki = !strncmp(k, "kind=ulslot", 11) ? 0 : !strncmp(k, "kind=ulctrl", 11) ? 1 : 2;
            if (crc) { inj_ok++; inj_ok_kind[ki]++; } else { inj_fail++; inj_fail_kind[ki]++; }
            fprintf(lx_i5, "sf=%u sym=%u %s len=%u crc_ok=%d bytes=", sf, sym, k, c->n_out, crc);
            wr_hexline(lx_i5, c->out, c->n_out); fprintf(lx_i5, "\n");
        }
        /* Abgriffe einsortieren */
        if (g_ext) loop_ext_flush(sf, sym, ue, bs, f_uenc, f_benc, f_bllr, f_bdei, f_bdec, dl, bs_txsf, bs_txsym,
                                  ue_tx_ran, ue_tx_changed, ul_tx, ue_txsf, ue_txsym);
        else
        for (int i = 0; i < capn; i++) {
            cap_t *c = &capq[i];
            snprintf(h, sizeof h, "sf=%u sym=%u", sf, sym);
            char h2[300];
            if (c->kind == C_FEC_ENC) {
                snprintf(h2, sizeof h2, "%s stage=fec_in", h);
                if (in_set_fec(ue->common, c->obj)) wr_bytes(f_uenc, h2, c->in, c->n_in);
                else wr_bytes(f_benc, h2, c->in, c->n_in);
            } else if (c->kind == C_INTLV_DEC_SOFT && in_set_il(bs->common, c->obj)) {
                snprintf(h2, sizeof h2, "%s stage=llr_demod(=deinterleaver_in)", h); wr_dec(f_bllr, h2, c->in, c->n_in);
            } else if (c->kind == C_FEC_DEC_SOFT && in_set_fec(bs->common, c->obj)) {
                snprintf(h2, sizeof h2, "%s stage=viterbi_in_soft dec_len=%u", h, c->n_out); wr_dec(f_bdei, h2, c->in, c->n_in);
                snprintf(h2, sizeof h2, "%s stage=viterbi_out", h); wr_bytes(f_bdec, h2, c->out, c->n_out);
            }
        }
        cap_clear();
    }
    cap_enable = 0;
    FILE *fs = fopen_out("summary.txt");
    fprintf(fs, "packets_offered_per_direction %u\n", pkt);
    fprintf(fs, "ue_associated %d\nue_userid %d\nue_timing_advance %u\nue_rx_offset %d\n", mue->is_associated, mue->userid, mue->timing_advance, ue->rx_offset);
    fprintf(fs, "ue_chan_rx_succ %u\nue_chan_rx_fail %u\nue_bytes_rx %u\nue_bytes_tx %u\n", mue->stats.chan_rx_succ, mue->stats.chan_rx_fail, mue->stats.bytes_rx, mue->stats.bytes_tx);
    if (mbs->UE[2])
        fprintf(fs, "bs_user2_chan_rx_succ %u\nbs_user2_chan_rx_fail %u\nbs_user2_bytes_rx %u\nbs_user2_bytes_tx %u\nbs_user2_timingadvance %u\n",
                mbs->UE[2]->stats.chan_rx_succ, mbs->UE[2]->stats.chan_rx_fail, mbs->UE[2]->stats.bytes_rx, mbs->UE[2]->stats.bytes_tx, mbs->UE[2]->timingadvance);
    else fprintf(fs, "bs_user2 none\n");
    /* AP-H1: Zusatzzeilen nur mit Erweiterungs-Optionen */
    if (dch.active) fprintf(fs, "channel_dl_clipped_components %lu\nchannel_ul_clipped_components %lu\n", dch.clip, uch.clip);
    if (g_ext || dch.active) fprintf(fs, "bs_rach_timing_last %d\n", bs->rach_timing);
    if (inj_file) {
        fprintf(fs, "inject_subframes %d\ninject_channels_crc_ok %u\ninject_channels_crc_fail %u\n", nsf, inj_ok, inj_fail);
        fprintf(fs, "inject_ulslot_crc_ok %u\ninject_ulslot_crc_fail %u\ninject_ulctrl_crc_ok %u\ninject_ulctrl_crc_fail %u\ninject_rach_crc_ok %u\ninject_rach_crc_fail %u\n",
                inj_ok_kind[0], inj_fail_kind[0], inj_ok_kind[1], inj_fail_kind[1], inj_ok_kind[2], inj_fail_kind[2]);
        fclose(lx_i5);
    }
    if (g_ext) { txset_close(&tx_bs); txset_close(&tx_ue); fclose(lx_a0); fclose(lx_ullr); fclose(lx_udei); fclose(lx_udec); }
    sd_close();
    fclose(fs); fclose(f_ev); fclose(f_ulin); fclose(f_brf); fclose(f_bllr); fclose(f_bdei); fclose(f_bdec); fclose(f_uenc); fclose(f_benc);
    printf("loop: %d Subframes, UE assoc=%d, UE rx succ/fail %u/%u, BS rx succ/fail %u/%u -> %s\n", nsf, mue->is_associated,
           mue->stats.chan_rx_succ, mue->stats.chan_rx_fail,
           mbs->UE[2] ? mbs->UE[2]->stats.chan_rx_succ : 0, mbs->UE[2] ? mbs->UE[2]->stats.chan_rx_fail : 0, outdir);
    return 0;
}

/* ================================================================== */
/* AP-H1: inject --side ue : I12-Datei -> phy_ue_do_rx                 */
#define INJ_MAXSF 1024
static uint8_t  ix_data[INJ_MAXSF][4][320];
static unsigned ix_len[INJ_MAXSF][4];
static int      ix_mcs[INJ_MAXSF][4], ix_user[INJ_MAXSF][4];
static int ix_have_expect = 0, ix_have_assign = 0, ix_nsf = 0;
static int inj_crc_ok = 0, inj_crc_fail = 0, inj_mismatch = 0, inj_userid = 2;
static unsigned inj_fed_sf = 0, inj_fed_sym = 0;

static void inj_mac_rx_cb(struct MacUE_s *mac, LogicalChannel chan, uint is_broadcast)
{
    (void)mac;
    unsigned sf = g_cb_sf;
    int slot = ((int)g_ue->common->rx_symbol - (DLCTRL_LEN + 1 + SLOT_LEN + 1)) / (SLOT_LEN + 1);
    int crc = lchan_verify_crc(chan);
    int match = -1;
    if (ix_have_expect)
        match = (sf < INJ_MAXSF && slot >= 0 && slot < 4 && ix_len[sf][slot] > 0 && ix_len[sf][slot] == chan->payload_len &&
                 memcmp(ix_data[sf][slot], chan->data, chan->payload_len) == 0);
    rx_cb_calls++;
    if (crc) inj_crc_ok++; else inj_crc_fail++;
    if (match == 0) inj_mismatch++;
    if (crc && match != 0) rx_ok++; else rx_fail++;
    fprintf(f_rxres, "sf=%u slot=%d brcst=%u len=%u crc_ok=%d payload_match=%d\n", sf, slot, is_broadcast, chan->payload_len, crc, match);
    fprintf(lx_i5, "fed_sf=%u fed_sym=%u kind=dlslot sf=%u slot=%d brcst=%u mcs=%d len=%u crc_ok=%d payload_match=%d\n",
            inj_fed_sf, inj_fed_sym, sf, slot, is_broadcast, mcs_from_len(g_ue->common, chan->payload_len, 0), chan->payload_len, crc, match);
    lchan_destroy(chan);
}
static void inj_load_assign(const char *fn)
{
    FILE *f = fopen(fn, "r"); if (!f) { perror(fn); exit(2); }
    char line[512];
    while (fgets(line, sizeof line, f)) {
        int v[15];
        if (line[0] == '#') continue;
        if (sscanf(line, "%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7],
                   &v[8], &v[9], &v[10], &v[11], &v[12], &v[13], &v[14]) != 15) { fprintf(stderr, "%s: Zeile nicht im dl_assign-Format\n", fn); exit(2); }
        if (v[0] < 0 || v[0] >= INJ_MAXSF) continue;
        for (int s = 0; s < 4; s++) { ix_user[v[0]][s] = v[1 + s]; ix_mcs[v[0]][s] = v[11 + s]; }
        if (v[0] + 1 > ix_nsf) ix_nsf = v[0] + 1;
    }
    fclose(f); ix_have_assign = 1;
}
static void inj_load_expect(const char *fn)
{
    FILE *f = fopen(fn, "r"); if (!f) { perror(fn); exit(2); }
    char line[512]; int sf = -1, slot = -1; unsigned pos = 0, len = 0;
    while (fgets(line, sizeof line, f)) {
        if (line[0] == '#') {
            sf = slot = -1; pos = 0; len = 0;
            char *p;
            if (!strstr(line, "kind=dlslot")) continue;
            if ((p = strstr(line, " sf=")) || (p = strstr(line, "#sf="))) sf = atoi(p + 4);
            if ((p = strstr(line, " slot="))) slot = atoi(p + 6);
            if ((p = strstr(line, " len="))) len = atoi(p + 5);
            if (sf < 0 || sf >= INJ_MAXSF || slot < 0 || slot > 3 || len > 320) { sf = -1; continue; }
            ix_len[sf][slot] = len;
        } else if (sf >= 0 && pos < len) {
            ix_data[sf][slot][pos++] = (uint8_t)strtoul(line, NULL, 16);
        }
    }
    fclose(f); ix_have_expect = 1;
}
static int do_inject_ue(const char *infile, const char *assignfile, const char *expectfile, int mcs_fixed, int delay_hint, int nsf_limit)
{
    char extra[1024];
    int16_t *vi, *vq;
    long ns = load_i12(infile, &vi, &vq);
    if (nsf_limit > 0 && ns > (long)nsf_limit * 64 * 68) ns = (long)nsf_limit * 64 * 68;
    for (int n = 0; n < INJ_MAXSF; n++) for (int s = 0; s < 4; s++) { ix_mcs[n][s] = -1; ix_user[n][s] = 0; ix_len[n][s] = 0; }
    if (assignfile) inj_load_assign(assignfile);
    if (expectfile) inj_load_expect(expectfile);
    if (mcs_fixed < 0) mcs_fixed = 0;

    PhyUE ue = phy_ue_init(); g_ue = ue;
    MacUE mue = mac_ue_init();
    platform pf = platform_init_simulation(nfft + cp_len, 100, 0);
    register_common(ue->common);
    phy_ue_set_mac_interface(ue, inj_mac_rx_cb, mue);
    mac_ue_set_phy_interface(mue, ue);
    phy_ue_set_platform_interface(ue, pf);
    ue->userid = inj_userid;
    snprintf(extra, sizeof extra, "inject_side ue\ninject_in %s\ninject_assign %s\ninject_expect %s\ninject_mcs %d\ninject_user %d\ninject_delay_hint %d\ninject_samples %ld\n",
             tail2(infile), tail2(assignfile), tail2(expectfile), mcs_fixed, inj_userid, delay_hint, ns);
    write_cfg(ue->common, ue->fg, "inject", extra);
    f_rxf = fopen_out("r1_rxfreq.txt"); f_llr = fopen_out("r2_llr.txt"); f_dei = fopen_out("r3_fecin_soft.txt");
    f_dec = fopen_out("r4_dec_bytes.txt"); f_rxres = fopen_out("r5_result.txt");
    lx_i5 = fopen_out("i5_channels.txt");
    g_ue_c = ue->common;
    g_sd_role = sd_role_ue; sd_open();
    cap_clear(); cap_enable = 1;
    unsigned last_rxsym = ue->common->rx_symbol, last_rxsf = ue->common->rx_subframe;
    int was_synced = 0, sync_count = 0, ctrl_ok[2] = { 0, 0 }, ctrl_fail[2] = { 0, 0 };
    long nchunk = (ns + 67) / 68;
    for (g_fed = 0; g_fed < (unsigned long)nchunk; g_fed++) {
        unsigned n = g_fed / 64, sym = g_fed % 64;
        unsigned len = (ns - (long)g_fed * 68 >= 68) ? 68 : (unsigned)(ns - (long)g_fed * 68);
        float complex rx[68];
        for (unsigned i = 0; i < len; i++) rx[i] = vi[g_fed * 68 + i] / 2048.0 + _Complex_I * (vq[g_fed * 68 + i] / 2048.0);   /* pluto.c:264 */
        inj_fed_sf = n; inj_fed_sym = sym;
        long td = (long)g_fed * 68 + 67 - delay_hint;
        g_cb_sf_valid = 1;
        if (td >= 0) {
            unsigned nd = (unsigned)(td / 68) / 64, sd = (unsigned)(td / 68) % 64;
            g_cb_sf = nd;
            if (!ix_have_assign) ue->mcs_dl = mcs_fixed;
            else if (sd >= 4 && nd < INJ_MAXSF) { int s = (sd - 4) / 15; if (s > 3) s = 3; if (ix_mcs[nd][s] >= 0 && ix_user[nd][s] == inj_userid) ue->mcs_dl = ix_mcs[nd][s]; }
        } else { g_cb_sf = 0; if (!ix_have_assign) ue->mcs_dl = mcs_fixed; }
        int synced_before = ofdmframesync_is_synced(ue->fs);
        if (!synced_before) { last_rxsym = ~0u; }
        sd_feed(rx, (long)g_fed * 68, len);
        phy_ue_do_rx(ue, rx, len);
        int synced = ofdmframesync_is_synced(ue->fs);
        if (!synced_before) { last_rxsym = ue->common->rx_symbol; last_rxsf = ue->common->rx_subframe; }
        if (synced && !was_synced) {
            fprintf(f_rxres, "sync acquired while feeding sf=%u sym=%u rx_offset=%d cfo=%.6e rad/sample\n", n, sym, ue->rx_offset, ofdmframesync_get_cfo(ue->fs));
            sync_count++;
        }
        was_synced = synced;
        if (ue->common->rx_symbol != last_rxsym || ue->common->rx_subframe != last_rxsf) {
            unsigned rs = last_rxsym, rsf = last_rxsf;
            char h[160]; snprintf(h, sizeof h, "fed_sf=%u fed_sym=%u rx_subframe=%u rx_symbol=%u", n, sym, rsf, rs);
            if (rs < SUBFRAME_LEN) wr_cplx(f_rxf, h, ue->common->rxdata_f[rs], 64);
            last_rxsym = ue->common->rx_symbol; last_rxsf = ue->common->rx_subframe;
        }
        for (int i = 0; i < capn; i++) {
            cap_t *cc = &capq[i]; char h[160];
            snprintf(h, sizeof h, "fed_sf=%u fed_sym=%u", n, sym);
            if (cc->kind == C_INTLV_DEC_SOFT) { char h2[200]; snprintf(h2, sizeof h2, "%s stage=llr_demod(=deinterleaver_in)", h); wr_dec(f_llr, h2, cc->in, cc->n_in); }
            if (cc->kind == C_FEC_DEC_SOFT) {
                char h2[200]; snprintf(h2, sizeof h2, "%s stage=viterbi_in_soft dec_len=%u", h, cc->n_out); wr_dec(f_dei, h2, cc->in, cc->n_in);
                snprintf(h2, sizeof h2, "%s stage=viterbi_out", h); wr_bytes(f_dec, h2, cc->out, cc->n_out);
            }
            if (cc->kind == C_UNSCRAMBLE && (cc->n_out == 6 || cc->n_out == 3)) {      /* DLCTRL bzw. Sync-Info nach dem Descrambler */
                int isync = (cc->n_out == 3), crc = crc_of_dec(cc->out, cc->n_out);
                if (crc) ctrl_ok[isync]++; else ctrl_fail[isync]++;
                fprintf(lx_i5, "fed_sf=%u fed_sym=%u kind=%s len=%u crc_ok=%d bytes=", n, sym, isync ? "syncinfo" : "dlctrl", cc->n_out, crc);
                wr_hexline(lx_i5, cc->out, cc->n_out); fprintf(lx_i5, "\n");
            }
        }
        cap_clear();
    }
    cap_enable = 0;
    int expected = -1;
    if (ix_have_assign) { expected = 0; for (int n = 1; n < ix_nsf && (long)n * 64 * 68 < ns; n++) for (int s = 0; s < 4; s++) if (ix_mcs[n][s] >= 0) expected++; }
    fprintf(f_rxres, "slots_decoded_ok %d\nslots_failed %d\ncallbacks %d\nslots_sent_after_sf0 %d\n", rx_ok, rx_fail, rx_cb_calls, expected);
    FILE *fs = fopen_out("summary.txt");
    fprintf(fs, "inject_side ue\ninject_samples %ld\ninject_sync_count %d\n", ns, sync_count);
    fprintf(fs, "inject_dlctrl_crc_ok %d\ninject_dlctrl_crc_fail %d\ninject_syncinfo_crc_ok %d\ninject_syncinfo_crc_fail %d\n", ctrl_ok[0], ctrl_fail[0], ctrl_ok[1], ctrl_fail[1]);
    fprintf(fs, "inject_slots_crc_ok %d\ninject_slots_crc_fail %d\ninject_slots_callbacks %d\ninject_slots_expected_after_sf0 %d\ninject_slots_payload_mismatch %d\n",
            inj_crc_ok, inj_crc_fail, rx_cb_calls, expected, ix_have_expect ? inj_mismatch : -1);
    fclose(fs);
    fclose(f_rxf); fclose(f_llr); fclose(f_dei); fclose(f_dec); fclose(f_rxres); fclose(lx_i5);
    sd_close();
    printf("inject(ue): %ld Abtastwerte, sync %d, Slots CRC ok=%d fail=%d (erwartet nach sf0: %d), DLCTRL ok/fail %d/%d -> %s\n",
           ns, sync_count, inj_crc_ok, inj_crc_fail, expected, ctrl_ok[0], ctrl_fail[0], outdir);
    return 0;
}

/* ================================================================== */
/* AP-H1: synctest - ofdmframesync allein (Aufbau wie scratch/04_verify/v3_liquid.c, D04 §4.8), 12-Bit-Eingang */
static float complex st_rx[64]; static int st_nrx;
static int st_cb(float complex *X, unsigned char *p, unsigned int M, void *u)
{ (void)p; (void)M; (void)u; memcpy(st_rx, X, sizeof st_rx); st_nrx++; return 0; }
static char st_role[32];
static const char *sd_role_run(ofdmframesync q) { (void)q; return st_role; }
static int do_synctest(int nlead)
{
    char extra[256];
    PhyBS bs = phy_bs_init(); PhyCommon c = bs->common;
    snprintf(extra, sizeof extra, "nlead %d\nseed 0x%08x\n", nlead, prng_state);
    write_cfg(c, bs->fg, "synctest", extra);
    float complex s0a[68], s0b[68], s1[68], d[8][68], X[8][64];
    ofdmframegen_reset(bs->fg);
    ofdmframegen_write_S0a(bs->fg, s0a); ofdmframegen_write_S0b(bs->fg, s0b); ofdmframegen_write_S1(bs->fg, s1);
    for (int s = 0; s < 8; s++) {
        for (int k = 0; k < 64; k++) { X[s][k] = 0; if (c->pilot_sc[k] != OFDMFRAME_SCTYPE_NULL) modem_modulate(c->mcs_modem[0], prng() & 3, &X[s][k]); }
        if (s % 2 == 0) ofdmframegen_writesymbol(bs->fg, X[s], d[s]); else ofdmframegen_writesymbol_nopilot(bs->fg, X[s], d[s]);
    }
    FILE *f_in = fopen_out("x0_rxin_i12.txt"), *f_res = fopen_out("x1_sync_result.txt");
    fprintf(f_res, "# je Lauf: variant 0 ideal, 1 CFO 0.02 rad/Abtastwert, 2 Pegel 0.25, 3 S0a+S0b ohne S1 (SEEK-Raster), dann volle Praeambel\n"
                   "# expect = Index des ersten CP-Abtastwerts des Symbols nach S1; off = Rueckgabe ofdmframesync_find_data_start\n");
    g_sd_role = sd_role_run; sd_open();
    int run = 0, tot[4] = { 0 }, nosync[4] = { 0 }, bad[4] = { 0 };
    double worst_rms[4] = { 0 };
    uint32_t nz = 0x5EED1234u;
    for (int variant = 0; variant < 4; variant++) {
        int nl = (variant == 3 && nlead > 64) ? 64 : nlead;
        for (int lead = 0; lead < nl; lead++, run++) {
            int gap = (variant == 3) ? 700 : 0;
            int n = lead + (variant == 3 ? 2 * 68 + gap : 0) + 11 * 68 + 40;
            float complex *buf = calloc(n, sizeof(float complex));
            float gain = (variant == 2) ? 0.25f : 1.0f, cfo = (variant == 1) ? 0.02f : 0.0f;
            int pos = 0;
            for (int i = 0; i < n; i++) buf[i] = 0.01f * ((float)xs_uniform(&nz) - 0.5f) + 0.01f * ((float)xs_uniform(&nz) - 0.5f) * _Complex_I;
            pos = lead;
            if (variant == 3) { memcpy(buf + pos, s0a, sizeof s0a); pos += 68; memcpy(buf + pos, s0b, sizeof s0b); pos += 68; pos += gap; }
            memcpy(buf + pos, s0a, sizeof s0a); pos += 68; memcpy(buf + pos, s0b, sizeof s0b); pos += 68; memcpy(buf + pos, s1, sizeof s1); pos += 68;
            int expect = pos;
            for (int s = 0; s < 8; s++) { memcpy(buf + pos, d[s], sizeof d[s]); pos += 68; }
            fprintf(f_in, "# run=%d variant=%d lead=%d expect=%d len=%d\n", run, variant, lead, expect, n);
            for (int i = 0; i < n; i++) {
                float complex v = buf[i] * gain * cexpf(_Complex_I * cfo * i);
                int qi = ((int16_t)(8196.0 * creal(v))) >> 4, qq = ((int16_t)(8196.0 * cimag(v))) >> 4;
                buf[i] = qi / 2048.0 + _Complex_I * (qq / 2048.0);
                fprintf(f_in, "%d %d\n", qi, qq);
            }
            snprintf(st_role, sizeof st_role, "run%d", run);
            ofdmframesync fs = ofdmframesync_create(64, 4, 0, c->pilot_sc, st_cb, NULL);
            sd_feed(buf, 0, n);
            int off = ofdmframesync_find_data_start(fs, buf, n);
            double rms = -1.0; float cfo_est = ofdmframesync_get_cfo(fs), rssi = ofdmframesync_get_rssi(fs);
            tot[variant]++;
            if (off < 0) nosync[variant]++;
            else {
                if (off != expect) bad[variant]++;
                if (off + 68 <= n) {
                    st_nrx = 0; ofdmframesync_execute(fs, buf + off, 68);
                    if (st_nrx == 1 && off == expect) {
                        double e = 0; int cnt = 0;
                        for (int k = 0; k < 64; k++) if (c->pilot_sc[k] == OFDMFRAME_SCTYPE_DATA) { double a = cabsf(st_rx[k] - X[0][k]); e += a * a; cnt++; }
                        rms = sqrt(e / cnt); if (rms > worst_rms[variant]) worst_rms[variant] = rms;
                    }
                }
            }
            fprintf(f_res, "run=%d variant=%d lead=%d n=%d expect=%d off=%d match=%d cfo=%.9e rssi=%.9e rms=%.9e\n",
                    run, variant, lead, n, expect, off, off == expect, cfo_est, rssi, rms);
            ofdmframesync_destroy(fs); free(buf);
        }
    }
    sd_close(); fclose(f_in); fclose(f_res);
    FILE *fs = fopen_out("summary.txt");
    for (int v = 0; v < 4; v++)
        fprintf(fs, "synctest_v%d_runs %d\nsynctest_v%d_nosync %d\nsynctest_v%d_index_mismatch %d\nsynctest_v%d_worst_rms_first_symbol %.6e\n",
                v, tot[v], v, nosync[v], v, bad[v], v, worst_rms[v]);
    fprintf(fs, "synctest_v012_runs %d\nsynctest_v012_failed %d\n", tot[0] + tot[1] + tot[2], nosync[0] + nosync[1] + nosync[2] + bad[0] + bad[1] + bad[2]);
    fclose(fs);
    printf("synctest: Laeufe %d/%d/%d/%d, kein Sync %d/%d/%d/%d, Index falsch %d/%d/%d/%d -> %s\n", tot[0], tot[1], tot[2], tot[3],
           nosync[0], nosync[1], nosync[2], nosync[3], bad[0], bad[1], bad[2], bad[3], outdir);
    return 0;
}

/* ================================================================== */
/* AP-H1: vitstress - stark gestörte Softbit-Blöcke -> fec_decode_soft, Vergleich mit vit_model
 * (skalares Modell der NEON/SSE2-Arithmetik des libfec-Forks, D04 §6.5; aus scratch/04_verify/v3_liquid.c) */
static void vit_model(const unsigned char *syms, unsigned nbits_data, unsigned char *out)
{
    unsigned steps = nbits_data + 6; unsigned char old[64], nw[64]; uint64_t *dec = malloc(steps * sizeof(uint64_t)); unsigned t, s;
    for (s = 0; s < 64; s++) old[s] = 63;
    old[0] = 0;
    for (t = 0; t < steps; t++) {
        unsigned char sym0 = syms[2 * t], sym1 = syms[2 * t + 1]; uint64_t dd = 0;
        for (s = 0; s < 32; s++) {
            unsigned b0 = __builtin_parity((2 * s) & 0x6d) ? 255 : 0, b1 = __builtin_parity((2 * s) & 0x4f) ? 255 : 0;
            unsigned char metric = (((b0 ^ sym0) + (b1 ^ sym1) + 1) >> 1) >> 4; unsigned char mm = 15 - metric;
            unsigned char m0 = old[s] + metric, m1 = old[s + 32] + mm, m2 = old[s] + mm, m3 = old[s + 32] + metric;
            int d0 = (int8_t)(unsigned char)(m0 - m1) > 0, d1 = (int8_t)(unsigned char)(m2 - m3) > 0;
            nw[2 * s] = d0 ? m1 : m0; nw[2 * s + 1] = d1 ? m3 : m2; dd |= ((uint64_t)d0 << (2 * s)) | ((uint64_t)d1 << (2 * s + 1));
        }
        dec[t] = dd; memcpy(old, nw, 64);
    }
    unsigned endstate = 0; unsigned nb = nbits_data; memset(out, 0, nbits_data / 8);
    while (nb-- != 0) { unsigned k = (dec[nb + 6] >> (endstate >> 2)) & 1; endstate = (endstate >> 1) | (k << 7); out[nb >> 3] = endstate; }
    free(dec);
}
static int do_vitstress(int nblk)
{
    char extra[128], name[96], h[200];
    PhyBS bs = phy_bs_init(); PhyCommon c = bs->common;
    snprintf(extra, sizeof extra, "nblk %d\nseed 0x%08x\n", nblk, prng_state);
    write_cfg(c, bs->fg, "vitstress", extra);
    FILE *fs = fopen_out("summary.txt");
    long tot_blk = 0, tot_diff = 0, tot_biterr = 0, tot_bits = 0;
    uint32_t nz = 0x0BADC0DEu;
    for (int cfg = 0; cfg < NUM_MCS_SCHEMES + 2; cfg++) {
        unsigned n; fec q; fec_scheme sc; const char *kind;
        if (cfg < NUM_MCS_SCHEMES) { n = get_tbs_size(c, cfg) / 8; q = c->mcs_fec[cfg]; sc = c->mcs_fec_scheme[cfg]; kind = "mcs"; snprintf(name, sizeof name, "vit_mcs%d", cfg); }
        else { n = (cfg == NUM_MCS_SCHEMES) ? 3 : 6; q = c->fec_ctrl; sc = LIQUID_FEC_CONV_V27; kind = "ctrl"; snprintf(name, sizeof name, "vit_ctrl%u", n); }
        unsigned en = fec_get_enc_msg_length(sc, n);
        char fn[128];
        snprintf(fn, sizeof fn, "%s_msg_bytes.txt", name); FILE *f_msg = fopen_out(fn);
        snprintf(fn, sizeof fn, "%s_in_soft.txt", name);   FILE *f_in = fopen_out(fn);
        snprintf(fn, sizeof fn, "%s_out_bytes.txt", name); FILE *f_out = fopen_out(fn);
        unsigned char *msg = malloc(n), *enc = malloc(en), *soft = malloc(8 * en), *o1 = malloc(n), *o2 = malloc(n), *full = malloc(2 * (8 * n + 6));
        long diff = 0, biterr = 0, errblk = 0;
        for (int t = 0; t < nblk; t++) {
            for (unsigned i = 0; i < n; i++) msg[i] = prng() & 0xFF;
            fec_encode(q, n, msg, enc);
            double sigma = 40.0 + 12.0 * (t % 10);
            int pure_noise = (t % 50 == 49), erasures = (t % 7 == 3);
            for (unsigned i = 0; i < 8 * en; i++) {
                int b = (enc[i / 8] >> (7 - i % 8)) & 1; double a, bb; xs_gauss2(&nz, &a, &bb);
                int v = (b ? 200 : 55) + (int)lrint(sigma * a);
                if (v < 0) v = 0;
                if (v > 255) v = 255;
                if (pure_noise) v = xs32(&nz) & 0xFF;
                else if (erasures && (xs32(&nz) % 20) == 0) v = 127;
                soft[i] = v;
            }
            fec_decode_soft(q, n, soft, o1);
            if (sc == LIQUID_FEC_CONV_V27) memcpy(full, soft, 2 * (8 * n + 6));
            else {                                      /* Depunktierung r=3/4, Matrix [1 1 0; 1 0 1], Lücken = 127 */
                unsigned k = 0, pc = 0; static const int pm[2][3] = { { 1, 1, 0 }, { 1, 0, 1 } };
                for (unsigned b = 0; b < 8 * n + 6; b++) { for (int r = 0; r < 2; r++) full[2 * b + r] = pm[r][pc] ? soft[k++] : 127; pc = (pc + 1) % 3; }
            }
            vit_model(full, 8 * n, o2);
            if (memcmp(o1, o2, n)) diff++;
            long be = 0; for (unsigned i = 0; i < n; i++) be += __builtin_popcount(o1[i] ^ msg[i]);
            biterr += be; if (be) errblk++;
            snprintf(h, sizeof h, "blk=%d set=%s mcs=%d sigma=%.0f noise=%d erasures=%d dec_len=%u", t, name + 4, cfg < NUM_MCS_SCHEMES ? cfg : -1, sigma, pure_noise, erasures, n);
            wr_bytes(f_msg, h, msg, n); wr_dec(f_in, h, soft, 8 * en); wr_bytes(f_out, h, o1, n);
        }
        fprintf(fs, "%s_blocks %d\n%s_dec_bytes %u\n%s_soft_per_block %u\n%s_model_mismatch %ld\n%s_blocks_with_biterr %ld\n%s_biterr_lib %ld\n",
                name, nblk, name, n, name, 8 * en, name, diff, name, errblk, name, biterr);
        tot_blk += nblk; tot_diff += diff; tot_biterr += biterr; tot_bits += (long)nblk * 8 * n;
        free(msg); free(enc); free(soft); free(o1); free(o2); free(full);
        fclose(f_msg); fclose(f_in); fclose(f_out);
    }
    fprintf(fs, "vit_total_blocks %ld\nvit_total_model_mismatch %ld\nvit_total_biterr_lib %ld\nvit_total_bits %ld\n", tot_blk, tot_diff, tot_biterr, tot_bits);
    fclose(fs);
    printf("vitstress: %ld Bloecke, vit_model abweichend: %ld, Bitfehler der Bibliothek: %ld von %ld -> %s\n", tot_blk, tot_diff, tot_biterr, tot_bits, outdir);
    return tot_diff ? 3 : 0;
}

/* ================================================================== */
/* AP-H1: demap - Punkte -> modem_demodulate_soft je Modulation        */
static int do_demap(int npts)
{
    char extra[128], fn[96];
    PhyBS bs = phy_bs_init(); PhyCommon c = bs->common;
    snprintf(extra, sizeof extra, "npts %d\n", npts);
    write_cfg(c, bs->fg, "demap", extra);
    const char *names[4] = { "qpsk", "qam16", "qam64", "qam256" }; int mcsidx[4] = { 0, 2, 4, 6 };
    uint32_t nz = 0xD3A99E57u;
    FILE *fs = fopen_out("summary.txt");
    for (int t = 0; t < 4; t++) {
        modem md = c->mcs_modem[mcsidx[t]]; unsigned bps = modem_get_bps(md);
        snprintf(fn, sizeof fn, "dem_%s_in.txt", names[t]);  FILE *f_in = fopen_out(fn);
        snprintf(fn, sizeof fn, "dem_%s_llr.txt", names[t]); FILE *f_llr = fopen_out(fn);
        snprintf(fn, sizeof fn, "dem_%s_sym.txt", names[t]); FILE *f_sym = fopen_out(fn);
        fprintf(f_in, "# mod=%s bps=%u len=%d\n", names[t], bps, npts);
        fprintf(f_llr, "# mod=%s bps=%u len=%d\n", names[t], bps, npts * (int)bps);
        fprintf(f_sym, "# mod=%s bps=%u len=%d\n", names[t], bps, npts);
        unsigned long hist[3] = { 0, 0, 0 };
        for (int i = 0; i < npts; i++) {
            float complex r;
            if (i < npts / 2) r = (float)(3.0 * xs_uniform(&nz) - 1.5) + (float)(3.0 * xs_uniform(&nz) - 1.5) * _Complex_I;   /* gleichverteilt in [-1.5,1.5]^2 */
            else {                                                                                                      /* Konstellationspunkt + Rauschen */
                static const double sg[4] = { 0.02, 0.05, 0.1, 0.2 };
                float complex y; double a, b; modem_modulate(md, xs32(&nz) & ((1u << bps) - 1), &y); xs_gauss2(&nz, &a, &b);
                r = (float)(creal(y) + sg[i % 4] * a) + (float)(cimag(y) + sg[i % 4] * b) * _Complex_I;
            }
            unsigned s; unsigned char soft[8];
            modem_demodulate_soft(md, r, &s, soft);
            fprintf(f_in, "%.9e %.9e\n", crealf(r), cimagf(r));
            for (unsigned k = 0; k < bps; k++) { fprintf(f_llr, "%u\n", soft[k]); hist[soft[k] == 0 ? 0 : soft[k] == 255 ? 2 : 1]++; }
            fprintf(f_sym, "%u\n", s);
        }
        fprintf(fs, "dem_%s_points %d\ndem_%s_bps %u\ndem_%s_llr_eq0 %lu\ndem_%s_llr_mid %lu\ndem_%s_llr_eq255 %lu\n",
                names[t], npts, names[t], bps, names[t], hist[0], names[t], hist[1], names[t], hist[2]);
        fclose(f_in); fclose(f_llr); fclose(f_sym);
    }
    fclose(fs);
    printf("demap: 4 Modulationen x %d Punkte -> %s\n", npts, outdir);
    return 0;
}

/* ================================================================== */
int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s tables|dl|ul|rach|loop <outdir> [--mcs N|mix] [--nsf N] [--seed S] [--noloop] [--noperturb]\n", argv[0]);
        fprintf(stderr, "       %s inject <outdir> --in <i12.txt> [--side ue|bs] [--assign F] [--expect F] [--mcs N] [--user U] [--delay D] [--nsf N]\n"
                        "       %s synctest <outdir> [--nlead N] | vitstress <outdir> [--nblk N] | demap <outdir> [--npts N]\n"
                        "       Zusatz (dl/loop/inject): [--delay D] [--cfo W] [--gain G] [--snr S] [--chseed X] [--chphase P] [--syncdump] [--ext] [--lean]\n",
                argv[0], argv[0]);
        return 1;
    }
    const char *mode = argv[1];
    /* AP-H1: Für alle Erweiterungen wird der glibc-tcache abgeschaltet (Neustart mit GLIBC_TUNABLES), weil
     * M_PERTURB bei tcache-Treffern nicht wirkt und die von phy_demod_soft nicht geschriebenen Softbits sonst
     * vom Heap-Verlauf abhängen. Die Modi/Optionen von vor AP-H1 laufen unverändert (kein Neustart). */
    {
        static const char *extopt[] = { "--delay", "--cfo", "--gain", "--snr", "--chseed", "--chphase", "--syncdump", "--ext", "--lean", NULL };
        int ext_used = !strcmp(mode, "inject") || !strcmp(mode, "synctest") || !strcmp(mode, "vitstress") || !strcmp(mode, "demap");
        for (int i = 3; i < argc && !ext_used; i++) for (int k = 0; extopt[k]; k++) if (!strcmp(argv[i], extopt[k])) ext_used = 1;
        if (ext_used && !getenv("HNAP_VECDUMP_NOTCACHE")) {
            setenv("HNAP_VECDUMP_NOTCACHE", "1", 1);
            setenv("GLIBC_TUNABLES", "glibc.malloc.tcache_count=0", 1);
            execv("/proc/self/exe", argv);
            perror("execv /proc/self/exe"); return 2;
        }
    }
    snprintf(outdir, sizeof outdir, "%s", argv[2]);
    mkdir(outdir, 0775);
    int mcs = -1, nsf = 16, loop = 1, perturb = 1;
    /* AP-H1 */
    const char *inj_in = NULL, *inj_assign = NULL, *inj_expect = NULL, *inj_side = "ue";
    int nsf_given = 0, nlead = 330, nblk = 2000, npts = 400000;
    for (int i = 3; i < argc; i++) {
        if (!strcmp(argv[i], "--delay") && i + 1 < argc) { chopt.delay = atoi(argv[++i]); chopt.set = 1; continue; }
        if (!strcmp(argv[i], "--cfo") && i + 1 < argc) { chopt.cfo = atof(argv[++i]); chopt.set = 1; continue; }
        if (!strcmp(argv[i], "--gain") && i + 1 < argc) { chopt.gain = atof(argv[++i]); chopt.set = 1; continue; }
        if (!strcmp(argv[i], "--snr") && i + 1 < argc) { chopt.snr_db = atof(argv[++i]); chopt.set = 1; continue; }
        if (!strcmp(argv[i], "--chseed") && i + 1 < argc) { chopt.seed = strtoul(argv[++i], NULL, 0); continue; }
        if (!strcmp(argv[i], "--chphase") && i + 1 < argc) { chopt.phase = atof(argv[++i]); chopt.set = 1; continue; }
        if (!strcmp(argv[i], "--syncdump")) { g_syncdump = 1; continue; }
        if (!strcmp(argv[i], "--ext")) { g_ext = 1; continue; }
        if (!strcmp(argv[i], "--lean")) { g_lean = 1; continue; }
        if (!strcmp(argv[i], "--in") && i + 1 < argc) { inj_in = argv[++i]; continue; }
        if (!strcmp(argv[i], "--assign") && i + 1 < argc) { inj_assign = argv[++i]; continue; }
        if (!strcmp(argv[i], "--expect") && i + 1 < argc) { inj_expect = argv[++i]; continue; }
        if (!strcmp(argv[i], "--side") && i + 1 < argc) { inj_side = argv[++i]; continue; }
        if (!strcmp(argv[i], "--user") && i + 1 < argc) { inj_userid = atoi(argv[++i]); continue; }
        if (!strcmp(argv[i], "--nlead") && i + 1 < argc) { nlead = atoi(argv[++i]); continue; }
        if (!strcmp(argv[i], "--nblk") && i + 1 < argc) { nblk = atoi(argv[++i]); continue; }
        if (!strcmp(argv[i], "--npts") && i + 1 < argc) { npts = atoi(argv[++i]); continue; }
        if (!strcmp(argv[i], "--nsf")) nsf_given = 1;
        if (!strcmp(argv[i], "--mcs") && i + 1 < argc) { i++; mcs = strcmp(argv[i], "mix") ? atoi(argv[i]) : -1; }
        else if (!strcmp(argv[i], "--nsf") && i + 1 < argc) nsf = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) prng_state = strtoul(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--noloop")) loop = 0;
        else if (!strcmp(argv[i], "--noperturb")) perturb = 0;
        else { fprintf(stderr, "unbekannte Option %s\n", argv[i]); return 1; }
    }
    if (chopt.set && (chopt.delay < 0 || chopt.delay >= CH_MAXDELAY || !(chopt.gain > 0))) { fprintf(stderr, "Kanal-Parameter ausserhalb des Bereichs\n"); return 1; }
    if (!strcmp(mode, "loop")) {
        if (perturb) mallopt(M_PERTURB, 0x80);
        srand(1); global_log_level = WARN; phy_config_default_64(); must_cfg();
        return do_loop(mcs, nsf, NULL);
    }
    /* AP-H1: neue Modi */
    if (!strcmp(mode, "inject") || !strcmp(mode, "synctest") || !strcmp(mode, "vitstress") || !strcmp(mode, "demap")) {
        if (prng_state == 0 || mcs >= NUM_MCS_SCHEMES) { fprintf(stderr, "Parameter ausserhalb des Bereichs\n"); return 1; }
        if (perturb) mallopt(M_PERTURB, 0x80);
        srand(1); global_log_level = WARN; phy_config_default_64(); must_cfg();
        if (!strcmp(mode, "synctest")) { g_syncdump = 1; return do_synctest(nlead); }
        if (!strcmp(mode, "vitstress")) return do_vitstress(nblk);
        if (!strcmp(mode, "demap")) return do_demap(npts);
        if (!inj_in) { fprintf(stderr, "inject: --in <datei> fehlt\n"); return 1; }
        if (!strcmp(inj_side, "bs")) {
            if (chopt.set) { fprintf(stderr, "inject --side bs: Kanal-Optionen sind hier nicht zulaessig\n"); return 1; }
            return do_loop(mcs, nsf_given ? nsf : 1 << 20, inj_in);
        }
        if (strcmp(inj_side, "ue")) { fprintf(stderr, "inject: --side ue|bs\n"); return 1; }
        return do_inject_ue(inj_in, inj_assign, inj_expect, mcs, chopt.delay, nsf_given ? nsf : 0);
    }
    if (nsf < 1 || nsf > MAXSF - 1 || mcs >= NUM_MCS_SCHEMES || prng_state == 0) { fprintf(stderr, "Parameter außerhalb des Bereichs\n"); return 1; }
    /* phy_demod_soft() (phy_common.c:164-166) lässt die letzten bps Softbits des malloc-Puffers
     * unbeschrieben. Damit die RX-Vektoren reproduzierbar sind, wird frisch allokierter Speicher
     * auf 0x7F (= LIQUID_SOFTBIT_ERASURE, 127) gesetzt: M_PERTURB=0x80 -> malloc-Inhalt = ~0x80. */
    if (perturb) mallopt(M_PERTURB, 0x80);
    srand(1);                       /* rand() in lchan_calc_crc / rachuserid deterministisch */
    global_log_level = WARN;
    phy_config_default_64();
    must_cfg();
    if (!strcmp(mode, "tables")) return do_tables();
    if (!strcmp(mode, "dl"))     return do_dl(mcs, nsf, loop);
    if (!strcmp(mode, "ul"))     return do_ul(mcs, nsf, 0);
    if (!strcmp(mode, "rach"))   return do_ul(mcs, 1, 1);
    fprintf(stderr, "unbekannter Modus %s\n", mode);
    return 1;
}
