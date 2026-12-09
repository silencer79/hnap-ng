"""
viterbi.py - Golden-Model des Block-Viterbi K = 7 (AP-M2), normativ für rtl/hnap_viterbi27.v (AP-17).

Arithmetik exakt wie der libfec-Fork der Referenz in der SSE2-/NEON-Variante (F/viterbi27_sse2.c:142-160,
F/viterbi27_neon.c:168-199; skalares Modell vit_model in fpga/scratch/04_verify/v3_liquid.c, D04 §6.5):

  64 Pfadmetriken u8 modulo 256, Start: alle 63, Zustand 0 = 0.
  Zweigtabelle  B_j[s] = parity((2s) & poly_j) ? 255 : 0,  s = 0..31, poly = 0x6d, 0x4f.
  je Schritt t mit den Softbits sym0 = full[2t], sym1 = full[2t+1]:
      metric = (((B_0[s] ^ sym0) + (B_1[s] ^ sym1) + 1) >> 1) >> 4          (0..15)
      mm     = 15 - metric
      m0 = old[s] + metric ; m1 = old[s+32] + mm ; m2 = old[s] + mm ; m3 = old[s+32] + metric   (mod 256)
      d0 = (int8)(m0 - m1) > 0 ; new[2s]   = d0 ? m1 : m0
      d1 = (int8)(m2 - m3) > 0 ; new[2s+1] = d1 ? m3 : m2
      Entscheidungswort dec[t]: Bit 2s = d0, Bit 2s+1 = d1.
  Chainback über den ganzen Block ab Endzustand 0: für nb = nbits-1 .. 0:
      k = Bit (endstate >> 2) von dec[nb + 6] ; endstate = (endstate >> 1) | (k << 7) ; out[nb >> 3] = endstate
  (das zuerst dekodierte Bit steht im MSB von Byte 0).

Eingang des Dekoders (fec_decode_soft der Referenz):
  r = 1/2 (L/src/fec/src/fec_conv.c:172-203): 8*(2n+2) Softbits, benutzt werden die ersten 2*(8n+6).
  r = 3/4 (L/src/fec/src/fec_conv_punctured.c:222-267): Depunktierung mit der Matrix [1 1 0; 1 0 1],
          Spalte p läuft je Trellis-Schritt weiter (auch über den Tail), Lücken = 127.

decode() ist die skalare, normative Fassung; decode_batch() rechnet dasselbe mit numpy für viele gleich
lange Blöcke gleichzeitig (nur zur Beschleunigung der Stressläufe; die Testbench prüft beide gegeneinander).
"""

K = 7
POLY = (0x6D, 0x4F)                             # F/fec.h:13-14
PUNCT_34 = ((1, 1, 0), (1, 0, 1))               # L/src/fec/src/fec_conv_pmatrix.c:32-35
ERASURE = 127
METRIC_INIT = 63


def _parity(x):
    return bin(x).count('1') & 1


BRANCH = tuple(tuple(255 if _parity((2 * s) & p) else 0 for s in range(32)) for p in POLY)


def enc_len_bytes(n, r34):
    """Codierte Länge in Bytes (L/src/fec/src/fec.c:225, 324-341)."""
    if not r34:
        return 2 * n + 2
    nbits = 8 * n + K - 1
    out = nbits + (nbits + 2) // 3
    return (out + 7) // 8


def n_soft_used(n, r34):
    """Zahl der Softbits, die der Dekoder wirklich liest."""
    nbits = 8 * n + K - 1
    if not r34:
        return 2 * nbits
    return sum(PUNCT_34[0][t % 3] + PUNCT_34[1][t % 3] for t in range(nbits))


def depuncture(soft, n, r34):
    """Softbits in Sendereihenfolge -> 2*(8n+6) Softbits für den Trellis."""
    steps = 8 * n + K - 1
    if not r34:
        if len(soft) < 2 * steps:
            raise ValueError('zu wenige Softbits: %d < %d' % (len(soft), 2 * steps))
        return list(soft[:2 * steps])
    full = []
    k = 0
    for t in range(steps):
        p = t % 3
        for r in range(2):
            if PUNCT_34[r][p]:
                full.append(soft[k])
                k += 1
            else:
                full.append(ERASURE)
    return full


def acs_block(full, steps):
    """Add-Compare-Select über steps Schritte -> Liste der 64-bit-Entscheidungsworte."""
    old = [METRIC_INIT] * 64
    old[0] = 0
    b0t, b1t = BRANCH
    dec = []
    for t in range(steps):
        s0 = full[2 * t]
        s1 = full[2 * t + 1]
        new = [0] * 64
        dd = 0
        for s in range(32):
            metric = (((b0t[s] ^ s0) + (b1t[s] ^ s1) + 1) >> 1) >> 4
            mm = 15 - metric
            a = old[s]
            b = old[s + 32]
            m0 = (a + metric) & 255
            m1 = (b + mm) & 255
            m2 = (a + mm) & 255
            m3 = (b + metric) & 255
            x = (m0 - m1) & 255
            if 0 < x < 128:                 # (int8)(m0 - m1) > 0
                new[2 * s] = m1
                dd |= 1 << (2 * s)
            else:
                new[2 * s] = m0
            x = (m2 - m3) & 255
            if 0 < x < 128:
                new[2 * s + 1] = m3
                dd |= 1 << (2 * s + 1)
            else:
                new[2 * s + 1] = m2
        dec.append(dd)
        old = new
    return dec


def chainback(dec, nbits):
    out = [0] * (nbits // 8)
    endstate = 0
    for nb in range(nbits - 1, -1, -1):
        k = (dec[nb + K - 1] >> (endstate >> 2)) & 1
        endstate = (endstate >> 1) | (k << 7)
        out[nb >> 3] = endstate
    return out


def decode(full, n):
    """full: 2*(8n+6) Softbits (depunktiert) -> n Bytes."""
    steps = 8 * n + K - 1
    assert len(full) == 2 * steps
    return chainback(acs_block(full, steps), 8 * n)


def fec_decode_soft(soft, n, r34):
    """Wie fec_decode_soft der Referenz: Softbits in Sendereihenfolge -> n Bytes."""
    return decode(depuncture(soft, n, r34), n)


def decode_batch(full, n):
    """numpy-Fassung für B gleich lange Blöcke: full = Feld [B, 2*(8n+6)] (uint8) -> Feld [B, n] (uint8)."""
    import numpy as np
    full = np.asarray(full, dtype=np.uint8)
    nblk = full.shape[0]
    steps = 8 * n + K - 1
    assert full.shape[1] == 2 * steps
    b0 = np.array(BRANCH[0], dtype=np.uint16)[None, :]
    b1 = np.array(BRANCH[1], dtype=np.uint16)[None, :]
    old = np.full((nblk, 64), METRIC_INIT, dtype=np.uint8)
    old[:, 0] = 0
    dec = np.zeros((steps, nblk, 64), dtype=np.uint8)
    for t in range(steps):
        s0 = full[:, 2 * t].astype(np.uint16)[:, None]
        s1 = full[:, 2 * t + 1].astype(np.uint16)[:, None]
        metric = ((((b0 ^ s0) + (b1 ^ s1) + 1) >> 1) >> 4).astype(np.uint8)
        mm = (15 - metric).astype(np.uint8)
        a = old[:, :32]
        b = old[:, 32:]
        m0 = a + metric                     # uint8: modulo 256
        m1 = b + mm
        m2 = a + mm
        m3 = b + metric
        d0 = (m0 - m1).view(np.int8) > 0
        d1 = (m2 - m3).view(np.int8) > 0
        new = np.empty((nblk, 64), dtype=np.uint8)
        new[:, 0::2] = np.where(d0, m1, m0)
        new[:, 1::2] = np.where(d1, m3, m2)
        dec[t, :, 0::2] = d0
        dec[t, :, 1::2] = d1
        old = new
    out = np.zeros((nblk, n), dtype=np.uint8)
    endstate = np.zeros(nblk, dtype=np.int64)
    rows = np.arange(nblk)
    for nb in range(8 * n - 1, -1, -1):
        k = dec[nb + K - 1, rows, endstate >> 2].astype(np.int64)
        endstate = (endstate >> 1) | (k << 7)
        out[:, nb >> 3] = endstate
    return out


def depuncture_batch(soft, n, r34):
    """numpy-Fassung von depuncture() für ein Feld [B, >= n_soft_used]."""
    import numpy as np
    soft = np.asarray(soft, dtype=np.uint8)
    steps = 8 * n + K - 1
    if not r34:
        return soft[:, :2 * steps]
    full = np.full((soft.shape[0], 2 * steps), ERASURE, dtype=np.uint8)
    k = 0
    for t in range(steps):
        p = t % 3
        for r in range(2):
            if PUNCT_34[r][p]:
                full[:, 2 * t + r] = soft[:, k]
                k += 1
    return full
