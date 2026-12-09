#!/usr/bin/env python3
"""run_eq_demap.py – Prüfstand des Entzerrers, Demappers und Softwertpuffers des HNAP-NG-Empfängers
(ng/rtl/ng_eq.v: D1, E1; ng/rtl/ng_demap_ml.v: E2, E3; ng/rtl/ng_softbuf.v). Unverändert aus fpga/rtl eingebunden:
hnap_cordic, hnap_divu.

Aufruf (schwere Läufe nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all
      (= python3 ng/tb/eq_demap/run_eq_demap.py; Verilator mit -j 4, Läufe nacheinander)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap mutanten
      (= run_eq_demap.py --mutanten: nur K7, Ergebnis in ergebnis.txt)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap synth MODUL=ng_eq
      (= run_eq_demap.py --synth ng_eq: Vivado 2022.2 out of context, Synthese + Implementierung bei 10 ns; je Modul
       ein Aufruf, MODUL = ng_eq, ng_demap_ml oder ng_softbuf)

Sollwerte: ausschließlich aus dem Festkommamodell ng/sim/schlitz_fest.py. Die Fälle schreibt ng/sim/schlitz_vektoren.py
(Standardsatz mit Startwert 1). Für die Zusatzfälle (Eingänge von ng_eq gezielt verändert: Blockexponenten, SZ, nn,
PH, gs, H, FFT-Werte) rechnet teilmodell() – eine wörtliche Kopie von schlitz_fest.empfange ab „D1 Datensymbole" mit
den Eingängen von ng_eq als Argumenten; K3 zeigt an allen Schlitzen des Standardsatzes, dass sie gleich rechnet wie
schlitz_fest.empfange und wie die Vektordateien.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall je neues Modul: Rückgabe 0 und keine Meldung
  K2  Konstanten und Tafeln: KC, KE, AQ, C13, C182, N13, N182 in ng_eq = schlitz_konst.hex = Modell; schlitz_ab*.hex,
      schlitz_pilot.hex = Modell; Stufe → Qm im RTL = stufen.STUFEN; Pufferadresse = schlitz_fest.pufferadresse
  K3  Vektoren: Standardsatz = ergebnis/schlitz_fest_vektoren.log; teilmodell = schlitz_fest.empfange = Dateien
      (y, z, zelle, zp, eq, sym, c, zr, u, d, xy, g, hart, soft_schreib, soft_e) für jeden Schlitz; Zusatzfälle
  K4  Verilator-Bau tb_eq_demap.v
  K5  Läufe (LAEUFE): Summenzeile PASS und je Vergleichsart 0 Fehler; der Lauf „decoder" liest den Softwertpuffer mit
      dem echten ng_ldpc_dec (+ ng_ldpc_rom) und vergleicht Nutzbytes, Durchläufe und Merker mit ldpc_fest
  K6  Zeit: Takte je Schritt aus dem Lauf „real"; alles fertig vor 2 Symbolen (17 408 Takte) nach dem Schlitzende
  K7  Mutanten (nur mit --mutanten): der Lauf „kurz" muss jeden als FAIL melden
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT eq_demap PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, alle Dateien über 1 MB in build/.
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../../../.."))
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = HNAP_ROOT + "/ng"   # gp_schlitz: Kopie, Pfad fest
FPGA = os.path.abspath(os.path.join(NG, "..", "fpga"))
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_eq_demap.v")
MODULE = ["ng_eq", "ng_demap_ml", "ng_softbuf"]
NEU = [os.path.join(RTL, m + ".v") for m in MODULE]
DECODER = [os.path.join(RTL, m + ".v") for m in ("ng_ldpc_dec", "ng_ldpc_dec_in", "ng_ldpc_dec_harq", "ng_ldpc_dec_core",
                                                  "ng_ldpc_dec_spur", "ng_ldpc_dec_vz", "ng_ldpc_dec_ram", "ng_ldpc_rom")]
ROMS_DEC = {"KANTEN_DATEI": os.path.join(ROM, "ldpc_kanten.hex"), "TABELLE_DATEI": os.path.join(ROM, "ldpc_tabelle.hex")}
BESTAND = [os.path.join(FPGA, "rtl", m + ".v") for m in ("hnap_cordic", "hnap_divu")]
ROMS = {"PIL_FILE": os.path.join(ROM, "schlitz_pilot.hex"), "AB2_FILE": os.path.join(ROM, "schlitz_ab2.hex"),
        "AB4_FILE": os.path.join(ROM, "schlitz_ab4.hex"), "AB6_FILE": os.path.join(ROM, "schlitz_ab6.hex"),
        "AB8_FILE": os.path.join(ROM, "schlitz_ab8.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM_MIN = 68 * CPS_MIN             # 8 704 Takte: kleinste Symbolzeit
GRENZE = 2 * SYM_MIN               # Zellpuffer frühestens 2 Symbole nach dem Schlitzende wieder belegt
JOBS = 4
MAXSLOT = 128
NE, NS = 960, 12232
O_X, O_EXP, O_HH, O_GS = 0, 832, 845, 889
O = dict(Y=0, Z=572, ZEL=1144, ZP=1664, TH=1677, REST=1690, PHI=1703, C=1716, ZR=1729, U=1742, D=1755, PU=1768,
         GA=1781, GG=1794, EQ=1807, XY=1828, G=2348, HA=2868, SW=3388, SE=7548, AUS=11708)
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import ldpc_fest as lf            # noqa: E402
import schlitz_fest as sf         # noqa: E402
import schlitz_vektoren as sv     # noqa: E402
import stufen                     # noqa: E402

pruef = []                         # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-64s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


def lauf(cmd, log, cwd=None, timeout=900):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


def lies_rom(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def vz(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


def p18(a, b):
    return ((int(a) & 0x3FFFF) << 18) | (int(b) & 0x3FFFF)


def p19(a, b):
    return ((int(a) & 0x7FFFF) << 19) | (int(b) & 0x7FFFF)


# ---------------------------------------------------------------------------------------------------- Teilmodell
def teilmodell(Xr, Xi, e, H_r, H_i, gs, SZ, nn, PH, qm, gerade=1, komplex=1, par=sf.FEST):
    """Wörtliche Kopie von ng/sim/schlitz_fest.py, Funktion empfange, ab „D1 Datensymbole" bis zum Ende (E1 Skala,
    E1 Phasengerade, E1 komplexe Gerade, E2 Demapper), mit den Eingängen von ng_eq als Argumenten (B = 1):
    Xr/Xi (1, 13, 64) FFT-Ausgang der Datensymbole, e (1, 14) Blockexponenten (Symbol 0 = Referenz, e_ref),
    H_r/H_i (1, 44), gs (1, 44), SZ, nn, PH (1,). Rückgabe: dict mit denselben Schlüsseln wie empfange."""
    sat, rshr, schieb, usat, wrap, bl = sf.sat, sf.rshr, sf.schieb, sf.usat, sf.wrap, sf.bl
    cmul, cmulk, mant24, v_vek, v_rot, v_divu = sf.cmul, sf.cmulk, sf.mant24, sf.v_vek, sf.v_rot, sf.v_divu
    B = Xr.shape[0]
    wy, wz, fg = par.w_y, par.w_z, par.f_g
    Z = {}
    eref = e[:, 0]
    Hr, Hi = H_r, H_i
    # ---------------------------------------------------------------- D1 Datensymbole
    d = (par.sh_y + e[:, 1:] - eref[:, None])[:, :, None]
    Yr = sat(schieb(Xr[:, :, sf.BIN], d), wy)
    Yi = sat(schieb(Xi[:, :, sf.BIN], d), wy)
    pr_, pi_ = cmulk(Yr, Yi, Hr[:, None, :], Hi[:, None, :])
    zr = sat(rshr(pr_, SZ[:, None, None]), wz)
    zi = sat(rshr(pi_, SZ[:, None, None]), wz)
    zpr = rshr((sf.PIL[None] * zr[:, :, sf.PILOT_I]).sum(2), 2)
    zpi = rshr((sf.PIL[None] * zi[:, :, sf.PILOT_I]).sum(2), 2)
    zer = zr[:, :, sf.DATEN_I].reshape(B, sf.ZELLEN)
    zei = zi[:, :, sf.DATEN_I].reshape(B, sf.ZELLEN)
    Z.update(Yr=Yr, Yi=Yi, z_r=zr, z_i=zi, zelle_r=zer, zelle_i=zei, zp_r=zpr, zp_i=zpi)
    # ---------------------------------------------------------------- E1 Skala
    kc, ke = (sf.KC[qm], sf.KE[qm]) if par.skala is None else sf.skala_konst(qm, par.skala)
    NNc = np.maximum(np.maximum(nn, PH >> par.cap), 1)
    nb = bl(NNc)
    mu = np.where(nb > 24, NNc >> np.maximum(nb - 24, 0), NNc << np.maximum(24 - nb, 0))
    s_m = v_divu(np.full(B, kc), mu)
    SHL = np.clip(sf.DIV_FRAC + ke + (nb - 24) + fg - SZ, 0, sf.SHL_MAX)
    Z.update(mu=mu, s_m=s_m, SHL=SHL)
    # ---------------------------------------------------------------- E1 Phasengerade
    mi = np.arange(sf.NDAT)[None, :]
    ar_, ai_ = cmulk(zpr[:, 1:], zpi[:, 1:], zpr[:, :-1], zpi[:, :-1])
    a0, _ = v_vek(*mant24(ar_.sum(1), ai_.sum(1)))
    br_, bi_ = v_rot(zpr, zpi, wrap(-a0[:, None] * mi, sf.W_PH))
    b0, _ = v_vek(*mant24(br_.sum(1), bi_.sum(1)))
    th, w = v_vek(zpr, zpi)
    rest = wrap(th - b0[:, None] - a0[:, None] * mi, sf.W_PH)
    da = rshr(sf.C182 * ((mi - 6) * rest).sum(1), 20)
    db = rshr(sf.C13 * rest.sum(1), 16) - 6 * da
    a = wrap(a0 + da, sf.W_PH)
    b = wrap(b0 + db, sf.W_PH)
    if gerade:
        phi = wrap(b[:, None] + a[:, None] * mi, sf.W_PH)
    else:
        pb, _ = v_vek(zpr.sum(1), zpi.sum(1))
        phi = np.repeat(pb[:, None], sf.NDAT, axis=1)
    c_r, c_i = v_rot(np.full((B, sf.NDAT), sf.EINS), np.zeros((B, sf.NDAT), dtype=np.int64), wrap(-phi, sf.W_PH))
    Z.update(a0=a0, b0=b0, th=th, w=w, rest=rest, da=da, db=db, a=a, b=b, phi=phi, c_r=c_r, c_i=c_i)
    # ---------------------------------------------------------------- E1 komplexe Gerade
    PD = gs[:, sf.PILOT_I].sum(1)
    nd = bl(np.maximum(PD, 1))
    mD = np.where(nd > 24, PD >> np.maximum(nd - 24, 0), PD << np.maximum(24 - nd, 0))
    R13 = usat(v_divu(np.full(B, sf.N13), mD), 17)
    R182 = usat(v_divu(np.full(B, sf.N182), mD), 17)
    pr_, pi_ = cmul(zpr, zpi, c_r, c_i)
    zrr, zri = sat(rshr(pr_, sf.F_DREH), wz), sat(rshr(pi_, sf.F_DREH), wz)
    S0r, S0i = zrr.sum(1), zri.sum(1)
    S1r, S1i = ((mi - 6) * zrr).sum(1), ((mi - 6) * zri).sum(1)
    g0r, g0i = sat(schieb(S0r * R13, nd + 1 - fg), sf.W_DREH), sat(schieb(S0i * R13, nd + 1 - fg), sf.W_DREH)
    g1r, g1i = sat(schieb(S1r * R182, nd + 5 - fg), sf.W_DREH), sat(schieb(S1i * R182, nd + 5 - fg), sf.W_DREH)
    ur = sat(g0r[:, None] + (mi - 6) * g1r[:, None], sf.W_DREH)
    ui = sat(g0i[:, None] + (mi - 6) * g1i[:, None], sf.W_DREH)
    if komplex:
        pr_, pi_ = cmulk(c_r, c_i, ur, ui)
        d_r, d_i = sat(rshr(pr_, sf.F_DREH), sf.W_DREH), sat(rshr(pi_, sf.F_DREH), sf.W_DREH)
        gamma = usat(rshr(ur * ur + ui * ui, sf.F_DREH), sf.W_DREH)
        p_u = np.zeros((B, sf.NDAT), dtype=np.int64)
    else:
        p_u, _ = v_vek(ur, ui)
        d_r, d_i = v_rot(np.full((B, sf.NDAT), sf.EINS), np.zeros((B, sf.NDAT), dtype=np.int64), wrap(-(phi + p_u), sf.W_PH))
        gamma = np.full((B, sf.NDAT), sf.EINS)
    Gamma = rshr(gamma * sf.AQ[qm], sf.F_DREH)
    Z.update(PD=PD, nd=nd, R13=R13, R182=R182, zr_r=zrr, zr_i=zri, S0_r=S0r, S0_i=S0i, S1_r=S1r, S1_i=S1i, g0_r=g0r,
             g0_i=g0i, g1_r=g1r, g1_i=g1i, u_r=ur, u_i=ui, p_u=p_u, d_r=d_r, d_i=d_i, gamma=gamma, Gamma=Gamma)
    # ---------------------------------------------------------------- E2 Demapper
    pr_, pi_ = cmul(zer, zei, d_r[:, sf.ZELLE_M], d_i[:, sf.ZELLE_M])
    x, y = sat(rshr(pr_, sf.F_DREH), wz), sat(rshr(pi_, sf.F_DREH), wz)
    G = usat(rshr(gs[:, sf.ZELLE_I] * Gamma[:, sf.ZELLE_M], sf.F_DREH), wz - 1)
    m_ax, L = qm // 2, 1 << (qm // 2)
    soft = np.empty((B, qm * sf.ZELLEN), dtype=np.int64)
    hart = []
    for achse, v in enumerate((x, y)):
        vf = v << fg
        h = np.zeros(vf.shape, dtype=np.int64)
        for t in range(-(L // 2 - 1), L // 2):
            h += vf > 2 * t * G
        hart.append(h)
        for k in range(m_ax):
            T = sf.TA[qm][h, k] * vf + 2 * sf.TB[qm][h, k] * G
            assert np.abs(T).max() < (1 << 24), "T passt nicht in s25"
            q = np.clip(rshr(T * s_m[:, None], SHL[:, None]), -sf.SOFT_MAX, sf.SOFT_MAX)
            i = 2 * k + achse
            soft[:, i * sf.ZELLEN:(i + 1) * sf.ZELLEN] = q
    Z.update(x=x, y=y, G=G, hx=hart[0], hy=hart[1], soft=soft)
    return Z


VERGLEICH = ["Yr", "Yi", "z_r", "z_i", "zelle_r", "zelle_i", "zp_r", "zp_i", "mu", "s_m", "SHL", "a0", "b0", "th", "rest",
             "da", "db", "a", "b", "phi", "c_r", "c_i", "PD", "nd", "R13", "R182", "zr_r", "zr_i", "S0_r", "S0_i", "S1_r",
             "S1_i", "g0_r", "g0_i", "g1_r", "g1_i", "u_r", "u_i", "p_u", "d_r", "d_i", "gamma", "Gamma", "x", "y", "G",
             "hx", "hy", "soft"]
EQ_FELDER = sv.EQ_FELDER


# ---------------------------------------------------------------------------------------------------- Datensätze
def satz(name, nr, ger, kpx, Xr, Xi, e, Hr, Hi, gs, SZ, nn, PH, T):
    """Ein Schlitz für den Prüfstand: Eingänge von ng_eq und Sollwerte (T = Ergebnis des Teilmodells)"""
    qm, k, E = stufen.groessen(nr)
    ein = [0] * NE
    for m in range(13):
        for f in range(64):
            ein[O_X + 64 * m + f] = ((int(Xr[m, f]) & 0xFFFFFF) << 24) | (int(Xi[m, f]) & 0xFFFFFF)
        ein[O_EXP + m] = int(e[m + 1])
    for i in range(44):
        ein[O_HH + i] = p18(Hr[i], Hi[i])
        ein[O_GS + i] = int(gs[i])
    so = [0] * NS
    g = lambda f: T[f][0]
    for m in range(13):
        for i in range(44):
            so[O["Y"] + 44 * m + i] = p18(g("Yr")[m, i], g("Yi")[m, i])
            so[O["Z"] + 44 * m + i] = p18(g("z_r")[m, i], g("z_i")[m, i])
        so[O["ZP"] + m] = p19(g("zp_r")[m], g("zp_i")[m])          # zp s19 (bis +2^17, im Modell ungesättigt)
        so[O["TH"] + m] = int(g("th")[m])
        so[O["REST"] + m] = int(g("rest")[m])
        so[O["PHI"] + m] = int(g("phi")[m])
        so[O["C"] + m] = p18(g("c_r")[m], g("c_i")[m])
        so[O["ZR"] + m] = p18(g("zr_r")[m], g("zr_i")[m])
        so[O["U"] + m] = p18(g("u_r")[m], g("u_i")[m])
        so[O["D"] + m] = p18(g("d_r")[m], g("d_i")[m])
        so[O["PU"] + m] = int(g("p_u")[m])
        so[O["GA"] + m] = int(g("gamma")[m])
        so[O["GG"] + m] = int(g("Gamma")[m])
    for j in range(520):
        so[O["ZEL"] + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        so[O["XY"] + j] = p18(g("x")[j], g("y")[j])
        so[O["G"] + j] = int(g("G")[j])
        so[O["HA"] + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for n, f in enumerate(EQ_FELDER):
        so[O["EQ"] + n] = int(T[f][0])
    soft = g("soft")
    n = 0
    for j in range(520):
        for i in range(qm):
            so[O["SW"] + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[i * 520 + j]) & 0x3F)
            n += 1
    for n in range(E):
        so[O["SE"] + n] = int(soft[n])
    # Dekodierung mit ldpc_fest (eine Sendung rv0, max_it 20) für den Lauf mit dem echten Decoder
    bits, its, merker = sf.dekodiere(nr, T["soft"])
    by = lf.bits_zu_bytes(bits[0])
    so[O["AUS"]], so[O["AUS"] + 1] = int(its[0]), int(merker[0])
    for n, v in enumerate(by):
        so[O["AUS"] + 2 + n] = int(v)
    so[O["AUS"] + 522] = len(by)
    sl = [nr, qm, E, int(e[0]), int(SZ), int(nn), int(PH), int(ger), int(kpx), 0, 0, 0, 0, 0, 0, 0]
    return dict(name=name, nr=nr, qm=qm, E=E, ger=ger, kpx=kpx, slot=sl, ein=ein, soll=so)


def eingaenge_aus_ordner(d):
    """Eingänge von ng_eq aus den Vektordateien eines Empfängerfalls"""
    info = sv.lies(os.path.join(d, "info.hex"), 64)
    fr, fi = sv.lies_paar(os.path.join(d, "fft.hex"), 24)
    e = np.array(sv.lies(os.path.join(d, "exp.hex")), dtype=np.int64)
    hr, hi = sv.lies_paar(os.path.join(d, "h.hex"), 18)
    gs = np.array(sv.lies(os.path.join(d, "gs.hex")), dtype=np.int64)
    wien = sv.lies(os.path.join(d, "wien.hex"), 64)
    ref = sv.lies(os.path.join(d, "ref.hex"), 64)
    return dict(info=info, Xr=fr.reshape(14, 64)[1:], Xi=fi.reshape(14, 64)[1:], e=e, Hr=hr, Hi=hi, gs=gs, SZ=wien[1],
                nn=ref[20], PH=ref[21])


def rechne(x, ger, kpx, qm):
    a1 = lambda v: np.array([v], dtype=np.int64)
    return teilmodell(x["Xr"][None].astype(np.int64), x["Xi"][None].astype(np.int64), x["e"][None], x["Hr"][None],
                      x["Hi"][None], x["gs"][None], a1(x["SZ"]), a1(x["nn"]), a1(x["PH"]), qm, ger, kpx)


def datei_gleich(d, T, qm):
    """Vektordateien des Falls gegen das Teilmodell"""
    p = lambda n: os.path.join(d, n)
    g = lambda f: T[f][0]
    ok = True
    r, i = sv.lies_paar(p("y.hex"), 18); ok &= (r == g("Yr").ravel()).all() and (i == g("Yi").ravel()).all()
    r, i = sv.lies_paar(p("z.hex"), 18); ok &= (r == g("z_r").ravel()).all() and (i == g("z_i").ravel()).all()
    r, i = sv.lies_paar(p("zelle.hex"), 18); ok &= (r == g("zelle_r")).all() and (i == g("zelle_i")).all()
    r, i = sv.lies_paar(p("zp.hex"), 18); ok &= (r == g("zp_r")).all() and (i == g("zp_i")).all()
    ok &= sv.lies(p("eq.hex"), 64) == [int(T[f][0]) for f in EQ_FELDER]
    sym = sv.lies(p("sym.hex"), 64)
    ok &= sym == [v for m in range(13) for v in [int(g(f)[m]) for f in sv.SYM_FELDER] + [0]]
    for n, (fa, fb) in (("c", ("c_r", "c_i")), ("zr", ("zr_r", "zr_i")), ("u", ("u_r", "u_i")), ("d", ("d_r", "d_i")),
                        ("xy", ("x", "y"))):
        r, i = sv.lies_paar(p(n + ".hex"), 18)
        ok &= (r == g(fa)).all() and (i == g(fb)).all()
    ok &= sv.lies(p("g.hex")) == [int(v) for v in g("G")]
    ok &= sv.lies(p("hart.hex")) == [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]
    soft = g("soft")
    ok &= sv.lies(p("soft_e.hex"), 6) == [int(v) for v in soft]
    ok &= sv.lies(p("soft_schreib.hex")) == [(sf.pufferadresse(i, j) << 6) | (int(soft[i * 520 + j]) & 0x3F)
                                            for j in range(520) for i in range(qm)]
    return bool(ok)


def zusatzfaelle(basis):
    """Zusatzfälle über das Teilmodell: Eingänge von ng_eq gezielt an die Grenzen gelegt. basis: dict Name → Eingänge"""
    rng = np.random.default_rng([4243, 7])
    aus = []

    def neu(name, nr, ger, kpx, x):
        qm = stufen.groessen(nr)[0]
        T = rechne(x, ger, kpx, qm)
        aus.append((name, satz(name, nr, ger, kpx, x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"], x["nn"],
                               x["PH"], T), T))

    def kopie(n):
        return {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in basis[n].items()}
    # Z0: d = −12 (e_ref = 14, e_s = 0): Y = sat18(X << 12), starke Sättigung
    x = kopie("std/rx_003"); x["e"] = np.array([14] + [0] * 13); neu("zusatz/d_minus12", 14, 1, 1, x)
    # Z1: d = 16 (e_ref = 0, e_s = 14)
    x = kopie("std/rx_008"); x["e"] = np.array([0] + [14] * 13); neu("zusatz/d_plus16", 10, 1, 1, x)
    # Z2: d je Symbol −4 … 8 (e_ref = 6, e_s = m)
    x = kopie("std/rx_001"); x["e"] = np.array([6] + list(range(13))); neu("zusatz/d_folge", 7, 1, 1, x)
    # Z3: SHL = 0 (nn = PH = 0, SZ = 22)
    x = kopie("std/rx_000"); x["nn"], x["PH"], x["SZ"] = 0, 0, 22; neu("zusatz/shl_0", 2, 1, 1, x)
    # Z4: SHL = 47 (nn = 2^40 − 1, SZ = 0), 256QAM
    x = kopie("std/rx_009"); x["nn"], x["SZ"] = (1 << 40) - 1, 0; neu("zusatz/shl_47", 14, 1, 1, x)
    # Z5: PD = 0 (gs = 0 an den Piloten): R13 = R182 = 2^17 − 1 (Division durch 0), nd = 1
    x = kopie("std/rx_002"); x["gs"][sf.PILOT_I] = 0; neu("zusatz/pd_0", 10, 1, 1, x)
    # Z6: gs = 2^17 − 1 überall (G gesättigt, nd = 19), komplex = 0
    x = kopie("std/rx_007"); x["gs"][:] = (1 << 17) - 1; neu("zusatz/gs_max", 5, 1, 0, x)
    # Z7: H am Rand, SZ = 0: z gesättigt; 16QAM, gerade = 0
    x = kopie("std/rx_001"); x["Hr"][:] = 131071; x["Hi"][::2] = -131072; x["Hi"][1::2] = 131071; x["SZ"] = 0
    neu("zusatz/h_rand", 7, 0, 1, x)
    # Z8: 256QAM, großes z gegen kleines G (harter Index an den Rändern, Softwerte gesättigt)
    x = kopie("std/rx_009"); x["gs"][:] = 3; x["SZ"] = 4; neu("zusatz/g_klein", 13, 1, 1, x)
    # Z9 … Z14: Zufall über den ganzen Wertebereich der Eingänge
    for n, (nr, ger, kpx) in enumerate(((0, 1, 1), (6, 0, 1), (9, 1, 0), (12, 0, 0), (14, 1, 1), (3, 1, 0))):
        x = kopie("std/rx_000")
        x["Xr"] = rng.integers(-(1 << 23), 1 << 23, (13, 64)); x["Xi"] = rng.integers(-(1 << 23), 1 << 23, (13, 64))
        x["e"] = rng.integers(0, 15, 14)
        x["Hr"] = rng.integers(-(1 << 17), 1 << 17, 44); x["Hi"] = rng.integers(-(1 << 17), 1 << 17, 44)
        x["gs"] = rng.integers(0, 1 << 17, 44); x["SZ"] = int(rng.integers(0, 23))
        x["nn"] = int(rng.integers(0, 1 << 40)); x["PH"] = int(rng.integers(0, 1 << 40))
        neu("zusatz/zufall_%d" % n, nr, ger, kpx, x)
    # Z15: Zufall mit kleinen Werten (Rundungsgrenzen, Nullen)
    x = kopie("std/rx_000")
    x["Xr"] = rng.integers(-3, 4, (13, 64)); x["Xi"] = rng.integers(-3, 4, (13, 64)); x["e"] = rng.integers(0, 15, 14)
    x["Hr"] = rng.integers(-3, 4, 44); x["Hi"] = rng.integers(-3, 4, 44); x["gs"] = rng.integers(0, 4, 44)
    x["SZ"], x["nn"], x["PH"] = 0, 5, 7
    neu("zusatz/klein", 11, 1, 1, x)
    return aus


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for m in MODULE:
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", m, os.path.join(RTL, m + ".v")],
                          os.path.join(LOG, "lint_%s.log" % m))
        merke("K1", "lint %s (verilator -Wall)" % m, rc == 0 and aus.strip() == "",
              "rc=%d, %d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_tafeln():
    rc, aus, _ = lauf(["python3", os.path.join(RTL, "gen", "schlitz_rom.py"), "--pruefe"], os.path.join(LOG, "rom_pruefe.log"))
    merke("K2", "schlitz_rom.py --pruefe (Tafeln = Modell)", rc == 0, "rc=%d" % rc)
    konst = {}
    for z in open(os.path.join(ROM, "schlitz_konst.hex")):
        if "//" in z and not z.startswith("//"):
            w, n = z.split("//")
            konst[n.split("=")[0].strip()] = int(w, 16)
    txt = open(os.path.join(RTL, "ng_eq.v")).read()
    rtl = {}
    for qn, q in enumerate((2, 4, 6, 8)):
        for name, fn in (("KC", "kc_f"), ("KE", "ke_f"), ("AQ", "aq_f")):
            m = re.search(r"2'd%d: %s = \d+'d(\d+);" % (qn, fn), txt) if qn < 3 else \
                re.search(r"default: %s = \d+'d(\d+);" % fn, txt)
            rtl["%s Qm %d" % (name, q)] = int(m.group(1)) if m else None
    for name in ("N13", "N182"):
        m = re.search(r"localparam \[23:0\]\s+%s\s+= 24'd(\d+);" % name, txt)
        rtl[name] = int(m.group(1)) if m else None
    for name in ("C13", "C182"):
        m = re.search(r"localparam signed \[17:0\] %s\s+= 18'sd(\d+);" % name, txt)
        rtl[name] = int(m.group(1)) if m else None
    modell = {}
    for q in (2, 4, 6, 8):
        modell["KC Qm %d" % q], modell["KE Qm %d" % q], modell["AQ Qm %d" % q] = sf.KC[q], sf.KE[q], sf.AQ[q]
    modell.update(N13=sf.N13, N182=sf.N182, C13=sf.C13, C182=sf.C182)
    gut = all(rtl[k] == modell[k] == konst.get(k) for k in modell)
    merke("K2", "KC, KE, AQ, N13, N182, C13, C182 in ng_eq = schlitz_konst.hex = Modell", gut,
          "%d Konstanten" % len(modell))
    # Stufe → Qm (qcode in ng_eq und ng_demap_ml)
    def qcode(s):
        return 0 if s <= 4 else (1 if s <= 8 else (2 if s <= 11 else 3))
    gut = all(2 * (qcode(nr) + 1) == stufen.STUFEN[nr][1] for nr in range(15))
    gut &= all(re.search(r"if \(s <= 4'd4\)\s+qcode = 2'd0;\s+else if \(s <= 4'd8\)\s+qcode = 2'd1;\s+else if \(s <= 4'd11\) "
                         r"qcode = 2'd2;", open(os.path.join(RTL, m + ".v")).read()) is not None
               for m in ("ng_eq", "ng_demap_ml"))
    merke("K2", "Stufe → Qm im RTL (ng_eq, ng_demap_ml) = stufen.STUFEN", gut)
    # Datenträger je Lage l (Zähler im Demapper: Piloten 5, 16, 27, 38 übersprungen) und Pilotlage in ng_eq
    ci, lst = 0, []
    for l in range(40):
        lst.append(ci)
        ci = ci + 2 if ci in (4, 15, 26, 37) else ci + 1
    merke("K2", "Trägerzähler des Demappers = schlitz_fest.DATEN_I; Piloten = PILOT_I",
          lst == [int(v) for v in sf.DATEN_I] and [int(v) for v in sf.PILOT_I] == [5, 16, 27, 38])
    pil = lies_rom(ROMS["PIL_FILE"])
    gut = pil == [sum((1 << p) for p in range(4) if sf.PIL[m, p] < 0) for m in range(13)]
    merke("K2", "schlitz_pilot.hex = schlitz_fest.PIL", gut)
    merke("K2", "Pufferadresse {i[2:0], j[9:0]} = schlitz_fest.pufferadresse; E ≤ 8 × 520",
          all(sf.pufferadresse(i, j) == (i << 10) | j for i in range(8) for j in range(520))
          and sf.PUFFER_ADRESSE == "{i[2:0], j[9:0]}" and max(stufen.groessen(n)[2] for n in range(15)) <= 8 * 520)


# ---------------------------------------------------------------------------------------------------- K3
def k3_vektoren():
    shutil.rmtree(VEK, ignore_errors=True)
    rc, aus, sek = lauf(["python3", os.path.join(NG, "sim", "schlitz_vektoren.py"), VEK, "--start", "1"],
                        os.path.join(LOG, "vektoren.log"), timeout=600)
    fall = re.compile(r"^(tx|rx|folge)_\d{3} ")
    soll_log = [z for z in open(os.path.join(NG, "sim", "ergebnis", "schlitz_fest_vektoren.log")).read().splitlines() if fall.match(z)]
    ist = [z for z in aus.splitlines() if fall.match(z)]
    merke("K3", "Standardsatz erzeugt, Fallzeilen = ergebnis/schlitz_fest_vektoren.log", rc == 0 and ist == soll_log and len(ist) == 68,
          "rc=%d, %d von %d Fallzeilen gleich, %.0f s" % (rc, sum(a == b for a, b in zip(ist, soll_log)), len(soll_log), sek))
    ordner = []
    for w in sorted(os.listdir(VEK)):
        p = os.path.join(VEK, w)
        if w.startswith("rx_"):
            ordner.append(("std/" + w, p))
        elif w.startswith("folge_"):
            for s in sorted(os.listdir(p)):
                if s.startswith("s"):
                    ordner.append(("std/%s/%s" % (w, s), os.path.join(p, s)))
    saetze, basis = [], {}
    n_gleich_m = n_gleich_d = n_ein = 0
    for name, d in ordner:
        x = eingaenge_aus_ordner(d)
        basis[name] = x
        info = x["info"]
        nr, qm, ger, kpx = info[0], info[1], info[8], info[9]
        T = rechne(x, ger, kpx, qm)
        # Gegenprobe: ganzer Empfänger aus dem Abtaststrom (schlitz_fest.empfange)
        sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
        k = sv.ktx_lies(d, "ktx_ein")
        Z = sf.empfange(sr[None], si[None], info[3], qm, k, mitteln=info[6], sh_max=info[7], gerade=ger, komplex=kpx)
        n_ein += int((Z["Xr"][0] == x["Xr"]).all() and (Z["Xi"][0] == x["Xi"]).all() and (Z["e"][0] == x["e"]).all()
                     and (Z["H_r"][0] == x["Hr"]).all() and (Z["H_i"][0] == x["Hi"]).all() and (Z["gs"][0] == x["gs"]).all()
                     and Z["SZ"][0] == x["SZ"] and Z["nn"][0] == x["nn"] and Z["PH"][0] == x["PH"])
        n_gleich_m += int(all(np.array_equal(T[f], Z[f]) for f in VERGLEICH))
        n_gleich_d += int(datei_gleich(d, T, qm))
        saetze.append((name, satz(name, nr, ger, kpx, x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"], x["nn"],
                                  x["PH"], T), T))
    n = len(ordner)
    merke("K3", "Eingänge von ng_eq aus den Dateien = schlitz_fest.empfange", n_ein == n, "%d von %d Schlitzen" % (n_ein, n))
    merke("K3", "teilmodell = schlitz_fest.empfange (D1 … E2, %d Felder)" % len(VERGLEICH), n_gleich_m == n,
          "%d von %d Schlitzen" % (n_gleich_m, n))
    merke("K3", "Vektordateien y … soft_e = teilmodell", n_gleich_d == n, "%d von %d Schlitzen" % (n_gleich_d, n))
    zus = zusatzfaelle(basis)
    merke("K3", "Zusatzfälle über das Teilmodell", len(zus) == 16, "%d Fälle" % len(zus))
    alle = saetze + zus
    for nn_, (_, x, _) in enumerate(alle):
        x["slot"][9] = nn_ & 0xFF
        x["slot"][10] = nn_
    merke("K3", "Schlitze im Lauf ≤ MAXSLOT = %d" % MAXSLOT, len(alle) <= MAXSLOT, "%d" % len(alle))
    return alle


def abdeckung(alle):
    """Grenzwerte, die die Fälle erreichen (für den Bericht)"""
    g = {}

    def upd(k, v):
        v = np.asarray(v)
        a, b = int(v.min()), int(v.max())
        o = g.get(k, (a, b))
        g[k] = (min(o[0], a), max(o[1], b))
    for _, x, T in alle:
        e = np.array([x["slot"][3]] + [x["ein"][O_EXP + m] for m in range(13)])
        upd("d = 2 + e_s − e_ref", 2 + e[1:] - e[0])
        upd("SZ", x["slot"][4]); upd("SHL", T["SHL"]); upd("nd", T["nd"]); upd("R13", T["R13"])
        upd("Y", np.r_[T["Yr"].ravel(), T["Yi"].ravel()]); upd("z", np.r_[T["z_r"].ravel(), T["z_i"].ravel()])
        upd("g0, g1", np.r_[T["g0_r"], T["g0_i"], T["g1_r"], T["g1_i"]]); upd("u", np.r_[T["u_r"].ravel(), T["u_i"].ravel()])
        upd("d_m", np.r_[T["d_r"].ravel(), T["d_i"].ravel()]); upd("gamma", T["gamma"]); upd("x, y", np.r_[T["x"].ravel(), T["y"].ravel()])
        upd("G", T["G"]); upd("harter Index", np.r_[T["hx"].ravel(), T["hy"].ravel()]); upd("q", T["soft"])
    return ["%-22s %d … %d" % (k, a, b) for k, (a, b) in g.items()]


def lauf_dateien(ordner, saetze):
    os.makedirs(ordner, exist_ok=True)
    slots, ein, soll = [], [], []
    for _, x, _ in saetze:
        slots += x["slot"]
        ein += x["ein"]
        soll += x["soll"]
    p = lambda n: os.path.join(ordner, n)
    open(p("slots.hex"), "w").write(hex64(slots))
    open(p("ein.hex"), "w").write(hex64(ein))
    open(p("soll.hex"), "w").write(hex64(soll))
    return len(saetze)


# ---------------------------------------------------------------------------------------------------- K4, K5
# Name, Modus (0 = Symbolabstand 8 704, Leser sofort; 1 = dicht mit Störungen und Rückstau), Startwert, echter Decoder
LAEUFE = [("real", 0, 1, False), ("dicht_stoer", 1, 2, False), ("decoder", 0, 3, True)]


def bau(mdir, log, quellen=None, mit_dec=False):
    q = quellen or {}
    os.makedirs(mdir, exist_ok=True)
    dateien = [TB] + [q.get(f, f) for f in NEU] + BESTAND + (DECODER if mit_dec else [])
    rom = dict(ROMS, **(ROMS_DEC if mit_dec else {}))
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_eq_demap", "-o", "tb"] + (["+define+MIT_DEC"] if mit_dec else [])
                        + ['-G%s="%s"' % (k, v) for k, v in rom.items()] + dateien, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, ordner, n, modus, seed, aus=None):
    p = lambda x: os.path.join(ordner, x)
    a = aus or ordner
    args = ["+slots=" + p("slots.hex"), "+ein=" + p("ein.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + os.path.join(a, "sim.rpt"), "+sum=" + os.path.join(a, "sim.sum"), "+nslot=%d" % n,
            "+modus=%d" % modus, "+seed=%d" % seed]
    rc, _, sek = lauf([exe] + args, os.path.join(a, "sim.log"), timeout=900)
    try:
        summe = open(os.path.join(a, "sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def zahl(summe, schl):
    m = re.search(r"\b%s=(-?\d+)(?:/(-?\d+))?(?:/(-?\d+))?" % schl, summe)
    return tuple(int(g) if g is not None else None for g in m.groups()) if m else (None, None, None)


ARTEN = (("Y", "Y je Datensymbol und Träger (Aufnahme, Schiebung, Sättigung)"),
         ("z", "z = sat18(rshr(Y·conj(H), SZ)) aller 44 Träger"),
         ("zelle", "Zellpuffer: Schreibwert und Zelle j"),
         ("zp", "Pilotsummen zp_m"),
         ("theta", "θ_m = vek(zp_m)"),
         ("rest", "Rest r_m der Phasengerade"),
         ("phi", "φ_m (Gerade bzw. Achsenabschnitt)"),
         ("c", "Dreher c_m"),
         ("zr", "gedrehte Pilotsummen zr_m"),
         ("u", "u_m der komplexen Geraden"),
         ("d", "d_m (komplex = 1 Rechenwerk, komplex = 0 CORDIC)"),
         ("p_u", "Phase von u_m (komplex = 0)"),
         ("gamma", "γ_m und Γ_m"),
         ("eq", "Einzelwerte mu, s_m, SHL, a0, b0, Δa, Δb, a, b, PD, nd, R13, R182, S0, S1, g0, g1"),
         ("a/done", "Steigung a (a_valid) und done: s_m, SHL, Stufe, Kennung"),
         ("xy", "gedrehte Zellen x, y"),
         ("G", "G = usat17(rshr(gs·Γ, 16))"),
         ("hart", "harter Index je Bit (Achse des Bits)"),
         ("schreib", "Schreibstrom des Demappers {Adresse, q} in Schreibfolge"),
         ("lesen", "Leseseite des Softwertpuffers: q je sb_idx (Decoder-Muster)"),
         ("prot", "Ablauf: Ereigniszahlen, Fehlermerker, Latenz 3, Stufe/Kennung, Fehlaufträge, Wachhund"),
         ("dec", "echter Decoder ng_ldpc_dec: Nutzbytes, Durchläufe, Merker = ldpc_fest"))


def k5_laeufe(exe, exe_dec, saetze):
    erg = {}
    for name, modus, seed, mit_dec in LAEUFE:
        ordner = os.path.join(B, name)
        n = lauf_dateien(ordner, saetze)
        rc, summe, sek = sim(exe_dec if mit_dec else exe, ordner, n, modus, seed)
        werte, fehler = zahl(summe, "werte")[0], zahl(summe, "fehler")[0]
        merke("K5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%s Schlitze, %s Werte, %s Fehler, %s Takte, %.0f s" % (n, werte, fehler, zahl(summe, "takte")[0], sek))
        for k, (kurz, text) in enumerate(ARTEN):
            if kurz == "dec" and not mit_dec:
                continue
            c, f, s = zahl(summe, "k%d" % k)
            merke("K5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        if modus == 1:
            merke("K5", "%s: Störung wirksam (fremde Aufträge, Rückstau am Softwertpuffer)" % name,
                  (zahl(summe, "fremd_cordic")[0] or 0) > 0 and (zahl(summe, "fremd_div")[0] or 0) > 0
                  and (zahl(summe, "rueckstau")[0] or 0) > 0,
                  "CORDIC %s fremd, %s Takte warten; Teiler %s fremd; Rückstau %s-mal" % (
                      zahl(summe, "fremd_cordic")[0], zahl(summe, "cq_warte")[0], zahl(summe, "fremd_div")[0],
                      zahl(summe, "rueckstau")[0]))
        erg[name] = (summe, os.path.join(ordner, "sim.rpt"))
    return erg


# ---------------------------------------------------------------------------------------------------- K6
def k6_zeit(erg, saetze):
    zeilen = [z.split()[1:] for z in open(erg["real"][1]) if z.startswith("T ")]
    if not zeilen:
        merke("K6", "Zeitbericht vorhanden", False)
        return [], None
    v = np.array([[int(a) for a in z] for z in zeilen])
    # Spalten: 0 Schlitz, 1 Qm, 2 gerade, 3 komplex, 4 zmin, 5 zmax, 6 θ max, 7 E1, 8 a, 9 done, 10 Demapper, 11 Warten, 12 gesamt
    tab = []

    def zeile(text, sel, spalte):
        w = v[sel, spalte]
        if len(w):
            tab.append((text, int(w.min()), int(w.max()), int(sel.sum())))
    alle = np.ones(len(v), dtype=bool)
    zeile("D1: letzter FFT-Wert → zp_m", alle, 4)
    zeile("D1: letzter FFT-Wert → zp_m (größter Wert je Schlitz)", alle, 5)
    zeile("D1: letzter FFT-Wert → θ_m (größter Wert je Schlitz)", alle, 6)
    for kpx in (1, 0):
        for ger in (1, 0):
            sel = (v[:, 3] == kpx) & (v[:, 2] == ger)
            zeile("E1: θ_12 → done (komplex %d, gerade %d)" % (kpx, ger), sel, 7)
    zeile("E1: letzter FFT-Wert → a_valid", alle, 8)
    for qm in (2, 4, 6, 8):
        sel = v[:, 1] == qm
        zeile("E2/E3: done → w_commit, Qm %d" % qm, sel, 10)
    zeile("Demapper wartet auf eine freie Bank", alle, 11)
    for qm in (2, 4, 6, 8):
        sel = v[:, 1] == qm
        zeile("gesamt: letzter FFT-Wert des Schlitzes → w_commit, Qm %d" % qm, sel, 12)
    ges = int(v[:, 12].max())
    merke("K6", "alles fertig vor der nächsten Belegung des Zellpuffers (2 Symbole = %d Takte)" % GRENZE, ges < GRENZE,
          "höchstens %d Takte = %.1f %% der Grenze" % (ges, 100.0 * ges / GRENZE))
    dm = {qm: int(v[v[:, 1] == qm, 10].max()) for qm in (2, 4, 6, 8) if (v[:, 1] == qm).any()}
    merke("K6", "Demapper Qm 8 ≤ 5 720 Takte (Papierentwurf)", dm.get(8, 10 ** 9) <= 5720, "%s Takte" % dm.get(8))
    merke("K6", "Demapper ohne Wartezeit im Lauf real", int(v[:, 11].max()) == 0, "%d Takte" % int(v[:, 11].max()))
    return tab, dict(ges=ges, dm=dm, z=(int(v[:, 4].min()), int(v[:, 5].max())), th=int(v[:, 6].max()),
                     e1=(int(v[:, 7].min()), int(v[:, 7].max())))


# ---------------------------------------------------------------------------------------------------- K7
MUTANTEN = (
    # Name, Modul, alt, neu (der Lauf „kurz" muss jeden Mutanten als FAIL melden)
    ("y_ohne_rundung", "ng_eq", "rbr2 <= |(xlr & rby);", "rbr2 <= 1'b0;"),
    ("z_schiebung_sz_plus1", "ng_eq", "T_Z:     ns_n = sz;", "T_Z:     ns_n = sz + 5'd1;"),
    ("pilot_ohne_vorzeichen", "ng_eq", "wire        pilv  = pil_m[pnr(n2idx)];", "wire        pilv  = 1'b0;"),
    ("zp_rundung", "ng_eq", "pac_r + pz_r + 21'sd2", "pac_r + pz_r + 21'sd1"),
    ("db_ohne_6da", "ng_eq", "b_r     <= b0 + db_n[17:0];", "b_r     <= b0 + dbr[17:0];"),
    ("g1_schiebung", "ng_eq", "T_G1:    ns_n = nd + 5'd3;", "T_G1:    ns_n = nd + 5'd2;"),
    # „R13 ohne Grenze" ist gleichwertig und daher nicht aufgeführt: bei PD = 0 liefert hnap_divu 2^24 − 1, dessen untere
    # 17 bit genau 2^17 − 1 sind; sonst ist mD ≥ 2^23 und der Quotient kleiner als 2^17
    ("r182_zaehler_n13", "ng_eq", "dq_n <= N182;", "dq_n <= N13;"),
    ("nd_bei_pd0", "ng_eq", "nd     <= (pd == 19'd0) ? 5'd1 : (5'd24 - ndc);", "nd     <= 5'd24 - ndc;"),
    ("y_ohne_ueberlauf", "ng_eq", "ovr2 <= |(xxr & ovy);", "ovr2 <= 1'b0;"),
    ("eckwert_zp_ohne_umformung", "ng_eq", "eckf = (v == 19'sd131072);", "eckf = 1'b0;"),
    ("shl_grenze_46", "ng_eq", "(shl_s > 8'sd47) ? 6'd47", "(shl_s > 8'sd47) ? 6'd46"),
    ("u0_minus_5g1", "ng_eq", "- ({{4{g1r[17]}}, g1r, 2'b00} + {{5{g1r[17]}}, g1r, 1'b0})", "- ({{4{g1r[17]}}, g1r, 2'b00} + {{6{g1r[17]}}, g1r})"),
    ("hart_groessergleich", "ng_demap_ml", "(vfe > $signed({1'b0, mt[t]}))", "(vfe >= $signed({1'b0, mt[t]}))"),
    ("g_ohne_saettigung", "ng_demap_ml", "(rg > 33'd131071) ? 17'd131071 : rg[16:0]", "rg[16:0]"),
    ("q_ohne_rundung", "ng_demap_ml", "q1rb <= |(pq & rbm);", "q1rb <= 1'b0;"),
    ("q_grenze_30", "ng_demap_ml", "((q2r > 9'sd31) ? 6'sd31", "((q2r > 9'sd30) ? 6'sd30"),
    ("pilot_14_statt_15", "ng_demap_ml", "(ci == 6'd15)", "(ci == 6'd14)"),
    ("puffer_j_bis_520", "ng_softbuf", "(aj == 10'd519)", "(aj == 10'd520)"),
    ("puffer_lesebank", "ng_softbuf", "ra <= {rb, ai, aj};", "ra <= {wb, ai, aj};"),
)


def kurz_auswahl(saetze):
    namen = ("std/rx_000", "std/rx_002", "std/rx_007", "std/rx_009", "std/rx_022", "std/rx_025", "std/folge_002/s01",
             "zusatz/d_minus12", "zusatz/d_folge", "zusatz/shl_47", "zusatz/pd_0", "zusatz/gs_max", "zusatz/g_klein",
             "zusatz/zufall_0", "zusatz/zufall_1", "zusatz/zufall_3")
    aus = []
    for n, (name, x, T) in enumerate([s for s in saetze if s[0] in namen]):
        y = dict(x)
        y["slot"] = list(x["slot"])
        y["slot"][9] = n
        y["slot"][10] = x["slot"][10]
        aus.append((name, y, T))
    return aus


def k7_mutanten(saetze):
    ordner = os.path.join(B, "kurz_mut")
    n = lauf_dateien(ordner, kurz_auswahl(saetze))
    exe, rc, sek = bau(os.path.join(ordner, "obj_dir"), os.path.join(LOG, "bau_kurz.log"))
    rc, summe, sek2 = sim(exe, ordner, n, 1, 3) if exe else (1, "", 0)
    merke("K7", "Kontrolllauf kurz ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Schlitze, %s Werte, %s Fehler" % (n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0]))
    shutil.rmtree(os.path.join(ordner, "obj_dir"), ignore_errors=True)
    for name, modul, alt, neu in MUTANTEN:
        quelle = os.path.join(RTL, modul + ".v")
        txt = open(quelle).read()
        if txt.count(alt) != 1:
            merke("K7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, modul + ".v")
        open(mq, "w").write(txt.replace(alt, neu))
        exe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {quelle: mq})
        if exe is None:
            merke("K7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(exe, ordner, n, 1, 3, aus=mdir)
        merke("K7", "Mutant %s (%s) wird erkannt" % (name, modul), summe.startswith("NG_TB_SIM FAIL") or rc2 != 0,
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- Synthese
SYNTH_TCL = r"""
# erzeugt von run_eq_demap.py: Out-of-context-Synthese und Implementierung eines Moduls (xc7z020clg400-1, 10 ns)
set ng   [lindex $argv 0]
set top  [lindex $argv 1]
set out  [lindex $argv 2]
file mkdir $out
cd $out
foreach f {schlitz_pilot.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex schlitz_ab8.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc
read_verilog [list $ng/rtl/$top.v]
read_xdc -mode out_of_context $out/takt.xdc
if {$top == "ng_softbuf"} {
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
} else {
    synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic BEOB=0
}
report_utilization -file $out/synth_util.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
report_utilization -hierarchical -file $out/impl_util_hier.rpt
report_timing_summary -max_paths 5 -file $out/impl_timing.rpt
report_timing -max_paths 40 -nworst 1 -unique_pins -sort_by slack -file $out/impl_worst40.rpt
proc zahl {filter} { return [llength [get_cells -hier -filter $filter]] }
set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
set p_int [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
set sum [open $out/summary.txt w]
puts $sum "Modul $top (BEOB = 0), xc7z020clg400-1, out of context, Takt 10,000 ns, E/A-Verzoegerung 2 ns"
puts $sum "WNS nach Synthese: [format %.3f $wns_syn] ns"
puts $sum "WNS nach Verdrahtung: [format %.3f [get_property SLACK $p]] ns ([get_property LOGIC_LEVELS $p] Logikstufen, [get_property STARTPOINT_PIN $p] -> [get_property ENDPOINT_PIN $p])"
puts $sum "WNS Register -> Register: [format %.3f [get_property SLACK $p_int]] ns ([get_property LOGIC_LEVELS $p_int] Logikstufen, [get_property STARTPOINT_PIN $p_int] -> [get_property ENDPOINT_PIN $p_int])"
puts $sum "WHS nach Verdrahtung: [format %.3f [get_property SLACK $ph]] ns"
set fh [open $out/impl_util.rpt r]
foreach zeile [split [read $fh] "\n"] {
    if {[regexp {^\| (Slice LUTs|  LUT as Logic|  LUT as Memory|Slice Registers|Block RAM Tile|  RAMB36/FIFO|  RAMB18|DSPs) } $zeile]} { puts $sum "  $zeile" }
}
close $fh
puts $sum "DSP-Zellen: [zahl {REF_NAME =~ DSP48*}], Latches (LDCE/LDPE): [zahl {REF_NAME =~ LD*}], Blockspeicher: [zahl {REF_NAME =~ RAMB*}]"
foreach c [get_cells -hier -filter {REF_NAME =~ DSP48*}] {
    puts $sum "  DSP $c: A [get_property AREG $c] B [get_property BREG $c] M [get_property MREG $c] P [get_property PREG $c]"
}
foreach c [get_cells -hier -filter {REF_NAME =~ RAMB*}] {
    puts $sum "  RAM $c: [get_property REF_NAME $c], DOA_REG [get_property DOA_REG $c], DOB_REG [get_property DOB_REG $c]"
}
close $sum
"""


def synth(m):
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    sd = os.path.join(B, "synth")
    os.makedirs(sd, exist_ok=True)
    tcl = os.path.join(sd, "synth_ooc.tcl")
    open(tcl, "w").write(SYNTH_TCL)
    out = os.path.join(sd, m)
    rc, aus, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-nolog", "-source", tcl, "-tclargs", NG, m, out],
                        os.path.join(sd, m + ".log"), cwd=sd, timeout=1800)
    try:
        s = open(os.path.join(out, "summary.txt")).read()
    except OSError:
        s = "keine Zusammenfassung (rc=%d)" % rc
    for w, _, ds in os.walk(out):
        for dn in ds:
            pf = os.path.join(w, dn)
            if os.path.getsize(pf) > 1 << 20:
                os.remove(pf)
    shutil.rmtree(os.path.join(sd, ".Xil"), ignore_errors=True)
    return "%s (%.0f s, rc %d):\n%s" % (m, sek, rc, "\n".join("  " + z for z in s.strip().splitlines()))


# ---------------------------------------------------------------------------------------------------- Bericht
def zustand_lies():
    try:
        return json.load(open(ZUSTAND))
    except (OSError, ValueError):
        return {}


def schreibe_ergebnis(z):
    pr = z.get("pruef", []) + z.get("pruef_mut", [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/eq_demap – Prüfstand ng_eq (D1, E1), ng_demap_ml (E2, E3), ng_softbuf",
              "Stand %s; Aufruf: %s (Mutanten: make mutanten, Stand %s)" % (z.get("datum", "?"), AUFRUF, z.get("datum_mut", "nicht gelaufen")),
              "Sollwerte: ng/sim/schlitz_fest.py (Satz FEST) über ng/sim/schlitz_vektoren.py und teilmodell(); Bestand aus "
              "fpga/rtl unverändert (hnap_cordic, hnap_divu).", "",
              "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-66s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands; kN = Prüfungen/Fehler/erster Schlitz je Art in der Reihenfolge von ARTEN)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Fälle (Reihenfolge im Lauf)"] + ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Erreichte Wertebereiche über alle Fälle"] + ["  " + t for t in z.get("abdeckung", [])]
    zeilen += ["", "Zeiten im Lauf real (Takte bei 100 MHz; Datensymbole im Abstand 8 704; min … max über die Schlitze)"]
    for text, a, b, nn in z.get("zeit", []):
        zeilen.append("  %-66s %6d … %6d  (%d Schlitze)" % (text, a, b, nn))
    g = z.get("zeit_ges")
    if g:
        zeilen.append("  Papierentwurf (ng/fpga/schlitz_architektur.md:8): Datensymbol ≈ 1 030 einschließlich Lader und FFT "
                      "(937, ng/tb/ref_est), Phasengerade ≈ 1 550, Demapper ≤ 5 720")
        zeilen.append("  Grenze: alles fertig vor 2 Symbolen = %d Takte nach dem letzten FFT-Wert; gemessen höchstens %d" % (GRENZE, g["ges"]))
    zeilen += ["", "Synthese (make synth MODUL=…; Vivado 2022.2, out of context, BEOB = 0)"]
    sy = z.get("synth", {})
    zeilen += [sy[m] for m in MODULE if m in sy] or ["  nicht gelaufen"]
    zeilen += ["", "NG_TB_RESULT eq_demap %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    shutil.rmtree(VEK, ignore_errors=True)
    for w, ds, fs in os.walk(B):
        for dn in list(ds):
            if dn == "obj_dir":
                shutil.rmtree(os.path.join(w, dn), ignore_errors=True)
        for fn in fs:
            pf = os.path.join(w, fn)
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)


def main():
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    if "--synth" in sys.argv:
        m = sys.argv[sys.argv.index("--synth") + 1]
        z.setdefault("synth", {})[m] = synth(m)
        json.dump(z, open(ZUSTAND, "w"), indent=1)
        print(schreibe_ergebnis(z))
        aufraeumen()
        return 0
    if "--mutanten" in sys.argv:
        k3_vektoren_stumm = k3_vektoren()
        del pruef[:]
        k7_mutanten(k3_vektoren_stumm)
        z["pruef_mut"] = list(pruef)
        z["datum_mut"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        json.dump(z, open(ZUSTAND, "w"), indent=1)
        zeile = schreibe_ergebnis(z)
        aufraeumen()
        print(zeile)
        return 0 if " PASS " in zeile else 1
    k1_lint()
    k2_tafeln()
    saetze = k3_vektoren()
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
    merke("K4", "Verilator-Bau tb_eq_demap", exe is not None, "rc=%d, %.0f s" % (rc, sek))
    exe_dec, rc, sek = bau(os.path.join(B, "obj_dec", "obj_dir"), os.path.join(LOG, "bau_dec.log"), mit_dec=True)
    merke("K4", "Verilator-Bau tb_eq_demap mit ng_ldpc_dec (+define+MIT_DEC)", exe_dec is not None, "rc=%d, %.0f s" % (rc, sek))
    laeufe, tab, ges = {}, [], None
    if exe and exe_dec:
        erg = k5_laeufe(exe, exe_dec, saetze)
        laeufe = {k: v[0] for k, v in erg.items()}
        tab, ges = k6_zeit(erg, saetze)
    z.update(datum=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), pruef=pruef, laeufe=laeufe, zeit=tab,
             zeit_ges=ges, abdeckung=abdeckung(saetze),
             faelle=["%3d %-22s Stufe %2d Qm %d gerade %d komplex %d" % (x["slot"][10], name, x["nr"], x["qm"], x["ger"],
                                                                         x["kpx"]) for name, x, _ in saetze])
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
