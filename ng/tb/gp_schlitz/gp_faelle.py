#!/usr/bin/env python3
"""gp_faelle.py – Gegenprüfung des Empfängers ng_rx_slot mit eigenen Fällen und eingebauten Fehlern.

Benutzt den Prüfstand tb_rx_slot.v und die Hilfsfunktionen von run_rx_slot.py der Autoren (Kopie in
ng/tb/gp_schlitz/nachlauf/rx_slot, nur der Pfad NG fest), baut aber eigene Sätze in ng/tb/gp_schlitz/build/rx:
  eigen      eigene Fälle (Pegel +12/+18/−66 dB, Vollausschlag Gleich- und Nyquistsignal, Zeitlage ±4, Ablage am Rand
             der Eindeutigkeit ±3995/4000/+4010 Hz, Grobaufsicht genau an der Schwelle ±61681/±61682 und bei π,
             Kette im kleinsten Abstand mit Stufen- und Schalterwechsel von Schlitz zu Schlitz)
  rst_e1     Reset bei n0 + 957, das sind 1 024 Takte nach TS13 (cps 128): Ende von D1 des letzten Datensymbols, noch
             vor E1 (θ_12 kommt erst nach 1 070 Takten); der Name ist aus dem Vorlauf geblieben. Reset in E1, E2 und
             beim Lesen des Softwertpuffers prüft gp_reset.py. Danach ein Schlitz.
  rst_r8     Reset während R8 (ng_wiener rechnet), danach ein Schlitz
  dazu die Sätze der Autoren (haupt, fehler, reset) für die eingebauten Fehler.
Aufruf (schwer, in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 python3 gp_faelle.py [eigen|fehler|zufall]
"""
import json
import os
import shutil
import sys

GP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(GP, "nachlauf", "rx_slot"))
sys.dont_write_bytecode = True
import numpy as np                     # noqa: E402
import run_rx_slot as rr               # noqa: E402  (Kopie der Autoren, Pfad NG fest)

sf, sv = rr.sf, rr.sv
rr.B = os.path.join(GP, "build", "rx")
rr.LOG = os.path.join(rr.B, "log")
rr.VEK = os.path.join(rr.B, "vek")
os.makedirs(rr.LOG, exist_ok=True)
MUT = os.path.join(GP, "mut")
ERG = os.path.join(GP, "log", "gp_faelle_%s.json")
V = rr.VORGABE


def hz(f):
    return int(round(f / sf.FS * 4294967296.0))


def einzel(name, nr, sr, si, n0, k, sch_=None):
    sch = dict(V, **(sch_ or {}))
    Z = rr.rechne(sr, si, n0, nr, k, sch)
    return dict(name=name, sr=np.asarray(sr), si=np.asarray(si), slots=[rr.neuer_schlitz(name, nr, n0, sch, k, Z)]), Z


def grob_ziel(ziel):
    """(Tr, Ti) mit vek(Tr, Ti).phase == ziel genau, |T| ≈ 2^19"""
    th = ziel * 2 * np.pi / (1 << 18)
    r0, i0 = int(round((1 << 19) * np.cos(th))), int(round((1 << 19) * np.sin(th)))
    d = np.arange(-60, 61)
    tr = (r0 + d)[:, None] + 0 * d[None, :]
    ti = 0 * d[:, None] + (i0 + d)[None, :]
    ph, _ = sf.v_vek(tr.ravel(), ti.ravel())
    w = np.nonzero(ph == ziel)[0]
    assert len(w), ziel
    return int(tr.ravel()[w[0]]), int(ti.ravel()[w[0]])


def cf_fuer(T, cm, shc=2):
    """cf mit cf + rshr(cm − cf, shc) == T (n = 3, sh_max = 2: shc = min(SHTAB[2], 2) = 2), |cf| < 2^23"""
    for dd in range(-6, 7):
        cf = ((4 * T - cm) // 3) + dd
        if cf + int(sf.rshr(np.int64(cm - cf), shc)) == T and -(1 << 23) <= cf < (1 << 23):
            return cf
    return None


def eigene_stroeme():
    rng = np.random.default_rng([20261127, 77])
    aus, info = [], []
    # ---------------------------------------------------------------- Pegel
    for name, nr, esn0, pegel in (("pegel_p12", 14, 30.0, 12.0), ("pegel_p18", 2, 20.0, 18.0), ("pegel_m66", 0, 10.0, -66.0),
                                  ("pegel_m84", 2, 30.0, -84.0)):
        _, sr, si, n0 = sv.kette(rng, nr, esn0, pegel, 0, 120.0)
        st, Z = einzel("eigen/" + name, nr, sr, si, n0, sf.Kontext(1))
        aus.append(st)
        info.append("%s: Stufe %d, %.0f dB, Pegel %+.0f dB, Vollausschlag %d/%d Werte, e_ref %d, max|s| %d"
                    % (name, nr, esn0, pegel, int((np.abs(sr) >= 32767).sum() + (np.abs(si) >= 32767).sum()), 2 * len(sr),
                       int(Z["e"][0, 0]), int(max(np.abs(sr).max(), np.abs(si).max()))))
    # Vollausschlag: Gleichsignal −32768 und Nyquist ±32767/−32768
    L = 968
    t = np.arange(L)
    for name, sr, si in (("gleich_voll", np.full(L, -32768), np.full(L, -32768)),
                         ("nyquist_voll", np.where(t % 2, 32767, -32768), np.where(t % 2, -32768, 32767))):
        st, Z = einzel("eigen/" + name, 7, sr, si, 8, sf.Kontext(1))
        aus.append(st)
        info.append("%s: Stufe 7, SZ %d, PD %d, wahl %d, SHL %d" % (name, int(Z["SZ"][0]), int(Z["PD"][0]), int(Z["wahl"][0]),
                                                                   int(Z["SHL"][0])))
    # ---------------------------------------------------------------- Zeitlage ±4
    for v in (-4, 4):
        _, sr, si, n0 = sv.kette(rng, 7, 20.0, 0.0, v, -60.0)
        st, Z = einzel("eigen/zeit_%+d" % v, 7, sr, si, n0, sf.Kontext(1))
        aus.append(st)
        info.append("zeit_%+d: tau8 %d" % (v, int(Z["tau8"][0])))
    # ---------------------------------------------------------------- Ablage am Rand der Eindeutigkeit (±4000 Hz)
    for f in (3995.0, -3995.0, 4000.0, -4000.0, 4010.0):
        _, sr, si, n0 = sv.kette(rng, 5, 22.0, 0.0, 0, f)
        st, Z = einzel("eigen/ablage_%+.0f" % f, 5, sr, si, n0, sf.Kontext(1))
        aus.append(st)
        info.append("ablage_%+.0f: p_c %d, Frequenzwort %.1f Hz" % (f, int(Z["p_c"][0]), float(sf.ablage_hz(Z["dtheta"][0]))))
    # Vorwissen nahe am 32-bit-Umlauf des Frequenzworts: ktx.dtheta = −3950 Hz, n = 0, tatsächliche Ablage +3990 Hz
    _, sr, si, n0 = sv.kette(rng, 5, 22.0, 0.0, 0, 3990.0)
    k = sf.Kontext(1)
    k.dtheta[0] = sf.wrap(np.int64(hz(-3950.0)), 32)
    st, Z = einzel("eigen/ablage_vorwissen_umlauf", 5, sr, si, n0, k)
    aus.append(st)
    info.append("ablage_vorwissen_umlauf: Frequenzwort %.1f Hz" % float(sf.ablage_hz(Z["dtheta"][0])))
    # ---------------------------------------------------------------- Grobaufsicht genau an der Schwelle
    _, sr, si, n0 = sv.kette(rng, 2, 25.0, 0.0, 0, 300.0)
    Z0 = rr.rechne(sr, si, n0, 2, sf.Kontext(1), V)
    for ziel in (sf.GROB_SCHWELLE, sf.GROB_SCHWELLE + 1, -sf.GROB_SCHWELLE, -sf.GROB_SCHWELLE - 1, -(1 << 17)):
        k = rr.ktx_kopie_w18(Z0["ktx"])
        k.n[0] = 3
        Zt = rr.rechne(sr, si, n0, 2, k, V)
        if ziel == -(1 << 17):
            T = (-(1 << 19), 0)
        else:
            T = grob_ziel(ziel)
        cfr, cfi = cf_fuer(T[0], int(Zt["cm_r"][0])), cf_fuer(T[1], int(Zt["cm_i"][0]))
        assert cfr is not None and cfi is not None
        k.cfr[0], k.cfi[0] = cfr, cfi
        st, Z = einzel("eigen/grob_%+d" % ziel, 2, sr, si, n0, k)
        assert int(Z["p_g"][0]) == ziel, (ziel, int(Z["p_g"][0]))
        aus.append(st)
        info.append("grob_%+d: p_g %d, verloren %d, Kontext aus n %d" % (ziel, int(Z["p_g"][0]), int(Z["verloren"][0]),
                                                                          int(Z["ktx"].n[0])))
    # ---------------------------------------------------------------- Kette im kleinsten Abstand, Stufen- und Schalterwechsel
    nrn = (0, 14, 3, 12, 7, 9, 13, 1)
    schs = [dict(mitteln=1, sh_max=2, gerade=1, komplex=1), dict(mitteln=1, sh_max=3, gerade=0, komplex=1),
            dict(mitteln=1, sh_max=1, gerade=1, komplex=0), dict(mitteln=0, sh_max=2, gerade=1, komplex=1),
            dict(mitteln=1, sh_max=0, gerade=0, komplex=0), dict(mitteln=1, sh_max=2, gerade=1, komplex=1),
            dict(mitteln=1, sh_max=3, gerade=1, komplex=0), dict(mitteln=1, sh_max=2, gerade=0, komplex=1)]
    sr, si, n0s = rr.mehrfach_strom(rng, nrn, 27.0, -1700.0)
    k = sf.Kontext(1)
    slots = []
    for i, (nr, n0, sch) in enumerate(zip(nrn, n0s, schs)):
        Z = rr.rechne(sr, si, n0, nr, k, sch)
        slots.append(rr.neuer_schlitz("eigen/kette/%d" % i, nr, n0, sch, k, Z, 1 if i else 0))
        k = rr.ktx_kopie_w18(Z["ktx"])
    aus.append(dict(name="eigen/kette", sr=sr, si=si, slots=slots))
    info.append("kette: Stufen %s, Abstand 952, Ablage −1700 Hz, Schalter je Schlitz verschieden, Zähler n am Ende %d"
                % (",".join(map(str, nrn)), int(k.n[0])))
    return aus, info


def reset_strom(name, rel):
    """Schlitz A (Stufe 10, Reset bei A.n0 + rel), danach getrennt Schlitz B (Stufe 13)"""
    rng = np.random.default_rng([20261127, 91, rel])
    _, sa, qa, n0a = sv.kette(rng, 10, 26.0, 0.0, 0, 150.0)
    _, sb, qb, n0b = sv.kette(rng, 13, 30.0, 0.0, 0, -150.0)
    k0 = sf.Kontext(1)
    sr = np.concatenate([sa, np.zeros(200, dtype=np.int64), sb])
    si = np.concatenate([qa, np.zeros(200, dtype=np.int64), qb])
    nb = len(sa) + 200 + n0b
    za = rr.rechne(sr, si, n0a, 10, k0, V)
    zb = rr.rechne(sr, si, nb, 13, k0, V)
    return [dict(name=name, sr=sr, si=si, rstidx=n0a + rel,
                 slots=[rr.neuer_schlitz(name + "/A", 10, n0a, V, k0, za, erw=3),
                        rr.neuer_schlitz(name + "/B", 13, nb, V, k0, zb)])]


def laufe(exe, satz, name, cps, stoer, seed, t0, extra=None):
    aus = os.path.join(rr.B, name)
    if extra:
        exe_args = extra
    rc, summe, sek = rr.sim(exe, satz, aus, cps, stoer, seed, t0) if not extra else sim_extra(exe, satz, aus, cps, stoer, seed,
                                                                                            t0, extra)
    ok = rc == 0 and summe.startswith("NG_TB_SIM PASS")
    kat = {k: rr.zahl(summe, "k%d" % k) for k in range(27)}
    return dict(name=name, ok=ok, rc=rc, werte=rr.zahl(summe, "werte")[0], fehler=rr.zahl(summe, "fehler")[0],
                sek=round(sek, 1), summe=summe[:400], kat_fehler={k: v[1] for k, v in kat.items() if v[1]})


def sim_extra(exe, satz, aus, cps, stoer, seed, t0, extra):
    """wie rr.sim, mit zusätzlichen Laufzeitargumenten (z. B. +verilator+rand+reset+2)"""
    os.makedirs(aus, exist_ok=True)
    p = lambda x: os.path.join(satz["ordner"], x)
    args = ["+slots=" + p("slots.hex"), "+strom=" + p("strom.hex"), "+kin=" + p("kin.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + os.path.join(aus, "sim.rpt"), "+sum=" + os.path.join(aus, "sim.sum"),
            "+nslot=%d" % len(satz["liste"]), "+nstrom=%d" % satz["nstrom"], "+cps=%d" % cps, "+stoer=%d" % stoer,
            "+seed=%d" % seed, "+t0=%X" % t0, "+lesestop=%d" % satz["pause"][0], "+lesestart=%d" % satz["pause"][1],
            "+rstidx=%d" % satz["rstidx"]] + extra
    rc, _, sek = rr.lauf([exe] + args, os.path.join(aus, "sim.log"), timeout=900)
    try:
        summe = open(os.path.join(aus, "sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


# eingebaute Fehler: Datei, alt, neu, Begründung
FEHLER = (
    ("F1_grob_groessergleich", "ng_ref_est.v",
     "verloren <= !anf && (pg_abs > GROB_SCHWELLE);", "verloren <= !anf && (pg_abs >= GROB_SCHWELLE);",
     "Grobaufsicht: ≥ statt > (Grenzfall genau an der Schwelle)"),
    ("F2_softbuf_voll_ohne_reset", "ng_softbuf.v",
     "            voll     <= 2'b00;\n", "",
     "Softwertpuffer: Belegung der Bänke nicht zurückgesetzt (unvollständige Rücksetzung)"),
    ("F3_kout_n_umlauf", "ng_ref_est.v",
     "kout_n      <= verloren ? 4'd0 : ((kn == 4'd15) ? 4'd15 : (kn + 4'd1));",
     "kout_n      <= verloren ? 4'd0 : (kn + 4'd1);",
     "Schlitzzähler n läuft von 15 auf 0 um statt zu sättigen"),
)


def main():
    modus = sys.argv[1] if len(sys.argv) > 1 else "eigen"
    erg = {}
    s_eig, info = eigene_stroeme()
    eig = rr.schreibe_satz(os.path.join(rr.B, "satz_eigen"), s_eig)
    rs_e1 = rr.schreibe_satz(os.path.join(rr.B, "satz_rst_e1"), reset_strom("rst_e1", 951 + 6))
    rs_r8 = rr.schreibe_satz(os.path.join(rr.B, "satz_rst_r8"), reset_strom("rst_r8", 66 + 20))
    erg["info"] = info
    print("\n".join(info), flush=True)
    exe, rc, sek = rr.bau(os.path.join(rr.B, "obj_dir"), os.path.join(rr.LOG, "bau.log"))
    assert exe, "Bau fehlgeschlagen rc=%d" % rc
    if modus in ("eigen", "zufall"):
        extra = ["+verilator+rand+reset+2", "+verilator+seed+12345"] if modus == "zufall" else None
        laeufe = [("eigen_128_stoer", eig, 128, 1, 31, rr.T0_UMLAUF), ("eigen_390", eig, 0, 0, 32, 4242),
                  ("rst_e1_128", rs_e1, 128, 0, 33, 99), ("rst_r8_128", rs_r8, 128, 0, 34, 5)]
        if modus == "zufall":
            s_std, s_zus, s_nb, s_fe, s_rs = rr.k3_vektoren()
            laeufe += [("haupt_128", rr.schreibe_satz(os.path.join(rr.B, "satz_haupt"), s_std + s_zus + s_nb), 128, 0, 1,
                        rr.T0_UMLAUF),
                       ("reset_128", rr.schreibe_satz(os.path.join(rr.B, "satz_reset"), s_rs), 128, 0, 6, 55)]
        for name, satz, cps, st, seed, t0 in laeufe:
            r = laufe(exe, satz, ("zufall_" if extra else "") + name, cps, st, seed, t0, extra)
            r["slots"] = len(satz["liste"])
            erg[r["name"]] = r
            print(json.dumps(r, ensure_ascii=False), flush=True)
    if modus == "fehler":
        s_std, s_zus, s_nb, s_fe, s_rs = rr.k3_vektoren()
        saetze = {"haupt": rr.schreibe_satz(os.path.join(rr.B, "satz_haupt"), s_std + s_zus + s_nb),
                  "fehler": rr.schreibe_satz(os.path.join(rr.B, "satz_fehler"), s_fe),
                  "reset": rr.schreibe_satz(os.path.join(rr.B, "satz_reset"), s_rs),
                  "eigen": eig, "rst_e1": rs_e1, "rst_r8": rs_r8}
        ctl = {"haupt": (128, 1, 3, 777), "fehler": (128, 0, 5, 99), "reset": (128, 0, 6, 55), "eigen": (128, 1, 31, rr.T0_UMLAUF),
               "rst_e1": (128, 0, 33, 99), "rst_r8": (128, 0, 34, 5)}
        for name, datei, alt, neu, text in FEHLER:
            q = os.path.join(rr.RTL, datei)
            txt = open(q).read()
            assert txt.count(alt) == 1, (name, txt.count(alt))
            os.makedirs(MUT, exist_ok=True)
            mq = os.path.join(MUT, name + "_" + datei)
            open(mq, "w").write(txt.replace(alt, neu))
            mdir = os.path.join(rr.B, "mut_" + name)
            mexe, rc, sek = rr.bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {q: mq})
            assert mexe, (name, rc)
            for sname, (cps, st, seed, t0) in ctl.items():
                r = laufe(mexe, saetze[sname], name + "_" + sname, cps, st, seed, t0)
                r["text"] = text
                r["erkannt"] = not r["ok"]
                erg[r["name"]] = r
                print(json.dumps(r, ensure_ascii=False), flush=True)
            shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)
    if modus == "f2zufall":
        # F2 (Belegung des Softwertpuffers ohne Reset) mit zufälligem Anfangszustand aller Register: erst dann sichtbar
        name, datei, alt, neu, text = FEHLER[1]
        q = os.path.join(rr.RTL, datei)
        mq = os.path.join(MUT, name + "_" + datei)
        os.makedirs(MUT, exist_ok=True)
        open(mq, "w").write(open(q).read().replace(alt, neu))
        mdir = os.path.join(rr.B, "mut_" + name)
        mexe, rc, sek = rr.bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {q: mq})
        assert mexe, (name, rc)
        for sd in (1, 2, 3):
            for ex, exe_ in (("original", exe), ("F2", mexe)):
                r = laufe(exe_, eig, "f2zufall_%s_%d" % (ex, sd), 128, 0, 40 + sd, 4242,
                          ["+verilator+rand+reset+2", "+verilator+seed+%d" % (1000 + sd)])
                r["erkannt"] = not r["ok"]
                erg[r["name"]] = r
                print(json.dumps(r, ensure_ascii=False), flush=True)
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)
    json.dump(erg, open(ERG % modus, "w"), indent=1, ensure_ascii=False)
    # Baureste
    shutil.rmtree(os.path.join(rr.B, "obj_dir"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(rr.B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > (1 << 20):
                os.remove(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
