#!/usr/bin/env python3
"""gp_verlust.py – unabhängige Nachmessung zweier Verlustpunkte des Festkommamodells (ohne Vorwissen, ein Weg, reines
Rauschen, Nennpegel; wie ergebnis/schlitz_fest.txt Teil A, aber eigener Ablauf, eigene Startwerte, eigene Auswertung).

Gleitkomma (G): schlitz.Schlitz(n_seite = 22).empfange(r, phase_glatt = −1) → qam.demoduliere / n0z → Skala wie das Modell
(ldpc_fest.SKALA6 × schlitz_fest.SKALA_FAKTOR) → ldpc_fest.FEST.  Festkomma (F): schlitz_fest.strom_aus_gleit(r, 0) →
schlitz_fest.empfange (Satz FEST, Schalter Vorgabe) → schlitz_fest.dekodiere. Gleiche Blöcke, gleiches Rauschen (gepaart).
Blockfehler = Nutzbits ungleich. Schwelle = Es/N0 bei 1 % Blockfehlern, log-linear zwischen den einschließenden Punkten.

  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      python3 ng/tb/gp_schlitz/gp_verlust.py STUFE N ESN0 [ESN0 …]   (4 Prozesse)
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import math
import multiprocessing as mp
import os
import sys
import time

NG = HNAP_ROOT + "/ng"
sys.path.insert(0, os.path.join(NG, "sim"))
sys.dont_write_bytecode = True
import numpy as np                     # noqa: E402

PROZ = 4
BATCH = 50


def teil(args):
    nr, esn0, n, seed = args
    import schlitz_fest as sf
    import schlitz
    import ldpc_fest as lf
    from qam import QAM
    SL = schlitz.Schlitz(n_pilot=4, n_seite=22)
    rng = np.random.default_rng(seed)
    kd = sf.kode(nr)
    q = QAM(kd.qm)
    f = sf.SKALA_FAKTOR[kd.qm]
    parq = lf.FEST if f == 1.0 else lf.Param(skala_faktor=f)
    fg = ff = fb = 0
    for s in range(0, n, BATCH):
        B = min(BATCH, n - s)
        nutz = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        x = SL.sende(q.moduliere(kd.sende_f(kd.kodiere(nutz), 0)))
        r, _ = schlitz.kanal(x, rng, esn0, rueck=2, n_seite=22)
        ent, n0z, _, _, _ = SL.empfange(r, phase_glatt=-1)
        llr = q.demoduliere(ent, 1.0) / np.repeat(n0z, kd.qm, axis=1).astype(np.float32)
        qv = kd.quantisiere(kd.entschachtle(llr), parq)
        puf = kd.neuer_puffer(B, lf.FEST)
        kd.addiere(puf, qv, 0, lf.FEST)
        bg, _, _, _ = kd.dekodiere(kd.start(puf, lf.FEST), kd.maske([0]), lf.FEST)
        sr, si = sf.strom_aus_gleit(r, 0.0)
        Z = sf.empfange(sr, si, schlitz.RAND, kd.qm, sf.Kontext(B))
        bf, _, _ = sf.dekodiere(nr, Z["soft"])
        eg = (bg != nutz).any(1)
        ef = (bf != nutz).any(1)
        fg += int(eg.sum())
        ff += int(ef.sum())
        fb += int((eg & ef).sum())
    return fg, ff, fb


def schwelle(pkte, idx, ziel=0.01):
    """pkte: [(esn0, n, fg, ff, fb)]; idx 2 (G) oder 3 (F) → Es/N0 bei ziel (log-linear), None wenn nicht eingeschlossen"""
    p = sorted(pkte)
    for a, b in zip(p, p[1:]):
        pa, pb = a[idx] / a[1], b[idx] / b[1]
        if pa >= ziel >= pb and pa > 0 and pb > 0:
            return a[0] + (b[0] - a[0]) * (math.log10(pa) - math.log10(ziel)) / (math.log10(pa) - math.log10(pb))
    return None


def main():
    nr, n = int(sys.argv[1]), int(sys.argv[2])
    punkte = [float(v) for v in sys.argv[3:]]
    erg = []
    with mp.Pool(PROZ) as pool:
        for esn0 in punkte:
            t0 = time.time()
            arg = [(nr, esn0, n // PROZ, [4711, nr, k, int(round(esn0 * 100)) + 100000]) for k in range(PROZ)]
            res = pool.map(teil, arg)
            fg, ff, fb = (sum(r[i] for r in res) for i in range(3))
            nn = PROZ * (n // PROZ)
            erg.append((esn0, nn, fg, ff, fb))
            print("Stufe %2d Es/N0 %6.2f dB: Blöcke %d, Blockfehler G %d (%.3f %%), F %d (%.3f %%), beide %d, nur G %d, nur F %d, "
                  "%.0f s" % (nr, esn0, nn, fg, 100.0 * fg / nn, ff, 100.0 * ff / nn, fb, fg - fb, ff - fb, time.time() - t0),
                  flush=True)
    sg, sfx = schwelle(erg, 2), schwelle(erg, 3)
    if sg is not None and sfx is not None:
        print("Stufe %2d: Schwelle 1 %% G %.2f dB, F %.2f dB, Verlust F − G %+.2f dB" % (nr, sg, sfx, sfx - sg))
    else:
        print("Stufe %2d: Schwelle nicht eingeschlossen (G %s, F %s)" % (nr, sg, sfx))


if __name__ == "__main__":
    main()
