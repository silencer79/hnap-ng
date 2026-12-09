# Normalapproximation (Polyanskiy-Poor-Verdu 2010), komplexer AWGN-Kanal mit Gauss-Eingang, n Zellen, k Bit, Blockfehler eps
import numpy as np
from scipy.stats import norm
from scipy.optimize import brentq
L2E = np.log2(np.e)
def kmax(rho, n, eps):
    C = np.log2(1 + rho)
    V = rho * (rho + 2) / (rho + 1) ** 2 * L2E ** 2
    return n * C - np.sqrt(n * V) * norm.isf(eps) + 0.5 * np.log2(n)
def esn0(k, n, eps=1e-2):
    f = lambda d: kmax(10 ** (d / 10), n, eps) - k
    return brentq(f, -20, 40)
# Kalibrierung gegen stufenleiter.txt (504 Zellen, 1 %)
for k, sim, name in [(200, -2.44, "QPSK 1/5"), (336, -0.24, "QPSK 1/3"), (504, 1.80, "QPSK 1/2"), (1008, 6.69, "16QAM 1/2")]:
    na = esn0(k, 504)
    print("Kalib %-10s k=%4d n=504  NA %6.2f dB  Sim %6.2f dB  Abstand %5.2f dB" % (name, k, na, sim, sim - na))
print()
for n in (32, 36, 64, 72, 100, 108, 128, 144):
    z = []
    for k in (8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96):
        if k < 2 * n:
            z.append("k%-3d %5.1f" % (k, esn0(k, n)))
    print("n=%3d: " % n + " | ".join(z))
