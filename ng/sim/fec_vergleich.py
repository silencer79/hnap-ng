#!/usr/bin/env python3
"""fec_vergleich.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - Blockfehlerrate ueber Es/N0 (AWGN):
Faltungskode von HNAP (K = 7, idealer Viterbi, Zufallsverschachtelung) gegen 5G-LDPC (geschichtetes Min-Sum, 20 It.),
je Stufe im selben Schlitz (gleiche Zahl Kodebits) mit derselben Nutzlast. Ergebnis: Es/N0 bei 1 % Blockfehlern.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

import conv27
import nrldpc
from qam import QAM

#        MCS Qm  Nutzlast Kodebits punktiert Start-Es/N0
FAELLE = [(0, 2, 496, 1008, False, 0.0), (1, 2, 744, 1008, True, 3.0), (2, 4, 1000, 2016, False, 5.5),
          (3, 4, 1496, 2016, True, 9.0), (4, 6, 1504, 3024, False, 9.5), (5, 6, 2256, 3024, True, 13.5),
          (6, 8, 2008, 4032, False, 12.5)]
MAX_BLOECKE = 8000
ZIEL_FEHLER = 120
ENDE_BLER = 2.5e-3
SCHRITT = 0.5


def punkt(auftrag):
    kode, mcs, qm, k, e, punktiert, esn0, s1, s2 = auftrag
    rng = np.random.default_rng([mcs, 0 if kode == "conv" else 1, int(round(esn0 * 10)) + 1000])
    q = QAM(qm)
    n0 = 10 ** (-esn0 / 10)
    fehler = bloecke = 0
    its = []
    if kode == "ldpc":
        T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
        c = nrldpc.NRLDPC(T, k, e, qm)
        B = 256
    else:
        n = conv27.laenge(k, punktiert)
        fuell = (-n) % qm
        perm = np.random.default_rng(7).permutation(n)            # fester Verschachteler
        B = 500
    while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
        if kode == "ldpc":
            s = rng.integers(0, 2, (B, e), dtype=np.uint8)          # verwuerfeltes Nullkodewort
            y = q.moduliere(s)
            y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
            dec, it, _ = c.dekodiere(q.demoduliere(y, n0) * (1.0 - 2.0 * s))
            fehler += int(dec.any(axis=1).sum())
            its.append(it.mean())
        else:
            bits = rng.integers(0, 2, (B, k), dtype=np.uint8)
            cb = conv27.kodiere(bits, punktiert)
            tx = np.zeros((B, n + fuell), dtype=np.uint8)
            tx[:, perm] = cb
            y = q.moduliere(tx)
            y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
            llr = q.demoduliere(y, n0)[:, perm]
            dec = conv27.dekodiere(llr, k, punktiert)
            fehler += int((dec != bits).any(axis=1).sum())
        bloecke += B
        if bloecke >= 4 * B and fehler == bloecke:                  # sicher im Bereich Blockfehlerrate 1
            break
    return kode, mcs, esn0, bloecke, fehler, (float(np.mean(its)) if its else 0.0)


def kurve(arg):
    kode, fall, s1, s2 = arg
    mcs, qm, k, e, punktiert, start = fall
    esn0 = start + (0.0 if kode == "ldpc" else 1.0)
    aus = []
    while True:
        r = punkt((kode, mcs, qm, k, e, punktiert, esn0, s1, s2))
        aus.append(r)
        bler = r[4] / r[3]
        if bler < ENDE_BLER or esn0 > start + 16:
            break
        esn0 += SCHRITT
    return aus


def schwelle(punkte, ziel):
    """Es/N0, bei dem die Kurve ziel schneidet (linear in log10 der Blockfehlerrate)."""
    p = [(e, max(f, 0.5) / b) for _, _, e, b, f, _ in punkte]      # kein Fehler gezaehlt: halber Fehler als Ersatzwert
    for (e0, b0), (e1, b1) in zip(p, p[1:]):
        if b0 >= ziel > b1:
            return e0 + (np.log10(ziel) - np.log10(b0)) / (np.log10(b1) - np.log10(b0)) * (e1 - e0)
    return float("nan")


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    os.makedirs(ziel, exist_ok=True)
    auftraege = [(kode, f, s1, s2) for f in FAELLE for kode in ("ldpc", "conv")]
    erg = {}
    with Pool(proz) as pool, open(os.path.join(ziel, "fec_vergleich.tsv"), "w") as tsv:
        tsv.write("kode\tmcs\tesn0_db\tbloecke\tfehler\tbler\tmittlere_iterationen\n")
        for kurv in pool.imap_unordered(kurve, auftraege):
            erg[(kurv[0][0], kurv[0][1])] = kurv
            for kode, mcs, esn0, b, f, it in kurv:
                tsv.write("%s\t%d\t%.1f\t%d\t%d\t%.5f\t%.1f\n" % (kode, mcs, esn0, b, f, f / b, it))
            tsv.flush()
    namen = {2: "QPSK", 4: "16QAM", 6: "64QAM", 8: "256QAM"}
    with open(os.path.join(ziel, "fec_vergleich.txt"), "w") as txt:
        kopf = "MCS  Modulation Rate  Nutzlast | Es/N0 bei 1 % Blockfehler: Faltungskode  LDPC  Gewinn | bei 10 %: Faltung  LDPC  Gewinn | LDPC-Iterationen bei ~1 %"
        print(kopf)
        txt.write(kopf + "\n")
        for mcs, qm, k, e, punktiert, _ in FAELLE:
            c, l = erg[("conv", mcs)], erg[("ldpc", mcs)]
            c2, l2, c1, l1 = schwelle(c, 1e-2), schwelle(l, 1e-2), schwelle(c, 1e-1), schwelle(l, 1e-1)
            it = min(l, key=lambda r: abs(np.log10(max(r[4], 0.5) / r[3]) + 2))[5]
            z = "%d    %-10s %.2f  %4d Bit |  %5.2f dB  %5.2f dB  %4.2f dB | %5.2f dB  %5.2f dB  %4.2f dB | %.1f" % (
                mcs, namen[qm], k / e, k, c2, l2, c2 - l2, c1, l1, c1 - l1, it)
            print(z)
            txt.write(z + "\n")


if __name__ == "__main__":
    main()
