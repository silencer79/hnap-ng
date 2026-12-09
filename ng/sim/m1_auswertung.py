#!/usr/bin/env python3
"""m1_auswertung.py – Offline-Dekoder für den Funkversuch M1 (ng/fpga/einbau_plan.md §4 A5): findet die HNAP-NG-Schlitze
in einem Abtaststrom bei 256 kS/s, ohne ihre Lage zu kennen, dekodiert sie bei vorgegebener Stufe mit dem
Festkomma-Empfänger (schlitz_fest.empfange, ohne Vorwissen) und dem Festkomma-LDPC-Dekoder (ldpc_fest, 6/9/6 bit) und
prüft Prüfsumme und Prüfmuster der Basisstation ("hnap_pl -r bs --ng-muster STUFE", fpga_ng/sw/pl_common.c pl_ng_muster).

Aufruf:
  python3 ng/sim/m1_auswertung.py --stufe STUFE [Schalter] DATEI [DATEI ...]
      DATEI    Aufnahmen im Textformat von iqcap (auch .gz): je Aufnahme eine Kopfzeile "# t0=<n> len=<n>", dann je
               Zeile "I Q" (s16). Ohne Kopfzeile gilt die ganze Datei als eine Aufnahme. Endung .bin: Mitschnitt der
               Simulation ng/tb/m1 (je Wert {u32 Index, s16 I, s16 Q}, eine Aufnahme).
  --stufe N        Stufe 0 … 14 der Schlitze (ng/sim/stufen.py); die Stufe wird nicht gesendet, sie muss bekannt sein
  --ohne-muster    nur die Prüfsumme prüfen (Schlitze mit MAC-Daten statt Prüfmuster)
  --tsv DATEI      je Schlitz eine Zeile als Tabelle (Spalten wie die Ausgabe)
  --erwartet N     Exit 1, wenn nicht genau N Schlitze gefunden und alle richtig sind
  --schwelle S     Güteschwelle der Suche (Vorgabe 0.25; siehe unten)
  --stueck N       lange Aufnahmen in Stücken von N Abtastwerten suchen (Vorgabe 65536, Überlappung 1024); die
                   Dekodierung nimmt die Werte immer aus der ganzen Aufnahme
Ausgabe: je Schlitz eine Zeile
  Aufnahme  Lage  Güte  Pegel  Ablage  Zeitlage  Störabstand  Durchläufe  Syndrom  Prüfsumme  Muster  Zähler
und eine Summenzeile "M1_AUSWERTUNG Stufe … Schlitze … Prüfsumme richtig … Muster richtig … leer …". Exit 0, wenn
mindestens ein Schlitz mit Daten gefunden wurde und alle gefundenen richtig sind (Prüfsumme und, ohne --ohne-muster,
Prüfmuster).

Verfahren
  1. Gleichanteil je Aufnahme abziehen (Mittelwert, gerundet).
  2. Suche über das Referenzsymbol: sein Nutzteil besteht aus zwei gleichen Hälften h (32 Abtastwerte, nur gerade
     Träger). c[d] = Σ x[d+n]·conj(h[n]); Güte m[d] = 2·|c[d]|·|c[d+32]| / ((E[d] + E[d+32])·Σ|h|²) mit E = Energie der
     32 Werte – jede Hälfte für sich, damit eine Frequenzablage nicht stört (wie funkversuch.zykluslage); m = 1 ohne
     Rauschen, etwa S/(S+N) mit Rauschen. Der Schlitz beginnt 4 Abtastwerte (Schutzzeit) vor d.
     Kandidaten = örtliche Höchstwerte von m über der Schwelle, Mindestabstand 68.
  3. Alle Symbole einer Aufnahme liegen im selben 68er-Raster. Angenommen wird ein Kandidat mit m ≥ 0,5 oder – bei
     kleinerem m – wenn er bis auf ±1 Abtastwert im Raster des stärksten Kandidaten der Aufnahme liegt. Ein Schlitz muss
     ganz in der Aufnahme liegen (2 Werte Vorlauf, 950 Werte ab Beginn), sonst gilt er als abgeschnitten.
  4. Empfänger schlitz_fest.empfange je Schlitz für sich (Kontext leer); Zeitlage tau aus dem Referenzsymbol, bei
     |tau| > 1,5 Abtastwerten einmal mit verschobenem Beginn wiederholt. Verworfen wird ein Kandidat, dessen
     Referenzsymbol kein Signal zeigt (Leistung der geraden Träger < 1,6-mal die der ungeraden): das ist kein Schlitz.
  5. Leere Schlitze: die Basisstation sendet Referenzsymbol und Piloten auch in Schlitzen ohne Daten (im
     Prüfmusterbetrieb kommt das nicht vor). Ein Schlitz gilt als leer, wenn die mittlere Leistung auf den 40
     Datenträgern der 13 Datensymbole unter dem 0,55-fachen der Leistung auf den 4 Pilotträgern liegt (voller Schlitz:
     gleich groß; leerer: nur Rauschen, bei 2,65 dB Es/N0 das 0,35-fache). Leere Schlitze werden gezählt, aber nicht
     dekodiert.
  6. LDPC (rv 0), Prüfsumme CRC16 wie die MAC (liquid, Bytes n−2, n−1, oberes Byte zuerst), Prüfmuster: Byte 0–3 =
     Schlitzzähler z, Byte i = (z + i) mod 256.
Störabstand = (PG − PU)/(2·PU) je Datenzelle aus dem Referenzsymbol (PG, PU = Leistung der 22 geraden bzw. ungeraden
Träger; so rechnet auch die Software, pl_ng_snr_db). Ablage = Frequenzwort des Schlitzes in Hz. Pegel = Effektivwert der
952 Abtastwerte des Schlitzes in I16-Einheiten (Nennpegel des Senders 8196).
"""
import argparse
import gzip
import os
import sys

sys.dont_write_bytecode = True
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import ldpc_fest as lf            # noqa: E402
import schlitz_fest as sf         # noqa: E402
import stufen                     # noqa: E402

SYM = 68
SLOT = 14 * SYM                   # 952
VORLAUF = sf.CP - sf.RUECK        # 2: erstes FFT-Fenster beginnt 2 Abtastwerte nach dem Schlitzbeginn
BEDARF = 13 * SYM + 66            # 950: letzter Fensterwert liegt bei Beginn + 949
T_HOCH = 0.5
T_NIEDER = 0.25
VERH_MIN = 1.6                    # PG/PU, unter dem ein Kandidat kein Schlitz ist
LEER_ANTEIL = 0.55                # Leistung der Datenträger gegen die der Pilotträger, unter der ein Schlitz leer ist
_H = None


def crc16(d):
    """liquid-CRC16 wie die MAC (H/mac/mac_channels.c lchan_calc_crc; fpga/model/hnap_fxp/tx.py crc_liquid)"""
    key = 0xFFFFFFFF
    for b in d:
        key ^= int(b)
        for _ in range(8):
            key = (key >> 1) ^ (0xA001 if key & 1 else 0)
    return (~key) & 0xFFFF


def muster(stufe, z):
    """Nutzbytes des Prüfmusters (pl_ng_muster): Zähler z in Byte 0-3, Byte i = (z + i) & 255, CRC16"""
    n = stufen.groessen(stufe)[1] // 8
    d = [(z >> 24) & 255, (z >> 16) & 255, (z >> 8) & 255, z & 255] + [(z + i) & 255 for i in range(4, n - 2)]
    c = crc16(d)
    return d + [c >> 8, c & 255]


def ref_haelfte():
    """erste Hälfte des Nutzteils des Referenzsymbols (32 Werte, komplex) aus dem Festkomma-Sender"""
    global _H
    if _H is None:
        s = sf.Sender()
        z = np.zeros((1, sf.ZELLEN), dtype=np.int64)
        Xr, Xi = s.raster(z, z)
        xr, xi = s.ifft(Xr[:, 0], Xi[:, 0])
        _H = (xr[0, :32] + 1j * xi[0, :32]).astype(np.complex128)
        assert np.allclose(_H, xr[0, 32:] + 1j * xi[0, 32:], atol=600), "Referenzsymbol hat keine gleichen Hälften"
    return _H


# ---------------------------------------------------------------------------------------------------- Eingabe
def lade(pfad):
    """-> Liste (Name, I (n,) int64, Q (n,) int64)"""
    if pfad.endswith(".bin"):
        d = np.fromfile(pfad, dtype=[("a", "<u4"), ("i", "<i2"), ("q", "<i2")])
        return [(os.path.basename(pfad), d["i"].astype(np.int64), d["q"].astype(np.int64))]
    f = gzip.open(pfad, "rt") if pfad.endswith(".gz") else open(pfad)
    auf, kopf, wi, wq = [], None, [], []

    def schliesse():
        if wi:
            name = "%s#%d" % (os.path.basename(pfad), len(auf)) + ("" if kopf is None else "@" + kopf)
            auf.append((name, np.array(wi, dtype=np.int64), np.array(wq, dtype=np.int64)))

    for zeile in f:
        if zeile.startswith("#"):
            schliesse()
            wi, wq = [], []
            kopf = zeile[1:].split()[0] if zeile[1:].split() else ""
            continue
        t = zeile.split()
        if len(t) >= 2:
            wi.append(int(float(t[0])))
            wq.append(int(float(t[1])))
    schliesse()
    f.close()
    return auf


# ---------------------------------------------------------------------------------------------------- Suche
def guete(x):
    """x (n,) komplex -> m (n − 63,): Güte der Stelle d (Beginn des Nutzteils eines Referenzsymbols)"""
    h = ref_haelfte()
    n = len(x)
    if n < 64:
        return np.zeros(0)
    c = np.abs(np.correlate(x, h, mode="valid"))                    # c[d] = |Σ x[d+k]·conj(h[k])|, d = 0 … n − 32
    p = np.concatenate([[0.0], np.cumsum(np.abs(x) ** 2)])
    e = p[32:] - p[:-32]                                            # Energie x[d … d+31]
    eh = float(np.sum(np.abs(h) ** 2))
    return 2.0 * c[:-32] * c[32:] / np.maximum((e[:-32] + e[32:]) * eh, 1e-9)


def kandidaten(m, schwelle):
    """örtliche Höchstwerte von m über der Schwelle, Mindestabstand 68, stärkste zuerst -> Liste (d, m)"""
    aus = []
    idx = np.nonzero(m >= schwelle)[0]
    if len(idx) == 0:
        return aus
    reihen = idx[np.argsort(-m[idx], kind="stable")]
    belegt = np.zeros(len(m), dtype=bool)
    for d in reihen:
        if belegt[d]:
            continue
        aus.append((int(d), float(m[d])))
        belegt[max(0, d - SYM + 1):d + SYM] = True
    return aus


def suche(i, q, schwelle=T_NIEDER, stueck=65536):
    """Schlitzanfänge einer Aufnahme -> (Liste (n0, Güte) aufsteigend, Zahl der abgeschnittenen Kandidaten).
    n0 = erster Abtastwert der Schutzzeit des Referenzsymbols"""
    x = i.astype(np.float64) + 1j * q.astype(np.float64)
    n = len(x)
    kand = []
    ueber = 1024
    a = 0
    while a < n:
        b = min(n, a + stueck + ueber)
        m = guete(x[a:b])
        for d, g in kandidaten(m, schwelle):
            if a + d < a + stueck or b == n:                      # Überlappungsbereich gehört zum nächsten Stück
                kand.append((a + d, g))
        if b == n:
            break
        a += stueck
    if not kand:
        return [], 0
    kand.sort(key=lambda t: -t[1])
    beste = kand[0][0] % SYM
    gewaehlt, weg = [], 0
    for d, g in kand:
        r = (d - beste) % SYM
        if g < T_HOCH and min(r, SYM - r) > 1:
            continue
        if any(abs(d - d2) < SYM for d2, _ in gewaehlt):
            continue
        n0 = d - sf.CP
        if n0 + VORLAUF < 0 or n0 + BEDARF > n:
            weg += 1
            continue
        gewaehlt.append((d, g))
    return sorted((d - sf.CP, g) for d, g in gewaehlt), weg


# ---------------------------------------------------------------------------------------------------- Dekodierung
def empfange(stufe, fenster_i, fenster_q, n0):
    """fenster (B, L) s16, Schlitzbeginn n0 (gleich für alle) -> dict je Schlitz (Felder als Vektoren)"""
    qm = stufen.STUFEN[stufe][1]
    B = fenster_i.shape[0]
    Z = sf.empfange(fenster_i, fenster_q, n0, qm, sf.Kontext(B))
    bits, its, merker = sf.dekodiere(stufe, Z["soft"])
    pg = Z["PG"].astype(np.float64)
    pu = np.maximum(Z["PU"].astype(np.float64), 1.0)
    snr = 10 * np.log10(np.maximum((pg - pu) / (2.0 * pu), 1e-3))
    # leere Schlitze: Leistung der Datenträger gegen die Pilotträger (FFT-Fenster wie der Empfänger, ungemischt)
    x = fenster_i.astype(np.float64) + 1j * fenster_q.astype(np.float64)
    t = n0 + SYM * np.arange(1, 14)[:, None] + VORLAUF + np.arange(64)[None, :]
    Y = np.fft.fft(x[:, t], axis=2)
    p_dat = np.mean(np.abs(Y[:, :, sf.BIN[sf.DATEN_I]]) ** 2, axis=(1, 2))
    p_pil = np.maximum(np.mean(np.abs(Y[:, :, sf.BIN[sf.PILOT_I]]) ** 2, axis=(1, 2)), 1e-9)
    leer = p_dat < LEER_ANTEIL * p_pil
    return dict(bytes=lf.bits_zu_bytes(bits), its=np.asarray(its), merker=np.asarray(merker), tau8=Z["tau8"],
                ablage=sf.ablage_hz(Z["dtheta"]), snr=snr, verh=pg / pu, leer=leer)


def werte(aufnahmen, stufe, mit_muster=True, schwelle=T_NIEDER, stueck=65536, aus=print):
    """aufnahmen: Liste (Name, I, Q). -> (Zeilen, Summe). Zeile = dict je angenommenem Schlitz."""
    RAND = 8
    L = RAND + SLOT + RAND
    nbytes = stufen.groessen(stufe)[1] // 8
    zeilen = []
    summe = dict(aufnahmen=len(aufnahmen), kandidaten=0, abgeschnitten=0, verworfen=0, leer=0, schlitze=0, crc_ok=0,
                 muster_ok=0, luecken=0)
    sammel = []                                         # (Aufnahme-Nr., n0, Güte, I-Fenster, Q-Fenster, Pegel)
    for nr, (name, i, q) in enumerate(aufnahmen):
        i = i - int(np.round(np.mean(i))) if len(i) else i
        q = q - int(np.round(np.mean(q))) if len(q) else q
        i = np.clip(i, -32768, 32767)
        q = np.clip(q, -32768, 32767)
        orte, weg = suche(i, q, schwelle, stueck)
        summe["abgeschnitten"] += weg
        summe["kandidaten"] += len(orte) + weg
        for n0, g in orte:
            sammel.append([nr, n0, g, i, q])
    # Fenster ausschneiden (mit Nullen aufgefüllt, wo die Aufnahme endet – diese Werte benutzt der Empfänger nicht)

    def fenster(i, q, n0):
        fi = np.zeros(L, dtype=np.int64)
        fq = np.zeros(L, dtype=np.int64)
        a, b = n0 - RAND, n0 - RAND + L
        a2, b2 = max(a, 0), min(b, len(i))
        fi[a2 - a:b2 - a] = i[a2:b2]
        fq[a2 - a:b2 - a] = q[a2:b2]
        return fi, fq

    if sammel:
        for runde in range(2):
            fi = np.array([fenster(s[3], s[4], s[1])[0] for s in sammel])
            fq = np.array([fenster(s[3], s[4], s[1])[1] for s in sammel])
            E = empfange(stufe, fi, fq, RAND)
            if runde == 1:
                break
            # Zeitlage: bei mehr als 1,5 Abtastwerten einmal mit verschobenem Beginn wiederholen
            schieb = np.where(np.abs(E["tau8"]) > 12, np.round(E["tau8"] / 8.0).astype(np.int64), 0)
            if not schieb.any():
                break
            for s, d in zip(sammel, schieb):
                n1 = s[1] + int(d)
                if d and n1 + VORLAUF >= 0 and n1 + BEDARF <= len(s[3]):
                    s[1] = n1
        letzter = {}
        for b, (nr, n0, g, i, q) in enumerate(sammel):
            if E["verh"][b] < VERH_MIN:
                summe["verworfen"] += 1
                continue
            if E["leer"][b]:
                summe["leer"] += 1
                continue
            d = [int(v) for v in E["bytes"][b][:nbytes]]
            crc_ok = crc16(d[:-2]) == ((d[-2] << 8) | d[-1])
            z = (d[0] << 24) | (d[1] << 16) | (d[2] << 8) | d[3]
            m_ok = bool(crc_ok and d == muster(stufe, z)) if mit_muster else None
            a0 = max(n0, 0)     # Lage −1/−2 (Vorlauf am Aufnahmebeginn): ein negativer Beginn ergäbe einen leeren Ausschnitt
            seg = (i[a0:n0 + SLOT].astype(np.float64) ** 2 + q[a0:n0 + SLOT].astype(np.float64) ** 2)
            zl = dict(aufnahme=nr, name=aufnahmen[nr][0], lage=n0, guete=g, pegel=float(np.sqrt(seg.mean())),
                      ablage=float(E["ablage"][b]), tau=float(E["tau8"][b]) / 8.0, snr=float(E["snr"][b]),
                      its=int(E["its"][b]), syndrom=int(E["merker"][b]), crc=int(crc_ok), muster=m_ok, z=z, bytes=d)
            zeilen.append(zl)
            summe["schlitze"] += 1
            summe["crc_ok"] += int(crc_ok)
            if mit_muster:
                summe["muster_ok"] += int(m_ok)
                if m_ok:
                    if nr in letzter and z != letzter[nr] + 1:
                        summe["luecken"] += 1
                    letzter[nr] = z
    aus("Aufnahme   Lage   Güte   Pegel   Ablage  Zeitlage  Störabstand  Durchläufe  Syndrom  Prüfsumme  Muster  Zähler")
    for zl in zeilen:
        aus("%8d %6d  %5.3f  %6.0f  %+6.0f Hz  %+6.2f    %6.1f dB      %3d         %s        %s      %s  %s" % (
            zl["aufnahme"], zl["lage"], zl["guete"], zl["pegel"], zl["ablage"], zl["tau"], zl["snr"], zl["its"],
            "ja  " if zl["syndrom"] else "nein", "ja  " if zl["crc"] else "FALSCH",
            "-   " if zl["muster"] is None else ("ja  " if zl["muster"] else "FALSCH"),
            ("%d" % zl["z"]) if (zl["muster"] or (zl["muster"] is None and zl["crc"])) else "-"))
    return zeilen, summe


def summenzeile(stufe, summe, mit_muster):
    s = summe
    gut = s["schlitze"] > 0 and s["crc_ok"] == s["schlitze"] and (not mit_muster or s["muster_ok"] == s["schlitze"])
    txt = ("M1_AUSWERTUNG Stufe %d (%s, %d Byte): Aufnahmen %d, Schlitze %d, Prüfsumme richtig %d, %s"
           "leer %d, abgeschnitten %d, verworfen %d, Lücken im Zähler %d -> %s" % (
               stufe, stufen.STUFEN[stufe][2], stufen.groessen(stufe)[1] // 8, s["aufnahmen"], s["schlitze"], s["crc_ok"],
               ("Muster richtig %d, " % s["muster_ok"]) if mit_muster else "", s["leer"], s["abgeschnitten"], s["verworfen"],
               s["luecken"], "ALLE RICHTIG" if gut else ("KEIN SCHLITZ" if s["schlitze"] == 0 else "FEHLER")))
    return txt, gut


def main():
    ap = argparse.ArgumentParser(description="Offline-Dekoder für NG-Schlitze (Funkversuch M1)")
    ap.add_argument("--stufe", type=int, required=True)
    ap.add_argument("--ohne-muster", action="store_true")
    ap.add_argument("--tsv")
    ap.add_argument("--erwartet", type=int)
    ap.add_argument("--schwelle", type=float, default=T_NIEDER)
    ap.add_argument("--stueck", type=int, default=65536)
    ap.add_argument("dateien", nargs="+")
    a = ap.parse_args()
    if not 0 <= a.stufe <= 14:
        ap.error("Stufe 0 … 14")
    auf = []
    for p in a.dateien:
        auf += lade(p)
    zeilen, summe = werte(auf, a.stufe, not a.ohne_muster, a.schwelle, a.stueck)
    txt, gut = summenzeile(a.stufe, summe, not a.ohne_muster)
    if zeilen:
        print("Mittel: Störabstand %.1f dB, Ablage %+.0f Hz, Pegel %.0f, Durchläufe %.1f" % (
            np.mean([z["snr"] for z in zeilen]), np.mean([z["ablage"] for z in zeilen]),
            np.mean([z["pegel"] for z in zeilen]), np.mean([z["its"] for z in zeilen])))
    print(txt)
    if a.tsv:
        with open(a.tsv, "w") as f:
            f.write("aufnahme\tname\tlage\tguete\tpegel\tablage_hz\tzeitlage\tstoerabstand_db\tdurchlaeufe\tsyndrom\tcrc\tmuster\tzaehler\n")
            for z in zeilen:
                f.write("%d\t%s\t%d\t%.3f\t%.0f\t%.1f\t%.3f\t%.2f\t%d\t%d\t%d\t%s\t%d\n" % (
                    z["aufnahme"], z["name"], z["lage"], z["guete"], z["pegel"], z["ablage"], z["tau"], z["snr"],
                    z["its"], z["syndrom"], z["crc"], "-" if z["muster"] is None else int(z["muster"]), z["z"]))
    if a.erwartet is not None and summe["schlitze"] != a.erwartet:
        print("erwartet %d Schlitze, gefunden %d" % (a.erwartet, summe["schlitze"]))
        sys.exit(1)
    sys.exit(0 if gut else 1)


if __name__ == "__main__":
    main()
