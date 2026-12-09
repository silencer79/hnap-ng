#!/usr/bin/env python3
"""spektrum_form.py - Spektrumsformung fuer das OFDM-Signal von HNAP-NG.

Gemessen wird am digitalen Sendesignal bei 2,048 MS/s (Kette wie im FPGA: OFDM bei 256 kS/s mit Schutzzeit 4,
Ratenwandler x8 mit den 129 Koeffizienten aus fpga/rtl/rom/fir129.hex, optional ein zusaetzlicher Tiefpass bei
2,048 MS/s). Analoge Stufen, DAC, Mischer und Endstufe sind nicht nachgebildet. Der AD936x-FIR
(HNAP4PlutoSDR/AD9361_256kSPS.ftr, 128 Abgriffe bei 8,192 MS/s) ist bis 450 kHz auf +-1 dB flach und fehlt deshalb.

  Teil 1  Ist-Zustand: Traeger -20 ... +19 (mit Bandmitte), keine Fensterung
  Teil 2  Fensterung (angehobener Kosinus ueber W = 1 ... 4 Abtastwerte bei 256 kS/s, Ueberlappung, Symbolabstand 68)
  Teil 3  zusaetzlicher Sendetiefpass bei 2,048 MS/s (Kaiser, 40 dB) mit 65, 129 und 257 Abgriffen
  Teil 4  Traegerzahl 2N = 40, 44, 46, 48 (-N ... -1, +1 ... +N) mit allen Formungen aus 2 und 3 und Kombinationen
  Teil 5  Leistungsspitzen (PAPR, 0,1 % der Zeit ueberschritten) fuer OFDM, DFT-gespreizt, pi/2-BPSK mit/ohne Formung

Bezug der Dichtewerte: Leistungsdichte relativ zur mittleren Leistungsdichte im Band (gleiche Aufloesebandbreite),
siehe Bericht. Daten: 64QAM (Zufall) auf allen Traegern, ohne Piloten.

Aufruf:  python3 spektrum_form.py messen [--schnell]    -> ergebnis/spektrum_form.tsv (+ Ausgabe auf stdout)
         python3 spektrum_form.py bericht               -> ergebnis/spektrum_form.txt aus der TSV
         python3 spektrum_form.py pruefe                -> Selbsttest (Fenstergewichte, EVM ohne Filter, Parseval)
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../.."))
import os
import sys
import time

import numpy as np
import scipy.signal as ss

from qam import QAM

HIER = os.path.dirname(os.path.abspath(__file__))
ERG = os.path.join(HIER, "ergebnis")
FIR_DATEI = HNAP_ROOT + "/fpga/rtl/rom/fir129.hex"
TSV = os.path.join(ERG, "spektrum_form.tsv")
TXT = os.path.join(ERG, "spektrum_form.txt")

FS0, NFFT, CP, SYM, OS = 256e3, 64, 4, 68, 8
FS1 = FS0 * OS
DF = FS0 / NFFT                                   # 4 kHz
NPER = 4096                                       # Welch: 500 Hz Raster, Hann (ENBW 750 Hz)
ABLAGEN = (100e3, 120e3, 150e3, 240e3, 450e3)
SNR_256QAM34 = 21.59                              # ergebnis/schlitz.txt Zeile 4 (Schwelle mit Schaetzung, 4 Piloten)
SNR_64QAM34 = 16.63                               # ergebnis/schlitz.txt Zeile 3


def lade_fir(pfad=FIR_DATEI):
    werte = []
    for zeile in open(pfad):
        zeile = zeile.strip()
        if not zeile or zeile.startswith("//"):
            continue
        v = int(zeile, 16)
        werte.append(v - 65536 if v >= 32768 else v)
    c = np.array(werte, dtype=np.float64)
    assert len(c) == 129 and c.sum() == 131074, "fir129.hex unerwartet"
    return c


C129 = lade_fir()
H_TX = C129 / 16384.0          # Interpolator x8: Gleichverstaerkung je Phase ~1 (hnap_rate_tx, shift 14)
H_RX = C129 / C129.sum()       # Dezimierer /8: Gleichverstaerkung 1 (hnap_rate_rx)


def traeger_ist():
    return np.arange(-20, 20)


def traeger_sym(n):
    return np.r_[np.arange(-n, 0), np.arange(1, n + 1)]


# ------------------------------------------------------------------ Sender
def symbole(rng, art, m, nsym):
    """(nsym, m) komplexe Symbole, mittlere Leistung 1"""
    if art == "pi2bpsk":
        b = 1.0 - 2.0 * rng.integers(0, 2, (nsym, m))
        return b * np.exp(0.5j * np.pi * np.arange(m))[None, :]      # Nachbarn je +-90 Grad (wie 38.211 5.1.2)
    qm = {"qpsk": 2, "16qam": 4, "64qam": 6}[art]
    bits = rng.integers(0, 2, (nsym, m * qm), dtype=np.int8)
    return QAM(qm).moduliere(bits)


def fdss_gewicht(m):
    """Zeitbereichsfilter [0,28 1 0,28] (zyklisch) = Gewicht 1 + 0,56 cos(2 pi k/M) je DFT-Bin k = -M/2 ... M/2-1:
    an den Bandraendern 0,44, in der Mitte 1,56"""
    k = np.arange(m) - m // 2
    return 1.0 + 0.56 * np.cos(2 * np.pi * k / m)


def spreize(d, fdss=False):
    """DFT-Spreizung: (nsym, M) Symbole -> (nsym, M) Traegerwerte, mittig zugeordnet (Bin -M/2 ... M/2-1 auf die
    aufsteigend sortierten Traeger), optional mit Formung fdss_gewicht."""
    m = d.shape[1]
    s = np.fft.fftshift(np.fft.fft(d, axis=1), axes=1) / np.sqrt(m)
    if fdss:
        s = s * fdss_gewicht(m)[None, :]
    return s


def fenster(w):
    """steigende Flanke ueber w Abtastwerte (angehobener Kosinus, Abtastung in der Mitte); fallend = 1 - steigend"""
    return 0.5 * (1.0 - np.cos(np.pi * (np.arange(w) + 0.5) / w))


def zeitsignal(X, traeger, w=0):
    """X (nsym, ntr) -> Zeitsignal bei 256 kS/s, Laenge nsym*68 + w. Symbol m beginnt bei 68 m mit der Schutzzeit
    (4 Abtastwerte), danach 64 Nutzabtastwerte, dann w Abtastwerte zyklischer Nachlauf. Steigende Flanke auf den
    ersten w Abtastwerten der Schutzzeit, fallende auf dem Nachlauf; der Nachlauf ueberlappt die ersten w
    Abtastwerte des Folgesymbols (Summe der Gewichte dort 1). Mittlere Leistung 1 bei Zellenleistung 1."""
    nsym = X.shape[0]
    F = np.zeros((nsym, NFFT), dtype=np.complex128)
    F[:, traeger % NFFT] = X
    u = np.fft.ifft(F, axis=1) * (NFFT / np.sqrt(len(traeger)))
    e = u[:, np.arange(-CP, NFFT + w) % NFFT]                            # (nsym, 68 + w)
    if w:
        wr = fenster(w)
        e[:, :w] *= wr[None, :]
        e[:, SYM:] *= (1.0 - wr)[None, :]
    x = np.zeros((nsym + 1) * SYM, dtype=np.complex128)
    x[: nsym * SYM] = e[:, :SYM].ravel()
    if w:
        v = x[SYM:].reshape(nsym, SYM)
        v[:, :w] += e[:, SYM:]
    return x[: nsym * SYM + w]


def kaiser_tp(abgriffe, fs, regel, rand_khz, a_db=40.0):
    """Tiefpass mit Kaiserfenster fuer a_db Sperrdaempfung bei der Rate fs. Uebergangsbreite aus der Kaiser-Formel
    T = (A - 7,95) fs / (2,285 * 2 pi * (L - 1)).
    regel 'rand': Durchlassrand fp = Randtraeger + 2 kHz, -6-dB-Punkt fc = fp + T/2
    regel 'c'   : -6-dB-Punkt fc = 100 kHz (Maskenecke), fp = fc - T/2 (Randtraeger koennen absinken)"""
    beta = 0.5842 * (a_db - 21) ** 0.4 + 0.07886 * (a_db - 21)
    t = (a_db - 7.95) * fs / (2.285 * 2 * np.pi * (abgriffe - 1))
    if regel == "rand":
        fp = rand_khz * 1e3 + DF / 2
        fc = fp + t / 2
    else:
        fc = 100e3
        fp = fc - t / 2
    h = ss.firwin(abgriffe, fc, window=("kaiser", beta), fs=fs)
    return h, fc, fp, t


def energiebreite(h, je_abtastwert, anteil=0.999):
    """kleinste um die Mitte symmetrische Spanne (in 256-kS/s-Abtastwerten), die `anteil` der Energie enthaelt;
    je_abtastwert = Abgriffe je 256-kS/s-Abtastwert (8 bei 2,048 MS/s, 1 bei 256 kS/s)"""
    e = np.abs(h) ** 2
    mitte = (len(h) - 1) // 2
    ges = e.sum()
    for k in range(mitte + 1):
        if e[mitte - k : mitte + k + 1].sum() >= anteil * ges:
            return (2 * k + 1) / je_abtastwert
    return len(h) / je_abtastwert


def filter_aus(spez, traeger):
    """spez 'F257', 'F257c' (nach dem Ratenwandler, 2,048 MS/s) oder 'G33', 'G33c' (davor, 256 kS/s);
    Endung c = Regel 'c' (-6 dB bei 100 kHz), sonst Regel 'rand'"""
    ort = spez[0]
    regel = "c" if spez.endswith("c") else "rand"
    abgriffe = int(spez[1:].rstrip("c"))
    fs, je = (FS1, OS) if ort == "F" else (FS0, 1)
    h, fc, fp, t = kaiser_tp(abgriffe, fs, regel, np.max(np.abs(traeger)) * DF / 1e3)
    _, hf = ss.freqz(h, worN=[100e3], fs=fs)
    _, hr = ss.freqz(h, worN=[np.max(np.abs(traeger)) * DF], fs=fs)
    info = dict(len256=(abgriffe - 1) / je, e999=energiebreite(h, je), T_khz=t / 1e3, fc_khz=fc / 1e3,
                fp_khz=fp / 1e3, h100_db=20 * np.log10(abs(hf[0])), hrand_db=20 * np.log10(abs(hr[0])),
                f_ort="256k" if ort == "G" else "2048k", taps=abgriffe)
    return ort, h, (abgriffe - 1) // 2, info


# ------------------------------------------------------------------ Auswertung
def dichte(y):
    f, p = ss.welch(y, fs=FS1, window="hann", nperseg=NPER, noverlap=NPER // 2, return_onesided=False,
                    scaling="density", detrend=False)
    return np.fft.fftshift(f), np.fft.fftshift(p)


def maske_stufig(fa):
    return np.where(fa < 240e3, -10.0, np.where(fa < 450e3, -43.0, -50.0))


def maske_linear(fa):
    return np.interp(fa, [100e3, 240e3, 450e3], [-10.0, -43.0, -50.0])


def spektrum_werte(f, p, traeger):
    """Dichte relativ zum Band: Bezug = Mittel der Dichte ueber |f| <= (Randtraeger - 4) * 4 kHz"""
    innen = (min(-traeger.min(), traeger.max()) - 4) * DF
    ref = p[np.abs(f) <= innen].mean()
    pr = p / ref
    prs = np.convolve(pr, np.ones(3) / 3, mode="same")                  # +-1 Bin (+-500 Hz)
    db = 10 * np.log10(np.maximum(prs, 1e-30))

    def wert(x, kurve=db):
        return max(kurve[np.argmin(np.abs(f - x))], kurve[np.argmin(np.abs(f + x))])

    aus = {f"d{int(x / 1e3)}": wert(x) for x in ABLAGEN}
    aussen = np.abs(f) > 100e3
    anteil = p[aussen].sum() / p.sum()
    aus["oob_db"] = 10 * np.log10(anteil)
    aus["oob_pct"] = 100 * anteil
    sel = np.abs(f) >= 100e3
    fa = np.abs(f[sel])
    aus["res100"] = -10.0 - aus["d100"]
    abst = maske_stufig(fa) - db[sel]
    aus["res_stufe"] = float(np.min(abst))
    aus["f_eng"] = float(fa[np.argmin(abst)] / 1e3)                    # engste Stelle in kHz
    aus["res_lin"] = float(np.min(maske_linear(fa) - db[sel]))
    # 8-kHz-Bins (Vergleich mit der Geraetemessung), Sendesignal und nach dem Empfangs-Dezimierer
    _, hrx = ss.freqz(H_RX, worN=np.abs(f), fs=FS1)
    prx = pr * np.abs(hrx) ** 2
    for name, kurve in (("tx", pr), ("rx", prx)):
        for f0 in (96e3, 128e3):
            for seite, sg in (("o", 1), ("u", -1)):
                b = (f >= sg * f0 - 4e3) & (f < sg * f0 + 4e3)
                aus[f"r{int(f0 / 1e3)}{seite}_{name}"] = 10 * np.log10(kurve[b].mean())
    return aus


def evm_werte(z, X, traeger, d0, nsym):
    """z: Empfangsfolge bei 256 kS/s, Symbol m beginnt bei d0 + 68 m. Idealer Empfaenger: je Traeger die beste
    komplexe Verstaerkung (Mittel ueber alle Symbole), Rest = Fehler. Fenster ab Schutzzeitende - r, r = 0, 1, 2."""
    m = np.arange(3, nsym - 3)
    Xm = X[m]
    aus = {}
    for r in (0, 1, 2):
        start = d0 + m * SYM + CP - r
        Y = np.fft.fft(z[start[:, None] + np.arange(NFFT)[None, :]], axis=1)[:, traeger % NFFT]
        Y *= np.sqrt(len(traeger)) / NFFT
        g = np.sum(Y * np.conj(Xm), axis=0) / np.sum(np.abs(Xm) ** 2, axis=0)
        e = Y - g[None, :] * Xm
        aus[f"evm{r}"] = 10 * np.log10(np.sum(np.abs(e) ** 2) / np.sum(np.abs(g[None, :] * Xm) ** 2) + 1e-300)
        if r == 1:                                                      # je zwei aeusserste Traeger beider Seiten
            ra = np.r_[0, 1, len(traeger) - 2, len(traeger) - 1]
            aus["evm1_rand"] = 10 * np.log10(np.sum(np.abs(e[:, ra]) ** 2)
                                             / np.sum(np.abs(g[None, ra] * Xm[:, ra]) ** 2) + 1e-300)
        if r == 0:
            g2 = np.abs(g) ** 2
            aus["rand_db"] = 10 * np.log10(g2.min() / np.median(g2))
    return aus


def miss(rng, traeger, w=0, filt=None, nsym=6000):
    """eine Formung messen: Spektrum am Sendesignal (2,048 MS/s), EVM nach Dezimierer"""
    X = symbole(rng, "64qam", len(traeger), nsym)
    x = zeitsignal(X, traeger, w)
    aus = {"W": w, "cp_rest": CP - w}
    d256 = 0                                                             # Zusatzverzoegerung in 256-kS/s-Werten
    ort = None
    if filt:
        ort, h, de, info = filter_aus(filt, traeger)
        aus.update(info)
        if ort == "G":
            x = ss.oaconvolve(x, h)
            d256 = de
        else:
            assert de % OS == 0
            d256 = de // OS
    y = ss.upfirdn(H_TX, x, up=OS)
    if ort == "F":
        y = ss.oaconvolve(y, h)
    rand = len(H_TX) + 8 * d256 + 64
    f, p = dichte(y[rand:-rand])
    aus.update(spektrum_werte(f, p, traeger))
    z = ss.upfirdn(H_RX, y, down=OS)
    aus.update(evm_werte(z, X, traeger, 16 + d256, nsym))
    return aus


def papr(rng, art, traeger, nsym, dft=False, fdss=False):
    d = symbole(rng, art, len(traeger), nsym)
    X = spreize(d, fdss) if dft else d
    x = zeitsignal(X, traeger, 0)
    y = ss.upfirdn(H_TX, x, up=OS)[len(H_TX) : -len(H_TX)]
    p = np.abs(y) ** 2
    p /= p.mean()
    q = np.quantile(p, [0.999, 0.9999])
    p0 = np.abs(x[SYM:-SYM]) ** 2
    p0 /= p0.mean()
    return {"papr_1e3": 10 * np.log10(q[0]), "papr_1e4": 10 * np.log10(q[1]), "papr_max": 10 * np.log10(p.max()),
            "papr256_1e3": 10 * np.log10(np.quantile(p0, 0.999)), "nsamp": len(p)}


# ------------------------------------------------------------------ Ablauf
SPALTEN = ["teil", "name", "traeger", "ntr", "form", "W", "f_ort", "taps", "len256", "e999", "T_khz", "fp_khz",
           "fc_khz", "h100_db", "hrand_db", "cp_rest", "d100", "d120", "d150", "d240", "d450", "oob_db", "oob_pct", "res100", "res_stufe",
           "res_lin", "f_eng", "evm0", "evm1", "evm2", "evm1_rand", "rand_db", "r96o_tx", "r96u_tx", "r128o_tx", "r128u_tx", "r96o_rx",
           "r96u_rx", "r128o_rx", "r128u_rx", "art", "papr_1e3", "papr_1e4", "papr_max", "papr256_1e3", "nsamp",
           "nsym"]


def zeile(d):
    aus = []
    for s in SPALTEN:
        v = d.get(s, "NA")
        if isinstance(v, (float, np.floating)):
            v = f"{v:.3f}"
        aus.append(str(v))
    return "\t".join(aus)


def messen(schnell=False):
    nsym = 600 if schnell else 10000
    nsym_papr = 1500 if schnell else 15000
    rng = np.random.default_rng(20261126)
    zeilen = []
    t0 = time.time()

    def lauf(teil, name, traeger, tr_text, form, **kw):
        d = miss(rng, traeger, nsym=nsym, **kw)
        d.update(teil=teil, name=name, traeger=tr_text, ntr=len(traeger), form=form, nsym=nsym)
        zeilen.append(d)
        print(f"[{time.time() - t0:6.1f} s] {teil} {name:22s} d100 {d['d100']:7.2f} d120 {d['d120']:7.2f} "
              f"d150 {d['d150']:7.2f} d240 {d['d240']:7.2f} d450 {d['d450']:7.2f} oob {d['oob_db']:7.2f} "
              f"res {d['res_stufe']:6.2f}/{d['res_lin']:6.2f} evm {d['evm0']:7.2f} {d['evm1']:7.2f} {d['evm2']:7.2f} "
              f"rand {d['rand_db']:6.2f}", flush=True)

    ist = traeger_ist()
    # Teil 1 und 2: Ist-Traeger, Fensterung
    for w in (0, 1, 2, 3, 4):
        lauf(1 if w == 0 else 2, f"ist_W{w}", ist, "-20..+19", "keine" if w == 0 else f"W{w}", w=w)
    # Teil 3: zusaetzlicher Tiefpass nach dem Ratenwandler (F) und zum Vergleich davor bei 256 kS/s (G)
    for spez in ("F65", "F129", "F257", "G17", "G33"):
        lauf(3, f"ist_{spez}", ist, "-20..+19", spez, filt=spez)
    # Teil 4: Traegerzahl
    filter4 = ("F65", "F129", "F257", "F129c", "F257c", "G17", "G33", "G33c")
    kombi4 = ("F129", "F257", "F257c", "G17", "G33", "G33c")
    for n in (20, 22, 23, 24):
        tr = traeger_sym(n)
        txt = f"+-1..+-{n}"
        for w in (0, 1, 2, 3, 4):
            lauf(4, f"N{n}_W{w}", tr, txt, "keine" if w == 0 else f"W{w}", w=w)
        for spez in filter4:
            lauf(4, f"N{n}_{spez}", tr, txt, spez, filt=spez)
        for w in (1, 2):
            for spez in kombi4:
                lauf(4, f"N{n}_W{w}{spez}", tr, txt, f"W{w}+{spez}", w=w, filt=spez)
    # Teil 5: Leistungsspitzen
    sym20 = traeger_sym(20)
    faelle = [("ofdm_qpsk", "qpsk", ist, "-20..+19", False, False),
              ("ofdm_64qam", "64qam", ist, "-20..+19", False, False),
              ("dfts_qpsk", "qpsk", ist, "-20..+19", True, False),
              ("dfts_16qam", "16qam", ist, "-20..+19", True, False),
              ("dfts_pi2bpsk", "pi2bpsk", ist, "-20..+19", True, False),
              ("dfts_pi2bpsk_fdss", "pi2bpsk", ist, "-20..+19", True, True),
              ("dfts_qpsk_fdss", "qpsk", ist, "-20..+19", True, True),
              ("dfts_qpsk_dcfrei", "qpsk", sym20, "+-1..+-20", True, False),
              ("dfts_pi2bpsk_fdss_dcfrei", "pi2bpsk", sym20, "+-1..+-20", True, True)]
    for name, art, tr, txt, dft, fdss in faelle:
        d = papr(rng, art, tr, nsym_papr, dft, fdss)
        d.update(teil=5, name=name, traeger=txt, ntr=len(tr), art=art, nsym=nsym_papr,
                 form=("DFT" if dft else "OFDM") + ("+FDSS" if fdss else ""))
        zeilen.append(d)
        print(f"[{time.time() - t0:6.1f} s] 5 {name:26s} PAPR 0,1 % {d['papr_1e3']:6.2f} dB  0,01 % {d['papr_1e4']:6.2f}"
              f"  max {d['papr_max']:6.2f}  (256 kS/s 0,1 %: {d['papr256_1e3']:6.2f})", flush=True)
    ziel = TSV if not schnell else os.path.join(ERG, "spektrum_form_schnell.log")   # Kurzlauf: nur Protokoll
    with open(ziel, "w") as fh:
        fh.write("\t".join(SPALTEN) + "\n")
        for d in zeilen:
            fh.write(zeile(d) + "\n")
    print(f"geschrieben: {ziel}  ({time.time() - t0:.1f} s)")


def pruefe():
    """Selbsttest: Gewichte, EVM ohne Filter (muss bei W <= CP - r verschwinden), Parseval der Dichte"""
    rng = np.random.default_rng(1)
    for w in (1, 2, 3, 4):
        wr = fenster(w)
        assert np.allclose(wr + wr[::-1], 1.0)
    tr = traeger_sym(20)
    nsym = 200
    X = symbole(rng, "64qam", len(tr), nsym)
    for w in (0, 1, 2, 3, 4):
        x = zeitsignal(X, tr, w)
        e = evm_werte(x, X, tr, 0, nsym)
        sauber = [r for r in (0, 1, 2) if w <= CP - r]
        for r in sauber:
            assert e[f"evm{r}"] < -200, (w, r, e)
        print(f"ohne Filter W={w}: EVM r=0/1/2 {e['evm0']:.1f} {e['evm1']:.1f} {e['evm2']:.1f} dB "
              f"(sauber erwartet fuer r in {sauber})")
    x = zeitsignal(X, tr, 0)
    y = ss.upfirdn(H_TX, x, up=OS)[200:-200]
    f, p = dichte(y)
    integ = p.sum() * (f[1] - f[0])
    print(f"Parseval: Integral der Dichte {integ:.4f}, mittlere Leistung {np.mean(np.abs(y) ** 2):.4f}")
    assert abs(integ / np.mean(np.abs(y) ** 2) - 1) < 0.02
    g = fdss_gewicht(40)
    print(f"FDSS-Gewicht Rand/Mitte: {g[0]:.2f} / {g[20]:.2f}")
    # FDSS im Frequenzbereich = zyklische Faltung mit [0,28 1 0,28] im Symbolbereich
    d = symbole(rng, "pi2bpsk", 40, 3)
    dz = d + 0.28 * (np.roll(d, 1, axis=1) + np.roll(d, -1, axis=1))
    assert np.allclose(spreize(d, fdss=True), spreize(dz, fdss=False))
    # Filter bei 256 kS/s und bei 2,048 MS/s: gleiche Uebergangsbreite
    for a, b in (("G33", "F257"), ("G17", "F129")):
        ia, ib = filter_aus(a, traeger_ist())[3], filter_aus(b, traeger_ist())[3]
        print(f"{a}: T {ia['T_khz']:.2f} kHz fc {ia['fc_khz']:.2f} kHz | {b}: T {ib['T_khz']:.2f} kHz "
              f"fc {ib['fc_khz']:.2f} kHz")
    print("Selbsttest bestanden")


# ------------------------------------------------------------------ Bericht
def lies_tsv(pfad=TSV):
    zeilen = []
    with open(pfad) as fh:
        kopf = fh.readline().rstrip("\n").split("\t")
        for z in fh:
            werte = z.rstrip("\n").split("\t")
            d = {}
            for k, v in zip(kopf, werte):
                try:
                    d[k] = float(v)
                except ValueError:
                    d[k] = v
            zeilen.append(d)
    return zeilen


def verlust(evm_db, snr_db):
    """SNR-Verlust, wenn der Formungsfehler wie zusaetzliches Rauschen wirkt (Naeherung)"""
    return 10 * np.log10(1 + 10 ** ((snr_db + evm_db) / 10))


GRENZE_EVM = -35.0      # Formungsfehler in der schlechtesten Fensterlage r = 0 ... 2
GRENZE_RAND = -1.0      # Randtraeger hoechstens 1 dB abgesenkt
GRENZE_W = 2            # Schutzzeit-Rest mindestens 2 von 4 Abtastwerten
ABSTAND = 1.0           # dB ueber der Ist-Reserve, ab dem eine Traegerzahl nicht mehr als Grenzfall gilt


def fz(x, n=1):
    return f"{x:.{n}f}".replace(".", ",").replace("-", "−")


def hat_filter(d):
    return d.get("taps") not in ("NA", None)


def kosten(d):
    """Multiplikationen je Sekunde und Komponente fuer das Zusatzfilter"""
    if not hat_filter(d):
        return 0.0
    return d["taps"] * (FS0 if d["f_ort"] == "256k" else FS1)


def evm_max(d):
    return max(d["evm0"], d["evm1"], d["evm2"])


def zulaessig(d):
    return evm_max(d) <= GRENZE_EVM and d["rand_db"] >= GRENZE_RAND and d["W"] <= GRENZE_W


def form_text(d):
    s = d["form"]
    return s.replace("keine", "ohne")


def bericht(pfad=TSV):
    z = lies_tsv(pfad)
    by = {d["name"]: d for d in z}
    ist = by["ist_W0"]
    soll = ist["res_stufe"]
    nsym = int(ist["nsym"])
    npapr = int([d for d in z if d["teil"] == 5][0]["nsym"])
    L = []
    a = L.append

    def spek_kopf(extra=""):
        a(f"  {'Formung':<10}{extra}{'CP-Rest':>8} {'100':>7} {'120':>7} {'150':>7} {'240':>7} {'450 kHz':>8}"
          f" {'>±100':>7} {'Res. st./lin.':>14} {'EVM r=0 / 1 / 2':>20} {'Rand':>6} {'Verl.':>6}")

    def spek_zeile(d, extra=""):
        evm = " / ".join(f"{fz(d[f'evm{r}']):>5}" for r in (0, 1, 2))
        v = verlust(evm_max(d), SNR_256QAM34)
        a(f"  {form_text(d):<10}{extra}{int(d['cp_rest']):>8} " + " ".join(f"{fz(d[k]):>7}" for k in
          ("d100", "d120", "d150", "d240")) + f" {fz(d['d450']):>8} {fz(d['oob_db']):>7}"
          f" {fz(d['res_stufe']):>6} / {fz(d['res_lin']):<5} {evm:>20} {fz(d['evm1_rand']):>6} {fz(v, 2):>6}")

    # ---------------------------------------------------------- Auswahl Teil 4
    teil4 = {}
    for n in (20, 22, 23, 24):
        rows = [d for d in z if d["teil"] == 4 and int(d["ntr"]) == 2 * n]
        zul = [d for d in rows if zulaessig(d)]

        def beste(lst):
            return max(lst, key=lambda d: d["res_stufe"]) if lst else None

        reicht = [d for d in zul if d["res_stufe"] >= soll + ABSTAND]
        teil4[n] = dict(
            ohne=by[f"N{n}_W0"],
            fenster=beste([d for d in zul if not hat_filter(d) and d["W"] > 0]),
            filter=beste([d for d in zul if hat_filter(d) and d["W"] == 0]),
            kombi=beste([d for d in zul if hat_filter(d) and d["W"] > 0]),
            beste=beste(zul),
            guenstig=min(reicht, key=lambda d: (kosten(d), d["W"])) if reicht else None,
            ohne_grenze=beste(rows))
    ok = [n for n in teil4 if teil4[n]["beste"] and teil4[n]["beste"]["res_stufe"] >= soll + ABSTAND]
    grenz = [n for n in teil4 if teil4[n]["beste"] and soll - ABSTAND <= teil4[n]["beste"]["res_stufe"] < soll + ABSTAND]
    nmax = max(ok)
    emp = by[f"N{nmax}_W1G33"]                                          # Empfehlung: W = 1 + G33
    assert zulaessig(emp) and emp["res_stufe"] >= soll + ABSTAND
    bestn = teil4[nmax]["beste"]
    zellen_neu = 13 * (2 * nmax - 4)
    gewinn_pilot = 100 * ((2 * nmax - 4) / 36 - 1)
    gewinn_prop = 100 * (2 * nmax / 40 - 1)

    p5 = {d["name"]: d for d in z if d["teil"] == 5}
    ofdm64 = p5["ofdm_64qam"]["papr_1e3"]

    # ---------------------------------------------------------- Text
    a("HNAP-NG – Spektrumsformung des OFDM-Signals (Simulation)")
    a("=" * 60)
    a("Erzeugt von ng/sim/spektrum_form.py („messen“ → ergebnis/spektrum_form.tsv, „bericht“ → diese Datei);")
    a("Laufprotokoll ergebnis/spektrum_form_lauf.log. Alle Zahlen ohne Quellenangabe stammen aus der TSV.")
    a(f"{nsym} OFDM-Symbole je Formung (64QAM-Zufallsdaten auf allen Trägern, ohne Piloten); "
      f"Leistungsspitzen {npapr} Symbole je Fall.")
    a("")
    a("KURZFASSUNG")
    a(f"- Ist (40 Träger −20…+19, ohne Fenster): {fz(ist['d100'])} dB bei 100 kHz, Reserve zur Maske "
      f"{fz(soll)} dB; {fz(ist['oob_pct'], 2)} % der Leistung liegen außerhalb ±100 kHz.")
    w1, w2 = by["ist_W1"], by["ist_W2"]
    a(f"- Fensterung senkt die Dichte bei 100 kHz nur um {fz(ist['d100'] - w1['d100'])} dB (W = 1) bis "
      f"{fz(ist['d100'] - by['ist_W4']['d100'])} dB (W = 4), bei 120 kHz um {fz(ist['d120'] - w1['d120'])} bis "
      f"{fz(ist['d120'] - by['ist_W4']['d120'])} dB. W = 1 und 2 erzeugen bei r ≤ 2 keinen Fehler, kürzen aber die "
      "nutzbare Schutzzeit auf 3 bzw. 2 Abtastwerte; W = 3 und 4 verderben das um 2 Abtastwerte vorgezogene Fenster.")
    f257, g33 = by["ist_F257"], by["ist_G33"]
    a(f"- Ein Tiefpass ist das wirksame Mittel: 257 Abgriffe bei 2,048 MS/s ({fz(f257['d100'])} dB bei 100 kHz) "
      f"kosten einen festen Fehler von EVM {fz(evm_max(f257))} dB, unabhängig von der Fensterlage. Derselbe "
      f"Tiefpass bei 256 kS/s vor dem Ratenwandler (33 Abgriffe) liefert dasselbe ({fz(g33['d100'])} dB, "
      f"EVM {fz(evm_max(g33))} dB) mit rund 1/62 der Multiplikationen.")
    a(f"- Trägerzahl: N = {nmax} ({2 * nmax} Träger) ist die größte Zahl, die mit vertretbarem Aufwand mehr "
      f"Reserve als heute behält: W1+G33 → {fz(emp['res_stufe'])} dB Reserve (heute {fz(soll)} dB), "
      f"EVM {fz(evm_max(emp))} dB"
      + (f" (beste zulässige: {form_text(bestn)}, {fz(bestn['res_stufe'])} dB). " if bestn is not emp else ". ") + (f"N = {', '.join(str(n) for n in grenz)}: Grenzfall, bestenfalls gleichauf mit heute "
                                          f"({fz(teil4[max(grenz)]['beste']['res_stufe'])} dB). "
                                         if grenz else "")
      + f"N = 24 hält die Maske nur knapp ({fz(teil4[24]['beste']['res_stufe'] if teil4[24]['beste'] else teil4[24]['ohne']['res_stufe'])} dB) – nicht vertretbar.")
    a(f"- Gewinn: {2 * nmax} statt 40 Träger = +{fz(gewinn_prop)} % Träger, +{fz(gewinn_pilot)} % Datenzellen bei "
      "gleicher Pilotzahl (Rechnung unten).")
    a(f"- Leistungsspitzen (0,1 % der Zeit): OFDM {fz(p5['ofdm_qpsk']['papr_1e3'])} dB (QPSK) / {fz(ofdm64)} dB "
      f"(64QAM); DFT-gespreizt {fz(p5['dfts_qpsk']['papr_1e3'])} dB (QPSK) / {fz(p5['dfts_16qam']['papr_1e3'])} dB "
      f"(16QAM); π/2-BPSK {fz(p5['dfts_pi2bpsk']['papr_1e3'])} dB, mit Formung [0,28 1 0,28] "
      f"{fz(p5['dfts_pi2bpsk_fdss']['papr_1e3'])} dB. Mit freier Bandmitte geht der Vorteil großteils verloren "
      f"(π/2-BPSK mit Formung {fz(p5['dfts_pi2bpsk_fdss_dcfrei']['papr_1e3'])} dB).")
    a("")
    a("KETTE, BEZUG, MASKE")
    a("- Sendekette wie im FPGA: OFDM bei 256 kS/s (FFT 64, CP 4), Ratenwandler ×8 mit den 129 Koeffizienten aus")
    a("  fpga/rtl/rom/fir129.hex (gerechnet: −0,18 dB bei 100 kHz, −6,02 dB bei 128 kHz, −42,1 dB bei 160 kHz; deckt")
    a("  sich mit fpga/docs/05_mac_plattform_runtime.md:436). Empfangsseite für die EVM: derselbe FIR als Dezimierer ÷8.")
    a("  Der AD936x-FIR (HNAP4PlutoSDR/AD9361_256kSPS.ftr) ist bis 450 kHz auf ±1 dB flach (gerechnet) und fehlt.")
    a("  Nicht nachgebildet: DAC, Mischer, analoge Filter, Endstufe.")
    a("- Leistungsdichte nach Welch bei 2,048 MS/s (Hann, 4096 Punkte: 500 Hz Raster, Rauschbandbreite 750 Hz), über")
    a("  ±500 Hz geglättet; angegeben ist jeweils die ungünstigere Seite (±f).")
    a("- Maske (fpga/docs/10_hnap_manual.md:80; Thesis fpga/docs/sources_10_manual/pdf/thesis_p.txt:806-829, SM.1541")
    a("  Annex 9, Normalfall, P = 15 W): −10 dB ab 100 kHz, −43 dBc ab 240 kHz, −50 dBc ab 450 kHz.")
    a("- Bezug der dB-Werte: Leistungsdichte relativ zur mittleren Dichte im belegten Band (|f| ≤ Randträger − 16 kHz),")
    a("  beide in derselben Auflösebandbreite. Die Thesis nennt keine Bezugsbandbreite; ihre Maskenachse heißt „Power")
    a("  (dB) relative to the mean power“ (thesis_p.txt:809). Dichte zu Dichte ist die strengere Lesart: gegenüber")
    a("  „Leistung in Bezugsbandbreite B relativ zur Gesamtleistung“ um 10·lg(160 kHz / B) strenger (B = 4 kHz: 16 dB).")
    a("- „Res. st.“ = kleinster Abstand zur Maske über alle |f| ≥ 100 kHz, Stufen wie oben; „lin.“ = strengere")
    spk = [d for d in z if d["teil"] in (1, 2, 3, 4)]
    nah = [d for d in spk if d["f_eng"] <= 110]
    anders = [d for d in spk if d["f_eng"] > 110]
    a("  Lesart mit Geraden zwischen 100 kHz/−10 dB, 240 kHz/−43 dB, 450 kHz/−50 dB.")
    a(f"  Die engste Stelle liegt in {len(nah)} von {len(spk)} Fällen bei 100…110 kHz (Seitenkeulen knapp über 100 kHz"
      f" können um bis zu {fz(max(d['res100'] - d['res_stufe'] for d in nah))} dB über dem Wert bei 100 kHz liegen).")
    if anders:
        orte = ", ".join(f"{d['form']} {fz(d['f_eng'], 0)} kHz" for d in anders)
        a(f"  In den übrigen {len(anders)} (steile Filter) liegt sie an Spiegelresten des Ratenwandlers ({orte});")
        a(f"  dort ist die Reserve ≥ {fz(min(d['res_stufe'] for d in anders))} dB.")
    a("- EVM: idealer Empfänger (Zeitlage exakt, je Träger die beste komplexe Verstärkung über alle Symbole), FFT-Fenster")
    a("  am Ende der Schutzzeit (r = 0) oder r = 1, 2 Abtastwerte vorgezogen (schlitz.py arbeitet mit r = 2).")
    a(f"  „Verl.“ = SNR-Verlust an der Schwelle 256QAM 3/4 ({fz(SNR_256QAM34, 2)} dB, ergebnis/schlitz.txt:4), wenn der")
    a("  Fehler der schlechtesten Fensterlage wie Rauschen wirkt (Näherung): 10·lg(1 + SNR·EVM).")
    a("")
    a("ABGLEICH MIT DEM GERÄT (Ist-Signal)")
    a(f"  8-kHz-Bins relativ zum Band, oben / unten:  96 kHz  Sender {fz(ist['r96o_tx'])} / {fz(ist['r96u_tx'])} dB,"
      f" nach Dezimierer {fz(ist['r96o_rx'])} / {fz(ist['r96u_rx'])} dB")
    a(f"                                           128 kHz  Sender {fz(ist['r128o_tx'])} / {fz(ist['r128u_tx'])} dB,"
      f" nach Dezimierer {fz(ist['r128o_rx'])} / {fz(ist['r128u_rx'])} dB")
    d96 = [-17.0 - ist[k] for k in ("r96o_rx", "r96u_rx")]
    a("  Gerät (Empfängerseite, laut Aufgabe): −17 dBc bei 96 kHz, −30 dBc bei 128 kHz. Die Rechnung liegt bei 96 kHz")
    a(f"  {fz(min(d96))} … {fz(max(d96))} dB unter dem Gerät, bei 128 kHz zwischen Sender und Sender+Dezimierer.")
    a(f"  Thesis ohne Endstufe gemessen: −16 dB bei 100 kHz, −58 dB bei 240 kHz (thesis_p.txt:2359-2361); Rechnung "
      f"{fz(ist['d100'])} / {fz(ist['d240'])} dB.")
    a("  Bei 240 kHz begrenzt am Gerät die analoge Kette, nicht die Formung; bindend für die Formung ist 100 kHz.")
    a("")
    a("1+2 IST-ZUSTAND UND FENSTERUNG (Träger −20…+19, Dichte in dB relativ zum Band, ungünstigere Seite)")
    a("  W = Flankenlänge in Abtastwerten bei 256 kS/s (angehobener Kosinus, Überlappung mit dem Nachbarsymbol,")
    a("  Symbolabstand 68). Die Flanke liegt in der Schutzzeit: CP-Rest = 4 − W Abtastwerte (je 3,9 µs).")
    a("  „>±100“ = Leistungsanteil außerhalb ±100 kHz in dB; „Rand“ = EVM der je zwei äußersten Träger beider Seiten, r = 1.")
    spek_kopf()
    for w in range(5):
        spek_zeile(by[f"ist_W{w}"])
    a(f"  Ohne Filter ist das Fenster bei W ≤ 4 − r fehlerfrei (Selbsttest „pruefe“); die EVM um −{fz(-ist['evm1'], 0)}"
      " dB stammt vom Ratenwandler")
    a("  (Sende- und Empfangs-FIR schneiden die Seitenbänder ab etwa 110 kHz ab: je −1,0 dB bei 110 kHz, −3,0 dB bei")
    a("  120 kHz, gerechnet). Fensterung senkt diesen Boden sogar, weil weniger abzuschneiden ist.")
    a("")
    a("3 ZUSÄTZLICHER SENDETIEFPASS (Träger −20…+19, Kaiser, 40 dB Sperrdämpfung, Durchlassrand = Randträger + 2 kHz)")
    a("  F = nach dem Ratenwandler bei 2,048 MS/s, G = davor bei 256 kS/s. Länge = Abgriffe in 256-kS/s-Abtastwerten;")
    a("  99,9 % = Spanne mit 99,9 % der Energie; T = Übergangsbreite (Kaiser-Formel); H(100) = Dämpfung bei 100 kHz.")
    a(f"  {'Filter':<7} {'Abgriffe':>8} {'Länge':>6} {'99,9 %':>7} {'T kHz':>6} {'fc kHz':>7} {'H(100)':>7} "
      f"{'Mult./s':>8}")
    for s in ("F65", "F129", "F257", "G17", "G33"):
        d = by[f"ist_{s}"]
        a(f"  {s:<7} {int(d['taps']):>8} {fz(d['len256'], 0):>6} {fz(d['e999']):>7} {fz(d['T_khz']):>6} "
          f"{fz(d['fc_khz']):>7} {fz(d['h100_db']):>7} {fz(kosten(d) / 1e6):>6} M")
    spek_kopf()
    for s in ("F65", "F129", "F257", "G17", "G33"):
        spek_zeile(by[f"ist_{s}"])
    a("  Befund: Die Länge der Impulsantwort frisst die Schutzzeit nicht – das Filter ist über den belegten Trägern")
    a("  flach und linearphasig. Es kostet einen festen Fehler (EVM über r = 0…2 fast gleich), der mit der Steilheit")
    a("  wächst: er stammt aus den abgeschnittenen Seitenbändern der Symbolübergänge und trifft vor allem die Randträger.")
    a("  Für die Mehrwegereserve gilt weiter: W + Verzögerung + Vorzug r ≤ 4 Abtastwerte.")
    a("")
    a("4 TRÄGERZAHL (Träger −N…−1, +1…+N, Bandmitte frei; Filter mit Durchlassrand am jeweiligen Randträger,")
    a("  Endung c = −6 dB genau bei 100 kHz, dafür sinken die Randträger)")
    a(f"  Zulässig (Kosten): EVM in der schlechtesten Lage r = 0…2 ≤ {fz(GRENZE_EVM, 0)} dB "
      f"(Verlust ≤ {fz(verlust(GRENZE_EVM, SNR_256QAM34), 2)} dB bei 256QAM 3/4),")
    a(f"  Randträger höchstens {fz(-GRENZE_RAND, 0)} dB abgesenkt, W ≤ {GRENZE_W} (CP-Rest ≥ 2).")
    a(f"  Vertretbar: Reserve ≥ heutige Reserve in derselben Rechnung ({fz(soll)} dB) + {fz(ABSTAND, 0)} dB. Begründung: "
      "das heutige Signal hatte am Gerät")
    a("  ohne Endstufe nur 6 dB Reserve (thesis_p.txt:2359-2364), die Endstufe wurde nie geprüft (10_hnap_manual.md:382);")
    a("  das neue Signal soll also nicht schlechter sein als das alte. Die 1 dB Abstand verhindern, dass ein Gleichstand")
    a("  innerhalb der Modellgenauigkeit als Gewinn zählt (Streuung der Welch-Schätzung je Wert grob 0,1 dB: rund")
    a("  2600 Abschnitte je Fall, Schätzung).")
    a("  „EVM Rand“ = je zwei äußerste Träger beider Seiten (r = 1); „Randtr.“ = Pegel des äußersten Trägers.")
    a(f"  {'N':>3} {'Träger':>6}  {'Auswahl':<15} {'Formung':<10} {'d100':>6} {'Reserve':>8} {'EVM max':>8} "
      f"{'EVM Rand':>9} {'Randtr.':>8}")
    for n in (20, 22, 23, 24):
        t = teil4[n]
        for titel, d in (("ohne Formung", t["ohne"]), ("bestes Fenster", t["fenster"]),
                         ("bester Filter", t["filter"]), ("beste Kombi.", t["kombi"]),
                         ("ohne Kostengr.", t["ohne_grenze"])):
            if d is None:
                a(f"  {n:>3} {2 * n:>6}  {titel:<15} (keine zulässige)")
                continue
            a(f"  {n:>3} {2 * n:>6}  {titel:<15} {form_text(d):<10} {fz(d['d100']):>6} {fz(d['res_stufe']):>8} "
              f"{fz(evm_max(d)):>8} {fz(d['evm1_rand']):>9} {fz(d['rand_db'], 2):>8}")
        b = t["beste"]
        if n in ok:
            u = f"vertretbar (beste zulässige: {form_text(b)}, {fz(b['res_stufe'])} dB)"
        elif n in grenz:
            u = (f"Grenzfall ({form_text(b)}: {fz(b['res_stufe'])} dB, gleichauf mit heute {fz(soll)} dB "
                 f"innerhalb ±{fz(ABSTAND, 0)} dB)")
        else:
            u = f"nicht vertretbar (beste zulässige {fz(b['res_stufe']) if b else '–'} dB < {fz(soll)} dB)"
        g = t["guenstig"]
        a(f"      → N = {n}: {u}" + (f"; günstigste ausreichende: {form_text(g)} ({fz(g['res_stufe'])} dB)" if g else ""))
    a("  „ohne Kostengr.“ = größte Reserve ohne Rücksicht auf die Kostengrenzen (zeigt, was N = 24 kosten würde).")
    a(f"  Datenzellen (Rechnung): Schlitz-Entwurf 1 (schlitz.py) hat 13 Datensymbole × (Träger − 4 Piloten);")
    a(f"  40 Träger → 13 × 36 = 468, {2 * nmax} Träger → 13 × {2 * nmax - 4} = {zellen_neu}: +{fz(gewinn_pilot)} %. "
      f"Heutiges HNAP: 504 Zellen je Schlitz bei 36 Datenträgern")
    a(f"  → {int(round(504 * (2 * nmax - 4) / 36))} (+{fz(gewinn_pilot)} %). Rein nach Trägerzahl: +{fz(gewinn_prop)} %.")
    a("")
    a("5 LEISTUNGSSPITZEN (Spitze zu Mittelwert, am Signal bei 2,048 MS/s nach dem Ratenwandler)")
    a("  DFT-Spreizung: M = 40 Symbole je OFDM-Symbol per DFT auf die Träger (Bin −M/2…M/2−1 aufsteigend);")
    a("  Formung [0,28 1 0,28] = Gewicht 1 + 0,56·cos(2πk/M), Rand 0,44, Mitte 1,56 (Selbsttest: gleich der zyklischen")
    a("  Faltung im Symbolbereich).")
    a(f"  {'Signal':<34} {'Träger':<10} {'0,1 %':>6} {'0,01 %':>7} {'Max.':>6} {'256 kS/s':>9} {'Δ zu OFDM 64QAM':>16}")
    namen = [("ofdm_qpsk", "OFDM QPSK"), ("ofdm_64qam", "OFDM 64QAM"), ("dfts_qpsk", "DFT-gespreizt QPSK"),
             ("dfts_16qam", "DFT-gespreizt 16QAM"), ("dfts_qpsk_fdss", "DFT-gespreizt QPSK + Formung"),
             ("dfts_pi2bpsk", "π/2-BPSK DFT-gespreizt"), ("dfts_pi2bpsk_fdss", "π/2-BPSK + Formung"),
             ("dfts_qpsk_dcfrei", "DFT-gespreizt QPSK, Mitte frei"),
             ("dfts_pi2bpsk_fdss_dcfrei", "π/2-BPSK + Formung, Mitte frei")]
    for k, t in namen:
        d = p5[k]
        a(f"  {t:<34} {d['traeger'].replace('+-', '±').replace('-', '−').replace('..', '…'):<10} {fz(d['papr_1e3']):>6} {fz(d['papr_1e4']):>7} "
          f"{fz(d['papr_max']):>6} {fz(d['papr256_1e3']):>9} {fz(ofdm64 - d['papr_1e3']):>16}")
    a("  „Δ“ = so viel mehr mittlere Leistung erlaubt dieselbe Endstufe, wenn sie auf die 0,1-%-Spitze ausgelegt ist")
    a("  (Rechnung, keine Endstufenmessung). Thesis: „PAPR ∼ 10“ verlange für 15 W eine 150-W-Endstufe")
    a("  (thesis_p.txt:2749-2750). Die freie Bandmitte zerstört die Eintrageigenschaft; Abhilfe ohne Rechnung hier:")
    a("  Bandmitte im Eintrageträger-Betrieb belegen oder alle Träger um einen halben Abstand (2 kHz) verschieben –")
    a("  eine Frequenzverschiebung ändert die Hüllkurve nicht.")
    a("")
    a("EMPFEHLUNG")
    a(f"- Formung: Fenster W = 1 (CP-Rest 3) plus Tiefpass vor dem Ratenwandler bei 256 kS/s, 33 Abgriffe, Kaiser 40 dB,")
    a(f"  Durchlassrand Randträger + 2 kHz (G33). Für N = {nmax}: {fz(by[f'N{nmax}_W1G33']['d100'])} dB bei 100 kHz, "
      f"Reserve {fz(by[f'N{nmax}_W1G33']['res_stufe'])} dB, EVM {fz(evm_max(by[f'N{nmax}_W1G33']))} dB "
      f"(Verlust {fz(verlust(evm_max(by[f'N{nmax}_W1G33']), SNR_256QAM34), 2)} dB bei 256QAM 3/4), Randträger "
      f"{fz(by[f'N{nmax}_W1G33']['rand_db'], 2)} dB.")
    a(f"  Der Fehler sitzt vor allem auf den Randträgern (EVM {fz(emp['evm1_rand'])} dB, dort "
      f"{fz(verlust(emp['evm1_rand'], SNR_256QAM34), 2)} dB Verlust bei 256QAM 3/4; über den Schlitz gemittelt s. o.).")
    a(f"  Aufwand: {fz(kosten(by[f'N{nmax}_W1G33']) / 1e6)} M Multiplikationen/s je Komponente (F257 nach dem "
      f"Ratenwandler: {fz(kosten(by[f'N{nmax}_F257']) / 1e6)} M) bei gleicher Wirkung; Ratenwandler bleibt unverändert.")
    w2g = by[f"N{nmax}_W2G33"]
    a(f"  W = 2 statt 1 ändert die Reserve um {fz(w2g['res_stufe'] - emp['res_stufe'])} dB, kostet aber einen weiteren "
      f"Schutzzeit-Abtastwert; ohne Fenster (G33 allein) steigt der Fehler auf {fz(evm_max(by[f'N{nmax}_G33']))} dB.")
    a(f"- Trägerzahl: N = {nmax}, also {2 * nmax} Träger (−{nmax}…−1, +1…+{nmax}), "
      f"+{fz(gewinn_pilot)} % Datenzellen, mit mehr Reserve als heute.")
    if grenz:
        gb = teil4[max(grenz)]["beste"]
        a(f"  N = {max(grenz)} kommt bestenfalls auf die heutige Reserve ({form_text(gb)}: {fz(gb['res_stufe'])} dB, "
          f"heute {fz(soll)} dB) – erst nach einer Messung mit Endstufe erwägen.")
    a("- Leistungsspitzen: für Abdeckungsbetrieb (Rand der Zelle, Aufwärtsstrecke) eine Eintrageträger-Stufe mit")
    a(f"  π/2-BPSK + Formung vorsehen ({fz(ofdm64 - p5['dfts_pi2bpsk_fdss']['papr_1e3'])} dB mehr mittlere Leistung als "
      f"OFDM 64QAM) bzw. QPSK DFT-gespreizt (+{fz(ofdm64 - p5['dfts_qpsk']['papr_1e3'])} dB) – dann mit belegter")
    a("  Bandmitte oder Halbträgerversatz.")
    a("")
    a("GRENZEN")
    a("- Nur die digitale Kette. Endstufe (Nachbarkanal durch Intermodulation), DAC und analoge Filter fehlen; die")
    a("  Reserve oben ist die Obergrenze dessen, was am Gerät bleibt.")
    a("- Fenster nur bei 256 kS/s (wie es im FPGA vor hnap_rate_tx entstünde); EVM nur im idealen Kanal ohne Mehrweg.")
    a("- Filter nur eine Familie (Kaiser-Fenster, 40 dB); Leistungsspitzen ohne Fenster/Zusatzfilter.")
    open(TXT, "w").write("\n".join(L) + "\n")
    print(f"geschrieben: {TXT}")


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    befehl = sys.argv[1] if len(sys.argv) > 1 else "messen"
    if befehl == "messen":
        messen("--schnell" in sys.argv)
    elif befehl == "pruefe":
        pruefe()
    elif befehl == "bericht":
        bericht(sys.argv[2] if len(sys.argv) > 2 else TSV)
    else:
        raise SystemExit(__doc__)
