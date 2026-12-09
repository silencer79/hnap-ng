/* test_ueagc.c – Prüfstand der Empfangsverstärkung des UE (fpga_ng/sw/pl_ueagc.h, Stand C4l). Reine Rechnung.
 *   gcc -std=gnu11 -Wall -Wextra -O1 -Ifpga_ng/sw ng/tb/bsagc/test_ueagc.c -lm -o /tmp/test_ueagc && /tmp/test_ueagc
 * Modell: Pegel = Eingang + Gain, über 0 dB begrenzt (Wandler am Anschlag).
 */
#include <stdio.h>
#include "pl_ueagc.h"

static int n_pruef, n_fehl;
static void pruef(int ok, const char *was) { n_pruef++; if (!ok) { n_fehl++; printf("FAIL %s\n", was); } }

/* n Rahmen mit Eingangspegel ein (dB bei Gain 0); Rückgabe Zahl der Schritte */
static int lauf(pl_ueagc *a, int *g, double ein, int n)
{
    int s = 0;
    for (int i = 0; i < n; i++) {
        double p = ein + (double)*g;
        if (p > 0.0) p = 0.0;
        s += pl_ueagc_schritt(a, g, p, -18.0, 3.0, 0.25, -1, 73);
    }
    return s;
}

int main(void)
{
    pl_ueagc a = { 0.0, 0 };
    int g = 40;
    /* Gerät, Luftprobe 18: bei 40 dB liest das Register -33,7 dB -> ein Schritt auf 56 */
    int s = lauf(&a, &g, -73.7, 1);
    pruef(s == 1 && g == 56, "von 40 dB: erster Messwert zählt voll, ein Schritt auf 56");
    pruef(lauf(&a, &g, -73.7, 200) == 0 && g == 56, "danach Ruhe");
    /* übersteuert gestartet: bei 73 dB am Anschlag (0 dB), wahrer Pegel wäre -0,7 dB */
    a.da = 0; g = 73;
    s = lauf(&a, &g, -73.7, 30);
    pruef(g >= 53 && g <= 59 && s <= 2, "von 73 dB (begrenzt): in höchstens 2 Schritten in Soll ± 3");
    /* schwacher DL: Soll nicht erreichbar -> Anschlag 73, dort keine weiteren Meldungen */
    a.da = 0; g = 40;
    s = lauf(&a, &g, -110.0, 50);
    pruef(g == 73 && s == 1, "schwacher DL: ein Schritt an den Anschlag 73, danach keine Meldung");
    /* sehr starker DL: Anschlag unten */
    a.da = 0; g = 40;
    lauf(&a, &g, 10.0, 50);
    pruef(g == -1, "sehr starker DL: Anschlag -1");
    /* Pegel wandert um 2 dB: kein Schritt; um 6 dB: ein Schritt, landet in Soll ± 3 */
    a.da = 0; g = 40; lauf(&a, &g, -73.7, 20);
    pruef(lauf(&a, &g, -75.7, 200) == 0, "2 dB weniger: innerhalb der Schwelle, kein Schritt");
    s = lauf(&a, &g, -79.7, 200);
    pruef(s >= 1 && s <= 2 && g >= 59 && g <= 65, "6 dB weniger: nachgestellt");
    /* Rauschen ± 2 dB um den Soll: keine Schritte */
    a.da = 0; g = 56; int schritte = 0; unsigned z = 12345u;
    for (int i = 0; i < 5000; i++) {
        z = z * 1103515245u + 12345u;
        double r = ((double)((z >> 16) & 0x7FFF) / 32767.0 - 0.5) * 4.0;
        schritte += pl_ueagc_schritt(&a, &g, -73.7 + (double)g + r, -18.0, 3.0, 0.25, -1, 73);
    }
    pruef(schritte == 0 && g == 56, "Rauschen ± 2 dB: kein Schritt in 5000 Rahmen");
    printf("NG_TB_RESULT ueagc %s checks=%d failed=%d\n", n_fehl ? "FAIL" : "PASS", n_pruef, n_fehl);
    return n_fehl ? 1 : 0;
}
