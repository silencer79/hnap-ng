#!/usr/bin/env python3
"""vorverz_fest.py - Festkommamodell der Vorverzerrung ng_vorverz (bitgenau zu ng/rtl/ng_vorverz.v, Stand C4r)

Ort: hinter der Spitzenbegrenzung ng_spitze, bei 2,048 MS/s auf den s16-Werten vor dem Übergabespeicher zum DAC; das
letzte Glied vor dem Wandler. Eine Tafel Verstärkung(Betrag) gleicht die Krümmung der Endstufe aus
(ng/fpga/c4r_naht.md §2). Die Tafel aus der Kennlinie rechnet ng/web/vorverz_tab.py, nicht dieses Modell.

Je Wert y = (yi, yq):
  m2  = yi^2 + yq^2                                      (u32)
  idx = min(m2 >> 21, 511)
  (gr, gi) = TAFEL[idx]                                  (je s16 mit 14 Bruchbits, 16384 = 1,0)
  p_i = yi*gr - yq*gi ;  p_q = yi*gi + yq*gr
  aus = sat16((p + 8192) >> 14)                          (arithmetisch, abrunden; sat16 begrenzt auf -32768 ... 32767)
Anschlag: sat16 griff in i oder q (ng_vorverz merkt sich das in sat).
Tafel: 512 Paare (gr, gi); Tafelwort k (Register, Prüfvektoren) = (gr << 16) | (gi & 0xFFFF). Einheit = 16384 / 0 in
jedem Wort, dann ist aus = y.
Aufruf: python3 vorverz_fest.py vektoren ZIEL     schreibt die Prüfvektoren für ng/tb/vorverz
"""
import os
import sys
import numpy as np

N_TAB, SH_TAB = 512, 21
EINS = 16384                                # 1,0 in gr/gi (14 Bruchbits)
RUND, SH_AUS = 8192, 14
BEZUG = 8196                                # Effektivwert des voll belegten Sendesignals (schlitz_fest.AUSSTEUERUNG)


def sat16(a):
    return np.clip(a, -32768, 32767)


def einheit():
    """Tafel der Einheit: 512 x (16384, 0)"""
    t = np.zeros((N_TAB, 2), dtype=np.int64)
    t[:, 0] = EINS
    return t


def woerter(tab):
    """Tafel (512 x (gr, gi), s16) -> 512 Worte u32 (gr << 16) | (gi & 0xFFFF)"""
    t = np.asarray(tab, dtype=np.int64)
    assert t.shape == (N_TAB, 2) and t.min() >= -32768 and t.max() <= 32767
    return ((t[:, 0] & 0xFFFF) << 16) | (t[:, 1] & 0xFFFF)


def paare(w):
    """512 Worte u32 -> Tafel 512 x (gr, gi), s16"""
    w = np.asarray(w, dtype=np.int64)
    gr = ((w >> 16) & 0xFFFF) - (((w >> 31) & 1) << 16)
    gi = (w & 0xFFFF) - (((w >> 15) & 1) << 16)
    return np.stack([gr, gi], axis=1)


def index(yi, yq):
    yi = np.asarray(yi, dtype=np.int64)
    yq = np.asarray(yq, dtype=np.int64)
    return np.minimum((yi * yi + yq * yq) >> SH_TAB, N_TAB - 1)


def produkte(yi, yq, tab):
    """(p_i + 8192, p_q + 8192) je Wert, ohne Schieben und Begrenzen"""
    yi = np.asarray(yi, dtype=np.int64)
    yq = np.asarray(yq, dtype=np.int64)
    t = np.asarray(tab, dtype=np.int64)[index(yi, yq)]
    gr, gi = t[:, 0], t[:, 1]
    return yi * gr - yq * gi + RUND, yi * gi + yq * gr + RUND


def vorverz(yi, yq, tab):
    """Ein Strom (1-D, s16) mit der Tafel tab (512 x (gr, gi)) -> (aus_i, aus_q, anschlag); anschlag je Wert bool"""
    pi, pq = produkte(yi, yq, tab)
    ri, rq = pi >> SH_AUS, pq >> SH_AUS
    ai, aq = sat16(ri), sat16(rq)
    return ai, aq, (ai != ri) | (aq != rq)


def tafel_zufall(rng):
    """Zufallstafel über ganz s16, dazu die Ränder (Wort 511 = -32768 / -32768: p_q erreicht 2^31 + 8192)"""
    t = rng.integers(-32768, 32768, (N_TAB, 2)).astype(np.int64)
    t[0] = (32767, -32768)
    t[1] = (-32768, 32767)
    t[2] = (0, 0)
    t[510] = (32767, 32767)
    t[511] = (-32768, -32768)
    return t


def tafel_vv():
    """Wie eine Vorverzerrung: unten stauchend (0,85), darüber dehnend bis an die Grenze von s16 (knapp 2,0), Phase
    mit dem Betrag drehend (bis -0,4 rad); so laufen große Beträge an den Anschlag."""
    r = np.sqrt((np.arange(N_TAB) + 0.5) * float(1 << SH_TAB)) / BEZUG
    g = 0.85 + 0.1 * r * r
    ph = -0.4 * (r * r) / (4.0 + r * r)
    gr = np.floor(EINS * g * np.cos(ph) + 0.5)
    gi = np.floor(EINS * g * np.sin(ph) + 0.5)
    return np.stack([sat16(gr), sat16(gi)], axis=1).astype(np.int64)


def strom(rng):
    """Prüfstrom (yi, yq): jede Stufe der Tafel an ihren Grenzen, Ränder von s16, Zufall mit gleichverteiltem Betrag,
    Gaußrauschen mit dem Effektivwert des Sendesignals, gleichverteilte Komponenten"""
    werte = []
    for k in range(N_TAB):                                 # Grenze der Stufe k: a^2 <= k * 2^21 < (a + 1)^2
        a = int(np.sqrt(float(k << SH_TAB)))
        while a * a > (k << SH_TAB):
            a -= 1
        while (a + 1) * (a + 1) <= (k << SH_TAB):
            a += 1
        b = min(a + 1, 32767)
        werte += [(a, 0), (-b, 0), (0, b), (0, -a)]
    rand = [-32768, -32767, -1, 0, 1, 32766, 32767]
    werte += [(i, q) for i in rand for q in rand]
    werte += [(-32768, -32768)] * 3 + [(32767, 32767)] * 3
    n = 6000
    b = rng.uniform(0.0, 46341.0, n)
    w = rng.uniform(0.0, 2.0 * np.pi, n)
    z1 = b * np.exp(1j * w)
    z2 = (rng.normal(size=n) + 1j * rng.normal(size=n)) * (BEZUG / np.sqrt(2.0))
    z = np.concatenate([z1, z2])
    yi = np.concatenate([np.array([v[0] for v in werte]), np.floor(z.real + 0.5), rng.integers(-32768, 32768, 4000)])
    yq = np.concatenate([np.array([v[1] for v in werte]), np.floor(z.imag + 0.5), rng.integers(-32768, 32768, 4000)])
    return sat16(yi.astype(np.int64)), sat16(yq.astype(np.int64))


def schreibe_vektoren(ziel):
    """Prüfvektoren: ein Strom (ein.hex) und je Tafel die Tafelworte, das erwartete Ergebnis mit Anschlag je Wert
    (Ziffer 1 vorn) und die Zahl der Werte und Anschläge."""
    rng = np.random.default_rng(4712)
    yi, yq = strom(rng)
    with open(os.path.join(ziel, "ein.hex"), "w") as f:
        for i, q in zip(yi, yq):
            f.write("%04x%04x\n" % (int(i) & 0xFFFF, int(q) & 0xFFFF))
    faelle = [("einheit", einheit()), ("zufall", tafel_zufall(rng)), ("vv", tafel_vv())]
    for name, tab in faelle:
        assert (paare(woerter(tab)) == tab).all()
        oi, oq, ans = vorverz(yi, yq, tab)
        pi, pq = produkte(yi, yq, tab)
        if name == "einheit":
            assert (oi == yi).all() and (oq == yq).all() and not ans.any(), "Einheit: aus = ein"
        else:
            assert 0 < ans.sum() < len(yi), "%s: Anschlag bei einem Teil der Werte" % name
        if name == "zufall":
            assert pq.max() >= 1 << 31, "zufall: p_q über s32 (Wort 511, Eingang -32768 / -32768)"
        with open(os.path.join(ziel, "tafel_%s.hex" % name), "w") as f:
            for v in woerter(tab):
                f.write("%08x\n" % int(v))
        with open(os.path.join(ziel, "aus_%s.hex" % name), "w") as f:
            for i, q, s in zip(oi, oq, ans):
                f.write("%d%04x%04x\n" % (int(s), int(i) & 0xFFFF, int(q) & 0xFFFF))
        with open(os.path.join(ziel, "zahl_%s.txt" % name), "w") as f:
            f.write("%d %d\n" % (len(yi), int(ans.sum())))
        print("%s: %d Werte, %d am Anschlag, Stufen %d ... %d, p von %d bis %d" % (
            name, len(yi), int(ans.sum()), int(index(yi, yq).min()), int(index(yi, yq).max()),
            int(min(pi.min(), pq.min())), int(max(pi.max(), pq.max()))))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "vektoren":
        schreibe_vektoren(sys.argv[2])
    else:
        print(__doc__)
