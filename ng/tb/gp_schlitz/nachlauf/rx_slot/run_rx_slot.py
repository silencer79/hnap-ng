#!/usr/bin/env python3
"""run_rx_slot.py – Prüfstand des ganzen Empfängers des HNAP-NG-Datenschlitzes (ng/rtl/ng_rx_slot.v mit ng_ref_est,
ng_wiener, ng_eq, ng_demap_ml, ng_softbuf; unverändert aus fpga/rtl: hnap_rx_ringbuf, hnap_rx_load, hnap_nco,
hnap_fft64, hnap_cordic, hnap_divu).

Aufruf (schwere Läufe nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot all
      (= python3 ng/tb/rx_slot/run_rx_slot.py; Verilator mit -j 4, Läufe nacheinander, danach Mutanten)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot synth
      (= run_rx_slot.py --synth: Vivado 2022.2, ng_rx_slot out of context mit BEOB = 0, Synthese + Implementierung
       bei 10 ns; trägt das Ergebnis in den Abschnitt „Synthese" von ergebnis.txt ein; make synth_physopt = derselbe
       Ablauf mit phys_opt_design nach dem Platzieren)
  python3 run_rx_slot.py --ohne-mutanten   lässt K7 weg

Sollwerte: ausschließlich aus dem Festkommamodell ng/sim/schlitz_fest.py (Satz FEST). Der Standardsatz kommt aus
ng/sim/schlitz_vektoren.py (Startwert 1); jeder Fall wird aus seinen Dateien (Strom, Kontext, Schalter) mit
schlitz_fest.empfange neu gerechnet und mit allen Vektordateien des Falls verglichen. Dazu eigene Fälle über dasselbe
Modell: Zusatzfälle am Rand der Wertebereiche, Schlitze im kleinsten Abstand (unmittelbar aufeinander, 952
Abtastwerte) mit Kontextkette, Fehlerfälle (Rückstau am Softwertpuffer, verspäteter Auftrag).
Alle Schlitze eines Laufs liegen in einem lückenlosen Abtaststrom, der im echten Zeitmaß eingespeist wird.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall auf ng_rx_slot (mit allen Teilmodulen): keine Meldung (BEOB = 1) bzw. keine Meldung
      aus ng_rx_slot.v (BEOB = 0)
  K2  Tafeln (schlitz_rom.py --pruefe), ROM-Dateien vorhanden, Rückstaugrenze passt zur Reserve des Ringpuffers
  K3  Vektoren: Standardsatz = ergebnis/schlitz_fest_vektoren.log; Modell = alle Vektordateien je Schlitz;
      Kontextkette der Folgen; eigene Fälle
  K4  Verilator-Bau tb_rx_slot.v
  K5  Läufe (LAEUFE): Summenzeile PASS und je Vergleichsart 0 Fehler
  K6  Zeit: Takte je Abschnitt aus den Läufen ohne Störung, Zeitverträge des Papierentwurfs
      (ng/fpga/schlitz_architektur.md §2) mit Reserve bei 128 und bei 390/391 Takten je Abtastwert
  K7  Mutanten in ng_rx_slot.v: der zugehörige Kurzlauf muss jeden als FAIL melden
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT rx_slot PASS checks=<n> failed=0  (bzw. FAIL).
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
TB = os.path.join(HERE, "tb_rx_slot.v")
HUELLE = os.path.join(RTL, "ng_rx_slot.v")
NEU = [os.path.join(RTL, m + ".v") for m in ("ng_rx_slot", "ng_ref_est", "ng_wiener", "ng_eq", "ng_demap_ml",
                                             "ng_softbuf")]
BESTAND = [os.path.join(FPGA, "rtl", m + ".v") for m in ("hnap_rx_ringbuf", "hnap_rx_load", "hnap_nco", "hnap_fft64",
                                                        "hnap_cordic", "hnap_divu")]
ROMS = {"SIN_FILE": os.path.join(FPGA, "rtl", "rom", "sin1024.hex"),
        "TW_FILE": os.path.join(FPGA, "rtl", "rom", "twiddle64.hex"),
        "REF_FILE": os.path.join(ROM, "schlitz_ref.hex"), "VT_FILE": os.path.join(ROM, "schlitz_vt.hex"),
        "V_FILE": os.path.join(ROM, "schlitz_v.hex"), "W64_FILE": os.path.join(ROM, "schlitz_w64.hex"),
        "PIL_FILE": os.path.join(ROM, "schlitz_pilot.hex"), "AB2_FILE": os.path.join(ROM, "schlitz_ab2.hex"),
        "AB4_FILE": os.path.join(ROM, "schlitz_ab4.hex"), "AB6_FILE": os.path.join(ROM, "schlitz_ab6.hex"),
        "AB8_FILE": os.path.join(ROM, "schlitz_ab8.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot all"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM = 68
SYM_MIN = SYM * CPS_MIN            # 8 704 Takte: kleinste Symbolzeit
RING_RESERVE = 192                 # fpga/docs/ARCHITEKTUR.md:674-675
STAU = 128                         # Parameter STAU von ng_rx_slot (Vorgabe)
JOBS = 4
MAXSLOT = 256
NSL = 32
NS = 13920
B_EQ, B_X = 824, 13056
O_ROH, O_FFT, O_Y0, O_HG, O_HGM, O_HGP, O_HP, O_H, O_GK, O_GS, O_KHG = 40, 168, 296, 384, 428, 472, 516, 604, 692, 736, 780
OE = dict(Y=0, Z=572, ZEL=1144, ZP=1664, TH=1677, REST=1690, PHI=1703, C=1716, ZR=1729, U=1742, D=1755, PU=1768,
          GA=1781, GG=1794, EQ=1807, XY=1828, G=2348, HA=2868, SW=3388, SE=7548)
O_XD, O_EXP, O_SNR = 0, 832, 846
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import schlitz_fest as sf         # noqa: E402
import schlitz_vektoren as sv     # noqa: E402
import stufen                     # noqa: E402
from qam import QAM               # noqa: E402
from schlitz import RAND, kanal   # noqa: E402

SKALARE = sv.REF_FELDER
EQ_FELDER = sv.EQ_FELDER
VORGABE = dict(mitteln=1, sh_max=2, gerade=1, komplex=1)
pruef = []                         # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-70s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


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


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


def w18(x):
    """Umlauf auf 18 bit wie der Kontextspeicher (ng_ref_est kout_hg, schlitz_vektoren.paar mit w = 18)"""
    return ((int(x) + (1 << 17)) & ((1 << 18) - 1)) - (1 << 17)


def p18(a, b):
    return ((int(a) & 0x3FFFF) << 18) | (int(b) & 0x3FFFF)


def p19(a, b):
    return ((int(a) & 0x7FFFF) << 19) | (int(b) & 0x7FFFF)


# ---------------------------------------------------------------------------------------------------- Modell
def ktx_kopie_w18(k):
    """Kontext, wie ihn der Speicher weitergibt: hg auf 18 bit umlaufend (im Modell kann hg = +2^17 werden)"""
    k2 = k.kopie()
    k2.hgr = np.array([[w18(v) for v in k.hgr[0]]], dtype=np.int64)
    k2.hgi = np.array([[w18(v) for v in k.hgi[0]]], dtype=np.int64)
    return k2


def rechne(sr, si, n0, nr, ktx, sch, bis="E3"):
    qm = stufen.groessen(nr)[0]
    return sf.empfange(np.asarray(sr, dtype=np.int64)[None], np.asarray(si, dtype=np.int64)[None], n0, qm, ktx,
                       mitteln=sch["mitteln"], sh_max=sch["sh_max"], gerade=sch["gerade"], komplex=sch["komplex"],
                       bis=bis)


def soll_worte(Z, nr):
    """Soll-Datensatz eines Schlitzes (NS Worte) aus dem Ergebnis von schlitz_fest.empfange (bis „E3"; bis „R8" für
    einen Schlitz, der im Rückstau abgebrochen wird: nur Referenzteil). Z = None: alles 0 (nichts geprüft)."""
    s = [0] * NS
    if Z is None:
        return s
    qm, _, E = stufen.groessen(nr)
    g = lambda f: Z[f][0]
    # ------------------------------------------------ Referenzteil (Aufbau wie ng/tb/ref_est)
    for i, f in enumerate(SKALARE):
        s[i] = int(g(f))
    s[26], s[27], s[28] = int(Z["e"][0, 0]), int(g("nh")), int(g("SZ"))
    if "ktx" in Z:
        kz = Z["ktx"]
        s[29:35] = [int(kz.n[0]), int(kz.dtheta[0]), int(kz.e[0]), int(kz.nn[0]), int(kz.cfr[0]), int(kz.cfi[0])]
        khr, khi = kz.hgr[0], kz.hgi[0]
    else:                                             # Abbruch vor E1: n und dtheta setzt ng_rx_slot (nicht verglichen)
        s[29:35] = [0, 0, int(Z["e"][0, 0]), int(g("nn")), int(g("cf_r")), int(g("cf_i"))]
        khr, khi = g("hg_r"), g("hg_i")

    def paare(o, r, i):
        for n, (x, y) in enumerate(zip(r, i)):
            s[o + 2 * n], s[o + 2 * n + 1] = int(x), int(y)
    paare(O_ROH, g("roh_r"), g("roh_i"))
    paare(O_FFT, g("X0r"), g("X0i"))
    paare(O_Y0, g("Y0r"), g("Y0i"))
    paare(O_HG, g("Hg_r"), g("Hg_i"))
    paare(O_HGM, g("hg_r"), g("hg_i"))
    paare(O_HGP, g("Hgp_r"), g("Hgp_i"))
    paare(O_HP, g("Hp_r"), g("Hp_i"))
    paare(O_H, g("H_r"), g("H_i"))
    for n in range(44):
        s[O_GK + n], s[O_GS + n] = int(g("gk")[n]), int(g("gs")[n])
    paare(O_KHG, [w18(v) for v in khr], [w18(v) for v in khi])
    # ------------------------------------------------ FFT-Ausgang der Datensymbole, Blockexponenten, Mantissen
    for m in range(13):
        for f in range(64):
            s[B_X + O_XD + 64 * m + f] = ((int(Z["Xr"][0, m, f]) & 0xFFFFFF) << 24) | (int(Z["Xi"][0, m, f]) & 0xFFFFFF)
    for n in range(14):
        s[B_X + O_EXP + n] = int(Z["e"][0, n])
    ph, nn = int(g("PH")), int(g("nn"))
    sh = max(0, (ph | nn).bit_length() - 16)
    s[B_X + O_SNR: B_X + O_SNR + 3] = [ph >> sh, nn >> sh, sh]
    if "soft" not in Z:
        return s
    # ------------------------------------------------ Entzerrer und Demapper (Aufbau wie ng/tb/eq_demap)
    o = lambda n: B_EQ + OE[n]
    for m in range(13):
        for i in range(44):
            s[o("Y") + 44 * m + i] = p18(g("Yr")[m, i], g("Yi")[m, i])
            s[o("Z") + 44 * m + i] = p18(g("z_r")[m, i], g("z_i")[m, i])
        s[o("ZP") + m] = p19(g("zp_r")[m], g("zp_i")[m])          # zp s19 (bis +2^17, im Modell ungesättigt)
        s[o("TH") + m] = int(g("th")[m])
        s[o("REST") + m] = int(g("rest")[m])
        s[o("PHI") + m] = int(g("phi")[m])
        s[o("C") + m] = p18(g("c_r")[m], g("c_i")[m])
        s[o("ZR") + m] = p18(g("zr_r")[m], g("zr_i")[m])
        s[o("U") + m] = p18(g("u_r")[m], g("u_i")[m])
        s[o("D") + m] = p18(g("d_r")[m], g("d_i")[m])
        s[o("PU") + m] = int(g("p_u")[m])
        s[o("GA") + m] = int(g("gamma")[m])
        s[o("GG") + m] = int(g("Gamma")[m])
    for j in range(520):
        s[o("ZEL") + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        s[o("XY") + j] = p18(g("x")[j], g("y")[j])
        s[o("G") + j] = int(g("G")[j])
        s[o("HA") + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for n, f in enumerate(EQ_FELDER):
        s[o("EQ") + n] = int(Z[f][0])
    soft = g("soft")
    n = 0
    for j in range(520):
        for i in range(qm):
            s[o("SW") + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[i * 520 + j]) & 0x3F)
            n += 1
    for n in range(E):
        s[o("SE") + n] = int(soft[n])
    return s


def neuer_schlitz(name, nr, n0, sch, ktx, Z, kette=0, erw=0, jobzeit=None):
    """Ein Schlitz im Lauf. n0: Index des Schlitzbeginns im Strom seines Stromstücks; ktx: Kontext ein (auch bei
    kette = 1, dort nur zur Auskunft); jobzeit: Auftragszeit als Index im Stromstück (None = n0)"""
    qm, _, E = stufen.groessen(nr)
    return dict(name=name, nr=nr, qm=qm, E=E, n0=n0, sch=dict(sch), ktx=ktx, Z=Z, kette=kette, erw=erw,
                jobzeit=n0 if jobzeit is None else jobzeit, soll=soll_worte(Z if erw != 1 else None, nr))


# ---------------------------------------------------------------------------------------------------- Vektoren
DATEIEN_PAAR = (("roh.hex", "roh_r", "roh_i", 16), ("y0.hex", "Y0r", "Y0i", 18), ("hg.hex", "Hg_r", "Hg_i", 18),
                ("hgm.hex", "hg_r", "hg_i", 18), ("hgp.hex", "Hgp_r", "Hgp_i", 18), ("hp.hex", "Hp_r", "Hp_i", 18),
                ("h.hex", "H_r", "H_i", 18), ("y.hex", "Yr", "Yi", 18), ("z.hex", "z_r", "z_i", 18),
                ("zelle.hex", "zelle_r", "zelle_i", 18), ("zp.hex", "zp_r", "zp_i", 18), ("c.hex", "c_r", "c_i", 18),
                ("zr.hex", "zr_r", "zr_i", 18), ("u.hex", "u_r", "u_i", 18), ("d.hex", "d_r", "d_i", 18),
                ("xy.hex", "x", "y", 18))


def vergleiche_dateien(d, Z, qm):
    """Alle Vektordateien eines Empfängerfalls (ng/sim/schlitz_vektoren.py, Kopf „Dateiformat") gegen das Modell"""
    p = lambda n: os.path.join(d, n)
    g = lambda f: Z[f][0]
    abw = []

    def um(v, w):                                     # Umlauf auf w bit wie die Datei
        v = np.asarray(v, dtype=np.int64).ravel() & ((1 << w) - 1)
        return np.where(v >> (w - 1), v - (1 << w), v)
    for datei, fr, fi, w in DATEIEN_PAAR:
        r, i = sv.lies_paar(p(datei), w)
        if not (np.array_equal(r, um(g(fr), w)) and np.array_equal(i, um(g(fi), w))):
            abw.append(datei)
    fr_, fi_ = sv.lies_paar(p("fft.hex"), 24)
    if not (np.array_equal(fr_, np.concatenate([g("X0r"), g("Xr").ravel()]))
            and np.array_equal(fi_, np.concatenate([g("X0i"), g("Xi").ravel()]))):
        abw.append("fft.hex")
    if sv.lies(p("ref.hex"), 64) != [int(g(f)) for f in SKALARE]:
        abw.append("ref.hex")
    if sv.lies(p("exp.hex")) != [int(v) for v in Z["e"][0]]:
        abw.append("exp.hex")
    if sv.lies(p("gk.hex")) != [int(v) for v in g("gk")] or sv.lies(p("gs.hex")) != [int(v) for v in g("gs")]:
        abw.append("gk/gs.hex")
    if sv.lies(p("wien.hex"), 64) != [int(g("nh")), int(g("SZ"))]:
        abw.append("wien.hex")
    if sv.lies(p("eq.hex"), 64) != [int(Z[f][0]) for f in EQ_FELDER]:
        abw.append("eq.hex")
    if sv.lies(p("sym.hex"), 64) != [v for m in range(13) for v in [int(g(f)[m]) for f in sv.SYM_FELDER] + [0]]:
        abw.append("sym.hex")
    if sv.lies(p("g.hex")) != [int(v) for v in g("G")]:
        abw.append("g.hex")
    if sv.lies(p("hart.hex")) != [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]:
        abw.append("hart.hex")
    soft = g("soft")
    if sv.lies(p("soft_e.hex"), 6) != [int(v) for v in soft]:
        abw.append("soft_e.hex")
    if sv.lies(p("soft_schreib.hex")) != [(sf.pufferadresse(i, j) << 6) | (int(soft[i * 520 + j]) & 0x3F)
                                         for j in range(520) for i in range(qm)]:
        abw.append("soft_schreib.hex")
    ka = sv.ktx_lies(d, "ktx_aus")
    kz = Z["ktx"]
    for f in ("n", "dtheta", "e", "nn", "cfr", "cfi"):
        if int(getattr(ka, f)[0]) != int(getattr(kz, f)[0]):
            abw.append("ktx_aus." + f)
    if not (np.array_equal(ka.hgr[0], [w18(v) for v in kz.hgr[0]]) and np.array_equal(ka.hgi[0], [w18(v) for v in kz.hgi[0]])):
        abw.append("ktx_aus_hg")
    return abw


def std_stroeme(std):
    """Standardsatz: je Fall ein Stromstück mit einem Schlitz; Folgen als Kette über den Kontext des Prüflings"""
    ordner = sorted(os.path.join(std, d) for d in os.listdir(std) if d.startswith("rx_"))
    for f in sorted(d for d in os.listdir(std) if d.startswith("folge_")):
        fo = os.path.join(std, f)
        ordner += [os.path.join(fo, s) for s in sorted(os.listdir(fo)) if s.startswith("s")]
    stroeme, abw_alle, n_kette, n_verst, kette_ok = [], [], 0, 0, True
    vor = None
    for d in ordner:
        name = "std/" + os.path.relpath(d, std)
        info = sv.lies(os.path.join(d, "info.hex"), 64)
        sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
        ke = sv.ktx_lies(d, "ktx_ein")
        sch = dict(mitteln=info[6], sh_max=info[7], gerade=info[8], komplex=info[9])
        Z = rechne(sr, si, info[3], info[0], ke, sch)
        abw_alle += ["%s: %s" % (name, x) for x in vergleiche_dateien(d, Z, info[1])]
        kette = 0
        teile = name.split("/")
        if len(teile) == 3 and vor is not None and vor[0] == teile[1]:
            # Folgeschlitz: Kontext ein = Kontext aus des Vorgängers (Dateien), außer nach der Verstellung
            n_kette += 1
            ka = vor[1]
            gleich = all(int(getattr(ka, f)[0]) == int(getattr(ke, f)[0]) for f in ("n", "e", "nn", "cfr", "cfi")) \
                and np.array_equal(ka.hgr, ke.hgr) and np.array_equal(ka.hgi, ke.hgi)
            dd = int(sf.wrap(np.int64(ke.dtheta[0] - ka.dtheta[0]), 32))
            if dd != 0:
                n_verst += 1
                gleich &= name == "std/folge_004/s04" and dd == int(round((1 << 32) / sf.SYM))
            else:
                kette = 1
            kette_ok &= gleich
        vor = (teile[1], sv.ktx_lies(d, "ktx_aus")) if len(teile) == 3 else None
        stroeme.append(dict(name=name, sr=sr, si=si, slots=[neuer_schlitz(name, info[0], info[3], sch, ke, Z, kette)]))
    return stroeme, abw_alle, (n_kette, n_verst, kette_ok)


def zusatz_stroeme():
    """Fälle am Rand der Wertebereiche des Referenzteils (wie die Zusatzfälle von ng/tb/ref_est, hier über den ganzen
    Empfänger): Eckwert Hg = +2^17, Sättigung von nnA und hgA, negatives de, Grobaufsicht verloren, sh_max = 0"""
    rng = np.random.default_rng(20261127)
    aus = []

    def ktx(n, dtheta, e, nn, cfr, cfi, hgr, hgi):
        k = sf.Kontext(1)
        k.n[0], k.dtheta[0], k.e[0], k.nn[0], k.cfr[0], k.cfi[0] = n, sf.wrap(np.int64(dtheta), 32), e, nn, cfr, cfi
        k.hgr[0], k.hgi[0] = np.asarray(hgr, dtype=np.int64), np.asarray(hgi, dtype=np.int64)
        return k

    def zuf_hg():
        r = rng.integers(-(1 << 17), 1 << 17, sf.NG)
        i = rng.integers(-(1 << 17), 1 << 17, sf.NG)
        r[0], i[0], r[5], i[5] = -(1 << 17), (1 << 17) - 1, (1 << 17) - 1, -(1 << 17)
        return r, i

    def hz(f):
        return int(round(f / sf.FS * 4294967296.0))

    def neu(name, nr, sr, si, n0, k, sch_):
        sch = dict(VORGABE, **sch_)
        Z = rechne(sr, si, n0, nr, k, sch)
        aus.append(dict(name=name, sr=sr, si=si, slots=[neuer_schlitz(name, nr, n0, sch, k, Z)]))
        return Z
    # Z0: Ton auf Träger −16 (REF = −1 + j) mit Phase 135° am FFT-Ausgang → Y0 = (−2^17, 2^17 − 1), Hg_r = +2^17
    n0, L, kt, A = 40, 1100, -16, 20000.0
    t = np.arange(L)
    x = A * np.exp(1j * (2 * np.pi * kt * t / 64.0 + 0.75 * np.pi - 2 * np.pi * kt * (n0 + 2) / 64.0))
    x += 3000.0 * np.exp(1j * (2 * np.pi * (kt + 2) * t / 64.0 + 0.3))
    sr = np.clip(np.round(x.real), -32768, 32767).astype(np.int64)
    si = np.clip(np.round(x.imag), -32768, 32767).astype(np.int64)
    Z = neu("zusatz/ton_ecke", 2, sr, si, n0, sf.Kontext(1), {})
    ecke = int((Z["Hg_r"] == (1 << 17)).sum() + (Z["Hg_i"] == (1 << 17)).sum())
    # Z1: derselbe Strom mit dem Kontext aus von Z0, wie der Speicher ihn liefert (hg auf 18 bit umlaufend)
    neu("zusatz/ton_ecke_mittel", 2, sr, si, n0, ktx_kopie_w18(Z["ktx"]), {})
    # Z2: Signal 30 dB unter Nennpegel (e_ref > ktx_e): nnA und hgA sättigen; Grobaufsicht mit cf am Rand
    bits, sr, si, n0 = sv.kette(rng, 7, 20.0, -30.0, 0, 150.0, None, 33)
    hr, hi = zuf_hg()
    neu("zusatz/pegel_m30", 7, sr, si, n0, ktx(4, hz(150.0), 0, (1 << 39) + 12345, -(1 << 23), (1 << 23) - 1, hr, hi),
        {"sh_max": 3})
    # Z3: negatives de (ktx_e 14), nn = 2^40 − 1, n = 15
    bits, sr, si, n0 = sv.kette(rng, 10, 22.0, 0.0, 0, -200.0, None, 12)
    hr, hi = zuf_hg()
    neu("zusatz/de_negativ", 10, sr, si, n0, ktx(15, hz(-200.0), 14, (1 << 40) - 1, 1234, -4321, hr, hi), {"sh_max": 3})
    # Z4: Grobaufsicht schlägt an (cf = −2^23 gegen positive Korrelation)
    bits, sr, si, n0 = sv.kette(rng, 2, 15.0, 0.0, 0, 50.0, None, 20)
    Z4 = neu("zusatz/verloren", 2, sr, si, n0, ktx(2, hz(50.0), 0, 10 ** 9, -(1 << 23), 0, np.zeros(sf.NG), np.zeros(sf.NG)), {})
    # Z5: sh_max = 0 (Gewicht 1)
    bits, sr, si, n0 = sv.kette(rng, 12, 28.0, 0.0, 0, 80.0, None, 9)
    hr, hi = zuf_hg()
    neu("zusatz/sh_max_0", 12, sr, si, n0, ktx(5, hz(80.0), 0, 3 * 10 ** 9, 5000, 6000, hr, hi), {"sh_max": 0})
    return aus, ecke, int(Z4["verloren"][0])


def mehrfach_strom(rng, nrn, esn0, cfo, pegel=0.0):
    """Mehrere Schlitze unmittelbar hintereinander (952 Abtastwerte Abstand) in einem Strom: Gleitkomma-Sender je
    Schlitz, gemeinsamer Kanal (Ablage, Rauschen) → (sr, si, n0 je Schlitz)"""
    x = []
    for nr in nrn:
        kd = sf.kode(nr)
        bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
        x.append(sv.SL.sende(QAM(kd.qm).moduliere(kd.sende_f(kd.kodiere(bits[None, :]), 0)))[0])
    r, _ = kanal(np.concatenate(x)[None, :], rng, esn0, cfo_hz=cfo, rueck=sv.SL.rueck, n_seite=stufen.N_SEITE)
    sr, si = sf.strom_aus_gleit(r, pegel)
    return sr[0], si[0], [RAND + 952 * i for i in range(len(nrn))]


def kette_schlitze(name, sr, si, nrn, n0s, sch, kette=1):
    """Schlitze eines Stroms mit Kontextkette (kette = 1: Kontext aus dem Prüfling) bzw. je ohne Vorwissen"""
    k = sf.Kontext(1)
    slots = []
    for i, (nr, n0) in enumerate(zip(nrn, n0s)):
        Z = rechne(sr, si, n0, nr, k, sch)
        slots.append(neuer_schlitz("%s/%d" % (name, i), nr, n0, sch, k, Z, kette if i else 0))
        k = ktx_kopie_w18(Z["ktx"]) if kette else sf.Kontext(1)
    return slots


def nachbar_stroeme():
    """Schlitze im kleinsten Abstand (unmittelbar aufeinander): Kontextkette, längster Demapper (256QAM) vor dem
    nächsten Referenzsymbol, längste Phasenrechnung (komplex = 0, gerade = 0)"""
    rng = np.random.default_rng([4244, 3])
    aus = []
    for name, nrn, esn0, cfo, sch_, kette in (("nachbar/kette", (14, 0, 10, 5, 13, 14), 27.0, 180.0, {}, 1),
                                              ("nachbar/phase", (12, 14, 8), 28.0, -250.0, {"komplex": 0, "gerade": 0}, 1),
                                              ("nachbar/einzeln", (10, 2, 14), 24.0, 60.0, {"mitteln": 0}, 0)):
        sr, si, n0s = mehrfach_strom(rng, nrn, esn0, cfo)
        aus.append(dict(name=name, sr=sr, si=si, slots=kette_schlitze(name, sr, si, nrn, n0s, dict(VORGABE, **sch_), kette)))
    return aus


def fehler_stroeme():
    """Fehlerfälle: (a) Rückstau – der Leser steht, beide Bänke laufen voll, der Demapper des dritten Schlitzes
    wartet, der vierte bekommt ng_eq nicht und wird abgebrochen; danach liest der Leser wieder, die Kette läuft mit dem
    zurückgesetzten Kontext weiter. (b) verspäteter Auftrag – das Referenzfenster ist im Ringpuffer schon
    überschrieben (Fensterfehler), der Schlitz wird verworfen; der nächste Schlitz läuft normal."""
    rng = np.random.default_rng([4245, 5])
    aus = []
    # (a)
    nrn = (12, 12, 13, 12, 5, 14)
    sr, si, n0s = mehrfach_strom(rng, nrn, 30.0, 120.0)
    sch = dict(VORGABE)
    k = sf.Kontext(1)
    slots = []
    for i, (nr, n0) in enumerate(zip(nrn, n0s)):
        if i == 3:
            Z = rechne(sr, si, n0, nr, k, sch, bis="R8")
            slots.append(neuer_schlitz("stau/%d" % i, nr, n0, sch, k, Z, 1, erw=2))
            k2 = sf.Kontext(1)                          # nach dem Abbruch: n = 0, dtheta = ktx_dtheta des Auftrags
            k2.dtheta = k.dtheta.copy()
            k2.e, k2.nn, k2.cfr, k2.cfi = Z["e"][:, 0].copy(), Z["nn"].copy(), Z["cf_r"].copy(), Z["cf_i"].copy()
            k2.hgr, k2.hgi = Z["hg_r"].copy(), Z["hg_i"].copy()
            k = ktx_kopie_w18(k2)
        else:
            Z = rechne(sr, si, n0, nr, k, sch)
            slots.append(neuer_schlitz("stau/%d" % i, nr, n0, sch, k, Z, 1 if i else 0))
            k = ktx_kopie_w18(Z["ktx"])
    aus.append(dict(name="stau", sr=sr, si=si, slots=slots, lesestop=0, lesestart=n0s[3] + 500))
    # (b)
    nrn = (10, 7)
    sr, si, n0s = mehrfach_strom(rng, nrn, 26.0, -90.0)
    pause = 600
    sr = np.concatenate([sr[:n0s[1]], np.zeros(pause, dtype=np.int64), sr[n0s[1]:]])
    si = np.concatenate([si[:n0s[1]], np.zeros(pause, dtype=np.int64), si[n0s[1]:]])
    n1 = n0s[1] + pause
    Z1 = rechne(sr, si, n1, nrn[1], sf.Kontext(1), sch)
    aus.append(dict(name="spaet", sr=sr, si=si, slots=[
        neuer_schlitz("spaet/0", nrn[0], n0s[0], sch, sf.Kontext(1), None, 0, erw=1, jobzeit=n0s[0] + 65 + 215),
        neuer_schlitz("spaet/1", nrn[1], n1, sch, sf.Kontext(1), Z1, 0)]))
    return aus


def reset_stroeme():
    """Reset mitten im Schlitz (während Lader und FFT eines Datensymbols laufen): der Schlitz geht verloren; danach ein
    Auftrag mit der unbelegten Stufe 15 (job_err, kein Schlitz) und ein gewöhnlicher Schlitz"""
    rng = np.random.default_rng([4247, 9])
    nrn = (7, 10, 14)
    sr, si, n0s = mehrfach_strom(rng, nrn, 27.0, 100.0)
    sch = dict(VORGABE)
    k0 = sf.Kontext(1)
    slots = [neuer_schlitz("reset/0", nrn[0], n0s[0], sch, k0, rechne(sr, si, n0s[0], nrn[0], k0, sch)),
             neuer_schlitz("reset/1", nrn[1], n0s[1], sch, k0, rechne(sr, si, n0s[1], nrn[1], k0, sch), erw=3),
             dict(name="reset/stufe15", nr=15, qm=2, E=1040, n0=n0s[1] + 700, sch=sch, ktx=k0, Z=None, kette=0, erw=3,
                  jobzeit=n0s[1] + 700, soll=[0] * NS),
             neuer_schlitz("reset/3", nrn[2], n0s[2], sch, k0, rechne(sr, si, n0s[2], nrn[2], k0, sch))]
    return [dict(name="reset", sr=sr, si=si, slots=slots, rstidx=n0s[1] + 68 * 6 + 65 + 3)]


def schreibe_satz(ordner, stroeme, vorlauf=64):
    """slots.hex, strom.hex, kin.hex, soll.hex eines Laufs. → Auskunft (Schlitzliste, Zahl der Abtastwerte, Leserpause)"""
    os.makedirs(ordner, exist_ok=True)
    slots, kin, soll = [], [], []
    strom = [0] * vorlauf
    liste = []
    pause = (0, 0)
    rstidx = 0
    for st in stroeme:
        off = len(strom)
        if "rstidx" in st:
            rstidx = off + st["rstidx"]
        strom += [((int(r) & 0xFFFF) << 16) | (int(i) & 0xFFFF) for r, i in zip(st["sr"], st["si"])]
        if "lesestart" in st:
            pause = (off + st["lesestop"], off + st["lesestart"])
        for x in st["slots"]:
            k, sch = x["ktx"], x["sch"]
            w = [x["nr"], x["qm"], x["E"], off + x["n0"], sch["mitteln"], sch["sh_max"], sch["gerade"], sch["komplex"],
                 int(k.n[0]), int(k.dtheta[0]) & 0xFFFFFFFF, int(k.e[0]), int(k.nn[0]), int(k.cfr[0]) & 0xFFFFFF,
                 int(k.cfi[0]) & 0xFFFFFF, x["kette"], x["erw"], off + x["jobzeit"], len(liste)] + [0] * (NSL - 18)
            slots += w
            kin += [p18(r, i) for r, i in zip(k.hgr[0], k.hgi[0])]
            soll += x["soll"]
            liste.append(x)
    strom += [0] * 400                                 # Nachlauf, damit der letzte Schlitz zu Ende läuft
    p = lambda n: os.path.join(ordner, n)
    open(p("slots.hex"), "w").write(hex64(slots))
    open(p("kin.hex"), "w").write("".join("%09X\n" % v for v in kin))
    open(p("soll.hex"), "w").write(hex64(soll))
    open(p("strom.hex"), "w").write("".join("%08X\n" % v for v in strom))
    assert len(liste) <= MAXSLOT
    return dict(ordner=ordner, liste=liste, nstrom=len(strom), pause=pause, rstidx=rstidx)


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for beob in (1, 0):
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-GBEOB=%d" % beob, "--top-module", "ng_rx_slot"] + NEU + BESTAND,
                          os.path.join(LOG, "lint_beob%d.log" % beob))
        if beob:
            merke("K1", "lint ng_rx_slot mit allen Teilmodulen, BEOB = 1 (verilator -Wall)", rc == 0 and aus.strip() == "",
                  "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))
        else:
            eig = [z for z in aus.splitlines() if "ng_rx_slot.v" in z]
            fehler = [z for z in aus.splitlines() if z.startswith("%Error") and "Exiting due to" not in z]
            merke("K1", "lint BEOB = 0: keine Meldung aus ng_rx_slot.v", not eig and not fehler,
                  "%d Zeilen aus ng_rx_slot.v; %d Warnungen der Teilmodule (unbenutzte Beobachtungsregister)"
                  % (len(eig), aus.count("%Warning")))


def k2_tafeln():
    rc, aus, _ = lauf([sys.executable, os.path.join(RTL, "gen", "schlitz_rom.py"), "--pruefe"],
                      os.path.join(LOG, "schlitz_rom_pruefe.log"))
    merke("K2", "schlitz_rom.py --pruefe (Tafeln = Modell)", rc == 0, "rc=%d" % rc)
    fehlt = [k for k, p in ROMS.items() if not os.path.isfile(p)]
    merke("K2", "ROM-Dateien vorhanden", not fehlt, "%d Dateien%s" % (len(ROMS), "" if not fehlt else ", fehlt: %s" % fehlt))
    txt = open(HUELLE).read()
    m = re.search(r"parameter STAU\s+= (\d+),", txt)
    st = int(m.group(1)) if m else -1
    merke("K2", "Rückstaugrenze STAU liegt unter der Reserve des Ringpuffers", 0 < st == STAU and STAU + 16 < RING_RESERVE,
          "STAU = %d Abtastwerte, Reserve %d (fpga/docs/ARCHITEKTUR.md:674-675)" % (st, RING_RESERVE))
    m3 = re.search(r"T_REF = 4'd(\d+), T_EQ = 4'd(\d+)", txt)
    merke("K2", "CORDIC-/Teiler-Kennungen 3 (ng_ref_est) und 4 (ng_eq) wie ng/fpga/einbau_plan.md §1.4",
          m3 is not None and (int(m3.group(1)), int(m3.group(2))) == (3, 4))


# ---------------------------------------------------------------------------------------------------- K3
def k3_vektoren():
    t0 = time.time()
    std = os.path.join(VEK, "std")
    sv.standardsatz(std, 1, False, True)
    alt = [z.rstrip("\n") for z in open(os.path.join(NG, "sim", "ergebnis", "schlitz_fest_vektoren.log"))
           if z.startswith("rx_") or z.startswith("folge_")]
    neu = [z.rstrip("\n") for z in open(os.path.join(std, "faelle.txt")) if z.startswith("rx_") or z.startswith("folge_")]
    merke("K3", "Standardsatz (Startwert 1) = ergebnis/schlitz_fest_vektoren.log", alt == neu and len(neu) == 50,
          "%d Zeilen (45 Empfängerfälle, 5 Folgen), %.1f s" % (len(neu), time.time() - t0))
    s_std, abw, (n_kette, n_verst, kette_ok) = std_stroeme(std)
    merke("K3", "Modell aus Strom, Kontext und Schaltern = Vektordateien je Schlitz (30 verglichen, 4 Eingang)", not abw,
          "%d Schlitze; Abweichungen: %s" % (len(s_std), "; ".join(abw[:5]) or "keine"))
    merke("K3", "Folgen: Kontext ein = Kontext aus des Vorgängers (außer der Verstellung)", kette_ok and n_verst == 1,
          "%d Übergänge, %d verstellt (folge_004/s04, +3765 Hz)" % (n_kette, n_verst))
    s_zus, ecke, verl = zusatz_stroeme()
    merke("K3", "Zusatzfälle: Eckwert Hg = +2^17 und Grobaufsicht „verloren“ kommen vor", ecke > 0 and verl == 1,
          "%d Fälle, Hg = +2^17 an %d Stellen, verloren %d" % (len(s_zus), ecke, verl))
    s_nb = nachbar_stroeme()
    n_nb = sum(len(s["slots"]) for s in s_nb)
    merke("K3", "Schlitze im kleinsten Abstand (952 Abtastwerte, unmittelbar aufeinander)", n_nb == 12,
          "%d Schlitze in %d Strömen: %s" % (n_nb, len(s_nb), "; ".join(
              "%s Stufen %s" % (s["name"], ",".join(str(x["nr"]) for x in s["slots"])) for s in s_nb)))
    s_fe = fehler_stroeme()
    merke("K3", "Fehlerfälle (Rückstau, verspäteter Auftrag)", sum(len(s["slots"]) for s in s_fe) == 8,
          "%d Schlitze, davon %d mit erwartetem Fehler" % (sum(len(s["slots"]) for s in s_fe),
                                                           sum(1 for s in s_fe for x in s["slots"] if x["erw"])))
    s_rs = reset_stroeme()
    merke("K3", "Reset mitten im Schlitz, Auftrag mit Stufe 15", len(s_rs[0]["slots"]) == 4,
          "4 Aufträge: Schlitz, Schlitz mit Reset beim Abtastwert n0 + %d, Stufe 15, Schlitz" % (s_rs[0]["rstidx"] - s_rs[0]["slots"][1]["n0"]))
    return s_std, s_zus, s_nb, s_fe, s_rs


# ---------------------------------------------------------------------------------------------------- K4, K5
T0_UMLAUF = (1 << 32) - 30000      # Abtastnummer des ersten Stromwerts: der 32-bit-Umlauf liegt mitten im Lauf
# Name, Satz, Takte je Abtastwert (0 = 390/391), Störung, Startwert, t0
LAEUFE = [("haupt_128", "haupt", 128, 0, 1, T0_UMLAUF),
          ("haupt_390", "haupt", 0, 0, 2, 12345),
          ("haupt_128_stoer", "haupt", 128, 1, 3, 777),
          ("haupt_390_stoer", "haupt", 0, 1, 4, T0_UMLAUF),
          ("fehler_128", "fehler", 128, 0, 5, 99),
          ("reset_128", "reset", 128, 0, 6, 55)]


def bau(mdir, log, quellen=None):
    q = quellen or {}
    os.makedirs(os.path.dirname(mdir), exist_ok=True)
    dateien = [TB] + [q.get(f, f) for f in NEU] + BESTAND
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_rx_slot", "-o", "tb"]
                        + ['-G%s="%s"' % (k, v) for k, v in ROMS.items()] + dateien, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, satz, aus, cps, stoer, seed, t0):
    os.makedirs(aus, exist_ok=True)
    p = lambda x: os.path.join(satz["ordner"], x)
    args = ["+slots=" + p("slots.hex"), "+strom=" + p("strom.hex"), "+kin=" + p("kin.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + os.path.join(aus, "sim.rpt"), "+sum=" + os.path.join(aus, "sim.sum"),
            "+nslot=%d" % len(satz["liste"]), "+nstrom=%d" % satz["nstrom"], "+cps=%d" % cps, "+stoer=%d" % stoer,
            "+seed=%d" % seed, "+t0=%X" % t0, "+lesestop=%d" % satz["pause"][0], "+lesestart=%d" % satz["pause"][1],
            "+rstidx=%d" % satz["rstidx"]]
    rc, _, sek = lauf([exe] + args, os.path.join(aus, "sim.log"), timeout=900)
    try:
        summe = open(os.path.join(aus, "sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def zahl(summe, schl):
    m = re.search(r"\b%s=(-?\d+)(?:/(-?\d+))?(?:/(-?\d+))?" % schl, summe)
    return tuple(int(g) if g is not None else None for g in m.groups()) if m else (None, None, None)


ARTEN = (("Rohfenster am Ladeausgang (Ringpuffer → Lader, gemischt mit ktx_dtheta)", 1),
         ("FFT-Ausgang aller 14 Symbole (gemischt mit dem Frequenzwort des Schlitzes)", 1),
         ("Lader: res_ok, Blockexponent e_s je Fenster, kein FFT-Überlauf", 1),
         ("ng_ref_est: Y0 je Träger", 1),
         ("ng_ref_est: Hg (s19)", 1),
         ("ng_ref_est: Zwischenwerte c, cm, p_c, cf', p_g, PG/PU, ct, p_t, p_d, dr, nn, PH, mh/mn, vn, wahl", 1),
         ("ng_ref_est: Frequenzwort dtheta", 1),
         ("ng_ref_est: Ausgänge bei hg_valid (wahl, tau8, PG, PU, PH, nn, sh, verloren, e_ref)", 1),
         ("Kontext aus hg' (Schreibport und Kontextspeicher danach)", 1),
         ("Kontext aus n', dtheta', e', nn', cf'", 1),
         ("ng_wiener: Hg', H', H, gk/gs, nh/SZ", 1),
         ("Messwerte je Schlitz (tau8, dtheta, a, PG, PU, PH, nn, Mantissen, wahl, sh, verloren, e_ref, Kennung)", 1),
         ("ng_eq: Y je Datensymbol und Träger", 1),
         ("ng_eq: z aller 44 Träger", 1),
         ("ng_eq: Zellpuffer", 1),
         ("ng_eq: Pilotsummen zp_m (s19)", 1),
         ("ng_eq: θ_m", 1),
         ("ng_eq: Rest, φ, c, zr, u, p_u, d, γ, Γ je Symbol", 1),
         ("ng_eq: Einzelwerte mu, s_m, SHL, a0, b0, Δa, Δb, a, b, PD, nd, R13, R182, S0, S1, g0, g1", 1),
         ("ng_eq: Steigung a (a_valid) und done (s_m, SHL, Stufe, Kennung)", 1),
         ("ng_demap_ml: gedrehte Zellen x, y", 1),
         ("ng_demap_ml: G", 1),
         ("ng_demap_ml: harter Index je Bit", 1),
         ("Schreibstrom des Demappers {Pufferadresse, q}", 1),
         ("Leseseite des Softwertpuffers: q je sb_idx (Reihenfolge des Decoders)", 1),
         ("Ablauf: Ereigniszahlen je Schlitz, Latenz 3, Stufe/Kennung, Fehlermerker, fremde Ströme, Wachhund", 1),
         ("Fehlerfälle: mess_fehl, Kontext zurückgesetzt, keine Softwerte", 0))


def k5_laeufe(exe, saetze):
    erg = {}
    for name, satz, cps, stoer, seed, t0 in LAEUFE:
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, saetze[satz], aus, cps, stoer, seed, t0)
        erg[name] = (summe, os.path.join(aus, "sim.rpt"), sek)
        n = len(saetze[satz]["liste"])
        merke("K5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Schlitze, %d Abtastwerte, cps %s%s, %s Werte verglichen, %s Fehler, %s Takte"
              % (sek, n, saetze[satz]["nstrom"], cps or "390/391", ", Störung" if stoer else "",
                 zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "takte")[0]))
        for k, (text, immer) in enumerate(ARTEN):
            c, f, s = zahl(summe, "k%d" % k)
            if not immer and satz not in ("fehler", "reset"):
                continue
            merke("K5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        ke_soll = sum(x["kette"] for x in saetze[satz]["liste"])
        if ke_soll:
            merke("K5", "%s: Kontext aus dem Prüfling (geschlossene Schleife)" % name, zahl(summe, "kette")[0] == ke_soll,
                  "%s von %d Folgeschlitzen" % (zahl(summe, "kette")[0], ke_soll))
        if satz == "reset":
            merke("K5", "%s: Schlitz mit Reset verloren, job_err bei Stufe 15, Schlitz danach bitgenau" % name,
                  zahl(summe, "job_err")[0] == 1 and zahl(summe, "fehl_erw")[0] == 2 and zahl(summe, "slots")[:2] == (2, 2),
                  "job_err %s-mal, %s Aufträge ohne Ergebnis, %s von %s übrigen Schlitzen mit Kontext aus"
                  % (zahl(summe, "job_err")[0], zahl(summe, "fehl_erw")[0], zahl(summe, "slots")[0], zahl(summe, "slots")[1]))
        if stoer:
            fc, fd_, fl, ff, cw, gl = (zahl(summe, x)[0] or 0 for x in ("fremd_cordic", "fremd_div", "fremd_lader", "fremd_fft",
                                                                         "cq_warte", "lader_gleich"))
            merke("K5", "%s: fremde Auftraggeber wirksam (CORDIC, Teiler, Lader mit und ohne FFT)" % name,
                  fc > 0 and fd_ > 0 and fl > ff > 0 and cw > 0 and gl > 0,
                  "CORDIC %d, Teiler %d, Lader %d (davon %d mit FFT, %d-mal stand zugleich ein eigener Ladeauftrag an); "
                  "%d Takte Warten der eigenen CORDIC-Aufträge" % (fc, fd_, fl, ff, gl, cw))
        if satz == "fehler":
            merke("K5", "%s: Rückstau am Softwertpuffer wirksam, erwartete Fehler eingetreten" % name,
                  (zahl(summe, "rueckstau")[0] or 0) > 0 and zahl(summe, "fehl_erw")[0] == sum(1 for x in saetze[satz]["liste"] if x["erw"]),
                  "Demapper wartete in %s Schlitzen auf eine Bank; %s Schlitze mit erwartetem Fehler"
                  % (zahl(summe, "rueckstau")[0], zahl(summe, "fehl_erw")[0]))
    return erg


# ---------------------------------------------------------------------------------------------------- K6 Zeit
RPT = ["nr", "qm", "mit", "kpx", "erw", "job", "dth", "hg", "wdone", "eqacc", "ts1", "ldacc", "fftlast", "theta", "rawacc",
       "fft0", "a", "kout", "done", "commit", "dmw", "commit_end", "gel_end", "alter", "tsnext"]


def rpt_lesen(pfad):
    aus = []
    try:
        for z in open(pfad):
            t = z.split()
            if t and t[0] == "T":
                aus.append(dict(zip(RPT, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


def k6_zeit(erg, saetze):
    """Zeittabellen und Zeitverträge aus den Läufen ohne Störung (alle Schlitze ohne erwarteten Fehler)"""
    tab, vertraege = [], []
    for name, cps_txt, sym in (("haupt_128", "128", SYM * 128), ("haupt_390", "390/391", None)):
        z = [x for x in rpt_lesen(erg[name][1]) if x["erw"] == 0]
        if not z:
            merke("K6", "Zeitbericht %s vorhanden" % name, False)
            continue

        def zeile(text, sel, f):
            w = [f(x) for x in sel]
            if w:
                tab.append((name, text, min(w), max(w), len(w)))
        ohne = [x for x in z if not x["mit"]]
        mit = [x for x in z if x["mit"]]
        zeile("R1 Auftrag Rohfenster angenommen nach T0", z, lambda x: x["rawacc"])
        zeile("R2/R3 Frequenzwort (dtheta_valid) nach T0", z, lambda x: x["dth"])
        zeile("R4 letzter FFT-Wert des Referenzsymbols nach T0", z, lambda x: x["fft0"])
        zeile("R5–R7 hg_valid nach T0, ohne Mittelung", ohne, lambda x: x["hg"])
        zeile("R5–R7 mit Kontextfilter: hg_valid nach T0", mit, lambda x: x["hg"])
        zeile("R8 ng_wiener done (H fertig) nach T0", z, lambda x: x["wdone"])
        zeile("Auftrag an ng_eq angenommen nach T0", z, lambda x: x["eqacc"])
        zeile("D1 Ladeauftrag angenommen nach TS (größter je Schlitz)", z, lambda x: x["ldacc"])
        zeile("D1 letzter FFT-Wert nach TS (größter je Schlitz)", z, lambda x: x["fftlast"])
        zeile("D1 θ_m nach TS (größter je Schlitz)", z, lambda x: x["theta"])
        zeile("E1 Steigung a (a_valid) nach TS13", z, lambda x: x["a"])
        zeile("Kontext aus und Messwerte (kout_valid) nach TS13", z, lambda x: x["kout"])
        for kpx in (1, 0):
            zeile("E1 done nach TS13, komplex = %d" % kpx, [x for x in z if x["kpx"] == kpx], lambda x: x["done"])
        for qm in (2, 4, 6, 8):
            zeile("E2 w_commit nach TS13, Qm %d" % qm, [x for x in z if x["qm"] == qm], lambda x: x["commit"])
        zeile("w_commit nach dem letzten Abtastwert des Schlitzes", z, lambda x: x["commit_end"])
        zeile("Softwerte gelesen (Leser ohne Pause) nach dem Schlitzende", z, lambda x: x["gel_end"])
        zeile("Alter des Fensters bei der Annahme des Ladeauftrags (Abtastwerte)", z, lambda x: x["alter"])
        # Zeitverträge
        r1 = min(x["ts1"] - x["eqacc"] - 46 for x in z)            # gs gelesen 46 Takte nach der Annahme
        g1 = max(x["eqacc"] + 46 for x in z)
        s1 = min(x["ts1"] for x in z)
        merke("K6", "%s: H und Auftrag an ng_eq vor dem Fenster des ersten Datensymbols" % name, r1 > 0,
              "höchstens %d Takte nach T0 (mit den 46 Takten für gs) gegen %d: Reserve %d Takte = %.1f %%"
              % (g1, s1, r1, 100.0 * r1 / s1))
        r2 = min(x["ts1"] - x["theta"] for x in z)
        g2 = max(x["theta"] for x in z)
        merke("K6", "%s: jedes Datensymbol verarbeitet (θ_m), bevor das nächste Fenster vollständig ist" % name, r2 > 0,
              "höchstens %d Takte nach TS gegen %d: Reserve %d Takte = %.1f %%" % (g2, s1, r2, 100.0 * r2 / s1))
        g3 = max(x["commit"] for x in z)
        merke("K6", "%s: E1 + E2 fertig (w_commit) vor 2 Symbolen nach dem letzten Fenster" % name, g3 < 2 * s1,
              "höchstens %d Takte nach TS13 gegen %d: Reserve %d Takte = %.1f %%" % (g3, 2 * s1, 2 * s1 - g3, 100.0 * (2 * s1 - g3) / (2 * s1)))
        nb = [x for x in z if 0 < x["tsnext"] <= 2 * (s1 + 68)]      # Folgeschlitz unmittelbar danach
        merke("K6", "%s: bei Schlitzen im kleinsten Abstand w_commit vor dem ersten Datenfenster des Folgeschlitzes" % name,
              len(nb) >= 6 and all(x["commit"] < x["tsnext"] for x in nb),
              "%d Schlitzpaare, w_commit höchstens %d Takte nach TS13, Fenster des Folgeschlitzes nach %d: Reserve %d Takte"
              % (len(nb), max([x["commit"] for x in nb] or [0]), min([x["tsnext"] for x in nb] or [0]),
                 min([x["tsnext"] - x["commit"] for x in nb] or [0])))
        merke("K6", "%s: jeder Auftrag angenommen, bevor das Referenzfenster vollständig ist" % name, max(x["job"] for x in z) < 0,
              "Annahme %d … %d Takte gegen T0 (negativ = vorher)" % (min(x["job"] for x in z), max(x["job"] for x in z)))
        ga = max(x["alter"] for x in z)
        merke("K6", "%s: kein Fenster beim Laden älter als die Reserve des Ringpuffers" % name, ga < RING_RESERVE - 64,
              "größtes Alter %d Abtastwerte gegen %d" % (ga, RING_RESERVE))
        vertraege.append(dict(lauf=name, cps=cps_txt, sym=s1, eq=g1, eq_res=r1, d1=g2, d1_res=r2, e=g3, e_res=2 * s1 - g3,
                              alter=ga, n=len(z), kout=max(x["kout"] for x in z), wdone=(min(x["wdone"] for x in z), max(x["wdone"] for x in z))))
    # mit Störung: die Verträge müssen auch dort halten (nur Auskunft der Reserve)
    for name in ("haupt_128_stoer", "haupt_390_stoer"):
        z = [x for x in rpt_lesen(erg[name][1]) if x["erw"] == 0]
        if z:
            r1 = min(x["ts1"] - x["eqacc"] - 46 for x in z)
            r2 = min(x["ts1"] - x["theta"] for x in z)
            ga = max(x["alter"] for x in z)
            merke("K6", "%s: Verträge halten auch mit fremden Auftraggebern" % name, r1 > 0 and r2 > 0 and ga < RING_RESERVE - 64,
                  "Reserve ng_eq-Auftrag %d Takte, Datensymbol %d Takte, größtes Fensteralter %d Abtastwerte, "
                  "Ladeauftrag wartete bis %d Takte" % (r1, r2, ga, max(x["ldacc"] for x in z)))
    return tab, vertraege


# ---------------------------------------------------------------------------------------------------- K7 Mutanten
MUTANTEN = (
    # Name, Satz, alt, neu
    ("fenster_ein_wert_zu_frueh", "kurz", "wend_r      <= job_n0 + 32'd66;", "wend_r      <= job_n0 + 32'd65;"),
    ("symbolabstand_67", "kurz", "wlast_r <= wlast_r + 32'd68;", "wlast_r <= wlast_r + 32'd67;"),
    ("phasenbezug_fensterende", "kurz", ".job_nref(g_x ? x_ld_nref : n0_r),", ".job_nref(g_x ? x_ld_nref : wlast_r),"),
    ("frequenzwort_nicht_uebernommen", "kurz", "dth_r    <= r_dtheta;", "dth_r    <= dth_r;"),
    ("rohwerte_ohne_besitz", "kurz", "wire r_raw_valid = lo_raw_valid && own_i;", "wire r_raw_valid = lo_raw_valid;"),
    ("cordic_kennung_vertauscht", "kurz", ".in_tag(cs_x_r ? x_cq_tag : (cs_r_r ? T_REF : T_EQ)),", ".in_tag(cs_x_r ? x_cq_tag : (cs_r_r ? T_EQ : T_REF)),"),
    ("cordic_vorrang_ohne_fremd", "kurz", "cs_r_r <= !x_cq_valid && r_cq_valid;", "cs_r_r <= r_cq_valid;"),
    ("lader_ohne_vorrang_fremd", "kurz", "wire        g_i   = !own_v_r && !x_ld_valid && i_ld_valid;", "wire        g_i   = !own_v_r && i_ld_valid;"),
    ("eq_auftrag_vor_wiener", "kurz", "if (w_done) begin", "if (r_hg_valid) begin"),
    ("exponent_an_eq_fehlt", "kurz", "wire e_exp_valid = i_ld_done && (st == S_SYD);", "wire e_exp_valid = 1'b0;"),
    ("mantisse_17_bit", "kurz", "wire        sn_gross = |(sn_s_r[39:16] | sn_n_r[39:16]);", "wire        sn_gross = |(sn_s_r[39:17] | sn_n_r[39:17]);"),
    ("kontext_nach_fehler_nicht_zurueck", "fehler", "assign kout_n      = fehl ? 4'd0 : r_kout_n;", "assign kout_n      = r_kout_n;"),
    ("softwerte_trotz_fensterfehler", "fehler", ".w_commit(w_commit && !dm_drop_r),", ".w_commit(w_commit),"),
    ("rueckstau_ohne_abbruch", "fehler", "end else if (spaet && eq_pend_r) begin", "end else if (1'b0) begin"),
    ("rueckstau_ohne_anstehenden_auftrag", "fehler", "end else if (spaet && eq_pend_r) begin", "end else if (spaet) begin"),
    ("lader_besitz_ohne_reset", "reset", "if (rst) begin\n            own_v_r   <= 1'b0;", "if (1'b0) begin\n            own_v_r   <= 1'b0;"),
)


def kurz_stroeme(s_std, s_zus, s_nb):
    namen = ("std/rx_002", "std/rx_011", "std/rx_019", "std/rx_024", "std/folge_000/s00", "std/folge_000/s01",
             "std/folge_000/s02", "std/folge_004/s05", "std/folge_004/s06", "std/folge_004/s07")
    aus = [s for s in s_std if s["name"] in namen] + s_zus[:3] + s_nb[:2]
    # Kette nur, wo der Vorgänger im Kurzlauf wirklich davor steht
    vor = None
    neu = []
    for s in aus:
        s2 = dict(s, slots=[dict(x) for x in s["slots"]])
        for x in s2["slots"]:
            t = x["name"].split("/")
            if x["kette"] and not (vor is not None and vor.split("/")[:-1] == t[:-1]):
                x["kette"] = 0
            vor = x["name"]
        neu.append(s2)
    return neu


def k7_mutanten(exe, saetze):
    ctl = {"kurz": (128, 1, 11, 4242), "fehler": (128, 0, 5, 99), "reset": (128, 0, 6, 55)}
    rc, summe, sek = sim(exe, saetze["kurz"], os.path.join(B, "kurz_mut"), *ctl["kurz"]) if exe else (1, "", 0)
    merke("K7", "Kontrolllauf kurz (mit fremden Auftraggebern) ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Schlitze, %s Werte, %s Fehler, %.0f s" % (len(saetze["kurz"]["liste"]), zahl(summe, "werte")[0], zahl(summe, "fehler")[0], sek))
    txt = open(HUELLE).read()
    for name, satz, alt, neu in MUTANTEN:
        if txt.count(alt) != 1:
            merke("K7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, "ng_rx_slot.v")
        open(mq, "w").write(txt.replace(alt, neu))
        mexe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {HUELLE: mq})
        if mexe is None:
            merke("K7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(mexe, saetze[satz], mdir, *ctl[satz])
        merke("K7", "Mutant %s wird erkannt (Lauf %s)" % (name, satz), summe.startswith("NG_TB_SIM FAIL") or (rc2 != 0 and not summe),
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- Synthese
SYNTH_TCL = r"""
# erzeugt von run_rx_slot.py: Out-of-context-Synthese und Implementierung von ng_rx_slot (xc7z020clg400-1, 10 ns)
set ng   [lindex $argv 0]
set fpga [lindex $argv 1]
set out  [lindex $argv 2]
set var  [lindex $argv 3]
set top  ng_rx_slot
file mkdir $out
cd $out
foreach f {schlitz_ref.hex schlitz_vt.hex schlitz_v.hex schlitz_w64.hex schlitz_pilot.hex schlitz_ab2.hex schlitz_ab4.hex schlitz_ab6.hex schlitz_ab8.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
foreach f {sin1024.hex twiddle64.hex} {
    file copy -force $fpga/rtl/rom/$f $out/$f
}
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc
set q {}
foreach m {ng_rx_slot ng_ref_est ng_wiener ng_eq ng_demap_ml ng_softbuf} { lappend q $ng/rtl/$m.v }
foreach m {hnap_rx_ringbuf hnap_rx_load hnap_nco hnap_fft64 hnap_cordic hnap_divu} { lappend q $fpga/rtl/$m.v }
read_verilog $q
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic BEOB=0
report_utilization -file $out/synth_util.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
opt_design
place_design
if {$var eq "physopt"} { phys_opt_design }
route_design
report_utilization -file $out/impl_util.rpt
report_utilization -hierarchical -hierarchical_depth 1 -file $out/impl_util_hier.rpt
report_timing_summary -max_paths 5 -file $out/impl_timing.rpt
report_timing -max_paths 40 -nworst 1 -unique_pins -sort_by slack -file $out/impl_worst40.rpt
proc zahl {filter} { return [llength [get_cells -hier -filter $filter]] }
set p  [lindex [get_timing_paths -max_paths 1 -setup] 0]
set ph [lindex [get_timing_paths -max_paths 1 -hold] 0]
set p_int [lindex [get_timing_paths -max_paths 1 -setup -from [all_registers] -to [all_registers]] 0]
set sum [open $out/summary.txt w]
puts $sum "Modul $top (BEOB = 0) mit allen Teilmodulen, xc7z020clg400-1, out of context, Takt 10,000 ns, E/A-Verzoegerung 2 ns; Ablauf: synth_design, opt_design, place_design[expr {$var eq "physopt" ? ", phys_opt_design" : ""}], route_design"
puts $sum "WNS nach Synthese: [format %.3f $wns_syn] ns"
puts $sum "WNS nach Verdrahtung: [format %.3f [get_property SLACK $p]] ns ([get_property LOGIC_LEVELS $p] Logikstufen, [get_property STARTPOINT_PIN $p] -> [get_property ENDPOINT_PIN $p])"
puts $sum "WNS Register -> Register: [format %.3f [get_property SLACK $p_int]] ns ([get_property LOGIC_LEVELS $p_int] Logikstufen, [get_property STARTPOINT_PIN $p_int] -> [get_property ENDPOINT_PIN $p_int])"
puts $sum "WHS nach Verdrahtung: [format %.3f [get_property SLACK $ph]] ns"
foreach inst {u_rb u_ld u_fft u_cor u_div u_ref u_wien u_eq u_dm u_sb} {
    set pi [lindex [get_timing_paths -max_paths 1 -setup -through [get_cells $inst]] 0]
    if {$pi ne ""} { puts $sum "  schlechtester Weg durch $inst: [format %.3f [get_property SLACK $pi]] ns ([get_property STARTPOINT_PIN $pi] -> [get_property ENDPOINT_PIN $pi])" }
}
set fh [open $out/impl_util.rpt r]
foreach zeile [split [read $fh] "\n"] {
    if {[regexp {^\| (Slice LUTs|  LUT as Logic|  LUT as Memory|Slice Registers|Block RAM Tile|  RAMB36/FIFO|  RAMB18|DSPs) } $zeile]} { puts $sum "  $zeile" }
}
close $fh
set fh [open $out/impl_util_hier.rpt r]
foreach zeile [split [read $fh] "\n"] {
    if {[regexp {^\| +(ng_rx_slot|u_[a-z]+|\(ng_rx_slot\)) } $zeile]} { puts $sum "  $zeile" }
}
close $fh
puts $sum "DSP-Zellen: [zahl {REF_NAME =~ DSP48*}], Latches (LDCE/LDPE): [zahl {REF_NAME =~ LD*}], Blockspeicher: [zahl {REF_NAME =~ RAMB*}]"
foreach c [get_cells -hier -filter {REF_NAME =~ DSP48*}] {
    puts $sum "  DSP $c: A [get_property AREG $c] B [get_property BREG $c] M [get_property MREG $c] P [get_property PREG $c]"
}
close $sum
"""


def synth(variante="normal"):
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    sd = os.path.join(B, "synth")
    os.makedirs(sd, exist_ok=True)
    tcl = os.path.join(sd, "synth_ooc.tcl")
    open(tcl, "w").write(SYNTH_TCL)
    out = os.path.join(sd, "ng_rx_slot" if variante == "normal" else "ng_rx_slot_" + variante)
    rc, aus, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-nolog", "-source", tcl, "-tclargs", NG, FPGA, out, variante],
                        os.path.join(sd, os.path.basename(out) + ".log"), cwd=sd, timeout=2400)
    try:
        s = open(os.path.join(out, "summary.txt")).read()
    except OSError:
        s = "keine Zusammenfassung (rc=%d)" % rc
    for w, _, ds in os.walk(sd):
        for dn in ds:
            pf = os.path.join(w, dn)
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)
    shutil.rmtree(os.path.join(sd, ".Xil"), ignore_errors=True)
    shutil.rmtree(os.path.join(out, ".Xil"), ignore_errors=True)
    return "ng_rx_slot, Ablauf %s (%.0f s, rc %d):\n%s" % (variante, sek, rc, "\n".join("  " + z for z in s.strip().splitlines()))


# ---------------------------------------------------------------------------------------------------- Bericht
def zustand_lies():
    try:
        return json.load(open(ZUSTAND))
    except (OSError, ValueError):
        return {}


def schreibe_ergebnis(z):
    pr = z.get("pruef", [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/rx_slot – Prüfstand ng_rx_slot (ganzer Empfänger des HNAP-NG-Datenschlitzes, Abtaststrom → Softwerte)",
              "Stand %s; Aufruf: %s" % (z.get("datum", "?"), AUFRUF),
              "Sollwerte: ng/sim/schlitz_fest.py (Satz FEST), Standardsatz über ng/sim/schlitz_vektoren.py; Bestand aus "
              "fpga/rtl unverändert (hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_fft64, hnap_cordic, hnap_divu).",
              "T0 = Takt, in dem das Fenster des Referenzsymbols vollständig im Ringpuffer steht (smp_stb des Werts "
              "n0 + 65); TS = dasselbe für ein Datensymbol (n0 + 68·s + 65), TS13 für das letzte.", "",
              "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-72s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands; kN = Prüfungen/Fehler/erster Schlitz je Vergleichsart)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Zeiten je Abschnitt (Takte bei 100 MHz; kleinster … größter Wert über die Schlitze ohne erwarteten Fehler)"]
    for name, text, a, b_, nn in z.get("zeit", []):
        zeilen.append("  %-10s %-70s %7d … %7d  (%d Schlitze)" % (name, text, a, b_, nn))
    zeilen += ["", "Zeitverträge des Papierentwurfs (ng/fpga/schlitz_architektur.md §2, Zeilen 68–70) mit Reserve"]
    for v in z.get("vertraege", []):
        zeilen.append("  %s (%s Takte je Abtastwert, Symbol %d Takte, %d Schlitze):" % (v["lauf"], v["cps"], v["sym"], v["n"]))
        zeilen.append("    H fertig (ng_wiener done) %d … %d Takte nach T0; Auftrag an ng_eq samt gs höchstens %d: Reserve %d Takte "
                      "bis zum Fenster des ersten Datensymbols" % (v["wdone"][0], v["wdone"][1], v["eq"], v["eq_res"]))
        zeilen.append("    Datensymbol (Lader, FFT, D1 bis θ_m) höchstens %d Takte nach TS: Reserve %d Takte bis zum nächsten Fenster"
                      % (v["d1"], v["d1_res"]))
        zeilen.append("    E1 + E2 (w_commit) höchstens %d Takte nach TS13: Reserve %d Takte bis 2 Symbole; Kontext aus höchstens %d Takte nach TS13"
                      % (v["e"], v["e_res"], v["kout"]))
        zeilen.append("    größtes Fensteralter beim Laden %d Abtastwerte (Reserve des Ringpuffers %d)" % (v["alter"], RING_RESERVE))
    zeilen += ["", "Fälle des Hauptlaufs (Reihenfolge im Strom)"]
    zeilen += ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Fehlerlauf und Reset-Lauf"]
    zeilen += ["  " + t for t in z.get("faelle_fehler", [])]
    zeilen += ["", "Synthese (make synth; Vivado 2022.2, out of context, BEOB = 0)", z.get("synth", "  nicht gelaufen")]
    if "synth_physopt" in z:
        kurz = [x for x in z["synth_physopt"].splitlines() if "Ablauf" in x or "WNS" in x or "WHS" in x]
        zeilen += ["", "Synthese mit phys_opt_design nach dem Platzieren (make synth_physopt; nur die Zeitwerte, Belegung "
                   "wie oben – bei erfüllter Zeitvorgabe ändert phys_opt_design nichts)"] + kurz
    zeilen += ["", "NG_TB_RESULT rx_slot %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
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


def fall_text(x):
    k = x["ktx"]
    return "%-26s Stufe %2d Qm %d %s%s%s" % (
        x["name"], x["nr"], x["qm"],
        "Kontext aus dem Prüfling" if x["kette"] else ("ohne Vorwissen" if int(k.n[0]) == 0 else "Kontext n = %d aus der Datei" % int(k.n[0])),
        "" if x["sch"] == VORGABE else ", Schalter %s" % {a: b for a, b in x["sch"].items() if VORGABE[a] != b},
        {0: "", 1: ", erwartet: Fensterfehler (Auftrag zu spät)", 2: ", erwartet: Rückstau",
         3: ", erwartet: kein Ergebnis (Reset im Schlitz bzw. Stufe 15)"}[x["erw"]])


def main():
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    if "--bericht" in sys.argv:                      # ergebnis.txt aus dem gespeicherten Zustand neu schreiben
        pruef.extend(tuple(x) for x in z.get("pruef", []))
        print(schreibe_ergebnis(z))
        return 0
    if "--synth" in sys.argv or "--synth-physopt" in sys.argv:
        if "--synth" in sys.argv:
            z["synth"] = synth()
        else:
            z["synth_physopt"] = synth("physopt")
        json.dump(z, open(ZUSTAND, "w"), indent=1)
        print(schreibe_ergebnis(z))
        return 0
    k1_lint()
    k2_tafeln()
    s_std, s_zus, s_nb, s_fe, s_rs = k3_vektoren()
    saetze = {"haupt": schreibe_satz(os.path.join(B, "satz_haupt"), s_std + s_zus + s_nb),
              "fehler": schreibe_satz(os.path.join(B, "satz_fehler"), s_fe),
              "reset": schreibe_satz(os.path.join(B, "satz_reset"), s_rs),
              "kurz": schreibe_satz(os.path.join(B, "satz_kurz"), kurz_stroeme(s_std, s_zus, s_nb))}
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
    merke("K4", "Verilator-Bau tb_rx_slot", exe is not None, "rc=%d, %.0f s" % (rc, sek))
    laeufe, tab, vertraege = {}, [], []
    if exe:
        erg = k5_laeufe(exe, saetze)
        laeufe = {k: v[0] for k, v in erg.items()}
        tab, vertraege = k6_zeit(erg, saetze)
        if "--ohne-mutanten" not in sys.argv:
            k7_mutanten(exe, saetze)
    z.update(datum=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), pruef=pruef, laeufe=laeufe, zeit=tab,
             vertraege=vertraege, faelle=["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["haupt"]["liste"])],
             faelle_fehler=["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["fehler"]["liste"])]
             + ["Reset-Lauf (Reset beim Abtastwert %d des Stroms):" % saetze["reset"]["rstidx"]]
             + ["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["reset"]["liste"])])
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
