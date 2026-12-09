#!/usr/bin/env python3
"""komplexgerade_messung.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - was kostet im reinen Rauschen der
Ausgleich mit komplexer Gerade je Schlitz (schlitz.empfange, phase_glatt = -1; noetig laut Funkversuch gegen Schwund im
Schlitz) gegenueber der Phasengeraden? Es/N0 bei 1 % Blockfehlern, Schaetzung aus einer Sendung, 520 Zellen.
Ergebnis: komplexgerade.txt, komplexgerade.tsv."""
import os
import sys
from multiprocessing import Pool

import numpy as np

import nrldpc
import stufen
from fec_vergleich import schwelle
from leiter_messung import ENDE_BLER, MAX_BLOECKE, STAPEL, START, ZIEL_FEHLER
from qam import QAM
from schlitz import Schlitz, kanal

STUFEN = (0, 1, 2, 5, 10, 14)
_T = None


def kurve(a):
    global _T
    nr, s1, s2 = a
    if _T is None:
        _T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    qm, k, e = stufen.groessen(nr)
    sl = Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
    kode = nrldpc.NRLDPC(_T, k, e, qm)
    q = QAM(qm)
    esn0 = float(np.floor(START[nr] * 2) / 2)
    aus = []
    while True:
        rng = np.random.default_rng([nr, 31, int(round(esn0 * 10)) + 1000])
        fehler = bloecke = 0
        while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
            s = rng.integers(0, 2, (STAPEL, e), dtype=np.uint8)
            x = sl.sende(q.moduliere(s))
            r, _ = kanal(x, rng, esn0, rueck=sl.rueck, n_seite=stufen.N_SEITE)
            ent, n0z, _, _, _ = sl.empfange(r, phase_glatt=-1)
            llr = q.demoduliere(ent, 1.0) / np.repeat(n0z, qm, axis=1).astype(np.float32)
            dec, _, _ = kode.dekodiere(llr * (1.0 - 2.0 * s))
            fehler += int(dec.any(axis=1).sum())
            bloecke += STAPEL
            if bloecke >= 2 * STAPEL and fehler == bloecke:
                break
        aus.append(("x", nr, esn0, bloecke, fehler, 0.0))
        if fehler / bloecke < ENDE_BLER or esn0 > START[nr] + 12:
            break
        esn0 += 0.5
    return nr, aus


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    alt = {}
    for z in open(os.path.join(ziel, "leiter.tsv")).read().splitlines()[1:]:
        nr, ideal, es, b, f, _ = z.split("\t")
        if not int(ideal):
            alt.setdefault(int(nr), []).append(("x", int(nr), float(es), int(b), int(f), 0.0))
    with Pool(proz) as pool, open(os.path.join(ziel, "komplexgerade.tsv"), "w") as tsv, open(os.path.join(ziel, "komplexgerade.txt"), "w") as txt:
        tsv.write("nr\tesn0_db\tbloecke\tfehler\tbler\n")
        erg = dict(pool.imap_unordered(kurve, [(nr, s1, s2) for nr in STUFEN]))
        for nr in STUFEN:
            for _, _, es, b, f, _ in erg[nr]:
                tsv.write("%d\t%.1f\t%d\t%d\t%.5f\n" % (nr, es, b, f, f / b))
        for z in ["Ausgleich im Schlitz: Phasengerade (leiter.txt) gegen komplexe Gerade (phase_glatt = -1), reines Rauschen,",
                  "Es/N0 bei 1 % Blockfehlern.", "Nr Stufe       | Phasengerade  komplexe Gerade  Mehrbedarf"] + [
                  "%2d %-11s |   %6.2f dB      %6.2f dB      %+5.2f dB" % (nr, stufen.STUFEN[nr][2], schwelle(alt[nr], 1e-2),
                  schwelle(erg[nr], 1e-2), schwelle(erg[nr], 1e-2) - schwelle(alt[nr], 1e-2)) for nr in STUFEN]:
            print(z)
            txt.write(z + "\n")


if __name__ == "__main__":
    main()
