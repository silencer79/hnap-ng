#!/usr/bin/env python3
"""gp_icarus.py – Gegenprobe mit Icarus Verilog 12 (vierwertig, Register und Speicher beginnen mit X) für den
vollständigen Decoder ng_ldpc_dec (die Autoren haben dafür nur Verilator benutzt) und den Kodierer ng_ldpc_enc:
derselbe eigene Prüfstand tb_gp_dec.v / tb_gp_enc.v, kleine Auftragslisten der kleinen Stufen (Laufzeit).
Aufruf (in der Slice): python3 gp_icarus.py   -> log/gp_icarus.txt
"""
import os
import sys

import numpy as np

import gp_gemein as G
import gp_dec
import gp_enc

ORD = os.path.join(G.BUILD, "icarus")


def main():
    T = gp_enc.tabellen()
    rng = np.random.default_rng(31337)
    os.makedirs(ORD, exist_ok=True)
    prot = []

    def p(s):
        print(s, flush=True)
        prot.append(s)

    # Decoder: Fälle der Stufen 0, 1, 3, 4 (kleinste Kodes), alle Arten, verschränkt, mit Resets und job_err
    alle = gp_dec.faelle(T, rng)
    fl = [f for f in alle if f["nr"] in (0, 1, 3, 4) and f["art"] in ("ir", "maxit0", "maxit1", "maxit31", "null",
                                                                         "satt", "neu", "leicht")][:14]
    jl = gp_dec.plane(fl, rng, resets=True, leer=2)
    # Resets erzwingen: jede 6. Sendung als Typ 2 (Folgefälle beginnen dann mit leerem Platz)
    gp_dec.sollwerte(jl, rng)
    gp_dec.schreibe(jl, ORD, "I")
    vvp = os.path.join(ORD, "tb_dec.vvp")
    rc, aus, sek = G.lauf(["iverilog", "-g2012", "-o", vvp, "-s", "tb_gp_dec",
                           '-Ptb_gp_dec.KANTEN_DATEI="%s"' % G.KANTEN, '-Ptb_gp_dec.TABELLE_DATEI="%s"' % G.TABELLE,
                           "-Ptb_gp_dec.MAXSOFT=262144", os.path.join(G.HIER, "tb_gp_dec.v")] + G.DEC_QUELLEN,
                          os.path.join(G.LOG, "gp_icarus_bau.log"))
    p("Icarus-Bau Decoder rc=%d (%.0f s)" % (rc, sek))
    if rc:
        sys.exit(1)
    aus_d = os.path.join(ORD, "aus_I.txt")
    sum_d = os.path.join(ORD, "sum_I.txt")
    rc, txt, sek = G.lauf(["vvp", "-n", vvp, "+jobs=" + os.path.join(ORD, "jobs_I.txt"),
                           "+soft=" + os.path.join(ORD, "soft_I.hex"), "+njobs=%d" % len(jl), "+lat=5", "+bp=4",
                           "+jgap=1", "+seed=9", "+aus=" + aus_d, "+sum=" + sum_d], timeout=480)
    summe = open(sum_d).read().strip() if os.path.exists(sum_d) else "keine Summe"
    erg = gp_dec.lies_aus(aus_d) if os.path.exists(aus_d) else {}
    gut = fehl = 0
    for i, j in enumerate(jl):
        r = erg.get(i)
        if j["typ"] == 1:
            ok = r == ("ERR",)
        elif j["typ"] == 2:
            ok = r == ("RST",)
        else:
            ok = r is not None and r[0] == "OK" and (r[1], r[3], r[4]) == j["soll"]
            if r is not None and r[0] == "OK" and "x" in r[1].lower():
                ok = False
        gut += ok
        fehl += not ok
        if not ok and fehl <= 8:
            p("   ABWEICHUNG Auftrag %d Typ %d Stufe %d: ist %s" % (i, j["typ"], j["nr"], r))
    typ = [j["typ"] for j in jl]
    p("Icarus Decoder: %d/%d Aufträge gleich (Sendungen %d, leer %d, Reset %d), %s (%.0f s)"
      % (gut, len(jl), typ.count(0), typ.count(1), typ.count(2), summe, sek))
    # Kodierer: 2 Nutzlasten je Stufe 0, 4, 9, 14, alle rv, mit Lücken
    jobs = [j for j in gp_enc.jobs_bauen(T, 99) if j[0] in (0, 4, 9, 14, 15)][:40]
    gp_enc.schreibe(jobs, ORD)
    kodes = {}
    vvp2 = os.path.join(ORD, "tb_enc.vvp")
    rc, aus, sek = G.lauf(["iverilog", "-g2012", "-o", vvp2, "-s", "tb_gp_enc",
                           '-Ptb_gp_enc.KANTEN_DATEI="%s"' % G.KANTEN, '-Ptb_gp_enc.TABELLE_DATEI="%s"' % G.TABELLE,
                           "-Ptb_gp_enc.MAXBYTE=65536", os.path.join(G.HIER, "tb_gp_enc.v")] + G.ENC_QUELLEN,
                          os.path.join(G.LOG, "gp_icarus_bau_enc.log"))
    p("Icarus-Bau Kodierer rc=%d (%.0f s)" % (rc, sek))
    aus_e = os.path.join(ORD, "aus_enc.txt")
    sum_e = os.path.join(ORD, "sum_enc.txt")
    rc, txt, sek = G.lauf(["vvp", "-n", vvp2, "+jobs=" + os.path.join(ORD, "jobs.txt"),
                           "+bytes=" + os.path.join(ORD, "bytes.hex"), "+njobs=%d" % len(jobs), "+gap=2", "+bp=5",
                           "+jgap=1", "+seed=4", "+aus=" + aus_e, "+sum=" + sum_e], timeout=480)
    summe = open(sum_e).read().strip() if os.path.exists(sum_e) else "keine Summe"
    gut = fehl = 0
    for nr_j, st, rv, art, bits, t in gp_enc.lies_aus(aus_e):
        nr0, rv0, b, rd = jobs[nr_j]
        if art == "ERR":
            ok = nr0 == 15
        elif art == "RST":
            ok = rd > 0
        else:
            if nr0 not in kodes:
                kodes[nr0] = gp_enc.Kode(T, nr0)
            kd = kodes[nr0]
            soll = "".join(str(v) for v in kd.verschachtle(kd.ratenanpassung(kd.kodiere(b), rv0)))
            ok = rd == 0 and bits == soll
        gut += ok
        fehl += not ok
    p("Icarus Kodierer: %d/%d Aufträge gleich (eigener Kodierer), %s (%.0f s)" % (gut, len(jobs), summe, sek))
    with open(os.path.join(G.LOG, "gp_icarus.txt"), "w") as f:
        f.write("\n".join(prot) + "\n")
    G.aufraeumen(ORD)


if __name__ == "__main__":
    main()
