import numpy as np
from scipy.stats import norm
from scipy.optimize import brentq
L2E = np.log2(np.e)
def kmax(rho, n, eps):
    C = np.log2(1 + rho); V = rho * (rho + 2) / (rho + 1) ** 2 * L2E ** 2
    return n * C - np.sqrt(n * V) * norm.isf(eps) + 0.5 * np.log2(n)
def na(k, n, eps=1e-2): return brentq(lambda d: kmax(10 ** (d / 10), n, eps) - k, -25, 40)
print("Systemblock 64 Bit in 9 Symbolen (324 Zellen): NA %.2f dB, Schaetzung %.2f dB" % (na(64, 324), na(64, 324) + 1.5))
print("Systemblock 64 Bit in 8 Symbolen (288 Zellen): NA %.2f dB, Schaetzung %.2f dB" % (na(64, 288), na(64, 288) + 1.5))
print("Sync-Info heute 24 Bit / 32 Zellen: NA %.2f dB" % na(24, 32))
# Zellbilanz je Rahmen und Richtung (512 Symbole x 40 Traeger = 20480)
G = 512 * 40
def zeile(name, d, s, r, sy):
    leer = G - d - s - r - sy
    print("%-8s Daten %5d (%4.1f %%)  Steuer %4d (%4.1f %%)  Ref/Pilot %4d (%4.1f %%)  Sync/RA-Praeambel %3d  leer %4d (%4.1f %%)  Steueranteil an Daten+Steuer %4.2f %%"
          % (name, d, 100*d/G, s, 100*s/G, r, 100*r/G, sy, leer, 100*leer/G, 100*s/(d+s)))
# heute DL: 31 Schlitze x 504 Daten + 56 Piloten; DLCTRL 8x(64 Daten + 16 Piloten); Sync-Info 32 + 8; S0a S0b S1 = 120
zeile("heute DL", 31*504, 8*64 + 32, 31*56 + 8*16 + 8, 120)
# heute UL: 31 x 504/56; ULCTRL 16 x (32 + 8); RA-Anfrage 32 + 8; Praeambel 120
zeile("heute UL", 31*504, 16*32 + 32, 31*56 + 16*8 + 8, 120)
# neu DL: 31 x 468 + (20 Ref + 52 Piloten); Steuerbereich 8 x 4 SE x (36 + 4 Piloten); Systemblock 9 x 36 + Ref 20 + 9 x 4
zeile("neu DL", 31*468, 8*4*36 + 9*36, 31*72 + 8*4*4 + 20 + 9*4, 120)
# neu UL: 31 x 468/72; Tonsymbole 16 x 40; Sondierung 8 x 20 (Ref, als Steuerung gezaehlt); RA-Anfrage 4 x 36 + 4 x 4 Piloten
zeile("neu UL", 31*468, 16*40 + 8*20 + 4*36, 31*72 + 4*4, 120)
print("Datenzellen neu/heute: %.3f" % (31*468/(31*504)))
print("Steuerbits je Teilrahmen DL: heute 40 (DLCTRL), neu bis 4 x 20 (AL1) bzw. 1 x 20 (AL4)")
