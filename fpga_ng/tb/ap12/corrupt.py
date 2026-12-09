#!/usr/bin/env python3
"""corrupt.py - veraendert genau ein bzw. zwei Datenworte einer $readmemh-Datei (Negativproben AP-12).

  corrupt.py flip <ein> <aus> <wortindex>          Bit 0 des Worts kippen
  corrupt.py swap <ein> <aus> <index_a> <index_b>  zwei Worte vertauschen (muessen verschieden sein)
Kommentarzeilen (//) zaehlen nicht. Exit-Code 2, wenn ein Wort fehlt oder sich nichts aendert.
"""
import sys


def main(a):
    if len(a) < 5 or a[1] not in ("flip", "swap") or len(a) != (5 if a[1] == "flip" else 6):
        sys.stderr.write(__doc__)
        return 2
    lines = open(a[2]).read().split("\n")
    pos = [i for i, line in enumerate(lines) if line != "" and not line.startswith("//")]
    try:
        if a[1] == "flip":
            i = pos[int(a[4])]
            lines[i] = "%0*x" % (len(lines[i]), int(lines[i], 16) ^ 1)
        else:
            i, j = pos[int(a[4])], pos[int(a[5])]
            if lines[i] == lines[j]:
                return 2
            lines[i], lines[j] = lines[j], lines[i]
    except IndexError:
        return 2
    open(a[3], "w").write("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
