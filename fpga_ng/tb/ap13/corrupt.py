#!/usr/bin/env python3
"""corrupt.py - Negativproben fuer tb/ap13: kopiert eine $readmemh-Datei und veraendert sie.

  corrupt.py flip <ein> <aus> <wortindex>   Bit 0 des Wortes kippen
  corrupt.py set  <ein> <aus> <wortindex> <hexwert>
  corrupt.py swap <ein> <aus> <i> <j>       zwei Worte tauschen
  corrupt.py drop <ein> <aus>               letztes Wort entfernen
Kommentarzeilen (//) zaehlen nicht als Worte. Exit-Code 0 nur, wenn die Datei geaendert wurde.
"""
import sys


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        sys.stderr.write(__doc__)
        return 2
    op, src, dst = a[:3]
    lines = open(src).read().split("\n")
    pos = [n for n, l in enumerate(lines) if l.strip() and not l.startswith("//")]
    before = list(lines)
    if op == "flip" and len(a) == 4:
        n = pos[int(a[3])]
        lines[n] = "%0*x" % (len(lines[n]), int(lines[n], 16) ^ 1)
    elif op == "set" and len(a) == 5:
        n = pos[int(a[3])]
        lines[n] = "%0*x" % (len(lines[n]), int(a[4], 16))
    elif op == "swap" and len(a) == 5:
        i, j = pos[int(a[3])], pos[int(a[4])]
        lines[i], lines[j] = lines[j], lines[i]
    elif op == "drop" and len(a) == 3:
        del lines[pos[-1]]
    else:
        sys.stderr.write(__doc__)
        return 2
    if lines == before:
        sys.stderr.write("corrupt.py: Datei unveraendert\n")
        return 1
    open(dst, "w").write("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
