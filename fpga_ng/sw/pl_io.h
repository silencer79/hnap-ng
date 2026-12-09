/* pl_io.h - Registerzugriff auf die HNAP-PL (ARCH §8, §9) - einzige Stelle, an der die Software die PL anfasst
 *
 * Zwei Umsetzungen derselben Funktionen:
 *   - pl_io_uio.c        Zielsystem: /dev/uioN (mmap 256 KiB + blockierendes read() auf den Interrupt),
 *                        Rueckfall /dev/mem + Abfrage von IRQ_STATUS (ARCH §9: Bindung von generic-uio OFFEN)
 *   - tb/ap50/pl_io_sim.cpp  Kosimulation: Verilator-Modell von hnap_top als "Geraet" (AXI4-Lite-Master,
 *                        Koroutine je Geraet; jeder Zugriff kostet echte Takte des Modells)
 * Alle Zugriffe sind 32 bit, wortweise, Offset in Byte ab HNAP_BASE (sw/hnap_regs.h).
 */
#ifndef HNAP_PL_IO_H
#define HNAP_PL_IO_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct pl_dev pl_dev;

/* Geraet oeffnen: name = "/dev/uio0" (UIO), "mem" (/dev/mem ab HNAP_BASE, ohne Interrupt) oder NULL (Suche
 * nach dem UIO-Knoten mit dem Namen "hnap"). NULL bei Fehler (errno gesetzt). */
pl_dev  *pl_open(const char *name);
void     pl_close(pl_dev *d);

uint32_t pl_rd(pl_dev *d, uint32_t off);
void     pl_wr(pl_dev *d, uint32_t off, uint32_t val);

/* Auf den Interrupt warten (IRQ_F2P[0]; Pegel = (IRQ_STATUS & IRQ_ENABLE) != 0). Rueckgabe 1 = Interrupt,
 * 0 = Zeitueberschreitung (timeout_ms < 0: ohne Grenze), -1 = Fehler. Vor dem Warten gibt die Funktion den
 * Interrupt wieder frei (UIO: write(1)); die Software loescht IRQ_STATUS vorher selbst. */
int      pl_wait_irq(pl_dev *d, int timeout_ms);

/* Wartezeit in Mikrosekunden (Ziel: nanosleep; Simulation: simulierte Zeit) */
void     pl_sleep_us(pl_dev *d, uint32_t us);

/* Monotone Zeit in Mikrosekunden (Ziel: CLOCK_MONOTONIC; Simulation: simulierte Zeit) */
uint64_t pl_time_us(pl_dev *d);

#ifdef __cplusplus
}
#endif
#endif
