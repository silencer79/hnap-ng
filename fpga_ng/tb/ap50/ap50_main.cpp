// ap50_main.cpp - Verilator-Rahmen der AP-50-Kosimulation: PS-Software (sw/) gegen hnap_top als "Geraet"
//
// Gegenstellen (PLAN AP-50 "Testbench"): (a) zweites Verilator-Modell von hnap_top (mode=pp),
// (b) unveraenderte C-Referenz als UE (mode=pr) bzw. als BS (mode=rp). Die Software jeder Instanz laeuft als
// Koroutine (ucontext) und greift nur ueber sw/pl_io.h zu (pl_io_sim.cpp: echte AXI4-Lite-Zugriffe auf das
// Modell, Interrupt = irq_o). Die l_clk-Seite (adc_valid/dac_valid, 2,048 MS/s) bedient dieser Rahmen:
//   pp: DAC der einen Instanz -> Kanalmodell (tb/common/chan_model) -> ADC der anderen
//   pr/rp: DAC -> Dezimierer x8 (FIR rtl/rom/fir129.hex, Gleitkomma) -> C-Referenz (68 Werte je Symbol, I12)
//          C-Referenz -> Interpolierer x8 -> ADC; Vorrat in den Warteschlangen fest -> feste Laufzeit
// Bewertet wird nichts hier; die Mitschrift (out.log) prueft ap50_check.py.
//
// Aufruf: Vtb key=value ...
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
#include <deque>
#include <string>
#include <vector>

#include "chan_model.h"
#include "sim_int.h"

typedef std::complex<double> cplx;

// ================================================================================================ Konfiguration
struct Cfg {
    std::string mode = "pp", out = "out", romdir = ".", scen = "loop";
    int mcs = 0, nsf = 48, cps = 160, max_sf = 80;
    int sched_sym = 40, latch_lead = 2;
    int ul_off = 18, rx_off = 18;           // Laufzeit der Ratenwandler (AP-40: LAT_LOOP = 18)
    double delay = 0.0;                     // pp: Kanalverzoegerung je Richtung in Abtastwerten 256 kS/s
    long origin = -1;                       // -1: pp/pr 512 (erster voll gesendeter Frame der PL-BS), rp 0
    int par1 = 0, par2 = 0, par3 = 0;
    int prefill = 1200;                     // pr: ADC-Vorrat (2,048 MS/s), rp: UL-Vorrat (256 kS/s) = prefill/8
};
static Cfg C;
static int g_mode = MODE_PP;

static void parse_args(int argc, char **argv)
{
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a.size() && a[0] == '+') continue;
        size_t e = a.find('=');
        if (e == std::string::npos) { fprintf(stderr, "Argument ohne '=': %s\n", a.c_str()); exit(2); }
        std::string k = a.substr(0, e), v = a.substr(e + 1);
        if (k == "mode") C.mode = v;
        else if (k == "out") C.out = v;
        else if (k == "romdir") C.romdir = v;
        else if (k == "scen") C.scen = v;
        else if (k == "mcs") C.mcs = atoi(v.c_str());
        else if (k == "nsf") C.nsf = atoi(v.c_str());
        else if (k == "cps") C.cps = atoi(v.c_str());
        else if (k == "max_sf") C.max_sf = atoi(v.c_str());
        else if (k == "sched_sym") C.sched_sym = atoi(v.c_str());
        else if (k == "latch_lead") C.latch_lead = atoi(v.c_str());
        else if (k == "ul_off") C.ul_off = atoi(v.c_str());
        else if (k == "rx_off") C.rx_off = atoi(v.c_str());
        else if (k == "delay") C.delay = atof(v.c_str());
        else if (k == "origin") C.origin = atol(v.c_str());
        else if (k == "par1") C.par1 = atoi(v.c_str());
        else if (k == "par2") C.par2 = atoi(v.c_str());
        else if (k == "par3") C.par3 = atoi(v.c_str());
        else if (k == "prefill") C.prefill = atoi(v.c_str());
        else { fprintf(stderr, "unbekannter Schluessel %s\n", k.c_str()); exit(2); }
    }
}

// ================================================================================================ Modell, Mitschrift
static VerilatedContext *ctxp;
static Vtb *top;
static uint64_t cyc = 0;
static FILE *LG = nullptr;
static int NINST = 2;
static bool stop_req = false;
static std::string stop_why;

extern "C" uint64_t sim_cycle(void) { return cyc; }
// Zeitmassstab der Software (pl_sleep_us, pl_time_us, pl_wait_irq): HNAP-Zeit, 1 us = 0,256 Abtastwerte 256 kS/s,
// also 0,256 * cps clk-Takte (cps = Takte je Abtastwert der Simulation; am Geraet 390,625)
double sim_clk_per_us() { return (C.cps == 390) ? 100.0 : 0.256 * double(C.cps); }   // 390: l_clk 8,192 MHz = 390,625 clk je Abtastwert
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
static bool watched(uint32_t a)
{
    return a == 0x010 || a == 0x030 || a == 0x074 || a == 0x078 || (a >= 0x1000 && a < 0x4000) || (a >= 0x070 && a <= 0x0C0);
}
uint32_t sw_rd(int k, uint32_t a)
{
    Sw &s = SW[k];
    s.op = 2; s.addr = a; s.st = Sw::WOP;
    sw_yield();
    if (a == 0x04C)   // SCHED_SNAP: Pflicht der Software, vor jedem COMMIT erneut lesen (ARCH §8.4)
        fprintf(LG, "%llu R %d %05x %08x\n", (unsigned long long)cyc, k, a, s.res);
    return s.res;
}
void sw_wr(int k, uint32_t a, uint32_t d)
{
    Sw &s = SW[k];
    s.op = 1; s.addr = a; s.data = d; s.st = Sw::WOP;
    sw_yield();
    if (watched(a))   // Zeitpunkt nach der Antwort: Sendezeitbasis der Instanz (Paritaet der laufenden Sendung)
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
    s.stack.assign(4 << 20, 0);
    getcontext(&s.ctx);
    s.ctx.uc_stack.ss_sp = s.stack.data();
    s.ctx.uc_stack.ss_size = s.stack.size();
    s.ctx.uc_link = &main_ctx;
    makecontext(&s.ctx, k ? tramp1 : tramp0, 0);
    s.st = Sw::RUN;
}

// ================================================================================================ FIR x8
struct Fir {
    std::vector<double> c;
    void load(const std::string &fn)
    {
        FILE *f = fopen(fn.c_str(), "r");
        if (!f) { fprintf(stderr, "%s fehlt\n", fn.c_str()); exit(2); }
        char line[256];
        while (fgets(line, sizeof line, f)) {
            if (line[0] == '/' || line[0] == '\n') continue;
            unsigned v;
            if (sscanf(line, "%x", &v) == 1) c.push_back(double(int16_t(v)));
        }
        fclose(f);
        if (c.size() != 129) { fprintf(stderr, "fir129: %zu Koeffizienten\n", c.size()); exit(2); }
    }
};
static Fir FIR;

struct Interp8 {                        // 256 kS/s -> 2,048 MS/s, je Phase Verstaerkung 1
    std::deque<cplx> x;                  // juengster Wert vorn
    void push(cplx v, std::deque<cplx> &out)
    {
        x.push_front(v);
        if (x.size() > 17) x.pop_back();
        for (int p = 0; p < 8; ++p) {
            cplx acc(0, 0);
            for (int j = 0; p + 8 * j < 129 && j < (int)x.size(); ++j) acc += FIR.c[p + 8 * j] * x[j];
            out.push_back(acc / 16384.0);
        }
    }
};
struct Decim8 {                          // 2,048 MS/s -> 256 kS/s, Gleichverstaerkung 1
    std::vector<cplx> h = std::vector<cplx>(129);
    int pos = 0, ph = 0;
    bool push(cplx v, cplx &y)
    {
        h[pos] = v;
        pos = (pos + 1) % 129;
        if (++ph < 8) return false;
        ph = 0;
        cplx acc(0, 0);
        for (int k = 0; k < 129; ++k) acc += FIR.c[k] * h[(pos - 1 - k + 129 * 2) % 129];
        y = acc / 131074.0;
        return true;
    }
};
static inline int clipr(double v, int lim)
{
    long x = lround(v);
    if (x > lim) x = lim;
    if (x < -lim - 1) x = -lim - 1;
    return int(x);
}

// ================================================================================================ l_clk-Seite
static uint64_t l_cyc = 0, n_adc = 0;
static bool go = false;
static std::deque<cplx> q_dac[2], q_adc[2];
static std::vector<ChanModel *> chan;
static bool ul_cut = false;
extern "C" void sim_set_ul_cut(int on)
{
    if (ul_cut != (on != 0)) sim_log("ULCUT %d", on);
    ul_cut = on != 0;
}
// pr/rp
static Interp8 interp;
static Decim8 decim;
static std::vector<int16_t> ref_in_i, ref_in_q;      // 256 kS/s, zur Referenz
static std::deque<cplx> ul_fifo;                     // rp: UL zur Referenz-BS (256 kS/s)
static long ref_bs_g = -1;                           // rp: Iterationen der Referenz-BS
static bool snap_ue_done = false;

static void ref_bs_iter()                            // rp: ein Symbol der Referenz-BS
{
    ref_bs_g++;
    glue_bs_symbol(ref_bs_g);
    int16_t ti[68], tq[68], ri[68], rq[68];
    glue_ref_bs_tx(ti, tq);
    for (int n = 0; n < 68; ++n) interp.push(cplx(ti[n], tq[n]), q_adc[0]);
    for (int n = 0; n < 68; ++n) {
        cplx v(0, 0);
        if (!ul_fifo.empty()) { v = ul_fifo.front(); ul_fifo.pop_front(); }
        ri[n] = int16_t(clipr(v.real(), 2047));
        rq[n] = int16_t(clipr(v.imag(), 2047));
    }
    glue_ref_bs_rx(ri, rq);
}

static void l_post()
{
    int ph = int(l_cyc & 3);
    if (ph == 2 && go) {                             // dac_valid war 1: DAC-Wert je Instanz (I12)
        for (int k = 0; k < NINST; ++k) {
            int vi = sx(getf(top->dac_i, 16 * k, 16), 16) >> 4;
            int vq = sx(getf(top->dac_q, 16 * k, 16), 16) >> 4;
            if (g_mode == MODE_PP) q_dac[k].push_back(cplx(vi, vq));
            else {
                cplx y;
                if (decim.push(cplx(vi, vq), y)) {
                    if (g_mode == MODE_PR) {
                        ref_in_i.push_back(int16_t(clipr(y.real(), 2047)));
                        ref_in_q.push_back(int16_t(clipr(y.imag(), 2047)));
                        if (ref_in_i.size() == 68) {
                            int16_t oi[68], oq[68];
                            glue_ref_ue_step(ref_in_i.data(), ref_in_q.data(), oi, oq);
                            ref_in_i.clear();
                            ref_in_q.clear();
                            for (int n = 0; n < 68; ++n) interp.push(cplx(oi[n], oq[n]), q_adc[0]);
                        }
                    } else {
                        ul_fifo.push_back(y);
                    }
                }
            }
        }
    }
    int nph = int((l_cyc + 1) & 3);
    top->dac_valid = (nph == 2) ? 3 : 0;
    top->adc_valid = 0;
    if (nph == 0 && go) {
        cplx y[2] = {cplx(0, 0), cplx(0, 0)};
        if (g_mode == MODE_PP) {
            cplx x[2];
            for (int k = 0; k < 2; ++k) {
                x[k] = cplx(0, 0);
                if (!q_dac[k].empty()) { x[k] = q_dac[k].front(); q_dac[k].pop_front(); }
            }
            if (ul_cut) x[1] = cplx(0, 0);
            y[1] = chan[0]->step(x[0]);                 // DL: BS (0) -> UE (1)
            y[0] = chan[1]->step(x[1]);                 // UL: UE (1) -> BS (0)
        } else {
            if (g_mode == MODE_RP) while (q_adc[0].size() < 600) ref_bs_iter();
            if (!q_adc[0].empty()) { y[0] = q_adc[0].front(); q_adc[0].pop_front(); }
        }
        for (int k = 0; k < 2; ++k) {
            int vi = clipr(y[k].real(), 2047), vq = clipr(y[k].imag(), 2047);
            setf(top->adc_i, 16 * k, 16, uint16_t((vi & 0xFFF) | 0xA000));   // obere 4 Bit Fremdinhalt
            setf(top->adc_q, 16 * k, 16, uint16_t((vq & 0xFFF) | 0x5000));
        }
        top->adc_valid = (NINST > 1) ? 3 : 1;
        n_adc++;
        // rp: UE-Statistik, wenn die Luftzeit (ADC-Eingang) Symbol 64 nsf + 60/68 erreicht (wie pp)
        if (g_mode == MODE_RP && !snap_ue_done) {
            double g_air = (double(n_adc) / 8.0 - 8.0) / 68.0;    // Gruppenlaufzeit des Interpolierers 8
            if (g_air >= double(C.origin + long(C.nsf) * 64) + 60.0 / 68.0) { glue_snapshot(1); snap_ue_done = true; }
        }
    }
}

// ================================================================================================ Beobachtung
struct Mon { uint64_t err[8] = {0}, rxq_ovf = 0, ra_done = 0, lat = 0; uint32_t ctxv = 0; };
static Mon MO[2];
static long bs_g_abs = -1;
static int bs_smp = 0;
extern "C" long sim_bs_g_abs(void) { return (g_mode == MODE_RP) ? ref_bs_g : bs_g_abs; }
extern "C" int sim_bs_smp(void) { return bs_smp; }

static uint32_t ant_ring[2][65536];
static uint8_t ant_have[2][65536];
extern "C" int sim_ant_lookup(int k, uint16_t t, int16_t *i, int16_t *q)
{
    if (k < 0 || k > 1 || !ant_have[k][t]) return 0;
    *i = int16_t(ant_ring[k][t] >> 16);
    *q = int16_t(ant_ring[k][t] & 0xFFFF);
    return 1;
}

static void monitors()
{
    for (int k = 0; k < NINST; ++k) {
        Mon &m = MO[k];
        uint64_t e = getf(top->d_err_in, 6 * k, 6);
        if (e) {
            for (int b = 0; b < 6; ++b) if (e & (1ull << b)) m.err[b + 2]++;
            sim_log("ERRIN %d %02x", k, (unsigned)e);
        }
        if (getf(top->d_rxq_ovf, k, 1)) { m.rxq_ovf++; sim_log("RXQOVF %d", k); }
        unsigned f = (unsigned)getf(top->d_tx_frame, 16 * k, 16), sf = (unsigned)getf(top->d_tx_sf, 3 * k, 3);
        unsigned sy = (unsigned)getf(top->d_tx_sym, 6 * k, 6), sm = (unsigned)getf(top->d_tx_smp, 7 * k, 7);
        if (getf(top->d_lat_stb, k, 1)) {
            m.lat++;
            sim_log("LAT %d %u %02x %u %u %u %u %u %u %u", k, (unsigned)getf(top->d_lat_par, k, 1),
                    (unsigned)getf(top->d_lat_mask, 6 * k, 6), (unsigned)getf(top->d_lat_need, k, 1),
                    (unsigned)getf(top->d_lat_last, k, 1), (unsigned)getf(top->d_commit_pending, 2 * k, 2), f, sf, sy, sm);
        }
        if (getf(top->d_ue_ra_done, k, 1)) { m.ra_done++; sim_log("RADONE %d %u %u %u", k, f, sf, sy); }
        if (getf(top->d_ctx_cmd_stb, k, 1)) sim_log("CTXCMD %d %02x", k, (unsigned)getf(top->d_ctx_cmd, 6 * k, 6));
        uint32_t cv = (uint32_t)getf(top->d_ctx_valid, 16 * k, 16);
        if (cv != m.ctxv) { sim_log("CTXV %d %04x", k, cv); m.ctxv = cv; }
        if (getf(top->d_ev_sync_gain, k, 1)) sim_log("SYNCGAIN %d", k);
        if (getf(top->d_ev_rach, k, 1)) sim_log("RACHEV %d", k);
        if (getf(top->d_dlctrl_stb, k, 1)) sim_log("DLCSTB %d", k);
        if (getf(top->d_tb_stb, k, 1)) {     // RXRING-Bezug: Wert am Kern mit Index t_abs (ap32.md §2)
            uint16_t t16 = uint16_t(getf(top->d_t_abs, 32 * k, 16));
            ant_ring[k][t16] = uint32_t(getf(top->d_ant_i, 16 * k, 16)) << 16 | uint32_t(getf(top->d_ant_q, 16 * k, 16));
            ant_have[k][t16] = 1;
        }
    }
    // BS-Sendesymbol (pp/pr: Instanz 0)
    if (g_mode != MODE_RP && getf(top->d_tb_stb, 0, 1)) {
        bs_smp = (int)getf(top->d_tx_smp, 0, 7);
        if (getf(top->d_tx_sym_start, 0, 1) && go) {
            long g = long(getf(top->d_tx_frame, 0, 16)) * 512 + long(getf(top->d_tx_sf, 0, 3)) * 64 +
                     long(getf(top->d_tx_sym, 0, 6));
            bs_g_abs = g;
            glue_bs_symbol(g);
        }
        // Statistik am Ende des Messfensters: Die Referenz liest sie nach dem Durchlauf von Symbol 64 nsf - 1. Die PL
        // liefert UL-Datenslots ca. 0,96 Symbole, ULCTRL ca. 0,58 Symbole nach Symbolende (gemessen, davon 18
        // Abtastwerte RX_OFFSET_SMP); der letzte von der Referenz gezaehlte Kanal endet bei 64 nsf, der erste nicht
        // gezaehlte (ULCTRL 0 des naechsten UL-Subframes) bei 64 nsf + 1. Schnitt bei 64 nsf + 60/68.
        if (bs_g_abs == C.origin + long(C.nsf) * 64 && bs_smp == 60) {
            glue_snapshot(0);
            if (g_mode == MODE_PP) glue_snapshot(1);
        }
    }
}

// ================================================================================================ Hauptschleife
int main(int argc, char **argv)
{
    parse_args(argc, argv);
    g_mode = (C.mode == "pp") ? MODE_PP : (C.mode == "pr") ? MODE_PR : (C.mode == "rp") ? MODE_RP : -1;
    if (g_mode < 0) { fprintf(stderr, "mode pp|pr|rp\n"); return 2; }
    if (C.origin < 0) C.origin = (g_mode == MODE_RP) ? 0 : 512;
    ctxp = new VerilatedContext;
    ctxp->commandArgs(argc, argv);
    LG = fopen((C.out + ".log").c_str(), "w");
    if (!LG) { fprintf(stderr, "Mitschrift nicht schreibbar\n"); return 2; }
    setvbuf(LG, nullptr, _IOFBF, 1 << 20);
    if (chdir(C.romdir.c_str()) != 0) { fprintf(stderr, "romdir %s fehlt\n", C.romdir.c_str()); return 2; }
    FIR.load("fir129.hex");
    top = new Vtb{ctxp};
    NINST = (g_mode == MODE_PP) ? 2 : 1;
    {
        ChanCfg c0, c1;
        c0.delay = c1.delay = C.delay * 8.0;
        c0.seed = 3; c1.seed = 4;
        chan.push_back(new ChanModel(c0));
        chan.push_back(new ChanModel(c1));
    }
    if (g_mode == MODE_PR) for (int n = 0; n < C.prefill; ++n) q_adc[0].push_back(cplx(0, 0));
    if (g_mode == MODE_RP) for (int n = 0; n < C.prefill / 8; ++n) ul_fifo.push_back(cplx(0, 0));
    sim_log("CFG mode=%s scen=%s mcs=%d nsf=%d cps=%d sched_sym=%d latch_lead=%d ul_off=%d rx_off=%d delay=%.3f "
            "origin=%ld par1=%d par2=%d par3=%d prefill=%d max_sf=%d", C.mode.c_str(), C.scen.c_str(), C.mcs, C.nsf,
            C.cps, C.sched_sym, C.latch_lead, C.ul_off, C.rx_off, C.delay, C.origin, C.par1, C.par2, C.par3,
            C.prefill, C.max_sf);

    glue_cfg gc;
    memset(&gc, 0, sizeof gc);
    gc.mode = g_mode;
    gc.mcs = C.mcs;
    gc.nsf = C.nsf;
    gc.origin_g = C.origin;
    gc.sched_sym = C.sched_sym;
    gc.latch_lead = C.latch_lead;
    gc.rx_off = C.rx_off;
    gc.ul_off = C.ul_off;
    gc.par1 = C.par1; gc.par2 = C.par2; gc.par3 = C.par3;
    gc.max_sf = C.max_sf;
    {
        static const char *SC[] = {"loop", "ulmcs", "remove", "assoc", "raretry", "late_a", "late_b", "late_ue",
                                   "tools", nullptr};
        gc.scen = -1;
        for (int i = 0; SC[i]; ++i) if (C.scen == SC[i]) gc.scen = i;
        if (gc.scen < 0) { fprintf(stderr, "scen?\n"); return 2; }
    }
    snprintf(gc.out, sizeof gc.out, "%s", C.out.c_str());
    glue_init(&gc);
    for (int k = 0; k < NINST; ++k) sw_start(k);

    top->rst = 3;
    top->clk = 0;
    top->lclk = 0;
    top->adc_valid = 0;
    top->dac_valid = 0;
    const int64_t CLK_HALF = 5000;
    const bool l8 = (C.cps == 390);
    int64_t n_lhalf = 0;
    auto l_edge_t = [&](int64_t n) -> int64_t { return l8 ? n * 61035 + (n * 5) / 32 : n * 25000; };
    int64_t t_clk = CLK_HALF, t_l = l_edge_t(1) + 1234;
    top->eval();

    const uint64_t cyc_per_sf = uint64_t(4352) * uint64_t(C.cps + 1);
    const uint64_t max_cyc = uint64_t(C.max_sf + C.origin / 64 + 8) * cyc_per_sf;
    bool all_done = false;
    uint64_t post = 0;
    while (!Verilated::gotFinish()) {
        bool clk_rise = false, l_rise = false;
        int64_t t = std::min(t_clk, t_l);
        if (t_clk == t) {
            if (!top->clk) { for (int k = 0; k < NINST; ++k) axi_pre(k); clk_rise = true; }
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
        if (cyc == 20) top->rst = (NINST > 1) ? 0 : 2;
        for (int k = 0; k < NINST; ++k) axi_post(k);
        if (cyc > 40) {
            monitors();
            all_done = true;
            for (int k = 0; k < NINST; ++k) {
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
                if (s.st == Sw::WCYC && cyc >= s.wake) s.st = Sw::RUN;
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
    for (int k = 0; k < NINST; ++k)
        sim_log("SUM %d axi_ops=%llu axi_maxlat=%llu slverr=%llu lat=%llu ra_done=%llu rxq_ovf=%llu err2=%llu err3=%llu "
                "err4=%llu err5=%llu err6=%llu err7=%llu", k, (unsigned long long)AX[k].n_ops,
                (unsigned long long)AX[k].max_lat, (unsigned long long)AX[k].n_slverr, (unsigned long long)MO[k].lat,
                (unsigned long long)MO[k].ra_done, (unsigned long long)MO[k].rxq_ovf, (unsigned long long)MO[k].err[2],
                (unsigned long long)MO[k].err[3], (unsigned long long)MO[k].err[4], (unsigned long long)MO[k].err[5],
                (unsigned long long)MO[k].err[6], (unsigned long long)MO[k].err[7]);
    sim_log("END cycles=%llu stop=%s", (unsigned long long)cyc, stop_why.c_str());
    fclose(LG);
    top->final();
    delete top;
    delete ctxp;
    return 0;
}
