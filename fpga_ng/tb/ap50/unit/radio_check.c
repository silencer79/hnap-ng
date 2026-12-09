/* radio_check.c - reine Rechnungen von sw/pl_radio.c gegen die Formeln der Referenz:
 *   RSSI: ofdmframesync_get_rssi = -10 log10(g0), g0 = M / sum|x|^2 (L/src/multichannel/src/ofdmframesync.c:596-601,
 *         558-561); SYNC_RSSI_E = E[37:6] = mittlere Leistung in 2^-30 (ARCH §8.2)
 *   CFO:  Hz = rad/Abtastwert * fs / 2 pi (H/phy/phy_ue.c:165), SYNC_CFO = Delta theta s32 (2^32 = 2 pi)
 *   AGC:  H/runtime/client.c:142-153 mit phy->rssi-Filter H/phy/phy_ue.c:426-427 (hier unabhaengig nachgerechnet)
 *   TX-Gain: H/runtime/client.c:333-336 */
#include <math.h>
#include <stdio.h>
#include "pl_radio.h"
int main(void)
{
    int bad = 0;
    /* RSSI: Testfenster mit Pegel a (Vollausschlag 1): sum|x|^2 = 64 a^2 -> rssi_ref = 10 log10(a^2) */
    for (double a = 0.001; a < 1.0; a *= 1.7) {
        double P = a * a;                          /* mittlere Leistung */
        double g0 = 64.0 / (64.0 * P);
        double ref = -10.0 * log10(g0);
        unsigned E = (unsigned)lround(P * pow(2.0, 30));
        double pl = pl_rssi_db(E);
        double tol = 10.0 * log10(1.0 + 0.5 / (double)E) + 1e-9;     /* Quantisierung des Registers */
        if (fabs(pl - ref) > tol) { printf("RSSI a=%g ref=%f pl=%f FALSCH\n", a, ref, pl); bad++; }
    }
    /* CFO */
    for (double hz = -3000; hz <= 3000; hz += 333.3) {
        double rad = 2 * M_PI * hz / 256000.0;
        int dth = (int)lround(rad / (2 * M_PI) * 4294967296.0);
        double pl = pl_cfo_hz(dth, 256000.0);
        if (fabs(pl - hz) > 0.01) { printf("CFO hz=%f pl=%f FALSCH\n", hz, pl); bad++; }
    }
    /* AGC: Folge von RSSI-Werten, Referenzrechnung inline (float wie phy->rssi) */
    pl_agc a;
    pl_agc_init(&a, 40);
    float rssi = -15, last = -15;
    int rx = 40;
    double seq[] = { -15, -20, -25, -30, -30, -30, -10, -5, -5, -5, -15, -15, -40, -40, -40, -40, -2, -2 };
    for (unsigned k = 0; k < sizeof seq / sizeof seq[0]; k++) {
        rssi = (1 - 0.25f) * rssi + 0.25f * (float)seq[k];
        if (fabsf(last - rssi) > 3) {
            int gd = -15 - (int)roundf(rssi);
            rx += gd;
            if (rx > 73) rx = 73;
            if (rx < -1) rx = -1;
            last = rssi;
        }
        pl_agc_update(&a, seq[k]);
        if (a.rxgain != rx) { printf("AGC k=%u ref=%d pl=%d FALSCH\n", k, rx, a.rxgain); bad++; }
    }
    if (pl_txgain_rule(-10, 50, 40) != 0 || pl_txgain_rule(-50, 20, 40) != -70 || pl_txgain_rule(-80, 10, 40) != -89) {
        printf("TXGAIN FALSCH\n");
        bad++;
    }
    printf("RESULT %s\n", bad ? "FAIL" : "PASS");
    return bad ? 1 : 0;
}
