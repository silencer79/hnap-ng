#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap25_f1cmp.py - DUT-Ausgang gegen die Erwartungsdateien f1_R.txt von model/hnap_fxp/rx_top.py
(PLAN AP-25 [Stufe 1]: "Ergebnis 40 x (s18, s18) + rexp (s7); Erwartungsdatei f1_R.txt").

  ap25_f1cmp.py <events.json> <dut.out.hex> <meas.txt> <satz>=<f1_R.txt> [...]

<satz> ist der Satzname der Ereignisse in events.json (z. B. dl_mix, loop_mcs0:bs). Je Datensatz von
f1_R.txt (Kopf abs, rexp; 40 Zeilen re im) wird das Ereignis der Klasse 'ref' mit gleichem Satz und abs
gesucht und rexp sowie alle 40 R-Werte des DUT bitgenau verglichen. Ein Datensatz ohne passendes
Ereignis zaehlt als Fehler. Schreibt KEY=VALUE; Exit-Code 0 nur ohne Abweichung.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'model'))
from hnap_fxp import vecio   # noqa: E402


def s(v, w):
    return v - (1 << w) if v >> (w - 1) else v


def main(argv):
    if len(argv) < 5:
        sys.stderr.write(__doc__)
        return 2
    evs = json.load(open(argv[1]))
    lines = [l.strip() for l in open(argv[2]) if l.strip()]
    if len(lines) != 104 * len(evs):
        sys.stderr.write('ap25_f1cmp: %d Zeilen, erwartet %d\n' % (len(lines), 104 * len(evs)))
        return 1
    idx = {}
    for i, ev in enumerate(evs):
        if ev['cat'] == 'ref':
            idx[(ev['set'], ev['abs'])] = i
    n_rec = n_ok = n_missing = n_bad = 0
    n_sets = 0
    bad = []
    for spec in argv[4:]:
        name, fn = spec.split('=', 1)
        n_sets += 1
        for h, rows in vecio.read_records(fn, vecio.INTS):
            n_rec += 1
            key = (name, int(h['abs']))
            if key not in idx or len(rows) != 40:
                n_missing += 1
                bad.append('%s@%s:fehlt' % key)
                continue
            blk = lines[104 * idx[key]:104 * idx[key] + 40]
            good = True
            for n, l in enumerate(blk):
                w = int(l, 16)
                rexp = s((w >> 48) & 0x7f, 7)
                if rexp != int(h['rexp']) or (s((w >> 18) & 0x3ffff, 18), s(w & 0x3ffff, 18)) != tuple(rows[n]) \
                        or ((w >> 42) & 0x3f) != n:
                    good = False
            if good:
                n_ok += 1
            else:
                n_bad += 1
                bad.append('%s@%s' % key)
    with open(argv[3], 'w') as f:
        f.write('F1_SETS=%d\nF1_RECORDS=%d\nF1_EQUAL=%d\nF1_MISSING=%d\nF1_DIFF=%d\nF1_BAD=%s\n'
                % (n_sets, n_rec, n_ok, n_missing, n_bad, ','.join(bad[:10])))
    return 0 if (n_rec > 0 and n_ok == n_rec) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
