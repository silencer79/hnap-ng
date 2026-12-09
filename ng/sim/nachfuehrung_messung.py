#!/usr/bin/env python3
"""nachfuehrung_messung.py SIONNA_BG1.csv SIONNA_BG2.csv AUSGABEORDNER [PROZESSE] - was bringt Vorwissen aus frueheren
Schlitzen (nachfuehrung.py)? Je Verbindung T = 14 Schlitze nacheinander: gleiche Ablage (je Verbindung gleichverteilt
+-400 Hz), ruhender Kanal (ein Weg), je Schlitz neue Daten, neues Rauschen und eine freie gemeinsame Phase. Die ersten
8 Schlitze schwingen ein, gezaehlt werden die Blockfehler der Schlitze 9 ... 14. Reines Rauschen, 520 Datenzellen.
Faelle: f   Ablage nachgefuehrt, Phasengerade je Schlitz          fb   Ablage nachgefuehrt, nur Achsenabschnitt
        fk  Ablage und Kanal (Gewicht 1/4), Phasengerade            fkb  Ablage und Kanal, nur Achsenabschnitt
Vergleich: A ohne Vorwissen und I alles bekannt aus leiter.tsv. Ergebnis: nachfuehrung.txt, nachfuehrung.tsv.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

import nachfuehrung
import nrldpc
import stufen
from fec_vergleich import schwelle
from leiter_messung import ENDE_BLER, START, ZIEL_FEHLER
from qam import QAM
from schlitz import Schlitz, kanal

STUFEN = (0, 1, 2, 5, 10, 14)
FAELLE = {"f": (False, True), "fb": (False, False), "fk": (True, True), "fkb": (True, False)}
T, EIN, VERB, MAX_BLOECKE = 14, 8, 250, 4500
_T = None


def kurve(a):
    global _T
    nr, fall, s1, s2 = a
    if _T is None:
        _T = {1: nrldpc.lade_sionna(s1, 1), 2: nrldpc.lade_sionna(s2, 2)}
    mitteln, gerade = FAELLE[fall]
    qm, k, e = stufen.groessen(nr)
    sl = Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
    kode = nrldpc.NRLDPC(_T, k, e, qm)
    q = QAM(qm)
    esn0 = float(np.floor((START[nr] - 0.5) * 2) / 2)
    aus = []
    while True:
        rng = np.random.default_rng([nr, 20 + list(FAELLE).index(fall), int(round(esn0 * 10)) + 1000])
        fehler = bloecke = 0
        rest2 = 0.0
        while bloecke < MAX_BLOECKE and fehler < ZIEL_FEHLER:
            cfo = rng.uniform(-400.0, 400.0, VERB)
            ktx = nachfuehrung.Kontext(VERB, len(sl.gerade))
            for t in range(T):
                s = rng.integers(0, 2, (VERB, e), dtype=np.uint8)
                x = sl.sende(q.moduliere(s))
                r, _ = kanal(x, rng, esn0, cfo_hz=cfo, rueck=sl.rueck, n_seite=stufen.N_SEITE)
                r = r * np.exp(2j * np.pi * rng.random(VERB))[:, None]
                df_vor = ktx.df.copy()
                ent, n0z, _ = nachfuehrung.empfange(sl, r, ktx, kanal_mitteln=mitteln, gerade=gerade)
                if t < EIN:
                    continue
                rest2 += float(np.median(np.abs(df_vor - cfo))) / (T - EIN)
                llr = q.demoduliere(ent, 1.0) / np.repeat(n0z, qm, axis=1).astype(np.float32)
                dec, _, _ = kode.dekodiere(llr * (1.0 - 2.0 * s))
                fehler += int(dec.any(axis=1).sum())
                bloecke += VERB
            if fehler == bloecke:
                break
        aus.append(("x", nr, esn0, bloecke, fehler, rest2 / (bloecke / (VERB * (T - EIN)))))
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
    with Pool(proz) as pool, open(os.path.join(ziel, "nachfuehrung.tsv"), "w") as tsv:
        tsv.write("nr\tfall\tesn0_db\tbloecke\tfehler\tbler\trestablage_hz_median\n")
        for nr, fall, kv in pool.imap_unordered(kurve, auftr):
            erg[(nr, fall)] = kv
            for _, _, es, b, f, rh in kv:
                tsv.write("%d\t%s\t%.1f\t%d\t%d\t%.5f\t%.1f\n" % (nr, fall, es, b, f, f / b, rh))
            tsv.flush()
    with open(os.path.join(ziel, "nachfuehrung.txt"), "w") as txt:
        def aus(z=""):
            print(z)
            txt.write(z + "\n")
        aus("Nachfuehrung ueber mehrere Schlitze (nachfuehrung.py), 44 Traeger, 520 Zellen, reines Rauschen, ruhender Kanal:")
        aus("Es/N0 bei 1 % Blockfehlern. A ohne Vorwissen, I alles bekannt (leiter.txt); f Ablage nachgefuehrt, k Kanal")
        aus("gemittelt (Gewicht 1/4), b nur Achsenabschnitt statt Phasengerade. Rest = verbleibender Verlust gegen I,")
        aus("Ablage = Median des Betrags der Restablage vor dem Schlitz am Punkt naechst 1 % (bester Fall).")
        aus("Nr Stufe       |     A       f      fb      fk     fkb       I   | Gewinn bester Fall  Rest  bester Fall  Ablage")
        for nr in STUFEN:
            t = {f: schwelle(erg[(nr, f)], 1e-2) for f in ["A", "I"] + list(FAELLE)}
            best = min(FAELLE, key=lambda f: t[f])
            p = min(erg[(nr, best)], key=lambda r: abs(np.log10(max(r[4], 0.5) / r[3]) + 2))
            aus("%2d %-11s | %6.2f  %6.2f  %6.2f  %6.2f  %6.2f  %6.2f |       %4.2f dB      %4.2f dB   %-4s      %4.1f Hz" % (
                nr, stufen.STUFEN[nr][2], t["A"], t["f"], t["fb"], t["fk"], t["fkb"], t["I"],
                t["A"] - t[best], t[best] - t["I"], best, p[5]))


if __name__ == "__main__":
    main()
