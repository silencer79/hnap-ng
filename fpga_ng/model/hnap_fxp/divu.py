"""
divu.py - bitgenaues Model des seriellen Dividierers `hnap_divu` (AP-M1, normativ für AP-15).

ARCH §6.3: u24 / u24 -> u24, seriell. Präzisierungen dieses Models (docs/abweichungen/apm1.md):

  divu(n, d, frac = 0)  ->  (q, r, ovf, dbz)
     q   = floor(n * 2^frac / d), Abschneiden (keine Rundung), QW = 24 bit
     r   = (n * 2^frac) mod d  (Rest, < d)
     ovf = 1, wenn der Quotient nicht in 24 bit passt  -> q = 2^24 - 1 (Sättigung), r = 0
     dbz = 1 bei d = 0                                  -> q = 2^24 - 1 (Sättigung), r = 0, ovf = 1
  frac (0..24) ist ein Parameter der Instanz (Zahl der Nachkommabits des Quotienten): frac = 0 ist die
  Ganzzahldivision, frac > 0 liefert den Kehrwert/Quotienten als Festkommazahl u24.frac.

  divu_serial() ist dieselbe Funktion als rückstellende (restoring) Division, ein Quotientenbit je
  Schritt, 24 + frac Schritte - das Schema für die RTL-Nachbildung. Beide Funktionen sind bitgleich
  (tb/apm1/run.py prüft das).

Aufruf als Programm: Vektoren für tb/ap15 (Format D09 §8.2):
    python3 divu.py gen <ausgabedatei> [--n FÄLLE] [--seed S] [--frac F]
"""
import random
import sys

try:
    from . import vecio
except ImportError:
    import vecio

NW = 24
DW = 24
QW = 24
QMAX = (1 << QW) - 1


def divu(n, d, frac=0):
    assert 0 <= n < (1 << NW) and 0 <= d < (1 << DW) and 0 <= frac <= 24
    if d == 0:
        return (QMAX, 0, 1, 1)
    num = n << frac
    q = num // d
    if q > QMAX:
        return (QMAX, 0, 1, 0)
    return (q, num - q * d, 0, 0)


def divu_serial(n, d, frac=0):
    """Rückstellende Division, MSB zuerst: Rest r (DW + 1 bit), Dividend n * 2^frac (NW + frac bit)."""
    assert 0 <= n < (1 << NW) and 0 <= d < (1 << DW) and 0 <= frac <= 24
    if d == 0:
        return (QMAX, 0, 1, 1)
    nbits = NW + frac
    num = n << frac
    r = 0
    q = 0
    ovf = 0
    for i in range(nbits - 1, -1, -1):
        r = (r << 1) | ((num >> i) & 1)
        bit = 1 if r >= d else 0
        if bit:
            r -= d
        if i >= QW and bit:
            ovf = 1                       # Quotientenbit oberhalb von QW
        q = ((q << 1) | bit) & QMAX
    if ovf:
        return (QMAX, 0, 1, 0)
    return (q, r, 0, 0)


def gen_cases(n, seed, frac=0):
    rng = random.Random(seed)
    top = (1 << NW) - 1
    c = []
    edge = [0, 1, 2, 3, 255, 256, (1 << 12), (1 << 23) - 1, (1 << 23), (1 << 23) + 1, top - 1, top]
    for a in edge:
        for b in edge:
            c.append((a, b))
    k = 0
    while len(c) < n:
        m = k % 4
        if m == 0:
            c.append((rng.randint(0, top), rng.randint(0, top)))
        elif m == 1:                       # kleiner Divisor
            c.append((rng.randint(0, top), rng.randint(0, 1 << rng.randint(0, 12))))
        elif m == 2:                       # beide log-gleichverteilt
            c.append((rng.getrandbits(rng.randint(1, NW)), rng.getrandbits(rng.randint(1, DW))))
        else:                              # nahe an exakter Teilbarkeit
            d = rng.randint(1, 1 << 12)
            q = rng.randint(0, top // d)
            c.append((min(top, max(0, q * d + rng.randint(-1, 1))), d))
        k += 1
    return c


def write_vectors(fn, n, seed, frac=0):
    rows = [(a, b) + divu(a, b, frac) for a, b in gen_cases(n, seed, frac)]
    vecio.write_records(fn, [([('frac', frac), ('cols', 'n,d,q,r,ovf,dbz')], rows)])
    return len(rows)


def main(argv):
    if len(argv) < 3 or argv[1] != 'gen':
        print(__doc__)
        return 2
    n = 100000; seed = 1; frac = 0
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        elif o == '--frac': frac = int(a.pop(0))
        else:
            print('unbekannte Option', o); return 2
    print('%s: %d Fälle, frac=%d' % (argv[2], write_vectors(argv[2], n, seed, frac), frac))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
