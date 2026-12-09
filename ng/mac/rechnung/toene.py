import numpy as np
from scipy.stats import chi2, ncx2
from scipy.optimize import brentq
def pd(n, g, pfa):
    t = chi2.isf(pfa, 2 * n); return ncx2.sf(t, 2 * n, 2 * n * g)
for pfa in (1e-3, 1e-4):
    g = brentq(lambda x: pd(1, 10 ** (x / 10), pfa) - 0.99, 0, 30)
    print("1 Ton, Pfa %.0e: Pd 0,99 ab Ton-SNR %.2f dB" % (pfa, g))
    for toene in (1, 2, 5):
        print("   UE sendet %d Ton/Toene -> noetiges Es/N0 je Datenzelle (40 Traeger) %.2f dB" % (toene, g - 10 * np.log10(40 / toene)))
for es in (-3.5,):
    gg = 10 ** ((es + 10 * np.log10(40)) / 10)
    print("Es/N0 %.1f dB, 1 Ton volle Leistung (%.1f dB): Pd(Pfa1e-3) %.4f  Pd(Pfa1e-4) %.4f" % (es, 10*np.log10(gg), pd(1, gg, 1e-3), pd(1, gg, 1e-4)))
