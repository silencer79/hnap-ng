#!/usr/bin/env python3
"""spitze_fest.py - Festkommamodell der Spitzenbegrenzung ng_spitze (bitgenau zu ng/rtl/ng_spitze.v)

Ort: hinter dem Ratenwandler x8 (hnap_rate_tx), also bei 2,048 MS/s auf den s16-Werten d2m_i/d2m_q, vor dem
Uebergabespeicher zum DAC. Verfahren: jede Spitze des Betrags ueber der Schwelle wird mit einem bandbegrenzten Impuls
(Kern, 81 Abgriffe, auf die Kanalbreite begrenzt) auf die Schwelle heruntergezogen. Der Fehler bleibt so im Kanal.

Je Schritt n (ein Eingangswert y[n] = (yi, yq)):
  m2[n]  = yi^2 + yq^2                                   (u32)
  t[n]   = TAFEL[min(m2[n] >> 22, 511)]                  (u16 mit 16 Bruchbits: 1 - Schwelle/Betrag, 0 unter der Schwelle)
  e[n]   = rshr(y[n] * t[n], 16)  je Komponente          (s16; rshr(a, s) = (a + 2^(s-1)) >> s, arithmetisch)
  Gipfel bei n - 1, wenn t[n-1] != 0 und m2[n-1] > m2[n-2] und m2[n-1] >= m2[n]  (Werte vor dem Ruecksetzen = 0).
  Ein Gipfel belegt den ersten freien von N_ERZ Erzeugern mit e[n-1]; ist keiner frei, entfaellt er (Zaehler).
  Ein im Schritt s belegter Erzeuger liefert in den Schritten s ... s + 80 die Werte e * K[0 ... 80] und ist im
  Schritt s + 81 wieder frei.
  aus[n] = sat16(yd[n] - rshr(Summe der Erzeuger, 15)),  yd[n] = y[n - 41] (0 fuer n < 41)
Der Impuls eines Gipfels bei p hat seine Mitte K[40] damit genau auf y[p]; die Laufzeit ist 41 Abtastwerte (20 us).

Kern: K[j] = round(32768 * sinc(176 kHz * (j - 40) / 2,048 MHz) * Kaiser(81, 5)[j] / Mitte), Mitte auf 32767 begrenzt,
symmetrisch; die Datei spitze_kern.hex haelt j = 0 ... 40.
Aufruf: python3 spitze_fest.py rom ZIEL     schreibt spitze_kern.hex
        python3 spitze_fest.py vektoren ZIEL schreibt die Pruefvektoren fuer ng/tb/spitze
"""
import os
import sys
import numpy as np

N_KERN, HALB, N_ERZ = 81, 40, 4
VERZ = HALB + 1
N_TAFEL, SH_TAFEL = 512, 22
BEZUG = 8196                                # Effektivwert des voll belegten Sendesignals (schlitz_fest.AUSSTEUERUNG)


def rshr(a, s):
    return (np.asarray(a, dtype=np.int64) + (1 << (s - 1))) >> s


def sat16(a):
    return np.clip(a, -32768, 32767)


def kern():
    """81 Koeffizienten s16 (15 Bruchbits), symmetrisch"""
    n = np.arange(-HALB, HALB + 1)
    k = np.sinc(176e3 * n / 2048e3) * np.kaiser(N_KERN, 5.0)
    q = np.minimum(np.round(k / k[HALB] * 32768.0), 32767).astype(np.int64)
    q[HALB + 1:] = q[:HALB][::-1]
    assert (q == q[::-1]).all() and q[HALB] == 32767 and np.abs(q).max() <= 32767
    return q


def tafel(schwelle):
    """512 Worte u16: 1 - Schwelle/Betrag in der Mitte der Stufe, 0 unter der Schwelle. schwelle in s16-Einheiten."""
    m2 = (np.arange(N_TAFEL) + 0.5) * float(1 << SH_TAFEL)
    b = np.sqrt(m2)
    t = np.where(b > schwelle, np.floor((1.0 - schwelle / b) * 65536.0 + 0.5), 0.0)
    return np.clip(t, 0, 65535).astype(np.int64)


def tafel_db(db, bezug=BEZUG):
    """Schwelle db ueber dem Effektivwert bezug"""
    return tafel(bezug * 10.0 ** (db / 20.0))


def begrenze(yi, yq, tab, k=None, n_erz=N_ERZ):
    """Ein Strom (1-D, s16) ab dem Ruecksetzen -> (aus_i, aus_q, gipfel, verworfen); aus[n] gehoert zu y[n - 41]"""
    k = kern() if k is None else k
    yi = np.asarray(yi, dtype=np.int64)
    yq = np.asarray(yq, dtype=np.int64)
    N = len(yi)
    m2 = yi * yi + yq * yq
    t = np.asarray(tab, dtype=np.int64)[np.minimum(m2 >> SH_TAFEL, N_TAFEL - 1)]
    ei, eq = rshr(yi * t, 16), rshr(yq * t, 16)
    vor = np.concatenate([[0], m2[:-1]])
    nach = np.concatenate([m2[1:], [1 << 40]])           # der letzte Wert wird nie entschieden
    gipfel = np.flatnonzero((t != 0) & (m2 > vor) & (m2 >= nach))
    di = np.zeros(N, dtype=np.int64)
    dq = np.zeros(N, dtype=np.int64)
    frei = [0] * n_erz                                   # erster Schritt, in dem der Erzeuger wieder belegbar ist
    verworfen = 0
    for p in gipfel:
        s = int(p) + 1
        for g in range(n_erz):
            if frei[g] <= s:
                frei[g] = s + N_KERN
                di[p], dq[p] = ei[p], eq[p]
                break
        else:
            verworfen += 1
    aus = []
    for y, d in ((yi, di), (yq, dq)):
        c = np.concatenate([[0], np.convolve(d, k)[:N - 1]])        # Schritt n: Summe d[p] * K[n - 1 - p]
        yd = np.concatenate([np.zeros(VERZ, dtype=np.int64), y[:N - VERZ]]) if N > VERZ else np.zeros(N, dtype=np.int64)
        aus.append(sat16(yd - rshr(c, 15)))
    return aus[0], aus[1], len(gipfel), verworfen


def schreibe_rom(ziel):
    k = kern()
    with open(os.path.join(ziel, "spitze_kern.hex"), "w") as f:
        f.write("// spitze_kern.hex - erzeugt von ng/sim/spitze_fest.py rom; nicht von Hand aendern\n")
        f.write("// Kern der Spitzenbegrenzung ng_spitze: K[0 ... 40] s16 (15 Bruchbits), K[j] = K[80 - j]\n")
        for v in k[:HALB + 1]:
            f.write("%04x\n" % (int(v) & 0xFFFF))


def schreibe_vektoren(ziel):
    """Pruefvektoren: ein Strom aus dem Sendermodell (Tiefpass, Ratenwandler), dazu Rauschen in voller Aussteuerung und
    Sonderfaelle; je Schwelle eine Tafel und das erwartete Ergebnis."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import schlitz_fest as sf
    import spitze_messung as sm
    rng = np.random.default_rng(4711)
    S = sf.Sender()
    a = S.sende(8, rng.integers(0, 2, (6, sf.ZELLEN * 8)), tiefpass=False)
    vor = a["vor_i"].astype(np.float64) + 1j * a["vor_q"].astype(np.float64)
    y8 = sm.hoch8(sm.tiefpass(vor), sm.fir129())
    sende = np.concatenate([np.round(r) for r in y8])                    # sechs Schlitze hintereinander
    n = 6000
    rausch = np.round((rng.normal(size=n) + 1j * rng.normal(size=n)) * 9000.0)
    rausch = np.convolve(rausch, np.ones(8) / 8.0)[:n]                   # glatter, damit Gipfel mehrere Werte breit sind
    rausch = np.round(rausch.real * 2.5) + 1j * np.round(rausch.imag * 2.5)
    sonder = np.zeros(600, dtype=np.complex128)
    sonder[10] = 32767 + 32767j
    sonder[100:110] = -32768 - 32768j                                    # Plateau: gleich grosse Nachbarn
    sonder[200] = 30000
    sonder[202] = -30000j
    sonder[204] = 30000
    sonder[206] = 30000j
    sonder[208] = -30000                                                 # fuenf Gipfel dicht: einer wird verworfen
    sonder[400:520] = 20000 * np.exp(2j * np.pi * np.arange(120) / 16.0)
    strom = np.concatenate([sende, rausch, sonder, np.zeros(120)])
    yi = sat16(strom.real.astype(np.int64))
    yq = sat16(strom.imag.astype(np.int64))
    with open(os.path.join(ziel, "ein.hex"), "w") as f:
        for i, q in zip(yi, yq):
            f.write("%04x%04x\n" % (int(i) & 0xFFFF, int(q) & 0xFFFF))
    faelle = [("s75", 7.5), ("s60", 6.0), ("s40", 4.0)]
    for name, db in faelle:
        tab = tafel_db(db)
        oi, oq, ng, nv = begrenze(yi, yq, tab)
        with open(os.path.join(ziel, "tafel_%s.hex" % name), "w") as f:
            for v in tab:
                f.write("%04x\n" % int(v))
        with open(os.path.join(ziel, "aus_%s.hex" % name), "w") as f:
            for i, q in zip(oi, oq):
                f.write("%04x%04x\n" % (int(i) & 0xFFFF, int(q) & 0xFFFF))
        with open(os.path.join(ziel, "zahl_%s.txt" % name), "w") as f:
            f.write("%d %d %d\n" % (len(yi), ng, nv))
        print("%s: %.1f dB, %d Werte, %d Gipfel, %d verworfen" % (name, db, len(yi), ng, nv))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "rom":
        schreibe_rom(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "vektoren":
        schreibe_vektoren(sys.argv[2])
    else:
        print(__doc__)
