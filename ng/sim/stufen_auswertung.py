#!/usr/bin/env python3
"""stufen_auswertung.py AUSGABEORDNER - wertet stufenleiter.tsv neu aus (ohne Simulation): Schwelle bei 1 % Blockfehlern,
Abstand zur Shannon-Grenze, und welche Kandidaten von einem anderen uebertroffen werden (gleiche oder groessere
Nutzlast bei kleinerem Es/N0). Schreibt stufenleiter.txt.
"""
import os
import sys

import numpy as np

from fec_vergleich import schwelle
from stufenleiter import RASTER, ZELLEN


def main():
    ziel = sys.argv[1]
    kurven = {}
    with open(os.path.join(ziel, "stufenleiter.tsv")) as f:
        next(f)
        for z in f:
            nr, esn0, b, fe, _, it = z.split("\t")
            kurven.setdefault(int(nr), []).append(("ldpc", int(nr), float(esn0), int(b), int(fe), float(it)))
    namen = {2: "QPSK", 4: "16QAM", 6: "64QAM", 8: "256QAM"}
    zeilen = []
    for nr, (qm, name, rate) in enumerate(RASTER):
        e = ZELLEN * qm
        k = int(rate * e) // 8 * 8
        s = schwelle(sorted(kurven[100 + nr], key=lambda r: r[2]), 1e-2)
        zeilen.append([namen[qm], name, k // 8, k / ZELLEN, s, 10 * np.log10(2 ** (k / ZELLEN) - 1)])
    with open(os.path.join(ziel, "stufenleiter.txt"), "w") as txt:
        kopf = "Modulation Rate  Nutzlast  Bit/Zelle | Es/N0 bei 1 % | Shannon | Abstand | Bemerkung"
        print(kopf)
        txt.write(kopf + "\n")
        for z in zeilen:
            besser = [o for o in zeilen if o is not z and o[2] >= z[2] and o[4] < z[4]]
            bem = ("uebertroffen von %s %s" % (besser[0][0], besser[0][1])) if besser else ""
            t = "%-10s %-4s %4d Byte  %5.2f     |  %6.2f dB    | %6.2f dB | %4.2f dB | %s" % (z[0], z[1], z[2], z[3], z[4], z[5], z[4] - z[5], bem)
            print(t)
            txt.write(t + "\n")


if __name__ == "__main__":
    main()
