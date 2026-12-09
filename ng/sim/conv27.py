"""conv27.py - der Faltungskode von HNAP v1.0.0: K = 7, Polynome 0x6d / 0x4f (libfec V27), 6 Nullbits am Ende,
Rate 1/2 oder punktiert 3/4 mit dem Muster von liquid (V27P34: Zweig A 1 1 0, Zweig B 1 0 1).

Decoder: Viterbi mit Gleitkomma-Metrik ueber den ganzen Block (ideal; die Referenz rechnet mit 4-bit-Zweigmetriken und
ist damit etwas schlechter). Alles stapelweise ueber B Bloecke. LLR positiv = Bit 0.
"""
import numpy as np

POLY_A, POLY_B = 0x6D, 0x4F
_PAR = np.array([bin(x).count("1") & 1 for x in range(128)], dtype=np.uint8)
_NS = np.arange(64)
_PREV = np.stack([(_NS >> 1), (_NS >> 1) | 32], axis=1)                    # (64, 2) Vorgaenger fuer x = 0, 1
_SR = ((_PREV << 1) | (_NS[:, None] & 1)) & 0x7F
_SA = (1.0 - 2.0 * _PAR[_SR & POLY_A]).astype(np.float32)                 # (64, 2) Vorzeichen Zweig A
_SB = (1.0 - 2.0 * _PAR[_SR & POLY_B]).astype(np.float32)


def maske(schritte, punktiert):
    """Welche der 2*schritte Kodebits gesendet werden (bool, Reihenfolge A0 B0 A1 B1 ...)."""
    m = np.ones((schritte, 2), dtype=bool)
    if punktiert:
        t = np.arange(schritte) % 3
        m[:, 0] = np.array([1, 1, 0], dtype=bool)[t]
        m[:, 1] = np.array([1, 0, 1], dtype=bool)[t]
    return m.reshape(-1)


def laenge(k, punktiert):
    return int(maske(k + 6, punktiert).sum())


def kodiere(bits, punktiert):
    """bits (B, K) -> gesendete Kodebits (B, laenge)"""
    B, K = bits.shape
    schritte = K + 6
    ein = np.concatenate([bits.astype(np.int64), np.zeros((B, 6), dtype=np.int64)], axis=1)
    aus = np.empty((B, schritte, 2), dtype=np.uint8)
    sr = np.zeros(B, dtype=np.int64)
    for t in range(schritte):
        sr = ((sr << 1) | ein[:, t]) & 0x7F
        aus[:, t, 0] = _PAR[sr & POLY_A]
        aus[:, t, 1] = _PAR[sr & POLY_B]
    return aus.reshape(B, -1)[:, maske(schritte, punktiert)]


def dekodiere(llr, k, punktiert):
    """llr (B, laenge) -> Datenbits (B, K)"""
    B = llr.shape[0]
    schritte = k + 6
    voll = np.zeros((B, 2 * schritte), dtype=np.float32)
    voll[:, maske(schritte, punktiert)] = llr
    voll = voll.reshape(B, schritte, 2)
    pm = np.full((B, 64), -1e9, dtype=np.float32)
    pm[:, 0] = 0.0
    ents = np.empty((schritte, B, 64), dtype=bool)
    for t in range(schritte):
        la = voll[:, t, 0][:, None]
        lb = voll[:, t, 1][:, None]
        c0 = pm[:, _PREV[:, 0]] + _SA[:, 0] * la + _SB[:, 0] * lb
        c1 = pm[:, _PREV[:, 1]] + _SA[:, 1] * la + _SB[:, 1] * lb
        e = c1 > c0
        ents[t] = e
        pm = np.where(e, c1, c0)
    zust = np.zeros(B, dtype=np.int64)                                     # Ende im Zustand 0
    bits = np.empty((B, schritte), dtype=np.uint8)
    idx = np.arange(B)
    for t in range(schritte - 1, -1, -1):
        bits[:, t] = zust & 1
        x = ents[t, idx, zust]
        zust = (zust >> 1) | (x.astype(np.int64) << 5)
    return bits[:, :k]
