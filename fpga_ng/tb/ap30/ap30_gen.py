#!/usr/bin/env python3
"""ap30_gen.py - Stimuli und Sollwerte der Ratenwandler-Testbenches (AP-30).

  ap30_gen.py <ausgabeverzeichnis>

Schreibt je Test <name>_stim.hex, <name>_exp.hex (Sollwerte aus ap30_fir.py) und
layout.json (Lage der Abschnitte fuer ap30_check.py). Tests: rx, tx, loop7, loop0
(Schleife mit Dezimatorphase 7 bzw. 0). Fester Startwert, also reproduzierbar.

Stimulusworte:  rx    32 bit: [29] rst vor diesem Wert, [28:24] shift, [23:12] I, [11:0] Q
                tx    40 bit: [37] rst, [36:32] shift, [31:16] I, [15:0] Q
                loop  48 bit: [45] rst, [44:40] shift_rx, [36:32] shift_tx, [31:16] I, [15:0] Q
Sollworte:      36 bit: [32] sat, [31:16] I, [15:0] Q
"""
import json
import math
import os
import random
import sys

import ap30_fir as fir

C = fir.default_coef()
rnd = random.Random(0x4150_3330)


def sgn(v):
    return 1 if v >= 0 else -1


# ---------------------------------------------------------------- Abschnitte
def rx_segments(phase):
    """Liste (name, [(i, q, shift), ...]); jeder Abschnitt beginnt mit rst."""
    seg = []
    lo, hi = -2048, 2047
    for off in range(8):            # Impulse in allen 8 Lagen: jeder Koeffizient einzeln
        s = [(0, 0, 13)] * off + [(hi, lo, 13)] + [(0, 0, 13)] * (168 - off - 1)
        seg.append(('impuls%d' % off, s))
    seg.append(('zufall', [(rnd.randint(lo, hi), rnd.randint(lo, hi), 13) for _ in range(8000)]))
    # groesster Betrag: x[T-j] = Vollausschlag * sign(c[j]), T mod 8 = phase
    T = 128 + phase
    for name, sh, a, b in (('max_sat', 13, hi, lo), ('max_nosat', 14, hi, lo),
                           ('min_sat', 13, lo, hi), ('min_nosat', 14, lo, hi)):
        s = []
        for t in range(T + 9):
            j = T - t
            if 0 <= j <= 128:
                s.append((a if C[j] >= 0 else b, b if C[j] >= 0 else a, sh))
            else:
                s.append((0, 0, sh))
        seg.append((name, s))
    for sh in (13, 0, 5, 12, 14, 17, 20, 29, 31):
        seg.append(('dc_sh%d' % sh, [(hi, lo, sh)] * 200))
    seg.append(('zufall_shift', [(rnd.randint(lo, hi), rnd.randint(lo, hi), rnd.randint(0, 31))
                                 for _ in range(2000)]))
    for sh in (13, 17):
        seg.append(('klein_sh%d' % sh, [(rnd.randint(-3, 3), rnd.randint(-3, 3), sh)
                                        for _ in range(504)]))
    seg.append(('rest', [(rnd.randint(lo, hi), rnd.randint(lo, hi), 13) for _ in range(203)]))
    return seg


def tx_segments():
    seg = []
    lo, hi = -32768, 32767
    seg.append(('impuls', [(hi, lo, 14)] + [(0, 0, 14)] * 23))
    seg.append(('zufall', [(rnd.randint(lo, hi), rnd.randint(lo, hi), 14) for _ in range(3000)]))
    for p in range(8):              # groesster Betrag je Phase
        for name, sh in (('sat', 14), ('nosat', 15)):
            s = []
            for t in range(17):
                k = 16 - t
                cj = C[p + 8 * k] if p + 8 * k <= 128 else 0
                s.append((hi if cj >= 0 else lo, lo if cj >= 0 else hi, sh))
            seg.append(('max_p%d_%s' % (p, name), s))
    for sh in (14, 0, 13, 15, 16, 20, 30, 31):
        seg.append(('dc_sh%d' % sh, [(hi, lo, sh)] * 40))
    seg.append(('zufall_shift', [(rnd.randint(lo, hi), rnd.randint(lo, hi), rnd.randint(0, 31))
                                 for _ in range(1000)]))
    for sh in (14, 17):
        seg.append(('klein_sh%d' % sh, [(rnd.randint(-3, 3), rnd.randint(-3, 3), sh)
                                        for _ in range(300)]))
    return seg


NTONE = 20          # Toene k * 4 kHz, k = -20..20 (+-80 kHz)
TONE_N = 64         # Periode aller Toene in 256-kHz-Abtastwerten
TONE_AMP = 16000
DC_COMBOS = ((14, 13), (15, 13), (13, 14), (14, 14), (15, 12), (16, 11), (13, 13), (14, 12))
DC_I, DC_Q = 12000, -7008


def loop_segments():
    """Liste (name, [(i, q, shift_tx, shift_rx), ...])."""
    seg = []
    seg.append(('impuls', [(16384, -16384, 14, 13)] + [(0, 0, 14, 13)] * 99))
    s = []
    for k in range(-NTONE, NTONE + 1):
        for n in range(2 * TONE_N):
            ph = 2.0 * math.pi * k * n / TONE_N
            s.append((int(round(TONE_AMP * math.cos(ph))), int(round(TONE_AMP * math.sin(ph))), 14, 13))
    seg.append(('toene', s))
    for (st, sr) in DC_COMBOS:
        seg.append(('dc_tx%d_rx%d' % (st, sr), [(DC_I, DC_Q, st, sr)] * 64))
    seg.append(('zufall', [(rnd.randint(-32768, 32767), rnd.randint(-32768, 32767), 14, 13)
                           for _ in range(2000)]))
    seg.append(('zufall_shift', [(rnd.randint(-32768, 32767), rnd.randint(-32768, 32767),
                                  rnd.randint(10, 18), rnd.randint(9, 17)) for _ in range(1000)]))
    return seg


# ---------------------------------------------------------------- Dateien
def write_hex(path, words, digits, comment):
    with open(path, 'w') as f:
        f.write('// %s - erzeugt von tb/ap30/ap30_gen.py\n' % comment)
        for w in words:
            f.write('%0*x\n' % (digits, w))


def exp_words(out):
    return [(s << 32) | ((i & 0xffff) << 16) | (q & 0xffff) for (i, q, s) in out]


def gen_rx(outdir, layout, phase=7):
    stim, exp, lay = [], [], []
    for name, s in rx_segments(phase):
        x = [(i, q) for (i, q, _) in s]
        sh = [h for (_, _, h) in s]
        y = fir.rx_decim(C, x, sh, phase)
        lay.append({'name': name, 'in0': len(stim), 'nin': len(s), 'out0': len(exp), 'nout': len(y)})
        for n, (i, q, h) in enumerate(s):
            stim.append(((1 if n == 0 else 0) << 29) | (h << 24) | ((i & 0xfff) << 12) | (q & 0xfff))
        exp.extend(exp_words(y))
    write_hex(os.path.join(outdir, 'rx_stim.hex'), stim, 8, 'Stimulus hnap_rate_rx')
    write_hex(os.path.join(outdir, 'rx_exp.hex'), exp, 9, 'Sollwerte hnap_rate_rx (Python-FIR)')
    layout['rx'] = {'nstim': len(stim), 'nexp': len(exp), 'seg': lay}


def gen_tx(outdir, layout):
    stim, exp, lay = [], [], []
    for name, s in tx_segments():
        x = [(i, q) for (i, q, _) in s]
        sh = [h for (_, _, h) in s]
        y = fir.tx_interp(C, x, sh)
        lay.append({'name': name, 'in0': len(stim), 'nin': len(s), 'out0': len(exp), 'nout': len(y)})
        for n, (i, q, h) in enumerate(s):
            stim.append(((1 if n == 0 else 0) << 37) | (h << 32) | ((i & 0xffff) << 16) | (q & 0xffff))
        exp.extend(exp_words(y))
    write_hex(os.path.join(outdir, 'tx_stim.hex'), stim, 10, 'Stimulus hnap_rate_tx')
    write_hex(os.path.join(outdir, 'tx_exp.hex'), exp, 9, 'Sollwerte hnap_rate_tx (Python-FIR)')
    layout['tx'] = {'nstim': len(stim), 'nexp': len(exp), 'seg': lay}


def gen_loop(outdir, layout, segs, phase):
    stim, exp, lay = [], [], []
    for name, s in segs:
        x = [(i, q) for (i, q, _, _) in s]
        y, _ = fir.loop(C, x, [a for (_, _, a, _) in s], [b for (_, _, _, b) in s], phase)
        lay.append({'name': name, 'in0': len(stim), 'nin': len(s), 'out0': len(exp), 'nout': len(y)})
        for n, (i, q, a, b) in enumerate(s):
            stim.append(((1 if n == 0 else 0) << 45) | (b << 40) | (a << 32)
                        | ((i & 0xffff) << 16) | (q & 0xffff))
        exp.extend(exp_words(y))
    write_hex(os.path.join(outdir, 'loop%d_stim.hex' % phase), stim, 12, 'Stimulus Schleife, Phase %d' % phase)
    write_hex(os.path.join(outdir, 'loop%d_exp.hex' % phase), exp, 9,
              'Sollwerte Schleife, Phase %d (Python-FIR)' % phase)
    layout['loop%d' % phase] = {'nstim': len(stim), 'nexp': len(exp), 'seg': lay}


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    layout = {'ntone': NTONE, 'tone_n': TONE_N, 'tone_amp': TONE_AMP,
              'dc_combos': DC_COMBOS, 'dc_i': DC_I, 'dc_q': DC_Q}
    gen_rx(outdir, layout)
    gen_tx(outdir, layout)
    segs = loop_segments()
    gen_loop(outdir, layout, segs, 7)
    gen_loop(outdir, layout, segs, 0)
    # Verbundtest: 1500 Zufallswerte, halber Vollausschlag
    sysx = [(rnd.randint(-16384, 16383), rnd.randint(-16384, 16383)) for _ in range(1500)]
    write_hex(os.path.join(outdir, 'sys_stim.hex'), [((i & 0xffff) << 16) | (q & 0xffff) for (i, q) in sysx],
              8, 'Stimulus Verbundtest {I, Q}')
    layout['sys'] = {'nstim': len(sysx)}
    with open(os.path.join(outdir, 'layout.json'), 'w') as f:
        json.dump(layout, f, indent=1)


if __name__ == '__main__':
    main()
