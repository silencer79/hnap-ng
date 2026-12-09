"""
demap.py - Festkomma-Golden-Model des Soft-Demappers (AP-M2), normativ für rtl/hnap_demap_soft.v (AP-18).

Nur Ganzzahlen; kein numpy, kein Gleitkomma (Ausnahme: quantize_cell(), das die Float-Zellen der
C-Vektoren auf das Eingangsformat bringt - in der PL kommt die Zelle bereits als s16.13 vom Entzerrer).

Eingang:  entzerrte Zelle (I, Q), je Komponente s16.13 (ARCH §6.1; 1,0 = 8192, Bereich [-4, 4)).
Ausgang:  hart entschiedener Symbolindex und bps Softbits u8 (0 = sicher 0, 255 = sicher 1), das erste
          Softbit gehört zum zuerst gesendeten Codebit (MSB des Symbolindex).

QPSK (L/src/modem/src/modem_qpsk.c:77-108), exakt gleich der Float-Referenz für alle 65 536 Eingangswerte:
    soft = clip_0..255( trunc( 127 - 185,6 * x ) ),  x = n / 8192
         = 0                           für u <= 0
         = min(255, floor(u / 1280))   sonst,          u = 162 560 - 29 * n      (185,6 / 8192 = 29 / 1280)
    soft[0] aus Q, soft[1] aus I;  sym = (I > 0 ? 0 : 1) + (Q > 0 ? 0 : 2).
    Hardware: u ist eine 21-bit-Zahl; floor(u / 1280) = floor((u >> 8) / 5), (u >> 8) < 1280 im
    ungesättigten Bereich -> Division durch 5 als Multiplikation mit 52 429 und >> 18 (exakt für x < 2^16).

QAM 16/64/256 (L/src/modem/src/modem_common.c:440-515, modem_qam.c:122-144), Toleranz 1 LSB:
    je Achse (m = bps/2 Bit, L = 2^m Stufen, alpha = 1/sqrt(A2), A2 = 10 / 42 / 170):
        b     = Anzahl der Schwellen TH[k] mit n > TH[k],   TH[k] = floor(2k * alpha * 8192), k = -(L/2-1)..(L/2-1)
                (gleich der schrittweisen Näherung der Referenz, bei der v == 0 als negativ zählt)
        Stufe = 2b - L + 1 (ungerade, -(L-1)..(L-1)),  Gray-Index g = b ^ (b >> 1)
    sym = (g_I << m) | g_Q
    Stufenwert  C[Stufe] = sign * round(|Stufe| * alpha * 2^FP),   FP = 13 + G = 20  (G = 7 Schutzbits)
    Abstand     d(n) = (I * 2^G - C[Stufe_I(n)])^2 + (Q * 2^G - C[Stufe_Q(n)])^2      (exakt, Einheit 2^-2FP)
    dmin0[k] = dmin1[k] = 8,0 = 8 << 2FP
    harter Punkt:   dmin_{bit k von sym}[k]  = d(sym)                 (Zuweisung, kein Minimum - wie die Referenz)
    4 Nachbarn n aus dem ROM softtab_<M> (Adresse sym):
                    dmin_{bit k von n}[k]    = min(., d(n))           (strikt "<")
    soft[k] = clip_0..255( trunc0( ((dmin0[k] - dmin1[k]) * KG + (127 << S)) / 2^S ) ),
              KG = 78 643 = round(19,2 * 16 * 256),  S = 2FP + 12 - bps   (gamma*16 = 19,2 * 2^bps = KG / 2^(12-bps))
    trunc0 = Abschneiden zur Null (C-Cast).

    Alle Zwischenwerte sind exakte Ganzzahlen; eine Hardware darf jede dazu gleichwertige Rechnung benutzen,
    z. B. d(n) = |r|^2 - 2*(I*C_I + Q*C_Q)*2^G + C_I^2 + C_Q^2 (16 x 22-bit-Produkte) oder das Begrenzen von
    (dmin0 - dmin1) auf den Bereich, in dem soft nicht gesättigt ist.

Vergleichsmodus COMPAT.last_cell_erasure (ARCH §11 Nr. 9, D09 §7.3): siehe rx_backend.demap_channel().
"""
import math
import os

try:
    from . import fixed
except ImportError:                       # direkter Aufruf als Skript
    import fixed

CELL_W = 16                 # entzerrte Zelle s16.13 (ARCH §6.1)
CELL_FRAC = 13
GUARD = 7                   # Schutzbits G der Abstandsrechnung (Messreihe: docs/abweichungen/apm2.md)
FP = CELL_FRAC + GUARD      # Nachkommabits der Stufenwerte
DMIN_START = 8              # dmin-Startwert 8,0 (modem_common.c:462-465)
KG = 78643                  # round(19,2 * 4096): gamma * 16 = 1,2 * M * 16 = KG / 2^(12 - bps)
KG_SHIFT_BASE = 12
A2 = {4: 10, 6: 42, 8: 170}     # 1 / alpha^2 (L/include/liquid.internal.h:1325-1342)
SOFT_ERASURE = 127

_ROM_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'rtl', 'rom'))


# ------------------------------------------------------------------------------------------- Eingang
def quantize(x):
    """Float-Komponente -> s16.13, Rundung 'halb aufrunden', sättigend (ARCH §6, Konvention)."""
    return fixed.sat(math.floor(x * (1 << CELL_FRAC) + 0.5), CELL_W)


def quantize_cell(c):
    """(re, im) als float -> (I, Q) s16.13."""
    return quantize(c[0]), quantize(c[1])


# ------------------------------------------------------------------------------------------- QPSK
def qpsk_soft1(n):
    """Ein Softbit aus einer Komponente n (s16.13)."""
    u = 162560 - 29 * n
    if u <= 0:
        return 0
    s = u // 1280
    return 255 if s > 255 else s


def demap_qpsk(i, q):
    """-> (sym, [soft0, soft1]); soft0 aus Q, soft1 aus I."""
    return (0 if i > 0 else 1) + (0 if q > 0 else 2), [qpsk_soft1(q), qpsk_soft1(i)]


# ------------------------------------------------------------------------------------------- QAM
def gray_decode(g):
    b = 0
    while g:
        b ^= g
        g >>= 1
    return b


def thresholds(bps):
    """Entscheidungsschwellen einer Achse in s16.13-Einheiten, aufsteigend: floor(2k*alpha*8192)."""
    half = (1 << (bps // 2)) // 2
    a2 = A2[bps]
    th = []
    for k in range(-(half - 1), half):
        x = 2 * abs(k) << CELL_FRAC
        fl = math.isqrt(x * x // a2)            # floor(x / sqrt(a2)), irrational für k != 0
        th.append(fl if k >= 0 else -(fl + 1))
    return th


def level_values(bps, fp=FP):
    """C[Stufe] für Stufe = -(L-1), -(L-3), ..., L-1 als dict: sign * round(|Stufe| * 2^fp / sqrt(A2))."""
    lv = {}
    n = 1 << (bps // 2)
    for lvl in range(-(n - 1), n, 2):
        v = fixed.round_div_sqrt(abs(lvl) << fp, A2[bps])
        lv[lvl] = v if lvl > 0 else -v
    return lv


def load_softtab(bps, rom_dir=None):
    """Nachbartabelle aus rtl/rom/softtab_<M>.hex (AP-01): Wort = {n0, n1, n2, n3} je bps Bit, n0 oben."""
    fn = os.path.join(rom_dir or _ROM_DIR, 'softtab_%d.hex' % (1 << bps))
    tab = []
    mask = (1 << bps) - 1
    for line in open(fn):
        line = line.split('//')[0].strip()
        if not line:
            continue
        w = int(line, 16)
        tab.append([(w >> (bps * (3 - j))) & mask for j in range(4)])
    if len(tab) != 1 << bps:
        raise ValueError('%s: %d Zeilen statt %d' % (fn, len(tab), 1 << bps))
    return tab


class QamDemap:
    """Soft-Demapper einer QAM-Stufe (bps = 4, 6, 8)."""

    def __init__(self, bps, guard=GUARD, rom_dir=None, softtab=None):
        assert bps in A2
        self.bps = bps
        self.m = bps // 2
        self.nlev = 1 << self.m
        self.guard = guard
        self.fp = CELL_FRAC + guard
        self.th = thresholds(bps)
        lv = level_values(bps, self.fp)
        # Stufenwert je Gray-Index einer Achse
        self.c_of_gray = [lv[2 * gray_decode(g) - self.nlev + 1] for g in range(self.nlev)]
        self.softtab = softtab if softtab is not None else load_softtab(bps, rom_dir)
        self.d8 = DMIN_START << (2 * self.fp)
        self.shift = 2 * self.fp + KG_SHIFT_BASE - bps
        self.bias = SOFT_ERASURE << self.shift
        # je Symbol: (C_I, C_Q)
        mask = self.nlev - 1
        self.point = [(self.c_of_gray[s >> self.m], self.c_of_gray[s & mask]) for s in range(1 << bps)]

    def axis(self, n):
        """Harte Entscheidung einer Achse -> Gray-Index."""
        b = 0
        for t in self.th:
            if n > t:
                b += 1
        return b ^ (b >> 1)

    def hard(self, i, q):
        return (self.axis(i) << self.m) | self.axis(q)

    def dist(self, ri, rq, sym):
        ci, cq = self.point[sym]
        ei = ri - ci
        eq = rq - cq
        return ei * ei + eq * eq

    def demap(self, i, q):
        """(I, Q) s16.13 -> (sym, [soft0 .. soft<bps-1>])."""
        bps = self.bps
        s = self.hard(i, q)
        ri = i << self.guard
        rq = q << self.guard
        dmin0 = [self.d8] * bps
        dmin1 = [self.d8] * bps
        d = self.dist(ri, rq, s)
        for k in range(bps):
            if (s >> (bps - 1 - k)) & 1:
                dmin1[k] = d
            else:
                dmin0[k] = d
        for n in self.softtab[s]:
            d = self.dist(ri, rq, n)
            for k in range(bps):
                if (n >> (bps - 1 - k)) & 1:
                    if d < dmin1[k]:
                        dmin1[k] = d
                else:
                    if d < dmin0[k]:
                        dmin0[k] = d
        soft = []
        for k in range(bps):
            v = fixed.trunc0((dmin0[k] - dmin1[k]) * KG + self.bias, self.shift)
            soft.append(0 if v < 0 else 255 if v > 255 else v)
        return s, soft


_CACHE = {}


def demap(bps, i, q):
    """Soft-Demapper für bps = 2, 4, 6, 8; (I, Q) s16.13 -> (sym, softbits)."""
    if bps == 2:
        return demap_qpsk(i, q)
    d = _CACHE.get(bps)
    if d is None:
        d = _CACHE[bps] = QamDemap(bps)
    return d.demap(i, q)


def write_tables(outdir):
    """Konstanten des Demappers als $readmemh-Dateien (Vorschlag für rtl/rom, AP-01/AP-18):
    demap_th_<M>.hex   Schwellen je Achse, s16 (L-1 Worte, aufsteigend)
    demap_lvl_<M>.hex  Stufenwert je Gray-Index der Achse, s22.20 (L Worte)"""
    os.makedirs(outdir, exist_ok=True)
    for bps in (4, 6, 8):
        q = QamDemap(bps, softtab=[[0] * 4] * (1 << bps))
        m = 1 << bps
        with open(os.path.join(outdir, 'demap_th_%d.hex' % m), 'w') as f:
            f.write('// demap_th_%d.hex - Vorschlag aus AP-M2 (model/hnap_fxp/demap.py)\n' % m)
            f.write('// Entscheidungsschwellen je Achse bps=%d: Wort k = floor(2*(k-%d)*alpha*8192), s16.13; '
                    'Achsenindex b = Anzahl der Schwellen mit n > TH\n' % (bps, q.nlev // 2 - 1))
            f.write('// WIDTH=16 DEPTH=%d\n' % len(q.th))
            for t in q.th:
                f.write(fixed.to_hex(t, 16) + '\n')
        with open(os.path.join(outdir, 'demap_lvl_%d.hex' % m), 'w') as f:
            f.write('// demap_lvl_%d.hex - Vorschlag aus AP-M2 (model/hnap_fxp/demap.py)\n' % m)
            f.write('// Stufenwert je Gray-Index der Achse bps=%d: sign*round(|Stufe|*alpha*2^%d), s%d.%d\n'
                    % (bps, q.fp, q.fp + 2, q.fp))
            f.write('// WIDTH=%d DEPTH=%d\n' % (q.fp + 2, q.nlev))
            for c in q.c_of_gray:
                f.write(fixed.to_hex(c, q.fp + 2) + '\n')


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == 'tables':
        write_tables(sys.argv[2])
    else:
        sys.stderr.write('Aufruf: python3 demap.py tables <ausgabe-verzeichnis>\n')
        sys.exit(2)
