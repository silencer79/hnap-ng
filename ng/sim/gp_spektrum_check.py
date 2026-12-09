#!/usr/bin/env python3
"""gp_spektrum_check.py - Gegenpruefung von spektrum_form.py (eigene, unabhaengige Rechnung).

Teil A  Filterkennwerte: fir129.hex bei 100/128/160 kHz, AD936x-TX-FIR (AD9361_256kSPS.ftr) Flachheit bis 450 kHz
Teil B  ERWARTETES Spektrum analytisch (keine Zufallsdaten): PSD = Summe |Q_k(f)|^2 * |G|^2 * |H_TX|^2 * |F|^2,
        Q_k = DTFT des (gefensterten) Traegerimpulses der Laenge 68+W. Dazu der Erwartungswert der Welch-Schaetzung
        (Faltung mit |Hann-Spektrum|^2) und dieselbe +-1-Bin-Glaettung wie im Original -> d100, Reserve.
Teil C  EVM Monte-Carlo mit eigenem Sender/Empfaenger (Schleife je Symbol, anderer Zufallsstart)
Teil D  PAPR Monte-Carlo mit eigener Symbolerzeugung (anderer Zufallsstart)
Aufruf: python3 gp_spektrum_check.py [A|B|C|D ...]
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../.."))
import sys
import time

import numpy as np
import scipy.signal as ss

FS0, FS1, OS, NFFT, CP, SYM = 256e3, 2048e3, 8, 64, 4, 68
DF = 4e3


def lade_fir129():
    w = []
    for z in open(HNAP_ROOT + "/fpga/rtl/rom/fir129.hex"):
        z = z.strip()
        if z and not z.startswith("//"):
            v = int(z, 16)
            w.append(v - 65536 if v >= 32768 else v)
    return np.array(w, float)


C = lade_fir129()
HTX = C / 16384.0
HRX = C / C.sum()


def db(x):
    return 10 * np.log10(np.maximum(x, 1e-300))


def H(h, f, fs):
    """|H(f)|^2 eines FIR h bei Rate fs (direkte DTFT)"""
    n = np.arange(len(h))
    return np.abs(np.exp(-2j * np.pi * np.outer(f, n) / fs) @ h) ** 2


def kaiser(taps, fs, rand_khz, a=40.0):
    beta = 0.5842 * (a - 21) ** 0.4 + 0.07886 * (a - 21)
    t = (a - 7.95) * fs / (2.285 * 2 * np.pi * (taps - 1))
    fc = rand_khz * 1e3 + 2e3 + t / 2
    return ss.firwin(taps, fc, window=("kaiser", beta), fs=fs), fc, t


def teil_a():
    print("== A Filterkennwerte")
    f = np.array([0.0, 80e3, 100e3, 110e3, 120e3, 128e3, 160e3])
    g = db(H(HTX, f, FS1)) - db(H(HTX, [0.0], FS1))[0]
    print("fir129 (rel. DC):", "  ".join(f"{x/1e3:.0f} kHz {v:.2f} dB" for x, v in zip(f, g)))
    # AD936x TX FIR: Spalte 1 = TX, Rate 2,048 MS/s * 4 = 8,192 MS/s
    tx = []
    for z in open(HNAP_ROOT + "/HNAP4PlutoSDR/AD9361_256kSPS.ftr"):
        z = z.strip()
        if z and z[0] in "-0123456789":
            tx.append(float(z.split(",")[0]))
    tx = np.array(tx)
    ff = np.linspace(0, 450e3, 451)
    a = db(H(tx, ff, 8.192e6)) - db(H(tx, [0.0], 8.192e6))[0]
    print(f"AD936x TX-FIR: {len(tx)} Abgriffe, 0...450 kHz min {a.min():.2f} dB max {a.max():.2f} dB")
    for taps, fs, je in ((33, FS0, 1), (257, FS1, 8)):
        h, fc, t = kaiser(taps, fs, 76)
        print(f"Kaiser {taps} bei {fs/1e3:.0f} kS/s (Rand 76 kHz): T {t/1e3:.2f} kHz fc {fc/1e3:.2f} kHz "
              f"H(100) {db(H(h, [100e3], fs))[0]:.2f} dB, Mult/s {taps*fs/1e6:.1f} M")
    print(f"Verhaeltnis Multiplikationen F257/G33 = {257*FS1/(33*FS0):.1f}")


# ---------------------------------------------------------------- B analytisch
def fensterfolge(w):
    """Gewicht je Abtastwert des Traegerimpulses (Laenge 68 + w)"""
    g = np.ones(SYM + w)
    if w:
        wr = 0.5 * (1 - np.cos(np.pi * (np.arange(w) + 0.5) / w))
        g[:w] = wr
        g[SYM:] = 1 - wr
    return g


def psd_analytisch(traeger, w, gfilt=None, ffilt=None, df=31.25):
    f = np.arange(-FS1 / 2, FS1 / 2, df)
    g = fensterfolge(w)
    n = np.arange(SYM + w)
    S = np.zeros(len(f))
    E = np.exp(-2j * np.pi * np.outer(f, n) / FS0)          # DTFT-Kern bei 256 kS/s
    for k in traeger:
        q = g * np.exp(2j * np.pi * k * (n - CP) / NFFT)
        S += np.abs(E @ q) ** 2
    if gfilt is not None:
        S *= H(gfilt, f, FS0)
    S *= H(HTX, f, FS1)
    if ffilt is not None:
        S *= H(ffilt, f, FS1)
    return f, S


def welch_erwartung(f, S, nper=4096):
    """Erwartungswert der Welch-Dichte: S gefaltet mit |DTFT(hann)|^2 / sum(w^2), dann auf dem 500-Hz-Raster"""
    df = f[1] - f[0]
    win = ss.get_window("hann", nper)
    span = 20e3
    nu = np.arange(-span, span + df / 2, df)
    k = np.abs(np.exp(-2j * np.pi * np.outer(nu, np.arange(nper)) / FS1) @ win) ** 2
    k /= k.sum()
    Sw = np.convolve(S, k, mode="same")
    raster = FS1 / nper
    idx = np.round((np.arange(-nper // 2, nper // 2) * raster - f[0]) / df).astype(int)
    return np.arange(-nper // 2, nper // 2) * raster, Sw[idx]


def kennwerte(f, p, traeger, glatt=True):
    innen = (min(-traeger.min(), traeger.max()) - 4) * DF
    pr = p / p[np.abs(f) <= innen].mean()
    if glatt:
        pr = np.convolve(pr, np.ones(3) / 3, mode="same")
    d = db(pr)

    def wert(x):
        return max(d[np.argmin(np.abs(f - x))], d[np.argmin(np.abs(f + x))])

    sel = np.abs(f) >= 100e3
    fa = np.abs(f[sel])
    maske = np.where(fa < 240e3, -10.0, np.where(fa < 450e3, -43.0, -50.0))
    abst = maske - d[sel]
    return dict(d100=wert(100e3), d120=wert(120e3), d150=wert(150e3), res=abst.min(), f_eng=fa[np.argmin(abst)] / 1e3)


def tr_ist():
    return np.arange(-20, 20)


def tr_sym(n):
    return np.r_[np.arange(-n, 0), np.arange(1, n + 1)]


def teil_b():
    print("== B erwartetes Spektrum (analytisch), Welch-Erwartung + Glaettung wie im Original")
    faelle = [("ist_W0", tr_ist(), 0, None, None), ("ist_W1", tr_ist(), 1, None, None),
              ("ist_W4", tr_ist(), 4, None, None), ("ist_G33", tr_ist(), 0, "G33", None),
              ("ist_F257", tr_ist(), 0, None, "F257"),
              ("N22_W0", tr_sym(22), 0, None, None), ("N22_W1G33", tr_sym(22), 1, "G33", None),
              ("N22_W2G33", tr_sym(22), 2, "G33", None),
              ("N23_W1G33", tr_sym(23), 1, "G33", None), ("N23_W0", tr_sym(23), 0, None, None),
              ("N24_W2G33", tr_sym(24), 2, "G33", None), ("N24_W0", tr_sym(24), 0, None, None)]
    for name, tr, w, gs, fs_ in faelle:
        rand = np.max(np.abs(tr)) * DF / 1e3
        g = kaiser(33, FS0, rand)[0] if gs else None
        fx = kaiser(257, FS1, rand)[0] if fs_ else None
        # nur |f| <= 160 kHz und Bereich um 964 kHz sind fuer die Werte relevant; volles Raster ist billig genug
        f, S = psd_analytisch(tr, w, g, fx, df=62.5)
        fr, Sw = welch_erwartung(f, S)
        a = kennwerte(fr, Sw, tr, glatt=True)
        b = kennwerte(f, S, tr, glatt=False)
        print(f"{name:10s} Welch-Erw.: d100 {a['d100']:7.2f} d120 {a['d120']:7.2f} d150 {a['d150']:7.2f} "
              f"Reserve {a['res']:6.2f} bei {a['f_eng']:6.1f} kHz | exakt (ohne Glaettung): d100 {b['d100']:7.2f} "
              f"Reserve {b['res']:6.2f} bei {b['f_eng']:6.1f} kHz", flush=True)


# ---------------------------------------------------------------- C EVM
def qam64(rng, shape):
    lv = np.array([-7, -5, -3, -1, 1, 3, 5, 7]) / np.sqrt(42)
    return lv[rng.integers(0, 8, shape)] + 1j * lv[rng.integers(0, 8, shape)]


def sender(X, tr, w):
    nsym = X.shape[0]
    g = fensterfolge(w)
    n = np.arange(SYM + w)
    B = np.exp(2j * np.pi * np.outer(n - CP, tr) / NFFT)     # (68+w, ntr)
    x = np.zeros(nsym * SYM + w, complex)
    for m in range(nsym):
        x[m * SYM: m * SYM + SYM + w] += g * (B @ X[m]) / np.sqrt(len(tr))
    return x


def teil_c(nsym=3000):
    print(f"== C EVM, eigener Sender/Empfaenger, {nsym} Symbole, Seed 4242")
    rng = np.random.default_rng(4242)
    for name, tr, w, gs in (("ist_W0", tr_ist(), 0, None), ("ist_W1", tr_ist(), 1, None),
                            ("ist_W3", tr_ist(), 3, None), ("ist_G33", tr_ist(), 0, "G33"),
                            ("N22_W1G33", tr_sym(22), 1, "G33"), ("N23_W1G33", tr_sym(23), 1, "G33"),
                            ("N24_W2G33", tr_sym(24), 2, "G33")):
        X = qam64(rng, (nsym, len(tr)))
        x = sender(X, tr, w)
        verz = 0
        if gs:
            h = kaiser(33, FS0, np.max(np.abs(tr)) * DF / 1e3)[0]
            x = np.convolve(x, h)
            verz = 16
        y = ss.upfirdn(HTX, x, up=OS)
        z = np.convolve(y, HRX)[::OS]                           # Dezimierer, Verzoegerung 128/8 = 16
        verz += 16
        m = np.arange(5, nsym - 5)
        erg = []
        rand_evm = None
        for r in (0, 1, 2):
            st = verz + m * SYM + CP - r
            Y = np.fft.fft(z[st[:, None] + np.arange(NFFT)], axis=1)[:, tr % NFFT] * np.sqrt(len(tr)) / NFFT
            Xm = X[m]
            g = (Y * Xm.conj()).sum(0) / (np.abs(Xm) ** 2).sum(0)
            e = Y - g * Xm
            erg.append(db((np.abs(e) ** 2).sum() / (np.abs(g * Xm) ** 2).sum()))
            if r == 1:
                ra = [0, 1, len(tr) - 2, len(tr) - 1]
                rand_evm = db((np.abs(e[:, ra]) ** 2).sum() / (np.abs(g[ra] * Xm[:, ra]) ** 2).sum())
                g2 = np.abs(g) ** 2
                randpegel = db(g2[[0, -1]].min() / np.median(g2))
        print(f"{name:10s} EVM r=0/1/2 {erg[0]:7.2f} {erg[1]:7.2f} {erg[2]:7.2f}  max {max(erg):7.2f}  "
              f"Rand-EVM {rand_evm:7.2f}  Randtraeger {randpegel:6.2f} dB", flush=True)


# ---------------------------------------------------------------- D PAPR
def teil_d(nsym=6000):
    print(f"== D PAPR (0,1 %), eigener Code, {nsym} Symbole, Seed 999, nach fir129 bei 2,048 MS/s")
    rng = np.random.default_rng(999)

    def ofdm(Xtr, tr):
        nsym_ = Xtr.shape[0]
        F = np.zeros((nsym_, NFFT), complex)
        F[:, tr % NFFT] = Xtr
        u = np.fft.ifft(F, axis=1)
        x = np.concatenate([u[:, -CP:], u], axis=1).ravel()
        y = ss.upfirdn(HTX, x, up=OS)[200:-200]
        p = np.abs(y) ** 2
        return db(np.quantile(p / p.mean(), 0.999))

    def qpsk(shape):
        return ((2 * rng.integers(0, 2, shape) - 1) + 1j * (2 * rng.integers(0, 2, shape) - 1)) / np.sqrt(2)

    def dfts(d, fdss=False):
        M = d.shape[1]
        if fdss:      # Zeitbereich: zyklische Faltung [0,28 1 0,28]
            d = d + 0.28 * (np.roll(d, 1, axis=1) + np.roll(d, -1, axis=1))
        return np.fft.fftshift(np.fft.fft(d, axis=1), axes=1)

    def pi2bpsk(shape):
        b = 2.0 * rng.integers(0, 2, shape) - 1
        return b * (1j) ** np.arange(shape[1])

    ist, s20 = tr_ist(), tr_sym(20)
    print(f"OFDM QPSK            {ofdm(qpsk((nsym, 40)), ist):5.2f} dB")
    print(f"OFDM 64QAM           {ofdm(qam64(rng, (nsym, 40)), ist):5.2f} dB")
    print(f"DFT-s QPSK           {ofdm(dfts(qpsk((nsym, 40))), ist):5.2f} dB")
    print(f"DFT-s pi/2-BPSK      {ofdm(dfts(pi2bpsk((nsym, 40))), ist):5.2f} dB")
    print(f"DFT-s pi/2-BPSK FDSS {ofdm(dfts(pi2bpsk((nsym, 40)), True), ist):5.2f} dB")
    print(f"DFT-s QPSK Mitte frei {ofdm(dfts(qpsk((nsym, 40))), s20):5.2f} dB")
    print(f"DFT-s pi/2-BPSK FDSS Mitte frei {ofdm(dfts(pi2bpsk((nsym, 40)), True), s20):5.2f} dB")
    # Halbtraegerversatz: 40 zusammenhaengende Traeger -20..+19 um 2 kHz verschoben = gleiche Huellkurve,
    # direkt: Traeger -19,5 ... +19,5 bei 128er-FFT-Raster (2 kHz) nur jeder zweite belegt
    print(f"Gauss-Theorie 0,1 %: {db(np.log(1000)):.2f} dB")


if __name__ == "__main__":
    t0 = time.time()
    teile = sys.argv[1:] or ["A", "B", "C", "D"]
    for t in teile:
        {"A": teil_a, "B": teil_b, "C": teil_c, "D": teil_d}[t]()
        print(f"[{time.time() - t0:.1f} s]", flush=True)
