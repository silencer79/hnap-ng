#!/usr/bin/env python3
"""Trefferquote und Paketerfolg je SNR-Klasse aus den Sekundenzeilen des UE (Dämpfungsreihe).

Aufruf: snr_klassen.py [--nur-sync] DATEI_ue.txt ...
Je Sekundenzeile: SREF-SNR (Mittel der Zeile) → Klasse von 1 dB Breite. --nur-sync: nur Sekunden mit 58 oder mehr
Paketen Typ 10 (von 58,8 je Sekunde), also ohne Sync-Verlust in dieser Sekunde.
"""
import sys, math
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from aus import ue_zeilen
nur = '--nur-sync' in sys.argv
K = {}
ges = [0, 0]
for p in [a for a in sys.argv[1:] if not a.startswith('--')]:
    for d in ue_zeilen(p):
        if d['snr'] is None:
            continue
        ges[0] += 1
        if nur and d['typ10'] < 58:
            continue
        ges[1] += 1
        k = math.floor(d['snr'] + 0.5)
        x = K.setdefault(k, dict(n=0, typ10=0, t=[0, 0, 0], s=[0, 0, 0], dl={}))
        x['n'] += 1; x['typ10'] += d['typ10']
        for i in range(3):
            x['t'][i] += d['t%d' % (i + 1)]; x['s'][i] += d['s%d' % (i + 1)]
        for st, (r, f, v) in d['dl'].items():
            y = x['dl'].setdefault(st, [0, 0]); y[0] += r; y[1] += r + f + v
q = lambda t, s: ('%5.1f %% (%4d)' % (100.0 * t / s, s)) if s else '      –      '
print('%d von %d Sekunden gewertet%s' % (ges[1], ges[0], ' (nur Sekunden ohne Sync-Verlust)' if nur else ''))
print(' SNR  Sek. Typ10/s  AL1 Treffer    AL2 Treffer    AL3 Treffer    Stufe 0 Erfolg   Stufe 2 Erfolg')
for k in sorted(K, reverse=True):
    x = K[k]
    d0 = x['dl'].get(0, [0, 0]); d2 = x['dl'].get(2, [0, 0])
    print('%+4d  %4d  %5.1f   %s  %s  %s  %s   %s' % (k, x['n'], x['typ10'] / x['n'], q(x['t'][0], x['s'][0]), q(x['t'][1], x['s'][1]),
                                                     q(x['t'][2], x['s'][2]), q(d0[0], d0[1]), q(d2[0], d2[1])))
