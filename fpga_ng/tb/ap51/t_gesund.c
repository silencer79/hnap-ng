/* t_gesund.c - Pruefprogramm T4 (tb/ap51): hnap_gesund an der Stub-pl_io (virtuelle Uhr) mit Frist 3000 ms und
 * Raster 100 ms (TV2/sw/werkzeug/tetra_bringup.c:53-55; TV2 01_PLATFORM.md:804)
 *
 *   t_gesund <fall>     fall: a | b | c | d1 | d2 | d3 | d4 | e | f | g | h
 *
 * Gutlage (alles in Ordnung): ID 0x484E4150, STAT_LCLK_HZ 85899, STAT_STROBE 0x0404, STATUS 0x21,
 * ADI 0x005C = 0x5, 0x405C = 0x1 (Lesewerte am TETRA-Geraet, TV2 07:1969,1977). Soll 85899, Toleranz 9
 * (ARCHITEKTUR.md:361). Eine Runde = ein Lesezugriff auf STAT_LCLK_HZ; ihre virtuelle Zeit wird aufgezeichnet.
 * Ausgabe: eine JSON-Zeile mit den Messwerten. Exit 0 = Fall erfuellt, 1 = nicht erfuellt, 2 = Aufruf.
 */
#include "hnap_tools.h"
#include "hnap_regs.h"
#include "stub_pl_io.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FRIST_MS  3000u
#define RASTER_MS 100u
#define SOLL      85899u
#define TOL       9u

static uint64_t adc_gueltig_ab_us;   /* ab dieser virtuellen Zeit liest 0x005C 0x5, vorher 0x4 */
static uint32_t dac_status;
static unsigned adi_lesen;

static uint32_t a_rd(void *ctx, uint32_t off)
{
    (void)ctx;
    adi_lesen++;
    if (off == 0x005Cu) return stub_t_us >= adc_gueltig_ab_us ? 0x5u : 0x4u;
    if (off == 0x405Cu) return dac_status;
    return 0;
}

static void a_wr(void *ctx, uint32_t off, uint32_t val) { (void)ctx; (void)off; (void)val; }

int main(int argc, char **argv)
{
    if (argc != 2) { fprintf(stderr, "t_gesund <fall>\n"); return 2; }
    const char *f = argv[1];
    stub_ruecksetzen();
    stub_setze(HNAP_REG_ID, 0x484E4150u);
    stub_setze(HNAP_REG_STAT_LCLK_HZ, 85899u);
    stub_setze(HNAP_REG_STAT_STROBE, 0x0404u);
    stub_setze(HNAP_REG_STATUS, 0x21u);
    adc_gueltig_ab_us = 0;
    dac_status = 0x1u;
    adi_lesen = 0;

    int soll_rc;                 /* erwartete Rueckgabe */
    unsigned soll_runden = 0;    /* 0 = nicht geprueft */
    uint64_t soll_ende_us = UINT64_MAX;
    if (!strcmp(f, "a")) { soll_rc = 0; soll_runden = 1; soll_ende_us = 0; }
    else if (!strcmp(f, "b")) { adc_gueltig_ab_us = UINT64_MAX; soll_rc = 4; soll_runden = 31; soll_ende_us = 3000000u; }
    else if (!strcmp(f, "c")) { adc_gueltig_ab_us = 1250000u; soll_rc = 0; soll_runden = 14; soll_ende_us = 1300000u; }
    else if (!strcmp(f, "d1")) { stub_setze(HNAP_REG_STAT_LCLK_HZ, 85890u); soll_rc = 0; soll_runden = 1; }
    else if (!strcmp(f, "d2")) { stub_setze(HNAP_REG_STAT_LCLK_HZ, 85908u); soll_rc = 0; soll_runden = 1; }
    else if (!strcmp(f, "d3")) { stub_setze(HNAP_REG_STAT_LCLK_HZ, 85889u); soll_rc = 1; soll_runden = 31; }
    else if (!strcmp(f, "d4")) { stub_setze(HNAP_REG_STAT_LCLK_HZ, 85909u); soll_rc = 1; soll_runden = 31; }
    else if (!strcmp(f, "e")) { stub_setze(HNAP_REG_STAT_STROBE, 0x0504u); soll_rc = 1; soll_runden = 31; }
    else if (!strcmp(f, "f")) { stub_setze(HNAP_REG_STATUS, 0x20u); soll_rc = 2; soll_runden = 31; }
    else if (!strcmp(f, "g")) { dac_status = 0x0u; soll_rc = 8; soll_runden = 31; }
    else if (!strcmp(f, "h")) { stub_setze(HNAP_REG_ID, 0x54455432u); soll_rc = 1; soll_runden = 31; }
    else { fprintf(stderr, "unbekannter Fall %s\n", f); return 2; }

    hnap_adi a;
    memset(&a, 0, sizeof a);
    a.rd = a_rd;
    a.wr = a_wr;
    a.fd = -1;
    char msg[1024];
    int rc = hnap_gesund(NULL, &a, SOLL, TOL, FRIST_MS, RASTER_MS, msg, sizeof msg);
    unsigned runden = stub_lesezahl(HNAP_REG_STAT_LCLK_HZ);

    /* Raster: Runde k liegt bei k * 100 ms virtuell */
    int raster_ok = 1;
    for (unsigned k = 0; k < runden; k++)
        if (stub_lesezeit(HNAP_REG_STAT_LCLK_HZ, k) != (uint64_t)k * RASTER_MS * 1000u) raster_ok = 0;
    int ok = rc == soll_rc && (soll_runden == 0 || runden == soll_runden) && raster_ok &&
             stub_schlaf_aufrufe + 1u == runden && (soll_ende_us == UINT64_MAX || stub_t_us == soll_ende_us);
    if (!strcmp(f, "b")) ok = ok && strstr(msg, "ADI 0x005C = 0x00000004") != NULL;

    printf("{\"fall\":\"%s\",\"rueckgabe\":%d,\"soll\":%d,\"runden\":%u,\"pl_sleep_us\":%u,\"t_ende_ms\":%llu,"
           "\"raster_ok\":%d,\"adi_lesezugriffe\":%u,\"msg\":\"", f, rc, soll_rc, runden, stub_schlaf_aufrufe,
           (unsigned long long)(stub_t_us / 1000u), raster_ok, adi_lesen);
    for (const char *p = msg; *p; p++) {
        if (*p == '"' || *p == '\\') putchar('\\');
        putchar(*p);
    }
    printf("\"}\n");
    return ok ? 0 : 1;
}
