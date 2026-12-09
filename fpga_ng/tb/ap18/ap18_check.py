#!/usr/bin/env python3
"""ap18_check.py - AP-18: Vergleich der RTL-Ausgabe (tb_ap18.v, +out_soft/+out_hard) mit den C-Vektoren
(Ebene C) und Pruefung der 127-Positionen des Vergleichsmodus. Kein Aufruf des Golden-Models: die Sollwerte
kommen aus ref/vectors, ref/vectors_ext und aus dem unveraenderten liquid-Demapper (demap_ref).

    ap18_check.py base <man> <out_soft> <ref/vectors>
        RTL (job_lce = 1) gegen r2_llr / b2_bs_llr (Datenslots) bzw. r3 / b3 (Steuerkanaele) an allen von der
        Referenz geschriebenen Positionen (< W): QPSK exakt, QAM |d| <= 1.
    ap18_check.py inj <man> <out_soft> <ref/vectors> <ref/vectors_ext>
        dieselbe RTL-Ausgabe gegen die inject-Saetze (r1/b1 bytegleich zur Basis, ungeschriebene Positionen
        definiert 127) OHNE Maske ueber die volle Laenge.
    ap18_check.py ext <man> <out_soft> <ref/vectors_ext>
        wie inj, fuer Saetze aus vectors_ext mit eigenem r1/b1 (Kanal mit Rauschen): |d| <= 1 fuer alle
        Modulationen (QPSK dort nicht exakt: Float-Eingang der Referenz, AP-M2 B3).
    ap18_check.py pos <man lce=1> <out lce=1> <man lce=0> <out lce=0>
        Positionen aus PLAN AP-18 / D09 §7.3 tragen mit job_lce = 1 den Wert 127, alle anderen Softbits sind
        in beiden Laeufen gleich.
    ap18_check.py dem <bps> <out_soft> <out_hard> <dem_X_llr.txt> <dem_X_sym.txt> <dem_X_in.txt> <liquid.txt>
        RTL gegen die Demapper-Vektoren aus AP-H1 (Referenz mit Float-Eingang) und gegen demap_ref (liquid
        auf dieselben s16.13-Zellen).
    ap18_check.py ident <bps> <out_soft> <out_hard> <liquid.txt>
        RTL gegen demap_ref bei identischem Eingang (Zufalls-/Durchlauf-/Schwellen-Zellen).
Ausgabe: eine Zeile "<PASS|FAIL> <messwerte>"; Exit-Code 0 nur bei PASS.
"""
import math
import os
import sys

import numpy as np

A2 = {4: 10, 6: 42, 8: 170}
# PLAN §3 AP-18 (woertlich): MCS -> (erste, letzte) Position mit 127
PLAN_POS = {0: (1006, 1007), 4: (3018, 3023), 5: (3012, 3015), 6: (4024, 4031)}
MODN = {2: 'QPSK', 4: 'QAM16', 6: 'QAM64', 8: 'QAM256'}


def read_hex(fn):
    return np.array([int(x, 16) for x in open(fn).read().split()], dtype=np.int64)


def read_man(fn):
    jobs = []
    for l in open(fn):
        t = l.split()
        d = {'idx': int(t[0])}
        for tok in t[1:]:
            if '=' in tok:
                k, v = tok.split('=', 1)
                d[k] = v
        for k in ('bps', 'nsoft', 'lce', 'ncells', 'soft_off', 'cell_off'):
            d[k] = int(d[k])
        for k in ('sf', 'sym', 'slot', 'mcs', 'w'):
            if k in d:
                d[k] = int(d[k])
        jobs.append(d)
    return jobs


def read_records(fn, keyf):
    """Vektordatei D09 §8.2 -> dict key -> np.array (dezimale Werte)."""
    out = {}
    h = None
    cur = []
    for l in open(fn):
        if l.startswith('#'):
            if h is not None:
                out[keyf(h)] = np.array(cur, dtype=np.int64)
            h = dict(t.split('=', 1) for t in l[1:].split() if '=' in t)
            cur = []
        elif l.strip():
            cur.append(int(l))
    if h is not None:
        out[keyf(h)] = np.array(cur, dtype=np.int64)
    return out


class RefSet:
    def __init__(self, d, side):
        if side == 'ue':
            kf = lambda h: (int(h['fed_sf']), int(h['fed_sym']))
            self.d2 = read_records(os.path.join(d, 'r2_llr.txt'), kf)
            self.d3 = read_records(os.path.join(d, 'r3_fecin_soft.txt'), kf)
        else:
            kf = lambda h: (int(h['sf']), int(h['sym']))
            self.d2 = read_records(os.path.join(d, 'b2_bs_llr.txt'), kf)
            self.d3 = read_records(os.path.join(d, 'b3_bs_fecin_soft.txt'), kf)

    def ref(self, j):
        k = (j['sf'], j['sym'])
        return self.d2.get(k) if j['kind'] in ('dlslot', 'ulslot') else self.d3.get(k)


def hist_add(hist, bps, delta):
    h = hist.setdefault(bps, {})
    v, c = np.unique(delta, return_counts=True)
    for a, b in zip(v.tolist(), c.tolist()):
        h[a] = h.get(a, 0) + b


def hist_text(hist):
    out = []
    for bps in sorted(hist):
        h = hist[bps]
        tot = sum(h.values())
        out.append('%s:n=%d,maxabs=%d,ne=%d' % (MODN[bps], tot, max(abs(d) for d in h), tot - h.get(0, 0)))
    return ' '.join(out)


def hist_ok(hist, qpsk_exact=True):
    ok = bool(hist)
    for bps, h in hist.items():
        lim = 0 if (bps == 2 and qpsk_exact) else 1
        ok = ok and all(abs(d) <= lim for d in h)
    return ok


def finish(ok, text):
    print('%s %s' % ('PASS' if ok else 'FAIL', text))
    sys.exit(0 if ok else 1)


def inj_name(name):
    return 'inj_bs_' + name if name.startswith('loop_') else 'inj_' + name


def cmd_chan(mode, man, outf, vec, ext=None):
    jobs = read_man(man)
    out = read_hex(outf)
    sets = {}
    hist = {}
    nchan = missing = tail = tail_bad = tail_ref127 = same_in = 0
    names = []
    for j in jobs:
        name = j['set']
        if name not in sets:
            names.append(name)
            if mode == 'base':
                d = os.path.join(vec, name)
            elif mode == 'inj':
                d = os.path.join(ext, inj_name(name))
                f = 'r1_rxfreq.txt' if j['side'] == 'ue' else 'b1_bs_rxfreq.txt'
                same_in += open(os.path.join(d, f), 'rb').read() == open(os.path.join(vec, name, f), 'rb').read()
            else:
                d = os.path.join(vec, name)
            sets[name] = RefSet(d, j['side'])
        ref = sets[name].ref(j)
        rtl = out[j['soft_off']:j['soft_off'] + j['nsoft']]
        if ref is None or len(ref) > j['nsoft'] or len(rtl) != j['nsoft']:
            missing += 1
            continue
        if j['kind'] in ('dlslot', 'ulslot') and len(ref) != j['nsoft']:
            missing += 1
            continue
        nchan += 1
        n = len(ref)
        w = min(j['w'], n)
        lim = w if mode == 'base' else n
        hist_add(hist, j['bps'], rtl[:lim] - ref[:lim])
        if w < n:
            tail += n - w
            tail_ref127 += int(np.sum(ref[w:n] == 127))
            tail_bad += int(np.sum(rtl[w:n] != 127))
    txt = 'saetze=%d kanaele=%d ohne_gegenstueck=%d %s positionen_ab_W=%d rtl_ne_127=%d ref_eq_127=%d' % (
        len(names), nchan, missing, hist_text(hist), tail, tail_bad, tail_ref127)
    ok = nchan > 0 and missing == 0 and tail_bad == 0 and hist_ok(hist, qpsk_exact=(mode != 'ext'))
    if mode == 'inj':
        txt += ' eingang_bytegleich=%d/%d' % (same_in, len(names))
        ok = ok and same_in == len(names) and tail_ref127 == tail
    if mode == 'ext':
        ok = ok and tail_ref127 == tail
    finish(ok, txt)


def cmd_pos(man1, out1f, man0, out0f):
    j1, j0 = read_man(man1), read_man(man0)
    o1, o0 = read_hex(out1f), read_hex(out0f)
    ok = len(j1) == len(j0) and len(o1) == len(o0)
    per = {m: [0, 0, 0, 0] for m in PLAN_POS}        # Kanaele, Positionen, davon 127 (lce=1), davon != 127 (lce=0)
    other_tail = other_bad = n_same = n_diff = 0
    for a, b in zip(j1, j0):
        if (a['set'], a['kind'], a['sf'], a['sym'], a['nsoft'], a['soft_off']) != (
                b['set'], b['kind'], b['sf'], b['sym'], b['nsoft'], b['soft_off']) or b['lce'] != 0:
            ok = False
            continue
        s1 = o1[a['soft_off']:a['soft_off'] + a['nsoft']]
        s0 = o0[a['soft_off']:a['soft_off'] + a['nsoft']]
        if a['kind'] in ('dlslot', 'ulslot') and a['mcs'] in PLAN_POS:
            lo, hi = PLAN_POS[a['mcs']]
            if hi != a['nsoft'] - 1 or a['lce'] != 1:
                ok = False
            first = lo
            p = per[a['mcs']]
            p[0] += 1
            p[1] += hi - lo + 1
            p[2] += int(np.sum(s1[lo:hi + 1] == 127))
            p[3] += int(np.sum(s0[lo:hi + 1] != 127))
        else:
            first = a['w']
            other_tail += a['nsoft'] - first
            other_bad += int(np.sum(s1[first:] != 127))
        n_same += first
        n_diff += int(np.sum(s1[:first] != s0[:first]))
    txt = []
    for m in sorted(per):
        p = per[m]
        txt.append('mcs%d:%d-%d:kanaele=%d,positionen=%d,rtl_lce1_eq_127=%d,rtl_lce0_ne_127=%d' % (
            m, PLAN_POS[m][0], PLAN_POS[m][1], p[0], p[1], p[2], p[3]))
        ok = ok and p[0] > 0 and p[2] == p[1] and p[3] > 0
    ok = ok and other_bad == 0 and n_diff == 0
    txt.append('uebrige_kanaele_positionen_ab_W=%d,ne_127=%d' % (other_tail, other_bad))
    txt.append('positionen_vor_W=%d,lce1_ne_lce0=%d' % (n_same, n_diff))
    finish(ok, ' '.join(txt))


def read_liquid(fn, bps):
    a = np.loadtxt(fn, dtype=np.int64).reshape(-1, bps + 1)
    return a[:, 0], a[:, 1:]


def ident_stats(bps, soft, hard, lq_sym, lq_soft):
    d = soft - lq_soft
    hd = int(np.sum(hard != lq_sym))
    mx = int(np.max(np.abs(d)))
    ne = int(np.sum(d != 0))
    ok = hd == 0 and mx <= (0 if bps == 2 else 1)
    return ok, 'identischer_eingang:zellen=%d,harte_entscheidung_ne=%d,maxabs=%d,softbits_ne=%d/%d' % (
        len(hard), hd, mx, ne, d.size)


def cmd_ident(bps, outf, outhf, lqf):
    soft = read_hex(outf).reshape(-1, bps)
    hard = read_hex(outhf)
    lq_sym, lq_soft = read_liquid(lqf, bps)
    if len(hard) != len(lq_sym) or soft.shape != lq_soft.shape:
        finish(False, 'laengen passen nicht')
    ok, txt = ident_stats(bps, soft, hard, lq_sym, lq_soft)
    finish(ok, txt)


def cmd_dem(bps, outf, outhf, llrf, symf, inf, lqf):
    soft = read_hex(outf).reshape(-1, bps)
    hard = read_hex(outhf)
    ref = np.loadtxt(llrf, dtype=np.int64, comments='#').reshape(-1, bps)
    rsym = np.loadtxt(symf, dtype=np.int64, comments='#')
    xin = np.loadtxt(inf, dtype=np.float64, comments='#').reshape(-1, 2)
    lq_sym, lq_soft = read_liquid(lqf, bps)
    if not (len(hard) == len(rsym) == len(lq_sym) == len(xin)) or soft.shape != ref.shape:
        finish(False, 'laengen passen nicht')
    ok1, t1 = ident_stats(bps, soft, hard, lq_sym, lq_soft)
    same = hard == rsym
    d = np.abs(soft - ref)
    d_same = d[same]
    d_diff = d[~same]
    # jede andere harte Entscheidung muss ein Schwellen-Fall sein: |x*8192 - t| <= 0,5 (+ float-Reserve) fuer
    # eine Schwelle t einer Achse (Float entscheidet an t, das RTL an der auf s16.13 gerundeten Zelle)
    if bps == 2:
        th = np.array([0.0])
    else:
        half = (1 << (bps // 2)) // 2
        th = np.array([2 * k * 8192.0 / math.sqrt(A2[bps]) for k in range(-(half - 1), half)])
    xs = xin[~same] * 8192.0
    near = np.min(np.abs(xs[:, :, None] - th[None, None, :]), axis=2)        # je Punkt und Achse
    unexplained = int(np.sum(np.min(near, axis=1) > 0.5 + 1e-3)) if len(xs) else 0
    mx_same = int(d_same.max()) if d_same.size else 0
    mx_diff = int(d_diff.max()) if d_diff.size else 0
    ne_same = int(np.sum(d_same != 0))
    txt = ('%s float_eingang:punkte=%d,gleiche_harte_entscheidung:softbits=%d,maxabs=%d,ne=%d(%.3f%%);'
           'andere_harte_entscheidung=%d,nicht_schwellenfall=%d,maxabs_dort=%d' % (
               t1, len(hard), d_same.size, mx_same, ne_same, 100.0 * ne_same / max(1, d_same.size),
               int(np.sum(~same)), unexplained, mx_diff))
    ok = ok1 and mx_same <= 1 and unexplained == 0
    finish(ok, txt)


if __name__ == '__main__':
    a = sys.argv
    if len(a) == 5 and a[1] == 'base':
        cmd_chan('base', a[2], a[3], a[4])
    elif len(a) == 6 and a[1] == 'inj':
        cmd_chan('inj', a[2], a[3], a[4], a[5])
    elif len(a) == 5 and a[1] == 'ext':
        cmd_chan('ext', a[2], a[3], a[4])
    elif len(a) == 6 and a[1] == 'pos':
        cmd_pos(a[2], a[3], a[4], a[5])
    elif len(a) == 9 and a[1] == 'dem':
        cmd_dem(int(a[2]), *a[3:])
    elif len(a) == 6 and a[1] == 'ident':
        cmd_ident(int(a[2]), a[3], a[4], a[5])
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
