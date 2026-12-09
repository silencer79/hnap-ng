#!/usr/bin/env python3
"""
ap27_gen.py - AP-27: Stimuli und Erwartung (Ebene B) fuer tb_ap27.v aus dem Golden-Model
(model/hnap_fxp/rx_top.py, Klasse UeRx; das Model wird nicht veraendert, nur zur Laufzeit beobachtet).

Aufruf:
    ap27_gen.py <fall> <ausgabe-praefix> [--compat 0|1]
  <fall>:  set:<verzeichnis>    r0_rxin_i12.txt + dl_assign.txt eines Vektorsatzes
           loss:<verzeichnis>   Satz zweimal hintereinander, Praeambel (S0a/S0b/S1) des zweiten Frames
                                (Subframe 8 des Stroms, Symbole 59...61) durch Nullen ersetzt
  --files    zusaetzlich die Erwartungsdateien f0...f3, m1...m5 von rx_top.write_expect nach <p>_f/
  --compat 1: COMPAT.last_cell_erasure und COMPAT.nco_extra_step an (Model compat = extra_step = True),
              sonst PL-Vorgabe (beide aus, ARCH §6.8 N10).
Ausgabe:
  <p>.stim.hex   ein Wort {I16, Q16} (s16.15 = I12 << 4) je Abtastwert
  <p>.mcs.hex    je Subframe des Stroms 12 bit MCS (Slot s in [3s+2:3s]) aus dl_assign.txt (-1 -> 0)
  <p>.exp.gz     erwartete Zeilen der Testbench (gleiches Format wie +out von tb_ap27.v), gzip
  <p>.json.gz    Zusatzangaben fuer ap27_check.py (Kanaele mit Schluessel, Akquisitionen, Zaehler), gzip

Zeilen (Kategorie = erstes Wort; je Kategorie zaehlt die Reihenfolge):
  E kind n mr mi x phase e E acq reset try dtau timer phase_cfo dtheta   Sync-Auswertung (f0)
  N start_n filt prev           Suche gestartet (hnap_sync.start)
  A s cfo coarse theta e E0     Akquisition (cfo gefiltert, theta = Phase fuer s + 1)
  T epoch                       Epochenbefehl (48 bit) = s + 1
  R k re im                     Kanalschaetzung (f1), 40 je Akquisition
  I rexp theta dtheta nref      Kontext 0 angelegt
  Y n sf sym pilot              Symbol an den Entzerrer (Fensterende n)
  C bin i q                     Zellen (f2), 64 je Symbol
  H theta nref                  NCO-Zustand nach dem Symbol (f3)
  S p0 p1 g0 g1 dtheta corr     Kontext nach dem Symbol (f3)
  B type mcs userid frame sf slot parity     Backend-Auftrag
  F tag data                    Zellen-FIFO: CFO (1) und Endemarke (2)
  M1S / M1 i q / M2 addr d / M1E             Demapper-Lauf je Kanal (m1, m2)
  M3S / M3 d / M4 d last                     Dekoder-Lauf (m3, m4)
  P w0 w1 ...                   RXQ-Paket (ARCH §8.3, Klartext = m5)
  D ue_dlctrl raw0 raw1         DLCTRL ausgewertet
  Z ue_syncinfo                 Sync-Info ausgewertet
  G s / L frist                 SYNC_GAIN / SYNC_LOSS (Regel: docs/abweichungen/ap27.md)
  W idx                         resync_arm der Zeitbasis (nur Testbench, Pruefung in ap27_check.py)
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model', 'hnap_fxp'))

import fixed     # noqa: E402
import vecio     # noqa: E402
import rx_top    # noqa: E402
import rx_backend  # noqa: E402
import viterbi   # noqa: E402

KIND = dict(seek=0, detect=1, s0a=2, s0b=3, s1=4)
M32 = (1 << 32) - 1
SYMLEN = 68
SF_SMP = 64 * SYMLEN
RESYNC_WIN = 1088
USERID = 2
MAXSF = 128


def s32(v):
    return fixed.wrap(v, 32)


def u32(v):
    return v & M32


# ------------------------------------------------------------------------------------------------ Stimulus
def load_set(d):
    smp = [x for _, rec in rx_top.read_i12(os.path.join(d, 'r0_rxin_i12.txt')) for x in rec]
    fn = os.path.join(d, 'dl_assign.txt')
    asg = vecio.load_dl_assign(fn) if os.path.exists(fn) else {}
    return smp, asg


def make_stream(spec):
    kind, d = spec.split(':', 1)
    smp, asg = load_set(d)
    if kind == 'set':
        return smp, asg, dict(src=d, kind='set')
    if kind == 'loss':
        nsf = len(smp) // SF_SMP
        out = list(smp) + list(smp)
        a2 = {}
        for k in range(2 * nsf):
            if (k % nsf) in asg:
                a2[k] = asg[k % nsf]
        lo = 8 * SF_SMP + 59 * SYMLEN
        hi = 8 * SF_SMP + 62 * SYMLEN
        for t in range(lo, hi):
            out[t] = (0, 0)
        return out, a2, dict(src=d, kind='loss', blank=[lo, hi - 1])
    raise ValueError(spec)


# ------------------------------------------------------------------------------------------------ Model
class Rec:
    """Beobachtet UeRx: Akquisitionen (mit Kontext und Sync-Zustand) und Symbolreihenfolge."""

    def __init__(self, rx):
        self.acq = []
        orig = rx._acquired

        def acquired(s):
            sy = rx.fe.sync
            a = dict(sy.acq)
            e0 = sy.e0
            orig(s)
            c = rx.ctx
            self.acq.append(dict(s=s, a=a, e0=e0, theta=c.theta, dtheta=c.dtheta, nref=c.n_ref, rexp=c.rexp,
                                 R=list(c.R), rec=rx.syncs[-1], nsym_before=len(rx.symbols)))
        rx._acquired = acquired


def run_model(smp, asg, compat):
    rx = rx_top.UeRx(USERID, asg, 0, compat=compat, extra_step=compat)
    rec = Rec(rx)
    rx.feed(smp)
    return rx, rec


# ------------------------------------------------------------------------------------------------ Erwartung
def expect(smp, asg, compat, files=None):
    rx, rec = run_model(smp, asg, compat)
    if files:
        rx_top.write_expect(rx, files)          # f0...f3, m1...m5 wie rx_top.py (zur Einsicht)
    nsmp = len(smp)
    L = []                                     # Zeilen
    info = dict(nsmp=nsmp, compat=int(compat))

    # ---- Sync-Ereignisse
    for ev in rx.events:
        k = ev['ev']
        if k not in KIND:
            continue
        m = ev['Q'] if k == 's1' else ev['P']
        en = ev['E'] if k in ('seek', 'detect') else 0
        if k == 's0b':
            ph = ev['phase_tau']
            extra = (ev['dtau'], ev['timer'], ev['phase_cfo'], s32(ev['dtheta']))
        else:
            ph = ev.get('phase', 0)
            extra = (0, 0, 0, 0)
        L.append('E %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d' % (
            (KIND[k], u32(ev['abs']), m[0], m[1], m[2], ph, ev['e'], en, ev.get('acq', 0), ev.get('reset', 0),
             ev.get('try', 0)) + extra))

    # ---- Symbole mit Kontextzustand
    syms = rx.symbols
    sev = [ev for ev in rx.events if ev['ev'] == 'sym']
    assert len(sev) == len(syms)

    # ---- Suchstarts (initial + nach (sf 0, sym 47))
    L.append('N 63 0 0')
    resyncs = []
    for s, ev in zip(syms, sev):
        if s['rx_subframe'] == 0 and s['rx_symbol'] == 47:
            n = s['abs']
            L.append('N %d 1 %d' % (u32(n + 1), s32(ev['dtheta'])))
            resyncs.append(dict(n=n, start=n + 1, deadline=n + RESYNC_WIN))

    # ---- Akquisitionen
    acqs = []
    for q in rec.acq:
        s = q['s']
        a = q['a']
        r = q['rec']
        L.append('A %d %d %d %d %d %d' % (u32(s), s32(r['dtheta']), s32(r['coarse']), u32(a['theta_next']), a['e'],
                                           q['e0']))
        L.append('T %d' % (s + 1))
        for k, (re, im) in enumerate(q['R']):
            L.append('R %d %d %d' % (k, re, im))
        L.append('I %d %d %d %d' % (q['rexp'], u32(q['theta']), s32(q['dtheta']), u32(q['nref'])))
        acqs.append(dict(s=s, rx_offset=r['rx_offset'], e0=q['e0'], nsym_before=q['nsym_before']))

    # ---- G/L nach der Regel (Frist n47 + 1088; Meldung spaetestens wenn Frist + 68 geschrieben ist)
    gl_g, gl_l = [], []
    for j, q in enumerate(acqs):
        prev_rs = [r for r in resyncs if r['n'] < q['s']]
        if j == 0:
            gl_g.append(q['s'])
        else:
            r = prev_rs[-1]
            if q['s'] > r['deadline']:
                gl_l.append(r['deadline'])
                gl_g.append(q['s'])
    if resyncs and (not acqs or resyncs[-1]['n'] > acqs[-1]['s']):
        r = resyncs[-1]
        if r['deadline'] + SYMLEN <= nsmp - 1:
            gl_l.append(r['deadline'])
    gl_l = sorted(set(gl_l))

    # ---- je Symbol: Y, C, H, S; Rahmenzaehler wie hnap_slotctl
    frame = 0
    prev_sf = None
    sym_frame = []
    for s, ev in zip(syms, sev):
        if prev_sf is not None and prev_sf == 7 and s['rx_subframe'] == 0:
            frame += 1
        prev_sf = s['rx_subframe']
        sym_frame.append(frame)
        L.append('Y %d %d %d %d' % (u32(s['abs']), s['rx_subframe'], s['rx_symbol'], ev['pilot']))
        for b, (ci, cq) in enumerate(s['cells']):
            L.append('C %d %d %d' % (b, ci, cq))
        L.append('H %d %d' % (u32(ev['theta']), u32(s['abs'] + 1)))
        corr = ev.get('corr', 0) if ev['pilot'] else 0
        L.append('S %d %d %d %d %d %d' % (ev['p0'], ev['p1'], ev['g0'], ev['g1'], s32(ev['dtheta']), corr))

    # ---- Kanaele: Auftraege (Kanalanfang), Zellen-FIFO-Marken, Backend-Stufen, Pakete
    # Zuordnung Symbol -> Akquisition (fuer rx_offset/E0 der Endemarke)
    acq_of_sym = []
    j = -1
    for i in range(len(syms)):
        while j + 1 < len(acqs) and acqs[j + 1]['nsym_before'] <= i:
            j += 1
        acq_of_sym.append(j)
    by_abs = {s['abs']: i for i, s in enumerate(syms)}
    chans = rx.channels
    jobs = []                                   # (zeile, kanal-index oder None)
    dl_asg = [0, 0, 0, 0]
    ci = 0                                      # naechster abgeschlossener Kanal (Modell-Reihenfolge)
    open_job = None

    def chan_type(c, asg_code):
        if c['kind'] == 'dlctrl':
            return 3
        if c['kind'] == 'syncinfo':
            return 2
        return 0 if asg_code == 1 else 1

    def job_for(sf, sym, fr, i_sym):
        """Kanalanfang beim Symbol (sf, sym)? -> (typ, mcs, userid, slot) oder None (wie das UE: Slot nur,
        wenn das DLCTRL des Subframes ihn zuweist)."""
        if sym == 0:
            return (3, 0, 0, 0)
        if sf == 0 and sym == 62:
            return (2, 0, 0, 0)
        for slot in range(4):
            if sym == 4 + 15 * slot and not (sf == 0 and slot == 3):
                code = dl_asg[slot]
                if code == 1:
                    mcs = 0
                    if i_sym is not None:
                        n = syms[i_sym]['abs']
                        a = asg.get((n - SYMLEN * sym - (SYMLEN - 1)) // SF_SMP)
                        mcs = a['mcs'][slot] if a is not None and a['mcs'][slot] >= 0 else 0
                    return (0, mcs, USERID, slot)
                if code == 2:
                    return (1, 0, 1, slot)
                return None
        return None

    chan_type_list = []
    for i, s in enumerate(syms):
        sf, sym = s['rx_subframe'], s['rx_symbol']
        jb = job_for(sf, sym, sym_frame[i], i)
        if jb is not None:
            jobs.append((jb, sym_frame[i], sf))
        # Kanal endet mit diesem Symbol?
        while ci < len(chans) and chans[ci]['abs'] == s['abs']:
            c = chans[ci]
            if c['kind'] == 'dlctrl':
                dl_asg = list(c['assign'][0])
            ci += 1
    # naechstes Symbol nach dem letzten verarbeiteten (Auftrag vor dem Fenster, falls Kanalanfang)
    if syms and rx.synced:
        s = syms[-1]
        sf, sym, fr = s['rx_subframe'], s['rx_symbol'] + 1, sym_frame[-1]
        if sym >= 64:
            sym = 0
            fr += 1 if sf == 7 else 0
            sf = (sf + 1) % 8
        if not (s['rx_subframe'] == 0 and s['rx_symbol'] == 47):
            jb = job_for(sf, sym, fr, None)
            if jb is not None:
                if jb[0] == 0:
                    # MCS des offenen Slots: Subframe des naechsten Symbols
                    n = s['abs'] + SYMLEN
                    a = asg.get((n - SYMLEN * sym - (SYMLEN - 1)) // SF_SMP)
                    m = a['mcs'][jb[3]] if a is not None and a['mcs'][jb[3]] >= 0 else 0
                    jb = (0, m, USERID, jb[3])
                jobs.append((jb, fr, sf))
                open_job = len(jobs) - 1
    assert ci == len(chans)
    ncl = len(jobs) - (1 if open_job is not None else 0)
    if ncl != len(chans):
        raise AssertionError('Auftraege %d != Kanaele %d' % (ncl, len(chans)))

    clist = []
    for k, c in enumerate(chans):
        (typ, mcs, uid, slot), fr, sf = jobs[k]
        i_last = by_abs[c['abs']]
        exp_kind = {3: 'dlctrl', 2: 'syncinfo', 0: 'dlslot', 1: 'dlslot'}[typ]
        assert exp_kind == c['kind'] and (typ >= 2 or (mcs == c['mcs'] and slot == c['slot'])), (k, c['kind'])
        ev = sev[i_last]
        q = acqs[acq_of_sym[i_last]]
        cfo = u32(ev['dtheta'])
        endw = (q['rx_offset'] << 16) | ((q['e0'] >> 22) & 0xFFFF)
        plain = list(c['plain'])
        cp = rx_backend.chan_params(c['kind'], c['mcs'])
        nused = viterbi.n_soft_used(cp['n'], cp['r34'])         # vom Dekoder gelesene Softbits (m3)
        w0 = (0xA5 << 24) | (typ << 20) | (uid << 16) | ((mcs if typ < 2 else 0) << 13) | (int(c['crc_ok']) << 12) \
            | len(plain)
        w1 = ((fr & 0xFFFF) << 16) | (sf << 13) | (slot << 11) | ((sf & 1) << 7)
        words = [w0, w1, cfo, endw]
        for p in range(0, len(plain), 4):
            w = 0
            for b, v in enumerate(plain[p:p + 4]):
                w |= v << (8 * b)
            words.append(w)
        clist.append(dict(idx=k, kind=c['kind'], typ=typ, slot=slot, mcs=mcs, sf_abs=c['sf'], sym_abs=c['sym'],
                          key=[c['key'][0], c['key'][1]], rx_sf=c['rx_subframe'], frame=fr, crc_ok=int(c['crc_ok']),
                          plain=plain, dec=list(c['dec']), cells=[list(x) for x in c['cells']], llr=list(c['llr']),
                          fecin=list(c['fecin'][:nused]), words=words, cfo=cfo, endw=endw,
                          assign=[list(x) for x in c['assign']] if 'assign' in c else None))
    for (typ, mcs, uid, slot), fr, sf in jobs:
        L.append('B %d %d %d %d %d %d %d' % (typ, mcs, uid, fr, sf, slot, sf & 1))
    for c in clist:
        L.append('F 1 %d' % c['cfo'])
        L.append('F 2 %d' % c['endw'])
        L.append('P ' + ' '.join('%08x' % w for w in c['words']))
    # DLCTRL- und Sync-Info-Register (hnap_descr_crc)
    gains = [0, 0]
    for c in clist:
        if c['kind'] == 'dlctrl':
            dl, ul, uc = c['assign']
            v = 0
            for i2, a in enumerate(dl):
                v |= a << (2 * i2)
            for i2, a in enumerate(ul):
                v |= a << (8 + i2)
            for i2, a in enumerate(uc):
                v |= a << (12 + i2)
            v |= c['crc_ok'] << 16
            v |= c['rx_sf'] << 24
            p = c['plain']
            raw0 = p[0] | (p[1] << 8) | (p[2] << 16) | (p[3] << 24)
            raw1 = p[4] | (p[5] << 8)
            L.append('D %d %d %d' % (v, raw0, raw1))
        elif c['kind'] == 'syncinfo':
            if c['crc_ok']:
                gains = [c['plain'][0], c['plain'][1]]
            L.append('Z %d' % (gains[0] | (gains[1] << 8) | (c['crc_ok'] << 16) | ((c['frame'] & 0xFF) << 24)))
    for g in gl_g:
        L.append('G %d' % u32(g))
    for d in gl_l:
        L.append('L %d' % u32(d))

    info.update(acqs=acqs, resyncs=resyncs, chans=clist, open_job=open_job is not None,
                nsym=len(syms), synced_end=bool(rx.synced), gain=gl_g, loss=gl_l)
    return L, info


def main(argv):
    if len(argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    compat = False
    if '--compat' in argv:
        compat = argv[argv.index('--compat') + 1] == '1'
    spec, pre = argv[1], argv[2]
    smp, asg, src = make_stream(spec)
    os.makedirs(os.path.dirname(os.path.abspath(pre)), exist_ok=True)
    with open(pre + '.stim.hex', 'w') as f:
        for i, q in smp:
            f.write('%08x\n' % (((i & 0xFFFF) << 16) | (q & 0xFFFF)))
    with open(pre + '.mcs.hex', 'w') as f:
        for k in range(MAXSF):
            a = asg.get(k)
            w = 0
            if a is not None:
                for sl, m in enumerate(a['mcs']):
                    w |= (m if m >= 0 else 0) << (3 * sl)
            f.write('%03x\n' % w)
    L, info = expect(smp, asg, compat, pre + '_f' if '--files' in argv else None)
    info['src'] = src
    with gzip.open(pre + '.exp.gz', 'wt', compresslevel=3) as f:
        f.write('\n'.join(L) + '\n')
    with gzip.open(pre + '.json.gz', 'wt', compresslevel=3) as f:
        json.dump(info, f)
    print('ap27_gen %s: %d Abtastwerte, %d Akquisitionen, %d Symbole, %d Kanaele, compat=%d' % (
        spec, len(smp), len(info['acqs']), info['nsym'], len(info['chans']), int(compat)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
