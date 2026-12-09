#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap15_neg.py - Dateien fuer die Negativproben von tb/ap15.

  ap15_neg.py <vec-verzeichnis> <zielverzeichnis> <n>

Aus den ersten n Faellen von cordic_mix und divu14 entstehen:
  cordic.{stim,exp}.hex, cordic.case.txt   unveraenderte Kurzsaetze (Kontrollprobe)
  cordic_bad.exp.hex    Sollwort 1000: Bit 25 gekippt (LSB von yr bzw. Bit im Feld xr/yr)
  cordic_bad.stim.hex   Stimuluswort 1500: Bit 40 gekippt (Bit von y)
  cordic_short.exp.hex  Sollwertdatei um ein Wort gekuerzt
  cordic_phase9.out.hex "DUT-Ausgabe" mit um 9 LSB (2,2e-4 rad) verfaelschter Phase im ersten
                        Vektorfall mit Betrag >= 2^14 (Probe fuer ap15_levelc.py)
  divu.{stim,exp}.hex   unveraenderter Kurzsatz
  divu_bad.exp.hex      Sollwort 700: Quotient-LSB gekippt
  divu_bad.stim.hex     Stimuluswort 900: Dividend-Bit 20 gekippt
  divu_baddbz.exp.hex   erster Fall mit d = 0: dbz-Flag im Sollwert geloescht
"""
import os
import sys


def rd(fn, n):
    with open(fn) as f:
        lines = [l.strip() for l in f if l.strip()]
    if len(lines) < n:
        raise SystemExit('ap15_neg.py: %s hat weniger als %d Zeilen' % (fn, n))
    return lines[:n]


def wr(fn, lines):
    with open(fn, 'w') as f:
        f.write('\n'.join(lines) + '\n')


def flip(lines, idx, bit):
    out = list(lines)
    out[idx] = '%0*x' % (len(lines[idx]), int(lines[idx], 16) ^ (1 << bit))
    return out


def main(argv):
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    src, dst, n = argv[1], argv[2], int(argv[3])
    os.makedirs(dst, exist_ok=True)
    cs = rd(os.path.join(src, 'cordic_mix.stim.hex'), n)
    ce = rd(os.path.join(src, 'cordic_mix.exp.hex'), n)
    cc = rd(os.path.join(src, 'cordic_mix.case.txt'), n)
    wr(os.path.join(dst, 'cordic.stim.hex'), cs)
    wr(os.path.join(dst, 'cordic.exp.hex'), ce)
    wr(os.path.join(dst, 'cordic.case.txt'), cc)
    # Sollwort: im Vektormodus Phasen-LSB (Bit 109), im Rotationsmodus yr-LSB (Bit 0)
    i = 1000
    wr(os.path.join(dst, 'cordic_bad.exp.hex'), flip(ce, i, 0 if int(ce[i], 16) >> 127 else 109))
    wr(os.path.join(dst, 'cordic_bad.stim.hex'), flip(cs, 1500, 40))
    wr(os.path.join(dst, 'cordic_short.exp.hex'), ce[:-1])
    out = list(ce)
    for i, c in enumerate(cc):
        mode, x, y, _ = (int(t) for t in c.split())
        if mode == 0 and x * x + y * y >= (1 << 28):
            w = int(ce[i], 16)
            ph = (w >> 109) & 0x3ffff
            w = (w & ~(0x3ffff << 109)) | (((ph + 9) & 0x3ffff) << 109)
            out[i] = '%032x' % w
            break
    else:
        raise SystemExit('ap15_neg.py: kein Vektorfall fuer die Phasenprobe')
    wr(os.path.join(dst, 'cordic_phase9.out.hex'), out)

    ds = rd(os.path.join(src, 'divu14.stim.hex'), n)
    de = rd(os.path.join(src, 'divu14.exp.hex'), n)
    wr(os.path.join(dst, 'divu.stim.hex'), ds)
    wr(os.path.join(dst, 'divu.exp.hex'), de)
    wr(os.path.join(dst, 'divu_bad.exp.hex'), flip(de, 700, 26))
    wr(os.path.join(dst, 'divu_bad.stim.hex'), flip(ds, 900, 24 + 20))
    for i, s in enumerate(ds):
        if int(s, 16) & 0xffffff == 0:
            wr(os.path.join(dst, 'divu_baddbz.exp.hex'), flip(de, i, 0))
            break
    else:
        raise SystemExit('ap15_neg.py: kein Fall mit d = 0 im Kurzsatz')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
