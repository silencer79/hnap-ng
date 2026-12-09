#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap15_prep.py - Stimulus- und Sollwertdateien fuer tb/ap15 aus den Model-Vektoren (Ebene B).

Liest die von model/hnap_fxp/cordic.py und divu.py geschriebenen Vektordateien (Format D09 §8.2)
und zerlegt jede Zeile in Stimuluswort und Sollwort ($readmemh). Es wird nichts gerechnet: alle
Sollwerte stammen woertlich aus den Model-Dateien. Nicht zum Modus gehoerende Ausgangsfelder des
CORDIC sind laut Modulvertrag 0.

  ap15_prep.py cordic <vec.txt> <rot.txt> <zielverzeichnis> [--mix N] [--seed S]
      cordic_{vec,rot,mix}.stim.hex  67 bit  {mode, x[23:0], y[23:0], angle[17:0]}
      cordic_{vec,rot,mix}.exp.hex  128 bit  {mode, phase[17:0], mag[24:0], mag_m[27:0], exp[4:0],
                                              zero, xr[24:0], yr[24:0]}
      cordic_{vec,rot,mix}.case.txt  je Fall 'mode x y angle' (fuer ap15_levelc.py)
      cordic.meta                    N_VEC, N_ROT, N_MIX und die Zahl der Faelle je Klasse
      mix = N Faelle, zufaellig (fester Startwert) aus beiden Dateien gezogen und gemischt.
  ap15_prep.py divu <vektor.txt> <praefix>
      <praefix>.stim.hex  48 bit {n[23:0], d[23:0]}
      <praefix>.exp.hex   50 bit {q[23:0], r[23:0], ovf, dbz}
      <praefix>.meta      N, FRAC, N_DBZ, N_OVF
Exit-Code 0 ok, 2 Eingabefehler.
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model'))
from hnap_fxp import vecio  # noqa: E402

FS_MAX = (1 << 23) - 1
FS_MIN = -(1 << 23)


def u(v, w):
    assert -(1 << (w - 1)) <= v < (1 << w), (v, w)
    return v & ((1 << w) - 1)


def pack(fields):
    """fields: Liste (wert, breite), erstes Feld oben."""
    word = 0
    width = 0
    for v, w in fields:
        word = (word << w) | u(v, w)
        width += w
    return word, width


def write_hex(fn, words, width):
    digits = (width + 3) // 4
    with open(fn, 'w') as f:
        for w in words:
            f.write('%0*x\n' % (digits, w))


def read_one(fn, ncol):
    recs = vecio.read_records(fn, vecio.INTS)
    if len(recs) != 1:
        raise ValueError('%s: genau ein Datensatz erwartet' % fn)
    hdr, rows = recs[0]
    for r in rows:
        if len(r) != ncol:
            raise ValueError('%s: %d Spalten erwartet' % (fn, ncol))
    return hdr, rows


def cordic_words(case):
    """case = ('v', x, y, phase, mag, mag_m, exp, zero) oder ('r', x, y, angle, xr, yr)."""
    if case[0] == 'v':
        _, x, y, ph, mag, mag_m, ex, zero = case
        stim = pack([(0, 1), (x, 24), (y, 24), (0, 18)])
        exp = pack([(0, 1), (ph, 18), (mag, 25), (mag_m, 28), (ex, 5), (zero, 1), (0, 25), (0, 25)])
        txt = '0 %d %d 0' % (x, y)
    else:
        _, x, y, ang, xr, yr = case
        stim = pack([(1, 1), (x, 24), (y, 24), (ang, 18)])
        exp = pack([(1, 1), (0, 18), (0, 25), (0, 28), (0, 5), (0, 1), (xr, 25), (yr, 25)])
        txt = '1 %d %d %d' % (x, y, ang)
    assert stim[1] == 67 and exp[1] == 128
    return stim[0], exp[0], txt


def write_cordic_set(prefix, cases):
    st, ex, tx = [], [], []
    for c in cases:
        s, e, t = cordic_words(c)
        st.append(s); ex.append(e); tx.append(t)
    write_hex(prefix + '.stim.hex', st, 67)
    write_hex(prefix + '.exp.hex', ex, 128)
    with open(prefix + '.case.txt', 'w') as f:
        f.write('\n'.join(tx) + '\n')


def classes(rows):
    """Zahl der Faelle je Klasse (Abdeckung laut Plan: Achsen, 0, Vollausschlag)."""
    c = {'zero': 0, 'axis': 0, 'fullscale': 0, 'diag': 0, 'small': 0}
    for r in rows:
        x, y = r[0], r[1]
        if x == 0 and y == 0:
            c['zero'] += 1
        elif x == 0 or y == 0:
            c['axis'] += 1
        if x in (FS_MIN, FS_MAX) or y in (FS_MIN, FS_MAX):
            c['fullscale'] += 1
        if x != 0 and abs(x) == abs(y):
            c['diag'] += 1
        if max(abs(x), abs(y)) < 64 and (x or y):
            c['small'] += 1
    return c


def do_cordic(argv):
    vec_fn, rot_fn, out = argv[0], argv[1], argv[2]
    nmix = 100000
    seed = 15
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--mix': nmix = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        else: raise ValueError('unbekannte Option ' + o)
    _, vec = read_one(vec_fn, 7)
    _, rot = read_one(rot_fn, 5)
    os.makedirs(out, exist_ok=True)
    cv = [('v',) + tuple(r) for r in vec]
    cr = [('r',) + tuple(r) for r in rot]
    write_cordic_set(os.path.join(out, 'cordic_vec'), cv)
    write_cordic_set(os.path.join(out, 'cordic_rot'), cr)
    rng = random.Random(seed)
    mix = rng.sample(cv, min(nmix // 2, len(cv))) + rng.sample(cr, min(nmix - nmix // 2, len(cr)))
    rng.shuffle(mix)
    write_cordic_set(os.path.join(out, 'cordic_mix'), mix)
    kv = classes(vec)
    kr = classes(rot)
    with open(os.path.join(out, 'cordic.meta'), 'w') as f:
        f.write('N_VEC=%d\nN_ROT=%d\nN_MIX=%d\n' % (len(cv), len(cr), len(mix)))
        for k in sorted(kv):
            f.write('VEC_%s=%d\n' % (k.upper(), kv[k]))
        for k in sorted(kr):
            f.write('ROT_%s=%d\n' % (k.upper(), kr[k]))
        f.write('ROT_ANGLE_PI=%d\n' % sum(1 for r in rot if r[2] == -(1 << 17)))
        f.write('ROT_ANGLE_HALFPI=%d\n' % sum(1 for r in rot if abs(r[2]) == (1 << 16)))
        f.write('VEC_PHASE_PI=%d\n' % sum(1 for r in vec if r[2] == -(1 << 17)))
    return 0


def do_divu(argv):
    fn, prefix = argv[0], argv[1]
    hdr, rows = read_one(fn, 6)
    st, ex = [], []
    for n, d, q, r, ovf, dbz in rows:
        st.append(pack([(n, 24), (d, 24)])[0])
        ex.append(pack([(q, 24), (r, 24), (ovf, 1), (dbz, 1)])[0])
    write_hex(prefix + '.stim.hex', st, 48)
    write_hex(prefix + '.exp.hex', ex, 50)
    top = (1 << 24) - 1
    with open(prefix + '.meta', 'w') as f:
        f.write('N=%d\nFRAC=%s\n' % (len(rows), hdr.get('frac', '?')))
        f.write('N_DBZ=%d\n' % sum(1 for r in rows if r[1] == 0))
        f.write('N_OVF=%d\n' % sum(1 for r in rows if r[4] == 1 and r[1] != 0))
        f.write('N_ZERO_N=%d\n' % sum(1 for r in rows if r[0] == 0))
        f.write('N_FULL=%d\n' % sum(1 for r in rows if r[0] == top or r[1] == top))
    return 0


def main(argv):
    try:
        if len(argv) >= 5 and argv[1] == 'cordic':
            return do_cordic(argv[2:])
        if len(argv) == 4 and argv[1] == 'divu':
            return do_divu(argv[2:])
    except (ValueError, OSError) as e:
        sys.stderr.write('ap15_prep.py: %s\n' % e)
        return 2
    sys.stderr.write(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
