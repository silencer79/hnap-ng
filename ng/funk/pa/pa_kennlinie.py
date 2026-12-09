#!/usr/bin/env python3
"""pa_kennlinie.py - Kennlinie der Sendeendstufe aus einer RTL-SDR-Aufnahme eines bekannten, periodischen Testsignals

  pa_kennlinie.py signal ORDNER                Testsignal erzeugen: testsignal.txt (für iqplay, 256 kS/s, N_PER Perioden)
                                               und testsignal_ref.npy (eine Periode bei 2,048 MS/s am Ausgang des
                                               Ratenwandlers)
  pa_kennlinie.py auswerten AUFN.bin REF.npy NAME   rtl_sdr-Aufnahme (u8 I/Q, 2,048 MS/s) auswerten -> NAME.txt, NAME.png
  pa_kennlinie.py vergleich BILD.png NAME.txt:PEGEL ...   Kennlinien mehrerer Messungen über der Ansteuerung
  pa_kennlinie.py kennlinie NAME.txt TX_DB     Kennlinie aus dem Ergebnis im Format der Kalibrierdaten drucken (C4r,
                                               /etc/hnap_ng/kennlinie.txt; Ansteuerung = TX_DB + Betrag)
  pa_kennlinie.py selbsttest ORDNER            künstliche Aufnahme mit bekannter Kennlinie, Taktversatz, Ablage, Rauschen

Testsignal: N_SLOT voll belegte 256QAM-Schlitze hintereinander (Sendermodell schlitz_fest, Tiefpass G33), Effektivwert
wie das Betriebssignal. Der TX-Ring der PL speist hinter dem Sendetiefpass und vor dem Ratenwandler ein.
Auswertung: Lage und Taktversatz aus der Korrelation der Hüllkurven, Abtastung auf den Takt des Testsignals, Ablage und
Phase blockweise, Mittel über die Perioden. Modell: lineares Filter, danach Tabelle Verstärkung(Betrag). Restfehler
werden zwischen den Mitteln der geraden und der ungeraden Perioden gebildet, damit das Rauschen des Sticks herausfällt.
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sim"))

FS = 2.048e6
N_SLOT = 32
N_PER = 30
ORD = (1, 3, 5, 7)


# ---------------------------------------------------------------------------------------------------- Testsignal
def testsignal():
    import schlitz_fest as sf
    import spitze_messung as m
    rng = np.random.default_rng(20261204)
    a = sf.Sender().sende(8, rng.integers(0, 2, (N_SLOT, sf.ZELLEN * 8)), tiefpass=False)
    v = a["vor_i"].astype(np.float64) + 1j * a["vor_q"].astype(np.float64)
    x = np.zeros(N_SLOT * 952, dtype=np.complex128)
    for b in range(N_SLOT):                                   # Schlitze aneinander, der 953. Wert überlappt (Fenster)
        x[(b * 952 + np.arange(953)) % len(x)] += v[b]
    h = sf.g33().astype(np.float64) / (1 << sf.F_G33)
    nach = sum(c * np.roll(x, k) for k, c in enumerate(h))    # Tiefpass G33, zyklisch
    w = np.round(nach.real) + 1j * np.round(nach.imag)
    assert np.abs(w.real).max() < 32767 and np.abs(w.imag).max() < 32767
    z = np.zeros(8 * len(w), dtype=np.complex128)
    z[::8] = w
    ref = np.convolve(np.concatenate([z[-128:], z]), m.fir129())[128:128 + len(z)]   # Ratenwandler x8, zyklisch
    return w, ref


def signal(ordner):
    os.makedirs(ordner, exist_ok=True)
    w, ref = testsignal()
    with open(os.path.join(ordner, "testsignal.txt"), "w") as f:
        zeilen = "\n".join("%d %d" % (a.real, a.imag) for a in w) + "\n"
        for _ in range(N_PER):
            f.write(zeilen)
    np.save(os.path.join(ordner, "testsignal_ref.npy"), ref.astype(np.complex64))
    r = np.sqrt((np.abs(w) ** 2).mean())
    print("Testsignal: %d Werte je Periode (%.1f ms), %d Perioden = %.2f s; Effektivwert %.0f, groesster Betrag %.0f "
          "(%.1f dB ueber dem Mittel)" % (len(w), len(w) / 256.0, N_PER, N_PER * len(w) / 256e3, r, np.abs(w).max(),
                                         20 * np.log10(np.abs(w).max() / r)))


# ---------------------------------------------------------------------------------------------------- Auswertung
def lade_rtl(pfad):
    d = np.fromfile(pfad, dtype=np.uint8)
    anschlag = float(np.mean((d == 0) | (d == 255)))
    y = (d[0::2].astype(np.float32) - 127.5) + 1j * (d[1::2].astype(np.float32) - 127.5)
    return (y - y.mean()).astype(np.complex64), anschlag


def abtasten(y, t, halb=8):
    """y an den (nicht ganzzahligen) Stellen t, gefensterte sinc-Interpolation mit 2*halb Stützstellen"""
    i0 = np.floor(t).astype(np.int64)
    fr = t - i0
    aus = np.zeros(len(t), dtype=np.complex128)
    for k in range(-halb + 1, halb + 1):
        d = k - fr
        aus += np.sinc(d) * np.cos(np.pi * d / (2 * halb)) ** 2 * y[i0 + k]
    return aus


def lage(y, ref):
    """je halbe Periode: (Stelle des Periodenbeginns, Güte) aus der Korrelation der Hüllkurven"""
    L = len(ref)
    px = np.abs(ref) ** 2
    px = px - px.mean()
    FX = np.conj(np.fft.rfft(px))
    ex = (px ** 2).sum()
    aus = []
    for s in range(0, len(y) - L, L // 2):
        py = np.abs(y[s:s + L]).astype(np.float64) ** 2
        py -= py.mean()
        c = np.fft.irfft(np.fft.rfft(py) * FX, L)
        k = int(c.argmax())
        a, b, cc = c[k - 1], c[k], c[(k + 1) % L]
        aus.append((s + k + 0.5 * (a - cc) / (a - 2 * b + cc), c[k] / np.sqrt(ex * (py ** 2).sum())))
    return np.array(aus)


def phase_nach(Y, soll, block):
    """Phase je Block aus Y * conj(soll), linear zwischen den Blockmitten; Rückgabe: Y ohne diese Phase"""
    z = (Y * np.conj(soll))
    nb = len(z) // block
    ph = np.unwrap(np.angle(z[:nb * block].reshape(nb, block).sum(axis=1)))
    mitte = (np.arange(nb) + 0.5) * block
    return Y * np.exp(-1j * np.interp(np.arange(len(Y)), mitte, ph))


def tabelle(xh, Y, kanten_db):
    """Verstärkung je Betragsklasse (Betrag von xh in dB gegen den Effektivwert)"""
    r = np.abs(xh)
    rdb = 20 * np.log10(np.maximum(r, 1e-9) / np.sqrt((r ** 2).mean()))
    idx = np.digitize(rdb, kanten_db) - 1
    mitte, G, n = [], [], []
    for b in range(len(kanten_db) - 1):
        m = idx == b
        if m.sum() >= 40:
            mitte.append((rdb[m] * r[m] ** 2).sum() / (r[m] ** 2).sum())
            G.append((Y[m] * np.conj(xh[m])).sum() / (r[m] ** 2).sum())
            n.append(int(m.sum()))
    mitte, G = np.array(mitte), np.array(G)
    modell = (np.interp(rdb, mitte, G.real) + 1j * np.interp(rdb, mitte, G.imag)) * xh
    return mitte, G, np.array(n), modell


def auswerten(aufnahme, ref_pfad, name, bild=True):
    ref = np.load(ref_pfad).astype(np.complex128)
    L = len(ref)
    y, anschlag = lade_rtl(aufnahme)
    T = ["Aufnahme %s: %d Werte (%.2f s), am Anschlag %.4f %%" % (os.path.basename(aufnahme), len(y), len(y) / FS,
                                                                  100 * anschlag)]
    lg = lage(y, ref)
    ueber = lg[:, 1] > 0.8 * np.sort(lg[:, 1])[-8:].mean()
    best, anf = (0, 0), None                                  # längste zusammenhängende Folge guter Stücke
    for i, g in enumerate(list(ueber) + [False]):
        if g and anf is None:
            anf = i
        if not g and anf is not None:
            best, anf = max(best, (i - anf, anf)), None
    gut = np.arange(best[1], best[1] + best[0])
    q = lg[gut, 0]
    u = np.unwrap((q % L) * 2 * np.pi / L) * L / (2 * np.pi)
    q0 = q.mean()
    pol = np.polyfit(q - q0, u, 2)
    eps = pol[1]
    n_anf = np.ceil((q[0] - np.polyval(pol, q[0] - q0)) / L) * L
    K = int(np.floor((q[-1] + L // 2 - np.polyval(pol, q[-1] + L // 2 - q0) - n_anf) / L))
    n = n_anf + np.arange(K * L, dtype=np.float64)
    t = n + np.polyval(pol, n - q0)
    for _ in range(2):
        t = n + np.polyval(pol, t - q0)
    T.append("Testsignal gefunden: %d halbe Perioden, Guete %.2f, %d ganze Perioden ab Wert %.0f; Taktversatz %+.2f ppm, "
             "Streuung der Lage %.2f Werte" % (len(gut), lg[gut, 1].mean(), K, t[0], 1e6 * eps,
                                              np.std(u - np.polyval(pol, q - q0))))
    Y = np.concatenate([abtasten(y, t[k * L:(k + 1) * L]) for k in range(K)])
    eff = np.sqrt((np.abs(Y) ** 2).mean())
    T.append("Effektivwert %.1f LSB = %.1f dBFS" % (eff, 20 * np.log10(eff / 127.5)))
    X = np.tile(ref, K)
    # Ablage grob (FFT), dann Phase blockweise
    nf = 1 << 18
    z = (Y[:nf] * np.conj(X[:nf]))
    f0 = np.fft.fftfreq(nf, 1 / FS)[np.abs(np.fft.fft(z)).argmax()]
    Y = Y * np.exp(-2j * np.pi * f0 * np.arange(len(Y)) / FS)
    Y = phase_nach(Y, X, 256)
    z = (Y * np.conj(X)).reshape(K, L).sum(axis=1)
    T.append("Ablage %+.0f Hz (%+.2f ppm bei 439,7 MHz); Verstaerkung je Periode: Streuung %.3f dB"
             % (f0, 1e6 * f0 / 439.7e6, np.std(20 * np.log10(np.abs(z)))))

    M = 8
    A = np.stack([np.roll(ref, mm) for mm in range(-M, M + 1)], axis=1)

    def mittel(Yk):
        Yk = Yk.reshape(K, L)
        return Yk.mean(axis=0), Yk[0::2].mean(axis=0), Yk[1::2].mean(axis=0)

    kanten = np.arange(-24.0, 13.0, 1.0)
    for lauf in range(2):                                     # 2. Lauf: Phase gegen das Modell mit Kennlinie nachgeführt
        Ym, Yg, Yu = mittel(Y)
        h = np.linalg.lstsq(A, Ym, rcond=None)[0]
        xh = A @ h
        mitte, G, nb, mod_t = tabelle(xh, Ym, kanten)
        if lauf == 0:
            Y = phase_nach(Y, np.tile(mod_t, K), 256)
    P = (np.abs(xh) ** 2).mean()
    nm = lambda modell: 10 * np.log10(max(np.real(((Yg - modell) * np.conj(Yu - modell)).mean()) / P, 1e-9))
    rausch = 10 * np.log10((np.abs(Yg - Yu) ** 2).mean() / 4 / P)
    xn = xh / np.sqrt(P)
    B = np.stack([np.roll(xh * np.abs(xn) ** (p - 1), mm) for p in ORD for mm in (-2, -1, 0, 1, 2)], axis=1)
    mod_mp = B @ np.linalg.lstsq(B, Ym, rcond=None)[0]
    B0 = np.stack([xh * np.abs(xn) ** (p - 1) for p in ORD], axis=1)
    mod_p = B0 @ np.linalg.lstsq(B0, Ym, rcond=None)[0]
    T += ["", "Restfehler gegen die Signalleistung (ohne das Rauschen des Sticks):",
          "  nur lineares Filter (= Verzerrung der Endstufe)   %6.1f dB" % nm(xh),
          "  Tabelle Verstaerkung(Betrag)                       %6.1f dB" % nm(mod_t),
          "  Polynom ohne Gedaechtnis (Ordnung 1, 3, 5, 7)      %6.1f dB" % nm(mod_p),
          "  Polynom mit Gedaechtnis (5 Abgriffe)               %6.1f dB" % nm(mod_mp),
          "  Rauschen im Mittel ueber %d Perioden               %6.1f dB" % (K, rausch)]

    # Spektren: Signal, Rest nach linearem Filter, Rest nach Tabelle (Kreuzspektrum gerade/ungerade Perioden)
    nfft = 4096
    w = np.hanning(nfft)

    def kreuz(a, b):
        S = np.zeros(nfft)
        for s in range(0, L - nfft, nfft // 2):
            S += np.real(np.fft.fft(a[s:s + nfft] * w) * np.conj(np.fft.fft(b[s:s + nfft] * w)))
        return np.fft.fftshift(S)

    f = np.fft.fftshift(np.fft.fftfreq(nfft, 1 / FS))
    S_sig = kreuz(Yg, Yu)
    S_lin = kreuz(Yg - xh, Yu - xh)
    S_tab = kreuz(Yg - mod_t, Yu - mod_t)
    dach = S_sig[(np.abs(f) > 10e3) & (np.abs(f) < 80e3)].mean()
    bd = lambda S, lo, hi: 10 * np.log10(max(S[(np.abs(f) >= lo) & (np.abs(f) < hi)].mean() / dach, 1e-9))
    T += ["", "Dichte gegen das Dach (dB):            im Kanal   100-180 kHz   180-270 kHz   270-450 kHz",
          "  Signal                               %7.1f   %9.1f   %11.1f   %11.1f" % tuple(bd(S_sig, a, b) for a, b in ((10e3, 80e3), (100e3, 180e3), (180e3, 270e3), (270e3, 450e3))),
          "  Rest nach linearem Filter            %7.1f   %9.1f   %11.1f   %11.1f" % tuple(bd(S_lin, a, b) for a, b in ((10e3, 80e3), (100e3, 180e3), (180e3, 270e3), (270e3, 450e3))),
          "  Rest nach Tabelle                    %7.1f   %9.1f   %11.1f   %11.1f" % tuple(bd(S_tab, a, b) for a, b in ((10e3, 80e3), (100e3, 180e3), (180e3, 270e3), (270e3, 450e3)))]

    m0 = (mitte > -15) & (mitte < -6)
    G0 = (G[m0] * nb[m0]).sum() / nb[m0].sum()
    gdb = 20 * np.log10(np.abs(G / G0))
    gph = np.degrees(np.angle(G / G0))
    T += ["", "Kennlinie (Bezug: Verstaerkung bei -15 ... -6 dB unter dem Effektivwert)",
          "  Betrag dB gegen Effektivwert   Verstaerkung dB   Phase Grad   Werte"]
    for a, b, c, d in zip(mitte, gdb, gph, nb):
        if a > -12.5:
            T.append("  %27.1f   %15.2f   %10.2f   %5d" % (a, b, c, d))
    text = "\n".join(T) + "\n"
    with open(name + ".txt", "w") as fh:
        fh.write(text)
    print(text, end="")
    if bild:
        zeichne(name + ".png", mitte, gdb, gph, nb, f, S_sig / dach, S_lin / dach, S_tab / dach)
    return dict(mitte=mitte, gdb=gdb, gph=gph, n=nb, eps=eps, f0=f0)


def zeichne(pfad, mitte, gdb, gph, nb, f, S_sig, S_lin, S_tab):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    blau, rot, gruen, grau = "#0072B2", "#D55E00", "#009E73", "#5B6670"
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": grau, "axes.labelcolor": "#1A1F24", "xtick.color": grau, "ytick.color": grau})
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.9))
    m = mitte > -12.5
    for a, werte, titel, einheit in ((ax[0], gdb, "Verstärkung über dem Betrag", "dB"),
                                     (ax[1], gph, "Phase über dem Betrag", "Grad")):
        a.axhline(0, color=grau, lw=0.6)
        a.plot(mitte[m], werte[m], color=blau, lw=2, marker="o", ms=4)
        a.set_title(titel, loc="left", fontsize=10, fontweight="bold")
        a.set_xlabel("Betrag in dB gegen den Effektivwert")
        a.set_ylabel(einheit)
        a.grid(axis="y", color="#CBD3DB", lw=0.4)
    k = np.ones(21) / 21

    def sm(S, mitte_aus=False):
        g = np.convolve(S, k, mode="same")
        g[g <= 0] = np.nan
        if mitte_aus:
            g[np.abs(f) < 8e3] = np.nan                        # Gleichanteil des Sticks
        return 10 * np.log10(g)

    sel = np.abs(f) < 500e3
    ax[2].plot(f[sel] / 1e3, sm(S_sig)[sel], color=blau, lw=1.6, label="Signal")
    ax[2].plot(f[sel] / 1e3, sm(S_lin, True)[sel], color=rot, lw=1.6, label="Verzerrung der Endstufe")
    ax[2].plot(f[sel] / 1e3, sm(S_tab, True)[sel], color=gruen, lw=1.6, label="Rest nach Tabelle")
    ax[2].set_ylim(-70, 5)
    ax[2].set_title("Spektrum gegen das Dach", loc="left", fontsize=10, fontweight="bold")
    ax[2].set_xlabel("Abstand von der Mitte in kHz")
    ax[2].set_ylabel("dB")
    ax[2].grid(axis="y", color="#CBD3DB", lw=0.4)
    ax[2].legend(frameon=False, fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(pfad, dpi=110)
    plt.close(fig)


def vergleich(ziel, eintraege):
    """eintraege: NAME.txt:PEGEL ... -> ein Bild, Kennlinien über der Ansteuerung (Sendepegel + Betrag über dem Mittel)"""
    import re
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    farben, grau = ["#0072B2", "#D55E00", "#009E73", "#5B6670"], "#5B6670"
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": grau, "axes.labelcolor": "#1A1F24", "xtick.color": grau, "ytick.color": grau})
    kurven = []
    for e in eintraege:
        datei, pegel = e.rsplit(":", 1)
        d = np.array([[float(v) for v in m.groups()] for m in
                      (re.match(r"\s+(-?\d+\.\d)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+\d+\s*$", z) for z in open(datei)) if m])
        kurven.append([float(pegel), float(pegel) + d[:, 0], d[:, 1].copy(), d[:, 2].copy()])
    kurven.sort(key=lambda k: k[0])
    for a, b in zip(kurven[:-1], kurven[1:]):                 # an die Messung mit kleinerem Pegel anschließen
        m = (b[1] >= a[1].min()) & (b[1] <= a[1].max())
        b[2] += (np.interp(b[1][m], a[1], a[2]) - b[2][m]).mean()
        b[3] += (np.interp(b[1][m], a[1], a[3]) - b[3][m]).mean()
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, (pegel, x, g, ph) in enumerate(kurven):
        for a, w in ((ax[0], g), (ax[1], ph)):
            a.plot(x, w, color=farben[i], lw=2, marker="o", ms=3.5, label="Sendepegel %.0f dB" % pegel)
            a.axvline(pegel, color=farben[i], lw=0.8, ls=":")
    for a, titel, einheit in ((ax[0], "Verstärkung der Endstufe", "dB gegen kleine Ansteuerung"),
                              (ax[1], "Phase der Endstufe", "Grad gegen kleine Ansteuerung")):
        a.axhline(0, color=grau, lw=0.6)
        a.set_title(titel, loc="left", fontsize=10, fontweight="bold")
        a.set_xlabel("Ansteuerung in dB (Sendepegel plus Betrag über dem Mittel); gepunktet: Mittel")
        a.set_ylabel(einheit)
        a.grid(axis="y", color="#CBD3DB", lw=0.4)
    ax[0].legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(ziel, dpi=110)
    plt.close(fig)
    for pegel, x, g, ph in kurven:
        print("Sendepegel %.0f dB: bei Ansteuerung %s -> Verstaerkung %s dB" % (
            pegel, " ".join("%.1f" % v for v in x[-4:]), " ".join("%.2f" % v for v in g[-4:])))


def kennlinie(datei, tx_db):
    """C4r: Tabelle "Kennlinie" aus NAME.txt (auswerten) als Kalibrierdaten (ng/fpga/c4r_naht.md, Abschnitt 6) drucken;
    geprüft und zur Tabelle gerechnet wird sie von ng/web/vorverz_tab.py"""
    import re
    import time
    zeilen = open(datei).read().splitlines()
    try:
        ab = next(i for i, z in enumerate(zeilen) if z.startswith("Kennlinie (Bezug"))
    except StopIteration:
        sys.exit("%s: keine Kennlinie im Ergebnis" % datei)
    print("# kennlinie 1 datum=%s quelle=rtl-stick" % time.strftime("%Y-%m-%dT%H:%M"))
    print("# ansteuerung_db verstaerkung_db phase_grad")
    for z in zeilen[ab + 1:]:
        m = re.match(r"\s+(-?\d+\.\d)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+\d+\s*$", z)
        if m:
            b, g, p = (float(v) for v in m.groups())
            print("%.1f %.2f %.2f" % (tx_db + b + 0.0, g + 0.0, p + 0.0))


# ---------------------------------------------------------------------------------------------------- Selbsttest
def selbsttest(ordner):
    os.makedirs(ordner, exist_ok=True)
    _, ref = testsignal()
    np.save(os.path.join(ordner, "st_ref.npy"), ref.astype(np.complex64))
    L = len(ref)
    rng = np.random.default_rng(7)
    rms = np.sqrt((np.abs(ref) ** 2).mean())
    A_s = 3.2 * rms
    kenn = lambda r: (1 + (r / A_s) ** 4) ** -0.25 * np.exp(1j * np.radians(-9.0) * (r / A_s) ** 2)
    K = 14
    vor = ref[::-1].copy()                                     # etwas anderes davor und danach
    x = np.concatenate([vor, vor[:77777], np.tile(ref, K), vor])
    s = x * kenn(np.abs(x))
    s = 0.03j * np.roll(s, 1) + s - 0.04 * np.roll(s, -1)      # Filter hinter der Endstufe
    eps, f0 = 23.7e-6, -4321.0
    j = np.arange(int(len(s) / (1 + eps)) - 40, dtype=np.float64)
    c = abtasten(s, 20 + j * (1 + eps))
    ph = np.cumsum(rng.normal(0, 2e-4, len(c)))                # langsames Phasenrauschen
    c = c * np.exp(1j * (2 * np.pi * f0 * j / FS + 0.7 + ph))
    c = c * (19.0 / rms)
    c = c + rng.normal(0, 4.0 / np.sqrt(2), len(c)) + 1j * rng.normal(0, 4.0 / np.sqrt(2), len(c))
    d = np.empty(2 * len(c), dtype=np.uint8)
    d[0::2] = np.clip(np.round(c.real + 127.5), 0, 255)
    d[1::2] = np.clip(np.round(c.imag + 127.5), 0, 255)
    d.tofile(os.path.join(ordner, "st_aufnahme.bin"))
    e = auswerten(os.path.join(ordner, "st_aufnahme.bin"), os.path.join(ordner, "st_ref.npy"),
                  os.path.join(ordner, "st"), bild=False)
    r = rms * 10 ** (e["mitte"] / 20)
    soll = kenn(r) / kenn(rms * 10 ** (-10.0 / 20))
    m = e["mitte"] > -12.5
    dg = np.abs(e["gdb"] - 20 * np.log10(np.abs(soll)))[m].max()
    dp = np.abs(e["gph"] - np.degrees(np.angle(soll)))[m].max()
    ok = dg < 0.15 and dp < 1.0 and abs(abs(1e6 * e["eps"]) - 23.7) < 0.3 and abs(e["f0"] - f0) < 20
    print("\nSelbsttest: groesste Abweichung der Kennlinie %.3f dB und %.2f Grad, Taktversatz %.2f ppm (Soll 23,70), "
          "Ablage %.0f Hz (Soll %.0f) -> %s" % (dg, dp, 1e6 * e["eps"], e["f0"], f0, "in Ordnung" if ok else "FEHLER"))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "signal":
        signal(sys.argv[2])
    elif len(sys.argv) >= 5 and sys.argv[1] == "auswerten":
        auswerten(sys.argv[2], sys.argv[3], sys.argv[4])
    elif len(sys.argv) >= 4 and sys.argv[1] == "vergleich":
        vergleich(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) == 4 and sys.argv[1] == "kennlinie":
        kennlinie(sys.argv[2], float(sys.argv[3]))
    elif len(sys.argv) >= 3 and sys.argv[1] == "selbsttest":
        sys.exit(selbsttest(sys.argv[2]))
    else:
        print(__doc__)
        sys.exit(2)
