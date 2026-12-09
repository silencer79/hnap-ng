#!/usr/bin/env python3
"""schlitz_messung.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] [nur=A,B,...] - Messungen am abgeschlossenen
Schlitz (schlitz.py) mit 5G-LDPC:
  A Blockfehler ueber Es/N0, echte Schaetzung gegen ideale Kanalkenntnis (Verlust der Schaetzung), 4 und 2 Piloten
  B Blockfehler ueber den Zeitversatz -5 ... +5 Abtastwerte bei Schwelle + 2 dB
  C Blockfehler ueber die Frequenzablage bei Schwelle + 2 dB
  D Genauigkeit der Schaetzer fuer Zeitlage und Frequenzablage ueber Es/N0
  E Zweiwegekanal (0 und 2 Abtastwerte, 0 / -6 dB, Zufallsphasen): echte Schaetzung mit Glaettung 5 und 3 gegen ideal
  S Selbstpruefung ohne Rauschen
"""
import os
import sys
import zlib
from multiprocessing import Pool

import numpy as np

import nrldpc
from fec_vergleich import schwelle
from qam import QAM
from schlitz import Schlitz, kanal

STUFEN = {"QPSK 1/2": (2, 0.5, 1.8), "64QAM 3/4": (6, 0.75, 15.6), "256QAM 3/4": (8, 0.75, 20.6)}
MAX_BLOECKE, ZIEL_FEHLER, STAPEL = 3000, 100, 250
_T = None


def _tab(s1, s2):
    global _T
    if _T is None:
        _T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    return _T


def punkt(a):
    """a = dict(stufe, n_pilot, glatt, esn0, versatz, cfo, wege, ideal, s1, s2, kennung)"""
    qm, rate, _ = STUFEN[a["stufe"]]
    sl = Schlitz(n_pilot=a["n_pilot"], glatt=a["glatt"])
    e = sl.zellen * qm
    k = int(rate * e) // 8 * 8
    kode = nrldpc.NRLDPC(_tab(a["s1"], a["s2"]), k, e, qm)
    q = QAM(qm)
    rng = np.random.default_rng([zlib.crc32(a["kennung"].encode()), int(round(a["esn0"] * 10)) + 1000, a["versatz"] + 50, int(a["cfo"])])
    fehler = bloecke = 0
    while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
        s = rng.integers(0, 2, (STAPEL, e), dtype=np.uint8)
        x = sl.sende(q.moduliere(s))
        r, hk = kanal(x, rng, a["esn0"], versatz=a["versatz"], cfo_hz=a["cfo"], wege=a["wege"], rueck=sl.rueck)
        if a["ideal"]:
            ent, n0z, _, _, _ = sl.empfange(r, h_ideal=hk, cfo_ideal=a["cfo"])
        else:
            ent, n0z, _, _, _ = sl.empfange(r)
        llr = q.demoduliere(ent, 1.0) / np.repeat(n0z, qm, axis=1).astype(np.float32)
        dec, _, _ = kode.dekodiere(llr * (1.0 - 2.0 * s))
        fehler += int(dec.any(axis=1).sum())
        bloecke += STAPEL
        if bloecke >= 2 * STAPEL and fehler == bloecke:
            break
    return a["kennung"], a["esn0"], a["versatz"], a["cfo"], bloecke, fehler, k


def schaetzer(a):
    sl = Schlitz(n_pilot=4)
    q = QAM(2)
    rng = np.random.default_rng([7, int(round(a["esn0"] * 10)) + 1000])
    s = rng.integers(0, 2, (2000, sl.zellen * 2), dtype=np.uint8)
    x = sl.sende(q.moduliere(s))
    r, _ = kanal(x, rng, a["esn0"], versatz=1, cfo_hz=300.0, rueck=sl.rueck)
    _, _, tau, f, n0 = sl.empfange(r)
    return a["esn0"], float(np.mean(tau - 1)), float(np.std(tau)), float(np.mean(f - 300.0)), float(np.std(f)), float(10 * np.log10(np.mean(n0)))


def selbst(s1, s2):
    ok = True
    for name, (qm, rate, _) in STUFEN.items():
        for npil in (4, 2):
            sl = Schlitz(n_pilot=npil)
            q = QAM(qm)
            rng = np.random.default_rng(3)
            e = sl.zellen * qm
            s = rng.integers(0, 2, (4, e), dtype=np.uint8)
            x = sl.sende(q.moduliere(s))
            p = float(np.mean(np.abs(x) ** 2))
            for versatz, cfo in ((0, 0.0), (2, 0.0), (-2, 0.0), (0, 700.0), (1, -1500.0)):
                r, hk = kanal(x, rng, 200.0, versatz=versatz, cfo_hz=cfo, rueck=sl.rueck)
                ent, n0z, tau, f, n0 = sl.empfange(r)
                hart = (q.demoduliere(ent, 1.0) < 0).astype(np.uint8)
                gut = bool((hart == s).all()) and abs(tau.mean() - versatz) < 0.02 and abs(f.mean() - cfo) < 2.0
                ok &= gut
                print("S %-10s %d Piloten, Versatz %+d, Ablage %+5.0f Hz: Bits fehlerfrei %s, Zeitlage %+.3f, Ablage %+.1f Hz, Sendeleistung %.3f" % (
                    name, npil, versatz, cfo, bool((hart == s).all()), tau.mean(), f.mean(), p))
    print("SELBSTPRUEFUNG %s" % ("BESTANDEN" if ok else "NICHT BESTANDEN"))
    return ok


def main():
    s1, s2, ziel = sys.argv[1:4]
    proz = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    nur = set((sys.argv[5].split("=")[1]).split(",")) if len(sys.argv) > 5 else set("ABCDES")
    os.makedirs(ziel, exist_ok=True)
    if "S" in nur and not selbst(s1, s2):
        return 1
    basis = dict(n_pilot=4, glatt=0, versatz=0, cfo=0.0, wege=None, ideal=False, s1=s1, s2=s2)
    auftr = []
    for name, (qm, rate, thr) in STUFEN.items():
        if "A" in nur:
            for es in np.arange(thr - 0.5, thr + 3.51, 0.5):
                auftr.append(dict(basis, stufe=name, esn0=float(es), kennung="A|%s|echt 4 Piloten" % name))
                auftr.append(dict(basis, stufe=name, esn0=float(es), ideal=True, kennung="A|%s|ideal" % name))
                auftr.append(dict(basis, stufe=name, esn0=float(es), n_pilot=2, kennung="A|%s|echt 2 Piloten" % name))
        if "B" in nur:
            for v in range(-5, 6):
                auftr.append(dict(basis, stufe=name, esn0=thr + 2.0, versatz=v, kennung="B|%s|Versatz" % name))
        if "C" in nur:
            for f in (0.0, 100.0, 300.0, 1000.0, 2000.0, 3500.0):
                auftr.append(dict(basis, stufe=name, esn0=thr + 2.0, cfo=f, kennung="C|%s|Ablage" % name))
    if "E" in nur:
        wege = [(0, 1.0), (2, 0.25)]
        for es in np.arange(15.0, 24.01, 1.0):
            for gl in (0, 5):
                auftr.append(dict(basis, stufe="64QAM 3/4", esn0=float(es), wege=wege, glatt=gl, kennung="E|64QAM 3/4|echt Glaettung %d" % gl))
            auftr.append(dict(basis, stufe="64QAM 3/4", esn0=float(es), wege=wege, ideal=True, kennung="E|64QAM 3/4|ideal"))
    erg = {}
    with Pool(proz) as pool:
        if "D" in nur:
            sch = pool.map(schaetzer, [dict(esn0=float(e)) for e in (-4, -2, 0, 2, 6, 10, 15, 20, 25)])
        else:
            sch = []
        with open(os.path.join(ziel, "schlitz.tsv"), "w") as tsv:
            tsv.write("kennung\tesn0_db\tversatz\tablage_hz\tbloecke\tfehler\tbler\tnutzlast_bit\n")
            for ken, es, v, f, b, fe, k in pool.imap_unordered(punkt, auftr):
                erg.setdefault(ken, []).append((es, v, f, b, fe, k))
                tsv.write("%s\t%.1f\t%d\t%.0f\t%d\t%d\t%.5f\t%d\n" % (ken, es, v, f, b, fe, fe / b, k))
                tsv.flush()
    with open(os.path.join(ziel, "schlitz.txt"), "w") as txt:
        def aus(z=""):
            print(z)
            txt.write(z + "\n")
        aus("A Es/N0 bei 1 % Blockfehlern (reines Rauschen): ideale Kanalkenntnis / echte Schaetzung 4 Piloten / 2 Piloten")
        for name in STUFEN:
            w = {}
            for art in ("ideal", "echt 4 Piloten", "echt 2 Piloten"):
                p = sorted(erg.get("A|%s|%s" % (name, art), []))
                w[art] = (schwelle([("x", 0, es, b, fe, 0) for es, _, _, b, fe, _ in p], 1e-2), p[0][5] if p else 0)
            if w["ideal"][1]:
                aus("  %-10s Nutzlast %4d / %4d Bit: %6.2f dB / %6.2f dB (Verlust %.2f dB) / %6.2f dB (Verlust %.2f dB)" % (
                    name, w["echt 4 Piloten"][1], w["echt 2 Piloten"][1], w["ideal"][0], w["echt 4 Piloten"][0],
                    w["echt 4 Piloten"][0] - w["ideal"][0], w["echt 2 Piloten"][0], w["echt 2 Piloten"][0] - w["ideal"][0]))
        aus("B Blockfehlerrate ueber den Zeitversatz (Abtastwerte, positiv = spaeter), Schwelle + 2 dB")
        for name in STUFEN:
            p = sorted(erg.get("B|%s|Versatz" % name, []), key=lambda r: r[1])
            if p:
                aus("  %-10s " % name + "  ".join("%+d: %.3f" % (v, fe / b) for _, v, _, b, fe, _ in p))
        aus("C Blockfehlerrate ueber die Frequenzablage (Hz), Schwelle + 2 dB")
        for name in STUFEN:
            p = sorted(erg.get("C|%s|Ablage" % name, []), key=lambda r: r[2])
            if p:
                aus("  %-10s " % name + "  ".join("%.0f: %.3f" % (f, fe / b) for _, _, f, b, fe, _ in p))
        aus("D Schaetzer (2000 Schlitze je Punkt, Versatz +1, Ablage 300 Hz): Es/N0 | Zeitlage Fehler Mittel / Streuung (Abtastwerte) | Ablage Fehler Mittel / Streuung (Hz) | geschaetztes Rauschen (dB)")
        for es, tm, ts, fm, fs, n0 in sch:
            aus("  %5.1f dB | %+.3f / %.3f | %+7.1f / %6.1f | %6.1f" % (es, tm, ts, fm, fs, n0))
        aus("E Zweiwegekanal, 64QAM 3/4: Blockfehlerrate ueber Es/N0 (ideal / Schaetzung im Verzoegerungsbereich / alte Glaettung ueber 5 Traeger)")
        for es in sorted({r[0] for r in erg.get("E|64QAM 3/4|ideal", [])}):
            z = []
            for art in ("ideal", "echt Glaettung 0", "echt Glaettung 5"):
                r = [x for x in erg.get("E|64QAM 3/4|%s" % art, []) if x[0] == es]
                z.append("%.3f" % (r[0][4] / r[0][3]) if r else "-")
            aus("  %5.1f dB: %s" % (es, " / ".join(z)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
