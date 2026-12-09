#!/usr/bin/env python3
"""cmp_sections.py - Abweichungen je Pruefabschnitt (AP-31)

Vergleicht die Ist-Worte der Testbench (+act=) mit den Soll-Worten des Modells, getrennt
nach den Abschnitten aus sections.txt.
Aufruf: cmp_sections.py <sections.txt> <exp.hex> <act.hex> <ausgabe.txt>
Ausgabe je Abschnitt: "<Kriterium> <Name> <soll> <ist> <abweichungen>"; Exit 0 nur bei 0 Abweichungen
und gleicher Wortzahl."""
import sys


def main():
    sec, expf, actf, outf = sys.argv[1:5]
    exp = [l.strip() for l in open(expf) if l.strip()]
    act = [l.strip() for l in open(actf) if l.strip()]
    bad = 0 if len(exp) == len(act) else 1
    with open(outf, 'w') as o:
        for line in open(sec):
            crit, name, start, cnt = line.split()
            start, cnt = int(start), int(cnt)
            e = exp[start:start + cnt]
            a = act[start:start + cnt]
            n = sum(1 for x, yv in zip(e, a) if x != yv) + abs(len(e) - len(a))
            bad += n
            o.write('%s %s %d %d %d\n' % (crit, name, len(e), len(a), n))
    sys.exit(0 if bad == 0 else 1)


if __name__ == '__main__':
    main()
