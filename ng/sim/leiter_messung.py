#!/usr/bin/env python3
"""leiter_messung.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - Stufentabelle von HNAP-NG im ganzen Schlitz:
alle 15 Stufen aus stufen.py (44 Traeger, 520 Datenzellen) mit 5G-LDPC und echter Schaetzung aus einer einzigen Sendung
(Frequenzablage, Zeitlage, Kanal, Phase; schlitz.py), reines Rauschen. Je Stufe Es/N0 bei 10 % und bei 1 % Blockfehlern,
dazu bei drei Stufen der Vergleich mit idealer Kanalkenntnis. Ergebnis: leiter.txt, leiter.tsv.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

import nrldpc
import stufen
from fec_vergleich import schwelle
from qam import QAM
from schlitz import Schlitz, kanal

# Schwellen der ersten Leiter (504 Zellen, ideale Kanalkenntnis) als Startwerte, ergebnis/stufenleiter.txt
START = [-2.44, -0.24, 1.80, 3.65, 4.68, 6.69, 9.23, 10.56, 11.85, 14.09, 15.64, 17.20, 18.70, 20.55, 22.49]
MAX_BLOECKE, ZIEL_FEHLER, STAPEL = 4000, 120, 250
ENDE_BLER = 2.5e-3
IDEAL = (2, 10, 13)
_T = None


def kurve(a):
    global _T
    nr, ideal, s1, s2 = a
    if _T is None:
        _T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    qm, k, e = stufen.groessen(nr)
    sl = Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
    assert sl.zellen == stufen.ZELLEN
    kode = nrldpc.NRLDPC(_T, k, e, qm)
    q = QAM(qm)
    esn0 = float(np.floor((START[nr] - (0.5 if ideal else 0.0)) * 2) / 2)
    aus = []
    while True:
        rng = np.random.default_rng([nr, int(ideal), int(round(esn0 * 10)) + 1000])
        fehler = bloecke = 0
        while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
            s = rng.integers(0, 2, (STAPEL, e), dtype=np.uint8)
            x = sl.sende(q.moduliere(s))
            r, hk = kanal(x, rng, esn0, rueck=sl.rueck, n_seite=stufen.N_SEITE)
            if ideal:
                ent, n0z, _, _, _ = sl.empfange(r, h_ideal=hk, cfo_ideal=0.0)
            else:
                ent, n0z, _, _, _ = sl.empfange(r)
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
    return nr, ideal, aus


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    # 5. Argument "alle" oder "0,1,3": Stufen mit Vergleichskurve (ideale Kanalkenntnis); schon gemessene Kurven
    # werden aus leiter.tsv uebernommen (gleiche Zufallsfolgen, also gleiche Zahlen) und nicht wiederholt
    ideal_nr = IDEAL
    if len(sys.argv) > 5:
        ideal_nr = range(len(stufen.STUFEN)) if sys.argv[5] == "alle" else tuple(int(x) for x in sys.argv[5].split(","))
    os.makedirs(ziel, exist_ok=True)
    erg = {}
    pfad = os.path.join(ziel, "leiter.tsv")
    if os.path.exists(pfad):
        for z in open(pfad).read().splitlines()[1:]:
            nr, ideal, es, b, f, _ = z.split("\t")
            erg.setdefault((int(nr), bool(int(ideal))), []).append(("x", int(nr), float(es), int(b), int(f), 0.0))
    auftr = [(nr, False, s1, s2) for nr in range(len(stufen.STUFEN))] + [(nr, True, s1, s2) for nr in ideal_nr]
    auftr = [a for a in auftr if (a[0], a[1]) not in erg]
    neu = not erg
    with Pool(proz) as pool, open(pfad, "a") as tsv:
        if neu:
            tsv.write("nr\tideal\tesn0_db\tbloecke\tfehler\tbler\n")
        for nr, ideal, kv in pool.imap_unordered(kurve, auftr):
            erg[(nr, ideal)] = kv
            for _, _, es, b, f, _ in kv:
                tsv.write("%d\t%d\t%.1f\t%d\t%d\t%.5f\n" % (nr, ideal, es, b, f, f / b))
            tsv.flush()
    with open(os.path.join(ziel, "leiter.txt"), "w") as txt:
        def aus(z=""):
            print(z)
            txt.write(z + "\n")
        aus("HNAP-NG Stufentabelle, Parametersatz 1: 44 Traeger, 520 Datenzellen je Schlitz, 5G-LDPC, echte Schaetzung aus")
        aus("einer Sendung, reines Rauschen. kbit/s = Nutzlast * 31 Schlitze je 136-ms-Rahmen (eine Richtung, ohne Wiederholungen).")
        aus("Nr Stufe       Nutzlast  Bit/Zelle  kbit/s | Es/N0 bei 10 % | bei 1 % | Verlust gegen ideale Kanalkenntnis (1 %)")
        for nr, qm, name, _ in stufen.STUFEN:
            _, k, e = stufen.groessen(nr)
            s10, s1p = schwelle(erg[(nr, False)], 1e-1), schwelle(erg[(nr, False)], 1e-2)
            verl = ""
            if (nr, True) in erg:
                verl = "%.2f dB" % (s1p - schwelle(erg[(nr, True)], 1e-2))
            aus("%2d %-11s %3d Byte  %5.2f     %5.0f  |   %6.2f dB    | %6.2f dB | %s" % (
                nr, name, k // 8, k / stufen.ZELLEN, k * 31 / 0.136 / 1000, s10, s1p, verl))


if __name__ == "__main__":
    main()
