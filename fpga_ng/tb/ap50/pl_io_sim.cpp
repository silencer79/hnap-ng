// pl_io_sim.cpp - Umsetzung von sw/pl_io.h in der Kosimulation (AP-50): das Verilator-Modell von hnap_top ist
// das "Geraet". Jede Funktion ist ein echter AXI4-Lite-Zugriff auf die Instanz (Koroutine der Software wartet,
// bis die Antwort kommt) bzw. ein Warten auf irq_o in simulierter Zeit. Dieselbe Software (sw/*.c) laeuft am
// Zielsystem mit pl_io_uio.c.
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "pl_io.h"
#include "sim_int.h"

struct pl_dev {
    int k;
};
static pl_dev g_dev[2] = {{0}, {1}};

extern "C" pl_dev *pl_open(const char *name)
{
    // "sim0" / "sim1": Instanz; die Koroutine, die pl_open ruft, muss die der Instanz sein
    int k = (name && !strcmp(name, "sim1")) ? 1 : 0;
    return &g_dev[k];
}
extern "C" void pl_close(pl_dev *d) { (void)d; }

extern "C" uint32_t pl_rd(pl_dev *d, uint32_t off) { return sw_rd(d->k, off); }
extern "C" void pl_wr(pl_dev *d, uint32_t off, uint32_t val) { sw_wr(d->k, off, val); }

extern "C" int pl_wait_irq(pl_dev *d, int timeout_ms)
{
    // Pegel-Interrupt wie UIO nach dem Freigeben: kehrt sofort zurueck, wenn irq_o schon 1 ist
    uint64_t lim = (timeout_ms < 0) ? 0 : uint64_t(double(timeout_ms) * 1000.0 * sim_clk_per_us());
    return sw_wait_irq(d->k, lim);
}

// Zeit in HNAP-Zeit (256 kS/s): die Simulation laeuft mit cps Takten je Abtastwert statt 390,625
extern "C" void pl_sleep_us(pl_dev *d, uint32_t us) { sw_wait_cyc(d->k, uint64_t(double(us) * sim_clk_per_us() + 0.5)); }

extern "C" uint64_t pl_time_us(pl_dev *d)
{
    (void)d;
    return uint64_t(double(sim_cycle()) / sim_clk_per_us());
}
