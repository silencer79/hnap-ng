#!/usr/bin/env python3
"""pa_vorverzerrung.py KENNLINIE.txt ORDNER - vorverzerrtes Testsignal aus einer gemessenen Kennlinie (pa_kennlinie.py)

Schreibt ORDNER/testsignal_pd.txt (für iqplay, 256 kS/s) und druckt, was das Modell erwartet.
Ziel: Endstufe(vorverzerrtes Signal) = g * Testsignal, mit g so gewählt, dass die mittlere Ausgangsleistung gleich bleibt.
Der TX-Ring speist vor dem Ratenwandler ein (256 kS/s, Durchlass bis rund 110 kHz): gespielt werden kann nur der Teil
der Vorverzerrung, der durch den Ratenwandler passt ("Ring"). Zum Vergleich rechnet das Skript am Modell auch die
Tabelle bei 2,048 MS/s ("volle Rate"), ohne und mit Spitzenbegrenzung (ng/sim/spitze_fest.py).
"""
import os
import re
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pa_kennlinie as pk           # noqa: E402  (setzt den Pfad auf ng/sim)
import spitze_messung as m          # noqa: E402

FS = pk.FS


def lies(pfad):
    d = np.array([[float(v) for v in t.groups()] for t in
                  (re.match(r"\s+(-?\d+\.\d)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+\d+\s*$", z) for z in open(pfad)) if t])
    return d[:, 0], d[:, 1], d[:, 2]


class Endstufe:
    """Modell y = G(|x|) * x aus der Kennlinie; Beträge in Einheiten des Effektivwerts des Testsignals"""

    def __init__(self, rel_db, gdb, gph, rms):
        self.rms = rms
        self.a = np.concatenate([[0.0], 10 ** (rel_db / 20)])
        self.g = np.concatenate([[1.0], 10 ** (gdb / 20)])
        self.p = np.concatenate([[0.0], np.radians(gph)])
        self.a_max = self.a[-1]
        self.ag = np.linspace(0, self.a_max, 6000)
        self.aus = np.maximum.accumulate(np.interp(self.ag, self.a, self.g) * self.ag)

    def G(self, a):
        ac = np.minimum(a, self.a_max)                         # über dem Messbereich bleibt der Ausgang stehen
        return np.interp(ac, self.a, self.g) * np.exp(1j * np.interp(ac, self.a, self.p)) * (ac / np.maximum(a, 1e-12))

    def pa(self, x):
        return self.G(np.abs(x) / self.rms) * x

    def vor(self, x, g_t):
        a = np.maximum(np.abs(x) / self.rms, 1e-12)
        au = np.interp(g_t * a, self.aus, self.ag)             # über dem Messbereich: Anschlag bei a_max
        return x * (au / a) * np.exp(-1j * np.interp(au, self.a, self.p))


def dichten(sig, fehler):
    """Dichte des Fehlers gegen das Dach des Signals: im Kanal, 100-180, 180-270, 270-450 kHz; dazu gesamt"""
    n = 4096
    w = np.hanning(n)

    def psd(v):
        S = np.zeros(n)
        for s in range(0, len(v) - n, n // 2):
            S += np.abs(np.fft.fft(v[s:s + n] * w)) ** 2
        return np.fft.fftshift(S)

    f = np.fft.fftshift(np.fft.fftfreq(n, 1 / FS))
    S, E = psd(sig), psd(fehler)
    dach = S[(np.abs(f) > 10e3) & (np.abs(f) < 80e3)].mean()
    b = lambda lo, hi: 10 * np.log10(max(E[(np.abs(f) >= lo) & (np.abs(f) < hi)].mean() / dach, 1e-12))
    ges = 10 * np.log10((np.abs(fehler) ** 2).mean() / (np.abs(sig) ** 2).mean())
    return "%6.1f   %9.1f   %11.1f   %11.1f   gesamt %6.1f" % (b(10e3, 80e3), b(100e3, 180e3), b(180e3, 270e3),
                                                               b(270e3, 450e3), ges)


def main():
    kennlinie, ordner = sys.argv[1], sys.argv[2]
    w, ref = pk.testsignal()
    N = len(w)
    rms = np.sqrt((np.abs(ref) ** 2).mean())
    E = Endstufe(*lies(kennlinie), rms)
    y0 = E.pa(ref)
    g_t = np.sqrt((np.abs(y0) ** 2).mean() / (np.abs(ref) ** 2).mean())
    lin = lambda y: (y * np.conj(ref)).sum() / (np.abs(ref) ** 2).sum()      # bestes lineares Glied
    print("Kennlinie %s: Messbereich bis %+.1f dB ueber dem Mittel, dort %.2f dB und %.1f Grad"
          % (os.path.basename(kennlinie), 20 * np.log10(E.a_max), 20 * np.log10(E.g[-1]), np.degrees(E.p[-1])))
    print("Ziel: g = %.2f dB (gleiche mittlere Ausgangsleistung); ausgleichbar bis %+.1f dB ueber dem Mittel"
          % (20 * np.log10(g_t), 20 * np.log10(E.aus[-1] / g_t)))
    print("\nErwartung aus dem Modell, Dichte des Fehlers gegen das Dach (dB):")
    print("                                    im Kanal   100-180 kHz   180-270 kHz   270-450 kHz")
    print("  ohne Vorverzerrung               %s" % dichten(y0, y0 - lin(y0) * ref))

    c = m.fir129()
    C8 = np.fft.fft(np.concatenate([c, np.zeros(8 * N - len(c))]))
    Cm = C8.reshape(8, N)
    auf8 = lambda d: np.fft.ifft(C8 * np.tile(np.fft.fft(d), 8))
    von8 = lambda v: np.fft.ifft((np.conj(Cm) * np.fft.fft(v).reshape(8, N)).sum(axis=0) / (np.abs(Cm) ** 2).sum(axis=0))
    assert np.abs(auf8(w) - ref).max() < 1e-6 * rms

    u8 = E.vor(ref, g_t)
    yv = E.pa(u8)
    print("  Tabelle bei voller Rate          %s" % dichten(yv, yv - lin(yv) * ref))
    try:                                                       # mit Spitzenbegrenzung davor (Modell des FPGA-Bausteins)
        import spitze_fest as sp
        for db in (7.0, 7.5):
            tab = sp.tafel_db(db)
            ri = np.concatenate([ref[-400:], ref, ref[:400]])
            oi, oq, _, _ = sp.begrenze(np.round(ri.real).astype(np.int64), np.round(ri.imag).astype(np.int64), tab, sp.kern())
            rb = (oi + 1j * oq)[400 + sp.VERZ:400 + sp.VERZ + len(ref)].astype(np.complex128)
            yb = E.pa(E.vor(rb, g_t))
            print("  Begrenzung %.1f dB + Tabelle      %s" % (db, dichten(yb, yb - lin(yb) * ref)))
    except Exception as e:                                     # nur Zusatzrechnung
        print("  (Rechnung mit Spitzenbegrenzung entfaellt: %s)" % e)

    g1 = g_t * 10 ** (-1.0 / 20)                               # 1 dB weniger Ausgangsleistung
    y1 = E.pa(E.vor(ref, g1))
    print("  Tabelle, 1 dB weniger Leistung   %s" % dichten(y1, y1 - lin(y1) * ref))
    y0b = E.pa(ref * 10 ** (-1.0 / 20))
    print("  ohne, 1 dB weniger Ansteuerung   %s" % dichten(y0b, y0b - lin(y0b) * ref))
    a_lim = E.a_max * rms

    def deckel(d):                                             # Spitze am Ratenwandler im Messbereich halten
        for _ in range(4):
            x8 = auf8(d)
            b = np.abs(x8)
            d = d + von8(np.where(b > a_lim, x8 * (a_lim / np.maximum(b, 1e-9)), x8) - x8)
        return d

    d = deckel(w + von8(u8 - ref))                             # der Teil, der durch den Ratenwandler passt
    for _ in range(6):
        d = deckel(d - von8(E.pa(auf8(d)) - g_t * ref))
    d = np.round(d.real) + 1j * np.round(d.imag)
    x8 = auf8(d)
    yr = E.pa(x8)
    print("  Tabelle ueber den Ring (gespielt) %s" % dichten(yr, yr - lin(yr) * ref))
    assert np.abs(d.real).max() < 32767 and np.abs(d.imag).max() < 32767
    assert np.abs(x8).max() < 1.06 * a_lim, "Spitze ueber dem Messbereich"
    print("\nVorverzerrtes Signal: Effektivwert %.0f (ohne: %.0f), groesster Betrag %.0f (ohne: %.0f); am Ratenwandler "
          "%+.2f dB im Mittel, Spitze %+.1f dB ueber dem Mittel des Testsignals (ohne: %+.1f dB)"
          % (np.sqrt((np.abs(d) ** 2).mean()), np.sqrt((np.abs(w) ** 2).mean()), np.abs(d).max(), np.abs(w).max(),
             10 * np.log10((np.abs(x8) ** 2).mean() / rms ** 2), 20 * np.log10(np.abs(x8).max() / rms),
             20 * np.log10(np.abs(ref).max() / rms)))
    print("Ausgangsleistung im Modell: ohne %+.2f dB, mit %+.2f dB gegen das unverzerrte Testsignal"
          % (10 * np.log10((np.abs(y0) ** 2).mean() / rms ** 2), 10 * np.log10((np.abs(yr) ** 2).mean() / rms ** 2)))
    with open(os.path.join(ordner, "testsignal_pd.txt"), "w") as f:
        zeilen = "\n".join("%d %d" % (a.real, a.imag) for a in d) + "\n"
        for _ in range(pk.N_PER):
            f.write(zeilen)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    main()
