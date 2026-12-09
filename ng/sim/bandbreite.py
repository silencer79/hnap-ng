#!/usr/bin/env python3
"""bandbreite.py - Breite des HNAP-NG-Sendesignals am Ausgang des Ratenwandlers (voll belegte Schlitze, 256QAM, ohne
Spitzenbegrenzung, ohne Endstufe): Bandbreite für 99 % der Leistung und Breite bei x dB unter der Dichte im Kanal.
Signal und Spektrum wie spitze_messung.py. Ergebnis: ergebnis/bandbreite.txt (python3 bandbreite.py > ergebnis/...).
"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spitze_messung as m          # noqa: E402
import schlitz_fest as sf           # noqa: E402

B, qm = 120, 8
rng = np.random.default_rng(20261203)
S = sf.Sender()
a = S.sende(qm, rng.integers(0, 2, (B, sf.ZELLEN * qm)), tiefpass=False)
vor = a["vor_i"].astype(np.float64) + 1j * a["vor_q"].astype(np.float64)
y = m.hoch8(m.tiefpass(vor), m.fir129())
akt = y[:, 8 * 16 + 64 + 8 * 68:8 * 16 + 64 + 8 * 68 * 13]
P, f = m.dichte(akt, nfft=4096)                         # 500 Hz je Linie
ges = P.sum()
k = P[(np.abs(f) >= 10e3) & (np.abs(f) < 80e3)].mean()
print("Schlitze %d, Qm %d, Linienabstand %.0f Hz, Bezug: Dichte im Kanal (10 ... 80 kHz)" % (B, qm, f[1] - f[0]))
c = np.cumsum(P) / ges
for anteil in (0.99, 0.999):
    lo = f[np.searchsorted(c, (1 - anteil) / 2)]
    hi = f[np.searchsorted(c, 1 - (1 - anteil) / 2)]
    print("%.1f %% der Leistung in %.1f kHz (%.1f ... %.1f kHz)" % (100 * anteil, (hi - lo) / 1e3, lo / 1e3, hi / 1e3))
Pg = np.convolve(P, np.ones(5) / 5, mode="same")        # über 2,5 kHz geglättet
rel = 10 * np.log10(Pg / k)
for db in (-3, -6, -10, -20, -26, -30, -40, -50, -60):
    ueber = np.where(rel >= db)[0]
    print("%4d dB: %.1f kHz breit (%.1f ... %.1f kHz)" % (db, (f[ueber[-1]] - f[ueber[0]]) / 1e3, f[ueber[0]] / 1e3,
                                                          f[ueber[-1]] / 1e3))
for g in (88e3, 90e3, 92e3, 100e3, 110e3, 125e3):
    print("Leistung ausserhalb +-%3.0f kHz: %.2f %% (%.1f dB)" % (g / 1e3, 100 * P[np.abs(f) > g].sum() / ges,
                                                               10 * np.log10(P[np.abs(f) > g].sum() / ges)))
