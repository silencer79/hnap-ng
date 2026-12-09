#!/usr/bin/env python3
"""corrupt.py - kippt Bit 0 genau eines Datenworts einer $readmemh-Datei (Negativproben AP-11).

  corrupt.py <ein> <aus> <wortindex>     (Kommentarzeilen // zaehlen nicht)
Exit-Code 2, wenn das Wort nicht existiert.
"""
import sys


def main(a):
    if len(a) != 4:
        sys.stderr.write(__doc__)
        return 2
    pos = int(a[3])
    lines = open(a[1]).read().split("\n")
    n = -1
    for i, line in enumerate(lines):
        if line == "" or line.startswith("//"):
            continue
        n += 1
        if n == pos:
            lines[i] = "%0*x" % (len(line), int(line, 16) ^ 1)
            open(a[2], "w").write("\n".join(lines))
            return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
