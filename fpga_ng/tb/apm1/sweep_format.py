#!/usr/bin/env python3
"""
sweep_format.py - Messreihe zu docs/abweichungen/apm1.md: Anteil verschiedener I16-/I12-Werte gegen
s7_time_i16.txt in Abhängigkeit von Zellen-Nachkommabits F, IFFT-Breite DW und Drehfaktor-Nachkommabits TWF.
Nicht Teil von "make all". ul_mix läuft hier mit ue_no_clear (alle Symbole vergleichbar, keine Maske);
type=unwritten wird ausgelassen.

    python3 sweep_format.py
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
from hnap_fxp import tx, vecio   # noqa: E402

VEC = os.path.join(ROOT, 'ref', 'vectors')
SETS = ['dl_mix'] + ['dl_mcs%d' % i for i in range(7)] + ['ul_mix', 'ul_rach']
CONFIGS = [(6, 25, 16), (7, 25, 16), (8, 27, 16), (10, 29, 16), (6, 25, 17), (6, 25, 18), (6, 25, 22),
           (7, 25, 17), (7, 25, 18), (7, 25, 20), (8, 26, 17), (8, 27, 18), (8, 27, 20), (9, 28, 18), (12, 31, 30)]


def main():
    refs = {s: vecio.read_records(os.path.join(VEC, s, 's7_time_i16.txt'), vecio.INTS) for s in SETS}
    print('| F | DW | TWF | max abs(dI16) | I16 verschieden gesamt | I12 verschieden gesamt | größter I12-Anteil je Satz | Satz | FFT-Überläufe |')
    print('|---:|---:|---:|---:|---:|---:|---:|---|---:|')
    for F, DW, TWF in CONFIGS:
        fmt = tx.TxFormat('sweep', F, F + 12, DW, TWF)
        n = d16 = d12 = 0
        dmax = 0
        worst = (0.0, '')
        ovf = 0
        for s in SETS:
            r = tx.run_set(os.path.join(VEC, s), ue_no_clear=True, fmt=fmt)
            ovf += r['tx'].fft_ovf
            sn = sd12 = 0
            for (sf, sym, m), (h, d) in zip(r['syms'], refs[s]):
                if h['type'] == 'unwritten':
                    continue
                for (a, b), row in zip(m['i16'], d):
                    for x, y in ((a, row[0]), (b, row[1])):
                        sn += 1
                        e = abs(x - y)
                        d16 += e != 0
                        dmax = max(dmax, e)
                        sd12 += (x >> 4) != (y >> 4)
            n += sn
            d12 += sd12
            if sd12 / sn > worst[0]:
                worst = (sd12 / sn, s)
        print('| %d | %d | %d | %d | %.3f %% | %.4f %% | %.4f %% | %s | %d |'
              % (F, DW, TWF, dmax, 100.0 * d16 / n, 100.0 * d12 / n, 100 * worst[0], worst[1], ovf))
        sys.stdout.flush()


if __name__ == '__main__':
    main()
