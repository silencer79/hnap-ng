#!/usr/bin/env python3
"""gp_harq_nachmessung.py – unabhängige Nachmessung einzelner HARQ-Kernzahlen (Gegenprüfung zu harq.py).

Unabhängig von harq.py:
  - echte Kodewörter (zufällige Nutzdaten, Kodierer nrldpc.NRLDPC über alle Zeilen, kein verwürfeltes Nullkodewort),
  - eigene Ratenanpassung wörtlich nach TS 38.212 §5.4.2.1 (Ringpuffer d_k = c_(k+2Zc), Ncb = N, k0 nach Tab. 5.4.2.1-2,
    NULL-Füllbits überspringen) und eigener Bitverschachteler §5.4.2.2,
  - Decoder = nrldpc.NRLDPC.dekodiere über ALLE Zeilen des Basisgraphen (nicht gesendete Bits mit Softwert 0;
    keine Zeilenauswahl wie in harq.py),
  - eigene Zufallszahlen (Startwert 20261126 + Punktnummer).
Gemessen wird nur nach der letzten Sendung n; an den gewählten Punkten ist laut harq.tsv R_(n-1) = 1, also ist
"Fehler nach n" dort gleich dem Restfehler R_n.

Zusatz: Verfahren "WdhExakt" addiert exakte (Log-MAP-)Bit-Softwerte statt Max-Log, "WdhSym" mittelt die
Empfangssymbole (Chase ideal). Damit lässt sich trennen, ob der Wdh-Verlust bei QAM von Max-Log oder von der
bitweisen Addition kommt.

Aufruf: gp_harq_nachmessung.py [PROZESSE] [BLOECKE] [nur=NAME,...]
"""
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import nrldpc
from qam import QAM

HIER = os.path.dirname(os.path.abspath(__file__))
BG = {1: os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg1.csv"),
      2: os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg2.csv")}
ZELLEN = 504
STUFEN = {"qpsk12": (2, 1 / 2), "64qam34": (6, 3 / 4), "256qam56": (8, 5 / 6)}
K0F = {1: (0, 17, 33, 56), 2: (0, 13, 25, 43)}
NB = {1: 66, 2: 50}
RVS = {"IR": (0, 2, 3, 1), "Wdh": (0, 0, 0, 0), "WdhExakt": (0, 0, 0, 0), "WdhSym": (0, 0, 0, 0)}

# (Name, Stufe, Verfahren, n Sendungen, Es/N0-Punkte, Vergleichswert des Autors)
AUFTRAEGE = [
    ("A", "256qam56", "IR", 2, (13.25, 13.50), 13.33),
    ("B", "64qam34", "IR", 4, (4.25, 4.50), 4.39),
    ("C", "64qam34", "Wdh", 2, (12.75, 13.00), 12.78),
    ("D", "qpsk12", "IR", 2, (-2.00, -1.75), -1.95),
    ("E", "256qam56", "Wdh", 2, (19.50, 19.75), 19.57),
    ("F", "64qam34", "WdhExakt", 2, (12.75, 13.00), None),
    ("G", "64qam34", "WdhSym", 2, (12.50,), None),
    ("H", "64qam34", "WdhExakt", 4, (10.00, 10.25), 10.27),       # Vergleich: Max-Log-Wdh des Autors
    ("I", "256qam56", "WdhExakt", 4, (16.75, 17.00), 16.95),      # Vergleich: Max-Log-Wdh des Autors
]

_T = None


def tabellen():
    global _T
    if _T is None:
        _T = {b: nrldpc.lade_sionna(BG[b], b) for b in (1, 2)}
    return _T


class Kode:
    def __init__(self, stufe):
        qm, rate = STUFEN[stufe]
        self.qm = qm
        self.e = ZELLEN * qm
        self.k = int(rate * self.e) // 8 * 8
        bg = nrldpc.waehle_bg(self.k, self.k / self.e)
        probe = nrldpc.NRLDPC(tabellen(), self.k, self.e, None, bg)
        zc, kbf = probe.zc, probe.kbf
        M, N, _ = nrldpc.BG_DIM[bg]
        ring = (N - 2) * zc - (kbf * zc - self.k)               # Ringbits ohne Füllbits
        self.voll = nrldpc.NRLDPC(tabellen(), self.k, ring, None, bg)   # alle Spalten / Zeilen
        assert self.voll.n_zeilen == M and self.voll.n_spalten == N and not self.voll.wiederholt
        self.bg, self.zc, self.kbf, self.N = bg, zc, kbf, N
        self.ncb = NB[bg] * zc
        self.null = set(range(self.k, kbf * zc))                # Füllbits als c-Index
        self.auswahl = [self._rm(rv) for rv in range(4)]

    def _rm(self, rv):
        """TS 38.212 §5.4.2.1: k=0; j=0; while k<E: if d[(k0+j) mod Ncb] != NULL: e_k = d[...]; k++; j++"""
        k0 = (K0F[self.bg][rv] * self.ncb // (NB[self.bg] * self.zc)) * self.zc
        aus = []
        j = 0
        while len(aus) < self.e:
            c = (k0 + j) % self.ncb + 2 * self.zc
            if c not in self.null:
                aus.append(c)
            j += 1
        return np.array(aus, dtype=np.intp)

    def verschachtle(self, x):
        """§5.4.2.2: f[i + j*Qm] = e[i*E/Qm + j] für i < Qm, j < E/Qm"""
        E, qm = x.shape[1], self.qm
        f = np.empty_like(x)
        for i in range(qm):
            f[:, i::qm] = x[:, i * (E // qm):(i + 1) * (E // qm)]
        return f

    def entschachtle(self, f):
        E, qm = f.shape[1], self.qm
        x = np.empty_like(f)
        for i in range(qm):
            x[:, i * (E // qm):(i + 1) * (E // qm)] = f[:, i::qm]
        return x


def llr_exakt(q, y, n0):
    """exakte Bit-LLR (log-sum-exp) je Achse, gleiche Bitordnung wie qam.QAM.demoduliere"""
    def achse(v):
        d2 = (v[..., None] - q.pegel) ** 2 / n0
        out = np.empty(v.shape + (q.m,), dtype=np.float64)
        for k in range(q.m):
            a1 = np.where(q.bit[k], -d2, -np.inf)
            a0 = np.where(q.bit[k], -np.inf, -d2)
            out[..., k] = np.logaddexp.reduce(a0, axis=-1) - np.logaddexp.reduce(a1, axis=-1)
        return out
    li, lq = achse(y.real), achse(y.imag)
    out = np.empty(y.shape + (q.qm,), dtype=np.float32)
    out[..., 0::2] = li
    out[..., 1::2] = lq
    return out.reshape(y.shape[:-1] + (-1,))


def punkt(auftrag):
    name, stufe, verf, n, esn0, nr, bloecke = auftrag
    t0 = time.time()
    h = Kode(stufe)
    q = QAM(h.qm)
    assert abs(np.mean(np.abs(q.moduliere(np.random.default_rng(1).integers(0, 2, (1, 8000 * h.qm)))) ** 2) - 1) < 0.05
    n0 = 10 ** (-esn0 / 10)
    rng = np.random.default_rng([20261126, nr])
    B = 200
    fehler = gesamt = 0
    rvs = RVS[verf][:n]
    while gesamt < bloecke:
        daten = rng.integers(0, 2, (B, h.k), dtype=np.uint8)
        cw = h.voll.kodiere(daten)                                  # (B, N*zc)
        puffer = np.zeros((B, h.N * h.zc), dtype=np.float64)
        ysum = None
        for rv in rvs:
            tx = h.verschachtle(cw[:, h.auswahl[rv]])
            s = q.moduliere(tx)
            y = s + np.sqrt(n0 / 2) * (rng.standard_normal(s.shape) + 1j * rng.standard_normal(s.shape))
            if verf == "WdhSym":
                ysum = y if ysum is None else ysum + y
                continue
            llr = llr_exakt(q, y, n0) if verf == "WdhExakt" else q.demoduliere(y, n0)
            llr = h.entschachtle(llr)
            np.add.at(puffer.T, h.auswahl[rv], llr.T)
        if verf == "WdhSym":                                        # Mittelwert: Rauschleistung n0/n
            llr = h.entschachtle(q.demoduliere(ysum / n, n0 / n))
            np.add.at(puffer.T, h.auswahl[0], llr.T)
        dec, _, _ = h.voll.dekodiere(puffer[:, h.voll.sel].astype(np.float32))
        fehler += int((dec != daten).any(axis=1).sum())
        gesamt += B
    return name, stufe, verf, n, esn0, gesamt, fehler, time.time() - t0


def schwelle(p, ziel=1e-2):
    p = [(x, max(f, 0.5) / b) for x, f, b in p]
    for (e0, b0), (e1, b1) in zip(p, p[1:]):
        if b0 >= ziel > b1:
            return e0 + (np.log10(ziel) - np.log10(b0)) / (np.log10(b1) - np.log10(b0)) * (e1 - e0)
    return float("nan")


def main():
    proz = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    bloecke = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    nur = None
    for a in sys.argv[3:]:
        if a.startswith("nur="):
            nur = set(a[4:].split(","))
    assert 1 <= proz <= 4
    jobs, nr = [], 0
    for name, stufe, verf, n, pkte, _ in AUFTRAEGE:
        for x in pkte:
            nr += 1
            if nur is None or name in nur:
                jobs.append((name, stufe, verf, n, x, nr, bloecke))
    print("Gegenprüfung HARQ: %d Punkte, je %d Blöcke, %d Prozesse" % (len(jobs), bloecke, proz), flush=True)
    t0 = time.time()
    erg = {}
    with Pool(proz) as pool:
        for r in pool.imap_unordered(punkt, jobs, chunksize=1):
            name, stufe, verf, n, x, b, f, sek = r
            erg.setdefault(name, []).append((x, f, b))
            print("%s %-9s %-8s n=%d Es/N0 %6.2f dB: %4d/%4d = %.4f  (%.0f s)" % (name, stufe, verf, n, x, f, b, f / b, sek),
                  flush=True)
    print("Schwellen (1 %, linear in log10 interpoliert):")
    for name, stufe, verf, n, pkte, autor in AUFTRAEGE:
        if name not in erg or len(erg[name]) < 2:
            continue
        s = schwelle(sorted(erg[name]))
        print("  %s %-9s %-8s n=%d: eigene Schwelle %6.2f dB, Autor %s" % (
            name, stufe, verf, n, s, "–" if autor is None else "%.2f dB (Differenz %+.2f dB)" % (autor, s - autor)))
    print("fertig nach %.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
