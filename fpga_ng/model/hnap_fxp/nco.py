"""
nco.py - bitgenaues Model von `hnap_nco` (AP-M1, normativ für AP-19 und AP-M3).

ARCH §6.1/§6.3: Phase u32, Frequenzwort s32, 2^32 = 2 pi; Sinus-ROM 1024 x s16.15;
Index ((theta + 2^21) >> 22) & 0x3ff (L/src/nco/src/nco.c:359-363), cos = Index + 256 (nco.c:170-180);
mix_down: y = x * conj(exp(j theta)); Ein-/Ausgang s16.15.

Präzisierungen dieses Models (docs/abweichungen/apm1.md):
  * SIN_ROM[i] = clamp(round(sin(2 pi i / 1024) * 32768), -32767, +32767)   (symmetrisch gesättigt;
    sin = +-1,0 ist in s16.15 nicht darstellbar und wird +-32767)
  * mix_down(xi, xq, theta):  c = SIN_ROM[(idx + 256) & 0x3ff], s = SIN_ROM[idx]
        yi = sat16((xi*c + xq*s + 2^14) >> 15)
        yq = sat16((xq*c - xi*s + 2^14) >> 15)
    mix_up entsprechend mit +theta. Rundung halb aufwärts, Sättigung auf s16.
  * Phasenfortschaltung: theta' = (theta + dtheta) mod 2^32, nach dem Mischen des Abtastwerts
    (wie nco_crcf_mix_down gefolgt von nco_crcf_step).
  * phase_at(theta_ref, dtheta, dn) = (theta_ref + dtheta * dn) mod 2^32 für das nachträgliche Mischen
    in `hnap_rx_load` (ARCH §5.4).
  * Die Float-Quantisierung von nco_crcf_constrain (D04 §4.12) wird nicht nachgebildet.

Aufruf als Programm: Vektoren für tb/ap19 (Format D09 §8.2):
    python3 nco.py gen <ausgabe-präfix> [--n FÄLLE] [--seed S]
"""
import math
import random
import sys

try:
    from . import fixed, vecio
except ImportError:
    import fixed, vecio

PH_W = 32
PH_MASK = (1 << PH_W) - 1
ROM_N = 1024
ROM_FRAC = 15
SIN_ROM = [max(-32767, min(32767, int(round(math.sin(2.0 * math.pi * i / ROM_N) * (1 << ROM_FRAC))))) for i in range(ROM_N)]


def index(theta):
    """Tabellenindex wie liquid: ((theta + (1 << 21)) >> 22) & 0x3ff in 32-bit-Arithmetik ohne Vorzeichen."""
    return (((theta + (1 << 21)) & PH_MASK) >> 22) & 0x3FF


def sincos(theta):
    i = index(theta)
    return SIN_ROM[i], SIN_ROM[(i + 256) & 0x3FF]


def step(theta, dtheta):
    """dtheta: s32 (auch negativ)."""
    assert fixed.fits(dtheta, 32)
    return (theta + dtheta) & PH_MASK


def phase_at(theta_ref, dtheta, dn):
    """Phase dn Abtastwerte nach (dn < 0: vor) dem Bezugspunkt."""
    return (theta_ref + dtheta * dn) & PH_MASK


def mix_down(xi, xq, theta):
    """y = x * exp(-j theta); x, y s16.15."""
    assert fixed.fits(xi, 16) and fixed.fits(xq, 16)
    s, c = sincos(theta)
    yi = fixed.sat((xi * c + xq * s + (1 << (ROM_FRAC - 1))) >> ROM_FRAC, 16)
    yq = fixed.sat((xq * c - xi * s + (1 << (ROM_FRAC - 1))) >> ROM_FRAC, 16)
    return yi, yq


def mix_up(xi, xq, theta):
    """y = x * exp(+j theta); x, y s16.15."""
    assert fixed.fits(xi, 16) and fixed.fits(xq, 16)
    s, c = sincos(theta)
    yi = fixed.sat((xi * c - xq * s + (1 << (ROM_FRAC - 1))) >> ROM_FRAC, 16)
    yq = fixed.sat((xq * c + xi * s + (1 << (ROM_FRAC - 1))) >> ROM_FRAC, 16)
    return yi, yq


class Nco:
    """Zustand eines Kontexts: Phase und Frequenzwort."""

    def __init__(self, theta=0, dtheta=0):
        self.theta = theta & PH_MASK
        self.dtheta = dtheta

    def mix_down_step(self, xi, xq):
        y = mix_down(xi, xq, self.theta)
        self.theta = step(self.theta, self.dtheta)
        return y


def freq_word(rad_per_sample):
    """Frequenzwort s32 aus rad/Abtastwert (Hilfsfunktion für Tests, Rundung zur nächsten Ganzzahl)."""
    return fixed.wrap(int(round(rad_per_sample / (2.0 * math.pi) * (1 << 32))), 32)


def write_vectors(prefix, n, seed):
    """<prefix>_idx.txt: 'theta index sin cos' (voller Umlauf mit positiven und negativen Frequenzworten);
    <prefix>_mix.txt: 'xi xq theta yi yq' (mix_down)."""
    rng = random.Random(seed)
    recs = []
    for dth in (1 << 22, (1 << 22) + 12345, 0x00C49BA6, -(1 << 22), -(1 << 22) - 54321, -0x00C49BA6, 1 << 20, -(1 << 20) - 1, 0x7FFFFFFF, -(1 << 31)):
        th = rng.getrandbits(32)
        steps = max(1100, min(5000, (1 << 32) // abs(dth) + 64))
        rows = []
        for _ in range(steps):
            s, c = sincos(th)
            rows.append((th, index(th), s, c))
            th = step(th, dth)
        recs.append(([('dtheta', dth), ('cols', 'theta,index,sin,cos')], rows))
    edge = []
    for i in range(ROM_N):                           # Umschaltpunkte des Index
        for d in (-1, 0, 1):
            th = ((i << 22) + (1 << 21) + d) & PH_MASK
            s, c = sincos(th)
            edge.append((th, index(th), s, c))
    recs.append(([('dtheta', 'edges'), ('cols', 'theta,index,sin,cos')], edge))
    vecio.write_records(prefix + '_idx.txt', recs)
    rows = []
    fs = (-32768, -32767, -1, 0, 1, 32767)
    for a in fs:
        for b in fs:
            for th in (0, 1 << 29, 1 << 30, 3 << 29, 1 << 31, 5 << 29, 3 << 30, 7 << 29):
                rows.append((a, b, th) + mix_down(a, b, th))
    while len(rows) < n:
        a = rng.randint(-32768, 32767); b = rng.randint(-32768, 32767); th = rng.getrandbits(32)
        rows.append((a, b, th) + mix_down(a, b, th))
    vecio.write_records(prefix + '_mix.txt', [([('cols', 'xi,xq,theta,yi,yq')], rows)])
    return sum(len(r[1]) for r in recs), len(rows)


def main(argv):
    if len(argv) < 3 or argv[1] != 'gen':
        print(__doc__)
        return 2
    n = 20000; seed = 1
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        else:
            print('unbekannte Option', o); return 2
    ni, nm = write_vectors(argv[2], n, seed)
    print('%s_idx.txt: %d Zeilen, %s_mix.txt: %d Zeilen' % (argv[2], ni, argv[2], nm))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
