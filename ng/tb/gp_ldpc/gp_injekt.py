#!/usr/bin/env python3
"""gp_injekt.py – Prüfen die Prüfstände der Autoren wirklich? Eigene kleine Fälle (eigener Startwert) laufen durch die
unveränderten Prüfstände tb_ldpc_enc.v, tb_ldpc_dec_core.v und tb_ldpc_dec.v (Bau im eigenen Ordner build/inj);
zuerst sauber (muss PASS ergeben), dann je ein absichtlich falscher Sollwert (muss FAIL mit dem passenden Zähler
ergeben): Sendebit, Nutzbyte, Durchläufe, Merker, Softwertspeicher nach Durchlauf 1, Startinhalt, Pufferinhalt,
Zeilenmaske.
Aufruf (in der Slice): python3 gp_injekt.py   -> log/gp_injekt.txt
"""
import os
import shutil
import sys

import numpy as np

import gp_gemein as G
import gp_dec
import gp_enc
import ldpc_fest as lf

TBD = os.path.join(G.NG, "tb")
sys.path.insert(0, os.path.join(TBD, "ldpc_dec"))
import run_ldpc_dec as rd   # noqa: E402  (nur schreibe_fall, kode_info, spuren, maske_zahl)

ORD = os.path.join(G.BUILD, "inj")
prot = []


def p(s):
    print(s, flush=True)
    prot.append(s)


def hexd(pfad, werte, bits, stellen):
    m = (1 << bits) - 1
    with open(pfad, "w") as f:
        f.write("".join("%0*X\n" % (stellen, int(v) & m) for v in werte))


def aendere_zeile(pfad, zeile, fn):
    z = open(pfad).read().split("\n")
    z[zeile] = fn(z[zeile])
    open(pfad, "w").write("\n".join(z))


def summe(pfad):
    try:
        return open(pfad).read().strip()
    except OSError:
        return "keine Summe"


# ---------------------------------------------------------------------------------------------------- Kodierer
def kodierer(T, rng):
    d = os.path.join(ORD, "enc")
    os.makedirs(d, exist_ok=True)
    rc, exe, _ = G.baue(os.path.join(TBD, "ldpc_enc", "tb_ldpc_enc.v"), G.ENC_QUELLEN, os.path.join(d, "obj"),
                        "tb_ldpc_enc", ('KANTEN_DATEI="%s"' % G.KANTEN, 'TABELLE_DATEI="%s"' % G.TABELLE),
                        os.path.join(d, "bau.log"))
    if rc:
        p("Kodierer-Prüfstand: Bau rc=%d" % rc)
        return False
    jobs, by, bi = [], [], []
    for nr, rv in ((0, 0), (14, 3), (7, 1)):
        kd = lf.Kode(nr)
        b = rng.integers(0, 2, kd.k, dtype=np.uint8)
        f = kd.sende_f(kd.kodiere(b[None, :]), rv)[0]
        jobs += [nr, rv, kd.k // 8, kd.e, len(by), len(bi)]
        by += list(lf.bits_zu_bytes(b))
        bi += list(f)
    hexd(os.path.join(d, "jobs.hex"), jobs, 32, 8)
    hexd(os.path.join(d, "bytes.hex"), by, 8, 2)

    def lauf(name, bits):
        hexd(os.path.join(d, "bits_%s.hex" % name), bits, 1, 1)
        s = os.path.join(d, "sum_%s.txt" % name)
        G.lauf([exe, "+jobs=" + os.path.join(d, "jobs.hex"), "+bytes=" + os.path.join(d, "bytes.hex"),
                "+bits=" + os.path.join(d, "bits_%s.hex" % name), "+njobs=3", "+nbytes=%d" % len(by),
                "+nbits=%d" % len(bi), "+rpt=" + os.path.join(d, "rpt_%s.txt" % name), "+sum=" + s])
        return summe(s)

    s0 = lauf("sauber", bi)
    falsch = list(bi)
    falsch[len(bi) - 777] ^= 1
    s1 = lauf("bit", falsch)
    ok = s0.startswith("NG_TB_SIM PASS") and s1.startswith("NG_TB_SIM FAIL") and "bitfehler=1 " in s1
    p("tb_ldpc_enc  sauber: %s" % s0[:60])
    p("tb_ldpc_enc  ein Sendebit im Soll gekippt: %s -> %s" % (s1[:70], "erkannt" if ok else "NICHT erkannt"))
    return ok


# ---------------------------------------------------------------------------------------------------- Kern
def kern(T, rng):
    d = os.path.join(ORD, "core")
    os.makedirs(d, exist_ok=True)
    quellen = [q for q in G.DEC_QUELLEN if os.path.basename(q) in
               ("ng_ldpc_rom.v", "ng_ldpc_dec_core.v", "ng_ldpc_dec_spur.v", "ng_ldpc_dec_vz.v", "ng_ldpc_dec_ram.v")]
    rc, exe, _ = G.baue(os.path.join(TBD, "ldpc_dec_core", "tb_ldpc_dec_core.v"), quellen, os.path.join(d, "obj"),
                        "tb_ldpc_dec_core", ('KANTEN_DATEI="%s"' % G.KANTEN, 'TABELLE_DATEI="%s"' % G.TABELLE,
                                             "MAXAPP=300000"), os.path.join(d, "bau.log"))
    if rc:
        p("Kern-Prüfstand: Bau rc=%d" % rc)
        return False
    bl = []
    for i, nr in enumerate((0, 12)):
        kd = lf.Kode(nr)
        ke = gp_enc.Kode(T, nr)
        b = rng.integers(0, 2, kd.k, dtype=np.uint8)
        x = ke.kodiere(b)
        q = gp_dec.kanal(ke, x, 0, gp_dec.sigma_fuer(0.95 * kd.k / kd.e), rng)
        puf = kd.neuer_puffer(1, lf.FEST)
        kd.addiere(puf, np.clip(q, -31, 31)[None, :], 0, lf.FEST)
        m = kd.maske([0])
        dec, its, mk, zus = kd.dekodiere(kd.start(puf, lf.FEST), m, lf.FEST, protokoll=True)
        n = kd.n_app(m)
        hexd(os.path.join(d, "app%d.hex" % i), np.concatenate([a[0] for a in zus["app"]]), 9, 3)
        hexd(os.path.join(d, "aus%d.hex" % i), lf.bits_zu_bytes(dec[0]), 8, 2)
        bl.append([nr, rd.spuren(kd.zc), "%X" % rd.maske_zahl(m), 20, n, kd.k // 8, int(its[0]), int(mk[0]), 1,
                   os.path.join(d, "app%d.hex" % i), os.path.join(d, "aus%d.hex" % i)])
    p("Kern-Fälle: %s" % "; ".join("Stufe %d Durchläufe %d Merker %d" % (z[0], z[6], z[7]) for z in bl))

    def lauf(name, liste):
        lp = os.path.join(d, "liste_%s.txt" % name)
        with open(lp, "w") as f:
            for z in liste:
                f.write(" ".join(str(v) for v in z) + "\n")
        s = os.path.join(d, "sum_%s.txt" % name)
        G.lauf([exe, "+jobs=" + lp, "+njobs=%d" % len(liste), "+rpt=" + os.path.join(d, "rpt_%s.txt" % name),
                "+sum=" + s])
        return summe(s)

    def kopie(i, art):
        neu = [list(z) for z in bl]
        for feld in (9, 10):
            src = neu[i][feld]
            dst = src.replace(".hex", "_%s.hex" % art)
            shutil.copy(src, dst)
            neu[i][feld] = dst
        return neu

    ok_alle = True
    s0 = lauf("sauber", bl)
    p("tb_ldpc_dec_core sauber: %s" % s0[:70])
    ok_alle &= s0.startswith("NG_TB_SIM PASS")
    proben = []
    l1 = kopie(1, "byte")
    aendere_zeile(l1[1][10], 3, lambda z: "%02X" % (int(z, 16) ^ 0x10))
    proben.append(("Nutzbyte", l1, "bytefehler="))
    l2 = [list(z) for z in bl]
    l2[0][6] += 1
    proben.append(("Durchläufe +1", l2, "durchlauffehler="))
    l3 = [list(z) for z in bl]
    l3[1][7] ^= 1
    proben.append(("Merker", l3, "merkerfehler="))
    l4 = kopie(0, "app")
    n0 = bl[0][4]
    aendere_zeile(l4[0][9], n0 + 5, lambda z: "%03X" % (int(z, 16) ^ 0x001))
    proben.append(("Softwertspeicher nach Durchlauf 1, ein Wort", l4, "speicherfehler="))
    for name, liste, zaehler in proben:
        s = lauf(name.split()[0], liste)
        wert = int(s.split(zaehler)[1].split()[0]) if zaehler in s else -1
        ok = s.startswith("NG_TB_SIM FAIL") and wert > 0
        ok_alle &= ok
        p("tb_ldpc_dec_core %s im Soll verändert: %s%d -> %s" % (name, zaehler, wert, "erkannt" if ok else "NICHT erkannt"))
    return ok_alle


# ---------------------------------------------------------------------------------------------------- Decoder
def decoder(T, rng):
    d = os.path.join(ORD, "dec")
    os.makedirs(d, exist_ok=True)
    rc, exe, _ = G.baue(os.path.join(TBD, "ldpc_dec", "tb_ldpc_dec.v"), G.DEC_QUELLEN, os.path.join(d, "obj"),
                        "tb_ldpc_dec", ('KANTEN_DATEI="%s"' % G.KANTEN, 'TABELLE_DATEI="%s"' % G.TABELLE,
                                        "MAXAPP=300000", "H=8", "SB_OFFEN=8"), os.path.join(d, "bau.log"))
    if rc:
        p("Decoder-Prüfstand: Bau rc=%d" % rc)
        return False
    jobs = []
    for nr, rvs, pl in ((0, (0, 2), 3), (12, (0, 3), 5)):
        kd = lf.Kode(nr)
        ke = gp_enc.Kode(T, nr)
        b = rng.integers(0, 2, kd.k, dtype=np.uint8)
        x = ke.kodiere(b)
        sg = gp_dec.sigma_fuer(0.8 * kd.k / kd.e)
        sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0,
               "q": np.clip(gp_dec.kanal(ke, x, rv, sg, rng), -31, 31)} for i, rv in enumerate(rvs)]
        f = rd.schreibe_fall(os.path.join(d, "st%02d" % nr), kd, nr, "gp", [b], sd)
        k = f["kode"]
        for s in f["sendungen"]:
            jobs.append([0, nr, k["p"], s["rv"], s["neu"], pl, 20, k["e"], k["ncb"], s["n"], k["bytes"], s["its"],
                         s["merker"], "%X" % s["maske"], "%X" % s["rset"], 0, s["soft"], s["pufv"], s["app"], s["aus"]])
    p("Decoder-Fälle: %s" % "; ".join("Stufe %d rv %d Durchläufe %d Merker %d" % (j[1], j[3], j[11], j[12]) for j in jobs))

    def lauf(name, liste):
        lp = os.path.join(d, "liste_%s.txt" % name)
        with open(lp, "w") as f:
            for z in liste:
                f.write(" ".join(str(v) for v in z) + "\n")
        s = os.path.join(d, "sum_%s.txt" % name)
        G.lauf([exe, "+jobs=" + lp, "+njobs=%d" % len(liste), "+rpt=" + os.path.join(d, "rpt_%s.txt" % name),
                "+sum=" + s])
        return summe(s)

    def kopie(i, feld, art):
        neu = [list(z) for z in jobs]
        src = neu[i][feld]
        dst = src.replace(".hex", "_%s.hex" % art)
        shutil.copy(src, dst)
        neu[i][feld] = dst
        return neu

    ok_alle = True
    s0 = lauf("sauber", jobs)
    p("tb_ldpc_dec sauber: %s" % s0[:70])
    ok_alle &= s0.startswith("NG_TB_SIM PASS")
    proben = []
    l1 = kopie(1, 19, "byte")
    aendere_zeile(l1[1][19], 0, lambda z: "%02X" % (int(z, 16) ^ 0x01))
    proben.append(("Nutzbyte", l1, "bytefehler="))
    l2 = [list(z) for z in jobs]
    l2[2][11] += 1
    proben.append(("Durchläufe +1", l2, "durchlauffehler="))
    l3 = [list(z) for z in jobs]
    l3[3][12] ^= 1
    proben.append(("Merker", l3, "merkerfehler="))
    n1 = jobs[1][9]
    l4 = kopie(1, 18, "app1")
    aendere_zeile(l4[1][18], n1 + 7, lambda z: "%03X" % (int(z, 16) ^ 0x002))
    proben.append(("Softwertspeicher nach Durchlauf 1", l4, "speicherfehler="))
    l5 = kopie(3, 18, "app0")
    aendere_zeile(l5[3][18], jobs[3][9] - 1, lambda z: "%03X" % (int(z, 16) ^ 0x004))
    proben.append(("Startinhalt (letzter geladener Wert)", l5, "speicherfehler="))
    l6 = kopie(1, 17, "puf")
    zeilen = open(l6[1][17]).read().split()
    idx = next(i for i, z in enumerate(zeilen) if int(z, 16) >> 9)
    aendere_zeile(l6[1][17], idx, lambda z: "%03X" % (int(z, 16) ^ 0x001))
    proben.append(("Pufferinhalt einer abgedeckten Position", l6, "pufferfehler="))
    l7 = [list(z) for z in jobs]
    l7[3][13] = "%X" % (int(l7[3][13], 16) ^ (1 << 6))
    proben.append(("Zeilenmaske Bit 6", l7, "maskenfehler="))
    for name, liste, zaehler in proben:
        s = lauf(name.split()[0], liste)
        wert = int(s.split(zaehler)[1].split()[0]) if zaehler in s else -1
        ok = s.startswith("NG_TB_SIM FAIL") and wert > 0
        ok_alle &= ok
        p("tb_ldpc_dec %s im Soll verändert: %s%d -> %s" % (name, zaehler, wert, "erkannt" if ok else "NICHT erkannt"))
    return ok_alle


def main():
    T = gp_enc.tabellen()
    rng = np.random.default_rng(55555)
    os.makedirs(ORD, exist_ok=True)
    e = kodierer(T, rng)
    c = kern(T, rng)
    d = decoder(T, rng)
    p("Befunde: %d" % (3 - e - c - d))
    with open(os.path.join(G.LOG, "gp_injekt.txt"), "w") as f:
        f.write("\n".join(prot) + "\n")
    G.aufraeumen(ORD)


if __name__ == "__main__":
    main()
