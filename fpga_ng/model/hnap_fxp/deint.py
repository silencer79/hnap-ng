"""
deint.py - Golden-Model des Soft-Deinterleavers (AP-M2).

Der Interleaver der Referenz (L/src/fec/src/interleaver.c) ist eine feste Bitpermutation je Blocklänge
n (Bytes): vier Tauschdurchgänge (ganze Bytes, dann Maske 0x0f, 0x55, 0x33), jeder für sich selbstinvers
(D04 §6.6). Dieses Modul enthält ZWEI voneinander unabhängige Rechenwege:

  deinterleave_ref(soft, n)   Zeile-für-Zeile-Nachbildung von interleaver_decode_soft (:174-185) mit
                              permute_soft (:222-250) und permute_mask_soft (:287-321).
  forward_table(n) / deinterleave(soft, n)
                              der Weg der PL (ARCH §1.3 Nr. 1, §6.6): EIN ROM mit der Vorwärtstabelle
                              tab (Sender: out[tab[i]] = in[i]); der Empfänger LIEST für Codebit i das
                              Softbit an Adresse tab[i]:      dec[i] = soft[tab[i]].
                              Die Tabelle wird hier aus interleaver_encode (:123-134) hergeleitet und in
                              der Testbench gegen rtl/rom/ilv_tab.hex und REF/vectors/tables geprüft.

Normativ für die RTL (hnap_viterbi27 liest softbuf[tab[i]]) ist deinterleave().
"""
import math

DEPTH = 4                       # interleaver_create: depth = 4 (interleaver.c:79-94)
MASKS = (None, 0x0F, 0x55, 0x33)  # Durchgang 1 ganze Bytes, 2..4 maskiert
N_ADD = (0, 2, 4, 8)            # N, N+2, N+4, N+8


def dims(n):
    """M, N wie interleaver_create: M = 1 + floor(sqrt(n)), N = n / M, N++ solange n >= M*N."""
    m = 1 + int(math.isqrt(n))
    nn = n // m
    while n >= m * nn:
        nn += 1
    return m, nn


def _pairs(n, m_dim, n_dim):
    """Indexfolge (i, j) eines Durchgangs: getauscht wird Byte 2*j+1 mit Byte 2*i (interleaver.c:192-219)."""
    out = []
    m = 0
    nn = n // 3
    n2 = n // 2
    for i in range(n2):
        while True:
            j = m * n_dim + nn
            m += 1
            if m == m_dim:
                nn = (nn + 1) % n_dim
                m = 0
            if j < n2:
                break
        out.append((i, j))
    return out


def _permute(x, n, m_dim, n_dim, mask):
    """Ein Durchgang auf einem Feld mit 8 Einträgen je Byte (Bit bzw. Softbit, MSB-first)."""
    for i, j in _pairs(n, m_dim, n_dim):
        a = 8 * (2 * j + 1)
        b = 8 * (2 * i)
        for k in range(8):
            if mask is None or (mask >> (7 - k)) & 1:
                x[a + k], x[b + k] = x[b + k], x[a + k]


def interleave_ref(bits, n):
    """interleaver_encode auf Bitebene (Durchgänge 1..4)."""
    assert len(bits) == 8 * n
    x = list(bits)
    m_dim, n_dim = dims(n)
    for p in range(DEPTH):
        _permute(x, n, m_dim, n_dim + N_ADD[p], MASKS[p])
    return x


def deinterleave_ref(soft, n):
    """interleaver_decode_soft: dieselben Durchgänge in umgekehrter Reihenfolge."""
    assert len(soft) == 8 * n
    x = list(soft)
    m_dim, n_dim = dims(n)
    for p in reversed(range(DEPTH)):
        _permute(x, n, m_dim, n_dim + N_ADD[p], MASKS[p])
    return x


_TAB = {}


def forward_table(n):
    """Vorwärtstabelle tab[i] = Ausgangs-Bitindex des Eingangsbits i (8*n Einträge)."""
    t = _TAB.get(n)
    if t is None:
        out = interleave_ref(list(range(8 * n)), n)        # out[p] = Index des Eingangsbits an Platz p
        t = [0] * (8 * n)
        for p, i in enumerate(out):
            t[i] = p
        _TAB[n] = t
    return t


def deinterleave(soft, n):
    """Weg der PL: dec[i] = soft[tab[i]]."""
    assert len(soft) == 8 * n
    tab = forward_table(n)
    return [soft[tab[i]] for i in range(8 * n)]
