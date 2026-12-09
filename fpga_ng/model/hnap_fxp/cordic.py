"""
cordic.py - bitgenaues Model des seriellen CORDIC `hnap_cordic` (AP-M1, normativ für AP-15).

ARCH §6.3: Vektor- und Rotationsmodus, 18 Iterationen, Eingang s24/s24, Phase s18 (2^18 = 2 pi).
Präzisierungen dieses Models (docs/abweichungen/apm1.md):

  Gemeinsamer Ablauf beider Modi
    1. Vorrotation um pi (Vorzeichenwechsel von x und y), damit der Restwinkel in [-pi/2, +pi/2] liegt.
    2. Blocknormierung: s = Zahl der Linksschiebungen, bis max(|x|, |y|) in [2^23, 2^24) liegt (0..23);
       beide Komponenten werden um s + GB geschoben (GB = 2 Schutzbits). Interne Breite XW = 30 bit.
    3. 18 Iterationen i = 0..17 mit arithmetischer Schiebung (>>> i, Abschneiden Richtung -unendlich):
         Vektormodus (d = +1, wenn y >= 0, sonst -1):  x' = x + d*(y >>> i); y' = y - d*(x >>> i); z' = z + d*ATAN[i]
         Rotationsmodus (d = +1, wenn z >= 0, sonst -1): x' = x - d*(y >>> i); y' = y + d*(x >>> i); z' = z - d*ATAN[i]
       z ist ein 24-bit-Akkumulator mit Umlauf (2^24 = 2 pi, 6 Zusatz-Nachkommabits gegenüber der Phase s18).
       ATAN[i] = round(atan(2^-i) / (2 pi) * 2^24).
    4. Gewinnausgleich: v = (v * KINV + 2^16) >>> 17 mit KINV = round(2^17 / K), K = prod sqrt(1 + 4^-i), i = 0..17.

  Vektormodus  vector(x, y) -> (phase, mag, mag_m, exp, zero)
       phase  s18 = wrap18((z + 32) >>> 6); +pi erscheint als -2^17
       mag_m  u28 Mantisse des Betrags, Betrag = mag_m / 2^(exp + GB)
       exp    u5  = s (0..23)
       mag    u25 = (mag_m + 2^(exp+GB-1)) >> (exp + GB), ganzzahlig gerundeter Betrag
       zero   1, wenn x = y = 0 (dann phase = 0, mag = 0, mag_m = 0, exp = 0)
     Die Mantisse ist nötig, weil ein ganzzahliger Betrag bei kleinen Eingängen schon durch seine
     Auflösung mehr als 1e-4 relativ abweicht (Betrag < 5000). Das Kriterium "Betrag <= 1e-4 relativ"
     gilt für mag_m / 2^(exp+GB) über den gesamten Eingangsbereich, für `mag` ab hypot >= 2^14.

  Rotationsmodus  rotate(x, y, angle) -> (xr, yr)
       dreht (x, y) um +angle (s18); Ausgang s25, gewinnkompensiert, auf Ganzzahl gerundet
       ((v + 2^(s+GB-1)) >>> (s + GB)).

Taktzahl in RTL (Schätzung): 1 Laden/Vorrotation + 1 Normierung + 18 Iterationen + 1 Gewinn + 1 Ausgabe = 22.

Aufruf als Programm: Vektoren für tb/ap15 (Format D09 §8.2):
    python3 cordic.py gen <ausgabe-präfix> [--n FÄLLE] [--seed S]
"""
import math
import random
import sys

try:
    from . import fixed, vecio
except ImportError:
    import fixed, vecio

IN_W = 24                  # Eingang s24
PH_W = 18                  # Phase s18, 2^18 = 2 pi
Z_W = 24                   # interner Winkelakkumulator
NITER = 18
GB = 2                     # Schutzbits unterhalb des normierten Eingangs
X_W = 30                   # interne Breite von x, y
OUT_W = 25                 # Rotationsausgang s25
K_FRAC = 17
ATAN = [int(round(math.atan(2.0 ** -i) / (2.0 * math.pi) * (1 << Z_W))) for i in range(NITER)]
K_GAIN = 1.0
for _i in range(NITER):
    K_GAIN *= math.sqrt(1.0 + 4.0 ** -_i)
KINV = int(round((1 << K_FRAC) / K_GAIN))          # 79594
Z_PI = 1 << (Z_W - 1)
Z_HALF_PI = 1 << (Z_W - 2)


def _norm_shift(x, y):
    m = max(abs(x), abs(y))
    assert 0 < m <= (1 << (IN_W - 1))
    return (IN_W - 1) - (m.bit_length() - 1)       # m << s in [2^23, 2^24)


def _iterate_vec(x, y, z):
    for i in range(NITER):
        xs = x >> i
        ys = y >> i
        if y >= 0:         # Drehung um -atan(2^-i)
            x, y = x + ys, y - xs
            z = z + ATAN[i]
        else:              # Drehung um +atan(2^-i)
            x, y = x - ys, y + xs
            z = z - ATAN[i]
        assert fixed.fits(x, X_W) and fixed.fits(y, X_W)
        z = fixed.wrap(z, Z_W)
    return x, y, z


def _kcomp(v):
    return (v * KINV + (1 << (K_FRAC - 1))) >> K_FRAC


def vector(x, y):
    """Vektormodus. x, y: s24. Rückgabe (phase s18, mag u25, mag_m u28, exp u5, zero)."""
    assert fixed.fits(x, IN_W) and fixed.fits(y, IN_W)
    if x == 0 and y == 0:
        return (0, 0, 0, 0, 1)
    z = 0
    if x < 0:
        x, y, z = -x, -y, Z_PI
    s = _norm_shift(x, y)
    x <<= s + GB
    y <<= s + GB
    x, y, z = _iterate_vec(x, y, fixed.wrap(z, Z_W))
    phase = fixed.wrap((z + (1 << (Z_W - PH_W - 1))) >> (Z_W - PH_W), PH_W)
    mag_m = _kcomp(x)
    assert 0 <= mag_m < (1 << 28)
    mag = (mag_m + (1 << (s + GB - 1))) >> (s + GB)
    return (phase, mag, mag_m, s, 0)


def rotate(x, y, angle):
    """Rotationsmodus: (x + jy) * exp(j * angle). x, y: s24; angle: s18. Rückgabe (xr, yr) s25."""
    assert fixed.fits(x, IN_W) and fixed.fits(y, IN_W) and fixed.fits(angle, PH_W)
    if x == 0 and y == 0:
        return (0, 0)
    z = angle << (Z_W - PH_W)
    if z > Z_HALF_PI or z < -Z_HALF_PI:
        x, y = -x, -y
        z = fixed.wrap(z - Z_PI, Z_W)
    s = _norm_shift(x, y)
    x <<= s + GB
    y <<= s + GB
    x, y, z = _iterate_rot(x, y, z)
    sh = s + GB
    xr = (_kcomp(x) + (1 << (sh - 1))) >> sh
    yr = (_kcomp(y) + (1 << (sh - 1))) >> sh
    assert fixed.fits(xr, OUT_W) and fixed.fits(yr, OUT_W)
    return (xr, yr)


def _iterate_rot(x, y, z):
    for i in range(NITER):
        xs = x >> i
        ys = y >> i
        if z >= 0:         # Drehung um +atan(2^-i)
            x, y = x - ys, y + xs
            z = z - ATAN[i]
        else:
            x, y = x + ys, y - xs
            z = z + ATAN[i]
        assert fixed.fits(x, X_W) and fixed.fits(y, X_W)
    return x, y, z


def mag_float(mag_m, exp):
    """Betrag als Bruch aus Mantisse und Exponent (für Vergleiche)."""
    return mag_m / float(1 << (exp + GB))


# ---------------------------------------------------------------------------------------------- Stimulus
FS_MAX = (1 << (IN_W - 1)) - 1
FS_MIN = -(1 << (IN_W - 1))


def gen_cases(n, seed):
    """Fälle (x, y): Achsen, Null, Vollausschlag, Diagonalen, kleine Beträge, log-gleichverteilte Beträge,
    gleichverteilte Zufallswerte. Mindestens n Fälle."""
    rng = random.Random(seed)
    c = [(0, 0)]
    edge = [FS_MIN, FS_MIN + 1, -(1 << 22), -1, 0, 1, (1 << 22), FS_MAX - 1, FS_MAX]
    for a in edge:
        for b in edge:
            c.append((a, b))
    for e in range(0, IN_W - 1):                     # Achsen und Diagonalen in jeder Größenordnung
        v = 1 << e
        for a, b in ((v, 0), (-v, 0), (0, v), (0, -v), (v, v), (v, -v), (-v, v), (-v, -v), (v, 1), (1, v), (-v, 1), (-1, -v)):
            c.append((a, b))
    for a in range(-6, 7):                           # alle kleinen Vektoren
        for b in range(-6, 7):
            c.append((a, b))
    k = 0
    while len(c) < n:
        if k % 2 == 0:                               # gleichverteilt über den ganzen Bereich
            c.append((rng.randint(FS_MIN, FS_MAX), rng.randint(FS_MIN, FS_MAX)))
        else:                                        # Betrag log-gleichverteilt 1 .. 2^23, Winkel gleichverteilt
            r = 2.0 ** rng.uniform(0.0, IN_W - 1)
            a = rng.uniform(-math.pi, math.pi)
            c.append((fixed.sat(int(round(r * math.cos(a))), IN_W), fixed.sat(int(round(r * math.sin(a))), IN_W)))
        k += 1
    return c


def gen_rot_cases(n, seed):
    rng = random.Random(seed)
    c = []
    angs = [-(1 << 17), -(1 << 16) - 1, -(1 << 16), -(1 << 16) + 1, -1, 0, 1, (1 << 16) - 1, (1 << 16), (1 << 16) + 1, (1 << 17) - 1]
    for x, y in ((FS_MAX, 0), (0, FS_MAX), (FS_MIN, FS_MIN), (FS_MAX, FS_MIN), (1, 0), (0, -1), (0, 0), (12345, -54321)):
        for a in angs:
            c.append((x, y, a))
    k = 0
    while len(c) < n:
        if k % 2 == 0:
            c.append((rng.randint(FS_MIN, FS_MAX), rng.randint(FS_MIN, FS_MAX), rng.randint(-(1 << 17), (1 << 17) - 1)))
        else:
            r = 2.0 ** rng.uniform(0.0, IN_W - 1)
            a = rng.uniform(-math.pi, math.pi)
            c.append((fixed.sat(int(round(r * math.cos(a))), IN_W), fixed.sat(int(round(r * math.sin(a))), IN_W),
                      rng.randint(-(1 << 17), (1 << 17) - 1)))
        k += 1
    return c


def write_vectors(prefix, n, seed):
    """<prefix>_vec.txt: 'x y phase mag mag_m exp zero'; <prefix>_rot.txt: 'x y angle xr yr'."""
    v = [(x, y) + vector(x, y) for x, y in gen_cases(n, seed)]
    r = [(x, y, a) + rotate(x, y, a) for x, y, a in gen_rot_cases(n, seed + 1)]
    vecio.write_records(prefix + '_vec.txt', [([('mode', 'vector'), ('cols', 'x,y,phase,mag,mag_m,exp,zero')], v)])
    vecio.write_records(prefix + '_rot.txt', [([('mode', 'rotate'), ('cols', 'x,y,angle,xr,yr')], r)])
    return len(v), len(r)


def main(argv):
    if len(argv) < 3 or argv[1] != 'gen':
        print(__doc__)
        return 2
    n = 100000; seed = 1
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        else:
            print('unbekannte Option', o); return 2
    nv, nr = write_vectors(argv[2], n, seed)
    print('%s_vec.txt: %d Fälle, %s_rot.txt: %d Fälle' % (argv[2], nv, argv[2], nr))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
