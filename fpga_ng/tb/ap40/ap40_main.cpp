// ap40_main.cpp - C++-Rahmen der AP-40-Testbench (Verilator): Systemschleifen HDL-BS <-> HDL-UE
//
// Uebersetzt zweimal: MODE_CORE (tb_ap40_core.v, zwei hnap_core, Kanal bei 256 kS/s, Strobe-Raster 128 fest
// oder 390/391 im Wechsel) und MODE_TOP (tb_ap40_top.v, zwei hnap_top mit Ratenwandlern und Async-FIFOs,
// l_clk-Domaene, Kanal bei 2,048 MS/s, 160 oder 390,625 Takte je Abtastwert).
//
// Software (PS-Nachbildung, ucontext-Koroutinen, je Instanz ein AXI4-Lite-Master; Zugriffe nur ueber die
// Register und Fenster von ARCH §8 mit sw/hnap_regs.h):
//   BS  (role 0/0): SF_TICK -> SCHED_SNAP -> Scheduler fuer den naechsten Subframe (TXMEM, TX_DESC, ASSIGN,
//                   COMMIT), RACH-Paket -> CTX_CMD binden + USERTAB + Associate-Response im Broadcast-Slot
//                   (letzter verfuegbarer DL-Slot, wie H/mac/mac_bs.c:537-554), RXQ lesen.
//   UE  (role 1/1): SYNC_GAIN; DLCTRL -> RA (send_ra in jedem Frame bis assoziiert, ARCH §8.4) bzw. UL-Kanaele
//                   der zugewiesenen Slots (TXMEM, TX_DESC, UE_ULCTRL, COMMIT); Broadcast mit Associate-Response
//                   -> UE_ID, TIMING_ADVANCE; RXQ lesen.
//   xbu (role tx 0 / rx 1, eine Instanz, hnap_loop bzw. DAC->ADC): BS-Sender gegen UE-Empfaenger.
//   xub (role tx 1 / rx 0, eine Instanz): UE-Sender (RA) gegen BS-Empfaenger.
// Nutzdaten: deterministisch aus (Richtung, Folgenummer) erzeugt, CRC16 der Referenz (liquid, crc.py) in den
// letzten zwei Bytes. Die Testbench bewertet nichts; ap40_check.py vergleicht die Mitschrift mit unabhaengig
// neu erzeugten Sollwerten.
//
// Aufruf: Vtb key=value ...   (Schluessel siehe Cfg)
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
#include <map>
#include <string>
#include <vector>

#include "chan_model.h"
#include "hnap_regs.h"

typedef std::complex<double> cplx;

// ================================================================================================ Konfiguration
struct Cfg {
    std::string scen = "sys";   // sys | xbu | xub
    std::string out = "out";
    std::string romdir = ".";
    int mcs = 0;
    double delay = 1.0;         // Verzoegerung je Richtung in Abtastwerten 256 kS/s (Kern: gesamt, >= 1;
                                // top: Kanalanteil, Kanal bei 2,048 MS/s mit 8 * delay)
    double cfo = 0.0;           // rad je Abtastwert 256 kS/s (DL +cfo, UL -cfo)
    double gain = 1.0;
    double snr = 300.0;         // dB, >= 300: ohne Rauschen
    int mp = 0;                 // 1: 18-Abgriff-Mehrwegekanal (nur Kern)
    uint64_t seed = 1;
    int cps = 128;              // Kern: 128 oder 390 (390/391); top: 160 oder 390 (8,192 MHz)
    int ta_mode = 1;            // 1: UE uebernimmt TA aus dem Associate-Response, 0: TA = 0
    int ndata = 70;             // Subframes mit Daten je Richtung
    int compat = 0;
    int ul_off = 0, rx_off = 0;
    int loop_delay = 1;         // xbu/xub: LOOP_DELAY (Kern); top: Kanalverzoegerung DAC->ADC in 2,048-MS/s-Werten
    int loop_cfo = 0;           // xbu: LOOP_CFO
    int loop_gain = 0;          // xbu: LOOP_GAIN
    int rachuser = 7;
    int n_ra = 3;               // xub: Zahl der RA-Bursts
    int max_frames = 40;
    int bcast_every = 4;        // xbu: jeder n-te Subframe mit Broadcast-Slot
    int p1_from = 8;            // P1 lesen ab dem n-ten Subframe mit UL-Daten
    int stpatch = 0;            // xbu: SYMTAB DL/DL-SF0 Symbol 4 auf pilot = 1 setzen (vor tb_run, ARCH §6.8 N9)
    int winprobe = 0;           // xbu: Fenster und Luecken des Adressraums lesen/schreiben
    int dbg = 1;                // nur Mitschrift: Generic HNAP_DBG des Kompilats
    int lref = 0;               // nur Mitschrift: Bezugslaufzeit (LAT_LOOP), mit der die Offsets gewaehlt sind
    int sync_thr_set = 0;       // xbu: SYNC_THR schreiben
    uint32_t sync_thr = 0;
};
static Cfg C;

static void parse_args(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a.size() && a[0] == '+') continue;            // Verilator-Plusargs
        size_t e = a.find('=');
        if (e == std::string::npos) { fprintf(stderr, "Argument ohne '=': %s\n", a.c_str()); exit(2); }
        std::string k = a.substr(0, e), v = a.substr(e + 1);
        if (k == "scen") C.scen = v;
        else if (k == "out") C.out = v;
        else if (k == "romdir") C.romdir = v;
        else if (k == "mcs") C.mcs = atoi(v.c_str());
        else if (k == "delay") C.delay = atof(v.c_str());
        else if (k == "cfo") C.cfo = atof(v.c_str());
        else if (k == "gain") C.gain = atof(v.c_str());
        else if (k == "snr") C.snr = atof(v.c_str());
        else if (k == "mp") C.mp = atoi(v.c_str());
        else if (k == "seed") C.seed = strtoull(v.c_str(), 0, 0);
        else if (k == "cps") C.cps = atoi(v.c_str());
        else if (k == "ta_mode") C.ta_mode = atoi(v.c_str());
        else if (k == "ndata") C.ndata = atoi(v.c_str());
        else if (k == "compat") C.compat = atoi(v.c_str());
        else if (k == "ul_off") C.ul_off = atoi(v.c_str());
        else if (k == "rx_off") C.rx_off = atoi(v.c_str());
        else if (k == "loop_delay") C.loop_delay = atoi(v.c_str());
        else if (k == "loop_cfo") C.loop_cfo = int(strtol(v.c_str(), 0, 0));
        else if (k == "loop_gain") C.loop_gain = int(strtol(v.c_str(), 0, 0));
        else if (k == "rachuser") C.rachuser = atoi(v.c_str());
        else if (k == "n_ra") C.n_ra = atoi(v.c_str());
        else if (k == "max_frames") C.max_frames = atoi(v.c_str());
        else if (k == "bcast_every") C.bcast_every = atoi(v.c_str());
        else if (k == "p1_from") C.p1_from = atoi(v.c_str());
        else if (k == "stpatch") C.stpatch = atoi(v.c_str());
        else if (k == "lref") C.lref = atoi(v.c_str());
        else if (k == "dbg") C.dbg = atoi(v.c_str());
        else if (k == "winprobe") C.winprobe = atoi(v.c_str());
        else if (k == "sync_thr") { C.sync_thr = uint32_t(strtoull(v.c_str(), 0, 0)); C.sync_thr_set = 1; }
        else { fprintf(stderr, "unbekannter Schluessel %s\n", k.c_str()); exit(2); }
    }
}

// ================================================================================================ Modell, Takt
static VerilatedContext* ctxp;
static Vtb* top;
static uint64_t cyc = 0;                // steigende clk-Flanken
static bool finish_req = false;
static std::string finish_why = "";
static FILE* LG = nullptr;              // gemeinsame Mitschrift
static int NINST = 2;

static void lg(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vfprintf(LG, fmt, ap);
    va_end(ap);
}

template <class T> static inline uint64_t getf(const T& v, int lsb, int w) {
    return (uint64_t(v) >> lsb) & ((w >= 64) ? ~0ull : ((1ull << w) - 1));
}
template <class T> static inline void setf(T& v, int lsb, int w, uint64_t x) {
    uint64_t m = ((w >= 64) ? ~0ull : ((1ull << w) - 1)) << lsb;
    v = T((uint64_t(v) & ~m) | ((x << lsb) & m));
}
static inline int sx(uint64_t v, int w) { return int(int64_t(v << (64 - w)) >> (64 - w)); }

// ================================================================================================ CRC (liquid)
static uint32_t crc_liquid(const uint8_t* b, int n, int bits) {
    uint32_t poly = (bits == 8) ? 0xE0u : 0xA001u;
    uint32_t key = 0xFFFFFFFFu;
    for (int i = 0; i < n; ++i) {
        key ^= b[i];
        for (int j = 0; j < 8; ++j) key = (key >> 1) ^ ((key & 1) ? poly : 0);
    }
    return (~key) & ((1u << bits) - 1);
}
static const int TBS[7] = {62, 93, 125, 187, 188, 282, 251};

// Nutzdaten (Kopie der Vorschrift in ap40_check.py, dort unabhaengig neu erzeugt)
static void gen_payload(int dir, uint32_t seq, int mcs, std::vector<uint8_t>& b) {
    int len = TBS[mcs];
    b.assign(len, 0);
    b[0] = uint8_t(0xD0 | dir);
    b[1] = uint8_t(mcs);
    b[2] = uint8_t(seq);
    b[3] = uint8_t(seq >> 8);
    b[4] = uint8_t(seq >> 16);
    b[5] = uint8_t(seq >> 24);
    uint32_t s = (seq * 2654435761u) ^ (dir ? 0xA5A5A5A5u : 0x5A5A5A5Au) ^ 0x00012345u;
    if (s == 0) s = 1;
    for (int i = 6; i < len - 2; ++i) {
        s ^= s << 13;
        s ^= s >> 17;
        s ^= s << 5;
        b[i] = uint8_t(s);
    }
    uint32_t c = crc_liquid(b.data(), len - 2, 16);
    b[len - 2] = uint8_t(c >> 8);
    b[len - 1] = uint8_t(c);
}

static std::string hexs(const std::vector<uint8_t>& b) {
    static const char* H = "0123456789abcdef";
    std::string s;
    s.reserve(b.size() * 2);
    for (uint8_t x : b) { s.push_back(H[x >> 4]); s.push_back(H[x & 15]); }
    return s;
}

// ================================================================================================ AXI-Master
struct Axi {
    int st = 0;                 // 0 frei, 1 Schreiben, 2 Lesen
    bool awv = false, wv = false, arv = false, done = false;
    uint32_t addr = 0, data = 0, rdata = 0;
    uint8_t strb = 0xF;
    int resp = 0;
    bool hs_aw = false, hs_w = false, hs_b = false, hs_ar = false, hs_r = false;
    uint64_t t0 = 0, n_ops = 0, max_lat = 0, n_slverr = 0;
};
static Axi AX[2];

static void axi_drive(int k) {
    Axi& a = AX[k];
    setf(top->awaddr, 18 * k, 18, a.addr);
    setf(top->araddr, 18 * k, 18, a.addr);
    setf(top->wdata, 32 * k, 32, a.data);
    setf(top->wstrb, 4 * k, 4, a.strb);
    setf(top->awvalid, k, 1, a.awv);
    setf(top->wvalid, k, 1, a.wv);
    setf(top->arvalid, k, 1, a.arv);
    setf(top->bready, k, 1, 1);
    setf(top->rready, k, 1, 1);
}
static void axi_pre(int k) {          // vor der steigenden Flanke: Handshakes, die an dieser Flanke stattfinden
    Axi& a = AX[k];
    a.hs_aw = a.awv && getf(top->awready, k, 1);
    a.hs_w = a.wv && getf(top->wready, k, 1);
    a.hs_ar = a.arv && getf(top->arready, k, 1);
    a.hs_b = (a.st == 1) && getf(top->bvalid, k, 1);
    a.hs_r = (a.st == 2) && getf(top->rvalid, k, 1);
    if (a.hs_r) { a.rdata = uint32_t(getf(top->rdata, 32 * k, 32)); a.resp = int(getf(top->rresp, 2 * k, 2)); }
    if (a.hs_b) a.resp = int(getf(top->bresp, 2 * k, 2));
}
static void axi_post(int k) {
    Axi& a = AX[k];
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

// ================================================================================================ Software-Koroutinen
struct Sw {
    ucontext_t ctx;
    std::vector<char> stack;
    enum { RUN, WOP, WIRQ, WCYC, DONE } st = RUN;
    uint64_t wake = 0;
    int op = 0;                 // 1 Schreiben, 2 Lesen
    uint32_t addr = 0, data = 0, res = 0;
    uint8_t strb = 0xF;
    int resp = 0;
    bool ready = false;         // Initialisierung fertig (Start der Abtastwerte)
    void (*fn)() = nullptr;
};
static Sw SW[2];
static ucontext_t main_ctx;
static int cur = 0;

static void sw_yield() { swapcontext(&SW[cur].ctx, &main_ctx); }
static uint32_t RD(uint32_t a) {
    Sw& s = SW[cur];
    s.op = 2; s.addr = a; s.st = Sw::WOP;
    sw_yield();
    return s.res;
}
static void WR(uint32_t a, uint32_t d, uint8_t strb = 0xF) {
    Sw& s = SW[cur];
    s.op = 1; s.addr = a; s.data = d; s.strb = strb; s.st = Sw::WOP;
    sw_yield();
}
static void WAIT_IRQ() { SW[cur].st = Sw::WIRQ; sw_yield(); }
static void WAIT_CYC(uint64_t n) { SW[cur].st = Sw::WCYC; SW[cur].wake = cyc + n; sw_yield(); }

static void sw_tramp() {
    SW[cur].fn();
    SW[cur].st = Sw::DONE;
    swapcontext(&SW[cur].ctx, &main_ctx);
}
static void sw_start(int k, void (*fn)()) {
    Sw& s = SW[k];
    s.fn = fn;
    s.stack.assign(1 << 20, 0);
    getcontext(&s.ctx);
    s.ctx.uc_stack.ss_sp = s.stack.data();
    s.ctx.uc_stack.ss_size = s.stack.size();
    s.ctx.uc_link = &main_ctx;
    makecontext(&s.ctx, sw_tramp, 0);
    s.st = Sw::RUN;
}

// ================================================================================================ Beobachtung
struct Mon {
    uint64_t err[8] = {0};      // err_in[7:2]
    uint64_t rxq_ovf = 0, errvec = 0, tb_lost = 0, n_txsmp = 0, n_rxsmp = 0;
    uint64_t sync_gain = 0, sync_loss = 0, rach = 0, dlctrl = 0, epoch = 0, jump_big = 0;
    uint32_t errvec_or = 0;
};
static Mon MO[2];

static void bs_time(int& fr, int& sf, int& sym, int& smp) {       // Sendezeitbasis der Instanz 0
    fr = int(getf(top->d_tx_frame, 0, 16));
    sf = int(getf(top->d_tx_sf, 0, 3));
    sym = int(getf(top->d_tx_sym, 0, 6));
    smp = int(getf(top->d_tx_smp, 0, 7));
}
static void ev(int k, const char* what, const char* fmt = "", ...) {
    int fr, sf, sym, smp;
    bs_time(fr, sf, sym, smp);
    char buf[512] = "";
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    lg("E %d %s %llu %d %d %d %d %u %s\n", k, what, (unsigned long long)cyc, fr, sf, sym, smp,
       (unsigned)getf(top->d_t_abs, 32 * k, 32), buf);
}

static void monitors() {
    for (int k = 0; k < NINST; ++k) {
        Mon& m = MO[k];
        uint64_t e = getf(top->d_err_in, 6 * k, 6);
        for (int b = 0; b < 6; ++b)
            if (e & (1ull << b)) m.err[b + 2]++;
        if (getf(top->d_rxq_ovf, k, 1)) m.rxq_ovf++;
        uint32_t ev_ = uint32_t(getf(top->d_tx_errvec, 8 * k, 8));
        if (ev_) { m.errvec++; m.errvec_or |= ev_; }
        if (getf(top->d_ev_sync_gain, k, 1)) { m.sync_gain++; ev(k, "SYNC_GAIN"); }
        if (getf(top->d_ev_sync_loss, k, 1)) { m.sync_loss++; ev(k, "SYNC_LOSS"); }
        if (getf(top->d_ev_rach, k, 1)) { m.rach++; ev(k, "RACH"); }
        if (getf(top->d_ev_dlctrl, k, 1)) m.dlctrl++;
        if (getf(top->d_epoch_pl, k, 1)) {
            m.epoch++;
            ev(k, "EPOCH", "%u", (unsigned)getf(top->d_epoch_t, 32 * k, 32));
        }
        if (getf(top->d_tx_jump_big, k, 1)) { m.jump_big++; ev(k, "TXJUMP"); }
        if (getf(top->d_tb_lost, k, 1)) m.tb_lost++;
        if (getf(top->d_ctx_cmd, k, 1)) ev(k, "CTXCMD");
    }
}

// ================================================================================================ Abtastwerte
// Mitschnitt der 256-kS/s-Stroeme am Kern (Laufzeitmessung): je Instanz die ersten MAXCAP Werte ab Start
static const size_t MAXCAP = 1 << 19;
static std::vector<cplx> cap_tx[2], cap_rx[2];
static bool go = false;              // Abtastwerte laufen
static uint64_t go_cyc = 0;
static std::vector<ChanModel*> chan;  // [0] Instanz 0 -> 1 (DL), [1] Instanz 1 -> 0 (UL); Schleife: [0] 0 -> 0
static cplx last_tx[2];
static bool have_tx[2] = {false, false};
static double p_ref = 0.0;           // Bezugsleistung (voll belegtes Symbol) in Kanaleinheiten

#ifndef MODE_TOP
static int stb_cnt = 0, stb_phase = 0;
static uint64_t n_stb = 0;
static inline int clip16(double v) {
    long x = lround(v);
    if (x > 32767) x = 32767;
    if (x < -32768) x = -32768;
    return int(x);
}
static void core_samples_post() {
    // Sendeabtastwerte der Instanzen (tx_stb 3 + 2 Takte nach tb_stb)
    for (int k = 0; k < NINST; ++k) {
        if (getf(top->tx_stb, k, 1)) {
            cplx x(sx(getf(top->tx_i, 16 * k, 16), 16), sx(getf(top->tx_q, 16 * k, 16), 16));
            last_tx[k] = x;
            have_tx[k] = true;
            MO[k].n_txsmp++;
            if (cap_tx[k].size() < MAXCAP) cap_tx[k].push_back(x);
        }
    }
    top->ant_stb = 0;
    if (!go) return;
    if (stb_cnt > 0) { --stb_cnt; return; }
    // naechster Strobe: Kanal je Richtung einen Schritt
    int per = (C.cps == 390) ? (stb_phase ? 391 : 390) : C.cps;
    stb_phase ^= 1;
    stb_cnt = per - 1;
    cplx in0 = have_tx[0] ? last_tx[0] : cplx(0, 0);
    cplx in1 = have_tx[1] ? last_tx[1] : cplx(0, 0);
    have_tx[0] = have_tx[1] = false;
    last_tx[0] = last_tx[1] = cplx(0, 0);
    cplx y[2];
    if (C.scen == "sys") {
        y[1] = chan[0]->step(in0);           // DL: Instanz 0 -> 1
        y[0] = chan[1]->step(in1);           // UL: Instanz 1 -> 0
    } else {
        y[0] = cplx(0, 0);                   // eine Instanz, RX ueber hnap_loop (RXSEL = 1)
        y[1] = cplx(0, 0);
    }
    for (int k = 0; k < 2; ++k) {
        int vi = clip16(y[k].real()), vq = clip16(y[k].imag());
        setf(top->ant_i, 16 * k, 16, uint16_t(vi));
        setf(top->ant_q, 16 * k, 16, uint16_t(vq));
        if (k < NINST && cap_rx[k].size() < MAXCAP) cap_rx[k].push_back(cplx(vi, vq));
    }
    top->ant_stb = (NINST > 1) ? 3 : 1;
    n_stb++;
}
#else
// ---------------------------------------------------------------------------- l_clk-Seite (2,048 MS/s)
static uint64_t l_cyc = 0;              // steigende l_clk-Flanken
static uint64_t n_adc = 0;
static std::deque<cplx> q_dac[2];       // DAC-Werte, je Instanz
static inline int clip12(double v) {
    long x = lround(v);
    if (x > 2047) x = 2047;
    if (x < -2048) x = -2048;
    return int(x);
}
static void top_samples_post_clk() {    // 256-kS/s-Stroeme am Kern mitschneiden
    for (int k = 0; k < NINST; ++k) {
        if (getf(top->tx_stb, k, 1)) {
            MO[k].n_txsmp++;
            if (cap_tx[k].size() < MAXCAP)
                cap_tx[k].push_back(cplx(sx(getf(top->tx_i, 16 * k, 16), 16), sx(getf(top->tx_q, 16 * k, 16), 16)));
        }
        if (getf(top->d_ant_stb, k, 1)) {
            MO[k].n_rxsmp++;
            if (cap_rx[k].size() < MAXCAP)
                cap_rx[k].push_back(cplx(sx(getf(top->d_ant_i, 16 * k, 16), 16), sx(getf(top->d_ant_q, 16 * k, 16), 16)));
        }
    }
}
// l_clk-Raster: adc_valid in Takt 0, dac_valid in Takt 2 jedes 4er-Rahmens
static void l_post() {                  // nach der steigenden l_clk-Flanke Nummer l_cyc
    int ph = int(l_cyc & 3);
    if (ph == 2 && go) {                // an dieser Flanke war dac_valid = 1: DAC-Wert der Instanzen
        for (int k = 0; k < NINST; ++k) {
            int vi = sx(getf(top->dac_i, 16 * k, 16), 16) >> 4;
            int vq = sx(getf(top->dac_q, 16 * k, 16), 16) >> 4;
            q_dac[k].push_back(cplx(vi, vq));
        }
    }
    // Eingaenge fuer die naechste Flanke
    int nph = int((l_cyc + 1) & 3);
    top->dac_valid = (nph == 2) ? 3 : 0;
    top->adc_valid = 0;
    if (nph == 0 && go) {
        cplx y[2] = {cplx(0, 0), cplx(0, 0)};
        cplx x[2];
        for (int k = 0; k < NINST; ++k) {
            x[k] = cplx(0, 0);
            if (!q_dac[k].empty()) { x[k] = q_dac[k].front(); q_dac[k].pop_front(); }
        }
        if (C.scen == "sys") {
            y[1] = chan[0]->step(x[0]);
            y[0] = chan[1]->step(x[1]);
        } else {
            y[0] = chan[0]->step(x[0]);      // eine Instanz: DAC -> Kanal -> ADC derselben Instanz
        }
        for (int k = 0; k < 2; ++k) {
            int vi = clip12(y[k].real()), vq = clip12(y[k].imag());
            // obere 4 Bit mit Fremdinhalt (die PL wertet nur [11:0] aus, ARCH §4.2)
            setf(top->adc_i, 16 * k, 16, uint16_t((vi & 0xFFF) | 0xA000));
            setf(top->adc_q, 16 * k, 16, uint16_t((vq & 0xFFF) | 0x5000));
        }
        top->adc_valid = (NINST > 1) ? 3 : 1;
        n_adc++;
    }
}
#endif

// ================================================================================================ Software
static const uint32_t A_TXMEM = HNAP_WIN_TXMEM_OFFSET, A_USERTAB = HNAP_WIN_USERTAB_OFFSET;
static const uint32_t A_CTX = HNAP_WIN_CTX_OFFSET;
enum { I_SF = 1u << 0, I_RXQ = 1u << 1, I_DLC = 1u << 2, I_RACH = 1u << 3, I_SG = 1u << 4, I_SL = 1u << 5,
       I_LATE = 1u << 6, I_ERR = 1u << 7 };

static void wr_txmem(int par, int slot, const std::vector<uint8_t>& b) {
    uint32_t base = HNAP_TXMEM_OFFSET(par, slot);
    for (size_t i = 0; i < b.size(); i += 4) {
        uint32_t w = 0;
        for (int j = 0; j < 4 && i + j < b.size(); ++j) w |= uint32_t(b[i + j]) << (8 * j);
        WR(base + uint32_t(i), w);
    }
}

struct Pkt {
    uint32_t w[4];
    std::vector<uint8_t> b;
    int type() const { return int((w[0] >> 20) & 15); }
    int len() const { return int(w[0] & 0xFFF); }
};
static bool read_pkt(Pkt& p, uint32_t& lvl) {
    if (lvl == 0) return false;
    p.w[0] = RD(HNAP_REG_RXQ_DATA);
    if ((p.w[0] >> 24) != 0xA5) {
        lg("BADW0 %d %08x\n", cur, p.w[0]);
        lvl = 0;
        return false;
    }
    for (int i = 1; i < 4; ++i) p.w[i] = RD(HNAP_REG_RXQ_DATA);
    int len = p.len();
    int nw = (len + 3) / 4;
    p.b.assign(len, 0);
    for (int i = 0; i < nw; ++i) {
        uint32_t w = RD(HNAP_REG_RXQ_DATA);
        for (int j = 0; j < 4 && 4 * i + j < len; ++j) p.b[4 * i + j] = uint8_t(w >> (8 * j));
    }
    uint32_t used = 4 + uint32_t(nw);
    lvl = (lvl > used) ? lvl - used : 0;
    lg("P %d %08x %08x %08x %08x %s\n", cur, p.w[0], p.w[1], p.w[2], p.w[3], hexs(p.b).c_str());
    return true;
}

static void final_dump() {
    static const uint32_t regs[] = {HNAP_REG_STATUS, HNAP_REG_ERR_STATUS, HNAP_REG_COMMIT_STATUS, HNAP_REG_LAT_LOOP,
        HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_SYNC_T, HNAP_REG_TB_TX, HNAP_REG_TB_RX,
        HNAP_REG_STAT_LCLK_HZ, HNAP_REG_STAT_STROBE, HNAP_REG_UE_SYNCINFO, HNAP_REG_TIMING_ADVANCE};
    for (uint32_t a : regs) lg("REG %d %03x %08x\n", cur, a, RD(a));
    for (uint32_t a = 0x100; a <= 0x13C; a += 4) lg("REG %d %03x %08x\n", cur, a, RD(a));
}

static void init_common(uint32_t role, uint32_t irqmask, uint32_t extra_ctrl = 0) {
    uint32_t id = RD(HNAP_REG_ID);
    lg("REG %d %03x %08x\n", cur, HNAP_REG_ID, id);
    lg("REG %d %03x %08x\n", cur, HNAP_REG_VERSION, RD(HNAP_REG_VERSION));
    lg("REG %d %03x %08x\n", cur, HNAP_REG_FEATURES, RD(HNAP_REG_FEATURES));
    WR(HNAP_REG_RATE_SHIFT, 0x0E0D);
    WR(HNAP_REG_ROLE, role);
    WR(HNAP_REG_COMPAT, uint32_t(C.compat));
    WR(HNAP_REG_RX_OFFSET_SMP, uint32_t(C.rx_off) & 0xFFFF);
    WR(HNAP_REG_UL_OFFSET_SMP, uint32_t(C.ul_off) & 0xFFFF);
    WR(HNAP_REG_BS_SYNCINFO, 0x8080);
    WR(HNAP_REG_PTT, 68);                            // lead = 68, tail = 0 (ARCH §5.2.2)
    WR(HNAP_REG_IRQ_ENABLE, irqmask);
    WR(HNAP_REG_CTRL, 0x1u | 0x2u | 0x4u | 0x8u | extra_ctrl);   // rf_enable, tb_run, tx_enable, rx_enable
    lg("REG %d %03x %08x\n", cur, HNAP_REG_SYNC_THR, RD(HNAP_REG_SYNC_THR));
    SW[cur].ready = true;
}

// Luecken und Fenster des Adressraums lesen/schreiben (Antwort, Lesedaten)
static void win_probe() {
        // Luecken des Adressraums (ARCH §8.1: 0x06000-0x07FFF, 0x0A000-0x0FFFF, 0x20000-0x3FFFF) und Fenster
        static const uint32_t ga[] = {0x06000, 0x07FFC, 0x0A000, 0x0FFFC, 0x20000, 0x3FFFC};
        for (uint32_t a : ga) {
            WR(a, 0xDEADBEEF);
            int wresp = SW[cur].resp;
            uint32_t v = RD(a);
            lg("RG %d gap %05x %d %d %08x\n", cur, a, wresp, SW[cur].resp, v);
        }
        static const uint32_t wa[] = {0x01000 + 4 * 4, 0x01000 + 4 * (2 * 64 + 30), 0x01000 + 4 * 256,
                                      0x04000 + 4 * (44 << 1), 0x09000, 0x10000, 0x18000};
        for (uint32_t a : wa) {
            uint32_t v = RD(a);
            lg("RG %d win %05x 0 %d %08x\n", cur, a, SW[cur].resp, v);
        }
    }

// ---------------------------------------------------------------------------------------------- BS
struct User {
    int id = 0, rachuser = -1, ta = 0;
    int64_t k_bound = -1;
};
static User usr;                      // ein Nutzer
static std::deque<std::vector<uint8_t>> bcast_q;
static uint32_t dl_seq = 1, ul_seq = 1;
static int n_dl_sf = 0, n_ul_sf = 0;
static int64_t k_stop = -1;
static bool data_on = false;

static void bs_schedule(int64_t K) {
    int par = int(K & 1), sf = int(K & 7);
    int nslots = (sf == 0) ? 3 : 4;      // DL-Slot 3 von Subframe 0 traegt den Sync-Block
    uint32_t asg_lo = 0, asg_hi = 0, desc = 0;
    int dl[4] = {0, 0, 0, 0}, ul[4] = {0, 0, 0, 0}, uc[2] = {0, 0};
    bool any_dl = false, any_ul = false;
    if (!bcast_q.empty()) {
        int s = nslots - 1;
        std::vector<uint8_t> b = bcast_q.front();
        bcast_q.pop_front();
        wr_txmem(par, s, b);
        dl[s] = 1;
        desc |= 0x80u << (8 * s);           // MCS 0
        lg("T 0 B %lld %d %d 0 %s\n", (long long)K, s, 1, hexs(b).c_str());
        nslots--;
    }
    // Daten ab dem dritten Subframe nach der Bindung: der Associate-Response kommt im Subframe k_bound + 1
    // (Broadcast), das UE kennt seine Nutzernummer also erst ab dem DLCTRL von k_bound + 2 sicher.
    if (data_on && usr.k_bound >= 0 && K >= usr.k_bound + 3) {
        std::vector<uint8_t> b;
        for (int s = 0; s < nslots; ++s) {
            gen_payload(0, dl_seq, C.mcs, b);
            wr_txmem(par, s, b);
            dl[s] = usr.id;
            desc |= (0x80u | (uint32_t(C.mcs) << 4)) << (8 * s);
            lg("T 0 D %lld %d %d %d %u\n", (long long)K, s, usr.id, C.mcs, dl_seq);
            dl_seq++;
            any_dl = true;
        }
        int nul = 0;
        for (int s = 0; s < 4; ++s) {
            if (sf == 0 && (s == 1 || s == 3)) continue;   // Slot 1: Uebernahme Epoche/TA, Slot 3: RA-Fenster
            ul[s] = usr.id;
            nul++;
            lg("A 0 U %lld %d %d %d\n", (long long)K, s, usr.id, C.mcs);
        }
        any_ul = nul > 0;
        if (sf == ((usr.id / 2) + 1) % 8) {
            uc[usr.id & 1] = usr.id;
            lg("A 0 C %lld %d %d\n", (long long)K, usr.id & 1, usr.id);
        }
    }
    for (int s = 0; s < 4; ++s) asg_lo |= uint32_t(dl[s]) << (4 * s) | uint32_t(ul[s]) << (16 + 4 * s);
    asg_hi = uint32_t(uc[0]) | uint32_t(uc[1]) << 4;
    WR(par ? HNAP_REG_ASSIGN1_LO : HNAP_REG_ASSIGN0_LO, asg_lo);
    WR(par ? HNAP_REG_ASSIGN1_HI : HNAP_REG_ASSIGN0_HI, asg_hi);
    WR(par ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, desc);
    WR(HNAP_REG_COMMIT, 1u << par);
    lg("S 0 %lld %08x %08x %08x\n", (long long)K, asg_lo, asg_hi, desc);
    if (any_dl) n_dl_sf++;
    if (any_ul) n_ul_sf++;
    if (data_on && n_dl_sf >= C.ndata && n_ul_sf >= C.ndata) {
        data_on = false;
        k_stop = K + 4;
        lg("I 0 data_stop %lld\n", (long long)K);
    }
}

static void bs_rxq() {
    uint32_t lvl = RD(HNAP_REG_RXQ_LEVEL);
    Pkt p;
    while (read_pkt(p, lvl)) {
        if (p.type() == 6) {
            int timing = sx(p.w[3] >> 16, 16);
            int crc_ok = int((p.w[0] >> 12) & 1);
            ev(0, "ASSOC_REQ", "%d %d %s", timing, crc_ok, hexs(p.b).c_str());
            if (crc_ok && timing >= 0 && p.b.size() >= 2) {
                int ru = p.b[0];
                if (usr.k_bound < 0 || usr.rachuser == ru) {
                    usr.id = 2;
                    usr.rachuser = ru;
                    usr.ta = timing;
                    WR(HNAP_REG_CTX_CMD, (1u << 4) | uint32_t(usr.id));
                    WR(A_USERTAB + 4 * uint32_t(usr.id), 1u | (uint32_t(C.mcs) << 1));
                    uint32_t ut = RD(A_USERTAB + 4 * uint32_t(usr.id));
                    uint32_t snap = RD(HNAP_REG_TB_TX);
                    int64_t K = int64_t((snap >> 20) & 0xFFF) * 8 + ((snap >> 16) & 7);
                    if (usr.k_bound < 0) usr.k_bound = K;
                    data_on = true;
                    ev(0, "BIND", "%d %d %08x", usr.id, timing, ut);
                    std::vector<uint8_t> b(62, 0);
                    uint32_t r = 0x2545F491u ^ uint32_t(timing);
                    for (int i = 8; i < 60; ++i) {           // Fuellbytes zufaellig wie die MAC (mac_channels.c)
                        r ^= r << 13; r ^= r >> 17; r ^= r << 5;
                        b[i] = uint8_t(r);
                    }
                    b[0] = 0xA5; b[1] = 0x01; b[2] = uint8_t(ru); b[3] = uint8_t(usr.id);
                    b[4] = uint8_t(timing); b[5] = uint8_t(timing >> 8);
                    b[6] = uint8_t(C.mcs); b[7] = uint8_t(C.mcs);
                    uint32_t c = crc_liquid(b.data(), 60, 16);
                    b[60] = uint8_t(c >> 8); b[61] = uint8_t(c);
                    bcast_q.push_back(b);
                }
            }
        }
    }
}

static void bs_sw() {
    cur = 0;
    if (C.winprobe) win_probe();
    init_common(0x0, I_SF | I_RXQ | I_RACH | I_LATE | I_ERR);
    int p1_reads = 0;
    while (!finish_req) {
        WAIT_IRQ();
        if (finish_req) break;
        uint32_t st = RD(HNAP_REG_IRQ_STATUS);
        WR(HNAP_REG_IRQ_STATUS, st & ~I_RXQ);
        if (st & I_SF) {
            uint32_t snap = RD(HNAP_REG_SCHED_SNAP);
            int64_t K = int64_t((snap >> 20) & 0xFFF) * 8 + ((snap >> 16) & 7) + 1;
            if (k_stop >= 0 && K >= k_stop) { finish_req = true; finish_why = "ok"; break; }
            bs_schedule(K);
            if (usr.k_bound >= 0 && n_ul_sf >= C.p1_from) {   // Pilot-Fit-Steigung des Nutzerkontexts
                uint32_t a = A_CTX + 4 * ((uint32_t(usr.id) << 7) | (44u << 1));
                uint32_t p1 = RD(a);
                lg("P1 0 %lld %d\n", (long long)K, int(p1));
                p1_reads++;
            }
        }
        if (st & (I_LATE | I_ERR)) {
            uint32_t e = RD(HNAP_REG_ERR_STATUS);
            WR(HNAP_REG_ERR_STATUS, e);
            ev(0, "ERRSTAT", "%08x", e);
        }
        if (st & I_RXQ) {
            bs_rxq();
            WR(HNAP_REG_IRQ_STATUS, I_RXQ);
        }
    }
    final_dump();
}

// ---------------------------------------------------------------------------------------------- UE
static bool ue_assoc = false;
static int ue_id = 0, ue_try = 0, ue_ta = 0;

static void ue_rxq() {
    uint32_t lvl = RD(HNAP_REG_RXQ_LEVEL);
    Pkt p;
    while (read_pkt(p, lvl)) {
        int t = p.type();
        if (t == 1 && !ue_assoc && p.b.size() >= 8 && ((p.w[0] >> 12) & 1) && p.b[0] == 0xA5 && p.b[1] == 1 &&
            p.b[2] == uint8_t(C.rachuser)) {
            ue_assoc = true;
            ue_id = p.b[3];
            ue_ta = sx(uint32_t(p.b[4]) | (uint32_t(p.b[5]) << 8), 16);
            int dl_mcs = p.b[6];
            WR(HNAP_REG_UE_ID, uint32_t(ue_id) | (1u << 4) | (uint32_t(dl_mcs) << 8));
            WR(HNAP_REG_TIMING_ADVANCE, C.ta_mode ? (uint32_t(ue_ta) & 0x1FFF) : 0u);
            ev(1, "ASSOC", "%d %d %d", ue_id, ue_ta, C.ta_mode ? ue_ta : 0);
        }
    }
}

static void ue_dlctrl_irq() {
    uint32_t d = RD(HNAP_REG_UE_DLCTRL);
    int sf = int((d >> 24) & 7), par = sf & 1, crc = int((d >> 16) & 1);
    lg("DLC 1 %08x\n", d);
    if (!ue_assoc) {
        if (sf == 1) {                         // RA im UL-Subframe 0 dieses Frames (ARCH §8.4)
            WR(HNAP_REG_UE_RACH, (1u << 16) | (uint32_t(ue_try & 0xFF) << 8) | uint32_t(C.rachuser));
            ev(1, "SEND_RA", "%d", ue_try);
            ue_try++;
        }
        return;
    }
    if (!crc) return;
    int ul = int((d >> 8) & 15), uc = int((d >> 12) & 3);
    if (!ul && !uc) return;
    uint32_t desc = 0;
    std::vector<uint8_t> b;
    for (int s = 0; s < 4; ++s) {
        if (!(ul & (1 << s))) continue;
        gen_payload(1, ul_seq, C.mcs, b);
        wr_txmem(par, s, b);
        desc |= (0x80u | (uint32_t(C.mcs) << 4)) << (8 * s);
        lg("T 1 U %d %d %d %d %u\n", sf, s, ue_id, C.mcs, ul_seq);
        ul_seq++;
    }
    if (uc) {
        int c = (uc & 1) ? 0 : 1;
        uint8_t u3[3] = {uint8_t(0xC0 | c), uint8_t(ul_seq), 0};
        u3[2] = uint8_t(crc_liquid(u3, 2, 8));
        WR(HNAP_REG_UE_ULCTRL, uint32_t(u3[0]) | (uint32_t(u3[1]) << 8) | (uint32_t(u3[2]) << 16) | (1u << 24) |
                               (uint32_t(c) << 25) | (uint32_t(par) << 26));
        lg("T 1 C %d %d %d %02x%02x%02x\n", sf, c, ue_id, u3[0], u3[1], u3[2]);
    }
    WR(par ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, desc);
    WR(HNAP_REG_COMMIT, 1u << par);
}

static void ue_sw() {
    cur = 1;
    init_common(0x3, I_RXQ | I_DLC | I_SG | I_SL | I_LATE | I_ERR);
    WR(HNAP_REG_UE_ID, 0);
    while (!finish_req) {
        WAIT_IRQ();
        if (finish_req) break;
        uint32_t st = RD(HNAP_REG_IRQ_STATUS);
        WR(HNAP_REG_IRQ_STATUS, st & ~I_RXQ);
        if (st & (I_SG | I_SL)) lg("I 1 sync %08x\n", st);
        if (st & I_DLC) ue_dlctrl_irq();
        if (st & (I_LATE | I_ERR)) {
            uint32_t e = RD(HNAP_REG_ERR_STATUS);
            WR(HNAP_REG_ERR_STATUS, e);
            ev(1, "ERRSTAT", "%08x", e);
        }
        if (st & I_RXQ) {
            ue_rxq();
            WR(HNAP_REG_IRQ_STATUS, I_RXQ);
        }
    }
    final_dump();
}

// ---------------------------------------------------------------------------------------------- gekreuzt
// xbu: BS-Sender -> UE-Empfaenger in einer Instanz (ROLE tx 0 / rx 1)
static void xbu_sw() {
    cur = 0;
    const int U = 2;
#ifdef MODE_TOP
    WR(HNAP_REG_RXSEL, 0);                    // Antenne: DAC -> Kanal -> ADC in der Testbench
#else
    WR(HNAP_REG_RXSEL, 1);                    // hnap_loop
    WR(HNAP_REG_LOOP_DELAY, uint32_t(C.loop_delay));
    WR(HNAP_REG_LOOP_CFO, uint32_t(C.loop_cfo));
    WR(HNAP_REG_LOOP_GAIN, uint32_t(C.loop_gain));
#endif
    WR(HNAP_REG_UE_ID, uint32_t(U) | (1u << 4) | (uint32_t(C.mcs) << 8));
    if (C.winprobe) win_probe();
    if (C.stpatch) {
        for (uint32_t T = 0; T < 2; ++T) {     // DL und DL-SF0, Symbol 4 (erstes Symbol von DL-Slot 0)
            uint32_t a = 0x01000 + 4 * (T * 64 + 4);
            uint32_t v = RD(a);
            WR(a, v | 0x20);
            uint32_t v2 = RD(a);
            lg("ST %d %05x %08x %08x\n", cur, a, v, v2);
        }
    }
    if (C.sync_thr_set) {
        // Umrechnung SYNC_THR -> lineare Schwellen (Beobachtung der Eingaenge von hnap_sync), danach C.sync_thr
        static const uint32_t tv[] = {0x5C297D71u, 0xFFFFFFFFu, 0x12345678u, 0x00010001u, 0x7D715C29u,
                                      0x5C2A7D70u, 0x00000000u};
        for (uint32_t v : tv) {
            WR(HNAP_REG_SYNC_THR, v);
            WAIT_CYC(100);
            lg("THR %d %08x %u %u\n", cur, v, (unsigned)getf(top->d_thr_det, 0, 21), (unsigned)getf(top->d_thr_sync, 0, 21));
        }
        WR(HNAP_REG_SYNC_THR, C.sync_thr);
        WAIT_CYC(100);
        lg("THR %d %08x %u %u\n", cur, C.sync_thr, (unsigned)getf(top->d_thr_det, 0, 21),
           (unsigned)getf(top->d_thr_sync, 0, 21));
        lg("REG %d %03x %08x\n", cur, HNAP_REG_SYNC_THR, RD(HNAP_REG_SYNC_THR));
    }
    init_common(0x2, I_SF | I_RXQ | I_DLC | I_SG | I_SL | I_LATE | I_ERR);
    int64_t k0 = -1;
    bool lat_read = false;
    while (!finish_req) {
        WAIT_IRQ();
        if (finish_req) break;
        uint32_t st = RD(HNAP_REG_IRQ_STATUS);
        WR(HNAP_REG_IRQ_STATUS, st & ~I_RXQ);
        if (st & I_SG) {
            lg("I 0 sync %08x\n", st);
            if (k0 < 0) {
                uint32_t snap = RD(HNAP_REG_TB_TX);
                k0 = int64_t((snap >> 20) & 0xFFF) * 8 + ((snap >> 16) & 7);
            }
        }
        if ((st & I_SG) && !lat_read) {
            uint32_t ll = RD(HNAP_REG_LAT_LOOP);
            ev(0, "LAT_LOOP", "%u", ll);
            lat_read = true;
        }
        if (st & I_SF) {
            uint32_t snap = RD(HNAP_REG_SCHED_SNAP);
            int64_t K = int64_t((snap >> 20) & 0xFFF) * 8 + ((snap >> 16) & 7) + 1;
            int par = int(K & 1), sf = int(K & 7);
            int nslots = (sf == 0) ? 3 : 4;
            uint32_t asg = 0, desc = 0;
            std::vector<uint8_t> b;
            bool data = (k0 >= 0) && (K > k0 + 1) && (n_dl_sf < C.ndata);
            if (data) {
                if (C.bcast_every > 0 && (K % C.bcast_every) == 0) {
                    int s = nslots - 1;
                    gen_payload(0, dl_seq, 0, b);
                    wr_txmem(par, s, b);
                    asg |= 1u << (4 * s);
                    desc |= 0x80u << (8 * s);
                    lg("T 0 X %lld %d %d %d %u\n", (long long)K, s, 1, 0, dl_seq);
                    dl_seq++;
                    nslots--;
                }
                for (int s = 0; s < nslots; ++s) {
                    gen_payload(0, dl_seq, C.mcs, b);
                    wr_txmem(par, s, b);
                    asg |= uint32_t(U) << (4 * s);
                    desc |= (0x80u | (uint32_t(C.mcs) << 4)) << (8 * s);
                    lg("T 0 D %lld %d %d %d %u\n", (long long)K, s, U, C.mcs, dl_seq);
                    dl_seq++;
                }
                n_dl_sf++;
                // Ende erst, wenn der letzte Kanal auch bei LOOP_DELAY 4095 (60 Symbole) dekodiert ist
                if (n_dl_sf >= C.ndata) k_stop = K + 3;
            }
            WR(par ? HNAP_REG_ASSIGN1_LO : HNAP_REG_ASSIGN0_LO, asg);
            WR(par ? HNAP_REG_ASSIGN1_HI : HNAP_REG_ASSIGN0_HI, 0);
            WR(par ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, desc);
            WR(HNAP_REG_COMMIT, 1u << par);
            lg("S 0 %lld %08x %08x %08x\n", (long long)K, asg, 0u, desc);
            if (k_stop >= 0 && K >= k_stop) { finish_req = true; finish_why = "ok"; }
        }
        if (st & I_DLC) lg("DLC 0 %08x\n", RD(HNAP_REG_UE_DLCTRL));
        if (st & (I_LATE | I_ERR)) {
            uint32_t e = RD(HNAP_REG_ERR_STATUS);
            WR(HNAP_REG_ERR_STATUS, e);
            ev(0, "ERRSTAT", "%08x", e);
        }
        if (st & I_RXQ) {
            uint32_t lvl = RD(HNAP_REG_RXQ_LEVEL);
            Pkt p;
            while (read_pkt(p, lvl)) {}
            WR(HNAP_REG_IRQ_STATUS, I_RXQ);
        }
    }
    final_dump();
}

// xub: UE-Sender (RA) -> BS-Empfaenger in einer Instanz (ROLE tx 1 / rx 0)
static void xub_sw() {
    cur = 0;
#ifdef MODE_TOP
    WR(HNAP_REG_RXSEL, 0);
#else
    WR(HNAP_REG_RXSEL, 1);
    WR(HNAP_REG_LOOP_DELAY, uint32_t(C.loop_delay));
#endif
    init_common(0x1, I_SF | I_RXQ | I_RACH | I_LATE | I_ERR);
    int n_sent = 0, n_got = 0;
    while (!finish_req) {
        WAIT_IRQ();
        if (finish_req) break;
        uint32_t st = RD(HNAP_REG_IRQ_STATUS);
        WR(HNAP_REG_IRQ_STATUS, st & ~I_RXQ);
        if (st & I_SF) {
            uint32_t snap = RD(HNAP_REG_SCHED_SNAP);
            int sf = int((snap >> 16) & 7);
            int64_t K = int64_t(sx((snap >> 20) & 0xFFF, 12)) * 8 + sf;   // UE-Sendezeitbasis beginnt bei Frame -1
            if (sf == 7 && n_sent < C.n_ra && K >= 7) {   // RA im naechsten UL-Subframe 0
                WR(HNAP_REG_UE_RACH, (1u << 16) | (uint32_t(n_sent) << 8) | uint32_t(C.rachuser));
                ev(0, "SEND_RA", "%d", n_sent);
                n_sent++;
            }
            if (n_sent >= C.n_ra && sf == 7 && n_got >= C.n_ra) { finish_req = true; finish_why = "ok"; }
            if (K > 8 * (C.n_ra + 4)) { finish_req = true; finish_why = "timeout_ra"; }
        }
        if (st & (I_LATE | I_ERR)) {
            uint32_t e = RD(HNAP_REG_ERR_STATUS);
            WR(HNAP_REG_ERR_STATUS, e);
            ev(0, "ERRSTAT", "%08x", e);
        }
        if (st & I_RXQ) {
            uint32_t lvl = RD(HNAP_REG_RXQ_LEVEL);
            Pkt p;
            while (read_pkt(p, lvl)) {
                if (p.type() == 6) {
                    int timing = sx(p.w[3] >> 16, 16);
                    int crc_ok = int((p.w[0] >> 12) & 1);
                    ev(0, "ASSOC_REQ", "%d %d %s", timing, crc_ok, hexs(p.b).c_str());
                    n_got++;
                    if (n_got == 1 && crc_ok && timing >= 0) {
                        WR(HNAP_REG_CTX_CMD, (1u << 4) | 2u);
                        WAIT_CYC(400);
                        uint32_t ut = RD(A_USERTAB + 8);
                        ev(0, "BIND", "%d %d %08x", 2, timing, ut);
                    }
                }
            }
            WR(HNAP_REG_IRQ_STATUS, I_RXQ);
        }
    }
    final_dump();
}

// ================================================================================================ Messung
// Laufzeit TX -> RX aus den 256-kS/s-Mitschnitten (Kreuzkorrelation, ganzzahlige Verschiebung)
static void xcorr_report(int ktx, int krx) {
    const auto& x = cap_tx[ktx];
    const auto& y = cap_rx[krx];
    if (x.size() < 20000 || y.size() < 20000) return;
    // Bezug: die letzten 16384 TX-Werte vor dem Ende des kuerzeren Mitschnitts
    size_t n = std::min(x.size(), y.size());
    size_t L = 16384, s0 = n - L - 600;
    double best = -1;
    int bl = 0;
    for (int lag = -64; lag <= 512; ++lag) {
        cplx acc(0, 0);
        double ex = 0, ey = 0;
        for (size_t i = s0; i < s0 + L; ++i) {
            if (int64_t(i) + lag < 0 || i + lag >= y.size()) continue;
            acc += y[i + lag] * std::conj(x[i]);
            ex += std::norm(x[i]);
            ey += std::norm(y[i + lag]);
        }
        double r = (ex > 0 && ey > 0) ? std::abs(acc) / std::sqrt(ex * ey) : 0;
        if (r > best) { best = r; bl = lag; }
    }
    lg("XC %d %d %d %.6f\n", ktx, krx, bl, best);
}

// ================================================================================================ Hauptschleife
int main(int argc, char** argv) {
    parse_args(argc, argv);
    ctxp = new VerilatedContext;
    ctxp->commandArgs(argc, argv);
    std::string logname = C.out + ".log";
    LG = fopen(logname.c_str(), "w");
    if (!LG) { fprintf(stderr, "Mitschrift %s nicht schreibbar\n", logname.c_str()); return 2; }
    if (chdir(C.romdir.c_str()) != 0) { fprintf(stderr, "romdir %s fehlt\n", C.romdir.c_str()); return 2; }
    top = new Vtb{ctxp};
    NINST = (C.scen == "sys") ? 2 : 1;

    // Kanaele
    // Bezugsleistung: voll belegtes Symbol (40 Traeger, |X| = g_data = 1/sqrt(40), IFFT ohne 1/N, Faktor 8196,
    // ofdmframegen.c:165, pluto.c:219) = 8196^2 in I16^2 je Abtastwert
    const double PREF16 = 8196.0 * 8196.0;
#ifdef MODE_TOP
    const double R = 8.0;                       // 2,048 MS/s je 256 kS/s
    p_ref = PREF16 / 256.0;                      // I12-Einheiten am DAC
#else
    const double R = 1.0;
    p_ref = PREF16;
#endif
    {
        ChanCfg c0, c1;
        c0.seed = C.seed * 2 + 1;
        c1.seed = C.seed * 2 + 2;
        if (C.scen == "sys") {
#ifdef MODE_TOP
            c0.delay = c1.delay = C.delay * R;
#else
            c0.delay = c1.delay = C.delay - 1.0;    // ein Abtastwert entsteht im Strobe-Raster
#endif
            c0.cfo = C.cfo / R;
            c1.cfo = -C.cfo / R;
            c0.phase0 = 0.5;
            c1.phase0 = -0.3;
            c0.gain = c1.gain = C.gain;
            double sig2 = (C.snr >= 300.0) ? 0.0 : p_ref * C.gain * C.gain / std::pow(10.0, C.snr / 10.0) * R;
            c0.noise_sigma = c1.noise_sigma = std::sqrt(sig2);
            if (C.mp) { c0.taps = gsm_tu12c1_taps(); c1.taps = gsm_tu12c1_taps(); }
        } else {
            c0.delay = C.loop_delay;                 // top: DAC -> ADC derselben Instanz
            c0.gain = 1.0;
        }
        chan.push_back(new ChanModel(c0));
        chan.push_back(new ChanModel(c1));
        lg("CFG scen=%s mcs=%d delay=%.4f cfo=%.6f gain=%.4f snr=%.2f mp=%d seed=%llu cps=%d ta_mode=%d ndata=%d "
           "compat=%d ul_off=%d rx_off=%d loop_delay=%d noise_sigma=%.6f p_ref=%.3f stpatch=%d winprobe=%d "
           "sync_thr=%u sync_thr_set=%d loop_cfo=%d loop_gain=%d lref=%d dbg=%d mode=%s\n",
           C.scen.c_str(), C.mcs, C.delay, C.cfo, C.gain, C.snr, C.mp, (unsigned long long)C.seed, C.cps,
           C.ta_mode, C.ndata, C.compat, C.ul_off, C.rx_off, C.loop_delay, chan[0]->cfg().noise_sigma, p_ref,
           C.stpatch, C.winprobe, C.sync_thr, C.sync_thr_set, C.loop_cfo, C.loop_gain, C.lref, C.dbg,
#ifdef MODE_TOP
           "top"
#else
           "core"
#endif
        );
    }

    // Software
    if (C.scen == "sys") { sw_start(0, bs_sw); sw_start(1, ue_sw); }
    else if (C.scen == "xbu") sw_start(0, xbu_sw);
    else if (C.scen == "xub") sw_start(0, xub_sw);
    else { fprintf(stderr, "scen?\n"); return 2; }

    top->rst = 3;
    top->clk = 0;
#ifdef MODE_TOP
    top->lclk = 0;
    top->adc_valid = 0;
    top->dac_valid = 0;
    // Zeiten in ps (Brueche exakt): clk 10 ns; l_clk 8,192 MHz (cps 390) bzw. 20 MHz (cps 160)
    const int64_t CLK_HALF = 5000;
    const bool l8 = (C.cps == 390);
    int64_t n_lhalf = 0;
    auto l_edge_t = [&](int64_t n) -> int64_t {    // Zeit der n-ten Halbperiode von l_clk
        if (l8) return n * 61035 + (n * 5) / 32;   // 61 035,156 25 ps
        return n * 25000;
    };
    int64_t t_clk = CLK_HALF, t_l = l_edge_t(1) + 1234;   // Phase zwischen clk und l_clk
    int64_t t_l_base = 1234;
    (void)t_l_base;
#endif
    top->eval();

    const uint64_t max_cyc = uint64_t(C.max_frames) * 34816ull * uint64_t(C.cps + 1) + 200000ull;
    bool sw_all_done = false;
    uint64_t post_finish = 0;
    while (!Verilated::gotFinish()) {
#ifndef MODE_TOP
        top->clk = 0;
        top->eval();
        for (int k = 0; k < NINST; ++k) axi_pre(k);
        top->clk = 1;
        top->eval();
        cyc++;
        bool clk_rise = true;
#else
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
#endif
        if (clk_rise) {
            if (cyc == 20) top->rst = (NINST > 1) ? 0 : 2;      // eine Instanz: die zweite bleibt im Reset
            for (int k = 0; k < NINST; ++k) axi_post(k);
            monitors();
#ifndef MODE_TOP
            core_samples_post();
#else
            top_samples_post_clk();
#endif
            if (cyc > 40) {
                bool all_done = true;
                for (int k = 0; k < NINST; ++k) {
                    Sw& s = SW[k];
                    Axi& a = AX[k];
                    if (s.st == Sw::WOP && a.st == 0 && a.done) {
                        a.done = false;
                        s.res = a.rdata;
                        s.resp = a.resp;
                        s.st = Sw::RUN;
                    }
                    if (s.st == Sw::WIRQ && (getf(top->irq, k, 1) || finish_req)) s.st = Sw::RUN;
                    if (s.st == Sw::WCYC && cyc >= s.wake) s.st = Sw::RUN;
                    if (s.st == Sw::RUN) { cur = k; swapcontext(&main_ctx, &s.ctx); }
                    if (s.st == Sw::WOP && a.st == 0 && !a.done) {
                        a.st = s.op;
                        a.addr = s.addr;
                        a.data = s.data;
                        a.strb = s.strb;
                        a.awv = a.wv = (s.op == 1);
                        a.arv = (s.op == 2);
                        a.t0 = cyc;
                        a.n_ops++;
                        axi_drive(k);
                    }
                    if (s.st != Sw::DONE) all_done = false;
                }
                sw_all_done = all_done;
                if (!go) {
                    bool rdy = true;
                    for (int k = 0; k < NINST; ++k) rdy = rdy && SW[k].ready;
                    if (rdy) {
                        static uint64_t rdy_cyc = 0;
                        if (!rdy_cyc) rdy_cyc = cyc;
                        if (cyc >= rdy_cyc + 2000) { go = true; go_cyc = cyc; lg("I - go %llu\n", (unsigned long long)cyc); }
                    }
                }
            }
            top->eval();
            if (sw_all_done) {
                if (++post_finish > 10) break;
            }
            if (cyc > max_cyc && !finish_req) { finish_req = true; finish_why = "watchdog"; }
            if (finish_req && cyc > max_cyc + 4000000ull) { finish_why += "_hang"; break; }
        }
    }

    // Laufzeitmessung (informativ, Quelle der Instanzen-Paare)
    if (C.scen == "sys") { xcorr_report(0, 1); xcorr_report(1, 0); }
#ifdef MODE_TOP
    else xcorr_report(0, 0);
#endif

    FILE* fs = fopen((C.out + ".sum").c_str(), "w");
    if (fs) {
        fprintf(fs, "finish=%s\ncycles=%llu\ngo_cyc=%llu\n", finish_why.c_str(), (unsigned long long)cyc,
                (unsigned long long)go_cyc);
#ifndef MODE_TOP
        fprintf(fs, "strobes=%llu\n", (unsigned long long)n_stb);
#else
        fprintf(fs, "adc_words=%llu\nl_cycles=%llu\n", (unsigned long long)n_adc, (unsigned long long)l_cyc);
#endif
        for (int k = 0; k < NINST; ++k) {
            Mon& m = MO[k];
            fprintf(fs, "i%d_err2=%llu\ni%d_err3=%llu\ni%d_err4=%llu\ni%d_err5=%llu\ni%d_err6=%llu\ni%d_err7=%llu\n",
                    k, (unsigned long long)m.err[2], k, (unsigned long long)m.err[3], k, (unsigned long long)m.err[4],
                    k, (unsigned long long)m.err[5], k, (unsigned long long)m.err[6], k, (unsigned long long)m.err[7]);
            fprintf(fs, "i%d_rxq_ovf=%llu\ni%d_errvec=%llu\ni%d_errvec_or=%u\ni%d_tb_lost=%llu\n", k,
                    (unsigned long long)m.rxq_ovf, k, (unsigned long long)m.errvec, k, m.errvec_or, k,
                    (unsigned long long)m.tb_lost);
            fprintf(fs, "i%d_sync_gain=%llu\ni%d_sync_loss=%llu\ni%d_rach=%llu\ni%d_dlctrl=%llu\ni%d_epoch=%llu\n", k,
                    (unsigned long long)m.sync_gain, k, (unsigned long long)m.sync_loss, k,
                    (unsigned long long)m.rach, k, (unsigned long long)m.dlctrl, k, (unsigned long long)m.epoch);
            fprintf(fs, "i%d_txsmp=%llu\ni%d_rxsmp=%llu\ni%d_axi_ops=%llu\ni%d_axi_maxlat=%llu\ni%d_axi_slverr=%llu\n",
                    k, (unsigned long long)m.n_txsmp, k, (unsigned long long)m.n_rxsmp, k,
                    (unsigned long long)AX[k].n_ops, k, (unsigned long long)AX[k].max_lat, k,
                    (unsigned long long)AX[k].n_slverr);
        }
        fprintf(fs, "chan0_psig=%.4f\nchan0_pnoise=%.6f\nchan1_psig=%.4f\nchan1_pnoise=%.6f\n",
                chan[0]->mean_out_signal_power(), chan[0]->mean_noise_power(), chan[1]->mean_out_signal_power(),
                chan[1]->mean_noise_power());
        fclose(fs);
    }
    fclose(LG);
    top->final();
    delete top;
    delete ctxp;
    return 0;
}
