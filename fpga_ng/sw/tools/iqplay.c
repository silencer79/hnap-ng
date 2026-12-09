/* iqplay.c - Abtastwerte ueber den TX-Ring der PL abspielen (ARCH §6.7 TXRING, ap32.md §2) (AP-50)
 *
 *   iqplay [-d dev] [-m tx|rx] [-l vorlauf] eingabe.txt
 *     tx: Senden (RING_CTRL.tx_ring_play), rx: als Empfangssignal einspeisen (RXSEL = 2, Echtzeit)
 * Eingabe: je Zeile "I Q" (s16 bzw. I12 << 4, 256 kS/s), '#'-Zeilen werden uebersprungen.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "hnap_tools.h"

int main(int argc, char **argv)
{
    const char *dev = NULL;
    int mode = 1, c;
    unsigned lead = 1024;
    while ((c = getopt(argc, argv, "d:m:l:")) != -1) {
        if (c == 'd') dev = optarg;
        else if (c == 'm') mode = !strcmp(optarg, "rx") ? 2 : 1;
        else if (c == 'l') lead = (unsigned)atoi(optarg);
        else { fprintf(stderr, "iqplay [-d dev] [-m tx|rx] [-l lead] in.txt\n"); return 2; }
    }
    if (optind >= argc) { fprintf(stderr, "iqplay [-d dev] [-m tx|rx] [-l lead] in.txt\n"); return 2; }
    FILE *f = fopen(argv[optind], "r");
    if (!f) { perror(argv[optind]); return 1; }
    size_t cap = 1 << 16, n = 0;
    int16_t *i = malloc(cap * sizeof *i), *q = malloc(cap * sizeof *q);
    char line[128];
    while (fgets(line, sizeof line, f)) {
        int a, b;
        if (line[0] == '#' || sscanf(line, "%d %d", &a, &b) != 2) continue;
        if (n == cap) { cap *= 2; i = realloc(i, cap * sizeof *i); q = realloc(q, cap * sizeof *q); }
        i[n] = (int16_t)a; q[n] = (int16_t)b; n++;
    }
    fclose(f);
    pl_dev *d = pl_open(dev);
    if (!d) { perror("pl_open"); return 1; }
    int t0 = hnap_iqplay(d, mode, i, q, (unsigned)n, lead);
    pl_close(d);
    if (t0 < 0) { fprintf(stderr, "iqplay: Unterlauf (Software zu langsam)\n"); return 1; }
    printf("# t0=%d len=%zu\n", t0, n);
    return 0;
}
