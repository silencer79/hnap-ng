#!/usr/bin/env python3
"""gp_spektrum_extra.py - Zusatz: laengere Tiefpaesse bei 256 kS/s fuer N = 23 / 24 (nicht im Original untersucht)"""
import numpy as np, scipy.signal as ss
import gp_spektrum_check as g

rng = np.random.default_rng(31337)
for n in (23, 24):
    tr = g.tr_sym(n)
    for w in (1, 2):
        for taps in (33, 49, 65):
            h = g.kaiser(taps, g.FS0, n * 4)[0]
            f, S = g.psd_analytisch(tr, w, h, None, df=62.5)
            fr, Sw = g.welch_erwartung(f, S)
            k = g.kennwerte(fr, Sw, tr)
            X = g.qam64(rng, (2000, len(tr)))
            x = np.convolve(g.sender(X, tr, w), h)
            z = np.convolve(ss.upfirdn(g.HTX, x, up=8), g.HRX)[::8]
            verz = (taps - 1) // 2 + 16
            m = np.arange(5, 1995)
            ev = []
            for r in (0, 1, 2):
                st = verz + m * 68 + 4 - r
                Y = np.fft.fft(z[st[:, None] + np.arange(64)], axis=1)[:, tr % 64] * np.sqrt(len(tr)) / 64
                Xm = X[m]
                gg = (Y * Xm.conj()).sum(0) / (np.abs(Xm) ** 2).sum(0)
                ev.append(g.db((np.abs(Y - gg * Xm) ** 2).sum() / (np.abs(gg * Xm) ** 2).sum()))
            rp = g.db(np.abs(gg[[0, -1]]) ** 2 / np.median(np.abs(gg) ** 2)).min()
            print(f"N{n} W{w}+G{taps}: d100 {k['d100']:7.2f} Reserve {k['res']:6.2f} bei {k['f_eng']:6.1f} kHz  "
                  f"EVM max {max(ev):6.2f}  Randtraeger {rp:5.2f} dB", flush=True)
