"""
fixed.py - Festkomma-Hilfsfunktionen des Golden-Models hnap_fxp (AP-M1).

Alle Funktionen rechnen mit Python-Ganzzahlen beliebiger Breite und bilden genau das nach,
was eine Verilog-2001-Implementierung mit vorzeichenbehafteten Vektoren tut:
  >>  auf negativen Zahlen = arithmetische Schiebung (Abrunden Richtung -unendlich, wie >>>).
Kein numpy, keine Gleitkommazahlen (außer in den ausdrücklich so benannten Tabellen-Generatoren).
"""
import math


def wrap(v, w):
    """Zweierkomplement-Umlauf auf w Bit (wie eine Zuweisung an reg signed [w-1:0])."""
    m = 1 << w
    v &= m - 1
    return v - m if v >> (w - 1) else v


def uwrap(v, w):
    """Umlauf auf w Bit vorzeichenlos."""
    return v & ((1 << w) - 1)


def fits(v, w):
    """True, wenn v als w-Bit-Zweierkomplementzahl darstellbar ist."""
    return -(1 << (w - 1)) <= v < (1 << (w - 1))


def sat(v, w):
    """Sättigung auf w Bit Zweierkomplement: [-2^(w-1), 2^(w-1)-1]."""
    lo = -(1 << (w - 1))
    hi = (1 << (w - 1)) - 1
    return lo if v < lo else hi if v > hi else v


def rshift_round(v, n):
    """Rechtsschieben um n mit Rundung 'halb aufwärts' (Richtung +unendlich): (v + 2^(n-1)) >> n.
    n = 0: unverändert. Das ist die einzige Rundung im Model außer trunc0()."""
    if n == 0:
        return v
    return (v + (1 << (n - 1))) >> n


def trunc0(v, n):
    """Division durch 2^n mit Abschneiden zur Null (C-Cast float -> int): -((-v) >> n) für v < 0."""
    return -((-v) >> n) if v < 0 else v >> n


def parity(x):
    return bin(x).count('1') & 1


def bitrev(v, nbits):
    r = 0
    for _ in range(nbits):
        r = (r << 1) | (v & 1)
        v >>= 1
    return r


def round_div_sqrt(num, d):
    """round(num / sqrt(d)) für num >= 0, d > 0, exakt in Ganzzahlen (kein Gleitkomma).
    floor(2*num/sqrt(d)) = isqrt(floor(4*num^2/d)); Runden = (floor(2x) + 1) >> 1."""
    assert num >= 0 and d > 0
    r = math.isqrt((4 * num * num) // d)
    return (r + 1) >> 1


def to_hex(v, w):
    """Zweierkomplement-Hexwort mit ceil(w/4) Stellen (für $readmemh)."""
    return '%0*x' % ((w + 3) // 4, v & ((1 << w) - 1))
