/* hnap_tools.h - Logik der Werkzeuge hnapctl, iqcap, iqplay (AP-50), unabhaengig vom Zugriffsweg (pl_io.h)
 *
 * Die Programme sind duenne Huellen (hnapctl.c, iqcap.c, iqplay.c); tb/ap50 ruft dieselben Funktionen gegen
 * das Verilator-Modell von hnap_top auf.
 *
 * AP-51 (Korrekturplan, docs/abweichungen/ap51.md): Register der axi_ad9361-Kerne (hnap_adi_*), Gesundheitsgatter
 * (hnap_gesund), fpga0-Gatter (hnap_pl_bereit) und Schutz der SLVERR-Fenster (hnap_fenster_gesperrt). Der einzige
 * Codepfad fuer die ADI-Kernregister ist hnapctl adi-setup.
 * Pruefhaken: HNAP_MEM (Pfad statt /dev/mem, in hnap_adi_open und pl_open("mem")) und HNAP_WURZEL (Praefix vor
 * /sys/class/fpga_manager/fpga0/state, in hnapctl) gibt es NUR fuer Pruefungen ohne Geraet (tb/ap51, tb/ap54).
 */
#ifndef HNAP_TOOLS_H
#define HNAP_TOOLS_H

#include <stdint.h>
#include <stdio.h>
#include "pl_io.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Registername -> Offset (Namen wie ARCH §8.2 ohne HNAP_REG_), -1 wenn unbekannt; Zahlen werden akzeptiert */
int  hnap_reg_lookup(const char *name);
const char *hnap_reg_name(uint32_t off);
/* Statusbericht (ID, VERSION, FEATURES, STATUS, ERR_STATUS, COMMIT_STATUS, Zeitbasis, Sync, CNT_*, STAT_*, NG_CFG;
 * dazu eine Zeile "NG" mit FEATURES[5] und den Feldern von NG_CFG) */
void hnap_status(pl_dev *d, FILE *o);
/* M2, NG-Empfang: Zeilen "NG-Empfang" (CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA; mit warte_ms > 0 dazu der Zuwachs in dieser
 * Zeit) und "NG-Rolle UE|BS" (UE_ID, bc_stufe, TIMING_ADVANCE, Offsets, PTT bzw. USERTAB der angemeldeten Nutzer) */
void hnap_status_ng(pl_dev *d, FILE *o, unsigned warte_ms);
/* Takt- und Strobe-Pruefung fuer hnap_up.sh: STAT_LCLK_HZ = soll +- tol, STAT_STROBE adc/dac = 4.
 * Rueckgabe 0 = in Ordnung; Bericht in msg. */
int  hnap_check_clk(pl_dev *d, uint32_t soll, uint32_t tol, char *msg, int msglen);

/* iqcap: RX-Ring einfrieren (Trigger 0 = sofort einfrieren, 1..6 Ereignis, 7 sofort mit Nachlauf) und
 * chronologisch lesen. n <= 8192 Werte; liefert t_abs[15:0] des ersten Werts. Rueckgabe Zahl der Werte. */
int  hnap_iqcap(pl_dev *d, unsigned trig, int timeout_ms, int16_t *i, int16_t *q, unsigned n, uint16_t *t0);
/* iqplay: Folge in den TX-Ring schreiben und abspielen (mode 1: TX, RING_CTRL.tx_ring_play; mode 2: als
 * RX-Einspeisung, RXSEL = 2). Beginn lead Abtastwerte nach dem aktuellen t_abs; die Funktion schreibt laufend
 * nach (hoechstens 8191 voraus). Rueckgabe t_abs[15:0] des ersten Werts oder -1. */
int  hnap_iqplay(pl_dev *d, int mode, const int16_t *i, const int16_t *q, unsigned n, unsigned lead);

/* FEC-Auftrag (FEC_IN/FEC_JOB/FEC_OUT, ap32.md §4): soft[0..nsoft), Ergebnis out (nbytes), Rueckgabe crc_ok
 * oder -1 bei Zeitueberschreitung */
int  hnap_fec_job(pl_dev *d, unsigned mcs, unsigned ctrl_kind, unsigned descr, unsigned deintlv,
                  const uint8_t *soft, unsigned nsoft, uint8_t *out, unsigned nbytes);

/* ---------------------------------------------------------------- AP-51 */

/* Transceiver-IP axi_ad9361: Basis 0x7902_0000, Laenge 64 KiB (TV2/docs/spec/07_PS_PL_CONTRACT.md:1955; HNAP:
 * docs/11 B9). Empfangskern ab 0x0000, Sendekern ab 0x4000 (07:1957-1958). */
#define HNAP_ADI_BASE 0x79020000u
#define HNAP_ADI_SIZE 0x00010000u

/* Zugriff auf die ADI-Kerne. hnap_adi_open setzt rd/wr auf die /dev/mem-Abbildung (map, fd); Pruefungen setzen
 * rd/wr/ctx selbst (Registerattrappe). off = Byte-Offset ab HNAP_ADI_BASE, Zugriffe 32 bit. */
typedef struct hnap_adi {
    uint32_t (*rd)(void *ctx, uint32_t off);
    void (*wr)(void *ctx, uint32_t off, uint32_t val);
    void *ctx;
    volatile uint32_t *map;
    int fd;
} hnap_adi;

/* fpga0-Gatter (R-01-17; Muster TV2/sw/hal/tetra_hal.c:189-206): liest <wurzel>/sys/class/fpga_manager/fpga0/state,
 * schneidet ein abschliessendes '\n' ab. 0 nur bei "operating"; sonst und bei nicht lesbarer Datei -1.
 * wurzel = "" (oder NULL) fuer das Zielsystem. */
int  hnap_pl_bereit(const char *wurzel);

/* HNAP_ADI_SIZE ab HNAP_ADI_BASE abbilden (Pfad getenv("HNAP_MEM"), Vorgabe /dev/mem; O_RDWR | O_SYNC).
 * Rueckgabe 0 oder -1 (errno bleibt erhalten). */
int  hnap_adi_open(hnap_adi *a);
void hnap_adi_close(hnap_adi *a);

/* TETRA-Satz der Kernregister (TV2 07:1967-1979; tetra_hal_trx_kerne, tetra_hal.c:400-415): erst alle 11 Werte
 * schreiben (Empfangskern vor Sendekern, TV2 01_PLATFORM.md:800-801), dann alle 11 in derselben Reihenfolge lesen
 * und als ganzes 32-bit-Wort vergleichen. Jede Abweichung als Zeile "0x7902xxxx soll 0x... ist 0x..." in msg.
 * Rueckgabe: Zahl der Abweichungen (0 = gleich). Nur bei 0 und dac_sync != 0 danach 0x4044 <- 0x1 (DAC-Sync,
 * D07 O15); dessen Ruecklesewert wird nur gemeldet. Nie 0x251, nie 0x0414/0x0454, nie 0x4498/0x44D8. */
int  hnap_adi_setup(hnap_adi *a, int dac_sync, char *msg, int len);

/* Nur lesen: je Zeile "0x%04x = 0x%08x" fuer 0x0040, 0x0044, 0x005C, 0x0400, 0x0414, 0x0440, 0x0454, 0x0480,
 * 0x04C0, 0x4040, 0x4044, 0x4048, 0x404C, 0x405C, 0x4418, 0x4458 (Messpunkte M2/M2b, docs/11:186-187,882). */
void hnap_adi_dump(hnap_adi *a, FILE *o);

/* Gesundheitsgatter (C3; Schleife wie TV2/sw/werkzeug/tetra_bringup.c:169-175, mit Zaehler statt Uhr): je Runde
 * alle Bedingungen; alle erfuellt -> 0; sonst nach t >= frist_ms die Maske der letzten Runde, dazwischen
 * pl_sleep_us(raster_ms * 1000). Maske: 1 hnap_check_clk != 0 (ID, STAT_LCLK_HZ soll +- tol, STAT_STROBE 4/4);
 * 2 STATUS.lclk_alive = 0; 4 ADI 0x005C Bit 0 = 0; 8 ADI 0x405C Bit 0 = 0. msg nennt die Werte der letzten Runde.
 * raster_ms = 0: genau eine Runde. */
int  hnap_gesund(pl_dev *d, hnap_adi *a, uint32_t soll, uint32_t tol, uint32_t frist_ms, uint32_t raster_ms,
                 char *msg, int len);

/* SLVERR-Fenster (R11): 1, wenn off in SYMTAB (0x01000..0x01FFF) liegt und CTRL.rst_tx = 1 ist
 * (rtl/hnap_core.v:329), oder in CTX (0x04000..0x05FFF) und CTRL.rst_rx = 1 (hnap_core.v:235,486,499;
 * hnap_ctx_ram.v:363-368); dort antwortet niemand, nach XB_TIMEOUT kaeme SLVERR (hnap_axil_regs.v:564-577).
 * Sonst 0. Ein belegter CTX (hnap_ctx_ram.v:174) laesst sich so nicht erkennen. */
int  hnap_fenster_gesperrt(uint32_t ctrl, uint32_t off);

#ifdef __cplusplus
}
#endif
#endif
