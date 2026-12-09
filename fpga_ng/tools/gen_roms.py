#!/usr/bin/env python3
"""
gen_roms.py - ROM- und Tabellengenerator der HNAP-PL-PHY (AP-01, PLAN §3)

  python3 tools/gen_roms.py [-o AUSGABEVERZEICHNIS] [--list]

Schreibt nach rtl/rom/ (Standard) die $readmemh-Dateien aller ROMs sowie roms.meta.
Alle Inhalte entstehen aus eigenen Generatoren (Algorithmus nach dem zitierten
Quelltext), NICHT durch Umformatieren der Referenzvektoren. Die Pruefung gegen
REF/vectors/tables, REF/liquid_dump und die Abtastwert-Vektoren macht
tb/ap01/check_roms.py.

Einzige eingebettete Daten: die 65 unabhaengigen Koeffizienten des 129er-FIR
(Zahlenwerte wie ADI util_fir_int/coefile_int.coe, ARCH §6.2).

Sendeformat FMT_M1 (ARCH §6.1, §17 W1, erledigt in Stufe 4): const_*_s20p8.hex (TX-Zelle s20.8) und
twiddle64_tx_s20p18.hex (Drehfaktoren der Sende-IFFT s20.18). Gleicher Algorithmus wie die s18.6-/s18.16-
Fassungen, nur mehr Nachkommabits; Datenworte bitgleich zu den frueheren Vorschlagsdateien aus AP-M1
(tb/apm1/rom_request/, aus model/hnap_fxp/tx.py, fft64.py) - Pruefung tb/ap01/check_roms.py K12.

Determinismus: Ganzzahl-/Bruchrechnung (fractions) und mpmath mit fester Genauigkeit
(200 bit). Einzige Gleitkommarechnung: die Nachbartabellen bilden die float-Rechnung
der Referenz nach und benutzen dafuer nur korrekt gerundete IEEE-754-Grundoperationen.
Zwei Laeufe liefern bytegleiche Dateien (kein Datum, kein Pfad im Inhalt).

Dateiformat: ein Wort je Zeile, hex, ceil(Breite/4) Stellen, Zweierkomplement;
Kopfzeilen beginnen mit "//". Wortformate: siehe ROMS unten bzw. roms.meta und
docs/abweichungen/ap01.md.
"""
import sys, os, argparse, math, struct
from fractions import Fraction
from math import isqrt
import mpmath

mpmath.mp.prec = 200
mpf = mpmath.mpf

# ---------------------------------------------------------------- Grundkonstanten
NFFT = 64
CP = 4
SYMLEN = NFFT + CP
I16_SCALE = 8196                      # H/platform/pluto.c:219-220
G_DATA_DEN = 40                       # g_data = 1/sqrt(M_pilot + M_data), ofdmframegen.c:165
TXCELL_FRAC = 6                       # s18.6 in I16-Einheiten (ARCH §6.1, Altformat FMT_ARCH)
TXCELL_FRAC_M1 = 8                    # s20.8: Sendeformat FMT_M1 (ARCH §6.1, §17 W1)
TWF_TX_M1 = 18                        # Drehfaktoren der Sende-IFFT s20.18 (FMT_M1)

# Traegerbelegung H/phy/phy_config.c:101-121: 0 = NULL, 1 = PILOT, 2 = DATA
def subcarrier_alloc():
    a = [0] * NFFT
    for i in range(20):
        a[i] = 2
        a[NFFT - 1 - i] = 2
    for i in range(2, 20, 5):
        a[i] = 1
        a[NFFT - 1 - i] = 1
    return a

# MCS-Tabelle: (bps, codierte Bytes) - H/phy/phy_common.c:120-125, D09 §8.7
MCS = [(2, 126), (2, 125), (4, 252), (4, 251), (6, 378), (6, 377), (8, 504)]


def rnd_half_up(x):
    """halb aufrunden (ARCH §6): floor(x + 1/2); x mpf oder Fraction."""
    if isinstance(x, Fraction):
        return (2 * x.numerator + x.denominator) // (2 * x.denominator)
    return int(mpmath.floor(x + mpf(1) / 2))


def trunc0(x):
    """Abschneiden zur Null wie der C-Cast (int16_t)(8196.0*x)."""
    return int(mpmath.floor(x)) if x >= 0 else -int(mpmath.floor(-x))


def parity(x):
    return bin(x).count('1') & 1


# ---------------------------------------------------------------- m-Sequenz
class MSeq:
    """liquid msequence (L/src/sequence/src/msequence.c:40-57,166-177):
    b = parity(v & g); v = ((v << 1) | b) & (2^m - 1)."""
    DEFAULT = {6: (0x21, 0x20), 7: (0x44, 0x40), 8: (0x8E, 0x80)}

    def __init__(self, m):
        self.m = m
        self.g, self.a = MSeq.DEFAULT[m]
        self.mask = (1 << m) - 1
        self.v = self.a

    def reset(self):
        self.v = self.a

    def advance(self):
        b = parity(self.v & self.g)
        self.v = ((self.v << 1) | b) & self.mask
        return b

    def symbol(self, n):               # msequence_generate_symbol
        s = 0
        for _ in range(n):
            s = (s << 1) | self.advance()
        return s


def gen_pilot_pn():
    """eine Periode (255 bit) der Pilot-PN m = 8 ab Reset."""
    ms = MSeq(8)
    return [ms.advance() for _ in range(255)]


# ---------------------------------------------------------------- Praeambeln
def gen_S0_freq():
    """ofdmframe_init_S0 (L/src/multichannel/src/ofdmframe.common.c:41-100): +1/0/-1 je Bin."""
    p = subcarrier_alloc()
    ms = MSeq(6)                       # liquid_nextpow2(64) = 6
    S = []
    for i in range(NFFT):
        s = ms.symbol(3) & 1
        if p[i] == 0 or (i % 2) == 1:
            S.append(0)
        else:
            S.append(1 if s else -1)
    return S


def gen_S1_freq():
    """ofdmframe_init_S1 (ofdmframe.common.c:109-167): m = nextpow2(M) + 1 = 7."""
    p = subcarrier_alloc()
    ms = MSeq(7)
    S = []
    for i in range(NFFT):
        s = ms.symbol(3) & 1
        S.append(0 if p[i] == 0 else (1 if s else -1))
    return S


def _unit_roots():
    """e^{j 2 pi k/64}, k = 0..63, als (cos, sin) in mpf; Achsenwerte exakt."""
    r = []
    for k in range(NFFT):
        if k % 16 == 0:
            r.append(((mpf(1), mpf(0)), (mpf(0), mpf(1)), (mpf(-1), mpf(0)), (mpf(0), mpf(-1)))[k // 16])
        else:
            a = 2 * mpmath.pi * k / NFFT
            r.append((mpmath.cos(a), mpmath.sin(a)))
    return r


def time_seq(S):
    """x[n] = sum_k S[k] e^{+j 2 pi k n/64} / sqrt(M_S)  (fft_run BACKWARD ohne 1/N, dann g = 1/sqrt(M_S))."""
    w = _unit_roots()
    m_s = sum(1 for v in S if v != 0)
    g = 1 / mpmath.sqrt(m_s)
    out = []
    for n in range(NFFT):
        re = mpf(0)
        im = mpf(0)
        for k in range(NFFT):
            if S[k]:
                c, s = w[(k * n) % NFFT]
                re += S[k] * c
                im += S[k] * s
        out.append((re * g, im * g))
    return out


def gen_preamble_i16():
    """3 x 68 Abtastwerte (S0a, S0b, S1) als I16-Paare.
    S0a: s0[(i + 56) % 64], S0b: s0[(i + 60) % 64] (ofdmframegen.c:237-262),
    S1: CP (letzte 4) + s1 (ofdmframegen.c:264-272). I16 = trunc0(8196 * x)."""
    s0 = time_seq(gen_S0_freq())
    s1 = time_seq(gen_S1_freq())
    seqs = [[s0[(i + NFFT - 2 * CP) % NFFT] for i in range(SYMLEN)],
            [s0[(i + NFFT - CP) % NFFT] for i in range(SYMLEN)],
            [s1[(i + NFFT - CP) % NFFT] for i in range(SYMLEN)]]
    out = []
    for q in seqs:
        for re, im in q:
            out.append((trunc0(I16_SCALE * re), trunc0(I16_SCALE * im)))
    return out


def gen_s0_weight():
    """Gewichte der CFO-Schaetzung in S0b: s0[i] * conj(s0[i+32]) = |s0[i]|^2, i = 0..31
    (ofdmframesync.c:766-771, D04 §4.5), u18 mit 14 Nachkommabits (Maximum 5,0 -> 81 920)."""
    s0 = time_seq(gen_S0_freq())
    return [rnd_half_up((re * re + im * im) * (1 << 14)) for re, im in s0[:32]]


# ---------------------------------------------------------------- Interleaver
def interleaver_dims(n):
    """interleaver_create (L/src/fec/src/interleaver.c:79-94): M = 1 + floor(sqrtf(n)), M*N > n."""
    M = 1 + isqrt(n)                   # n < 2^24: sqrtf exakt genug, floor(sqrt) = isqrt
    N = n // M
    while n >= M * N:
        N += 1
    return M, N


def _ilv_pairs(n, M, N):
    """Indexfolge (i, j) von interleaver_permute[_mask] (interleaver.c:192-284)."""
    m = 0
    nn = n // 3
    n2 = n // 2
    pairs = []
    for i in range(n2):
        while True:
            j = m * N + nn
            m += 1
            if m == M:
                nn = (nn + 1) % N
                m = 0
            if j < n2:
                break
        pairs.append((i, j))
    return pairs


def gen_ilv_perm(n):
    """Vorwaertstabelle als Bitpermutation: tab[i] = Ausgangs-Bitindex des Eingangsbits i
    (MSB-first-Zaehlung), fuer interleaver_encode mit depth 4 (interleaver.c:123-134)."""
    M, N = interleaver_dims(n)
    # x[byte][b] = Kennung des Eingangsbits, das dort steht; b = 0 ist das MSB
    x = [[8 * by + b for b in range(8)] for by in range(n)]
    for Ncol, mask in ((N, 0xFF), (N + 2, 0x0F), (N + 4, 0x55), (N + 8, 0x33)):
        for i, j in _ilv_pairs(n, M, Ncol):
            a, c = x[2 * i], x[2 * j + 1]
            for b in range(8):
                if (mask >> (7 - b)) & 1:      # maskierte Bits tauschen die Plaetze
                    a[b], c[b] = c[b], a[b]
    tab = [0] * (8 * n)
    for by in range(n):
        for b in range(8):
            tab[x[by][b]] = 8 * by + b
    return tab


def gen_ilv():
    tabs = [gen_ilv_perm(n) for _, n in MCS]
    base = [0]
    for t in tabs:
        base.append(base[-1] + len(t))
    words = [v for t in tabs for v in t]
    return words, base                 # base[7] = Gesamtlaenge


# ---------------------------------------------------------------- Konstellationen
def gray_decode(g):
    b = g
    while g:
        g >>= 1
        b ^= g
    return b


def const_levels(bps):
    """ganzzahlige Pegel (re, im) je Symbolindex und alpha^-2.
    QPSK (modem_qpsk.c:53-60): bit0 -> Vorzeichen re, bit1 -> Vorzeichen im, alpha = 1/sqrt(2).
    QAM (modem_qam.c:103-119): s_i = sym >> m, s_q = sym & (2^m - 1), Gray-decodiert,
    Pegel 2 s - 2^m + 1, alpha = 1/sqrt(10 | 42 | 170)."""
    if bps == 2:
        return [(-1 if s & 1 else 1, -1 if s & 2 else 1) for s in range(4)], 2
    m = bps // 2
    L = 1 << m
    pts = []
    for s in range(1 << bps):
        si = gray_decode(s >> m)
        sq = gray_decode(s & (L - 1))
        pts.append((2 * si - L + 1, 2 * sq - L + 1))
    return pts, {4: 10, 6: 42, 8: 170}[bps]


def txcell(level, alpha_inv2, frac=TXCELL_FRAC):
    """round(Pegel * alpha * g_data * 8196 * 2^frac)  (ARCH §6.1; frac = 6: s18.6, frac = 8: s20.8 FMT_M1)."""
    v = mpf(abs(level)) * I16_SCALE * (1 << frac) / mpmath.sqrt(alpha_inv2 * G_DATA_DEN)
    r = rnd_half_up(v)
    return r if level >= 0 else -r     # vorzeichensymmetrisch


def gen_const(bps, frac=TXCELL_FRAC):
    pts, a2 = const_levels(bps)
    return [(txcell(i, a2, frac), txcell(q, a2, frac)) for i, q in pts]


def gen_pilot_value(frac=TXCELL_FRAC_M1):
    """Pilotwert round(g_data * 8196 * 2^frac) (ofdmframegen.c:165; FMT_M1: 331 751). Kein ROM: hnap_ofdm_tx
    fuehrt ihn als localparam PILOT, check_roms.py K12c vergleicht beide."""
    return txcell(1, 1, frac)


def f32(x):
    """IEEE-754: double -> float (round-to-nearest-even) -> double."""
    return struct.unpack('<f', struct.pack('<f', x))[0]


def const_f32(bps):
    """Konstellationspunkte wie modem_modulate_qam in float: (float)Pegel * alpha, alpha = (float)(1./sqrt(n))
    (liquid.internal.h:1327-1331, modem_qam.c:103-119). Nur IEEE-Grundoperationen (*, /, sqrt), jede korrekt gerundet."""
    pts, a2 = const_levels(bps)
    alpha = f32(1.0 / math.sqrt(float(a2)))
    return [(f32(i * alpha), f32(q * alpha)) for i, q in pts]


def gen_softtab(bps):
    """Nachbartabelle nach modem_demodsoft_gentab (L/src/modem/src/modem_common.c:606-666), p = 4:
    je Symbol viermal das naechste noch nicht eingetragene Symbol j != i, strikt 'd < dmin'
    (Gleichstand: kleinerer Index). Tabelle ist unsigned char und mit M initialisiert -> bei
    M = 256 wird der Ungueltig-Wert zu 0 und Symbol 0 gilt als 'schon eingetragen' (D04 §5.4).
    Die Abstaende werden wie in C in float gebildet: d = cabsf(c[i] - c[j]) - geometrisch gleiche
    Abstaende unterscheiden sich dort um 1 ulp und entscheiden die Reihenfolge; eine exakte
    Ganzzahlrechnung liefert deshalb eine ANDERE Tabelle (gemessen, RESULT.md). cabsf ist hier
    (float)sqrt((double)x*x + (double)y*y) (glibc hypotf)."""
    c = const_f32(bps)
    M = 1 << bps
    p = 4
    tab = []
    for i in range(M):
        row = [M & 0xFF] * p
        for k in range(p):
            dmin = f32(1e9)
            for j in range(M):
                if j == i or j in row:
                    continue
                dx = f32(c[i][0] - c[j][0])
                dy = f32(c[i][1] - c[j][1])
                d = f32(math.sqrt(dx * dx + dy * dy))
                if d < dmin:
                    dmin = d
                    row[k] = j
        tab.append(row)
    return tab


# ---------------------------------------------------------------- Symboltabelle v1.0.0
# Wortformat (12 bit, ARCH §5.3; Bitlage FESTLEGUNG AP-01):
#   [11:8] type  [7:6] slot  [5] pilot  [4] pn_reset  [3] first_of_slot  [2] last_of_slot  [1:0] 0
T_LEER, T_NUR_PILOT, T_DATA, T_DLCTRL, T_S0A, T_S0B, T_S1, T_SYNCINFO, T_ULCTRL, T_RA_REQ, T_PTT_MARK = range(11)
SLOT_LEN, NUM_SLOT, SLOT_GUARD, DLCTRL_LEN, SUBFRAME_LEN, SYNC_SYMBOLS = 14, 4, 1, 2, 64, 4


def symtab_word(typ, slot=0, pilot=0, pn_reset=0, first=0, last=0):
    return (typ << 8) | (slot << 6) | (pilot << 5) | (pn_reset << 4) | (first << 3) | (last << 2)


def pilot_tables():
    """gen_pilot_symbols (H/phy/phy_common.c:193-232): (pilot_dl[64], pilot_ul[64])."""
    slotpat = [1 if (i % 2) == 0 else 0 for i in range(SLOT_LEN)]     # phy_config.c:126-127
    dl = [0] * SUBFRAME_LEN
    ul = [0] * SUBFRAME_LEN
    for i in range(DLCTRL_LEN):
        dl[i] = 1
    for s in range(NUM_SLOT):
        st = DLCTRL_LEN + SLOT_GUARD + s * (SLOT_LEN + SLOT_GUARD)
        dl[st:st + SLOT_LEN] = slotpat
    for st in (0, SLOT_LEN + SLOT_GUARD, 2 * (SLOT_LEN + SLOT_GUARD) + 4, 3 * (SLOT_LEN + SLOT_GUARD) + 4):
        ul[st:st + SLOT_LEN] = slotpat
    ul[2 * (SLOT_LEN + SLOT_GUARD)] = 1
    ul[2 * (SLOT_LEN + SLOT_GUARD) + 2] = 1
    return dl, ul


def gen_symtab():
    """4 x 64 Eintraege: Tabelle 0 = DL, 1 = DL-Subframe 0, 2 = UL, 3 = UL-Subframe 0; Adresse = Tabelle*64 + sym."""
    pdl, pul = pilot_tables()
    # ---- DL (H/phy/phy_bs.c:212-216,257,520-547; ARCH §5.1)
    dl = [symtab_word(T_LEER, pilot=pdl[s]) for s in range(64)]
    dl[0] = symtab_word(T_DLCTRL, 0, pdl[0], 0, 1, 0)
    dl[1] = symtab_word(T_DLCTRL, 0, pdl[1], 0, 0, 1)
    for sl in range(NUM_SLOT):
        b = DLCTRL_LEN + SLOT_GUARD + sl * (SLOT_LEN + SLOT_GUARD)       # 3 + 15 s: reines Pilot-Symbol
        dl[b] = symtab_word(T_NUR_PILOT, sl, pdl[b])
        for s in range(b + 1, b + 1 + SLOT_LEN):                         # 4 + 15 s ... 17 + 15 s
            dl[s] = symtab_word(T_DATA, sl, pdl[s], 0, s == b + 1, s == b + SLOT_LEN)
    # ---- DL-Subframe 0: Slot 3 frei, Sync-Block 59..62 (phy_bs.c:530-538)
    dl0 = list(dl)
    b = SUBFRAME_LEN - 1 - SYNC_SYMBOLS                                  # 59
    for s in range(49, b):                                               # Piloten laufen weiter (phy_bs.c:539-540)
        dl0[s] = symtab_word(T_NUR_PILOT if pdl[s] else T_LEER, 3, pdl[s])
    dl0[b] = symtab_word(T_S0A, 0, 0, 1)                                 # ofdmframegen_reset -> PN-Reset
    dl0[b + 1] = symtab_word(T_S0B)
    dl0[b + 2] = symtab_word(T_S1)
    dl0[b + 3] = symtab_word(T_SYNCINFO, 0, 1, 0, 1, 1)                  # mit Piloten trotz pilot_symbols[62] = 0
    dl0[63] = symtab_word(T_LEER, pilot=pdl[63])
    # ---- UL (H/phy/phy_ue.c:628-632,679-689,535-545; phy_bs.c:284-302)
    ul = [symtab_word(T_LEER, pilot=pul[s]) for s in range(64)]
    for sl in range(NUM_SLOT):
        b = sl * (SLOT_LEN + SLOT_GUARD) + (4 if sl >= 2 else 0)
        for s in range(b, b + SLOT_LEN):
            ul[s] = symtab_word(T_DATA, sl, pul[s], pul[s], s == b, s == b + SLOT_LEN - 1)
    for c in range(2):
        s = 2 * (SLOT_LEN + SLOT_GUARD) + 2 * c                          # 30, 32
        ul[s] = symtab_word(T_ULCTRL, c, pul[s], pul[s], 1, 1)
    # ---- UL-Subframe 0: RA-Burst statt Slot 3 (phy_ue.c:519-533)
    ul0 = list(ul)
    b = SUBFRAME_LEN - SLOT_LEN                                          # 50
    for s in range(b - 1, 63):
        ul0[s] = symtab_word(T_LEER, pilot=pul[s])
    ul0[b - 1] = symtab_word(T_PTT_MARK, 0, pul[b - 1], 0, 1, 0)         # PTT ein (first)
    ul0[b] = symtab_word(T_S0A, 0, 0, 1)
    ul0[b + 1] = symtab_word(T_S0B)
    ul0[b + 2] = symtab_word(T_S1)
    ul0[b + 3] = symtab_word(T_RA_REQ, 0, 1, 0, 1, 1)                    # Association Request mit Piloten
    ul0[b + 4] = symtab_word(T_PTT_MARK, 0, pul[b + 4], 0, 0, 1)         # PTT aus (last)
    return dl + dl0 + ul + ul0


# ---------------------------------------------------------------- NCO / FFT
def gen_sin1024():
    """sin(2 pi i/1024) als s16.15, halb aufgerundet, auf +-32767 begrenzt (nur i = 256, 768)."""
    out = []
    for i in range(1024):
        if i % 256 == 0:
            v = (0, 32768, 0, -32768)[i // 256]
        else:
            v = rnd_half_up(mpmath.sin(2 * mpmath.pi * i / 1024) * 32768)
        out.append(max(-32767, min(32767, v)))
    return out


def gen_twiddle64(twf=16):
    """32 Drehfaktoren k = 0..31: (cos, sin)(2 pi k/64) mit twf Nachkommabits
    (twf = 16: s18.16, 1,0 = 65 536, Empfang; twf = 18: s20.18, 1,0 = 262 144, Sende-IFFT FMT_M1)."""
    one = 1 << twf
    out = []
    for k in range(32):
        if k == 0:
            c, s = one, 0
        elif k == 16:
            c, s = 0, one
        else:
            a = 2 * mpmath.pi * k / 64
            c = rnd_half_up(mpmath.cos(a) * one)
            s = rnd_half_up(mpmath.sin(a) * one)
        out.append((c, s))
    return out


# ---------------------------------------------------------------- Pilot-Fit, Projektor
PILOT_X = [-18, -13, -8, -3, 2, 7, 12, 17]     # fx der Pilot-Bins 46, 51, 56, 61, 2, 7, 12, 17
PILOT_FIT_DEN = 8400


def gen_pilot_fit():
    """Geradenfit ueber die 8 Piloten in geschlossener Form (D04 §4.9, ARCH §6.5), exakt in Bruechen:
    p0 = sum y w0/8400, p1 = sum y w1/8400. Liefert (w0[8], w1[8], Kehrwert round(2^32/8400))."""
    n = len(PILOT_X)
    sx = sum(PILOT_X)
    sxx = sum(x * x for x in PILOT_X)
    det = n * sxx - sx * sx
    assert det == PILOT_FIT_DEN
    w0 = [sxx - sx * x for x in PILOT_X]        # 1052 + 4x
    w1 = [n * x - sx for x in PILOT_X]          # 8x + 4
    return w0, w1, rnd_half_up(Fraction(1 << 32, det))


CHEST_N = 40                                   # Stuetzstellen k = 44..63, 0..19 -> fx = -20..19
CHEST_ORD = 5
CHEST_MANT = 17                                # Analyse-Mantissen: groesster Betrag je Zeile in [2^16, 2^17)


def chest_basis():
    """diskret orthogonale Polynome P_0..P_4 auf fx = -20..19 mit kleinsten GANZZAHLIGEN Werten
    (Gram-Schmidt in Bruechen, dann Hauptnenner und ggT; Vorzeichen: P_j(19) > 0).
    Rueckgabe (P[j][n], N_j = sum_n P_j(n)^2). Der aufgespannte Raum ist der von polyf_fit/polyf_val
    4. Ordnung in x = fx/64 (ofdmframesync.c:1105-1187): H = sum_j P_j P_j^T / N_j."""
    xs = [Fraction(n - 20) for n in range(CHEST_N)]
    P, Nrm = [], []
    for j in range(CHEST_ORD):
        v = [x ** j for x in xs]
        for pj, nj in zip(P, Nrm):
            c = Fraction(sum(a * b for a, b in zip(v, pj)), nj)
            v = [a - c * b for a, b in zip(v, pj)]
        den = 1
        for a in v:
            den = den * a.denominator // math.gcd(den, a.denominator)
        iv = [int(a * den) for a in v]
        g = 0
        for a in iv:
            g = math.gcd(g, a)
        iv = [a // g for a in iv]
        if iv[-1] < 0:
            iv = [-a for a in iv]
        P.append(iv)
        Nrm.append(sum(a * a for a in iv))
    return P, Nrm


def chest_H():
    """exakter Projektor H (40 x 40, Rang 5) in Bruechen."""
    P, Nrm = chest_basis()
    return [[sum(Fraction(P[j][n] * P[j][m], Nrm[j]) for j in range(CHEST_ORD)) for m in range(CHEST_N)]
            for n in range(CHEST_N)]


def gen_chest_proj():
    """405 Worte s18:
      0..199   Analyse  A[j][n] = round(P_j(n) * 2^E_j / N_j), Adresse j*40 + n
      200..399 Synthese S[n][j] = P_j(n) (exakte Ganzzahl),     Adresse 200 + n*5 + j
      400..404 E_j (Zeilenexponent der Analyse)
    Koeffizient c_j = sum_n A[j][n] y[n] / 2^E_j, geglaettet y'[n] = sum_j P_j(n) c_j.
    Die Synthese ist exakt, ein Rundungsfehler der Analyse bleibt deshalb im Polynomraum."""
    P, Nrm = chest_basis()
    ana, exps = [], []
    for j in range(CHEST_ORD):
        pmax = max(abs(a) for a in P[j])
        e = 0
        while pmax * (1 << (e + 1)) < Nrm[j] * (1 << CHEST_MANT):
            e += 1
        exps.append(e)
        for a in P[j]:
            r = rnd_half_up(Fraction(abs(a) << e, Nrm[j]))
            ana.append(r if a >= 0 else -r)
    syn = [P[j][n] for n in range(CHEST_N) for j in range(CHEST_ORD)]
    return ana + syn + exps


# ---------------------------------------------------------------- FIR
# 65 unabhaengige Koeffizienten (h[0..64]); h[128 - i] = h[i]. Werte wie
# ADI util_fir_int/coefile_int.coe (ARCH §6.2); Pruefung dagegen in check_roms.py.
FIR_HALF = [
    0, -1, -2, -4, -6, -8, -8, -5, 0, 8, 18, 29, 37, 41, 37, 23,
    0, -31, -67, -100, -124, -130, -113, -69, 0, 87, 181, 263, 318, 326, 277, 166,
    0, -202, -410, -589, -700, -709, -594, -352, 0, 420, 848, 1211, 1432, 1446, 1210, 717,
    0, -863, -1756, -2535, -3043, -3133, -2690, -1646, 0, 2180, 4757, 7534, 10278, 12743, 14697, 15951,
    16384]


def gen_fir129():
    return FIR_HALF + FIR_HALF[-2::-1]


# ---------------------------------------------------------------- Ausgabe
def tc(v, width):
    assert -(1 << (width - 1)) <= v < (1 << (width - 1)), (v, width)
    return v & ((1 << width) - 1)


def us(v, width):
    assert 0 <= v < (1 << width), (v, width)
    return v


def pack(fields):
    """[(wert, breite, signed)] -> Wort, erstes Feld oben."""
    w = 0
    for v, width, sg in fields:
        w = (w << width) | (tc(v, width) if sg else us(v, width))
    return w


def build():
    """liefert die geordnete Liste (dateiname, breite, worte, beschreibung)."""
    roms = []
    ilv, base = gen_ilv()
    roms.append(('ilv_tab.hex', 12, [us(v, 12) for v in ilv],
                 'Interleaver-Vorwaertstabelle: Adresse = ilv_base[mcs] + i, Wert = Ausgangs-Bitindex des Eingangsbits i (MSB-first)'))
    roms.append(('ilv_base.hex', 16, [us(v, 16) for v in base],
                 'Basisadressen in ilv_tab je MCS 0..6; Wort 7 = Gesamtlaenge (Laenge MCS m = base[m+1] - base[m])'))
    for name, bps in (('qpsk', 2), ('qam16', 4), ('qam64', 6), ('qam256', 8)):
        roms.append(('const_%s.hex' % name, 36, [pack([(i, 18, 1), (q, 18, 1)]) for i, q in gen_const(bps)],
                     'Konstellation bps=%d: Adresse = Symbolindex, Wort = {I[17:0], Q[17:0]} s18.6 in I16-Einheiten '
                     '= round(Pegel*alpha*g_data*8196*64)' % bps))
    for bps in (4, 6, 8):
        roms.append(('softtab_%d.hex' % (1 << bps), 4 * bps,
                     [pack([(n, bps, 0) for n in row]) for row in gen_softtab(bps)],
                     'Soft-Demapper-Nachbarn bps=%d: Adresse = hart entschiedenes Symbol, Wort = {n0, n1, n2, n3} je %d bit, n0 oben'
                     % (bps, bps)))
    for name, S in (('s0_sign.hex', gen_S0_freq()), ('s1_sign.hex', gen_S1_freq())):
        roms.append((name, 2, [(2 if v else 0) | (1 if v < 0 else 0) for v in S],
                     'Praeambel im Frequenzbereich: Adresse = Bin k (FFT-Folge), bit1 = belegt, bit0 = negativ (00 = 0, 10 = +1, 11 = -1)'))
    roms.append(('preamble_i16.hex', 32, [pack([(i, 16, 1), (q, 16, 1)]) for i, q in gen_preamble_i16()],
                 'Praeambel-Abtastwerte: Adresse = t*68 + n, t = 0 S0a, 1 S0b, 2 S1 (mit CP); Wort = {I16, Q16} = trunc0(8196*x)'))
    roms.append(('symtab_v1.hex', 12, gen_symtab(),
                 'Symboltabelle v1.0.0: Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
                 '[11:8] type [7:6] slot [5] pilot [4] pn_reset [3] first_of_slot [2] last_of_slot [1:0] 0'))
    roms.append(('sin1024.hex', 16, [tc(v, 16) for v in gen_sin1024()],
                 'Sinus-ROM: Adresse i, Wert = sin(2 pi i/1024) s16.15 (auf +-32767 begrenzt); cos = Adresse (i + 256) & 0x3ff'))
    roms.append(('twiddle64.hex', 36, [pack([(c, 18, 1), (s, 18, 1)]) for c, s in gen_twiddle64()],
                 'FFT-Drehfaktoren: Adresse k = 0..31, Wort = {cos, sin}(2 pi k/64) je s18.16; vorwaerts W = cos - j sin, invers cos + j sin'))
    roms.append(('chest_proj.hex', 18, [tc(v, 18) for v in gen_chest_proj()],
                 'Rang-5-Projektor (s18): Analyse A[j][n] = round(P_j(n)*2^E_j/N_j) Adresse j*40 + n (0..199), Synthese P_j(n) '
                 'ganzzahlig Adresse 200 + n*5 + j, E_j Adresse 400..404; n = 0..39 <-> Bin k = 44..63, 0..19'))
    w0, w1, rec = gen_pilot_fit()
    roms.append(('pilot_fit_w.hex', 24, [pack([(a, 12, 0), (b, 12, 1)]) for a, b in zip(w0, w1)] + [us(rec, 24)],
                 'Pilot-Geradenfit: Adresse n = 0..7 (Bins 46,51,56,61,2,7,12,17): {w0[11:0] = 1052+4x, w1[11:0] = 8x+4 (s12)}, '
                 'Nenner 8400; Adresse 8 = round(2^32/8400)'))
    roms.append(('fir129.hex', 16, [tc(v, 16) for v in gen_fir129()],
                 'Ratenwandler-FIR: 129 Koeffizienten s16, symmetrisch, Summe 131074'))
    roms.append(('s0_weight.hex', 18, [us(v, 18) for v in gen_s0_weight()],
                 'CFO-Gewichte S0b: Adresse i = 0..31, Wert = |s0[i]|^2 u18 mit 14 Nachkommabits'))
    roms.append(('pilot_pn.hex', 1, gen_pilot_pn(),
                 'Pilot-PN m = 8 (g = 0x8E, a = 0x80): 255 bit ab Reset, eine Periode (Pruef-/Hilfstabelle)'))
    # Sendeformat FMT_M1 (ARCH §6.1, §17 W1): Mapper-ROM s20.8 und Drehfaktoren der Sende-IFFT s20.18
    for name, bps in (('qpsk', 2), ('qam16', 4), ('qam64', 6), ('qam256', 8)):
        roms.append(('const_%s_s20p8.hex' % name, 40,
                     [pack([(i, 20, 1), (q, 20, 1)]) for i, q in gen_const(bps, TXCELL_FRAC_M1)],
                     'Konstellation FMT_M1 bps=%d: Adresse = Symbolindex, Wort = {I[19:0], Q[19:0]} s20.8 in I16-Einheiten '
                     '= round(Pegel*alpha*g_data*8196*256)' % bps))
    roms.append(('twiddle64_tx_s20p18.hex', 40, [pack([(c, 20, 1), (s, 20, 1)]) for c, s in gen_twiddle64(TWF_TX_M1)],
                 'Drehfaktoren der Sende-IFFT FMT_M1: Adresse k = 0..31, Wort = {cos, sin}(2 pi k/64) je s20.18 (1,0 = 262144)'))
    return roms


def write_roms(outdir):
    os.makedirs(outdir, exist_ok=True)
    roms = build()
    meta = []
    for name, width, words, desc in roms:
        digits = (width + 3) // 4
        with open(os.path.join(outdir, name), 'w', newline='\n') as f:
            f.write('// %s - erzeugt von tools/gen_roms.py (AP-01); nicht von Hand aendern\n' % name)
            f.write('// %s\n' % desc)
            f.write('// WIDTH=%d DEPTH=%d\n' % (width, len(words)))
            for w in words:
                f.write('%0*x\n' % (digits, w))
        meta.append('%s WIDTH=%d DEPTH=%d' % (name, width, len(words)))
    with open(os.path.join(outdir, 'roms.meta'), 'w', newline='\n') as f:
        f.write('\n'.join(meta) + '\n')
    return roms


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description='ROM-Generator HNAP-PL-PHY (AP-01)')
    ap.add_argument('-o', '--outdir', default=os.path.join(here, '..', 'rtl', 'rom'))
    ap.add_argument('--list', action='store_true', help='nur Dateinamen, Breite und Tiefe ausgeben')
    a = ap.parse_args()
    if a.list:
        for name, width, words, _ in build():
            print('%-18s WIDTH=%-3d DEPTH=%d' % (name, width, len(words)))
        return 0
    roms = write_roms(os.path.normpath(a.outdir))
    print('gen_roms: %d Dateien nach %s' % (len(roms) + 1, os.path.normpath(a.outdir)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
