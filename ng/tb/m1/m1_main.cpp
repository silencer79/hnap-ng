// m1_main.cpp - Verilator-Rahmen der Generalprobe M1 (ng/tb/m1): PS-Software aus fpga_ng/sw gegen zwei Kerne ng_core
//
// Instanz 0 = Basisstation, Instanz 1 = Endgerät (tb_m1.v). Die Software jeder Instanz läuft als Koroutine
// (ucontext) und greift nur über fpga_ng/sw/pl_io.h zu (pl_io_sim.cpp: echte AXI4-Lite-Zugriffe, Interrupt = irq_o).
// Abtastwerte: Kernbetrieb ohne Ratenwandler, ein gemeinsames Strobe-Raster (128 Takte fest oder 390/391 im Wechsel),
// Kanal je Richtung bei 256 kS/s (fpga_ng/tb/common/chan_model: Verzögerung, Frequenzablage, Pegel, Rauschen).
// Übersetzt mit -DMODE_TOP (tb_m1.v mit M1_TOP: zwei ng_top): Wandlerseite l_clk (20 MHz bei cps = 160, 8,192 MHz bei
// cps = 390), adc_valid/dac_valid alle 4 l_clk-Takte (2,048 MS/s), Kanal DAC -> ADC bei 2,048 MS/s.
// Vorlagen: fpga_ng/tb/ap40/ap40_main.cpp (Kernbetrieb, Kanal) und fpga_ng/tb/ap50/ap50_main.cpp (Software-Naht).
//
// Bewertet wird hier nichts. Ausgaben (Präfix out=):
//   <out>.log         Mitschrift, je Zeile "<Takt> <Art> ..." (Ereignisse beider Kerne und der Software)
//   <out>.bs_tx.bin   Sendeabtastwerte der BS am Kernausgang: je tx_stb {s32 Sendeposition, s16 I, s16 Q};
//                     Sendeposition = (K·64 + Symbol)·68 + Abtastwert der Sendezeitbasis beim tb_stb davor
//   <out>.ue_tx.bin   dasselbe für das UE
//   <out>.ue_rx.bin   Empfangsabtastwerte des UE am Kern: je tb_stb {u32 t_abs[31:0], s16 I, s16 Q}
//   <out>.bs_rx.bin   dasselbe für die BS
// Aufruf: Vtb key=value ...   (Schlüssel siehe Cfg)
#include <verilated.h>
#include "Vtb.h"

#include <ucontext.h>
#include <unistd.h>

#include <cmath>
#include <complex>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "chan_model.h"
#include "m1_int.h"

typedef std::complex<double> cplx;

// ================================================================================================ Konfiguration
struct Cfg {
    std::string scen = "muster", out = "out", romdir = ".";
    int stufe = 2;
#ifdef MODE_TOP
    int cps = 160;              // 160 (l_clk 20 MHz) oder 390 (l_clk 8,192 MHz = 390,625 Takte je Abtastwert)
#else
    int cps = 128;              // 128 fest oder 390 (390/391 im Wechsel)
#endif
    double delay = 3.0;         // Verzögerung je Richtung in Abtastwerten 256 kS/s (>= 1)
    double cfo_hz = 0.0;        // Frequenzablage DL (+) / UL (-) in Hz
    double gain = 1.0;
    double snr = 300.0;         // dB bezogen auf ein voll belegtes Symbol (8196^2), >= 300: ohne Rauschen
    uint64_t seed = 1;
    int max_sf = 48;            // Lauf endet nach so vielen Unterrahmen der BS-Sendezeitbasis
    int rx_off = 17, ul_off = 17;   // Laufzeit des Sendetiefpasses G33 (einbau_m1.md §5)
    int n_cap = 0;
    int ptt_tail = 34;
    int ng_cfg = 0x302;         // NG_CFG der Software (Betriebswert 0x302)
    double cfo_step_hz = 0.0;   // Sprung der Frequenzablage (DL +, UL -) ...
    int cfo_step_sf = -1;       // ... ab diesem Unterrahmen der BS-Sendezeitbasis (-1: kein Sprung)
    int cfo_step_sym = 0;       // ... und diesem Symbol
};
static Cfg C;

static void parse_args(int argc, char **argv)
{
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a.size() && a[0] == '+') continue;
        size_t e = a.find('=');
        if (e == std::string::npos) { fprintf(stderr, "Argument ohne '=': %s\n", a.c_str()); exit(2); }
        std::string k = a.substr(0, e), v = a.substr(e + 1);
        if (k == "scen") C.scen = v;
        else if (k == "out") C.out = v;
        else if (k == "romdir") C.romdir = v;
        else if (k == "stufe") C.stufe = atoi(v.c_str());
        else if (k == "cps") C.cps = atoi(v.c_str());
        else if (k == "delay") C.delay = atof(v.c_str());
        else if (k == "cfo_hz") C.cfo_hz = atof(v.c_str());
        else if (k == "gain") C.gain = atof(v.c_str());
        else if (k == "snr") C.snr = atof(v.c_str());
        else if (k == "seed") C.seed = strtoull(v.c_str(), 0, 0);
        else if (k == "max_sf") C.max_sf = atoi(v.c_str());
        else if (k == "rx_off") C.rx_off = atoi(v.c_str());
        else if (k == "ul_off") C.ul_off = atoi(v.c_str());
        else if (k == "n_cap") C.n_cap = atoi(v.c_str());
        else if (k == "ptt_tail") C.ptt_tail = atoi(v.c_str());
        else if (k == "ng_cfg") C.ng_cfg = int(strtol(v.c_str(), 0, 0));
        else if (k == "cfo_step_hz") C.cfo_step_hz = atof(v.c_str());
        else if (k == "cfo_step_sf") C.cfo_step_sf = atoi(v.c_str());
        else if (k == "cfo_step_sym") C.cfo_step_sym = atoi(v.c_str());
        else { fprintf(stderr, "unbekannter Schlüssel %s\n", k.c_str()); exit(2); }
    }
}

// ================================================================================================ Modell, Mitschrift
static VerilatedContext *ctxp;
static Vtb *top;
static uint64_t cyc = 0;
static FILE *LG = nullptr;
static bool stop_req = false;
static std::string stop_why;
static uint64_t rnd_state = 0x9E3779B97F4A7C15ull;

extern "C" uint64_t sim_cycle(void) { return cyc; }
// Zeitmaßstab der Software: HNAP-Zeit, 1 us = 0,256 Abtastwerte 256 kS/s = 0,256 · cps Takte (390: 390,625 -> 100)
double sim_clk_per_us() { return (C.cps == 390) ? 100.0 : 0.256 * double(C.cps); }
extern "C" void sim_log(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fprintf(LG, "%llu ", (unsigned long long)cyc);
    vfprintf(LG, fmt, ap);
    fputc('\n', LG);
    va_end(ap);
}
extern "C" void sim_request_stop(const char *why)
{
    if (!stop_req) { stop_req = true; stop_why = why; sim_log("STOP %s", why); }
}
extern "C" uint32_t sim_rnd(void)
{
    rnd_state ^= rnd_state << 13;
    rnd_state ^= rnd_state >> 7;
    rnd_state ^= rnd_state << 17;
    return uint32_t(rnd_state >> 16);
}

template <class T> static inline uint64_t getf(const T &v, int lsb, int w)
{
    return (uint64_t(v) >> lsb) & ((w >= 64) ? ~0ull : ((1ull << w) - 1));
}
template <class T> static inline void setf(T &v, int lsb, int w, uint64_t x)
{
    uint64_t m = ((w >= 64) ? ~0ull : ((1ull << w) - 1)) << lsb;
    v = T((uint64_t(v) & ~m) | ((x << lsb) & m));
}
static inline int sx(uint64_t v, int w) { return int(int64_t(v << (64 - w)) >> (64 - w)); }

// ================================================================================================ AXI-Master
struct Axi {
    int st = 0;
    bool awv = false, wv = false, arv = false, done = false;
    uint32_t addr = 0, data = 0, rdata = 0;
    int resp = 0;
    bool hs_aw = false, hs_w = false, hs_b = false, hs_ar = false, hs_r = false;
    uint64_t t0 = 0, n_ops = 0, max_lat = 0, n_slverr = 0;
};
static Axi AX[2];

static void axi_drive(int k)
{
    Axi &a = AX[k];
    setf(top->awaddr, 18 * k, 18, a.addr);
    setf(top->araddr, 18 * k, 18, a.addr);
    setf(top->wdata, 32 * k, 32, a.data);
    setf(top->wstrb, 4 * k, 4, 0xF);
    setf(top->awvalid, k, 1, a.awv);
    setf(top->wvalid, k, 1, a.wv);
    setf(top->arvalid, k, 1, a.arv);
    setf(top->bready, k, 1, 1);
    setf(top->rready, k, 1, 1);
}
static void axi_pre(int k)
{
    Axi &a = AX[k];
    a.hs_aw = a.awv && getf(top->awready, k, 1);
    a.hs_w = a.wv && getf(top->wready, k, 1);
    a.hs_ar = a.arv && getf(top->arready, k, 1);
    a.hs_b = (a.st == 1) && getf(top->bvalid, k, 1);
    a.hs_r = (a.st == 2) && getf(top->rvalid, k, 1);
    if (a.hs_r) { a.rdata = uint32_t(getf(top->rdata, 32 * k, 32)); a.resp = int(getf(top->rresp, 2 * k, 2)); }
    if (a.hs_b) a.resp = int(getf(top->bresp, 2 * k, 2));
}
static void axi_post(int k)
{
    Axi &a = AX[k];
    if (a.hs_aw) a.awv = false;
    if (a.hs_w) a.wv = false;
    if (a.hs_ar) a.arv = false;
    if ((a.st == 1 && a.hs_b) || (a.st == 2 && a.hs_r)) {
        a.st = 0;
        a.done = true;
        uint64_t lat = cyc - a.t0;
        if (lat > a.max_lat) a.max_lat = lat;
        if (a.resp != 0) a.n_slverr++;
    }
    axi_drive(k);
}

// ================================================================================================ Koroutinen
struct Sw {
    ucontext_t ctx;
    std::vector<char> stack;
    enum { RUN, WOP, WIRQ, WCYC, DONE } st = RUN;
    uint64_t wake = 0, lim = 0;
    int op = 0, irq_res = 0;
    uint32_t addr = 0, data = 0, res = 0;
    int resp = 0;
};
static Sw SW[2];
static ucontext_t main_ctx;
static int cur = 0;

static void sw_yield() { swapcontext(&SW[cur].ctx, &main_ctx); }
static bool watched(uint32_t a)       // Register und USERTAB; TXMEM/SYMTAB/Ringe nicht (zu viele Zugriffe)
{
    return a < 0x200 || (a >= 0x3000 && a < 0x4000);
}
uint32_t sw_rd(int k, uint32_t a)
{
    Sw &s = SW[k];
    s.op = 2; s.addr = a; s.st = Sw::WOP;
    sw_yield();
    if (a == 0x000 || a == 0x004 || a == 0x008 || a == 0x04C || a == 0x150 || a == 0x128 || a == 0x12C || a == 0x138)
        fprintf(LG, "%llu R %d %05x %08x\n", (unsigned long long)cyc, k, a, s.res);
    return s.res;
}
void sw_wr(int k, uint32_t a, uint32_t d)
{
    Sw &s = SW[k];
    s.op = 1; s.addr = a; s.data = d; s.st = Sw::WOP;
    sw_yield();
    if (watched(a))   // Zeitpunkt nach der Antwort, mit der Sendezeitbasis der Instanz
        fprintf(LG, "%llu W %d %05x %08x %u %u %u %u\n", (unsigned long long)cyc, k, a, d,
                (unsigned)getf(top->d_tx_frame, 16 * k, 16), (unsigned)getf(top->d_tx_sf, 3 * k, 3),
                (unsigned)getf(top->d_tx_sym, 6 * k, 6), (unsigned)getf(top->d_tx_smp, 7 * k, 7));
}
int sw_wait_irq(int k, uint64_t lim)
{
    Sw &s = SW[k];
    s.st = Sw::WIRQ;
    s.lim = lim ? cyc + lim : 0;
    sw_yield();
    return s.irq_res;
}
void sw_wait_cyc(int k, uint64_t n)
{
    Sw &s = SW[k];
    s.st = Sw::WCYC;
    s.wake = cyc + n;
    sw_yield();
}
static void tramp0() { glue_sw_main(0); SW[0].st = Sw::DONE; swapcontext(&SW[0].ctx, &main_ctx); }
static void tramp1() { glue_sw_main(1); SW[1].st = Sw::DONE; swapcontext(&SW[1].ctx, &main_ctx); }
static void sw_start(int k)
{
    Sw &s = SW[k];
    s.stack.assign(8 << 20, 0);
    getcontext(&s.ctx);
    s.ctx.uc_stack.ss_sp = s.stack.data();
    s.ctx.uc_stack.ss_size = s.stack.size();
    s.ctx.uc_link = &main_ctx;
    makecontext(&s.ctx, k ? tramp1 : tramp0, 0);
    s.st = Sw::RUN;
}

// ================================================================================================ Abtastwerte
static bool go = false;
static std::vector<ChanModel *> chan;       // [0] BS -> UE (DL), [1] UE -> BS (UL)
static cplx last_tx[2];
static bool have_tx[2] = {false, false};
static int stb_cnt = 0, stb_phase = 0;
static uint64_t n_stb = 0;
static FILE *F_TX[2] = {nullptr, nullptr}, *F_RX[2] = {nullptr, nullptr};
static int32_t tx_pos[2] = {0, 0};
static bool tx_pos_ok[2] = {false, false};
static uint64_t ant_cyc[2] = {0, 0};
static bool ant_seen[2] = {false, false};
static bool step_on = false;                // Sprung der Frequenzablage aktiv
static double step_ph = 0.0;

struct Mon {
    uint64_t err[8] = {0}, rxq_ovf = 0, errvec = 0, tb_lost = 0, n_txsmp = 0, n_rxsmp = 0, tx_sat = 0;
    uint64_t sync_gain = 0, sync_loss = 0, rach = 0, dlctrl = 0, syncinfo = 0, epoch = 0, jump_big = 0, lat = 0, ra_done = 0;
    uint64_t sy_seek = 0, sy_detect = 0, sy_s1 = 0, sy_acq = 0, sy_reset = 0;
    uint64_t n_st = 0, n_ld = 0, n_eq = 0, n_bj = 0, n_cell = 0;
    uint32_t errvec_or = 0, ctxv = 0;
    int lat_min = 1 << 30, lat_max = -1;      // Takte ant_stb -> tx_stb
};
static Mon MO[2];
static long bs_k = -1;
static int bs_sym = 0;
extern "C" long sim_bs_k(void) { return bs_k; }
extern "C" int sim_bs_sym(void) { return bs_sym; }

static inline int clip16(double v)
{
    long x = lround(v);
    if (x > 32767) x = 32767;
    if (x < -32768) x = -32768;
    return int(x);
}
static void wr_rec(FILE *f, uint32_t a, int i, int q)
{
    struct { uint32_t a; int16_t i, q; } r = {a, int16_t(i), int16_t(q)};
    fwrite(&r, sizeof r, 1, f);
}

#ifdef MODE_TOP
static uint64_t l_cyc = 0, n_adc = 0;
static std::vector<cplx> q_dac[2];
static size_t q_rd[2] = {0, 0};
static inline int clip12(double v)
{
    long x = lround(v);
    if (x > 2047) x = 2047;
    if (x < -2048) x = -2048;
    return int(x);
}
// l_clk-Raster wie fpga_ng/tb/ap50/ap50_main.cpp: adc_valid in Takt 0, dac_valid in Takt 2 jedes 4er-Rahmens
static void l_post()
{
    int ph = int(l_cyc & 3);
    if (ph == 2 && go) {                 // an dieser Flanke war dac_valid = 1: DAC-Wert je Instanz (12 bit in [15:4])
        for (int k = 0; k < 2; ++k)
            q_dac[k].push_back(cplx(sx(getf(top->dac_i, 16 * k, 16), 16) >> 4, sx(getf(top->dac_q, 16 * k, 16), 16) >> 4));
    }
    int nph = int((l_cyc + 1) & 3);
    top->dac_valid = (nph == 2) ? 3 : 0;
    top->adc_valid = 0;
    if (nph == 0 && go) {
        cplx x[2];
        for (int k = 0; k < 2; ++k) {
            x[k] = cplx(0, 0);
            if (q_rd[k] < q_dac[k].size()) x[k] = q_dac[k][q_rd[k]++];
            if (q_rd[k] > 4096) { q_dac[k].erase(q_dac[k].begin(), q_dac[k].begin() + q_rd[k]); q_rd[k] = 0; }
        }
        cplx y[2];
        y[1] = chan[0]->step(x[0]);      // DL: BS (0) -> UE (1)
        y[0] = chan[1]->step(x[1]);      // UL: UE (1) -> BS (0)
        if (C.cfo_step_sf >= 0 && !step_on &&
            (bs_k > long(C.cfo_step_sf) || (bs_k == long(C.cfo_step_sf) && bs_sym >= C.cfo_step_sym))) {
            step_on = true;
            sim_log("CFOSTEP %.3f adc=%llu sym=%d", C.cfo_step_hz, (unsigned long long)n_adc, bs_sym);
        }
        if (step_on) {
            y[1] *= std::polar(1.0, step_ph);
            y[0] *= std::polar(1.0, -step_ph);
            step_ph += 2.0 * M_PI * C.cfo_step_hz / 2048000.0;
            if (step_ph > M_PI) step_ph -= 2.0 * M_PI;
            if (step_ph < -M_PI) step_ph += 2.0 * M_PI;
        }
        for (int k = 0; k < 2; ++k) {
            int vi = clip12(y[k].real()), vq = clip12(y[k].imag());
            setf(top->adc_i, 16 * k, 16, uint16_t((vi & 0xFFF) | 0xA000));   // obere 4 Bit Fremdinhalt
            setf(top->adc_q, 16 * k, 16, uint16_t((vq & 0xFFF) | 0x5000));
        }
        top->adc_valid = 3;
        n_adc++;
    }
}
#endif

static void samples_post()
{
    for (int k = 0; k < 2; ++k) {
        // Sendezeitbasis beim tb_stb: Position des Abtastwerts, der mit dem folgenden tx_stb den Kern verlässt
        if (getf(top->d_tb_stb, k, 1)) {
            long fr = long(getf(top->d_tx_frame, 16 * k, 16));
            if (fr >= 32768) fr -= 65536;                    // UE-Sendezeitbasis beginnt bei Frame -1
            long kk = fr * 8 + long(getf(top->d_tx_sf, 3 * k, 3));
            tx_pos[k] = int32_t((kk * 64 + long(getf(top->d_tx_sym, 6 * k, 6))) * 68 + long(getf(top->d_tx_smp, 7 * k, 7)));
            tx_pos_ok[k] = true;
            MO[k].n_rxsmp++;
            wr_rec(F_RX[k], uint32_t(getf(top->d_t_abs, 32 * k, 32)), sx(getf(top->d_rx_i, 16 * k, 16), 16),
                   sx(getf(top->d_rx_q, 16 * k, 16), 16));
        }
        if (getf(top->d_txp_stb, k, 1) && getf(top->d_tx_sat, k, 1)) MO[k].tx_sat++;
        if (getf(top->tx_stb, k, 1)) {
            int vi = sx(getf(top->tx_i, 16 * k, 16), 16), vq = sx(getf(top->tx_q, 16 * k, 16), 16);
            last_tx[k] = cplx(vi, vq);
            have_tx[k] = true;
            MO[k].n_txsmp++;
            if (tx_pos_ok[k]) wr_rec(F_TX[k], uint32_t(tx_pos[k]), vi, vq);
            if (ant_seen[k]) {
                int d = int(cyc - ant_cyc[k]);
                if (d < MO[k].lat_min) MO[k].lat_min = d;
                if (d > MO[k].lat_max) MO[k].lat_max = d;
            }
        }
    }
#ifdef MODE_TOP
    // Abtaststrobe am Kern kommt aus hnap_rate_rx: nur beobachten (Takte ant_stb -> tx_stb)
    for (int k = 0; k < 2; ++k)
        if (getf(top->d_ant_stb, k, 1)) { ant_cyc[k] = cyc; ant_seen[k] = true; if (k == 0) n_stb++; }
    return;
#else
    top->ant_stb = 0;
    if (!go) return;
    if (stb_cnt > 0) { --stb_cnt; return; }
    int per = (C.cps == 390) ? (stb_phase ? 391 : 390) : C.cps;
    stb_phase ^= 1;
    stb_cnt = per - 1;
    cplx in0 = have_tx[0] ? last_tx[0] : cplx(0, 0);
    cplx in1 = have_tx[1] ? last_tx[1] : cplx(0, 0);
    have_tx[0] = have_tx[1] = false;
    cplx y[2];
    y[1] = chan[0]->step(in0);           // DL: Instanz 0 -> 1
    y[0] = chan[1]->step(in1);           // UL: Instanz 1 -> 0
    if (C.cfo_step_sf >= 0 && !step_on &&
        (bs_k > long(C.cfo_step_sf) || (bs_k == long(C.cfo_step_sf) && bs_sym >= C.cfo_step_sym))) {
        step_on = true;
        sim_log("CFOSTEP %.3f strobe=%llu sym=%d", C.cfo_step_hz, (unsigned long long)n_stb, bs_sym);
    }
    if (step_on) {                       // phasenstetiger Sprung: zusätzliche Drehung ab hier
        y[1] *= std::polar(1.0, step_ph);
        y[0] *= std::polar(1.0, -step_ph);
        step_ph += 2.0 * M_PI * C.cfo_step_hz / 256000.0;
        if (step_ph > M_PI) step_ph -= 2.0 * M_PI;
        if (step_ph < -M_PI) step_ph += 2.0 * M_PI;
    }
    for (int k = 0; k < 2; ++k) {
        setf(top->ant_i, 16 * k, 16, uint16_t(clip16(y[k].real())));
        setf(top->ant_q, 16 * k, 16, uint16_t(clip16(y[k].imag())));
    }
    top->ant_stb = 3;                    // liegt ab jetzt an, der Kern übernimmt es mit der nächsten Flanke
    for (int k = 0; k < 2; ++k) { ant_cyc[k] = cyc; ant_seen[k] = true; }
    n_stb++;
#endif
}

// ================================================================================================ Beobachtung
static void monitors()
{
    for (int k = 0; k < 2; ++k) {
        Mon &m = MO[k];
        unsigned f = (unsigned)getf(top->d_tx_frame, 16 * k, 16), sf = (unsigned)getf(top->d_tx_sf, 3 * k, 3);
        unsigned sy = (unsigned)getf(top->d_tx_sym, 6 * k, 6), sm = (unsigned)getf(top->d_tx_smp, 7 * k, 7);
        uint64_t e = getf(top->d_err_in, 6 * k, 6);
        if (e) {
            for (int b = 0; b < 6; ++b) if (e & (1ull << b)) m.err[b + 2]++;
            if (e & ~4ull) sim_log("ERRIN %d %02x", k, (unsigned)e);       // tx_sat (Bit 2 von err_in[7:2]) nur zählen
        }
        if (getf(top->d_rxq_ovf, k, 1)) { m.rxq_ovf++; sim_log("RXQOVF %d", k); }
        uint32_t ev = uint32_t(getf(top->d_tx_errvec, 10 * k, 10));
        if (ev) { m.errvec++; m.errvec_or |= ev; sim_log("TXERR %d %03x %u %u %u %u", k, ev, f, sf, sy, sm); }
        if (getf(top->d_lat_stb, k, 1)) {
            m.lat++;
            sim_log("LAT %d %u %02x %u %u %u %u %u %u %u", k, (unsigned)getf(top->d_lat_par, k, 1),
                    (unsigned)getf(top->d_lat_mask, 6 * k, 6), (unsigned)getf(top->d_lat_need, k, 1),
                    (unsigned)getf(top->d_lat_last, k, 1), (unsigned)getf(top->d_commit_pending, 2 * k, 2), f, sf, sy, sm);
        }
        if (getf(top->d_cj_valid, k, 1))
            sim_log("CJ %d %u %u %u %u %u %u", k, (unsigned)getf(top->d_cj_kind, 3 * k, 3),
                    (unsigned)getf(top->d_cj_stufe, 4 * k, 4), f, sf, sy, sm);
        if (getf(top->d_ue_ra_done, k, 1)) { m.ra_done++; sim_log("RADONE %d %u %u %u", k, f, sf, sy); }
        if (getf(top->d_ctx_cmd_stb, k, 1)) sim_log("CTXCMD %d %02x", k, (unsigned)getf(top->d_ctx_cmd, 6 * k, 6));
        uint32_t cv = (uint32_t)getf(top->d_ctx_valid, 16 * k, 16);
        if (cv != m.ctxv) { sim_log("CTXV %d %04x", k, cv); m.ctxv = cv; }
        if (getf(top->d_ev_sync_gain, k, 1)) { m.sync_gain++; sim_log("SYNCGAIN %d %u", k, (unsigned)getf(top->d_t_abs, 32 * k, 32)); }
        if (getf(top->d_ev_sync_loss, k, 1)) { m.sync_loss++; sim_log("SYNCLOSS %d %u", k, (unsigned)getf(top->d_t_abs, 32 * k, 32)); }
        if (getf(top->d_ev_rach, k, 1)) {
            m.rach++;
            sim_log("RACHEV %d %d", k, sx(getf(top->d_rach_timing, 16 * k, 16), 16));
        }
        if (getf(top->d_dlctrl_stb, k, 1)) {
            m.dlctrl++;
            sim_log("DLCSTB %d %08x %u %u %u", k, (unsigned)getf(top->d_ue_dlctrl, 32 * k, 32),
                    (unsigned)getf(top->d_rx_frame, 16 * k, 16), (unsigned)getf(top->d_rx_sf, 3 * k, 3),
                    (unsigned)getf(top->d_rx_sym, 6 * k, 6));
        }
        if (getf(top->d_syncinfo_stb, k, 1)) {
            m.syncinfo++;
            sim_log("SYNCINFO %d %08x %u %u", k, (unsigned)getf(top->d_ue_syncinfo, 32 * k, 32),
                    (unsigned)getf(top->d_rx_frame, 16 * k, 16), (unsigned)getf(top->d_rx_sf, 3 * k, 3));
        }
        if (getf(top->d_epoch_pl, k, 1)) { m.epoch++; sim_log("EPOCH %d %u", k, (unsigned)getf(top->d_epoch_t, 32 * k, 32)); }
        if (getf(top->d_tx_jump_big, k, 1)) { m.jump_big++; sim_log("TXJUMP %d", k); }
        if (getf(top->d_tb_lost, k, 1)) m.tb_lost++;
        // hnap_sync: Ereignisse (seek nur zählen)
        if (getf(top->d_sy_ev, k, 1)) {
            unsigned kind = (unsigned)getf(top->d_sy_kind, 3 * k, 3);
            unsigned acq = (unsigned)getf(top->d_sy_acq, k, 1), rs = (unsigned)getf(top->d_sy_reset, k, 1);
            if (kind == 0) m.sy_seek++;
            else {
                if (kind == 1) m.sy_detect++;
                if (kind == 4) { m.sy_s1++; if (acq) m.sy_acq++; if (rs) m.sy_reset++; }
                sim_log("SY %d %u %u %u %u %u %d", k, kind, (unsigned)getf(top->d_sy_n, 32 * k, 32),
                        (unsigned)getf(top->d_sy_try, 5 * k, 5), acq, rs, sx(getf(top->d_sy_cfo, 32 * k, 32), 32));
            }
        }
        // Empfangs-Ablauf je Symbol: Tafelantwort, Lader-, Entzerrer-, Backend-Auftrag
        if (getf(top->d_st_valid, k, 1)) {
            m.n_st++;
            sim_log("ST %d %u %u %03x", k, (unsigned)getf(top->d_st_sf, 3 * k, 3), (unsigned)getf(top->d_st_sym, 6 * k, 6),
                    (unsigned)getf(top->d_st_ent, 12 * k, 12));
        }
        if (getf(top->d_ld_job, k, 1)) { m.n_ld++; sim_log("LD %d", k); }
        if (getf(top->d_eq_job, k, 1)) { m.n_eq++; sim_log("EQ %d %u", k, (unsigned)getf(top->d_eq_pilot, k, 1)); }
        if (getf(top->d_eq_done, k, 1)) sim_log("EQD %d %d", k, sx(getf(top->d_eq_dtheta, 32 * k, 32), 32));
        if (getf(top->d_bj, k, 1)) {
            m.n_bj++;
            sim_log("BJ %d %u %u", k, (unsigned)getf(top->d_bj_type, 4 * k, 4), (unsigned)getf(top->d_bj_drop, k, 1));
        }
        if (getf(top->d_eq_cell, k, 1)) m.n_cell++;
    }
    // BS-Sendesymbol
    if (getf(top->d_tb_stb, 0, 1) && getf(top->d_tx_sym_start, 0, 1) && go) {
        bs_k = long(getf(top->d_tx_frame, 0, 16)) * 8 + long(getf(top->d_tx_sf, 0, 3));
        bs_sym = int(getf(top->d_tx_sym, 0, 6));
        glue_bs_symbol(bs_k, bs_sym);
    }
}

// ================================================================================================ Hauptschleife
int main(int argc, char **argv)
{
    parse_args(argc, argv);
    ctxp = new VerilatedContext;
    ctxp->commandArgs(argc, argv);
    LG = fopen((C.out + ".log").c_str(), "w");
    if (!LG) { fprintf(stderr, "Mitschrift nicht schreibbar\n"); return 2; }
    setvbuf(LG, nullptr, _IOFBF, 1 << 20);
    F_TX[0] = fopen((C.out + ".bs_tx.bin").c_str(), "wb");
    F_TX[1] = fopen((C.out + ".ue_tx.bin").c_str(), "wb");
    F_RX[0] = fopen((C.out + ".bs_rx.bin").c_str(), "wb");
    F_RX[1] = fopen((C.out + ".ue_rx.bin").c_str(), "wb");
    if (!F_TX[0] || !F_TX[1] || !F_RX[0] || !F_RX[1]) { fprintf(stderr, "Abtastdateien nicht schreibbar\n"); return 2; }
    // Ausgabepfad absolut machen, bevor das Arbeitsverzeichnis wechselt (die C-Seite schreibt eigene Dateien)
    char abs_out[4096];
    if (!realpath((C.out + ".log").c_str(), abs_out)) { fprintf(stderr, "realpath\n"); return 2; }
    std::string out_abs(abs_out);
    out_abs.resize(out_abs.size() - 4);
    if (chdir(C.romdir.c_str()) != 0) { fprintf(stderr, "romdir %s fehlt\n", C.romdir.c_str()); return 2; }
    rnd_state ^= C.seed * 0xD1342543DE82EF95ull;
    top = new Vtb{ctxp};
    {
        // Bezugsleistung: voll belegtes Symbol, Effektivwert 8196 in I16 (fpga_ng/tb/ap40/ap40_main.cpp, ARCH 6.1)
        const double p_ref = 8196.0 * 8196.0;
        ChanCfg c0, c1;
        c0.seed = C.seed * 2 + 1;
        c1.seed = C.seed * 2 + 2;
#ifdef MODE_TOP
        const double R = 8.0;                       // Kanal bei 2,048 MS/s, Werte I12 (Bezugsleistung / 256)
        c0.delay = c1.delay = C.delay * R;
        double w = 2.0 * M_PI * C.cfo_hz / 2048000.0;
        const double p_ref_k = p_ref / 256.0 * R;
#else
        c0.delay = c1.delay = C.delay - 1.0;        // ein Abtastwert entsteht im Strobe-Raster
        double w = 2.0 * M_PI * C.cfo_hz / 256000.0;
        const double p_ref_k = p_ref;
#endif
        c0.cfo = w;
        c1.cfo = -w;
        c0.phase0 = 0.5;
        c1.phase0 = -0.3;
        c0.gain = c1.gain = C.gain;
        double sig2 = (C.snr >= 300.0) ? 0.0 : p_ref_k * C.gain * C.gain / std::pow(10.0, C.snr / 10.0);
        c0.noise_sigma = c1.noise_sigma = std::sqrt(sig2);
        chan.push_back(new ChanModel(c0));
        chan.push_back(new ChanModel(c1));
        sim_log("CFG modus=%s scen=%s stufe=%d cps=%d delay=%.4f cfo_hz=%.3f gain=%.4f snr=%.2f seed=%llu max_sf=%d rx_off=%d "
                "ul_off=%d n_cap=%d ptt_tail=%d noise_sigma=%.4f ng_cfg=%03x cfo_step_hz=%.3f cfo_step_sf=%d",
#ifdef MODE_TOP
                "top",
#else
                "kern",
#endif
                C.scen.c_str(),
                C.stufe, C.cps, C.delay, C.cfo_hz, C.gain, C.snr, (unsigned long long)C.seed, C.max_sf, C.rx_off, C.ul_off,
                C.n_cap, C.ptt_tail, c0.noise_sigma, C.ng_cfg, C.cfo_step_hz, C.cfo_step_sf);
    }
    glue_cfg gc;
    memset(&gc, 0, sizeof gc);
    gc.scen = (C.scen == "muster") ? SC_MUSTER : (C.scen == "ul") ? SC_UL : -1;
    if (gc.scen < 0) { fprintf(stderr, "scen muster|ul\n"); return 2; }
    gc.stufe = C.stufe;
    gc.rx_off = C.rx_off;
    gc.ul_off = C.ul_off;
    gc.n_cap = C.n_cap;
    gc.max_sf = C.max_sf;
    gc.ptt_tail = C.ptt_tail;
    gc.ng_cfg = uint32_t(C.ng_cfg);
    snprintf(gc.out, sizeof gc.out, "%s", out_abs.c_str());
    glue_init(&gc);
    for (int k = 0; k < 2; ++k) sw_start(k);

    top->rst = 3;
    top->clk = 0;
    top->ant_stb = 0;
#ifdef MODE_TOP
    top->lclk = 0;
    top->adc_valid = 0;
    top->dac_valid = 0;
    // Zeiten in ps: clk 10 ns; l_clk 8,192 MHz (cps 390: 61 035,156 25 ps je Halbperiode) bzw. 20 MHz (cps 160)
    const int64_t CLK_HALF = 5000;
    const bool l8 = (C.cps == 390);
    int64_t n_lhalf = 0;
    auto l_edge_t = [&](int64_t n) -> int64_t { return l8 ? n * 61035 + (n * 5) / 32 : n * 25000; };
    int64_t t_clk = CLK_HALF, t_l = l_edge_t(1) + 1234;
#endif
    top->eval();
    const uint64_t max_cyc = uint64_t(C.max_sf + 24) * 4352ull * uint64_t(C.cps + 1);
    bool all_done = false;
    uint64_t post = 0;
    while (!Verilated::gotFinish()) {
#ifdef MODE_TOP
        bool clk_rise = false, l_rise = false;
        int64_t t = std::min(t_clk, t_l);
        if (t_clk == t) {
            if (!top->clk) { for (int k = 0; k < 2; ++k) axi_pre(k); clk_rise = true; }
            top->clk = !top->clk;
            t_clk += CLK_HALF;
        }
        if (t_l == t) {
            if (!top->lclk) l_rise = true;
            top->lclk = !top->lclk;
            n_lhalf++;
            t_l = l_edge_t(n_lhalf + 1) + 1234;
        }
        top->eval();
        if (l_rise) { l_post(); l_cyc++; top->eval(); }
        if (!clk_rise) continue;
        cyc++;
#else
        top->clk = 0;
        top->eval();
        for (int k = 0; k < 2; ++k) axi_pre(k);
        top->clk = 1;
        top->eval();
        cyc++;
#endif
        if (cyc == 20) top->rst = 0;
        for (int k = 0; k < 2; ++k) axi_post(k);
        if (cyc > 40) {
            monitors();
            samples_post();
            all_done = true;
            for (int k = 0; k < 2; ++k) {
                Sw &s = SW[k];
                Axi &a = AX[k];
                if (s.st == Sw::WOP && a.st == 0 && a.done) {
                    a.done = false;
                    s.res = a.rdata;
                    s.resp = a.resp;
                    s.st = Sw::RUN;
                }
                if (s.st == Sw::WIRQ) {
                    bool irq = getf(top->irq, k, 1) != 0;
                    if (irq) { s.irq_res = 1; s.st = Sw::RUN; }
                    else if (glue_stop() || (s.lim && cyc >= s.lim)) { s.irq_res = 0; s.st = Sw::RUN; }
                }
                if (s.st == Sw::WCYC && (cyc >= s.wake || stop_req)) s.st = Sw::RUN;
                if (s.st == Sw::RUN) { cur = k; swapcontext(&main_ctx, &s.ctx); }
                if (s.st == Sw::WOP && a.st == 0 && !a.done) {
                    a.st = s.op;
                    a.addr = s.addr;
                    a.data = s.data;
                    a.awv = a.wv = (s.op == 1);
                    a.arv = (s.op == 2);
                    a.t0 = cyc;
                    a.n_ops++;
                    axi_drive(k);
                }
                if (s.st != Sw::DONE) all_done = false;
            }
            if (!go && cyc > 2000) { go = true; sim_log("GO"); }
        }
        top->eval();
        if (all_done && ++post > 10) break;
        if (cyc > max_cyc && !stop_req) sim_request_stop("watchdog");
        if (stop_req && cyc > max_cyc + 20000000ull) { sim_log("HANG"); break; }
    }
    glue_final();
    for (int k = 0; k < 2; ++k) {
        Mon &m = MO[k];
        sim_log("SUM %d axi_ops=%llu axi_maxlat=%llu slverr=%llu lat=%llu ra_done=%llu rxq_ovf=%llu err2=%llu err3=%llu "
                "err4=%llu err5=%llu err6=%llu err7=%llu errvec=%llu errvec_or=%u tb_lost=%llu jump_big=%llu txsmp=%llu "
                "rxsmp=%llu tx_sat=%llu sync_gain=%llu sync_loss=%llu rach=%llu dlctrl=%llu syncinfo=%llu epoch=%llu "
                "sy_seek=%llu sy_detect=%llu sy_s1=%llu sy_acq=%llu sy_reset=%llu n_st=%llu n_ld=%llu n_eq=%llu n_bj=%llu "
                "n_cell=%llu ant_tx_min=%d ant_tx_max=%d", k,   // Takte von "ant_stb liegt an" bis "tx_stb liegt an"
                (unsigned long long)AX[k].n_ops, (unsigned long long)AX[k].max_lat, (unsigned long long)AX[k].n_slverr,
                (unsigned long long)m.lat, (unsigned long long)m.ra_done, (unsigned long long)m.rxq_ovf,
                (unsigned long long)m.err[2], (unsigned long long)m.err[3], (unsigned long long)m.err[4],
                (unsigned long long)m.err[5], (unsigned long long)m.err[6], (unsigned long long)m.err[7],
                (unsigned long long)m.errvec, m.errvec_or, (unsigned long long)m.tb_lost, (unsigned long long)m.jump_big,
                (unsigned long long)m.n_txsmp, (unsigned long long)m.n_rxsmp, (unsigned long long)m.tx_sat,
                (unsigned long long)m.sync_gain, (unsigned long long)m.sync_loss, (unsigned long long)m.rach,
                (unsigned long long)m.dlctrl, (unsigned long long)m.syncinfo, (unsigned long long)m.epoch,
                (unsigned long long)m.sy_seek, (unsigned long long)m.sy_detect, (unsigned long long)m.sy_s1,
                (unsigned long long)m.sy_acq, (unsigned long long)m.sy_reset, (unsigned long long)m.n_st,
                (unsigned long long)m.n_ld, (unsigned long long)m.n_eq, (unsigned long long)m.n_bj,
                (unsigned long long)m.n_cell, m.lat_min, m.lat_max);
    }
    sim_log("CHAN psig0=%.2f pnoise0=%.4f psig1=%.2f pnoise1=%.4f", chan[0]->mean_out_signal_power(),
            chan[0]->mean_noise_power(), chan[1]->mean_out_signal_power(), chan[1]->mean_noise_power());
    sim_log("END cycles=%llu strobes=%llu stop=%s", (unsigned long long)cyc, (unsigned long long)n_stb, stop_why.c_str());
    fclose(LG);
    for (int k = 0; k < 2; ++k) { fclose(F_TX[k]); fclose(F_RX[k]); }
    top->final();
    delete top;
    delete ctxp;
    return 0;
}
