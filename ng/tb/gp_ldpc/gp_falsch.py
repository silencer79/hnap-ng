#!/usr/bin/env python3
"""gp_falsch.py – Blöcke aus gp_schwelle.py, bei denen das Festkommamodell Merker 1 mit falschen Nutzbits meldet:
ist das ein gültiges, aber falsches Kodewort (Syndrom erfüllt, unerkannter Fehler) oder ein Fehler der Abbruchregel?
Prüfung mit eigener Prüfmatrix (gp_enc.Kode, Zeilen der Maske) am Hartvektor des letzten Durchlaufs und Vergleich mit
dem eigenen Kodierer für die dekodierten Nutzbits; dazu dieselben Blöcke im Gleitkomma-Decoder G0.8.
Aufruf (in der Slice): python3 gp_falsch.py STUFE ES1,ES2,... BLOECKE   -> Anhang an log/gp_schwelle.txt
"""
import multiprocessing
import os
import sys

import numpy as np

import gp_gemein as G
import gp_enc
import gp_schwelle as S
import ldpc_fest as lf
import nrldpc
from qam import QAM


def pruefe(arg):
    nr, es, seed = arg
    rng = np.random.default_rng([777000, nr, int(round(es * 100)) + 10000, seed])   # wie gp_schwelle.einheit
    kd = lf.Kode(nr)
    T = gp_enc.tabellen()
    c = nrldpc.NRLDPC(T, kd.k, kd.e, kd.qm)
    q = QAM(kd.qm)
    n0 = 10 ** (-es / 10)
    bits = rng.integers(0, 2, (S.STAPEL, kd.k), dtype=np.uint8)
    cw = kd.kodiere(bits)
    y = q.moduliere(kd.sende_f(cw, 0))
    y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
    llr = q.demoduliere(y, n0)
    d1, _, g1 = c.dekodiere(llr, max_it=20, alpha=0.8)
    puf = kd.neuer_puffer(S.STAPEL, lf.FEST)
    kd.addiere(puf, kd.quantisiere(kd.entschachtle(llr), lf.FEST), 0, lf.FEST)
    L0 = kd.start(puf, lf.FEST)
    maske = kd.maske([0])
    d2, its, mk, _ = kd.dekodiere(L0, maske, lf.FEST)
    f2 = (d2 != bits).any(axis=1)
    f1 = (d1 != bits).any(axis=1)
    aus = {"g08_falsch_mit_syndrom": int((g1 & f1).sum()), "fest": []}
    ke = gp_enc.Kode(T, nr)
    zeilen = [r for r in range(kd.M) if maske[r]]
    for b in np.nonzero(mk & f2)[0]:
        _, its_b, mk_b, zus = kd.dekodiere(L0[b:b + 1], maske, lf.FEST, protokoll=True)
        hart = (zus["app"][-1][0] < 0).astype(np.uint8)          # Spalten 0 … Kbf + r_max
        ncol = len(hart) // kd.zc
        X = hart.reshape(ncol, kd.zc)
        syn = True
        for r in zeilen:
            acc = np.zeros(kd.zc, dtype=np.uint8)
            for col, sh in ke.kanten[r]:
                acc ^= np.roll(X[col], -sh)
            syn &= not acc.any()
        x_dek = ke.kodiere(d2[b])[:len(hart)]
        gleich_kw = bool((x_dek == hart).all())
        nbit = int((d2[b] != bits[b]).sum())
        aus["fest"].append((int(b), int(its_b[0]), syn, gleich_kw, nbit, bool(f1[b]), bool(g1[b])))
    return nr, es, seed, aus


def main():
    nr = int(sys.argv[1])
    ess = [float(x) for x in sys.argv[2].split(",")]
    n = max(1, int(sys.argv[3]) // S.STAPEL)
    arg = [(nr, es, s) for es in ess for s in range(n)]
    with multiprocessing.Pool(4) as pool:
        erg = pool.map(pruefe, arg, chunksize=1)
    zeilen = []
    g08 = 0
    for nr_, es, seed, a in erg:
        g08 += a["g08_falsch_mit_syndrom"]
        for b, its, syn, kw, nbit, ff, fg in a["fest"]:
            zeilen.append("  Stufe %d %.2f dB Stapel %d Block %d: Merker 1 nach %d Durchläufen, %d Nutzbits falsch; "
                          "Syndrom der Maskenzeilen (eigene Prüfmatrix) erfüllt: %s; Hartvektor = Kodewort der "
                          "dekodierten Nutzbits (eigener Kodierer): %s; G0.8 am selben Block: %s"
                          % (nr_, es, seed, b, its, nbit, syn, kw, "falsch" if ff else "richtig"))
    kopf = ("Falsche Kodewörter mit Merker 1, Stufe %d, %s dB, je %d Blöcke: Festkomma %d; G0.8 falsch mit erfülltem "
            "Syndrom: %d" % (nr, ",".join("%.2f" % e for e in ess), n * S.STAPEL, len(zeilen), g08))
    print(kopf)
    print("\n".join(zeilen))
    with open(os.path.join(G.LOG, "gp_schwelle.txt"), "a") as f:
        f.write(kopf + "\n" + "\n".join(zeilen) + "\n")


if __name__ == "__main__":
    main()
