#!/usr/bin/env python3
"""schlitz_zerlegung.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - woher kommt der Schaetzverlust im
Schlitz (ergebnis/leiter.txt, letzte Spalte)? Je Stufe die 1-%-Schwelle, wenn einzelne Groessen bekannt sind:
  A  alles geschaetzt (aus leiter.tsv)            K  nur der Kanal bekannt (Ablage und Phasengerade geschaetzt)
  F  nur die Frequenzablage bekannt               P  Kanal und Ablage bekannt, Phasengerade aus den Piloten geschaetzt
  I  alles bekannt (aus leiter.tsv)
Die Rauschleistung wird immer aus dem Referenzsymbol geschaetzt. Reines Rauschen, ein Weg, 520 Datenzellen.
Ergebnis: schlitz_zerlegung.txt, schlitz_zerlegung.tsv.
"""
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
FAELLE = ("F", "K", "P")
_T = None


def kurve(a):
    global _T
    nr, fall, s1, s2 = a
    if _T is None:
        _T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    qm, k, e = stufen.groessen(nr)
    sl = Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
    kode = nrldpc.NRLDPC(_T, k, e, qm)
    q = QAM(qm)
    esn0 = float(np.floor((START[nr] - 0.5) * 2) / 2)
    aus = []
    while True:
        rng = np.random.default_rng([nr, 10 + FAELLE.index(fall), int(round(esn0 * 10)) + 1000])
        fehler = bloecke = 0
        while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
            s = rng.integers(0, 2, (STAPEL, e), dtype=np.uint8)
            x = sl.sende(q.moduliere(s))
            r, hk = kanal(x, rng, esn0, rueck=sl.rueck, n_seite=stufen.N_SEITE)
            if fall == "F":
                ent, n0z, _, _, _ = sl.empfange(r, cfo_ideal=0.0)
            elif fall == "K":
                ent, n0z, _, _, _ = sl.empfange(r, h_ideal=hk)
            else:
                ent, n0z, _, _, _ = sl.empfange(r, h_ideal=hk, cfo_ideal=0.0, phase_schaetzen=True)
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
    return nr, fall, aus


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    erg = {}
    for z in open(os.path.join(ziel, "leiter.tsv")).read().splitlines()[1:]:
        nr, ideal, es, b, f, _ = z.split("\t")
        erg.setdefault((int(nr), "I" if int(ideal) else "A"), []).append(("x", int(nr), float(es), int(b), int(f), 0.0))
    auftr = [(nr, fall, s1, s2) for nr in STUFEN for fall in FAELLE]
    with Pool(proz) as pool, open(os.path.join(ziel, "schlitz_zerlegung.tsv"), "w") as tsv:
        tsv.write("nr\tfall\tesn0_db\tbloecke\tfehler\tbler\n")
        for nr, fall, kv in pool.imap_unordered(kurve, auftr):
            erg[(nr, fall)] = kv
            for _, _, es, b, f, _ in kv:
                tsv.write("%d\t%s\t%.1f\t%d\t%d\t%.5f\n" % (nr, fall, es, b, f, f / b))
            tsv.flush()
    with open(os.path.join(ziel, "schlitz_zerlegung.txt"), "w") as txt:
        def aus(z=""):
            print(z)
            txt.write(z + "\n")
        aus("Zerlegung des Schaetzverlusts im Schlitz (44 Traeger, 520 Zellen, reines Rauschen): Es/N0 bei 1 % Blockfehlern.")
        aus("A alles geschaetzt, F nur Frequenzablage bekannt, K nur Kanal bekannt, P Kanal und Ablage bekannt (Phasengerade")
        aus("geschaetzt), I alles bekannt. Rechts: was die einzelne Kenntnis bringt (dB).")
        aus("Nr Stufe       |     A       F       K       P       I   | A-I   A-F (Ablage)  A-K (Kanal)  P-I (Phasengerade)")
        for nr in STUFEN:
            t = {f: schwelle(erg[(nr, f)], 1e-2) for f in "AFKPI"}
            aus("%2d %-11s | %6.2f  %6.2f  %6.2f  %6.2f  %6.2f | %4.2f      %4.2f          %4.2f          %4.2f" % (
                nr, stufen.STUFEN[nr][2], t["A"], t["F"], t["K"], t["P"], t["I"],
                t["A"] - t["I"], t["A"] - t["F"], t["A"] - t["K"], t["P"] - t["I"]))


if __name__ == "__main__":
    main()
