"""Deterministische Rechnungen zum MAC-Entwurf HNAP-NG (keine Simulation)."""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import numpy as np
from scipy.stats import norm, chi2, ncx2
from scipy.optimize import brentq
L2E = np.log2(np.e)
TS = 68 / 256000.0 * 1e3            # ms je OFDM-Symbol
def kmax(rho, n, eps):
    C = np.log2(1 + rho); V = rho * (rho + 2) / (rho + 1) ** 2 * L2E ** 2
    return n * C - np.sqrt(n * V) * norm.isf(eps) + 0.5 * np.log2(n)
def na(k, n, eps=1e-2):
    return brentq(lambda d: kmax(10 ** (d / 10), n, eps) - k, -25, 40)

print("== 1. Schwellen 1 % / 10 % aus stufenleiter.tsv (Interpolation wie fec_vergleich.schwelle)")
kurven = {}
for z in open(HNAP_ROOT + "/ng/sim/ergebnis/stufenleiter.tsv").read().splitlines()[1:]:
    nr, e, b, f, _, it = z.split("\t"); kurven.setdefault(int(nr), []).append((float(e), int(b), int(f)))
def schwelle(p, ziel):
    p = [(e, max(f, 0.5) / b) for e, b, f in sorted(p)]
    for (e0, b0), (e1, b1) in zip(p, p[1:]):
        if b0 >= ziel > b1:
            return e0 + (np.log10(ziel) - np.log10(b0)) / (np.log10(b1) - np.log10(b0)) * (e1 - e0)
    return float("nan")
d = []
for nr in sorted(kurven):
    s1, s10 = schwelle(kurven[nr], 1e-2), schwelle(kurven[nr], 1e-1); d.append(s1 - s10)
    print("  Stufe %d: 1 %% %6.2f dB  10 %% %6.2f dB  Differenz %4.2f dB" % (nr - 100, s1, s10, s1 - s10))
print("  Differenz 1 %%-10 %%: min %.2f max %.2f Mittel %.2f dB" % (min(d), max(d), np.mean(d)))

print("\n== 2. Steuerformate: Normalapproximation (NA) und Schaetzung NA + 1,5 dB")
for name, k, n in [("DCI 36 Bit AL1", 36, 36), ("DCI 36 Bit AL2", 36, 72), ("DCI 36 Bit AL4", 36, 144),
                   ("heute DLCTRL 48 Bit", 48, 64), ("heute ULCTRL 24 Bit", 24, 32),
                   ("Leitblock 24 Bit / 3 Sym", 24, 108), ("Leitblock 24 Bit / 1 Sym", 24, 36),
                   ("RA-Anfrage 34 Bit / 4 Sym", 34, 144), ("RA-Anfrage heute 24 Bit / 1 Sym", 24, 32),
                   ("2 Sym alles robust", 12, 64), ("4 Sym alles robust", 30, 144)]:
    v = na(k, n); print("  %-32s k=%3d n=%3d  NA %6.2f dB  Schaetzung %6.2f dB" % (name, k, n, v, v + 1.5))
for n in (64, 144):
    k = brentq(lambda kk: na(kk, n) + 1.5 - (-3.5), 2, 2 * n)
    print("  robust nutzbar bei -3,5 dB (Schaetzung) in %d Zellen: %.1f Bit" % (n, k))

print("\n== 3. Tonerkennung (Energie, nichtkohaerent), Es/N0 je Datenzelle bei 40 Traegern = -3,5 dB")
def pd(n_ton, gamma_lin, pfa):
    t = chi2.isf(pfa, 2 * n_ton)                     # 2*Summe |y|^2/N0 ~ chi2(2n) unter H0
    return ncx2.sf(t, 2 * n_ton, 2 * n_ton * gamma_lin)
for es in (-3.5, 0.0):
    for toene_ue in (1, 3, 9):
        g = 10 ** ((es + 10 * np.log10(40 / toene_ue)) / 10)
        print("  Es/N0 %5.1f dB, UE sendet %d Toene (je %+5.1f dB): SR 1 Ton Pfa1e-3 Pd %.4f | Quittung 2 Toene Pfa1e-3 Pd %.4f, Pfa1e-4 Pd %.4f"
              % (es, toene_ue, 10 * np.log10(g), pd(1, g, 1e-3), pd(2, g, 1e-3), pd(2, g, 1e-4)))

print("\n== 4. Verzoegerung UL (Symbole -> ms), Zeitachse = DL-Symbol an der BS, t = 64*n + s")
ENDE = [48, 63, 64 + 18, 64 + 33]                   # Ende U0..U3 von UL-Teilrahmen m, relativ zu 64*m
def slots(m):                                        # Teilrahmen 0: U3 = Zufallszugriff
    return [0, 1, 2] if m % 8 == 0 else [0, 1, 2, 3]
def zuteile(anfragen):
    """anfragen: Liste (frühester UL-Teilrahmen, ue). Rundlauf, 1 Schlitz je Paket, frueheste Anfrage zuerst -> Endzeit je UE"""
    frei = {}; aus = {}
    for m0, ue in sorted(anfragen):
        m = m0
        while True:
            belegt = frei.setdefault(m, 0); s = slots(m)
            if belegt < len(s):
                aus[ue] = 64 * m + ENDE[s[belegt]]; frei[m] += 1; break
            m += 1
    return aus
SCHRITT = 1                                          # Ankunftszeit in Symbolschritten ueber 8 Rahmen
T = np.arange(0, 64 * 64, SCHRITT) + 0.5
def heute(t, ues):
    anf = []
    for u in ues:                                    # Nutzer u: ULCTRL in Teilrahmen (u//2+1) mod 8 (05_mac 2.6)
        sf = (u // 2 + 1) % 8
        n = int(np.ceil((t - 2 - 64 * sf) / 512.0)) * 8 + sf   # erster Teilrahmen n = sf mod 8 mit 64n+2 >= t
        while 64 * n + 2 < t: n += 8
        anf.append((n + 2, u))
    return zuteile(anf)
def sr(t, ues, schnell=False):
    m = int(np.ceil((t - 62) / 64.0))               # SR in UL 30 von UL m, Frist 64m+62
    if schnell:
        aus = zuteile([(m + 2, u) for u in ues[1:]]); aus[ues[0]] = 64 * (m + 1) + 48; return aus
    return zuteile([(m + 2, u) for u in ues])
def fest(t, ues, P):
    aus = {}
    for i, u in enumerate(ues):                      # UE i: U0 in UL m mit m = i mod P, Frist 64m+7
        m = int(np.ceil((t - 7 - 64 * (i % P)) / (64.0 * P))) * P + (i % P)
        while 64 * m + 7 < t: m += P
        while m % 8 == 0 and False: m += P
        aus[u] = 64 * m + 48
    return aus
def auswerten(fn, N, einzel):
    ues = list(range(2, 2 + N)); werte = []
    for t in T:
        if einzel:
            for u in ues:
                werte.append(fn(t, [u])[u] - t) if fn is not fest else None
        else:
            r = fn(t, ues); werte += [r[u] - t for u in ues]
    w = np.array(werte) * TS
    return w.mean(), w.max()
for N in (1, 4, 14):
    zeilen = []
    for name, fn in [("heute", heute), ("SR Normalweg", sr), ("SR Schnellweg", lambda t, u: sr(t, u, True))]:
        e = auswerten(fn, N, True) if name != "SR Schnellweg" else (np.mean([sr(t, [2], True)[2] - t for t in T]) * TS, np.max([sr(t, [2], True)[2] - t for t in T]) * TS)
        b = auswerten(fn, N, False)
        zeilen.append("%-14s Einzel %6.1f/%6.1f  Stoss %6.1f/%6.1f" % (name, e[0], e[1], b[0], b[1]))
    P = N
    vals = [];
    for t in T:
        r = fest(t, list(range(2, 2 + N)), P); vals += [r[u] - t for u in r]
    vals = np.array(vals) * TS
    kombi = []
    for t in T:
        r1 = fest(t, list(range(2, 2 + N)), P); r2 = sr(t, list(range(2, 2 + N)))
        kombi += [min(r1[u], r2[u]) - t for u in r1]
    kombi = np.array(kombi) * TS
    zeilen.append("%-14s je UE    %6.1f/%6.1f  (P=%d)" % ("fest R=1", vals.mean(), vals.max(), P))
    zeilen.append("%-14s Stoss    %6.1f/%6.1f" % ("SR+fest", kombi.mean(), kombi.max()))
    print("  N=%2d: " % N + "\n        ".join(zeilen))
print("  Kontrolle Jitter heute (Std Einzel): %.1f ms" % (np.std([heute(t, [2])[2] - t for t in T]) * TS))

print("\n== 5. Steueranteil je Rahmen (Zellen)")
heute_dl_d = 31 * 504; heute_dl_s = 8 * 64 + 32
heute_ul_d = 31 * 504; heute_ul_s = 16 * 32 + 32
for name, d_, s_ in [("heute DL", heute_dl_d, heute_dl_s), ("heute UL", heute_ul_d, heute_ul_s)]:
    print("  %-22s Daten %5d  Steuer %4d  Anteil %.2f %%" % (name, d_, s_, 100 * s_ / (d_ + s_)))
leit = 3 * 36
for se, d0 in ((4, 396), (2, 468)):
    d_ = 8 * d0 + 8 * 2 * 468 + 7 * 468; s_ = 8 * se * 36 + leit
    print("  neu DL %d SE (D0 %d)      Daten %5d  Steuer %4d  Anteil %.2f %%" % (se, d0, d_, s_, 100 * s_ / (d_ + s_)))
d_ = 31 * 468; s_ = 8 * 40 + 8 * 20 + 4 * 36
print("  neu UL                 Daten %5d  Steuer %4d  Anteil %.2f %%  (Toene 320, Sondierung 160, RA 144)" % (d_, s_, 100 * s_ / (d_ + s_)))
print("  Datenzellen neu/heute DL: %.3f (4 SE) %.3f (2 SE); UL %.3f" % ((8*396+23*468)/heute_dl_d, (31*468)/heute_dl_d, 31*468/heute_ul_d))
print("\n== 6. Sonstiges")
print("  Dekodierdurchsatz UE: 4 x 3360 bit / 17 ms = %.2f Mbit/s" % (4 * 3360 / 17e-3 / 1e6))
print("  Puffer HARQ BS (8 UL-TB im Flug, 468 Zellen x 8 bit/Zelle x 6 bit LLR): %.0f kbit" % (8 * 468 * 8 * 6 / 1e3))
print("  TA-Schritt 1/8 Abtastwert = %.4f us = %.0f m Umweg (hin+zurueck %.0f m Entfernung)" % (1e6 / 2.048e6, 3e8 / 2.048e6, 3e8 / 2.048e6 / 2))
print("  Zellradius aus 1 Symbol Schutzzeit minus Umschaltzeit u: r = (265,6 us - u) * c / 2: u=50us -> %.1f km, u=100us -> %.1f km" % ((265.625e-6 - 50e-6) * 3e8 / 2 / 1e3, (265.625e-6 - 100e-6) * 3e8 / 2 / 1e3))
print("  Payload neuer Schlitz 468/504 = %.3f" % (468 / 504))
