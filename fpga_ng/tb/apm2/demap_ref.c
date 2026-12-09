/*
 * demap_ref.c - Hilfsprogramm der Testbench AP-M2 (kein Bestandteil des Golden-Models).
 *
 * Ruft den UNVERAENDERTEN Soft-Demapper der C-Referenz (liquid-dsp des HAMNET-Forks, ref/prefix,
 * modem_demodulate_soft) fuer Zellen auf, die bereits auf s16.13 quantisiert sind. Damit laesst sich das
 * Festkomma-Model (model/hnap_fxp/demap.py) bei IDENTISCHEM Eingang gegen die Referenz pruefen
 * (PLAN AP-M2: "QAM |d| <= 1 LSB mit Eingangsquantisierung s16.13").
 *
 *   demap_ref <bps>   < "I Q" je Zeile (Ganzzahlen, s16.13)     > "sym s0 s1 ... s<bps-1>" je Zeile
 *
 * Der Empfaenger sieht den Wert (float)I / 8192.0f; jede s16-Zahl ist so exakt als float darstellbar.
 * Modem-Objekte wie in H/phy/phy_common.c:47-53 (QPSK, QAM16, QAM64, QAM256).
 */
#include <stdio.h>
#include <stdlib.h>
#include <complex.h>
#include <liquid/liquid.h>

int main(int argc, char **argv)
{
    if (argc != 2) { fprintf(stderr, "Aufruf: demap_ref <bps: 2|4|6|8>\n"); return 2; }
    unsigned bps = (unsigned)atoi(argv[1]);
    modulation_scheme ms;
    switch (bps) {
    case 2: ms = LIQUID_MODEM_QPSK; break;
    case 4: ms = LIQUID_MODEM_QAM16; break;
    case 6: ms = LIQUID_MODEM_QAM64; break;
    case 8: ms = LIQUID_MODEM_QAM256; break;
    default: fprintf(stderr, "bps muss 2, 4, 6 oder 8 sein\n"); return 2;
    }
    modem m = modem_create(ms);
    if (modem_get_bps(m) != bps) { fprintf(stderr, "bps passt nicht\n"); return 2; }
    int vi, vq;
    static char obuf[1 << 16];
    setvbuf(stdout, obuf, _IOFBF, sizeof obuf);
    while (scanf("%d %d", &vi, &vq) == 2) {
        if (vi < -32768 || vi > 32767 || vq < -32768 || vq > 32767) { fprintf(stderr, "Wert ausserhalb s16\n"); return 2; }
        float complex r = (float)vi / 8192.0f + _Complex_I * ((float)vq / 8192.0f);
        unsigned s = 0;
        unsigned char soft[8];
        modem_demodulate_soft(m, r, &s, soft);
        printf("%u", s);
        for (unsigned k = 0; k < bps; k++) printf(" %u", soft[k]);
        printf("\n");
    }
    modem_destroy(m);
    return 0;
}
