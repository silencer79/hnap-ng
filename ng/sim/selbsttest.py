#!/usr/bin/env python3
"""selbsttest.py SIONNA_BG1.csv SIONNA_BG2.csv SRSRAN_base_graph.c - Pruefungen vor jeder Messung:
1 Tabellen beider Quellen gleich, Groessen und Kantenzahlen wie im Standard (316 / 197), Ankerwerte
2 Kodierer: Zufallsdaten -> Syndrom null, fuer alle sieben Schlitzgroessen von HNAP
3 Kette ohne Rauschen: Kodieren, Modulieren, Demodulieren, Dekodieren fehlerfrei (LDPC und Faltungskode)
4 Nullwort-Verfahren (verwuerfeltes Nullkodewort) gegen echte Daten: gleiche Blockfehlerrate bei einem Rauschwert
"""
import sys

import numpy as np

import conv27
import nrldpc
from qam import QAM

FAELLE = [(0, 2, 496, 1008, False), (1, 2, 744, 1008, True), (2, 4, 1000, 2016, False), (3, 4, 1496, 2016, True),
          (4, 6, 1504, 3024, False), (5, 6, 2256, 3024, True), (6, 8, 2008, 4032, False)]


def main():
    s1, s2, srs = sys.argv[1:4]
    T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    U = {1: nrldpc.lade_srsran(srs, 1), 2: nrldpc.lade_srsran(srs, 2)}
    fehler = 0
    for bg in (1, 2):
        gleich = bool((T[bg] == U[bg]).all())
        kanten = int((T[bg][0] >= 0).sum())
        soll = {1: 316, 2: 197}[bg]
        print("1 BG%d: Quellen gleich %s, Form %s, Kanten %d (Soll %d)" % (bg, gleich, T[bg].shape[1:], kanten, soll))
        fehler += (not gleich) + (kanten != soll)
        for s in range(1, 8):
            fehler += int(((T[bg][s] >= 0) != (T[bg][0] >= 0)).any())
    anker = (list(T[1][0, 0, :4]) == [250, 69, 226, 159]) and (list(T[2][0, 0, :4]) == [9, 117, 204, 26])
    print("1 Ankerwerte BG1 Zeile 0 = 250 69 226 159, BG2 Zeile 0 = 9 117 204 26: %s" % anker)
    fehler += not anker
    rng = np.random.default_rng(1)
    for mcs, qm, k, e, punkt in FAELLE:
        c = nrldpc.NRLDPC(T, k, e, qm)
        bits = rng.integers(0, 2, (8, k), dtype=np.uint8)
        cw = c.kodiere(bits)
        syn = c.syndrom_ok(cw.reshape(8, c.n_spalten, c.zc)).all()
        sys_ok = (cw[:, :k] == bits).all()
        q = QAM(qm)
        tx = c.sende(cw)
        y = q.moduliere(tx)
        llr = q.demoduliere(y, 0.01)
        dec, its, gut = c.dekodiere(llr)
        ldpc_ok = (dec == bits).all() and gut.all()
        cb = conv27.kodiere(bits, punkt)
        pad = (-cb.shape[1]) % qm
        cbp = np.concatenate([cb, np.zeros((8, pad), dtype=np.uint8)], axis=1)
        l2 = q.demoduliere(q.moduliere(cbp), 0.01)[:, : cb.shape[1]]
        conv_ok = (conv27.dekodiere(l2, k, punkt) == bits).all()
        print("2/3 MCS %d: BG%d Zc %3d, %2d Zeilen, Rate %.3f | Syndrom null %s, systematisch %s, LDPC rauschfrei %s (%d It.), "
              "Faltungskode %d Bit <= %d, rauschfrei %s" % (mcs, c.bg, c.zc, c.n_zeilen, k / e, syn, sys_ok, ldpc_ok, its.max(),
                                                        cb.shape[1], e, conv_ok))
        fehler += (not syn) + (not sys_ok) + (not ldpc_ok) + (not conv_ok) + (cb.shape[1] > e)
    # 4 Nullwort gegen echte Daten, MCS 5 bei 15,0 dB
    mcs, qm, k, e, punkt = FAELLE[5]
    c = nrldpc.NRLDPC(T, k, e, qm)
    q = QAM(qm)
    n0 = 10 ** (-15.0 / 10)
    B = 1500
    bits = rng.integers(0, 2, (B, k), dtype=np.uint8)
    tx = c.sende(c.kodiere(bits))
    y = q.moduliere(tx)
    y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
    dec, _, _ = c.dekodiere(q.demoduliere(y, n0))
    f_echt = int((dec != bits).any(axis=1).sum())
    s = rng.integers(0, 2, (B, e), dtype=np.uint8)
    y = q.moduliere(s)
    y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
    dec, _, _ = c.dekodiere(q.demoduliere(y, n0) * (1.0 - 2.0 * s))
    f_null = int(dec.any(axis=1).sum())
    sig = 3 * np.sqrt(max(f_echt, f_null, 1) * 2.0)
    print("4 MCS 5 bei 15,0 dB, %d Bloecke: Blockfehler echte Daten %d, Nullwort %d (zulaessige Differenz %.0f)" % (B, f_echt, f_null, sig))
    fehler += abs(f_echt - f_null) > sig
    print("SELBSTTEST %s (%d Befunde)" % ("BESTANDEN" if fehler == 0 else "NICHT BESTANDEN", fehler))
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
