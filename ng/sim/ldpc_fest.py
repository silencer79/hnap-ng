#!/usr/bin/env python3
"""ldpc_fest.py – bitgenaues Festkommamodell des LDPC-Empfangswegs von HNAP-NG (5G-NR-LDPC, BG1/BG2).

Verbindliche Vorgabe für das RTL: der Decoder in ng/rtl/ muss Bit für Bit dasselbe liefern (Pufferinhalt, Zeilenmaske,
Softwertspeicher nach jedem Durchlauf, Nutzbits, Zahl der Durchläufe, Merker). Zugeschnitten auf den Entwurf
ng/fpga/ldpc_architektur.md §2 (kantenseriell, geschichtet, gestauchte Prüfknoten-Nachrichten, Abbruch im Lauf), aber
unabhängig von der Zahl paralleler Spuren: in einer Schicht sind die Zc Prüfknoten unabhängig (jede Variable gehört je
Schicht zu genau einem Prüfknoten), die Reihenfolge der Prüfknoten innerhalb einer Schicht ändert also nichts.

Aufrufe:
  python3 ldpc_fest.py --selbsttest       Prüfungen a–e (siehe selbsttest()), Ausgabe auf stdout
  python3 ldpc_fest.py --tabelle          Stufentabelle mit den festgelegten Parametern

------------------------------------------------------------------------------------------------ Festgelegte Parameter
Die Werte stehen in FEST (Klasse Param); gewählt durch ldpc_fest_messung.py, Begründung ergebnis/ldpc_fest.txt:
  W_K = 6 (KMAX = 31), W_L = 9 (LMAX = 255), W_R = 6 (RMAX = 63), N(x) = ⌊3x/4⌋, max_it = 20, NCB_MAX = 8192,
  S (für W_K = 6): QPSK 2^2,5 ≈ 5,657, 16QAM 4, 64QAM 4, 256QAM 4.
  W_K  Bits je Kanal-Softwert (mit Vorzeichen)           KMAX = 2^(W_K−1) − 1
  W_L  Bits je Softwert im Puffer und im Softwertspeicher LMAX = 2^(W_L−1) − 1   (L, Q, HARQ-Summe)
  W_R  Bits des Betrags einer Prüfknoten-Nachricht      RMAX = 2^W_R − 1       (R selbst: −RMAX … +RMAX)
  Normierung N(x) für x ≥ 0 (FEST: „3/4ab"):
                   „3/4ab"    N(x) = ⌊3x/4⌋          = (x + (x << 1)) >> 2        (abgerundet; festgelegt)
                   „3/4auf"   N(x) = x − ⌊x/4⌋       = x − (x >> 2)               (= ⌈3x/4⌉, Vorschlag des Entwurfs)
                   „13/16auf" N(x) = x − ⌊3x/16⌋     = x − ((x + (x << 1)) >> 4)  (= ⌈13x/16⌉)
                   „3/4rd"    N(x) = ⌊(3x + 2)/4⌋    = (x + (x << 1) + 2) >> 2    (gerundet)
                   Nur „3/4ab" ist Vorgabe für das RTL; die anderen dienen den Vergleichsmessungen.
  S je Modulation (Qm): Skala der Gleitkomma-Softwerte, angegeben für W_K = 6; für andere W_K gilt S·2^(W_K−6).
  max_it  höchstens so viele Durchläufe.   NCB_MAX  größte Länge des Ringpuffers (Speicher je ausstehendem Block).

------------------------------------------------------------------------------------------------ Rechenvorschrift
Bezeichnungen: sat_W(x) = min(max(x, −(2^(W−1) − 1)), 2^(W−1) − 1)   (symmetrisch; −2^(W−1) kommt nie vor)
               [B] = 1, wenn B wahr ist, sonst 0.   ⌊ ⌋ = Abrunden (bei x ≥ 0 gleich Rechtsschieben).
Kode je Stufe (stufen.groessen): k Nutzbits samt Prüfsumme, E gesendete Kodebits, Qm; BG, Zc wie nrldpc.NRLDPC
(TS 38.212 §5.3.2, §7.2.2); Kbf = 22 (BG1) bzw. 10 (BG2), K = Kbf·Zc, Füllbits k … K−1; M Zeilen, Nsp Spalten des
Basisgraphen (BG1 46/68, BG2 42/52); Kodebit c = 0 … Nsp·Zc − 1, Spalte ⌊c/Zc⌋.

(1) Eingang.  Softwert λ (Gleitkomma, qam.demoduliere, positiv = Bit 0) → q = sat_WK(rund(S·λ)),
    rund(x) = sgn(x)·⌊|x| + 1/2⌋.  Die Hardware bekommt q (W_K bit, Zweierkomplement) in der Reihenfolge des
    ratenangepassten Stroms e[0 … E−1]; der Bitverschachteler (TS 38.212 §5.4.2.2, f[i + j·Qm] = e[i·E/Qm + j]) wird
    stromauf über die Schreibadresse aufgelöst.

(2) Ratenrückgewinnung (TS 38.212 §5.4.2.1).  Nmutter = 66·Zc (BG1) bzw. 50·Zc (BG2); Ncb = min(Nmutter, NCB_MAX).
    Ringposition d = 0 … Ncb−1 gehört zum Kodebit c = d + 2·Zc (Spalten 0, 1 werden nie gesendet).
    Füllpositionen F = {d : k − 2·Zc ≤ d < K − 2·Zc}.  k0(rv) = ⌊f_rv·Ncb / Nmutter⌋·Zc mit
    f = (0, 17, 33, 56) für BG1, (0, 13, 25, 43) für BG2 (Tabelle 5.4.2.1-2).
    Positionsfolge der Sendung rv: p(i), i = 0 … E−1, ist das i-te Glied der Folge (k0 + t) mod Ncb, t = 0, 1, 2, …,
    in der alle d ∈ F übersprungen werden (Umlauf, falls E größer als der Ring ist).

(3) Zustand je ausstehendem Block (Pufferplatz): Puffer P[0 … Ncb−1] (W_L bit), Menge der empfangenen
    Redundanzversionen, Spaltenmaske „empfangen" über die Nsp Spalten.
    „Neue Daten": P[d] = 0 für alle d, Mengen leer.  Danach je Sendung für i = 0, 1, …, E−1 der Reihe nach:
        P[p(i)] = sat_WL(P[p(i)] + q[i])                  (bei Umlauf wird dieselbe Stelle mehrfach nacheinander addiert)
        Spalte ⌊(p(i) + 2·Zc)/Zc⌋ als empfangen markieren.
    Füllpositionen werden nie beschrieben und bleiben 0.

(4) Zeilenauswahl: Zeilenmaske Z = {0, 1, 2, 3} ∪ {r ≥ 4 : Spalte Kbf + r empfangen}  (Regel aus harq.py).
    Bit r der Maske = Zeile r.  Für rv0 allein ergibt das genau die Zeilen von nrldpc.NRLDPC.

(5) Softwertspeicher L vor dem ersten Durchlauf (n = Kodebit-Index):
        n < 2·Zc                → 0                         (punktierte Spalten 0, 1)
        k ≤ n < K               → +LMAX                     (Füllbit, bleibt im ganzen Lauf +LMAX)
        sonst d = n − 2·Zc:     → P[d], falls d < Ncb, sonst 0
    Alle Prüfknoten-Nachrichten R = 0.  Gespeichert/ausgegeben werden die Spalten 0 … Kbf + r_max
    (r_max = größte Zeile in Z), also (Kbf + r_max + 1)·Zc Werte.

(6) Ein Durchlauf: Schichten r ∈ Z in aufsteigender Reihenfolge; je Schicht jeder Prüfknoten j = 0 … Zc−1.
    Kanten t = 0 … d_r−1 des Prüfknotens in aufsteigender Basisspalte c_t mit Verschiebung s_t (mod Zc schon
    angewandt, kantenliste()); Variable v_t = c_t·Zc + (j + s_t) mod Zc; R_t = gespeicherte Nachricht der Kante.
        Q_t   = sat_WL(L[v_t] − R_t)
        a_t   = |Q_t|,   σ_t = [Q_t < 0]                      (Q = 0 zählt positiv)
        m1    = min_t a_t,   t* = kleinstes t mit a_t = m1,   m2 = min_{t ≠ t*} a_t   (bei doppeltem Minimum m2 = m1)
        π     = σ_0 ⊕ σ_1 ⊕ … ⊕ σ_{d−1}
        ρ1    = min(N(m1), RMAX),   ρ2 = min(N(m2), RMAX)
        R_t  ← (σ_t ⊕ π ? −1 : +1) · (t = t* ? ρ2 : ρ1)
        L[v_t] ← sat_WL(Q_t + R_t)      außer v_t ist Füllbit (Schreibsperre, L bleibt +LMAX)
    Die Schichten laufen streng nacheinander (keine Überlappung von Lesen der Schicht r+1 und Schreiben der Schicht r).
    Gestaucht speicherbar je Prüfknoten: (ρ1, ρ2, t*, σ_t ⊕ π je Kante) rekonstruiert R_t exakt.
    Hinweis RTL: |Q| darf vor der Minimumsuche auf T gesättigt werden, wenn N(T) ≥ RMAX (FEST: ⌊3x/4⌋, RMAX = 63
    → T = 84, 7 bit); ρ1, ρ2 ändern sich dadurch nicht.

(7) Hartentscheidung b(n) = [L[n] < 0]  (L = 0 → Bit 0).  Ausgabe: b(0 … k−1), Bit 0 = Bit 7 des ersten Bytes.

(8) Abbruch im Lauf (ldpc_architektur.md §2.6, ohne Zusatzdurchgang).  Ein Durchlauf ist „ruhig", wenn
        (a) für jeden Prüfknoten jeder Schicht  ⊕_t [L_neu[v_t] < 0] = 0      (Parität der neu geschriebenen Werte), und
        (b) für jede Kante  [L_neu[v_t] < 0] = [L_alt[v_t] < 0]               (L_alt = beim Lesen der Schicht)
    Dann hat sich im ganzen Durchlauf kein Vorzeichen geändert, jede Prüfgleichung wurde auf dem unveränderten
    Hartvektor ausgewertet ⇒ Syndrom über alle Zeilen in Z erfüllt (hinreichend, nie falsch).
    Ende nach dem ersten ruhigen Durchlauf: Durchläufe = seine Nummer, Merker = 1.  Sonst Ende nach max_it
    Durchläufen, Merker = 0 (Hartvektor dann eventuell trotzdem ein Kodewort; gültig ist erst die CRC).
    Typisch ein Durchlauf mehr als mit der idealen Syndromprüfung am Durchlaufende (gemessen, ldpc_fest.txt).

------------------------------------------------------------------------------------------------ Schnittstellen
  Param(wk, wl, wr, norm, max_it, ncb_max, skala6, skala_faktor); FEST = festgelegter Satz
  Kode(nr | (k, e, qm), ncb_max)   Tabellen, Positionsfolgen, Graph je Stufe
     .quantisiere(llr, par)                 Gleitkomma (B, E) → ganze Zahlen (1)
     .neuer_puffer(B, par)                  (B, Ncb) Nullen
     .addiere(puffer, q, rv, par)           (3), q in Reihenfolge e
     .maske_rv(rv), .maske(rvs)             Zeilenmaske (4) als bool (M,)
     .start(puffer, par)                    Softwertspeicher (5) als (B, Nsp·Zc)
     .dekodiere(L, maske, par, ...)         (6)–(8) → (Nutzbits (B, k), Durchläufe, Merker, Zusatz)
     .kodiere(bits) / .sende_e(cw, rv) / .sende_f(cw, rv)   Kodierer (über harq.HARQLDPC) und Sendebits
  Zustand(kode, par)                Pufferplatz für einen Block: .sendung(q, rv, neu) → Maske; .puffer
  kantenliste(bg, zc), stufe_info(nr), stufen_tabelle()   Tabellen für RTL und Vektoren (ldpc_vektoren.py)
"""
import os
import sys

import numpy as np

import harq
import nrldpc
import stufen
from nrldpc import BG_DIM

HIER = os.path.dirname(os.path.abspath(__file__))
BG_PFAD = {1: os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg1.csv"),
           2: os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg2.csv")}

K0_FAKTOR = {1: (0, 17, 33, 56), 2: (0, 13, 25, 43)}      # TS 38.212 Tabelle 5.4.2.1-2 (wie harq.py:24)
N_BASIS = {1: 66, 2: 50}                                   # Nmutter = 66·Zc bzw. 50·Zc (wie harq.py:25)
NCB_MAX = 8192                                             # festgelegt nach ldpc_fest_messung.py Teil C
NORMEN = ("3/4ab", "3/4auf", "13/16auf", "3/4rd")    # festgelegt: 3/4ab; die übrigen nur für Vergleichsmessungen


class Param:
    """Wortbreiten, Normierung, Skala, Durchläufe, Ringpuffergrenze."""

    def __init__(self, wk=6, wl=9, wr=6, norm="3/4ab", max_it=20, ncb_max=NCB_MAX, skala6=None, skala_faktor=1.0):
        assert norm in NORMEN
        assert 2 <= wk <= 30 and 2 <= wl <= 30 and 1 <= wr <= 29
        self.wk, self.wl, self.wr, self.norm, self.max_it, self.ncb_max = wk, wl, wr, norm, max_it, ncb_max
        self.skala6 = dict(SKALA6 if skala6 is None else skala6)
        self.skala_faktor = skala_faktor
        self.kmax = (1 << (wk - 1)) - 1
        self.lmax = (1 << (wl - 1)) - 1
        self.rmax = (1 << wr) - 1
        breit = wl > 15 or wr > 14
        self.typ = np.int32 if breit else np.int16                     # L, Q, Puffer
        self.rtyp = np.int32 if breit else (np.int8 if wr <= 7 else np.int16)

    def s(self, qm):
        """Skala S der Modulation qm für diese Wortbreite W_K"""
        return self.skala6[qm] * 2.0 ** (self.wk - 6) * self.skala_faktor

    def normiere(self, x):
        """N(x) für x ≥ 0 (ganzzahlig)"""
        if self.norm == "3/4ab":
            return (x + (x << 1)) >> 2                             # ⌊3x/4⌋ (festgelegt)
        if self.norm == "3/4auf":
            return x - (x >> 2)                                    # ⌈3x/4⌉
        if self.norm == "13/16auf":
            return x - ((x + (x << 1)) >> 4)                       # ⌈13x/16⌉
        return (x + (x << 1) + 2) >> 2                             # ⌊(3x + 2)/4⌋ (gerundet)

    def name(self):
        return "W%d/%d/%d %s" % (self.wk, self.wl, self.wr, self.norm)

    def __repr__(self):
        return ("Param(wk=%d, wl=%d, wr=%d, norm=%r, max_it=%d, ncb_max=%r, skala6=%r, skala_faktor=%r)"
                % (self.wk, self.wl, self.wr, self.norm, self.max_it, self.ncb_max, self.skala6, self.skala_faktor))


# Skala je Modulation für W_K = 6, auf dem Raster 2^(i/4) gewählt (ldpc_fest_messung.py Teil S mit 6/9/6 und ⌊3x/4⌋,
# ergebnis/ldpc_fest.txt, Protokoll ergebnis/ldpc_fest_teilS.log): QPSK 2^2,5 ≈ 5,66, 16QAM, 64QAM, 256QAM je 4
SKALA6 = {2: 2.0 ** 2.5, 4: 4.0, 6: 4.0, 8: 4.0}
# Festgelegt: W_K = 6, W_L = 9, W_R = 6, Normierung ⌊3x/4⌋, max_it = 20 (Begründung ergebnis/ldpc_fest.txt, Teile A–C:
# 6/8/5 hält 0,15 dB, aber mit RMAX = KMAX bleibt ein gesättigt falscher Kanalwert an einem Paritätsbit vom Grad 1 hängen
# – Syndrom nie erfüllt, kein Abbruch, Fehlerboden; 6/9/6 behebt das bei gleicher Blockspeicherzahl, 9 bit = BRAM-Breite.
# x − (x >> 2) dämpft kleine Beträge 1…3 gar nicht und verliert bei niedriger Rate/Wiederholung viel; ⌊3x/4⌋ nicht)
FEST = Param(wk=6, wl=9, wr=6, norm="3/4ab", max_it=20)


# ---------------------------------------------------------------------------------------------------- Tabellen
_T = None


def basisgraphen():
    global _T
    if _T is None:
        _T = {1: nrldpc.lade_sionna(BG_PFAD[1], 1), 2: nrldpc.lade_sionna(BG_PFAD[2], 2)}
    return _T


def bg_zc(k, e):
    """(BG, Zc, iLS) wie nrldpc.NRLDPC: BG nach TS 38.212 §7.2.2, kleinste Hubgröße mit Kb·Zc ≥ k"""
    bg = nrldpc.waehle_bg(k, k / e)
    if bg == 1:
        kb = 22
    else:
        kb = 10 if k > 640 else 9 if k > 560 else 8 if k > 192 else 6
    zc, ils = next((z, i) for z, i in nrldpc.hubgroessen() if kb * z >= k)
    return bg, zc, ils


def _ils(zc):
    return next(i for z, i in nrldpc.hubgroessen() if z == zc)


def kantenliste(bg, zc):
    """Liste über die M Zeilen des Basisgraphen; je Zeile [(Basisspalte, Verschiebung mod Zc), …] aufsteigend nach
    Spalte – genau die Kantenreihenfolge des Decoders (6) und des Kodierers."""
    P = basisgraphen()[bg][_ils(zc)]
    aus = []
    for r in range(P.shape[0]):
        cols = np.nonzero(P[r] >= 0)[0]
        aus.append([(int(c), int(P[r, c]) % zc) for c in cols])
    return aus


def stufe_info(nr, ncb_max=NCB_MAX):
    """Tabellenzeile der Stufe nr für das RTL (Zahlen, keine Arrays)."""
    qm, k, e = stufen.groessen(nr)
    kd = Kode(nr, ncb_max=ncb_max)
    return {"nr": nr, "name": stufen.STUFEN[nr][2], "qm": qm, "k": k, "k_bytes": k // 8, "e": e, "bg": kd.bg,
            "zc": kd.zc, "ils": kd.ils, "kbf": kd.kbf, "K": kd.K, "fuell": kd.K - k, "n_mutter": kd.n_mutter,
            "ncb": kd.ncb, "k0": list(kd.k0), "ring": kd.ring_laenge, "M": kd.M, "nsp": kd.nsp,
            "zeilen_rv0": int(kd.maske([0]).sum()), "kanten_rv0": int(sum(len(kd.kl[r]) for r in np.nonzero(kd.maske([0]))[0]))}


def stufen_tabelle(ncb_max=NCB_MAX):
    return [stufe_info(nr, ncb_max) for nr in range(len(stufen.STUFEN))]


def paare():
    """Alle (BG, Zc) der Stufentabelle, sortiert"""
    return sorted({(Kode(nr).bg, Kode(nr).zc) for nr in range(len(stufen.STUFEN))})


# ---------------------------------------------------------------------------------------------------- Kode je Stufe
def runde(x):
    """sgn(x)·⌊|x| + 1/2⌋ (symmetrisch, halbe Werte vom Nullpunkt weg)"""
    return np.sign(x) * np.floor(np.abs(x) + 0.5)


class Kode:
    def __init__(self, nr=None, k=None, e=None, qm=None, ncb_max=NCB_MAX):
        if nr is not None:
            qm, k, e = stufen.groessen(nr)
        self.nr, self.k, self.e, self.qm = nr, k, e, qm
        self.bg, self.zc, self.ils = bg_zc(k, e)
        zc = self.zc
        self.M, self.nsp, self.kbf = BG_DIM[self.bg]
        self.K = self.kbf * zc
        self.n_mutter = N_BASIS[self.bg] * zc
        self.ncb = int(min(self.n_mutter, ncb_max))
        self.k0 = [(f * self.ncb // self.n_mutter) * zc for f in K0_FAKTOR[self.bg]]
        fuell = np.zeros(self.ncb, dtype=bool)
        fuell[k - 2 * zc: self.K - 2 * zc] = True
        self.fuell_d = fuell
        self.ring_laenge = int(self.ncb - fuell.sum())
        self.pos = []                                          # je rv: Ringposition d je Strombit i
        for k0 in self.k0:
            ring = (k0 + np.arange(self.ncb)) % self.ncb
            ring = ring[~fuell[ring]]
            self.pos.append(ring[np.arange(e) % len(ring)].astype(np.intp))
        self.umlauf = e > self.ring_laenge
        self.spalten_rv = []
        for p in self.pos:
            s = np.zeros(self.nsp, dtype=bool)
            s[(p + 2 * zc) // zc] = True
            self.spalten_rv.append(s)
        # Bitverschachteler: Sendeposition t -> Stromposition perm[t]  (wie nrldpc.py:113-116)
        assert e % qm == 0
        j, i = np.meshgrid(np.arange(e // qm), np.arange(qm), indexing="ij")
        self.perm = (i * (e // qm) + j).reshape(-1).astype(np.intp)
        # Graph
        self.kl = kantenliste(self.bg, zc)
        i = np.arange(zc)
        fuell_n = np.zeros(self.nsp * zc, dtype=bool)
        fuell_n[k:self.K] = True
        self.ix, self.fm = [], []
        for r in range(self.M):
            cols = np.array([c for c, _ in self.kl[r]])
            sh = np.array([s for _, s in self.kl[r]])
            ix = (cols[:, None] * zc + (i[None, :] + sh[:, None]) % zc).astype(np.intp)   # (d, Zc): Kante t, Prüfknoten j
            self.ix.append(ix)
            f = fuell_n[ix]
            self.fm.append(f if f.any() else None)
        self._h = None

    # -------------------------------------------------------------- Sender (Kodierer über harq.HARQLDPC, alle Zeilen)
    def harq(self):
        if self._h is None:
            self._h = harq.HARQLDPC(basisgraphen(), self.k, self.e, self.qm)
            assert (self._h.bg, self._h.zc) == (self.bg, self.zc)
        return self._h

    def kodiere(self, bits):
        """bits (B, k) → Kodewort aller Spalten (B, Nsp·Zc), uint8"""
        return self.harq().kodiere(bits)

    def sende_e(self, cw, rv):
        """Kodewort → Sendebits der Redundanzversion rv im ratenangepassten Strom e (vor dem Bitverschachteler)"""
        return cw[:, 2 * self.zc + self.pos[rv]]

    def sende_f(self, cw, rv):
        """Kodewort → Sendebits in Sendereihenfolge f (nach dem Bitverschachteler)"""
        return self.sende_e(cw, rv)[:, self.perm]

    def entschachtle(self, llr_f):
        """Softwerte in Sendereihenfolge → Reihenfolge e"""
        aus = np.empty_like(llr_f)
        aus[:, self.perm] = llr_f
        return aus

    # -------------------------------------------------------------- Empfänger
    def quantisiere(self, llr_e, par):
        """(1): Gleitkomma-Softwerte (B, E) → ganze Zahlen W_K bit"""
        x = runde(par.s(self.qm) * np.asarray(llr_e, dtype=np.float64))
        return np.clip(x, -par.kmax, par.kmax).astype(par.typ)

    def neuer_puffer(self, B, par):
        return np.zeros((B, self.ncb), dtype=par.typ)

    def addiere(self, puffer, q, rv, par):
        """(3): q (B, E) in Reihenfolge e sättigend in den Puffer (B, Ncb); bei Umlauf abschnittsweise nacheinander"""
        p = self.pos[rv]
        lm = par.lmax
        for a in range(0, self.e, self.ring_laenge):
            s = slice(a, min(self.e, a + self.ring_laenge))
            ps = p[s]                                          # innerhalb eines Abschnitts verschieden
            puffer[:, ps] = np.clip(puffer[:, ps].astype(np.int64) + q[:, s], -lm, lm).astype(puffer.dtype)

    def maske_rv(self, rv):
        """Zeilen, deren Grad-1-Spalte die Sendung rv berührt (ohne 0–3)"""
        m = np.zeros(self.M, dtype=bool)
        m[4:] = self.spalten_rv[rv][self.kbf + 4: self.kbf + self.M]
        return m

    def maske(self, rvs):
        """(4): Zeilenmaske nach den Sendungen rvs"""
        m = np.zeros(self.M, dtype=bool)
        m[:4] = True
        for rv in rvs:
            m |= self.maske_rv(rv)
        return m

    def n_app(self, maske):
        """Zahl der Werte im Softwertspeicher (Spalten 0 … Kbf + r_max)"""
        return (self.kbf + int(np.nonzero(maske)[0].max()) + 1) * self.zc

    def start(self, puffer, par):
        """(5): Softwertspeicher vor dem ersten Durchlauf (B, Nsp·Zc)"""
        B = puffer.shape[0]
        zc = self.zc
        L = np.zeros((B, self.nsp * zc), dtype=par.typ)
        L[:, 2 * zc: 2 * zc + self.ncb] = puffer
        L[:, self.k: self.K] = par.lmax
        return L

    def syndrom_ok(self, hart, maske):
        """hart (B, Nsp·Zc) bool → je Block alle Prüfgleichungen der Zeilen in maske erfüllt"""
        ok = np.ones(hart.shape[0], dtype=bool)
        for r in np.nonzero(maske)[0]:
            ok &= ~np.logical_xor.reduce(hart[:, self.ix[r]], axis=1).any(axis=1)
        return ok

    def dekodiere(self, L, maske, par, ideal=False, schnapp=(), protokoll=False):
        """(6)–(8).  L (B, Nsp·Zc) Startinhalt (wird nicht verändert), maske bool (M,).
        Rückgabe (Nutzbits (B, k) uint8, Durchläufe (B,), Merker (B,) bool, Zusatz dict):
          ideal=True:   Zusatz["ideal_its"], ["ideal_ok"], ["ideal_bits"]: Ergebnis mit idealer Syndromprüfung am Ende
                        jedes Durchlaufs (erster Durchlauf mit erfülltem Syndrom), ["syndrom_end"]: Syndrom des
                        ausgegebenen Hartvektors erfüllt
          schnapp=(t, …): Zusatz["schnapp"][t] = Nutzbits, die mit max_it = t herausgekommen wären
          protokoll=True: Zusatz["app"] = Liste der Softwertspeicher (B, n_app) vor Durchlauf 1 und nach jedem Durchlauf
        """
        L = np.array(L, dtype=par.typ, copy=True)
        B = L.shape[0]
        k = self.k
        zeilen = [int(r) for r in np.nonzero(maske)[0]]
        lm, rm = par.lmax, par.rmax
        typ, rtyp = par.typ, par.rtyp
        gross = np.array(np.iinfo(typ).max, dtype=typ)
        R = [np.zeros((B,) + self.ix[r].shape, dtype=rtyp) for r in zeilen]
        jr = [np.arange(self.ix[r].shape[0])[None, :, None] for r in zeilen]
        aus = np.zeros((B, k), dtype=np.uint8)
        its = np.full(B, par.max_it, dtype=np.int32)
        merker = np.zeros(B, dtype=bool)
        aktiv = np.arange(B)
        zus = {}
        n_app = self.n_app(maske)
        if protokoll:
            zus["app"] = [L[:, :n_app].copy()]
        if ideal:
            ideal_its = np.zeros(B, dtype=np.int32)
            ideal_ok = np.zeros(B, dtype=bool)
            ideal_bits = np.zeros((B, k), dtype=np.uint8)
            syn_end = np.zeros(B, dtype=bool)
        sn = {t: np.zeros((B, k), dtype=np.uint8) for t in schnapp}
        sn_da = {t: np.zeros(B, dtype=bool) for t in schnapp}
        for it in range(1, par.max_it + 1):
            ruhig = np.ones(L.shape[0], dtype=bool)
            for n, r in enumerate(zeilen):
                ix = self.ix[r]
                X = L[:, ix]                                           # (b, d, Zc) L_alt
                Q = X - R[n]
                np.clip(Q, -lm, lm, out=Q)
                A = np.abs(Q)
                neg = Q < 0
                pi = np.logical_xor.reduce(neg, axis=1)                # (b, Zc)
                tst = A.argmin(axis=1)                                 # erstes Minimum in Kantenreihenfolge
                m1 = np.take_along_axis(A, tst[:, None, :], axis=1)[:, 0, :]
                eins = jr[n] == tst[:, None, :]
                np.putmask(A, eins, gross)
                m2 = A.min(axis=1)
                r1 = np.minimum(par.normiere(m1), rm)
                r2 = np.minimum(par.normiere(m2), rm)
                mag = np.where(eins, r2[:, None, :], r1[:, None, :])
                Rn = np.where(neg ^ pi[:, None, :], -mag, mag)
                R[n] = Rn.astype(rtyp)
                Ln = Q + Rn
                np.clip(Ln, -lm, lm, out=Ln)
                if self.fm[r] is not None:
                    Ln[:, self.fm[r]] = lm                             # Füllbit: Schreibsperre
                hn = Ln < 0
                ruhig &= ~(np.logical_xor.reduce(hn, axis=1).any(axis=1) | (hn != (X < 0)).any(axis=(1, 2)))
                L[:, ix] = Ln
            hart = L < 0
            if protokoll:
                zus["app"].append(L[:, :n_app].copy())
            if ideal:
                synok = self.syndrom_ok(hart, maske)
                neu = synok & (ideal_its[aktiv] == 0)
                if neu.any():
                    z = aktiv[neu]
                    ideal_its[z] = it
                    ideal_ok[z] = True
                    ideal_bits[z] = hart[neu][:, :k]
            for t in schnapp:
                if t == it:
                    sn[t][aktiv] = hart[:, :k]
                    sn_da[t][aktiv] = True
            fertig = ruhig | (it == par.max_it)
            if fertig.any():
                z = aktiv[fertig]
                aus[z] = hart[fertig][:, :k]
                its[z] = it
                merker[z] = ruhig[fertig]
                if ideal:
                    syn_end[z] = synok[fertig]
                    nie = z[ideal_its[z] == 0]
                    ideal_its[nie] = it
                    ideal_bits[nie] = aus[nie]
                bleibt = ~fertig
                if not bleibt.any():
                    break
                aktiv = aktiv[bleibt]
                L = L[bleibt]
                R = [x[bleibt] for x in R]
        for t in schnapp:
            sn[t][~sn_da[t]] = aus[~sn_da[t]]
        if schnapp:
            zus["schnapp"] = sn
        if ideal:
            zus.update(ideal_its=ideal_its, ideal_ok=ideal_ok, ideal_bits=ideal_bits, syndrom_end=syn_end)
        return aus, its, merker, zus


class Zustand:
    """Pufferplatz eines ausstehenden Blocks (3): Puffer, empfangene Redundanzversionen, Zeilenmaske."""

    def __init__(self, kode, par):
        self.kode, self.par = kode, par
        self.neu()

    def neu(self):
        self.puffer = self.kode.neuer_puffer(1, self.par)[0]
        self.rvs = []
        self.zmaske = self.kode.maske([])

    def sendung(self, q, rv, neu):
        """q (E,) ganze Zahlen in Reihenfolge e; neu = „neue Daten" → Puffer vorher leeren. Rückgabe Zeilenmaske."""
        if neu:
            self.neu()
        p = self.puffer[None, :]
        self.kode.addiere(p, np.asarray(q)[None, :], rv, self.par)
        self.puffer = p[0]
        self.rvs.append(rv)
        self.zmaske = self.zmaske | self.kode.maske([rv])
        return self.zmaske

    def dekodiere(self, **kw):
        L = self.kode.start(self.puffer[None, :], self.par)
        return self.kode.dekodiere(L, self.zmaske, self.par, **kw)


def bits_zu_bytes(bits):
    """(…, k) Bits → (…, k/8) Bytes, Bit 0 = Bit 7 des ersten Bytes"""
    return np.packbits(np.asarray(bits, dtype=np.uint8), axis=-1, bitorder="big")


def bytes_zu_bits(b, k):
    return np.unpackbits(np.asarray(b, dtype=np.uint8), axis=-1, bitorder="big")[..., :k]


# ---------------------------------------------------------------------------------------------------- Selbstprüfung
def _ring_wortlich(kd, rv):
    """Positionsfolge wörtlich als Schleife nach TS 38.212 §5.4.2.1 (unabhängig von Kode.pos)"""
    aus, t = [], 0
    while len(aus) < kd.e:
        d = (kd.k0[rv] + t) % kd.ncb
        if not (kd.k - 2 * kd.zc <= d < kd.K - 2 * kd.zc):
            aus.append(d)
        t += 1
    return np.array(aus)


def _referenz_dekoder(kd, L, maske, par):
    """Wörtliche Schleifenfassung von (6)–(8) für einen Block (langsam, unabhängig vom Stapelcode)."""
    L = [int(x) for x in L]
    zc, lm, rm = kd.zc, par.lmax, par.rmax
    fuell = set(range(kd.k, kd.K))
    zeilen = [r for r in range(kd.M) if maske[r]]
    R = {(r, j): [0] * len(kd.kl[r]) for r in zeilen for j in range(zc)}
    for it in range(1, par.max_it + 1):
        ruhig = True
        for r in zeilen:
            for j in range(zc):
                v = [c * zc + (j + s) % zc for c, s in kd.kl[r]]
                alt = [L[x] for x in v]
                Q = [max(-lm, min(lm, a - b)) for a, b in zip(alt, R[(r, j)])]
                a = [abs(x) for x in Q]
                m1 = min(a)
                ts = a.index(m1)
                m2 = min(a[:ts] + a[ts + 1:])
                pi = sum(x < 0 for x in Q) & 1
                r1, r2 = min(int(par.normiere(np.int64(m1))), rm), min(int(par.normiere(np.int64(m2))), rm)
                Rn = []
                for t, x in enumerate(Q):
                    m = r2 if t == ts else r1
                    Rn.append(-m if ((x < 0) ^ pi) else m)
                R[(r, j)] = Rn
                par_neu = 0
                for t, x in enumerate(v):
                    ln = max(-lm, min(lm, Q[t] + Rn[t]))
                    if x in fuell:
                        ln = lm
                    if (ln < 0) != (alt[t] < 0):
                        ruhig = False
                    par_neu ^= ln < 0
                    L[x] = ln
                if par_neu:
                    ruhig = False
        if ruhig or it == par.max_it:
            return np.array([int(x < 0) for x in L[:kd.k]], dtype=np.uint8), it, ruhig, np.array(L)


def selbsttest():
    from qam import QAM
    befunde = 0
    rng = np.random.default_rng(20261126)

    def melde(ok, text):
        nonlocal befunde
        befunde += not ok
        print("   %s %s" % ("ok    " if ok else "FEHLER", text))

    print("a) Tabellen, Positionsfolgen und Zeilen gegen nrldpc.NRLDPC / harq.HARQLDPC (Ncb = Nmutter), alle 15 Stufen")
    for nr in range(len(stufen.STUFEN)):
        qm, k, e = stufen.groessen(nr)
        kd = Kode(nr, ncb_max=10 ** 9)
        c = nrldpc.NRLDPC(basisgraphen(), k, e, qm)
        h = kd.harq()
        gleich_bg = (c.bg, c.zc, c.k) == (kd.bg, kd.zc, kd.K)
        gleich_pos = all(np.array_equal(2 * kd.zc + kd.pos[rv], h.sel_rv[rv]) for rv in range(4))
        gleich_k0 = list(h.k0) == kd.k0 and h.ncb == kd.ncb
        wort = all(np.array_equal(_ring_wortlich(kd, rv), kd.pos[rv]) for rv in range(4))
        z0 = list(np.nonzero(kd.maske([0]))[0]) == list(range(c.n_zeilen))
        zh = all(list(np.nonzero(kd.maske(rvs))[0]) == h.zeilen(rvs) for rvs in ([0], [0, 2], [0, 2, 3], [0, 2, 3, 1], [3], [1, 3]))
        perm = np.array_equal(kd.perm, c.perm)
        kl = all([(int(a), int(b)) for a, b in zip(*h.schichten[r])] == [(cc, s) for cc, s in kd.kl[r]] for r in range(kd.M))
        melde(gleich_bg and gleich_pos and gleich_k0 and wort and z0 and zh and perm and kl,
              "Stufe %2d BG%d Zc %3d: BG/Zc/K %s, k0/Ncb %s, Positionen rv0–3 = harq %s, = Norm-Schleife %s, "
              "rv0-Zeilen = NRLDPC (%d) %s, Zeilen = harq.zeilen %s, Verschachteler %s, Kantenliste %s"
              % (nr, kd.bg, kd.zc, gleich_bg, gleich_k0, gleich_pos, wort, c.n_zeilen, z0, zh, perm, kl))
    kd = Kode(14, ncb_max=8192)
    wort = all(np.array_equal(_ring_wortlich(kd, rv), kd.pos[rv]) for rv in range(4))
    melde(wort, "Stufe 14 mit Ncb = 8192: k0 %s, Positionen = Norm-Schleife %s" % (kd.k0, wort))

    print("b) rauschfrei fehlerfrei, alle 15 Stufen, festgelegter Satz %s (rv0; dazu rv0+2+3+1)" % FEST.name())
    for nr in range(len(stufen.STUFEN)):
        kd = Kode(nr)
        q = QAM(kd.qm)
        bits = rng.integers(0, 2, (8, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        syn = bool(kd.syndrom_ok(cw.astype(bool), np.ones(kd.M, dtype=bool)).all())
        puf = kd.neuer_puffer(8, FEST)
        erg = []
        rvs = []
        for rv in (0, 2, 3, 1):
            llr = kd.entschachtle(q.demoduliere(q.moduliere(kd.sende_f(cw, rv)), 0.01))
            kd.addiere(puf, kd.quantisiere(llr, FEST), rv, FEST)
            rvs.append(rv)
            dec, its, ok, _ = kd.dekodiere(kd.start(puf, FEST), kd.maske(rvs), FEST)
            erg.append((bool((dec == bits).all() and ok.all()), int(its.max())))
        melde(syn and all(x for x, _ in erg), "Stufe %2d: Kodewort-Syndrom aller %d Zeilen %s; nach 1/2/3/4 Sendungen "
              "fehlerfrei mit Merker (höchste Durchlaufzahl) %s" % (nr, kd.M, syn, erg))

    print("c) Stapelcode gegen wörtliche Schleifenfassung (je Block, nahe der Schwelle, mit Zusatzredundanz)")
    for nr, es, rvs, par in ((0, -2.0, (0,), FEST), (4, 3.5, (0, 2), FEST), (10, 15.4, (0,), Param(norm="13/16auf")),
                             (14, 22.2, (0,), Param(wk=5, wl=7, wr=4, norm="3/4auf")), (12, 17.5, (0, 3), FEST),
                             (7, 10.3, (0,), Param(wk=6, wl=8, wr=5, norm="3/4rd"))):
        kd = Kode(nr)
        q = QAM(kd.qm)
        n0 = 10 ** (-es / 10)
        B = 3
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        puf = kd.neuer_puffer(B, par)
        for rv in rvs:
            y = q.moduliere(kd.sende_f(cw, rv))
            y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
            kd.addiere(puf, kd.quantisiere(kd.entschachtle(q.demoduliere(y, n0)), par), rv, par)
        m = kd.maske(rvs)
        L0 = kd.start(puf, par)
        par_k = Param(par.wk, par.wl, par.wr, par.norm, max_it=8)
        dec, its, ok, _ = kd.dekodiere(L0, m, par_k)
        gleich = True
        for b in range(B):
            d2, i2, o2, L2 = _referenz_dekoder(kd, L0[b], m, par_k)
            d3, i3, o3, z3 = kd.dekodiere(L0[b:b + 1], m, par_k, protokoll=True)
            gleich &= bool((d2 == dec[b]).all() and i2 == its[b] and o2 == ok[b])
            gleich &= bool((d3[0] == dec[b]).all() and i3[0] == its[b] and o3[0] == ok[b])
            gleich &= len(z3["app"]) == i2 + 1 and bool(np.array_equal(L2[:kd.n_app(m)], z3["app"][-1][0]))
        melde(gleich, "Stufe %2d %5.1f dB rv %s %s: %d Blöcke, Nutzbits/Durchläufe/Merker/Softwertspeicher gleich %s "
              "(Durchläufe %s, Merker %s)" % (nr, es, rvs, par_k.name(), B, gleich, its.tolist(), ok.tolist()))

    print("d) sehr breite Worte, großes S: Entscheidungen gegen den Gleitkomma-Decoder harq.HARQLDPC.dekodiere_puffer")
    # S = 2^-4 · 2^(24−6) = 2^14 je Modulation: Kanal bis ±512, L bis ±32768, R bis ±16384 (in Softwert-Einheiten)
    breit = Param(wk=24, wl=30, wr=28, norm="3/4ab", skala6={2: 2.0 ** -4, 4: 2.0 ** -4, 6: 2.0 ** -4, 8: 2.0 ** -4})
    for nr, es, rvs in ((0, -1.4, (0,)), (2, 1.7, (0,)), (7, 10.4, (0,)), (10, 15.5, (0,)), (14, 22.4, (0,)),
                        (10, 8.6, (0, 2))):
        kd = Kode(nr, ncb_max=10 ** 9)
        h = kd.harq()
        q = QAM(kd.qm)
        n0 = 10 ** (-es / 10)
        B = 400
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        puf = kd.neuer_puffer(B, breit)
        pf = h.neuer_puffer(B)
        for rv in rvs:
            y = q.moduliere(kd.sende_f(cw, rv))
            y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
            llr = q.demoduliere(y, n0)
            h.addiere(pf, llr, rv)
            kd.addiere(puf, kd.quantisiere(kd.entschachtle(llr), breit), rv, breit)
        m = kd.maske(rvs)
        d1, i1, g1 = h.dekodiere_puffer(pf, h.zeilen(list(rvs)), alpha=0.75, gross=1e7)
        d2, i2, g2, zus = kd.dekodiere(kd.start(puf, breit), m, breit, ideal=True)
        db = zus["ideal_bits"]
        f1 = (d1 != bits).any(axis=1)
        f2 = (db != bits).any(axis=1)
        f3 = (d2 != bits).any(axis=1)
        gl = (d1 == db).all(axis=1)
        erfolg_gleich = (f1 == f2).mean()
        beide_gut_gleich = bool(gl[~f1 & ~f2].all())
        beide = g1 & zus["ideal_ok"]
        di = (zus["ideal_its"] - i1)[beide]
        # Kriterium: Erfolg/Misserfolg gleich in ≥ 98 % der Blöcke, gleiche Blockfehlerzahl (±10 %, mindestens ±2),
        # Nutzbits gleich, wo beide richtig dekodieren. Abweichende Fehlermuster in Blöcken, an denen beide scheitern,
        # und Durchlaufzahlen ±1…2 sind numerische Empfindlichkeit nahe der Schwelle (gleich mit W_L = 30, symmetrisch)
        melde(erfolg_gleich >= 0.98 and beide_gut_gleich and abs(int(f1.sum()) - int(f2.sum())) <= max(2, 0.1 * f1.sum()),
              "Stufe %2d %5.1f dB rv %s: %d Blöcke, Erfolg gleich %.1f %%, Nutzbits gleich in %d (übrige: in beiden "
              "fehlerhaft %d), Blockfehler Gleitkomma %d / Festkomma ideal %d / im Lauf %d; Durchläufe (ideal) gleich "
              "%.1f %%, Abweichung Mittel %+.3f" % (nr, es, rvs, B, 100 * erfolg_gleich, int(gl.sum()), int((~gl & f1 & f2).sum()),
                                                  int(f1.sum()), int(f2.sum()), int(f3.sum()), 100 * (di == 0).mean(),
                                                  float(di.mean())))

    print("e) Abbruch im Lauf: Merker 1 ⇒ Syndrom erfüllt (festgelegter Satz, nahe der Schwelle)")
    for nr, es in ((2, 1.5), (14, 22.3)):
        kd = Kode(nr)
        q = QAM(kd.qm)
        n0 = 10 ** (-es / 10)
        B = 400
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        y = q.moduliere(kd.sende_f(cw, 0))
        y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
        qq = kd.quantisiere(kd.entschachtle(q.demoduliere(y, n0)), FEST)
        puf = kd.neuer_puffer(B, FEST)
        kd.addiere(puf, qq, 0, FEST)
        dec, its, ok, zus = kd.dekodiere(kd.start(puf, FEST), kd.maske([0]), FEST, ideal=True)
        falsch = int((ok & ~zus["syndrom_end"]).sum())
        mehr = (its - zus["ideal_its"])[ok & zus["ideal_ok"]]
        melde(falsch == 0, "Stufe %2d %5.1f dB: %d Blöcke, Merker 1 bei %d, davon Syndrom verletzt %d; Mehrdurchläufe "
              "gegen ideale Prüfung min %d / Mittel %.2f / max %d"
              % (nr, es, B, int(ok.sum()), falsch, int(mehr.min()), float(mehr.mean()), int(mehr.max())))
    print("Befunde: %d" % befunde)
    return befunde


def main():
    if "--selbsttest" in sys.argv:
        sys.exit(1 if selbsttest() else 0)
    if "--tabelle" in sys.argv:
        print(repr(FEST))
        print("Nr Stufe        Qm    k    E BG  Zc    K Füll Nmutter   Ncb  k0(rv0..3)              Ring Zeilen(rv0) Kanten(rv0)")
        for s in stufen_tabelle():
            print("%2d %-11s %2d %4d %4d  %d %3d %4d %4d  %6d %5d  %-22s %5d   %2d  %4d"
                  % (s["nr"], s["name"], s["qm"], s["k"], s["e"], s["bg"], s["zc"], s["K"], s["fuell"], s["n_mutter"],
                     s["ncb"], s["k0"], s["ring"], s["zeilen_rv0"], s["kanten_rv0"]))
        return
    print(__doc__)


if __name__ == "__main__":
    main()
