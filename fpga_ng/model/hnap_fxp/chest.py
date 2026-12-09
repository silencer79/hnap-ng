"""
chest.py - Festkomma-Golden-Model von `hnap_chest` (AP-M3, normativ für AP-25).

Nach der S1-Akquisition (ofdmframesync.c:824-856, 1105-1187; D04 §4.6/§4.7):
    G[k] = X[k] * S1[k]           (die Faktoren sqrt(M_S1)/M und M/sqrt(M_pilot + M_data) heben sich auf)
    Betrag und Phase der 40 belegten Träger in der Folge n = 0..39 <-> k = 44..63, 0..19, Phase entrollt,
    beide mit dem Rang-5-Projektor geglättet (= polyf_fit/polyf_val 4. Ordnung), R = exp(-j theta) / A.

Rechenweg (docs/abweichungen/apm3.md):
  1. (phase s18, mag u25) = cordic.vector(G[n]).
  2. Betrag: sa = max(0, bitlen(max mag) - 17); ya = min(rshr(mag, sa), 2^17 - 1); A = project(ya) << sa.
  3. Phase: yp[0] = phase[0], yp[n] = yp[n-1] + wrap18(phase[n] - yp[n-1]) (Ganzzahl ohne Umlauf).
     Geradenanteil abziehen (bleibt im Polynomraum): b = ((yp[39] - yp[0]) * 105 + 2048) >> 12,
     t[n] = yp[0] + b * n, r = yp - t; sp = max(0, bitlen(max |r|) - 17); yr = rshr(r, sp) (auf s18 begrenzt);
     theta[n] = wrap18((project(yr) << sp) + t[n]).
  4. project(): Rechenweg aus docs/abweichungen/ap01.md §4 mit rtl/rom/chest_proj.hex:
         c_j = rshr(sum_n A[j][n] * y[n], E_j - F_j), F = (1, 7, 9, 15, 18)
         y'[n] = rshr(sum_j (S[n][j] * c_j) << (18 - F_j), 18)
  5. Kehrwert je Träger: A <= 0 -> 1; nk = 24 - bitlen(A); d = A << nk (bzw. >> -nk), 2^23 <= d < 2^24;
         q = divu(2^23, d, frac = 17) = floor(2^40 / d), 2^16 < q <= 2^17;  1/A = q * 2^(nk - 40).
     Gemeinsamer Blockexponent nb = max nk; rm = rshr(q, nb - nk) (0 bei Schiebung > 17).
  6. Drehung: (xr, yr) = cordic.rotate(rm << 5, 0, wrap18(-theta)); R = sat18(rshr(x, 5)) je Komponente.
  Ergebnis: R[n] = (re, im) s18 und rexp = e + nb (e = Blockexponent des S1-Fensters). Mit einem Symbol-Fenster
  mit Blockexponent e_s gilt  Zelle = X * R * 2^(rexp - e_s - 40)  (Einheit 1,0).
  Als Gleitkommazahl in der Skala der Referenz (Abtastwert 1,0 = 2^15): R_float = R * 2^(rexp - 25).
"""
try:
    from . import fixed, cordic, divu
    from .sync import read_rom, S1_SIGN
except ImportError:
    import fixed, cordic, divu
    from sync import read_rom, S1_SIGN

N = 40
BINS = list(range(44, 64)) + list(range(0, 20))          # n -> k
ORD = 5
PROJ_F = (1, 7, 9, 15, 18)

_w = read_rom('chest_proj.hex')
assert len(_w) == 405
PROJ_A = [[fixed.wrap(_w[j * N + n], 18) for n in range(N)] for j in range(ORD)]
PROJ_S = [[fixed.wrap(_w[200 + n * ORD + j], 18) for j in range(ORD)] for n in range(N)]
PROJ_E = _w[400:405]
del _w

rshr = fixed.rshift_round


def project(y):
    """y: 40 Werte s18 -> geglättete Werte (Ganzzahl, gleiche Skala)."""
    c = []
    for j in range(ORD):
        acc = 0
        row = PROJ_A[j]
        for n in range(N):
            acc += row[n] * y[n]
        c.append(rshr(acc, PROJ_E[j] - PROJ_F[j]))
    out = []
    for n in range(N):
        s = PROJ_S[n]
        acc = 0
        for j in range(ORD):
            acc += (s[j] * c[j]) << (18 - PROJ_F[j])
        out.append(rshr(acc, 18))
    return out


def smooth(xr, xi):
    """S1-FFT (64 Bins, s24) -> (A[40], theta[40] s18): geglätteter Betrag (Einheit X-LSB) und Phase."""
    ph = []
    mg = []
    for k in BINS:
        s = S1_SIGN[k]
        p, m, _, _, _ = cordic.vector(fixed.sat(s * xr[k], 24), fixed.sat(s * xi[k], 24))
        ph.append(p)
        mg.append(m)
    sa = max(0, max(mg).bit_length() - 17)
    ya = [min(rshr(m, sa), (1 << 17) - 1) for m in mg]
    amp = [a << sa for a in project(ya)]
    yp = [ph[0]]
    for n in range(1, N):
        yp.append(yp[-1] + fixed.wrap(ph[n] - yp[-1], 18))
    b = ((yp[N - 1] - yp[0]) * 105 + 2048) >> 12
    t = [yp[0] + b * n for n in range(N)]
    r = [yp[n] - t[n] for n in range(N)]
    sp = max(0, max(abs(v) for v in r).bit_length() - 17)
    yr = [fixed.sat(rshr(v, sp), 18) for v in r]
    th = [fixed.wrap((v << sp) + t[n], 18) for n, v in enumerate(project(yr))]
    return amp, th


def recip(amp, theta):
    """-> (R[40] = (re, im) s18, nb)."""
    q = []
    nk = []
    for a in amp:
        if a <= 0:
            a = 1
        k = 24 - a.bit_length()
        d = a << k if k >= 0 else a >> (-k)
        q.append(divu.divu(1 << 23, d, 17)[0])
        nk.append(k)
    nb = max(nk)
    out = []
    for n in range(N):
        sh = nb - nk[n]
        rm = rshr(q[n], sh) if sh <= 17 else 0
        x, y = cordic.rotate(rm << 5, 0, fixed.wrap(-theta[n], 18))
        out.append((fixed.sat(rshr(x, 5), 18), fixed.sat(rshr(y, 5), 18)))
    return out, nb


def estimate(xr, xi, e):
    """Kanalschätzung aus der rohen S1-FFT (Blockexponent e). -> dict(R, rexp, A, theta)."""
    amp, th = smooth(xr, xi)
    r, nb = recip(amp, th)
    return dict(R=r, rexp=e + nb, A=amp, theta=th)


def r_float(est):
    """R als komplexe Gleitkommazahlen in FFT-Bin-Folge (NULL-Träger 0), Skala der Referenz (q3_sync_R.txt)."""
    out = [0j] * 64
    sc = 2.0 ** (est['rexp'] - 25)
    for n, k in enumerate(BINS):
        out[k] = complex(est['R'][n][0], est['R'][n][1]) * sc
    return out
