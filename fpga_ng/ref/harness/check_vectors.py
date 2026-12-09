#!/usr/bin/env python3
"""
check_vectors.py - unabhängiges Python-Modell der HNAP-Sendekette (ohne liquid-dsp),
prüft die vom C-Harness (hnap_vecdump) geschriebenen Vektoren Stufe für Stufe.

  python3 check_vectors.py <vektorverzeichnis> [<tables-verzeichnis>]

Geprüft wird (jeweils Modell gegen Dump):
  A  CRC16/CRC8, Scrambler, Faltungscode K=7 (+Punktierung 3/4), Interleaver, Repack
  B  Ressourcen-Mapping (welches Symbol landet auf welchem OFDM-Symbol/Bin)
  C  Skalierung g_data, Pilot-PN, IFFT + CP, Präambeln S0a/S0b/S1, int16/12-Bit-Skalierung
Das Modell ist zugleich die kompakteste ausführbare Spezifikation für die HDL-Arbeit.
"""
import sys, os, math
import numpy as np

# ------------------------------------------------------------------ Datei-Parser
def load(fn, conv):
    recs = []
    with open(fn) as f:
        for l in f:
            if l.startswith('#'):
                h = {}
                for tok in l[1:].split():
                    if '=' in tok:
                        k, v = tok.split('=', 1); h[k] = v
                recs.append((h, []))
            else:
                recs[-1][1].append(conv(l))
    return recs
hexb = lambda l: int(l, 16)
dec = lambda l: int(l)
cpx = lambda l: complex(*map(float, l.split()))
ints = lambda l: tuple(map(int, l.split()))

def load_cfg(fn):
    cfg = {'mcs': {}}
    for l in open(fn):
        if l.startswith('#'): continue
        t = l.split()
        if t[0] == 'mcs' and len(t) > 3:
            cfg['mcs'][int(t[1])] = dict(bps=int(t[2]), fec=t[3], tbs=int(t[4]), enc=int(t[5]))
        elif len(t) > 2: cfg[t[0]] = [int(x) for x in t[1:]]
        else: cfg[t[0]] = t[1]
    return cfg

# ------------------------------------------------------------------ Modell
def crc_gen(msg, bits):                 # liquid crc.c:251-293 (reflektiert, init ~0, final ~)
    poly = {8: 0xE0, 16: 0xA001}[bits]  # bit-reversed 0x07 bzw. 0x8005
    key = (1 << 32) - 1
    for b in msg:
        key ^= b
        for _ in range(8):
            key = (key >> 1) ^ (poly if key & 1 else 0)
    return (~key) & ((1 << bits) - 1)

SCR = [0xb4, 0x6a, 0x8b, 0xc5]          # liquid.internal.h:1830-1833
def scramble(d): return [b ^ SCR[i % 4] for i, b in enumerate(d)]

def parity(x): return bin(x).count('1') & 1
POLY = [0x6d, 0x4f]                     # libfec fec.h:13-14
PUNCT = {'V27(r=1/2)': [[1], [1]], 'V27P34(r=3/4)': [[1, 1, 0], [1, 0, 1]]}   # fec_conv_pmatrix.c:32-35
def conv_encode(data, fec):
    pm = PUNCT[fec]; P = len(pm[0]); sr = 0; p = 0; out = []
    bits = [(b >> (7 - j)) & 1 for b in data for j in range(8)] + [0] * 6
    for bit in bits:
        sr = (sr << 1) | bit
        for r in range(2):
            if pm[r][p]: out.append(parity(sr & POLY[r]))
        p = (p + 1) % P
    while len(out) % 8: out.append(0)
    return [sum(out[i + j] << (7 - j) for j in range(8)) for i in range(0, len(out), 8)]

def interleave(d):                      # liquid interleaver.c:79-134, 192-284
    x = list(d); n = len(x)
    M = 1 + int(math.floor(np.sqrt(np.float32(n)))); N = n // M
    while n >= M * N: N += 1
    def perm(Nc, mask):
        m = 0; nn = n // 3; n2 = n // 2
        for i in range(n2):
            while True:
                j = m * Nc + nn; m += 1
                if m == M: nn = (nn + 1) % Nc; m = 0
                if j < n2: break
            a, b = x[2 * i], x[2 * j + 1]
            if mask is None: x[2 * j + 1], x[2 * i] = a, b
            else:
                x[2 * i] = (a & ~mask & 0xff) | (b & mask)
                x[2 * j + 1] = (a & mask) | (b & ~mask & 0xff)
    perm(N, None); perm(N + 2, 0x0f); perm(N + 4, 0x55); perm(N + 8, 0x33)
    return x

def repack(d, bps):                     # liquid pack_bytes.c:270-339
    bits = [(b >> (7 - j)) & 1 for b in d for j in range(8)]
    while len(bits) % bps: bits.append(0)
    return [sum(bits[i + j] << (bps - 1 - j) for j in range(bps)) for i in range(0, len(bits), bps)]

def gray_decode(g):
    b = g
    while g: g >>= 1; b ^= g
    return b
def modulate(sym, bps):                 # modem_qpsk.c:53-60, modem_qam.c:103-119
    if bps == 2:
        return complex(-math.sqrt(.5) if sym & 1 else math.sqrt(.5), -math.sqrt(.5) if sym & 2 else math.sqrt(.5))
    m = bps // 2; Mi = 1 << m
    alpha = 1 / math.sqrt({4: 10, 6: 42, 8: 170}[bps])
    si = gray_decode(sym >> m); sq = gray_decode(sym & (Mi - 1))
    return complex((2 * si - Mi + 1) * alpha, (2 * sq - Mi + 1) * alpha)

class MSeq:                             # liquid msequence.c:40-57, advance
    DEF = {6: (0x21, 0x20, 63), 7: (0x44, 0x40, 127), 8: (0x8E, 0x80, 255)}
    def __init__(s, m): s.g, s.a, s.n = MSeq.DEF[m]; s.v = s.a
    def reset(s): s.v = s.a
    def adv(s):
        b = parity(s.v & s.g); s.v = ((s.v << 1) | b) & s.n; return b

def preamble(alloc, m, every2):         # ofdmframe.common.c:41-100 / 109-167
    ms = MSeq(m); S = np.zeros(64, complex); cnt = 0
    for i in range(64):
        s = [ms.adv() for _ in range(3)][-1]
        if alloc[i] != 0 and (not every2 or i % 2 == 0):
            S[i] = 1 if s else -1; cnt += 1
    return S, cnt

def close(a, b, tol): return np.max(np.abs(np.asarray(a) - np.asarray(b))) <= tol

# ------------------------------------------------------------------ Prüfung
def main():
    d = sys.argv[1]
    cfg = load_cfg(os.path.join(d, 'cfg.txt'))
    mode = cfg['mode']; alloc = cfg['subcarrier_alloc']; ptx = cfg['pilot_symbols_tx']
    g = 1 / math.sqrt(40)
    fails = []; n = dict(A=0, B=0, C=0)
    def chk(ok, stage, msg):
        n[stage] += 1
        if not ok: fails.append(f'{stage}: {msg}')

    r = lambda name, c: load(os.path.join(d, name), c)
    pre = r('s0_prescramble_bytes.txt', hexb); s1 = r('s1_fecin_bytes.txt', hexb)
    s1b = r('s1_fecin_bits.txt', dec); s2 = r('s2_fecout_bytes.txt', hexb); s2b = r('s2_fecout_bits.txt', dec)
    s3 = r('s3_intlv_bytes.txt', hexb); s4 = r('s4_modsym.txt', dec)
    s5 = r('s5_map_freq.txt', cpx); s6 = r('s6_ifft_in.txt', cpx); s7 = r('s7_time_f.txt', cpx); s7i = r('s7_time_i16.txt', ints)
    key = lambda h: (h['sf'], h['kind'], h.get('slot', h.get('sym', '')))
    D3 = {key(h): v for h, v in s3}; D4 = {key(h): (h, v) for h, v in s4}; DP = {key(h): v for h, v in pre}
    D2 = {key(h): v for h, v in s2}

    grid = {}                                   # (sf, sym) -> {bin: wert}
    def place(sf, syms, vals, pilot_force=None):
        it = iter(vals)
        try:
            for sym in syms:
                pil = ptx[sym] if pilot_force is None else pilot_force
                for k in range(64):
                    if (pil == 0 and alloc[k] != 0) or alloc[k] == 2:
                        grid.setdefault((sf, sym), {})[k] = next(it)
        except StopIteration: pass

    # ---- A: Bitkette
    for (h, data), (hb, bits) in zip(s1, s1b):
        k = key(h); kind = h['kind']; sf = int(h['sf'])
        chk(bits == [(b >> (7 - j)) & 1 for b in data for j in range(8)], 'A', f'{k} bits != bytes (MSB first)')
        if kind in ('dlslot', 'ulslot'):
            mcs = int(h['mcs']); m = cfg['mcs'][mcs]; fec, bps = m['fec'], m['bps']
            chk(len(data) == m['tbs'], 'A', f'{k} tbs')
            c16 = crc_gen(data[:-2], 16)
            chk(data[-2] == c16 >> 8 and data[-1] == c16 & 0xff, 'A', f'{k} crc16')
        else:
            fec, bps = 'V27(r=1/2)', 2
            if kind == 'dlctrl' or kind == 'syncinfo':
                p = DP[k]
                chk(crc_gen(p[:-1], 8) == p[-1], 'A', f'{k} crc8')
                chk(scramble(p) == data, 'A', f'{k} scramble')
            else:
                chk(crc_gen(data[:-1], 8) == data[-1], 'A', f'{k} crc8')
        enc = conv_encode(data, fec)
        chk(enc == D2[k], 'A', f'{k} conv encode')
        if kind in ('dlslot', 'ulslot'):
            il = interleave(enc); chk(il == D3[k], 'A', f'{k} interleaver')
        else:
            il = enc; chk(k not in D3, 'A', f'{k} ctrl darf keinen interleaver haben')
        syms = repack(il, bps)
        chk(syms == D4[k][1], 'A', f'{k} repack')
        pts = [modulate(s, bps) for s in syms]
        # ---- Mapping-Positionen (phy_bs.c:212-216, 257; phy_ue.c:628-632, 679-689)
        if kind == 'dlslot':
            s = int(h['slot']); place(sf, range(4 + 15 * s, 18 + 15 * s), pts)
        elif kind == 'dlctrl': place(sf, range(0, 2), pts)
        elif kind == 'ulslot':
            s = int(h['slot']); first = 15 * s + (4 if s >= 2 else 0); place(sf, range(first, first + 14), pts)
        elif kind == 'ulctrl':
            s = int(h['slot']); place(sf, [30 + 2 * s], pts)
        elif kind in ('syncinfo', 'rach'):
            place(sf, [int(h['sym'])], pts, pilot_force=1)   # nur DATA-Bins, aufsteigend

    # ---- B/C: Symbole
    S0, MS0 = preamble(alloc, 6, True); S1, MS1 = preamble(alloc, 7, False)
    s0t = 64 * np.fft.ifft(S0) / math.sqrt(MS0); s1t = 64 * np.fft.ifft(S1) / math.sqrt(MS1)
    pn = MSeq(8)
    for (h, m5), (_, x6), (_, t7), (_, i7) in zip(s5, s6, s7, s7i):
        sf, sym, typ = int(h['sf']), int(h['sym']), h['type']
        if h['pn_reset'] == '1': pn.reset()
        m5 = np.array(m5); x6 = np.array(x6); t7 = np.array(t7)
        exp = grid.get((sf, sym), {})
        if typ in ('pilot', 'nopilot'):
            ok = all(abs(m5[k] - v) < 1e-6 for k, v in exp.items())
            chk(ok, 'B', f'sf{sf} sym{sym} mapping')
            if mode == 'dl':               # BS löscht txdata_f nach jedem Symbol (phy_bs.c:547)
                chk(all(m5[k] == 0 for k in range(64) if k not in exp), 'B', f'sf{sf} sym{sym} unbelegte Bins != 0')
            X = np.zeros(64, complex)
            for i in range(64):
                k = (i + 32) % 64
                if alloc[k] == 0: continue
                if alloc[k] == 1 and typ == 'pilot': X[k] = (1 if pn.adv() else -1) * g
                else: X[k] = m5[k] * g
            chk(close(X, x6, 2e-7), 'C', f'sf{sf} sym{sym} IFFT-Eingang (g_data/Pilot-PN)')
            x = 64 * np.fft.ifft(x6)
            chk(close(np.concatenate([x[60:], x]), t7, 5e-6), 'C', f'sf{sf} sym{sym} IFFT+CP')
        elif typ == 'S0a':
            chk(close([s0t[(i + 64 - 8) % 64] for i in range(68)], t7, 5e-6), 'C', f'sf{sf} sym{sym} S0a')
            chk(close(S0 / math.sqrt(MS0), x6, 1e-6), 'C', 'S0 freq')
        elif typ == 'S0b':
            chk(close([s0t[(i + 64 - 4) % 64] for i in range(68)], t7, 5e-6), 'C', f'sf{sf} sym{sym} S0b')
        elif typ == 'S1':
            chk(close(np.concatenate([s1t[60:], s1t]), t7, 5e-6), 'C', f'sf{sf} sym{sym} S1')
            chk(close(S1 / math.sqrt(MS1), x6, 1e-6), 'C', 'S1 freq')
        else:
            chk(not exp, 'B', f'sf{sf} sym{sym} Daten auf {typ}-Symbol')
            chk(np.all(t7 == 0), 'C', f'sf{sf} sym{sym} {typ} != 0')
        # int16 / 12 Bit (pluto.c:219-220, C-Cast = Abschneiden Richtung 0; >>4 arithmetisch)
        ok = True
        for v, (I, Q, I12, Q12) in zip(t7, i7):
            ei = int(8196.0 * float(np.float32(v.real))); eq = int(8196.0 * float(np.float32(v.imag)))
            ok &= (ei, eq, ei >> 4, eq >> 4) == (I, Q, I12, Q12)
        chk(ok, 'C', f'sf{sf} sym{sym} int16')

    print(f'{d}: mode={mode}  Prüfungen A={n["A"]} B={n["B"]} C={n["C"]}  Fehler={len(fails)}')
    for f in fails[:20]: print('   FAIL', f)
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
