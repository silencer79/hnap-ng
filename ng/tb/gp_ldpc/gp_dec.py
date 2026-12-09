#!/usr/bin/env python3
"""gp_dec.py – Gegenprüfung des Decoder-RTL ng/rtl/ng_ldpc_dec.v (Eingangsstufe, Wiederholungspuffer, Kern) mit
eigenem Prüfstand tb_gp_dec.v (nur Ports, kein Blick in interne Speicher) und eigenen Fällen.

Stimulus: eigener Startwert, Kodewörter aus dem eigenen Kodierer (gp_enc.Kode, unabhängig vom Autorenmodell),
BI-AWGN-Softwerte (6 bit, auch −32) mit Rauschstärke nach der Kanalkapazität, dazu Grenzfälle:
  ir      Folgen von Redundanzversionen in vielen Reihenfolgen (0,2,3,1 / 0,1,2,3 / 2,0 / 3,1 / 0,0 / 1,3,0 / 3,2,1,0 /
          0,0,2 / 2 / 3), erste Sendung zu schwach
  leicht  rv0 allein, Nutzlast nur Nullen
  maxit   max_it 0, 1, 2, 31 (0 soll wie 1 wirken)
  null    alle Softwerte 0
  satt    rauschfrei voll ausgesteuert (+31 / −32)
  sattw   10 × rv0 mit ±31/−32, dann einmal umgekehrt (Sättigung der Puffersumme)
  rausch  reine Zufallswerte, alle rv (kein Abbruch: ungünstigste Takte), auch mit max_it 31
  neu     auf demselben Platz nach zwei Sendungen „neue Daten“ mit anderer Nutzlast
Auftragslisten: bis zu 4 Fälle verschränkt auf 8 Plätzen, Plätze bevorzugt mit anderer Stufe wiederbenutzt, erste
Sendung mit Wahrscheinlichkeit 1/2 mit neu = 0 auf leerem/fremdem Platz, leere Stufenplätze (job_err), in Liste B
Resets mitten im Auftrag (Phase A, Laden, Dekodieren/Ausgabe), danach beginnen alle Fälle mit neu = 0 oder 1 neu.
Sollwerte: ldpc_fest (Zustand/Kode, festgelegter Satz, max_it je Auftrag) mit der Platzlogik des RTL (leer, andere
Stufe oder neu = 1 → frisch; nach Reset alle leer).
Läufe: voll (Latenz 1, ohne Gegendruck, direkt hintereinander: Takte), gegendruck (Latenz bis 20 > SB_OFFEN,
out_ready ~1/4, lange Pausen, direkt hintereinander, zufällige Anfangswerte), luecken (Liste B mit Resets, Latenz
1…6, Pausen, zufällige Anfangswerte).
Aufruf (in der Slice):  python3 ng/tb/gp_ldpc/gp_dec.py [--nur-faelle]   -> log/gp_dec.txt
"""
import multiprocessing
import os
import sys

import numpy as np

import gp_gemein as G
import gp_enc
import ldpc_fest as lf
import stufen

BUDGET = 398438
H = 8
SEED = 90210
ORDNUNGEN = [[0, 2, 3, 1], [0, 1, 2, 3], [2, 0], [3, 1], [0, 0], [1, 3, 0], [3, 2, 1, 0], [0, 0, 2], [2], [3]]


# ---------------------------------------------------------------------------------------------------- Kanal
_GH = np.polynomial.hermite.hermgauss(80)


def kapazitaet(sigma):
    """BI-AWGN, y = x + σn: C = 1 − E[log2(1 + exp(−2y/σ²))] mit x = +1"""
    t, w = _GH
    y = 1 + sigma * np.sqrt(2) * t
    return 1 - float(np.sum(w * np.logaddexp(0, -2 * y / sigma ** 2)) / np.sqrt(np.pi) / np.log(2))


def sigma_fuer(c):
    lo, hi = 0.05, 8.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if kapazitaet(m) > c:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def kanal(ke, x, rv, sigma, rng):
    b = np.array(ke.ratenanpassung(x, rv), dtype=np.int64)
    y = (1 - 2 * b) + sigma * rng.standard_normal(len(b))
    skala = 6 * sigma ** 2
    return np.clip(np.rint(skala * 2 * y / sigma ** 2), -32, 31).astype(np.int64)


# ---------------------------------------------------------------------------------------------------- Fälle
def faelle(T, rng):
    out = []
    for nr in range(15):
        ke = gp_enc.Kode(T, nr)
        rc = ke.k / ke.e

        def daten(null=False):
            b = np.zeros(ke.k, np.uint8) if null else rng.integers(0, 2, ke.k, dtype=np.uint8)
            return b, ke.kodiere(b)

        def fall(art, sendungen, b):
            out.append({"art": art, "nr": nr, "s": sendungen, "bits": b})

        for o in (ORDNUNGEN[nr % len(ORDNUNGEN)], ORDNUNGEN[(nr + 3) % len(ORDNUNGEN)],
                  ORDNUNGEN[(nr + 7) % len(ORDNUNGEN)]):
            b, x = daten()
            sg = sigma_fuer(min(0.97, 0.8 * rc))
            fall("ir", [dict(rv=rv, neu=int(i == 0), mi=20, q=kanal(ke, x, rv, sg, rng)) for i, rv in enumerate(o)], b)
        b, x = daten(null=True)
        fall("leicht", [dict(rv=0, neu=1, mi=20, q=kanal(ke, x, 0, sigma_fuer(min(0.99, 1.5 * rc)), rng))], b)
        b, x = daten()
        mi = (0, 1, 2, 31)[nr % 4]
        fall("maxit%d" % mi, [dict(rv=0, neu=1, mi=mi, q=kanal(ke, x, 0, sigma_fuer(min(0.97, 1.05 * rc)), rng))], b)
        b, x = daten()
        mi = (1, 31, 0, 2)[nr % 4]
        fall("maxit%d" % mi, [dict(rv=0, neu=1, mi=mi, q=kanal(ke, x, 0, sigma_fuer(min(0.97, 0.9 * rc)), rng)),
                              dict(rv=2, neu=0, mi=mi, q=kanal(ke, x, 2, sigma_fuer(min(0.97, 0.9 * rc)), rng))], b)
        if nr % 3 == 0:
            fall("null", [dict(rv=0, neu=1, mi=20, q=np.zeros(ke.e, np.int64)),
                          dict(rv=1, neu=0, mi=20, q=np.zeros(ke.e, np.int64))], np.zeros(ke.k, np.uint8))
        b, x = daten()
        e = np.array(ke.ratenanpassung(x, 0))
        fall("satt", [dict(rv=0, neu=1, mi=20, q=np.where(e == 1, -32, 31).astype(np.int64))], b)
        if nr in (3, 6, 12):
            s = rng.choice(np.array([-32, -31, 31]), ke.e)
            fall("sattw", [dict(rv=0, neu=int(i == 0), mi=20, q=(s if i < 10 else np.clip(-s, -32, 31)))
                           for i in range(11)], np.zeros(ke.k, np.uint8))
        if nr in (0, 9, 13, 14):
            for o, mi in (([0, 1, 2, 3], 20), ([0, 2, 3, 1], 20)) + ((([0, 2, 3, 1], 31),) if nr == 14 else ()):
                fall("rausch%d" % mi, [dict(rv=rv, neu=int(i == 0), mi=mi, q=rng.integers(-32, 32, ke.e))
                                       for i, rv in enumerate(o)], np.zeros(ke.k, np.uint8))
        b, x = daten()
        b2, x2 = daten()
        sg = sigma_fuer(min(0.97, 0.75 * rc))
        sg2 = sigma_fuer(min(0.97, 1.3 * rc))
        fall("neu", [dict(rv=0, neu=1, mi=20, q=kanal(ke, x, 0, sg, rng)), dict(rv=2, neu=0, mi=20, q=kanal(ke, x, 2, sg, rng)),
                     dict(rv=0, neu=1, mi=20, q=kanal(ke, x2, 0, sg2, rng), neue_bits=True)], b)
        out[-1]["bits2"] = b2
    return out


# ---------------------------------------------------------------------------------------------------- Takte
_KD = {}


def kode(nr):
    if nr not in _KD:
        _KD[nr] = lf.Kode(nr)
    return _KD[nr]


def rl_von(nr):
    kd = kode(nr)
    return max(3, (kd.ncb + 2 * kd.zc - 1) // kd.zc - kd.kbf)


def takte_formel(nr, rv, maske, its, lat=1, mit_luecken=True):
    """T = 30 + c0 + L + E + T_Kern, T_Kern = 93 + N + I·(6 + Σ(d_r·(Zq+1) + 13)) + (k/8)·(24/P + 1)
    (Köpfe ng_ldpc_dec.v / ng_ldpc_dec_core.v); mit_luecken: je unbenutzte Zeile über d + 8 hinter einer benutzten
    1 Takt mehr (Kopf ng_ldpc_dec_core.v, „Voraussetzung“)"""
    kd = kode(nr)
    zc = kd.zc
    p = 4 if zc % 4 == 0 else 2
    zq = zc // p
    rl = rl_von(nr)
    zeilen = [r for r in range(kd.M) if maske[r] and r <= rl]
    n = (kd.kbf + max(zeilen) + 1) * zc
    s = sum(len(kd.kl[r]) * (zq + 1) + 13 for r in zeilen)
    extra = 0
    if mit_luecken:
        for a, b in zip(zeilen, zeilen[1:]):
            u = b - a - 1
            extra += max(0, u - (len(kd.kl[a]) + 8))
    i = max(1, its)
    t_kern = 93 + n + i * (6 + s + extra) + (kd.k // 8) * (24 // p + 1)
    c0 = (int(kd.pos[rv][0]) + 2 * zc) // zc
    return 30 + c0 + lat + kd.e + t_kern, 30 + c0 + lat + kd.e


# ---------------------------------------------------------------------------------------------------- Planung
def plane(fl, rng, resets=False, leer=4):
    reihe = [fl[i] for i in rng.permutation(len(fl))]
    letzte = [None] * H
    frei = set(range(H))
    aktiv, jobs = [], []
    pi, nres, seit = 0, 0, 0
    n_send = sum(len(f["s"]) for f in fl)
    leer_bei = set(int(x) for x in rng.choice(np.arange(5, n_send), leer, replace=False))
    while pi < len(reihe) or aktiv:
        while pi < len(reihe) and len(aktiv) < 4:
            f = reihe[pi]
            kand = sorted(frei)
            anders = [p for p in kand if letzte[p] is not None and letzte[p] != f["nr"]]
            p = int(rng.choice(anders if anders and rng.random() < 0.7 else kand))
            frei.discard(p)
            aktiv.append({"f": f, "i": 0, "p": p})
            pi += 1
        a = aktiv[int(rng.integers(len(aktiv)))]
        f, s = a["f"], a["f"]["s"][a["i"]]
        neu = s["neu"]
        if neu and letzte[a["p"]] != f["nr"] and a["i"] == 0 and rng.random() < 0.5:
            neu = 0                                         # leerer/fremder Platz: muss wie neu = 1 wirken
        job = {"typ": 0, "nr": f["nr"], "rv": s["rv"], "neu": neu, "platz": a["p"], "mi": s["mi"], "q": s["q"],
               "rdel": 0, "fall": f, "i": a["i"], "vorher": letzte[a["p"]]}
        if resets and seit >= 8 and nres < 20 and rng.random() < 0.08:
            job["typ"] = 2
            jobs.append(job)
            nres += 1
            seit = 0
            letzte = [None] * H
            for b in aktiv:
                b["i"] = 0
            continue
        jobs.append(job)
        seit += 1
        letzte[a["p"]] = f["nr"]
        a["i"] += 1
        if a["i"] == len(f["s"]):
            aktiv.remove(a)
            frei.add(a["p"])
        if len(jobs) in leer_bei:
            jobs.append({"typ": 1, "nr": 15, "rv": int(rng.integers(4)), "neu": int(rng.integers(2)),
                         "platz": int(rng.integers(H)), "mi": 20, "q": None, "rdel": 0})
    return jobs


def _dekodiere(arg):
    nr, L, maske, mi = arg
    kd = kode(nr)
    bits, its, mk, _ = kd.dekodiere(L, maske, lf.Param(max_it=max(1, mi)))
    return lf.bits_zu_bytes(bits[0]).tobytes().hex().upper(), int(its[0]), int(mk[0])


def sollwerte(jobs, rng):
    """Platzlogik des RTL + ldpc_fest; Resetpunkte für Typ 2"""
    plaetze = [None] * H
    auftraege = []
    for j in jobs:
        if j["typ"] == 1:
            continue
        kd = kode(j["nr"])
        pl = plaetze[j["platz"]]
        if j["neu"] or pl is None or pl[0] != j["nr"]:
            pl = (j["nr"], lf.Zustand(kd, lf.FEST))
            plaetze[j["platz"]] = pl
        q = np.clip(j["q"], -31, 31)
        maske = pl[1].sendung(q, j["rv"], False).copy()
        j["maske"] = maske
        auftraege.append((j["nr"], kd.start(pl[1].puffer[None, :], lf.FEST), maske, j["mi"]))
        j["ai"] = len(auftraege) - 1
        if j["typ"] == 2:
            plaetze = [None] * H
            t_min, vor = takte_formel(j["nr"], j["rv"], maske, 1, mit_luecken=False)
            x = rng.random()
            if x < 0.35:
                j["rdel"] = int(rng.integers(2, vor))
            elif x < 0.55:
                j["rdel"] = int(rng.integers(vor, vor + 93 + kd.n_app(maske)))
            else:
                j["rdel"] = int(rng.integers(vor + 93 + kd.n_app(maske), t_min - 1))
    with multiprocessing.Pool(4) as pool:
        erg = pool.map(_dekodiere, auftraege, chunksize=2)
    for j in jobs:
        if j["typ"] != 1:
            j["soll"] = erg[j["ai"]]


def schreibe(jobs, ordner, name):
    os.makedirs(ordner, exist_ok=True)
    off = 0
    with open(os.path.join(ordner, "jobs_%s.txt" % name), "w") as fj, \
            open(os.path.join(ordner, "soft_%s.hex" % name), "w") as fs:
        for j in jobs:
            if j["typ"] == 1:
                fj.write("1 15 %d %d %d 20 0 0 0\n" % (j["rv"], j["neu"], j["platz"]))
                continue
            e = len(j["q"])
            fj.write("%d %d %d %d %d %d %d %d %d\n" % (j["typ"], j["nr"], j["rv"], j["neu"], j["platz"], j["mi"], e, off,
                                                      j["rdel"]))
            fs.write("".join("%02X\n" % (int(v) & 63) for v in j["q"]))
            off += e
        fs.write("00\n")


def lies_aus(datei):
    erg = {}
    for z in open(datei):
        t = z.split()
        if not t or t[0] != "J":
            continue
        nr = int(t[1])
        if len(t) < 6:
            continue
        if t[5] == "ERR":
            erg[nr] = ("ERR",)
        elif t[-1] == "RST":
            erg[nr] = ("RST",)
        elif len(t) == 12:
            erg[nr] = ("OK", t[5].upper(), int(t[7]), int(t[9]), int(t[11]))
    return erg


def main():
    T = gp_enc.tabellen()
    rng = np.random.default_rng(SEED)
    ordner = os.path.join(G.BUILD, "dec")
    os.makedirs(G.LOG, exist_ok=True)
    prot = []

    def p(s):
        print(s, flush=True)
        prot.append(s)

    fl = faelle(T, rng)
    arten = {}
    for f in fl:
        arten[f["art"]] = arten.get(f["art"], 0) + 1
    listen = {"A": plane(fl, rng), "B": plane(fl, rng, resets=True)}
    for name, jl in listen.items():
        sollwerte(jl, rng)
        schreibe(jl, ordner, name)
        typ = [j["typ"] for j in jl]
        anders = sum(1 for j in jl if j["typ"] == 0 and j.get("vorher") is not None and j["vorher"] != j["nr"])
        nullneu = sum(1 for j in jl if j["typ"] == 0 and j["neu"] == 0 and j["i"] == 0)
        p("Liste %s: %d Aufträge (%d Sendungen, %d leer, %d mit Reset); %d auf Platz mit vorher anderer Stufe, %d erste "
          "Sendungen mit neu = 0; Fälle %d (%s)" % (name, len(jl), typ.count(0), typ.count(1), typ.count(2), anders,
                                                   nullneu, len(fl), ", ".join("%s %d" % kv for kv in sorted(arten.items()))))
    if "--nur-faelle" in sys.argv:
        return
    rc, exe, sek = G.baue(os.path.join(G.HIER, "tb_gp_dec.v"), G.DEC_QUELLEN, os.path.join(ordner, "obj"), "tb_gp_dec",
                          ('KANTEN_DATEI="%s"' % G.KANTEN, 'TABELLE_DATEI="%s"' % G.TABELLE),
                          os.path.join(G.LOG, "gp_dec_bau.log"))
    p("Verilator-Bau rc=%d (%.0f s)" % (rc, sek))
    if rc:
        sys.exit(1)
    befunde = 0
    plan = (("voll", "A", ["+lat=0", "+bp=0", "+seed=1"]),
            ("gegendruck", "A", ["+lat=20", "+bp=12", "+bplang=1", "+seed=2", "+verilator+rand+reset+2",
                                 "+verilator+seed+77"]),
            ("luecken", "B", ["+lat=6", "+bp=4", "+jgap=1", "+seed=3", "+verilator+rand+reset+2", "+verilator+seed+78"]),
            ("latenz4", "A", ["+latfest=4", "+bp=0", "+seed=4"]),
            ("latenz8", "A", ["+latfest=8", "+bp=0", "+seed=5"]))
    takte = []
    takte_l = {}
    for name, liste, args in plan:
        jl = listen[liste]
        aus = os.path.join(ordner, "aus_%s.txt" % name)
        sumd = os.path.join(ordner, "sum_%s.txt" % name)
        rc, txt, sek = G.lauf([exe, "+jobs=" + os.path.join(ordner, "jobs_%s.txt" % liste),
                               "+soft=" + os.path.join(ordner, "soft_%s.hex" % liste), "+njobs=%d" % len(jl),
                               "+aus=" + aus, "+sum=" + sumd] + args, timeout=900)
        summe = open(sumd).read().strip() if os.path.exists(sumd) else "keine Summe"
        erg = lies_aus(aus) if os.path.exists(aus) else {}
        fehl = []
        zaehl = {"ok": 0, "err": 0, "rst": 0}
        for i, j in enumerate(jl):
            r = erg.get(i)
            if j["typ"] == 1:
                ok = r == ("ERR",)
                zaehl["err"] += ok
            elif j["typ"] == 2:
                ok = r == ("RST",)
                zaehl["rst"] += ok
            else:
                ok = r is not None and r[0] == "OK" and (r[1], r[3], r[4]) == j["soll"]
                zaehl["ok"] += ok
                if r is not None and r[0] == "OK" and name == "voll":
                    tf, _ = takte_formel(j["nr"], j["rv"], j["maske"], r[3])
                    takte.append((j, r[2], tf))
                if r is not None and r[0] == "OK" and name.startswith("latenz"):
                    lat = int(name[6:])
                    tf, _ = takte_formel(j["nr"], j["rv"], j["maske"], r[3], lat=lat)
                    takte_l.setdefault(lat, []).append(r[2] - tf)
            if not ok:
                fehl.append((i, j, r))
        n0 = sum(1 for j in jl if j["typ"] == 0)
        n1 = sum(1 for j in jl if j["typ"] == 1)
        n2 = sum(1 for j in jl if j["typ"] == 2)
        gut = rc == 0 and not fehl and "protokoll=0 anforderungen=0" in summe
        befunde += not gut
        p("Lauf %-10s %s: Sendungen %d/%d gleich (Bytes, Durchläufe, Merker), job_err %d/%d, Reset %d/%d; %s (%.0f s)"
          % (name, "OK" if gut else "FEHLER", zaehl["ok"], n0, zaehl["err"], n1, zaehl["rst"], n2, summe, sek))
        for i, j, r in fehl[:12]:
            p("   ABWEICHUNG Auftrag %d Typ %d Stufe %d rv %d neu %d Platz %d max_it %d Fall %s/%d: soll %s ist %s"
              % (i, j["typ"], j["nr"], j["rv"], j["neu"], j["platz"], j["mi"], j.get("fall", {}).get("art", "-"),
                 j.get("i", -1), (j.get("soll", ("ERR",))[1:] if j["typ"] == 0 else j["typ"]),
                 (r[2:] if r and r[0] == "OK" else r)))
    # Modell gegen Wahrheit: Merker 1 heißt richtige Nutzlast?
    falsch = 0
    n_m = 0
    for j in listen["A"]:
        if j["typ"] != 0 or not j["soll"][2]:
            continue
        f = j["fall"]
        if f["art"] in ("null", "sattw") or f["art"].startswith("rausch"):
            continue
        n_m += 1
        wahr = f["bits2"] if (f["art"] == "neu" and j["i"] == 2) else f["bits"]
        falsch += j["soll"][0] != lf.bits_zu_bytes(wahr).tobytes().hex().upper()
    p("Modell: %d Sendungen mit Merker 1 (ohne null/sattw/rausch), davon falsche Nutzlast: %d" % (n_m, falsch))
    # Takte
    gleich = sum(1 for _, t, tf in takte if t == tf)
    p("Takte Lauf voll: %d von %d Sendungen gleich der Formel T = 30 + c0 + 1 + E + T_Kern (mit Lückenzuschlag)"
      % (gleich, len(takte)))
    for j, t, tf in takte:
        if t != tf:
            p("   Formel weicht ab: Stufe %d rv %d Fall %s Maske %s: gemessen %d, Formel %d"
              % (j["nr"], j["rv"], j["fall"]["art"], "".join("1" if x else "0" for x in j["maske"]), t, tf))
    for lat, dl in sorted(takte_l.items()):
        werte = sorted(set(dl))
        p("Takte feste Latenz L = %d: gemessen − Formel (T = 30 + c0 + L + E + T_Kern) über %d Sendungen: %s"
          % (lat, len(dl), ", ".join("%+d (%d×)" % (w, dl.count(w)) for w in werte)))
    grob = sorted(takte, key=lambda x: -x[1])[:8]
    for j, t, tf in grob:
        p("   grösste Takte: Stufe %2d rv %d Fall %-8s Sendung %d max_it %2d Durchläufe %2d: %d = %.1f %% von %d"
          % (j["nr"], j["rv"], j["fall"]["art"], j["i"] + 1, j["mi"], j["soll"][1], t, 100.0 * t / BUDGET, BUDGET))
    p("Befunde: %d" % befunde)
    with open(os.path.join(G.LOG, "gp_dec.txt"), "w") as f:
        f.write("\n".join(prot) + "\n")
    G.aufraeumen(ordner)
    sys.exit(1 if befunde else 0)


if __name__ == "__main__":
    main()
