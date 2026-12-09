#!/usr/bin/env python3
"""
ap24_sum.py - Zusammenfassung über alle Sätze (tb/ap24): Zähler aus den Model-Infodateien (<vec>/<satz>.info) und
Budget-/Taktzahlen aus den Statistikdateien der Testbench (<sim>/<satz>.m<0|1>.stat).

  ap24_sum.py <vec-verz> <sim-verz> <satz>[:pi] ...
Ausgabe KEY=VALUE auf stdout; Exit-Code 0 nur, wenn in keinem Lauf eine Budget-/Protokollverletzung gezählt wurde
und jede Statistikdatei vollständig ist.
"""
import os
import sys

SUM = ['SAMPLES', 'EVENTS', 'SEEK', 'DETECT', 'S0A', 'S0B', 'S1', 'S1_RESET', 'ACQ', 'FILT', 'IDX_WRAP', 'SEEK_E0',
       'TAU_PI', 'TAU_MPI', 'THR_SETS', 'DISCARDED', 'LIM_EXPIRED', 'RESYNC', 'RA_WIN', 'STARTS', 'STOPS', 'RUNS']
VIOL = ['JOB_NOT_OK', 'ACQ_LATE', 'WIN_ERR', 'FFT_OVF', 'PROTO_ERR']
KIND = ['SEEK', 'S0A', 'S0B', 'S1']


def kv(fn):
    d = {}
    for l in open(fn):
        l = l.strip()
        if '=' in l:
            k, v = l.split('=', 1)
            d[k] = int(v)
    return d


def main(argv):
    vec, sim, sets = argv[1], argv[2], [s.split(':')[0] for s in argv[3:]]
    t = dict((k, 0) for k in SUM)
    t.update(E_MIN=99, E_MAX=-1, DTAU_MIN=99, DTAU_MAX=-99, TRY_MAX=0, SETS=len(sets))
    for k in VIOL:
        t['TOTAL_' + k] = 0
    ok = True
    for m in (0, 1):
        t['CYCLES_M%d' % m] = 0
        t['MAX_ACQ_LAG_SMP_M%d' % m] = 0
        t['MAX_ACQ_CLK_M%d' % m] = 0
        for j, k in enumerate(KIND):
            t['MAX_DUR_%s_M%d' % (k, m)] = 0
            t['MIN_DUR_%s_M%d' % (k, m)] = 10 ** 9
            t['MAX_LAG_%s_M%d' % (k, m)] = 0
            t['MAX_CLK_%s_M%d' % (k, m)] = 0
    for s in sets:
        info = kv(os.path.join(vec, s + '.info'))
        for k in SUM:
            t[k] += info.get(k, 0)
        if info['EVENTS']:
            t['E_MIN'] = min(t['E_MIN'], info['E_MIN'])
            t['E_MAX'] = max(t['E_MAX'], info['E_MAX'])
        if info['S0B']:
            t['DTAU_MIN'] = min(t['DTAU_MIN'], info['DTAU_MIN'])
            t['DTAU_MAX'] = max(t['DTAU_MAX'], info['DTAU_MAX'])
        t['TRY_MAX'] = max(t['TRY_MAX'], info['TRY_MAX'])
        for m in (0, 1):
            fn = os.path.join(sim, '%s.m%d.stat' % (s, m))
            if not os.path.exists(fn):
                ok = False
                continue
            st = kv(fn)
            if st.get('DONE') != 1:
                ok = False
            for k in VIOL:
                t['TOTAL_' + k] += st.get(k, 0)
            t['CYCLES_M%d' % m] += st['CYCLES']
            t['MAX_ACQ_LAG_SMP_M%d' % m] = max(t['MAX_ACQ_LAG_SMP_M%d' % m], st['MAX_ACQ_LAG_SMP'])
            t['MAX_ACQ_CLK_M%d' % m] = max(t['MAX_ACQ_CLK_M%d' % m], st['MAX_ACQ_CLK'])
            for j, k in enumerate(KIND):
                if st['N_K%d' % j] == 0:
                    continue
                t['MAX_DUR_%s_M%d' % (k, m)] = max(t['MAX_DUR_%s_M%d' % (k, m)], st['MAX_DUR_K%d' % j])
                t['MIN_DUR_%s_M%d' % (k, m)] = min(t['MIN_DUR_%s_M%d' % (k, m)], st['MIN_DUR_K%d' % j])
                t['MAX_LAG_%s_M%d' % (k, m)] = max(t['MAX_LAG_%s_M%d' % (k, m)], st['MAX_LAG_K%d' % j])
                t['MAX_CLK_%s_M%d' % (k, m)] = max(t['MAX_CLK_%s_M%d' % (k, m)], st['MAX_CLK_K%d' % j])
    for k in sorted(t):
        print('%s=%d' % (k, t[k]))
    if any(t['TOTAL_' + k] for k in VIOL):
        ok = False
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
