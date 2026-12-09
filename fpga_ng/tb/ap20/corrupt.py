#!/usr/bin/env python3
"""corrupt.py - Negativproben fuer tb/ap20: veraendert genau eine Zeile einer Text-/Hex-Datei.

    corrupt.py flip <ein> <aus> <zeile>            letztes Hex-Zeichen der Zeile: Bit 0 kippen
    corrupt.py drop <ein> <aus>                    letzte Zeile entfernen
    corrupt.py xor  <ein> <aus> <zeile> <hexmaske> ganze Zeile (ein Hexwort) mit der Maske verknuepfen
"""
import sys


def main(a):
    lines = open(a[2]).read().split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    if a[1] == 'flip':
        n = int(a[4])
        l = lines[n]
        lines[n] = l[:-1] + '%x' % (int(l[-1], 16) ^ 1)
    elif a[1] == 'drop':
        lines.pop()
    elif a[1] == 'xor':
        n = int(a[4])
        lines[n] = '%0*x' % (len(lines[n]), int(lines[n], 16) ^ int(a[5], 16))
    else:
        return 2
    open(a[3], 'w').write(''.join(l + '\n' for l in lines))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
