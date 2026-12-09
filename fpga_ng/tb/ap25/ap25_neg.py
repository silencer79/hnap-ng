#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap25_neg.py - Dateien fuer die Negativproben von tb/ap25.

  ap25_neg.py <vec-verzeichnis> <zielverzeichnis> <n>

Aus den ersten n Ereignissen von events.* (n >= 4) entstehen:
  ok.{stim,exp,nul}.hex   unveraenderter Kurzsatz (Kontrollprobe, muss bestehen)
  bad_re.exp.hex          Sollwort 57 (Ereignis 1, n = 17): LSB von im gekippt
  bad_rexp.exp.hex        Sollwort 130 (Ereignis 3, n = 10): LSB von rexp gekippt
  bad.stim.hex            Stimuluswort eines belegten Traegers (Ereignis 2, Bin 3): Bit 30 gekippt
  bad_e.stim.hex          Blockexponent von Ereignis 1 um 1 veraendert (alle 64 Worte)
  short.exp.hex           Sollwertdatei um ein Wort gekuerzt
  bad_null.nul.hex        NULL-Traeger (Ereignis 3, Bin 30): Sollwert != 0
Jede veraenderte Datei muss in der Testbench zu Exit-Code != 0 fuehren.
"""
import os
import sys


def rd(fn, n):
    with open(fn) as f:
        lines = [l.strip() for l in f if l.strip()]
    if len(lines) < n:
        raise SystemExit('ap25_neg.py: %s hat weniger als %d Zeilen' % (fn, n))
    return lines[:n]


def wr(fn, lines):
    with open(fn, 'w') as f:
        f.write('\n'.join(lines) + '\n')


def flip(lines, idx, bit):
    out = list(lines)
    out[idx] = '%0*x' % (len(lines[idx]), int(lines[idx], 16) ^ (1 << bit))
    return out


def main(argv):
    if len(argv) != 4 or int(argv[3]) < 4:
        sys.stderr.write(__doc__)
        return 2
    src, dst, n = argv[1], argv[2], int(argv[3])
    os.makedirs(dst, exist_ok=True)
    st = rd(os.path.join(src, 'events.stim.hex'), 64 * n)
    ex = rd(os.path.join(src, 'events.exp.hex'), 40 * n)
    nu = rd(os.path.join(src, 'events.nul.hex'), 64 * n)
    wr(os.path.join(dst, 'ok.stim.hex'), st)
    wr(os.path.join(dst, 'ok.exp.hex'), ex)
    wr(os.path.join(dst, 'ok.nul.hex'), nu)
    wr(os.path.join(dst, 'bad_re.exp.hex'), flip(ex, 57, 0))
    wr(os.path.join(dst, 'bad_rexp.exp.hex'), flip(ex, 130, 48))
    wr(os.path.join(dst, 'bad.stim.hex'), flip(st, 2 * 64 + 3, 30))
    be = list(st)
    e1 = (int(st[64], 16) >> 48) & 0xf
    for i in range(64, 128):
        w = int(st[i], 16)
        e_new = e1 + 1 if e1 < 14 else e1 - 1
        be[i] = '%013x' % ((w & ((1 << 48) - 1)) | (e_new << 48))
    wr(os.path.join(dst, 'bad_e.stim.hex'), be)
    wr(os.path.join(dst, 'short.exp.hex'), ex[:-1])
    wr(os.path.join(dst, 'bad_null.nul.hex'), flip(nu, 3 * 64 + 30, 5))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
