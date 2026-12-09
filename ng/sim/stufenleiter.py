#!/usr/bin/env python3
"""stufenleiter.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - Kandidaten fuer eine neue Stufentabelle:
5G-LDPC im HNAP-Schlitz (504 Zellen) fuer ein Raster aus Modulation und Kodierrate; je Kandidat Es/N0 bei 1 %
Blockfehlern (AWGN), Nutzlast je Schlitz und Abstand zur Shannon-Grenze.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

from fec_vergleich import kurve, schwelle

ZELLEN = 504
RASTER = [(2, "1/5", 1 / 5), (2, "1/3", 1 / 3), (2, "1/2", 1 / 2), (2, "2/3", 2 / 3), (2, "3/4", 3 / 4),
          (4, "1/2", 1 / 2), (4, "2/3", 2 / 3), (4, "3/4", 3 / 4), (4, "5/6", 5 / 6),
          (6, "1/2", 1 / 2), (6, "2/3", 2 / 3), (6, "3/4", 3 / 4), (6, "5/6", 5 / 6),
          (8, "2/3", 2 / 3), (8, "3/4", 3 / 4), (8, "5/6", 5 / 6)]


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    os.makedirs(ziel, exist_ok=True)
    faelle = []
    for nr, (qm, name, rate) in enumerate(RASTER):
        e = ZELLEN * qm
        k = int(rate * e) // 8 * 8                                  # ganze Bytes
        eta = k / ZELLEN
        start = 10 * np.log10(2 ** eta - 1) + 0.5
        faelle.append((100 + nr, qm, k, e, False, float(np.floor(start * 2) / 2)))
    with Pool(proz) as pool:
        kurven = pool.map(kurve, [("ldpc", f, s1, s2) for f in faelle])
    namen = {2: "QPSK", 4: "16QAM", 6: "64QAM", 8: "256QAM"}
    with open(os.path.join(ziel, "stufenleiter.tsv"), "w") as tsv:
        tsv.write("nr\tesn0_db\tbloecke\tfehler\tbler\tmittlere_iterationen\n")
        for kv in kurven:
            for _, nr, esn0, b, f, it in kv:
                tsv.write("%d\t%.1f\t%d\t%d\t%.5f\t%.1f\n" % (nr, esn0, b, f, f / b, it))
    with open(os.path.join(ziel, "stufenleiter.txt"), "w") as txt:
        kopf = "Modulation Rate  Nutzlast  Bit/Zelle | Es/N0 bei 1 % | Shannon | Abstand"
        print(kopf)
        txt.write(kopf + "\n")
        for (qm, name, rate), f, kv in zip(RASTER, faelle, kurven):
            k = f[2]
            eta = k / ZELLEN
            s = schwelle(kv, 1e-2)
            sh = 10 * np.log10(2 ** eta - 1)
            z = "%-10s %-4s %4d Byte  %5.2f     |  %6.2f dB    | %6.2f dB | %4.2f dB" % (namen[qm], name, k // 8, eta, s, sh, s - sh)
            print(z)
            txt.write(z + "\n")


if __name__ == "__main__":
    main()
