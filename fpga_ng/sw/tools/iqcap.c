/* iqcap.c - RX-Ring der PL mitschneiden (ARCH §6.7 RXRING, ap32.md §2) (AP-50)
 *
 *   iqcap [-d dev] [-t trigger] [-n anzahl] [-w timeout_ms] ausgabe.txt
 *     trigger 0 = sofort einfrieren (Vorgabe), 1 SYNC_GAIN, 2 SYNC_LOSS, 3 CRC-Fehler, 4 RACH, 5 DLCTRL,
 *     6 SMP_TICK, 7 sofort mit Nachlauf (Belegung ap40.md §3)
 * Ausgabe: Kopfzeile "# t0=<t_abs[15:0] des ersten Werts> len=N", danach je Zeile "I Q" (s16, 256 kS/s).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "hnap_tools.h"

int main(int argc, char **argv)
{
    const char *dev = NULL;
    unsigned trig = 0, n = 8192;
    int tmo = 10000, c;
    while ((c = getopt(argc, argv, "d:t:n:w:")) != -1) {
        if (c == 'd') dev = optarg;
        else if (c == 't') trig = (unsigned)atoi(optarg);
        else if (c == 'n') n = (unsigned)atoi(optarg);
        else if (c == 'w') tmo = atoi(optarg);
        else { fprintf(stderr, "iqcap [-d dev] [-t trig] [-n N] [-w ms] out.txt\n"); return 2; }
    }
    if (optind >= argc || n == 0 || n > 8192 || trig > 7) { fprintf(stderr, "iqcap [-d dev] [-t trig] [-n N<=8192] [-w ms] out.txt\n"); return 2; }
    pl_dev *d = pl_open(dev);
    if (!d) { perror("pl_open"); return 1; }
    static int16_t i[8192], q[8192];
    uint16_t t0 = 0;
    int r = hnap_iqcap(d, trig, tmo, i, q, n, &t0);
    pl_close(d);
    if (r < 0) { fprintf(stderr, "iqcap: Trigger nicht ausgeloest\n"); return 1; }
    FILE *o = fopen(argv[optind], "w");
    if (!o) { perror(argv[optind]); return 1; }
    fprintf(o, "# t0=%u len=%d\n", t0, r);
    for (int k = 0; k < r; k++) fprintf(o, "%d %d\n", i[k], q[k]);
    fclose(o);
    return 0;
}
