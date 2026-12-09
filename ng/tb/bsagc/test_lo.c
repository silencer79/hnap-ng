/* test_lo.c – Prüfstand der LO-Nachstimmung des UE (pl_radio_frame_ctl in fpga_ng/sw/pl_radio.c, Regeln a – e des Kopfs
 * dort, Stand C4f). Die Regel ist nur am Gerät abgestimmt worden; hier steht sie als Rechnung. Reine Software, kein Funkteil:
 * der Auftragsfaden läuft nicht (pl_radio_req_lo kehrt ohne ihn sofort zurück), gewertet wird pl_frame_ctl.lo_d.
 *   gcc -std=gnu11 -Wall -Wextra -O1 -Ifpga_ng/sw ng/tb/bsagc/test_lo.c fpga_ng/sw/pl_radio.c -lm -lpthread \
 *       -o /tmp/test_lo && /tmp/test_lo
 * Modell des geschlossenen Kreises: nötige Korrektur F (Hz); das UE liest je Rahmen g · (F − lo_d) + Rauschen, g = Überhöhung
 * der Anzeige (am Gerät nach einem Pegelsprung rund 2,7; Kopf pl_radio.c).
 */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "pl_radio.h"

static int n_pruef, n_fehl;
static void pruef(int ok, const char *was) { n_pruef++; if (!ok) { n_fehl++; printf("FAIL %s\n", was); } }

static unsigned long zz = 12345u;
static double rausch(double hub)
{
    zz = zz * 1103515245u + 12345u;
    return hub * ((double)((zz >> 16) & 0x7FFFu) / 16384.0 - 1.0);
}

/* n Rahmen mit fester Anzeige cfo (Hz), Pegel am Soll der AGC; Rückgabe Zahl der Nachstimmungen */
static int rahmen(pl_frame_ctl *c, pl_radio_worker *w, double cfo, int n)
{
    int k = 0;
    for (int i = 0; i < n; i++)
        if (pl_radio_frame_ctl(c, w, c->agc.desired, cfo, -25, 34) & 2) k++;
    return k;
}

/* geschlossener Kreis nach der ersten Runde: runden Mittel zu 16 Rahmen (samt Pausen); Rückgabe größter Betrag des wahren
 * Rests F − lo_d über die letzten vier Mittel */
static double kreis(double f, double g, double hub, int runden, int *schritte, double *groesster)
{
    pl_radio_worker w;
    pl_frame_ctl c;
    memset(&w, 0, sizeof w);
    pl_frame_ctl_init(&c, 0, 1, 40, 439700000LL, 432100000LL);
    c.lo_done = 1;                                          /* die erste Runde ist vorbei */
    double ende = 0.0;
    *schritte = 0;
    *groesster = 0.0;
    for (int r = 0; r < runden; r++) {
        for (int i = 0; i < 16 + PL_LO_WARTE; i++) {
            const double rest = f - (double)c.lo_d;
            if (pl_radio_frame_ctl(&c, &w, c.agc.desired, g * rest + rausch(hub), -25, 34) & 2) (*schritte)++;
        }
        const double rest = fabs(f - (double)c.lo_d);
        if (rest > *groesster) *groesster = rest;
        if (r >= runden - 4 && rest > ende) ende = rest;
    }
    return ende;
}

int main(void)
{
    pl_radio_worker w;
    pl_frame_ctl c;
    memset(&w, 0, sizeof w);

    /* ---- erste Runde: volles Mittel über 16 Rahmen, danach Pause */
    pl_frame_ctl_init(&c, 0, 1, 40, 439700000LL, 432100000LL);
    pruef(rahmen(&c, &w, -800.0, 15) == 0 && c.lo_d == 0, "vor dem 16. Rahmen kein Schritt");
    pruef(rahmen(&c, &w, -800.0, 1) == 1 && c.lo_d == -800 && c.lo_runden == 1 && c.lo_done == 1,
          "erste Runde: Schritt = volles Mittel (-800 Hz)");
    pruef(rahmen(&c, &w, 500.0, PL_LO_WARTE) == 0 && c.cfo_n == 0 && c.lo_d == -800,
          "Pause nach dem Nachstimmen: nichts gemittelt");

    /* ---- nach der ersten Runde: Schwelle, Bestätigung, halber Schritt */
    pruef(rahmen(&c, &w, 25.0, 64) == 0 && c.lo_d == -800, "Rest unter 30 Hz: kein Schritt");
    pruef(rahmen(&c, &w, 100.0, 16) == 0 && c.lo_d == -800, "ein Mittel über der Schwelle allein stellt nicht");
    pruef(rahmen(&c, &w, 60.0, 16) == 1 && c.lo_d == -770, "bestätigt mit gleichem Vorzeichen: halbes kleineres Mittel (+30 Hz)");
    (void)rahmen(&c, &w, 0.0, PL_LO_WARTE);
    pruef(rahmen(&c, &w, 100.0, 16) == 0 && rahmen(&c, &w, -100.0, 16) == 0 && rahmen(&c, &w, 100.0, 16) == 0 &&
          rahmen(&c, &w, -100.0, 16) == 0 && c.lo_d == -770, "wechselndes Vorzeichen: nie ein Schritt");
    pruef(rahmen(&c, &w, -90.0, 16) == 1 && c.lo_d == -815, "danach bestätigt: -45 Hz");
    (void)rahmen(&c, &w, 0.0, PL_LO_WARTE);
    pruef(rahmen(&c, &w, 100.0, 16) == 0 && rahmen(&c, &w, 10.0, 16) == 0 && rahmen(&c, &w, 100.0, 16) == 0 && c.lo_d == -815,
          "ein Mittel unter der Schwelle löscht die wartende Bestätigung");
    pruef(rahmen(&c, &w, 1000.0, 16) == 1 && c.lo_d == -765, "bestätigt gegen das kleinere wartende Mittel: +50 Hz");
    (void)rahmen(&c, &w, 0.0, PL_LO_WARTE);
    pruef(rahmen(&c, &w, 1000.0, 16) == 0 && rahmen(&c, &w, 900.0, 16) == 1 && c.lo_d == -765 + (long long)PL_LO_SCHRITT_MAX,
          "großer Rest: Schritt auf PL_LO_SCHRITT_MAX begrenzt");

    /* ---- Regel a: gemittelt wird erst, wenn die AGC PL_LO_AGC_RUHE Rahmen nichts verstellt hat */
    pl_frame_ctl_init(&c, 1, 1, 40, 439700000LL, 432100000LL);
    c.agc_ruhe = 0;
    pruef(rahmen(&c, &w, 300.0, PL_LO_AGC_RUHE - 1 + 15) == 0, "AGC eben verstellt: die ersten Rahmen zählen nicht");
    pruef(rahmen(&c, &w, 300.0, 1) == 1 && c.lo_d == 300, "16 Rahmen nach der Ruhe der AGC: erste Runde");

    /* ---- geschlossener Kreis mit überhöhter Anzeige (Befund am Gerät: jede Runde das 2,7-Fache der Gegenrichtung) */
    int n;
    double gr;
    double e = kreis(200.0, 1.0, 20.0, 40, &n, &gr);
    pruef(e <= PL_LO_REST_HZ + 10.0 && gr <= 200.0, "Anzeige richtig: Rest klingt unter die Schwelle ab, kein Überschwingen");
    e = kreis(200.0, 2.7, 20.0, 40, &n, &gr);
    pruef(e <= (PL_LO_REST_HZ + 10.0) / 2.7 + 5.0 && gr <= 200.0, "Anzeige 2,7-fach überhöht: Rest klingt ab, nie größer als am Anfang");
    printf("Anzeige 2,7-fach: Rest am Ende %.1f Hz, größter %.1f Hz, %d Schritte\n", e, gr, n);
    e = kreis(200.0, 3.5, 20.0, 60, &n, &gr);
    pruef(e <= 30.0 && gr <= 200.0, "Anzeige 3,5-fach überhöht: Rest klingt ab");
    printf("Anzeige 3,5-fach: Rest am Ende %.1f Hz, größter %.1f Hz, %d Schritte\n", e, gr, n);
    /* Grenze der Regel: mit halbem Schritt ist der Kreis bis unter 4-fach stabil (Rest · (1 − g/2)); bei 4-fach bleibt die
     * Schwingung stehen, darüber wächst sie bis zur Begrenzung des Schritts. Nur Anzeige, kein Prüfpunkt. */
    e = kreis(200.0, 4.0, 0.0, 60, &n, &gr);
    printf("Anzeige 4,0-fach (Grenze): Rest am Ende %.1f Hz, größter %.1f Hz, %d Schritte\n", e, gr, n);
    e = kreis(200.0, 5.0, 0.0, 60, &n, &gr);
    printf("Anzeige 5,0-fach (darüber): Rest am Ende %.1f Hz, größter %.1f Hz, %d Schritte\n", e, gr, n);

    printf("TEST_LO %s checks=%d failed=%d\n", n_fehl ? "FAIL" : "PASS", n_pruef, n_fehl);
    return n_fehl ? 1 : 0;
}
