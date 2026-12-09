#!/usr/bin/env python3
"""
ap24_gen.py - Stimulus und Erwartungswerte (Ebene B) für tb/ap24 (hnap_sync).

Alle Erwartungswerte kommen aus dem Golden-Model model/hnap_fxp (sync.py, rx_frontend.py, rx_top.py; nur gelesen,
nichts geändert). Das Programm treibt das Model, protokolliert jede Sync-Auswertung (Sync.step) und schreibt
daneben die Steuerbefehle, die hnap_rx_top/hnap_slotctl (AP-27) dem Modul geben (ARCH §5.4, Kopf von hnap_sync.v):

  ue / bs     die Abläufe von rx_top.UeRx bzw. rx_top.BsRx unverändert (Suche, UE-Re-Sync nach (sf 0, sym 47)
              mit CFO-Filter, BS-RA-Fenster sf 0 sym 48…63); Befehle aus dem beobachteten Model-Ablauf.
  synctest    Läufe aus ref/vectors_ext/synctest (ofdmframesync allein, wie rx_top.SyncRun), optional skaliert
              und mit Startindex t0 (Umlauf des 32-bit-Index).
  silence0    nur digitale Stille (12 000 Nullwerte).
  silence     digitale Stille, danach ±1 LSB und ein Einzelimpuls.
  stress      Rauschen/Präambeln mit Pegeln, CFO, beliebigen Schwellen; start mit Grenze und CFO-Filter.
  ctl         start/stop/Reset während einer laufenden Auswertung (Ergebnis verworfen).
  pi          wie synctest, aber das Ergebnis des tau-CORDIC-Laufs der S0b-Auswertung ist durch −2^17 (+π)
              ersetzt (Model: Sync.step mit ersetztem cordic.vector; Testbench: +pi=1 ersetzt cor_out_phase
              desselben Laufs) – prüft die Sonderregel "phase = −2^17 und Im ≥ 0 → round(tau') = +16".

Für synctest/silence/stress/ctl/pi bildet die Klasse Search den start-Befehl des RTL auf das Model ab:
Sync.reset() (E0 bleibt), erste Auswertung beim Index start_n (Timer dort auf 63), Auswertungen nur bis lim_n.
Für t0 = 0 prüft das Programm, dass Search dieselbe Ereignisfolge liefert wie rx_top.SyncRun.

Aufrufe:
  ap24_gen.py ue <r0.txt> <präfix> [--t0 T] [--nmax ABTASTWERTE]
  ap24_gen.py bs <b0.txt> <präfix> [--t0 T] [--nmax BS-SYMBOLE]
  ap24_gen.py synctest <x0.txt> <lo> <hi> <präfix> [--scale NUM SHIFT] [--t0 T] [--pi]
  ap24_gen.py silence <präfix>
  ap24_gen.py silence0 <präfix>
  ap24_gen.py stress <seed> <x0.txt> <präfix>
  ap24_gen.py ctl <x0.txt> <präfix>

Ausgabe: <präfix>.stim (Stimulus), <präfix>.exp (Erwartung), <präfix>.info (KEY=VALUE-Zähler).

Stimulus, je Zeile 6 ganze Zahlen "op a b c d e":
  0 i q 0 0 0                          Abtastwert (s16.15) zum nächsten Abtasttakt, Index = nächster Index
  1 start_n lim_en lim_n filt prev     start-Puls (prev = cfo_prev als s32)
  2 thr_det thr_sync 0 0 0             Schwellen (u21.16)
  3 t0 0 0 0 0                         Reset der Kette, nächster Abtastindex = t0
  4 0 0 0 0 0                          stop-Puls
  5 0 0 0 0 0                          warten, bis keine Auswertung mehr läuft
Erwartung (und Ausgabe der Testbench), je Zeile:
  E kind n mr mi x phase e E acq reset try dtau timer phase_cfo dtheta state
  A n cfo cfo_coarse rssi_e theta e
  X k re im                            (64 Zeilen nach jeder A-Zeile: FFT des angenommenen S1-Fensters)
  kind 0 seek, 1 detect, 2 s0a, 3 s0b, 4 s1; n, theta vorzeichenlos 32 bit; cfo, cfo_coarse, dtheta s32.
"""
import os
import sys
import math
import random

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model'))
from hnap_fxp import sync, rx_frontend, rx_top, fixed, cordic          # noqa: E402

KIND = dict(seek=0, detect=1, s0a=2, s0b=3, s1=4)
SYMLEN = 68
M32 = (1 << 32) - 1
PI18 = -(1 << 17)


def s32(v):
    return fixed.wrap(v, 32)


def u32(v):
    return v & M32


# ------------------------------------------------------------------------------------------------ Ausgabe
class Out:
    def __init__(self, prefix):
        self.prefix = prefix
        self.stim = []
        self.exp = []
        self.c = dict(samples=0, events=0, seek=0, detect=0, s0a=0, s0b=0, s1=0, s1_reset=0, acq=0, starts=0,
                      runs=0, stops=0, seek_e0=0, tau_pi=0, tau_mpi=0, filt=0, discarded=0, lim_expired=0,
                      resync=0, ra_win=0, e_max=0, e_min=99, idx_wrap=0, thr_sets=0, dtau_min=99, dtau_max=-99,
                      try_max=0, v3_runs=0, v3_reset_runs=0)

    def sample(self, i, q):
        assert -32768 <= i <= 32767 and -32768 <= q <= 32767
        self.stim.append('0 %d %d 0 0 0' % (i, q))
        self.c['samples'] += 1

    def start(self, start_n, lim_en=0, lim_n=0, filt=0, prev=0):
        self.stim.append('1 %d %d %d %d %d' % (u32(start_n), lim_en, u32(lim_n), filt, s32(prev)))
        self.c['starts'] += 1

    def thr(self, det, syn):
        self.stim.append('2 %d %d 0 0 0' % (det, syn))
        self.c['thr_sets'] += 1

    def reset(self, t0=0):
        self.stim.append('3 %d 0 0 0 0' % u32(t0))
        self.c['runs'] += 1

    def stop(self):
        self.stim.append('4 0 0 0 0 0')
        self.c['stops'] += 1

    def drain(self):
        self.stim.append('5 0 0 0 0 0')

    def event(self, ev, state):
        k = ev['ev']
        m = ev['Q'] if k == 's1' else ev['P']
        en = ev['E'] if k in ('seek', 'detect') else 0
        if k == 's0b':
            ph = ev['phase_tau']
            extra = (ev['dtau'], ev['timer'], ev['phase_cfo'], s32(ev['dtheta']))
        else:
            ph = ev.get('phase', 0)
            extra = (0, 0, 0, 0)
        self.exp.append('E %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d' % (
            (KIND[k], u32(ev['abs']), m[0], m[1], m[2], ph, ev['e'], en, ev.get('acq', 0), ev.get('reset', 0),
             ev.get('try', 0)) + extra + (state,)))
        c = self.c
        c['events'] += 1
        c[k] += 1
        c['e_max'] = max(c['e_max'], ev['e'])
        c['e_min'] = min(c['e_min'], ev['e'])
        if ev['abs'] > M32:
            c['idx_wrap'] += 1
        if k == 'seek' and ev['E'] == 0:
            c['seek_e0'] += 1
        if k == 's1':
            c['s1_reset'] += ev['reset']
            c['try_max'] = max(c['try_max'], ev['try'])
        if k == 's0b':
            c['dtau_min'] = min(c['dtau_min'], ev['dtau'])
            c['dtau_max'] = max(c['dtau_max'], ev['dtau'])
            if ev['phase_tau'] == PI18:
                c['tau_pi' if ev['dtau'] == 16 else 'tau_mpi'] += 1

    def acq(self, n, cfo, coarse, e0, a):
        self.exp.append('A %d %d %d %d %d %d' % (u32(n), s32(cfo), s32(coarse), e0, a['theta_next'] & M32, a['e']))
        for k in range(64):
            self.exp.append('X %d %d %d' % (k, a['xr'][k], a['xi'][k]))
        self.c['acq'] += 1

    def close(self):
        with open(self.prefix + '.stim', 'w') as f:
            f.write('\n'.join(self.stim) + '\n')
        with open(self.prefix + '.exp', 'w') as f:
            f.write(''.join(l + '\n' for l in self.exp))
        c = dict(self.c)
        if c['e_min'] == 99:
            c['e_min'] = -1
        if c['dtau_min'] == 99:
            c['dtau_min'] = c['dtau_max'] = 0
        with open(self.prefix + '.info', 'w') as f:
            for k in sorted(c):
                f.write('%s=%d\n' % (k.upper(), c[k]))


class PiCordic:
    """Ersatz für sync.cordic: der erste Vektor-Lauf eines S0b-Schritts (tau') liefert die Phase −2^17."""

    def __init__(self):
        self.arm = False
        self.GB = cordic.GB

    def vector(self, x, y):
        r = cordic.vector(x, y)
        if self.arm:
            self.arm = False
            r = (PI18,) + tuple(r[1:])
        return r


def hook_step(sy, out, pi=None):
    """Protokolliert jede Auswertung von sy (Sync); liefert dict mit der letzten Akquisition."""
    orig = sy.step
    st = dict(acq=None)

    def step(n):
        if pi is not None:
            pi.arm = (sy.state == sync.S0B)
        ev = orig(n)
        if pi is not None:
            pi.arm = False
        if ev is not None:
            out.event(ev, sy.state)
            if ev['ev'] == 's1' and ev['acq']:
                st['acq'] = (n, sy.e0, dict(sy.acq))
        return ev
    sy.step = step
    return st


# ------------------------------------------------------------------------------------------------ UE
def gen_ue(r0, prefix, t0=0, nmax=None):
    out = Out(prefix)
    rx = rx_top.UeRx()
    rx.n = t0
    st = hook_step(rx.fe.sync, out)
    out.reset(t0)
    out.start(t0 + 63)
    smp = [x for _, d in rx_top.read_i12(r0) for x in d]
    if nmax is not None:
        smp = smp[:nmax]
    for d in (smp,):
        for i, q in d:
            n = rx.n
            was = rx.synced
            out.sample(i, q)
            rx.feed([(i, q)])
            if st['acq'] is not None:
                s, e0, a = st['acq']
                st['acq'] = None
                rec = rx.syncs[-1]
                assert rec['abs'] == s == n and rx.synced
                if len(rx.syncs) > 1:
                    out.c['filt'] += 1
                out.acq(s, rec['dtheta'], rec['coarse'], e0, a)
            if was and not rx.synced:                       # Re-Sync nach (sf 0, sym 47): Timer steht auf 68
                assert rx.fe.sync.timer == SYMLEN and rx.has_synced_once
                out.c['resync'] += 1
                out.start(n + 1, 0, 0, 1, rx.prev_cfo)
    out.drain()
    out.close()
    return out


# ------------------------------------------------------------------------------------------------ BS
def gen_bs(b0, prefix, t0=0, nmax=None):
    out = Out(prefix)
    rx = rx_top.BsRx()
    rx.n = t0
    st = hook_step(rx.fe.sync, out)
    out.reset(t0)
    recs = rx_top.read_i12(b0)
    if nmax is not None:
        recs = recs[:nmax]
    for h, d in recs:
        sf, sym = int(h['bs_rx_subframe']), int(h['bs_rx_symbol'])
        base = rx.n
        if sf == 0 and sym == 48:                            # RA-Fenster: Symbole 48…63
            out.c['ra_win'] += 1
            out.start(base + 63, 1, base + 16 * SYMLEN - 1)
        for i, q in d:
            out.sample(i, q)
        nacq = len(rx.acqs)
        rx.feed_symbol(sf, sym, int(h['alloc_user']), d)
        if st['acq'] is not None:
            s, e0, a = st['acq']
            st['acq'] = None
            assert len(rx.acqs) == nacq + 1 and rx.acqs[-1]['abs'] == s
            out.acq(s, a['dtheta'], a['dtheta'], e0, a)
    out.c['lim_expired'] = out.c['ra_win'] - out.c['acq']
    out.drain()
    out.close()
    return out


# ------------------------------------------------------------------------------------------------ Suchkontext allein
class Search:
    """Suchkontext mit den Steuerbefehlen des RTL (start/stop/Grenze/Filter), auf rx_frontend.Frontend."""

    def __init__(self, out, t0=0, thr_det=sync.THR_DET, thr_sync=sync.THR_SYNC, pi=None):
        self.out = out
        self.fe = rx_frontend.Frontend(thr_det, thr_sync)
        self.sy = self.fe.sync
        self.st = hook_step(self.sy, out, pi)
        self.n = t0
        self.on = False
        self.first = None
        self.lim = None
        self.filt = 0
        self.prev = 0
        self.acq_at = None

    def start(self, start_n, lim=None, filt=0, prev=0):
        self.out.start(start_n, int(lim is not None), lim if lim is not None else 0, filt, prev)
        self.sy.reset()
        self.on = True
        self.first = start_n
        self.lim = lim
        self.filt = filt
        self.prev = prev

    def stop(self):
        self.out.stop()
        self.on = False

    def sample(self, i, q):
        n = self.n
        self.out.sample(i, q)
        self.fe.write(n, i, q)
        self.acq_at = None
        if self.on and (self.lim is None or n <= self.lim):
            ev = None
            if self.first is not None:
                if n == self.first:                          # erste SEEK-Auswertung genau hier
                    self.sy.timer = sync.NFFT - 1
                    self.first = None
                    ev = self.sy.step(n)
            else:
                ev = self.sy.step(n)
            if ev is not None and self.st['acq'] is not None:
                s, e0, a = self.st['acq']
                self.st['acq'] = None
                coarse = a['dtheta']
                cfo = rx_top.cfo_filter(self.prev, coarse) if self.filt else coarse
                self.out.c['filt'] += self.filt
                self.out.acq(n, cfo, coarse, e0, a)
                self.on = False
                self.acq_at = n
        self.n = n + 1


def scale(v, num, shift):
    """v * num / 2^shift, gerundet (halb aufrunden), auf s16 begrenzt."""
    if shift == 0:
        return max(-32768, min(32767, v * num))
    return max(-32768, min(32767, (v * num + (1 << (shift - 1))) >> shift))


def gen_synctest(x0, lo, hi, prefix, num=1, shift=0, t0=0, pi=False):
    out = Out(prefix)
    pic = PiCordic() if pi else None
    saved = sync.cordic
    if pi:
        sync.cordic = pic
    try:
        recs = rx_top.read_i12(x0)[lo:hi]
        for h, smp in recs:
            smp = [(scale(i, num, shift), scale(q, num, shift)) for i, q in smp]
            nev0 = len(out.exp)
            nres0 = out.c['s1_reset']
            out.reset(t0)
            se = Search(out, t0, pi=pic)
            se.start(t0 + 63)
            for i, q in smp:
                se.sample(i, q)
            out.drain()
            if int(h.get('variant', -1)) == 3:              # S0a/S0b ohne S1, dann vollständige Präambel
                out.c['v3_runs'] += 1
                out.c['v3_reset_runs'] += int(out.c['s1_reset'] > nres0)
            if t0 == 0 and not pi:                           # Search == rx_top.SyncRun (Ereignisfolge)
                ref = Out(None)
                rr = rx_top.SyncRun()
                hook_step(rr.fe.sync, ref)
                rr.feed(smp)
                mine = [l for l in out.exp[nev0:] if l[0] == 'E']
                assert mine == ref.exp, 'Search weicht von SyncRun ab (Lauf %s)' % h.get('run')
    finally:
        sync.cordic = saved
    out.close()
    return out


def gen_silence0(prefix, n=12000):
    """Nur digitale Stille (alle Abtastwerte 0): jede SEEK-Auswertung mit E = 0, keine Detektion."""
    out = Out(prefix)
    out.reset(0)
    se = Search(out)
    se.start(63)
    for _ in range(n):
        se.sample(0, 0)
    out.drain()
    out.close()
    return out


def gen_silence(prefix):
    """Digitale Stille: keine Detektion; danach ±1 LSB und ein einzelner Vollausschlag-Impuls."""
    out = Out(prefix)
    out.reset(0)
    se = Search(out)
    se.start(63)
    for _ in range(4000):
        se.sample(0, 0)
    rnd = random.Random(7)
    for _ in range(1500):
        se.sample(rnd.randrange(-1, 2), rnd.randrange(-1, 2))
    for k in range(700):
        se.sample(32767 if k == 100 else 0, -32768 if k == 100 else 0)
    for _ in range(600):
        se.sample(0, 0)
    out.drain()
    out.close()
    return out


def preamble_runs(x0, idx):
    recs = rx_top.read_i12(x0)
    return [recs[i][1] for i in idx]


def gen_stress(seed, x0, prefix):
    """Rauschen und Präambeln mit beliebigen Pegeln, CFO und Schwellen; Grenzen, CFO-Filter, Index-Umlauf."""
    rnd = random.Random(seed)
    out = Out(prefix)
    runs = preamble_runs(x0, [rnd.randrange(0, 1054) for _ in range(8)])
    thr_sets = [(sync.THR_DET, sync.THR_SYNC), (150000, 120000), (60000, 40000), (300000, 1258291),
                (1, 1), ((1 << 21) - 1, (1 << 21) - 1), (0, 0), (500000, 30000)]
    for part in range(len(thr_sets)):
        td, ts = thr_sets[(part + seed) % len(thr_sets)]
        t0 = rnd.choice([0, 12345, (1 << 32) - 3000])
        out.reset(t0)
        out.thr(td, ts)
        se = Search(out, t0, td, ts)
        se.start(t0 + 63)
        pend = None
        for seg in range(12):
            kind = rnd.choice(['noise', 'noise', 'burst', 'burst', 'burst', 'tiny', 'full', 'zero'])
            ln = rnd.randrange(150, 700)
            smp = []
            if kind == 'noise':
                a = rnd.choice([3, 40, 700, 9000, 30000])
                smp = [(int(rnd.gauss(0, a)), int(rnd.gauss(0, a))) for _ in range(ln)]
            elif kind == 'tiny':
                smp = [(rnd.randrange(-2, 3), rnd.randrange(-2, 3)) for _ in range(ln)]
            elif kind == 'full':
                smp = [(rnd.choice([-32768, 32767, rnd.randrange(-32768, 32768)]),
                        rnd.choice([-32768, 32767, rnd.randrange(-32768, 32768)])) for _ in range(ln)]
            elif kind == 'zero':
                smp = [(0, 0)] * ln
            else:
                r = rnd.choice(runs)
                g = rnd.choice([1.0, 0.5, 0.01, 0.0011, 1.9])
                w = rnd.uniform(-0.09, 0.09)
                ph = rnd.uniform(0, 6.28)
                na = rnd.choice([0, 0, 2, 200])
                for t, (i, q) in enumerate(r[rnd.randrange(0, 40):]):
                    c, s = math.cos(w * t + ph), math.sin(w * t + ph)
                    smp.append((int(g * (i * c - q * s) + rnd.gauss(0, na)),
                                int(g * (i * s + q * c) + rnd.gauss(0, na))))
            for i, q in smp:
                i = max(-32768, min(32767, i))
                q = max(-32768, min(32767, q))
                se.sample(i, q)
                n = se.n - 1
                if se.acq_at is not None:
                    pend = se.acq_at
                if pend is not None and n == pend + 40:      # neue Suche, wenn das RTL sicher fertig ist
                    lim = None
                    if rnd.random() < 0.4:
                        lim = pend + 64 + rnd.randrange(0, 500)
                    se.start(pend + 64, lim, rnd.randrange(0, 2), rnd.randrange(-(1 << 31), 1 << 31))
                    pend = None
                elif pend is None and se.on and se.lim is not None and n == se.lim + 60:
                    out.c['lim_expired'] += 1                # Grenze abgelaufen: neu starten
                    se.start(n + 70, None, rnd.randrange(0, 2), rnd.randrange(-(1 << 31), 1 << 31))
        out.drain()
    out.close()
    return out


def gen_ctl(x0, prefix):
    """start/stop/Reset während einer laufenden Auswertung. Eine Auswertung beim Index n beginnt, sobald n
    geschrieben ist, und braucht mindestens 937 Takte (Lader + FFT) - zwei Abtastwerte später (≤ 782 Takte)
    läuft sie sicher noch: ein dann gegebener start/stop/Reset verwirft sie (im Model: nicht ausgewertet)."""
    out = Out(prefix)
    runs = preamble_runs(x0, [0, 100, 400, 700, 1000])

    # A: start während der ersten SEEK-Auswertung (Index 63 läuft, wenn Abtastwert 64 geschrieben ist)
    out.reset(0)
    se = Search(out)
    se.start(63)
    for t, (i, q) in enumerate(runs[0] + runs[1]):
        if t == 63:
            assert se.first == 63
            se.on = False                                    # Auswertung 63 wird verworfen
            out.c['discarded'] += 1
        se.sample(i, q)
        if t == 64:
            se.start(64 + 37)
    out.drain()

    # B: stop während einer Auswertung; stop+start; start+stop
    out.reset(0)
    se = Search(out)
    se.start(63)
    done900 = False
    t1300 = None
    for t, (i, q) in enumerate(runs[2] + runs[3] + runs[4]):
        if t == 127:
            assert se.sy.state == sync.SEEK and se.sy.timer == 63     # Auswertung 127 steht an
            se.on = False
            out.c['discarded'] += 1
        se.sample(i, q)
        if t == 128:
            se.stop()
        if t == 400:
            se.stop()
            se.start(470)
        if t >= 900 and not done900 and se.on and se.first is None and se.sy.state == sync.SEEK \
                and 30 <= se.sy.timer <= 55:
            done900 = True                                   # sicher keine Auswertung in Arbeit
            se.start(t + 90)
            se.stop()
            t1300 = t + 400
        if done900 and t == t1300:
            se.start(t + 63)
    assert done900
    out.drain()

    # C: Reset mitten in einer Auswertung (kein drain), danach neuer Lauf
    out.reset(0)
    se = Search(out)
    se.start(63)
    for t, (i, q) in enumerate(runs[1][:66]):
        if t == 63:
            se.on = False
            out.c['discarded'] += 1
        se.sample(i, q)
    out.reset(0)
    se = Search(out)
    se.start(63)
    for i, q in runs[1]:
        se.sample(i, q)
    out.drain()
    out.close()
    return out


def main(argv):
    if len(argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    m = argv[1]
    a = argv[2:]
    opt = dict(t0=0, num=1, shift=0, pi=False, nmax=None)

    def opts(rest):
        while rest:
            o = rest.pop(0)
            if o == '--t0':
                opt['t0'] = int(rest.pop(0))
            elif o == '--scale':
                opt['num'] = int(rest.pop(0))
                opt['shift'] = int(rest.pop(0))
            elif o == '--pi':
                opt['pi'] = True
            elif o == '--nmax':
                opt['nmax'] = int(rest.pop(0))
            else:
                raise SystemExit('unbekannte Option %s' % o)
    if m == 'ue':
        opts(a[2:])
        o = gen_ue(a[0], a[1], opt['t0'], opt['nmax'])
    elif m == 'bs':
        opts(a[2:])
        o = gen_bs(a[0], a[1], opt['t0'], opt['nmax'])
    elif m == 'synctest':
        opts(a[4:])
        o = gen_synctest(a[0], int(a[1]), int(a[2]), a[3], opt['num'], opt['shift'], opt['t0'], opt['pi'])
    elif m == 'silence':
        o = gen_silence(a[0])
    elif m == 'silence0':
        o = gen_silence0(a[0])
    elif m == 'stress':
        o = gen_stress(int(a[0]), a[1], a[2])
    elif m == 'ctl':
        o = gen_ctl(a[0], a[1])
    else:
        sys.stderr.write(__doc__)
        return 2
    print('ap24_gen %s: %s' % (m, ' '.join('%s=%d' % kv for kv in sorted(o.c.items()))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
