"""
eq_track.py - Festkomma-Golden-Model von `hnap_eq_track` und des Kontextzustands (`hnap_ctx_ram`)
(AP-M3, normativ für AP-26).

ofdmframesync_rxsymbol / _rxsymbol_nopilot (ofdmframesync.c:1190-1366; D04 §4.9/§4.10):
    Z = X * R; Pilot-Symbol: arg(Z * pilot) und |Z| der 8 Piloten (k = 46, 51, 56, 61, 2, 7, 12, 17;
    x = -18 ... 17), Entrollen, Geradenfit, p1 = 0,3 neu + 0,7 alt, Korrektur Z * exp(-j theta) / g auf allen
    belegten Trägern, CFO-Regler nach dem ersten Pilot-Symbol. Symbole ohne Piloten: gespeicherte Werte.

Formate und Rechenweg (docs/abweichungen/apm3.md):
  Z       s24.20 je Komponente: Z = sat24(rshr(X * R, 20 + e_s - rexp)) (e_s = Blockexponent des Symbol-Fensters).
  Pilot   (phase s18, mag u25) = cordic.vector(+-Z); Entrollen wie in chest.py.
  Fit     Gewichte aus pilot_fit_w.hex: w0 = 1052 + 4x, w1 = 8x + 4, Nenner 8400 als RECIP = round(2^32 / 8400):
              p0 (s24, 2^24 = 2 pi, Umlauf)   = (sum y w0 * 64 * RECIP + 2^31) >> 32
              p1 roh (s24-Einheiten je Träger) = (sum y w1 * 64 * RECIP + 2^31) >> 32
              p1 = (19661 * p1_roh + 45875 * p1_alt + 2^15) >> 16
              g0 (u.20)                         = (sum m w0 * RECIP + 2^31) >> 32
              g1 (6 Zusatzbits)                 = (sum m w1 * 64 * RECIP + 2^31) >> 32
  Träger  fx = k (k < 32) bzw. k - 64; theta = wrap18(rshr(p0 + p1 * fx, 6)); g = g0 + rshr(g1 * fx, 6),
          begrenzt auf 1 ... 2^24 - 1; ig = min(divu(2^20, g, frac = 14), 2^17 - 1)  (u17.14 = 1 / g);
          (xr, yr) = cordic.rotate(Z, wrap18(-theta)); Zelle s16.13 = sat16((x * ig + 2^20) >> 21).
  Regler  nur wenn first_pilots: dphi = wrap24(p0 - p0_alt); dtheta += (dphi * K + 2^15) >> 16,
          K = floor((262144 + 5 d) / (10 d)) = round(0,4 * 2^16 / d), d = nsym - last_pilot
          (2^32 = 2 pi je Abtastwert; Divisor 64 wie die Referenz).
  Die Float-Quantisierung von nco_crcf_constrain (D04 §4.12) wird nicht nachgebildet (ARCH §6.3). Nur für den
  Vergleich mit der Referenz gibt es den Model-Schalter cfo_raster (sync.constrain_ref): negative Korrekturen
  auf das 256-LSB-Raster, Totzone -128 < corr < 0.
  Pilot-PN: pilot_pn.hex (eine Periode, 255 bit ab Reset), Bit 1 -> +1, 0 -> -1.
"""
try:
    from . import fixed, cordic, divu
    from .sync import read_rom, constrain_ref
    from .chest import BINS
except ImportError:
    import fixed, cordic, divu
    from sync import read_rom, constrain_ref
    from chest import BINS

PILOT_BINS = [46, 51, 56, 61, 2, 7, 12, 17]
PILOT_N = [BINS.index(k) for k in PILOT_BINS]
FX = [k if k < 32 else k - 64 for k in BINS]
_w = read_rom('pilot_fit_w.hex')
W0 = [w >> 12 for w in _w[:8]]
W1 = [fixed.wrap(w & 0xFFF, 12) for w in _w[:8]]
RECIP = _w[8]
del _w
assert W0 == [1052 + 4 * x for x in (-18, -13, -8, -3, 2, 7, 12, 17)] and RECIP == 511306
PN = read_rom('pilot_pn.hex')
assert len(PN) == 255
ALPHA_NEW = 19661            # 0,3 * 2^16
ALPHA_OLD = 45875            # 0,7 * 2^16
ONE = 1 << 20                # 1,0 in der Skala von Z und g
IG_MAX = (1 << 17) - 1

rshr = fixed.rshift_round


class Ctx:
    """Empfängerkontext (ein Eintrag von hnap_ctx_ram)."""

    def __init__(self, est, theta, dtheta, n_ref):
        self.R = est['R']
        self.rexp = est['rexp']
        self.theta = theta & 0xFFFFFFFF      # NCO-Phase für den Abtastwert n_ref
        self.dtheta = dtheta
        self.n_ref = n_ref
        self.p0 = 0                          # phi_prime, s24
        self.p1 = 0                          # p1_prime, s24 je Träger
        self.g0 = ONE                        # g_prime
        self.g1 = 0                          # g1_prime (6 Zusatzbits)
        self.nsym = 0
        self.last_pilot = 0
        self.first_pilots = 0
        self.pn = 0
        self.cfo_raster = False              # Vergleichsmodus nco_constrain (sync.constrain_ref)

    def reset_soft(self):
        self.pn = 0
        self.first_pilots = 0

    def reset_pn(self):
        self.pn = 0


def cfo_gain(d):
    return (262144 + 5 * d) // (10 * d)


def equalize(ctx, xr, xi, e_s):
    """Z = X * R für die 40 belegten Träger, s24.20."""
    sh = 20 + e_s - ctx.rexp
    z = []
    for n, k in enumerate(BINS):
        a, b = xr[k], xi[k]
        c, d = ctx.R[n]
        zr = a * c - b * d
        zi = a * d + b * c
        if sh > 0:
            zr = rshr(zr, sh); zi = rshr(zi, sh)
        else:
            zr <<= -sh; zi <<= -sh
        z.append((fixed.sat(zr, 24), fixed.sat(zi, 24)))
    return z


def pilot_fit(ctx, z):
    """Pilot-Auswertung; schreibt p0, p1, g0, g1 und den Regler in den Kontext. -> dict mit Zwischenwerten."""
    y = []
    m = []
    for n in PILOT_N:
        zr, zi = z[n]
        if not PN[ctx.pn]:
            zr, zi = fixed.sat(-zr, 24), fixed.sat(-zi, 24)
        ctx.pn = (ctx.pn + 1) % 255
        p, mag, _, _, _ = cordic.vector(zr, zi)
        y.append(p if not y else y[-1] + fixed.wrap(p - y[-1], 18))
        m.append(mag)
    half = 1 << 31
    p0 = fixed.wrap((sum(a * w for a, w in zip(y, W0)) * 64 * RECIP + half) >> 32, 24)
    p1r = (sum(a * w for a, w in zip(y, W1)) * 64 * RECIP + half) >> 32
    p1 = (ALPHA_NEW * p1r + ALPHA_OLD * ctx.p1 + (1 << 15)) >> 16
    g0 = (sum(a * w for a, w in zip(m, W0)) * RECIP + half) >> 32
    g1 = (sum(a * w for a, w in zip(m, W1)) * 64 * RECIP + half) >> 32
    corr = 0
    if ctx.first_pilots:
        dphi = fixed.wrap(p0 - ctx.p0, 24)
        corr = (dphi * cfo_gain(ctx.nsym - ctx.last_pilot) + (1 << 15)) >> 16
        if ctx.cfo_raster:
            corr = constrain_ref(corr)
        ctx.dtheta = fixed.wrap(ctx.dtheta + corr, 32)
    ctx.p0, ctx.p1, ctx.g0, ctx.g1 = p0, p1, g0, g1
    ctx.last_pilot = ctx.nsym
    ctx.first_pilots = 1
    return dict(p1_raw=p1r, corr=corr, y=y, mag=m)


def correct(ctx, z):
    """Phasen- und Gain-Korrektur aller belegten Träger -> 64 Zellen (I, Q) s16.13 in Bin-Folge."""
    out = [(0, 0)] * 64
    for n, k in enumerate(BINS):
        fx = FX[n]
        th = fixed.wrap(rshr(ctx.p0 + ctx.p1 * fx, 6), 18)
        g = ctx.g0 + rshr(ctx.g1 * fx, 6)
        g = 1 if g < 1 else (1 << 24) - 1 if g >= (1 << 24) else g
        ig = min(divu.divu(ONE, g, 14)[0], IG_MAX)
        x, y = cordic.rotate(z[n][0], z[n][1], fixed.wrap(-th, 18))
        out[k] = (fixed.sat((x * ig + (1 << 20)) >> 21, 16), fixed.sat((y * ig + (1 << 20)) >> 21, 16))
    return out


def process(ctx, xr, xi, e_s, pilot):
    """Ein Symbol. xr, xi: FFT-Ausgang s24 (Blockexponent e_s). -> (Zellen[64], Zwischenwerte oder None)."""
    z = equalize(ctx, xr, xi, e_s)
    info = pilot_fit(ctx, z) if pilot else None
    cells = correct(ctx, z)
    ctx.nsym += 1
    return cells, info
