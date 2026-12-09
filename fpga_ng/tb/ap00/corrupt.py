#!/usr/bin/env python3
"""corrupt.py - verfaelscht genau ein Datenwort/Byte (Negativproben AP-00).

  corrupt.py hex <ein.hex> <aus.hex> <wortindex> <xor-maske hex | +n>
      aendert Datenwort <wortindex> einer $readmemh-Datei (Kommentarzeilen zaehlen nicht)
  corrupt.py raw <ein> <aus> <byteoffset> <xor-maske hex>
      aendert ein Byte einer beliebigen Datei
Exit-Code 2, wenn die Aenderung nicht moeglich ist oder nichts aendern wuerde.
"""
import sys


def main(a):
    if len(a) != 6 or a[1] not in ("hex", "raw"):
        sys.stderr.write(__doc__)
        return 2
    mode, src, dst, pos, op = a[1], a[2], a[3], int(a[4]), a[5]
    if mode == "raw":
        buf = bytearray(open(src, "rb").read())
        mask = int(op, 16)
        if pos >= len(buf) or mask == 0 or mask > 255:
            return 2
        buf[pos] ^= mask
        open(dst, "wb").write(bytes(buf))
        return 0
    lines = open(src, "r", newline="").read().split("\n")
    n = -1
    for i, line in enumerate(lines):
        if line == "" or line.startswith("//"):
            continue
        n += 1
        if n == pos:
            digits = len(line)
            old = int(line, 16)
            new = old + int(op[1:]) if op.startswith("+") else old ^ int(op, 16)
            if new == old or new < 0 or new >= (1 << (4 * digits)):
                return 2
            lines[i] = "%0*x" % (digits, new)
            open(dst, "w", newline="").write("\n".join(lines))
            return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
