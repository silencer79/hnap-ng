#!/usr/bin/env python3
"""run_eq_demap.py – Prüfstand des Entzerrers, Demappers und Softwertpuffers des HNAP-NG-Empfängers
(ng/rtl/ng_eq.v: D1, E1; ng/rtl/ng_demap_ml.v: E2, E3; ng/rtl/ng_softbuf.v). Unverändert aus fpga/rtl eingebunden:
hnap_cordic, hnap_divu.

Aufruf (schwere Läufe nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all
      (= python3 ng/tb/eq_demap/run_eq_demap.py; Verilator mit -j 4, Läufe nacheinander)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap mutanten
      (= run_eq_demap.py --mutanten: K7, F7 und B7, Ergebnis in ergebnis.txt; --nur-f1 bzw. --nur-fb rechnet nur F7
       bzw. B7 neu und lässt die übrigen Ergebnisse stehen; make mutanten_c3 = --mutanten --nur-fb)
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
Form 1 „Steuerbereich“ (Stufe C, Arbeitspaket C1.9; Rechenvorschrift ng/sim/schlitz_fest.py Kopf „Form 1“). Die
Prüfpunkte K1 … K7 oben sind der Bestand (Form 0, Stand M2: 109) und bleiben unverändert; neu sind
  F2  Tafel schlitz_form.hex (steuer_rom.py --pruefe), F1_NQ_MAX in ng_eq = Tafelwort 0x83, Worte 0x40 + 8·maske =
      schlitz_fest.f1_tafel
  F3  Vektoren ng/sim/schlitz_vektoren.py --steuer (Startwert 1): sb_NNN und sbfolge_NNN/sSS; steuer_ab_d1 aus den
      Eingängen von ng_eq (fft, exp, h, gs, wien, ref) = alle Vektordateien des Falls = empfange_steuer aus dem
      Abtaststrom; Zusatzfälle über steuer_ab_d1 (alle 7 Masken × beide Zweige mit Zufall über den ganzen
      Wertebereich, Ränder des Nennerwegs, Eckwert zp = +2^17)
  F5  Läufe f1_real (Abstände wie im Empfänger), f1_dicht (dicht, fremde Aufträge an CORDIC und Teiler, Rückstau) und
      misch_dicht (Form 0 und Form 1 im Wechsel): alle Zwischenwerte nach E1, Softwerte j < 120, Ablauf
  F6  Zeit der Form 1 aus dem Lauf f1_real
  F7  Mutanten auf den Wegen der Form 1 (nur mit --mutanten), Lauf f1_dicht
  M2  Form 0 gegen den Stand M2: Summenzeilen und Zeittabelle der Läufe real, dicht_stoer, decoder Zeichen für Zeichen
      gleich ergebnis.txt aus ng/stand/m2_c0_2026-11-28.tar.gz (kein Wert, kein Takt anders)
ENTSCHEIDUNG C1.9: Werte nicht gehörter SE (Y, z, zp, Zelle) liefert das RTL nicht – sie werden nicht verglichen; die
übrigen Größen nicht gehörter SE (φ, c, zr, u, d, γ, Γ, x/y, G, Softwerte) sind im Modell 0 und werden verglichen.
Formen 2 „Systemblock“ und 3 „Anfrage“ (Meilenstein C3, Arbeitspaket C3.8; Rechenvorschrift ng/sim/schlitz_fest.py
Kopf „Formen 2 und 3“, Funktion block_ab_d1). K1 … K7, F2 … F7 und M2 bleiben, wie sie sind; neu dahinter
  B2  Zahl der Blocksymbole in ng_eq = FORMEN = Tafelworte 0x20, 0x30; Tafelworte 0x2A … 0x2F, 0x3A … 0x3F =
      schlitz_fest.fb_tafel
  B3  fertiger Satz ng/tb/eq_demap/vek_c3 (schlitz_vektoren.py --block, Startwert 1): bl_NNN, bleq_NNN (Eingänge von
      ng_eq vorgegeben, X0 gesättigt, Nullstrom), blfolge_NNN/sSS (Folgen mit Steuerbereichen dazwischen); block_ab_d1
      aus den Eingängen von ng_eq = alle Vektordateien = empfange_block aus dem Abtaststrom; Zusatzfälle über
      block_ab_d1 (beide Formen × beide Zweige mit Zufall über den ganzen Wertebereich, A1·PD über 2^32, Ränder des
      Nennerwegs, Eckwert zp = +2^17 mit gesättigtem X0)
  B5  Läufe bl_real (Abstände wie im Empfänger), bl_dicht (dicht, fremde Aufträge an CORDIC und Teiler, Rückstau) und
      form_misch (Formen 2, 0, 3, 1 im Wechsel unmittelbar hintereinander): alle Zwischenwerte nach E1, Softwerte der
      Zellen j < 40·N, Ablauf; seit C3.12 dazu bl_zusatz (Abstände wie bl_real, je Auftrag der Formen 2/3 ein
      überzähliges Blocksymbol vor done: nicht aufgenommen, err_fft gesetzt, Werte unverändert)
  B6  Takte je Auftrag der Formen 2 und 3 aus dem Lauf bl_real, gegen die Zählung im Kopf von ng_eq.v
  B7  Mutanten auf den Wegen der Formen 2/3 (nur mit --mutanten), Lauf bl_dicht, seit C3.12 mit überzähligem
      Blocksymbol wie bl_zusatz (sonst bliebe fb_zahl_form3_wie_form2 unsichtbar: nblk wirkt bei den Formen 2/3 nur im
      Wächter des FFT-Eingangs)
ÄNDERUNG C3.8 am Bestand: Die drei Fehlaufträge vor den Läufen mit Form 1 (Prüfbedingungen 4 und 45 des Prüfstands)
waren bis C2 „Form 2“, „Form 3“ und „Form 1 mit Maske 0“; die Formen 2 und 3 sind jetzt gültige Aufträge, geprüft wird
an ihrer Stelle „Form 2 mit Stufe 15“ und „Form 3 mit Stufe 15“ (weiter drei job_err, Prüfzahlen unverändert).
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT eq_demap PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, alle Dateien über 1 MB in build/.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
FPGA = os.path.abspath(os.path.join(NG, "..", "fpga"))
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
VEK1 = os.path.join(B, "vek1")
STAND_M2 = os.path.join(NG, "stand", "m2_c0_2026-11-28.tar.gz")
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
        "AB8_FILE": os.path.join(ROM, "schlitz_ab8.hex"), "FORM_FILE": os.path.join(ROM, "schlitz_form.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/eq_demap all"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM_MIN = 68 * CPS_MIN             # 8 704 Takte: kleinste Symbolzeit
GRENZE = 2 * SYM_MIN               # Zellpuffer frühestens 2 Symbole nach dem Schlitzende wieder belegt
JOBS = 4
MAXSLOT = 128
NE, NS = 960, 12232
O_X, O_EXP, O_HH, O_GS = 0, 832, 845, 889
O = dict(Y=0, Z=572, ZEL=1144, ZP=1664, TH=1677, REST=1690, PHI=1703, C=1716, ZR=1729, U=1742, D=1755, PU=1768,
         GA=1781, GG=1794, EQ=1807, XY=1828, G=2348, HA=2868, SW=3388, SE=7548, AUS=11708, F1=11708)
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


def sim(exe, ordner, n, modus, seed, aus=None, zusatz=0):
    p = lambda x: os.path.join(ordner, x)
    a = aus or ordner
    args = ["+slots=" + p("slots.hex"), "+ein=" + p("ein.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + os.path.join(a, "sim.rpt"), "+sum=" + os.path.join(a, "sim.sum"), "+nslot=%d" % n,
            "+modus=%d" % modus, "+seed=%d" % seed] + (["+zusatz=%d" % zusatz] if zusatz else [])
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
    ("pilot_ohne_vorzeichen", "ng_eq", "n2pil <= pil_m[pnr(n1idx)];", "n2pil <= 1'b0;"),
    ("zp_rundung", "ng_eq", "n2p0 ? 21'sd2 : pac_r;", "n2p0 ? 21'sd1 : pac_r;"),
    ("zps_ohne_realteil", "ng_eq", "zps_r   <= zps_r + {{3{zp_pv[37]}}, zp_pv[37:19]};", "zps_r   <= zps_r;"),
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
    ("hart_groessergleich", "ng_demap_ml", "(vfe > $signed({1'b0, mt_p[22*t +: 22]}))",
     "(vfe >= $signed({1'b0, mt_p[22*t +: 22]}))"),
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



# ---------------------------------------------------------------------------------------------------- Form 1
F1_FELDER = sf.F1_E1_FELDER
F1_VERGLEICH = ["Yr", "Yi", "z_r", "z_i", "zelle_r", "zelle_i", "zp_r", "zp_i"] + F1_FELDER + [
    "phi", "c_r", "c_i", "zr_r", "zr_i", "u_r", "u_i", "d_r", "d_i", "gamma", "Gamma", "x", "y", "G", "hx", "hy", "soft"]
# gemeinsame Einzelwerte an den Plätzen der Form 0 (EQ_FELDER): Feld → Platz in O_EQ
F1_EQ_PLATZ = {"mu": 0, "s_m": 1, "SHL": 2, "a": 7, "PD": 9, "nd": 10, "S0_r": 13, "S0_i": 14, "S1_r": 15, "S1_i": 16}


def satz_f1(name, maske, vorw, Xr, Xi, e, Hr, Hi, gs, SZ, nn, PH, T, jstufe=0, ger=0, kpx=0):
    """Ein Steuerbereich (Form 1) für den Prüfstand: Eingänge von ng_eq (Xr/Xi (3, 64) der SE, e (4,) = e_ref, e_SE0 …)
    und Sollwerte (T = sf.steuer_ab_d1). Aufbau: Kopf von tb_eq_demap.v „Form 1“."""
    ein = [0] * NE
    for s in range(3):
        for f in range(64):
            ein[O_X + 64 * s + f] = ((int(Xr[s, f]) & 0xFFFFFF) << 24) | (int(Xi[s, f]) & 0xFFFFFF)
        ein[O_EXP + s] = int(e[s + 1])
    for i in range(44):
        ein[O_HH + i] = p18(Hr[i], Hi[i])
        ein[O_GS + i] = int(gs[i])
    so = [0] * NS
    g = lambda f: T[f][0]
    for s in range(3):
        for i in range(44):
            so[O["Y"] + 44 * s + i] = p18(g("Yr")[s, i], g("Yi")[s, i])
            so[O["Z"] + 44 * s + i] = p18(g("z_r")[s, i], g("z_i")[s, i])
        so[O["ZP"] + s] = p19(g("zp_r")[s], g("zp_i")[s])
        so[O["PHI"] + s] = int(g("phi")[s])
        so[O["C"] + s] = p18(g("c_r")[s], g("c_i")[s])
        so[O["ZR"] + s] = p18(g("zr_r")[s], g("zr_i")[s])
        so[O["U"] + s] = p18(g("u_r")[s], g("u_i")[s])
        so[O["D"] + s] = p18(g("d_r")[s], g("d_i")[s])
        so[O["GA"] + s] = int(g("gamma")[s])
        so[O["GG"] + s] = int(g("Gamma")[s])
    for j in range(sf.F1_ZELLEN):
        so[O["ZEL"] + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        so[O["XY"] + j] = p18(g("x")[j], g("y")[j])
        so[O["G"] + j] = int(g("G")[j])
        so[O["HA"] + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for f, n in F1_EQ_PLATZ.items():
        so[O["EQ"] + n] = int(T[f][0])
    for n, f in enumerate(F1_FELDER):
        so[O["F1"] + n] = int(T[f][0])
    soft = g("soft")                                   # (240,) Reihenfolge e = 2j + i
    n = 0
    for j in range(sf.F1_ZELLEN):
        for i in range(2):
            so[O["SW"] + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
            so[O["SE"] + i * 520 + j] = int(soft[2 * j + i])
            n += 1
    sl = [0, 2, 1040, int(e[0]), int(SZ), int(nn), int(PH), int(ger), int(kpx), 0, 0, 1, int(maske), int(vorw),
          int(jstufe), 0]
    return dict(name=name, nr=0, qm=2, E=1040, ger=ger, kpx=kpx, slot=sl, ein=ein, soll=so, form=1, maske=int(maske),
                vorw=int(vorw))


def eingaenge_f1_aus_ordner(d):
    """Eingänge von ng_eq aus den Vektordateien eines Falls sb_NNN bzw. sbfolge_NNN/sSS"""
    info = sv.lies(os.path.join(d, "info_sb.hex"), 64)
    fr, fi = sv.lies_paar(os.path.join(d, "fft.hex"), 24)
    e = np.array(sv.lies(os.path.join(d, "exp.hex")), dtype=np.int64)
    hr, hi = sv.lies_paar(os.path.join(d, "h.hex"), 18)
    gs = np.array(sv.lies(os.path.join(d, "gs.hex")), dtype=np.int64)
    wien = sv.lies(os.path.join(d, "wien.hex"), 64)
    ref = sv.lies(os.path.join(d, "ref.hex"), 64)
    return dict(info=info, maske=info[1], vorw=info[2], Xr=fr.reshape(4, 64)[1:], Xi=fi.reshape(4, 64)[1:], e=e, Hr=hr,
                Hi=hi, gs=gs, SZ=wien[1], nn=ref[20], PH=ref[21])


def rechne_f1(x):
    a1 = lambda v: np.array([v], dtype=np.int64)
    return sf.steuer_ab_d1(x["Xr"][None].astype(np.int64), x["Xi"][None].astype(np.int64), x["e"][None, 1:4],
                           a1(x["e"][0]), x["Hr"][None], x["Hi"][None], x["gs"][None], a1(x["SZ"]), a1(x["nn"]),
                           a1(x["PH"]), int(x["maske"]), a1(x["vorw"]))


def datei_gleich_f1(d, T):
    """Alle Vektordateien eines Form-1-Falls (ng/sim/schlitz_vektoren.py Kopf „Steuerbereich“) gegen steuer_ab_d1"""
    p = lambda n: os.path.join(d, n)
    g = lambda f: T[f][0]
    ok = True
    r, i = sv.lies_paar(p("y.hex"), 18); ok &= (r == g("Yr").ravel()).all() and (i == g("Yi").ravel()).all()
    r, i = sv.lies_paar(p("z.hex"), 18); ok &= (r == g("z_r").ravel()).all() and (i == g("z_i").ravel()).all()
    r, i = sv.lies_paar(p("zelle.hex"), 18); ok &= (r == g("zelle_r")).all() and (i == g("zelle_i")).all()
    r, i = sv.lies_paar(p("zp.hex"), 19); ok &= (r == g("zp_r")).all() and (i == g("zp_i")).all()
    ok &= sv.lies(p("eq1.hex"), 64) == [int(T[f][0]) for f in F1_FELDER]
    ok &= sv.lies(p("se.hex"), 64) == [v for s in range(3) for v in (int(g("phi")[s]), int(g("gamma")[s]), int(g("Gamma")[s]), 0)]
    for n, (fa, fb) in (("c", ("c_r", "c_i")), ("zr", ("zr_r", "zr_i")), ("u", ("u_r", "u_i")), ("d", ("d_r", "d_i")),
                        ("xy", ("x", "y"))):
        r, i = sv.lies_paar(p(n + ".hex"), 18)
        ok &= (r == g(fa)).all() and (i == g(fb)).all()
    ok &= sv.lies(p("g.hex")) == [int(v) for v in g("G")]
    ok &= sv.lies(p("hart.hex")) == [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]
    soft = g("soft")
    ok &= sv.lies(p("soft_e.hex"), 6) == [int(v) for v in soft]
    ok &= sv.lies(p("soft_schreib.hex")) == [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                            for j in range(sf.F1_ZELLEN) for i in range(2)]
    return bool(ok)


def zusatzfaelle_f1(basis):
    """Zusatzfälle der Form 1 über sf.steuer_ab_d1: Eingänge von ng_eq über den ganzen Wertebereich und an den Rändern
    des Nennerwegs. basis: Eingänge eines Vektorfalls (Vorlage für die Felder)."""
    rng = np.random.default_rng([4249, 9])
    aus = []

    def neu(name, x, jstufe=0, ger=0, kpx=0):
        T = rechne_f1(x)
        aus.append((name, satz_f1(name, x["maske"], x["vorw"], x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"],
                                  x["nn"], x["PH"], T, jstufe, ger, kpx), T))
        return T

    def kopie(**kw):
        x = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in basis.items()}
        x.update(kw)
        return x

    def zufall(x, voll=True):
        g = 1 << 23 if voll else 4
        x["Xr"] = rng.integers(-g, g, (3, 64)); x["Xi"] = rng.integers(-g, g, (3, 64))
        x["e"] = rng.integers(0, 15, 4)
        h = 1 << 17 if voll else 4
        x["Hr"] = rng.integers(-h, h, 44); x["Hi"] = rng.integers(-h, h, 44)
        x["gs"] = rng.integers(0, 1 << 17 if voll else 4, 44)
        return x
    # Z0 … Z13: alle 7 Masken × beide Zweige, Zufall über den ganzen Wertebereich; angelegte Stufe, gerade, komplex
    # beliebig (ohne Bedeutung bei Form 1)
    n = 0
    for maske in range(1, 8):
        for vorw in (1, 0):
            x = zufall(kopie(maske=maske, vorw=vorw))
            x["SZ"] = int(rng.integers(0, 23)); x["nn"] = int(rng.integers(0, 1 << int(rng.integers(8, 41))))
            x["PH"] = int(rng.integers(0, 1 << 40))
            neu("zusatz1/zufall_m%d_%s" % (maske, "w" if vorw else "d"), x, jstufe=int(rng.integers(0, 15)),
                ger=int(rng.integers(0, 2)), kpx=int(rng.integers(0, 2)))
            n += 1
    # Z14/Z15: PD = 0 (gs an den Piloten 0): „dreh“ DEN = 0 → Untergrenze beider Nenner; „wiener“ DEN = NQ22 << 8
    for vorw in (0, 1):
        x = kopie(maske=7, vorw=vorw); x["gs"][sf.PILOT_I] = 0
        neu("zusatz1/pd_0_%s" % ("w" if vorw else "d"), x)
    # Z16: alles 0 (nn = PH = 0, gs = 0, X = 0), „wiener“: DEN = 0 → Untergrenze, AS = 0 → a = 0
    x = kopie(maske=7, vorw=1); x["Xr"][:] = 0; x["Xi"][:] = 0; x["gs"][:] = 0; x["nn"], x["PH"], x["SZ"] = 0, 0, 0
    neu("zusatz1/null", x)
    # Z17: NQ22 beim Linksschieben übergelaufen (SZ = 0, nn = 2^39: die Bits fallen oben heraus)
    x = kopie(maske=7, vorw=1); x["nn"], x["SZ"] = 1 << 39, 0
    neu("zusatz1/nq_links_ueber", x)
    # Z18: NQ22 gesättigt ohne Schiebung (SZ = 2, nn = 2^40 − 1) und größte Nenner (gs = 2^17 − 1)
    x = kopie(maske=7, vorw=1); x["nn"], x["SZ"] = (1 << 40) - 1, 2; x["gs"][:] = (1 << 17) - 1
    neu("zusatz1/nq_satt_gs_max", x)
    # Z19: NQ22 genau an der Sättigung durch das Rundungsbit (SZ = 3: schieb(nn, 1) = 2^29 − 1 + 1)
    x = kopie(maske=3, vorw=1); x["nn"], x["SZ"] = (1 << 30) - 1, 3
    neu("zusatz1/nq_rundung_satt", x)
    # Z20: SZ = 1 (Linksschieben um 1), kleines nn, KU
    x = kopie(maske=3, vorw=1); x["nn"], x["SZ"] = 12345, 1
    neu("zusatz1/sz_1", x)
    # Z21: SZ = 22, nn groß (Rechtsschieben um 20), KT
    x = kopie(maske=4, vorw=1); x["nn"], x["SZ"] = (1 << 40) - 7, 22
    neu("zusatz1/sz_22", x)
    # Z22/Z23: d = −12 (e_ref 14, e_s 0) und d = +16 (e_ref 0, e_s 14)
    x = kopie(maske=7, vorw=0); x["e"] = np.array([14, 0, 0, 0]); neu("zusatz1/d_minus12", x)
    x = kopie(maske=7, vorw=1); x["e"] = np.array([0, 14, 14, 14]); neu("zusatz1/d_plus16", x)
    # Z24/Z25: Eckwert zp = +2^17 (z an allen vier Piloten gesättigt mit dem Vorzeichen der Pilotzeile), beide Zweige:
    # H = (2^17 − 1, 0), SZ = 0, X an den Pilotträgern ±2^23 − 1 in beiden Komponenten
    for vorw in (0, 1):
        x = zufall(kopie(maske=7, vorw=vorw))
        x["Hr"][:] = 131071; x["Hi"][:] = 0; x["SZ"] = 0; x["e"] = np.array([3, 3, 3, 3])
        for s in range(3):
            for pn, i in enumerate(sf.PILOT_I):
                v = int(sf.PIL[sf.F1_ZEILE[s], pn]) * ((1 << 23) - 1)
                x["Xr"][s, sf.BIN[i]] = v; x["Xi"][s, sf.BIN[i]] = v
        neu("zusatz1/zp_ecke_%s" % ("w" if vorw else "d"), x)
    # Z26: kleine Werte (Rundungsgrenzen, Nullen), „wiener“
    x = zufall(kopie(maske=5, vorw=1), voll=False); x["SZ"], x["nn"], x["PH"] = 0, 5, 7
    neu("zusatz1/klein", x)
    # Z27: großes Signal gegen kleinen Nenner: G0, G1 und u gesättigt (gs klein, zp groß), „wiener“ und „dreh“
    for vorw in (1, 0):
        x = zufall(kopie(maske=7, vorw=vorw)); x["gs"][:] = 1; x["SZ"], x["nn"], x["PH"] = 6, 3, 9
        neu("zusatz1/g_satt_%s" % ("w" if vorw else "d"), x)
    return aus


def f2_tafeln():
    rc, aus, _ = lauf(["python3", os.path.join(RTL, "gen", "steuer_rom.py"), "--pruefe"], os.path.join(LOG, "steuer_rom_pruefe.log"))
    merke("F2", "steuer_rom.py --pruefe (schlitz_form.hex, sw_perm.hex = Modelle)", rc == 0, "rc=%d" % rc)
    rom = lies_rom(ROMS["FORM_FILE"])
    txt = open(os.path.join(RTL, "ng_eq.v")).read()
    m = re.search(r"localparam \[28:0\] F1_NQ_MAX = 29'h([0-9A-Fa-f]+);", txt)
    nq = int(m.group(1), 16) if m else -1
    merke("F2", "F1_NQ_MAX in ng_eq = 2^W_NQ − 1 mit W_NQ = Tafelwort 0x83 = schlitz_fest.F1_W_NQ",
          len(rom) == 144 and nq == (1 << rom[0x83]) - 1 and rom[0x83] == sf.F1_W_NQ, "W_NQ = %d" % (rom[0x83] if len(rom) > 0x83 else -1))
    gut = len(rom) == 144 and rom[0x80:0x83] == [sf.KC[2], sf.KE[2], sf.AQ[2]]
    for maske in range(1, 8):
        T = sf.f1_tafel(maske)
        w = rom[0x40 + 8 * maske: 0x48 + 8 * maske]
        d6 = [vz((w[1] >> (8 * s)) & 0xFF, 8) for s in range(3)]
        dq = [vz(w[2 + s] & 0x3FFFF, 18) for s in range(3)]
        gut &= (w[0] & 0xF) == T["N"] and d6 == list(T["d6"]) and dq == list(T["dq"])
        gut &= (w[5] & 0xFFFF, w[5] >> 16) == (T["a0"], T["a1"])
        gut &= (w[6] & 0x7FFFFF, (w[6] >> 24) & 0x1F) == (T["cn0"], T["k0"])
        gut &= (w[7] & 0x7FFFFF, (w[7] >> 24) & 0x1F) == (T["cn1"], T["k1"])
        gut &= max(T["a0"], T["a1"]) < 8192          # A_k·PD < 2^32 (Grenze des Rechenwerks, ng_eq.v Kopf (d))
    merke("F2", "Tafelworte 0x40 + 8·maske (N, D6, DQ, A0/A1, K0/CN0, K1/CN1) = schlitz_fest.f1_tafel; KC/KE/AQ[2] = 0x80 … 0x82",
          gut, "7 Masken; A_k < 8192")


def f3_vektoren():
    shutil.rmtree(VEK1, ignore_errors=True)
    rc, aus, sek = lauf(["python3", os.path.join(NG, "sim", "schlitz_vektoren.py"), VEK1, "--steuer", "--start", "1"],
                        os.path.join(LOG, "vektoren_steuer.log"), timeout=600)
    zl = aus.splitlines()
    n_sb = sum(1 for z in zl if re.match(r"^sb_\d{3} ", z))
    n_fo = sum(1 for z in zl if re.match(r"^sbfolge_\d{3} ", z))
    n_sw = sum(1 for z in zl if re.match(r"^swr_\d{3} ", z))
    ordner = []
    for w in sorted(os.listdir(VEK1)) if os.path.isdir(VEK1) else []:
        pf = os.path.join(VEK1, w)
        if w.startswith("sb_"):
            ordner.append(("sb/" + w, pf))
        elif w.startswith("sbfolge_"):
            for s in sorted(os.listdir(pf)):
                if s.startswith("s"):
                    ordner.append(("sb/%s/%s" % (w, s), os.path.join(pf, s)))
    merke("F3", "Steuersatz erzeugt (schlitz_vektoren.py --steuer, Startwert 1)", rc == 0 and (n_sb, n_fo, n_sw) == (27, 3, 16)
          and len(ordner) == 51, "rc=%d, %d sb, %d Folgen, %d swr; %d Steuerbereiche (mit den Unterrahmen der Folgen), %.0f s"
          % (rc, n_sb, n_fo, n_sw, len(ordner), sek))
    saetze, basis = [], None
    n_d = n_ein = 0
    kombi = set()
    for name, d in ordner:
        x = eingaenge_f1_aus_ordner(d)
        if basis is None:
            basis = x
        T = rechne_f1(x)
        n_d += int(datei_gleich_f1(d, T))
        # Gegenprobe: ganzer Empfänger aus dem Abtaststrom (schlitz_fest.empfange_steuer)
        info = x["info"]
        sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
        k = sv.ktx_lies(d, "ktx_ein")
        Z = sf.empfange_steuer(sr[None], si[None], info[3], k, info[1], mitteln=info[6], sh_max=info[7])
        n_ein += int((Z["Xr"][0] == x["Xr"]).all() and (Z["Xi"][0] == x["Xi"]).all() and (Z["e"][0] == x["e"]).all()
                     and (Z["H_r"][0] == x["Hr"]).all() and (Z["H_i"][0] == x["Hi"]).all() and (Z["gs"][0] == x["gs"]).all()
                     and Z["SZ"][0] == x["SZ"] and Z["nn"][0] == x["nn"] and Z["PH"][0] == x["PH"]
                     and int(Z["vorw"][0]) == x["vorw"] and all(np.array_equal(T[f], Z[f]) for f in F1_VERGLEICH))
        kombi.add((x["maske"], x["vorw"]))
        saetze.append((name, satz_f1(name, x["maske"], x["vorw"], x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"],
                                     x["nn"], x["PH"], T), T))
    n = len(ordner)
    merke("F3", "steuer_ab_d1 aus den Eingängen von ng_eq = Vektordateien y … soft_e (16 Dateien je Fall)", n_d == n and n > 0,
          "%d von %d Steuerbereichen" % (n_d, n))
    merke("F3", "empfange_steuer aus Abtaststrom und Kontext = Eingänge von ng_eq und alle %d Felder F1 … F3" % len(F1_VERGLEICH),
          n_ein == n and n > 0, "%d von %d Steuerbereichen" % (n_ein, n))
    zus = zusatzfaelle_f1(basis) if basis is not None else []
    for _, x, _ in zus:
        kombi.add((x["maske"], x["vorw"]))
    eck = sum(int((T["zp_r"] == 1 << 17).sum() + (T["zp_i"] == 1 << 17).sum()) for nm, _, T in zus if "zp_ecke" in nm)
    merke("F3", "Zusatzfälle über steuer_ab_d1; alle 7 Masken × beide Zweige kommen vor; Eckwert zp = +2^17 kommt vor",
          len(zus) == 29 and len(kombi) == 14 and eck > 0, "%d Fälle, %d Kombinationen Maske/Zweig, zp = +2^17 an %d Stellen"
          % (len(zus), len(kombi), eck))
    alle = saetze + zus
    for nn_, (_, x, _) in enumerate(alle):
        x["slot"][9] = nn_ & 0xFF
        x["slot"][10] = nn_
    merke("F3", "Steuerbereiche im Lauf ≤ MAXSLOT = %d" % MAXSLOT, len(alle) <= MAXSLOT, "%d" % len(alle))
    return alle


def abdeckung_f1(alle):
    g, z = {}, {}

    def upd(k, v):
        v = np.asarray(v)
        a, b = int(v.min()), int(v.max())
        o = g.get(k, (a, b))
        g[k] = (min(o[0], a), max(o[1], b))

    def zaehl(k, n):
        z[k] = z.get(k, 0) + int(n)
    for _, x, T in alle:
        tf = sf.f1_tafel(x["maske"])
        e = np.array([x["slot"][3]] + [x["ein"][O_EXP + s] for s in range(3)])
        upd("d = 2 + e_s − e_ref", 2 + e[1:] - e[0])
        upd("SZ", x["slot"][4]); upd("SHL", T["SHL"]); upd("PD", T["PD"]); upd("a", T["a"])
        upd("zp", np.r_[T["zp_r"].ravel(), T["zp_i"].ravel()])
        upd("nb0 − K0 (Schiebung Nachstufe G0)", T["nb0"] - tf["k0"]); upd("nb1 − K1 (Schiebung Nachstufe G1)", T["nb1"] - tf["k1"])
        upd("R0", T["R0"]); upd("R1", T["R1"])
        upd("G0, G1", np.r_[T["G0_r"], T["G0_i"], T["G1_r"], T["G1_i"]]); upd("u", np.r_[T["u_r"].ravel(), T["u_i"].ravel()])
        upd("d_s", np.r_[T["d_r"].ravel(), T["d_i"].ravel()]); upd("gamma", T["gamma"]); upd("q", T["soft"])
        zaehl("NQ22 gesättigt (2^29 − 1)", T["NQ22"][0] == (1 << sf.F1_W_NQ) - 1)
        zaehl("DEN0 an der Untergrenze 2^(K0 − 1)", T["DEN0"][0] == 1 << (tf["k0"] - 1))
        zaehl("DEN1 an der Untergrenze 2^(K1 − 1)", T["DEN1"][0] == 1 << (tf["k1"] - 1))
        zaehl("SZ < 2 (NQ22 nach links geschoben)", x["slot"][4] < 2)
        zaehl("Zweig wiener", x["vorw"]); zaehl("Zweig dreh", 1 - x["vorw"])
        zaehl("Maske %d" % x["maske"], 1)
    return ["%-36s %d … %d" % (k, a, b) for k, (a, b) in g.items()] + ["%-36s %d Fälle" % (k, v) for k, v in sorted(z.items())]


# Name, Satz („f1“ = alle Steuerbereiche, „misch“ = Form 0 und Form 1 im Wechsel), Modus, Startwert
LAEUFE_F1 = [("f1_real", "f1", 0, 4), ("f1_dicht", "f1", 1, 5), ("misch_dicht", "misch", 1, 6)]
# Vergleichsarten, die es bei Form 1 nicht gibt (kein θ, kein Rest, kein p_u; kein Decoder)
ARTEN_OHNE_F1 = ("theta", "rest", "p_u", "dec")


def misch_satz(saetze, saetze_f1):
    """Form 0 und Form 1 im Wechsel: 16 Datenschlitze (Auswahl des Kurzlaufs) und 16 Steuerbereiche"""
    a = kurz_auswahl(saetze)
    b = [s for s in saetze_f1 if s[0].startswith("sb/sb_0")][:8] + [s for s in saetze_f1 if s[0].startswith("zusatz1/")][:8]
    aus = []
    for n in range(max(len(a), len(b))):
        for q in (b, a):
            if n < len(q):
                name, x, T = q[n]
                y = dict(x)
                y["slot"] = list(x["slot"])
                y["slot"][9] = len(aus)
                aus.append((name, y, T))
    return aus


def f5_laeufe(exe, saetze, saetze_f1):
    erg = {}
    sz = {"f1": saetze_f1, "misch": misch_satz(saetze, saetze_f1)}
    for name, satz, modus, seed in LAEUFE_F1:
        ordner = os.path.join(B, name)
        n = lauf_dateien(ordner, sz[satz])
        rc, summe, sek = sim(exe, ordner, n, modus, seed)
        nf1 = sum(1 for _, x, _ in sz[satz] if x.get("form"))
        merke("F5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%d Schlitze (%d Steuerbereiche), %s Werte, %s Fehler, %s Takte, %.0f s"
              % (n, nf1, zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "takte")[0], sek))
        for k, (kurz, text) in enumerate(ARTEN):
            if kurz == "dec" or (satz == "f1" and kurz in ARTEN_OHNE_F1):
                continue
            c, f, s = zahl(summe, "k%d" % k)
            merke("F5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        if modus == 1:
            merke("F5", "%s: Störung wirksam (fremde Aufträge, Rückstau am Softwertpuffer)" % name,
                  (zahl(summe, "fremd_cordic")[0] or 0) > 0 and (zahl(summe, "fremd_div")[0] or 0) > 0
                  and (zahl(summe, "rueckstau")[0] or 0) > 0,
                  "CORDIC %s fremd, %s Takte warten; Teiler %s fremd; Rückstau %s-mal" % (
                      zahl(summe, "fremd_cordic")[0], zahl(summe, "cq_warte")[0], zahl(summe, "fremd_div")[0],
                      zahl(summe, "rueckstau")[0]))
        erg[name] = (summe, os.path.join(ordner, "sim.rpt"))
    return erg, sz


F_RPT = ["nr", "maske", "vorw", "n", "wy", "dok", "zmin", "zmax", "a_zp", "a_fft", "done_fft", "done_zp", "w1", "w240", "commit"]
E1_PLAN = 1066                     # ng/fpga/einbau_plan_c.md §1.3 Nr. 1: E1 mit 1 066 Takten angesetzt


def f6_zeit(erg):
    v = [dict(zip(F_RPT, [int(a) for a in z.split()[1:]])) for z in open(erg["f1_real"][1]) if z.startswith("F ")]
    if not v:
        merke("F6", "Zeitbericht Form 1 vorhanden", False)
        return []
    tab = []

    def zeile(text, sel, f):
        w = [x[f] for x in sel]
        if w:
            tab.append((text, min(w), max(w), len(w)))
    wi = [x for x in v if x["vorw"]]
    dr = [x for x in v if not x["vorw"]]
    zeile("Annahme → Nenner fertig, ng_eq wartet auf das erste SE", v, "wy")
    zeile("Annahme → dritte Division fertig (div_ok)", v, "dok")
    zeile("D1: letzter FFT-Wert → zp_s (kleinster Wert je Auftrag)", v, "zmin")
    zeile("D1: letzter FFT-Wert → zp_s (größter Wert je Auftrag)", v, "zmax")
    zeile("letztes zp_s → Steigung a (a_valid)", v, "a_zp")
    zeile("letzter FFT-Wert des letzten SE → a_valid", v, "a_fft")
    zeile("E1: letztes zp_s → done, Zweig wiener", wi, "done_zp")
    zeile("E1: letztes zp_s → done, Zweig dreh", dr, "done_zp")
    zeile("letzter FFT-Wert des letzten SE → done, Zweig wiener", wi, "done_fft")
    zeile("letzter FFT-Wert des letzten SE → done, Zweig dreh", dr, "done_fft")
    zeile("E2: done → erster Softwert", v, "w1")
    zeile("E2: done → Softwert 240 (Zelle 119, Bit 1; sw_ende einen Takt später)", v, "w240")
    zeile("E2: done → w_commit (Demapper frei, alle 520 Zellen)", v, "commit")
    g = max(x["done_fft"] for x in v)
    merke("F6", "Form 1: letzter FFT-Wert → done unter dem Ansatz des Plans für E1 (%d Takte, §1.3 Nr. 1)" % E1_PLAN,
          g < E1_PLAN, "höchstens %d Takte (wiener %d, dreh %d)" % (g, max([x["done_fft"] for x in wi] or [0]),
                                                                  max([x["done_fft"] for x in dr] or [0])))
    w = max(x["w240"] for x in v)
    merke("F6", "Form 1: Softwert 240 höchstens 260 Takte nach done (sw_ende 261 nach sw_start, ng_rx_slot.v Kopf)", w <= 260,
          "%d … %d Takte" % (min(x["w240"] for x in v), w))
    d = max(x["dok"] for x in v)
    merke("F6", "Form 1: die drei Divisionen sind vor dem ersten SE fertig (ohne fremde Aufträge, erstes SE nach 900 Takten)",
          d < 900, "div_ok höchstens %d Takte nach der Annahme" % d)
    return tab


MUTANTEN_F1 = (
    # Name, Modul, alt, neu (der Lauf f1_dicht muss jeden Mutanten als FAIL melden)
    ("f1_zweig_immer_dreh", "ng_eq", "vorw    <= job_vorw;", "vorw    <= 1'b0;"),
    ("f1_tafel_dq_immer_wort2", "ng_eq", "S_FC:    wsel = 3'd2 + {1'b0, ix[1:0]};", "S_FC:    wsel = 3'd2;"),
    ("f1_tafel_d6_wort0", "ng_eq", "default: wsel = 3'd1;                           // {D6_2, D6_1, D6_0}",
     "default: wsel = 3'd0;"),
    ("f1_nachstufe_g1_mit_nsf0", "ng_eq", "T_F1:    ns_n = nsf1;", "T_F1:    ns_n = nsf0;"),
    ("f1_maske_alle_gehoert", "ng_eq", "wire               hoert = msk4[ix[1:0]];", "wire               hoert = 1'b1;"),
    ("f1_steigung_ohne_konj", "ng_eq", "o_x1 = {6'd0, pd}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;",
     "o_x1 = {6'd0, pd}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i);"),
    ("f1_steigung_a_out_alt", "ng_eq", "a_out   <= ca_phase;", "a_out   <= a0;"),
    ("f1_nq22_ohne_ueberlauf", "ng_eq", "wire               nq_sat = nqs || (|nnc[39:29]) || ((&nnc[28:0]) && nqb);",
     "wire               nq_sat = (|nnc[39:29]) || ((&nnc[28:0]) && nqb);"),
    ("f1_den_ohne_untergrenze", "ng_eq", "wire [23:0]        fmd_w  = fsh_w[6] ? F1_MD_MIN : nnc[23:0];",
     "wire [23:0]        fmd_w  = nnc[23:0];"),
    ("f1_mal16_als_mal8", "ng_eq", "wire signed [24:0] xh0 = ps0 ? (xn0 <<< 4) : xn0;", "wire signed [24:0] xh0 = ps0 ? (xn0 <<< 3) : xn0;"),
    ("f1_x0_ohne_npd", "ng_eq", "o_x0 = pdg ? {6'd0, pd} : 25'd0; o_y0 = {1'b0, r13};", "o_x0 = 25'd0; o_y0 = {1'b0, r13};"),
    ("f1_u_ohne_eins", "ng_eq", "o_x0 = vorw ? 25'sd65536 : 25'sd0; o_y0 = 18'sd1;", "o_x0 = 25'sd0; o_y0 = 18'sd1;"),
    ("f1_zelle_ab_0", "ng_eq", "jc      <= z40({2'b00, se_nr(job_maske, 2'd0)});", "jc      <= 10'd0;"),
    ("f1_wiener_c_aus_speicher", "ng_eq", "wire signed [17:0] cf_r  = !hoert ? 18'sd0 : (vorw ? 18'sd65536 : $signed(cm_q[35:18]));",
     "wire signed [17:0] cf_r  = !hoert ? 18'sd0 : $signed(cm_q[35:18]);"),
)


def f7_mutanten(saetze_f1):
    ordner = os.path.join(B, "f1_mut")
    n = lauf_dateien(ordner, saetze_f1)
    exe, rc, sek = bau(os.path.join(ordner, "obj_dir"), os.path.join(LOG, "bau_f1_mut.log"))
    rc, summe, sek2 = sim(exe, ordner, n, 1, 5) if exe else (1, "", 0)
    merke("F7", "Kontrolllauf f1_dicht ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Steuerbereiche, %s Werte, %s Fehler" % (n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0]))
    shutil.rmtree(os.path.join(ordner, "obj_dir"), ignore_errors=True)
    for name, modul, alt, neu in MUTANTEN_F1:
        quelle = os.path.join(RTL, modul + ".v")
        txt = open(quelle).read()
        if txt.count(alt) != 1:
            merke("F7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, modul + ".v")
        open(mq, "w").write(txt.replace(alt, neu))
        exe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {quelle: mq})
        if exe is None:
            merke("F7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(exe, ordner, n, 1, 5, aus=mdir)
        merke("F7", "Mutant %s (%s) wird erkannt" % (name, modul), summe.startswith("NG_TB_SIM FAIL") or rc2 != 0,
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- Formen 2 und 3
VEKC3 = os.path.join(HERE, "vek_c3")   # fertiger Satz: ng/sim/schlitz_vektoren.py ORDNER --block --start 1 (Bericht C3.3)
FB_FELDER = sf.FB_E1_FELDER
FB_VERGLEICH = ["Yr", "Yi", "z_r", "z_i", "zelle_r", "zelle_i", "zp_r", "zp_i"] + FB_FELDER + [
    "phi", "c_r", "c_i", "zr_r", "zr_i", "u_r", "u_i", "d_r", "d_i", "gamma", "Gamma", "x", "y", "G", "hx", "hy", "soft"]
FB_N = {2: 9, 3: 4}


def satz_fb(name, form, vorw, Xr, Xi, e, Hr, Hi, gs, SZ, nn, PH, T, jstufe=0, ger=0, kpx=0, maske=0):
    """Ein Auftrag der Form 2 (Systemblock) oder 3 (Anfrage) für den Prüfstand: Eingänge von ng_eq (Xr/Xi (N, 64) der
    Blocksymbole, e (N + 1,) = e_ref, e_0 …) und Sollwerte (T = sf.block_ab_d1). Aufbau: Kopf von tb_eq_demap.v
    „Formen 2 und 3“."""
    N = FB_N[form]
    ein = [0] * NE
    for n in range(N):
        for f in range(64):
            ein[O_X + 64 * n + f] = ((int(Xr[n, f]) & 0xFFFFFF) << 24) | (int(Xi[n, f]) & 0xFFFFFF)
        ein[O_EXP + n] = int(e[n + 1])
    for i in range(44):
        ein[O_HH + i] = p18(Hr[i], Hi[i])
        ein[O_GS + i] = int(gs[i])
    so = [0] * NS
    g = lambda f: T[f][0]
    for n in range(N):
        for i in range(44):
            so[O["Y"] + 44 * n + i] = p18(g("Yr")[n, i], g("Yi")[n, i])
            so[O["Z"] + 44 * n + i] = p18(g("z_r")[n, i], g("z_i")[n, i])
        so[O["ZP"] + n] = p19(g("zp_r")[n], g("zp_i")[n])
        so[O["PHI"] + n] = int(g("phi")[n])
        so[O["C"] + n] = p18(g("c_r")[n], g("c_i")[n])
        so[O["ZR"] + n] = p18(g("zr_r")[n], g("zr_i")[n])
        so[O["U"] + n] = p18(g("u_r")[n], g("u_i")[n])
        so[O["D"] + n] = p18(g("d_r")[n], g("d_i")[n])
        so[O["GA"] + n] = int(g("gamma")[n])
        so[O["GG"] + n] = int(g("Gamma")[n])
    for j in range(40 * N):
        so[O["ZEL"] + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        so[O["XY"] + j] = p18(g("x")[j], g("y")[j])
        so[O["G"] + j] = int(g("G")[j])
        so[O["HA"] + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for f, n in F1_EQ_PLATZ.items():
        so[O["EQ"] + n] = int(T[f][0])
    for n, f in enumerate(FB_FELDER):
        so[O["F1"] + n] = int(T[f][0])
    soft = g("soft")                                   # (80·N,) Reihenfolge e = 2j + i
    n = 0
    for j in range(40 * N):
        for i in range(2):
            so[O["SW"] + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
            so[O["SE"] + i * 520 + j] = int(soft[2 * j + i])
            n += 1
    sl = [0, 2, 1040, int(e[0]), int(SZ), int(nn), int(PH), int(ger), int(kpx), 0, 0, int(form), int(maske), int(vorw),
          int(jstufe), 0]
    return dict(name=name, nr=0, qm=2, E=1040, ger=ger, kpx=kpx, slot=sl, ein=ein, soll=so, form=int(form), maske=int(maske),
                vorw=int(vorw), N=N)


def eingaenge_fb_aus_ordner(d):
    """Eingänge von ng_eq aus den Vektordateien eines Falls bl_NNN, blfolge_NNN/sSS (info_bl.hex) oder bleq_NNN
    (info_bleq.hex); Formate im Kopf von ng/sim/schlitz_vektoren.py „Formen 2 und 3“"""
    wien = sv.lies(os.path.join(d, "wien.hex"), 64)
    if os.path.isfile(os.path.join(d, "info_bl.hex")):
        info = sv.lies(os.path.join(d, "info_bl.hex"), 64)
        ref = sv.lies(os.path.join(d, "ref.hex"), 64)
        form, vorw, N, x0s, nn, PH, strom = info[0], info[2], info[8], info[14], ref[20], ref[21], True
    else:
        info = sv.lies(os.path.join(d, "info_bleq.hex"), 64)
        form, vorw, N, x0s, nn, PH, strom = info[0], info[1], info[2], info[3], info[6], info[7], False
    fr, fi = sv.lies_paar(os.path.join(d, "fft.hex"), 24)
    e = np.array(sv.lies(os.path.join(d, "exp.hex")), dtype=np.int64)
    hr, hi = sv.lies_paar(os.path.join(d, "h.hex"), 18)
    gs = np.array(sv.lies(os.path.join(d, "gs.hex")), dtype=np.int64)
    return dict(info=info, form=form, vorw=vorw, N=N, x0_sat=x0s, strom=strom, Xr=fr.reshape(N + 1, 64)[1:],
                Xi=fi.reshape(N + 1, 64)[1:], e=e, Hr=hr, Hi=hi, gs=gs, SZ=wien[1], nn=nn, PH=PH)


def rechne_fb(x):
    a1 = lambda v: np.array([v], dtype=np.int64)
    return sf.block_ab_d1(x["Xr"][None].astype(np.int64), x["Xi"][None].astype(np.int64), x["e"][None, 1:], a1(x["e"][0]),
                          x["Hr"][None], x["Hi"][None], x["gs"][None], a1(x["SZ"]), a1(x["nn"]), a1(x["PH"]), int(x["form"]),
                          a1(x["vorw"]))


def datei_gleich_fb(d, T, form):
    """Alle Vektordateien eines Falls der Formen 2/3 (y … soft_e, 16 Dateien) gegen block_ab_d1"""
    N = FB_N[form]
    d6 = sf.fb_tafel(form)["d6"]
    p = lambda n: os.path.join(d, n)
    g = lambda f: T[f][0]
    ok = True
    r, i = sv.lies_paar(p("y.hex"), 18); ok &= (r == g("Yr").ravel()).all() and (i == g("Yi").ravel()).all()
    r, i = sv.lies_paar(p("z.hex"), 18); ok &= (r == g("z_r").ravel()).all() and (i == g("z_i").ravel()).all()
    r, i = sv.lies_paar(p("zelle.hex"), 18); ok &= (r == g("zelle_r")).all() and (i == g("zelle_i")).all()
    r, i = sv.lies_paar(p("zp.hex"), 19); ok &= (r == g("zp_r")).all() and (i == g("zp_i")).all()
    ok &= sv.lies(p("eq1.hex"), 64) == [int(T[f][0]) for f in FB_FELDER]
    ok &= sv.lies(p("se.hex"), 64) == [v for n in range(N) for v in (int(g("phi")[n]), int(g("gamma")[n]),
                                                                    int(g("Gamma")[n]), int(d6[n]))]
    for n, (fa, fb) in (("c", ("c_r", "c_i")), ("zr", ("zr_r", "zr_i")), ("u", ("u_r", "u_i")), ("d", ("d_r", "d_i")),
                        ("xy", ("x", "y"))):
        r, i = sv.lies_paar(p(n + ".hex"), 18)
        ok &= (r == g(fa)).all() and (i == g(fb)).all()
    ok &= sv.lies(p("g.hex")) == [int(v) for v in g("G")]
    ok &= sv.lies(p("hart.hex")) == [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]
    soft = g("soft")
    ok &= sv.lies(p("soft_e.hex"), 6) == [int(v) for v in soft]
    ok &= sv.lies(p("soft_schreib.hex")) == [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                            for j in range(40 * N) for i in range(2)]
    return bool(ok)


def zusatzfaelle_fb(basis):
    """Zusatzfälle der Formen 2/3 über sf.block_ab_d1: Eingänge von ng_eq über den ganzen Wertebereich und an den Rändern
    (Nenner A_k·PD über 2^32, Untergrenze, NQ22, Blockexponenten, Eckwert zp = +2^17 mit gesättigtem X0). basis: dict
    Form → Eingänge eines Vektorfalls (Vorlage für die Felder)."""
    rng = np.random.default_rng([4253, 11])
    aus = []

    def neu(name, x, jstufe=0, ger=0, kpx=0, maske=0):
        T = rechne_fb(x)
        aus.append((name, satz_fb(name, x["form"], x["vorw"], x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"],
                                  x["nn"], x["PH"], T, jstufe, ger, kpx, maske), T))
        return T

    def kopie(form, **kw):
        x = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in basis[form].items()}
        x.update(kw)
        return x

    def zufall(x, voll=True):
        N = FB_N[x["form"]]
        g = 1 << 23 if voll else 4
        x["Xr"] = rng.integers(-g, g, (N, 64)); x["Xi"] = rng.integers(-g, g, (N, 64))
        x["e"] = rng.integers(0, 15, N + 1)
        h = 1 << 17 if voll else 4
        x["Hr"] = rng.integers(-h, h, 44); x["Hi"] = rng.integers(-h, h, 44)
        x["gs"] = rng.integers(0, 1 << 17 if voll else 4, 44)
        return x
    # Z0 … Z11: beide Formen × beide Zweige, je drei Fälle Zufall über den ganzen Wertebereich; angelegte Stufe, Maske,
    # gerade, komplex beliebig (ohne Bedeutung bei den Formen 2/3)
    for form in (2, 3):
        for vorw in (1, 0):
            for k in range(3):
                x = zufall(kopie(form, vorw=vorw))
                x["SZ"] = int(rng.integers(0, 23)); x["nn"] = int(rng.integers(0, 1 << int(rng.integers(8, 41))))
                x["PH"] = int(rng.integers(0, 1 << 40))
                neu("zusatzb/zufall_f%d_%s%d" % (form, "w" if vorw else "d", k), x, jstufe=int(rng.integers(0, 15)),
                    ger=int(rng.integers(0, 2)), kpx=int(rng.integers(0, 2)), maske=int(rng.integers(0, 8)))
    # Z12 … Z15: gs = 2^17 − 1 überall (PD = 524 284): A1·PD der Form 2 über 2^32 (Bits 34:32 des Nennerwegs), dazu NQ22
    # gesättigt (SZ = 2, nn = 2^40 − 1); beide Formen, beide Zweige
    for form in (2, 3):
        for vorw in (1, 0):
            x = kopie(form, vorw=vorw); x["gs"][:] = (1 << 17) - 1; x["nn"], x["SZ"] = (1 << 40) - 1, 2
            neu("zusatzb/gs_max_f%d_%s" % (form, "w" if vorw else "d"), x)
    # Z16 … Z18: PD = 0 (gs an den Piloten 0): „dreh“ DEN = 0 → Untergrenze beider Nenner; „wiener“ DEN = NQ22 << 8
    for form, vorw in ((2, 0), (2, 1), (3, 1)):
        x = kopie(form, vorw=vorw); x["gs"][sf.PILOT_I] = 0
        neu("zusatzb/pd_0_f%d_%s" % (form, "w" if vorw else "d"), x)
    # Z19/Z20: alles 0 (nn = PH = 0, gs = 0, X = 0), „wiener“: DEN = 0 → Untergrenze, AS = 0 → a = 0
    for form in (2, 3):
        x = kopie(form, vorw=1); x["Xr"][:] = 0; x["Xi"][:] = 0; x["gs"][:] = 0; x["nn"], x["PH"], x["SZ"] = 0, 0, 0
        neu("zusatzb/null_f%d" % form, x)
    # Z21: NQ22 beim Linksschieben übergelaufen (SZ = 0, nn = 2^39); Z22: NQ22 an der Sättigung durch das Rundungsbit
    x = kopie(3, vorw=1); x["nn"], x["SZ"] = 1 << 39, 0
    neu("zusatzb/nq_links_ueber_f3", x)
    x = kopie(2, vorw=1); x["nn"], x["SZ"] = (1 << 30) - 1, 3
    neu("zusatzb/nq_rundung_satt_f2", x)
    # Z23/Z24: d = −12 (e_ref 14, e_n 0) und d = +16 (e_ref 0, e_n 14)
    x = kopie(2, vorw=0); x["e"] = np.array([14] + [0] * 9); neu("zusatzb/d_minus12_f2", x)
    x = kopie(3, vorw=1); x["e"] = np.array([0] + [14] * 4); neu("zusatzb/d_plus16_f3", x)
    # Z25 … Z28: Eckwert zp = +2^17 an allen Blocksymbolen (z an allen vier Piloten gesättigt mit dem Vorzeichen der
    # Pilotzeile): H = (2^17 − 1, 0), SZ = 0, X an den Pilotträgern ±(2^23 − 1). Bei Form 2 „wiener“ wird Σ zr > 2^20:
    # 16·S0 passt nicht in s25, X0 ist gesättigt (x0_sat = 1) – der Weg 16·S0 über den B-Eingang des Multiplizierers
    for form in (2, 3):
        N = FB_N[form]
        for vorw in (1, 0):
            x = zufall(kopie(form, vorw=vorw))
            x["Hr"][:] = 131071; x["Hi"][:] = 0; x["SZ"] = 0; x["e"] = np.array([3] * (N + 1))
            for n in range(N):
                for pn, i in enumerate(sf.PILOT_I):
                    v = int(sf.PIL[n, pn]) * ((1 << 23) - 1)
                    x["Xr"][n, sf.BIN[i]] = v; x["Xi"][n, sf.BIN[i]] = v
            neu("zusatzb/zp_ecke_f%d_%s" % (form, "w" if vorw else "d"), x)
    # Z29: kleine Werte (Rundungsgrenzen, Nullen), „wiener“
    x = zufall(kopie(2, vorw=1), voll=False); x["SZ"], x["nn"], x["PH"] = 0, 5, 7
    neu("zusatzb/klein_f2", x)
    # Z30/Z31: großes Signal gegen kleinen Nenner: G0, G1 und u gesättigt (gs klein, zp groß)
    for form, vorw in ((2, 1), (3, 0)):
        x = zufall(kopie(form, vorw=vorw)); x["gs"][:] = 1; x["SZ"], x["nn"], x["PH"] = 6, 3, 9
        neu("zusatzb/g_satt_f%d_%s" % (form, "w" if vorw else "d"), x)
    return aus


def b2_tafeln():
    rom = lies_rom(ROMS["FORM_FILE"])
    txt = open(os.path.join(RTL, "ng_eq.v")).read()
    m = re.search(r"localparam \[3:0\] FB_N2 = 4'd(\d+), FB_N3 = 4'd(\d+);", txt)
    nn_ = (int(m.group(1)), int(m.group(2))) if m else (-1, -1)
    merke("B2", "Zahl der Blocksymbole FB_N2, FB_N3 in ng_eq = schlitz_fest.FORMEN = Tafelworte 0x20, 0x30",
          len(rom) == 144 and nn_ == (len(sf.FORMEN[2][0]), len(sf.FORMEN[3][0])) == (rom[0x20], rom[0x30]) == (9, 4),
          "N = %d, %d" % nn_)
    gut = len(rom) == 144
    for form in (2, 3):
        T = sf.fb_tafel(form)
        w = rom[16 * form + 10: 16 * form + 16] if gut else [0] * 6
        d6 = [vz((w[n // 4] >> (8 * (n % 4))) & 0xFF, 8) for n in range(12)]
        gut &= d6[:T["N"]] == list(T["d6"]) and not any(d6[T["N"]:]) and list(T["d2"]) == [2 * n - (T["N"] - 1) for n in range(T["N"])]
        gut &= list(T["d6"]) == [3 * v for v in T["d2"]]
        gut &= (w[3] & 0xFFFF, w[3] >> 16) == (T["a0"], T["a1"])
        gut &= (w[4] & 0x7FFFFF, (w[4] >> 24) & 0x1F) == (T["cn0"], T["k0"])
        gut &= (w[5] & 0x7FFFFF, (w[5] >> 24) & 0x1F) == (T["cn1"], T["k1"])
        gut &= max(T["a0"], T["a1"]) < 65536 and T["w_nq"] == sf.F1_W_NQ    # A_k·PD < 2^35 (Nennerweg von ng_eq, Kopf)
        # Pilotzeile n und Lage n + 1 in den Worten 16·f + 1 + n (ng_eq nimmt die Zeile n ohne Tafel)
        gut &= all(rom[16 * form + 1 + n] == ((n << 8) | (n + 1)) for n in range(T["N"]))
    merke("B2", "Tafelworte 16·f + 10 … 15 (D6, A0/A1, K0/CN0, K1/CN1) = schlitz_fest.fb_tafel; D6 = 3·D2, D2 = 2n − (N − 1); "
          "Zeile n", gut, "Formen 2, 3; A_k < 65 536")


def b3_vektoren(saetze_f1_basis):
    """Fertiger Satz ng/tb/eq_demap/vek_c3: bl_NNN, bleq_NNN, blfolge_NNN/sSS (darin auch Steuerbereiche Form 1 mit
    T3-Worten). → Liste (name, satz, T) in der Reihenfolge des Laufs"""
    ordner = []
    for w in sorted(os.listdir(VEKC3)) if os.path.isdir(VEKC3) else []:
        pf = os.path.join(VEKC3, w)
        if w.startswith("bl_") or w.startswith("bleq_"):
            ordner.append(("bl/" + w, pf))
        elif w.startswith("blfolge_"):
            for s in sorted(os.listdir(pf)):
                if s.startswith("s") and os.path.isdir(os.path.join(pf, s)):
                    ordner.append(("bl/%s/%s" % (w, s), os.path.join(pf, s)))
    n_bl = sum(1 for n, _ in ordner if n.startswith("bl/bl_"))
    n_eq = sum(1 for n, _ in ordner if n.startswith("bl/bleq_"))
    n_fo = sum(1 for n, _ in ordner if n.startswith("bl/blfolge_"))
    merke("B3", "Blocksatz vorhanden (ng/tb/eq_demap/vek_c3 = schlitz_vektoren.py --block, Startwert 1)",
          (n_bl, n_eq, n_fo) == (34, 18, 19), "%d bl, %d bleq, %d Schritte in 3 Folgen" % (n_bl, n_eq, n_fo))
    saetze, basis = [], {}
    n_d = n_ein = n_strom = n_fb = n_sat = n_f1 = n_f1ok = 0
    kombi = set()
    for name, d in ordner:
        if os.path.isfile(os.path.join(d, "info_sb.hex")):
            # Schritt einer Folge, der ein Steuerbereich ist (Form 1; die Steuerworte im Kode T3 berühren ng_eq nicht)
            x = eingaenge_f1_aus_ordner(d)
            T = rechne_f1(x)
            n_f1 += 1
            n_f1ok += int(datei_gleich_f1(d, T))
            saetze.append((name, satz_f1(name, x["maske"], x["vorw"], x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"],
                                         x["SZ"], x["nn"], x["PH"], T), T))
            continue
        x = eingaenge_fb_aus_ordner(d)
        basis.setdefault(x["form"], x)
        T = rechne_fb(x)
        n_fb += 1
        n_d += int(datei_gleich_fb(d, T, x["form"]) and int(T["x0_sat"][0]) == x["x0_sat"] and x["N"] == FB_N[x["form"]])
        n_sat += int(T["x0_sat"][0])
        if x["strom"]:
            # Gegenprobe: ganzer Empfänger aus dem Abtaststrom (schlitz_fest.empfange_block)
            info = x["info"]
            sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
            k = sv.ktx_lies(d, "ktx_ein")
            Z = sf.empfange_block(sr[None], si[None], info[3], k, x["form"], mitteln=info[6], sh_max=info[7])
            n_strom += 1
            n_ein += int((Z["Xr"][0] == x["Xr"]).all() and (Z["Xi"][0] == x["Xi"]).all() and (Z["e"][0] == x["e"]).all()
                         and (Z["H_r"][0] == x["Hr"]).all() and (Z["H_i"][0] == x["Hi"]).all() and (Z["gs"][0] == x["gs"]).all()
                         and Z["SZ"][0] == x["SZ"] and Z["nn"][0] == x["nn"] and Z["PH"][0] == x["PH"]
                         and int(Z["vorw"][0]) == x["vorw"] and all(np.array_equal(T[f], Z[f]) for f in FB_VERGLEICH))
        kombi.add((x["form"], x["vorw"]))
        saetze.append((name, satz_fb(name, x["form"], x["vorw"], x["Xr"], x["Xi"], x["e"], x["Hr"], x["Hi"], x["gs"], x["SZ"],
                                     x["nn"], x["PH"], T), T))
    merke("B3", "block_ab_d1 aus den Eingängen von ng_eq = Vektordateien y … soft_e (16 Dateien je Fall), x0_sat wie im Fall",
          n_d == n_fb and n_fb > 0, "%d von %d Aufträgen der Formen 2/3; X0 gesättigt in %d Fällen" % (n_d, n_fb, n_sat))
    merke("B3", "empfange_block aus Abtaststrom und Kontext = Eingänge von ng_eq und alle %d Felder G1 … G3" % len(FB_VERGLEICH),
          n_ein == n_strom and n_strom > 0, "%d von %d Aufträgen mit Abtaststrom (bl, blfolge)" % (n_ein, n_strom))
    merke("B3", "Folgen: Steuerbereiche (Form 1) zwischen den Systemblöcken = steuer_ab_d1 = Vektordateien", n_f1ok == n_f1 and n_f1 > 0,
          "%d von %d Steuerbereichen" % (n_f1ok, n_f1))
    zus = zusatzfaelle_fb(basis) if len(basis) == 2 else []
    for _, x, _ in zus:
        kombi.add((x["form"], x["vorw"]))
    gross = sum(1 for _, x, T in zus if x["form"] == 2 and sf.fb_tafel(2)["a1"] * int(T["PD"][0]) >= 1 << 32)
    eck = sum(int((T["zp_r"] == 1 << 17).sum() + (T["zp_i"] == 1 << 17).sum()) for nm, _, T in zus if "zp_ecke" in nm)
    sat_z = sum(int(T["x0_sat"][0]) for _, _, T in zus)
    merke("B3", "Zusatzfälle über block_ab_d1; beide Formen × beide Zweige; A1·PD ≥ 2^32, Eckwert zp = +2^17, X0 gesättigt kommen vor",
          len(zus) == 32 and len(kombi) == 4 and gross > 0 and eck > 0 and sat_z > 0,
          "%d Fälle, %d Kombinationen Form/Zweig, A1·PD ≥ 2^32 in %d Fällen, zp = +2^17 an %d Stellen, x0_sat in %d Fällen"
          % (len(zus), len(kombi), gross, eck, sat_z))
    alle = saetze + zus
    for nn_, (_, x, _) in enumerate(alle):
        x["slot"][9] = nn_ & 0xFF
        x["slot"][10] = nn_
    merke("B3", "Aufträge im Lauf ≤ MAXSLOT = %d" % MAXSLOT, len(alle) <= MAXSLOT, "%d" % len(alle))
    return alle


def abdeckung_fb(alle):
    g, z = {}, {}

    def upd(k, v):
        v = np.asarray(v)
        a, b = int(v.min()), int(v.max())
        o = g.get(k, (a, b))
        g[k] = (min(o[0], a), max(o[1], b))

    def zaehl(k, n):
        z[k] = z.get(k, 0) + int(n)
    for _, x, T in alle:
        if x.get("form") not in (2, 3):
            continue
        tf = sf.fb_tafel(x["form"])
        N = tf["N"]
        e = np.array([x["slot"][3]] + [x["ein"][O_EXP + n] for n in range(N)])
        upd("d = 2 + e_n − e_ref", 2 + e[1:] - e[0])
        upd("SZ", x["slot"][4]); upd("SHL", T["SHL"]); upd("PD", T["PD"]); upd("a", T["a"])
        upd("zp", np.r_[T["zp_r"].ravel(), T["zp_i"].ravel()])
        upd("A1·PD", tf["a1"] * T["PD"])
        upd("nb0 − K0 (Schiebung Nachstufe G0)", T["nb0"] - tf["k0"]); upd("nb1 − K1 (Schiebung Nachstufe G1)", T["nb1"] - tf["k1"])
        upd("X0", np.r_[T["X0_r"], T["X0_i"]]); upd("S0", np.r_[T["S0_r"], T["S0_i"]]); upd("S1", np.r_[T["S1_r"], T["S1_i"]])
        upd("G0, G1", np.r_[T["G0_r"], T["G0_i"], T["G1_r"], T["G1_i"]]); upd("u", np.r_[T["u_r"].ravel(), T["u_i"].ravel()])
        upd("d_n", np.r_[T["d_r"].ravel(), T["d_i"].ravel()]); upd("gamma", T["gamma"]); upd("q", T["soft"])
        zaehl("X0 gesättigt (x0_sat)", T["x0_sat"][0])
        zaehl("A1·PD ≥ 2^32", tf["a1"] * int(T["PD"][0]) >= 1 << 32)
        zaehl("NQ22 gesättigt (2^29 − 1)", T["NQ22"][0] == (1 << sf.F1_W_NQ) - 1)
        zaehl("DEN0 an der Untergrenze 2^(K0 − 1)", T["DEN0"][0] == 1 << (tf["k0"] - 1))
        zaehl("DEN1 an der Untergrenze 2^(K1 − 1)", T["DEN1"][0] == 1 << (tf["k1"] - 1))
        zaehl("Form %d Zweig %s" % (x["form"], "wiener" if x["vorw"] else "dreh"), 1)
    return ["%-36s %d … %d" % (k, a, b) for k, (a, b) in g.items()] + ["%-36s %d Fälle" % (k, v) for k, v in sorted(z.items())]


# Name, Satz („bl“ = alle Aufträge der Formen 2/3 samt den Steuerbereichen der Folgen, „misch4“ = Formen 2, 0, 3, 1 im
# Wechsel unmittelbar hintereinander), Modus, Startwert
LAEUFE_FB = [("bl_real", "bl", 0, 7), ("bl_dicht", "bl", 1, 8), ("form_misch", "misch4", 1, 9)]


def misch4_satz(saetze, saetze_f1, saetze_fb):
    """Zwei Aufträge verschiedener Form unmittelbar hintereinander: Form 2, 0, 3, 1 im Wechsel (je 8)"""
    wahl = ("std/rx_000", "std/rx_007", "std/rx_025", "zusatz/d_folge", "zusatz/gs_max", "zusatz/zufall_1",
            "zusatz/zufall_3", "zusatz/shl_47")            # darunter komplex = 0 (gs_max, zufall_3) und gerade = 0
    a = [s for s in kurz_auswahl(saetze) if s[0] in wahl]
    if len(a) != 8:
        a = kurz_auswahl(saetze)[:8]
    b = [s for s in saetze_f1 if s[0].startswith("sb/sb_0")][:8]
    c2 = [s for s in saetze_fb if s[1].get("form") == 2][:4] + [s for s in saetze_fb if s[1].get("form") == 2 and "zusatzb" in s[0]][:4]
    c3 = [s for s in saetze_fb if s[1].get("form") == 3][:4] + [s for s in saetze_fb if s[1].get("form") == 3 and "zusatzb" in s[0]][:4]
    aus = []
    for n in range(8):
        for q in (c2, a, c3, b):
            if n < len(q):
                name, x, T = q[n]
                y = dict(x)
                y["slot"] = list(x["slot"])
                y["slot"][9] = len(aus)
                aus.append((name, y, T))
    return aus


def b5_laeufe(exe, saetze, saetze_f1, saetze_fb):
    erg = {}
    sz = {"bl": saetze_fb, "misch4": misch4_satz(saetze, saetze_f1, saetze_fb)}
    for name, satz, modus, seed in LAEUFE_FB:
        ordner = os.path.join(B, name)
        n = lauf_dateien(ordner, sz[satz])
        rc, summe, sek = sim(exe, ordner, n, modus, seed)
        nfb = sum(1 for _, x, _ in sz[satz] if x.get("form") in (2, 3))
        nf1 = sum(1 for _, x, _ in sz[satz] if x.get("form") == 1)
        merke("B5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%d Aufträge (%d der Formen 2/3, %d Steuerbereiche), %s Werte, %s Fehler, %s Takte, %.0f s"
              % (n, nfb, nf1, zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "takte")[0], sek))
        for k, (kurz, text) in enumerate(ARTEN):
            if kurz == "dec" or (satz == "bl" and kurz in ARTEN_OHNE_F1):
                continue
            c, f, s = zahl(summe, "k%d" % k)
            merke("B5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        if modus == 1:
            merke("B5", "%s: Störung wirksam (fremde Aufträge, Rückstau am Softwertpuffer)" % name,
                  (zahl(summe, "fremd_cordic")[0] or 0) > 0 and (zahl(summe, "fremd_div")[0] or 0) > 0
                  and (zahl(summe, "rueckstau")[0] or 0) > 0,
                  "CORDIC %s fremd, %s Takte warten; Teiler %s fremd; Rückstau %s-mal" % (
                      zahl(summe, "fremd_cordic")[0], zahl(summe, "cq_warte")[0], zahl(summe, "fremd_div")[0],
                      zahl(summe, "rueckstau")[0]))
        if satz == "misch4":
            fo = [x.get("form", 0) for _, x, _ in sz[satz]]
            merke("B5", "%s: je zwei aufeinanderfolgende Aufträge haben verschiedene Form (2, 0, 3, 1 im Wechsel)" % name,
                  len(fo) == 32 and all(a != b for a, b in zip(fo, fo[1:])) and set(fo) == {0, 1, 2, 3}, "%d Aufträge" % len(fo))
        erg[name] = (summe, os.path.join(ordner, "sim.rpt"))
    # C3.12: überzähliges Blocksymbol je Auftrag der Formen 2/3 (tb +zusatz=1) – ng_eq nimmt nach N Symbolen keines
    # mehr auf (Wächter cap_ok mit nblk), setzt err_fft und rechnet unverändert; nur so ist nblk der Formen 2/3 sichtbar
    ordner = os.path.join(B, "bl_zusatz")
    n = lauf_dateien(ordner, sz["bl"])
    rc, summe, sek = sim(exe, ordner, n, 0, 10, zusatz=1)
    nfb = sum(1 for _, x, _ in sz["bl"] if x.get("form") in (2, 3))
    merke("B5", "Lauf bl_zusatz (je Auftrag der Formen 2/3 ein überzähliges Blocksymbol vor done): Summenzeile PASS",
          rc == 0 and summe.startswith("NG_TB_SIM PASS"), "%d Aufträge, %s Werte, %s Fehler, %.0f s"
          % (n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0], sek))
    merke("B5", "bl_zusatz: überzählige Blocksymbole nicht aufgenommen, err_fft gesetzt, Werte wie ohne",
          zahl(summe, "zusatz")[0] == nfb and zahl(summe, "err_fft")[0] == 1 and zahl(summe, "fehler")[0] == 0,
          "%s überzählige Symbole bei %d Aufträgen, err_fft %s" % (zahl(summe, "zusatz")[0], nfb, zahl(summe, "err_fft")[0]))
    erg["bl_zusatz"] = (summe, os.path.join(ordner, "sim.rpt"))
    return erg, sz


B_RPT = ["nr", "form", "vorw", "n", "wy", "dok", "zmin", "zmax", "a_zp", "a_fft", "done_fft", "done_zp", "w1", "wl", "commit",
         "a_done"]


def e1_gezaehlt(N, vorw):
    """Takte von a_valid bis done der Formen 2/3, aus dem Ablauf von ng_eq.v gezählt (Kopf „Formen 2 und 3“, Takte):
    26·N + 81 im Zweig „wiener“, je Blocksymbol 36 mehr im Zweig „dreh“ (CORDIC unmittelbar am Modul)"""
    return 26 * N + 81 + (0 if vorw else 36 * N)


def b6_zeit(erg):
    v = [dict(zip(B_RPT, [int(a) for a in z.split()[1:]])) for z in open(erg["bl_real"][1]) if z.startswith("B ")]
    if not v:
        merke("B6", "Zeitbericht Formen 2/3 vorhanden", False)
        return []
    tab = []

    def zeile(text, sel, f):
        w = [x[f] for x in sel]
        if w:
            tab.append((text, min(w), max(w), len(w)))
    zeile("Annahme → Nenner fertig, ng_eq wartet auf das erste Blocksymbol", v, "wy")
    zeile("Annahme → dritte Division fertig (div_ok)", v, "dok")
    zeile("D1: letzter FFT-Wert → zp_n (kleinster Wert je Auftrag)", v, "zmin")
    zeile("D1: letzter FFT-Wert → zp_n (größter Wert je Auftrag)", v, "zmax")
    gut = True
    text = []
    for form in (2, 3):
        N = FB_N[form]
        for vw, zw in ((1, "wiener"), (0, "dreh")):
            sel = [x for x in v if x["form"] == form and x["vorw"] == vw]
            zeile("Form %d %s: letztes zp_n → Steigung a (a_valid)" % (form, zw), sel, "a_zp")
            zeile("Form %d %s: a_valid → done (gezählt %d)" % (form, zw, e1_gezaehlt(N, vw)), sel, "a_done")
            zeile("Form %d %s: E1 letztes zp_n → done" % (form, zw), sel, "done_zp")
            zeile("Form %d %s: letzter FFT-Wert des letzten Blocksymbols → done" % (form, zw), sel, "done_fft")
            if sel:
                g = max(x["a_done"] for x in sel)
                soll = e1_gezaehlt(N, vw)
                gut &= abs(g - soll) <= 0.05 * soll + 4
                text.append("Form %d %s %d … %d (gezählt %d)" % (form, zw, min(x["a_done"] for x in sel), g, soll))
            else:
                gut = False
    merke("B6", "Formen 2/3: Takte von a_valid bis done wie aus dem Ablauf gezählt (ng_eq.v Kopf; Abweichung höchstens 5 % + 4)",
          gut, "; ".join(text))
    zeile("E2: done → erster Softwert", v, "w1")
    for form in (2, 3):
        zeile("Form %d E2: done → letzter Softwert der Form (%d Werte; sw_ende einen Takt später)" % (form, 80 * FB_N[form]),
              [x for x in v if x["form"] == form], "wl")
    zeile("E2: done → w_commit (Demapper frei, alle 520 Zellen)", v, "commit")
    g = max(x["done_fft"] for x in v)
    merke("B6", "Formen 2/3: letzter FFT-Wert → done unter dem Ansatz des Plans für E1 (%d Takte, §1.3 Nr. 1)" % E1_PLAN,
          g < E1_PLAN, "höchstens %d Takte (Form 2 %d, Form 3 %d; Naht §4.3 schätzt E1 ab zp auf 600 bzw. 330, ohne Frist)"
          % (g, max([x["done_fft"] for x in v if x["form"] == 2] or [0]), max([x["done_fft"] for x in v if x["form"] == 3] or [0])))
    merke("B6", "Formen 2/3: letzter Softwert der Form höchstens 20 + 80·N Takte nach done (sw_ende 21 + 80·N nach sw_start)",
          all(x["wl"] <= 20 + 80 * x["n"] for x in v), "Form 2 %s Takte, Form 3 %s Takte" % (
              sorted(set(x["wl"] for x in v if x["form"] == 2)), sorted(set(x["wl"] for x in v if x["form"] == 3))))
    d = max(x["dok"] for x in v)
    merke("B6", "Formen 2/3: die drei Divisionen sind vor dem ersten Blocksymbol fertig (erstes Symbol nach 900 Takten)",
          d < 900, "div_ok höchstens %d Takte nach der Annahme" % d)
    return tab


MUTANTEN_FB = (
    # Name, Modul, alt, neu (der Lauf bl_dicht muss jeden Mutanten als FAIL melden)
    ("fb_tafel_d6_wort_fest", "ng_eq", "wire [2:0]         wsb   = wfest ? wsel : (3'd2 + {1'b0, ix[3:2]});",
     "wire [2:0]         wsb   = wfest ? wsel : 3'd2;"),
    ("fb_tafel_form3_als_form2", "ng_eq", "wire [7:0]         fadr  = fb ? {3'b001, f3, 1'b1, wsb} : {2'b01, msk, wsel};",
     "wire [7:0]         fadr  = fb ? {3'b001, 1'b0, 1'b1, wsb} : {2'b01, msk, wsel};"),
    ("fb_d6_byte3_wie_byte2", "ng_eq", ": ((ix[1:0] == 2'd2) ? fq[23:16] : fq[31:24]));", ": fq[23:16]);"),
    ("fb_apd_ohne_bit32", "ng_eq", "wire [34:0]        apd_w  = dk ? {srx, sr} : {srmx, srm};",
     "wire [34:0]        apd_w  = dk ? {3'd0, sr} : {3'd0, srm};"),
    ("fb_steigung_ohne_referenz", "ng_eq", "o_x0 = {6'd0, pd}; o_y0 = eckb(zc_r); o_e0 = eckf(zc_r);",
     "o_x0 = 25'd0; o_y0 = eckb(zc_r); o_e0 = eckf(zc_r);"),
    ("fb_steigung_ohne_mal16", "ng_eq", "o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1; o_l = (am == nend);",
     "o_v = 1'b1; o_l = (am == nend);"),
    ("fb_steigung_ohne_konj", "ng_eq",
     "o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1; o_l = (am == nend);\n"
     "                    o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = eckb(zq_i); o_e0 = eckf(zq_i);\n"
     "                    o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;",
     "o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1; o_l = (am == nend);\n"
     "                    o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = eckb(zq_i); o_e0 = eckf(zq_i);\n"
     "                    o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i);"),
    ("fb_dreh_schiebung_16", "ng_eq", "T_DAB:   ns_n = ns_l ? (fb ? 5'd1 : 5'd16) : 5'd20;", "T_DAB:   ns_n = ns_l ? 5'd16 : 5'd20;"),
    ("fb_dreh_d2_ohne_schwerpunkt", "ng_eq", "wire signed [4:0]  d2_b  = $signed({ix[3:0], 1'b0}) - $signed({1'b0, nend});",
     "wire signed [4:0]  d2_b  = $signed({ix[3:0], 1'b0});"),
    ("fb_dreh_dq_aus_tafel", "ng_eq", "o_y1 = fb ? {{13{d2_b[4]}}, d2_b} : fq[17:0];", "o_y1 = fq[17:0];"),
    ("fb_x0_ohne_saettigung", "ng_eq", "if (xso_r)\n                srm[24:0] <= srm[31] ? 25'h1000000 : 25'h0FFFFFF;",
     "if (1'b0)\n                srm[24:0] <= srm[31] ? 25'h1000000 : 25'h0FFFFFF;"),
    ("fb_x0_ohne_npd", "ng_eq", "o_x0 = {6'd0, pd}; o_y0 = vorw ? {14'd0, nlim} : 18'sd0;", "o_x0 = {6'd0, pd}; o_y0 = 18'sd0;"),
    ("fb_x0_s0_mal_8", "ng_eq", "o_x0 = {s0r[23], s0r}; o_y0 = 18'sd16;", "o_x0 = {s0r[23], s0r}; o_y0 = 18'sd8;"),
    ("fb_zahl_form3_wie_form2", "ng_eq", "nblk    <= job_form[0] ? FB_N3 : FB_N2;", "nblk    <= FB_N2;"),
    ("fb_schleife_ende_wie_form1", "ng_eq", "nend    <= (job_form[0] ? FB_N3 : FB_N2) - 4'd1;", "nend    <= 4'd2;"),
    ("fb_gehoert_aus_maske", "ng_eq", "wire [3:0]         msk4  = fb ? 4'b1111 : {1'b0, msk};", "wire [3:0]         msk4  = {1'b0, msk};"),
    ("fb_stufe_vom_auftrag", "ng_eq",
     "if (job_form[1]) begin          // Formen 2, 3: QPSK, N Blocksymbole n = 0 … N − 1 ab Zelle 0\n"
     "                        stufe_r <= 4'd0;\n                        qc      <= 2'd0;\n",
     "if (job_form[1]) begin          // Formen 2, 3: QPSK, N Blocksymbole n = 0 … N − 1 ab Zelle 0\n"),
    ("fb_job_err_wie_c2", "ng_eq", "if ((job_stufe == 4'd15) || ((job_form == 2'd1) && (job_maske == 3'd0))) begin",
     "if ((job_stufe == 4'd15) || job_form[1] || ((job_form == 2'd1) && (job_maske == 3'd0))) begin"),
)


def b7_mutanten(saetze_fb):
    ordner = os.path.join(B, "bl_mut")
    n = lauf_dateien(ordner, saetze_fb)
    exe, rc, sek = bau(os.path.join(ordner, "obj_dir"), os.path.join(LOG, "bau_bl_mut.log"))
    # seit C3.12 mit überzähligem Blocksymbol je Auftrag der Formen 2/3 (+zusatz=1), damit auch die Symbolzahl nblk
    # (Wächter des FFT-Eingangs) geprüft ist (Mutant fb_zahl_form3_wie_form2)
    rc, summe, sek2 = sim(exe, ordner, n, 1, 8, zusatz=1) if exe else (1, "", 0)
    merke("B7", "Kontrolllauf bl_dicht mit überzähligem Blocksymbol ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Aufträge, %s Werte, %s Fehler, %s überzählige Symbole, err_fft %s" % (
              n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "zusatz")[0], zahl(summe, "err_fft")[0]))
    shutil.rmtree(os.path.join(ordner, "obj_dir"), ignore_errors=True)
    for name, modul, alt, neu in MUTANTEN_FB:
        quelle = os.path.join(RTL, modul + ".v")
        txt = open(quelle).read()
        if txt.count(alt) != 1:
            merke("B7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, modul + ".v")
        open(mq, "w").write(txt.replace(alt, neu))
        exe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {quelle: mq})
        if exe is None:
            merke("B7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(exe, ordner, n, 1, 8, aus=mdir, zusatz=1)
        merke("B7", "Mutant %s (%s) wird erkannt" % (name, modul), summe.startswith("NG_TB_SIM FAIL") or rc2 != 0,
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


# ---------------------------------------------------------------------------------------------------- Stand M2
def m2_vergleich(laeufe, tab):
    """Form 0 gegen den Stand M2: Summenzeilen der Läufe und Zeittabelle Zeichen für Zeichen wie in ergebnis.txt des
    Archivs (jede Summenzeile trägt die Zahl der Takte des Laufs und je Vergleichsart Prüfzahl und Fehler)"""
    try:
        with tarfile.open(STAND_M2) as tf:
            alt = tf.extractfile("ng/tb/eq_demap/ergebnis.txt").read().decode("utf-8").splitlines()
    except (OSError, KeyError) as e:
        merke("M2", "ergebnis.txt des Stands M2 lesbar (%s)" % os.path.relpath(STAND_M2, NG), False, str(e))
        return
    os.makedirs(os.path.join(B, "stand_m2"), exist_ok=True)
    open(os.path.join(B, "stand_m2", "ergebnis.txt"), "w").write("\n".join(alt) + "\n")
    for name, _, _, _ in LAEUFE:
        soll = [z[len("  %s: " % name):] for z in alt if z.startswith("  %s: NG_TB_SIM" % name)]
        merke("M2", "Form 0, Lauf %s: Summenzeile (Takte, Prüfzahlen je Art) = Stand M2" % name,
              len(soll) == 1 and soll[0] == laeufe.get(name), "%s Takte" % zahl(laeufe.get(name, ""), "takte")[0])
    neu = ["  %-66s %6d … %6d  (%d Schlitze)" % (text, a, b, nn) for text, a, b, nn in tab]
    a0 = [i for i, z in enumerate(alt) if z.startswith("Zeiten im Lauf real")]
    soll = alt[a0[0] + 1: a0[0] + 1 + len(neu)] if a0 else []
    merke("M2", "Form 0: Zeittabelle des Laufs real (Takte je Schritt, min … max) = Stand M2", bool(neu) and soll == neu,
          "%d Zeilen" % len(neu))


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
    alt_ = [p for p in pr if p[0].startswith("K")]
    neu_ = [p for p in pr if not p[0].startswith("K") and not p[0].startswith("B")]
    c3_ = [p for p in pr if p[0].startswith("B")]
    zeilen = ["ng/tb/eq_demap – Prüfstand ng_eq (D1, E1), ng_demap_ml (E2, E3), ng_softbuf",
              "Stand %s; Aufruf: %s (Mutanten: make mutanten, Stand %s)" % (z.get("datum", "?"), AUFRUF, z.get("datum_mut", "nicht gelaufen")),
              "Sollwerte: ng/sim/schlitz_fest.py (Satz FEST) über ng/sim/schlitz_vektoren.py und teilmodell(); Bestand aus "
              "fpga/rtl unverändert (hnap_cordic, hnap_divu).",
              "Bestand Form 0 (K1 … K7, Stand M2: 109): %d Prüfpunkte, %d fehlgeschlagen; neu für C1 (F2 … F7 Form 1 "
              "„Steuerbereich“, M2 Vergleich mit dem Stand M2): %d Prüfpunkte, %d fehlgeschlagen"
              % (len(alt_), sum(1 for p in alt_ if not p[2]), len(neu_), sum(1 for p in neu_ if not p[2])),
              "neu für C3 (B2 … B7 Formen 2 „Systemblock“ und 3 „Anfrage“, Arbeitspaket C3.8): %d Prüfpunkte, %d fehlgeschlagen"
              % (len(c3_), sum(1 for p in c3_ if not p[2])), "",
              "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-66s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands; kN = Prüfungen/Fehler/erster Schlitz je Art in der Reihenfolge von ARTEN)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Fälle (Reihenfolge im Lauf)"] + ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Fälle der Form 1 (Reihenfolge in den Läufen f1_real, f1_dicht)"] + ["  " + t for t in z.get("faelle_f1", [])]
    zeilen += ["", "Mischlauf misch_dicht (Form 1 und Form 0 im Wechsel)"] + ["  " + t for t in z.get("faelle_misch", [])]
    zeilen += ["", "Form 1: erreichte Wertebereiche und Abdeckung über alle Fälle"] + ["  " + t for t in z.get("abdeckung_f1", [])]
    zeilen += ["", "Form 1: Zeiten im Lauf f1_real (Takte bei 100 MHz; erstes SE 900 Takte nach der Annahme, weitere im "
               "Abstand 944; min … max über die Steuerbereiche)"]
    for text, a, b, nn in z.get("zeit_f1", []):
        zeilen.append("  %-74s %6d … %6d  (%d Steuerbereiche)" % (text, a, b, nn))
    zeilen += ["", "Fälle der Formen 2 und 3 (Reihenfolge in den Läufen bl_real, bl_dicht; darin die Steuerbereiche der Folgen)"]
    zeilen += ["  " + t for t in z.get("faelle_fb", [])]
    zeilen += ["", "Mischlauf form_misch (Formen 2, 0, 3, 1 im Wechsel)"] + ["  " + t for t in z.get("faelle_misch4", [])]
    zeilen += ["", "Formen 2 und 3: erreichte Wertebereiche und Abdeckung über alle Fälle"] + ["  " + t for t in z.get("abdeckung_fb", [])]
    zeilen += ["", "Formen 2 und 3: Zeiten im Lauf bl_real (Takte bei 100 MHz; erstes Blocksymbol 900 Takte nach der Annahme, "
               "weitere im Abstand 8 704; min … max über die Aufträge; „gezählt“ = aus dem Ablauf von ng_eq.v)"]
    for text, a, b, nn in z.get("zeit_fb", []):
        zeilen.append("  %-82s %6d … %6d  (%d Aufträge)" % (text, a, b, nn))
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
    shutil.rmtree(VEK1, ignore_errors=True)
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
        f3_stumm = f3_vektoren()
        fb_stumm = b3_vektoren(f3_stumm)
        del pruef[:]
        alt_mut = [tuple(x) for x in z.get("pruef_mut", [])]
        # Teile (C3.12, damit jeder Aufruf weit unter 600 s bleibt): --nur-k nur K7, --nur-f1 nur F7, --nur-fb nur B7;
        # die Ergebnisse der anderen Gruppen bleiben aus dem Zwischenstand stehen
        nur_k, nur_f1, nur_fb = "--nur-k" in sys.argv, "--nur-f1" in sys.argv, "--nur-fb" in sys.argv
        if not nur_f1 and not nur_fb:
            k7_mutanten(k3_vektoren_stumm)
        else:                                          # nur die neuen Mutanten: die alten Ergebnisse bleiben stehen
            pruef.extend(x for x in alt_mut if x[0] == "K7")
        if not nur_fb and not nur_k:
            f7_mutanten(f3_stumm)
        else:
            pruef.extend(x for x in alt_mut if x[0] == "F7")
        if not nur_f1 and not nur_k:
            b7_mutanten(fb_stumm)
        else:
            pruef.extend(x for x in alt_mut if x[0] == "B7")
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
    # ------------------------------------------------ Form 1 und Vergleich mit dem Stand M2 (neu für C1)
    f2_tafeln()
    saetze_f1 = f3_vektoren()
    tab_f1, misch = [], []
    if exe:
        erg1, sz1 = f5_laeufe(exe, saetze, saetze_f1)
        m2_vergleich(laeufe, tab)
        laeufe.update({k: v[0] for k, v in erg1.items()})
        tab_f1 = f6_zeit(erg1)
        misch = sz1["misch"]
    # ------------------------------------------------ Formen 2 und 3 (neu für C3.8)
    b2_tafeln()
    saetze_fb = b3_vektoren(saetze_f1)
    tab_fb, misch4 = [], []
    if exe:
        erg2, sz2 = b5_laeufe(exe, saetze, saetze_f1, saetze_fb)
        laeufe.update({k: v[0] for k, v in erg2.items()})
        tab_fb = b6_zeit(erg2)
        misch4 = sz2["misch4"]
    z.update(zeit_fb=tab_fb, abdeckung_fb=abdeckung_fb(saetze_fb),
             faelle_fb=["%3d %-34s %s" % (x["slot"][10], name,
                                          "Form 1 Maske %d Zweig %s" % (x["maske"], "wiener" if x["vorw"] else "dreh")
                                          if x["form"] == 1 else
                                          "Form %d Zweig %s" % (x["form"], "wiener" if x["vorw"] else "dreh"))
                        for name, x, _ in saetze_fb],
             faelle_misch4=["%3d %-34s Form %d" % (x["slot"][9], name, x.get("form") or 0) for name, x, _ in misch4])
    z.update(zeit_f1=tab_f1, abdeckung_f1=abdeckung_f1(saetze_f1),
             faelle_f1=["%3d %-34s Maske %d Zweig %s" % (x["slot"][10], name, x["maske"], "wiener" if x["vorw"] else "dreh")
                        for name, x, _ in saetze_f1],
             faelle_misch=["%3d %-34s %s" % (x["slot"][9], name, "Form 1" if x.get("form") else "Form 0")
                           for name, x, _ in misch])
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
