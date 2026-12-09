#!/usr/bin/env python3
"""ap18_rpt.py - AP-18: wertet die Berichtsdateien von tb_ap18.v (+tb_rpt) aus.

    ap18_rpt.py budget <grenze> <rpt> ...   Exit 0, wenn in allen Berichten tb_err = 0, lat_max <= grenze und
                                            per_max <= grenze; gibt die groessten Werte je Modulation aus
    ap18_rpt.py budget_lat <grenze> <rpt> ...  wie budget fuer Laeufe mit Luecken: nur die Latenz Annahme ->
                                            cell_ready (die Periode wird dort nicht gemessen, per_max = 0)
    ap18_rpt.py corrupt <in.hex> <out.hex> <zeile> <delta>   Negativprobe: addiert delta auf ein Wort (0-basiert)
    ap18_rpt.py manoff <man> <kind> <mcs>   soft_off des ersten Auftrags mit kind/mcs aus einer .man-Datei
"""
import sys

if __name__ == '__main__':
    a = sys.argv
    if len(a) >= 4 and a[1] in ('budget', 'budget_lat'):
        lim = int(a[2])
        lat = [0] * 4
        per = [0] * 4
        pmin = [10 ** 9] * 4
        cells = [0] * 4
        ok = True
        for fn in a[3:]:
            seen_err = False
            for l in open(fn):
                t = l.split()
                if t[0] == 'mod':
                    d = dict(zip(t[2::2], (int(x) for x in t[3::2])))
                    m = int(t[1])
                    cells[m] += d['cells']
                    lat[m] = max(lat[m], d['lat_max'])
                    per[m] = max(per[m], d['per_max'])
                    if d['per_max'] > 0:
                        pmin[m] = min(pmin[m], d['per_min'])
                elif t[0] == 'tb_err':
                    seen_err = True
                    ok = ok and int(t[1]) == 0
            ok = ok and seen_err
        ok = ok and all(c > 0 for c in cells) and all(0 < x <= lim for x in lat)
        if a[1] == 'budget':                # lueckenlose Zufuhr: Periode Annahme -> Annahme muss gemessen sein
            ok = ok and all(0 < x <= lim for x in per)
        else:
            ok = ok and all(x == 0 for x in per)
        print('%s berichte=%d grenze=%d %s' % ('PASS' if ok else 'FAIL', len(a) - 3, lim, ' '.join(
            '%s:zellen=%d,periode_min=%d,periode_max=%d,latenz_max=%d' % (n, cells[m], pmin[m] if per[m] else 0, per[m], lat[m])
            for m, n in enumerate(('QPSK', 'QAM16', 'QAM64', 'QAM256')))))
        sys.exit(0 if ok else 1)
    elif len(a) == 6 and a[1] == 'corrupt':
        lines = open(a[2]).read().split('\n')
        i = int(a[4])
        lines[i] = '%02x' % ((int(lines[i], 16) + int(a[5])) & 0xff)
        open(a[3], 'w').write('\n'.join(lines))
    elif len(a) == 5 and a[1] == 'manoff':
        for l in open(a[2]):
            t = l.split()
            if 'kind=' + a[3] in t and 'mcs=' + a[4] in t:
                print([x for x in t if x.startswith('soft_off=')][0].split('=')[1])
                sys.exit(0)
        sys.exit(1)
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
