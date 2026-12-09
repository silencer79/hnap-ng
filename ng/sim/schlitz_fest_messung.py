#!/usr/bin/env python3
"""schlitz_fest_messung.py – Messungen zum Festkommamodell des HNAP-NG-Schlitzes (schlitz_fest.py).

  schlitz_fest_messung.py lauf TEIL [--stufen 0,2,7] [--proz 4] [--zeit 420] [--nmin 4000] [--fehler 100]
        TEIL A … G, S (siehe unten); hängt Zeilen an ergebnis/schlitz_fest.tsv an (bei Wiederholung gilt die letzte Zeile);
        schon gemessene Punkte werden übernommen, ein abgebrochener Lauf lässt sich also fortsetzen.
  schlitz_fest_messung.py auswerten        ergebnis/schlitz_fest.tsv → ergebnis/schlitz_fest.txt
  schlitz_fest_messung.py pruefe           Selbstprüfung der Gleitkomma-Nachbildung mit Vorwissen gegen nachfuehrung.py

Kette für A, B, C, E, G: Zufallsnutzbits (k aus stufen.groessen) → ldpc_fest.Kode.kodiere → Sendereihenfolge f → Zellen →
Sender → schlitz.kanal (Rauschen, Zeitlage, Ablage, Wege) → auf den Pegel skaliert, gerundet und auf s16 begrenzt →
Empfänger → Softwerte in Reihenfolge e → ldpc_fest (FEST: 6/9/6 bit, ⌊3x/4⌋, 20 Durchläufe, eine Sendung rv0).
Blockfehler = Nutzbits nicht fehlerfrei. Beide Empfänger sehen denselben ganzzahligen Abtaststrom; alle Varianten
eines Punktes dieselben Blöcke (gepaarter Vergleich). Je Punkt 100 Blockfehler oder 4000 Blöcke (Variante mit den
wenigsten Fehlern zählt); Punkte auf dem 0,25-dB-Raster, gesucht bis jede Variante bei 1 % eingeschlossen ist.
Nennpegel = Effektivwert 8196 des Signals (Rauschen kommt dazu).

Varianten:  <Kern>[:<Name>=<Wert>,…]
  G    Gleitkomma schlitz.Schlitz.empfange(phase_glatt = −1)          Gp   dasselbe mit reiner Phasengerade
  F    Festkomma schlitz_fest.empfange, Satz FEST, komplexe Gerade    Fp   dasselbe mit reiner Phasengerade
  Gn   Gleitkomma nachfuehrung.empfange (Kanal gemittelt, Gerade, g_min 1/4; ohne komplexe Gerade)
  Gnk  Gleitkomma mit Vorwissen und komplexer Gerade (Nachbildung gleit_nachf unten; „pruefe" vergleicht sie mit
       nachfuehrung.py)
  Fn   Festkomma mit Vorwissen, reine Phasengerade                     Fnk  Festkomma mit Vorwissen, komplexe Gerade
  Namen für F…: Felder von schlitz_fest.Param (sh_y, w_y, f_v, w_v, w_z, n_z, f_g, cap, gewichtet, w_q, skala, p_roh) und
  die Schalter mitteln, sh_max, gerade;  für G…: skala; für Gn/Gnk außerdem mitteln, gerade, g_min.
  Die Gleitkomma-Empfänger benutzen dieselbe Softwert-Skala wie das Modell (ldpc_fest.SKALA6 × schlitz_fest.SKALA_FAKTOR).
Fälle (Kanal und Sender):
  nenn      ein Weg, Zeitlage 0, Ablage 0 (mit Vorwissen: je Verbindung gleichverteilt ±400 Hz, fest über die Schlitze)
  pegel<dB> Eingangspegel gegen Nennpegel      zeit<n> Zeitlage in Abtastwerten      abl<Hz> Ablage
  zweiweg   zwei Wege 0 und 2 Abtastwerte, gleiche Leistung, Zufallsphasen je Block
  sgw       Gleitkomma-Sender mit Fenster W1 und Tiefpass G33 (wie funkversuch.welle)    sfest  Festkomma-Sender
Mit Vorwissen: je Verbindung 14 Schlitze nacheinander (neue Daten, neues Rauschen, freie gemeinsame Phase je
Schlitz), gezählt werden die Schlitze 9 … 14 (eingeschwungen), wie nachfuehrung_messung.py.

Teile:
  A  Festkomma gegen Gleitkomma an den Stufen 0, 2, 7, 10, 14, ohne und mit Vorwissen
  B  einzelne Stellen: Y-Skalierung, V mit 12 bit, z schmaler, Phasengerade gewichtet/ungewichtet, Skala der Softwerte
     (gemessen vor der Festlegung von V und Skala; die Varianten nennen deshalb V s18 und Skala-Faktor 1 ausdrücklich)
  S  Skala der Softwerte fein (Faktor 0,5 … 1,41 auf ldpc_fest.SKALA6), V mit 9 bit
  C  Robustheit an Stufe 0, 10, 14: Pegel, Zeitlage, Ablage, zwei Wege
  D  Sender: Fehlervektor, Reserve zur Sendemaske, Spitzen und Sättigung (keine Blockfehlermessung)
  E  Festkomma-Sender → Kanal → Festkomma-Empfänger an Stufe 0, 10, 14
  F  echte Aufnahmen ng/funk/aufnahmen (Rahmung wie funkversuch.py): Festkomma gegen Gleitkomma je Schlitz
  G  Einschwingen mit Vorwissen: Blockfehler je Schlitznummer, Gewichte als Schiebungen gegen 1/(n+1)
"""
import os
import sys
import time
import zlib
from multiprocessing import Pool

sys.dont_write_bytecode = True
import numpy as np

import nachfuehrung
import schlitz_fest as sf
import stufen
from nachfuehrung import TSYM
from qam import QAM
from schlitz import CP, FS, NFFT, NSYM, RAND, SYM, kanal

HIER = os.path.dirname(os.path.abspath(__file__))
ERGEBNIS = os.path.join(HIER, "ergebnis")
TSV = os.path.join(ERGEBNIS, "schlitz_fest.tsv")
TXT = os.path.join(ERGEBNIS, "schlitz_fest.txt")
AUFNAHMEN = os.path.join(HIER, "..", "funk", "aufnahmen")
LAEUFE = os.path.join(HIER, "..", "funk", "laeufe")
SPALTEN = ["teil", "stufe", "fall", "variante", "esn0_db", "bloecke", "fehler", "bler", "zusatz", "sek"]
SL = sf._SL
STAPEL = 250
T_SCHLITZE, EINSCHWINGEN = 14, 8
# Startwerte der Suche: Schwellen aus ergebnis/leiter.txt (ohne Vorwissen) und ergebnis/nachfuehrung.txt (mit, Fall fk)
START = [-0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43]
START_N = {0: -1.66, 2: 2.09, 7: 10.6, 10: 15.81, 14: 22.69}
SCHALTER = ("mitteln", "sh_max", "gerade")
_Q = {}


def qam(qm):
    if qm not in _Q:
        _Q[qm] = QAM(qm)
    return _Q[qm]


# ---------------------------------------------------------------------------------------------------- Varianten, Fälle
def variante(text):
    kern, _, opt = text.partition(":")
    o = dict(x.split("=") for x in opt.split(",")) if opt else {}
    d = {"text": text, "art": kern[0], "nachf": "n" in kern, "komplex": (kern in ("G", "F", "Gnk", "Fnk"))}
    assert kern in ("G", "Gp", "F", "Fp", "Gn", "Gnk", "Fn", "Fnk"), text
    if d["art"] == "F":
        pk = {k: (float(v) if k == "skala" else bool(int(v)) if k in ("gewichtet", "p_roh") else int(v)) for k, v in o.items() if k not in SCHALTER}
        d["par"] = sf.Param(**pk) if pk else sf.FEST
        d["schalter"] = {k: int(v) for k, v in o.items() if k in SCHALTER}
    else:
        d["mitteln"] = bool(int(o.get("mitteln", 1)))
        d["gerade"] = bool(int(o.get("gerade", 1)))
        d["g_min"] = float(o.get("g_min", 0.25))
        d["skala"] = float(o["skala"]) if "skala" in o else None
    return d


def fall(text):
    d = {"pegel": 0.0, "versatz": 0, "cfo": 0.0, "wege": None, "sender": "g"}
    for t in text.split(","):
        if t == "nenn":
            pass
        elif t.startswith("pegel"):
            d["pegel"] = float(t[5:])
        elif t.startswith("zeit"):
            d["versatz"] = int(t[4:])
        elif t.startswith("abl"):
            d["cfo"] = float(t[3:])
        elif t == "zweiweg":
            d["wege"] = [(0, 1.0), (2, 1.0)]
        elif t in ("sgw", "sfest"):
            d["sender"] = t[1:]
        else:
            raise ValueError(text)
    return d


# ---------------------------------------------------------------------------------------------------- Kette
_SND = None


def welle_gleit(zellen):
    """Zellen (B, 520) → Schlitz mit Fenster W1 und Tiefpass G33 in Gleitkomma (B, 985), mittlere Leistung 1;
    wie funkversuch.welle mit spektrum_form.filter_aus("G33"); Laufzeit 16 Abtastwerte"""
    from spektrum_form import filter_aus
    B = zellen.shape[0]
    x = SL.sende(zellen).reshape(B, NSYM, SYM)
    y = x.copy()
    y[:, 0, 0] *= 0.5
    y[:, 1:, 0] = 0.5 * x[:, 1:, 0] + 0.5 * x[:, :-1, 4]
    aus = np.zeros((B, NSYM * SYM + 1), dtype=np.complex128)
    aus[:, :NSYM * SYM] = y.reshape(B, -1)
    aus[:, NSYM * SYM] = 0.5 * x[:, -1, 4]
    h = filter_aus("G33", SL.traeger)[1]
    return np.array([np.convolve(a, h) for a in aus])


def erzeuge(nr, fl, esn0, rng, B, cfo=None, phase=False):
    """→ Nutzbits (B, k), Abtaststrom sr, si (B, ≥ 968) s16 mit Schlitzbeginn bei RAND"""
    global _SND
    kd = sf.kode(nr)
    bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
    f = kd.sende_f(kd.kodiere(bits), 0)
    vor = 0
    if fl["sender"] == "g":
        x = SL.sende(qam(kd.qm).moduliere(f))
    elif fl["sender"] == "gw":
        x, vor = welle_gleit(qam(kd.qm).moduliere(f)), 16
    else:
        if _SND is None:
            _SND = sf.Sender()
        s = _SND.sende(kd.qm, f)
        x, vor = (s["nach_i"] + 1j * s["nach_q"]) / float(sf.AUSSTEUERUNG), 16
    r, _ = kanal(x, rng, esn0, versatz=fl["versatz"], cfo_hz=fl["cfo"] if cfo is None else cfo, wege=fl["wege"],
                 rueck=SL.rueck, n_seite=stufen.N_SEITE)
    r = r[:, vor:]
    if phase:
        r = r * np.exp(2j * np.pi * rng.random(B))[:, None]
    sr, si = sf.strom_aus_gleit(r, fl["pegel"])
    return bits, sr, si


def gleit_nachf(sl, r, k, kanal_mitteln=True, gerade=True, g_min=0.25, komplex=False):
    """Gleitkomma-Empfänger mit Vorwissen: Abschrift von nachfuehrung.empfange, erweitert um die komplexe Gerade
    (komplex = True, wie schlitz.Schlitz.empfange mit phase_glatt = −1). Mit komplex = False gleich nachfuehrung.py
    (Aufruf „pruefe")."""
    B = r.shape[0]
    GERADE, UNGERADE, REF = sl.gerade, sl.ungerade, sl.ref
    start = RAND - sl.rueck
    anf = k.n == 0
    s0 = r[:, start + CP: start + CP + NFFT]
    c = np.sum(s0[:, 32:] * np.conj(s0[:, :32]), axis=1)
    k.df = np.where(anf, np.angle(c) / (2 * np.pi * 32) * FS, k.df)
    n = np.arange(r.shape[1])
    r = r * np.exp(-2j * np.pi * (k.df / FS)[:, None] * n[None, :])
    c = c * np.exp(-2j * np.pi * 32 * k.df / FS)
    gc = np.maximum(1.0 / np.maximum(k.n, 1), g_min)
    k.c = np.where(anf, 0.0, (1 - gc) * k.c + gc * c)
    verloren = np.abs(np.angle(k.c)) / (2 * np.pi * 32) * FS > nachfuehrung.GROB_HZ
    sym = r[:, start: start + NSYM * SYM].reshape(B, NSYM, SYM)[:, :, CP:]
    Y = np.fft.fft(sym, axis=2) / sl.skal
    Hg = Y[:, 0, GERADE % NFFT] / REF
    n0 = np.mean(np.abs(Y[:, 0, UNGERADE % NFFT]) ** 2, axis=1)
    g = np.maximum(1.0 / (k.n + 1), g_min)
    if kanal_mitteln:
        dreh = np.sum(Hg * np.conj(k.hg), axis=1)
        dreh = dreh / np.maximum(np.abs(dreh), 1e-30)
        k.hg = np.where(anf[:, None], Hg, (1 - g[:, None]) * k.hg * dreh[:, None] + g[:, None] * Hg)
        k.n0 = np.where(anf, n0, (1 - g) * k.n0 + g * n0)
        k.v = np.where(anf, 1.0, (1 - g) ** 2 * k.v + g ** 2)
    else:
        k.hg, k.n0, k.v = Hg, n0, np.ones(B)
    hg, n0 = k.hg, k.n0
    snr = 10 * np.log10(np.maximum(np.mean(np.abs(hg) ** 2, axis=1) - k.v * n0 / 2.0, 1e-9) / n0) - 10 * np.log10(k.v)
    wahl = np.argmin(np.abs(snr[:, None] - np.array(sl.WIENER_DB)[None, :]), axis=1)
    H = np.empty((B, len(sl.traeger)), dtype=np.complex128)
    for w in range(len(sl.W)):
        sel = wahl == w
        if sel.any():
            H[sel] = hg[sel] @ sl.W[w].T
    z = np.sum(Y[:, 1:, sl.pilot % NFFT] * np.conj(H[:, None, sl.pi] * sl.pwert[None]), axis=2)
    a = np.angle(np.sum(z[:, 1:] * np.conj(z[:, :-1]), axis=1))
    m = np.arange(NSYM - 1)[None, :]
    b = np.angle(np.sum(z * np.exp(-1j * a[:, None] * m), axis=1))
    rest = np.angle(z * np.exp(-1j * (b[:, None] + a[:, None] * m)))
    w = np.abs(z)
    sw, swm, swmm = w.sum(1), (w * m).sum(1), (w * m * m).sum(1)
    swr, swmr = (w * rest).sum(1), (w * m * rest).sum(1)
    det = sw * swmm - swm ** 2
    a = a + (sw * swmr - swm * swr) / det
    b = b + (swmm * swr - swm * swmr) / det
    rest_hz = a / (2 * np.pi * TSYM)
    if gerade:
        phase = b[:, None] + a[:, None] * m
    else:
        phase = np.angle(np.sum(z, axis=1))[:, None] + 0.0 * m
    k.df = k.df + g * rest_hz
    k.n = np.where(verloren, 0, k.n + 1)
    k.neu += int(verloren.sum())
    gm = np.exp(1j * phase)
    if komplex:
        gz = z * np.exp(-1j * phase) / np.sum(np.abs(H[:, sl.pi]) ** 2, axis=1)[:, None]
        mm = np.arange(NSYM - 1) - (NSYM - 2) / 2.0
        g0 = gz.mean(axis=1)
        g1 = (gz * mm[None, :]).sum(axis=1) / np.sum(mm ** 2)
        gm = gm * (g0[:, None] + g1[:, None] * mm[None, :])
    Hs = H[:, None, sl.di] * gm[:, :, None]
    gg = np.abs(Hs) ** 2
    ent = (Y[:, 1:, sl.daten % NFFT] * np.conj(Hs) / gg).reshape(B, -1)
    n0z = (n0[:, None, None] / gg).reshape(B, -1)
    return ent, n0z, rest_hz


class Empf:
    """Ein Empfänger (Variante) mit seinem Zustand (Kontext je Verbindung)"""

    def __init__(self, vtext, nr, B):
        self.v = variante(vtext)
        self.nr, self.B = nr, B
        self.qm = stufen.groessen(nr)[0]
        self.neu()

    def neu(self):
        if self.v["art"] == "F":
            self.k = sf.Kontext(self.B)
        else:
            self.k = nachfuehrung.Kontext(self.B, len(SL.gerade))

    def soft(self, sr, si):
        """→ Softwerte (B, E) in Reihenfolge e, 6 bit"""
        v = self.v
        if v["art"] == "F":
            ktx = self.k if v["nachf"] else sf.Kontext(sr.shape[0])
            Z = sf.empfange(sr, si, RAND, self.qm, ktx, par=v["par"], komplex=int(v["komplex"]), **v["schalter"])
            if v["nachf"]:
                self.k = Z["ktx"]
            return Z["soft"]
        rg = sr + 1j * si
        if v["nachf"]:
            ent, n0z, _ = gleit_nachf(SL, rg, self.k, kanal_mitteln=v["mitteln"], gerade=v["gerade"], g_min=v["g_min"],
                                      komplex=v["komplex"])
        else:
            ent, n0z = SL.empfange(rg, phase_glatt=-1 if v["komplex"] else None)[:2]
        return sf._soft_gleit(self.nr, ent, n0z, v["skala"])


def saat(nr, ftext, esn0, stapel):
    # die Sender sgw und sfest bekommen dieselben Nutzdaten und dasselbe Rauschen (gepaarter Vergleich in Teil E)
    ftext = ftext.replace("sfest", "sgw")
    return [nr, zlib.crc32(ftext.encode()) & 0xFFFF, int(round(esn0 * 100)) + 100000, stapel]


def punkt(auftrag):
    """Ein Messpunkt für alle Varianten einer Gruppe → Zeilen der TSV"""
    teil, nr, ftext, vtexte, esn0, nmin, ziel = auftrag
    t0 = time.time()
    fl = fall(ftext)
    nachf = variante(vtexte[0])["nachf"]
    assert all(variante(v)["nachf"] == nachf for v in vtexte)
    empf = [Empf(v, nr, STAPEL) for v in vtexte]
    fehler = np.zeros(len(vtexte), dtype=np.int64)
    its = np.zeros(len(vtexte))
    bloecke = stapel = 0
    while bloecke < nmin and fehler.min() < ziel:
        rng = np.random.default_rng(saat(nr, ftext + ("#n" if nachf else ""), esn0, stapel))
        if nachf:
            cfo = rng.uniform(-400.0, 400.0, STAPEL) + fl["cfo"]
            for e in empf:
                e.neu()
            for t in range(T_SCHLITZE):
                bits, sr, si = erzeuge(nr, fl, esn0, rng, STAPEL, cfo=cfo, phase=True)
                for i, e in enumerate(empf):
                    s = e.soft(sr, si)
                    if t >= EINSCHWINGEN:
                        dec, it, _ = sf.dekodiere(nr, s)
                        fehler[i] += int((dec != bits).any(axis=1).sum())
                        its[i] += float(it.sum())
                if t >= EINSCHWINGEN:
                    bloecke += STAPEL
        else:
            bits, sr, si = erzeuge(nr, fl, esn0, rng, STAPEL)
            for i, e in enumerate(empf):
                dec, it, _ = sf.dekodiere(nr, e.soft(sr, si))
                fehler[i] += int((dec != bits).any(axis=1).sum())
                its[i] += float(it.sum())
            bloecke += STAPEL
        stapel += 1
        if bloecke >= 2 * STAPEL and fehler.min() == bloecke:
            break
    sek = time.time() - t0
    return [(teil, nr, ftext, v, esn0, bloecke, int(fehler[i]), fehler[i] / bloecke, "it=%.2f" % (its[i] / bloecke), sek)
            for i, v in enumerate(vtexte)]


def punkt_g(auftrag):
    """Teil G: Blockfehler je Schlitznummer t = 0 … 9 nach dem Anfang (ohne Einschwingen), alle Varianten gepaart"""
    teil, nr, ftext, vtexte, esn0, nmin, ziel = auftrag
    t0 = time.time()
    fl = fall(ftext)
    T = 10
    empf = [Empf(v, nr, STAPEL) for v in vtexte]
    fehler = np.zeros((len(vtexte), T), dtype=np.int64)
    bloecke = stapel = 0
    while bloecke < nmin:
        rng = np.random.default_rng(saat(nr, ftext + "#g", esn0, stapel))
        cfo = rng.uniform(-400.0, 400.0, STAPEL)
        for e in empf:
            e.neu()
        for t in range(T):
            bits, sr, si = erzeuge(nr, fl, esn0, rng, STAPEL, cfo=cfo, phase=True)
            for i, e in enumerate(empf):
                dec, _, _ = sf.dekodiere(nr, e.soft(sr, si))
                fehler[i, t] += int((dec != bits).any(axis=1).sum())
        bloecke += STAPEL
        stapel += 1
    sek = time.time() - t0
    return [(teil, nr, "t=%d" % t, v, esn0, bloecke, int(fehler[i, t]), fehler[i, t] / bloecke, "", sek)
            for i, v in enumerate(vtexte) for t in range(T)]


# ---------------------------------------------------------------------------------------------------- TSV
def schreibe(zeilen):
    neu = not os.path.exists(TSV)
    with open(TSV, "a") as f:
        if neu:
            f.write("\t".join(SPALTEN) + "\n")
        for z in zeilen:
            teil, nr, ftext, v, esn0, b, fe, bler, zus, sek = z
            f.write("%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%.0f\n" % (
                teil, nr, ftext, v, "NA" if esn0 is None else "%.2f" % esn0, b, fe,
                bler if isinstance(bler, str) else "%.6g" % bler, zus, sek))


def lies():
    """→ dict (teil, stufe, fall, variante) → {esn0: (bloecke, fehler, bler, zusatz)}; spätere Zeilen ersetzen frühere"""
    d = {}
    if not os.path.exists(TSV):
        return d
    for z in open(TSV).read().splitlines()[1:]:
        f = z.split("\t")
        if len(f) < len(SPALTEN):
            continue
        es = None if f[4] == "NA" else float(f[4])
        d.setdefault((f[0], f[1], f[2], f[3]), {})[es] = (f[5], f[6], f[7], f[8])
    return d


def kurve(daten, teil, nr, ftext, v):
    """→ sortierte Liste (esn0, bloecke, fehler)"""
    k = daten.get((teil, str(nr), ftext, v), {})
    return sorted((es, int(b), int(fe)) for es, (b, fe, _, _) in k.items() if es is not None)


def schwelle(k, ziel=1e-2, d0=0, d1=0):
    """Es/N0 bei Blockfehlerrate ziel: linear in log10 zwischen den einschließenden Nachbarpunkten (Abstand 0,25 dB);
    d0, d1: Fehlerzahlen der beiden Punkte um d·Wurzel(f) verschoben (Zählstatistik). nan, wenn nicht eingeschlossen."""
    p = [(e, b, f) for e, b, f in k]
    for (e0, b0, f0), (e1, b1, f1) in zip(p, p[1:]):
        if f0 / b0 >= ziel > f1 / b1 and e1 - e0 < 0.26:
            r0 = max(f0 + d0 * np.sqrt(f0), 0.5) / b0
            r1 = max(f1 + d1 * np.sqrt(max(f1, 1)), 0.5) / b1
            if r0 <= r1:
                return float("nan")
            return e0 + (np.log10(ziel) - np.log10(r0)) / (np.log10(r1) - np.log10(r0)) * (e1 - e0)
    return float("nan")


def schwelle_pm(k):
    s = schwelle(k)
    a, b = schwelle(k, d0=1, d1=1), schwelle(k, d0=-1, d1=-1)
    pm = np.nanmax([abs(a - s), abs(b - s)]) if not (np.isnan(a) and np.isnan(b)) else float("nan")
    return s, pm


def naechste(k, start):
    """Nächste zu messende Punkte einer Kurve (Liste), leer = bei 1 % auf dem 0,25-dB-Raster eingeschlossen"""
    if not k:
        return [start]
    if not np.isnan(schwelle(k)):
        return []
    r = {e: f / b for e, b, f in k}
    unten = [e for e in r if r[e] >= 1e-2]
    oben = [e for e in r if r[e] < 1e-2]
    if not oben or (unten and max(unten) > max(oben)):
        e = max(unten)
        return [e + (1.0 if r[e] > 0.5 else 0.5 if r[e] > 0.12 else 0.25)]
    if not unten:
        e = min(oben)
        return [e - (0.5 if r[e] < 1e-3 else 0.25)]
    lo = max(e for e in unten if e < max(oben))
    hi = min(e for e in oben if e > lo)
    if hi - lo < 0.26:                                   # nicht monoton: darüber weitersuchen
        return [max(r) + 0.25]
    return [lo + 0.25 * max(1, int(round((hi - lo) / 0.5)))]


def raster(e):
    return round(e * 4) / 4.0


def lauf(teil, gruppen, proz, zeit, nmin, ziel, fn=punkt):
    """gruppen: Liste (nr, falltext, [Varianten], Start-Es/N0); misst, bis jede Variante eingeschlossen ist"""
    t0 = time.time()
    with Pool(proz) as pool:
        runde = 0
        while True:
            daten = lies()
            auftr = []
            for nr, ftext, vs, start in gruppen:
                wunsch = {}
                for v in vs:
                    for e in naechste(kurve(daten, teil, nr, ftext, v), raster(start)):
                        wunsch.setdefault(raster(e), []).append(v)
                for e, vl in wunsch.items():
                    # an einem Punkt immer alle Varianten der Gruppe messen, die dort noch fehlen (gepaart)
                    fehlt = [v for v in vs if e not in {p[0] for p in kurve(daten, teil, nr, ftext, v)}]
                    if fehlt and len(kurve(daten, teil, nr, ftext, vl[0])) < 16:
                        auftr.append((teil, nr, ftext, fehlt, e, nmin, ziel))
            if not auftr:
                print("Teil %s: alle Kurven eingeschlossen (%.0f s)" % (teil, time.time() - t0), flush=True)
                return True
            if time.time() - t0 > zeit:
                print("Teil %s: Zeitgrenze, %d Punkte offen – Lauf wiederholen" % (teil, len(auftr)), flush=True)
                return False
            runde += 1
            for zeilen in pool.imap_unordered(fn, auftr):
                schreibe(zeilen)
                for z in zeilen:
                    print("  %s St %2d %-10s %-28s %6.2f dB  %4d/%5d  %.4f  %s  %.0f s" % (z[0], z[1], z[2], z[3], z[4], z[6], z[5], z[7], z[8], z[9]), flush=True)


# ---------------------------------------------------------------------------------------------------- Teile A, B, C, E, G
ALT = "f_v=17,w_v=18,skala=1"       # Teil B und S wurden vor der Festlegung von V (s12) und der Skala gemessen: V s18, Faktor 1
B_VARIANTEN = ["F:" + ALT, "F:sh_y=1," + ALT, "F:sh_y=3," + ALT, "F:f_v=11,w_v=12,skala=1", "F:w_z=14,n_z=10," + ALT,
               "F:w_z=12,n_z=8," + ALT, "F:gewichtet=1," + ALT, "F:skala=0.7071,f_v=17,w_v=18", "F:skala=1.4142,f_v=17,w_v=18",
               "Fp:" + ALT, "Fp:p_roh=1," + ALT, "Fp:p_roh=1,gewichtet=1," + ALT]
B_NACHF = ["Fnk:" + ALT, "Fnk:sh_max=3," + ALT, "Fnk:gerade=0," + ALT, "Fnk:mitteln=0," + ALT, "Gnk:gerade=0,skala=1"]
B_PEGEL = ["F:" + ALT, "F:sh_y=1," + ALT, "F:sh_y=3," + ALT]
S_FAKTOREN = ("1", "1.4142", "0.8409", "0.7071", "0.5946", "0.5")
S_VARIANTEN = ["F:skala=%s,f_v=17,w_v=18" % x for x in S_FAKTOREN] + ["F:f_v=8,w_v=9,skala=1"]
S_NACHF = ["Fnk:skala=%s,f_v=17,w_v=18" % x for x in ("1", "0.7071", "0.5")]
C_FAELLE = ["pegel-12", "pegel-24", "pegel+3", "pegel+6", "zeit-2", "zeit-1", "zeit1", "zeit2", "abl-400", "abl400", "zweiweg"]


def gruppen(teil, stufen_):
    g = []
    if teil == "A":
        for nr in stufen_ or (0, 2, 7, 10, 14):
            g.append((nr, "nenn", ["G", "F", "Gp", "Fp"], START[nr]))
            g.append((nr, "nenn", ["Gn", "Fn", "Gnk", "Fnk"], START_N[nr]))
    elif teil == "B":
        for nr in stufen_ or (0, 10, 14):
            g.append((nr, "nenn", B_VARIANTEN, START[nr]))
            g.append((nr, "nenn", B_NACHF, START_N[nr]))
        for nr in stufen_ or (0, 10):
            g.append((nr, "pegel+6", B_PEGEL, START[nr]))
    elif teil == "S":
        for nr in stufen_ or (2, 7, 10, 14):
            g.append((nr, "nenn", S_VARIANTEN, START[nr]))
        for nr in stufen_ or (10, 14):
            if nr in START_N:
                g.append((nr, "nenn", S_NACHF, START_N[nr]))
    elif teil == "C":
        for nr in stufen_ or (0, 10, 14):
            for f in C_FAELLE:
                g.append((nr, f, ["G", "F"], START[nr] + (6.0 if f == "zweiweg" else 0.0)))
    elif teil == "E":
        for nr in stufen_ or (0, 10, 14):
            g.append((nr, "sgw", ["G", "F"], START[nr]))
            g.append((nr, "sfest", ["G", "F"], START[nr]))
    return g


def teil_g(stufen_, proz, nmin):
    daten = lies()
    auftr = []
    for nr in stufen_ or (0, 10):
        k = kurve(daten, "A", nr, "nenn", "Fnk")
        s = schwelle(k)
        es = raster(s if not np.isnan(s) else START_N[nr]) + 0.25
        auftr.append(("G", nr, "nenn", ["Gnk", "Fnk", "Fnk:sh_max=3", "Gnk:g_min=0.125"], es, nmin, 0))
    with Pool(proz) as pool:
        for zeilen in pool.imap_unordered(punkt_g, auftr):
            schreibe(zeilen)
            print("  G Stufe %d fertig (%.0f s)" % (zeilen[0][1], zeilen[0][9]), flush=True)


# ---------------------------------------------------------------------------------------------------- Teil D Sender
def teil_d():
    import scipy.signal as ss
    import spektrum_form as sp
    zeilen = []
    t0 = time.time()
    rng = np.random.default_rng(4711)
    h_gl = sp.filter_aus("G33", SL.traeger)[1]

    def z(stufe, fl, name, wert, einh):
        zeilen.append(("D", stufe, fl, name, None, 0, 0, wert, einh, time.time() - t0))
        print("  D Qm %s %-10s %-34s %12.5g %s" % (stufe, fl, name, wert, einh), flush=True)

    # --- D1 Fehlervektor des Festkomma-Senders, je Modulation, bei der festgelegten Aussteuerung
    B = 300
    snd = sf.Sender()
    for qm in (2, 4, 6, 8):
        bits = rng.integers(0, 2, (B, sf.ZELLEN * qm), dtype=np.uint8)
        s = snd.sende(qm, bits)
        ideal = qam(qm).moduliere(bits)                                          # (B, 520), Leistung 1
        fest = (s["nach_i"] + 1j * s["nach_q"]) / float(sf.AUSSTEUERUNG)
        gl = welle_gleit(ideal)                                                  # gleiche Formung in Gleitkomma
        z(qm, "ausst%d" % sf.AUSSTEUERUNG, "evm_zeit_fest_gegen_gleit_db", 10 * np.log10(np.sum(np.abs(fest - gl) ** 2) / np.sum(np.abs(gl) ** 2)), "dB")
        # Fehlervektor nach idealem Empfänger (Fenster um 2 vorgezogen, je Träger die beste komplexe Verstärkung)
        for name, sig in (("fest", fest), ("gleit", gl)):
            idx = 16 + SYM * np.arange(1, NSYM)[:, None] + (CP - 2) + np.arange(NFFT)[None, :]
            Y = np.fft.fft(sig[:, idx], axis=2)[:, :, SL.daten % NFFT] / SL.skal          # (B, 13, 40)
            X = ideal.reshape(B, NSYM - 1, len(SL.daten))
            gk = np.sum(Y * np.conj(X), axis=(0, 1)) / np.sum(np.abs(X) ** 2, axis=(0, 1))
            e = Y - gk[None, None, :] * X
            z(qm, "ausst%d" % sf.AUSSTEUERUNG, "evm_empfang_%s_db" % name, 10 * np.log10(np.sum(np.abs(e) ** 2) / np.sum(np.abs(gk[None, None] * X) ** 2)), "dB")
            if name == "fest":
                z(qm, "ausst%d" % sf.AUSSTEUERUNG, "randtraeger_gegen_median_db", 10 * np.log10(np.min(np.abs(gk) ** 2) / np.median(np.abs(gk) ** 2)), "dB")
        zf = (s["zelle_i"] + 1j * s["zelle_q"]) / float(snd.einheit)
        z(qm, "ausst%d" % sf.AUSSTEUERUNG, "evm_zellen_s20_db", 10 * np.log10(np.sum(np.abs(zf - ideal) ** 2) / np.sum(np.abs(ideal) ** 2)), "dB")
    # --- D2 Spitzen und Sättigung je Modulation und Aussteuerung (Schlitze einzeln, 3000 je Fall)
    B = 3000
    for ausst in (8196, 7305, 6510, 5802):
        sn = sf.Sender(ausst)
        for qm in (2, 4, 6, 8):
            bits = rng.integers(0, 2, (B, sf.ZELLEN * qm), dtype=np.uint8)
            zi, zq = sn.zellen(qm, bits)
            xr, xi = sn.ifft(*sn.raster(zi, zq))
            vr, vi = sn.fenster(xr, xi, begrenzen=False)
            n_vor = int((np.abs(vr) > 32767).sum() + (np.abs(vi) > 32767).sum())
            wr, wi = sn.tiefpass(sf.sat(vr, 16), sf.sat(vi, 16), begrenzen=False)
            n_nach = int((np.abs(wr) > 32767).sum() + (np.abs(wi) > 32767).sum())
            fl = "ausst%d" % ausst
            nw = 2 * vr.size
            z(qm, fl, "spitze_vor_g33", float(max(np.abs(vr).max(), np.abs(vi).max())), "I16")
            z(qm, fl, "spitze_nach_g33", float(max(np.abs(wr).max(), np.abs(wi).max())), "I16")
            z(qm, fl, "saettigung_vor_g33", n_vor / nw, "Anteil der Werte (%d von %d)" % (n_vor, nw))
            z(qm, fl, "saettigung_nach_g33", n_nach / (2 * wr.size), "Anteil der Werte (%d von %d)" % (n_nach, 2 * wr.size))
            z(qm, fl, "schlitze_mit_saettigung", float(((np.abs(wr) > 32767) | (np.abs(wi) > 32767)).any(axis=1).mean()
                                                       + 0.0), "Anteil der Schlitze (nach G33)")
            p = (wr[:, 16:16 + NSYM * SYM] ** 2 + wi[:, 16:16 + NSYM * SYM] ** 2).astype(np.float64)
            z(qm, fl, "effektivwert_nach_g33", float(np.sqrt(p.mean())), "I16 (Betrag)")
            z(qm, fl, "papr_999_db", 10 * np.log10(np.quantile(p, 0.999) / p.mean()), "dB (0,1 % der Werte darüber)")
            # nach dem Ratenwandler x8 (Koeffizienten des Bestands, RATE_SHIFT.tx = 14: Verstärkung 1)
            n = 400
            y = ss.upfirdn(sp.H_TX, (sf.sat(wr[:n], 16) + 1j * sf.sat(wi[:n], 16)).astype(np.complex128), up=8, axis=1)
            nb = int((np.abs(y.real) > 32767).sum() + (np.abs(y.imag) > 32767).sum())
            z(qm, fl, "spitze_nach_ratenwandler", float(max(np.abs(y.real).max(), np.abs(y.imag).max())), "I16")
            z(qm, fl, "saettigung_nach_ratenwandler", nb / (2.0 * y.size), "Anteil der Werte (%d von %d, %d Schlitze)" % (nb, 2 * y.size, n))
    # --- D3 Reserve zur Sendemaske: 430 Schlitze lückenlos hintereinander (6020 Symbole), 64QAM und 256QAM
    for qm in (6, 8):
        B = 430
        bits = rng.integers(0, 2, (B, sf.ZELLEN * qm), dtype=np.uint8)
        zi, zq = snd.zellen(qm, bits)
        xr, xi = snd.ifft(*snd.raster(zi, zq))
        vr, vi = snd.fenster(xr.reshape(1, -1, NFFT), xi.reshape(1, -1, NFFT))
        wr, wi = snd.tiefpass(vr, vi)
        fest = (wr[0] + 1j * wi[0]) / float(sf.AUSSTEUERUNG)
        # Gleitkomma: dieselben Symbole, Fenster W1 über die Schlitzgrenzen, G33 ungerundet
        x = SL.sende(qam(qm).moduliere(bits)).reshape(-1, SYM)
        y = x.copy()
        y[0, 0] *= 0.5
        y[1:, 0] = 0.5 * x[1:, 0] + 0.5 * x[:-1, 4]
        gl = np.convolve(np.concatenate([y.reshape(-1), [0.5 * x[-1, 4]]]), h_gl)
        z(qm, "folge430", "evm_zeit_fest_gegen_gleit_db", 10 * np.log10(np.sum(np.abs(fest - gl) ** 2) / np.sum(np.abs(gl) ** 2)), "dB")
        for name, sig in (("fest", fest), ("gleit", gl)):
            yy = ss.upfirdn(sp.H_TX, sig, up=sp.OS)
            rand = len(sp.H_TX) + 8 * 16 + 64
            f, p = sp.dichte(yy[rand:-rand])
            w = sp.spektrum_werte(f, p, SL.traeger)
            for kk in ("d100", "d120", "d150", "d240", "res_stufe", "res_lin", "oob_db"):
                z(qm, "folge430", "%s_%s" % (kk, name), float(w[kk]), "dB")
    schreibe(zeilen)


# ---------------------------------------------------------------------------------------------------- Teil F Aufnahmen
def aufnahme(name):
    """Eine Aufnahmedatei: Schlitze wie funkversuch.werte sammeln, beide Empfänger → Zeilen je Schlitz"""
    import json
    import funkversuch as fv
    t0 = time.time()
    meta = json.load(open(os.path.join(LAEUFE, name + ".json")))
    auf = fv.lade(os.path.join(AUFNAHMEN, name + ".txt.gz"))
    pl = fv.plan(meta)
    # Gleichanteil je Aufnahme abziehen wie funkversuch.werte, danach auf ganze Zahlen runden und auf s16 begrenzen:
    # beide Empfänger sehen denselben ganzzahligen Strom
    auf = (np.clip(np.round(auf.real - auf.real.mean(axis=1, keepdims=True)), -32768, 32767)
                   + 1j * np.clip(np.round(auf.imag - auf.imag.mean(axis=1, keepdims=True)), -32768, 32767))
    lagen = [fv.zykluslage(x) for x in auf]
    mr, mi = [], []
    for i, (p, g) in enumerate(lagen):
        r, ganz, _ = fv.schneide(auf[i], p, 0)
        if ganz and g > 1.5:
            mr.append(r)
            mi.append(i)
    if not mr:
        return name, [], 0
    mr = np.array(mr)
    bits_g = fv.empfange(0, mr)[0]
    Z = sf.empfange(mr.real.astype(np.int64), mr.imag.astype(np.int64), RAND, 2, sf.Kontext(len(mr)))
    bits_f = sf.dekodiere(0, Z["soft"])[0]
    marken, m_g, m_f = {}, 0, 0
    for n, i in enumerate(mi):
        m = fv.marke_lies(bits_g[n])
        gut = m is not None and m[2] < len(pl) and pl[m[2]] == (m[0], m[1])
        m_g += int(gut)
        mf = fv.marke_lies(bits_f[n])
        m_f += int(mf is not None and mf[2] < len(pl) and pl[mf[2]] == (mf[0], mf[1]))
        if gut:
            marken[i] = m[2]
    sammel = {}
    for i, lfd in marken.items():
        p = lagen[i][0]
        for j in range(1, 8):
            r, ganz, davor = fv.schneide(auf[i], p, j)
            l = lfd - 1 if davor else lfd
            if not ganz or l < 0:
                continue
            t, s = pl[l]
            sammel.setdefault(fv.TYPEN[t][j - 1], []).append((r, t, j))
    zeilen = []
    for nr in sorted(sammel):
        r = np.array([e[0] for e in sammel[nr]])
        qm = stufen.groessen(nr)[0]
        bg, _, _, ent_g, mw = fv.empfange(nr, r)
        # derselbe Gleitkomma-Empfänger mit der Softwert-Skala des Modells (schlitz_fest.SKALA_FAKTOR)
        eg_, n0z_ = SL.empfange(r, phase_glatt=-1)[:2]
        bgs = sf.dekodiere(nr, sf._soft_gleit(nr, eg_, n0z_))[0]
        Z = sf.empfange(r.real.astype(np.int64), r.imag.astype(np.int64), RAND, qm, sf.Kontext(len(r)))
        bf, itf, _ = sf.dekodiere(nr, Z["soft"])
        ent_f = sf.entzerrt(Z, qm)
        for n, (_, t, j) in enumerate(sammel[nr]):
            soll = fv.nutz(t, j)
            tx = fv.zellen(nr, soll[None, :])[0]
            eg = 10 * np.log10(np.mean(np.abs(ent_g[n] - tx) ** 2) / np.mean(np.abs(tx) ** 2))
            ef = 10 * np.log10(np.mean(np.abs(ent_f[n] - tx) ** 2) / np.mean(np.abs(tx) ** 2))
            zeilen.append((nr, int((bg[n] != soll).any()), int((bf[n] != soll).any()), eg, ef, float(mw["snr"][n]),
                           float(mw["cfo"][n]), float(sf.ablage_hz(Z["dtheta"][n])), float(mw["tau"][n]), Z["tau8"][n] / 8.0,
                           int(Z["e"][n, 0]), int(Z["wahl"][n]), int((bgs[n] != soll).any())))
    return name, zeilen, (len(mr), m_g, m_f, time.time() - t0)


def teil_f(proz):
    namen = ["flach_nennpegel"] + ["leiter_%d" % i for i in range(1, 14)]
    t0 = time.time()
    roh = os.path.join(ERGEBNIS, "schlitz_fest_F.log")
    zeilen = []
    with Pool(proz) as pool, open(roh, "w") as log:
        log.write("# je Schlitz: aufnahme stufe fehler_gleit fehler_fest evm_gleit_db evm_fest_db esn0_schaetzer_db ablage_gleit_hz"
                  " ablage_fest_hz zeitlage_gleit zeitlage_fest e_ref matrixwahl fehler_gleit_mit_modellskala\n")
        for name, zl, info in pool.imap_unordered(aufnahme, namen):
            gruppe = "flach" if name.startswith("flach") else "leiter"
            print("  F %-16s %5d Schlitze, Marken ganz/Gleitkomma/Festkomma %s" % (name, len(zl), info[:3]), flush=True)
            for v in zl:
                log.write("%s %d %d %d %.2f %.2f %.2f %.1f %.1f %.2f %.3f %d %d %d\n" % ((name,) + v))
            zeilen.append(("F", "M", name, "marken_ganz", None, info[0], 0, info[0], "", info[3]))
            zeilen.append(("F", "M", name, "marken_gelesen_G", None, info[0], info[0] - info[1], info[1], "", info[3]))
            zeilen.append(("F", "M", name, "marken_gelesen_F", None, info[0], info[0] - info[2], info[2], "", info[3]))
            for nr in sorted({v[0] for v in zl}):
                w = np.array([v[1:] for v in zl if v[0] == nr], dtype=np.float64)
                n = len(w)
                beide = int(((w[:, 0] > 0) & (w[:, 1] > 0)).sum())
                # Fehlervektor: Median über die Schlitze, die in beiden Empfängern fehlerfrei sind
                gutz = w[(w[:, 0] == 0) & (w[:, 1] == 0)]
                eg = float(np.median(gutz[:, 2])) if len(gutz) else float("nan")
                ef = float(np.median(gutz[:, 3])) if len(gutz) else float("nan")
                zeilen.append(("F", nr, name, "G", None, n, int(w[:, 0].sum()), w[:, 0].mean(), "evm=%.2f" % eg, time.time() - t0))
                zeilen.append(("F", nr, name, "Gs", None, n, int(w[:, 11].sum()), w[:, 11].mean(),
                               "beide=%d" % int(((w[:, 11] > 0) & (w[:, 1] > 0)).sum()), time.time() - t0))
                zeilen.append(("F", nr, name, "F", None, n, int(w[:, 1].sum()), w[:, 1].mean(), "evm=%.2f;beide=%d;gut=%d;dmax=%.2f" % (
                    ef, beide, len(gutz), float(np.max(gutz[:, 3] - gutz[:, 2])) if len(gutz) else float("nan")), time.time() - t0))
    schreibe(zeilen)


# ---------------------------------------------------------------------------------------------------- Selbstprüfung
def pruefe():
    """gleit_nachf(komplex = False) gegen nachfuehrung.empfange: gleiche Zahlen über 6 Schlitze"""
    rng = np.random.default_rng(3)
    ok = True
    for mitteln, gerade in ((True, True), (True, False), (False, True)):
        ka, kb = nachfuehrung.Kontext(40, 22), nachfuehrung.Kontext(40, 22)
        cfo = rng.uniform(-400, 400, 40)
        for t in range(6):
            _, sr, si = erzeuge(2, fall("nenn"), 3.0, rng, 40, cfo=cfo, phase=True)
            a = nachfuehrung.empfange(SL, sr + 1j * si, ka, kanal_mitteln=mitteln, gerade=gerade)
            b = gleit_nachf(SL, sr + 1j * si, kb, kanal_mitteln=mitteln, gerade=gerade)
            ok &= all(np.array_equal(x, y) for x, y in zip(a, b)) and np.array_equal(ka.df, kb.df) and np.array_equal(ka.hg, kb.hg)
    print("gleit_nachf gegen nachfuehrung.py: %s" % ("gleich" if ok else "UNGLEICH"))
    return ok


# ---------------------------------------------------------------------------------------------------- Auswertung
def festlegungen():
    P = sf.FEST
    z = []
    a = z.append
    a("FESTGELEGT (schlitz_fest.py, Satz FEST und Konstanten; Rechenvorschrift im Kopf von schlitz_fest.py)")
    a("  Eingangsteil (Bestand, unverändert): Abtastwerte s16; hnap_rx_load mit job_norm = 1, job_mix_en = 1, job_theta = 0,")
    a("      job_nref = Schlitzbeginn n0, Fensterende n0 + 68·s + 65 (Fenster um %d vorgezogen); Blockexponent e 0 … 14 je Fenster;" % sf.RUECK)
    a("      FFT s24 (hnap_fft64, TWF 16); CORDIC s24 → Phase s18; Teiler hnap_divu mit FRAC = 17")
    a("  Y, Hg, gemittelter Kanal, H:  s%d;  Y = sat(rshr(X, SH_Y + e_s − e_ref)) mit SH_Y = %d, ein Exponent je Schlitz (e_ref" % (P.w_y, P.sh_y))
    a("      des Referenzsymbols), Datensymbole werden um e_s − e_ref nachgeschoben")
    a("  Summen der Betragsquadrate PG, PU, PH, Rauschsumme nn: u%d (exakt)" % sf.W_NN)
    a("  Kanalfilter: V reell s%d mit %d Bruchbits, 4 Matrizen × 22 × 22 (Punktsymmetrie), Rampen aus den 64. Einheitswurzeln" % (P.w_v, P.f_v))
    a("      s18 mit 16 Bruchbits (Tabelle wie twiddle64); Matrixwahl ohne Teiler: (mh << 7) ≥ CW_i·((VT·mn) >> 9),")
    a("      CW = %s, VT = round(256·v) je Schlitzzähler" % (sf.CW,))
    a("  Zellpuffer z = Y·conj(H): 2 × s%d, SZ = 2·nh − %d (nh = Bitlänge des größten |Re H|, |Im H| im Schlitz)" % (P.w_z, P.n_z))
    a("  |H|² in Zelleinheiten gs: u17 mit %d Bruchbits; G = gs·Γ_m: u%d (gesättigt)" % (P.f_g, P.w_z - 1))
    a("  Pilotsummen zp: 2 × s%d (Summe der 4 Piloten, rshr 2); Phasen s18; Dreher c_m, d_m, g0, g1, u_m: 2 × s18 mit 16 Bruchbits" % P.w_z)
    a("  Phasengerade: %s (Δa = rshr(%d·Σ(m−6)·r_m, 20), Δb = rshr(%d·Σ r_m, 16) − 6·Δa); keine Division"
      % ("gewichtet" if P.gewichtet else "UNGEWICHTET", sf.C182, sf.C13))
    a("  Ausgleich im Schlitz: komplexe Gerade (Schalter komplex = 1, Vorgabe), 2 Divisionen (R13, R182); komplex = 0: nur die")
    a("      Phase der komplexen Geraden zusätzlich zur Phasengeraden (Betrag bleibt 1)")
    a("  Softwert: q = sat(rshr(T·s_m, SHL)), −31 … +31, positiv = Bit 0; T = TA·(x << %d) + 2·TB·G (s25), s_m u17 aus einer" % P.f_g)
    a("      Division je Schlitz: s_m = divu(KC, Mantisse(max(nn, PH >> %d))), SHL = 17 + KE + (nb − 24) + %d − SZ" % (P.cap, P.f_g))
    for qm in (2, 4, 6, 8):
        a("      Qm %d: S = %.4f (ldpc_fest.SKALA6 × SKALA_FAKTOR), A = %.5f, AQ = %d, KC = %d, KE = %d" % (
            qm, sf.lf.SKALA6[qm] * sf.SKALA_FAKTOR[qm], sf.QAM_A[qm], sf.AQ[qm], sf.KC[qm], sf.KE[qm]))
    a("  Pufferadresse des Softwerts von Bit i der Zelle j: %s = i·1024 + j; Strombit des Decoders sb_idx = i·520 + j;" % sf.PUFFER_ADRESSE)
    a("      Leseseite mit mitlaufenden Zählern i, j. Lineare Adresse i·520 + j bräuchte ebenfalls 13 Adressbits (4160 > 4096):")
    a("      beide Formen 8192 × 6 bit = 1,5 RAMB36 je Bank; {i, j} braucht auf der Schreibseite kein Rechenwerk")
    a("  Zellreihenfolge: je Datensymbol Träger aufsteigend −22 … +22 ohne Piloten (−17, −6, 6, 17), Symbol für Symbol")
    a("  Kontext (Vorwissen): n u%d (sättigt bei %d), dtheta s32, e u4, hg 22 × 2 × s%d, nn u%d, cf 2 × s%d = %d bit"
      % (sf.W_KTX_N, sf.KTX_N_MAX, P.w_y, sf.W_NN, sf.W_CF, sf.W_KTX_N + 32 + 4 + 44 * P.w_y + sf.W_NN + 2 * sf.W_CF))
    a("  Gewichte der Nachführung: 2^−min(SHTAB[n], sh_max), SHTAB = %s, also 1, 1/2, 1/4, 1/4, 1/4, dann 1/8 nur bei" % (sf.SHTAB[:8],))
    a("      sh_max = 3; Vorgabe sh_max = 2 (kleinstes Gewicht 1/4). Frequenz: dtheta += rshr(a·%d, 10 + sh)" % sf.KF68)
    a("  Grobaufsicht: |Phase der gemittelten Hälftenkorrelation| > %d (1882 Hz) → Neuanfang (n = 0, dtheta = 0)" % sf.GROB_SCHWELLE)
    a("  Schalter des Empfängers: mitteln (Kanal und Rauschen mitteln, Vorgabe 1), sh_max 0 … 3 (Vorgabe 2), gerade (1 = Phasen-")
    a("      gerade, 0 = nur Achsenabschnitt; Vorgabe 1), komplex (Vorgabe 1)")
    a("  Sender: Zelle s%d.%d, EINHEIT = %d (Aussteuerung %d = Effektivwert in I16-Einheiten), IFFT s%d mit TWF %d," % (
        sf.W_ZELLE, sf.F_ZELLE, sf.einheit(), sf.AUSSTEUERUNG, sf.W_IFFT, sf.TWF_TX))
    a("      Fenster W1: Abtastwert 0 = trunc0(x_p[60] + x_{p−1}[0], 9), sonst trunc0(x, 8), sat16; Tiefpass G33: %d Abgriffe s%d" % (sf.N_G33, sf.W_G33))
    a("      mit %d Bruchbits (17 verschiedene), y = sat16(rshr(Σ, 17)), Laufzeit 16 Abtastwerte" % sf.F_G33)
    return z


def auswerten():
    d = lies()
    aus = []
    p = aus.append
    name = lambda nr: "%2d %-11s" % (nr, stufen.STUFEN[nr][2])

    def sw(teil, nr, ftext, v):
        return schwelle_pm(kurve(d, teil, nr, ftext, v))

    def punkte(teil, nr, ftext, v):
        return " ".join("%.2f:%d/%d" % (e, f, b) for e, b, f in kurve(d, teil, nr, ftext, v))

    def fz(x, n=2, vz=False):
        return "   –  " if x is None or np.isnan(x) else (("%+.*f" if vz else "%.*f") % (n, x))

    p("Festkommamodell des HNAP-NG-Schlitzes (ng/sim/schlitz_fest.py) – Messung ng/sim/schlitz_fest_messung.py,")
    p("Rohdaten ergebnis/schlitz_fest.tsv (alle Messpunkte), Protokolle ergebnis/schlitz_fest_*.log.")
    p("")
    for z in festlegungen():
        p(z)
    p("")
    va = [sw("A", nr, "nenn", "F")[0] - sw("A", nr, "nenn", "G")[0] for nr in (0, 2, 7, 10, 14)]
    vn = [sw("A", nr, "nenn", "Fnk")[0] - sw("A", nr, "nenn", "Gnk")[0] for nr in (0, 2, 7, 10, 14)]
    gw = [sw("A", nr, "nenn", "F")[0] - sw("A", nr, "nenn", "Fnk")[0] for nr in (0, 2, 7, 10, 14)]
    p("KURZFASSUNG (Zahlen aus den Teilen unten)")
    p("  A  Verlust Festkomma gegen Gleitkomma an den Stufen 0, 2, 7, 10, 14: ohne Vorwissen %s dB, mit Vorwissen %s dB"
      % (" / ".join(fz(x, 2, True) for x in va), " / ".join(fz(x, 2, True) for x in vn)))
    p("     (Ziel höchstens 0,1 dB). Gewinn durch Vorwissen im Festkommamodell: %s dB." % " / ".join(fz(x) for x in gw))
    def dv(teil, nr, ftext, v, v0):
        return sw(teil, nr, ftext, v)[0] - sw(teil, nr, ftext, v0)[0]

    def reihe(teil, v, v0, st=(0, 10, 14)):
        return " / ".join(fz(dv(teil, nr, "nenn", v, v0), 2, True) for nr in st)

    b0 = B_VARIANTEN[0]
    p("  B  (Stufen 0 / 10 / 14, Differenz zum Bezug in dB) Y-Skalierung >> 1: %s, >> 3: %s (festgelegt >> 2, ein Schutzbit" % (
        reihe("B", B_VARIANTEN[1], b0), reihe("B", B_VARIANTEN[2], b0)))
    p("     mehr als der Papierentwurf); V mit 12 bit: %s (festgelegt s12; spart gegen s18 keinen Block, beide" % reihe("B", B_VARIANTEN[3], b0))
    p("     1 RAMB36); z mit 14 bit: %s, mit 12 bit: %s (festgelegt s18: der Zellpuffer braucht auch mit" % (
        reihe("B", B_VARIANTEN[4], b0), reihe("B", B_VARIANTEN[5], b0)))
    p("     2 × 14 bit einen RAMB36); Phasengerade gewichtet statt ungewichtet: %s (festgelegt ungewichtet);" % reihe("B", B_VARIANTEN[6], b0))
    p("     komplex = 0 (Phasengerade + Phase der komplexen Geraden): %s; nur die ungewichtete Phasengerade: %s." % (
        reihe("B", B_VARIANTEN[9], b0), reihe("B", B_VARIANTEN[10], b0)))
    s0 = S_VARIANTEN[0]
    p("  S  Skala der Softwerte × 0,71 an den Stufen 2 / 7 / 10 / 14: %s dB ohne Vorwissen, an 10 / 14 mit Vorwissen: %s dB" % (
        reihe("S", S_VARIANTEN[3], s0, (2, 7, 10, 14)), reihe("S", S_NACHF[1], S_NACHF[0], (10, 14))))
    p("     → festgelegt: 64QAM und 256QAM Faktor 2^−0,5 auf ldpc_fest.SKALA6 (S = 2,83), QPSK und 16QAM unverändert.")
    p("     V mit 9 bit (passt in einen RAMB18 statt RAMB36): %s dB – nicht genommen (Stufe 14 nahe an der" % reihe("S", S_VARIANTEN[6], s0, (2, 7, 10, 14)))
    p("     0,05-dB-Grenze bei rund ±0,03 dB Messunsicherheit); bleibt als Möglichkeit, einen halben Blockspeicher zu sparen.")
    cv = {f: [dv("C", nr, f, "F", "G") for nr in (0, 10, 14)] for f in C_FAELLE}
    ohne6 = np.nanmax([x for f in C_FAELLE if f != "pegel+6" for x in cv[f]])
    p("  C  Pegel −24 … +3 dB, Zeitlage ±2, Ablage ±400 Hz, zwei Wege: Verlust gegen Gleitkomma höchstens %s dB. Bei +6 dB" % fz(ohne6))
    p("     (Eingang übersteuert): %s dB an den Stufen 0 / 10 / 14 – der vorhandene NCO begrenzt seinen Ausgang auf s16." % (
        " / ".join(fz(x, 2, True) for x in cv["pegel+6"])))

    def dwert(st, fl, v):
        k = d.get(("D", str(st), fl, v), {})
        return float(k[None][2]) if None in k else float("nan")

    fl0 = "ausst%d" % sf.AUSSTEUERUNG
    sp = [dwert(q, fl0, x) for q in (2, 4, 6, 8) for x in ("spitze_vor_g33", "spitze_nach_g33", "spitze_nach_ratenwandler")]
    sa = [dwert(q, fl0, x) for q in (2, 4, 6, 8) for x in ("saettigung_vor_g33", "saettigung_nach_g33", "saettigung_nach_ratenwandler")]
    p("  D  Festkomma-Sender gegen Gleitkomma mit gleicher Formung: Zeitsignal %s dB; Fehlervektor der Formung W1 + G33 nach" % fz(
        np.nanmax([dwert(q, fl0, "evm_zeit_fest_gegen_gleit_db") for q in (2, 4, 6, 8)]), 1))
    p("     idealem Empfänger %s dB (Gleitkomma %s dB); Reserve zur Maske %s dB (64QAM-Schlitzfolge, Gleitkomma %s dB);" % (
        fz(np.nanmax([dwert(q, fl0, "evm_empfang_fest_db") for q in (2, 4, 6, 8)]), 1),
        fz(np.nanmax([dwert(q, fl0, "evm_empfang_gleit_db") for q in (2, 4, 6, 8)]), 1),
        fz(dwert(6, "folge430", "res_stufe_fest"), 1), fz(dwert(6, "folge430", "res_stufe_gleit"), 1)))
    p("     bei Aussteuerung %d in 4 × 3000 Schlitzen größte Spitze %.0f von 32767, gesättigte Werte: Anteil höchstens %.1e" % (
        sf.AUSSTEUERUNG, np.nanmax(sp), np.nanmax(sa)))
    p("     → Aussteuerung %d festgelegt (Effektivwert wie der Bestand)." % sf.AUSSTEUERUNG)
    ev = [sw("E", nr, "sfest", "F")[0] - sw("E", nr, "sgw", "F")[0] for nr in (0, 10, 14)]
    ea = [sw("E", nr, "sfest", "F")[0] - sw("A", nr, "nenn", "F")[0] for nr in (0, 10, 14)]
    p("  E  Festkomma-Sender gegen Gleitkomma-Sender mit gleicher Formung (Stufen 0 / 10 / 14): %s dB; Formung W1 + G33" % " / ".join(fz(x, 2, True) for x in ev))
    p("     gegen den idealen Sender: %s dB (Fehlervektor der Formung, kein Festkomma-Verlust)." % " / ".join(fz(x, 2, True) for x in ea))
    tf = {}
    for (teil, st, fl, v), k in d.items():
        if teil == "F" and st != "M" and None in k and v in ("G", "Gs", "F"):
            tf[v] = tf.get(v, 0) + int(k[None][1])
            tf["n" + v] = tf.get("n" + v, 0) + int(k[None][0])
    if tf:
        p("  F  echte Aufnahmen: %d Schlitze, Blockfehler Gleitkomma %d (mit der Skala des Modells %d), Festkomma %d." % (
            tf.get("nG", 0), tf.get("G", 0), tf.get("Gs", 0), tf.get("F", 0)))
    p("  G  Einschwingen: Gewichte als Schiebungen gegen 1/(n+1) ohne erkennbaren Unterschied (Tabelle unten).")
    p("")
    p("Schwelle = Es/N0 bei 1 % Blockfehlern, linear in log10 zwischen den einschließenden Punkten im Abstand 0,25 dB;")
    p("± = Zählstatistik (Fehlerzahl beider Punkte um ±Wurzel(f) verschoben). Decoder immer ldpc_fest.FEST (6/9/6 bit,")
    p("⌊3x/4⌋, 20 Durchläufe), eine Sendung. G = Gleitkomma, F = Festkomma, gleiche Blöcke (gepaart); Verlust = F − G.")
    p("– = nicht gemessen oder nicht eingeschlossen.")
    # ------------------------------------------------------------ A
    p("")
    p("=" * 118)
    p("TEIL A – Festkomma gegen Gleitkomma, ein Weg, reines Rauschen, Nennpegel")
    p("  ohne Vorwissen (jeder Schlitz für sich; Gleitkomma = schlitz.py):")
    p("  Stufe          | komplexe Gerade: G      ±     F      ±   Verlust | Phasengerade: Gp     Fp   Verlust")
    for nr in (0, 2, 7, 10, 14):
        g, gp_ = sw("A", nr, "nenn", "G")
        f, fp_ = sw("A", nr, "nenn", "F")
        g2, _ = sw("A", nr, "nenn", "Gp")
        f2, _ = sw("A", nr, "nenn", "Fp")
        p("  %s |               %6s  %5s %6s  %5s  %6s |             %6s %6s  %6s" % (
            name(nr), fz(g), fz(gp_), fz(f), fz(fp_), fz(f - g, 2, True), fz(g2), fz(f2), fz(f2 - g2, 2, True)))
    p("  (Phasengerade: Gp = gewichtete Phasengerade von schlitz.py; Fp = Schalter komplex = 0 des Modells, also ungewichtete")
    p("  Phasengerade plus Phase der komplexen Geraden. Alle Empfänger mit derselben Softwert-Skala.)")
    p("  mit Vorwissen, eingeschwungen (Schlitze 9 … 14 von 14; Ablage je Verbindung ±400 Hz; Kanal gemittelt, Gewicht 1/4;")
    p("  Gn = nachfuehrung.py, Gnk = dasselbe mit komplexer Gerade, Fn/Fnk = Festkomma):")
    p("  Stufe          | komplexe Gerade: Gnk    ±    Fnk     ±   Verlust | Phasengerade: Gn     Fn   Verlust | Gewinn Fnk gegen F")
    for nr in (0, 2, 7, 10, 14):
        g, gp_ = sw("A", nr, "nenn", "Gnk")
        f, fp_ = sw("A", nr, "nenn", "Fnk")
        g2, _ = sw("A", nr, "nenn", "Gn")
        f2, _ = sw("A", nr, "nenn", "Fn")
        f0, _ = sw("A", nr, "nenn", "F")
        p("  %s |               %6s  %5s %6s  %5s  %6s |             %6s %6s  %6s |   %6s" % (
            name(nr), fz(g), fz(gp_), fz(f), fz(fp_), fz(f - g, 2, True), fz(g2), fz(f2), fz(f2 - g2, 2, True), fz(f0 - f)))
    # ------------------------------------------------------------ B
    p("")
    p("=" * 118)
    p("TEIL B – einzelne Stellen, gemessen VOR der Festlegung von V und Skala: Bezug ist der Satz mit Y >> 2, V s18 (17 Bruchbits),")
    p("  z s18, ungewichteter Phasengerade, komplexer Gerade und Skala-Faktor 1. Schwelle der Variante minus Schwelle des Bezugs")
    p("  an denselben Blöcken (dB); positiv = Variante braucht mehr. Nennpegel, ohne Vorwissen. ± = Zählstatistik der einzelnen")
    p("  Schwelle; die Differenzen sind gepaart und deutlich genauer (Fehlerzahlen unter MESSPUNKTE).")
    p("  Variante                                                             | Stufe  0       | Stufe 10       | Stufe 14       |")
    bed = ["Bezug (absolute Schwelle)", "Y = rshr(X, 1) (Papierentwurf)", "Y = rshr(X, 3)", "V mit 12 bit (11 Bruchbits)", "z mit 14 bit",
           "z mit 12 bit", "Phasengerade gewichtet (ideal, wie schlitz.py)", "Softwert-Skala × 0,71", "Softwert-Skala × 1,41",
           "komplex = 0: Phasengerade + Phase der komplexen Geraden", "komplex = 0, nur die ungewichtete Phasengerade (p_roh)",
           "komplex = 0, nur die gewichtete Phasengerade (ideal, wie schlitz.py)"]
    for v, t in zip(B_VARIANTEN, bed):
        zl = "  %-68s |" % t
        for nr in (0, 10, 14):
            s, pm = sw("B", nr, "nenn", v)
            s0, _ = sw("B", nr, "nenn", B_VARIANTEN[0])
            zl += " %6s ±%5s |" % ((fz(s) if v == B_VARIANTEN[0] else fz(s - s0, 2, True)), fz(pm))
        p(zl)
    p("  Pegel +6 dB gegen Nennpegel (Eingang nahe der Sättigung): absolute Schwellen")
    for v, t in zip(B_PEGEL, ("Y >> 2", "Y >> 1", "Y >> 3")):
        zl = "  %-68s |" % t
        for nr in (0, 10, 14):
            s, pm = sw("B", nr, "pegel+6", v)
            zl += " %6s ±%5s |" % (fz(s), fz(pm))
        p(zl)
    p("  mit Vorwissen (eingeschwungen): Schwelle minus Schwelle des Bezugs (mitteln, sh_max 2, Gerade, komplex)")
    for v, t in zip(B_NACHF, ("Bezug mit Vorwissen (absolute Schwelle)", "kleinstes Gewicht 1/8 (sh_max = 3)", "nur Achsenabschnitt (gerade = 0)",
                              "Kanal nicht mitteln (mitteln = 0)", "Gleitkomma, nur Achsenabschnitt")):
        zl = "  %-68s |" % t
        for nr in (0, 10, 14):
            s, pm = sw("B", nr, "nenn", v)
            s0, _ = sw("B", nr, "nenn", B_NACHF[0])
            zl += " %6s ±%5s |" % ((fz(s) if v == B_NACHF[0] else fz(s - s0, 2, True)), fz(pm))
        p(zl)
    p("")
    p("=" * 118)
    p("TEIL S – Skala der Softwerte und V mit 9 bit (Bezug wie Teil B: V s18, Faktor 1 auf ldpc_fest.SKALA6). Schwelle der")
    p("  Variante minus Schwelle des Bezugs (dB), gleiche Blöcke.")
    p("  Stufe          | Bezug  ±    | Faktor 1,41   0,84   0,71   0,59   0,50 | V s9 (8 Bruchbits)")
    for nr in (2, 7, 10, 14):
        s0, pm = sw("S", nr, "nenn", S_VARIANTEN[0])
        p("  %s | %6s %5s |        %6s %6s %6s %6s %6s |   %6s" % ((name(nr), fz(s0), fz(pm)) + tuple(
            fz(sw("S", nr, "nenn", v)[0] - s0, 2, True) for v in S_VARIANTEN[1:])))
    p("  mit Vorwissen (eingeschwungen):          Faktor 0,71   0,50")
    for nr in (10, 14):
        s0, pm = sw("S", nr, "nenn", S_NACHF[0])
        p("  %s | %6s %5s |               %6s %6s" % ((name(nr), fz(s0), fz(pm)) + tuple(fz(sw("S", nr, "nenn", v)[0] - s0, 2, True) for v in S_NACHF[1:])))
    p("  Festgelegt: Faktor %s (Qm 2, 4, 6, 8); V s%d mit %d Bruchbits." % (
        ", ".join("%.4f" % sf.SKALA_FAKTOR[q] for q in (2, 4, 6, 8)), sf.FEST.w_v, sf.FEST.f_v))
    # ------------------------------------------------------------ C
    p("")
    p("=" * 118)
    p("TEIL C – Robustheit ohne Vorwissen: Schwelle G / F / Verlust F − G je Fall (dB); Bezug „nenn\" aus Teil A")
    p("  Fall        | Stufe  0                | Stufe 10                | Stufe 14")
    for f in ["nenn"] + C_FAELLE:
        zl = "  %-11s |" % f
        for nr in (0, 10, 14):
            t = "A" if f == "nenn" else "C"
            g, _ = sw(t, nr, f, "G")
            ff, _ = sw(t, nr, f, "F")
            zl += " %6s %6s  %6s   |" % (fz(g), fz(ff), fz(ff - g, 2, True))
        p(zl)
    p("  pegel<dB>: Eingangspegel gegen den Nennpegel; zeit<n>: Schlitz n Abtastwerte später; abl<Hz>: Frequenzablage;")
    p("  zweiweg: 0 und 2 Abtastwerte, gleiche Leistung, Zufallsphasen (Schwund über die Träger: flache Kurve).")
    # ------------------------------------------------------------ D
    p("")
    p("=" * 118)
    p("TEIL D – Sender (Festkomma: Zellen s20.8, IFFT s27.8, W1, G33 s18, s16)")

    def dw(st, fl, v):
        k = d.get(("D", str(st), fl, v), {})
        return float(k[None][2]) if None in k else float("nan")

    fl0 = "ausst%d" % sf.AUSSTEUERUNG
    p("  Fehlervektor bei Aussteuerung %d, 300 Schlitze je Modulation:" % sf.AUSSTEUERUNG)
    p("  Qm | Zeitsignal Festkomma gegen Gleitkomma (gleiche Formung) | nach idealem Empfänger: Festkomma  Gleitkomma | Zellen s20.8 | Randträger")
    for qm in (2, 4, 6, 8):
        p("  %d  |        %7.1f dB                                       |                 %7.2f dB  %7.2f dB   | %7.1f dB   | %+.2f dB" % (
            qm, dw(qm, fl0, "evm_zeit_fest_gegen_gleit_db"), dw(qm, fl0, "evm_empfang_fest_db"), dw(qm, fl0, "evm_empfang_gleit_db"),
            dw(qm, fl0, "evm_zellen_s20_db"), dw(qm, fl0, "randtraeger_gegen_median_db")))
    p("  („nach idealem Empfänger\": FFT-Fenster um 2 vorgezogen, je Träger die beste komplexe Verstärkung; der Wert ist der")
    p("  Formungsfehler von W1 + G33, in Gleitkomma genauso groß – die Festkomma-Rechnung trägt nichts Messbares bei.)")
    p("  Sendemaske (spektrum_form.dichte / spektrum_werte am Signal bei 2,048 MS/s, 430 Schlitze lückenlos):")
    p("  Qm | Dichte 100 / 120 / 150 / 240 kHz (dB zum Band)   | Reserve Stufenmaske / Geraden | außerhalb ±100 kHz | Festkomma gegen Gleitkomma")
    for qm in (6, 8):
        for nm in ("fest", "gleit"):
            p("  %d %-5s | %7.1f / %7.1f / %7.1f / %7.1f        |    %6.1f / %6.1f dB         |   %6.1f dB        | %s" % (
                qm, nm, dw(qm, "folge430", "d100_" + nm), dw(qm, "folge430", "d120_" + nm), dw(qm, "folge430", "d150_" + nm),
                dw(qm, "folge430", "d240_" + nm), dw(qm, "folge430", "res_stufe_" + nm), dw(qm, "folge430", "res_lin_" + nm),
                dw(qm, "folge430", "oob_db_" + nm),
                ("Zeitsignal %.1f dB" % dw(qm, "folge430", "evm_zeit_fest_gegen_gleit_db")) if nm == "fest" else ""))
    p("  Spitzen und Sättigung (3000 Schlitze je Fall; Anteil der I/Q-Werte außerhalb s16; Ratenwandler ×8 mit fir129, 400 Schlitze):")
    p("  Ausst.  Qm | Effektivwert | Spitze vor / nach G33 / nach Ratenw. | gesättigt vor G33 / nach G33 / nach Ratenw. | Schlitze mit Sättigung | 0,1-%-Spitze")
    for ausst in (8196, 7305, 6510, 5802):
        for qm in (2, 4, 6, 8):
            fl = "ausst%d" % ausst
            if np.isnan(dw(qm, fl, "spitze_vor_g33")):
                continue
            p("  %5d   %d  |   %7.0f    |   %6.0f / %6.0f / %6.0f            |   %8.2e / %8.2e / %8.2e          |      %6.2f %%          | %5.2f dB" % (
                ausst, qm, dw(qm, fl, "effektivwert_nach_g33"), dw(qm, fl, "spitze_vor_g33"), dw(qm, fl, "spitze_nach_g33"),
                dw(qm, fl, "spitze_nach_ratenwandler"), dw(qm, fl, "saettigung_vor_g33"), dw(qm, fl, "saettigung_nach_g33"),
                dw(qm, fl, "saettigung_nach_ratenwandler"), 100 * dw(qm, fl, "schlitze_mit_saettigung"), dw(qm, fl, "papr_999_db")))
    # ------------------------------------------------------------ E
    p("")
    p("=" * 118)
    p("TEIL E – Sender mit Formung → Kanal → Empfänger, ohne Vorwissen: Schwellen (dB)")
    p("  sgw = Gleitkomma-Sender mit W1 + G33, sfest = Festkomma-Sender; Bezug: idealer Sender ohne Formung (Teil A)")
    p("  Stufe          | A: G      F   | sgw: G      F   | sfest: G      F   | F: sfest − sgw | F: sfest − A (Formung + Festkomma)")
    for nr in (0, 10, 14):
        ag, _ = sw("A", nr, "nenn", "G")
        af, _ = sw("A", nr, "nenn", "F")
        wg, _ = sw("E", nr, "sgw", "G")
        wf, _ = sw("E", nr, "sgw", "F")
        fg, _ = sw("E", nr, "sfest", "G")
        ff, pm = sw("E", nr, "sfest", "F")
        p("  %s | %6s %6s | %6s %6s   | %6s %6s     |     %6s     |   %6s ±%s" % (
            name(nr), fz(ag), fz(af), fz(wg), fz(wf), fz(fg), fz(ff), fz(ff - wf, 2, True), fz(ff - af, 2, True), fz(pm)))
    # ------------------------------------------------------------ F
    p("")
    p("=" * 118)
    p("TEIL F – echte Aufnahmen (ng/funk/aufnahmen, Funkversuch 2026-11-27): Schlitze gesammelt wie funkversuch.werte")
    p("  (Zykluslage, Marke, Solldaten), Gleichanteil je Aufnahme abgezogen und auf ganze Zahlen gerundet, dann je Schlitz")
    p("  G = funkversuch.empfange (schlitz.py, komplexe Gerade, Skala ldpc_fest.SKALA6), Gs = derselbe Gleitkomma-Empfänger mit")
    p("  der Softwert-Skala des Modells (64QAM/256QAM × 0,71), F = schlitz_fest.empfange ohne Vorwissen; alle mit ldpc_fest.")
    p("  Fehlervektor = Median über die Schlitze, die G und F fehlerfrei dekodieren; je Schlitz: ergebnis/schlitz_fest_F.log")
    for gruppe, titel in (("flach", "Nennpegel (flach_nennpegel)"), ("leiter", "Stufenleiter (leiter_1 … leiter_13, alle Pegel zusammen)")):
        p("  %s:" % titel)
        p("  Stufe          | Schlitze | Blockfehler G    Gs     F | F und Gs  nur Gs  nur F | Fehlervektor G     F  (in G und F fehlerfreie Schlitze)")
        tot = np.zeros(5, dtype=np.int64)
        for nr in range(15):
            n = fg_ = ff_ = fs_ = bd = 0
            eg, ef = [], []
            for (teil, st, fl, v), k in d.items():
                if teil != "F" or st != str(nr) or not fl.startswith(gruppe) or None not in k:
                    continue
                b, fe, _, zus = k[None]
                zz = dict(x.split("=") for x in zus.split(";") if "=" in x)
                if v == "G":
                    n += int(b)
                    fg_ += int(fe)
                    if zz.get("evm", "nan") != "nan":
                        eg.append(float(zz["evm"]))
                elif v == "Gs":
                    fs_ += int(fe)
                    bd += int(zz.get("beide", 0))
                elif v == "F":
                    ff_ += int(fe)
                    if zz.get("evm", "nan") != "nan":
                        ef.append(float(zz["evm"]))
            if n == 0:
                continue
            tot += (n, fg_, fs_, ff_, bd)
            p("  %s |  %5d   |        %5d %5d %5d |   %5d   %5d  %5d  |          %6s %6s dB" % (
                name(nr), n, fg_, fs_, ff_, bd, fs_ - bd, ff_ - bd, fz(np.median(eg) if eg else np.nan, 1), fz(np.median(ef) if ef else np.nan, 1)))
        p("  Summe          |  %5d   |        %5d %5d %5d |   %5d   %5d  %5d  |" % (tot[0], tot[1], tot[2], tot[3], tot[4], tot[2] - tot[4], tot[3] - tot[4]))
    mg = sum(int(float(k[None][2])) for (teil, st, fl, v), k in d.items() if teil == "F" and v == "marken_gelesen_G" and None in k)
    mf = sum(int(float(k[None][2])) for (teil, st, fl, v), k in d.items() if teil == "F" and v == "marken_gelesen_F" and None in k)
    mz = sum(int(float(k[None][2])) for (teil, st, fl, v), k in d.items() if teil == "F" and v == "marken_ganz" and None in k)
    p("  Marken (Stufe 0, voller Pegel): ganz in der Aufnahme %d, gelesen von G %d, von F %d" % (mz, mg, mf))
    # ------------------------------------------------------------ G
    p("")
    p("=" * 118)
    p("TEIL G – Einschwingen mit Vorwissen: Blockfehler je Schlitz t nach dem Anfang (t = 0: ohne Vorwissen), gleiche Blöcke.")
    p("  Gnk = Gleitkomma mit Gewichten max(1/(n+1), 1/4) (nachfuehrung.py), Fnk = Festkomma mit 1, 1/2, 1/4, 1/4, …;")
    p("  :sh_max=3 bzw. g_min=0.125 = kleinstes Gewicht 1/8.")
    for nr in (0, 10):
        vs = ["Gnk", "Fnk", "Gnk:g_min=0.125", "Fnk:sh_max=3"]
        kk = d.get(("G", str(nr), "t=0", "Fnk"), {})
        if not kk:
            continue
        es = [e for e in kk if e is not None][-1]
        p("  Stufe %s bei %.2f dB, %s Verbindungen: Blockfehler in Schlitz t = 0 … 9" % (name(nr), es, kk[es][0]))
        for v in vs:
            p("    %-18s %s" % (v, " ".join("%5s" % d.get(("G", str(nr), "t=%d" % t, v), {}).get(es, ("", "–"))[1] for t in range(10))))
    # ------------------------------------------------------------ Messpunkte
    p("")
    p("=" * 118)
    p("MESSPUNKTE (Es/N0:Fehler/Blöcke) der Teile A, B, C, E, S")
    for (teil, st, fl, v) in sorted(d, key=lambda k: (k[0], int(k[1]) if k[1].isdigit() else 99, k[2], k[3])):
        if teil in "ABCES":
            p("  %s St %2s %-9s %-44s %s" % (teil, st, fl, v, punkte(teil, int(st), fl, v)))
    txt = "\n".join(aus) + "\n"
    with open(TXT, "w") as f:
        f.write(txt)
    print(txt, end="")


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2

    def opt(n, v):
        return type(v)(a[a.index(n) + 1]) if n in a else v

    if a[0] == "auswerten":
        auswerten()
    elif a[0] == "pruefe":
        return 0 if pruefe() else 1
    elif a[0] == "lauf":
        teil = a[1]
        st = tuple(int(x) for x in opt("--stufen", "").split(",")) if "--stufen" in a else None
        proz, zeit, nmin, ziel = opt("--proz", 4), opt("--zeit", 420.0), opt("--nmin", 4000), opt("--fehler", 100)
        os.makedirs(ERGEBNIS, exist_ok=True)
        if teil in "ABCES":
            g = gruppen(teil, st)
            if "--gruppe" in a:
                g = [x for x in g if opt("--gruppe", "") in x[1] or opt("--gruppe", "") == x[2][0]]
            lauf(teil, g, proz, zeit, nmin, ziel)
        elif teil == "D":
            teil_d()
        elif teil == "F":
            teil_f(proz)
        elif teil == "G":
            teil_g(st, proz, nmin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
