#!/usr/bin/env python3
"""ap30_fir.py - Python-FIR der Ratenwandler (AP-30, Sollwertquelle der Testbench).

Unabhaengig vom RTL formuliert: direkte Faltung in Python-Ganzzahlen (beliebige Breite),
der Interpolator als Faltung der mit 7 Nullen aufgefuellten Folge - keine Polyphasen-
zerlegung, kein Akkumulator fester Breite, keine Pipeline.
"""
import os

R = 8
NTAP = 129


def load_coef(path):
    c = []
    with open(path) as f:
        for line in f:
            line = line.split('//')[0].strip()
            if line:
                v = int(line, 16)
                c.append(v - 65536 if v >= 32768 else v)
    if len(c) != NTAP:
        raise SystemExit('fir129.hex: %d Koeffizienten statt %d' % (len(c), NTAP))
    return c


def default_coef():
    here = os.path.dirname(os.path.abspath(__file__))
    return load_coef(os.path.join(here, '..', '..', 'rtl', 'rom', 'fir129.hex'))


def div_rtz(v, s):
    """v / 2^s, zur Null gerundet."""
    q = abs(v) >> s
    return -q if v < 0 else q


def sat16(v):
    if v > 32767:
        return 32767, 1
    if v < -32768:
        return -32768, 1
    return v, 0


def rx_decim(c, x, shifts, phase=7):
    """x: Liste (i, q) s12 bei 2,048 MS/s; shifts: je Eingangswert; Ausgang nach jedem
    Eingangswert n mit n % 8 == phase. Rueckgabe: Liste (i, q, sat)."""
    out = []
    for n in range(len(x)):
        if n % R != phase:
            continue
        vi = vq = 0
        for j in range(NTAP):
            if n - j < 0:
                break
            vi += c[j] * x[n - j][0]
            vq += c[j] * x[n - j][1]
        yi, si = sat16(div_rtz(vi, shifts[n]))
        yq, sq = sat16(div_rtz(vq, shifts[n]))
        out.append((yi, yq, si | sq))
    return out


def tx_interp(c, x, shifts):
    """x: Liste (i, q) s16 bei 256 kS/s; shifts: je Eingangswert. 8 Ausgangswerte je
    Eingangswert. Rueckgabe: Liste (i, q, sat)."""
    u = []
    for (i, q) in x:
        u.append((i, q))
        u.extend([(0, 0)] * (R - 1))
    out = []
    for t in range(len(u)):
        vi = vq = 0
        for j in range(NTAP):
            if t - j < 0:
                break
            vi += c[j] * u[t - j][0]
            vq += c[j] * u[t - j][1]
        s = shifts[t // R]
        yi, si = sat16(div_rtz(vi, s))
        yq, sq = sat16(div_rtz(vq, s))
        out.append((yi, yq, si | sq))
    return out


def loop(c, x, tx_shifts, rx_shifts, phase=7):
    """Schleife x8 -> [15:4] -> /8. rx_shifts je 256-kHz-Wert (gilt fuer seine 8 Werte)."""
    d = tx_interp(c, x, tx_shifts)
    a = [(i >> 4, q >> 4) for (i, q, _) in d]       # DAC nimmt die oberen 12 bit
    sh = [rx_shifts[t // R] for t in range(len(a))]
    return rx_decim(c, a, sh, phase), d
