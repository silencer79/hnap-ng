#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap14_neg.py - verfaelschte Dateien fuer die Negativproben von tb/ap14.

  ap14_neg.py files <praefix> <zielverzeichnis>
      aus <praefix>.{stim,exp,ovf}.hex:  exp_bit.hex (ein Bit eines Sollworts gekippt),
      stim_bit.hex (ein Bit eines Eingangswerts gekippt), exp_short.hex (letztes Sollwort fehlt),
      ovf_flip.hex (ein Ueberlauf-Soll gekippt)
  ap14_neg.py out <out.hex> <ziel.hex> <DW>
      addiert 2^(DW-12) auf den Realteil eines Ausgangsworts (fuer die Ebene-C-Negativprobe;
      relativ zum Vollausschlag 2^-11, also sicher ueber 2^-14 des Blockmaximums)
"""
import os
import sys


def rd(fn):
    with open(fn) as f:
        return [l.strip() for l in f if l.strip()]


def wr(fn, ls):
    with open(fn, 'w') as f:
        f.write('\n'.join(ls) + '\n')


def flip(ls, i, bit):
    out = list(ls)
    n = len(out[i])
    out[i] = ('%0' + str(n) + 'x') % (int(out[i], 16) ^ (1 << bit))
    return out


def main(a):
    if a[1] == 'files':
        p, d = a[2], a[3]
        os.makedirs(d, exist_ok=True)
        stim = rd(p + '.stim.hex'); exp = rd(p + '.exp.hex'); ovf = rd(p + '.ovf.hex')
        wr(os.path.join(d, 'exp_bit.hex'), flip(exp, len(exp) // 2 + 17, 0))
        wr(os.path.join(d, 'stim_bit.hex'), flip(stim, len(stim) // 3 + 5, 0))
        wr(os.path.join(d, 'exp_short.hex'), exp[:-1])
        wr(os.path.join(d, 'ovf_flip.hex'), flip(ovf, len(ovf) // 2, 0))
        return 0
    if a[1] == 'out':
        ls = rd(a[2]); dw = int(a[4])
        i = len(ls) // 2 + 9
        n = len(ls[i])
        v = int(ls[i], 16)
        m = (1 << dw) - 1
        re = (((v >> dw) & m) + (1 << (dw - 12))) & m
        ls[i] = ('%0' + str(n) + 'x') % ((re << dw) | (v & m))
        wr(a[3], ls)
        return 0
    raise SystemExit('Modus files|out')


if __name__ == '__main__':
    sys.exit(main(sys.argv))
