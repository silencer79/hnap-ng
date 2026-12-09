#!/usr/bin/env python3
"""corrupt.py - Solldateien fuer Negativproben verfaelschen (tb/ap16).

  corrupt.py flip <ein> <aus> <wortindex> [bit]   ein Bit eines Worts kippen (Vorgabe Bit 0)
  corrupt.py drop <ein> <aus>                     letztes Wort entfernen
  corrupt.py dup  <ein> <aus>                     letztes Wort verdoppeln
"""
import sys


def main():
    mode, src, dst = sys.argv[1:4]
    lines = [l.strip() for l in open(src) if l.strip() and not l.startswith('//')]
    if mode == 'flip':
        k = int(sys.argv[4])
        bit = int(sys.argv[5]) if len(sys.argv) > 5 else 0
        w = len(lines[k])
        lines[k] = '%0*x' % (w, int(lines[k], 16) ^ (1 << bit))
    elif mode == 'drop':
        lines = lines[:-1]
    elif mode == 'dup':
        lines.append(lines[-1])
    else:
        raise SystemExit('corrupt.py: unbekannter Modus')
    with open(dst, 'w') as f:
        f.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
