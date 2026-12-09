#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap20_cmp.py - zeilenweiser Dateivergleich Ist gegen Soll, optional mit Maske (tb/ap20).

    ap20_cmp.py <ist> <soll> <bericht> [maske]

Bericht (eine Zeile): "<PASS|FAIL> <zeilen_ist> <zeilen_soll> <abweichungen> <erste> <maskiert> <maskiert_abweichend>"
Abweichungen zaehlen nur ausserhalb der Maske (Maskenzeile "1" = Zeile wird nicht bewertet);
verschiedene Zeilenzahl ist immer FAIL. Exit-Code 0 nur bei PASS. Leere Solldatei: FAIL, ausser
auch die Ist-Datei ist leer UND das dritte Argument endet auf ".empty.rpt" (ausdruecklich erlaubt).
"""
import sys


def main(a):
    if len(a) < 4:
        print(__doc__)
        return 2
    ist = open(a[1]).read().split('\n')
    soll = open(a[2]).read().split('\n')
    if ist and ist[-1] == '':
        ist.pop()
    if soll and soll[-1] == '':
        soll.pop()
    mask = None
    if len(a) > 4:
        mask = [l.strip() == '1' for l in open(a[4]).read().split('\n') if l.strip() != '']
    bad = 0
    first = -1
    nm = 0
    nmd = 0
    ok = len(ist) == len(soll) and (mask is None or len(mask) == len(soll))
    for i in range(min(len(ist), len(soll))):
        d = ist[i].strip().lower() != soll[i].strip().lower()
        if mask is not None and i < len(mask) and mask[i]:
            nm += 1
            nmd += d
            continue
        if d:
            bad += 1
            if first < 0:
                first = i
    if len(soll) == 0 and not a[3].endswith('.empty.rpt'):
        ok = False
    ok = ok and bad == 0
    with open(a[3], 'w') as f:
        f.write('%s %d %d %d %d %d %d\n' % ('PASS' if ok else 'FAIL', len(ist), len(soll), bad, first, nm, nmd))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
