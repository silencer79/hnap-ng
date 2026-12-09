/* wrap_adi.c - Ersatz beim Binden fuer tb/ap51 T5 (Rueckleseabweichung an der Kommandozeile)
 *
 * hnapctl wird mit -Wl,--wrap=hnap_adi_open gebunden (sonst dieselben Quellen wie sw/Makefile:64: hnapctl.c,
 * hnap_tools.c, pl_io_uio.c). __wrap_hnap_adi_open ruft das echte hnap_adi_open (Abbildung der HNAP_MEM-Datei)
 * und ersetzt danach nur a->rd: steht in T_ADI_FALSCH ein Offset (dezimal oder 0x...), liefert das Lesen genau
 * dieses Offsets den gespeicherten Wert XOR 0x5A000000, alle anderen Lesezugriffe und alle Schreibzugriffe gehen
 * unveraendert auf die Datei. Ohne T_ADI_FALSCH ist der Ersatz durchsichtig (Gegenprobe).
 */
#include "hnap_tools.h"

#include <stdlib.h>

int __real_hnap_adi_open(hnap_adi *a);
int __wrap_hnap_adi_open(hnap_adi *a);

static uint32_t falsch_off;

static uint32_t falsch_rd(void *ctx, uint32_t off)
{
    uint32_t v = ((hnap_adi *)ctx)->map[off >> 2];
    return off == falsch_off ? v ^ 0x5A000000u : v;
}

int __wrap_hnap_adi_open(hnap_adi *a)
{
    int r = __real_hnap_adi_open(a);
    const char *e = getenv("T_ADI_FALSCH");
    if (r == 0 && e && *e) {
        falsch_off = (uint32_t)strtoul(e, NULL, 0);
        a->rd = falsch_rd;
        a->ctx = a;
    }
    return r;
}
