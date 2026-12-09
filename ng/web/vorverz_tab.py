#!/usr/bin/env python3
"""vorverz_tab.py - Tabelle der Vorverzerrung im Sender (Stand C4r) aus der gemessenen Kennlinie der Endstufe

  vorverz_tab.py KENNLINIE TX_DB AUSGABE    Kennlinie lesen und prüfen, Tabelle für den Sendepegel TX_DB rechnen,
                                           Kenngrößen drucken, AUSGABE schreiben (nur wenn die Tabelle gültig ist)

Einzige Stelle der Rechnung (ng/fpga/c4r_naht.md, Abschnitt 6): die Weboberfläche (hnap_web.py) ruft dieselben
Funktionen auf dem Board, pa_kalibrieren.sh lädt die Kennlinie vom PC dorthin. Nur Standardbibliothek (auf dem Board
gibt es kein numpy).
Kennlinie (Text, /etc/hnap_ng/kennlinie.txt): Kopf "# kennlinie 1 datum=… quelle=…", danach Zeilen
"ansteuerung_db verstaerkung_db phase_grad"; Ansteuerung = Sendepegel bei der Messung + Betrag über dem Effektivwert.
Tabelle (/etc/hnap_ng/vorverz.tab, liest hnap_ng mit --vorverz): Kopf "# vorverz 1 tx_db=… ziel_db=… bis_db=…
anschlag_db=… datum=…" (datum = Datum der Kennlinie), danach genau 512 Zeilen "gr gi" (s16, 16384 = 1,0);
Zeile k gilt im FPGA für |x|² von k·2^21 bis (k+1)·2^21 (ng/rtl/ng_vorverz.v).
"""
import bisect
import math
import os
import re
import sys

BEZUG = 8196.0          # Effektivwert des voll belegten Sendesignals am Ausgang des Ratenwandlers (wie PL_SPITZE_BEZUG)
WORTE = 512
EINS = 16384            # 14 Bruchbits
A_GRENZE = 32000.0      # größter Betrag, den die Tabelle vom Wandler verlangt
ANSCHLAG_MIN_DB = 6.0   # darunter keine Tabelle
TEXT_MAX = 20000
PUNKTE_MAX = 400


# ---------------------------------------------------------------------------------------------------- Kennlinie
def lies_kennlinie(text):
    """Text der Kennlinie -> dict(datum, quelle, punkte=[(ansteuerung_db, verstaerkung_db, phase_grad), ...]).
    Fehler als ValueError mit deutschem Text."""
    if len(text) > TEXT_MAX:
        raise ValueError("zu lang (höchstens %d Zeichen)" % TEXT_MAX)
    kopf, punkte = None, []
    for nr, z in enumerate(text.splitlines(), 1):
        z = z.strip()
        if not z:
            continue
        if kopf is None:                                       # die erste Zeile mit Inhalt ist der Kopf
            if not re.match(r"#\s*kennlinie\s+1(\s|$)", z):
                raise ValueError("Zeile %d: Kopf „# kennlinie 1 datum=… quelle=…“ erwartet" % nr)
            w = dict(re.findall(r"(\w+)=(\S*)", z))
            kopf = {}
            for k in ("datum", "quelle"):
                v = w.get(k) or "unbekannt"
                if not re.fullmatch(r"[-0-9A-Za-z._:+]{1,40}", v):
                    raise ValueError("Kopf: %s darf nur Ziffern, Buchstaben und - . _ : + enthalten (höchstens 40)" % k)
                kopf[k] = v
            continue
        if z.startswith("#"):
            continue
        t = z.split()
        if len(t) != 3:
            raise ValueError("Zeile %d: drei Zahlen erwartet (ansteuerung_db verstaerkung_db phase_grad)" % nr)
        try:
            d, g, p = (float(x) for x in t)
        except ValueError:
            raise ValueError("Zeile %d: drei Zahlen erwartet, „%s“" % (nr, z[:60])) from None
        if not all(math.isfinite(x) for x in (d, g, p)) or abs(d) > 200:
            raise ValueError("Zeile %d: Wert außerhalb des Bereichs" % nr)
        if abs(g) > 6:
            raise ValueError("Zeile %d: Verstärkung %.2f dB, erlaubt sind höchstens ±6 dB" % (nr, g))
        if abs(p) > 30:
            raise ValueError("Zeile %d: Phase %.2f Grad, erlaubt sind höchstens ±30 Grad" % (nr, p))
        if punkte and d <= punkte[-1][0]:
            raise ValueError("Zeile %d: Ansteuerung %.1f dB nicht größer als in der Zeile davor (aufsteigend erwartet)"
                             % (nr, d))
        punkte.append((d, g, p))
        if len(punkte) > PUNKTE_MAX:
            raise ValueError("mehr als %d Punkte" % PUNKTE_MAX)
    if kopf is None:
        raise ValueError("leer, Kopf „# kennlinie 1 datum=… quelle=…“ fehlt")
    if len(punkte) < 8:
        raise ValueError("%d Punkte, mindestens 8 erwartet" % len(punkte))
    if punkte[-1][0] - punkte[0][0] < 10:
        raise ValueError("Spanne der Ansteuerung %.1f dB, mindestens 10 dB erwartet" % (punkte[-1][0] - punkte[0][0]))
    return dict(datum=kopf["datum"], quelle=kopf["quelle"], punkte=punkte)


# ---------------------------------------------------------------------------------------------------- Rechnung
class Endstufe:
    """G(d) aus der Kennlinie, d = TX_DB + 20·log10(a / BEZUG): Verstärkung (dB) und Phase linear über d zwischen den
    Punkten, unter dem ersten Punkt dessen Werte; über dem letzten Punkt (d_max) bleibt der Ausgangsbetrag stehen."""

    def __init__(self, punkte, tx_db):
        self.tx = tx_db
        self.d = [p[0] for p in punkte]
        self.g = [p[1] for p in punkte]
        self.p = [p[2] for p in punkte]
        self.a = [BEZUG * 10 ** ((d - tx_db) / 20) for d in self.d]          # Betrag der Punkte
        self.a_max = self.a[-1]
        self.vmax, v = [], 0.0                                 # größter Ausgangsbetrag bis zum Punkt i (monoton)
        for a, g in zip(self.a, self.g):
            v = max(v, a * 10 ** (g / 20))
            self.vmax.append(v)

    def _linear(self, werte, d):
        if d <= self.d[0]:
            return werte[0]
        if d >= self.d[-1]:
            return werte[-1]
        i = bisect.bisect_right(self.d, d) - 1
        return werte[i] + (d - self.d[i]) / (self.d[i + 1] - self.d[i]) * (werte[i + 1] - werte[i])

    def aus(self, a):
        """Ausgangsbetrag |G|·a, monoton gemacht. Zwischen zwei Punkten ist der Ausgang in dB linear über d (steigt
        oder fällt durchgehend); der bisherige Höchstwert liegt deshalb am Betrag a oder an einem Punkt darunter."""
        if a <= 0:
            return 0.0
        if a >= self.a_max:
            return self.vmax[-1]
        v = a * 10 ** (self._linear(self.g, self.tx + 20 * math.log10(a / BEZUG)) / 20)
        i = bisect.bisect_right(self.a, a) - 1
        return max(v, self.vmax[i]) if i >= 0 else v

    def phase(self, a):
        """Phase von G in Grad beim Betrag a"""
        if a <= 0:
            return self.p[0]
        return self._linear(self.p, self.tx + 20 * math.log10(a / BEZUG))


def ziel(e, n=3000):
    """g mit g² = E[aus(a)²] / E[a²], a Rayleigh-verteilt mit Effektivwert BEZUG, Simpson über 0 … 4,5·BEZUG"""
    h = 4.5 * BEZUG / n
    s_aus = s_ein = 0.0
    for i in range(n + 1):
        a = i * h
        w = (1 if i in (0, n) else 4 if i % 2 else 2) * a * math.exp(-(a / BEZUG) ** 2)    # Dichte ohne festen Faktor
        s_aus += w * e.aus(a) ** 2
        s_ein += w * a * a
    return math.sqrt(s_aus / s_ein)


def rechne(punkte, tx_db):
    """Tabelle und Kenngrößen für den Sendepegel tx_db -> dict(gueltig, grund, tx_db, ziel_db, bis_db, anschlag_db,
    worte=[(gr, gi)] * 512 oder None)"""
    e = Endstufe(punkte, tx_db)
    g = ziel(e)
    a_lim = min(e.a_max, A_GRENZE)                             # höchstens der Betrag von d_max und höchstens 32000
    v_lim = e.aus(a_lim)
    erg = dict(tx_db=float(tx_db), ziel_db=20 * math.log10(g), anschlag_db=e.d[-1] - tx_db,
               # bis dahin wird voll ausgeglichen: Ausgang am größten Betrag, den die Tabelle verlangt (Betrag von d_max,
               # bei kleinem Sendepegel begrenzt durch 32000)
               bis_db=20 * math.log10(v_lim / (g * BEZUG)), gueltig=False, grund="", worte=None)
    if erg["anschlag_db"] < ANSCHLAG_MIN_DB:
        erg["grund"] = ("Anschlag der Endstufe nur %.1f dB über dem Mittel (mindestens %.0f dB): Sendepegel %.1f dB zu "
                        "hoch für diese Kennlinie" % (erg["anschlag_db"], ANSCHLAG_MIN_DB, tx_db))
        return erg
    worte, lo = [], 0.0                                        # lo: aus(lo) < soll; bleibt gültig, weil soll mit k steigt
    for k in range(WORTE):
        a_k = math.sqrt((k + 0.5) * 2 ** 21)
        soll = g * a_k
        if soll >= v_lim:
            a_u = a_lim
        else:                                                  # kleinster Betrag mit aus(a_u) >= soll (Halbierung)
            hi = a_lim
            for _ in range(40):
                m = 0.5 * (lo + hi)
                if e.aus(m) >= soll:
                    hi = m
                else:
                    lo = m
            a_u = hi
        f = a_u / a_k * EINS                                   # (a_u / a_k)·exp(−j·Phase(G bei a_u)), mal 16384
        ph = math.radians(e.phase(a_u))
        worte.append(tuple(max(-32768, min(32767, int(math.floor(x + 0.5)))) for x in (f * math.cos(ph), -f * math.sin(ph))))
    erg.update(gueltig=True, worte=worte)
    return erg


def kopfzeile(erg, datum):
    return "# vorverz 1 tx_db=%.1f ziel_db=%.2f bis_db=%.1f anschlag_db=%.1f datum=%s" % (
        erg["tx_db"], erg["ziel_db"], erg["bis_db"], erg["anschlag_db"], datum)


def schreibe(pfad, erg, datum):
    """vorverz.tab schreiben (erst .neu, dann umbenennen)"""
    tmp = pfad + ".neu"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(kopfzeile(erg, datum) + "\n" + "".join("%d %d\n" % w for w in erg["worte"]))
    os.replace(tmp, pfad)


def kenngroessen(erg):
    return ("Sendepegel %.1f dB: Ziel %.2f dB, voll ausgeglichen bis %.1f dB über dem Mittel, Anschlag bei %.1f dB über "
            "dem Mittel" % (erg["tx_db"], erg["ziel_db"], erg["bis_db"], erg["anschlag_db"]))


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    try:
        tx = float(argv[2])
    except ValueError:
        print("TX_DB „%s“ ist keine Zahl" % argv[2])
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            k = lies_kennlinie(f.read())
    except OSError as e:
        print("Kennlinie %s nicht lesbar: %s" % (argv[1], e.strerror))
        return 1
    except ValueError as e:
        print("Kennlinie %s: %s" % (argv[1], e))
        return 1
    erg = rechne(k["punkte"], tx)
    print("Kennlinie vom %s, Quelle %s, %d Punkte (Ansteuerung %.1f … %.1f dB)" % (
        k["datum"], k["quelle"], len(k["punkte"]), k["punkte"][0][0], k["punkte"][-1][0]))
    print(kenngroessen(erg))
    if not erg["gueltig"]:
        print("keine Tabelle: %s" % erg["grund"])
        return 1
    schreibe(argv[3], erg, k["datum"])
    b = [math.hypot(*w) for w in erg["worte"]]
    print("%s geschrieben: Wort 0 = %d %d, Betrag der Worte %.0f … %.0f (größter bei Wort %d)" % (
        argv[3], erg["worte"][0][0], erg["worte"][0][1], min(b), max(b), b.index(max(b))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
