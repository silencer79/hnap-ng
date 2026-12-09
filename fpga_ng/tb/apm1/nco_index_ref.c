/* nco_index_ref.c - Vergleichsrechnung für den NCO-Tabellenindex (tb/apm1).
 * Die Indexformel ist wörtlich aus liquid übernommen (L/src/nco/src/nco.c:359-363),
 * gerechnet in uint32_t wie dort. Liest Phasen (dezimal, eine je Zeile) von stdin,
 * schreibt den Index je Zeile nach stdout. */
#include <stdio.h>
#include <stdint.h>

static unsigned int nco_index(uint32_t theta)
{
    return ((theta + (1<<21)) >> 22) & 0x3ff; // round appropriately
}

int main(void)
{
    unsigned long long v;
    while (scanf("%llu", &v) == 1)
        printf("%u\n", nco_index((uint32_t)v));
    return 0;
}
