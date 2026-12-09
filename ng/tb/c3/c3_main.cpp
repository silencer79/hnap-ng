// c3_main.cpp - Verilator-Rahmen des Prüfstands C3 (ng/tb/c3, Arbeitspaket C3.14; Läufe C3.16, C3.18): Kopie von
//               ng/tb/c2/c2_main.cpp (dort unverändert). Geändert nur: Kopfdatei c3_int.h und zusätzliche Zeilen der Mitschrift
//               aus den Abgriffen d_c3_* von tb_c3.v (t_abs = Abtastzähler der Instanz, takt = Takt seit dem Start):
//                 TVJ inst k t_abs takt          ng_tbv nimmt einen Dekodierauftrag an (K = 36, 64, 34)
//                 TVL inst k dauer t_abs takt    ng_tbv: letztes Blockbit, dauer = Takte seit der Annahme (Zeitvorgabe 36·K + 104)
//                 U1AKT inst pegel t_abs         ue_u1_akt bei jeder Änderung (c3_naht.md §4.1, §7)
//                 SBTX inst t_abs takt           cnt_sb_tx (BS: Systemblock mit Zellen gesendet)
//                 Stufe 2 (tb_c3.v mit C3_STUFE2, sonst liegen die Abgriffe auf 0 und es gibt keine Zeile):
//                 EPO3 inst t_abs takt           Epochenbefehl von ng_slotctl
//                 RA3 inst ra_timing ra_n0 t_abs takt   ra_stb (BS: RA-Akquisition im zulässigen Bereich)
//                 AKQ3 inst t_abs takt, VERL3 inst t_abs takt   ev_acq, ev_loss
//                 ST3 inst sync_st t_abs         sync_st bei jeder Änderung (27 bit hex)
//                 CSY inst cnt_sy t_abs          Pulse cnt_sy ≠ 0 (Bit 0 frei, 1 abgelehnt, 2 Verlust, 3 DET, 4 S1-Fehl)
// Herkunft (c2_main.cpp):
// c2_main.cpp - Verilator-Rahmen des Prüfstands C2 (ng/tb/c2, Arbeitspaket C2.12; Läufe C2.15): Kopie von
//               ng/tb/c1/c1_main.cpp. Geändert nur: Kopfdatei c2_int.h und zusätzliche Zeilen der Mitschrift aus den
//               Abgriffen d_c2_* von tb_c2.v (t_abs = Abtastzähler der Instanz wie bei U2AKT):
//                 T2AKT inst pegel t_abs          ue_t2_akt bei jeder Änderung (Klasse KT; für rahmen_fest_rx regs['t2_akt'])
//                 QOK inst slot sf t_abs takt      q_ok_stb (Prüfsumme eines DL-Pakets richtig)
//                 TONP inst symbol t_abs takt      Punkt P eines Tonsymbols (symbol 0 = T1, 1 = T2)
//                 TONB inst symbol ptt t_abs takt  Punkt B (ptt = P hatte die PTT angefordert)
//                 TFD inst t_abs takt, TKQ inst t_abs takt   BS: FFT des Tonfensters fertig, Tonpaket angemeldet
//               Die Einstellungen von C2 kommen nicht über neue Schlüssel, sondern über den Ablaufplan (c2_glue.c,
//               Aktion c2cfg). Herkunft (c1_main.cpp):
//               Verilator-Rahmen des Prüfstands C1 (ng/tb/c1, Arbeitspaket C1.10/C1.11): Kopie von ng/tb/m2/m2_main.cpp.
//               Geändert gegenüber M2 nur: Kopfdatei c1_int.h, Vorgabe ng_cfg = 0x312 (NG_CFG.sw_en = 1), Schlüssel des
//               Musterbetriebs von hnap_ng (muster=dl|ul|beide, al, kand, ue_al, ue_kand, ek, ta) und ihre Weitergabe an
//               c1_glue.c, Szenario "muster" (C1.11) und "mac" (C1.16, nur Vtb_mac). Alles Übrige (Koroutinen, AXI-Master, Kanal, Mitschrift W/R/PKT …,
//               Abgriffe NGEV/NGJ/DLCSTB …) ist der Rahmen von M2. C1.11: zusätzliche Zeilen der Mitschrift aus den
//               Abgriffen d_c1_* von tb_c1.v: NGF inst form maske n0 t_abs phase (Schlitzauftrag angenommen; phase = Takte seit dem letzten tb_stb), U2AKT inst pegel
//               t_abs, KX inst n dtheta t_abs (Kontextregister bei jeder Änderung), SRM inst fehl t_abs, SWS/SWE/SWF inst
//               t_abs (sw_start, sw_ende, sw_fertig; SWF mit phase), F1LD inst sym alter t_abs (Ladeauftrag des SE-Fensters sym − 1).
// Herkunft (m2_main.cpp):
//
// Neu gegenüber m1_main.cpp:
//   - Mitschrift des NG-Zweigs je Kern mit Takt (Zeilen NGEV, NGJ, NGE, NGM, NGC, NGDJ, NGDE, NGPS, NGP, NGERR, NGRST,
//     TBRESTART, STAU), Zeilen W mit t_abs der Instanz, Summen (größte Wartezeit eines alten Pakets am Arbiter, Takte
//     mit zwei vollen Bänken, Abweichung des Schattens der DLCTRL-Zuweisung)
//   - Eingriffe, die der Ablaufplan der C-Seite auslöst (m2_glue.c, Datei plan=): Kanal je Richtung umstellen
//     (Es/N0, Pegel, Ablage – phasenstetig), Richtung stumm schalten, Abtaststrobes einer Instanz aussetzen
//     (tb_lost/tb_restart), Paketstrom 0xA6 vor der RXQ anhalten (Überlast)
//   - Laufende und Zeitgrenze zählen die Sendesymbole der BS (ein Neustart der Zeitbasis setzt den Rahmenzähler zurück)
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
#include <random>

#include "c3_int.h"

typedef std::complex<double> cplx;

// ================================================================================================ Konfiguration
struct Cfg {
    std::string scen = "muster", out = "out", romdir = ".", plan = "";
    int hand = 1;               // Szenario UL: Anmeldung am UE von Hand setzen (0: der echte Ablauf der MAC)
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
    int ng_cfg = 0x312;         // NG_CFG der Software (hnap_ng: 0x312 = 0x302 | sw_en)
    std::string muster = "dl";  // C1: hnap_ng --muster dl|ul|beide
    int al = 1, kand = -1;      // BS: --al 0…3, --kand -1/0…4
    int ue_al = -1, ue_kand = -1;   // UE: --al (−1 = folgt dem Wort), --kand
    int ek = 0x1234;            // --ek
    int ta = 6;                 // UE: --ta (doppelte Streckenlaufzeit im Kern: 2·3 Abtastwerte, ng/tb/m2 sys_*: 6)
    int ta_korr = 0;            // UE: wie "hnap_pl --ta-korr N" (negativ = später senden)
    int rueckfall = -1;         // UE: Rückfallregel der DL-Stufe (-1 = Vorgabe der Software, 0 = aus)
    int rst_alt = 0;            // 1: Startfolge ohne Teil-Reset (cfg.rst_beim_start = 0, Verhalten bis M2)
    int schonfrist = -1;        // UE: cfg.dl_schonfrist (-1 = Vorgabe der Software)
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
        else if (k == "plan") C.plan = v;
        else if (k == "hand") C.hand = atoi(v.c_str());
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
        else if (k == "ta_korr") C.ta_korr = atoi(v.c_str());
        else if (k == "rueckfall") C.rueckfall = atoi(v.c_str());
        else if (k == "rst_alt") C.rst_alt = atoi(v.c_str());
        else if (k == "schonfrist") C.schonfrist = atoi(v.c_str());
        else if (k == "cfo_step_hz") C.cfo_step_hz = atof(v.c_str());
        else if (k == "cfo_step_sf") C.cfo_step_sf = atoi(v.c_str());
        else if (k == "cfo_step_sym") C.cfo_step_sym = atoi(v.c_str());
        else if (k == "muster") C.muster = v;
        else if (k == "al") C.al = atoi(v.c_str());
        else if (k == "kand") C.kand = atoi(v.c_str());
        else if (k == "ue_al") C.ue_al = atoi(v.c_str());
        else if (k == "ue_kand") C.ue_kand = atoi(v.c_str());
        else if (k == "ek") C.ek = int(strtol(v.c_str(), 0, 0));
        else if (k == "ta") C.ta = atoi(v.c_str());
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
static bool watched(uint32_t a)       // Register, TXMEM (Sendebytes als Sollwert) und USERTAB; SYMTAB/Ringe nicht
{
    return a < 0x200 || (a >= 0x2000 && a < 0x4000);
}
uint32_t sw_rd(int k, uint32_t a)
{
    Sw &s = SW[k];
    s.op = 2; s.addr = a; s.st = Sw::WOP;
    sw_yield();
    if (a == 0x000 || a == 0x004 || a == 0x008 || a == 0x04C || a == 0x150 || a == 0x128 || a == 0x12C || a == 0x138 ||
        (a >= 0x180 && a <= 0x194) || a == 0x1E8 || a == 0x1EC || a == 0x0B4)
        fprintf(LG, "%llu R %d %05x %08x\n", (unsigned long long)cyc, k, a, s.res);
    return s.res;
}
void sw_wr(int k, uint32_t a, uint32_t d)
{
    Sw &s = SW[k];
    s.op = 1; s.addr = a; s.data = d; s.st = Sw::WOP;
    sw_yield();
    if (watched(a))   // Zeitpunkt nach der Antwort, mit der Sendezeitbasis der Instanz
        fprintf(LG, "%llu W %d %05x %08x %u %u %u %u %u\n", (unsigned long long)cyc, k, a, d,
                (unsigned)getf(top->d_tx_frame, 16 * k, 16), (unsigned)getf(top->d_tx_sf, 3 * k, 3),
                (unsigned)getf(top->d_tx_sym, 6 * k, 6), (unsigned)getf(top->d_tx_smp, 7 * k, 7),
                (unsigned)getf(top->d_t_abs, 32 * k, 32));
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
// Eingriffe des Ablaufplans (m2_glue.c): je Richtung r (0 DL = Instanz 0 -> 1, 1 UL) Pegel, Ablage, Rauschen, stumm
static double x_gain[2] = {1.0, 1.0}, x_w[2] = {0.0, 0.0}, x_ph[2] = {0.0, 0.0}, x_sigma[2] = {0.0, 0.0};
static bool x_aus[2] = {false, false};
static long pause_cnt[2] = {0, 0};          // so viele Strobes bekommt die Instanz nicht
static std::mt19937_64 x_rng[2];
static std::normal_distribution<double> x_nd(0.0, 1.0);
static long n_bs_sym = 0;                   // Sendesymbole der BS seit dem Start (läuft über einen Neustart weiter)
extern "C" long sim_bs_p(void) { return n_bs_sym; }
extern "C" void sim_kanal(int r, double esn0_db, double gain_db, double cfo_hz)
{
    // Es/N0 je belegtem Träger wie ng/tb/kette/run_kette.py: Rauschleistung = A²·g²·10^(−Es/N0/10)·64/44, A = 8196
    r &= 1;
    double g = std::pow(10.0, gain_db / 20.0);
    x_gain[r] = g;
    x_w[r] = 2.0 * M_PI * cfo_hz / 256000.0;
    x_sigma[r] = (esn0_db >= 100.0) ? 0.0 : 8196.0 * g * std::sqrt(std::pow(10.0, -esn0_db / 10.0) * 64.0 / 44.0);
    sim_log("KANAL %d esn0=%.2f gain_db=%.2f cfo_hz=%.2f sigma=%.3f", r, esn0_db, gain_db, cfo_hz, x_sigma[r]);
}
extern "C" void sim_aus(int r, int on) { x_aus[r & 1] = on != 0; sim_log("AUS %d %d", r & 1, on); }
extern "C" void sim_pause(int inst, int n) { pause_cnt[inst & 1] = n; sim_log("PAUSE %d %d", inst & 1, n); }
// Schwund: periodische komplexe Verstärkung je Richtung (Form aus den Aufnahmen des Funkversuchs M1, m2_sim.h)
static double f_w[2] = {0.0, 0.0}, f_ph[2] = {0.0, 0.0}, f_a1[2], f_am1[2], f_pm1[2], f_am2[2], f_pm2[2], f_norm[2] = {1.0, 1.0};
extern "C" void sim_schwund(int r, double f_hz, double a1, double am1, double pm1, double am2, double pm2)
{
    r &= 1;
    f_w[r] = 2.0 * M_PI * f_hz / 256000.0;
    f_a1[r] = a1; f_am1[r] = am1; f_pm1[r] = pm1; f_am2[r] = am2; f_pm2[r] = pm2;
    f_norm[r] = 1.0 / std::sqrt(1.0 + a1 * a1 + am1 * am1 + am2 * am2);      // mittlere Leistung bleibt 1
    sim_log("SCHWUND %d f=%.3f a1=%.4f am1=%.4f pm1=%.4f am2=%.4f pm2=%.4f norm=%.6f", r, f_hz, a1, am1, pm1, am2, pm2, f_norm[r]);
}
static int stau_soll = 0, halt_soll = 0;
static int slot_soll = 0;                   // C1.16: tb_c1.v slot_halt (ng_rx_slot nimmt keinen Auftrag an), Aktion M slot
extern "C" void sim_slot_halt(int inst, int on)
{
    inst &= 1;
    if (on) slot_soll |= 1 << inst;
    else slot_soll &= ~(1 << inst);
    sim_log("SLOTHALT %d %d", inst, on ? 1 : 0);
}
// on: 0/1 Stau aus/an; 2 Arbiter-Probe "NG wartet auf ein altes Paket"; 3 "altes DLCTRL-Paket wartet auf NG" (tb_m2.v)
extern "C" void sim_stau(int inst, int on)
{
    inst &= 1;
    if (on == 1) stau_soll |= 1 << inst;
    else if (on == 0) stau_soll &= ~(1 << inst);
    else halt_soll |= 1 << (2 * inst + (on == 3 ? 1 : 0));
    sim_log("STAUSOLL %d %d", inst, on);
}
// C4.16: Sprung der Epoche – zusätzliche Verzögerung um ganze Abtastwerte je Richtung (Aktion M versatz R N); n = 0 wie bisher
static int v_n[2] = {0, 0};
static cplx v_buf[2][16];
static unsigned v_w[2] = {0, 0};
extern "C" void sim_versatz(int r, int n)
{
    r &= 1;
    v_n[r] = n < 0 ? 0 : n > 15 ? 15 : n;
    sim_log("VERSATZ %d %d", r, v_n[r]);
}
static inline cplx x_versatz(int r, cplx y)
{
    v_buf[r][v_w[r] & 15u] = y;
    const cplx o = v_buf[r][(v_w[r] - unsigned(v_n[r])) & 15u];
    v_w[r]++;
    return o;
}
static inline cplx x_kanal(int r, cplx y)
{
    y = x_versatz(r, y);
    if (x_aus[r]) y = cplx(0, 0);
    y *= x_gain[r];
    if (x_w[r] != 0.0 || x_ph[r] != 0.0) {
        y *= std::polar(1.0, x_ph[r]);
        x_ph[r] += x_w[r];
        if (x_ph[r] > M_PI) x_ph[r] -= 2.0 * M_PI;
        if (x_ph[r] < -M_PI) x_ph[r] += 2.0 * M_PI;
    }
    if (f_w[r] != 0.0) {
        const double p = f_ph[r];
        y *= (cplx(1.0, 0.0) + f_a1[r] * std::polar(1.0, p) + f_am1[r] * std::polar(1.0, f_pm1[r] - p) +
              f_am2[r] * std::polar(1.0, f_pm2[r] - 2.0 * p)) * f_norm[r];
        f_ph[r] += f_w[r];
        if (f_ph[r] > M_PI) f_ph[r] -= 2.0 * M_PI;
    }
    if (x_sigma[r] > 0.0) {
        const double s = x_sigma[r] * M_SQRT1_2;
        y += cplx(s * x_nd(x_rng[r]), s * x_nd(x_rng[r]));
    }
    return y;
}

struct Mon {
    uint64_t err[8] = {0}, rxq_ovf = 0, errvec = 0, tb_lost = 0, n_txsmp = 0, n_rxsmp = 0, tx_sat = 0;
    uint64_t sync_gain = 0, sync_loss = 0, rach = 0, dlctrl = 0, syncinfo = 0, epoch = 0, jump_big = 0, lat = 0, ra_done = 0;
    uint64_t sy_seek = 0, sy_detect = 0, sy_s1 = 0, sy_acq = 0, sy_reset = 0;
    uint64_t n_st = 0, n_ld = 0, n_eq = 0, n_bj = 0, n_cell = 0;
    uint32_t errvec_or = 0, ctxv = 0;
    int lat_min = 1 << 30, lat_max = -1;      // Takte ant_stb -> tx_stb
    // M2
    uint64_t ng_ev = 0, ng_job = 0, ng_mess = 0, ng_fehl = 0, ng_commit = 0, ng_dj = 0, ng_pdone = 0, ng_ok = 0, ng_bad = 0;
    uint64_t ng_err_slot = 0, ng_err_len = 0, ng_err_p = 0, ng_sjerr = 0, ng_djerr = 0, ng_rst = 0, tb_restart = 0;
    uint64_t voll2 = 0, alt_wait_cur = 0, alt_wait_max = 0, ng_wait_cur = 0, ng_wait_max = 0, schatten = 0;
    uint64_t dj_wait_max = 0, commit_cyc = 0;
    bool commit_offen = false, rst_alt = true, stau_alt = false, busy_alt = false;
    unsigned u2_alt = 0, kx_n_alt = 0;      // C1: letzter Pegel ue_u2_akt, letzter Stand des Kontextregisters
    unsigned t2_alt = 0, tkq_alt = 0;       // C2: letzter Pegel ue_t2_akt, letzter Pegel k_req von ng_ton_det
    unsigned u1_alt = 0, tvj_k = 0;         // C3: letzter Pegel ue_u1_akt, Blocklänge des laufenden Dekodierauftrags
    uint64_t tvj_cyc = 0;                   // C3: Takt der Annahme des laufenden Dekodierauftrags von ng_tbv
    uint32_t st3_alt = 0;                   // C3: letzter Stand von sync_st (Stufe 2)
    uint64_t stb_cyc = 0;                   // C1: Takt des letzten tb_stb der Instanz
    int32_t kx_d_alt = 0;
    std::vector<std::pair<uint32_t, unsigned>> offen;      // (letzter Abtastwert des Schlitzes, Kennung)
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
        y[1] = chan[0]->step(x[0]);      // DL: BS (0) -> UE (1)   (Eingriffe des Ablaufplans nur im Kernbetrieb)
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
            uint32_t ta = uint32_t(getf(top->d_t_abs, 32 * k, 32));
            wr_rec(F_RX[k], ta, sx(getf(top->d_rx_i, 16 * k, 16), 16), sx(getf(top->d_rx_q, 16 * k, 16), 16));
            // Schlitzende: der letzte Fensterwert n0 + 949 steht am Kern (Bezug der Zeitmessung)
            auto &of = MO[k].offen;
            for (size_t j = 0; j < of.size();) {
                if (of[j].first == ta) { sim_log("NGE %d %u %u", k, of[j].second, ta); of.erase(of.begin() + j); }
                else ++j;
            }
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
    y[1] = x_kanal(0, chan[0]->step(in0));   // DL: Instanz 0 -> 1
    y[0] = x_kanal(1, chan[1]->step(in1));   // UL: Instanz 1 -> 0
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
    // liegt ab jetzt an, der Kern übernimmt es mit der nächsten Flanke; eine Instanz in der Pause bekommt keinen Strobe
    int maske = 3;
    for (int k = 0; k < 2; ++k)
        if (pause_cnt[k] > 0) { --pause_cnt[k]; maske &= ~(1 << k); ant_seen[k] = false; }
    top->ant_stb = maske;
    for (int k = 0; k < 2; ++k)
        if (maske & (1 << k)) { ant_cyc[k] = cyc; ant_seen[k] = true; }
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
        // ---- M2: NG-Zweig
        unsigned ta = (unsigned)getf(top->d_t_abs, 32 * k, 32);
        if (getf(top->d_ng_ev, k, 1)) {
            m.ng_ev++;
            bool ung = getf(top->d_dlc_pend_o, k, 1) != getf(top->d_dlc_pend_s, k, 1) ||
                       getf(top->d_dl_asg_o, 8 * k, 8) != getf(top->d_dl_asg_s, 8 * k, 8);
            if (k == 1 && ung) m.schatten++;
            sim_log("NGEV %d %u %u %u %u %u %02x %02x", k, ta, (unsigned)getf(top->d_st_sf, 3 * k, 3),
                    (unsigned)getf(top->d_st_sym, 6 * k, 6), (unsigned)getf(top->d_dlc_pend_o, k, 1),
                    (unsigned)getf(top->d_dlc_pend_s, k, 1), (unsigned)getf(top->d_dl_asg_o, 8 * k, 8),
                    (unsigned)getf(top->d_dl_asg_s, 8 * k, 8));
        }
        if (getf(top->d_ng_job, k, 1)) {
            m.ng_job++;
            uint32_t n0 = uint32_t(getf(top->d_ng_n0, 32 * k, 32));
            unsigned kenn = (unsigned)getf(top->d_ng_kenn, 8 * k, 8);
            if (k == 1 && getf(top->d_dl_asg_o, 8 * k, 8) != getf(top->d_dl_asg_s, 8 * k, 8)) m.schatten++;
            m.offen.push_back(std::make_pair(n0 + 949u, kenn));
            sim_log("NGJ %d %u %u %u %d %u", k, n0, (unsigned)getf(top->d_ng_stufe, 4 * k, 4), kenn,
                    sx(getf(top->d_ng_dth, 32 * k, 32), 32), ta);
        }
        if (getf(top->d_ng_mess, k, 1)) {
            m.ng_mess++;
            unsigned fe = (unsigned)getf(top->d_ng_fehl, 2 * k, 2);
            if (fe) m.ng_fehl++;
            sim_log("NGM %d %u %u", k, (unsigned)getf(top->d_ng_mkenn, 8 * k, 8), fe);
        }
        // ---- C1 (Systemprobe C1.11): Fristen Plan §1.3 Nr. 1, 2, Klasse des UE, Kontextregister
        if (getf(top->d_tb_stb, k, 1)) m.stb_cyc = cyc;   // Takt des letzten Abtaststrobes (Phase für die Fristmessung)
        if (getf(top->d_ng_job, k, 1))                    // Schlitzauftrag: Form, Maske, n0, t_abs bei der Annahme, Phase
            sim_log("NGF %d %u %u %u %u %u", k, (unsigned)getf(top->d_c1_form, 2 * k, 2), (unsigned)getf(top->d_c1_maske, 3 * k, 3),
                    (unsigned)getf(top->d_ng_n0, 32 * k, 32), ta, (unsigned)(cyc - m.stb_cyc));
        {
            unsigned u2 = (unsigned)getf(top->d_c1_u2, k, 1);
            if (u2 != m.u2_alt) { sim_log("U2AKT %d %u %u", k, u2, ta); m.u2_alt = u2; }
            unsigned kn = (unsigned)getf(top->d_c1_kx_n, 4 * k, 4);
            int32_t kd = int32_t(getf(top->d_c1_kx_dth, 32 * k, 32));
            if (kn != m.kx_n_alt || kd != m.kx_d_alt) { sim_log("KX %d %u %d %u", k, kn, kd, ta); m.kx_n_alt = kn; m.kx_d_alt = kd; }
        }
        if (getf(top->d_c1_sr_mess, k, 1)) sim_log("SRM %d %u %u", k, (unsigned)getf(top->d_c1_sr_fehl, 3 * k, 3), ta);
        // ---- C2 (Systemprobe C2.15): Klasse KT, Fristen Z1, Z2, Z6, Z8 der C2-Naht §8 (Kopf)
        {
            unsigned t2 = (unsigned)getf(top->d_c2_t2, k, 1);
            if (t2 != m.t2_alt) { sim_log("T2AKT %d %u %u", k, t2, ta); m.t2_alt = t2; }
            unsigned kq = (unsigned)getf(top->d_c2_tkq, k, 1);
            if (kq && !m.tkq_alt) sim_log("TKQ %d %u %llu", k, ta, (unsigned long long)cyc);
            m.tkq_alt = kq;
        }
        if (getf(top->d_c2_qok, k, 1))
            sim_log("QOK %d %u %u %u %llu", k, (unsigned)getf(top->d_c2_qok_slot, 2 * k, 2), (unsigned)getf(top->d_c2_qok_sf, 3 * k, 3),
                    ta, (unsigned long long)cyc);
        if (getf(top->d_c2_tp, k, 1)) sim_log("TONP %d %u %u %llu", k, (unsigned)getf(top->d_c2_tsym, k, 1), ta, (unsigned long long)cyc);
        if (getf(top->d_c2_tb, k, 1))
            sim_log("TONB %d %u %u %u %llu", k, (unsigned)getf(top->d_c2_tsym, k, 1), (unsigned)getf(top->d_c2_tpr, k, 1), ta,
                    (unsigned long long)cyc);
        if (getf(top->d_c2_tfd, k, 1)) sim_log("TFD %d %u %llu", k, ta, (unsigned long long)cyc);
        // ---- C3 (Kopf): ng_tbv, Sender, ng_slotctl (Stufe 2)
        if (getf(top->d_c3_tvj, k, 1)) {
            m.tvj_cyc = cyc;
            m.tvj_k = (unsigned)getf(top->d_c3_tvk, 7 * k, 7);
            sim_log("TVJ %d %u %u %llu", k, m.tvj_k, ta, (unsigned long long)cyc);
        }
        if (getf(top->d_c3_tvl, k, 1))
            sim_log("TVL %d %u %llu %u %llu", k, m.tvj_k, (unsigned long long)(cyc - m.tvj_cyc), ta, (unsigned long long)cyc);
        {
            unsigned u1 = (unsigned)getf(top->d_c3_u1, k, 1);
            if (u1 != m.u1_alt) { sim_log("U1AKT %d %u %u", k, u1, ta); m.u1_alt = u1; }
            uint32_t st3 = (uint32_t)getf(top->d_c3_st, 27 * k, 27);
            if (st3 != m.st3_alt) { sim_log("ST3 %d %07x %u", k, st3, ta); m.st3_alt = st3; }
            unsigned csy = (unsigned)getf(top->d_c3_cnt, 5 * k, 5);
            if (csy) sim_log("CSY %d %02x %u", k, csy, ta);
        }
        if (getf(top->d_c3_sbtx, k, 1)) sim_log("SBTX %d %u %llu", k, ta, (unsigned long long)cyc);
        if (getf(top->d_c3_epo, k, 1)) sim_log("EPO3 %d %u %llu", k, ta, (unsigned long long)cyc);
        if (getf(top->d_c3_ra, k, 1))
            sim_log("RA3 %d %d %u %u %llu", k, sx(getf(top->d_c3_ra_timing, 16 * k, 16), 16),
                    (unsigned)getf(top->d_c3_ra_n0, 32 * k, 32), ta, (unsigned long long)cyc);
        if (getf(top->d_c3_akq, k, 1)) sim_log("AKQ3 %d %u %llu", k, ta, (unsigned long long)cyc);
        if (getf(top->d_c3_verl, k, 1)) sim_log("VERL3 %d %u %llu", k, ta, (unsigned long long)cyc);
        if (getf(top->d_c1_sw_start, k, 1)) sim_log("SWS %d %u", k, ta);
        if (getf(top->d_c1_sw_ende, k, 1)) sim_log("SWE %d %u", k, ta);
        if (getf(top->d_c1_sw_fertig, k, 1)) sim_log("SWF %d %u %u", k, ta, (unsigned)(cyc - m.stb_cyc));
        if (getf(top->d_c1_ld, k, 1))                     // Ladeauftrag eines SE-Fensters: SE = sym − 1, Alter in Abtastwerten
            sim_log("F1LD %d %u %d %u", k, (unsigned)getf(top->d_c1_ld_sym, 4 * k, 4),
                    int32_t(getf(top->d_c1_ld_alter, 32 * k, 32)), ta);
        if (getf(top->d_ng_commit, k, 1)) {
            m.ng_commit++;
            m.commit_cyc = cyc;
            sim_log("NGC %d %u", k, (unsigned)getf(top->d_ng_voll, 2 * k, 2));
        }
        if (getf(top->d_ng_voll, 2 * k, 2) == 3) m.voll2++;
        if (getf(top->d_ng_dj, k, 1)) {
            m.ng_dj++;
            sim_log("NGDJ %d %u %u %u", k, (unsigned)getf(top->d_ng_dtag, 4 * k, 4), (unsigned)getf(top->d_ng_dstufe, 4 * k, 4),
                    (unsigned)getf(top->d_ng_voll, 2 * k, 2));
        }
        if (getf(top->d_ng_dend, k, 1)) sim_log("NGDE %d %u", k, (unsigned)getf(top->d_ng_its, 5 * k, 5));
        if (getf(top->d_ng_pstart, k, 1)) sim_log("NGPS %d", k);
        if (getf(top->d_ng_pdone, k, 1)) { m.ng_pdone++; sim_log("NGP %d", k); }
        if (getf(top->d_ng_cnt_ok, k, 1)) m.ng_ok++;
        if (getf(top->d_ng_cnt_bad, k, 1)) m.ng_bad++;
        bool es = getf(top->d_ng_err_slot, k, 1), el = getf(top->d_ng_err_len, k, 1), ep = getf(top->d_ng_err_p, k, 1);
        bool sj = getf(top->d_ng_sjerr, k, 1), dj = getf(top->d_ng_djerr, k, 1);
        if (es) m.ng_err_slot++;
        if (el) m.ng_err_len++;
        if (ep) m.ng_err_p++;
        if (sj) m.ng_sjerr++;
        if (dj) m.ng_djerr++;
        if (es || el || ep || sj || dj)
            sim_log("NGERR %d slot=%d len=%d p=%d sj=%d dj=%d vec=%02x t=%u", k, es, el, ep, sj, dj,
                    (unsigned)getf(top->d_ng_errvec, 7 * k, 7), ta);
        bool nr = getf(top->d_ng_rst, k, 1);
        if (nr && !m.rst_alt && go) { m.ng_rst++; m.offen.clear(); sim_log("NGRST %d %u", k, ta); }
        m.rst_alt = nr;
        if (getf(top->d_tb_restart, k, 1)) { m.tb_restart++; sim_log("TBRESTART %d %u", k, ta); }
        bool sa = getf(top->d_stau_akt, k, 1);
        if (sa != m.stau_alt) { sim_log("STAU %d %d", k, sa); m.stau_alt = sa; }
        if (sa) halt_soll &= ~(3 << (2 * k));              // Probe angenommen: Anforderung zurücknehmen
        // Beginn und Ende jedes alten Pakets am Arbiter (Zeitbezug für die Arbiter-Proben)
        bool ba = getf(top->d_rq_busy, k, 1) && getf(top->d_rq_own, 2 * k, 2) == 0;
        if (ba != m.busy_alt) { sim_log("ALTP %d %d", k, ba); m.busy_alt = ba; }
        if (getf(top->d_rq_alt_wait, k, 1)) { if (++m.alt_wait_cur > m.alt_wait_max) m.alt_wait_max = m.alt_wait_cur; }
        else m.alt_wait_cur = 0;
        if (getf(top->d_rq_ng_wait, k, 1) && !sa) { if (++m.ng_wait_cur > m.ng_wait_max) m.ng_wait_max = m.ng_wait_cur; }
        else m.ng_wait_cur = 0;
    }
    // BS-Sendesymbol
    if (getf(top->d_tb_stb, 0, 1) && getf(top->d_tx_sym_start, 0, 1) && go) {
        bs_k = long(getf(top->d_tx_frame, 0, 16)) * 8 + long(getf(top->d_tx_sf, 0, 3));
        bs_sym = int(getf(top->d_tx_sym, 0, 6));
        glue_bs_symbol(bs_k, bs_sym);
        n_bs_sym++;
    }
    top->stau = stau_soll;
    top->halt = halt_soll;
    top->slot_halt = slot_soll;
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
    std::string plan_abs;
    if (!C.plan.empty()) {
        char abs_plan[4096];
        if (!realpath(C.plan.c_str(), abs_plan)) { fprintf(stderr, "plan %s fehlt\n", C.plan.c_str()); return 2; }
        plan_abs = abs_plan;
    }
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
        sim_log("CFGC1 muster=%s al=%d kand=%d ue_al=%d ue_kand=%d ek=%04x ta=%d", C.muster.c_str(), C.al, C.kand, C.ue_al,
                C.ue_kand, C.ek, C.ta);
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
    gc.scen = (C.scen == "muster") ? SC_MUSTER : (C.scen == "mac") ? SC_MAC : -1;   // mac: Kompilat Vtb_mac (bau_mac.sh)
    if (gc.scen < 0) { fprintf(stderr, "scen muster|mac\n"); return 2; }
    gc.muster = (C.muster == "dl") ? 1 : (C.muster == "ul") ? 2 : (C.muster == "beide") ? 3 : -1;
    if (gc.muster < 0) { fprintf(stderr, "muster dl|ul|beide\n"); return 2; }
    gc.al = C.al;
    gc.kand = C.kand;
    gc.ue_al = C.ue_al;
    gc.ue_kand = C.ue_kand;
    gc.ek = C.ek;
    gc.ta = C.ta;
    gc.stufe = C.stufe;
    gc.rx_off = C.rx_off;
    gc.ul_off = C.ul_off;
    gc.n_cap = C.n_cap;
    gc.max_sf = C.max_sf;
    gc.ptt_tail = C.ptt_tail;
    gc.ng_cfg = uint32_t(C.ng_cfg);
    gc.hand = C.hand;
    gc.ta_korr = C.ta_korr;
    gc.rueckfall = C.rueckfall;
    gc.rst_alt = C.rst_alt;
    gc.schonfrist = C.schonfrist;
    snprintf(gc.out, sizeof gc.out, "%s", out_abs.c_str());
    snprintf(gc.plan, sizeof gc.plan, "%s", plan_abs.c_str());
    x_rng[0].seed(C.seed * 7919 + 11);
    x_rng[1].seed(C.seed * 7919 + 12);
    glue_init(&gc);
    for (int k = 0; k < 2; ++k) sw_start(k);

    top->rst = 3;
    top->clk = 0;
    top->ant_stb = 0;
    top->stau = 0;
    top->halt = 0;
    top->slot_halt = 0;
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
                "n_cell=%llu ant_tx_min=%d ant_tx_max=%d ng_ev=%llu ng_job=%llu ng_mess=%llu ng_fehl=%llu ng_commit=%llu "
                "ng_dj=%llu ng_pdone=%llu ng_ok=%llu ng_bad=%llu ng_err_slot=%llu ng_err_len=%llu ng_err_p=%llu ng_sjerr=%llu "
                "ng_djerr=%llu ng_rst=%llu tb_restart=%llu voll2=%llu alt_wait_max=%llu ng_wait_max=%llu schatten=%llu", k,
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
                (unsigned long long)m.n_cell, m.lat_min, m.lat_max,
                (unsigned long long)m.ng_ev, (unsigned long long)m.ng_job, (unsigned long long)m.ng_mess,
                (unsigned long long)m.ng_fehl, (unsigned long long)m.ng_commit, (unsigned long long)m.ng_dj,
                (unsigned long long)m.ng_pdone, (unsigned long long)m.ng_ok, (unsigned long long)m.ng_bad,
                (unsigned long long)m.ng_err_slot, (unsigned long long)m.ng_err_len, (unsigned long long)m.ng_err_p,
                (unsigned long long)m.ng_sjerr, (unsigned long long)m.ng_djerr, (unsigned long long)m.ng_rst,
                (unsigned long long)m.tb_restart, (unsigned long long)m.voll2, (unsigned long long)m.alt_wait_max,
                (unsigned long long)m.ng_wait_max, (unsigned long long)m.schatten);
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
