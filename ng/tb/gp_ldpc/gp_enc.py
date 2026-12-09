#!/usr/bin/env python3
"""gp_enc.py – Gegenprüfung des Kodierer-RTL ng/rtl/ng_ldpc_enc.v (mit ng_ldpc_rom.v) gegen eigene Rechnung.

Sollwerte unabhängig vom Autorenmodell:
  E1  eigener Kodierer: Basisgraph nur über nrldpc.lade_sionna gelesen (Vorgabe), Hubgröße und iLS selbst nach
      TS 38.212 §5.2.2/Tab. 5.3.2-1, Kernparität durch eigene GF(2)-Elimination (Python-Ganzzahlen als Bitzeilen),
      Erweiterungsparität Zeile für Zeile; danach Syndrom H·x = 0 über ALLE M Zeilen geprüft (damit ist x das eine
      Kodewort zu den Nutzbits, gleich wie es gerechnet wurde).
  E2  wörtliche Ratenanpassung §5.4.2.1 (Schleife über j mit NULL-Prüfung, Ncb = min(N, 8192) als Projektwert,
      k0 nach Tab. 5.4.2.1-2) und Bitverschachteler §5.4.2.2 als Doppelschleife.
  E3  rv0 zusätzlich gegen nrldpc.NRLDPC.kodiere/sende.
  E4  zum Abgleich auch gegen ldpc_fest.Kode.sende_f (Bezug der Autoren).
Läufe: voll (ohne Lücken, direkt hintereinander), luecken (Eingangslücken, Gegendruck, Pausen, Resets mitten im
Auftrag, zufällige Anfangswerte), gegendruck (out_ready nur etwa 1/4 der Takte). Takte je Stufe aus dem Lauf voll.
Aufruf (in der Slice):  python3 ng/tb/gp_ldpc/gp_enc.py   -> log/gp_enc.txt
"""
import os
import sys

import numpy as np

import gp_gemein as G
import nrldpc
import stufen

NCB_MAX = 8192
A_LS = [2, 3, 5, 7, 9, 11, 13, 15]
BGD = {1: (46, 68, 22), 2: (42, 52, 10)}      # Zeilen, Spalten, Kb (TS 38.212 §5.3.2)


def tabellen():
    p = os.path.join(G.NG, "ext", "sionna_bg")
    return {1: nrldpc.lade_sionna(os.path.join(p, "5G_bg1.csv"), 1), 2: nrldpc.lade_sionna(os.path.join(p, "5G_bg2.csv"), 2)}


def zc_ils(bg, k):
    """§5.2.2: Kb, kleinstes Zc der Tab. 5.3.2-1 mit Kb·Zc >= K'"""
    if bg == 1:
        kb = 22
    else:
        kb = 10 if k > 640 else 9 if k > 560 else 8 if k > 192 else 6
    best = None
    for ils, a in enumerate(A_LS):
        z = a
        while z <= 384:
            if kb * z >= k and (best is None or z < best[0]):
                best = (z, ils)
            z *= 2
    return best


def bg_waehlen(k, e):
    """wie die Stufentabelle der Autoren (TS 38.212 §7.2.2 mit k samt Prüfsumme und R = k/E)"""
    r = k / e
    return 2 if (k <= 292 or (k <= 3824 and r <= 0.67) or r <= 0.25) else 1


class Kode:
    def __init__(self, T, nr):
        self.qm, self.k, self.e = stufen.groessen(nr)
        self.bg = bg_waehlen(self.k, self.e)
        self.zc, self.ils = zc_ils(self.bg, self.k)
        self.M, self.N, self.kbf = BGD[self.bg]
        self.K = self.kbf * self.zc
        P = T[self.bg][self.ils]
        self.kanten = [[(c, int(P[r, c]) % self.zc) for c in range(self.N) if P[r, c] >= 0] for r in range(self.M)]
        self.nmutter = (66 if self.bg == 1 else 50) * self.zc
        self.ncb = min(self.nmutter, NCB_MAX)
        f = (0, 17, 33, 56) if self.bg == 1 else (0, 13, 25, 43)
        nb = 66 if self.bg == 1 else 50
        self.k0 = [(fi * self.ncb // (nb * self.zc)) * self.zc for fi in f]

    def kodiere(self, bits):
        zc, kbf = self.zc, self.kbf
        x = np.zeros((self.N, zc), dtype=np.uint8)
        s = np.zeros(self.K, dtype=np.uint8)
        s[:self.k] = bits
        x[:kbf] = s.reshape(kbf, zc)
        # Kern: 4·Zc Gleichungen A·p = b, Unbekannte p0..p3 (Spalten kbf..kbf+3)
        n = 4 * zc
        b = np.zeros(n, dtype=np.uint8)
        for r in range(4):
            for c, sh in self.kanten[r]:
                if c < kbf:
                    b[r * zc:(r + 1) * zc] ^= np.roll(x[c], -sh)     # Prüfknoten j sieht x_c[(j + s) mod Zc]
        bz = int("".join(str(v) for v in b[::-1]), 2)                # Bit i = b[i]
        inv = self.kern_inverse()
        p = np.array([(row & bz).bit_count() & 1 for row in inv], dtype=np.uint8)
        x[kbf:kbf + 4] = p.reshape(4, zc)
        for r in range(4, self.M):
            acc = np.zeros(zc, dtype=np.uint8)
            for c, sh in self.kanten[r]:
                if c == kbf + r:
                    assert sh == 0
                else:
                    acc ^= np.roll(x[c], -sh)
            x[kbf + r] = acc
        x = x.reshape(-1)
        assert self.syndrom(x), "eigener Kodierer: Syndrom verletzt"
        return x

    def kern_inverse(self):
        """eigene GF(2)-Elimination; Zeile als Python-Ganzzahl: Bits 0..n-1 Koeffizienten, Bits n..2n-1 Einheitsmatrix.
        Rückgabe: Zeilen der Inversen als Ganzzahl (Bit j = Koeffizient von b_j)"""
        if getattr(self, "_inv", None) is not None:
            return self._inv
        zc, kbf = self.zc, self.kbf
        n = 4 * zc
        zeilen = []
        for r in range(4):
            for j in range(zc):
                z = 1 << (n + r * zc + j)
                for c, sh in self.kanten[r]:
                    if kbf <= c < kbf + 4:
                        z ^= 1 << ((c - kbf) * zc + (j + sh) % zc)
                zeilen.append(z)
        for col in range(n):
            piv = next(i for i in range(col, n) if (zeilen[i] >> col) & 1)
            zeilen[col], zeilen[piv] = zeilen[piv], zeilen[col]
            pz = zeilen[col]
            for i in range(n):
                if i != col and (zeilen[i] >> col) & 1:
                    zeilen[i] ^= pz
        self._inv = [z >> n for z in zeilen]
        return self._inv

    def syndrom(self, x):
        zc = self.zc
        X = x.reshape(self.N, zc)
        for r in range(self.M):
            acc = np.zeros(zc, dtype=np.uint8)
            for c, sh in self.kanten[r]:
                acc ^= np.roll(X[c], -sh)
            if acc.any():
                return False
        return True

    def ratenanpassung(self, x, rv):
        """§5.4.2.1 wörtlich: d_i = c_(i+2Zc), Füllbits c_k ... c_(K-1) = NULL; e_k = d_((k0+j) mod Ncb)"""
        zc = self.zc
        d = [None if self.k <= i + 2 * zc < self.K else int(x[i + 2 * zc]) for i in range(self.ncb)]
        e = []
        j = 0
        while len(e) < self.e:
            w = d[(self.k0[rv] + j) % self.ncb]
            if w is not None:
                e.append(w)
            j += 1
        return e

    def verschachtle(self, e):
        """§5.4.2.2 wörtlich: f_(i + j·Qm) = e_(i·E/Qm + j)"""
        E, qm = self.e, self.qm
        f = [0] * E
        for j in range(E // qm):
            for i in range(qm):
                f[i + j * qm] = e[i * (E // qm) + j]
        return f


def jobs_bauen(T, seed):
    rng = np.random.default_rng(seed)
    jobs = []                                   # (Stufe, rv, Nutzbits oder None, Resetpunkt)
    for nr in range(15):
        k = stufen.groessen(nr)[1]
        lasten = [np.zeros(k, np.uint8), np.ones(k, np.uint8)]
        e1 = np.zeros(k, np.uint8); e1[0] = 1
        e2 = np.zeros(k, np.uint8); e2[k - 1] = 1
        lasten += [e1, e2] + [rng.integers(0, 2, k, dtype=np.uint8) for _ in range(3)]
        for b in lasten:
            for rv in (0, 1, 2, 3):
                jobs.append((nr, rv, b, 0))
    rng.shuffle(jobs)
    jobs = [tuple(j) for j in jobs]
    # leerer Stufenplatz 15 und Resets mitten im Auftrag (danach ein normaler Auftrag)
    aus = []
    for i, j in enumerate(jobs):
        aus.append(j)
        if i % 40 == 7:
            aus.append((15, 0, None, 0))
        if i % 25 == 11:
            nr = int(rng.integers(0, 15))
            k = stufen.groessen(nr)[1]
            aus.append((nr, int(rng.integers(0, 4)), rng.integers(0, 2, k, dtype=np.uint8), int(rng.integers(1, 3500))))
    return aus


def schreibe(jobs, ordner):
    os.makedirs(ordner, exist_ok=True)
    off = 0
    with open(os.path.join(ordner, "jobs.txt"), "w") as fj, open(os.path.join(ordner, "bytes.hex"), "w") as fb:
        for nr, rv, b, rd in jobs:
            if b is None:
                fj.write("%d %d 0 %d 0\n" % (nr, rv, off))
                continue
            by = np.packbits(b, bitorder="big")
            fj.write("%d %d %d %d %d\n" % (nr, rv, len(by), off, rd))
            for v in by:
                fb.write("%02X\n" % v)
            off += len(by)
        fb.write("00\n")


def lies_aus(datei):
    erg = []
    for z in open(datei):
        t = z.split()
        if not t or t[0] != "J":
            continue
        nr, st, rv = int(t[1]), int(t[2]), int(t[3])
        if t[4] == "ERR":
            erg.append((nr, st, rv, "ERR", None, int(t[5])))
        elif t[-1] == "RST":
            erg.append((nr, st, rv, "RST", None, None))
        else:
            erg.append((nr, st, rv, "OK", t[4], int(t[6])))
    return erg


def main():
    import ldpc_fest as lf
    T = tabellen()
    os.makedirs(G.LOG, exist_ok=True)
    ordner = os.path.join(G.BUILD, "enc")
    protokoll = []

    def p(s):
        print(s, flush=True)
        protokoll.append(s)

    befunde = 0
    kodes = {nr: Kode(T, nr) for nr in range(15)}
    # Tabellenvergleich eigene Rechnung gegen Stufentabelle der Autoren
    for nr in range(15):
        kd, lk = kodes[nr], lf.Kode(nr)
        gleich = (kd.bg, kd.zc, kd.K, kd.ncb, kd.k0) == (lk.bg, lk.zc, lk.K, lk.ncb, lk.k0)
        befunde += not gleich
        p("Stufe %2d: BG %d Zc %3d iLS %d K %4d Ncb %5d k0 %s  gleich ldpc_fest: %s"
          % (nr, kd.bg, kd.zc, kd.ils, kd.K, kd.ncb, kd.k0, gleich))
    jobs = jobs_bauen(T, 4711)
    schreibe(jobs, ordner)
    # Sollwerte
    soll, soll_nr, soll_lf = {}, {}, {}
    cache = {}
    for i, (nr, rv, b, rd) in enumerate(jobs):
        if b is None or rd:
            continue
        kd = kodes[nr]
        key = (nr, b.tobytes())
        if key not in cache:
            cache[key] = kd.kodiere(b)
        x = cache[key]
        soll[i] = "".join(str(v) for v in kd.verschachtle(kd.ratenanpassung(x, rv)))
        if rv == 0:
            c = nrldpc.NRLDPC(T, kd.k, kd.e, kd.qm)
            soll_nr[i] = "".join(str(int(v)) for v in c.sende(c.kodiere(b[None, :]))[0])
        lk = lf.Kode(nr)
        soll_lf[i] = "".join(str(int(v)) for v in lk.sende_f(lk.kodiere(b[None, :]), rv)[0])
    abw_lf = sum(soll[i] != soll_lf[i] for i in soll)
    abw_nr = sum(soll[i] != soll_nr[i] for i in soll_nr)
    p("Sollwerte: %d Aufträge mit Bits, eigener Kodierer (Syndrom aller Zeilen erfüllt) + wörtliche Ratenanpassung; "
      "Abweichungen gegen ldpc_fest.Kode.sende_f: %d, rv0 gegen nrldpc.NRLDPC: %d von %d"
      % (len(soll), abw_lf, abw_nr, len(soll_nr)))
    befunde += abw_lf + abw_nr
    rc, exe, sek = G.baue(os.path.join(G.HIER, "tb_gp_enc.v"), G.ENC_QUELLEN, os.path.join(ordner, "obj"), "tb_gp_enc",
                          ('KANTEN_DATEI="%s"' % G.KANTEN, 'TABELLE_DATEI="%s"' % G.TABELLE),
                          os.path.join(G.LOG, "gp_enc_bau.log"))
    p("Verilator-Bau rc=%d (%.0f s)" % (rc, sek))
    if rc:
        sys.exit(1)
    takte = {}
    for name, args in (("voll", ["+seed=1"]),
                       ("luecken", ["+gap=2", "+bp=5", "+jgap=1", "+seed=77", "+verilator+rand+reset+2",
                                    "+verilator+seed+123"]),
                       ("gegendruck", ["+gap=6", "+bp=12", "+seed=5"])):
        aus = os.path.join(ordner, "aus_%s.txt" % name)
        sumd = os.path.join(ordner, "sum_%s.txt" % name)
        rc, txt, sek = G.lauf([exe, "+jobs=" + os.path.join(ordner, "jobs.txt"), "+bytes=" + os.path.join(ordner, "bytes.hex"),
                               "+njobs=%d" % len(jobs), "+aus=" + aus, "+sum=" + sumd] + args, timeout=900)
        summe = open(sumd).read().strip() if os.path.exists(sumd) else "keine Summe"
        erg = lies_aus(aus) if os.path.exists(aus) else []
        fehl = 0
        nok = nerr = nrst = 0
        for nr_j, st, rv, art, bits, t in erg:
            nr0, rv0, b, rd = jobs[nr_j]
            if art == "ERR":
                nerr += 1
                fehl += (nr0 != 15)
            elif art == "RST":
                nrst += 1
                fehl += (rd == 0)
            else:
                nok += 1
                if nr0 == 15 or nr_j not in soll or bits != soll[nr_j]:
                    fehl += 1
                    if fehl <= 5:
                        p("   ABWEICHUNG Auftrag %d Stufe %d rv %d" % (nr_j, nr0, rv0))
                if name == "voll" and rd == 0:
                    takte.setdefault(nr0, set()).add(t)
        erwartet_ok = sum(1 for j in jobs if j[2] is not None and j[3] == 0)
        erwartet_err = sum(1 for j in jobs if j[2] is None)
        erwartet_rst = sum(1 for j in jobs if j[3] > 0)
        ok = (rc == 0 and fehl == 0 and nok == erwartet_ok and nerr == erwartet_err and nrst == erwartet_rst
              and "protokoll=0" in summe)
        befunde += not ok
        p("Lauf %-10s %s: %d/%d Aufträge bitgleich, ERR %d/%d, abgebrochen %d/%d, Fehler %d, %s (%.0f s)"
          % (name, "OK" if ok else "FEHLER", nok - fehl if fehl <= nok else 0, erwartet_ok, nerr, erwartet_err, nrst,
             erwartet_rst, fehl, summe, sek))
    for nr in sorted(takte):
        p("Takte Stufe %2d (voll, alle rv und Nutzlasten): %s = %.1f %% von 53125"
          % (nr, sorted(takte[nr]), 100.0 * max(takte[nr]) / 53125))
    p("Befunde: %d" % befunde)
    with open(os.path.join(G.LOG, "gp_enc.txt"), "w") as f:
        f.write("\n".join(protokoll) + "\n")
    G.aufraeumen(ordner)
    sys.exit(1 if befunde else 0)


if __name__ == "__main__":
    main()
