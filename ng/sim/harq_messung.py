#!/usr/bin/env python3
"""harq_messung.py – Wiederholung mit Zusatzredundanz (HARQ) für den 5G-LDPC-Kode im HNAP-Schlitz (504 Datenzellen).

  harq_messung.py --selbsttest [PROZESSE]                    Prüfungen a, b, c (siehe selbsttest())
  harq_messung.py messen STUFE [PROZESSE] [NMAX] [VON BIS]   STUFE = qpsk12 | 64qam34 | 256qam56; ganze dB von VON bis
                                                             BIS (Vorgabe Schwelle−9 … Schwelle+1); trägt die Punkte
                                                             in ergebnis/harq.tsv ein (gleiche Punkte werden ersetzt)
  harq_messung.py verfeinern STUFE [PROZESSE] [NMAX] [SCHRITT [VON BIS]] [liste]
                                                             misst jedes 1-dB-Intervall, in dem eine Restfehlerkurve
                                                             1 % kreuzt, in Schritten SCHRITT (Vorgabe 0,5 dB) nach,
                                                             wahlweise nur Punkte von VON bis BIS; mit „liste“ nur die
                                                             Punkte anzeigen
  harq_messung.py auswerten                                  ergebnis/harq.tsv -> ergebnis/harq.txt
  harq_messung.py punkt STUFE ES/N0 NMIN NMAX                Einzelpunkt (Zeitmessung)

Stufen wie in stufenleiter.py: E = 504*Qm Kodebits, Nutzlast K = int(Rate*E)//8*8. Kanal AWGN, Es/N0 je Zelle wie in
fec_vergleich.py (mittlere Symbolenergie 1, komplexes Rauschen der Leistung N0, Max-Log-Softwerte).
Verfahren: Zusatzredundanz „IR“ (Redundanzversionen 0, 2, 3, 1) und reine Wiederholung „Wdh“ (0, 0, 0, 0, Chase);
der Empfänger addiert die Softwerte aller bisherigen Sendungen im Kodebit-Puffer (harq.HARQLDPC).

Ablauf je Punkt: je Block ein zufälliges Bitmuster über alle Kodebit-Positionen (verwürfeltes Nullkodewort wie in
fec_vergleich.py; dieselbe Position trägt in jeder Sendung dasselbe Bit, bei Chase also auch dasselbe QAM-Symbol),
je Sendung eigenes Rauschen. Nach Sendung n wird nur dekodiert, wenn alle früheren Versuche gescheitert sind
(Quittung = Nutzdaten fehlerfrei, d. h. ideale Prüfsumme). Restfehler nach n Sendungen = Anteil der Blöcke, die nach
n Sendungen noch nicht fehlerfrei vorliegen. Beide Verfahren sehen dieselben Bitmuster und Rauschwerte (gemeinsame
Zufallszahlen); die Erstsendung ist deshalb in beiden gleich und wird nur einmal dekodiert.
Mittlere Zahl der Sendungen  E[N] = 1 + R1 + R2 + R3 (höchstens 4 Sendungen),
gelieferte Nutzlast je Schlitz = K/8 * (1 − R4) / E[N] Byte; ohne Wiederholung: K/8 * (1 − R1).
"""
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import harq
import nrldpc
from qam import QAM

HIER = os.path.dirname(os.path.abspath(__file__))
BG1 = os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg1.csv")
BG2 = os.path.join(HIER, "..", "ext", "sionna_bg", "5G_bg2.csv")
ERGEBNIS = os.path.join(HIER, "ergebnis")
TSV = os.path.join(ERGEBNIS, "harq.tsv")
TXT = os.path.join(ERGEBNIS, "harq.txt")

ZELLEN = 504
#            Name          Qm  Rate  Schwelle Erstsendung (1 %) und Fundstelle
STUFEN = {"qpsk12": ("QPSK 1/2", 2, 1 / 2, 1.80, "ergebnis/stufenleiter.txt:4"),
          "64qam34": ("64QAM 3/4", 6, 3 / 4, 15.64, "ergebnis/stufenleiter.txt:13"),
          "256qam56": ("256QAM 5/6", 8, 5 / 6, 22.49, "ergebnis/stufenleiter.txt:17")}
VERFAHREN = {"IR": (0, 2, 3, 1), "Wdh": (0, 0, 0, 0)}
B = 250                    # Blöcke je Stapel
ZIEL_FEHLER = 100          # genug, wenn jede Restfehlerzahl mindestens so groß ist
N_MIN = 1000               # sonst mindestens so viele Blöcke
FENSTER = (0.002, 0.1)     # Restfehlerrate in diesem Bereich und < 100 Fehler: weiter bis NMAX (1-%-Übergang)
ZEIT_MAX = 200             # nach NMIN Blöcken einen Punkt nach so vielen Sekunden beenden (Laufzeit begrenzen)
ZIEL = 1e-2

_T = None
_KODE = {}


def tabellen():
    global _T
    if _T is None:
        _T = {1: nrldpc.lade_sionna(BG1, 1), 2: nrldpc.lade_sionna(BG2, 2)}
    return _T


def groessen(stufe):
    _, qm, rate, _, _ = STUFEN[stufe]
    e = ZELLEN * qm
    return qm, int(rate * e) // 8 * 8, e


def kode(stufe):
    if stufe not in _KODE:
        qm, k, e = groessen(stufe)
        _KODE[stufe] = harq.HARQLDPC(tabellen(), k, e, qm)
    return _KODE[stufe]


def genug(rest, bloecke, n_min, n_max):
    if bloecke == 0:
        return False
    if bloecke >= n_max:
        return True
    for r in rest.values():
        for f in r:
            if f >= ZIEL_FEHLER:
                continue
            if bloecke < n_min:
                return False
            if FENSTER[0] <= f / bloecke < FENSTER[1]:
                return False
    return True


def punkt(auftrag):
    """(stufe, Es/N0 in dB, Mindestblöcke, Höchstblöcke) -> Ergebnis beider Verfahren"""
    stufe, esn0, n_min, n_max = auftrag
    t0 = time.time()
    qm, _, _ = groessen(stufe)
    h = kode(stufe)
    q = QAM(qm)
    n0 = 10 ** (-esn0 / 10)
    rng = np.random.default_rng([qm, int(round(esn0 * 100)) + 100000, 4711])
    namen = list(VERFAHREN)
    zeilen = {v: [h.zeilen(VERFAHREN[v][: n + 1]) for n in range(4)] for v in namen}
    rest = {v: np.zeros(4, dtype=np.int64) for v in namen}
    it_summe = {v: np.zeros(4) for v in namen}
    dek = {v: np.zeros(4, dtype=np.int64) for v in namen}
    nsym = h.e // qm
    bloecke = 0
    while not genug(rest, bloecke, n_min, n_max) and not (bloecke >= n_min and time.time() - t0 > ZEIT_MAX):
        w = rng.integers(0, 2, (B, h.n_spalten * h.zc), dtype=np.uint8)
        rausch = np.sqrt(n0 / 2) * (rng.standard_normal((4, B, nsym)) + 1j * rng.standard_normal((4, B, nsym)))
        offen = {v: np.arange(B) for v in namen}
        puffer = {v: h.neuer_puffer(B) for v in namen}
        for n in range(4):
            gemeinsam = {}
            for v in namen:
                a = offen[v]
                rvs = VERFAHREN[v][: n + 1]
                if len(a):
                    g = gemeinsam.get(rvs)
                    if g is not None and np.array_equal(g[0], a):          # gleiche Vorgeschichte: Ergebnis übernehmen
                        _, p, ok, it = g
                    else:
                        rv = rvs[-1]
                        bits = h.sende_rv(w[a], rv)
                        y = q.moduliere(bits) + rausch[n, a]
                        llr = q.demoduliere(y, n0) * (1.0 - 2.0 * bits)
                        p = puffer[v][a]
                        h.addiere(p, llr, rv)
                        dec, it, _ = h.dekodiere_puffer(p, zeilen[v][n])
                        ok = ~dec.any(axis=1)
                        gemeinsam[rvs] = (a, p, ok, it)
                    puffer[v][a] = p
                    it_summe[v][n] += float(it.sum())
                    dek[v][n] += len(a)
                    offen[v] = a[~ok]
                rest[v][n] += len(offen[v])
        bloecke += B
    return {"stufe": stufe, "esn0": float(esn0), "bloecke": bloecke, "rest": {v: rest[v].tolist() for v in namen},
            "iter": {v: [it_summe[v][n] / dek[v][n] if dek[v][n] else 0.0 for n in range(4)] for v in namen},
            "sek": time.time() - t0}


def kennwerte(rest, bloecke, k):
    r = [f / bloecke for f in rest]
    en = 1 + r[0] + r[1] + r[2]
    return r, en, k / 8 * (1 - r[3]) / en, k / 8 * (1 - r[0])


def zeile_text(e):
    t = "%-8s %6.2f dB %6d Bl. |" % (e["stufe"], e["esn0"], e["bloecke"])
    for v in VERFAHREN:
        t += " %s R1..4 %s |" % (v, " ".join("%.4f" % (f / e["bloecke"]) for f in e["rest"][v]))
    return t + " %.0f s" % e["sek"]


# ---------------------------------------------------------------------------------------------------- Selbstprüfung
def auswahl_nach_norm(h, rv):
    """Bitauswahl wörtlich nach TS 38.212 §5.4.2.1 (Schleife), unabhängig von harq.HARQLDPC"""
    zc = h.zc
    fuell = set(range(h.k_nutz, h.k))                       # Positionen im Kodewort c
    aus = []
    k = j = 0
    while k < h.e:
        d = (h.k0[rv] + j) % h.ncb
        if d + 2 * zc not in fuell:
            aus.append(d + 2 * zc)
            k += 1
        j += 1
    return np.array(aus)


def selbsttest(proz):
    import fec_vergleich
    befunde = 0
    rng = np.random.default_rng(11)
    print("a) echte Zufallsdaten, Kodierer über den ganzen Basisgraphen, Bitauswahl je Redundanzversion, rauschfrei")
    for stufe, (name, qm, rate, s1, _) in STUFEN.items():
        h = kode(stufe)
        q = QAM(qm)
        bits = rng.integers(0, 2, (16, h.k_nutz), dtype=np.uint8)
        cw = h.kodiere(bits)
        syn = bool(h.syndrom_ok_zeilen(cw.astype(bool), range(h.n_zeilen)).all())
        sysok = bool((cw[:, : h.k_nutz] == bits).all())
        norm = all(np.array_equal(auswahl_nach_norm(h, rv), h.sel_rv[rv]) for rv in range(4))
        fuell = all(not ((s >= h.k_nutz) & (s < h.k)).any() for s in h.sel_rv)
        abdeckung = len(np.unique(np.concatenate(h.sel_rv)))
        print("   %-10s BG%d Zc %3d K %4d E %4d Ncb %5d Ring %5d k0 %s | Syndrom aller %d Zeilen null %s, systematisch %s, "
              "Auswahl = Norm-Schleife %s, keine Füllbits %s, rv0–3 decken %d von %d Ringbits"
              % (name, h.bg, h.zc, h.k_nutz, h.e, h.ncb, h.ring_laenge, h.k0, h.n_zeilen, syn, sysok, norm, fuell,
                 abdeckung, h.ring_laenge))
        befunde += (not syn) + (not sysok) + (not norm) + (not fuell)
        allein = []
        for rv in range(4):
            tx = h.sende_rv(cw, rv)
            p = h.neuer_puffer(16)
            h.addiere(p, q.demoduliere(q.moduliere(tx), 0.01), rv)
            dec, its, _ = h.dekodiere_puffer(p, h.zeilen([rv]))
            allein.append(bool((dec == bits).all()))
        print("      einzeln rauschfrei fehlerfrei: rv0 %s, rv1 %s, rv2 %s, rv3 %s (Pflicht nur rv0; rv1 und rv2 enthalten "
              "bei hoher Rate zu wenig Systembits)" % tuple(allein))
        befunde += not allein[0]
        for v, rvs in VERFAHREN.items():
            p = h.neuer_puffer(16)
            erg = []
            for n, rv in enumerate(rvs):
                tx = h.sende_rv(cw, rv)
                h.addiere(p, q.demoduliere(q.moduliere(tx), 0.01), rv)
                dec, its, gut = h.dekodiere_puffer(p, h.zeilen(rvs[: n + 1]))
                erg.append(bool((dec == bits).all() and gut.all()))
            print("      %-3s nach 1/2/3/4 Sendungen rauschfrei fehlerfrei: %s, benutzte Zeilen %s"
                  % (v, erg, [len(h.zeilen(rvs[: n + 1])) for n in range(4)]))
            befunde += not all(erg)

    print("b) rv0 allein gegen nrldpc.NRLDPC")
    pruef_es = {"qpsk12": 1.5, "64qam34": 15.5, "256qam56": 22.0}     # Punkte aus ergebnis/stufenleiter.tsv
    for stufe, es in pruef_es.items():                                  # bitgleich bei gleichen Softwerten
        qm, k, e = groessen(stufe)
        h = kode(stufe)
        c = nrldpc.NRLDPC(tabellen(), k, e, qm)
        q = QAM(qm)
        n0 = 10 ** (-es / 10)
        s = rng.integers(0, 2, (256, e), dtype=np.uint8)
        y = q.moduliere(s)
        y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
        llr = q.demoduliere(y, n0) * (1.0 - 2.0 * s)
        d1, i1, g1 = c.dekodiere(llr)
        p = h.neuer_puffer(256)
        h.addiere(p, llr, 0)
        d2, i2, g2 = h.dekodiere_puffer(p, h.zeilen([0]))
        gleich = bool((d1 == d2).all() and (i1 == i2).all() and (g1 == g2).all())
        print("   %-10s %.1f dB, 256 Blöcke, gleiche Softwerte: Daten, Iterationen, Syndrom bitgleich %s (%d Blockfehler)"
              % (STUFEN[stufe][0], es, gleich, int(d1.any(axis=1).sum())))
        befunde += not gleich
    auftraege_h = [(st, es, 2000, 2000) for st, es in pruef_es.items()]
    auftraege_c = [(st, es - 10 * np.log10(2), 3000, 3000) for st, es in pruef_es.items()]
    auftraege_r = []
    for i, (st, es) in enumerate(pruef_es.items()):
        qm, k, e = groessen(st)
        auftraege_r.append(("ldpc", 900 + i, qm, k, e, False, es, BG1, BG2))
    with Pool(proz) as pool:
        r_h = pool.map(punkt, auftraege_h + auftraege_c, chunksize=1)
        r_r = pool.map(fec_vergleich.punkt, auftraege_r, chunksize=1)
    for (st, es), eh, er in zip(pruef_es.items(), r_h[:3], r_r):
        f1, n1 = eh["rest"]["IR"][0], eh["bloecke"]
        f2, n2 = er[4], er[3]
        p1, p2 = f1 / n1, f2 / n2
        sig = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
        ok = abs(p1 - p2) <= 3 * sig
        print("   %-10s %.1f dB, eigene Zufallszahlen: harq %d/%d = %.4f, nrldpc (fec_vergleich.punkt) %d/%d = %.4f, "
              "Differenz %.4f, 3 Sigma %.4f -> %s" % (STUFEN[st][0], es, f1, n1, p1, f2, n2, p2, p1 - p2, 3 * sig,
                                                       "gleich" if ok else "ABWEICHUNG"))
        befunde += not ok
    print("c) zwei gleiche Sendungen (Chase) gegen eine Sendung bei 3,01 dB mehr")
    for (st, es), eh, ec in zip(pruef_es.items(), r_h[:3], r_h[3:]):
        f1, n1 = eh["rest"]["IR"][0], eh["bloecke"]
        f2, n2 = ec["rest"]["Wdh"][1], ec["bloecke"]
        p1, p2 = f1 / n1, f2 / n2
        sig = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
        ok = abs(p1 - p2) <= 3 * sig
        pflicht = st == "qpsk12"
        print("   %-10s 1 Sendung bei %.2f dB: %d/%d = %.4f | 2 Sendungen rv0+rv0 bei %.2f dB: %d/%d = %.4f | "
              "Differenz %.4f, 3 Sigma %.4f -> %s%s" % (STUFEN[st][0], es, f1, n1, p1, ec["esn0"], f2, n2, p2, p2 - p1,
                                                        3 * sig, "gleich" if ok else "ABWEICHUNG",
                                                        " (Pflicht: bei QPSK ist die Softwert-Addition exakt eine "
                                                        "Symbolmittelung)" if pflicht else
                                                        " (nur Hinweis: bei 16QAM und höher ist die Addition von "
                                                        "Softwerten je Bit schlechter als eine Symbolmittelung)"))
        if pflicht:
            befunde += not ok
    print("SELBSTTEST %s (%d Befunde)" % ("BESTANDEN" if befunde == 0 else "NICHT BESTANDEN", befunde))
    return 1 if befunde else 0


# ---------------------------------------------------------------------------------------------------- Messung
def lies_tsv():
    if not os.path.exists(TSV):
        return []
    with open(TSV, encoding="utf-8") as f:
        kopf = f.readline().rstrip("\n").split("\t")
        return [dict(zip(kopf, z.rstrip("\n").split("\t"))) for z in f if z.strip()]


SPALTEN = ["stufe", "esn0_db", "verfahren", "bloecke", "rest1", "rest2", "rest3", "rest4", "bler1", "bler2", "bler3",
           "bler4", "mittlere_sendungen", "nutzlast_byte", "durchsatz_byte_je_schlitz", "erstsendung_byte_je_schlitz",
           "iter1", "iter2", "iter3", "iter4", "sekunden"]


def schreibe_tsv(stufe, ergebnisse):
    alt = [z for z in lies_tsv() if z["stufe"] != stufe]
    _, k, _ = groessen(stufe)
    neu = []
    for e in ergebnisse:
        for v in VERFAHREN:
            r, en, d, d1 = kennwerte(e["rest"][v], e["bloecke"], k)
            z = {"stufe": stufe, "esn0_db": "%.2f" % e["esn0"], "verfahren": v, "bloecke": str(e["bloecke"])}
            for n in range(4):
                z["rest%d" % (n + 1)] = str(e["rest"][v][n])
                z["bler%d" % (n + 1)] = "%.6f" % r[n]
                z["iter%d" % (n + 1)] = "%.2f" % e["iter"][v][n]
            z.update({"mittlere_sendungen": "%.4f" % en, "nutzlast_byte": str(k // 8),
                      "durchsatz_byte_je_schlitz": "%.3f" % d, "erstsendung_byte_je_schlitz": "%.3f" % d1,
                      "sekunden": "%.0f" % e["sek"]})
            neu.append(z)
    alle = alt + neu
    reihenfolge = list(STUFEN)
    alle.sort(key=lambda z: (reihenfolge.index(z["stufe"]), z["verfahren"], float(z["esn0_db"])))
    os.makedirs(ERGEBNIS, exist_ok=True)
    with open(TSV + ".neu", "w", encoding="utf-8") as f:
        f.write("\t".join(SPALTEN) + "\n")
        for z in alle:
            f.write("\t".join(z[s] for s in SPALTEN) + "\n")
    os.replace(TSV + ".neu", TSV)


def uebergaenge(erg):
    """Es/N0-Paare im Abstand von etwa 1 dB, zwischen denen eine Restfehlerkurve 1 % kreuzt"""
    xs = sorted(erg)
    paare = set()
    for v in VERFAHREN:
        for n in range(4):
            for a, b in zip(xs, xs[1:]):
                pa = max(erg[a]["rest"][v][n], 0.5) / erg[a]["bloecke"]
                pb = max(erg[b]["rest"][v][n], 0.5) / erg[b]["bloecke"]
                if pa >= ZIEL > pb and b - a > 0.75:
                    paare.add((a, b))
    return sorted(paare)


def tsv_punkte(stufe):
    """Punkte einer Stufe aus harq.tsv im Format von punkt()"""
    erg = {}
    for z in lies_tsv():
        if z["stufe"] != stufe:
            continue
        x = float(z["esn0_db"])
        e = erg.setdefault(x, {"stufe": stufe, "esn0": x, "bloecke": int(z["bloecke"]), "rest": {}, "iter": {},
                               "sek": float(z["sekunden"])})
        e["rest"][z["verfahren"]] = [int(z["rest%d" % n]) for n in range(1, 5)]
        e["iter"][z["verfahren"]] = [float(z["iter%d" % n]) for n in range(1, 5)]
    return erg


def lauf(stufe, punkte, proz, n_max):
    name, qm, rate, s1, quelle = STUFEN[stufe]
    print("Stufe %s, Schwelle Erstsendung %.2f dB (%s); Punkte %s; %d Prozesse, NMIN %d, NMAX %d, Zeitgrenze je Punkt "
          "%d s" % (name, s1, quelle, punkte, proz, N_MIN, n_max, ZEIT_MAX), flush=True)
    t0 = time.time()
    erg = tsv_punkte(stufe)
    with Pool(proz) as pool:
        for e in pool.imap_unordered(punkt, [(stufe, float(x), N_MIN, n_max) for x in punkte], chunksize=1):
            erg[e["esn0"]] = e
            print(zeile_text(e), flush=True)
    schreibe_tsv(stufe, [erg[x] for x in sorted(erg)])
    print("fertig nach %.0f s, %d Punkte der Stufe in %s" % (time.time() - t0, len(erg), TSV), flush=True)
    tief = min(erg)
    r4 = erg[tief]["rest"]["IR"][3] / erg[tief]["bloecke"]
    print("Hinweis: tiefster Punkt %.2f dB, IR-Restfehler nach 4 Sendungen dort %.4f%s" % (
        tief, r4, " -> Raster nach unten erweitern" if r4 < 0.1 else ""), flush=True)


def messen(stufe, proz, n_max, von=None, bis=None):
    s1 = STUFEN[stufe][3]
    von = round(s1 - 9) if von is None else von
    bis = round(s1 + 1) if bis is None else bis
    lauf(stufe, list(range(von, bis + 1)), proz, n_max)


def verfeinern(stufe, proz, n_max, schritt=0.5, nur_liste=False, von=-99.0, bis=99.0):
    erg = tsv_punkte(stufe)
    neu = set()
    for a, b in uebergaenge(erg):
        x = a + schritt
        while x < b - 1e-9:
            neu.add(round(x, 2))
            x += schritt
    neu = sorted(x for x in neu - set(erg) if von <= x <= bis)
    if nur_liste:
        print("%s: Übergänge %s -> neue Punkte %s" % (stufe, uebergaenge(erg), neu))
        return
    lauf(stufe, neu, proz, n_max)


# ---------------------------------------------------------------------------------------------------- Auswertung
def schwelle(pkt, ziel=ZIEL):
    """pkt = [(Es/N0, Fehler, Blöcke)] aufsteigend -> Es/N0 beim Schnitt mit ziel (linear in log10), sonst nan"""
    p = [(x, max(f, 0.5) / b) for x, f, b in pkt]                 # kein Fehler: halber Fehler als Ersatzwert
    for (e0, b0), (e1, b1) in zip(p, p[1:]):
        if b0 >= ziel > b1:
            return e0 + (np.log10(ziel) - np.log10(b0)) / (np.log10(b1) - np.log10(b0)) * (e1 - e0)
    return float("nan")


def lies_stufenleiter():
    """Erststufen aus ergebnis/stufenleiter.txt: [(Name, Nutzlast Byte, Bit/Zelle, Es/N0 bei 1 %, Abstand, Zeile)]"""
    aus = []
    try:
        with open(os.path.join(ERGEBNIS, "stufenleiter.txt"), encoding="utf-8") as f:
            for nr, z in enumerate(f, 1):
                t = z.split("|")
                if nr == 1 or len(t) < 4:
                    continue
                try:
                    links = t[0].split()
                    aus.append(("%s %s" % (links[0], links[1]), int(links[2]), float(links[4]),
                                float(t[1].split()[0]), float(t[3].split()[0]), nr))
                except (ValueError, IndexError):
                    continue
    except OSError:
        pass
    return aus


def dbz(x):
    return "   –   " if np.isnan(x) else "%6.2f" % x


def auswerten():
    zeilen = lies_tsv()
    daten = {}
    for z in zeilen:
        daten.setdefault((z["stufe"], z["verfahren"]), []).append(z)
    for v in daten.values():
        v.sort(key=lambda z: float(z["esn0_db"]))
    bl = [int(z["bloecke"]) for z in zeilen]
    out = []
    w = out.append
    w("HARQ für den 5G-LDPC-Kode im HNAP-Schlitz (504 Datenzellen, AWGN) – erzeugt von harq_messung.py auswerten")
    w("Rohdaten: ng/sim/ergebnis/harq.tsv; Protokolle: ng/sim/ergebnis/harq_*.log (Selbstprüfung: harq_selbsttest.log)")
    w("Verfahren: IR  = Zusatzredundanz, Redundanzversionen 0,2,3,1 (TS 38.212 §5.4.2.1, Ncb = N ohne Begrenzung);")
    w("           Wdh = reine Wiederholung 0,0,0,0 (Chase). Der Empfänger addiert die Softwerte im Kodebit-Puffer.")
    w("Decoder: geschichtetes normiertes Min-Sum, 20 Iterationen, alpha 0,8 (wertgleich zu nrldpc.py). Quittung =")
    w("Nutzdaten fehlerfrei (ideale Prüfsumme). Restfehler Rn = Anteil der Blöcke, die nach n Sendungen noch fehlen.")
    w("Messraster 1 dB, an den 1-%-Übergängen in 0,25-dB-Schritten verfeinert; Schwellen linear in log10(Rn) zwischen")
    w("Nachbarpunkten interpoliert. Je Punkt mindestens 1000 Blöcke oder 100 Restfehler nach jeder Sendungszahl, nahe")
    w("1 %% bis 3000 Blöcke bzw. 200 s; %d Punkte, %d bis %d Blöcke je Punkt, zusammen %d Blöcke."
      % (len(zeilen) // 2, min(bl), max(bl), sum(bl) // 2))
    w("")
    w("(a) Es/N0 für 1 % Restfehler nach n Sendungen")
    w("Stufe       Nutzlast | Verf. |   n=1      n=2      n=3      n=4    | n=1 laut Stufenleiter")
    schw = {}
    for stufe, (name, qm, rate, s1, quelle) in STUFEN.items():
        _, k, _ = groessen(stufe)
        for v in VERFAHREN:
            pk = daten.get((stufe, v))
            if not pk:
                continue
            s = [schwelle([(float(z["esn0_db"]), int(z["rest%d" % (n + 1)]), int(z["bloecke"])) for z in pk])
                 for n in range(4)]
            schw[(stufe, v)] = s
            w("%-10s %4d Byte | %-5s | %s | %.2f dB (%s), Differenz %+.2f dB"
              % (name, k // 8, v, "  ".join("%s dB" % dbz(x) for x in s)[:], s1, quelle, s[0] - s1))
    abw = [abs(schw[(st, "IR")][0] - STUFEN[st][3]) for st in STUFEN if (st, "IR") in schw]
    if abw:
        w("Unsicherheit (Schätzung): die Erstsendungs-Schwellen weichen um höchstens %.2f dB von stufenleiter.txt ab"
          % max(abw))
        w("(dort andere Zufallszahlen und 0,5-dB-Raster); die übrigen Schwellen sind gleich gewonnen (0,25-dB-Raster,")
        w("ähnlich steile Kurven), für sie wird dieselbe Größenordnung angenommen, etwa ±0,05 dB.")
    w("")
    w("(b) Gewinne in dB (positiv = weniger Es/N0 nötig)")
    w("Stufe      | IR gegen Wdh       | IR gegen Erstsendung | Wdh gegen Erstsendung | IR gegen 10·log10(n) | Wdh-Verlust")
    w("           | n=2   n=3   n=4    | n=2   n=3   n=4      | n=2   n=3   n=4       | n=2   n=3   n=4      | n=2  n=3  n=4")
    for stufe, (name, *_r) in STUFEN.items():
        if (stufe, "IR") not in schw or (stufe, "Wdh") not in schw:
            continue
        si, sw = schw[(stufe, "IR")], schw[(stufe, "Wdh")]
        ideal = [10 * np.log10(n) for n in (2, 3, 4)]
        gi = [si[0] - si[n] for n in (1, 2, 3)]
        gw = [sw[0] - sw[n] for n in (1, 2, 3)]
        w("%-10s | %5.2f %5.2f %5.2f  | %5.2f %5.2f %5.2f    | %5.2f %5.2f %5.2f     | %5.2f %5.2f %5.2f    | %4.2f %4.2f %4.2f"
          % (name, sw[1] - si[1], sw[2] - si[2], sw[3] - si[3], *gi, *gw, *[g - d for g, d in zip(gi, ideal)],
             *[d - g for g, d in zip(gw, ideal)]))
    w("10·log10(n) = 3,01 / 4,77 / 6,02 dB ist der Gewinn reiner Energieaddition (Chase mit Symbolmittelung).")
    w("Wdh-Verlust = 10·log10(n) − gemessener Wdh-Gewinn: bei QPSK null (Softwert-Addition = Symbolmittelung), bei")
    w("64QAM/256QAM der Verlust der bitweisen Softwert-Addition gegenüber einer Mittelung der Empfangssymbole (mit exakten Softwerten gleich groß, gegenpruefung_harq.md).")
    w("")
    w("(c) Mittlere Zahl der Sendungen E[N] = 1 + R1 + R2 + R3 und gelieferte Nutzlast je Schlitz")
    w("    D  = Nutzlast · (1 − R4) / E[N] (höchstens 4 Sendungen), D1 = Nutzlast · (1 − R1) = Erstsendung ohne Wiederholung.")
    w("    Umrechnung: 1 Byte je Schlitz = 8 bit · 4 Schlitze / 17 ms = 1,882 kbit/s, wenn alle 4 Schlitze einer")
    w("    Richtung im Unterrahmen so belegt sind.")
    w("    Bei AWGN ist D eine Treppe: Nutzlast/n zwischen der Schwelle nach n und der nach n−1 Sendungen (Tabelle a).")
    for stufe, (name, *_r) in STUFEN.items():
        if (stufe, "IR") not in daten:
            continue
        _, k, _ = groessen(stufe)
        di = {float(z["esn0_db"]): z for z in daten[(stufe, "IR")]}
        dw = {float(z["esn0_db"]): z for z in daten[(stufe, "Wdh")]}
        w("")
        w("%s, Nutzlast %d Byte:" % (name, k // 8))
        w("  Es/N0    | E[N] IR  E[N] Wdh | D IR     D Wdh    D1 ohne  (Byte) | R4 IR    R4 Wdh")
        for x in sorted(di):
            a, b = di[x], dw[x]
            w("  %6.2f   | %6.3f   %6.3f   | %6.1f   %6.1f   %6.1f          | %.4f   %.4f"
              % (x, float(a["mittlere_sendungen"]), float(b["mittlere_sendungen"]),
                 float(a["durchsatz_byte_je_schlitz"]), float(b["durchsatz_byte_je_schlitz"]),
                 float(a["erstsendung_byte_je_schlitz"]), float(a["bler4"]), float(b["bler4"])))
        for v in VERFAHREN:
            s = schw.get((stufe, v))
            if s:
                w("  Treppe %-3s: %5.1f Byte ab %s dB | %5.1f Byte ab %s dB | %5.1f Byte ab %s dB | %5.1f Byte ab %s dB"
                  % (v, k / 8, dbz(s[0]), k / 16, dbz(s[1]), k / 24, dbz(s[2]), k / 32, dbz(s[3])))
        if (stufe, "IR") in schw:
            w("  Ohne Wiederholung liefert die Stufe unter %.2f dB nichts; mit IR reicht sie %.2f dB, mit Wdh %.2f dB tiefer."
              % (schw[(stufe, "IR")][0], schw[(stufe, "IR")][0] - schw[(stufe, "IR")][3],
                 schw[(stufe, "Wdh")][0] - schw[(stufe, "Wdh")][3]))
    leiter = lies_stufenleiter()
    # untere Hüllkurve der Stufenleiter: (Bit/Zelle aus der Byte-Nutzlast, Es/N0), keine Stufe von einer anderen übertroffen
    pkt = sorted((x[1] * 8 / ZELLEN, x[3]) for x in leiter)
    huelle = [p for p in pkt if not any(q[0] >= p[0] and q[1] < p[1] for q in pkt if q != p)]
    w("")
    w("(d) Einordnung: wirksame Bit je Zelle nach n Sendungen eta = Nutzlast·8 / (504·n), Shannon-Grenze 10·log10(2^eta − 1),")
    w("    Abstand = Schwelle nach n Sendungen − Shannon-Grenze. Rechts: Es/N0, das eine einzelne Sendung mit genau eta")
    w("    Bit/Zelle laut Stufenleiter bräuchte (ergebnis/stufenleiter.txt, Stand beim Auswerten; untere Hüllkurve der")
    w("    Stufen, linear zwischen Nachbarstufen interpoliert – Schätzung), und der Mehrbedarf von HARQ gegenüber dieser")
    w("    passend gewählten Erststufe (positiv = HARQ braucht mehr Es/N0 für dieselbe Nutzlast je Schlitz).")
    if leiter:
        ab = [x[4] for x in leiter]
        w("    Zum Vergleich: Abstand der Erststufen der Stufenleiter zur Shannon-Grenze %.2f … %.2f dB (%d Stufen, "
          "Hüllkurve %.2f … %.2f Bit/Zelle)." % (min(ab), max(ab), len(leiter), huelle[0][0], huelle[-1][0]))
    w("Stufe      Verf. n | eta    Schwelle Shannon Abstand | Stufenleiter bei eta  Mehrbedarf")
    for stufe, (name, *_r) in STUFEN.items():
        _, k, _ = groessen(stufe)
        for v in VERFAHREN:
            s = schw.get((stufe, v))
            if not s:
                continue
            for n in range(1, 5):
                if v == "Wdh" and n == 1:
                    continue
                eta = k / (ZELLEN * n)
                sh = 10 * np.log10(2 ** eta - 1)
                rechts = "   –   (außerhalb der Stufenleiter)"
                for (x0, y0), (x1, y1) in zip(huelle, huelle[1:]):
                    if x0 - 1e-9 <= eta <= x1 + 1e-9:
                        el = y0 + (eta - x0) / (x1 - x0) * (y1 - y0)
                        rechts = "      %6.2f dB      %+6.2f dB" % (el, s[n - 1] - el)
                        break
                w("%-10s %-4s %d | %5.3f  %s  %6.2f  %5.2f   | %s"
                  % (name, "–" if n == 1 else v, n, eta, dbz(s[n - 1]), sh, s[n - 1] - sh, rechts))
    text = "\n".join(out) + "\n"
    with open(TXT, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--selbsttest":
        return selbsttest(int(a[1]) if len(a) > 1 else 4)
    if a[0] in ("messen", "verfeinern"):
        stufe = a[1]
        proz = int(a[2]) if len(a) > 2 else 4
        n_max = int(a[3]) if len(a) > 3 else 3000
        assert stufe in STUFEN and 1 <= proz <= 4
        if a[0] == "verfeinern":
            zahlen = [float(x) for x in a[4:] if x != "liste"]
            verfeinern(stufe, proz, n_max, zahlen[0] if zahlen else 0.5, "liste" in a,
                       *(zahlen[1:3] if len(zahlen) >= 3 else []))
        else:
            messen(stufe, proz, n_max, int(a[4]) if len(a) > 4 else None, int(a[5]) if len(a) > 5 else None)
        return 0
    if a[0] == "auswerten":
        auswerten()
        return 0
    if a[0] == "punkt":                                            # Einzelpunkt zum Zeitmessen
        e = punkt((a[1], float(a[2]), int(a[3]), int(a[4])))
        print(zeile_text(e))
        print("Iterationen", e["iter"])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
