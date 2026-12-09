#!/usr/bin/env python3
"""ldpc_vektoren.py – Prüfvektoren und Tabellen für die RTL-Prüfstände des LDPC-Wegs von HNAP-NG.

Quelle aller Erwartungswerte ist das bitgenaue Modell ldpc_fest.py mit dem festgelegten Satz ldpc_fest.FEST
(W_K = 6, W_L = 9, W_R = 6, Normierung ⌊3x/4⌋, max_it = 20, NCB_MAX = 8192). Deterministisch über --start.

Aufruf:
  python3 ldpc_vektoren.py ORDNER [--start N] [--stufen 0,2,4,7,10,12,14] [--ohne-app] [--nur-tabellen]
      ORDNER        wird angelegt; vorhandene Dateien gleichen Namens werden überschrieben
      --start N     Startwert aller Zufallszahlen (Vorgabe 1)
      --stufen L    Stufen der Decoder-Fälle (Vorgabe 0,2,4,7,10,12,14; Kodierer-Fälle immer alle 15 Stufen × rv 0–3)
      --ohne-app    keine Abzüge des Softwertspeichers (sXX_app.hex) – spart den größten Teil des Platzes
      --nur-tabellen  nur tab/ und param.hex

Python-Schnittstelle (für eigene Erzeuger der nächsten Agenten, dieselbe Quelle für Kodierer und Decoder):
  stufen_tabelle()                 → Liste je Stufe (dict, Felder wie tab/stufen.hex)       (= ldpc_fest.stufen_tabelle)
  kantenliste(bg, zc)              → je Zeile [(Basisspalte, Verschiebung mod Zc), …]       (= ldpc_fest.kantenliste)
  rom_kanten()                     → (paare, zeilenstart, woerter) wie tab/paare.hex, zeilen.hex, kanten.hex
  kodierer_fall(nr, rv, nutzbytes) → dict e_bits (Strom e), f_bits (Sendereihenfolge)
  dekoder_fall(nr, datensaetze, sendungen, protokoll=True) → Liste je Sendung mit allen Erwartungswerten
  schreibe_tabellen(ordner), schreibe_kodierer(ordner, start), schreibe_dekoder(ordner, start, stufen, app)

------------------------------------------------------------------------------------------------ Dateiformat
Alle .hex-Dateien: eine Hexzahl je Zeile, ohne Präfix, Großbuchstaben, feste Stellenzahl je Datei (für $readmemh).
Vorzeichenbehaftete Werte im Zweierkomplement der angegebenen Breite:
  Softwert q   W_K = 6 bit → 2 Stellen (−31 = 21, +31 = 1F)
  Puffer/L     W_L = 9 bit → 3 Stellen (−255 = 101, +255 = 0FF)
Bits als 1 Stelle (0/1); Bytes als 2 Stellen; Kopf- und Tabellenwörter als 8 Stellen (32 bit, ohne Vorzeichen).
Nutzbytes: Bit 7 des Bytes j ist Nutzbit 8·j (das erste Bit des Decoders/Kodierers), Bit 0 ist Nutzbit 8·j + 7.

param.hex (8 Stellen je Zeile): W_K, W_L, W_R, Normierung (0 = ⌊3x/4⌋), max_it, NCB_MAX, S·256 für QPSK, 16QAM,
  64QAM, 256QAM (gerundet; nur zur Information, die Hardware bekommt q).

tab/stufen.hex: je Stufe 24 Wörter (Stufe nr ab Zeile 24·nr):
   0 nr      1 Qm      2 k (Nutzbits samt Prüfsumme)   3 k/8      4 E        5 BG       6 Zc       7 iLS
   8 Kbf     9 K = Kbf·Zc   10 Füllbits K − k        11 Nmutter (66·Zc bzw. 50·Zc)       12 Ncb = min(Nmutter, NCB_MAX)
  13 k0(rv0) 14 k0(rv1) 15 k0(rv2) 16 k0(rv3)     17 Ringlänge Ncb − Füllbits        18 M (Zeilen des Basisgraphen)
  19 Zeilen bei rv0 allein  20 Index des Paares (BG, Zc) in tab/paare.hex  21 Kanten bei rv0 allein  22 Nsp  23 0
tab/paare.hex: je Paar (BG, Zc) 8 Wörter: BG, Zc, iLS, M, Nsp, Kbf, erste Zeile des Paares in tab/zeilen.hex, 0
tab/zeilen.hex: je Paar M + 1 Wörter: Adresse (Zeile in tab/kanten.hex) der ersten Kante der Zeile r, r = 0 … M;
  das letzte Wort ist das Ende der letzten Zeile (Kanten der Zeile r: zeilen[r] … zeilen[r+1] − 1)
tab/kanten.hex: 16 bit je Kante, 4 Stellen: Basisspalte << 9 | (Verschiebung mod Zc); je Zeile aufsteigend nach Spalte
  (= Kantenreihenfolge des Decoders, ldpc_fest Kopf (6)); alle M Zeilen je Paar.

Kodierer-Fälle kod_NNN/ (alle 15 Stufen × rv 0, 1, 2, 3; NNN = 4·Stufe + rv):
  info.hex   8 Stellen: Stufe, rv, k/8, E, Ncb, k0(rv)
  nutz.hex   k/8 Zeilen, Bytes
  e.hex      E Zeilen, Bits im ratenangepassten Strom e[0 … E−1] (vor dem Bitverschachteler)
  f.hex      E Zeilen, Bits in Sendereihenfolge f[0 … E−1], f[i + j·Qm] = e[i·E/Qm + j] (TS 38.212 §5.4.2.2)

Decoder-Fälle dek_NNN/:
  info.hex   8 Stellen: Stufe, Zahl der Datensätze D, Zahl der Sendungen S, dann je Sendung 4 Wörter:
             rv, neu („neue Daten": Pufferplatz vorher leeren), Pufferplatz, Datensatz (0 … D−1)
  nutzD.hex  k/8 Zeilen: Nutzbytes des Datensatzes D (was gesendet wurde)
  je Sendung s (zweistellig, s00, s01, …):
  sSS_soft.hex    E Zeilen, q (W_K bit) in Reihenfolge e – Eingang des Empfangswegs
  sSS_puffer.hex  Ncb Zeilen, Pufferinhalt (W_L bit) des Platzes nach dem Addieren dieser Sendung, d = 0 … Ncb−1
  sSS_maske.hex   1 Zeile, Zeilenmaske nach dieser Sendung, ⌈M/4⌉ Stellen, Bit r = Zeile r (Bit 0 = Zeile 0)
  sSS_app.hex     (Durchläufe + 1) · n_app Zeilen (W_L bit): Softwertspeicher vor Durchlauf 1, dann nach jedem
                  Durchlauf; je Abzug n_app = (Kbf + r_max + 1)·Zc Werte in der Reihenfolge Kodebit n = c·Zc + i
                  (r_max = höchste Zeile der Maske); fehlt bei --ohne-app
  sSS_aus.hex     k/8 Zeilen, ausgegebene Nutzbytes (Hartentscheidung nach dem letzten Durchlauf, auch wenn falsch)
  sSS_erg.hex     8 Stellen: Durchläufe, Merker (1 = Abbruch im Lauf, Syndrom erfüllt), n_app,
                  Nutzbytes richtig (1/0, nur Auskunft; die Hardware kennt das erst über die CRC)
  Nach jeder Sendung wird dekodiert (wie im Gerät: Sendung → Addieren → Dekodieren → CRC).
faelle.txt: eine Zeile je Fall (Klartext): Art, Stufe, Es/N0, Sendungen, Ergebnis – zum Auswählen im Prüfstand.

Fallarten der Decoder-Fälle je Stufe (gesucht nahe der Schwelle im Rauschkanal, Kette wie ldpc_fest_messung.py):
  schnell  rv0, richtig mit wenigen Durchläufen     spaet    rv0, richtig mit vielen Durchläufen
  nicht    rv0, nicht dekodiert (Merker 0)           ir2/ir3/ir4  rv 0, 2, 3, 1: erst nach der 2./3./4. Sendung richtig
  ir_nie   rv 0, 2, 3, 1, auch nach der 4. falsch    zwei     zwei Blöcke auf Plätzen 3 und 5 verschränkt (A0 B0 A2 B2)
  neu      Platz 1: Block A rv0 (falsch), dann Block B rv0 mit „neue Daten" auf demselben Platz (Puffer geleert)
"""
import os
import sys

import numpy as np

import ldpc_fest as lf
import stufen
from qam import QAM

FEST = lf.FEST
RV_FOLGE = (0, 2, 3, 1)
# Startpunkte der Suche: Es/N0 bei 1 % aus ergebnis/leiter.txt:4-18 (geschätzter Kanal) minus 1 dB; die Suche passt an
LEITER_1PROZENT = [-0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43]


def stufen_tabelle():
    return lf.stufen_tabelle()


def kantenliste(bg, zc):
    return lf.kantenliste(bg, zc)


def rom_kanten():
    """(paare [(bg, zc, ils, M, nsp, kbf, zeilen_basis)], zeilenstart [je Paar M+1 Adressen], woerter [16 bit])"""
    paare, zeilen, woerter = [], [], []
    for bg, zc in lf.paare():
        kl = lf.kantenliste(bg, zc)
        M, nsp, kbf = lf.BG_DIM[bg]
        paare.append((bg, zc, lf._ils(zc), M, nsp, kbf, len(zeilen)))
        for r in range(M):
            zeilen.append(len(woerter))
            for c, s in kl[r]:
                assert c < 128 and s < 512
                woerter.append((c << 9) | s)
        zeilen.append(len(woerter))
    return paare, zeilen, woerter


# ---------------------------------------------------------------------------------------------------- Ausgabe
def _hex(werte, breite_bit, stellen):
    m = (1 << breite_bit) - 1
    return "".join(("%0*X\n" % (stellen, int(v) & m)) for v in werte)


def _schreibe(pfad, werte, breite_bit, stellen):
    with open(pfad, "w") as f:
        f.write(_hex(werte, breite_bit, stellen))


def _w32(pfad, werte):
    _schreibe(pfad, werte, 32, 8)


def schreibe_tabellen(ordner):
    t = os.path.join(ordner, "tab")
    os.makedirs(t, exist_ok=True)
    paare, zeilen, woerter = rom_kanten()
    pidx = {(p[0], p[1]): i for i, p in enumerate(paare)}
    st = []
    for s in stufen_tabelle():
        w = [s["nr"], s["qm"], s["k"], s["k_bytes"], s["e"], s["bg"], s["zc"], s["ils"], s["kbf"], s["K"], s["fuell"],
             s["n_mutter"], s["ncb"]] + s["k0"] + [s["ring"], s["M"], s["zeilen_rv0"], pidx[(s["bg"], s["zc"])],
                                                  s["kanten_rv0"], s["nsp"], 0]
        assert len(w) == 24
        st += w
    _w32(os.path.join(t, "stufen.hex"), st)
    _w32(os.path.join(t, "paare.hex"), [x for p in paare for x in list(p) + [0]])
    _w32(os.path.join(t, "zeilen.hex"), zeilen)
    _schreibe(os.path.join(t, "kanten.hex"), woerter, 16, 4)
    F = FEST
    _w32(os.path.join(ordner, "param.hex"), [F.wk, F.wl, F.wr, 0, F.max_it, lf.NCB_MAX] +
         [int(round(F.skala6[q] * 256)) for q in (2, 4, 6, 8)])
    return len(paare), len(woerter)


# ---------------------------------------------------------------------------------------------------- Kodierer
def kodierer_fall(nr, rv, nutzbytes):
    kd = lf.Kode(nr)
    bits = lf.bytes_zu_bits(np.asarray(nutzbytes, dtype=np.uint8)[None, :], kd.k)
    cw = kd.kodiere(bits)
    return {"kode": kd, "e_bits": kd.sende_e(cw, rv)[0], "f_bits": kd.sende_f(cw, rv)[0]}


def schreibe_kodierer(ordner, start):
    n = 0
    for nr in range(len(stufen.STUFEN)):
        kd = lf.Kode(nr)
        for rv in range(4):
            rng = np.random.default_rng([start, 1, nr, rv])
            nb = rng.integers(0, 256, kd.k // 8, dtype=np.uint8)
            f = kodierer_fall(nr, rv, nb)
            d = os.path.join(ordner, "kod_%03d" % (4 * nr + rv))
            os.makedirs(d, exist_ok=True)
            _w32(os.path.join(d, "info.hex"), [nr, rv, kd.k // 8, kd.e, kd.ncb, kd.k0[rv]])
            _schreibe(os.path.join(d, "nutz.hex"), nb, 8, 2)
            _schreibe(os.path.join(d, "e.hex"), f["e_bits"], 1, 1)
            _schreibe(os.path.join(d, "f.hex"), f["f_bits"], 1, 1)
            n += 1
    return n


# ---------------------------------------------------------------------------------------------------- Decoder
def _kanal(kd, cw, rv, es, rng):
    """Sendung rv des Kodeworts (B, n) durch den Rauschkanal → q (B, E) in Reihenfolge e"""
    q = QAM(kd.qm)
    n0 = 10 ** (-es / 10)
    y = q.moduliere(kd.sende_f(cw, rv))
    y = y + np.sqrt(n0 / 2) * (rng.standard_normal(y.shape) + 1j * rng.standard_normal(y.shape))
    return kd.quantisiere(kd.entschachtle(q.demoduliere(y, n0)), FEST)


def dekoder_fall(nr, datensaetze, sendungen, protokoll=True):
    """datensaetze: Liste von Nutzbit-Vektoren (k,); sendungen: Liste von dicts {rv, neu, platz, datensatz, q (E,)}.
    Rückgabe: je Sendung dict mit puffer (Ncb,), maske (M,) bool, app (Liste von (n_app,)), aus (k,), its, merker, richtig"""
    kd = lf.Kode(nr)
    plaetze = {}
    aus = []
    for s in sendungen:
        z = plaetze.setdefault(s["platz"], lf.Zustand(kd, FEST))
        maske = z.sendung(s["q"], s["rv"], s["neu"])
        dec, its, mk, zus = z.dekodiere(protokoll=protokoll)
        aus.append({"puffer": z.puffer.copy(), "maske": maske.copy(), "app": [a[0] for a in zus["app"]] if protokoll else None,
                    "aus": dec[0], "its": int(its[0]), "merker": bool(mk[0]),
                    "richtig": bool((dec[0] == datensaetze[s["datensatz"]]).all()), "n_app": kd.n_app(maske)})
    return aus


def _suche_rv0(nr, start):
    """Es/N0 und Stapel mit schnell/spät/nicht dekodierten Blöcken bei rv0 (deterministisch)"""
    kd = lf.Kode(nr)
    es = LEITER_1PROZENT[nr] - 1.0
    for versuch in range(60):
        rng = np.random.default_rng([start, 2, nr, versuch])
        B = 64
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        q = _kanal(kd, cw, 0, es, rng)
        puf = kd.neuer_puffer(B, FEST)
        kd.addiere(puf, q, 0, FEST)
        dec, its, mk, _ = kd.dekodiere(kd.start(puf, FEST), kd.maske([0]), FEST)
        gut = (dec == bits).all(axis=1) & mk
        schlecht = ~mk & ~(dec == bits).all(axis=1)
        if gut.sum() >= 2 and schlecht.any():
            ig = np.nonzero(gut)[0]
            return {"es": es, "bits": bits, "q": q, "schnell": int(ig[np.argmin(its[ig])]),
                    "spaet": int(ig[np.argmax(its[ig])]), "nicht": int(np.nonzero(schlecht)[0][0])}
        es += -0.25 if not schlecht.any() else 0.25
    raise RuntimeError("Stufe %d: keine passenden Blöcke gefunden" % nr)


def _suche_ir(nr, start, es0):
    """Blöcke, die bei rv 0, 2, 3, 1 erst nach der 2./3./4. Sendung oder nie richtig dekodiert werden"""
    kd = lf.Kode(nr)
    ziel = {2: None, 3: None, 4: None, 0: None}
    es = es0 - 0.5
    for versuch in range(80):
        rng = np.random.default_rng([start, 3, nr, versuch])
        B = 32
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        qs = [_kanal(kd, cw, rv, es, rng) for rv in RV_FOLGE]
        puf = kd.neuer_puffer(B, FEST)
        erst = np.zeros(B, dtype=int)
        for n, rv in enumerate(RV_FOLGE):
            kd.addiere(puf, qs[n], rv, FEST)
            dec, its, mk, _ = kd.dekodiere(kd.start(puf, FEST), kd.maske(RV_FOLGE[: n + 1]), FEST)
            ok = (dec == bits).all(axis=1) & mk
            erst[(erst == 0) & ok] = n + 1
        for n in (2, 3, 4, 0):
            if ziel[n] is None and (erst == n).any():
                b = int(np.nonzero(erst == n)[0][0])
                ziel[n] = (es, bits[b], [x[b] for x in qs])
        if all(v is not None for v in ziel.values()):
            return ziel
        es -= 0.5                                       # tiefer: spätere Erfolge bzw. „nie"
    return ziel


def _faelle_stufe(nr, start):
    """Liste von Fällen (art, es, datensaetze, sendungen)"""
    f = []
    r = _suche_rv0(nr, start)
    for art in ("schnell", "spaet", "nicht"):
        b = r[art]
        f.append((art, r["es"], [r["bits"][b]], [dict(rv=0, neu=1, platz=0, datensatz=0, q=r["q"][b])]))
    ir = _suche_ir(nr, start, r["es"])
    for n, art in ((2, "ir2"), (3, "ir3"), (4, "ir4"), (0, "ir_nie")):
        if ir[n] is None:
            continue
        es, bits, qs = ir[n]
        anz = n if n else 4
        sd = [dict(rv=RV_FOLGE[i], neu=int(i == 0), platz=2, datensatz=0, q=qs[i]) for i in range(anz)]
        f.append((art, es, [bits], sd))
    if ir[2] is not None:
        # zwei Blöcke verschränkt auf zwei Plätzen: A rv0, B rv0, A rv2, B rv2 (A = ir2-Block, B = rv0 „nicht")
        es, bits_a, qs_a = ir[2]
        kd = lf.Kode(nr)
        rng = np.random.default_rng([start, 4, nr])
        bits_b = rng.integers(0, 2, (1, kd.k), dtype=np.uint8)
        cw_b = kd.kodiere(bits_b)
        qb = [_kanal(kd, cw_b, rv, es, rng)[0] for rv in (0, 2)]
        sd = [dict(rv=0, neu=1, platz=3, datensatz=0, q=qs_a[0]), dict(rv=0, neu=1, platz=5, datensatz=1, q=qb[0]),
              dict(rv=2, neu=0, platz=3, datensatz=0, q=qs_a[1]), dict(rv=2, neu=0, platz=5, datensatz=1, q=qb[1])]
        f.append(("zwei", es, [bits_a, bits_b[0]], sd))
    b_n, b_s = r["nicht"], r["schnell"]
    sd = [dict(rv=0, neu=1, platz=1, datensatz=0, q=r["q"][b_n]), dict(rv=0, neu=1, platz=1, datensatz=1, q=r["q"][b_s])]
    f.append(("neu", r["es"], [r["bits"][b_n], r["bits"][b_s]], sd))
    return f


def schreibe_dekoder(ordner, start, stufen_liste, app=True):
    zeilen = []
    nr_fall = 0
    for nr in stufen_liste:
        kd = lf.Kode(nr)
        for art, es, ds, sd in _faelle_stufe(nr, start):
            erg = dekoder_fall(nr, ds, sd, protokoll=app)
            d = os.path.join(ordner, "dek_%03d" % nr_fall)
            os.makedirs(d, exist_ok=True)
            kopf = [nr, len(ds), len(sd)]
            for s in sd:
                kopf += [s["rv"], int(s["neu"]), s["platz"], s["datensatz"]]
            _w32(os.path.join(d, "info.hex"), kopf)
            for i, bits in enumerate(ds):
                _schreibe(os.path.join(d, "nutz%d.hex" % i), lf.bits_zu_bytes(bits), 8, 2)
            for i, (s, e) in enumerate(zip(sd, erg)):
                p = os.path.join(d, "s%02d_" % i)
                _schreibe(p + "soft.hex", s["q"], FEST.wk, (FEST.wk + 3) // 4)
                _schreibe(p + "puffer.hex", e["puffer"], FEST.wl, (FEST.wl + 3) // 4)
                mz = sum(1 << r for r in range(kd.M) if e["maske"][r])
                with open(p + "maske.hex", "w") as f:
                    f.write("%0*X\n" % ((kd.M + 3) // 4, mz))
                if app:
                    _schreibe(p + "app.hex", np.concatenate(e["app"]), FEST.wl, (FEST.wl + 3) // 4)
                _schreibe(p + "aus.hex", lf.bits_zu_bytes(e["aus"]), 8, 2)
                _w32(p + "erg.hex", [e["its"], int(e["merker"]), e["n_app"], int(e["richtig"])])
            zeilen.append("dek_%03d  %-7s Stufe %2d  Es/N0 %6.2f dB  Sendungen %s  Ergebnis %s"
                          % (nr_fall, art, nr, es,
                             " ".join("rv%d/neu%d/P%d/D%d" % (s["rv"], s["neu"], s["platz"], s["datensatz"]) for s in sd),
                             " ".join("%s(%d,M%d)" % ("ok" if e["richtig"] else "falsch", e["its"], e["merker"]) for e in erg)))
            print(zeilen[-1], flush=True)
            nr_fall += 1
    return zeilen


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        return
    ordner = sys.argv[1]
    start, stl, app, nur_tab = 1, [0, 2, 4, 7, 10, 12, 14], True, False
    a = sys.argv[2:]
    i = 0
    while i < len(a):
        if a[i] == "--start":
            start = int(a[i + 1])
            i += 2
        elif a[i] == "--stufen":
            stl = [int(x) for x in a[i + 1].split(",")]
            i += 2
        elif a[i] == "--ohne-app":
            app = False
            i += 1
        elif a[i] == "--nur-tabellen":
            nur_tab = True
            i += 1
        else:
            raise SystemExit("unbekannte Option %s" % a[i])
    os.makedirs(ordner, exist_ok=True)
    npaar, nkant = schreibe_tabellen(ordner)
    print("Tabellen: 15 Stufen, %d Paare (BG, Zc), %d Kanten" % (npaar, nkant))
    if nur_tab:
        return
    print("Kodierer-Fälle: %d" % schreibe_kodierer(ordner, start))
    z = schreibe_dekoder(ordner, start, stl, app)
    with open(os.path.join(ordner, "faelle.txt"), "w") as f:
        f.write("# ldpc_vektoren.py %s --start %d --stufen %s%s; Satz %r\n"
                % (ordner, start, ",".join(map(str, stl)), " --ohne-app" if not app else "", FEST))
        f.write("# Ergebnis je Sendung: ok/falsch (Durchläufe, Merker)\n")
        f.write("\n".join(z) + "\n")
    print("Decoder-Fälle: %d" % len(z))


if __name__ == "__main__":
    main()
