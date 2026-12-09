/* stub_pl_io.h - Steuerung der Stub-Umsetzung von sw/pl_io.h fuer tb/ap51 (T4, T6)
 *
 * Virtuelle Uhr: pl_sleep_us zaehlt nur (stub_t_us += us), pl_time_us liefert stub_t_us. Registerwerte stehen in
 * einem Feld ueber das ganze HNAP-Fenster; stub_wert (wenn gesetzt) ueberschreibt sie als Funktion der virtuellen
 * Zeit. CTRL-Schreibvorgaenge werden wahlweise ignoriert (stub_ctrl_ignorieren, beim pl_open auch ueber die
 * Umgebung STUB_CTRL_IGNORIEREN=1 einschaltbar - fuer hnapctl in T6).
 * Fuer hnapctl in T5 (Vorgaben von gesund mit virtueller Uhr): STUB_REGDATEI = Datei, deren erste HNAP_SIZE Bytes
 * beim pl_open die Anfangswerte der Register sind (Lage wie die UIO-Abbildung); STUB_BERICHT = Datei, an die
 * pl_close eine JSON-Zeile mit virtueller Zeit, pl_sleep_us-Aufrufen (Zahl, kleinster/groesster Wert) und den
 * Lesezugriffen auf STAT_LCLK_HZ (= Runden von hnap_gesund) anhaengt.
 */
#ifndef STUB_PL_IO_H
#define STUB_PL_IO_H

#include <stdint.h>

typedef uint32_t (*stub_wert_fn)(uint32_t off, uint64_t t_us, uint32_t gespeichert);

extern uint64_t stub_t_us;                 /* virtuelle Zeit in us */
extern unsigned stub_schlaf_aufrufe;       /* Zahl der pl_sleep_us-Aufrufe */
extern int stub_ctrl_ignorieren;           /* 1: pl_wr auf CTRL wirkt nicht */
extern stub_wert_fn stub_wert;             /* NULL: gespeicherter Wert */

void     stub_ruecksetzen(void);           /* Register 0, Uhr 0, Zaehler 0, stub_wert NULL, CTRL wirkt */
void     stub_setze(uint32_t off, uint32_t v);
uint32_t stub_lies(uint32_t off);
unsigned stub_lesezahl(uint32_t off);      /* Zahl der pl_rd-Aufrufe auf off */
uint64_t stub_lesezeit(uint32_t off, unsigned k);   /* virtuelle Zeit des k-ten pl_rd auf off (0-basiert) */

#endif
