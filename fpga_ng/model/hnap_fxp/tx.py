"""
tx.py - Festkomma-Golden-Model der HNAP-Sendekette (AP-M1), ohne liquid, ohne numpy, nur Ganzzahlen.

Stufen (Bezeichnung wie D09 §8.3):
  s0  Steuerkanal-Bytes vor dem Scrambler (DLCTRL aus den Zuweisungen, Sync-Info, Association Request)
  s1  Eingang des Faltungscodierers (Bytes / Bits MSB-first)
  s2  Codebits (K = 7, 0x6d/0x4f, Rate 1/2 oder punktiert 3/4, 6 Tailbits, Nullauffüllung)
  s3  Interleaver (nur Datenslots; Vorwärtstabelle: out[tab[i]] = in[i], ARCH §1.3 Nr. 1)
  s4  Symbolindizes (bps-Gruppen MSB-first, Nullauffüllung)
  s5  Zellenraster je OFDM-Symbol: je Bin leer / Pilot / Daten(bps, Symbolindex)
  s6  IFFT-Eingang X[k] in I16-Einheiten mit F Nachkommabits: round(Pegel * alpha * g_data * 8196 * 2^F)
  s7  Zeitbereich: IFFT (fft64 invers, Breite DW, Drehfaktoren mit TWF Nachkommabits) -> Abschneiden zur
      Null auf s16, sättigend; CP = letzte 4 Werte; Präambeln S0a/S0b/S1 aus der I16-Tabelle (68 Paare)

Zahlenformat der Sendekette (TxFormat):
  FMT_M1   = s20.8-Zellen, IFFT s27.8, Drehfaktoren s20.18  -- normativ ab AP-M1 (Vorgabe aller Funktionen)
  FMT_ARCH = s18.6-Zellen, IFFT s25.6, Drehfaktoren s18.16  -- Startwerte aus ARCH §6.1; halten |dI16| <= 1,
             verfehlen aber das Kriterium "I12 in höchstens 0,1 % der Werte verschieden" (gemessen
             0,17...0,26 %; Ursache und Messreihe: docs/abweichungen/apm1.md, tb/apm1/RESULT.md).

Abweichungen von der C-Referenz, die das Model absichtlich hat (ARCH §11):
  Nr. 8  UE löscht txdata_f nie -> Model sendet in nicht neu belegten Zellen Null.
         COMPAT ue_no_clear = True bildet die Referenz nach (alte Zellen bleiben stehen).
  Nr. 5  (int16_t)-Cast läuft über -> Model sättigt. COMPAT tx_wrap = True bildet den Umlauf nach.

Aufruf als Programm (schreibt die Erwartungsdateien der Ebene B für HDL-Testbenches):
    python3 tx.py <vektorsatz-verzeichnis> <ausgabe-verzeichnis> [--ue-no-clear] [--tx-wrap] [--arch-format]
    python3 tx.py tables <ausgabe-verzeichnis> [--arch-format]      (ROM-Inhalte des Models)
"""
import math
import os
import sys

try:
    from . import fixed, vecio, fft64
except ImportError:                       # direkter Aufruf als Skript
    import fixed, vecio, fft64

# ---------------------------------------------------------------------------------------------- Konstanten
NFFT = 64
CP_LEN = 4
SUBFRAME_LEN = 64
FRAME_LEN = 8
SLOT_LEN = 14
NUM_SLOT = 4
DLCTRL_LEN = 2
SYNC_SYMBOLS = 4
TX_SCALE = 8196                    # H/platform/pluto.c:219-220


class TxFormat:
    """Festkommaformat der Sendekette: Zelle s(cell_w).(cell_frac), IFFT-Breite ifft_dw, Drehfaktoren twf."""

    def __init__(self, name, cell_frac, cell_w, ifft_dw, twf):
        self.name = name
        self.cell_frac = cell_frac
        self.cell_w = cell_w
        self.ifft_dw = ifft_dw
        self.twf = twf
        self.scale = TX_SCALE << cell_frac          # 1,0 im IFFT-Eingang
        self._rom = {}

    def cell_value(self, level, bps):
        """Zellenwert eines Pegels: round(level * alpha * g_data * 8196 * 2^F), exakt in Ganzzahlen."""
        v = fixed.round_div_sqrt(abs(level) * self.scale, _QAM_DEN[bps] * G_DEN)
        return -v if level < 0 else v

    def const_rom(self, bps):
        """Konstellations-ROM: Liste von (I, Q), Index = Symbolindex."""
        if bps not in self._rom:
            self._rom[bps] = [tuple(self.cell_value(l, bps) for l in const_level(s, bps)) for s in range(1 << bps)]
            assert all(fixed.fits(v, self.cell_w) for c in self._rom[bps] for v in c)
        return self._rom[bps]

    def pilot_value(self):
        """round(g_data * 8196 * 2^F)"""
        return fixed.round_div_sqrt(self.scale, G_DEN)


FMT_M1 = TxFormat('m1', 8, 20, fft64.DW_TX, fft64.TWF_TX)
FMT_ARCH = TxFormat('arch', 6, 18, fft64.DW_TX_ARCH, fft64.TWF_TX_ARCH)

# Trägerbelegung (H/phy/phy_config.c:101-121): 0 = Null, 1 = Pilot, 2 = Daten
ALLOC = [0] * 64
for _k in list(range(0, 20)) + list(range(44, 64)):
    ALLOC[_k] = 2
for _k in (2, 7, 12, 17, 46, 51, 56, 61):
    ALLOC[_k] = 1
M_PILOT = 8
M_DATA = 32
M_S0 = 20                          # belegte Träger der Präambel S0 (jeder zweite Nicht-Null-Träger)
M_S1 = 40
G_DEN = M_PILOT + M_DATA           # g_data = 1/sqrt(40) (L/src/multichannel/src/ofdmframegen.c:165)

SLOT_PILOT_PATTERN = [1, 0] * 7    # pilot_symbols je Slot (H/phy/phy_config.c)


def gen_pilot_symbols():
    """Pilot-Symbol-Tabellen DL und UL nach gen_pilot_symbols (H/phy/phy_common.c:193-232)."""
    dl = [0] * 64
    ul = [0] * 64
    dl[0:DLCTRL_LEN] = [1] * DLCTRL_LEN
    for s in range(NUM_SLOT):
        st = DLCTRL_LEN + 1 + s * (SLOT_LEN + 1)
        dl[st:st + SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[0:SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[15:15 + SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[34:34 + SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[49:49 + SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[30] = 1
    ul[32] = 1
    return dl, ul


PILOT_DL, PILOT_UL = gen_pilot_symbols()

# MCS-Tabelle (D09 §8.7): bps, punktiert 3/4, Transportblock [Byte]
MCS = [
    dict(bps=2, r34=False, tbs=62),
    dict(bps=2, r34=True, tbs=93),
    dict(bps=4, r34=False, tbs=125),
    dict(bps=4, r34=True, tbs=187),
    dict(bps=6, r34=False, tbs=188),
    dict(bps=6, r34=True, tbs=282),
    dict(bps=8, r34=False, tbs=251),
]
CTRL_BPS = 2                       # Steuerkanäle: QPSK, r = 1/2, kein Interleaver

# ---------------------------------------------------------------------------------------------- Bitkette
def crc_liquid(msg, bits):
    """liquid-CRC (L/src/fec/src/crc.c:251-293): 32-bit-Register, Start ~0, reflektiert, Schluss-XOR ~0.
    Polynome 0x07 / 0x8005 (bitgespiegelt 0xE0 / 0xA001)."""
    poly = {8: 0xE0, 16: 0xA001}[bits]
    key = 0xFFFFFFFF
    for b in msg:
        key ^= b
        for _ in range(8):
            key = (key >> 1) ^ (poly if key & 1 else 0)
    return (~key) & ((1 << bits) - 1)


SCRAMBLE_MASK = (0xB4, 0x6A, 0x8B, 0xC5)       # L/include/liquid.internal.h:1830-1833


def scramble(data):
    return [b ^ SCRAMBLE_MASK[i % 4] for i, b in enumerate(data)]


def bytes_to_bits(data):
    return [(b >> (7 - j)) & 1 for b in data for j in range(8)]


def bits_to_bytes(bits):
    assert len(bits) % 8 == 0
    return [sum(bits[i + j] << (7 - j) for j in range(8)) for i in range(0, len(bits), 8)]


CONV_POLY = (0x6D, 0x4F)                       # F/fec.h:13-14
PUNCT_34 = ((1, 1, 0), (1, 0, 1))              # L/src/fec/src/fec_conv_pmatrix.c:32-35


def conv_encode(bits, r34):
    """Faltungscode K = 7: sr = (sr << 1) | bit; je Schritt parity(sr & 0x6d), dann parity(sr & 0x4f);
    6 Tailbits 0; Punktierspalte läuft über den Tail weiter; Nullauffüllung auf Bytegrenze."""
    sr = 0
    col = 0
    out = []
    for bit in list(bits) + [0] * 6:
        sr = ((sr << 1) | bit) & 0x7F
        for r in range(2):
            if not r34 or PUNCT_34[r][col]:
                out.append(fixed.parity(sr & CONV_POLY[r]))
        col = (col + 1) % 3
    while len(out) % 8:
        out.append(0)
    return out


_ILV_CACHE = {}


def ilv_table(nbytes):
    """Interleaver als Vorwärts-Bitpermutation: Zeile i = Ausgangs-Bitindex des Eingangsbits i
    (MSB-first-Zählung). Nachbildung von L/src/fec/src/interleaver.c:79-134,192-284 (4 Durchgänge:
    Bytetausch, dann maskierte Tausche 0x0f, 0x55, 0x33) auf Bit-Kennungen."""
    if nbytes in _ILV_CACHE:
        return _ILV_CACHE[nbytes]
    n = nbytes
    x = [[8 * b + j for j in range(8)] for b in range(n)]     # x[byte][bit, 0 = MSB] = Eingangsbitindex
    M = 1 + math.isqrt(n)                                      # 1 + floor(sqrtf(n))
    N = n // M
    while n >= M * N:
        N += 1

    def perm(ncol, mask):
        m = 0
        nn = n // 3
        n2 = n // 2
        for i in range(n2):
            while True:
                j = m * ncol + nn
                m += 1
                if m == M:
                    nn = (nn + 1) % ncol
                    m = 0
                if j < n2:
                    break
            a = x[2 * i]
            b = x[2 * j + 1]
            if mask is None:
                x[2 * j + 1], x[2 * i] = a, b
            else:
                na = [b[t] if (mask >> (7 - t)) & 1 else a[t] for t in range(8)]
                nb = [a[t] if (mask >> (7 - t)) & 1 else b[t] for t in range(8)]
                x[2 * i] = na
                x[2 * j + 1] = nb

    perm(N, None)
    perm(N + 2, 0x0F)
    perm(N + 4, 0x55)
    perm(N + 8, 0x33)
    tab = [0] * (8 * n)
    for b in range(n):
        for j in range(8):
            tab[x[b][j]] = 8 * b + j
    _ILV_CACHE[nbytes] = tab
    return tab


def interleave(bits):
    tab = ilv_table(len(bits) // 8)
    out = [0] * len(bits)
    for i, v in enumerate(bits):
        out[tab[i]] = v
    return out


def repack(bits, bps):
    """Symbolindizes: bps Bits MSB-first, letzte Gruppe mit Nullbits aufgefüllt (pack_bytes.c:331-338)."""
    b = list(bits)
    while len(b) % bps:
        b.append(0)
    return [sum(b[i + j] << (bps - 1 - j) for j in range(bps)) for i in range(0, len(b), bps)]


# ---------------------------------------------------------------------------------------------- Konstellation
def gray_decode(g):
    b = g
    while g:
        g >>= 1
        b ^= g
    return b


_QAM_DEN = {2: 2, 4: 10, 6: 42, 8: 170}        # 1/alpha^2 (QPSK: 1/sqrt(2) je Achse)


def const_level(sym, bps):
    """Ganzzahliger Pegel (I, Q) in Einheiten von alpha: QPSK +-1, QAM ungerade Zahlen.
    QPSK (modem_qpsk.c:53-60): Bit 0 -> I negativ, Bit 1 -> Q negativ.
    QAM (modem_qam.c:103-119): obere Hälfte der Bits -> I, untere -> Q, Gray-dekodiert."""
    if bps == 2:
        return (-1 if sym & 1 else 1, -1 if sym & 2 else 1)
    m = bps // 2
    mi = 1 << m
    si = gray_decode(sym >> m)
    sq = gray_decode(sym & (mi - 1))
    return (2 * si - mi + 1, 2 * sq - mi + 1)


def const_float(sym, bps):
    """Konstellationspunkt als double (nur für Vergleiche der Ebene C, nicht Teil der Rechnung)."""
    li, lq = const_level(sym, bps)
    a = 1.0 / math.sqrt(_QAM_DEN[bps])
    return (li * a, lq * a)


# ---------------------------------------------------------------------------------------------- m-Sequenz, Präambeln
class MSeq:
    """m-Sequenz nach liquid (L/src/sequence/src/msequence.c:166-177): b = parity(v & g); v = ((v<<1)|b) & mask."""
    DEF = {6: (0x21, 0x20, 63), 7: (0x44, 0x40, 127), 8: (0x8E, 0x80, 255)}

    def __init__(self, m):
        self.g, self.a, self.mask = MSeq.DEF[m]
        self.v = self.a

    def reset(self):
        self.v = self.a

    def adv(self):
        b = fixed.parity(self.v & self.g)
        self.v = ((self.v << 1) | b) & self.mask
        return b


def preamble_freq(m, every2, alloc=ALLOC):
    """S0 (m = 6, nur gerade Träger) bzw. S1 (m = 7): Vorzeichen je Bin (0 = unbelegt), Zahl belegter Bins.
    L/src/multichannel/src/ofdmframe.common.c:41-167: je Bin 3 PN-Schritte, letzter Wert zählt."""
    ms = MSeq(m)
    s = [0] * 64
    cnt = 0
    for i in range(64):
        b = [ms.adv() for _ in range(3)][-1]
        if alloc[i] != 0 and (not every2 or i % 2 == 0):
            s[i] = 1 if b else -1
            cnt += 1
    return s, cnt


def _idft_double(sgn, den):
    """x[n] = sum_k sgn[k]/sqrt(den) * exp(+j 2 pi k n / 64) in double."""
    out = []
    for n in range(64):
        re = 0.0
        im = 0.0
        for k in range(64):
            if sgn[k]:
                a = 2.0 * math.pi * ((k * n) % 64) / 64.0
                re += sgn[k] * math.cos(a)
                im += sgn[k] * math.sin(a)
        out.append((re / math.sqrt(den), im / math.sqrt(den)))
    return out


def gen_preamble_i16():
    """Präambel-Tabelle (I16-Paare, 68 je Präambel), eigene Berechnung in double:
    I16 = trunc(8196 * x). S0a = s0[(i + 56) % 64], S0b = s0[(i + 60) % 64], S1 = CP + s1
    (L/src/multichannel/src/ofdmframegen.c:237-272). Die Referenz rechnet die IFFT in float; Werte, die
    dort knapp neben einer ganzen Zahl liegen, können um 1 LSB abweichen (tb/apm1/RESULT.md nennt die Zahl)."""
    s0, m0 = preamble_freq(6, True)
    s1, m1 = preamble_freq(7, False)
    assert m0 == M_S0 and m1 == M_S1
    t0 = _idft_double(s0, m0)
    t1 = _idft_double(s1, m1)
    q = lambda v: fixed.sat(int(TX_SCALE * v), 16)            # int() schneidet zur Null ab
    qq = lambda p: (q(p[0]), q(p[1]))
    return {
        'S0a': [qq(t0[(i + 56) % 64]) for i in range(68)],
        'S0b': [qq(t0[(i + 60) % 64]) for i in range(68)],
        'S1': [qq(t1[(i + 60) % 64]) for i in range(68)],
    }


PREAMBLE_I16 = gen_preamble_i16()


def load_preamble_txt(fn):
    """Ersetzt die Präambel-Tabelle durch eine Datei im Vektorformat (Datensätze type=S0a/S0b/S1, 'I Q')."""
    tab = {}
    for h, d in vecio.read_records(fn, vecio.INTS):
        tab[h['type']] = [(r[0], r[1]) for r in d]
    assert set(tab) == {'S0a', 'S0b', 'S1'} and all(len(v) == 68 for v in tab.values())
    return tab


# ---------------------------------------------------------------------------------------------- Kanäle
def dlctrl_bytes(dd, ud, uc):
    """DLCTRL-Klartext: 10 Nibbles -> 5 Bytes, Byte = slot[i] | slot[i+1] << 4 (D09 §10 Nr. 6), + CRC8."""
    nib = list(dd) + list(ud) + list(uc)
    assert len(nib) == 10 and all(0 <= v < 16 for v in nib)
    b = [nib[i] | (nib[i + 1] << 4) for i in range(0, 10, 2)]
    return b + [crc_liquid(b, 8)]


def syncinfo_bytes(rxgain, txgain):
    b = [rxgain & 0xFF, txgain & 0xFF]
    return b + [crc_liquid(b, 8)]


def assoc_req_bytes(rachuserid, try_cnt):
    b = [rachuserid & 0xFF, try_cnt & 0xFF]
    return b + [crc_liquid(b, 8)]


def encode_channel(kind, data, mcs=0, pre=None):
    """Bitkette eines Kanals. kind: dlslot/ulslot (MCS, Interleaver) oder dlctrl/syncinfo/ulctrl/rach
    (QPSK, r = 1/2, kein Interleaver). data = Eingang des Codierers (s1); pre = Klartext vor dem
    Scrambler (nur dlctrl/syncinfo). Rückgabe: dict mit allen Stufen."""
    is_data = kind in ('dlslot', 'ulslot')
    if is_data:
        bps = MCS[mcs]['bps']
        r34 = MCS[mcs]['r34']
    else:
        bps = CTRL_BPS
        r34 = False
    s1bits = bytes_to_bits(data)
    s2bits = conv_encode(s1bits, r34)
    s3bits = interleave(s2bits) if is_data else None
    s4 = repack(s3bits if is_data else s2bits, bps)
    return dict(kind=kind, mcs=mcs, bps=bps, s0=pre, s1=list(data), s1bits=s1bits, s2bits=s2bits,
                s2=bits_to_bytes(s2bits), s3bits=s3bits, s3=bits_to_bytes(s3bits) if is_data else None, s4=s4)


# ---------------------------------------------------------------------------------------------- Raster
def slot_symbols(kind, slot):
    """OFDM-Symbole eines Kanals im Subframe (H/phy/phy_bs.c:212-213,257; H/phy/phy_ue.c:628,679-685)."""
    if kind == 'dlslot':
        return list(range(4 + 15 * slot, 18 + 15 * slot))
    if kind == 'dlctrl':
        return [0, 1]
    if kind == 'ulslot':
        first = 15 * slot + (4 if slot >= 2 else 0)
        return list(range(first, first + SLOT_LEN))
    if kind == 'ulctrl':
        return [30 + 2 * slot]
    raise ValueError(kind)


def place(grid, syms, pilot_tab, values, bps, force_pilot=False, alloc=ALLOC):
    """phy_mod (H/phy/phy_common.c:151-166): Bins aufsteigend 0..63; belegt, wenn
    (Symbol ohne Pilot und Träger != NULL) oder Träger == DATA. grid[(sym, k)] = (bps, symidx)."""
    n = 0
    for sym in syms:
        pil = 1 if force_pilot else pilot_tab[sym]
        for k in range(64):
            if (pil == 0 and alloc[k] != 0) or alloc[k] == 2:
                if n >= len(values):
                    return n
                grid[(sym, k)] = (bps, values[n])
                n += 1
    return n


class OfdmTx:
    """OFDM-Sender: Zellen -> Zellenformat (TxFormat) -> IFFT -> s16 mit CP; Pilot-PN (m = 8) mit Reset laut Symboltabelle."""

    def __init__(self, tx_wrap=False, preamble=None, alloc=ALLOC, fmt=None):
        self.fmt = fmt if fmt is not None else FMT_M1
        self.pn = MSeq(8)
        self.tx_wrap = tx_wrap
        self.preamble = preamble if preamble is not None else PREAMBLE_I16
        self.alloc = alloc
        self.sat_count = 0
        self.fft_ovf = 0

    def symbol(self, typ, pn_reset, cells):
        """typ: pilot / nopilot / S0a / S0b / S1 / zero. cells: {k: (bps, symidx)}.
        Rückgabe dict(type, pn_reset, tags[64], X[64] (I, Q) Zellenformat, raw[68] (I, Q) IFFT-Format
        oder None, i16[68])."""
        fmt = self.fmt
        pilot = fmt.pilot_value()
        if pn_reset:
            self.pn.reset()
        tags = [('n',)] * 64
        X = [(0, 0)] * 64
        if typ in ('S0a', 'S0b', 'S1'):
            return dict(type=typ, pn_reset=int(pn_reset), tags=tags, X=X, raw=None, i16=list(self.preamble[typ]))
        if typ == 'zero':
            return dict(type=typ, pn_reset=int(pn_reset), tags=tags, X=X, raw=None, i16=[(0, 0)] * 68)
        tags = list(tags)
        X = list(X)
        for i in range(64):                         # Reihenfolge wie ofdmframegen.c:287-297
            k = (i + 32) % 64
            a = self.alloc[k]
            if a == 0:
                continue
            if a == 1 and typ == 'pilot':
                b = self.pn.adv()
                tags[k] = ('p', 1 if b else -1)
                X[k] = (pilot if b else -pilot, 0)
            elif k in cells:
                bps, s = cells[k]
                tags[k] = ('d', bps, s)
                X[k] = fmt.const_rom(bps)[s]
        re, im, ovf = fft64.fft64([c[0] for c in X], [c[1] for c in X], fmt.ifft_dw, True, fmt.twf)
        if ovf:
            self.fft_ovf += 1
        raw = [(re[(n + 60) % 64], im[(n + 60) % 64]) for n in range(68)]
        i16 = [(self.to_i16(a), self.to_i16(b)) for a, b in raw]
        return dict(type=typ, pn_reset=int(pn_reset), tags=tags, X=X, raw=raw, i16=i16)

    def to_i16(self, v):
        t = fixed.trunc0(v, self.fmt.cell_frac)
        if fixed.fits(t, 16):
            return t
        self.sat_count += 1
        return fixed.wrap(t, 16) if self.tx_wrap else fixed.sat(t, 16)


# ---------------------------------------------------------------------------------------------- Satz-Treiber
def chan_key(h):
    return (int(h['sf']), h['kind'], h.get('slot', h.get('sym', '')))


def run_set(setdir, ue_no_clear=False, tx_wrap=False, preamble=None, rxgain=0x80, txgain=0x80, fmt=None):
    """Rechnet einen TX-Vektorsatz nach. Eingänge: cfg.txt (mode), s1_fecin_bytes.txt (Kanalbytes der
    Datenslots und des ULCTRL sowie die Kopfzeilen = Zuweisung Kanal -> Slot/MCS), dl_assign.txt (DLCTRL),
    ul_symbol_alloc.txt (welche UL-Symbole gesendet werden), bei RA rachuserid/try aus der Kopfzeile.
    Rückgabe dict(mode, chans = [(kopf, stufen)], syms = [(sf, sym, ergebnis)], nsf, tx)."""
    cfg = vecio.load_cfg(os.path.join(setdir, 'cfg.txt'))
    mode = cfg['mode']
    nsf = int(cfg['nsf'])
    s1 = vecio.read_records(os.path.join(setdir, 's1_fecin_bytes.txt'), vecio.HEXB)
    assign = vecio.load_dl_assign(os.path.join(setdir, 'dl_assign.txt')) if mode == 'dl' else {}
    ulalloc = vecio.load_ul_symbol_alloc(os.path.join(setdir, 'ul_symbol_alloc.txt')) if mode != 'dl' else {}

    chans = []
    by_sf = {}
    for h, data in s1:
        kind = h['kind']
        sf = int(h['sf'])
        if kind == 'dlctrl':
            a = assign[sf]
            pre = dlctrl_bytes(a['dd'], a['ud'], a['uc'])
            st = encode_channel(kind, scramble(pre), pre=pre)
        elif kind == 'syncinfo':
            pre = syncinfo_bytes(rxgain, txgain)
            st = encode_channel(kind, scramble(pre), pre=pre)
        elif kind == 'rach':
            st = encode_channel(kind, assoc_req_bytes(int(h['rachuserid']), int(h['try'])))
        elif kind == 'ulctrl':
            st = encode_channel(kind, data)
        else:
            st = encode_channel(kind, data, int(h['mcs']))
        chans.append((h, st))
        by_sf.setdefault(sf, []).append((h, st))

    tx = OfdmTx(tx_wrap=tx_wrap, preamble=preamble, fmt=fmt)
    syms = []
    grids = {0: {}, 1: {}}                      # txdata_f[sf % 2]: {(sym, k): (bps, symidx)}
    for sf in range(nsf):
        sfi = sf % FRAME_LEN
        grid = grids[sf % 2]
        if not (mode == 'ul' and ue_no_clear):
            grid.clear()
        local = {}                              # Symbole mit eigenem Trägerfeld (Sync-Info, Association Request)
        pilot_tab = PILOT_DL if mode == 'dl' else PILOT_UL
        for h, st in by_sf.get(sf, []):
            kind = h['kind']
            if kind in ('syncinfo', 'rach'):
                g = {}
                place(g, [int(h['sym'])], pilot_tab, st['s4'], st['bps'], force_pilot=True)
                local[int(h['sym'])] = {k: v for (_s, k), v in g.items()}
            else:
                place(grid, slot_symbols(kind, int(h.get('slot', 0))), pilot_tab, st['s4'], st['bps'])
        for sym in range(SUBFRAME_LEN):
            cells = {k: v for (s, k), v in grid.items() if s == sym}
            pn_reset = False
            if mode == 'dl':
                sync0 = SUBFRAME_LEN - 1 - SYNC_SYMBOLS        # 59
                if sfi == 0 and sync0 <= sym < sync0 + 3:
                    typ = ('S0a', 'S0b', 'S1')[sym - sync0]
                    pn_reset = typ == 'S0a'
                elif sfi == 0 and sym == sync0 + 3:
                    typ = 'pilot'
                    cells = local.get(sym, {})
                else:
                    typ = 'pilot' if PILOT_DL[sym] else 'nopilot'
            elif mode == 'rach':
                ra0 = SUBFRAME_LEN - SLOT_LEN                   # 50
                if sfi == 0 and ra0 <= sym < ra0 + 3:
                    typ = ('S0a', 'S0b', 'S1')[sym - ra0]
                    pn_reset = typ == 'S0a'
                elif sfi == 0 and sym == ra0 + 3:
                    typ = 'pilot'
                    cells = local.get(sym, {})
                else:
                    typ = 'zero'
            else:
                if ulalloc[(sf, sym)][0] == 1:                 # DATA
                    typ = 'pilot' if PILOT_UL[sym] else 'nopilot'
                    pn_reset = typ == 'pilot'                  # H/phy/phy_ue.c:541
                else:
                    typ = 'zero'
            syms.append((sf, sym, tx.symbol(typ, pn_reset, cells)))
    return dict(mode=mode, chans=chans, syms=syms, nsf=nsf, tx=tx, cfg=cfg)


# ---------------------------------------------------------------------------------------------- Erwartungsdateien
TAG_CODE = {'n': 0, 'p': 1, 'd': 2}


def write_expect(res, outdir):
    """Schreibt die Stufen des Models im Vektorformat (für tools/vec2hex.py und HDL-Testbenches, Ebene B)."""
    os.makedirs(outdir, exist_ok=True)
    p = lambda n: os.path.join(outdir, n)

    def hdr(h, stage):
        return [(k, v) for k, v in h.items() if k not in ('stage', 'len')] + [('stage', stage)]

    ch = res['chans']
    hx = vecio.hexbyte
    vecio.write_records(p('m_s0_prescramble_bytes.txt'), [(hdr(h, 'prescramble'), st['s0']) for h, st in ch if st['s0']], hx)
    vecio.write_records(p('m_s1_fecin_bytes.txt'), [(hdr(h, 'fec_in'), st['s1']) for h, st in ch], hx)
    vecio.write_records(p('m_s1_fecin_bits.txt'), [(hdr(h, 'fec_in'), st['s1bits']) for h, st in ch])
    vecio.write_records(p('m_s2_fecout_bytes.txt'), [(hdr(h, 'fec_out'), st['s2']) for h, st in ch], hx)
    vecio.write_records(p('m_s2_fecout_bits.txt'), [(hdr(h, 'fec_out'), st['s2bits']) for h, st in ch])
    vecio.write_records(p('m_s3_intlv_bytes.txt'), [(hdr(h, 'intlv_out'), st['s3']) for h, st in ch if st['s3'] is not None], hx)
    vecio.write_records(p('m_s3_intlv_bits.txt'), [(hdr(h, 'intlv_out'), st['s3bits']) for h, st in ch if st['s3'] is not None])
    vecio.write_records(p('m_s4_modsym.txt'), [(hdr(h, 'modsym') + [('bps', st['bps'])], st['s4']) for h, st in ch])
    sh = lambda sf, sym, r: [('sf', sf), ('sym', sym), ('type', r['type']), ('pn_reset', r['pn_reset'])]
    # s5: je Bin 'art bps wert' (art 0 leer, 1 Pilot (wert = 1 für +, 0 für -), 2 Daten (wert = Symbolindex))
    def tagrow(t):
        if t[0] == 'n': return (0, 0, 0)
        if t[0] == 'p': return (1, 0, 1 if t[1] > 0 else 0)
        return (2, t[1], t[2])
    vecio.write_records(p('m_s5_cells.txt'), [(sh(sf, sym, r), [tagrow(t) for t in r['tags']]) for sf, sym, r in res['syms']])
    vecio.write_records(p('m_s6_ifft_in.txt'), [(sh(sf, sym, r), r['X']) for sf, sym, r in res['syms']])
    vecio.write_records(p('m_s7_ifft_raw.txt'), [(sh(sf, sym, r), r['raw']) for sf, sym, r in res['syms'] if r['raw'] is not None])
    vecio.write_records(p('m_s7_time_i16.txt'),
                        [(sh(sf, sym, r), [(a, b, a >> 4, b >> 4) for a, b in r['i16']]) for sf, sym, r in res['syms']])
    vecio.write_records(p('m_preamble_i16.txt'),
                        [([('type', t)], res['tx'].preamble[t]) for t in ('S0a', 'S0b', 'S1')])


def write_tables(outdir, fmt=None):
    """Konstanten des Models als Vektordateien: Konstellations-ROMs, Pilotwert, Drehfaktoren,
    Interleaver-Tabellen, Präambel-Tabelle."""
    fmt = fmt if fmt is not None else FMT_M1
    os.makedirs(outdir, exist_ok=True)
    p = lambda n: os.path.join(outdir, n)
    for bps, name in ((2, 'qpsk'), (4, 'qam16'), (6, 'qam64'), (8, 'qam256')):
        vecio.write_records(p('m_const_%s.txt' % name),
                            [([('bps', bps), ('fmt', 's%d.%d' % (fmt.cell_w, fmt.cell_frac))], fmt.const_rom(bps))])
    for i, m in enumerate(MCS):
        enc = len(conv_encode([0] * (8 * m['tbs']), m['r34'])) // 8
        vecio.write_records(p('m_intlv_perm_mcs%d.txt' % i), [([('mcs', i), ('nbytes', enc)], ilv_table(enc))])
    vecio.write_records(p('m_pilot.txt'), [([('fmt', 's%d.%d' % (fmt.cell_w, fmt.cell_frac))], [fmt.pilot_value()])])
    c, s_ = fft64.twiddle_table(fmt.twf)
    vecio.write_records(p('m_twiddle64_tx.txt'), [([('fmt', 's%d.%d' % (fmt.twf + 2, fmt.twf)), ('cols', 'cos,sin')], list(zip(c, s_)))])
    vecio.write_records(p('m_preamble_i16.txt'), [([('type', t)], PREAMBLE_I16[t]) for t in ('S0a', 'S0b', 'S1')])


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    opts = [a for a in argv[3:]]
    fmt = FMT_ARCH if '--arch-format' in opts else FMT_M1
    if argv[1] == 'tables':
        write_tables(argv[2], fmt)
        return 0
    res = run_set(argv[1], ue_no_clear='--ue-no-clear' in opts, tx_wrap='--tx-wrap' in opts, fmt=fmt)
    write_expect(res, argv[2])
    print('%s -> %s (Format %s): %d Kanäle, %d Symbole, Sättigungen %d, FFT-Überläufe %d'
          % (argv[1], argv[2], fmt.name, len(res['chans']), len(res['syms']), res['tx'].sat_count, res['tx'].fft_ovf))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
