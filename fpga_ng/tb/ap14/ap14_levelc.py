#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap14_levelc.py - Ebene C fuer AP-14: DUT-Ausgang gegen naive DFT in double.

  ap14_levelc.py <stim.hex> <out.hex> <meas.txt> --dw DW [--inverse] [--limit 2^-14]

Liest den Stimulus (64 Worte {re, im} je Block) und die von der Testbench geschriebenen
DUT-Ausgangsworte, rechnet die DFT ohne 1/N als Matrixprodukt mit exp(-/+ j 2 pi k n / 64)
in double (numpy, keine FFT-Bibliothek, kein Golden-Model) und misst je Block
    REL = max_k |X_dut[k] - X_dft[k]| / max_k |X_dft[k]|      (relativ zum Blockmaximum).
Kriterium (PLAN AP-14, Ebene C): REL <= 2^-14 fuer jeden Block mit X_dft != 0; ein Block mit
X_dft = 0 muss exakt 0 liefern. Exit-Code 0 nur dann.
Zusaetzlich (informativ): Fehler relativ zum Vollausschlag 2^(DW-1), groesster absoluter Fehler
in LSB, RMS-Verhaeltnis.
"""
import sys
import numpy as np


def load(fn, dw):
    with open(fn) as f:
        w = [int(l, 16) for l in f if l.strip() and not l.startswith('//')]
    m = (1 << dw) - 1
    sgn = 1 << (dw - 1)
    re = np.array([(((x >> dw) & m) ^ sgn) - sgn for x in w], dtype=np.float64)
    im = np.array([((x & m) ^ sgn) - sgn for x in w], dtype=np.float64)
    if len(w) % 64:
        raise SystemExit('%s: Wortzahl nicht durch 64 teilbar' % fn)
    return (re + 1j * im).reshape(-1, 64)


def main(a):
    stim, out, meas = a[1], a[2], a[3]
    dw = None; inverse = False; limit = 2.0 ** -14
    r = a[4:]
    while r:
        o = r.pop(0)
        if o == '--dw': dw = int(r.pop(0))
        elif o == '--inverse': inverse = True
        elif o == '--limit': limit = float(r.pop(0))
        else:
            raise SystemExit('unbekannte Option ' + o)
    x = load(stim, dw)
    y = load(out, dw)
    if x.shape != y.shape:
        raise SystemExit('Blockzahl verschieden: %d Stimulus, %d Ausgang' % (x.shape[0], y.shape[0]))
    n = np.arange(64)
    kn = np.outer(n, n) % 64
    w = np.exp((2j if inverse else -2j) * np.pi * kn / 64.0)
    ref = x @ w.T                       # ref[b, k] = sum_n x[b, n] w[k, n]
    err = np.abs(y - ref)
    emax = err.max(axis=1)
    rmax = np.abs(ref).max(axis=1)
    zero = rmax == 0
    nz = ~zero
    rel = emax[nz] / rmax[nz]
    rms = np.sqrt((err[nz] ** 2).sum(axis=1) / (np.abs(ref[nz]) ** 2).sum(axis=1))
    zero_bad = int((np.abs(y[zero]).max(axis=1) != 0).sum()) if zero.any() else 0
    rel_max = float(rel.max()) if rel.size else 0.0
    worst = int(np.flatnonzero(nz)[rel.argmax()]) if rel.size else -1
    with open(meas, 'w') as f:
        f.write('N_BLK=%d\n' % x.shape[0])
        f.write('N_ZERO_BLK=%d\n' % int(zero.sum()))
        f.write('ZERO_BAD=%d\n' % zero_bad)
        f.write('REL_BLKMAX_MAX=%.6e\n' % rel_max)
        f.write('REL_BLKMAX_WORST_BLK=%d\n' % worst)
        f.write('REL_RMS_MAX=%.6e\n' % (float(rms.max()) if rms.size else 0.0))
        f.write('ABS_MAX_LSB=%.4f\n' % float(emax.max()))
        f.write('REL_FULLSCALE_MAX=%.6e\n' % (float(emax.max()) / 2.0 ** (dw - 1)))
        f.write('N_OVER_LIMIT=%d\n' % int((rel > limit).sum()))
        f.write('LIMIT=%.6e\n' % limit)
        f.write('BLKMAX_MIN=%.1f\n' % (float(rmax[nz].min()) if rel.size else 0.0))
    ok = rel_max <= limit and zero_bad == 0
    print('Ebene C: %d Bloecke, REL max %.3e (Block %d), Grenze %.3e -> %s'
          % (x.shape[0], rel_max, worst, limit, 'PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
