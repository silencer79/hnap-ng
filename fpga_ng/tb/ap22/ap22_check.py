#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap22_check.py - Vergleich eines Laufs von tb_ap22.v mit den Sollwerten von ap22_prep.py (AP-22).

    ap22_check.py <laufverzeichnis> <prep-verzeichnis> [--inject <hnap_vecdump>] [--out <res.json>]

Zaehlt nur (bewertet wird in run_ap22.py):
  Strom     je Symbol K < kend genau 68 Abtastwerte mit n = 0...67 (Ausnahme: Symbole an einem Sprung der Sendezeitbasis
            ausserhalb des Vektorfensters, gemeldet); je Symbol ein Symbol-Auftrag
  Ebene B   IFFT-Eingang (64 Bins) und Abtastwerte (68 x I/Q) je Symbol exakt gegen model/hnap_fxp/tx.py
  Ebene A   im Vektorfenster: IFFT-Eingang = round(s6 * 8196 * 256) ausserhalb der Altzellen-Maske, Abtastwerte gegen
            s7_time_i16 |dI16| <= 1 ausserhalb maskierter Symbole, Praeambelsymbole exakt, I12-Anteil
  Register  LOG-Werte der Software gegen die Erwartung (Maske)
  Latch     Latch-Punkte mit lat_need = 1 ohne COMMIT
  C-RX      (--inject, nur DL) die HDL-Abtastwerte des Vektorfensters (und bei dl_mix verlaengert um X1...X3) als I12
            (I16 >> 4) in den unveraenderten C-Empfaenger (hnap_vecdump inject); dessen summary.txt
"""
import json
import os
import subprocess
import sys

PILOT_BINS = (2, 7, 12, 17, 46, 51, 56, 61)


def read_kv(fn):
    d = {}
    if os.path.exists(fn):
        for l in open(fn):
            if '=' in l:
                k, v = l.strip().split('=', 1)
                d[k] = int(v)
    return d


def read_smp(fn):
    out = {}
    order = []
    for l in open(fn):
        t = l.split()
        if len(t) != 7:
            continue
        key = (int(t[0]), int(t[1]))
        if key not in out:
            out[key] = []
            order.append(key)
        out[key].append((int(t[2]), int(t[3]), int(t[4]), int(t[5]), int(t[6])))
    return out, order


def read_s6(fn):
    out = {}
    dup = 0
    cur = None
    for l in open(fn):
        if l.startswith('#'):
            t = l[1:].split()
            cur = (int(t[0]), int(t[1]))
            dup += cur in out
            out[cur] = []
        elif l.strip():
            a, b = l.split()
            out[cur].append((int(a), int(b)))
    return out, dup


def read_ord(fn):
    out = {}
    dup = 0
    for l in open(fn):
        t = l.split()
        if len(t) < 6:
            continue
        key = (int(t[0]), int(t[1]))
        dup += key in out
        out[key] = dict(send=int(t[2]), cells=int(t[3]), ent=int(t[4], 16), cyc=int(t[5]))
    return out, dup


def read_log(fn):
    logs = {}
    for l in open(fn):
        t = l.split()
        if t and t[0] == 'LOG':
            logs[int(t[1])] = (int(t[2], 16), int(t[3], 16))
    return logs


def run_inject(vecdump, smp, keys, workdir, assign, expect):
    """HDL-Strom (Symbole keys) als I12 in den C-Empfaenger."""
    os.makedirs(workdir, exist_ok=True)
    fin = os.path.join(workdir, 'hdl_rxin_i12.txt')
    n = 0
    with open(fin, 'w') as f:
        for k, s in keys:
            f.write('# sf=%d sym=%d len=68\n' % (k, s))
            for v in smp[(k, s)]:
                f.write('%d %d\n' % (v[1] >> 4, v[2] >> 4))
                n += 1
    out = os.path.join(workdir, 'out')
    os.makedirs(out, exist_ok=True)
    r = subprocess.run([vecdump, 'inject', out, '--in', fin, '--assign', assign, '--expect', expect],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    with open(os.path.join(workdir, 'inject.log'), 'wb') as f:
        f.write(r.stdout)
    summ = {}
    sf = os.path.join(out, 'summary.txt')
    if os.path.exists(sf):
        for l in open(sf):
            t = l.split()
            if len(t) == 2:
                try:
                    summ[t[0]] = int(t[1])
                except ValueError:
                    pass
    summ['rc'] = r.returncode
    summ['samples_fed'] = n
    return summ


def check(rundir, prepdir, vecdump=None):
    exp = json.load(open(os.path.join(prepdir, 'exp.json')))
    meta = exp['meta']
    R = dict(meta={k: v for k, v in meta.items() if k != 'logs'})
    sm = read_kv(os.path.join(rundir, 'o.sum'))
    R['sum'] = sm
    if not sm.get('FINISHED'):
        R['finished'] = 0
        return R
    R['finished'] = 1
    smp, order = read_smp(os.path.join(rundir, 'o.smp'))
    s6, s6dup = read_s6(os.path.join(rundir, 'o.s6'))
    ords, orddup = read_ord(os.path.join(rundir, 'o.ord'))
    logs = read_log(os.path.join(rundir, 'o.log'))
    k0, nsf, kend = meta['k0'], meta['nsf'], meta['kend']
    inwin = lambda k: k0 <= k < k0 + nsf
    c = dict(syms=0, syms_win=0, len_bad=0, len_bad_win=0, len_bad_nonzero=0, len_bad_list=[], missing_syms=0,
             ord_missing=0, ord_missing_win=0, ord_dup=orddup, s6_dup=s6dup, s6_extra=0,
             s6b_n=0, s6b_bad=0, s6b_bad_syms=0, s7b_n=0, s7b_bad=0, s7b_bad_syms=0, satb_bad=0,
             s6a_syms=0, s6a_n=0, s6a_bad=0, s6a_masked=0, pilot_n=0, pilot_bad=0, pn_sf=0,
             s7a_syms=0, s7a_n=0, s7a_max=0, s7a_d16=0, s7a_gt1=0, s7a_d12=0, s7a_masked_syms=0,
             pre_syms=0, pre_n=0, pre_bad=0, ifft_syms=0, zero_syms=0, zero_bad=0, kind_bad=0,
             sent_syms_win=0, sent_syms_out=0, sat_dut=0, sent_list=[])
    pn_sf = set()
    sent_by_k = {}
    for e in exp['syms']:
        key = (e['k'], e['s'])
        c['syms'] += 1
        win = inwin(e['k'])
        c['syms_win'] += win
        seg = smp.get(key)
        if seg is None:
            c['missing_syms'] += 1
            continue
        ns = [v[0] for v in seg]
        if ns != list(range(68)):
            c['len_bad'] += 1
            c['len_bad_win'] += win
            if any(v[1] or v[2] for v in seg):
                c['len_bad_nonzero'] += 1
            if len(c['len_bad_list']) < 20:
                c['len_bad_list'].append([e['k'], e['s'], len(seg)])
            seg = [v for v in seg if v[0] < 68][:68]
        if key not in ords and not (e['k'] == 0 and e['s'] == 0):
            c['ord_missing'] += 1
            c['ord_missing_win'] += win
        o = ords.get(key)
        x = s6.get(key)
        if x is not None:
            c['ifft_syms'] += 1
            if e['kind'] != 1:
                c['kind_bad'] += 1
        else:
            x = [(0, 0)] * 64
            if e['kind'] == 1 and any(v != [0, 0] for v in e['xm']):
                c['kind_bad'] += 1
        sent = any(v[1] or v[2] for v in seg)
        if sent:
            sent_by_k[e['k']] = sent_by_k.get(e['k'], 0) + 1
            if len(c['sent_list']) < 32:
                c['sent_list'].append([e['k'], e['s']])
            if win:
                c['sent_syms_win'] += 1
            else:
                c['sent_syms_out'] += 1
        # Ebene B
        c['s6b_n'] += 64
        bad = sum(1 for k in range(64) if tuple(e['xm'][k]) != tuple(x[k]))
        c['s6b_bad'] += bad
        c['s6b_bad_syms'] += bad > 0
        c['s7b_n'] += 136
        bad = sum((a[1] != b[0]) + (a[2] != b[1]) for a, b in zip(seg, e['m'])) + 2 * abs(68 - len(seg))
        c['s7b_bad'] += bad
        c['s7b_bad_syms'] += bad > 0
        c['satb_bad'] += sum(1 for v, t in zip(seg, e['satm']) if v[3] != t)
        c['sat_dut'] += sum(v[3] for v in seg)
        if e['mtype'] == 'zero' or all(v == [0, 0] for v in e['m']):
            c['zero_syms'] += 1
            c['zero_bad'] += sum(1 for v in seg if v[1] or v[2])
        # Ebene A
        a = e.get('a')
        if a is not None:
            ct = a['ctype']
            if ct not in ('S0a', 'S0b', 'S1', 'unwritten'):
                c['s6a_syms'] += 1
                for k in range(64):
                    if a['cmask'][k]:
                        c['s6a_masked'] += 1
                        continue
                    xc = tuple(a['xc'][k])
                    c['s6a_n'] += 1
                    b = xc != tuple(x[k])
                    c['s6a_bad'] += b
                    if k in PILOT_BINS and ct == 'pilot' and xc[1] == 0 and abs(xc[0]) == 331751:
                        c['pilot_n'] += 1
                        c['pilot_bad'] += b
                        pn_sf.add(e['k'])
            if a['smask']:
                c['s7a_masked_syms'] += 1
            else:
                c['s7a_syms'] += 1
                for v, w in zip(seg, a['s7c']):
                    for u, t in ((v[1], w[0]), (v[2], w[1])):
                        d = abs(u - t)
                        c['s7a_n'] += 1
                        c['s7a_max'] = max(c['s7a_max'], d)
                        c['s7a_d16'] += d != 0
                        c['s7a_gt1'] += d > 1
                        c['s7a_d12'] += (u >> 4) != (t >> 4)
                if ct in ('S0a', 'S0b', 'S1'):
                    c['pre_syms'] += 1
                    c['pre_n'] += 136
                    c['pre_bad'] += sum((v[1] != w[0]) + (v[2] != w[1]) for v, w in zip(seg, a['s7c']))
    ekeys = set((e['k'], e['s']) for e in exp['syms'])
    c['s6_extra'] = sum(1 for key in s6 if key not in ekeys)
    # PTT (Antwort la_on auf die Vorschau): UE - gesendetes Symbol vollstaendig unter PTT, PTT aus, wenn im Umkreis von
    # zwei Symbolen nichts gesendet wird; BS - Automatik aus (ARCH §10), PTT immer aus
    seq = sorted(smp)
    sentk = [any(v[1] or v[2] for v in smp[key]) for key in seq]
    c['ptt_on_bad'] = 0
    c['ptt_off_bad'] = 0
    c['ptt_on_samples'] = 0
    for i, key in enumerate(seq):
        pv = [v[4] for v in smp[key]]
        c['ptt_on_samples'] += sum(pv)
        if meta['mode'] == 'dl':
            c['ptt_off_bad'] += sum(pv)
            continue
        if sentk[i]:
            c['ptt_on_bad'] += sum(1 for v in pv if not v)
        elif not any(sentk[max(0, i - 2):i + 3]):
            c['ptt_off_bad'] += sum(pv)
    c['pn_sf'] = len(pn_sf)
    c['a12_frac'] = (c['s7a_d12'] / c['s7a_n']) if c['s7a_n'] else 0.0
    c['sent_by_k'] = {str(k): v for k, v in sorted(sent_by_k.items())}
    # Strom ausserhalb der Erwartung (K < kend, aber nicht in exp) gibt es nicht: exp deckt 0...kend-1 ab
    c['extra_syms'] = sum(1 for key in smp if key[0] < 0 or key[0] >= kend)
    # Register
    lg = dict(n=0, bad=0, missing=0, rows=[])
    for tag, addr, val, mask in exp['meta']['logs']:
        lg['n'] += 1
        got = logs.get(tag)
        if got is None:
            lg['missing'] += 1
            lg['rows'].append([tag, addr, None, val, mask])
            continue
        ok = got[0] == addr and (got[1] & mask) == (val & mask)
        lg['bad'] += not ok
        lg['rows'].append([tag, addr, got[1], val, mask])
    R['logs'] = lg
    # Latch-Punkte
    lat = dict(n=0, miss=0, need=0, bs_bad=0)
    for l in open(os.path.join(rundir, 'o.lat')):
        t = l.split()
        if len(t) != 7:
            continue
        k, par, mask, ucs, last, need, took = int(t[0]), int(t[1]), int(t[2], 16), int(t[3]), int(t[4]), int(t[5]), int(t[6])
        lat['n'] += 1
        lat['need'] += need
        lat['miss'] += need and not took
        if meta['mode'] == 'dl':
            lat['bs_bad'] += not (mask == 0x1F and last == 1 and par == k % 2 and need == (1 if k >= k0 else 0))
    R['lat'] = lat
    # Coder
    cod = dict(n=0, err=0, max={}, kinds={})
    for l in open(os.path.join(rundir, 'o.cod')):
        t = l.split()
        if len(t) != 6:
            continue
        kind, mcs, dt, err = int(t[0]), int(t[1]), int(t[4]), int(t[5])
        cod['n'] += 1
        cod['err'] += err
        key = '%d:%d' % (kind, mcs if kind in (0, 3) else 0)
        cod['max'][key] = max(cod['max'].get(key, 0), dt)
        cod['kinds'][str(kind)] = cod['kinds'].get(str(kind), 0) + 1
    R['cod'] = cod
    R['cmp'] = c
    # C-Empfaenger
    if vecdump and meta['scen'].startswith('dl:'):
        inj = os.path.join(prepdir, 'inject')
        setdir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'ref',
                              'vectors', meta['scen'].split(':')[1])
        keys = [(k, s) for k in range(k0, k0 + nsf) for s in range(64)]
        if all(key in smp and len(smp[key]) == 68 for key in keys):
            R['inject'] = run_inject(vecdump, smp, keys, os.path.join(rundir, 'inject'),
                                     os.path.join(setdir, 'dl_assign.txt'), os.path.join(setdir, 's1_fecin_bytes.txt'))
            if meta['extras']:
                keys2 = [(k, s) for k in range(k0, k0 + nsf + 3) for s in range(64)]
                if all(key in smp and len(smp[key]) == 68 for key in keys2):
                    R['inject_ext'] = run_inject(vecdump, smp, keys2, os.path.join(rundir, 'inject_ext'),
                                                 os.path.join(inj, 'assign_ext.txt'), os.path.join(inj, 'expect_ext.txt'))
        else:
            R['inject'] = dict(rc=-1)
    return R


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    vd = argv[argv.index('--inject') + 1] if '--inject' in argv else None
    R = check(argv[1], argv[2], vd)
    dst = argv[argv.index('--out') + 1] if '--out' in argv else os.path.join(argv[1], 'res.json')
    json.dump(R, open(dst, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
