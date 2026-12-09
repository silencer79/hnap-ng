#!/usr/bin/env python3
"""
ap21_check.py - Vergleich eines Laufs von tb_ap21.v mit den Erwartungswerten (AP-21).

    ap21_check.py <laufverzeichnis> [--out <res.json>] [--ccast <datei>]

Liest exp.json (ap21_prep.py), out.txt, s6.txt, job.txt, sum.txt (und fft.txt) und schreibt Messwerte als JSON.
Bewertet wird in run_ap21.py; dieses Skript zaehlt nur.
  Ebene A (C-Vektoren):  s6 exakt (round(s6 * 8196 * 256) je Bin ausserhalb der Altzellen-Maske),
                         s7 |dI16|, I12-Anteil, Praeambelsymbole exakt, Symbolart gegen die Kopfzeile
  Ebene B (Model):       IFFT-Eingang und alle 68 Abtastwerte je Symbol exakt, Saettigungsmarke je Abtastwert
  Wandlung:              Ausgang aus den IFFT-Ausgangswerten des RTL (fft.txt) nach der C-Regel
                         (Abschneiden zur Null, Saettigung) bzw. gegen das Ergebnis des C-Programms
                         ap21_ccast (--ccast: Datei mit "I Q" je IFFT-Ausgangswert, (int16_t)-Cast)
"""
import json
import os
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


def read_rows(fn):
    return [tuple(int(x) for x in l.split()) for l in open(fn) if l.strip()]


def read_blocks(fn):
    """'# <auftrag>' + Zeilen; Rueckgabe {auftrag: [zeilen]}, Zahl doppelter Auftraege."""
    out = {}
    cur = None
    dup = 0
    if not os.path.exists(fn):
        return out, 0
    for l in open(fn):
        if l.startswith('#'):
            j = int(l[1:])
            dup += j in out
            cur = out.setdefault(j, [])
            del cur[:]
        elif l.strip():
            cur.append(tuple(int(x) for x in l.split()))
    return out, dup


def conv_sat(v):
    """Regel des RTL ohne tx_wrap: Abschneiden zur Null (x / 2^8), Saettigung auf s16."""
    t = abs(v) >> 8
    t = -t if v < 0 else t
    return max(-32768, min(32767, t)), int(not (-32768 <= t <= 32767))


def check(rundir, ccast=None):
    exp = json.load(open(os.path.join(rundir, 'exp.json')))
    meta = exp['meta']
    syms = exp['syms']
    nsym = meta['nsym']
    R = dict(name=meta['name'], nsym=nsym, level_a=meta['level_a'], wrap=meta['wrap'], stat=meta['stat'],
             model_sat=meta['model_sat'], model_fft_ovf=meta['model_fft_ovf'])
    sm = read_kv(os.path.join(rundir, 'sum.txt'))
    R['sum'] = sm
    R['finished'] = sm.get('FINISHED', 0)
    if not R['finished']:
        return R
    out = read_rows(os.path.join(rundir, 'out.txt'))
    s6, s6dup = read_blocks(os.path.join(rundir, 's6.txt'))
    fft, fftdup = read_blocks(os.path.join(rundir, 'fft.txt'))
    cc = read_rows(ccast) if ccast else None
    jobs = {}
    jobdup = 0
    for l in open(os.path.join(rundir, 'job.txt')):
        t = [int(x) for x in l.split()]
        jobdup += t[0] in jobs
        jobs[t[0]] = t[1:]
    c = dict(out_n=len(out), out_short=int(len(out) < (nsym + 1) * 68), leadin_bad=0, n_bad=0,
             kind_bad=0, hdr_bad=0, taken_bad=0, s6_missing=0, s6_extra=s6dup + jobdup + fftdup,
             s6a_n=0, s6a_bad=0, s6a_pilot=0, s6a_pilot_bad=0, s6a_masked=0, s6a_syms=0, s6_pre_syms=0,
             s6b_n=0, s6b_bad=0, s6b_syms=0,
             s7b_n=0, s7b_bad=0, s7b_syms=0, satb_n=0, satb_bad=0, sat_dut=0, sat_exp=0,
             s7a_n=0, s7a_max=0, s7a_d16=0, s7a_d12=0, s7a_masked_vals=0, s7a_masked_syms=0, s7a_gt1=0,
             pre_syms=0, pre_n=0, pre_bad=0,
             conv_n=0, conv_bad=0, conv_satflag_bad=0, clip_vals=0, clip_syms=0, fft_model_bad=0,
             cc_n=0, cc_bad=0, cc_wrapped=0, fft_missing=0,
             zero_syms=0, zero_bad=0, n_kind=[0, 0, 0], lat_ifft_max=0, lat_ifft_min=1 << 30, lat_other_max=0,
             pn_sf_checked=0, a12_per_set=0.0)
    if c['out_short']:
        R['cmp'] = c
        return R
    # Abtastzaehler: Strom beginnt mit sym_start, n = 0...67 je Periode
    for i, v in enumerate(out[:(nsym + 1) * 68]):
        c['n_bad'] += v[3] != i % 68
    c['leadin_bad'] = sum(1 for v in out[0:68] if v[:3] != (0, 0, 0))
    pn_sf = set()
    cc_ptr = 0
    for j, e in enumerate(syms):
        seg = out[68 * (j + 1): 68 * (j + 2)]
        job = jobs.get(j)
        if e['taken'] == -1:                              # kein Auftrag gestellt
            c['kind_bad'] += job is not None
            kind = 0
        else:
            if job is None:
                c['kind_bad'] += 1
                continue
            kind, pre, lat, taken = job
            c['kind_bad'] += (kind != e['kind']) or (kind == 2 and pre != e['pre'])
            c['taken_bad'] += taken != (1 if e['taken'] == 1 else 0)
            c['n_kind'][kind] += 1
            if kind == 1:
                c['lat_ifft_max'] = max(c['lat_ifft_max'], lat)
                c['lat_ifft_min'] = min(c['lat_ifft_min'], lat)
            else:
                c['lat_other_max'] = max(c['lat_other_max'], lat)
        # Symbolart gegen die Kopfzeile der C-Vektoren
        ct = e['ctype']
        if ct in ('S0a', 'S0b', 'S1'):
            c['hdr_bad'] += not (kind == 2 and ('S0a', 'S0b', 'S1')[e['pre']] == ct)
        elif ct in ('zero', 'unwritten'):
            c['hdr_bad'] += kind != 0
        elif ct == 'pilot':
            c['hdr_bad'] += kind != 1
        else:                                             # nopilot: IFFT oder (leeres Symbol) NULL
            c['hdr_bad'] += kind == 2
        # IFFT-Eingang
        if kind == 1:
            x = s6.get(j)
            if x is None or len(x) != 64:
                c['s6_missing'] += 1
                continue
        else:
            c['s6_extra'] += j in s6
            x = [(0, 0)] * 64
        if kind == 2:
            c['s6_pre_syms'] += 1
        else:
            c['s6b_syms'] += 1
            c['s6b_n'] += 64
            c['s6b_bad'] += sum(1 for k in range(64) if tuple(e['xm'][k]) != x[k])
            if meta['level_a'] and ct != 'unwritten':
                c['s6a_syms'] += 1
                for k in range(64):
                    if e['cmask'][k]:
                        c['s6a_masked'] += 1
                        continue
                    xc = tuple(e['xc'][k])
                    c['s6a_n'] += 1
                    bad = xc != x[k]
                    c['s6a_bad'] += bad
                    if k in PILOT_BINS and ct == 'pilot' and xc[1] == 0 and abs(xc[0]) == 331751:
                        c['s6a_pilot'] += 1
                        c['s6a_pilot_bad'] += bad
                        pn_sf.add(e['sf'])
        # Abtastwerte, Ebene B (Werte und Saettigungsmarke)
        zero = e['zero_exp'] or kind == 0
        em = [(0, 0)] * 68 if e['zero_exp'] else [tuple(v) for v in e['s7m']]
        es = [0] * 68 if zero else e['satm']
        c['s7b_syms'] += 1
        c['s7b_n'] += 136
        c['s7b_bad'] += sum((a[0] != b[0]) + (a[1] != b[1]) for a, b in zip(seg, em))
        c['satb_n'] += 68
        c['satb_bad'] += sum(1 for a, s in zip(seg, es) if a[2] != s)
        c['sat_dut'] += sum(a[2] for a in seg)
        c['sat_exp'] += sum(es)
        if zero:
            c['zero_syms'] += 1
            c['zero_bad'] += sum(1 for v in seg if v[:3] != (0, 0, 0))
        # Abtastwerte, Ebene A
        if meta['level_a'] and not e['zero_exp']:
            if e['smask']:
                c['s7a_masked_syms'] += 1
                c['s7a_masked_vals'] += 136
            else:
                ec = [tuple(v) for v in e['s7c']]
                for a, b in zip(seg, ec):
                    for u, v in ((a[0], b[0]), (a[1], b[1])):
                        d = abs(u - v)
                        c['s7a_n'] += 1
                        c['s7a_max'] = max(c['s7a_max'], d)
                        c['s7a_d16'] += d != 0
                        c['s7a_gt1'] += d > 1
                        c['s7a_d12'] += (u >> 4) != (v >> 4)
                if kind == 2:
                    c['pre_syms'] += 1
                    c['pre_n'] += 136
                    c['pre_bad'] += sum((a[0] != b[0]) + (a[1] != b[1]) for a, b in zip(seg, ec))
        # Ausgangswandlung aus den IFFT-Ausgangswerten des RTL (nur mit fft.txt)
        if fft and kind == 1:
            f = fft.get(j)
            if f is None or len(f) != 64:
                c['fft_missing'] += 1
            else:
                clipped = False
                for n in range(68):
                    a = seg[n]
                    re, im = f[(n + 60) % 64]
                    (ri, si), (rq, sq) = conv_sat(re), conv_sat(im)
                    if not meta['wrap']:
                        c['conv_n'] += 2
                        c['conv_bad'] += (a[0] != ri) + (a[1] != rq)
                    c['conv_satflag_bad'] += a[2] != (si | sq)
                    if si or sq:
                        c['clip_vals'] += si + sq
                        clipped = True
                    if raw_ok(e):
                        c['fft_model_bad'] += (re, im) != tuple(e['raw'][n])
                c['clip_syms'] += clipped
                if cc is not None:
                    blk = cc[cc_ptr:cc_ptr + 64]
                    cc_ptr += 64
                    for n in range(68):
                        a = seg[n]
                        ci, cq = blk[(n + 60) % 64]
                        c['cc_n'] += 2
                        c['cc_bad'] += (a[0] != ci) + (a[1] != cq)
                        re, im = f[(n + 60) % 64]
                        c['cc_wrapped'] += (conv_sat(re)[0] != ci) + (conv_sat(im)[0] != cq)
    if cc is not None and cc_ptr != len(cc):
        c['cc_bad'] += abs(len(cc) - cc_ptr) + 1
    c['pn_sf_checked'] = len(pn_sf)
    c['a12_per_set'] = (c['s7a_d12'] / c['s7a_n']) if c['s7a_n'] else 0.0
    R['cmp'] = c
    return R


def raw_ok(e):
    return e.get('raw') is not None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cc = argv[argv.index('--ccast') + 1] if '--ccast' in argv else None
    R = check(argv[1], cc)
    dst = argv[argv.index('--out') + 1] if '--out' in argv else os.path.join(argv[1], 'res.json')
    json.dump(R, open(dst, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
