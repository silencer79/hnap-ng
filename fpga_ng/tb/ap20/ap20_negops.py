#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap20_negops.py - Negativproben fuer tb/ap20: veraendert genau eine Stelle einer Befehlsdatei
(.ops von ap20_prep.py), so wie eine fehlerhafte Software sie schreiben wuerde.

    ap20_negops.py <modus> <ein.ops> <aus.ops>

Modi:
  txmem     erstes TXMEM-Datenwort: Bit 0 gekippt              (Kanalbyte falsch)
  assign    erstes ASSIGN*_LO: Nibble dl0 um 1 erhoeht           (DLCTRL-Zuweisung falsch)
  syncinfo  erstes BS_SYNCINFO: txgain-Bit 0 gekippt
  rach      erstes UE_RACH: rachuserid-Bit 0 gekippt
  ulctrl    erstes UE_ULCTRL: Byte 0, Bit 0 gekippt
  nocommit  erster COMMIT-Schreibzugriff entfernt                (Latch-Punkt ohne COMMIT)
  role      ROLE-Wert invertiert                                 (falsche Symboltabelle)
Exit-Code 0, wenn die Stelle gefunden und veraendert wurde, sonst 1.
"""
import sys

ADDR = dict(assign=(0x090, 0x098), syncinfo=(0x088,), rach=(0x084,), ulctrl=(0x0A8,), nocommit=(0x0AC,),
            role=(0x014,))


def main(a):
    mode, fin, fout = a[1], a[2], a[3]
    w = [int(l, 16) for l in open(fin).read().split()]
    i = 0
    hit = False
    out = []
    while i < len(w):
        op = w[i] >> 28
        if op == 1 and not hit:
            addr = w[i] & 0x3FFFF
            d = w[i + 1]
            if mode == 'txmem' and 0x02000 <= addr < 0x03000:
                d ^= 1
                hit = True
            elif mode != 'txmem' and addr in ADDR.get(mode, ()):
                hit = True
                if mode == 'assign':
                    d = (d & ~0xF) | (((d & 0xF) + 1) & 0xF)
                elif mode == 'syncinfo':
                    d ^= 0x100
                elif mode in ('rach', 'ulctrl'):
                    d ^= 1
                elif mode == 'role':
                    d ^= 3
                elif mode == 'nocommit':
                    i += 2
                    continue
            out += [w[i], d]
            i += 2
            continue
        out.append(w[i])
        i += 1
    open(fout, 'w').write(''.join('%08x\n' % x for x in out))
    return 0 if hit else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
