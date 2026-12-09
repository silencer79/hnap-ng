#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap19_prep.py - Stimulus- und Sollwertdateien fuer tb/ap19 (AP-19: hnap_nco, hnap_rx_ringbuf, hnap_rx_load).

Alle Sollwerte stammen aus dem Golden-Model (Ebene B): model/hnap_fxp/nco.py, ringbuf.py, fft64.py (AP-M1)
und - nur fuer den Satz "ext" - rx_frontend.load_window (AP-M3). Dieses Skript rechnet keine Sollwerte
selbst; es waehlt Faelle aus, ruft das Model auf und packt die Worte fuer $readmemh.

  ap19_prep.py nco  <nco_idx.txt> <nco_mix.txt> <ziel-praefix> [--seed S]
        Dateien aus "nco.py gen". Schreibt <p>.stim.hex, <p>.exp.hex, <p>.meta.
        Zusaetzlich mix_up- und Bypass-Faelle (nco.mix_up; Bypass: y = x).
  ap19_prep.py win  <rb_smp.txt> <rb_win.txt> <ziel-praefix>
        Dateien aus "ringbuf.py gen" (amtlicher Satz). Die Sollwerte der Fenster (roh, gemischt, Energie,
        valid) werden unveraendert aus <rb_win.txt> uebernommen; FFT-Ausgang ueber fft64.py.
  ap19_prep.py gen  <basic|rt|ext> <ziel-praefix> --raw <r0_rxin_i12.txt> [--seed S] [--nwin N] [--nraw R]
        Eigene Fallauswahl, Sollwerte ueber die Model-Klassen:
          basic  getaktet angehalten (wie der amtliche Satz), dazu ungueltige/zukuenftige Fenster,
                 mix_en = 0, Rohausgabe ohne FFT, Null- und Vollausschlag-Fenster, ferne n_ref
          rt     Echtzeit: frei laufender Abtasttakt, Auftraege in einer Warteschlange (auch auf
                 aufeinanderfolgenden Abtastwerten), nur Fenster mit Reserve
          ext    Blockexponent und mix_from nach rx_frontend.load_window (AP-M3)

Wortformate (Hex, hoechstwertiges Feld links):
  nco.stim  100 bit  {pre, up, bypass, set, theta[31:0], dtheta[31:0], xi[15:0], xq[15:0]}
                     pre = 1: Phase einen Takt vorher mit in_set ohne in_valid laden (dann set = 0)
  nco.exp   108 bit  {theta[31:0], 00, idx[9:0], sin[15:0], cos[15:0], yi[15:0], yq[15:0]}
  smp        32 bit  {i[15:0], q[15:0]}
  job       200 bit  {flags[7:0], jw[31:0], end[31:0], nref[31:0], theta[31:0], dtheta[31:0], mix_from[31:0]}
                     flags: bit0 fft, bit1 norm, bit2 mix_en, bit3 from_en;
                     jw = Zahl der geschriebenen Abtastwerte, ab der der Auftrag gestellt wird (t_wr - t0)
  ld.exp     56 bit  {0, raw, idx[5:0], re[23:0], im[23:0]}      64 Worte je Auftrag
  fo.exp     56 bit  {00, idx[5:0], re[23:0], im[23:0]}          64 Worte je FFT-Auftrag
  rs.exp     80 bit  {000, ok, exp[3:0], 00, energy[37:0], theta_next[31:0]}   ein Wort je Auftrag
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model'))
sys.dont_write_bytecode = True
from hnap_fxp import fixed, vecio, nco, ringbuf, fft64   # noqa: E402

M32 = (1 << 32) - 1
F_FFT, F_NORM, F_MIX, F_FROM = 1, 2, 4, 8


def hx(v, w):
    return '%0*x' % ((w + 3) // 4, v & ((1 << w) - 1))


def write_hex(fn, words):
    with open(fn, 'w') as f:
        for w in words:
            f.write(w + '\n')


def write_meta(fn, d):
    with open(fn, 'w') as f:
        for k in d:
            f.write('%s=%s\n' % (k, d[k]))


# --------------------------------------------------------------------------------------------- NCO
def formula_index(theta):
    """Die Formel aus dem Abnahmekriterium, unabhaengig vom Model hingeschrieben (u32-Arithmetik)."""
    return (((theta + (1 << 21)) & 0xFFFFFFFF) >> 22) & 0x3FF


def do_nco(argv):
    f_idx, f_mix, pre = argv[0], argv[1], argv[2]
    seed = 7
    if '--seed' in argv:
        seed = int(argv[argv.index('--seed') + 1])
    rng = random.Random(seed)
    stim = []
    exp = []
    st = dict(N_IDX=0, N_IDX_FORMULA_BAD=0, N_REC_POS=0, N_REC_NEG=0, N_REC_POS_FULL=0, N_REC_NEG_FULL=0,
              N_WRAP_UP=0, N_WRAP_DOWN=0, N_EDGE=0, N_MIX=0, N_UP=0, N_BYP=0, N_SAT=0, N_PRE=0)

    def add(up, byp, sset, th, dth, xi, xq, idx, s, c, yi, yq):
        pre = 0
        if sset and len(stim) % 3 == 1:             # jede dritte gesetzte Phase ueber in_set ohne in_valid
            pre, sset = 1, 0
            st['N_PRE'] += 1
        stim.append(hx((pre << 99) | (up << 98) | (byp << 97) | (sset << 96) | (th << 64) | ((dth & M32) << 32)
                       | ((xi & 0xFFFF) << 16) | (xq & 0xFFFF), 100))
        exp.append(hx((th << 76) | (idx << 64) | ((s & 0xFFFF) << 48) | ((c & 0xFFFF) << 32)
                      | ((yi & 0xFFFF) << 16) | (yq & 0xFFFF), 108))

    seen_all = set()
    for h, rows in vecio.read_records(f_idx, vecio.INTS):
        if h['dtheta'] == 'edges':
            for th, idx, s, c in rows:
                xi = rng.randint(-32768, 32767); xq = rng.randint(-32768, 32767)
                yi, yq = nco.mix_down(xi, xq, th)
                add(0, 0, 1, th, rng.getrandbits(32), xi, xq, idx, s, c, yi, yq)
                st['N_EDGE'] += 1
                st['N_IDX'] += 1
                st['N_IDX_FORMULA_BAD'] += int(idx != formula_index(th))
                seen_all.add(idx)
            continue
        dth = int(h['dtheta'])
        seen = set()
        prev = None
        for k, (th, idx, s, c) in enumerate(rows):
            xi = rng.randint(-32768, 32767); xq = rng.randint(-32768, 32767)
            yi, yq = nco.mix_down(xi, xq, th)
            # nur der erste Wert des Datensatzes setzt die Phase; danach laeuft der Akkumulator des DUT
            add(0, 0, 1 if k == 0 else 0, th, dth, xi, xq, idx, s, c, yi, yq)
            st['N_IDX'] += 1
            st['N_IDX_FORMULA_BAD'] += int(idx != formula_index(th))
            seen.add(idx)
            if prev is not None:
                if dth > 0 and th < prev:
                    st['N_WRAP_UP'] += 1          # Umlauf der Phase ueber 2^32
                if dth < 0 and th > prev:
                    st['N_WRAP_DOWN'] += 1
            prev = th
        seen_all |= seen
        if dth > 0:
            st['N_REC_POS'] += 1
            st['N_REC_POS_FULL'] += int(len(seen) == 1024)
        else:
            st['N_REC_NEG'] += 1
            st['N_REC_NEG_FULL'] += int(len(seen) == 1024)
    st['N_IDX_DISTINCT'] = len(seen_all)

    for h, rows in vecio.read_records(f_mix, vecio.INTS):
        for xi, xq, th, yi, yq in rows:
            s, c = nco.sincos(th)
            add(0, 0, 1, th, rng.getrandbits(32), xi, xq, nco.index(th), s, c, yi, yq)
            st['N_MIX'] += 1
            st['N_SAT'] += int(yi in (-32768, 32767) or yq in (-32768, 32767))
            # mix_up mit denselben Eingangswerten
            ui, uq = nco.mix_up(xi, xq, th)
            add(1, 0, 1, th, rng.getrandbits(32), xi, xq, nco.index(th), s, c, ui, uq)
            st['N_UP'] += 1
    # Bypass: y = x (rx_frontend.load_window: "sonst unveraendert"), Phase laeuft weiter
    th = rng.getrandbits(32)
    dth = fixed.wrap(rng.getrandbits(32), 32)
    for k in range(2000):
        xi = rng.choice((-32768, 32767, rng.randint(-32768, 32767)))
        xq = rng.choice((-32768, 32767, rng.randint(-32768, 32767)))
        byp = 1 if k % 3 else 0
        s, c = nco.sincos(th)
        yi, yq = (xi, xq) if byp else nco.mix_down(xi, xq, th)
        add(0, byp, 1 if k == 0 else 0, th, dth, xi, xq, nco.index(th), s, c, yi, yq)
        st['N_BYP'] += byp
        th = nco.step(th, dth)
    write_hex(pre + '.stim.hex', stim)
    write_hex(pre + '.exp.hex', exp)
    st['N'] = len(stim)
    write_meta(pre + '.meta', st)
    print('nco: %d Faelle' % len(stim))
    return 0


# --------------------------------------------------------------------------------------------- Lader
class JobSet:
    def __init__(self, t0):
        self.t0 = t0
        self.jobs = []
        self.ld = []
        self.fo = []
        self.rs = []
        self.st = dict(N_JOB=0, N_FFT=0, N_RAW=0, N_MIX=0, N_NOMIX=0, N_NORM=0, N_FROM=0, N_FROM_INSIDE=0,
                       N_VALID=0, N_INVALID=0, N_EDGE_OLD=0, N_EDGE_NEW=0, N_ADDR_WRAP=0, N_T32_WRAP=0,
                       N_E_ZERO=0, N_E_MAX=0, N_SAME_JW=0, N_CONSEC=0, EXP_MIN=99, EXP_MAX=0, E_MAX=0)
        self.last_jw = None

    def add(self, flags, t_wr, end, n_ref, th, dth, mix_from, stream, energy, ok, e, th_next, fo, back):
        jw = (t_wr - self.t0) & M32
        self.jobs.append(hx((flags << 192) | (jw << 160) | ((end & M32) << 128) | ((n_ref & M32) << 96)
                            | ((th & M32) << 64) | ((dth & M32) << 32) | (mix_from & M32), 200))
        raw = 0 if flags & F_FFT else 1
        assert len(stream) == 64
        for j, (a, b) in enumerate(stream):
            assert fixed.fits(a, 16) and fixed.fits(b, 16)
            self.ld.append(hx((raw << 54) | (j << 48) | ((a & 0xFFFFFF) << 24) | (b & 0xFFFFFF), 56))
        if flags & F_FFT:
            fr, fi = fo
            for j in range(64):
                assert fixed.fits(fr[j], 24) and fixed.fits(fi[j], 24)
                self.fo.append(hx((j << 48) | ((fr[j] & 0xFFFFFF) << 24) | (fi[j] & 0xFFFFFF), 56))
        assert 0 <= energy < (1 << 38) and 0 <= e <= 14
        self.rs.append(hx((int(ok) << 76) | (e << 72) | (energy << 32) | (th_next & M32), 80))
        s = self.st
        s['N_JOB'] += 1
        s['N_FFT' if flags & F_FFT else 'N_RAW'] += 1
        s['N_MIX' if flags & F_MIX else 'N_NOMIX'] += 1
        s['N_NORM'] += int(bool(flags & F_NORM))
        s['N_FROM'] += int(bool(flags & F_FROM))
        s['N_VALID' if ok else 'N_INVALID'] += 1
        s['N_EDGE_OLD'] += int(back == 192)
        s['N_EDGE_NEW'] += int(back == 0)
        s['N_ADDR_WRAP'] += int(((end - 63) & 0xFF) > (end & 0xFF))          # Ueberlauf der 8-bit-Adresse
        s['N_T32_WRAP'] += int(((end - 63) & M32) > (end & M32))             # Umlauf des 32-bit-Index
        s['N_E_ZERO'] += int(energy == 0)
        s['N_E_MAX'] += int(energy == 1 << 37)
        s['E_MAX'] = max(s['E_MAX'], energy)
        s['EXP_MIN'] = min(s['EXP_MIN'], e)
        s['EXP_MAX'] = max(s['EXP_MAX'], e)
        if self.last_jw is not None:
            s['N_SAME_JW'] += int(jw == self.last_jw)
            s['N_CONSEC'] += int(jw == self.last_jw + 1)
        self.last_jw = jw

    def write(self, pre, smp):
        write_hex(pre + '.smp.hex', [hx(((a & 0xFFFF) << 16) | (b & 0xFFFF), 32) for a, b in smp])
        write_hex(pre + '.job.hex', self.jobs)
        write_hex(pre + '.ld.exp.hex', self.ld)
        write_hex(pre + '.fo.exp.hex', self.fo if self.fo else ['0' * 14])
        write_hex(pre + '.rs.exp.hex', self.rs)
        m = dict(self.st)
        m['T0_HEX'] = '%08x' % self.t0
        m['NSMP'] = len(smp)
        m['N_LD'] = len(self.ld)
        m['N_FO'] = len(self.fo)
        m['N_RS'] = len(self.rs)
        write_meta(pre + '.meta', m)
        print('%s: %d Abtastwerte, %d Auftraege' % (os.path.basename(pre), len(smp), len(self.jobs)))


def fft_of(stream):
    fr, fi, ovf = fft64.fft64([a for a, b in stream], [b for a, b in stream], 24, False, 16)
    assert not ovf
    return fr, fi


def do_win(argv):
    """Amtlicher Satz aus ringbuf.py gen: Sollwerte unveraendert aus der Datei."""
    f_smp, f_win, pre = argv
    (h, smp), = vecio.read_records(f_smp, vecio.INTS)
    t0 = int(h['t0'])
    js = JobSet(t0)
    for h, rows in vecio.read_records(f_win, vecio.INTS):
        t_wr = int(h['t_wr']); end = int(h['end']); n_ref = int(h['n_ref'])
        th = int(h['theta_ref']); dth = int(h['dtheta'])
        mixed = [(r[2], r[3]) for r in rows]
        th_next = nco.phase_at(th, dth, fixed.wrap(end + 1 - n_ref, 32))
        back = (t_wr - 1 - end) & M32
        js.add(F_FFT | F_MIX, t_wr, end, n_ref, th, dth, 0, mixed, int(h['energy']), int(h['valid']), 0,
               th_next, fft_of(mixed), back)
    js.write(pre, smp)
    return 0


def sample_stream(raw, rng, nraw, total):
    """Die ersten nraw Rohwerte (I12 << 4) + Abschnitte: Zufall, Vollausschlag-Ecken, Stille,
    Dauer-Vollausschlag, leise, Zweierpotenzen."""
    smp = [(a << 4, b << 4) for h, d in vecio.read_records(raw, vecio.INTS) for a, b in d][:nraw]
    marks = {}
    first = ['zero', 'max', 'quiet', 'pow2', 'corner', 'max', 'pow2', 'zero', 'pow2']   # jede Art mindestens einmal
    while len(smp) < total:
        kind = first.pop(0) if first else rng.choice(('rand', 'rand', 'corner', 'zero', 'max', 'quiet', 'pow2'))
        n = rng.randint(280, 600)
        if kind == 'rand':
            smp += [(rng.randint(-32768, 32767), rng.randint(-32768, 32767)) for _ in range(n)]
        elif kind == 'corner':
            smp += [(rng.choice((-32768, 32767)), rng.choice((-32768, 32767))) for _ in range(n)]
        elif kind == 'zero':
            smp += [(0, 0)] * n
        elif kind == 'max':
            smp += [(-32768, -32768)] * n
        elif kind == 'pow2':                # groesster Betrag genau 2^k, nur als negativer Wert
            k = rng.randint(0, 14)
            smp += [(-(1 << k), rng.randint(0, (1 << k) - 1)) if i % 2 else (rng.randint(0, (1 << k) - 1), -(1 << k))
                    for i in range(n)]
        else:
            sh = rng.randint(1, 15)
            smp += [(rng.randint(-32768, 32767) >> sh, rng.randint(-32768, 32767) >> sh) for _ in range(n)]
        marks[len(smp) - 1] = kind          # letzter Abtastwert des Abschnitts
    return smp[:total], marks


def pick_phase(rng):
    th = rng.getrandbits(32)
    r = rng.random()
    if r < 0.15:
        dth = fixed.wrap(rng.getrandbits(32), 32)
    elif r < 0.20:
        dth = rng.choice((0, 0x7FFFFFFF, -(1 << 31), 1, -1))
    else:
        dth = rng.randint(-(1 << 26), 1 << 26)
    return th, dth


def pick_nref(rng, end):
    r = rng.random()
    if r < 0.6:
        return end - rng.randint(0, 400)
    if r < 0.75:
        return end + rng.randint(1, 400)                  # Bezugspunkt hinter dem Fenster
    if r < 0.9:
        return end - rng.randint(0, (1 << 31) - 1 - 64)   # weit zurueck (dn bis knapp 2^31)
    return end + rng.randint(64, 1 << 31)                 # weit voraus (dn bis -2^31)


def do_gen(argv):
    kind, pre = argv[0], argv[1]
    raw = argv[argv.index('--raw') + 1]
    seed = int(argv[argv.index('--seed') + 1]) if '--seed' in argv else 11
    nwin = int(argv[argv.index('--nwin') + 1]) if '--nwin' in argv else 500
    rng = random.Random(seed)
    if kind == 'ext':
        from hnap_fxp import rx_frontend
    nraw = int(argv[argv.index('--nraw') + 1]) if '--nraw' in argv else 6000
    total = nraw + 16 * nwin
    smp, marks = sample_stream(raw, rng, nraw, total)
    t0 = (1 << 32) - 4000 - rng.randint(0, 255)           # Index laeuft im Satz ueber 2^32
    js = JobSet(t0)
    rb = ringbuf.RingBuf()
    nxt = 255
    for j, (a, b) in enumerate(smp):
        t = t0 + j                                        # nicht umgebrochen (fuer load_window)
        rb.write(t & M32, a, b)
        force = None
        if j >= 255 and j in marks and marks[j] in ('zero', 'max', 'quiet', 'pow2'):
            force = marks[j]
        if j < nxt and force is None:
            continue
        if j >= nxt:
            if kind == 'rt':
                r = rng.random()
                nxt = j + (1 if r < 0.25 else rng.randint(2, 7) if r < 0.40 else rng.randint(8, 40))
            else:
                r = rng.random()
                nxt = j + (1 if r < 0.15 else rng.randint(2, 30))
        nrep = 1 if kind == 'rt' or rng.random() < 0.9 else 2      # zwei Auftraege zum selben t_wr
        for _ in range(nrep):
            # Lage des Fensters
            if force is not None:
                back = rng.randint(0, 150) if kind != 'rt' else rng.randint(0, 64)
                if force in ('quiet', 'pow2'):
                    back = rng.randint(0, 64)
            elif kind == 'rt':
                back = rng.randint(0, 64)
            else:
                r = rng.random()
                if r < 0.15:
                    back = 0
                elif r < 0.30:
                    back = 192
                elif r < 0.75:
                    back = rng.randint(0, 192)
                elif r < 0.90:
                    back = rng.randint(193, 420)          # aeltester Wert schon ueberschrieben
                else:
                    back = -rng.randint(1, 40)            # juengster Wert noch nicht geschrieben
            end = t - back
            n_ref = pick_nref(rng, end)
            th, dth = pick_phase(rng)
            th_next = nco.phase_at(th, dth, fixed.wrap(end + 1 - n_ref, 32))
            ok = rb.valid(end & M32)
            if kind in ('basic', 'rt'):
                mix = rng.random() < 0.75
                fft = True if kind == 'rt' and rng.random() < 0.85 else rng.random() < 0.8
                w = rb.window(end & M32)
                stream = rb.load(end & M32, n_ref & M32, th, dth) if mix else w
                flags = (F_FFT if fft else 0) | (F_MIX if mix else 0)
                js.add(flags, (t + 1) & M32, end, n_ref, th, dth, rng.getrandbits(32), stream,
                       rb.energy(end & M32), ok, 0, th_next, fft_of(stream) if fft else None, back)
            else:
                # Ergaenzungen nach rx_frontend.load_window: Sollwerte X, e, E aus dem Model
                mode = rng.choice(('raw', 'mix', 'from', 'from', 'nonorm'))
                if mode == 'raw':
                    flags = F_FFT | F_NORM
                    mixarg = None
                    mix_from = rng.getrandbits(32)
                elif mode == 'mix':
                    flags = F_FFT | F_NORM | F_MIX
                    mix_from = end - 63 - rng.randint(0, 500)
                    mixarg = (n_ref, th, dth, mix_from)
                elif mode == 'from':
                    flags = F_FFT | F_NORM | F_MIX | F_FROM
                    mix_from = end - 63 + rng.choice((rng.randint(-200, 200), rng.randint(0, 64), 0, 1, 63, 64))
                    mixarg = (n_ref, th, dth, mix_from)
                else:
                    flags = F_FFT | F_MIX | F_FROM         # ohne Blockexponent: nur wenn e = 0 pruefbar
                    mix_from = end - 63 + rng.randint(-10, 70)
                    mixarg = (n_ref, th, dth, mix_from)
                fr, fi, e, en = rx_frontend.load_window(rb, end, mixarg)
                if not (flags & F_NORM) and e != 0:
                    flags |= F_NORM
                # Eingangsfolge der FFT aus den Model-Bausteinen (Definition im Kopf von rx_frontend.py);
                # sie muss ueber fft64.py genau die Model-Ausgabe X ergeben, sonst Abbruch.
                stream = []
                for k, (ri, rq) in enumerate(rb.window(end & M32)):
                    tt = end - 63 + k
                    xa, xb = ri << e, rq << e
                    if mixarg is not None and tt >= mix_from:
                        xa, xb = nco.mix_down(xa, xb, nco.phase_at(th, dth, tt - n_ref))
                    stream.append((xa, xb))
                assert fft_of(stream) == (fr, fi), 'Eingangsfolge passt nicht zu load_window'
                js.add(flags, (t + 1) & M32, end, n_ref, th, dth, mix_from, stream, en, ok, e, th_next,
                       (fr, fi), back)
                if mode == 'from' and 0 < mix_from - (end - 63) < 64:
                    js.st['N_FROM_INSIDE'] += 1
    js.write(pre, smp)
    return 0


def main(argv):
    if len(argv) >= 5 and argv[1] == 'nco':
        return do_nco(argv[2:])
    if len(argv) == 5 and argv[1] == 'win':
        return do_win(argv[2:])
    if len(argv) >= 6 and argv[1] == 'gen' and argv[2] in ('basic', 'rt', 'ext'):
        return do_gen(argv[2:])
    sys.stderr.write(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
