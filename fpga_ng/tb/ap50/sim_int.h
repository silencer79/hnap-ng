// sim_int.h - interne Naht zwischen ap50_main.cpp (Koroutinen, AXI-Master) und pl_io_sim.cpp (C++)
#ifndef AP50_SIM_INT_H
#define AP50_SIM_INT_H
#include <cstdint>
#include "sim_core.h"

uint32_t sw_rd(int k, uint32_t a);              // AXI-Lesen der Instanz k aus deren Koroutine
void     sw_wr(int k, uint32_t a, uint32_t d);  // AXI-Schreiben
int      sw_wait_irq(int k, uint64_t lim_cyc);  // 1 = irq, 0 = Zeitgrenze (lim 0 = ohne)
void     sw_wait_cyc(int k, uint64_t n);
double   sim_clk_per_us();                     // Takte je Mikrosekunde HNAP-Zeit

#endif
