#!/usr/bin/env python3
"""ldpc_fest_messung.py – Festkomma gegen Gleitkomma für den LDPC-Empfangsweg von HNAP-NG (reiner Rauschkanal).

  ldpc_fest_messung.py kurve TEIL STUFE VON BIS VARIANTE … [--schritt 0.25] [--nmin 4000] [--fehler 100] [--proz 4]
        misst alle Punkte VON, VON+SCHRITT, …, BIS (Es/N0 in dB) für alle Varianten und hängt je (Punkt, Variante) eine
        Zeile an ergebnis/ldpc_fest.tsv an (bei Wiederholung gilt die letzte Zeile).
  ldpc_fest_messung.py auswerten      ergebnis/ldpc_fest.tsv → ergebnis/ldpc_fest.txt

Kette wie der LDPC-Zweig in fec_vergleich.py, aber mit echten Zufallsnutzdaten: Nutzbits (k aus stufen.groessen) →
Kodierer über alle Zeilen (harq.HARQLDPC) → Ratenanpassung der Redundanzversion (ldpc_fest.Kode.pos) →
Bitverschachteler → Gray-QAM (qam.QAM, Es = 1) → komplexes Gaußrauschen der Leistung N0 = 10^(−Es/N0/10) →
Max-Log-Softwerte qam.demoduliere(y, N0) → Entschachteln → Decoder. Blockfehler = Nutzbits nicht fehlerfrei
(ideale Prüfsumme). Je Punkt und Variante wird gemessen, bis 100 Blockfehler oder 4000 Blöcke erreicht sind
(Stapel zu 400 Blöcken; nach 2 Stapeln nur Fehler → abgebrochen, Blockfehlerrate 1).
Gemeinsame Zufallszahlen: Nutzbits und Rauschen der n-ten Sendung hängen nur von (Teil, Stufe, Es/N0, Stapel, n) ab;
alle Varianten eines Punktes sehen also dieselben Blöcke (gepaarter Vergleich), gleich in welchem Prozess sie laufen.

Varianten:  [n<N>:]<Kern>[/<Ncb>][+]
  Kern  G<alpha>                    Gleitkomma harq.HARQLDPC.dekodiere_puffer (20 Durchläufe, ideale Syndromprüfung)
        F<wk>.<wl>.<wr><a|b|c|d>[*f][S<s>]   Festkomma ldpc_fest; Normierung a = 3/4 (x − (x>>2) = ⌈3x/4⌉),
                                     b = 13/16 (⌈13x/16⌉), c = ⌊3x/4⌋, d = ⌊(3x+2)/4⌋; *f = Skala·f;
                                     S<s> = Skala s für W_K = 6 statt ldpc_fest.SKALA6
  @<m> höchstens m Durchläufe statt 20 (vor /<Ncb> und + zu schreiben, z. B. n4:F6.9.6a@40)
  n<N>: Softwerte der Sendungen rv 0, 2, 3, 1 (die ersten N) addieren, einmal nach der N-ten dekodieren
  /<Ncb> Ringpuffer begrenzt (sonst Ncb = Nmutter, unbegrenzt)
  +     zusätzlich ideale Syndromprüfung (Mehrdurchläufe, Fehlabbrüche) und Ergebnis bei höchstens 10 und 15 Durchläufen
TEIL: S (Skala abtasten), E (Empfindlichkeit gegen falsches S), A (Wortbreiten), B (gewählter Satz), C (Wiederholung),
      O (Orientierung, wird nicht ausgewertet).

------------------------------------------------------------------------------------------------ Teil H (C2.1, HARQ)
  ldpc_fest_messung.py harq LAUF SPEC … [--fehler 60] [--nmin 400] [--nmax 2000] [--proz 4] [--frist 540] [--vorlauf]
        SPEC = STUFE:FOLGE:VON:BIS[:SCHRITT[:NZIEL]] (Es/N0 in dB, Schritt Vorgabe 0,25). Misst je Punkt den HARQ-Ablauf
        der FOLGE bis zur empfangenen Sendung NZIEL (Vorgabe: alle) und hängt je Punkt und Sendungszahl n ≤ NZIEL eine
        Zeile an ergebnis/harq_fest.tsv an (bei Wiederholung gilt die letzte; R_n hängt nicht von NZIEL ab, nur das
        Abbruchkriterium); Protokoll ergebnis/harq_fest_LAUF.log (angehängt). --vorlauf: Grobsuche (Teil „Hv“, eigene
        Zufallszahlen, wird nur für die Lage der Feinpunkte benutzt). Ein Lauf endet spätestens --frist s nach dem Start
        (Punkte danach werden nicht mehr begonnen, ein laufender Punkt endet nach dem nächsten Stapel, Spalte frist = 1).
  ldpc_fest_messung.py harq_lage [STUFE …]   Lage der 10-%- und 1-%-Punkte aus den bisherigen Zeilen (für die Feinpunkte)
  ldpc_fest_messung.py harq_auswerten        ergebnis/harq_fest.tsv → ergebnis/harq_fest.txt (samt C-Initialisierern)
Modell unverändert ldpc_fest.FEST (W 6/9/6, ⌊3x/4⌋, 20 Durchläufe, Abbruch im Lauf, NCB_MAX 8192), Kette wie Teil C
(reiner Rauschkanal, ideale Kanalkenntnis, Max-Log-Softwerte). Ablauf je Block wie im PL mit einem Pufferplatz
(ldpc_fest.Zustand): jede empfangene Sendung wird sättigend in den Puffer addiert, die Zeilenmaske ist die Vereinigung
der Masken der empfangenen RV, danach wird dekodiert; ein Block mit richtigen Nutzbits (ideale Prüfsumme) ist fertig und
wird nicht weiter gesendet. Restfehler R_n = Anteil der Blöcke, die nach der n-ten empfangenen Sendung noch falsch sind.
FOLGE = Zeichenkette der Sendungen in Sendereihenfolge:
  Ziffer d   Sendung mit rv d, empfangen, danach dekodiert (zählt als Sendung n)
  x          Sendung verfehlt (der Empfänger hat nichts; kein Pufferzugriff, keine Dekodierung, zählt nicht)
  r          Rauschen im Puffer: die Sendung (rv 0) kam ohne Signal an – nur Rauschen gleicher Leistung N0, Softwerte
             mit derselben Skala wie bei Signal (der Empfänger glaubt einen Kanal der Verstärkung 1: schlechtester Fall);
             in den Puffer addiert, Zeilen von rv 0 gesetzt, nicht dekodiert, zählt nicht
  Vermessen (Plan §5.2 C2.1): 0231 (IR, Vorgabe PE:75), 0000 (Chase), 0023 (erste Wiederholung im gemischten Wort mit
  rv 0, dann eigene Worte rv 2, 3), x231 (erste Sendung verfehlt: (2), (2, 3), (2, 3, 1)), r023 (0 nach Rauschen im
  Puffer, dann 2, 3).
Gemeinsame Zufallszahlen: Nutzbits hängen nur von (Teil, Stufe, Es/N0, Stapel) ab, das Rauschen der Sendung an Stelle i
der FOLGE nur zusätzlich von i – alle Folgen sehen an einem Punkt dieselben Blöcke und an derselben Stelle dasselbe
Rauschen (gepaarter Vergleich; x231 bekommt das Rauschen der Stellen 2–4 von 0231). Stapel zu 200 Blöcken; je Punkt bis
R_N (N = letzte Sendung der FOLGE) --fehler Restfehler hat und mindestens --nmin Blöcke gemessen sind, höchstens --nmax
Blöcke; nach 2 Stapeln nur Restfehler → Abbruch (R = 1).
Entscheidungen von C2.1 (Plan und C2-Naht lassen sie offen; Begründung mit Zahlen in ergebnis/harq_fest.txt Abschnitt 4):
  – NGM_RV_FOLGE = (0, 1, 2, 3) (rv 0, 2, 3, 1), aber indiziert mit pos = Zahl der verschiedenen RV, die der Empfänger
    nachweislich hat (0 bei Erstsendung und bei jedem Neuanfang des Pufferplatzes), nicht mit n_s (Abweichung von C2-Naht
    §10 H4): nach einer gemischten Wiederholung ergibt n_s (0,0,3,1), pos (0,0,2,3) – gemessen 0,45 … 3,16 dB besser.
  – Gemischtes Wort (Wiederholung mit rv 0) nur bis Stufe NGM_GEMISCHT_MAX_STUFE = 2 (Verlust gegen rv 2 bei n = 2
    höchstens H_GEMISCHT_GRENZE_DB = 1 dB); darüber eigenes Wort.
  – Neuanfang des Pufferplatzes ⇒ RV-Index 0 (rv 2 allein wird ab Stufe 2 nie dekodiert).
  – Rauschen im Puffer (Zeichen r) als schlechtester Fall modelliert (volle Softwert-Skala); ob das PL ihn erzeugt, hängt an
    seiner Softwert-Skala bei einer Referenz ohne Signal (nicht Teil dieses Modells).
  – S10 nach n Sendungen für die MAC im LT-Bezug: LT10 + (Schwelle nach n − Schwelle nach 1) der Folge 0231; nicht gemessene
    Stufen linear in Bit je Zelle zwischen den gemessenen Nachbarn; ebenso die Verlustkurven (S10, S1) für phy_ersatz.
  – Folgen mit gleichen Zufallszahlen werden nur einmal vermessen (n = 1 der Folgen mit rv 0 vorn, n = 2 von 0023/0031).
"""
import os
import re
import sys
import time
from multiprocessing import Pool

import numpy as np

import ldpc_fest as lf
import stufen
from qam import QAM

HIER = os.path.dirname(os.path.abspath(__file__))
ERGEBNIS = os.path.join(HIER, "ergebnis")
TSV = os.path.join(ERGEBNIS, "ldpc_fest.tsv")
TXT = os.path.join(ERGEBNIS, "ldpc_fest.txt")
STAPEL = 400
RV_FOLGE = (0, 2, 3, 1)
UNBEGRENZT = 10 ** 9
TEIL_NR = {"O": 0, "S": 1, "A": 2, "B": 3, "C": 4, "E": 5}
SPALTEN = ["teil", "stufe", "variante", "esn0_db", "bloecke", "fehler", "bler", "it_mittel", "fehler_it10",
           "fehler_it15", "fehler_ideal", "it_ideal_mittel", "nicht_bestaetigt", "falsch_lauf", "falsch_ideal",
           "syndrom_falsch", "richtig_ohne_merker", "skala", "sek"]
_KODE = {}


def variante(v):
    """Variante als dict"""
    d = {"text": v, "n": 1, "ncb": UNBEGRENZT, "extra": False}
    if ":" in v:
        a, v = v.split(":")
        d["n"] = int(a[1:])
    if v.endswith("+"):
        d["extra"], v = True, v[:-1]
    if "/" in v:
        v, b = v.split("/")
        d["ncb"] = int(b)
    d["max_it"] = 20
    if "@" in v:
        v, b = v.split("@")
        d["max_it"] = int(b)
    if v[0] == "G":
        d.update(art="G", alpha=float(v[1:]))
        return d
    m = re.match(r"F(\d+)\.(\d+)\.(\d+)([abcd])(?:\*([0-9.]+))?(?:S([0-9.]+))?$", v)
    assert m, v
    wk, wl, wr = int(m.group(1)), int(m.group(2)), int(m.group(3))
    skala6 = None if m.group(6) is None else {q: float(m.group(6)) for q in (2, 4, 6, 8)}
    norm = {"a": "3/4auf", "b": "13/16auf", "c": "3/4ab", "d": "3/4rd"}[m.group(4)]
    d.update(art="F", par=lf.Param(wk, wl, wr, norm, max_it=d["max_it"],
                                   ncb_max=d["ncb"], skala6=skala6, skala_faktor=float(m.group(5) or 1.0)))
    return d


def kode(nr, ncb):
    if (nr, ncb) not in _KODE:
        _KODE[(nr, ncb)] = lf.Kode(nr, ncb_max=ncb)
    return _KODE[(nr, ncb)]


def punkt(auftrag):
    teil, nr, esn0, vtext, nmin, ziel = auftrag
    t0 = time.time()
    v = variante(vtext)
    kd = kode(nr, v["ncb"])
    h = kd.harq()
    q = QAM(kd.qm)
    n0 = 10 ** (-esn0 / 10)
    rvs = RV_FOLGE[: v["n"]]
    maske = kd.maske(rvs)
    zeilen = [int(r) for r in np.nonzero(maske)[0]]
    nsym = kd.e // kd.qm
    sum_ = dict(bloecke=0, fehler=0, it=0.0, f10=0, f15=0, fid=0, itid=0.0, nb=0, fl=0, fi=0, sf=0, rom=0)
    stapel = 0
    while sum_["bloecke"] < nmin and sum_["fehler"] < ziel:
        basis = [TEIL_NR[teil], nr, int(round(esn0 * 100)) + 100000, stapel]
        bits = np.random.default_rng(basis + [0]).integers(0, 2, (STAPEL, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        if v["art"] == "G":
            puf = np.zeros((STAPEL, kd.nsp * kd.zc), dtype=np.float32)
        else:
            par = v["par"]
            puf = kd.neuer_puffer(STAPEL, par)
        for n, rv in enumerate(rvs):
            rng = np.random.default_rng(basis + [1 + n])
            y = q.moduliere(kd.sende_f(cw, rv))
            y = y + np.sqrt(n0 / 2) * (rng.standard_normal((STAPEL, nsym)) + 1j * rng.standard_normal((STAPEL, nsym)))
            llr = kd.entschachtle(q.demoduliere(y, n0))
            if v["art"] == "G":
                ziel_ix = 2 * kd.zc + kd.pos[rv]
                if kd.umlauf:
                    np.add.at(puf.T, ziel_ix, llr.T)
                else:
                    puf[:, ziel_ix] += llr
            else:
                kd.addiere(puf, kd.quantisiere(llr, par), rv, par)
        if v["art"] == "G":
            dec, its, _ = h.dekodiere_puffer(puf, zeilen, max_it=v["max_it"], alpha=v["alpha"])
        else:
            extra = v["extra"]
            dec, its, mk, zus = kd.dekodiere(kd.start(puf, par), maske, par, ideal=extra,
                                             schnapp=(10, 15) if extra else ())
            if extra:
                sum_["f10"] += int((zus["schnapp"][10] != bits).any(axis=1).sum())
                sum_["f15"] += int((zus["schnapp"][15] != bits).any(axis=1).sum())
                fid = (zus["ideal_bits"] != bits).any(axis=1)
                sum_["fid"] += int(fid.sum())
                sum_["itid"] += float(zus["ideal_its"].sum())
                sum_["nb"] += int((zus["ideal_ok"] & ~mk).sum())
                sum_["fl"] += int((mk & (dec != bits).any(axis=1)).sum())
                sum_["fi"] += int((zus["ideal_ok"] & fid).sum())
                sum_["sf"] += int((mk & ~zus["syndrom_end"]).sum())
                sum_["rom"] += int((~mk & ~(dec != bits).any(axis=1)).sum())
        f = int((dec != bits).any(axis=1).sum())
        sum_["fehler"] += f
        sum_["bloecke"] += STAPEL
        sum_["it"] += float(its.sum())
        stapel += 1
        if stapel >= 2 and sum_["fehler"] == sum_["bloecke"]:
            break
    b = sum_["bloecke"]
    x = v["extra"] and v["art"] == "F"
    zeile = [teil, nr, vtext, "%.2f" % esn0, b, sum_["fehler"], "%.6f" % (sum_["fehler"] / b), "%.3f" % (sum_["it"] / b),
             sum_["f10"] if x else "-", sum_["f15"] if x else "-", sum_["fid"] if x else "-",
             "%.3f" % (sum_["itid"] / b) if x else "-", sum_["nb"] if x else "-", sum_["fl"] if x else "-",
             sum_["fi"] if x else "-", sum_["sf"] if x else "-", sum_["rom"] if x else "-",
             "%.4f" % v["par"].s(kd.qm) if v["art"] == "F" else "-", "%.0f" % (time.time() - t0)]
    return [str(z) for z in zeile]


def kurve(argv):
    teil, nr, von, bis = argv[0], int(argv[1]), float(argv[2]), float(argv[3])
    opt = {"--schritt": 0.25, "--nmin": 4000, "--fehler": 100, "--proz": 4}
    vs = []
    i = 4
    while i < len(argv):
        if argv[i] in opt:
            opt[argv[i]] = float(argv[i + 1])
            i += 2
        else:
            vs.append(argv[i])
            i += 1
    for v in vs:
        variante(v)
    proz = int(opt["--proz"])
    assert proz <= 4
    pkt = np.round(np.arange(von, bis + 1e-9, opt["--schritt"]), 2)
    auftr = [(teil, nr, float(e), v, int(opt["--nmin"]), int(opt["--fehler"])) for e in pkt for v in vs]
    auftr.sort(key=lambda a: (not a[3].startswith("F"), -a[2]))        # teure zuerst
    os.makedirs(ERGEBNIS, exist_ok=True)
    neu = not os.path.exists(TSV)
    t0 = time.time()
    print("Teil %s Stufe %d (%s): %d Punkte × %d Varianten = %d Aufträge, %d Prozesse"
          % (teil, nr, stufen.STUFEN[nr][2], len(pkt), len(vs), len(auftr), proz), flush=True)
    with Pool(proz) as pool, open(TSV, "a") as tsv:
        if neu:
            tsv.write("\t".join(SPALTEN) + "\n")
        for z in pool.imap_unordered(punkt, auftr):
            tsv.write("\t".join(z) + "\n")
            tsv.flush()
            print("  %s  Stufe %s  %-22s %6s dB  %5s Blöcke  %4s Fehler  BLER %s  it %s  (%s s)"
                  % (z[0], z[1], z[2], z[3], z[4], z[5], z[6], z[7], z[-1]), flush=True)
    print("fertig nach %.0f s" % (time.time() - t0))


# ---------------------------------------------------------------------------------------------------- Auswertung
def lade():
    """{(teil, stufe, variante): {esn0: zeile(dict)}} – bei Wiederholung gilt die letzte Zeile"""
    d = {}
    with open(TSV) as f:
        kopf = f.readline().rstrip("\n").split("\t")
        for z in f:
            w = dict(zip(kopf, z.rstrip("\n").split("\t")))
            d.setdefault((w["teil"], int(w["stufe"]), w["variante"]), {})[float(w["esn0_db"])] = w
    return d


def schwelle(pkte, ziel=1e-2, feld="fehler", streu=0):
    """Es/N0 bei Blockfehlerrate ziel, linear in log10 zwischen den Nachbarpunkten, die ziel einschließen
    (wie fec_vergleich.schwelle; kein Fehler gezählt: halber Fehler). streu = ±1: Fehlerzahlen um ±√f verschoben."""
    p = []
    for e in sorted(pkte):
        w = pkte[e]
        f, b = float(w[feld]), float(w["bloecke"])
        f = max(f + streu * np.sqrt(max(f, 1.0)), 0.5)
        p.append((e, min(f, b) / b))
    for (e0, b0), (e1, b1) in zip(p, p[1:]):
        if b0 >= ziel > b1:
            return e0 + (np.log10(ziel) - np.log10(b0)) / (np.log10(b1) - np.log10(b0)) * (e1 - e0)
    return float("nan")


def schwelle_pm(pkte, ziel=1e-2, feld="fehler"):
    s = schwelle(pkte, ziel, feld)
    a, b = schwelle(pkte, ziel, feld, +1), schwelle(pkte, ziel, feld, -1)
    return s, abs(a - b) / 2


def nahe(pkte, ziel=1e-2):
    """Punkt mit Blockfehlerrate am nächsten an ziel (log10)"""
    return min(pkte.values(), key=lambda w: abs(np.log10(max(float(w["fehler"]), 0.5) / float(w["bloecke"])) - np.log10(ziel)))


def auswerten():
    d = lade()
    zeilen = []

    def aus(t=""):
        print(t)
        zeilen.append(t)

    def sw(teil, nr, v, feld="fehler"):
        p = d.get((teil, nr, v))
        if not p:
            return float("nan"), float("nan")
        return schwelle_pm(p, 1e-2, feld)

    def boden(teil, nr, v, ab):
        """größte Blockfehlerrate an Punkten mit Es/N0 ≥ ab (Fehler, Blöcke, Es/N0)"""
        p = d.get((teil, nr, v), {})
        k = [(float(w["fehler"]) / float(w["bloecke"]), int(w["fehler"]), int(w["bloecke"]), e) for e, w in p.items() if e >= ab]
        return max(k) if k else (float("nan"), 0, 0, float("nan"))

    def name(nr):
        return "%2d %-11s" % (nr, stufen.STUFEN[nr][2])

    F = lf.FEST
    nb = {"3/4auf": "a", "13/16auf": "b", "3/4ab": "c", "3/4rd": "d"}
    fs = "F%d.%d.%d%s" % (F.wk, F.wl, F.wr, nb[F.norm])
    mod = {2: "QPSK", 4: "16QAM", 6: "64QAM", 8: "256QAM"}
    aus("LDPC-Festkommamodell HNAP-NG (ldpc_fest.py) – Messung ldpc_fest_messung.py, Rohdaten ergebnis/ldpc_fest.tsv (alle")
    aus("Messpunkte, Spalte skala = wirksames S), Protokolle ergebnis/ldpc_fest_*.log. Reiner Rauschkanal, 520 Datenzellen")
    aus("(stufen.py), echte Zufallsnutzdaten, Kodierer über alle Zeilen (harq.HARQLDPC), Max-Log-Softwerte (qam.py).")
    aus("")
    aus("=" * 118)
    aus("FESTGELEGTE PARAMETER (ldpc_fest.FEST = %r)" % F)
    aus("  W_K = %d bit   Kanal-Softwert q, −%d … +%d (symmetrisch gesättigt), positiv = Bit 0" % (F.wk, F.kmax, F.kmax))
    aus("  W_L = %d bit   HARQ-Puffer (gesättigte Summe), Softwertspeicher L und Q, −%d … +%d" % (F.wl, F.lmax, F.lmax))
    aus("  W_R = %d bit   Betrag der Prüfknoten-Nachricht, R = −%d … +%d" % (F.wr, F.rmax, F.rmax))
    aus("  Normierung    N(x) = ⌊3x/4⌋ = (x + (x << 1)) >> 2   (abgerundet; NICHT x − (x >> 2), siehe Teil A/C)")
    aus("  S je Modulation (W_K = 6): " + ", ".join("%s %.4g" % (mod[q], F.skala6[q]) for q in (2, 4, 6, 8))
        + "   q = sat_6(rund(S·λ)), λ = qam.demoduliere(y, N0)")
    aus("  max_it = %d Durchläufe;  NCB_MAX = %d Ringpositionen, Ncb = min(Nmutter, NCB_MAX) (wirkt bei Stufen 9, 12, 13, 14)"
        % (F.max_it, lf.NCB_MAX))
    aus("  Abbruch im Lauf: Ende nach dem ersten Durchlauf, in dem jeder Prüfknoten gerade Parität der neu geschriebenen")
    aus("  Vorzeichen hat und kein Softwert sein Vorzeichen ändert → Merker 1 (Syndrom dann sicher erfüllt); sonst nach")
    aus("  max_it, Merker 0. Genaue Rechenvorschrift (Rundung, Sättigung, Vorzeichen von 0, Füllbits): Kopf von ldpc_fest.py.")
    aus("  Abweichungen vom Papierentwurf ng/fpga/ldpc_architektur.md §2.4: W_L 9 statt 8, W_R 6 statt 5, Normierung ⌊3x/4⌋")
    aus("  statt x − (x >> 2); Speicherbedarf in Blockspeichern gleich (9 bit = native Breite von RAMB18/36), R-Wort +2 bit.")
    aus("")
    aus("Schwelle = Es/N0 bei 1 % Blockfehlern, linear in log10 zwischen den einschließenden Punkten (0,25-dB-Raster).")
    aus("± = Zählstatistik (Fehlerzahl an beiden Punkten um ±√f verschoben; Schätzung). Je Punkt und Variante 100 Fehler oder")
    aus("4000 Blöcke. Verlust = Schwelle − Schwelle des Gleitkomma-Decoders G0.8 (nrldpc/harq: alpha 0,8, ideale Syndrom-")
    aus("prüfung, 20 Durchläufe) an denselben Blöcken (gemeinsame Zufallszahlen); positiv = Festkomma braucht mehr Es/N0.")
    aus("Varianten: F<W_K>.<W_L>.<W_R><Normierung>, a = x − (x>>2) = ⌈3x/4⌉, b = ⌈13x/16⌉, c = ⌊3x/4⌋, d = ⌊(3x+2)/4⌋;")
    aus("G<alpha> = Gleitkomma; n<N>: = N Sendungen; /<Ncb> = Ringpuffer begrenzt; + = mit Abbruchstatistik.")

    # ------------------------------------------------------------------ Teil S
    aus("")
    aus("=" * 118)
    aus("TEIL S – Skala S je Modulation. Blockfehler/Blöcke je S an einem Punkt nahe der Schwelle, alle S an denselben")
    aus("Blöcken (G0.8 zum Vergleich). S = wirksamer Faktor für W_K = 6. Abtastung zuerst mit 6/8/5 a (√2-, dann 2^(1/4)-")
    aus("Raster), nachgeprüft mit 6/9/6 a und dem festgelegten 6/9/6 c (Faktoren 2^(−1/2) … 2^(1/2) um die Wahl).")
    for nr in sorted({k[1] for k in d if k[0] == "S"}):
        e = sorted({e for k in d if k[0] == "S" and k[1] == nr for e in d[k]})[0]
        g = d.get(("S", nr, "G0.8"), {}).get(e)
        aus("  Stufe %s %6.2f dB   G0.8 %s/%s" % (name(nr), e, g["fehler"], g["bloecke"]))
        for satz, txt in (("F6.8.5a", "6/8/5 a"), ("F6.9.6a", "6/9/6 a"), ("F6.9.6c", "6/9/6 c")):
            r = []
            for k in d:
                if k[0] == "S" and k[1] == nr and k[2].startswith(satz) and e in d[k]:
                    w = d[k][e]
                    r.append((float(w["skala"]), w["fehler"], w["bloecke"]))
            if r:
                r.sort()
                aus("     %-8s " % txt + "  ".join("%.3g: %s/%s" % x for x in r))
    aus("  Gewählt auf dem 2^(i/4)-Raster nach der kleinsten Fehlerzahl mit 6/9/6 c (QPSK an Stufe 0 und 2 gleich; 16QAM 3,36")
    aus("  und 4 gleichauf, 4 genommen): " + ", ".join("%s %.4g" % (mod[q], F.skala6[q]) for q in (2, 4, 6, 8)) + ".")

    # ------------------------------------------------------------------ Teil A
    aus("")
    aus("=" * 118)
    aus("TEIL A – Wortbreiten (W_K, W_L, W_R) und Normierung an Stufe 0, 10, 14: Schwelle (dB) und Verlust gegen G0.8;")
    aus("Boden = größte Blockfehlerrate an Punkten ab eigener Schwelle + 0,75 dB (– = kein solcher Punkt gemessen);")
    aus("≥ 0,2 % (≥ 8 Fehler in 4000 Blöcken) oder keine 1-%-Schwelle gilt als Fehlerboden. Skala: a/b-Varianten mit der")
    aus("zuerst für 6/8/5 a gewählten (QPSK 6,73, 16QAM/64QAM 4,76, 256QAM 4), c-Varianten mit der festgelegten (5,66 / 4 /")
    aus("4 / 4), beide nahe dem eigenen Optimum (Teil S); W_K ≠ 6 mit S·2^(W_K−6). Wirksames S je Zeile: Spalte skala der TSV.")
    st_a = sorted({k[1] for k in d if k[0] == "A"})
    va = sorted({k[2] for k in d if k[0] == "A"}, key=lambda v: (v[0] != "G", v[-1] if v[0] == "F" else "", v))
    ref = {nr: sw("A", nr, "G0.8")[0] for nr in st_a}
    ref75 = {nr: sw("A", nr, "G0.75")[0] for nr in st_a}
    aus("  Variante   " + "".join("| Stufe %s Schw.   ±    Verl. Boden    " % name(nr) for nr in st_a) + "| max. Verl.")
    erg_a = {}
    for v in va:
        t = "  %-10s " % v
        vm, bm = [], []
        for nr in st_a:
            s, pm = sw("A", nr, v)
            b = boden("A", nr, v, s + 0.75) if not np.isnan(s) else (1.0, 0, 0, 0.0)
            vm.append(s - ref[nr])
            bm.append(b[0] if not np.isnan(b[0]) else 0.0)
            bt = "k.Schw." if np.isnan(s) else ("  –    " if np.isnan(b[0]) else "%5.2f %%" % (100 * b[0]))
            t += "| %21s %6.2f %4.2f %+6.2f %s  " % ("", s, pm, s - ref[nr], bt)
        erg_a[v] = (max(vm) if not any(np.isnan(vm)) else float("nan"), max(bm))
        t += "| %+6.2f" % erg_a[v][0]
        aus(t)
    aus("  Zum Vergleich G0.75 gegen G0.8: " + ", ".join("Stufe %d %+.2f dB" % (nr, ref75[nr] - ref[nr]) for nr in st_a)
        + " (kleinere Normierung hilft bei niedriger Rate).")
    aus("")
    aus("  Wahl:")
    for nm, buchst in (("x − (x >> 2) (a)", "a"), ("⌈13x/16⌉ (b)", "b"), ("⌊3x/4⌋ (c)", "c")):
        ok = [v for v in ("F5.7.4" + buchst, "F6.8.5" + buchst, "F6.8.6" + buchst, "F8.10.6" + buchst)
              if v in erg_a and erg_a[v][0] <= 0.15 and erg_a[v][1] < 2e-3]
        aus("   – mit %-18s: kleinster der vier vorgegebenen Sätze mit ≤ 0,15 dB an allen drei Stufen und ohne Boden: %s"
            % (nm, ok[0] if ok else "keiner"))
    fa, fb, fc = erg_a.get("F6.8.5a", (np.nan, np.nan)), erg_a.get("F6.8.5b", (np.nan, np.nan)), erg_a.get("F6.8.5c", (np.nan, np.nan))
    aus("   – Normierung: 13/16 ist überall schlechter als 3/4 (6/8/5: max. %+.2f gegen %+.2f dB). Abgerundet ⌊3x/4⌋ ist"
        % (fb[0], fa[0]))
    aus("     besser als x − (x >> 2): 6/8/5 max. %+.2f gegen %+.2f dB, an Stufe 0 sogar %+.2f dB gegen G0.8, und bei"
        % (fc[0], fa[0], sw("A", 0, "F6.8.5c")[0] - ref[0]))
    aus("     Wiederholung (Teil C) entscheidend. x − (x >> 2) dämpft Beträge 1 … 3 gar nicht (N = 1, 2, 3), bei niedrigem")
    aus("     Rauschabstand sind fast alle Nachrichten so klein → wirksames alpha ≈ 1, Min-Sum überschätzt.")
    p685, p696 = d.get(("B", 2, "F6.8.5c+"), {}), d.get(("B", 2, fs + "+"), {})
    eh = max(set(p685) & set(p696)) if p685 and p696 else float("nan")
    b685 = (int(p685[eh]["richtig_ohne_merker"]), int(p685[eh]["bloecke"]), eh) if p685 else (0, 1, eh)
    b696 = (int(p696[eh]["richtig_ohne_merker"]), int(p696[eh]["bloecke"]), eh) if p696 else (0, 1, eh)
    aus("   – Wortbreiten: 5/7/4 c verliert an Stufe 14 %+.2f dB (> 0,15). 6/8/5 hält die Grenze, hat aber RMAX = KMAX = 31:"
        % erg_a.get("F5.7.4c", (np.nan,))[0])
    aus("     ein gesättigt falscher Kanalwert q = +31 (wahres Bit 1) an einem Paritätsbit vom Grad 1 (Erweiterungsspalten)")
    aus("     kommt mit der einen Nachricht R ≥ −31 höchstens auf L = 0 → Bit 0; das Syndrom wird nie erfüllt, kein Abbruch,")
    aus("     Merker 0 trotz richtiger Nutzbits: Teil B, Stufe 2 bei %.2f dB, 6/8/5 c %d von %d Blöcken (%.1f %%), festgelegter"
        % (b685[2], b685[0], b685[1], 100.0 * b685[0] / b685[1]))
    aus("     Satz %d von %d; der Anteil wächst mit Es/N0 (mehr gesättigte Kanalwerte)." % (b696[0], b696[1]))
    aus("     6/8/6 (LMAX/RMAX = 2) und 8/10/6 (RMAX < KMAX) zeigen Fehlerböden (Spalte Boden, k.Schw. = 1 % nie erreicht):")
    aus("     ist L gesättigt, löscht ein Vorzeichenwechsel einer großen Nachricht die angesammelte Sicherheit bzw. ein")
    aus("     falscher Kanalwert kann nicht überstimmt werden.")
    aus("   → Festgelegt 6/9/6 mit ⌊3x/4⌋: RMAX = 63 > KMAX = 31 (Grad-1-Bits korrigierbar), LMAX = 255 ≈ 4·RMAX (kein Boden),")
    aus("     Verlust %s; Kosten gegenüber 6/8/5: Datenpfad +1 bit, R-Wort +2 bit,"
        % ", ".join("Stufe %d %+.2f dB" % (nr, sw("A", nr, fs)[0] - ref[nr]) for nr in st_a))
    aus("     Blockspeicher gleich (9 bit je Wert passt in die 9-bit-Breite von RAMB18/RAMB36, wie 8 bit).")

    # ------------------------------------------------------------------ Teil E
    aus("")
    aus("=" * 118)
    aus("TEIL E – Empfindlichkeit gegen falsches S (festgelegter Satz, S·0,5 und S·2; S·1 aus Teil B, jeweils gegen das")
    aus("G0.8 desselben Teils): Schwelle und Verlust (dB)")
    aus("  Stufe            | S·0,5            | S·1              | S·2              | Mehrverlust S·0,5 / S·2 gegen S·1")
    for nr in sorted({k[1] for k in d if k[0] == "E" and k[2].startswith(fs)}):
        gE, gB = sw("E", nr, "G0.8")[0], sw("B", nr, "G0.8")[0]
        h, z = sw("E", nr, fs + "*0.5"), sw("E", nr, fs + "*2")
        e1 = sw("B", nr, fs + "+")
        aus("  %s  | %6.2f (%+5.2f)   | %6.2f (%+5.2f)   | %6.2f (%+5.2f)   | %+5.2f / %+5.2f"
            % (name(nr), h[0], h[0] - gE, e1[0], e1[0] - gB, z[0], z[0] - gE, (h[0] - gE) - (e1[0] - gB), (z[0] - gE) - (e1[0] - gB)))

    # ------------------------------------------------------------------ Teil B
    st_b = sorted({k[1] for k in d if k[0] == "B" and k[2] == fs + "+"})
    eigen = {nr: sw("B", nr, fs + "+")[0] for nr in st_b}
    aus("")
    aus("=" * 118)
    aus("TEIL B – festgelegter Satz %s an fünf Stufen; Schwellen (dB) für Festkomma mit höchstens 10 / 15 / 20 Durchläufen" % fs)
    aus("(Abbruch im Lauf), mit idealer Syndromprüfung am Durchlaufende statt Abbruch im Lauf, und Gleitkomma G0.8.")
    aus("  Stufe          | G0.8          | it≤10   it≤15   it≤20          Verlust | ideal  | Fehler/Blöcke ab Schwelle+0,75 dB")
    for nr in st_b:
        r = sw("B", nr, "G0.8")
        s10, s15, s20 = sw("B", nr, fs + "+", "fehler_it10"), sw("B", nr, fs + "+", "fehler_it15"), sw("B", nr, fs + "+")
        sid = sw("B", nr, fs + "+", "fehler_ideal")
        p = d[("B", nr, fs + "+")]
        ab = [w for e, w in p.items() if e >= eigen[nr] + 0.75]
        aus("  %s | %6.2f ±%.2f  | %6.2f  %6.2f  %6.2f ±%.2f   %+5.2f  | %6.2f | %d/%d (%.2f … %.2f dB)"
            % (name(nr), r[0], r[1], s10[0], s15[0], s20[0], s20[1], s20[0] - r[0], sid[0],
               sum(int(w["fehler"]) for w in ab), sum(int(w["bloecke"]) for w in ab), eigen[nr] + 0.75, max(p)))
    aus("")
    aus("  Durchläufe (Mittel über alle Blöcke, Fehlblöcke zählen max_it) am Punkt nächst 1 % Blockfehlern und 1 dB darüber;")
    aus("  Mehr = Mittel(im Lauf) − Mittel(ideale Syndromprüfung). Zähler über alle Punkte der Stufe: nicht bestätigt =")
    aus("  ideales Syndrom erreicht, Merker 0; richtig o. M. = Nutzbits richtig, Merker 0; falsch = Merker 1 bzw. ideales")
    aus("  Syndrom mit falschen Nutzbits (falsches Kodewort); Syn. verl. = Merker 1, Syndrom verletzt (muss 0 sein).")
    aus("  Stufe          | Es/N0  BLER    G0.8   im Lauf ideal  Mehr | Es/N0  G0.8  im Lauf  Mehr | Blöcke  n.best. richtig o.M. falsch L/i Syn.verl.")
    for v in [fs + "+", "F6.8.5c+", "F6.8.5a+"]:
        if v != fs + "+":
            aus("  zum Vergleich %s (Abschnitt A):" % v[:-1])
        for nr in st_b:
            p = d.get(("B", nr, v), {})
            g = d.get(("B", nr, "G0.8"), {})
            if not p:
                continue
            w = nahe(p)
            e = float(w["esn0_db"])
            e2 = min(p, key=lambda x: abs(x - (e + 1.0)))
            w2 = p[e2]
            itg = float(g[e]["it_mittel"]) if e in g else float("nan")
            itg2 = float(g[e2]["it_mittel"]) if e2 in g else float("nan")
            sm = {f: sum(int(x[f]) for x in p.values()) for f in ("bloecke", "nicht_bestaetigt", "richtig_ohne_merker",
                                                                   "falsch_lauf", "falsch_ideal", "syndrom_falsch")}
            aus("  %s | %5.2f  %.4f %5.2f  %5.2f   %5.2f %+5.2f | %5.2f  %5.2f %5.2f   %+5.2f | %6d  %4d    %5d        %d/%d       %d"
                % (name(nr), e, float(w["bler"]), itg, float(w["it_mittel"]), float(w["it_ideal_mittel"]),
                   float(w["it_mittel"]) - float(w["it_ideal_mittel"]), e2, itg2, float(w2["it_mittel"]),
                   float(w2["it_mittel"]) - float(w2["it_ideal_mittel"]), sm["bloecke"], sm["nicht_bestaetigt"],
                   sm["richtig_ohne_merker"], sm["falsch_lauf"], sm["falsch_ideal"], sm["syndrom_falsch"]))

    # ------------------------------------------------------------------ Teil C
    aus("")
    aus("=" * 118)
    aus("TEIL C – Wiederholung mit Zusatzredundanz, rv 0, 2, 3, 1: Softwerte der ersten n Sendungen im Puffer addiert, einmal")
    aus("nach der n-ten dekodiert (an diesen Punkten scheitern die früheren Versuche praktisch immer, Blockfehler nach n =")
    aus("Restfehler). Gleitkomma = harq.py-Decoder (G0.8 wie harq.py, G0.75 zum Vergleich), Festkomma = %s." % fs)
    aus("Verlust gegen G0.8 / G0.75; Ncb: unbegrenzt (Nmutter), 12288 und NCB_MAX = 8192.")
    aus("  Stufe          n | G0.8    G0.75  | Fest unbegr.  Verl. G0.8/G0.75 | Fest 12288 | Fest 8192  Verlust durch 8192")
    for nr in sorted({k[1] for k in d if k[0] == "C"}):
        for n in (2, 4):
            f = sw("C", nr, "n%d:%s" % (n, fs))
            if np.isnan(f[0]):
                continue
            g, g75 = sw("C", nr, "n%d:G0.8" % n)[0], sw("C", nr, "n%d:G0.75" % n)[0]
            f12, f8 = sw("C", nr, "n%d:%s/12288" % (n, fs))[0], sw("C", nr, "n%d:%s/8192" % (n, fs))
            nm = lf.Kode(nr, ncb_max=UNBEGRENZT).n_mutter
            zus = "(Nmutter %d ≤ 8192: keine Wirkung)" % nm if nm <= 8192 else "%+5.2f" % (f8[0] - f[0])

            def z(x, fmt="%6.2f"):
                return "     –" if np.isnan(x) else fmt % x
            aus("  %s %d | %s  %s | %6.2f ±%.2f   %s / %s   | %s     | %s     %s"
                % (name(nr), n, z(g), z(g75), f[0], f[1], z(f[0] - g, "%+5.2f"), z(f[0] - g75, "%+5.2f"), z(f12),
                   z(f8[0]), zus))
    aus("  – = nicht gemessen (Stufe 12 nur für die Ncb-Frage).")
    aus("")
    aus("  Normierung und Skala bei Wiederholung, Stufe 10 (Schwelle, Verlust gegen G0.8; S = wirksame Skala laut TSV):")
    for n in (2, 4):
        g = sw("C", 10, "n%d:G0.8" % n)[0]
        t = "    n = %d:" % n
        for v in ("n%d:F6.9.6a" % n, "n%d:F6.9.6a*2" % n, "n%d:F6.9.6a*4" % n, "n%d:F6.9.6a@40" % n, "n%d:F6.9.6d" % n,
                  "n%d:F6.9.6d*2" % n, "n%d:%s" % (n, fs), "n%d:G0.75" % n, "n%d:G0.8@40" % n):
            p = d.get(("C", 10, v))
            if not p:
                continue
            sk = next(iter(p.values()))["skala"]
            s_ = sw("C", 10, v)[0]
            t += "  %s%s %s (%s)" % (v.split(":")[1], "" if sk == "-" else " S=%.3g" % float(sk),
                                     "%.2f" % s_ if not np.isnan(s_) else "–", "%+.2f" % (s_ - g) if not np.isnan(s_) else "")
        aus(t)
    aus("  x − (x >> 2) (a) verliert bei Wiederholung 0,2–0,3 dB, auch mit 40 Durchläufen oder doppeltem S; gerundet (d)")
    aus("  liegt dazwischen; erst ⌊3x/4⌋ (c) macht das Festkomma bei Wiederholung gleichwertig bzw. besser als Gleitkomma.")
    p8, p40 = d.get(("C", 10, "n4:G0.8"), {}), d.get(("C", 10, "n4:G0.8@40"), {})
    if 4.25 in p8 and 4.25 in p40:
        aus("  G0.8 ist bei n = 4 mit 20 Durchläufen nicht auskonvergiert: Stufe 10 bei 4,25 dB %s/%s Fehler, mit 40 Durchläufen %s/%s."
            % (p8[4.25]["fehler"], p8[4.25]["bloecke"], p40[4.25]["fehler"], p40[4.25]["bloecke"]))
    aus("")
    zl = {nr: (int(lf.Kode(nr).maske([0, 1, 2, 3]).sum()), int(lf.Kode(nr, ncb_max=UNBEGRENZT).maske([0, 1, 2, 3]).sum()))
          for nr in (12, 14)}
    aus("  NCB_MAX = 8192 festgelegt: Puffer je ausstehendem Block 8192 × 9 bit = 2 RAMB36 (12288: 3, unbegrenzt bis 14400")
    aus("  Positionen: 4); Decoder dann höchstens bis Spalte ⌊(8192 + 2·Zc − 1)/Zc⌋ (alle vier rv: Stufe 14 %d Zeilen statt %d,"
        % zl[14])
    aus("  Stufe 12 %d statt %d) → kürzere Durchläufe, kleineres R- und Softwert-RAM. Kosten: nur Stufen 9, 12, 13, 14 betroffen"
        % zl[12])
    aus("  (Nmutter > 8192), Erstsendung nie (rv0 endet vor 8192); gemessen bei n = 2 der Verlust oben, bei Stufe 12 n = 4")
    aus("  sogar Gewinn (mit 20 Durchläufen konvergiert der volle Graph schlechter, die Grenze wiederholt jede Stelle ≈ 2×).")
    with open(TXT, "w") as f:
        f.write("\n".join(zeilen) + "\n")
    return d


# ==================================================================================================== Teil H (C2.1)
# Restfehler nach n Sendungen für RV-Folgen mit dem festgelegten Modell (Kopf dieser Datei, Abschnitt Teil H).
H_TSV = os.path.join(ERGEBNIS, "harq_fest.tsv")
H_TXT = os.path.join(ERGEBNIS, "harq_fest.txt")
H_STAPEL = 200
H_TEIL_NR = {"H": 6, "Hv": 7}                  # Saat der Zufallszahlen (Teil C war 4)
H_SPALTEN = ["teil", "stufe", "folge", "n", "esn0_db", "bloecke", "erreicht", "rest", "r", "it_mittel",
             "merker_falsch", "frist", "sek"]
H_STUFEN = (0, 2, 5, 9, 10, 12, 14)
H_FOLGEN = ("0231", "0000", "0023", "x231", "r023")


def h_folge(folge):
    """FOLGE → [(Stelle i ab 1, Art, rv)]: Art 'e' empfangen und dekodiert, 'x' verfehlt, 'r' Rauschen im Puffer"""
    aus = []
    for i, z in enumerate(folge, start=1):
        if z == "x":
            aus.append((i, "x", None))
        elif z == "r":
            aus.append((i, "r", 0))
        else:
            assert z in "0123", folge
            aus.append((i, "e", int(z)))
    assert any(a == "e" for _, a, _ in aus), folge
    return aus


def h_n(folge):
    """Zahl der empfangenen und dekodierten Sendungen der FOLGE"""
    return sum(a == "e" for _, a, _ in h_folge(folge))


def h_punkt(auftrag):
    """Ein Punkt (Stufe, FOLGE, Es/N0): HARQ-Ablauf je Block wie im PL mit einem Pufferplatz; Zeilen je n = 1 … N"""
    teil, nr, folge, esn0, nmin, nmax, ziel, t_ende, nziel = auftrag
    t0 = time.time()
    if t0 > t_ende:
        return {"uebersprungen": (teil, nr, folge, esn0)}
    par = lf.FEST
    kd = kode(nr, lf.NCB_MAX)
    q = QAM(kd.qm)
    n0 = 10 ** (-esn0 / 10)
    nsym = kd.e // kd.qm
    schritte = h_folge(folge)
    N = min(h_n(folge), nziel)                          # nur bis zur Sendung nziel (R_1 … R_nziel unverändert)
    while sum(a == "e" for _, a, _ in schritte) > N:
        schritte = schritte[:-1]
    erreicht = np.zeros(N + 1, dtype=np.int64)
    rest = np.zeros(N + 1, dtype=np.int64)
    its = np.zeros(N + 1)
    mfalsch = np.zeros(N + 1, dtype=np.int64)
    bloecke, stapel, frist = 0, 0, 0
    while True:
        basis = [H_TEIL_NR[teil], nr, int(round(esn0 * 100)) + 100000, stapel]
        bits = np.random.default_rng(basis + [0]).integers(0, 2, (H_STAPEL, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        puf = kd.neuer_puffer(H_STAPEL, par)
        offen = np.ones(H_STAPEL, dtype=bool)          # Block noch nicht richtig dekodiert
        rvs = []                                        # empfangene RV dieses Pufferplatzes (Zeilenmaske)
        n = 0
        for i, art, rv in schritte:
            if art == "x":
                continue
            if art == "e":
                n += 1
            ix = np.nonzero(offen)[0]
            if len(ix) == 0:
                continue
            rng = np.random.default_rng(basis + [i])
            w = np.sqrt(n0 / 2) * (rng.standard_normal((H_STAPEL, nsym)) + 1j * rng.standard_normal((H_STAPEL, nsym)))
            y = w[ix] if art == "r" else q.moduliere(kd.sende_f(cw[ix], rv)) + w[ix]
            llr = kd.entschachtle(q.demoduliere(y, n0))
            tp = puf[ix]
            kd.addiere(tp, kd.quantisiere(llr, par), rv, par)
            puf[ix] = tp
            rvs.append(rv)
            if art == "r":
                continue
            dec, it, mk, _ = kd.dekodiere(kd.start(tp, par), kd.maske(rvs), par)
            falsch = (dec != bits[ix]).any(axis=1)
            erreicht[n] += len(ix)
            its[n] += float(it.sum())
            mfalsch[n] += int((mk & falsch).sum())
            rest[n] += int(falsch.sum())
            offen[ix[~falsch]] = False
        bloecke += H_STAPEL
        stapel += 1
        if (rest[N] >= ziel and bloecke >= nmin) or bloecke >= nmax:
            break
        if stapel >= 2 and rest[N] == bloecke:
            break
        if time.time() > t_ende:
            frist = 1
            break
    sek = "%.0f" % (time.time() - t0)
    zeilen = []
    for m in range(1, N + 1):
        zeilen.append([teil, str(nr), folge, str(m), "%.2f" % esn0, str(bloecke), str(int(erreicht[m])),
                       str(int(rest[m])), "%.6f" % (rest[m] / bloecke),
                       "%.3f" % (its[m] / erreicht[m]) if erreicht[m] else "-", str(int(mfalsch[m])), str(frist), sek])
    return {"zeilen": zeilen}


def h_lauf(argv):
    opt = {"--fehler": 60, "--nmin": 400, "--nmax": 2000, "--proz": 4, "--frist": 540}
    lauf, specs, vorlauf = argv[0], [], False
    i = 1
    while i < len(argv):
        if argv[i] in opt:
            opt[argv[i]] = float(argv[i + 1])
            i += 2
        elif argv[i] == "--vorlauf":
            vorlauf = True
            i += 1
        else:
            specs.append(argv[i])
            i += 1
    teil = "Hv" if vorlauf else "H"
    proz = int(opt["--proz"])
    assert 1 <= proz <= 4 and opt["--frist"] <= 560
    t_start = time.time()
    t_ende = t_start + opt["--frist"]
    auftr = []
    for s in specs:
        f = s.split(":")
        nr, folge, von, bis = int(f[0]), f[1], float(f[2]), float(f[3])
        schritt = float(f[4]) if len(f) > 4 and f[4] else 0.25
        nziel = int(f[5]) if len(f) > 5 else h_n(folge)
        h_folge(folge)
        for e in np.round(np.arange(von, bis + 1e-9, schritt), 2):
            auftr.append((teil, nr, folge, float(e), int(opt["--nmin"]), int(opt["--nmax"]), int(opt["--fehler"]),
                          t_ende, nziel))
    # teure zuerst: Sendungen × Kodebits, dann niedrigere Es/N0 (dort scheitern mehr Versuche mit 20 Durchläufen)
    auftr.sort(key=lambda a: (-min(h_n(a[2]), a[8]) * stufen.groessen(a[1])[2], a[3]))
    os.makedirs(ERGEBNIS, exist_ok=True)
    log = open(os.path.join(ERGEBNIS, "harq_fest_%s.log" % lauf), "a")

    def aus(t):
        print(t, flush=True)
        log.write(t + "\n")
        log.flush()
    aus("Lauf %s, Teil %s, %s: %d Punkte, %d Prozesse, --fehler %d --nmin %d --nmax %d --frist %d s; %s"
        % (lauf, teil, time.strftime("%Y-%m-%d %H:%M:%S"), len(auftr), proz, opt["--fehler"], opt["--nmin"],
           opt["--nmax"], opt["--frist"], " ".join(specs)))
    neu = not os.path.exists(H_TSV)
    with Pool(proz) as pool, open(H_TSV, "a") as tsv:
        if neu:
            tsv.write("\t".join(H_SPALTEN) + "\n")
        for erg in pool.imap_unordered(h_punkt, auftr):
            if "uebersprungen" in erg:
                aus("  übersprungen (Frist): %s Stufe %d %s %.2f dB" % erg["uebersprungen"])
                continue
            zl = erg["zeilen"]
            for z in zl:
                tsv.write("\t".join(z) + "\n")
            tsv.flush()
            z0 = zl[0]
            aus("  %-2s Stufe %2s %-5s %6s dB %5s Blöcke  Restfehler n=1… %s  it %s%s  (%s s)"
                % (z0[0], z0[1], z0[2], z0[4], z0[5], " ".join("%5s" % z[7] for z in zl),
                   "/".join(z[9] for z in zl), "  FRIST" if z0[11] == "1" else "", z0[12]))
    aus("fertig nach %.0f s" % (time.time() - t_start))


def h_lade(teile=("H",)):
    """{(stufe, folge, n): {esn0: zeile(dict)}} – bei Wiederholung gilt die letzte Zeile"""
    d = {}
    if not os.path.exists(H_TSV):
        return d
    with open(H_TSV) as f:
        kopf = f.readline().rstrip("\n").split("\t")
        for z in f:
            w = dict(zip(kopf, z.rstrip("\n").split("\t")))
            if w["teil"] in teile:
                d.setdefault((int(w["stufe"]), w["folge"], int(w["n"])), {})[float(w["esn0_db"])] = w
    return d


def h_schwelle(pkte, ziel):
    """(Schwelle, ±, Kennung). Kennung '' = eingeschlossen gemessen; '>' = an allen Punkten R ≥ ziel (Schwelle über dem
    größten gemessenen Es/N0, Wert = dieses); '<' = überall darunter (Wert = kleinstes); '?' = keine Punkte"""
    if not pkte:
        return float("nan"), float("nan"), "?"
    s, pm = schwelle_pm(pkte, ziel, "rest")
    if not np.isnan(s):
        return s, pm, ""
    r = [max(float(w["rest"]), 0.5) / float(w["bloecke"]) for _, w in sorted(pkte.items())]
    if all(x >= ziel for x in r):
        return max(pkte), float("nan"), ">"
    if all(x < ziel for x in r):
        return min(pkte), float("nan"), "<"
    return float("nan"), float("nan"), "?"


def h_lage(argv):
    """Lage der Schwellen aus allen bisherigen Zeilen (Hv und H) – Hilfe für die Wahl der Feinpunkte"""
    d = h_lade(("H", "Hv"))
    st = [int(a) for a in argv] or sorted({k[0] for k in d})
    for nr in st:
        for folge in H_FOLGEN:
            for n in range(1, 5):
                p = d.get((nr, folge, n))
                if not p:
                    continue
                s10, _, k10 = h_schwelle(p, 0.1)
                s1, _, k1 = h_schwelle(p, 0.01)
                kurz = " ".join("%.2f:%s/%s" % (e, p[e]["rest"], p[e]["bloecke"]) for e in sorted(p))
                print("Stufe %2d %-5s n=%d  10 %%: %s%6.2f  1 %%: %s%6.2f   %s" % (nr, folge, n, k10, s10, k1, s1, kurz))


H_NAME = {"0231": "(0,2,3,1) IR", "0000": "(0,0,0,0) nur rv 0", "0023": "(0,0,2,3) gemischt",
          "0031": "(0,0,3,1) gemischt, n_s", "x231": "(x,2,3,1) 1. verfehlt", "r023": "(r,0,2,3) Rauschen"}
H_NIE = 99.0                                   # C-Tafeln: „nie“ (S10 = 99, S1 = 100 → p_fehler = 1 bis +99 dB)
H_GEMISCHT_GRENZE_DB = 1.0                     # Verlust rv 0 statt rv 2 bei n = 2 (1 %), bis zu dem gemischt werden darf


def h_leiter():
    """LT10, LT1 je Stufe aus ergebnis/leiter.txt (LT:4-18)"""
    lt10, lt1 = {}, {}
    with open(os.path.join(ERGEBNIS, "leiter.txt")) as f:
        for z in f:
            m = re.match(r"\s*(\d+)\s.*?\|\s*(-?\d+\.\d+) dB\s*\|\s*(-?\d+\.\d+) dB", z)
            if m:
                lt10[int(m.group(1))], lt1[int(m.group(1))] = float(m.group(2)), float(m.group(3))
    assert sorted(lt10) == list(range(len(stufen.STUFEN)))
    return lt10, lt1


def h_eta(nr):
    """Nutzbits je Datenzelle der Stufe nr"""
    return stufen.groessen(nr)[1] / stufen.ZELLEN


def h_interp(werte, nr):
    """werte {gemessene Stufe: x} → (x an Stufe nr, gemessen?): linear in Bit je Zelle zwischen den gemessenen
    Nachbarn; ist ein Nachbar unendlich („nie“), ist es das Ergebnis auch (vorsichtig)."""
    if nr in werte:
        return werte[nr], True
    lo = max(s for s in werte if s < nr)
    hi = min(s for s in werte if s > nr)
    if np.isinf(werte[lo]) or np.isinf(werte[hi]):
        return float("inf"), False
    t = (h_eta(nr) - h_eta(lo)) / (h_eta(hi) - h_eta(lo))
    return werte[lo] + t * (werte[hi] - werte[lo]), False


def h_auswerten():
    d = h_lade(("H",))
    dv = h_lade(("Hv",))
    lt10, lt1 = h_leiter()
    zeilen = []

    def aus(t=""):
        print(t)
        zeilen.append(t)

    def quelle(nr, folge, n):
        """(Folge, n) des Fensters, in dem der Wert vermessen wurde (gleiche Zufallszahlen, Kopf Teil H)"""
        if folge in ("0000", "0023", "0031") and n == 1:
            return "0231", 1
        if folge in ("0023", "0031") and n == 2:
            return "0000", 2
        return folge, n

    def sw(nr, folge, n, ziel, grob=False):
        """(Schwelle, ±, Kennung) aus den Feinpunkten; grob=True: aus der Grobsuche, wenn keine Feinpunkte da sind"""
        f, m = quelle(nr, folge, n)
        p = d.get((nr, f, m))
        if not p and grob:
            s, pm, k = h_schwelle(dv.get((nr, f, m), {}), ziel)
            return s, pm, k + "g" if k in ("", ">", "<") else k
        return h_schwelle(p or {}, ziel)

    def wert(x):
        """Schwelle als Zahl: „nie“ (an allen Punkten bis ≥ 30 dB über der Erstsendung R ≥ Ziel) = inf"""
        s, _, k = x
        if k.startswith(">") and s >= 30:
            return float("inf")
        return s if k in ("", "g") else float("nan")

    def txt(x, pm=True):
        s, p, k = x
        if k.startswith(">") and s >= 30:
            return "   nie" + ("      " if pm else "")
        if k.startswith(">") or k.startswith("<"):
            return "%s%5.2f" % (k[0], s) + ("      " if pm else "")
        if np.isnan(s):
            return "     –" + ("      " if pm else "")
        g = "≈" if k == "g" else " "
        return ("%s%5.2f" % (g, s)) + (" ±%.2f" % p if pm and not np.isnan(p) else ("      " if pm else ""))

    def name(nr):
        return "%2d %-11s" % (nr, stufen.STUFEN[nr][2])

    # ------------------------------------------------------------------ Kopf
    punkte = {}
    for (nr, f, n), p in d.items():
        for e, w in p.items():
            punkte[(nr, f, e)] = (int(w["bloecke"]), int(w["sek"]))
    nb = sum(b for b, _ in punkte.values())
    ns = sum(s for _, s in punkte.values())
    pv = {(nr, f, e) for (nr, f, n), p in dv.items() for e in p}
    mf = sum(int(w["merker_falsch"]) for p in d.values() for w in p.values())
    nfrist = sum(int(w["frist"]) for p in d.values() for w in p.values())
    F = lf.FEST
    aus("HARQ in Festkomma bei 520 Zellen – Teil H von ldpc_fest_messung.py (Arbeitspaket C2.1, ng/fpga/einbau_plan_c.md §5.2)")
    aus("Rohdaten ergebnis/harq_fest.tsv (Teil H = Feinpunkte; Teil Hv = Grobsuche mit 200 Blöcken je Punkt im 1-/2-dB-Raster,")
    aus("nur für die Lage der Feinpunkte und für die mit ≈ markierten Werte), Protokolle ergebnis/harq_fest_*.log (vorlauf, f1–f7),")
    aus("Selbsttest ergebnis/harq_fest_selbsttest.log. Erzeugt mit „ldpc_fest_messung.py harq_auswerten“.")
    aus("")
    aus("Modell unverändert: ldpc_fest.FEST = %r, NCB_MAX = %d (wirkt bei Stufen 9, 12, 13, 14)." % (F, lf.NCB_MAX))
    aus("Kette wie ldpc_fest.txt Teil C: Zufallsnutzdaten → Kodierer → Ratenanpassung der RV → Bitverschachteler → Gray-QAM →")
    aus("reiner Rauschkanal → Max-Log-Softwerte mit wahrem N0 (ideale Kanalkenntnis) → Quantisierung (W_K 6) → Pufferplatz.")
    aus("Ablauf je Block wie im PL mit einem Pufferplatz (ldpc_fest.Zustand): jede empfangene Sendung wird sättigend in den Puffer")
    aus("addiert (W_L 9), Zeilenmaske = Vereinigung der Masken der empfangenen RV, danach dekodiert (20 Durchläufe, Abbruch im")
    aus("Lauf); ein Block mit richtigen Nutzbits (ideale Prüfsumme) ist fertig. Restfehler R_n = Anteil der Blöcke, die nach der")
    aus("n-ten empfangenen Sendung noch falsch sind. Gemeinsame Zufallszahlen: an einem Punkt sehen alle Folgen dieselben Blöcke")
    aus("und an derselben Stelle der Sendereihenfolge dasselbe Rauschen (gepaarter Vergleich).")
    aus("Folgen (Sendereihenfolge der rv):")
    aus("  (0,2,3,1)  IR, Vorgabe PE:75;  (0,0,0,0)  nur rv 0 (jede Wiederholung im gemischten Wort);")
    aus("  (0,0,2,3)  erste Wiederholung im gemischten Wort (rv 0), danach eigene Worte rv 2, 3 (Plan §5.2 C2.1);")
    aus("  (0,0,3,1)  dasselbe mit RV-Index = n_s nach C2-Naht §10 H4 (Gegenstück für die Festlegung in Abschnitt 4);")
    aus("  (x,2,3,1)  erste Sendung verfehlt, der Sender zählt sie: der Empfänger hat (2), (2,3), (2,3,1);")
    aus("  (r,0,2,3)  „0 nach Rauschen im Puffer“: die erste Sendung (rv 0) kam ohne Signal an, im Puffer liegt nur Rauschen")
    aus("             gleicher Leistung N0 mit Softwerten derselben Skala wie bei Signal (Empfänger glaubt Kanal 1: schlechtester")
    aus("             Fall), dann wiederholt die BS ohne Nachweis mit rv 0 (H4), danach 2, 3.")
    aus("  Gleich durch die gemeinsamen Zufallszahlen und daher nur einmal vermessen: n = 1 aller Folgen mit rv 0 vorn = (0,2,3,1)")
    aus("  n = 1; n = 2 von (0,0,2,3) und (0,0,3,1) = (0,0,0,0) n = 2.")
    aus("Schwelle = Es/N0 (dB je Datenzelle) bei 10 % bzw. 1 % Restfehler, linear in log10 zwischen den einschließenden Punkten")
    aus("(0,25-dB-Raster); ± = Zählstatistik wie in ldpc_fest.txt (Fehlerzahl an beiden Punkten um ±√f verschoben; Schätzung).")
    aus("Je Feinpunkt bis 40 Restfehler nach der höchsten dort gemessenen Sendung, mindestens 400, höchstens 1600 Blöcke (Stapel")
    aus("200). Feinpunkte %d mit %d Blöcken (%.0f Prozess-Minuten, je Lauf 4 Prozesse, jeder Lauf unter 540 s; Frist erreicht:"
        % (len(punkte), nb, ns / 60.0))
    aus("%d Punkte), Grobpunkte %d. „nie“ = an allen gemessenen Punkten bis +40 dB Restfehler über dem Ziel (bei +40 dB 400 von"
        % (nfrist, len(pv)))
    aus("400 Blöcken falsch). Merker 1 mit falschen Nutzbits (falsches Kodewort, nur die Prüfsumme fängt es):")
    aus("%d in allen Feinpunkten." % mf)

    # ------------------------------------------------------------------ 1. Selbsttest, Gegenprobe
    aus("")
    aus("=" * 118)
    aus("1. SELBSTTEST UND GEGENPROBE")
    st_log = os.path.join(ERGEBNIS, "harq_fest_selbsttest.log")
    bef = "?"
    if os.path.exists(st_log):
        for z in open(st_log):
            if z.startswith("Befunde:"):
                bef = z.split(":")[1].strip()
    aus("  ldpc_fest.py --selbsttest (Datei unverändert): Befunde %s (ergebnis/harq_fest_selbsttest.log; Prüfungen a–e)." % bef)
    aus("  Gegenprobe gegen ldpc_fest.txt Teil C (ldpc_fest.tsv; dort nur nach der n-ten Sendung dekodiert, andere Zufallszahlen,")
    aus("  4000 Blöcke je Punkt; Plan §5.2: Stufe 10 8,51/4,08 dB, Stufe 14 mit NCB 8192 13,55/7,38 dB bei n = 2/4), 1 %:")
    dc = lade()
    gp_ok = True
    for nr, v in ((10, "F6.9.6c"), (14, "F6.9.6c/8192")):
        for n in (2, 4):
            c = schwelle_pm(dc.get(("C", nr, "n%d:%s" % (n, v)), {}), 1e-2)
            h = sw(nr, "0231", n, 0.01)
            dd = h[0] - c[0]
            ok = abs(dd) <= 0.1
            gp_ok &= ok
            aus("    Stufe %2d n = %d: Teil C %6.2f ±%.2f   Teil H (0,2,3,1) %6.2f ±%.2f   Δ %+5.2f dB   Soll |Δ| ≤ 0,10: %s"
                % (nr, n, c[0], c[1], h[0], h[1], dd, "bestanden" if ok else "NICHT bestanden"))
    aus("  Gegenprobe %s." % ("bestanden" if gp_ok else "NICHT bestanden"))
    aus("  Zum Vergleich n = 1 gegen ldpc_fest.txt Teil B (F6.9.6c+, 1 %): " + ", ".join(
        "Stufe %d %+.2f dB" % (nr, sw(nr, "0231", 1, 0.01)[0] - schwelle_pm(dc.get(("B", nr, "F6.9.6c+"), {}), 1e-2)[0])
        for nr in (0, 2, 10, 14)) + " (Teil H − Teil B).")

    # ------------------------------------------------------------------ 2. Schwellen
    aus("")
    aus("=" * 118)
    aus("2. SCHWELLEN: Es/N0 in dB für 10 % / 1 % Restfehler nach n empfangenen Sendungen (± Zählstatistik der 1-%-Schwelle;")
    aus("   ≈ = nur Grobsuche, 200 Blöcke je Punkt im 1-dB-Raster, Unsicherheit dort einige Zehntel dB)")
    maxpm = maxpm10 = 0.0
    for nr in H_STUFEN:
        kd = lf.Kode(nr)
        aus("")
        aus("  Stufe %s  k %d bit, E %d, BG%d, Zc %d, Ncb %d" % (name(nr), kd.k, kd.e, kd.bg, kd.zc, kd.ncb))
        aus("    Folge                    |       n = 1          |       n = 2          |       n = 3          |       n = 4")
        for folge in ("0231", "0000", "0023", "0031", "x231", "r023"):
            if folge == "0031" and not any(k[0] == nr and k[1] == "0031" for k in d):
                continue
            t = "    %-24s |" % H_NAME[folge]
            for n in range(1, 5):
                if n > h_n(folge):
                    t += "          –           |"
                    continue
                s10 = sw(nr, folge, n, 0.1, grob=folge == "r023")
                s1 = sw(nr, folge, n, 0.01, grob=folge == "r023")
                if s1[2] == "" and not np.isnan(s1[1]):
                    maxpm = max(maxpm, s1[1])
                if s10[2] == "" and not np.isnan(s10[1]):
                    maxpm10 = max(maxpm10, s10[1])
                t += " %s %s |" % (txt(s10, False), txt(s1))
            aus(t.rstrip("|"))
    aus("")
    aus("  Größte Zählunsicherheit einer gemessenen Schwelle (Feinpunkte): 1 %% ±%.2f dB, 10 %% ±%.2f dB (Ziel ±0,15 dB); dazu die"
        % (maxpm, maxpm10))
    aus("  Interpolation im 0,25-dB-Raster – die Gegenprobe (Abschnitt 1, anderes Raster der Zufallszahlen, 4000 Blöcke je Punkt)")
    mf_z = [int(w["merker_falsch"]) for p in d.values() for w in p.values() if int(w["merker_falsch"]) > 0]
    aus("  weicht um höchstens 0,03 dB ab. Merker 1 mit falschen Nutzbits kam in %d Zeilen je 1–%d-mal vor (Spalte merker_falsch,"
        % (len(mf_z), max(mf_z) if mf_z else 0))
    aus("  nahe oder unter der Schwelle, meist Stufe 0): die Prüfsumme muss jeden Block bestätigen, der Merker allein genügt nicht.")

    # ------------------------------------------------------------------ 3. Vergleiche
    W = {(nr, f, n, z): wert(sw(nr, f, n, z, grob=f == "r023")) for nr in H_STUFEN for f in H_NAME
         for n in range(1, h_n(f) + 1) for z in (0.1, 0.01)}

    def w(nr, f, n, z=0.01):
        return W.get((nr, f, n, z), float("nan"))

    def dz(x):
        if np.isinf(x):
            return "   nie"
        return "     –" if np.isnan(x) else "%+6.2f" % x
    aus("")
    aus("=" * 118)
    aus("3. VERGLEICHE an der 1-%-Schwelle in dB (positiv = braucht mehr Es/N0)")
    aus("  (a) Gewinn der Wiederholung: Schwelle nach n − Schwelle nach der Erstsendung (negativ = Gewinn)")
    aus("      Stufe          | IR n=2  n=3   n=4   | nur rv 0 n=2  n=3   n=4  | 10·log10(n): −3,01 −4,77 −6,02")
    for nr in H_STUFEN:
        a = [w(nr, "0231", n) - w(nr, "0231", 1) for n in (2, 3, 4)]
        b = [w(nr, "0000", n) - w(nr, "0231", 1) for n in (2, 3, 4)]
        aus("      %s | %s %s %s | %s     %s %s" % (name(nr), *[dz(x) for x in a], *[dz(x) for x in b]))
    aus("  (b) Wiederholung im gemischten Wort (rv 0 statt der nächsten RV):")
    aus("      Stufe          | (0,0) − (0,2) | (0,0,2) − (0,2,3)  (0,0,2,3) − (0,2,3,1) | (0,0,3) − (0,0,2)  (0,0,3,1) − (0,0,2,3)")
    gem = {}
    for nr in H_STUFEN:
        gem[nr] = w(nr, "0000", 2) - w(nr, "0231", 2)
        aus("      %s |    %s     |       %s             %s         |       %s             %s"
            % (name(nr), dz(gem[nr]), dz(w(nr, "0023", 3) - w(nr, "0231", 3)), dz(w(nr, "0023", 4) - w(nr, "0231", 4)),
               dz(w(nr, "0031", 3) - w(nr, "0023", 3)), dz(w(nr, "0031", 4) - w(nr, "0023", 4))))
    aus("  (c) Spielraum am Arbeitspunkt der äußeren Schleife: S10 der Erstsendung − S1 nach zwei Sendungen = so weit darf das")
    aus("      SNR der zweiten Sendung unter das der ersten fallen, damit nach ihr höchstens 1 % fehlen (Funkversuch C1: SNR je")
    aus("      Unterrahmen streut um rund ±8 dB):")
    aus("      " + "  ".join("St. %d: IR %.1f / rv 0 %.1f" % (nr, w(nr, "0231", 1, 0.1) - w(nr, "0231", 2),
                                                             w(nr, "0231", 1, 0.1) - w(nr, "0000", 2)) for nr in H_STUFEN[:4]))
    aus("      " + "  ".join("St. %d: IR %.1f / rv 0 %.1f" % (nr, w(nr, "0231", 1, 0.1) - w(nr, "0231", 2),
                                                             w(nr, "0231", 1, 0.1) - w(nr, "0000", 2)) for nr in H_STUFEN[4:]))
    aus("  (d) Erste Sendung verfehlt (Empfänger hat nur die Wiederholungen), gegen den Neuanfang mit rv 0 (0), (0,2), (0,2,3):")
    aus("      Stufe          | (2) − (0)  (2,3) − (0,2)  (2,3,1) − (0,2,3)")
    for nr in H_STUFEN:
        aus("      %s |  %s       %s           %s" % (name(nr), dz(w(nr, "x231", 1) - w(nr, "0231", 1)),
                                                   dz(w(nr, "x231", 2) - w(nr, "0231", 2)), dz(w(nr, "x231", 3) - w(nr, "0231", 3))))
    aus("  (e) Rauschen im Puffer (r) gegen denselben Ablauf ohne die Rauschsendung (≈ = Grobsuche):")
    aus("      Stufe          | (r,0) − (0)  (r,0,2) − (0,2)  (r,0,2,3) − (0,2,3)")
    for nr in H_STUFEN:
        g2 = "≈" if not d.get((nr, "r023", 2)) else " "
        g3 = "≈" if not d.get((nr, "r023", 3)) else " "
        aus("      %s |   %s         %s%s           %s%s" % (name(nr), dz(w(nr, "r023", 1) - w(nr, "0231", 1)), g2,
                                                        dz(w(nr, "r023", 2) - w(nr, "0231", 2)), g3,
                                                        dz(w(nr, "r023", 3) - w(nr, "0231", 3))))

    # ------------------------------------------------------------------ 4. Festlegungen
    # größte Stufe, bis zu der jede gemessene Stufe bis einschließlich der nächsten gemessenen ≥ nr die Grenze hält
    gmax = -1
    for nr in range(len(stufen.STUFEN)):
        nach = min(s for s in H_STUFEN if s >= nr)
        if all(gem[s] <= H_GEMISCHT_GRENZE_DB for s in H_STUFEN if s <= nach):
            gmax = nr
        else:
            break
    gew = {n: [w(s, "0231", 1) - w(s, "0231", n) for s in H_STUFEN] for n in (2, 3, 4)}
    sp_ir = [w(s, "0231", 1, 0.1) - w(s, "0231", 2) for s in H_STUFEN]
    sp_0 = [w(s, "0231", 1, 0.1) - w(s, "0000", 2) for s in H_STUFEN]
    r2 = [w(s, "r023", 2) - w(s, "0231", 2) for s in H_STUFEN if s >= 9]
    s0 = [w(0, "0231", n) for n in (1, 2)]
    s0c = w(0, "0000", 2)
    aus("")
    aus("=" * 118)
    aus("4. ERGEBNIS UND FESTLEGUNGEN (für C2-Naht §10 H4/H12/H14 und die MAC, Arbeitspaket C2.7)")
    aus("  4.1 Stufe 0 mit zwei Sendungen (Plan §7 Nr. 14): 1 %% nach zwei Sendungen %.2f dB mit rv (0, 2), %.2f dB mit rv (0, 0)"
        % (s0[1], s0c))
    aus("      gegen %.2f dB nach einer – Gewinn %.2f bzw. %.2f dB; nach drei/vier Sendungen (IR) %.2f / %.2f dB. Bei Rate 1/5 liegt"
        % (s0[0], s0[0] - s0[1], s0[0] - s0c, w(0, "0231", 3), w(0, "0231", 4)))
    aus("      die Stufe schon an der Mutterrate von BG2 (1/5): rv 2 bringt kaum neue Bits, IR und reine Wiederholung sind gleich")
    aus("      gut (Abschnitt 3 b). Im LT-Bezug (Schätzung mit echter Kanalschätzung, LT:4 −0,31 dB) wären es %.2f dB nach zwei"
        % (lt1[0] + s0[1] - s0[0]))
    aus("      Sendungen – nur unter der Annahme, dass der Schätzverlust von LT gleich bleibt; er wächst aber zu kleinem SNR hin")
    aus("      (LT:4-8: 1,94 dB bei −0,31 dB, 0,81 dB bei +5,50 dB), der Wert ist also zu günstig (offen, nicht gemessen).")
    aus("  4.2 NGM_RV_FOLGE = Index (0, 1, 2, 3) = rv (0, 2, 3, 1) bleibt (PE:75): Gewinn nach 2/3/4 Sendungen %.1f … %.1f /"
        % (min(gew[2]), max(gew[2])))
    aus("      %.1f … %.1f / %.1f … %.1f dB (Abschnitt 3 a; andere Reihenfolgen nicht gemessen). ABWEICHUNG von C2-Naht §10 H4: der Index"
        % (min(gew[3]), max(gew[3]), min(gew[4]), max(gew[4])))
    aus("      einer Wiederholung im eigenen Wort ist NGM_RV_FOLGE[pos], nicht NGM_RV_FOLGE[n_s]. pos = Zahl der verschiedenen RV,")
    aus("      die der Empfänger nachweislich hat: 0 bei der Erstsendung und bei jedem Neuanfang des Pufferplatzes; nach einer")
    aus("      Sendung mit Nachweis, deren Index NGM_RV_FOLGE[pos] war, pos + 1 (höchstens 3); ohne Nachweis und nach rv 0 im")
    aus("      gemischten Wort bei pos ≥ 1 bleibt pos. n_s zählt wie in H4 weiter (Abbruch H5). Grund (Abschnitt 3 b): nach einer")
    aus("      gemischten Wiederholung gibt n_s die Folge (0,0,3,1), pos die gemessene (0,0,2,3); (0,0,3,1) braucht an Stufe 10/14")
    aus("      nach drei Sendungen %.2f/%.2f dB mehr (rv 3 lässt den Bereich von rv 2 aus), an Stufe 2 %.2f dB."
        % (w(10, "0031", 3) - w(10, "0023", 3), w(14, "0031", 3) - w(14, "0023", 3), w(2, "0031", 3) - w(2, "0023", 3)))
    aus("  4.3 Gemischtes oder eigenes Wort: rv 0 statt rv 2 bei der zweiten Sendung kostet %s dB (Stufen %s,"
        % ("/".join("%.2f" % gem[s] for s in H_STUFEN), "/".join(str(s) for s in H_STUFEN)))
    aus("      Abschnitt 3 b); danach holt (0,0,2,3) bis auf %.2f … %.2f dB auf (n = 3). Der Spielraum der zweiten Sendung am"
        % (min(w(s, "0023", 3) - w(s, "0231", 3) for s in H_STUFEN), max(w(s, "0023", 3) - w(s, "0231", 3) for s in H_STUFEN)))
    aus("      Arbeitspunkt (3 c) ist mit rv 0 an allen Stufen nur %.1f … %.1f dB, mit rv 2 %.1f … %.1f dB – bei ±8 dB Schwund je"
        % (min(sp_0), max(sp_0), min(sp_ir), max(sp_ir)))
    aus("      Unterrahmen entscheidet das, ob die zweite Sendung trägt. Festlegung: eine Wiederholung darf ins gemischte Wort")
    aus("      (rv 0), wenn der Verlust bei n = 2 höchstens %.1f dB ist (Schritt der äußeren Schleife 0,9 dB) – das sind die Stufen"
        % H_GEMISCHT_GRENZE_DB)
    aus("      0 … %d (Stufen 3, 4 sind nicht gemessen, ihr Nachbar 5 verliert %.2f dB → vorsichtig ausgeschlossen); darüber nur im"
        % (gmax, gem[5]))
    aus("      eigenen Wort; passt in diesem Unterrahmen keins mehr, wartet die Wiederholung (Frist H5 bleibt). Die Wiederholung im")
    aus("      gemischten Wort braucht dieselbe Stufe wie die neuen Blöcke (ein Wort, eine Stufe).")
    aus("  4.4 Neuanfang des Pufferplatzes ⇒ RV-Index 0: rv 2 allein (x) wird ab Stufe 2 nie dekodiert (bis +40 dB kein Block,")
    aus("      Abschnitt 3 d), nur bei Stufe 0 (Rate 1/5) gleich gut wie rv 0. Die BS weiß im UL, wann ihr Platz neu beginnt (H12:")
    aus("      nach einer Sendung ohne Signal oder mit W5.verloren ≠ 0, RX_DESC.neu = 1) – dann pos = 0, das Wort trägt Index 0. Im")
    aus("      DL kann die BS nicht wissen, ob das UE den Schlitz hatte (Verlust 1–4 bei gehörtem Wort, Nachweis über einen anderen")
    aus("      Schlitz des Worts): dann ist die nächste Sendung (rv 2) verloren, (2,3) liegt %.2f … %.2f dB über (0,2) und (2,3,1)"
        % (min(w(s, "x231", 2) - w(s, "0231", 2) for s in H_STUFEN), max(w(s, "x231", 2) - w(s, "0231", 2) for s in H_STUFEN)))
    aus("      %.2f … %+.2f dB gegen (0,2,3) – der Block kommt mit einer Sendung mehr durch; hingenommen (seltener Fall)."
        % (min(w(s, "x231", 3) - w(s, "0231", 3) for s in H_STUFEN), max(w(s, "x231", 3) - w(s, "0231", 3) for s in H_STUFEN)))
    aus("  4.5 Rauschen im Puffer: Softwerte einer Sendung ohne Signal mit voller Skala kosten nach rv 0 an Stufe 0/2/5")
    aus("      %.1f/%.1f/%.1f dB, ab Stufe 9 (64QAM, 256QAM) dekodiert (r,0) bis +40 dB keinen Block, (r,0,2) liegt grob %.0f … %.0f dB"
        % (tuple(w(s, "r023", 1) - w(s, "0231", 1) for s in (0, 2, 5)) + (min(r2), max(r2))))
    aus("      über (0,2). H12 (UL: nach einer Sendung ohne Signal neu = 1) ist damit zwingend, nicht nur günstig. Im DL hängt es an der")
    aus("      Skala der Softwerte im PL: rechnet der Entzerrer mit Kanal und Rauschen des Schlitzes (Referenz ohne Signal → kleine")
    aus("      Softwerte), ist der Fall harmlos; das hat diese Messung nicht geprüft (offen, Prüfstand eq_demap bzw. kette).")
    aus("  4.6 S10 nach n Sendungen (H14, Planer): Tafel NGM_S10_N unten = LT10 + (Schwelle nach n − Schwelle nach 1) der Folge")
    aus("      (0,2,3,1), d. h. der hier gemessene Gewinn auf die Stufentabelle LT (echte Schätzung, eine Sendung) übertragen; Zeile")
    aus("      n = 1 = LT10 wie S10 in ngm_plan.c. Stufen 1, 3, 4, 6, 7, 8, 11, 13 sind nicht gemessen: Gewinn linear in Bit je Zelle")
    aus("      zwischen den gemessenen Nachbarn (Schätzung). Die äußere Schleife (H14) zählt nur Erstsendungen; die Zeilen n ≥ 2")
    aus("      dienen der Entscheidung, ob unter S10(0) noch Daten geplant werden (Stufe 0 mit Wiederholung bis NGM_S10_N[1][0]")
    aus("      bzw. [3][0]) und dem PHY-Ersatz. Gilt nur im Rauschkanal; die Funkversuche zeigen 1-%-Punkte rund 2,5 dB über dem")
    aus("      Modell ohne Schwund – das gleicht Δ der äußeren Schleife aus, nicht diese Tafel.")
    aus("  4.7 Verlustkurven für phy_ersatz: (S10, S1) je Klasse, n und Stufe im LT-Bezug (unten), log10 linear wie p_fehler().")

    # ------------------------------------------------------------------ 5. C-Initialisierer
    stn = list(range(len(stufen.STUFEN)))
    klassen = (("0231", "IR: rv 0, 2, 3, 1"), ("0000", "nur rv 0 (jede Wiederholung gemischt)"),
               ("0023", "gemischt, dann eigene Worte: rv 0, 0, 2, 3"),
               ("x231", "erste Sendung verfehlt, Empfänger hat rv 2, 3, 1 (n ≤ 3)"),
               ("r023", "Rauschen im Puffer, dann rv 0, 2, 3 (n ≤ 3; n = 2, 3 aus der Grobsuche)"))

    def tafel(folge, n, z):
        """Werte je Stufe im LT-Bezug: LT + (Schwelle(folge, n) − Schwelle(0231, 1)); (Wert, gemessen?)"""
        lt = lt10 if z == 0.1 else lt1
        if n > h_n(folge):
            return [(float("inf"), True)] * len(stn)
        dif = {s: w(s, folge, n, z) - w(s, "0231", 1, z) for s in H_STUFEN}
        aus_ = []
        for s in stn:
            x, gm = h_interp(dif, s)
            aus_.append((lt[s] + x, gm))
        return aus_

    def czahl(x, z):
        assert not np.isnan(x), "Tafelwert fehlt"
        if np.isinf(x):
            return "%5.1f" % (H_NIE if z == 0.1 else H_NIE + 1)
        return "%6.2f" % x

    def cfeld(werte, z, einr):
        t = einr + "{ " + ", ".join(czahl(x, z).strip() for x, _ in werte) + " }"
        return t

    aus("")
    aus("=" * 118)
    aus("5. C-INITIALISIERER (wörtlich für C2.7; Werte gerundet auf 0,01 dB; die interpolierten Stufen nennt der Kommentar)")
    interp = [s for s in stn if s not in H_STUFEN]
    aus("")
    aus("/* --- C2.1, ng/sim/ergebnis/harq_fest.txt (Festkomma ldpc_fest.FEST, 520 Zellen, reiner Rauschkanal) --- */")
    aus("/* RV-Index (Wort [3:2], rv = (0, 2, 3, 1)[Index]) einer Wiederholung im eigenen Wort, indiziert mit pos (nicht n_s):")
    aus(" * pos = 0 bei der Erstsendung und bei jedem Neuanfang des Pufferplatzes (UL: RX_DESC.neu = 1); nach einer Sendung mit")
    aus(" * Nachweis, deren Index NGM_RV_FOLGE[pos] war: pos = min(pos + 1, 3); sonst (ohne Nachweis; rv 0 im gemischten Wort bei")
    aus(" * pos >= 1) bleibt pos. n_s zählt für den Abbruch (H5) wie bisher. Ein Wort mit neuem Block trägt Index 0 (H4). */")
    aus("static const uint8_t NGM_RV_FOLGE[NGM_HARQ_SEND_MAX] = { 0u, 1u, 2u, 3u };")
    aus("/* Wiederholung im gemischten Wort (rv 0, neben neuen Blöcken derselben Stufe) nur bis zu dieser Stufe: Verlust gegen rv 2")
    aus(" * bei n = 2 höchstens %.1f dB (gemessen %s an den Stufen %s); darüber nur im eigenen Wort, sonst"
        % (H_GEMISCHT_GRENZE_DB, "/".join("%.2f" % gem[s] for s in H_STUFEN), "/".join(str(s) for s in H_STUFEN)))
    aus(" * wartet sie (Frist H5). */")
    aus("#define NGM_GEMISCHT_MAX_STUFE %du" % gmax)
    aus("/* Es/N0 in dB für 10 % Restfehler nach n = 1 … 4 Sendungen mit NGM_RV_FOLGE, Bezug LT:4-18 (Zeile n = 1 = S10 in")
    aus(" * ngm_plan.c); n >= 2: LT10 + gemessener Gewinn im Rauschkanal. Interpoliert (Bit je Zelle): Stufen %s. */"
        % ", ".join(str(s) for s in interp))
    aus("static const double NGM_S10_N[NGM_HARQ_SEND_MAX][NGM_STUFEN] = {")
    for n in range(1, 5):
        aus(cfeld(tafel("0231", n, 0.1), 0.1, "    ") + ("," if n < 4 else "") + "   /* n = %d */" % n)
    aus("};")
    aus("")
    aus("/* phy_ersatz.c: Restfehler nach n empfangenen Sendungen, log10 linear durch (S10, S1) wie p_fehler(), Bezug LT wie")
    aus(" * LT10/LT1 (n = 1 der Klasse 0 = LT10/LT1). Index [Klasse][n − 1][Stufe]; Klassen:")
    for i, (f, t) in enumerate(klassen):
        aus(" *   %d = %s" % (i, t))
    aus(" * %.0f/%.0f = nie (bis +40 dB kein Block richtig) oder für diese Klasse nicht definiert (n = 4 bei 3, 4). Interpoliert"
        % (H_NIE, H_NIE + 1))
    aus(" * (Bit je Zelle, ein „nie“-Nachbar ergibt „nie“): Stufen %s. Wahl der Klasse aus dem Pufferplatz: kein rv 0" % ", ".join(str(s) for s in interp))
    aus(" * im Puffer → 3; vorher eine Sendung ohne Signal mit neu = 0 → 4; nur rv 0 → 1; zweite Sendung rv 0, danach andere → 2;")
    aus(" * sonst 0. Schwankendes SNR (Schätzung, nicht gemessen): SNR = 10·log10(Mittel der linearen SNR der n Sendungen),")
    aus(" * P(falsch nach n | falsch nach n − 1) = R_n / R_(n − 1) mit diesen Kurven. */")
    aus("#define HQ_KLASSEN 5")
    for nm, z in (("HQ10", 0.1), ("HQ1", 0.01)):
        aus("static const double %s[HQ_KLASSEN][4][NGM_STUFEN] = {" % nm)
        for i, (f, t) in enumerate(klassen):
            aus("    {   /* %d: %s */" % (i, t))
            for n in range(1, 5):
                aus(cfeld(tafel(f, n, z), z, "        ") + ("," if n < 4 else ""))
            aus("    }" + ("," if i < len(klassen) - 1 else ""))
        aus("};")

    with open(H_TXT, "w") as f:
        f.write("\n".join(zeilen) + "\n")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "kurve":
        kurve(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "auswerten":
        auswerten()
    elif len(sys.argv) > 1 and sys.argv[1] == "harq":
        h_lauf(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "harq_lage":
        h_lage(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "harq_auswerten":
        h_auswerten()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
