"""nrldpc.py - LDPC-Kode von 5G NR (3GPP TS 38.212 §5.3.2, Basisgraphen 1 und 2) fuer den Prüfstand.

Tabellen: zwei offene Quellen, die gegeneinander geprueft werden (lade_sionna, lade_srsran).
Kodierer: systematisch; die vier Kern-Paritaetsbloecke ueber eine einmal berechnete GF(2)-Inverse, die uebrigen direkt.
Ratenanpassung: Ringpuffer ab Spalte 2 (Redundanzversion 0), Fuellbits werden nicht gesendet.
Decoder: geschichtetes normiertes Min-Sum, stapelweise ueber B Bloecke, Abbruch je Block bei erfuelltem Syndrom.
LLR positiv = Bit 0.
"""
import csv
import re

import numpy as np

BG_DIM = {1: (46, 68, 22), 2: (42, 52, 10)}          # Zeilen, Spalten, Informationsspalten
_A = [2, 3, 5, 7, 9, 11, 13, 15]


def hubgroessen():
    aus = []
    for i, a in enumerate(_A):
        z = a
        while z <= 384:
            aus.append((z, i))
            z *= 2
    return sorted(aus)


def lade_sionna(pfad, bg):
    M, N, _ = BG_DIM[bg]
    T = -np.ones((8, M, N), dtype=np.int32)
    with open(pfad, newline="") as f:
        zeilen = list(csv.reader(f, delimiter=";"))
    r = -1
    for z in zeilen[2:]:
        if len(z) < 10 or z[1].strip() == "":
            continue
        if z[0].strip() != "":
            r = int(z[0])
        c = int(z[1])
        for s in range(8):
            T[s, r, c] = int(z[2 + s])
    return T


def lade_srsran(pfad, bg):
    M, N, _ = BG_DIM[bg]
    text = open(pfad, encoding="utf-8", errors="replace").read()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    a = text.index("BG%d_matrices" % bg)
    a = text.index("=", a)
    e = text.index("};", a)
    tok = re.findall(r"NO_CNCT|\d+", text[a:e])
    assert len(tok) == 8 * M * N, (len(tok), 8 * M * N)
    T = np.array([-1 if t == "NO_CNCT" else int(t) for t in tok], dtype=np.int32).reshape(8, M, N)
    return T


def waehle_bg(k, rate):
    """Basisgraph nach TS 38.212 §7.2.2 (mit der Nutzlast samt Pruefsumme als Groesse)."""
    if k <= 292 or (k <= 3824 and rate <= 0.67) or rate <= 0.25:
        return 2
    return 1


def _gf2_inverse(A):
    n = A.shape[0]
    M = np.concatenate([A.astype(np.uint8), np.eye(n, dtype=np.uint8)], axis=1)
    for c in range(n):
        p = c + int(np.argmax(M[c:, c]))
        if M[p, c] == 0:
            raise ValueError("Kernmatrix singulaer")
        if p != c:
            M[[c, p]] = M[[p, c]]
        z = np.nonzero(M[:, c])[0]
        z = z[z != c]
        M[z] ^= M[c]
    return M[:, n:]


class NRLDPC:
    def __init__(self, tabellen, k, e, qm=None, bg=None):
        """tabellen {1: T1, 2: T2}; k Nutzlastbits (samt Pruefsumme); e gesendete Kodebits; qm fuer den Bitverschachteler."""
        self.k_nutz, self.e = k, e
        self.bg = bg or waehle_bg(k, k / e)
        M, N, kbf = BG_DIM[self.bg]
        if self.bg == 1:
            kb = 22
        else:
            kb = 10 if k > 640 else 9 if k > 560 else 8 if k > 192 else 6
        self.zc, ils = next((z, i) for z, i in hubgroessen() if kb * z >= k)
        zc = self.zc
        self.kbf = kbf
        self.k = kbf * zc                                   # systematischer Teil samt Fuellbits
        P = tabellen[self.bg][ils].copy()
        P[P >= 0] %= zc
        puffer = np.array([p for p in range(2 * zc, N * zc) if not (k <= p < self.k)])
        self.sel = puffer[np.arange(e) % len(puffer)]       # Kodebit-Index je gesendetem Bit
        self.wiederholt = e > len(puffer)
        cmax = int(self.sel.max()) // zc
        self.n_zeilen = max(4, cmax - kbf + 1)
        self.n_spalten = kbf + self.n_zeilen
        self.schichten = []
        for r in range(self.n_zeilen):
            cols = np.nonzero(P[r] >= 0)[0]
            assert cols.max() < self.n_spalten
            self.schichten.append((cols, P[r, cols]))
            if r >= 4:
                assert P[r, kbf + r] == 0
        self.P = P
        self._inv = None
        self.perm = None
        if qm:                                              # f[i + j*qm] = e[i*(E/qm) + j] (TS 38.212 §5.4.2.2)
            assert e % qm == 0
            j, i = np.meshgrid(np.arange(e // qm), np.arange(qm), indexing="ij")
            self.perm = (i * (e // qm) + j).reshape(-1)     # Sendeposition -> Position im ratenangepassten Strom

    # ------------------------------------------------------------------ Kodierer
    def _kern_inverse(self):
        if self._inv is None:
            zc, kbf = self.zc, self.kbf
            A = np.zeros((4 * zc, 4 * zc), dtype=np.uint8)
            i = np.arange(zc)
            for r in range(4):
                for c in range(4):
                    s = self.P[r, kbf + c]
                    if s >= 0:
                        A[r * zc + i, c * zc + (i + s) % zc] ^= 1
            self._inv = _gf2_inverse(A)
        return self._inv

    def kodiere(self, bits):
        """bits (B, k_nutz) -> Kodewort der benutzten Spalten (B, n_spalten*zc), uint8"""
        B = bits.shape[0]
        zc, kbf = self.zc, self.kbf
        x = np.zeros((B, self.n_spalten, zc), dtype=np.uint8)
        s = np.zeros((B, self.k), dtype=np.uint8)
        s[:, : self.k_nutz] = bits
        x[:, :kbf, :] = s.reshape(B, kbf, zc)
        lam = np.zeros((B, 4, zc), dtype=np.uint8)
        for r in range(4):
            cols, sh = self.schichten[r]
            for c, v in zip(cols, sh):
                if c < kbf:
                    lam[:, r, :] ^= np.roll(x[:, c, :], -int(v), axis=1)
        inv = self._kern_inverse().astype(np.int64)
        p = (lam.reshape(B, -1).astype(np.int64) @ inv.T) & 1
        x[:, kbf : kbf + 4, :] = p.reshape(B, 4, zc).astype(np.uint8)
        for r in range(4, self.n_zeilen):
            cols, sh = self.schichten[r]
            acc = np.zeros((B, zc), dtype=np.uint8)
            for c, v in zip(cols, sh):
                if c != kbf + r:
                    acc ^= np.roll(x[:, c, :], -int(v), axis=1)
            x[:, kbf + r, :] = acc
        return x.reshape(B, -1)

    def syndrom_ok(self, hart):
        """hart (B, n_spalten, zc) bool/uint8 -> je Block: alle Pruefgleichungen erfuellt"""
        B = hart.shape[0]
        ok = np.ones(B, dtype=bool)
        for cols, sh in self.schichten:
            acc = np.zeros((B, self.zc), dtype=np.uint8)
            for c, v in zip(cols, sh):
                acc ^= np.roll(hart[:, c, :], -int(v), axis=1)
            ok &= ~acc.any(axis=1)
        return ok

    def sende(self, kodewort):
        """Ratenanpassung und Bitverschachtelung: Kodewort (B, n) -> gesendete Bits (B, e)"""
        e = kodewort[:, self.sel]
        if self.perm is not None:
            e = e[:, self.perm]
        return e

    # ------------------------------------------------------------------ Decoder
    def dekodiere(self, llr, max_it=20, alpha=0.8, gross=200.0):
        """llr (B, e) in Sendereihenfolge -> (Datenbits (B, k_nutz), Iterationen je Block, Syndrom erfuellt je Block)"""
        B = llr.shape[0]
        zc = self.zc
        if self.perm is not None:
            tmp = np.empty_like(llr)
            tmp[:, self.perm] = llr
            llr = tmp
        L = np.zeros((B, self.n_spalten * zc), dtype=np.float32)
        if self.wiederholt:
            np.add.at(L.T, self.sel, llr.T)
        else:
            L[:, self.sel] = llr
        L[:, self.k_nutz : self.k] = gross
        L = L.reshape(B, self.n_spalten, zc)
        R = [np.zeros((B, len(c), zc), dtype=np.float32) for c, _ in self.schichten]
        aus = np.zeros((B, self.k_nutz), dtype=np.uint8)
        its = np.full(B, max_it, dtype=np.int32)
        gut = np.zeros(B, dtype=bool)
        aktiv = np.arange(B)
        for it in range(1, max_it + 1):
            for r, (cols, sh) in enumerate(self.schichten):
                d = len(cols)
                X = np.empty((L.shape[0], d, zc), dtype=np.float32)
                for j in range(d):
                    X[:, j, :] = np.roll(L[:, cols[j], :], -int(sh[j]), axis=1)
                X -= R[r]
                Ab = np.abs(X)
                neg = X < 0
                vz = np.where(neg, np.float32(-1), np.float32(1))
                ges = np.where(neg.sum(axis=1, keepdims=True) & 1, np.float32(-1), np.float32(1))
                idx = np.argmin(Ab, axis=1)[:, None, :]
                m1 = np.take_along_axis(Ab, idx, axis=1)
                np.put_along_axis(Ab, idx, np.inf, axis=1)
                m2 = Ab.min(axis=1, keepdims=True)
                betrag = np.where(np.arange(d)[None, :, None] == idx, m2, m1)
                Rn = (alpha * ges * vz * betrag).astype(np.float32)
                R[r] = Rn
                X += Rn
                np.clip(X, -4 * gross, 4 * gross, out=X)
                for j in range(d):
                    L[:, cols[j], :] = np.roll(X[:, j, :], int(sh[j]), axis=1)
            hart = (L < 0).astype(np.uint8)
            ok = self.syndrom_ok(hart)
            letzte = it == max_it
            fertig = ok | letzte
            if fertig.any():
                ziel = aktiv[fertig]
                aus[ziel] = hart[fertig].reshape(int(fertig.sum()), -1)[:, : self.k_nutz]
                its[ziel] = it
                gut[ziel] = ok[fertig]
                bleibt = ~fertig
                if not bleibt.any():
                    break
                aktiv = aktiv[bleibt]
                L = L[bleibt]
                R = [x[bleibt] for x in R]
        return aus, its, gut
