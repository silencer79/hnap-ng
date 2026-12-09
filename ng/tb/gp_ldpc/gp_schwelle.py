#!/usr/bin/env python3
"""gp_schwelle.py – Nachmessung zweier Schwellen aus ng/sim/ergebnis/ldpc_fest.txt mit eigenen Zufallszahlen:
Blockfehlerrate des Festkommamodells (ldpc_fest.FEST, Abbruch im Lauf) gegen den Gleitkomma-Decoder G0.8
(nrldpc.NRLDPC.dekodiere, alpha 0,8, 20 Durchläufe, ideale Syndromprüfung) an denselben Blöcken, nur rv0, reiner
Rauschkanal. Schwelle = Es/N0 bei 1 % Blockfehlern, linear in log10(BLER) zwischen den einschließenden Punkten
(wie ldpc_fest.txt). Eigener Rauschgenerator (numpy PCG64, Startwert 777000 + …), eigene Prüfung der QPSK-Softwerte.
Aufruf (in der Slice):  python3 gp_schwelle.py STUFE ES1,ES2,... BLOECKE   -> Zeile in log/gp_schwelle.txt
"""
import multiprocessing
import os
import sys
import time

import numpy as np

import gp_gemein as G  # noqa: F401  (Pfade)
import gp_enc
import ldpc_fest as lf
import nrldpc
from qam import QAM

STAPEL = 400


def einheit(arg):
    nr, es, seed = arg
    rng = np.random.default_rng([777000, nr, int(round(es * 100)) + 10000, seed])
    kd = lf.Kode(nr)
    T = gp_enc.tabellen()
    c = nrldpc.NRLDPC(T, kd.k, kd.e, kd.qm)
    q = QAM(kd.qm)
    n0 = 10 ** (-es / 10)
    bits = rng.integers(0, 2, (STAPEL, kd.k), dtype=np.uint8)
    cw = kd.kodiere(bits)
    y = q.moduliere(kd.sende_f(cw, 0))
    y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
    llr = q.demoduliere(y, n0)
    if kd.qm == 2:                                  # eigene Prüfung: QPSK-Max-Log = 2·√2·y/N0
        ref = np.empty_like(llr)
        ref[:, 0::2] = 2 * np.sqrt(2) * y.real / n0
        ref[:, 1::2] = 2 * np.sqrt(2) * y.imag / n0
        assert np.allclose(llr, ref, rtol=1e-4, atol=1e-3)
    d1, _, _ = c.dekodiere(llr, max_it=20, alpha=0.8)
    puf = kd.neuer_puffer(STAPEL, lf.FEST)
    kd.addiere(puf, kd.quantisiere(kd.entschachtle(llr), lf.FEST), 0, lf.FEST)
    d2, its, mk, _ = kd.dekodiere(kd.start(puf, lf.FEST), kd.maske([0]), lf.FEST)
    f1 = (d1 != bits).any(axis=1)
    f2 = (d2 != bits).any(axis=1)
    return es, int(f1.sum()), int(f2.sum()), STAPEL, int((mk & f2).sum())


def schwelle(pkt):
    """pkt: Liste (es, bler) aufsteigend; lineare Interpolation in log10 bei 1 %"""
    for (e1, b1), (e2, b2) in zip(pkt, pkt[1:]):
        if b1 >= 0.01 > b2 and b2 > 0:
            l1, l2 = np.log10(b1), np.log10(b2)
            return e1 + (np.log10(0.01) - l1) / (l2 - l1) * (e2 - e1)
    return float("nan")


def main():
    nr = int(sys.argv[1])
    ess = [float(x) for x in sys.argv[2].split(",")]
    bl = int(sys.argv[3])
    n = max(1, bl // STAPEL)
    t0 = time.time()
    arg = [(nr, es, s) for es in ess for s in range(n)]
    with multiprocessing.Pool(4) as pool:
        erg = pool.map(einheit, arg, chunksize=1)
    tab = {es: [0, 0, 0, 0] for es in ess}
    for es, a, b, m, fm in erg:
        t = tab[es]
        t[0] += a; t[1] += b; t[2] += m; t[3] += fm
    zeilen = []
    for es in ess:
        a, b, m, fm = tab[es]
        zeilen.append("  Es/N0 %6.2f dB: G0.8 %5d / %d = %.4f   Festkomma %5d / %d = %.4f   (Fest: Fehler mit Merker 1: %d)"
                      % (es, a, m, a / m, b, m, b / m, fm))
    s1 = schwelle([(es, tab[es][0] / tab[es][2]) for es in ess])
    s2 = schwelle([(es, tab[es][1] / tab[es][2]) for es in ess])
    kopf = ("Stufe %d (%d Blöcke je Punkt, %.0f s): Schwelle 1 %% G0.8 %.2f dB, Festkomma %.2f dB, Differenz %+.2f dB"
            % (nr, n * STAPEL, time.time() - t0, s1, s2, s2 - s1))
    print(kopf)
    print("\n".join(zeilen))
    os.makedirs(G.LOG, exist_ok=True)
    with open(os.path.join(G.LOG, "gp_schwelle.txt"), "a") as f:
        f.write(kopf + "\n" + "\n".join(zeilen) + "\n")


if __name__ == "__main__":
    main()
