#!/usr/bin/env python3
"""
tb/apm3/run.py - Abnahme AP-M3 (Festkomma-Golden-Model Empfangs-Frontend), Ebene C gegen die C-Referenz.

Erwartungswerte kommen ausschließlich aus ref/vectors, ref/vectors_ext und den mit ref/gen_vectors_ext.sh per
erzeugten Kanal-Sätzen (build/per). Exit-Code 0 nur, wenn alle harten Kriterien erfüllt sind. Schreibt RESULT.md.

    python3 run.py [--quick] [--jobs N] [--per DIR]
"""
import math
import multiprocessing
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
sys.path.insert(0, HERE)
from hnap_fxp import vecio, sync, chest, rx_top, rx_backend, fixed            # noqa: E402

REF = os.path.join(ROOT, 'ref')
VB = os.path.join(REF, 'vectors')
VE = os.path.join(REF, 'vectors_ext')
TWO_PI = 2.0 * math.pi
SYNC_EVS = ('seek', 'detect', 's0a', 's0b', 's1')

# Schwellen des PLAN (unverändert)
LIM_NU = 1e-4
LIM_R = 1e-3
LIM_EVM = -35.0
LIM_PER = 0.005
LEVELS_DB = (0, -10, -20, -30, -40, -50, -60)


# ------------------------------------------------------------------------------------------------ Hilfen
def read_q0(fn):
    out = []
    for l in open(fn):
        if l.startswith('#') or not l.strip():
            continue
        out.append(dict(t.split('=', 1) for t in l.split()))
    return out


def ref_sync_seq(evs):
    return [(int(e['abs']), e['ev'], e.get('try', ''), e.get('acq', '')) for e in evs if e['ev'] in SYNC_EVS]


def mod_sync_seq(evs):
    return [(e['abs'], e['ev'], str(e.get('try', '')), str(e.get('acq', ''))) for e in evs if e['ev'] in SYNC_EVS]


def s32(hexs):
    return fixed.wrap(int(hexs, 16), 32)


def wrap_pi(x):
    return (x + math.pi) % TWO_PI - math.pi


class Stat:
    """Zusammenfassung von Zwischenwert-Vergleichen."""

    def __init__(self):
        self.d = dict(nu=0.0, r=0.0, p0=0.0, p1=0.0, gain=0.0, dth=0.0, n_s0b=0, n_acq=0, n_sym=0)

    def cmp_events(self, ref, mod, sym_prefix=False):
        """ref: q0-Zeilen einer Rolle; mod: Ereignisse des Models. -> (Folge gleich, Symbolfolge gleich).
        sym_prefix: die Referenz hat nur die ersten Symbole verarbeitet (synctest: eines je Lauf)."""
        d = self.d
        rs = ref_sync_seq(ref)
        ms = mod_sync_seq(mod)
        rsym = [e for e in ref if e['ev'] == 'sym']
        msym = [e for e in mod if e['ev'] == 'sym']
        if sym_prefix:
            msym = msym[:len(rsym)]
        sym_ok = [(int(e['abs']), e['pilot']) for e in rsym] == [(e['abs'], str(e['pilot'])) for e in msym]
        if rs == ms:
            for r, m in zip([e for e in ref if e['ev'] == 's0b'], [e for e in mod if e['ev'] == 's0b']):
                d['nu'] = max(d['nu'], abs(m['dtheta'] * TWO_PI / 2 ** 32 - float(r['nu_hat'])))
                d['n_s0b'] += 1
        if sym_ok:
            for r, m in zip(rsym, msym):
                d['p0'] = max(d['p0'], abs(wrap_pi(m['p0'] * TWO_PI / 2 ** 24 - float(r['p0']))))
                d['p1'] = max(d['p1'], abs(m['p1'] * TWO_PI / 2 ** 24 - float(r['p1'])))
                d['gain'] = max(d['gain'], abs(m['g0'] / 2.0 ** 20 - float(r['gain'])))
                d['dth'] = max(d['dth'], abs(fixed.wrap(m['dtheta'] - s32(r['dtheta']), 32)) * TWO_PI / 2 ** 32)
                d['n_sym'] += 1
        return rs == ms, sym_ok

    def cmp_R(self, ref_recs, acqs):
        """ref_recs: q3-Datensätze (64 x re im) einer Rolle; acqs: Akquisitionen des Models. -> Anzahl gleich."""
        d = self.d
        for (h, rr), a in zip(ref_recs, acqs):
            if int(h['abs']) != a['abs']:
                return False
            rm = chest.r_float(a['est'])
            for k in chest.BINS:
                c = complex(rr[k][0], rr[k][1])
                d['r'] = max(d['r'], abs(rm[k] - c) / abs(c))
            d['n_acq'] += 1
        return len(ref_recs) == len(acqs)

    @staticmethod
    def merge(stats):
        out = Stat().d
        for s in stats:
            for k, v in s.items():
                out[k] = out[k] + v if k.startswith('n_') else max(out[k], v)
        return out


def evm_db(symbols, ref_recs, nfirst=None):
    """EVM der Model-Zellen gegen die Referenz-Zellen (alle 40 belegten Träger).
    -> (dB über die ersten nfirst Symbole, dB über alle, schlechtestes Symbol mit Signal in dB)."""
    if len(symbols) != len(ref_recs):
        return None
    e_all = p_all = e_f = p_f = 0.0
    worst = -999.0
    for j, (s, (h, rr)) in enumerate(zip(symbols, ref_recs)):
        e = p = 0.0
        for k in chest.BINS:
            c = complex(rr[k][0], rr[k][1])
            m = complex(s['cells'][k][0], s['cells'][k][1]) / 8192.0
            e += abs(m - c) ** 2
            p += abs(c) ** 2
        e_all += e; p_all += p
        if nfirst is None or j < nfirst:
            e_f += e; p_f += p
        if p > 4.0 and e > 0.0:                                   # Symbol trägt Signal (>= 4 von 40 Zellen)
            worst = max(worst, 10 * math.log10(e / p))
    db = lambda a, b: 10 * math.log10(a / b) if a > 0 and b > 0 else -999.0
    return db(e_f, p_f), db(e_all, p_all), worst


def cmp_bytes(channels, ref_recs):
    """dekodierte Bytes des Models (m4) gegen r4/b4 in Reihenfolge. -> (gleich, Anzahl Referenz, Anzahl Model)."""
    eq = sum(1 for c, (h, d) in zip(channels, ref_recs) if c['dec'] == list(d))
    return eq, len(ref_recs), len(channels)


# ------------------------------------------------------------------------------------------------ Aufgaben
def task_synctest(arg):
    """Läufe [lo, hi) aus synctest: Ereignisfolge, off, nu_hat, R."""
    lo, hi = arg
    d = os.path.join(VE, 'synctest')
    q0 = {}
    for e in read_q0(os.path.join(d, 'q0_sync_events.txt')):
        q0.setdefault(e['role'], []).append(e)
    q3 = {h['role']: (h, r) for h, r in vecio.read_records(os.path.join(d, 'q3_sync_R.txt'), vecio.FLTS)}
    x1 = {int(e['run']): e for e in read_q0(os.path.join(d, 'x1_sync_result.txt'))}
    st = Stat()
    res = []
    for h, smp in rx_top.read_i12(os.path.join(d, 'x0_rxin_i12.txt'))[lo:hi]:
        run = int(h['run'])
        role = 'run%d' % run
        rx = rx_top.SyncRun()
        rx.feed(smp)
        ref = q0[role]
        ev_ok, sym_ok = st.cmp_events(ref, rx.events, sym_prefix=True)
        r_ok = st.cmp_R([q3[role]] if role in q3 else [], rx.acqs)
        det_r = [int(e['abs']) for e in ref if e['ev'] == 'detect']
        det_m = [e['abs'] for e in rx.events if e['ev'] == 'detect']
        acq_r = [int(e['abs']) for e in ref if e['ev'] == 's1' and e['acq'] == '1']
        acq_m = [e['abs'] for e in rx.events if e['ev'] == 's1' and e['acq']]
        raster = None
        if int(h['variant']) == 3:                                # SEEK-Raster nach dem 16. Fehlversuch
            seq = mod_sync_seq(rx.events)
            j = [i for i, e in enumerate(seq) if e[1] == 's1' and e[2] == '16' and e[3] == '0']
            raster = bool(j) and len(seq) > j[0] + 2 and seq[j[0] + 1][1] in ('seek', 'detect') and \
                seq[j[0] + 1][0] == seq[j[0]][0] + 32 and seq[j[0] + 2][0] == seq[j[0] + 1][0] + 64
            rseq = ref_sync_seq(ref)
            raster = raster and rseq[j[0]:j[0] + 3] == seq[j[0]:j[0] + 3]
        res.append(dict(run=run, variant=int(h['variant']), ev_ok=ev_ok, sym_ok=sym_ok, r_ok=r_ok,
                        det_ok=det_r == det_m, acq_ok=acq_r == acq_m, off_ok=rx.off == int(x1[run]['off']),
                        off=rx.off, off_ref=int(x1[run]['off']), raster=raster))
    return dict(kind='synctest', runs=res, stat=st.d)


def task_ue(arg):
    """UE-Satz: name, Verzeichnis mit r0/r4/r5/dl_assign (+ r1), Verzeichnis mit q0...q3."""
    name, sd, qd, r0name, decode = arg[:5]
    raster = len(arg) > 5 and arg[5]                              # Vergleichsmodus nco_constrain des Models
    nocompat = len(arg) > 6 and arg[6]                            # ohne nco_extra_step und last_cell_erasure
    asg = os.path.join(sd, 'dl_assign.txt')
    assign = vecio.load_dl_assign(asg) if os.path.exists(asg) else None
    t0 = time.time()
    rx = rx_top.run_ue(os.path.join(sd, r0name), assign, default_mcs=rx_backend.loop_ul_mcs(sd) if not assign else 0,
                       compat=not nocompat, extra_step=not nocompat, cfo_raster=raster)
    st = Stat()
    ev_ok = sym_ok = r_ok = None
    if qd is not None:
        q0 = [e for e in read_q0(os.path.join(qd, 'q0_sync_events.txt')) if e['role'] == 'ue']
        ev_ok, sym_ok = st.cmp_events(q0, rx.events)
        q3 = [(h, r) for h, r in vecio.read_records(os.path.join(qd, 'q3_sync_R.txt'), vecio.FLTS)
              if h['role'] == 'ue']
        r_ok = st.cmp_R(q3, rx.acqs)
    out = dict(kind='ue', name=name, ev_ok=ev_ok, sym_ok=sym_ok, r_ok=r_ok, stat=st.d, nsync=len(rx.syncs),
               nsym=len(rx.symbols), secs=time.time() - t0)
    off_ref = None
    f5 = os.path.join(sd, 'r5_result.txt')
    if os.path.exists(f5):
        off_ref = [int(l.split('rx_offset=')[1].split()[0]) for l in open(f5) if l.startswith('sync acquired')]
        out['off_ok'] = off_ref == [s['rx_offset'] for s in rx.syncs]
        out['off'] = [s['rx_offset'] for s in rx.syncs]
    f1 = os.path.join(sd, 'r1_rxfreq.txt')
    if os.path.exists(f1):
        out['evm'] = evm_db(rx.symbols, vecio.read_records(f1, vecio.FLTS), 128)
    if decode:
        ref4 = vecio.read_records(os.path.join(sd, 'r4_dec_bytes.txt'), vecio.HEXB)
        out['bytes'] = cmp_bytes(rx.channels, ref4)
        slots = [c for c in rx.channels if c['kind'] == 'dlslot']
        out['slots'] = (sum(c['crc_ok'] for c in slots), len(slots))
        out['ctrl_fail'] = sum(not c['crc_ok'] for c in rx.channels if c['kind'] != 'dlslot')
        fs = os.path.join(sd, 'summary.txt')
        summ = dict(l.split()[:2] for l in open(fs) if len(l.split()) >= 2)
        if 'loopback_slots_ok' in summ:
            out['c_slots'] = (int(summ['loopback_slots_ok']), int(summ['loopback_slots_failed']),
                              int(summ['loopback_slots_sent_after_sf0']))
    return out


def task_bs(arg):
    name, sd, qd = arg[:3]
    nocompat = len(arg) > 3 and arg[3]
    t0 = time.time()
    rx = rx_top.run_bs(os.path.join(sd, 'b0_bs_rxin_i12.txt'), rx_backend.loop_ul_mcs(sd),
                       compat=not nocompat, extra_step=not nocompat)
    st = Stat()
    q0 = read_q0(os.path.join(qd, 'q0_sync_events.txt'))
    ev_ok, sym_ok = st.cmp_events([e for e in q0 if e['role'] == 'rach'],
                                  [e for e in rx.events if e['role'] == 'rach'])
    uref = [e for e in q0 if e['role'].startswith('user') and e['ev'] == 'sym']
    umod = [e for e in rx.events if e['role'].startswith('user')]
    _, usym_ok = st.cmp_events(uref, umod)
    raster_ref = all(int(e['abs']) % 68 == 67 for e in uref)
    raster_mod = all(e['abs'] % 68 == 67 for e in umod)
    q3 = [(h, r) for h, r in vecio.read_records(os.path.join(qd, 'q3_sync_R.txt'), vecio.FLTS) if h['role'] == 'rach']
    r_ok = st.cmp_R(q3, rx.acqs)
    ref4 = vecio.read_records(os.path.join(sd, 'b4_bs_dec_bytes.txt'), vecio.HEXB)
    ev_txt = open(os.path.join(sd, 'events.txt')).read()
    rt_ref = [int(l.split('rach_timing=')[1]) for l in ev_txt.splitlines() if 'rach_timing=' in l]
    rach = [c for c in rx.channels if c['kind'] == 'rach']
    return dict(kind='bs', name=name, ev_ok=ev_ok, sym_ok=sym_ok and usym_ok, r_ok=r_ok, stat=st.d,
                raster_ok=raster_ref and raster_mod and usym_ok, nusym=len(umod),
                evm=evm_db(rx.symbols, vecio.read_records(os.path.join(sd, 'b1_bs_rxfreq.txt'), vecio.FLTS), 128),
                bytes=cmp_bytes(rx.channels, ref4), crc_fail=sum(not c['crc_ok'] for c in rx.channels),
                rach_timing=[r['rach_timing'] for r in rx.rach], rach_timing_ref=rt_ref,
                rach_bytes=[''.join('%02x' % b for b in c['dec']) for c in rach], secs=time.time() - t0)


def task_neg(arg):
    """Negativproben: der Vergleich muss einen verschobenen Stimulus und ein verfälschtes Byte melden."""
    d = os.path.join(VE, 'synctest')
    x1 = {int(e['run']): e for e in read_q0(os.path.join(d, 'x1_sync_result.txt'))}
    q0 = {}
    for e in read_q0(os.path.join(d, 'q0_sync_events.txt')):
        q0.setdefault(e['role'], []).append(e)
    found = 0
    n = 0
    for h, smp in rx_top.read_i12(os.path.join(d, 'x0_rxin_i12.txt'))[0:330:41]:
        run = int(h['run'])
        rx = rx_top.SyncRun()
        rx.feed([(0, 0)] + smp)                                    # um einen Abtastwert verzögert
        acq_r = [int(e['abs']) for e in q0['run%d' % run] if e['ev'] == 's1' and e['acq'] == '1']
        acq_m = [e['abs'] for e in rx.events if e['ev'] == 's1' and e['acq']]
        n += 1
        found += (rx.off != int(x1[run]['off'])) and (acq_r != acq_m)
    sd = os.path.join(VB, 'dl_mcs0')
    rx = rx_top.run_ue(os.path.join(sd, 'r0_rxin_i12.txt'), vecio.load_dl_assign(os.path.join(sd, 'dl_assign.txt')))
    ref4 = vecio.read_records(os.path.join(sd, 'r4_dec_bytes.txt'), vecio.HEXB)
    full = cmp_bytes(rx.channels, ref4)
    ref4[-1][1][0] ^= 1
    bad = cmp_bytes(rx.channels, ref4)
    return dict(kind='neg', shift=(found, n), byte=(full[0], bad[0], full[1]))


_FLT = {}


def task_level(arg):
    """Pegelunabhängigkeit: Läufe [lo, hi) x Pegel; Festkomma-Model gegen Gleitkomma-Nachbildung."""
    import sync_float
    lo, hi, step = arg
    d = os.path.join(VE, 'synctest')
    q0 = {}
    for e in read_q0(os.path.join(d, 'q0_sync_events.txt')):
        q0.setdefault(e['role'], []).append(e)
    s0t = sync_float.s0_time_from_sign(sync.S0_SIGN)
    res = []
    for h, smp in rx_top.read_i12(os.path.join(d, 'x0_rxin_i12.txt'))[lo:hi:step]:
        run = int(h['run'])
        # 1. Nachbildung gegen die C-Referenz bei Nennpegel
        fev, foff = sync_float.run(smp, sync.S0_SIGN, sync.S1_SIGN, s0t)
        flt_ok = [(a, b, str(c), str(e)) for a, b, c, e in fev] == ref_sync_seq(q0['run%d' % run])
        peak = max(max(abs(a), abs(b)) for a, b in smp)
        for lv in LEVELS_DB:
            g = 32767.0 / peak * 10.0 ** (lv / 20.0)
            sc = [(int(round(a * g)), int(round(b * g))) for a, b in smp]
            fev, foff = sync_float.run(sc, sync.S0_SIGN, sync.S1_SIGN, s0t)
            rx = rx_top.SyncRun()
            rx.feed(sc)
            mev = mod_sync_seq(rx.events)
            same = [(a, b, str(c), str(e)) for a, b, c, e in fev] == mev and foff == rx.off
            ndet = sum(1 for e in mev if e[1] == 'detect')
            res.append(dict(run=run, level=lv, same=same, flt_ok=flt_ok, acq=rx.off > 0, ndet=ndet,
                            nev=len(mev)))
    return dict(kind='level', res=res)


def run_task(t):
    fn, arg = t
    try:
        return globals()[fn](arg)
    except Exception as ex:                                        # Fehler als Befund melden, nicht verschlucken
        import traceback
        return dict(kind='error', task=str(t), err=traceback.format_exc())


# ------------------------------------------------------------------------------------------------ Hauptprogramm
def main(argv):
    quick = '--quick' in argv
    jobs = min(16, os.cpu_count() or 4)
    per_dir = os.path.join(HERE, 'build', 'per')
    if '--jobs' in argv:
        jobs = int(argv[argv.index('--jobs') + 1])
    if '--per' in argv:
        per_dir = argv[argv.index('--per') + 1]
    t_start = time.time()
    tasks = []
    nrun = 1054
    for lo in range(0, nrun, 34):
        tasks.append(('task_synctest', (lo, min(nrun, lo + 34))))
    dl_base = ['dl_mix'] + ['dl_mcs%d' % m for m in range(7)]
    for n in dl_base:
        tasks.append(('task_ue', (n, os.path.join(VB, n), os.path.join(VE, 'inj_' + n), 'r0_rxin_i12.txt', True)))
    dlch = ['dlch_mix'] + ['dlch_mcs%d_cfo%s' % (m, s) for m in range(7) for s in 'pn']
    for n in dlch:
        tasks.append(('task_ue', (n, os.path.join(VE, n), os.path.join(VE, n), 'r0_rxin_i12.txt', True)))
    for n in dlch:                                                 # Vergleichsmodus: nur Sync/R/EVM
        tasks.append(('task_ue', (n + ':raster', os.path.join(VE, n), os.path.join(VE, n), 'r0_rxin_i12.txt',
                                  False, True)))
    loop_ext = ['loop_mcs0_ext', 'loop_mcs6_ext', 'loop_mcs0_ta', 'loop_mcs6_ch']
    for n in loop_ext:                                             # UE-Seite der Schleife: nur Sync/R (Zusatz)
        tasks.append(('task_ue', (n + ':ue', os.path.join(VE, n), os.path.join(VE, n), 'a0_ue_rxin_i12.txt', False)))
    for n in ('loop_mcs0', 'loop_mcs6'):
        tasks.append(('task_bs', (n, os.path.join(VB, n), os.path.join(VE, 'inj_bs_' + n))))
    for n in loop_ext:
        tasks.append(('task_bs', (n, os.path.join(VE, n), os.path.join(VE, n))))
    for n in ('dl_mix', 'dl_mcs5', 'dlch_mix'):                    # Zusatz: ohne Vergleichsmodi (Vorgabe der PL)
        sd = os.path.join(VE if n.startswith('dlch') else VB, n)
        tasks.append(('task_ue', (n + ':nocompat', sd, os.path.join(VE, n if n.startswith('dlch') else 'inj_' + n),
                                  'r0_rxin_i12.txt', True, False, True)))
    for n in ('loop_mcs0_ta', 'loop_mcs6_ch'):
        tasks.append(('task_bs', (n + ':nocompat', os.path.join(VE, n), os.path.join(VE, n), True)))
    per_sets = sorted(d for d in os.listdir(per_dir) if d.startswith('per_mcs')) if os.path.isdir(per_dir) else []
    if quick:
        per_sets = per_sets[::10]
    for n in per_sets:
        tasks.append(('task_ue', ('per:' + n, os.path.join(per_dir, n), None, 'r0_rxin_i12.txt', True)))
    tasks.append(('task_neg', None))
    lstep = 8 if quick else 1
    for lo in range(0, nrun, 34):
        tasks.append(('task_level', (lo, min(nrun, lo + 34), lstep)))
    with multiprocessing.Pool(jobs) as pool:
        results = pool.map(run_task, tasks, chunksize=1)
    import result_md
    ok = result_md.evaluate(results, dict(quick=quick, secs=time.time() - t_start, per_dir=per_dir,
                                          n_per_sets=len(per_sets), jobs=jobs), os.path.join(HERE, 'RESULT.md'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
