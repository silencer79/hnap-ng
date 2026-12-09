#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap25_prep.py - Stimulus- und Sollwertdateien fuer tb/ap25 (hnap_chest, Ebene B).

Sollwerte kommen ausschliesslich aus dem Golden-Model (model/hnap_fxp/chest.py, divu.py). Dieses Skript
rechnet selbst keine Sollwerte nach: es zeichnet Ein- und Ausgabe jedes Aufrufs von chest.estimate auf,
waehrend das Model (rx_top) die Vektorsaetze verarbeitet, und packt sie in $readmemh-Dateien.

  ap25_prep.py events <zielverzeichnis> [--jobs N]
      Ereignisklassen:
        ref     alle Akquisitionen der Saetze wie in tb/apm3 (synctest 1054 Laeufe, dl_* Basis,
                dlch_* Kanal, loop_* UE- und BS-Seite), Model in der Vorgabe (compat, extra_step)
        pl      dieselben Saetze (ohne synctest) in der Schalterstellung der PL (compat = extra_step = 0,
                ARCH §6.8 N10)
        raster  die dlch_*-Saetze im Vergleichsmodus cfo_raster des Models (nur fuer den
                Protokollvergleich gegen die Referenz bei negativem CFO; fuer das RTL weitere Fenster)
        stress  synthetische S1-Fenster (Vollausschlag, Null, Einzeltraeger, grosse Dynamik,
                steile Phase, Kerbe mit geglaettetem Betrag <= 0); Sollwert = chest.estimate
      events.stim.hex  je Ereignis 64 Worte 52 bit {e[3:0], re[23:0], im[23:0]}, Bin 0..63
      events.exp.hex   je Ereignis 40 Worte 55 bit {rexp[6:0], n[5:0], bin[5:0], re[17:0], im[17:0]}
      events.nul.hex   je Ereignis 64 Worte 36 bit {re, im} nach Bin, NULL-Traeger = 0
      events.meta      KEY=VALUE (Zahl der Ereignisse je Klasse, Wertebereiche)
      events.json      je Ereignis Klasse, Satz, abs, rexp und - falls vorhanden - die Referenz
                       (q2_sync_G, q3_sync_R der 40 belegten Traeger) sowie die Abweichung des
                       Model-Eingangs X/2^(e+15) von q1_sync_s1fft (fuer ap25_refcmp.py)
  ap25_prep.py romcheck <meta>
      prueft die Annahmen, auf denen der Rechenweg von rtl/hnap_chest.v beruht, am ROM-Inhalt:
      E_j - F_j in 18..21, S[n][j] << v_j passt in s18, Schranken |c'_j| < 2^20, |y'| < 2^21.
      Exit-Code 0 nur, wenn alle gelten.
  ap25_prep.py divu <praefix> [--n N] [--seed S]
      Kehrwert-Faelle wie in chest.py: divu(2^23, d, 17), d in [2^23, 2^24), Randwerte.
  ap25_prep.py divu_n3 <praefix> [--n N] [--seed S]
      ARCH §6.8 N3: Stimulus (2^17, g) fuer den Dividierer mit FRAC = 17, Sollwert divu(2^20, g, 14)
      (Kehrwert des Entzerrers); g ueber den ganzen u24-Bereich inkl. 0 und Ueberlauf.
      Beide: <praefix>.stim.hex 48 bit {n, d}, <praefix>.exp.hex 50 bit {q, r, ovf, dbz}, <praefix>.meta
      (Format von tb/ap15/tb_ap15_divu.v)
  ap25_prep.py split <vec-verzeichnis> <zielverzeichnis> <groesse>
      teilt events.* in Abschnitte c<NNN>.{stim,exp,nul}.hex zu hoechstens <groesse> Ereignissen;
      chunks.txt: je Zeile "c<NNN> <zahl>".
Exit-Code 0 ok, 1 Pruefung fehlgeschlagen, 2 Eingabefehler, 3 Zuordnungsfehler Model/Referenz.
"""
import json
import math
import multiprocessing
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
from hnap_fxp import vecio, chest, rx_top, rx_backend, divu, fixed   # noqa: E402

REF = os.path.join(ROOT, 'ref')
VB = os.path.join(REF, 'vectors')
VE = os.path.join(REF, 'vectors_ext')
NRUN = 1054


class Recorder:
    """Zeichnet jeden Aufruf von chest.estimate auf (Eingang und Ergebnisobjekt)."""

    def __init__(self):
        self.calls = []
        self.orig = chest.estimate

    def __enter__(self):
        def wrapped(xr, xi, e):
            est = self.orig(xr, xi, e)
            self.calls.append((list(xr), list(xi), e, est))
            return est
        chest.estimate = wrapped
        return self

    def __exit__(self, *a):
        chest.estimate = self.orig


def x_rel(xr, xi, e, q1):
    """max_n |X/2^(e+15) - X_ref| / |X_ref| ueber die 40 belegten Traeger."""
    m = 0.0
    for k in chest.BINS:
        xm = complex(xr[k], xi[k]) / float(1 << (e + 15))
        xref = complex(*q1[k])
        if abs(xref) > 0:
            m = max(m, abs(xm - xref) / abs(xref))
    return m


def events_of(calls, acqs, refs, cat, name):
    """calls: Aufzeichnung; acqs: Akquisitionen des Models; refs: Referenz-Datensaetze in Reihenfolge
    (Liste von dict(abs, q1, q2, q3)) oder None."""
    if len(calls) != len(acqs) or any(c[3] is not a['est'] for c, a in zip(calls, acqs)):
        raise RuntimeError('%s: Aufrufe von chest.estimate (%d) passen nicht zu den Akquisitionen (%d)'
                           % (name, len(calls), len(acqs)))
    if refs is not None and len(refs) != len(acqs):
        raise RuntimeError('%s: %d Referenz-Datensaetze, %d Akquisitionen' % (name, len(refs), len(acqs)))
    out = []
    for i, ((xr, xi, e, est), a) in enumerate(zip(calls, acqs)):
        ev = dict(cat=cat, set=name, abs=a['abs'], xr=xr, xi=xi, e=e, R=[list(v) for v in est['R']],
                  rexp=est['rexp'], ref=None, gref=None, xrel=None)
        if refs is not None:
            r = refs[i]
            if r['abs'] != a['abs']:
                raise RuntimeError('%s: Referenz-Datensatz %d passt nicht (abs %d / %d)' % (name, i, r['abs'], a['abs']))
            ev['ref'] = [list(r['q3'][k]) for k in chest.BINS]
            ev['gref'] = [list(r['q2'][k]) for k in chest.BINS]
            ev['xrel'] = x_rel(xr, xi, e, r['q1'])
        out.append(ev)
    return out


def load_refs(qd, role):
    """Referenz-Datensaetze (q1, q2, q3) einer Rolle in Dateireihenfolge."""
    recs = {}
    for key, fn in (('q1', 'q1_sync_s1fft.txt'), ('q2', 'q2_sync_G.txt'), ('q3', 'q3_sync_R.txt')):
        recs[key] = [(h, r) for h, r in vecio.read_records(os.path.join(qd, fn), vecio.FLTS)
                     if h['role'] == role]
    n = len(recs['q3'])
    if len(recs['q1']) != n or len(recs['q2']) != n:
        raise RuntimeError('%s/%s: q1/q2/q3 ungleich lang' % (qd, role))
    out = []
    for i in range(n):
        abss = set(int(recs[key][i][0]['abs']) for key in ('q1', 'q2', 'q3'))
        if len(abss) != 1:
            raise RuntimeError('%s/%s: abs von q1/q2/q3 ungleich in Datensatz %d' % (qd, role, i))
        out.append(dict(abs=abss.pop(), q1=recs['q1'][i][1], q2=recs['q2'][i][1], q3=recs['q3'][i][1]))
    return out


def task_synctest(arg):
    lo, hi = arg
    d = os.path.join(VE, 'synctest')
    out = []
    allrefs = {}
    for key, fn in (('q1', 'q1_sync_s1fft.txt'), ('q2', 'q2_sync_G.txt'), ('q3', 'q3_sync_R.txt')):
        for h, r in vecio.read_records(os.path.join(d, fn), vecio.FLTS):
            allrefs.setdefault(h['role'], {})[key] = (int(h['abs']), r)
    for h, smp in rx_top.read_i12(os.path.join(d, 'x0_rxin_i12.txt'))[lo:hi]:
        role = 'run%d' % int(h['run'])
        refs = []
        if role in allrefs:
            rr = allrefs[role]
            if len(set(rr[k][0] for k in ('q1', 'q2', 'q3'))) != 1:
                raise RuntimeError('synctest %s: abs von q1/q2/q3 ungleich' % role)
            refs = [dict(abs=rr['q3'][0], q1=rr['q1'][1], q2=rr['q2'][1], q3=rr['q3'][1])]
        with Recorder() as rec:
            rx = rx_top.SyncRun()
            rx.feed(smp)
        out += events_of(rec.calls, rx.acqs, refs, 'ref', 'synctest:' + role)
    return out


def task_ue(arg):
    name, sd, qd, r0name, mode = arg
    asg = os.path.join(sd, 'dl_assign.txt')
    assign = vecio.load_dl_assign(asg) if os.path.exists(asg) else None
    dmcs = rx_backend.loop_ul_mcs(sd) if not assign else 0
    if mode == 'pl':
        kw = dict(compat=False, extra_step=False)
    elif mode == 'raster':
        kw = dict(cfo_raster=True)
    else:
        kw = {}
    with Recorder() as rec:
        rx = rx_top.run_ue(os.path.join(sd, r0name), assign, default_mcs=dmcs, **kw)
    refs = load_refs(qd, 'ue') if mode != 'pl' else None
    return events_of(rec.calls, rx.acqs, refs, mode, name)


def task_bs(arg):
    name, sd, qd, mode = arg
    kw = dict(compat=False, extra_step=False) if mode == 'pl' else {}
    with Recorder() as rec:
        rx = rx_top.run_bs(os.path.join(sd, 'b0_bs_rxin_i12.txt'), rx_backend.loop_ul_mcs(sd), **kw)
    refs = load_refs(qd, 'rach') if mode != 'pl' else None
    return events_of(rec.calls, rx.acqs, refs, mode, name)


def run_task(t):
    fn, arg = t
    try:
        return globals()[fn](arg)
    except Exception:
        import traceback
        return ('error', str(t), traceback.format_exc())


# ---------------------------------------------------------------------------------------------- Stress
FS_MAX = (1 << 23) - 1
FS_MIN = -(1 << 23)


def stress_inputs(seed):
    """-> Liste (name, xr[64], xi[64], e). Auch NULL-Traeger tragen Werte (duerfen R nicht beeinflussen)."""
    rng = random.Random(seed)
    sgn = chest.S1_SIGN
    c = []

    def full(fn):
        xr = [0] * 64
        xi = [0] * 64
        for k in range(64):
            xr[k], xi[k] = fn(k)
        return xr, xi

    def sat(v):
        return fixed.sat(int(round(v)), 24)

    for i in range(150):
        xr, xi = full(lambda k: (rng.randint(FS_MIN, FS_MAX), rng.randint(FS_MIN, FS_MAX)))
        c.append(('zufall_vollbereich', xr, xi, rng.randint(0, 14)))
    for i in range(120):                      # glatter Kanal: Betrag log-gleichverteilt, Phasenrampe + Rauschen
        amp = 2.0 ** rng.uniform(2.0, 22.9)
        ph0 = rng.uniform(-math.pi, math.pi)
        slope = rng.uniform(-1.5, 1.5)
        tilt = rng.uniform(-0.6, 0.6)
        noise = amp * 10.0 ** rng.uniform(-4.0, -0.5)

        def fn(k, amp=amp, ph0=ph0, slope=slope, tilt=tilt, noise=noise):
            fx = k if k < 32 else k - 64
            a = amp * (1.0 + tilt * fx / 20.0)
            ph = ph0 + slope * fx
            s = sgn[k] if sgn[k] else 1
            return (sat(s * a * math.cos(ph) + rng.gauss(0, noise)), sat(s * a * math.sin(ph) + rng.gauss(0, noise)))
        xr, xi = full(fn)
        c.append(('glatter_kanal', xr, xi, rng.randint(0, 14)))
    for i in range(50):
        xr, xi = full(lambda k: (rng.randint(-3, 3), rng.randint(-3, 3)))
        c.append(('winzig', xr, xi, rng.randint(0, 14)))
    for v in ((0, 0), (FS_MIN, FS_MIN), (FS_MAX, FS_MAX), (FS_MIN, 0), (0, FS_MIN), (FS_MAX, FS_MIN), (1, 0),
              (0, -1), (-1, -1)):
        for e in (0, 14):
            xr, xi = full(lambda k, v=v: v)
            c.append(('konstant', xr, xi, e))
    for i in range(60):                       # grosse Dynamik: wenige starke Traeger
        strong = set(rng.sample(range(64), rng.randint(1, 20)))
        xr, xi = full(lambda k: (rng.randint(-(1 << 22), 1 << 22), rng.randint(-(1 << 22), 1 << 22))
                      if k in strong else (rng.randint(-2, 2), rng.randint(-2, 2)))
        c.append(('grosse_dynamik', xr, xi, rng.randint(0, 14)))
    for i in range(40):                       # ein belegter Traeger
        kk = rng.choice(chest.BINS)
        v = (rng.randint(FS_MIN, FS_MAX), rng.randint(FS_MIN, FS_MAX))
        xr, xi = full(lambda k: v if k == kk else (0, 0))
        c.append(('einzeltraeger', xr, xi, rng.randint(0, 14)))
    for i in range(60):                       # halbes Band leer / Kerbe: geglaetteter Betrag wird <= 0
        amp = 2.0 ** rng.uniform(4.0, 22.5)
        lo = rng.randint(0, 30)
        hi = lo + rng.randint(4, 25)
        ph = rng.uniform(-math.pi, math.pi)

        def fn(k, amp=amp, lo=lo, hi=hi, ph=ph):
            n = (k - 44) % 64
            if n >= 40:
                return (rng.randint(FS_MIN, FS_MAX), rng.randint(FS_MIN, FS_MAX))
            a = 0.0 if lo <= n < hi else amp
            s = sgn[k]
            return (sat(s * a * math.cos(ph)), sat(s * a * math.sin(ph)))
        xr, xi = full(fn)
        c.append(('kerbe', xr, xi, rng.randint(0, 14)))
    for i in range(40):                       # Phasenspruenge um pi von Traeger zu Traeger
        amp = 2.0 ** rng.uniform(4.0, 22.5)
        xr, xi = full(lambda k: (sat(amp * rng.choice((-1, 1))), rng.randint(-1, 1)))
        c.append(('phasensprung', xr, xi, rng.randint(0, 14)))
    for i in range(40):                       # Betrag steigt ueber das Band um 2^m: grosse Spreizung nb - nk
        m = rng.uniform(6.0, 20.0)
        a0 = 2.0 ** rng.uniform(1.0, 22.5 - m)
        ph = rng.uniform(-math.pi, math.pi)

        def fn(k, m=m, a0=a0, ph=ph):
            n = (k - 44) % 64
            if n >= 40:
                return (0, 0)
            a = a0 * 2.0 ** (m * n / 39.0)
            s = sgn[k]
            return (sat(s * a * math.cos(ph)), sat(s * a * math.sin(ph)))
        xr, xi = full(fn)
        c.append(('rampe', xr, xi, rng.randint(0, 14)))
    return c


def stress_events(seed):
    out = []
    skipped = 0
    for name, xr, xi, e in stress_inputs(seed):
        try:
            est = chest.estimate(xr, xi, e)
        except AssertionError:
            skipped += 1                       # ausserhalb des Definitionsbereichs des Models
            continue
        out.append(dict(cat='stress', set=name, abs=-1, xr=xr, xi=xi, e=e, R=[list(v) for v in est['R']],
                        rexp=est['rexp'], ref=None, gref=None, xrel=None))
    return out, skipped


# ---------------------------------------------------------------------------------------------- Ausgabe
def u(v, w):
    assert -(1 << (w - 1)) <= v < (1 << (w - 1)), (v, w)
    return v & ((1 << w) - 1)


def write_events(evs, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'events.stim.hex'), 'w') as fs, \
            open(os.path.join(out, 'events.exp.hex'), 'w') as fe, \
            open(os.path.join(out, 'events.nul.hex'), 'w') as fn:
        for ev in evs:
            assert 0 <= ev['e'] <= 14 and len(ev['R']) == 40
            for k in range(64):
                fs.write('%013x\n' % ((ev['e'] << 48) | (u(ev['xr'][k], 24) << 24) | u(ev['xi'][k], 24)))
            byb = [(0, 0)] * 64
            for n, k in enumerate(chest.BINS):
                re, im = ev['R'][n]
                fe.write('%014x\n' % ((u(ev['rexp'], 7) << 48) | (n << 42) | (k << 36) | (u(re, 18) << 18) | u(im, 18)))
                byb[k] = (re, im)
            for k in range(64):
                fn.write('%09x\n' % ((u(byb[k][0], 18) << 18) | u(byb[k][1], 18)))


def do_events(argv):
    out = argv[0]
    jobs = min(16, os.cpu_count() or 4)
    if '--jobs' in argv:
        jobs = int(argv[argv.index('--jobs') + 1])
    tasks = []
    step = 17
    for lo in range(0, NRUN, step):
        tasks.append(('task_synctest', (lo, min(NRUN, lo + step))))
    dl_base = ['dl_mix'] + ['dl_mcs%d' % m for m in range(7)]
    dlch = ['dlch_mix'] + ['dlch_mcs%d_cfo%s' % (m, s) for m in range(7) for s in 'pn']
    loop_ext = ['loop_mcs0_ext', 'loop_mcs6_ext', 'loop_mcs0_ta', 'loop_mcs6_ch']
    for mode in ('ref', 'pl'):
        for n in dl_base:
            tasks.append(('task_ue', (n, os.path.join(VB, n), os.path.join(VE, 'inj_' + n), 'r0_rxin_i12.txt', mode)))
        for n in dlch:
            tasks.append(('task_ue', (n, os.path.join(VE, n), os.path.join(VE, n), 'r0_rxin_i12.txt', mode)))
        for n in loop_ext:
            tasks.append(('task_ue', (n + ':ue', os.path.join(VE, n), os.path.join(VE, n), 'a0_ue_rxin_i12.txt', mode)))
        for n in ('loop_mcs0', 'loop_mcs6'):
            tasks.append(('task_bs', (n + ':bs', os.path.join(VB, n), os.path.join(VE, 'inj_bs_' + n), mode)))
        for n in loop_ext:
            tasks.append(('task_bs', (n + ':bs', os.path.join(VE, n), os.path.join(VE, n), mode)))
    for n in dlch:
        tasks.append(('task_ue', (n + ':raster', os.path.join(VE, n), os.path.join(VE, n), 'r0_rxin_i12.txt', 'raster')))
    with multiprocessing.Pool(jobs) as pool:
        res = pool.map(run_task, tasks, chunksize=1)
    evs = []
    for r in res:
        if isinstance(r, tuple) and r and r[0] == 'error':
            sys.stderr.write('FEHLER in %s:\n%s\n' % (r[1], r[2]))
            return 3
        evs += r
    st, skipped = stress_events(25)
    evs += st
    write_events(evs, out)
    cnt = {}
    for ev in evs:
        cnt[ev['cat']] = cnt.get(ev['cat'], 0) + 1
    sets = sorted(set(ev['set'].split(':run')[0] for ev in evs if ev['cat'] in ('ref', 'pl')))
    with open(os.path.join(out, 'events.meta'), 'w') as f:
        f.write('N=%d\nN_REF=%d\nN_PL=%d\nN_RASTER=%d\nN_STRESS=%d\nN_STRESS_SKIPPED=%d\n' % (
            len(evs), cnt.get('ref', 0), cnt.get('pl', 0), cnt.get('raster', 0), cnt.get('stress', 0), skipped))
        f.write('N_SYNCTEST=%d\n' % sum(1 for ev in evs if ev['set'].startswith('synctest')))
        f.write('N_SETS=%d\nN_WITH_REF=%d\n' % (len(sets), sum(1 for ev in evs if ev['ref'] is not None)))
        f.write('REXP_MIN=%d\nREXP_MAX=%d\n' % (min(ev['rexp'] for ev in evs), max(ev['rexp'] for ev in evs)))
        f.write('E_MIN=%d\nE_MAX=%d\n' % (min(ev['e'] for ev in evs), max(ev['e'] for ev in evs)))
        f.write('N_RM_ZERO=%d\n' % sum(1 for ev in evs if any(v == [0, 0] for v in ev['R'])))
        f.write('N_R_SAT=%d\n' % sum(1 for ev in evs if any(abs(c) >= 131071 for v in ev['R'] for c in v)))
        # PL-Schalterstellung: gleiche S1-Fenster wie in der Vorgabe?
        key = lambda ev: (ev['set'], ev['abs'])
        refm = {key(ev): ev for ev in evs if ev['cat'] == 'ref'}
        same = sum(1 for ev in evs if ev['cat'] == 'pl' and key(ev) in refm
                   and refm[key(ev)]['xr'] == ev['xr'] and refm[key(ev)]['xi'] == ev['xi'] and refm[key(ev)]['e'] == ev['e'])
        f.write('N_PL_SAME_AS_REF=%d\n' % same)
        for s in sorted(set(ev['set'] for ev in evs if ev['cat'] == 'stress')):
            f.write('STRESS_%s=%d\n' % (s, sum(1 for ev in evs if ev['set'] == s)))
    with open(os.path.join(out, 'events.json'), 'w') as f:
        json.dump([dict(cat=ev['cat'], set=ev['set'], abs=ev['abs'], rexp=ev['rexp'], ref=ev['ref'],
                        gref=ev['gref'], xrel=ev['xrel']) for ev in evs], f)
    print('ap25_prep: %d Ereignisse (%s), %d Stress-Faelle ausserhalb des Model-Bereichs' % (len(evs), cnt, skipped))
    return 0


# ---------------------------------------------------------------------------------------------- ROM
def do_romcheck(argv):
    """Annahmen von rtl/hnap_chest.v am ROM-Inhalt pruefen (s. Kopf des RTL)."""
    A, S, E, F = chest.PROJ_A, chest.PROJ_S, chest.PROJ_E, chest.PROJ_F
    V = (16, 11, 9, 3, 0)
    U = (1, 0, 0, 0, 0)
    ok = True
    res = []
    esh = [E[j] - F[j] for j in range(5)]
    c1 = all(18 <= v <= 21 for v in esh)
    res.append(('ESH', ','.join(map(str, esh)), c1))
    c2 = all(U[j] + V[j] == 18 - F[j] for j in range(5))
    res.append(('UV_SUM', 'u+v=18-F', c2))
    smax = [max(abs(S[n][j]) for n in range(40)) for j in range(5)]
    c3 = all((smax[j] << V[j]) <= (1 << 17) - 1 for j in range(5))
    res.append(('S_SHL_MAX', ','.join(str(smax[j] << V[j]) for j in range(5)), c3))
    c4 = all(-(1 << 17) <= A[j][n] < (1 << 17) for j in range(5) for n in range(40))
    res.append(('A_S18', 'max=%d' % max(abs(A[j][n]) for j in range(5) for n in range(40)), c4))
    # Schranken fuer beliebige y in [-2^17, 2^17] (Dreiecksungleichung)
    cmax = []
    for j in range(5):
        acc = sum(abs(a) for a in A[j]) << 17
        sh = E[j] - F[j]
        cmax.append((acc + (1 << (sh - 1))) >> sh)
    c5 = all(c < (1 << 20) for c in cmax) and (cmax[0] << U[0]) < (1 << 24)
    res.append(('C_MAX', ','.join(map(str, cmax)), c5))
    ymax = max((sum((abs(S[n][j]) * cmax[j]) << (18 - F[j]) for j in range(5)) + (1 << 17)) >> 18 for n in range(40))
    c6 = ymax < (1 << 21)
    res.append(('YP_MAX', str(ymax), c6))
    accmax = max(max(sum(abs(a) for a in A[j]) << 17 for j in range(5)),
                 max(sum((abs(S[n][j]) * cmax[j]) << (18 - F[j]) for j in range(5)) for n in range(40)))
    c7 = accmax < (1 << 47)
    res.append(('ACC_MAX_BITS', str(accmax.bit_length()), c7))
    with open(argv[0], 'w') as f:
        for k, v, c in res:
            f.write('%s=%s\n%s_OK=%d\n' % (k, v, k, int(c)))
            ok = ok and c
        f.write('ALL_OK=%d\n' % int(ok))
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------------- Dividierer
def write_divu(prefix, cases, expect, extra):
    with open(prefix + '.stim.hex', 'w') as fs, open(prefix + '.exp.hex', 'w') as fe:
        for nn, d in cases:
            q, r, ovf, dbz = expect(nn, d)
            fs.write('%012x\n' % ((nn << 24) | d))
            fe.write('%013x\n' % ((q << 26) | (r << 2) | (ovf << 1) | dbz))
    with open(prefix + '.meta', 'w') as f:
        f.write('N=%d\nFRAC=17\n' % len(cases))
        for k, v in extra(cases).items():
            f.write('%s=%s\n' % (k, v))


def parse_n_seed(a, n, seed):
    a = list(a)
    while a:
        o = a.pop(0)
        if o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        else:
            raise ValueError('unbekannte Option %s' % o)
    return n, seed


def do_divu(argv):
    prefix = argv[0]
    n, seed = parse_n_seed(argv[1:], 100000, 17)
    rng = random.Random(seed)
    cases = [(1 << 23, d) for d in ((1 << 23), (1 << 23) + 1, (1 << 24) - 1, (1 << 24) - 2, 3 << 22)]
    while len(cases) < n:
        cases.append((1 << 23, rng.randint(1 << 23, (1 << 24) - 1)))
    write_divu(prefix, cases, lambda nn, d: divu.divu(nn, d, 17),
               lambda c: dict(D_MIN=min(d for _, d in c), D_MAX=max(d for _, d in c)))
    return 0


def do_divu_n3(argv):
    prefix = argv[0]
    n, seed = parse_n_seed(argv[1:], 100000, 23)
    rng = random.Random(seed)
    top = (1 << 24) - 1
    cases = [(1 << 17, g) for g in (0, 1, 2, 3, 1023, 1024, 1025, 2047, 2048, 2049, (1 << 14), (1 << 20) - 1,
                                     (1 << 20), (1 << 20) + 1, (1 << 23), top - 1, top)]
    k = 0
    while len(cases) < n:
        m = k % 3
        if m == 0:
            cases.append((1 << 17, rng.randint(0, top)))
        elif m == 1:                           # Bereich des Entzerrers um g ~ 2^20
            cases.append((1 << 17, rng.randint(1 << 17, 1 << 22)))
        else:                                  # log-gleichverteilt, inkl. Ueberlauf bei kleinem g
            cases.append((1 << 17, rng.getrandbits(rng.randint(1, 24))))
        k += 1
    write_divu(prefix, cases, lambda nn, g: divu.divu(1 << 20, g, 14),
               lambda c: dict(N_DBZ=sum(1 for _, g in c if g == 0),
                              N_OVF=sum(1 for _, g in c if g and divu.divu(1 << 20, g, 14)[2])))
    return 0


# ---------------------------------------------------------------------------------------------- Abschnitte
def do_split(argv):
    """Teilt events.{stim,exp,nul}.hex in Abschnitte zu hoechstens <groesse> Ereignissen."""
    src, dst, size = argv[0], argv[1], int(argv[2])
    os.makedirs(dst, exist_ok=True)
    rd = {}
    for ext, wpe in (('stim', 64), ('exp', 40), ('nul', 64)):
        with open(os.path.join(src, 'events.%s.hex' % ext)) as f:
            rd[ext] = ([l for l in f if l.strip()], wpe)
    n = len(rd['stim'][0]) // 64
    for ext, (lines, wpe) in rd.items():
        if len(lines) != n * wpe:
            sys.stderr.write('ap25_prep split: events.%s.hex hat %d Zeilen, erwartet %d\n' % (ext, len(lines), n * wpe))
            return 3
    chunks = []
    for c, lo in enumerate(range(0, n, size)):
        hi = min(n, lo + size)
        for ext, (lines, wpe) in rd.items():
            with open(os.path.join(dst, 'c%03d.%s.hex' % (c, ext)), 'w') as f:
                f.writelines(lines[lo * wpe:hi * wpe])
        chunks.append((c, hi - lo))
    with open(os.path.join(dst, 'chunks.txt'), 'w') as f:
        for c, m in chunks:
            f.write('c%03d %d\n' % (c, m))
    return 0


def main(argv):
    try:
        if len(argv) >= 3 and argv[1] == 'events':
            return do_events(argv[2:])
        if len(argv) == 3 and argv[1] == 'romcheck':
            return do_romcheck(argv[2:])
        if len(argv) >= 3 and argv[1] == 'divu':
            return do_divu(argv[2:])
        if len(argv) >= 3 and argv[1] == 'divu_n3':
            return do_divu_n3(argv[2:])
        if len(argv) == 5 and argv[1] == 'split':
            return do_split(argv[2:])
    except (ValueError, OSError) as e:
        sys.stderr.write('ap25_prep.py: %s\n' % e)
        return 2
    sys.stderr.write(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
