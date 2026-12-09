/* pl_ueagc.h – Empfangsverstärkung des UE (Stand C4l, 2026-12-01)
 *
 * Kevin: "Go für die Regelung der Empfangsverstärkung am UE". Luftprobe 18: mit festen 40 dB verschenkt das UE bei schwachem
 * DL 3 – 4 dB, mit festen 73 dB übersteuert der Wandler bei gutem DL. Der Rahmenregler hat aus dem alten HNAP schon eine
 * Regel (pl_agc_update, --agc): sie verstellt, wenn der geglättete Pegel 3 dB von seinem Wert beim letzten Schritt abweicht,
 * und bleibt deshalb bis zu 5 dB neben dem Soll stehen (am Gerät: von 40 dB kommend bei 51, von 73 dB kommend bei 62 dB).
 *
 * Regel hier (reine Rechnung): Eingang je Rahmen der Pegel des Synchronsymbols in dB unter Vollaussteuerung (pl_rssi_db aus
 * SYNC_RSSI_E; am Gerät rund 6 dB über dem mittleren Rohpegel). Geglättet mit Gewicht filt; der erste Wert zählt voll.
 * Weicht das Mittel um mehr als schwelle vom Soll ab, wird der Gain um die ganze Abweichung gestellt (auf ganze dB,
 * begrenzt auf gmin … gmax) und das Mittel um den Schritt mitgeführt – der nächste Schritt wartet also auf neue Messwerte
 * statt auf das Nachlaufen des Filters. Am Anschlag meldet die Regel keinen Schritt.
 */
#ifndef PL_UEAGC_H
#define PL_UEAGC_H

#include <math.h>

typedef struct {
    double mittel;      /* geglätteter Pegel in dB */
    int    da;          /* 0 = noch kein Messwert */
} pl_ueagc;

/* Rückgabe 1 = *rxgain geändert */
static inline int pl_ueagc_schritt(pl_ueagc *a, int *rxgain, double rssi_db, double soll, double schwelle, double filt,
                                   int gmin, int gmax)
{
    if (!a->da) { a->mittel = rssi_db; a->da = 1; }
    else a->mittel += (rssi_db - a->mittel) * filt;
    const double e = soll - a->mittel;
    if (fabs(e) <= schwelle) return 0;
    int neu = *rxgain + (int)lround(e);
    if (neu > gmax) neu = gmax;
    if (neu < gmin) neu = gmin;
    if (neu == *rxgain) return 0;
    a->mittel += (double)(neu - *rxgain);
    *rxgain = neu;
    return 1;
}

#endif
