"""qam.py - Gray-QAM (QPSK ... 256QAM) mit Max-Log-Softwerten, Bitzuordnung wie 3GPP TS 38.211 §5.1.

Bit i eines Symbols: gerade Positionen auf der I-Achse, ungerade auf der Q-Achse; innerhalb der Achse ist das erste Bit
das Vorzeichen (am zuverlaessigsten). Mittlere Symbolenergie 1. LLR positiv = Bit 0.
"""
import numpy as np


def _pam_tabelle(m):
    """Pegel aller 2^m Bitmuster einer Achse (Bit 0 = MSB des Musters) und Normierung auf mittlere Energie 1/2."""
    n = 1 << m
    pegel = np.zeros(n)
    for muster in range(n):
        b = [(muster >> (m - 1 - k)) & 1 for k in range(m)]
        x = 1.0
        for k in range(m - 1, 0, -1):
            x = (1 << (m - k)) - (1 - 2 * b[k]) * x
        pegel[muster] = (1 - 2 * b[0]) * x
    M = 1 << (2 * m)
    return pegel * np.sqrt(3.0 / (2.0 * (M - 1)))


class QAM:
    def __init__(self, qm):
        assert qm in (2, 4, 6, 8)
        self.qm = qm
        self.m = qm // 2
        self.pegel = _pam_tabelle(self.m)
        n = 1 << self.m
        self.bit = np.array([[(p >> (self.m - 1 - k)) & 1 for p in range(n)] for k in range(self.m)], dtype=bool)

    def moduliere(self, bits):
        """bits (..., n*qm) -> komplexe Symbole (..., n)"""
        b = bits.reshape(bits.shape[:-1] + (-1, self.qm)).astype(np.int64)
        wi = np.zeros(b.shape[:-1], dtype=np.int64)
        wq = np.zeros(b.shape[:-1], dtype=np.int64)
        for k in range(self.m):
            wi = (wi << 1) | b[..., 2 * k]
            wq = (wq << 1) | b[..., 2 * k + 1]
        return self.pegel[wi] + 1j * self.pegel[wq]

    def _achse(self, y, n0):
        d2 = (y[..., None] - self.pegel) ** 2                     # (..., 2^m)
        out = np.empty(y.shape + (self.m,), dtype=np.float32)
        for k in range(self.m):
            d1 = np.min(np.where(self.bit[k], d2, np.inf), axis=-1)
            d0 = np.min(np.where(self.bit[k], np.inf, d2), axis=-1)
            out[..., k] = (d1 - d0) / n0
        return out

    def demoduliere(self, y, n0):
        """y (..., n) komplex, n0 = Rauschleistung je komplexem Symbol -> LLR (..., n*qm)"""
        li = self._achse(y.real, n0)
        lq = self._achse(y.imag, n0)
        out = np.empty(y.shape + (self.qm,), dtype=np.float32)
        out[..., 0::2] = li
        out[..., 1::2] = lq
        return out.reshape(y.shape[:-1] + (-1,))
