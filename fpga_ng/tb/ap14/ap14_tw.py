#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap14_tw.py - Drehfaktor-ROM von hnap_fft64: Erzeugung, Pruefung, Mutationstest.

  ap14_tw.py gen   <rom.hex> <TWF>
      schreibt das ROM aus model/hnap_fxp/fft64.twiddle_table(TWF) (Format wie rtl/rom/twiddle64.hex).
  ap14_tw.py check <rom.hex> <TWF> <meas.txt>
      vergleicht die Datei (a) mit fft64.twiddle_table(TWF) und (b) mit einer unabhaengigen Rechnung
      round(cos/sin(2 pi t/64) * 2^TWF) in 60-stelliger Dezimalarithmetik (Taylorreihe, kein math.cos).
      Exit-Code 0 nur bei 0 Abweichungen und genau 32 Worten.
  ap14_tw.py mut   <rom.hex> <TWF> <sim.vvp> <stim-praefix> <arbeitsverzeichnis> <meas.txt> [--jobs N]
      kippt nacheinander jedes Bit des ROMs (32 x 2*(TWF+2)), laesst die Testbench mit
      +tw_override= laufen und verlangt Exit-Code != 0. Exit-Code 0 nur, wenn kein gekipptes Bit
      unerkannt bleibt und der Lauf mit unveraendertem ROM (ebenfalls ueber +tw_override) besteht.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, getcontext, ROUND_HALF_EVEN

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model'))
from hnap_fxp import fft64   # noqa: E402

getcontext().prec = 60
PI = Decimal('3.14159265358979323846264338327950288419716939937510582097494')


def _cos(x):
    s = Decimal(0); t = Decimal(1); n = 0
    while abs(t) > Decimal(10) ** -55:
        s += t
        n += 2
        t = -t * x * x / (n * (n - 1))
    return s


def _sin(x):
    s = Decimal(0); t = x; n = 1
    while abs(t) > Decimal(10) ** -55:
        s += t
        n += 2
        t = -t * x * x / (n * (n - 1))
    return s


def indep(twf):
    c = []; s = []
    for t in range(32):
        ang = 2 * PI * t / 64
        c.append(int((_cos(ang) * (1 << twf)).to_integral_value(ROUND_HALF_EVEN)))
        s.append(int((_sin(ang) * (1 << twf)).to_integral_value(ROUND_HALF_EVEN)))
    return c, s


def words(c, s, twf):
    w = twf + 2
    m = (1 << w) - 1
    return [((c[t] & m) << w) | (s[t] & m) for t in range(32)]


def read_rom(fn):
    with open(fn) as f:
        return [int(l.split('//')[0], 16) for l in f if l.split('//')[0].strip()]


def write_rom(fn, ws, twf, note):
    nd = (2 * (twf + 2) + 3) // 4
    with open(fn, 'w') as f:
        f.write('// %s - %s\n' % (os.path.basename(fn), note))
        f.write('// FFT-Drehfaktoren: Adresse k = 0..31, Wort = {cos, sin}(2 pi k/64) je s%d.%d\n' % (twf + 2, twf))
        f.write('// WIDTH=%d DEPTH=32\n' % (2 * (twf + 2)))
        for w in ws:
            f.write(('%0' + str(nd) + 'x\n') % w)


def main(a):
    mode = a[1]
    rom = a[2]
    twf = int(a[3])
    if mode == 'gen':
        c, s = fft64.twiddle_table(twf)
        write_rom(rom, words(c, s, twf), twf, 'aus model/hnap_fxp/fft64.twiddle_table(%d) (tb/ap14/ap14_tw.py)' % twf)
        return 0
    if mode == 'check':
        got = read_rom(rom)
        wm = words(*fft64.twiddle_table(twf), twf)
        wi = words(*indep(twf), twf)
        d_model = sum(1 for x, y in zip(got, wm) if x != y) + abs(len(got) - 32)
        d_indep = sum(1 for x, y in zip(got, wi) if x != y) + abs(len(got) - 32)
        with open(a[4], 'w') as f:
            f.write('N_WORDS=%d\nDIFF_MODEL=%d\nDIFF_INDEP=%d\n' % (len(got), d_model, d_indep))
        print('%s: %d Worte, Abweichungen Model %d, unabhaengig %d' % (rom, len(got), d_model, d_indep))
        return 0 if (len(got) == 32 and d_model == 0 and d_indep == 0) else 1
    if mode == 'mut':
        vvp, stim, work, meas = a[4], a[5], a[6], a[7]
        jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 8
        os.makedirs(work, exist_ok=True)
        base = read_rom(rom)
        nbit = 2 * (twf + 2)

        def run(tag, ws):
            fn = os.path.join(work, tag + '.hex')
            write_rom(fn, ws, twf, 'Mutation ' + tag)
            r = subprocess.run(['vvp', '-n', vvp, '+stim_hex=%s.stim.hex' % stim, '+cmp_exp=%s.exp.hex' % stim,
                                '+ovf_exp=%s.ovf.hex' % stim, '+out_hex=%s.out' % fn[:-4], '+ovf_hex=%s.ovf' % fn[:-4],
                                '+tb_rpt=%s.rpt' % fn[:-4], '+tw_override=%s' % fn],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for e in ('.hex', '.out', '.ovf', '.rpt'):
                try:
                    os.remove(fn[:-4] + e)
                except OSError:
                    pass
            return tag, r.returncode

        _, rc0 = run('base', base)
        tasks = []
        for t in range(32):
            for b in range(nbit):
                ws = list(base)
                ws[t] ^= 1 << b
                tasks.append(('t%02d_b%02d' % (t, b), ws))
        with ThreadPoolExecutor(jobs) as ex:
            res = list(ex.map(lambda x: run(*x), tasks))
        undet = [tag for tag, rc in res if rc == 0]
        with open(meas, 'w') as f:
            f.write('BASE_RC=%d\nN_MUT=%d\nN_UNDETECTED=%d\n' % (rc0, len(res), len(undet)))
            f.write('UNDETECTED=%s\n' % ','.join(undet[:40]))
        print('Mutationstest %s: Basis rc=%d, %d Mutationen, %d unerkannt' % (rom, rc0, len(res), len(undet)))
        return 0 if (rc0 == 0 and not undet and len(res) == 32 * nbit) else 1
    raise SystemExit('Modus gen|check|mut')


if __name__ == '__main__':
    sys.exit(main(sys.argv))
