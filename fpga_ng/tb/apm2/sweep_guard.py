#!/usr/bin/env python3
"""
sweep_guard.py - Messreihe zur Wahl der Schutzbits G des QAM-Soft-Demappers (demap.GUARD); nicht Teil von
"make all". Vergleicht model/hnap_fxp/demap.QamDemap(bps, guard=G) mit modem_demodulate_soft der Bibliothek
(build/demap_ref) bei identischem s16.13-Eingang:
  Menge A: die ersten 100 000 Punkte aus REF/vectors_ext/demap/dem_<mod>_in.txt, quantisiert (|x| <= 1,5)
  Menge B: 100 000 Zufallspunkte über den vollen s16-Bereich (|x| < 4)
Ausgabe: Tabelle (Markdown) nach stdout; Ergebnis steht in docs/abweichungen/apm2.md.

    make -C tb/apm2 tools && python3 tb/apm2/sweep_guard.py
"""
import os
import random
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
from hnap_fxp import demap, vecio   # noqa: E402

REF = os.path.join(HERE, 'build', 'demap_ref')
NAME = {4: 'qam16', 6: 'qam64', 8: 'qam256'}


def liquid(bps, pts):
    out = subprocess.run([REF, str(bps)], input=''.join('%d %d\n' % p for p in pts), capture_output=True, text=True, check=True).stdout
    return [[int(x) for x in l.split()] for l in out.splitlines()]


def main():
    rnd = random.Random(20261123)
    sets = {}
    for bps in (4, 6, 8):
        f = vecio.read_records(os.path.join(ROOT, 'ref', 'vectors_ext', 'demap', 'dem_%s_in.txt' % NAME[bps]), vecio.FLTS)[0][1][:100000]
        a = [demap.quantize_cell(c) for c in f]
        b = [(rnd.randrange(-32768, 32768), rnd.randrange(-32768, 32768)) for _ in range(100000)]
        sets[bps] = (a, liquid(bps, a), b, liquid(bps, b))
    print('| G | FP | Breite Stufenwert | ' + ' | '.join('%s A: max, Anteil ≠ | %s B: max, Anteil ≠' % (NAME[b].upper(), NAME[b].upper()) for b in (4, 6, 8)) + ' |')
    print('|---:|---:|---:|' + '---|---|' * 3)
    for g in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12):
        row = []
        for bps in (4, 6, 8):
            q = demap.QamDemap(bps, guard=g)
            for pts, ref in (sets[bps][0:2], sets[bps][2:4]):
                mx = 0
                ne = 0
                hard = 0
                for (i, qq), r in zip(pts, ref):
                    s, soft = q.demap(i, qq)
                    hard += s != r[0]
                    for x, y in zip(soft, r[1:]):
                        if x != y:
                            ne += 1
                            mx = max(mx, abs(x - y))
                row.append('%d, %.4f %%%s' % (mx, 100.0 * ne / (len(pts) * bps), ' (hart: %d)' % hard if hard else ''))
        print('| %d | %d | s%d | %s |' % (g, 13 + g, 15 + g, ' | '.join(row)))
        sys.stdout.flush()


if __name__ == '__main__':
    main()
