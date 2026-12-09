/*
 * ap21_ccast.c - der C-Cast der Referenz als Programm (AP-21, Kriterium "COMPAT.tx_wrap = 1 reproduziert
 * den C-Cast").
 *
 * Referenz: ((int16_t*)p_dat)[0] = (int16_t)(8196.0*creal(buf_tx[i]));   (H/platform/pluto.c:219-220)
 * Der Wert vor dem Cast ist 8196.0 * x. Im Festkommaformat der PL (IFFT-Ausgang s27.8 in I16-Einheiten,
 * tx.FMT_M1) ist 8196 * x = v / 2^8; v / 256.0 ist als double exakt. Das Programm wendet genau den
 * Ausdruck der Referenz an: (int16_t)(double). Ausserhalb von int16 ist das in ISO C nicht definiert;
 * gcc erzeugt auf x86-64 cvttsd2si (Abschneiden zur Null, 32 bit) und nimmt die unteren 16 bit, auf
 * ARMv7 (Pluto) vcvt.s32.f64 (zur Null, saettigend auf 32 bit) und strh - fuer |v / 256| < 2^31
 * (hier < 2^19) liefern beide dasselbe. Uebersetzt wird ohne Optimierung (-O0).
 *
 * Eingabe (stdin): je Zeile "re im" (Ganzzahlen, IFFT-Ausgangswerte), Zeilen mit '#' werden uebergangen.
 * Ausgabe (stdout): je Wertepaar "I Q" (int16_t nach dem Cast).
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

int main(void)
{
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        long long re, im;
        if (line[0] == '#' || line[0] == '\n')
            continue;
        if (sscanf(line, "%lld %lld", &re, &im) != 2)
            return 1;
        double dre = (double)re / 256.0;
        double dim = (double)im / 256.0;
        int16_t i16 = (int16_t)dre;
        int16_t q16 = (int16_t)dim;
        printf("%d %d\n", (int)i16, (int)q16);
    }
    return 0;
}
