"""
ringbuf.py - bitgenaues Model von `hnap_rx_ringbuf` und des Fensterzugriffs von `hnap_rx_load`
(AP-M1, normativ für AP-19 und AP-M3).

ARCH §5.4: Der Ringpuffer speichert die letzten 256 Abtastwerte roh (s16.15 je Komponente, vor dem NCO),
adressiert mit t_abs[7:0]. Jede Auswertung ist durch (Endindex des Fensters, NCO-Zustand) bestimmt.

Festlegungen dieses Models (docs/abweichungen/apm1.md):
  * write(t_abs, i, q): mem[t_abs & 0xff] = (i, q). t_abs ist der laufende Abtastindex (u32, läuft um).
  * Fenster (end, n): die n Abtastwerte mit den Indizes end - n + 1 ... end (end eingeschlossen),
    in zeitlicher Reihenfolge; Adresse = Index & 0xff, also mit Überlauf der 8-bit-Adresse.
    n = 64 für die FFT, 1 <= n <= 256 erlaubt.
  * Gültigkeit: ein Fenster ist nur lesbar, solange sein ältester Wert noch nicht überschrieben ist und
    sein jüngster schon geschrieben wurde:  (t_wr - 1 - end) mod 2^32 <= 256 - n, mit t_wr = Index des
    nächsten zu schreibenden Abtastwerts. Sonst valid = 0 (das Model liefert trotzdem den Speicherinhalt,
    wie es die Hardware täte).
  * Energie E(end, n) = Summe i^2 + q^2 über das Fenster, exakt, u38 bei n = 64.
  * load(end, n_ref, theta_ref, dtheta, n): Fenster nachträglich gemischt (hnap_rx_load):
        theta(t) = (theta_ref + dtheta * (t - n_ref)) mod 2^32,  y = nco.mix_down(x(t), theta(t)),
    Ausgabe in zeitlicher Reihenfolge = FFT-Eingangsindex 0..n-1.

Aufruf als Programm: Vektoren für tb/ap19 (Format D09 §8.2):
    python3 ringbuf.py gen <ausgabe-präfix> [--n FENSTER] [--seed S] [--raw r0_rxin_i12.txt]
"""
import random
import sys

try:
    from . import fixed, vecio, nco
except ImportError:
    import fixed, vecio, nco

DEPTH = 256
AW = 8
T_MASK = (1 << 32) - 1


class RingBuf:
    def __init__(self):
        self.mem = [(0, 0)] * DEPTH
        self.t_wr = 0                      # Index des nächsten zu schreibenden Abtastwerts (u32)

    def write(self, t_abs, i, q):
        assert fixed.fits(i, 16) and fixed.fits(q, 16)
        self.mem[t_abs & (DEPTH - 1)] = (i, q)
        self.t_wr = (t_abs + 1) & T_MASK

    def push(self, i, q):
        self.write(self.t_wr, i, q)

    def valid(self, end, n=64):
        assert 1 <= n <= DEPTH
        return ((self.t_wr - 1 - end) & T_MASK) <= DEPTH - n

    def window(self, end, n=64):
        assert 1 <= n <= DEPTH
        return [self.mem[(end - n + 1 + j) & (DEPTH - 1)] for j in range(n)]

    def energy(self, end, n=64):
        return sum(i * i + q * q for i, q in self.window(end, n))

    def load(self, end, n_ref, theta_ref, dtheta, n=64):
        out = []
        for j in range(n):
            t = (end - n + 1 + j) & T_MASK
            dn = fixed.wrap(t - n_ref, 32)
            i, q = self.mem[t & (DEPTH - 1)]
            out.append(nco.mix_down(i, q, nco.phase_at(theta_ref, dtheta, dn)))
        return out


def write_vectors(prefix, nwin, seed, raw=None):
    """<prefix>_smp.txt: Eingangsfolge 'i q' (t_abs = t0 + Zeilennummer, t0 in der Kopfzeile);
    <prefix>_win.txt: je Fenster ein Datensatz (Kopf: t_wr, end, n_ref, theta_ref, dtheta, energy, valid),
    Zeilen 'raw_i raw_q mix_i mix_q'. Die Fenster werden nach dem Schreiben von t_wr - 1 gelesen."""
    rng = random.Random(seed)
    if raw:
        smp = [(a << 4, b << 4) for h, d in vecio.read_records(raw, vecio.INTS) for a, b in d]
    else:
        smp = []
    nsmp = max(4096, nwin * 24)
    k = 0
    while len(smp) < nsmp:
        if k % 512 < 64:
            smp.append((rng.choice((-32768, 32767)), rng.choice((-32768, 32767))))   # Vollausschlag
        else:
            smp.append((rng.randint(-32768, 32767), rng.randint(-32768, 32767)))
        k += 1
    t0 = (1 << 32) - 1000                  # Start kurz vor dem Umlauf des 32-bit-Index
    rb = RingBuf()
    wins = []
    every = max(1, len(smp) // nwin)
    for j, (a, b) in enumerate(smp):
        t = (t0 + j) & T_MASK
        rb.write(t, a, b)
        if j >= 255 and (j % every == 0 or j in (255, 256, 999, 1000, 1001)):
            back = rng.randint(0, DEPTH - 64) if j % 3 else rng.choice((0, DEPTH - 64))
            end = (t - back) & T_MASK
            n_ref = (end - rng.randint(0, 400)) & T_MASK
            th = rng.getrandbits(32)
            dth = fixed.wrap(rng.getrandbits(32), 32) if j % 5 == 0 else rng.randint(-(1 << 26), 1 << 26)
            w = rb.window(end)
            m = rb.load(end, n_ref, th, dth)
            h = [('t_wr', rb.t_wr), ('end', end), ('n_ref', n_ref), ('theta_ref', th), ('dtheta', dth),
                 ('energy', rb.energy(end)), ('valid', int(rb.valid(end)))]
            wins.append((h, [x + y for x, y in zip(w, m)]))
    vecio.write_records(prefix + '_smp.txt', [([('t0', t0)], smp)])
    vecio.write_records(prefix + '_win.txt', wins)
    return len(smp), len(wins)


def main(argv):
    if len(argv) < 3 or argv[1] != 'gen':
        print(__doc__)
        return 2
    n = 500; seed = 1; raw = None
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        elif o == '--raw': raw = a.pop(0)
        else:
            print('unbekannte Option', o); return 2
    ns, nw = write_vectors(argv[2], n, seed, raw)
    print('%s_smp.txt: %d Abtastwerte, %s_win.txt: %d Fenster' % (argv[2], ns, argv[2], nw))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
