"""Deterministische Kennzahlen fuer den LDPC-Architekturentwurf (keine Simulation)."""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import sys
import numpy as np
sys.path.insert(0, HNAP_ROOT + "/ng/sim")
import nrldpc
from stufenleiter import RASTER, ZELLEN

T = {1: nrldpc.lade_sionna(HNAP_ROOT + "/ng/ext/sionna_bg/5G_bg1.csv", 1),
     2: nrldpc.lade_sionna(HNAP_ROOT + "/ng/ext/sionna_bg/5G_bg2.csv", 2)}
for bg in (1, 2):
    nz = [(T[bg][s] >= 0).sum() for s in range(8)]
    deg = (T[bg][0] >= 0).sum(axis=1)
    print("BG%d Kanten je Satz %s, Zeilengrade min %d max %d, max Verschiebung %d" % (bg, nz, deg.min(), deg.max(), T[bg].max()))

BUDGET = 15 * 68 * 390.625          # 15 Symbole bei 100 MHz (26 562,5 Takte je Symbol)
PIPE = 8                            # angenommene Pipelinetiefe je Schicht ausser d (Schaetzung)
K0 = {1: (0, 17, 33, 56), 2: (0, 13, 25, 43)}   # TS 38.212 Tab. 5.4.2.1-2, N_cb = N (ohne LBRM)

def zyklen(c, zeilen, P, it=20):
    lay = 0
    for r in range(zeilen):
        d = int((c.P[r] >= 0).sum())
        lay += -(-c.zc // P) * d + d + PIPE
    ncol = c.kbf + zeilen
    init = ncol * c.zc
    aus = -(-c.k_nutz // P)
    return lay, init + it * lay + aus

def positionen(c, rv):
    M, N, kbf = nrldpc.BG_DIM[c.bg]
    zc = c.zc
    ncb = (N - 2) * zc
    k0 = K0[c.bg][rv] * zc
    out, b = [], k0
    while len(out) < c.e:
        p = 2 * zc + b
        if not (c.k_nutz <= p < c.k):
            out.append(p)
        b = (b + 1) % ncb
    return np.array(out)

print("\nnr Mod Rate k E BG Zc ils Zeilen Spalten Kanten Kanten*Zc Kanten*Zc/E dmax ncb(o.Fuell) Pruefknoten Rbits")
rows = []
for nr, (qm, name, rate) in enumerate(RASTER):
    e = ZELLEN * qm
    k = int(rate * e) // 8 * 8
    c = nrldpc.NRLDPC(T, k, e, qm)
    ils = [i for z, i in nrldpc.hubgroessen() if z == c.zc][0]
    kanten = sum(len(cols) for cols, _ in c.schichten)
    dmax = max(len(cols) for cols, _ in c.schichten)
    M, N, kbf = nrldpc.BG_DIM[c.bg]
    ncb = (N - 2) * c.zc - (c.k - k)
    idxb = 5 if c.bg == 1 else 4
    rbits = 5 + 5 + idxb + (19 if c.bg == 1 else 10)
    print(100 + nr, qm, name, k, e, c.bg, c.zc, ils, c.n_zeilen, c.n_spalten, kanten, kanten * c.zc,
          round(kanten * c.zc / e, 2), dmax, ncb, c.n_zeilen * c.zc, c.n_zeilen * c.zc * rbits)
    rows.append((nr, c))

print("\nZyklen je Block bei 20 Durchlaeufen (RV0), Budget %.0f Takte" % BUDGET)
print("nr  P=1(it/Block/Anteil)  P=2  P=4")
for nr, c in rows:
    s = []
    for P in (1, 2, 4):
        lay, tot = zyklen(c, c.n_zeilen, P)
        s.append("%6d %7d %4.0f%%" % (lay, tot, 100 * tot / BUDGET))
    print(100 + nr, " | ".join(s))

print("\nRV0+RV2 (Vereinigung) und alle 4 RV: benoetigte Zeilen, Positionen, Zyklen 20 It.")
for nr, c in rows:
    p0 = positionen(c, 0)
    assert set(p0.tolist()) == set(c.sel.tolist())
    aus = []
    for rvs in ((0, 2), (0, 2, 3, 1)):
        u = np.unique(np.concatenate([positionen(c, r) for r in rvs]))
        cmax = int(u.max()) // c.zc
        M, N, kbf = nrldpc.BG_DIM[c.bg]
        z = max(4, cmax - kbf + 1)
        z = min(z, M)
        t = [zyklen(c, z, P)[1] for P in (1, 2, 4)]
        kant = int((c.P[:z] >= 0).sum())
        aus.append("rv%s: %5d Pos, %2d Zeilen, Kanten*Zc %6d, Spalten*Zc %5d, Takte P1/P2/P4 %7d %7d %7d (%3.0f/%3.0f/%3.0f%%)" % (
            "".join(map(str, rvs)), len(u), z, kant * c.zc, (kbf + z) * c.zc, *t, *[100 * x / BUDGET for x in t]))
    print(100 + nr, "\n   ", "\n    ".join(aus))

# Tabellen-ROM
print("\nROM:")
gen = sum((T[bg][s] >= 0).sum() for bg in (1, 2) for s in range(8))
print("generisch 8 Saetze beide BG: %d Eintraege" % gen)
paare = {}
for nr, c in rows:
    paare[(c.bg, c.zc)] = max(paare.get((c.bg, c.zc), 0), c.n_zeilen)
voll = sum(int((T[bg][0] >= 0).sum()) for bg, zc in paare)
rv0 = sum(int((T[bg][0][:z] >= 0).sum()) for (bg, zc), z in paare.items())
print("Paare (BG,Zc):", sorted(paare.items()))
print("vorberechnet je (BG,Zc) voller Graph: %d Eintraege; nur RV0-Zeilen der Leiter: %d Eintraege" % (voll, rv0))

# Kodierer bitseriell / W-bit
print("\nKodierer: Kanten*Zc (bitseriell) und Kanten*ceil(Zc/8):")
for nr, c in rows:
    kanten = sum(len(cols) for cols, _ in c.schichten)
    print(100 + nr, kanten * c.zc, kanten * -(-c.zc // 8), c.n_spalten * c.zc)
