/* test_bsagc.c – Prüfstand der Empfangsverstärkung der BS (fpga_ng/sw/pl_bsagc.h, Stand C4i). Reine Rechnung, kein PL.
 * Bauen und laufen (im Wurzelverzeichnis hnap):
 *   gcc -std=gnu11 -Wall -Wextra -O1 -Ifpga_ng/sw ng/tb/bsagc/test_bsagc.c -lm -o /tmp/test_bsagc && /tmp/test_bsagc
 * Ausgabe: NG_TB_RESULT bsagc PASS|FAIL checks=N failed=M
 */
#include <stdio.h>
#include "pl_bsagc.h"

static int n_pruef, n_fehl;
static void pruef(int ok, const char *was)
{
    n_pruef++;
    if (!ok) { n_fehl++; printf("FAIL %s\n", was); }
}

/* n Unterrahmen; in jedem ein Paket mit Pegel hi (hi < 0: kein Paket); Rahmenanfang alle 8 ab Zähler *sf */
static int lauf(pl_bsagc *a, unsigned *sf, unsigned n, int hi)
{
    int schreiben = 0, g;
    for (unsigned i = 0; i < n; i++, (*sf)++) {
        if (hi >= 0) pl_bsagc_paket(a, (unsigned)hi);
        pl_bsagc_takt(a, (*sf & 7u) == 0u);
        if (pl_bsagc_holen(a, &g)) schreiben++;
    }
    return schreiben;
}

int main(void)
{
    pl_bsagc a;
    unsigned sf = 0;
    int g = -1;

    /* aus: nichts geschieht */
    pl_bsagc_init(&a, 0, 22, 0, 34);
    pruef(lauf(&a, &sf, 800, 19200) == 0 && a.gain == 22 && a.pakete == 0, "aus: keine Schritte");

    /* Start innerhalb des Bereichs: nichts zu schreiben; außerhalb: begrenzter Wert einmal */
    pl_bsagc_init(&a, 1, 22, 0, 34);
    pruef(!pl_bsagc_holen(&a, &g), "Start im Bereich: kein Schreiben");
    pl_bsagc_init(&a, 1, 60, 0, 34);
    pruef(pl_bsagc_holen(&a, &g) && g == 34 && !pl_bsagc_holen(&a, &g), "Start über gmax: 34 einmal schreiben");

    /* Leerlauf (kein Paket): je 4 Rahmen +3 dB, dazu ein Rahmen Sperre, bis gmax */
    pl_bsagc_init(&a, 1, 22, 0, 34); sf = 0;
    lauf(&a, &sf, 8 * 3, -1);                 /* Rahmenanfänge bei 0, 8, 16: drei gezählt */
    pruef(a.gain == 22, "Leerlauf: nach 3 Rahmen noch kein Schritt");
    lauf(&a, &sf, 8, -1);
    pruef(a.gain == 25 && a.auf == 1, "Leerlauf: Schritt +3 nach 4 Rahmen");
    lauf(&a, &sf, 8 * 40, -1);
    pruef(a.gain == 34 && a.auf == 4 && a.ab == 0, "Leerlauf: endet an gmax nach 4 Schritten");
    pruef(lauf(&a, &sf, 8 * 40, -1) == 0, "an gmax: kein weiteres Schreiben");

    /* niedriger Pegel (0 und 1) zählt wie kein Paket, 2 … 15 hält */
    pl_bsagc_init(&a, 1, 22, 0, 34); sf = 0;
    lauf(&a, &sf, 8 * 6, 40);
    pruef(a.gain == 25, "Pegel 40 (-26 dB): hinauf");
    pl_bsagc_init(&a, 1, 22, 0, 34); sf = 0;
    pruef(lauf(&a, &sf, 8 * 100, 41) == 0 && a.gain == 22, "Pegel 41: hält");
    pruef(lauf(&a, &sf, 8 * 100, 1023) == 0 && a.gain == 22, "Pegel 1023: hält");

    /* zu stark: sofort herunter auf SOLL, danach Sperre */
    pl_bsagc_init(&a, 1, 34, 0, 34); sf = 3;
    pruef(lauf(&a, &sf, 1, 1024) == 1 && a.gain == 26 && a.ab == 1, "Pegel 1024 (-12 dB): sofort -8 dB");
    pruef(lauf(&a, &sf, 8, 12800) == 0 && a.gain == 26, "Sperre: 8 Unterrahmen keine Wertung");
    pruef(lauf(&a, &sf, 1, 4096) == 1 && a.gain == 12, "Pegel 4096 (-6 dB): -14 dB");
    pl_bsagc_init(&a, 1, 34, 0, 34); sf = 0;
    lauf(&a, &sf, 1, 16384);
    pruef(a.gain == 8 && a.ab_db_max == 26, "Vollaussteuerung: -20 und 6 dB Zuschlag");
    pl_bsagc_init(&a, 1, 34, 20, 34); sf = 0;
    lauf(&a, &sf, 1, 25600);
    pruef(a.gain == 20, "begrenzt auf gmin");
    pruef(lauf(&a, &sf, 8 * 20, 25600) == 0 && a.gain == 20, "an gmin: kein weiteres Schreiben");

    /* ein einzelner starker Burst zwischen schwachen Paketen: herunter, dann langsam zurück */
    pl_bsagc_init(&a, 1, 34, 0, 34); sf = 0;
    lauf(&a, &sf, 5, 0);
    lauf(&a, &sf, 1, 8192);
    pruef(a.gain == 11, "Burst mit halber Vollaussteuerung: -17 und 6 dB");
    lauf(&a, &sf, 8 * 60, 0);
    pruef(a.gain == 34 && a.ab == 1 && a.auf == 8, "danach in Schritten von 3 dB zurück an gmax");

    /* Pegel im Haltebereich setzt die Ruhezählung zurück */
    pl_bsagc_init(&a, 1, 22, 0, 34); sf = 0;
    for (int k = 0; k < 50; k++) { lauf(&a, &sf, 8 * 3, 0); lauf(&a, &sf, 8, 256); }
    pruef(a.gain == 22 && a.auf == 0, "alle 4 Rahmen ein Paket im Haltebereich: kein Schritt hinauf");

    /* Anzeige */
    double db;
    pl_bsagc_init(&a, 1, 22, 0, 34);
    pruef(!pl_bsagc_pegel_db(&a, &db), "Anzeige ohne Paket: ungültig");
    pl_bsagc_paket(&a, 1024);
    pruef(pl_bsagc_pegel_db(&a, &db) && db < -12.0 && db > -12.1 && !pl_bsagc_pegel_db(&a, &db), "Anzeige -12,04 dB, danach zurückgesetzt");

    printf("NG_TB_RESULT bsagc %s checks=%d failed=%d\n", n_fehl ? "FAIL" : "PASS", n_pruef, n_fehl);
    return n_fehl ? 1 : 0;
}
