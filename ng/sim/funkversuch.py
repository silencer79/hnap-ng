#!/usr/bin/env python3
"""funkversuch.py - das neue Schlitzformat ueber die Luft pruefen, ohne neues RTL: der Bestand hat einen Abspielring
(iqplay, TXRING) und einen Aufnahmering (iqcap, RXRING) fuer Abtastwerte bei 256 kS/s (fpga/docs/ARCHITEKTUR.md 6.7).

  funkversuch.py erzeuge AUS.txt MODUS ZYKLEN [SCHRITT_DB ...]   Abspielstrom fuer iqplay ("I Q" je Zeile) + AUS.json
  funkversuch.py werte AUS.json AUFNAHMEN.txt[.gz] ERGEBNIS       Aufnahmen von iqcap (hintereinander) auswerten
  funkversuch.py tabelle AUS.txt LAUF1.tsv [LAUF2.tsv ...]         Laeufe zusammenfassen: Blockfehler ueber Es/N0
  funkversuch.py probe                                             Selbstpruefung: Strom -> Kanalmodell -> Auswertung

Strom: Zyklen von 8192 Abtastwerten (= Laenge einer Aufnahme) mit je 8 Schlitzen in unregelmaessigem Abstand (damit
die Lage im Zyklus eindeutig ist). Schlitz 0 ist die Marke: Stufe 0 mit voller Leistung, Nutzlast = Kennung, Zyklusart,
Schrittnummer, laufende Nummer. Schlitze 1-7 tragen je nach Zyklusart (0, 1, 2 im Wechsel) feste Zufallsnutzdaten der
Stufen 0-6, 7-13 bzw. 14, 14, 13, 12, 11, 10, 9 - echte LDPC-Kodewoerter (ldpc_fest), Schlitze wie schlitz.Schlitz.sende,
Fenster 1 Abtastwert und Tiefpass G33 (spektrum_form). MODUS flach: alle Schlitze mit Nennpegel; MODUS leiter: Schlitz
mit Stufe s um SCHRITT_DB + (Schwelle[s] - Schwelle[14]) unter Nennpegel, so liegen alle Stufen zugleich nahe ihrer
Schwelle; je SCHRITT_DB ZYKLEN Zyklen. Nennpegel = Effektivwert 8196 (wie die Datensymbole des Bestands, ARCH 6.1).
Auswertung: Zykluslage ueber das Referenzsymbol, Marke dekodieren, je Schlitz Empfaenger ohne Vorwissen
(schlitz.Schlitz.empfange) und Festkomma-Decoder (ldpc_fest, 6/9/6 bit), Vergleich mit den gesendeten Nutzdaten.
"""
import gzip
import json
import os
import sys

import numpy as np

import ldpc_fest as lf
import stufen
from fec_vergleich import schwelle
from qam import QAM
from schlitz import NSYM, RAND, SYM, Schlitz
from spektrum_form import filter_aus

ZYK = 8192
LEN = NSYM * SYM                                        # 952
OFFS = np.array([0, 1020, 2048, 3084, 4104, 5140, 6168, 7208]) + 24
TYPEN = {0: [0, 1, 2, 3, 4, 5, 6], 1: [7, 8, 9, 10, 11, 12, 13], 2: [14, 14, 13, 12, 11, 10, 9]}
SCHW = [-0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43]   # leiter.txt
NENN = 8196.0
MAGIE = 0xA5

SL = Schlitz(n_pilot=stufen.N_PILOT, n_seite=stufen.N_SEITE)
# Ausgleich im Schlitz, siehe schlitz.empfange: Vorgabe komplexe Gerade (-1); FUNK_PHASE=gerade -> nur Phasengerade
PHASE_GLATT = {"": -1, "gerade": None}.get(os.environ.get("FUNK_PHASE", ""), None) if os.environ.get("FUNK_PHASE", "") in ("", "gerade") else int(os.environ["FUNK_PHASE"])
SCHW10 = [-1.22, 0.50, 2.27, 3.97, 5.07, 7.07, 9.59, 10.99, 12.23, 14.49, 16.10, 17.74, 19.11, 21.11, 23.04]   # leiter.txt, 10 %
_K = {}


def kode(nr):
    if nr not in _K:
        _K[nr] = (lf.Kode(nr), QAM(stufen.groessen(nr)[0]))
    return _K[nr]


def nutz(typ, j):
    """feste Nutzbits des Datenschlitzes j (1-7) der Zyklusart typ"""
    nr = TYPEN[typ][j - 1]
    return np.random.default_rng([77, typ, j]).integers(0, 2, stufen.groessen(nr)[1], dtype=np.uint8)


def marke_bits(typ, schritt, lfd, modus):
    b = np.zeros(26, dtype=np.uint8)
    b[:6] = [MAGIE, typ, schritt, lfd >> 8, lfd & 255, modus]
    b[6:25] = np.arange(19) * 37 + 11
    b[25] = (int(b[:25].sum()) ^ 0x5A) & 255
    return np.unpackbits(b)


def marke_lies(bits):
    b = np.packbits(bits)
    if b[0] != MAGIE or b[25] != (int(b[:25].sum()) ^ 0x5A) & 255:
        return None
    return int(b[1]), int(b[2]), (int(b[3]) << 8) | int(b[4]), int(b[5])


def zellen(nr, bits):
    """Nutzbits (B, k) -> Datenzellen (B, 520)"""
    kd, q = kode(nr)
    return q.moduliere(kd.sende_f(kd.kodiere(bits), 0))


def welle(nr, bits):
    """Nutzbits (B, k) -> Schlitz im Zeitbereich mit Fenster W1 (B, 953), mittlere Leistung 1"""
    x = SL.sende(zellen(nr, bits)).reshape(bits.shape[0], NSYM, SYM)
    aus = np.zeros((bits.shape[0], LEN + 1), dtype=np.complex128)
    y = x.copy()
    y[:, 0, 0] *= 0.5
    y[:, 1:, 0] = 0.5 * x[:, 1:, 0] + 0.5 * x[:, :-1, 4]
    aus[:, :LEN] = y.reshape(bits.shape[0], -1)
    aus[:, LEN] = 0.5 * x[:, -1, 4]
    return aus


def pegel_db(modus, schritt_db, nr):
    return 0.0 if modus == "flach" else schritt_db + SCHW[nr] - SCHW[14]


def plan(meta):
    """je Zyklus (laufende Nummer) -> (Zyklusart, Schrittnummer)"""
    n = meta["zyklen"] * len(meta["schritte_db"])
    return [(l % 3, l // meta["zyklen"]) for l in range(n)]


def erzeuge(modus, zyklen, schritte_db):
    meta = dict(modus=modus, zyklen=zyklen, schritte_db=list(schritte_db))
    pl = plan(meta)
    daten = {(t, j): welle(TYPEN[t][j - 1], nutz(t, j)[None, :])[0] for t in TYPEN for j in range(1, 8)}
    mb = np.array([marke_bits(t, s, l, 0 if modus == "flach" else 1) for l, (t, s) in enumerate(pl)])
    mw = welle(0, mb)
    x = np.zeros(len(pl) * ZYK + 64, dtype=np.complex128)
    for l, (t, s) in enumerate(pl):
        a = l * ZYK
        x[a + OFFS[0] : a + OFFS[0] + LEN + 1] += mw[l]
        for j in range(1, 8):
            g = 10 ** (pegel_db(modus, schritte_db[s], TYPEN[t][j - 1]) / 20)
            x[a + OFFS[j] : a + OFFS[j] + LEN + 1] += g * daten[(t, j)]
    _, h, _, _ = filter_aus("G33", SL.traeger)
    ges = float(os.environ.get("FUNK_PEGEL_DB", "0"))
    assert ges <= 0.0, "Gesamtpegel nur absenken"
    meta["gesamt_db"] = ges
    x = np.convolve(x, h, mode="same") * NENN * 10 ** (ges / 20)
    return x, meta


def schreibe(pfad, x, meta):
    iq = np.stack([np.round(x.real), np.round(x.imag)], axis=1)
    meta["begrenzt"] = int((np.abs(iq) > 32767).sum())
    iq = np.clip(iq, -32767, 32767).astype(np.int64)
    meta["spitze"] = int(np.abs(iq).max())
    meta["effektiv_marke"] = float(np.sqrt(np.mean(np.abs(x[OFFS[0] : OFFS[0] + LEN]) ** 2)))
    np.savetxt(pfad, iq, fmt="%d %d")
    json.dump(meta, open(os.path.splitext(pfad)[0] + ".json", "w"))
    return meta


# ------------------------------------------------------------------ Auswertung
def lade(pfad):
    f = gzip.open(pfad, "rt") if pfad.endswith(".gz") else open(pfad)
    d = np.loadtxt(f, comments="#", dtype=np.float64)
    n = len(d) // ZYK
    return (d[: n * ZYK, 0] + 1j * d[: n * ZYK, 1]).reshape(n, ZYK)


_REFH = None


def zykluslage(x):
    """x (ZYK,) -> (Index des Zyklusanfangs in der Aufnahme, Guete 0..8): Korrelation mit den beiden gleichen Haelften
    des Referenzsymbols (je Haelfte fuer sich, damit eine Frequenzablage nicht stoert), normiert, ueber die 8 Schlitz-
    lagen summiert."""
    global _REFH
    if _REFH is None:
        r = SL.sende(np.zeros((1, SL.zellen), dtype=np.complex128))[0]
        _REFH = r[4:36].copy()
    h = _REFH
    X = np.fft.fft(x)
    c = np.fft.ifft(X * np.conj(np.fft.fft(h, ZYK)))                    # c[d] = sum x[d+n] conj(h[n])
    e = np.fft.ifft(np.fft.fft(np.abs(x) ** 2) * np.conj(np.fft.fft(np.ones(64), ZYK))).real   # Energie x[d..d+63]
    m = (np.abs(c) ** 2 + np.abs(np.roll(c, -32)) ** 2) / np.maximum(e * np.sum(np.abs(h) ** 2), 1e-9)
    m = np.roll(m, -4)                                                  # m[d]: Schlitz beginnt bei d (Schutzzeit 4)
    s = np.zeros(ZYK)
    for o in OFFS:
        s += np.roll(m, -int(o))
    p = int(np.argmax(s))
    return p, float(s[p])


def schneide(x, p, j):
    """Schlitz j des Zyklus, der in der Aufnahme bei p beginnt -> (Empfangspuffer (LEN + 2 RAND,), ganz, davor)
    ganz: der Schlitz liegt zusammenhaengend in der Aufnahme; davor: er gehoert zum vorigen Zyklus (liegt vor p)"""
    a = (p + int(OFFS[j])) % ZYK
    ganz = a + LEN <= ZYK
    idx = (a - RAND + np.arange(LEN + 2 * RAND)) % ZYK
    return x[idx], ganz, a < p


def luecke(x, p):
    """Rauschleistung je Abtastwert aus den Sendepausen des Zyklus bei p: nur die langen Pausen, mit Abstand zu den
    Auslaeufern der Filter (G33 16, Ratenwandler 2 x 8 Abtastwerte)"""
    v = []
    for j, n in ((1, 11), (2, 19), (4, 19), (5, 11), (6, 23)):
        a = (p + int(OFFS[j]) + LEN + 33) % ZYK
        if a + n <= ZYK:
            v.append(np.abs(x[a : a + n]) ** 2)
    return float(np.mean(np.concatenate(v))) if v else np.nan


def empfange(nr, r):
    """r (B, LEN + 2 RAND) -> Nutzbits (B, k), Durchlaeufe, Merker, entzerrte Zellen, Messwerte"""
    kd, q = kode(nr)
    ent, n0z, tau, cfo, n0 = SL.empfange(r, phase_glatt=PHASE_GLATT)
    llr = q.demoduliere(ent, 1.0) / np.repeat(n0z, kd.qm, axis=1).astype(np.float32)
    par = lf.FEST
    qv = kd.quantisiere(kd.entschachtle(llr), par)
    puf = kd.neuer_puffer(r.shape[0], par)
    kd.addiere(puf, qv, 0, par)
    bits, its, merker, _ = kd.dekodiere(kd.start(puf, par), kd.maske([0]), par)
    snr = 10 * np.log10(np.mean(1.0 / n0z, axis=1))
    return bits, its, merker, ent, dict(snr=snr, tau=tau, cfo=cfo, n0=n0)


def werte(meta, auf, ziel, aus=print):
    pl = plan(meta)
    modus, sdb = meta["modus"], meta["schritte_db"]
    auf = auf - auf.mean(axis=1, keepdims=True)
    # 1. Zykluslage und Marke
    lagen = [zykluslage(x) for x in auf]
    mr, mi = [], []
    for i, (p, g) in enumerate(lagen):
        r, ganz, _ = schneide(auf[i], p, 0)
        if ganz and g > 1.5:
            mr.append(r)
            mi.append(i)
    if not mr:
        aus("keine Aufnahme mit Marke (Guete der Zykluslage: %s)" % np.round([g for _, g in lagen][:20], 2))
        return None
    bits, _, _, _, mw = empfange(0, np.array(mr))
    marken = {}
    for n, i in enumerate(mi):
        m = marke_lies(bits[n])
        if m is not None and m[2] < len(pl) and pl[m[2]] == (m[0], m[1]):
            marken[i] = (m[2], mw["snr"][n], mw["n0"][n], mw["cfo"][n])
    aus("Aufnahmen %d, mit ganzer Marke %d, Marke gelesen %d" % (len(auf), len(mi), len(marken)))
    if not marken:
        return None
    snr_m = float(np.median([v[1] for v in marken.values()]))
    n0_m = float(np.median([v[2] for v in marken.values()]))
    # Rauschleistung gilt als fest (feste Empfangsverstaerkung): Es/N0 der Marke je Aufnahme aus ihrer Signalleistung
    # gegen den Median der Rauschleistung (die Einzelschaetzung der Rauschleistung streut um rund 0,9 dB)
    marken = {i: (v[0], v[1] + 10 * np.log10(v[2] / n0_m), v[2], v[3]) for i, v in marken.items()}
    aus("Marke: Es/N0 Median %.1f dB (10 %%/90 %%: %.1f/%.1f), Ablage Median %.0f Hz, Rauschleistung je Zelle %.3g" % (
        snr_m, np.percentile([v[1] for v in marken.values()], 10), np.percentile([v[1] for v in marken.values()], 90),
        np.median([v[3] for v in marken.values()]), n0_m))
    aus("Marke nach Bezug auf den Median der Rauschleistung: 10 %%/90 %% %.1f/%.1f dB" % (
        np.percentile([v[1] for v in marken.values()], 10), np.percentile([v[1] for v in marken.values()], 90)))
    sig2 = float(np.nanmedian([luecke(auf[i], lagen[i][0]) for i in marken]))
    pm = [np.mean(np.abs(schneide(auf[i], lagen[i][0], 0)[0][RAND : RAND + LEN]) ** 2) for i in marken]
    aus("Rauschen in den Sendepausen: %.3g je Abtastwert; Marke dagegen: Es/N0 Median %.1f dB (10 %%/90 %%: %.1f/%.1f) -> die" % (
        sig2, 10 * np.log10(np.median(pm) / sig2 * 64 / 44), 10 * np.log10(np.percentile(pm, 10) / sig2 * 64 / 44),
        10 * np.log10(np.percentile(pm, 90) / sig2 * 64 / 44)))
    aus("Differenz zum Wert oben ist Stoerung, die mit dem Signal waechst (kein Rauschen).")
    # 2. Datenschlitze sammeln, nach Stufe gebuendelt
    sammel = {}
    for i, (lfd, snr_i, _, _) in marken.items():
        p = lagen[i][0]
        for j in range(1, 8):
            r, ganz, davor = schneide(auf[i], p, j)
            l = lfd - 1 if davor else lfd
            if not ganz or l < 0:
                continue
            t, s = pl[l]
            nr = TYPEN[t][j - 1]
            sammel.setdefault(nr, []).append((r, t, j, s, i, snr_i))
    zeilen = []
    for nr in sorted(sammel):
        kd, q = kode(nr)
        r = np.array([e[0] for e in sammel[nr]])
        bits, its, merker, ent, mw = empfange(nr, r)
        for n, (_, t, j, s, i, snr_i) in enumerate(sammel[nr]):
            soll = nutz(t, j)
            fehler = int((bits[n] != soll).sum())
            tx = zellen(nr, soll[None, :])[0]
            evm = 10 * np.log10(np.mean(np.abs(ent[n] - tx) ** 2) / np.mean(np.abs(tx) ** 2))
            ps = float(np.mean(np.abs(r[n, RAND : RAND + LEN]) ** 2))
            zeilen.append((nr, s, i, t, j, fehler, int(its[n]), int(merker[n]), snr_i + pegel_db(modus, sdb[s], nr),
                           float(mw["snr"][n]), float(evm), float(mw["cfo"][n]), float(mw["tau"][n]),
                           10 * np.log10(max(ps - sig2, 1e-3 * sig2) / sig2 * 64 / 44)))
    z = np.array(zeilen)
    with open(ziel + ".tsv", "w") as f:
        f.write("stufe\tschritt\taufnahme\tart\tschlitz\tbitfehler\tdurchlaeufe\tmerker\tesn0_plan_db\tesn0_mess_db\tevm_db\tablage_hz\tzeitlage\tesn0_rausch_db\n")
        for v in zeilen:
            f.write("%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.2f\t%.2f\t%.2f\t%.1f\t%.2f\t%.2f\n" % v)
    # 3. Tabelle je Stufe und Schritt
    aus("")
    aus("Stufe         Schritt  Es/N0 Rausch  Schaetzer | Schlitze  Blockfehler   Rate  | Durchlaeufe  EVM     Zeitlage")
    for nr in sorted(sammel):
        for s in range(len(sdb)):
            w = z[(z[:, 0] == nr) & (z[:, 1] == s)]
            if len(w) == 0:
                continue
            aus("%2d %-11s %3d    %6.1f dB   %6.1f dB | %6d    %6d     %6.3f | %6.1f    %6.1f dB  %+5.2f" % (
                nr, stufen.STUFEN[nr][2], s, np.median(w[:, 13]), np.median(w[:, 9]), len(w), (w[:, 5] > 0).sum(),
                (w[:, 5] > 0).mean(), w[:, 6].mean(), 10 * np.log10(np.mean(10 ** (w[:, 10] / 10))), np.median(w[:, 12])))
    if modus != "flach":
        tabelle(z, aus)
    return z


def tabelle(z, aus=print):
    """Blockfehlerrate je Stufe ueber dem je Schlitz gemessenen Es/N0 (Signalleistung des Schlitzes gegen das Rauschen
    der Sendepausen), in 1-dB-Klassen; Schwellen daraus gegen die Simulation (leiter.txt, eine Sendung, Phasengerade)"""
    aus("")
    aus("Blockfehler / Schlitze je 1-dB-Klasse des gemessenen Es/N0 (Klassenmitte in dB)")
    erg = []
    for nr in sorted(set(z[:, 0].astype(int))):
        w = z[z[:, 0] == nr]
        kl = np.floor(w[:, 13] + 0.5)
        pkt, txt = [], []
        for k in sorted(set(kl)):
            v = w[kl == k]
            if len(v) >= 8:
                pkt.append(("x", nr, float(k), len(v), int((v[:, 5] > 0).sum()), 0.0))
            if SCHW[nr] - 4.5 <= k <= SCHW[nr] + 6.5:
                txt.append("%+3.0f:%d/%d" % (k, (v[:, 5] > 0).sum(), len(v)))
        aus("%2d %-11s %s" % (nr, stufen.STUFEN[nr][2], "  ".join(txt)))
        erg.append((nr, schwelle(pkt, 1e-1), schwelle(pkt, 1e-2), len(w), float(10 * np.log10(np.mean(10 ** (w[w[:, 5] == 0][:, 10] / 10)))) if (w[:, 5] == 0).any() else np.nan))
    aus("")
    aus("Stufe         Schlitze | Es/N0 bei 10 % Blockfehlern: Funk  Simulation  Mehrbedarf | bei 1 %: Funk  Simulation  Mehrbedarf | EVM der fehlerfreien Schlitze")
    for nr, s10, s1, n, evm in erg:
        aus("%2d %-11s %6d   |   %6.2f dB   %6.2f dB   %+5.2f dB                     | %6.2f dB  %6.2f dB  %+5.2f dB       | %6.1f dB" % (
            nr, stufen.STUFEN[nr][2], n, s10, SCHW10[nr], s10 - SCHW10[nr], s1, SCHW[nr], s1 - SCHW[nr], evm))


def probe():
    """Strom erzeugen, Kanal nachbilden (Rauschen, Ablage, Pegel, Gleichanteil, beliebiger Aufnahmebeginn), auswerten"""
    rng = np.random.default_rng(3)
    d = (OFFS[:, None] - OFFS[None, :]) % ZYK
    v, n = np.unique(d[d != 0], return_counts=True)
    print("Schlitzlagen: groesste Zahl gleicher Abstaende bei falscher Zykluslage: %d (richtig: 8)" % n.max())
    for modus, sdb, snr_marke in (("flach", [0.0], 30.0), ("leiter", [2.0, 0.0, -2.0], 26.0)):
        x, meta = erzeuge(modus, 6, sdb)
        x = np.round(np.clip(x.real, -32767, 32767)) + 1j * np.round(np.clip(x.imag, -32767, 32767))
        auf = []
        for n in range(len(x) // ZYK * 2 - 3):
            a = int(rng.integers(0, len(x) - ZYK - 64))
            y = x[a : a + ZYK] * 0.4 * np.exp(2j * np.pi * (rng.random() + 230.0 / 256000 * np.arange(ZYK)))
            sig = 0.4 * NENN * 10 ** (-snr_marke / 20) * np.sqrt(64 / 44)
            y = y + sig / np.sqrt(2) * (rng.standard_normal(ZYK) + 1j * rng.standard_normal(ZYK)) + (30 - 20j)
            auf.append(np.round(y.real) + 1j * np.round(y.imag))
        print("=== Probe %s, Marke bei %.0f dB ===" % (modus, snr_marke))
        z = werte(meta, np.array(auf), os.path.join(os.environ.get("TMPDIR", "/tmp"), "funkversuch_probe"))
        if z is None:
            return 1
    return 0


def main():
    if sys.argv[1] == "probe":
        sys.exit(probe())
    if sys.argv[1] == "erzeuge":
        pfad, modus, zyklen = sys.argv[2], sys.argv[3], int(sys.argv[4])
        sdb = [float(v) for v in sys.argv[5:]] or [0.0]
        x, meta = erzeuge(modus, zyklen, sdb)
        meta = schreibe(pfad, x, meta)
        print("Strom %s: %d Abtastwerte (%.1f s), Spitze %d, begrenzt %d, Effektivwert Marke %.0f" % (
            pfad, len(x), len(x) / 256000.0, meta["spitze"], meta["begrenzt"], meta["effektiv_marke"]))
    elif sys.argv[1] == "tabelle":
        z = np.concatenate([np.loadtxt(p, skiprows=1, ndmin=2) for p in sys.argv[3:]])
        with open(sys.argv[2], "w") as txt:
            def aus(s=""):
                print(s)
                txt.write(s + "\n")
            aus("Funkversuch Stufenleiter, %d Schlitze aus %d Laeufen (Ausgleich im Schlitz: %s)" % (
                len(z), len(sys.argv) - 3, "komplexe Gerade" if PHASE_GLATT == -1 else PHASE_GLATT))
            tabelle(z, aus)
    elif sys.argv[1] == "werte":
        meta = json.load(open(sys.argv[2]))
        ziel = sys.argv[4]
        with open(ziel + ".txt", "w") as txt:
            def aus(s=""):
                print(s)
                txt.write(s + "\n")
            aus("Funkversuch %s, Aufnahmen %s" % (sys.argv[2], sys.argv[3]))
            werte(meta, lade(sys.argv[3]), ziel, aus)


if __name__ == "__main__":
    main()
