"""
fft64.py - bitgenaues Festkomma-Model der 64-Punkt-FFT/IFFT `hnap_fft64` (AP-M1, normativ für AP-14).

Festlegungen (ARCH §6.1/§6.3: Radix-2, in-place, ein Butterfly, unnormiert, Drehfaktoren s18.16):

  * N = 64, Radix-2 Decimation-in-Time. Der Eingangswert mit Index n (in_idx) liegt im Arbeitsspeicher
    an Adresse bitrev6(n); nach 6 Stufen steht Bin k an Adresse k (natürliche Bin-Folge, out_idx = k).
  * Stufe s = 1..6, m = 2^s, half = m/2. Für jede Gruppe g = 0, m, 2m, ... und j = 0..half-1:
        a = mem[g + j], b = mem[g + j + half], Drehfaktorindex t = j * (64 / m)   (0..31)
        wr = TW_COS[t],  wi = -TW_SIN[t] (vorwärts)  bzw.  +TW_SIN[t] (invers)
        pr = (wr*b.re - wi*b.im + 2^(TWF-1)) >> TWF  (arithmetische Schiebung, Rundung halb aufwärts)
        pi = (wr*b.im + wi*b.re + 2^(TWF-1)) >> TWF
        mem[g + j]        = wrap_DW(a + p)
        mem[g + j + half] = wrap_DW(a - p)
    Reihenfolge der Butterflies: Stufe aufsteigend, darin Gruppe aufsteigend, darin j aufsteigend
    (für das Ergebnis unerheblich, da jede Stufe disjunkte Paare bearbeitet).
  * Drehfaktoren mit TWF Nachkommabits: TW_COS[t] = round(cos(2*pi*t/64) * 2^TWF),
    TW_SIN[t] = round(sin(2*pi*t/64) * 2^TWF), t = 0..31, Wortbreite TWF + 2 (1,0 = 2^TWF exakt; t = 0 und
    t = 16 sind damit exakte Multiplikationen). Empfang: TWF = 16 (s18.16, ARCH §6.1). Sendekette:
    TWF = 18 (s20.18) - Präzisierung aus AP-M1, siehe docs/abweichungen/apm1.md.
  * Vorwärts: X[k] = sum x[n] exp(-j 2 pi k n / 64); invers: x[n] = sum X[k] exp(+j 2 pi k n / 64);
    beide ohne 1/N (D04 §2.2, D09 §9.1).
  * Wortbreite DW: RX 24 (Eingang s16.15 -> s24.15); TX 27 (Eingang s20.8 -> s27.8; ARCH-Startwert war
    25 mit s18.6, siehe docs/abweichungen/apm1.md). Überlauf läuft um (wrap) und setzt das Flag `ovf`.
    Mit Eingängen innerhalb s(DW-8) (RX) bzw. s(DW-7) (TX) kann kein Überlauf auftreten:
    |X| <= 64 * sqrt(2) * 2^(IW-1) < 2^(DW-1).

Aufruf als Programm: erzeugt Stimulus-/Erwartungsdateien für tb/ap14 (Format D09 §8.2):
    python3 fft64.py gen <ausgabe-präfix> [--dw DW] [--twf TWF] [--inverse] [--n BLÖCKE] [--seed S] [--iw BITS]
"""
import math
import random
import sys

try:
    from . import fixed, vecio
except ImportError:                       # direkter Aufruf als Skript
    import fixed, vecio

N = 64
LOGN = 6
BITREV = [fixed.bitrev(n, LOGN) for n in range(N)]
DW_RX = 24
TWF_RX = 16                        # s18.16 (ARCH §6.1)
DW_TX = 27                         # Sendekette, Format AP-M1 (s27.8)
TWF_TX = 18                        # s20.18
DW_TX_ARCH = 25                    # ARCH-Startwert (s25.6), verfehlt das I12-Kriterium von AP-M1
TWF_TX_ARCH = 16

_TW = {}


def twiddle_table(twf=TWF_RX):
    """(TW_COS, TW_SIN): je 32 Ganzzahlen mit twf Nachkommabits (ROM-Inhalt, Wortbreite twf + 2)."""
    if twf not in _TW:
        _TW[twf] = ([int(round(math.cos(2 * math.pi * t / N) * (1 << twf))) for t in range(N // 2)],
                    [int(round(math.sin(2 * math.pi * t / N) * (1 << twf))) for t in range(N // 2)])
    return _TW[twf]


TW_COS, TW_SIN = twiddle_table(TWF_RX)


def fft64(re, im, dw=DW_RX, inverse=False, twf=TWF_RX):
    """re, im: je 64 Ganzzahlen (Index = in_idx). Rückgabe (re, im, ovf) in natürlicher Bin-Folge."""
    TW_COS, TW_SIN = twiddle_table(twf)
    TW_FRAC = twf
    assert len(re) == N and len(im) == N
    ar = [0] * N
    ai = [0] * N
    ovf = False
    for n in range(N):
        if not (fixed.fits(re[n], dw) and fixed.fits(im[n], dw)):
            ovf = True
        ar[BITREV[n]] = fixed.wrap(re[n], dw)
        ai[BITREV[n]] = fixed.wrap(im[n], dw)
    rnd = 1 << (TW_FRAC - 1)
    lo = -(1 << (dw - 1))
    hi = (1 << (dw - 1)) - 1
    for s in range(1, LOGN + 1):
        m = 1 << s
        half = m >> 1
        tstep = N // m
        for g in range(0, N, m):
            for j in range(half):
                t = j * tstep
                wr = TW_COS[t]
                wi = TW_SIN[t] if inverse else -TW_SIN[t]
                ia = g + j
                ib = ia + half
                br = ar[ib]
                bi = ai[ib]
                pr = (wr * br - wi * bi + rnd) >> TW_FRAC
                pi = (wr * bi + wi * br + rnd) >> TW_FRAC
                xr = ar[ia] + pr
                xi = ai[ia] + pi
                yr = ar[ia] - pr
                yi = ai[ia] - pi
                if xr < lo or xr > hi or xi < lo or xi > hi or yr < lo or yr > hi or yi < lo or yi > hi:
                    ovf = True
                    xr = fixed.wrap(xr, dw); xi = fixed.wrap(xi, dw)
                    yr = fixed.wrap(yr, dw); yi = fixed.wrap(yi, dw)
                ar[ia] = xr; ai[ia] = xi
                ar[ib] = yr; ai[ib] = yi
    return ar, ai, ovf


def dft_naive(re, im, inverse=False):
    """Vergleichsrechnung in double (Ebene C): naive DFT ohne 1/N."""
    sgn = 1.0 if inverse else -1.0
    out = []
    for k in range(N):
        acc = 0j
        for n in range(N):
            ang = sgn * 2.0 * math.pi * ((k * n) % N) / N
            acc += complex(re[n], im[n]) * complex(math.cos(ang), math.sin(ang))
        out.append(acc)
    return out


def gen_blocks(nblk, iw, seed):
    """Stimulus: Zufallsblöcke in s(iw), dazu gezielte Fälle (Vollausschlag, DC, Einzelträger, Null)."""
    rng = random.Random(seed)
    lo = -(1 << (iw - 1))
    hi = (1 << (iw - 1)) - 1
    blocks = []
    blocks.append(([0] * N, [0] * N))
    blocks.append(([hi] * N, [hi] * N))                       # DC Vollausschlag +
    blocks.append(([lo] * N, [lo] * N))                       # DC Vollausschlag -
    blocks.append(([hi if n % 2 == 0 else lo for n in range(N)], [lo if n % 2 == 0 else hi for n in range(N)]))
    for k in (1, 7, 16, 31, 32, 33, 63):                      # Einzelträger mit Vollausschlag (Rechteck-Näherung)
        r = [hi if math.cos(2 * math.pi * k * n / N) >= 0 else lo for n in range(N)]
        i = [hi if math.sin(2 * math.pi * k * n / N) >= 0 else lo for n in range(N)]
        blocks.append((r, i))
    for n0 in (0, 1, 63):                                     # Impuls
        r = [0] * N; i = [0] * N; r[n0] = hi; i[n0] = lo
        blocks.append((r, i))
    for _ in range(64):                                       # nur Extremwerte, zufälliges Vorzeichen
        blocks.append(([rng.choice((lo, hi)) for _ in range(N)], [rng.choice((lo, hi)) for _ in range(N)]))
    while len(blocks) < nblk:
        blocks.append(([rng.randint(lo, hi) for _ in range(N)], [rng.randint(lo, hi) for _ in range(N)]))
    return blocks


def write_vectors(prefix, dw, inverse, nblk, seed, iw=None, twf=TWF_RX):
    """Schreibt <prefix>_in.txt und <prefix>_out.txt ('re im' je Zeile, 64 Zeilen je Block)."""
    if iw is None:
        iw = dw - 7 if inverse else dw - 8
    blocks = gen_blocks(nblk, iw, seed)
    rin = []
    rout = []
    for b, (r, i) in enumerate(blocks):
        o_r, o_i, ovf = fft64(r, i, dw, inverse, twf)
        h = [('blk', b), ('dw', dw), ('twf', twf), ('inverse', int(inverse)), ('ovf', int(ovf))]
        rin.append((h, list(zip(r, i))))
        rout.append((h, list(zip(o_r, o_i))))
    vecio.write_records(prefix + '_in.txt', rin)
    vecio.write_records(prefix + '_out.txt', rout)
    return len(blocks)


def main(argv):
    if len(argv) < 3 or argv[1] != 'gen':
        print(__doc__)
        return 2
    prefix = argv[2]
    dw = DW_RX; inverse = False; n = 10000; seed = 1; iw = None; twf = TWF_RX
    a = argv[3:]
    while a:
        o = a.pop(0)
        if o == '--dw': dw = int(a.pop(0))
        elif o == '--twf': twf = int(a.pop(0))
        elif o == '--inverse': inverse = True
        elif o == '--n': n = int(a.pop(0))
        elif o == '--seed': seed = int(a.pop(0))
        elif o == '--iw': iw = int(a.pop(0))
        else:
            print('unbekannte Option', o); return 2
    nb = write_vectors(prefix, dw, inverse, n, seed, iw, twf)
    print('%s_{in,out}.txt: %d Blöcke, DW=%d, TWF=%d, inverse=%d' % (prefix, nb, dw, twf, inverse))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
