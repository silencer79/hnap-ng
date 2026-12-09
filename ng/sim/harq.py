"""harq.py – Wiederholung mit Zusatzredundanz (HARQ, Incremental Redundancy) für den 5G-LDPC-Kode im HNAP-Schlitz.

Sender: Kodierer über alle Zeilen des Basisgraphen (von nrldpc.NRLDPC abgeleitet), Ratenanpassung nach
3GPP TS 38.212 §5.4.2.1 für die Redundanzversionen 0–3: Ringpuffer = Kodebits ab Spalte 2, Länge Ncb = 66·Zc (BG1)
bzw. 50·Zc (BG2) ohne Begrenzung, Startpunkt k0 nach Tabelle 5.4.2.1-2, Füllbits werden übersprungen, E Bits mit
Umlauf; danach der Bitverschachteler §5.4.2.2 (wie nrldpc.NRLDPC.perm).

Empfänger: die Softwerte aller bisherigen Sendungen werden im Kodebit-Puffer (alle Spalten des Basisgraphen)
aufaddiert, dann wird dekodiert. Decoder = geschichtetes normiertes Min-Sum, wertgleich zu nrldpc.NRLDPC.dekodiere
(20 Iterationen, alpha 0,8, Abbruch je Block bei erfülltem Syndrom; die Min-Sum-Schritte sind umgestellt, liefern aber
dieselben Zahlen – für rv0 bitgleich geprüft, siehe harq_messung.py --selbsttest). Benutzt werden die
Zeilen 0–3 und jede Erweiterungszeile r >= 4, deren Paritätsspalte Kbf + r (Grad 1, nur in Zeile r) mindestens ein
empfangenes Bit hat. Eine Zeile, deren Grad-1-Spalte ganz fehlt (Softwert 0), schickt allen anderen Knoten nur
Nullnachrichten; sie wegzulassen ändert die Dekodierung nicht, spart Rechenzeit und hält die Syndromprüfung frei
von Zeilen ohne Aussage. Für rv0 allein ergibt das genau die Zeilen von nrldpc.NRLDPC.

LLR positiv = Bit 0.
"""
import numpy as np

import nrldpc
from nrldpc import BG_DIM

K0_FAKTOR = {1: (0, 17, 33, 56), 2: (0, 13, 25, 43)}      # TS 38.212 Tabelle 5.4.2.1-2
N_BASIS = {1: 66, 2: 50}                                   # N = 66*Zc bzw. 50*Zc


class HARQLDPC(nrldpc.NRLDPC):
    def __init__(self, tabellen, k, e, qm=None, bg=None):
        super().__init__(tabellen, k, e, qm, bg)            # Basisgraph, Zc, Füllbits, rv0-Auswahl, perm
        M, N, kbf = BG_DIM[self.bg]
        zc = self.zc
        P = self.P
        for r in range(4, M):                               # Erweiterungsspalten: Grad 1, Verschiebung 0
            assert P[r, kbf + r] == 0 and int((P[:, kbf + r] >= 0).sum()) == 1
        # Kodierer und Decoder über den ganzen Basisgraphen
        self.n_zeilen, self.n_spalten = M, N
        self.schichten = []
        for r in range(M):
            cols = np.nonzero(P[r] >= 0)[0]
            self.schichten.append((cols, P[r, cols]))
        i = np.arange(zc)
        # Sammelindex je Zeile: X[:, j, i] = L[:, cols[j]*zc + (i + s_j) % zc]  (= np.roll(L[:, cols[j], :], -s_j))
        self._idx = [(cols[:, None] * zc + (i[None, :] + sh[:, None]) % zc).astype(np.intp) for cols, sh in self.schichten]
        # Ringpuffer und Redundanzversionen
        self.ncb = N_BASIS[self.bg] * zc
        assert self.ncb == (N - 2) * zc
        self.k0 = [(f * self.ncb // (N_BASIS[self.bg] * zc)) * zc for f in K0_FAKTOR[self.bg]]
        fuell = np.zeros(self.ncb, dtype=bool)
        fuell[self.k_nutz - 2 * zc: self.k - 2 * zc] = True    # d_k = c_(k+2Zc); Füllbits c_K' … c_(K-1)
        self.ring_laenge = int(self.ncb - fuell.sum())
        self.sel_rv = []
        for k0 in self.k0:
            ring = (k0 + np.arange(self.ncb)) % self.ncb
            ring = ring[~fuell[ring]]
            self.sel_rv.append((2 * zc + ring[np.arange(e) % len(ring)]).astype(np.intp))
        assert (self.sel_rv[0] == self.sel).all(), "rv0 weicht von nrldpc.NRLDPC ab"
        self.rv_wiederholt = e > self.ring_laenge             # E größer als der Ringpuffer: Bits doppelt in einer Sendung

    # ------------------------------------------------------------------ Sender
    def sende_rv(self, kodewort, rv):
        """Kodewort (B, n_spalten*zc) -> gesendete Bits (B, e) der Redundanzversion rv, bitverschachtelt"""
        e = kodewort[:, self.sel_rv[rv]]
        if self.perm is not None:
            e = e[:, self.perm]
        return e

    # ------------------------------------------------------------------ Empfänger
    def entschachtle(self, llr):
        """LLR (B, e) in Sendereihenfolge -> Reihenfolge des ratenangepassten Stroms"""
        if self.perm is None:
            return llr
        tmp = np.empty_like(llr)
        tmp[:, self.perm] = llr
        return tmp

    def neuer_puffer(self, B):
        return np.zeros((B, self.n_spalten * self.zc), dtype=np.float32)

    def addiere(self, puffer, llr, rv):
        """Softwerte einer Sendung (B, e, Sendereihenfolge) in den Kodebit-Puffer (B, n_spalten*zc) aufaddieren"""
        llr = self.entschachtle(llr)
        sel = self.sel_rv[rv]
        if self.rv_wiederholt:
            np.add.at(puffer.T, sel, llr.T)
        else:
            puffer[:, sel] += llr

    def zeilen(self, rvs):
        """Zeilen des Basisgraphen, die nach den Sendungen rvs etwas beitragen (0-3 immer, r >= 4 nur mit Empfang)"""
        empf = np.zeros(self.n_spalten * self.zc, dtype=bool)
        for rv in rvs:
            empf[self.sel_rv[rv]] = True
        zc, kbf = self.zc, self.kbf
        return [r for r in range(self.n_zeilen) if r < 4 or empf[(kbf + r) * zc:(kbf + r + 1) * zc].any()]

    def syndrom_ok_zeilen(self, hart, zeilen):
        """hart (B, n_spalten*zc) bool -> je Block: alle Prüfgleichungen der gegebenen Zeilen erfüllt"""
        ok = np.ones(hart.shape[0], dtype=bool)
        for r in zeilen:
            s = hart[:, self._idx[r]].sum(axis=1, dtype=np.uint8) & 1
            ok &= ~s.any(axis=1)
        return ok

    def dekodiere_puffer(self, puffer, zeilen, max_it=20, alpha=0.8, gross=200.0):
        """puffer (B, n_spalten*zc) aufaddierte Softwerte, zeilen = benutzte Zeilen ->
        (Datenbits (B, k_nutz), Iterationen je Block, Syndrom erfüllt je Block)"""
        B = puffer.shape[0]
        L = np.array(puffer, dtype=np.float32, copy=True)
        L[:, self.k_nutz: self.k] = gross
        idxs = [self._idx[r] for r in zeilen]
        R = [np.zeros((B,) + ix.shape, dtype=np.float32) for ix in idxs]
        aus = np.zeros((B, self.k_nutz), dtype=np.uint8)
        its = np.full(B, max_it, dtype=np.int32)
        gut = np.zeros(B, dtype=bool)
        aktiv = np.arange(B)
        a32 = np.float32(alpha)
        for it in range(1, max_it + 1):
            for r, ix in enumerate(idxs):
                X = L[:, ix]
                X -= R[r]
                Ab = np.abs(X)
                neg = X < 0
                par = np.logical_xor.reduce(neg, axis=1, keepdims=True)      # Vorzeichenprodukt der Zeile
                m1 = Ab.min(axis=1, keepdims=True)
                ist = Ab == m1
                m2 = np.where(ist, np.float32(np.inf), Ab).min(axis=1, keepdims=True)
                m2 = np.where(ist.sum(axis=1, keepdims=True) > 1, m1, m2)   # doppeltes Minimum: zweites = erstes
                betrag = np.where(ist, m2, m1) * a32
                Rn = np.where(neg ^ par, -betrag, betrag)                    # = alpha * ges * vz * betrag in nrldpc
                R[r] = Rn
                X += Rn
                np.clip(X, -4 * gross, 4 * gross, out=X)
                L[:, ix] = X
            hart = L < 0
            ok = self.syndrom_ok_zeilen(hart, zeilen)
            fertig = ok | (it == max_it)
            if fertig.any():
                ziel = aktiv[fertig]
                aus[ziel] = hart[fertig][:, : self.k_nutz]
                its[ziel] = it
                gut[ziel] = ok[fertig]
                bleibt = ~fertig
                if not bleibt.any():
                    break
                aktiv = aktiv[bleibt]
                L = L[bleibt]
                R = [x[bleibt] for x in R]
        return aus, its, gut
