"""
loop.py - Golden-Model von `hnap_loop` (AP-32, ARCH §6.7): interne Schleife TX -> RX bei 256 kS/s.

    TX-Abtastwert -> Verzögerung -> Pegel (Rechtsschieben) -> CFO-Dreher -> Rauschen -> RX-Eingang

Der CFO-Dreher ist `nco.mix_up` aus nco.py (AP-M1, normativ für hnap_nco): Phase u32, Frequenzwort
s32, Sinus-ROM 1024 x s16.15, Rundung halb aufwärts, Sättigung s16; Phase wird nach dem Mischen
fortgeschaltet (Nco.mix_down_step, hier mit +theta). Alles Übrige ist Festlegung von AP-32
(docs/abweichungen/ap32.md §6):

  x[n] = n-ter TX-Abtastwert seit tb_valid = 1, y[m] = RX-Abtastwert m; nach x[n] wird y[n+1]
  berechnet, y[0] = 0. Mit den Registerwerten bei der Übernahme von x[n]
  (D = max(LOOP_DELAY, 1), sh = LOOP_GAIN[3:0], L = LOOP_GAIN[15:8], c = LOOP_CFO):
     v      = x[n + 1 - D] falls n + 1 >= D, sonst (0, 0)
     g      = v (sh = 0) bzw. (v + 2^(sh-1)) >> sh je Komponente (arithmetisch)
     r      = g (c = 0) bzw. nco.mix_up(g, theta);   theta' = (theta + c) mod 2^32
     s'     = xorshift32(s) (s ^= s << 13; s ^= s >> 17; s ^= s << 5; Start 0x12345678)
     nz     = (s16(s'[31:16]) * L) >> 10, (s16(s'[15:0]) * L) >> 10   (arithmetisch)
     y[n+1] = sat16(r + nz)

Aufruf als Programm (Erwartungsdatei für tb/ap32):
    python3 loop.py run <tx.txt> <sched.txt> <out.txt> [--n N]
        tx.txt    : je Zeile 'i q' (x[0], x[1], ...)
        sched.txt : je Zeile 'k reg wert' - Register (delay|cfo|gain) gilt ab der Berechnung,
                    die x[k] übernimmt (also ab y[k+1]); Zeilen aufsteigend nach k
        out.txt   : je Zeile 'i q' = y[0] ... y[N-1]
"""
import sys

try:
    from . import fixed, nco
except ImportError:
    import fixed, nco

DEPTH = 4096
XS_SEED = 0x12345678
M32 = 0xFFFFFFFF


def xorshift32(s):
    s ^= (s << 13) & M32
    s ^= s >> 17
    s ^= (s << 5) & M32
    return s & M32


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def gain(v, sh):
    if sh == 0:
        return v
    return (v + (1 << (sh - 1))) >> sh


class Loop:
    def __init__(self):
        self.mem = [(0, 0)] * DEPTH
        self.n = 0                  # Zahl der übernommenen TX-Abtastwerte
        self.theta = 0
        self.s = XS_SEED
        self.delay = 0
        self.cfo = 0
        self.gain = 0

    def push(self, xi, xq):
        """Übernimmt x[n] und liefert y[n+1]."""
        assert fixed.fits(xi, 16) and fixed.fits(xq, 16)
        n = self.n
        self.mem[n % DEPTH] = (xi, xq)
        self.n += 1
        d = max(self.delay & 0xFFF, 1)
        sh = self.gain & 0xF
        lvl = (self.gain >> 8) & 0xFF
        c = fixed.wrap(self.cfo & M32, 32)
        if n + 1 >= d:
            vi, vq = self.mem[(n + 1 - d) % DEPTH]
        else:
            vi, vq = 0, 0
        gi, gq = gain(vi, sh), gain(vq, sh)
        if c == 0:
            ri, rq = gi, gq
        else:
            ri, rq = nco.mix_up(gi, gq, self.theta)
        self.theta = nco.step(self.theta, c)
        self.s = xorshift32(self.s)
        ni = (s16(self.s >> 16) * lvl) >> 10
        nq = (s16(self.s) * lvl) >> 10
        return fixed.sat(ri + ni, 16), fixed.sat(rq + nq, 16)


def run(tx, sched, n_out=None):
    """tx: Liste (i, q); sched: Liste (k, name, wert), aufsteigend nach k -> y[0..]."""
    lp = Loop()
    y = [(0, 0)]
    si = 0
    for k, (xi, xq) in enumerate(tx):
        while si < len(sched) and sched[si][0] <= k:
            _, name, val = sched[si]
            setattr(lp, name, val)
            si += 1
        y.append(lp.push(xi, xq))
        if n_out is not None and len(y) >= n_out:
            break
    return y if n_out is None else y[:n_out]


def _read_pairs(fn):
    out = []
    with open(fn) as f:
        for l in f:
            l = l.split('#')[0].strip()
            if l:
                a, b = l.split()[:2]
                out.append((int(a), int(b)))
    return out


def main(argv):
    if len(argv) < 5 or argv[1] != 'run':
        print(__doc__)
        return 2
    tx = _read_pairs(argv[2])
    sched = []
    with open(argv[3]) as f:
        for l in f:
            l = l.split('#')[0].strip()
            if l:
                k, name, val = l.split()
                assert name in ('delay', 'cfo', 'gain')
                sched.append((int(k), name, int(val, 0)))
    n_out = None
    if '--n' in argv:
        n_out = int(argv[argv.index('--n') + 1])
    y = run(tx, sched, n_out)
    with open(argv[4], 'w') as f:
        for i, q in y:
            f.write('%d %d\n' % (i, q))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
