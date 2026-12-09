#!/usr/bin/env python3
"""stufen.py [SIONNA_BG1.csv SIONNA_BG2.csv] - Stufentabelle von HNAP-NG (Parametersatz 1) als gemeinsame Quelle fuer
Simulation, Festkommamodell und ROM-Erzeugung.

Schlitz: 44 Traeger (-22 ... -1, +1 ... +22), Symbol 0 Referenz, 13 Datensymbole mit je 4 Piloten -> 520 Datenzellen.
Je Stufe: Modulation (Bit je Zelle), Kodierrate, Nutzlast k in Bit (ganze Bytes, samt Pruefsumme), E gesendete Kodebits.
64QAM 1/2 fehlt (von 16QAM 3/4 uebertroffen, ergebnis/stufenleiter.txt).
Mit den beiden Tabellen als Argument: Ausgabe von Basisgraph, Hubgroesse und Zeilenzahl je Stufe.
"""
import sys

N_SEITE = 22
N_PILOT = 4
ZELLEN = 13 * (2 * N_SEITE - N_PILOT)                        # 520

#          Nr  Qm  Name          Rate
STUFEN = [(0, 2, "QPSK 1/5", 1 / 5), (1, 2, "QPSK 1/3", 1 / 3), (2, 2, "QPSK 1/2", 1 / 2), (3, 2, "QPSK 2/3", 2 / 3),
          (4, 2, "QPSK 3/4", 3 / 4), (5, 4, "16QAM 1/2", 1 / 2), (6, 4, "16QAM 2/3", 2 / 3), (7, 4, "16QAM 3/4", 3 / 4),
          (8, 4, "16QAM 5/6", 5 / 6), (9, 6, "64QAM 2/3", 2 / 3), (10, 6, "64QAM 3/4", 3 / 4), (11, 6, "64QAM 5/6", 5 / 6),
          (12, 8, "256QAM 2/3", 2 / 3), (13, 8, "256QAM 3/4", 3 / 4), (14, 8, "256QAM 5/6", 5 / 6)]


def groessen(nr, zellen=ZELLEN):
    """(Qm, k, E) der Stufe nr"""
    _, qm, _, rate = STUFEN[nr]
    e = zellen * qm
    return qm, int(rate * e) // 8 * 8, e


def main():
    import nrldpc
    T = {1: nrldpc.lade_sionna(sys.argv[1], 1), 2: nrldpc.lade_sionna(sys.argv[2], 2)}
    print("Nr Stufe        k    E  Byte  BG  Zc Zeilen(RV0) Spalten*Zc")
    paare = set()
    for nr, qm, name, _ in STUFEN:
        _, k, e = groessen(nr)
        c = nrldpc.NRLDPC(T, k, e, qm)
        paare.add((c.bg, c.zc))
        print("%2d %-11s %4d %4d  %4d   %d %3d   %2d        %5d" % (nr, name, k, e, k // 8, c.bg, c.zc, c.n_zeilen, c.n_spalten * c.zc))
    print("Paare (BG, Zc):", sorted(paare))


if __name__ == "__main__":
    main()
