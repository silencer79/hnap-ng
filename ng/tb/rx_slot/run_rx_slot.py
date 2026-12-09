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
Form 1 „Steuerbereich“ (Stufe C, Arbeitspaket C1.9; ng/fpga/c1_naht.md §4, Rechenvorschrift ng/sim/schlitz_fest.py
Kopf „Form 1“). K1 … K7 oben sind der Bestand (Form 0, Stand M2: 283) und bleiben unverändert; neu sind
  F2  Formtafel: Lagen −2, −1, +1 in schlitz_form.hex 0x11 … 0x13 = schlitz_fest.F1_LAGE; STAU_F1 unter der Reserve
  F3  Vektoren ng/sim/schlitz_vektoren.py --steuer (Startwert 1): empfange_steuer aus Strom und Kontext = alle
      Vektordateien je Fall, Folgen als Kontextkette; Dauerlauf im Rahmenraster (je Unterrahmen SE0 | SE1 | SREF | SE2
      und vier Datenschlitze der Stufe 14, Kontextkette über alle Aufträge wie im UE-Empfang, Naht §6.1); Fehlerfälle
      (verspäteter Auftrag → Fensterfehler; Rückstau an der Grenze STAU_F1)
  F5  Läufe (LAEUFE_F1) im Raster 128 und 390/391: Fenster −2, −1, +1 (Rohfenster, FFT, Exponenten), ng_ref_est,
      ng_wiener, alle Zwischenwerte von ng_eq nach E1, Softwerte an sw_w_*, sw_start/sw_kenn/sw_maske/sw_ende,
      Messwerte mess_*, Kontext kout_*; Fensterfehler und Rückstau geben kein sw_start
  F6  Messungen: Alter des SE0-Fensters beim Laden (Grenze 192, Plan §1.3 Nr. 2), Takte vom Ende des SE2-Fensters bis
      sw_ende, Rückstau an der Grenze STAU_F1, Dauerlauf ohne mess_fehl
  F7  Mutanten auf den Wegen der Form 1 in ng_rx_slot.v (Teil 4)
  M2  Form 0 gegen den Stand M2: Summenzeilen aller acht Läufe und die Zeittabelle Zeichen für Zeichen gleich
      ergebnis.txt aus ng/stand/m2_c0_2026-11-28.tar.gz (kein Wert, kein Takt anders)
Formen 2 „Systemblock“ und 3 „Anfrage“ (Meilenstein C3, Arbeitspaket C3.8; ng/fpga/c3_naht.md §4.2, §4.3, §11;
Rechenvorschrift ng/sim/schlitz_fest.py Kopf „Formen 2 und 3“). K1 … K7, F2 … F7 und M2 bleiben; neu dahinter
  B2  Formtafel: Zahl, Lage n + 1 und Zeile n in schlitz_form.hex 0x20 … 0x29, 0x30 … 0x34 = schlitz_fest.FORMEN;
      fb_n in ng_rx_slot; Rückstaugrenze STAU wie Form 0
  B3  fertiger Satz ng/tb/eq_demap/vek_c3 (schlitz_vektoren.py --block, Startwert 1): empfange_block aus Strom und
      Kontext = alle Vektordateien je Fall bl_NNN; Folgen blfolge_NNN (Steuerbereiche und Systemblöcke) als
      Kontextkette; eigene Fälle: Wechsel (zehn Aufträge der Formen 2, 3, 0, 1 unmittelbar hintereinander in einem
      Strom), Fehlerfälle (verspäteter Auftrag, job_err), Rückstau an der Grenze STAU
  B5  Läufe (LAEUFE_FB) im Raster 128 und 390/391, mit und ohne fremde Auftraggeber: Fenster der N Blocksymbole
      (FFT, Exponenten), ng_ref_est, ng_wiener, alle Zwischenwerte von ng_eq nach E1 (auch x0_sat), Softwerte an
      sw_w_* (720 bzw. 320), sw_start/sw_kenn/sw_ende, mess_*, kout_*; Fensterfehler und Rückstau ohne sw_start
  B6  Messungen: Takte je Auftrag der Formen 2 und 3 (TSL → a, kout, sw_start, sw_ende, Demapper frei) gegen die
      Rechnung im Kopf von ng_rx_slot.v und die Schätzungen der Naht §11 (Y3, Y4, Y6), Fensteralter, Rückstau
  B7  Mutanten auf den Wegen der Formen 2/3 in ng_rx_slot.v (Teil 6)
ÄNDERUNG C3.8 am Bestand: vier Fundstellen der Mutanten F7 folgen dem geänderten RTL (Form an ng_eq, Fensteralter,
Grenze und Ende des Softwertstroms) – die Mutanten selbst bleiben dieselben.
Teile (jeder unter 600 s; Ziele teil1 … teil6 im Makefile, Zwischenstand in build/zustand.json, jeder Teil schreibt
ergebnis.txt neu): --teil1 K1–K6 (Bestand), --teil2 F2–F6 und M2 (braucht den Zustand von Teil 1), --teil3 K7
(Mutanten des Bestands), --teil4 F7 (Mutanten Form 1), --teil5 B2–B6 (Formen 2/3), --teil6 B7 (Mutanten Formen 2/3).
Ohne Angabe laufen alle sechs nacheinander (über 600 s).
ENTSCHEIDUNG C1.9: Läufe der Form 1 mit Störung nur an CORDIC und Teiler (+stoer=2) – im Kern hat der Lader von
ng_rx_slot keinen fremden Auftraggeber, und STAU_F1 ist ohne einen solchen gerechnet (ng_rx_slot.v Kopf).
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT rx_slot PASS checks=<n> failed=0  (bzw. FAIL).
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
        "AB8_FILE": os.path.join(ROM, "schlitz_ab8.hex"), "FORM_FILE": os.path.join(ROM, "schlitz_form.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/rx_slot teil1 (dann teil2 … teil6)"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM = 68
SYM_MIN = SYM * CPS_MIN            # 8 704 Takte: kleinste Symbolzeit
RING_RESERVE = 192                 # fpga/docs/ARCHITEKTUR.md:674-675
STAU = 128                         # Parameter STAU von ng_rx_slot (Vorgabe)
STAU_F1 = 184                      # Parameter STAU_F1 von ng_rx_slot (Rückstaugrenze der Form 1)
JOBS = 4
MAXSLOT = 256
NSL = 32
NS = 13920
B_EQ, B_X = 824, 13056
O_ROH, O_FFT, O_Y0, O_HG, O_HGM, O_HGP, O_HP, O_H, O_GK, O_GS, O_KHG = 40, 168, 296, 384, 428, 472, 516, 604, 692, 736, 780
OE = dict(Y=0, Z=572, ZEL=1144, ZP=1664, TH=1677, REST=1690, PHI=1703, C=1716, ZR=1729, U=1742, D=1755, PU=1768,
          GA=1781, GG=1794, EQ=1807, XY=1828, G=2348, HA=2868, SW=3388, SE=7548)
O_XD, O_EXP, O_SNR = 0, 832, 846
O_F1 = 11708                       # Form 1: Felder F1_E1_FELDER im Block ab B_EQ
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import schlitz_fest as sf         # noqa: E402
import schlitz_vektoren as sv     # noqa: E402
import stufen                     # noqa: E402
from qam import QAM               # noqa: E402
from schlitz import RAND, kanal   # noqa: E402
import steuer as st               # noqa: E402  (Gleitkomma-Sender des Steuerbereichs: strom_c, kanal)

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


# Kontext aus: seit 2026-11-27 sättigt das Modell hg' selbst auf s18 (schlitz_fest.py „Kontext aus", gleiche Stelle wie
# kout_hg in ng_ref_est.v). Die früheren Hilfen w18/sat18/ktx_kopie_s18 (Umlauf der Kontextdatei nachbilden, Sättigung
# im Prüfstand) sind entfallen: Kontextdatei, Kontextkette und Sollwert kout_hg kommen unverändert aus dem Modell.


def p18(a, b):
    return ((int(a) & 0x3FFFF) << 18) | (int(b) & 0x3FFFF)


def p19(a, b):
    return ((int(a) & 0x7FFFF) << 19) | (int(b) & 0x7FFFF)


# ---------------------------------------------------------------------------------------------------- Modell
def rechne(sr, si, n0, nr, ktx, sch, bis="E3"):
    qm = stufen.groessen(nr)[0]
    return sf.empfange(np.asarray(sr, dtype=np.int64)[None], np.asarray(si, dtype=np.int64)[None], n0, qm, ktx,
                       mitteln=sch["mitteln"], sh_max=sch["sh_max"], gerade=sch["gerade"], komplex=sch["komplex"],
                       bis=bis, tau_sprung=sch.get("tau_sprung", 0))


def c4_worte(s, Z, mitteln):
    """C4 (Soll-Worte 35 … 38): PUS, sprung, kout_m, kout_tau nach schlitz_fest.py Kopf „C4“; ohne getrennten Kontext
    rechnet das RTL mit ktx_m = ktx_n (km = n). Ohne Kontext aus (Abbruch vor E1) kout_m = 0, kout_tau = tau8."""
    s[35], s[36] = int(Z["PUS"][0]), int(Z["sprung"][0])
    kz = Z.get("ktx")
    if kz is not None and kz.m is not None:
        s[37], s[38] = int(kz.m[0]), int(kz.tau[0])
    elif kz is not None:
        m_e = 0 if Z["sprung"][0] else int(Z["km"][0])
        s[37] = 0 if Z["verloren"][0] else (min(m_e + 1, sf.KTX_M_MAX) if mitteln else 1)
        s[38] = int(Z["tau8"][0])
    else:
        s[37], s[38] = 0, int(Z["tau8"][0])


def soll_worte(Z, nr, mitteln=1):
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
        # das Modell rechnet hier nur bis R8 (kein „Kontext aus"); hg' = sat_WY(hg) wie dort
        khr, khi = sf.sat(g("hg_r"), sf.FEST.w_y), sf.sat(g("hg_i"), sf.FEST.w_y)
    c4_worte(s, Z, mitteln)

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
    paare(O_KHG, khr, khi)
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
                jobzeit=n0 if jobzeit is None else jobzeit, soll=soll_worte(Z if erw != 1 else None, nr, sch["mitteln"]))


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
    if not (np.array_equal(ka.hgr[0], kz.hgr[0]) and np.array_equal(ka.hgi[0], kz.hgi[0])):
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
    # Eckstellen: Hg = +2^17, hg = Hg (Anfangsschlitz), im Kontext aus hg' = 2^17 − 1 (Modell sättigt; das RTL muss
    # über kout_hg dasselbe liefern - O_KHG im Lauf)
    eck = (Z["hg_r"][0] == (1 << 17), Z["hg_i"][0] == (1 << 17))
    ecke = (int((Z["Hg_r"] == (1 << 17)).sum() + (Z["Hg_i"] == (1 << 17)).sum()), int(eck[0].sum() + eck[1].sum()),
            int((Z["ktx"].hgr[0][eck[0]] == (1 << 17) - 1).sum() + (Z["ktx"].hgi[0][eck[1]] == (1 << 17) - 1).sum()))
    # Z1: derselbe Strom mit dem Kontext aus von Z0 (hg' gesättigt auf s18, wie ihn Modell und Speicher weitergeben)
    neu("zusatz/ton_ecke_mittel", 2, sr, si, n0, Z["ktx"].kopie(), {})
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
    # Z6 … Z9: Grobaufsicht genau an der Schwelle (verloren = |p_g| > GROB_SCHWELLE): ±61 681 gibt verloren 0,
    #     ±61 682 verloren 1; cf ein so gewählt, dass cf' = cf + rshr(cm − cf, 2) genau diese Phase hat (Bauart aus
    #     ng/tb/gp_schlitz/gp_faelle.py). Zähler n = 15 bzw. 3: bei n = 15 und nicht verloren bleibt n' = 15.
    bits, sr, si, n0 = sv.kette(rng, 2, 25.0, 0.0, 0, 300.0, None, 11)
    Z0 = rechne(sr, si, n0, 2, sf.Kontext(1), VORGABE, bis="E1")
    grob = []
    for ziel, n in ((sf.GROB_SCHWELLE, 15), (-sf.GROB_SCHWELLE, 3), (sf.GROB_SCHWELLE + 1, 3), (-sf.GROB_SCHWELLE - 1, 15)):
        k = Z0["ktx"].kopie()
        k.n[0] = n
        Zt = rechne(sr, si, n0, 2, k, VORGABE, bis="E1")
        tr, ti = grob_ziel(ziel)
        k.cfr[0], k.cfi[0] = cf_fuer(tr, int(Zt["cm_r"][0])), cf_fuer(ti, int(Zt["cm_i"][0]))
        Zg = neu("zusatz/grob_%+d_n%d" % (ziel, n), 2, sr, si, n0, k, {})
        grob.append((int(Zg["p_g"][0]), ziel, int(Zg["verloren"][0]), n, int(Zg["ktx"].n[0])))
    return aus, ecke, int(Z4["verloren"][0]), grob


def grob_ziel(ziel):
    """(Tr, Ti) mit vek(Tr, Ti) = ziel genau, |T| ≈ 2^19 (aus ng/tb/gp_schlitz/gp_faelle.py)"""
    th = ziel * 2 * np.pi / (1 << 18)
    r0, i0 = int(round((1 << 19) * np.cos(th))), int(round((1 << 19) * np.sin(th)))
    d = np.arange(-60, 61)
    tr = ((r0 + d)[:, None] + 0 * d[None, :]).ravel()
    ti = (0 * d[:, None] + (i0 + d)[None, :]).ravel()
    ph, _ = sf.v_vek(tr, ti)
    w = np.nonzero(ph == ziel)[0]
    assert len(w), ziel
    return int(tr[w[0]]), int(ti[w[0]])


def cf_fuer(T, cm, shc=2):
    """cf ein mit cf + rshr(cm − cf, shc) = T (n = 3 oder 15 bei sh_max = 2: shc = 2), |cf| < 2^23"""
    for dd in range(-6, 7):
        cf = ((4 * T - cm) // 3) + dd
        if cf + int(sf.rshr(np.int64(cm - cf), shc)) == T and -(1 << 23) <= cf < (1 << 23):
            return cf
    raise AssertionError("kein cf für T = %d" % T)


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
        k = Z["ktx"].kopie() if kette else sf.Kontext(1)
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
            # Modell nur bis R8 (kein „Kontext aus"): hg' = sat_WY(hg) wie dort
            k2.hgr, k2.hgi = sf.sat(Z["hg_r"], sf.FEST.w_y), sf.sat(Z["hg_i"], sf.FEST.w_y)
            k = k2
        else:
            Z = rechne(sr, si, n0, nr, k, sch)
            slots.append(neuer_schlitz("stau/%d" % i, nr, n0, sch, k, Z, 1 if i else 0))
            k = Z["ktx"].kopie()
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


def reset_nach_commit_stroeme(pause):
    """Reset nach dem Commit von Schlitz A (Befund der Gegenprüfung, ng/tb/gp_schlitz/gp_reset.py): A (Stufe 10) ist
    bis w_commit fertig, der Reset kommt beim Abtastwert A.n0 + 1004 (bei 128 Takten je Abtastwert 7 040 Takte nach
    TS13, Commit nach rund 5 300). pause = False: der Leser liest A gerade (Reset mitten im Lesen); pause = True: der
    Leser steht, die Bank von A ist voll (Reset bei voller Bank). Danach, 200 Abtastwerte Pause, Schlitz B (Stufe 13)
    ohne Vorwissen. Erwartet: A bis zum Commit bitgenau, seine Bank nach dem Reset nicht mehr lesbar; B bitgenau."""
    rng = np.random.default_rng([4248, 11])
    _, sa, qa, n0a = sv.kette(rng, 10, 26.0, 0.0, 0, 150.0)
    _, sb, qb, n0b = sv.kette(rng, 13, 30.0, 0.0, 0, -150.0)
    k0 = sf.Kontext(1)
    sr = np.concatenate([sa, np.zeros(200, dtype=np.int64), sb])
    si = np.concatenate([qa, np.zeros(200, dtype=np.int64), qb])
    nb = len(sa) + 200 + n0b
    sch = dict(VORGABE)
    name = "reset_voll" if pause else "reset_lesen"
    st = dict(name=name, sr=sr, si=si, rstidx=n0a + 1004,
              slots=[neuer_schlitz(name + "/A", 10, n0a, sch, k0, rechne(sr, si, n0a, 10, k0, sch), erw=4),
                     neuer_schlitz(name + "/B", 13, nb, sch, k0, rechne(sr, si, nb, 13, k0, sch))])
    if pause:
        st["lesestop"], st["lesestart"] = n0a + 900, n0a + 1100
    return [st]


def c4_wort(k, sch):
    """Wort 20 eines Schlitzes (Kopf von tb_rx_slot.v): {getrennt, tau_sprung, ktx_m, ktx_tau}; ohne getrennten Kontext 0"""
    if getattr(k, "m", None) is None:
        return 0
    return (1 << 17) | (int(sch.get("tau_sprung", 0)) << 13) | (int(k.m[0]) << 9) | (int(k.tau[0]) & 0x1FF)


def c4_stroeme():
    """C4-Zusatzsatz ng/sim/schlitz_vektoren.py --c4 (vek_c4): getrennter Kontext m/tau, Zeitlagewächter, PUS; je
    Fall ein Stromstück. Dazu im Lauf c4_128 (+c4=1) acht Empfängerfälle des Standardsatzes (Ruhewerte ktx_m = ktx_n)
    und der verspätete Auftrag (Fensterfehler: kout_m = 0)."""
    c4 = os.path.join(VEK, "c4")
    zeilen = sv.vek_c4(c4, 1)
    aus, abw = [], []
    for f in sorted(x for x in os.listdir(c4) if x.startswith("c4_")):
        d = os.path.join(c4, f)
        info = sv.lies(os.path.join(d, "info.hex"), 64)
        sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
        ke = sv.ktx_lies(d, "ktx_ein")
        sch = dict(mitteln=info[6], sh_max=info[7], gerade=info[8], komplex=info[9], tau_sprung=sv.c4_schalter(d))
        Z = rechne(sr, si, info[3], info[0], ke, sch)
        abw += ["c4/%s: %s" % (f, x) for x in vergleiche_dateien(d, Z, info[1])]
        ka = sv.ktx_lies(d, "ktx_aus")
        if (int(ka.m[0]), int(ka.tau[0])) != (int(Z["ktx"].m[0]), int(Z["ktx"].tau[0])):
            abw.append("c4/%s: ktx_aus_c4" % f)
        aus.append(dict(name="c4/" + f, sr=sr, si=si, slots=[neuer_schlitz("c4/" + f, info[0], info[3], sch, ke, Z)]))
    return aus, zeilen, abw


def nref_schlitz(name, sr, si, n0, erw=0, jobzeit=None):
    """C4.7: Auftrag „nur Referenz“ (Sondierung, c4_naht.md §4.2): Form 0, Stufe 0, mitteln 0, Kontext „ohne“ (n = 0,
    dtheta = 0). Sollwerte: schlitz_fest.empfange bis R8 (Referenzteil) und Kontext aus wie dort mit a = 0
    (n' = verloren ? 0 : 1, dtheta' = verloren ? 0 : dtheta); kein Entzerrer, keine Softwerte (mess_a = 0)."""
    sch = dict(mitteln=0, sh_max=2, gerade=1, komplex=1)
    k = sf.Kontext(1)
    Z = rechne(sr, si, n0, 0, k, sch, bis="R8")
    verl = Z["verloren"].astype(bool)
    k2 = sf.Kontext(1)
    k2.n = np.where(verl, 0, np.minimum(k.n + 1, sf.KTX_N_MAX)).astype(np.int64)
    k2.dtheta = np.where(verl, 0, Z["dtheta"]).astype(np.int64)
    k2.e, k2.nn, k2.cfr, k2.cfi = Z["e"][:, 0].copy(), Z["nn"].copy(), Z["cf_r"].copy(), Z["cf_i"].copy()
    k2.hgr, k2.hgi = sf.sat(Z["hg_r"], sf.FEST.w_y), sf.sat(Z["hg_i"], sf.FEST.w_y)
    Z["ktx"] = k2
    x = neuer_schlitz(name, 0, n0, sch, k, Z if erw != 1 else None, 0, erw=erw, jobzeit=jobzeit)
    x["nref"] = 1
    return x, Z


def nref_stroeme(s_std):
    """C4.7 Satz „nref“: sechs Aufträge „nur Referenz“ auf den Strömen des Standardsatzes (Referenzsymbol mit Signal),
    einer auf reinem Rauschen (das sondierende UE sendet nicht), einer verspätet (Fensterfehler), dazwischen drei
    gewöhnliche Datenschlitze des Standardsatzes (Form 0 unverändert neben „nur Referenz“)."""
    rx = [x for x in s_std if x["name"].startswith("std/rx_")]
    aus, zeilen = [], []
    for i, st_ in enumerate(rx[:6]):
        n0 = st_["slots"][0]["n0"]
        x, Z = nref_schlitz("nref/%s" % st_["name"], st_["sr"], st_["si"], n0)
        aus.append(dict(name=x["name"], sr=st_["sr"], si=st_["si"], slots=[x]))
        zeilen.append("%s: tau8 %d dtheta %d PG %d PU %d verloren %d" % (x["name"], Z["tau8"][0], Z["dtheta"][0],
                                                                       Z["PG"][0], Z["PU"][0], Z["verloren"][0]))
        if i % 2 == 1:
            aus.append(rx[6 + i // 2])
    rng = np.random.default_rng([4245, 9])
    n = 1100
    sr = np.round(rng.normal(0, 40, n)).astype(np.int64)
    si = np.round(rng.normal(0, 40, n)).astype(np.int64)
    x, Z = nref_schlitz("nref/rauschen", sr, si, 100)
    aus.append(dict(name=x["name"], sr=sr, si=si, slots=[x]))
    zeilen.append("nref/rauschen: tau8 %d PG %d PU %d verloren %d" % (Z["tau8"][0], Z["PG"][0], Z["PU"][0], Z["verloren"][0]))
    st_ = rx[0]
    n0 = st_["slots"][0]["n0"]
    x, _ = nref_schlitz("nref/spaet", st_["sr"], st_["si"], n0, erw=1, jobzeit=n0 + 65 + 215)
    aus.append(dict(name=x["name"], sr=st_["sr"], si=st_["si"], slots=[x]))
    aus.append(rx[9])
    return aus, zeilen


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
                 int(k.cfi[0]) & 0xFFFFFF, x["kette"], x["erw"], off + x["jobzeit"], len(liste),
                 x.get("form", 0), x.get("maske", 0), c4_wort(k, sch), x.get("nref", 0)] + [0] * (NSL - 22)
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
    s_zus, ecke, verl, grob = zusatz_stroeme()
    merke("K3", "Zusatzfälle: Eckwert Hg = hg = +2^17 (Kontext hg' = 2^17 − 1) und Grobaufsicht „verloren“ kommen vor",
          ecke[0] > 0 and ecke[0] == ecke[1] == ecke[2] and verl == 1,
          "%d Fälle, Hg = +2^17 an %d Stellen, hg = +2^17 an %d, im Kontext hg' = 2^17 − 1 an %d, verloren %d"
          % (len(s_zus), ecke[0], ecke[1], ecke[2], verl))
    soll_g = [(61681, 61681, 0, 15, 15), (-61681, -61681, 0, 3, 4), (61682, 61682, 1, 3, 0), (-61682, -61682, 1, 15, 0)]
    merke("K3", "Zusatzfälle: Grobaufsicht genau an der Schwelle, Zähler n = 15 bleibt 15", grob == soll_g,
          "; ".join("p_g %d: verloren %d, n %d → %d" % (g[0], g[2], g[3], g[4]) for g in grob))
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
    s_rl, s_rv = reset_nach_commit_stroeme(False), reset_nach_commit_stroeme(True)
    merke("K3", "Reset nach dem Commit (beim Lesen, bei voller Bank), danach ein Schlitz", all(len(s[0]["slots"]) == 2 for s in (s_rl, s_rv)),
          "Reset beim Abtastwert A.n0 + 1004, Leserpause A.n0 + 900 … 1100 im Satz reset_voll")
    s_c4, zc4, abw4 = c4_stroeme()
    merke("K3", "C4-Zusatzsatz vek_c4 (Wächter löst aus/nicht aus, beide Vorzeichen; m = 15; Kontext aus ohne Mittelung; "
          "verloren): Modell = Vektordateien", len(s_c4) == 10 and not abw4 and sum(" sprung 1 " in z for z in zc4) == 3
          and sum(" verloren 1 " in z for z in zc4) == 1 and any("m' 15" in z for z in zc4),
          "%d Fälle; Abweichungen: %s" % (len(s_c4), "; ".join(abw4[:5]) or "keine"))
    return s_std, s_zus, s_nb, s_fe, s_rs, s_rl, s_rv, s_c4


# ---------------------------------------------------------------------------------------------------- K4, K5
T0_UMLAUF = (1 << 32) - 30000      # Abtastnummer des ersten Stromwerts: der 32-bit-Umlauf liegt mitten im Lauf
# Name, Satz, Takte je Abtastwert (0 = 390/391), Störung, Startwert, t0
LAEUFE = [("haupt_128", "haupt", 128, 0, 1, T0_UMLAUF),
          ("haupt_390", "haupt", 0, 0, 2, 12345),
          ("haupt_128_stoer", "haupt", 128, 1, 3, 777),
          ("haupt_390_stoer", "haupt", 0, 1, 4, T0_UMLAUF),
          ("fehler_128", "fehler", 128, 0, 5, 99),
          ("reset_128", "reset", 128, 0, 6, 55),
          ("reset_lesen_128", "reset_lesen", 128, 0, 7, 55),
          ("reset_voll_128", "reset_voll", 128, 0, 8, 55)]


def bau(mdir, log, quellen=None):
    q = quellen or {}
    os.makedirs(os.path.dirname(mdir), exist_ok=True)
    dateien = [TB] + [q.get(f, f) for f in NEU] + BESTAND
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_rx_slot", "-o", "tb"]
                        + ['-G%s="%s"' % (k, v) for k, v in ROMS.items()] + dateien, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, satz, aus, cps, stoer, seed, t0, c4=0):
    os.makedirs(aus, exist_ok=True)
    p = lambda x: os.path.join(satz["ordner"], x)
    args = ["+slots=" + p("slots.hex"), "+strom=" + p("strom.hex"), "+kin=" + p("kin.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + os.path.join(aus, "sim.rpt"), "+sum=" + os.path.join(aus, "sim.sum"),
            "+nslot=%d" % len(satz["liste"]), "+nstrom=%d" % satz["nstrom"], "+cps=%d" % cps, "+stoer=%d" % stoer,
            "+seed=%d" % seed, "+t0=%X" % t0, "+lesestop=%d" % satz["pause"][0], "+lesestart=%d" % satz["pause"][1],
            "+rstidx=%d" % satz["rstidx"]] + (["+c4=1"] if c4 else [])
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
            if not immer and satz not in ("fehler", "reset", "reset_lesen", "reset_voll"):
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
        if satz in ("reset_lesen", "reset_voll"):
            rv_, rl_ = zahl(summe, "rst_voll")[0], zahl(summe, "rst_lesen")[0]
            merke("K5", "%s: Reset in der gewollten Phase (%s), A bis zum Commit bitgenau, Bank verworfen, B bitgenau" % (
                name, "Leser steht, Bank voll" if satz == "reset_voll" else "Leser liest A"),
                zahl(summe, "rst_war")[0] == 1 and (rv_, rl_) == ((1, 0) if satz == "reset_voll" else (rv_, 1))
                and zahl(summe, "slots")[:2] == (2, 2) and zahl(summe, "fehl_erw")[0] == 1,
                "rst_voll %s, rst_lesen %s, %s von %s Schlitzen mit Kontext aus" % (rv_, rl_, zahl(summe, "slots")[0],
                                                                                 zahl(summe, "slots")[1]))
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


def k5_c4(exe, satz):
    """C4.7: Lauf c4_128 mit +c4=1 (eigener Lauf, damit die Summenzeilen der Läufe des Bestands gleich bleiben)"""
    rc, summe, sek = sim(exe, satz, os.path.join(B, "c4_128"), 128, 0, 9, T0_UMLAUF, c4=1)
    n = len(satz["liste"])
    merke("K5", "Lauf c4_128 (C4-Zusatzsatz, 8 Standardfälle, verspäteter Auftrag): Summenzeile PASS",
          rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%.0f s, %d Schlitze, %s Werte verglichen, %s Fehler" % (sek, n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0]))
    c, f, s = zahl(summe, "k29")
    merke("K5", "c4_128: mess_pus, mess_sprung, kout_m, kout_tau; bei Fensterfehler kout_m = 0",
          c is not None and c > 0 and f == 0, "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
    for k, (text, immer) in enumerate(ARTEN):
        c, f, s = zahl(summe, "k%d" % k)
        if immer:
            merke("K5", "c4_128: %s" % text, c is not None and c > 0 and f == 0, "%s Prüfungen, %s Fehler" % (c, f))


def k5_nref(exe, satz):
    """C4.7: Läufe nref_128 und nref_390_stoer (+c4=1) mit Aufträgen „nur Referenz“ (Art k30)"""
    erg = {}
    for name, cps, stoer, seed in (("nref_128", 128, 0, 11), ("nref_390_stoer", 0, 1, 12)):
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, satz, aus, cps, stoer, seed, T0_UMLAUF, c4=1)
        n = len(satz["liste"])
        nn = sum(1 for x in satz["liste"] if x.get("nref"))
        merke("K5", "Lauf %s (%d Aufträge „nur Referenz“, %d Datenschlitze): Summenzeile PASS" % (name, nn, n - nn),
              rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %s Werte verglichen, %s Fehler" % (sek, zahl(summe, "werte")[0], zahl(summe, "fehler")[0]))
        c, f, s_ = zahl(summe, "k30")
        merke("K5", "%s: nur Referenz – kein ng_wiener, a = 0 mit hg_valid, kein ng_eq, keine Softwerte, kout 8 Takte "
              "nach hg_valid, ohne Störung ≤ 1 800 Takte nach dem Fenster" % name,
              c is not None and c > 0 and f == 0, "%s Prüfungen, %s Fehler" % (c, f))
        for k in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 25, 26, 29):
            c, f, s_ = zahl(summe, "k%d" % k)
            text = ARTEN[k][0] if k < len(ARTEN) else "C4: mess_pus, mess_sprung, kout_m, kout_tau"
            merke("K5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0, "%s Prüfungen, %s Fehler" % (c, f))
        zeiten = []
        try:
            for z_ in open(os.path.join(aus, "sim.rpt")):
                if z_.startswith("R "):
                    zeiten.append([int(v) for v in z_.split()[1:]])
        except OSError:
            pass
        ok = [t for t in zeiten if t[1] == 0]
        if ok:
            merke("K6", "%s: Takte „nur Referenz“ (Fenster vollständig → hg_valid → Kontext aus/Messwerte)" % name,
                  all(t[6] == 8 and (stoer or t[5] <= 1800) for t in ok),
                  "hg_valid %d … %d, kout %d … %d Takte nach dem Fenster (Naht §4.2: rund 1 790); kout − hg = %s"
                  % (min(t[4] for t in ok), max(t[4] for t in ok), min(t[5] for t in ok), max(t[5] for t in ok),
                     sorted(set(t[6] for t in ok))))
        erg[name] = summe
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
    # Name, Satz, alt, neu[, Modul] (ohne Modul: ng_rx_slot)
    ("fenster_ein_wert_zu_frueh", "kurz", "wend_r      <= job_n0 + 32'd66;", "wend_r      <= job_n0 + 32'd65;"),
    ("symbolabstand_67", "kurz", "wlast_r <= wlast_r + 32'd68;", "wlast_r <= wlast_r + 32'd67;"),
    ("phasenbezug_fensterende", "kurz", ".job_nref(ls_x_r ? x_ld_nref : n0_r),", ".job_nref(ls_x_r ? x_ld_nref : wlast_r),"),
    ("frequenzwort_nicht_uebernommen", "kurz", "dth_r    <= r_dtheta;", "dth_r    <= dth_r;"),
    ("rohwerte_ohne_besitz", "kurz", "wire r_raw_valid = lo_raw_valid && own_i;", "wire r_raw_valid = lo_raw_valid;"),
    ("cordic_kennung_vertauscht", "kurz", ".in_tag(cs_x_r ? x_cq_tag : (cs_r_r ? T_REF : T_EQ)),", ".in_tag(cs_x_r ? x_cq_tag : (cs_r_r ? T_EQ : T_REF)),"),
    ("cordic_vorrang_ohne_fremd", "kurz", "cs_r_r <= !x_cq_valid && r_cq_valid;", "cs_r_r <= r_cq_valid;"),
    ("lader_ohne_vorrang_fremd", "kurz", "ls_i_r <= !x_ld_valid && i_ld_valid;", "ls_i_r <= i_ld_valid;"),
    ("eq_auftrag_vor_wiener", "kurz", "if (w_done) begin", "if (r_hg_valid) begin"),
    ("exponent_an_eq_fehlt", "kurz", "wire e_exp_valid = i_ld_done && (st == S_SYD);", "wire e_exp_valid = 1'b0;"),
    ("mantisse_17_bit", "kurz", "wire        sn_gross = |(sn_s_r[39:16] | sn_n_r[39:16]);", "wire        sn_gross = |(sn_s_r[39:17] | sn_n_r[39:17]);"),
    ("kontext_nach_fehler_nicht_zurueck", "fehler", "assign kout_n      = fehl ? 4'd0 : r_kout_n;", "assign kout_n      = r_kout_n;"),
    ("softwerte_trotz_fensterfehler", "fehler", ".w_commit(w_commit && !dm_drop_r),", ".w_commit(w_commit),"),
    ("rueckstau_ohne_abbruch", "fehler", "end else if (spaet && eq_pend_r) begin", "end else if (1'b0) begin"),
    ("rueckstau_ohne_anstehenden_auftrag", "fehler", "end else if (spaet && eq_pend_r) begin", "end else if (spaet) begin"),
    ("lader_besitz_ohne_reset", "reset", "if (rst) begin\n            own_v_r   <= 1'b0;", "if (1'b0) begin\n            own_v_r   <= 1'b0;"),
    # Befunde der Gegenprüfung (ng/tb/gp_schlitz: F1, F2, F3) und die Sättigung des Kontexts hg' in den Teilmodulen
    ("F1_grob_groessergleich", "kurz", "verloren <= !anf && (pg_abs > GROB_SCHWELLE);",
     "verloren <= !anf && (pg_abs >= GROB_SCHWELLE);", "ng_ref_est"),
    ("F2_softbuf_voll_ohne_reset_lesen", "reset_lesen", "            voll     <= 2'b00;\n", "", "ng_softbuf"),
    ("F2_softbuf_voll_ohne_reset_voll", "reset_voll", "            voll     <= 2'b00;\n", "", "ng_softbuf"),
    ("F3_n_laeuft_um", "kurz", "((kn == 4'd15) ? 4'd15 : (kn + 4'd1))", "(kn + 4'd1)", "ng_ref_est"),
    ("kontext_hg_umlaufend", "kurz", "hgv_re ? 18'sd131071 : hgv_r[17:0]", "hgv_r[17:0]", "ng_ref_est"),
)


def kurz_stroeme(s_std, s_zus, s_nb):
    namen = ("std/rx_002", "std/rx_011", "std/rx_019", "std/rx_024", "std/folge_000/s00", "std/folge_000/s01",
             "std/folge_000/s02", "std/folge_004/s05", "std/folge_004/s06", "std/folge_004/s07")
    aus = [s for s in s_std if s["name"] in namen] + s_zus[:3] + [s for s in s_zus if "grob_" in s["name"]] + s_nb[:2]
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
    ctl = {"kurz": (128, 1, 11, 4242), "fehler": (128, 0, 5, 99), "reset": (128, 0, 6, 55), "reset_lesen": (128, 0, 7, 55),
           "reset_voll": (128, 0, 8, 55)}
    rc, summe, sek = sim(exe, saetze["kurz"], os.path.join(B, "kurz_mut"), *ctl["kurz"]) if exe else (1, "", 0)
    merke("K7", "Kontrolllauf kurz (mit fremden Auftraggebern) ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Schlitze, %s Werte, %s Fehler, %.0f s" % (len(saetze["kurz"]["liste"]), zahl(summe, "werte")[0], zahl(summe, "fehler")[0], sek))
    for mu in MUTANTEN:
        name, satz, alt, neu = mu[:4]
        quelle = os.path.join(RTL, mu[4] + ".v") if len(mu) > 4 else HUELLE
        txt = open(quelle).read()
        if txt.count(alt) != 1:
            merke("K7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, os.path.basename(quelle))
        open(mq, "w").write(txt.replace(alt, neu))
        mexe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {quelle: mq})
        if mexe is None:
            merke("K7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(mexe, saetze[satz], mdir, *ctl[satz])
        merke("K7", "Mutant %s%s wird erkannt (Lauf %s)" % (name, "" if len(mu) < 5 else " (%s)" % mu[4], satz), summe.startswith("NG_TB_SIM FAIL") or (rc2 != 0 and not summe),
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)



# ---------------------------------------------------------------------------------------------------- Form 1
F1_SCH = dict(mitteln=0, sh_max=2, gerade=0, komplex=0)           # Schalter des UE-Kontexts (Naht §6.1)
F1_EQ_PLATZ = {"mu": 0, "s_m": 1, "SHL": 2, "a": 7, "PD": 9, "nd": 10, "S0_r": 13, "S0_i": 14, "S1_r": 15, "S1_i": 16}
F1_PAAR = (("roh.hex", "roh_r", "roh_i", 16), ("y0.hex", "Y0r", "Y0i", 18), ("hg.hex", "Hg_r", "Hg_i", 18),
           ("hgm.hex", "hg_r", "hg_i", 18), ("hgp.hex", "Hgp_r", "Hgp_i", 18), ("hp.hex", "Hp_r", "Hp_i", 18),
           ("h.hex", "H_r", "H_i", 18), ("y.hex", "Yr", "Yi", 18), ("z.hex", "z_r", "z_i", 18),
           ("zelle.hex", "zelle_r", "zelle_i", 18), ("zp.hex", "zp_r", "zp_i", 19), ("c.hex", "c_r", "c_i", 18),
           ("zr.hex", "zr_r", "zr_i", 18), ("u.hex", "u_r", "u_i", 18), ("d.hex", "d_r", "d_i", 18),
           ("xy.hex", "x", "y", 18))


def rechne_f1(sr, si, n0, ktx, maske, bis="E3"):
    return sf.empfange_steuer(np.asarray(sr, dtype=np.int64)[None], np.asarray(si, dtype=np.int64)[None], n0, ktx, maske,
                              mitteln=0, sh_max=2, bis=bis)


def soll_worte_f1(Z):
    """Soll-Datensatz eines Steuerbereichs (NS Worte) aus sf.empfange_steuer (bis „E3“; bis „R8“ für einen im Rückstau
    abgebrochenen: nur Referenzteil). Z = None: alles 0 (nichts geprüft). Aufbau: Kopf von tb_rx_slot.v „Form 1“."""
    s = [0] * NS
    if Z is None:
        return s
    g = lambda f: Z[f][0]
    # ------------------------------------------------ Referenzteil (aus dem Fenster der SREF, wie Form 0)
    for i, f in enumerate(SKALARE):
        s[i] = int(g(f))
    s[26], s[27], s[28] = int(Z["e"][0, 0]), int(g("nh")), int(g("SZ"))
    if "ktx" in Z:
        kz = Z["ktx"]
        s[29:35] = [int(kz.n[0]), int(kz.dtheta[0]), int(kz.e[0]), int(kz.nn[0]), int(kz.cfr[0]), int(kz.cfi[0])]
        khr, khi = kz.hgr[0], kz.hgi[0]
    else:
        s[29:35] = [0, 0, int(Z["e"][0, 0]), int(g("nn")), int(g("cf_r")), int(g("cf_i"))]
        khr, khi = sf.sat(g("hg_r"), sf.FEST.w_y), sf.sat(g("hg_i"), sf.FEST.w_y)
    c4_worte(s, Z, 0)                                 # Formen 1 … 3: mitteln = 0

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
    paare(O_KHG, khr, khi)
    ph, nn = int(g("PH")), int(g("nn"))
    sh = max(0, (ph | nn).bit_length() - 16)
    s[B_X + O_SNR: B_X + O_SNR + 3] = [ph >> sh, nn >> sh, sh]
    s[B_X + O_EXP] = int(Z["e"][0, 0])
    if "soft" not in Z:
        return s
    # ------------------------------------------------ FFT-Ausgang und Blockexponenten der SE (Platz 1 + s)
    for se in range(3):
        for f in range(64):
            s[B_X + O_XD + 64 * se + f] = ((int(Z["Xr"][0, se, f]) & 0xFFFFFF) << 24) | (int(Z["Xi"][0, se, f]) & 0xFFFFFF)
        s[B_X + O_EXP + 1 + se] = int(Z["e"][0, 1 + se])
    # ------------------------------------------------ Entzerrer und Demapper (Aufbau wie ng/tb/eq_demap, Form 1)
    o = lambda n: B_EQ + OE[n]
    for se in range(3):
        for i in range(44):
            s[o("Y") + 44 * se + i] = p18(g("Yr")[se, i], g("Yi")[se, i])
            s[o("Z") + 44 * se + i] = p18(g("z_r")[se, i], g("z_i")[se, i])
        s[o("ZP") + se] = p19(g("zp_r")[se], g("zp_i")[se])
        s[o("PHI") + se] = int(g("phi")[se])
        s[o("C") + se] = p18(g("c_r")[se], g("c_i")[se])
        s[o("ZR") + se] = p18(g("zr_r")[se], g("zr_i")[se])
        s[o("U") + se] = p18(g("u_r")[se], g("u_i")[se])
        s[o("D") + se] = p18(g("d_r")[se], g("d_i")[se])
        s[o("GA") + se] = int(g("gamma")[se])
        s[o("GG") + se] = int(g("Gamma")[se])
    for j in range(sf.F1_ZELLEN):
        s[o("ZEL") + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        s[o("XY") + j] = p18(g("x")[j], g("y")[j])
        s[o("G") + j] = int(g("G")[j])
        s[o("HA") + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for f, n in F1_EQ_PLATZ.items():
        s[o("EQ") + n] = int(Z[f][0])
    for n, f in enumerate(sf.F1_E1_FELDER):
        s[B_EQ + O_F1 + n] = int(Z[f][0])
    soft = g("soft")                                   # (240,) Reihenfolge e = 2j + i
    n = 0
    for j in range(sf.F1_ZELLEN):
        for i in range(2):
            s[o("SW") + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
            n += 1
    return s


def neuer_schlitz_f1(name, n0, maske, ktx, Z, kette=0, erw=0, jobzeit=None):
    """Ein Steuerbereich im Lauf (n0 = erster Wert der Schutzzeit der SREF im Stromstück)"""
    return dict(name=name, nr=0, qm=2, E=1040, n0=n0, sch=dict(F1_SCH), ktx=ktx, Z=Z, kette=kette, erw=erw,
                jobzeit=n0 if jobzeit is None else jobzeit, form=1, maske=int(maske),
                soll=soll_worte_f1(Z if erw != 1 else None))


def vergleiche_dateien_f1(d, Z):
    """Alle Vektordateien eines Falls sb_NNN bzw. sbfolge_NNN/sSS (ohne die sw_*-Dateien von ng_sw_rx) gegen das Modell"""
    p = lambda n: os.path.join(d, n)
    g = lambda f: Z[f][0]
    abw = []
    for datei, fr, fi, w in F1_PAAR:
        r, i = sv.lies_paar(p(datei), w)
        if not (np.array_equal(r, np.asarray(g(fr)).ravel()) and np.array_equal(i, np.asarray(g(fi)).ravel())):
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
    if sv.lies(p("eq1.hex"), 64) != [int(Z[f][0]) for f in sf.F1_E1_FELDER]:
        abw.append("eq1.hex")
    if sv.lies(p("se.hex"), 64) != [v for s in range(3) for v in (int(g("phi")[s]), int(g("gamma")[s]), int(g("Gamma")[s]), 0)]:
        abw.append("se.hex")
    if sv.lies(p("g.hex")) != [int(v) for v in g("G")]:
        abw.append("g.hex")
    if sv.lies(p("hart.hex")) != [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]:
        abw.append("hart.hex")
    soft = g("soft")
    if sv.lies(p("soft_e.hex"), 6) != [int(v) for v in soft]:
        abw.append("soft_e.hex")
    if sv.lies(p("soft_schreib.hex")) != [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                         for j in range(sf.F1_ZELLEN) for i in range(2)]:
        abw.append("soft_schreib.hex")
    ka = sv.ktx_lies(d, "ktx_aus")
    kz = Z["ktx"]
    for f in ("n", "dtheta", "e", "nn", "cfr", "cfi"):
        if int(getattr(ka, f)[0]) != int(getattr(kz, f)[0]):
            abw.append("ktx_aus." + f)
    if not (np.array_equal(ka.hgr[0], kz.hgr[0]) and np.array_equal(ka.hgi[0], kz.hgi[0])):
        abw.append("ktx_aus_hg")
    return abw


def f1_std_stroeme(vek1):
    """Steuersatz: je Fall sb_NNN ein Stromstück mit einem Steuerbereich; die Folgen sbfolge_NNN als Kette über den
    Kontext des Prüflings (erst „dreh“, dann „wiener“)"""
    ordner = sorted(os.path.join(vek1, d) for d in os.listdir(vek1) if d.startswith("sb_"))
    for f in sorted(d for d in os.listdir(vek1) if d.startswith("sbfolge_")):
        fo = os.path.join(vek1, f)
        ordner += [os.path.join(fo, s) for s in sorted(os.listdir(fo)) if s.startswith("s")]
    stroeme, abw_alle, n_kette, kette_ok = [], [], 0, True
    vor = None
    for d in ordner:
        name = "sb/" + os.path.relpath(d, vek1)
        info = sv.lies(os.path.join(d, "info_sb.hex"), 64)
        sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
        ke = sv.ktx_lies(d, "ktx_ein")
        Z = rechne_f1(sr, si, info[3], ke, info[1])
        abw_alle += ["%s: %s" % (name, x) for x in vergleiche_dateien_f1(d, Z)]
        if int(Z["vorw"][0]) != info[2] or (info[6], info[7]) != (0, 2):
            abw_alle.append("%s: info_sb" % name)
        kette = 0
        teile = name.split("/")
        if len(teile) == 3 and vor is not None and vor[0] == teile[1]:
            n_kette += 1
            ka = vor[1]
            kette_ok &= all(int(getattr(ka, f)[0]) == int(getattr(ke, f)[0]) for f in ("n", "dtheta", "e", "nn", "cfr", "cfi")) \
                and np.array_equal(ka.hgr, ke.hgr) and np.array_equal(ka.hgi, ke.hgi)
            kette = 1
        vor = (teile[1], sv.ktx_lies(d, "ktx_aus")) if len(teile) == 3 else None
        stroeme.append(dict(name=name, sr=sr, si=si, slots=[neuer_schlitz_f1(name, info[3], info[1], ke, Z, kette)]))
    return stroeme, abw_alle, (n_kette, kette_ok)


DAUER_MASKEN = (7, 3, 7, 7, 3, 4, 7, 3, 7, 7)       # K0, KU, KT gemischt; der erste Steuerbereich läuft im Zweig „dreh“
DAUER_SENDUNG = ("al3", "al2+al1", "3al1", "leer")
D0_AUFTRAG = 75                    # Abtastwerte nach dem Schlitzbeginn von D0, zu denen sein Auftrag kommt


def dauer_strom(nsf=10, esn0=30.0, cfo=80.0, pegel=-3.0):
    """Dauerlauf im Rahmenraster (ng/fpga/einbau_plan_c.md §1.1): je Unterrahmen (64 Symbole = 4 352 Abtastwerte) der
    Steuerbereich SE0 | SE1 | SREF | SE2 in DL 0–3 und vier Datenschlitze der Stufe 14 mit der Referenz in DL 4, 19, 34,
    49; DL 18, 33, 48 tragen ein fremdes Datensymbol, DL 63 ist leer. Gleitkomma-Sender wie steuer.strom_c, ein
    gemeinsamer Kanal. Der Kontext läuft über alle Aufträge wie im UE-Empfang (Naht §6.1: eine Verbindung, mitteln = 0):
    Kontext aus des einen = Kontext ein des nächsten, Steuerbereich und Datenschlitze gemeinsam. Der Auftrag für D0
    kommt erst D0_AUFTRAG = 75 Abtastwerte nach seinem Schlitzbeginn (ng_rx_ctl hält ihn bis sw_fertig, Naht §4; Plan
    §1.3 Nr. 1: 9 279 Takte nach dem Ende von DL 3 = 72,5 Abtastwerte im Raster 128)."""
    rng = np.random.default_rng([4250, 13])
    kd = sf.kode(14)
    X = np.zeros((1, 64 * nsf + 2, st.NFFT), dtype=np.complex128)
    plan = []
    bits_f = {}
    for u in range(nsf):
        b = 1 + 64 * u
        z, bel, _ = sv._sb_zellen(rng, DAUER_SENDUNG[u % len(DAUER_SENDUNG)], (0x2A5C, 0x713E, 0xFFFF))
        for s, d in enumerate(st.LAGE_C):
            X[:, b + 2 + d] = st.datensymbol(np.where(bel[s], z[None, 40 * s:40 * (s + 1)], 0), st.ZEILE_C[s])
        X[:, b + 2, st.BIN[st.GERADE_I]] = st.REF
        plan.append(("sb", u, b + 2, DAUER_MASKEN[u % len(DAUER_MASKEN)]))
        for k in range(4):
            r0 = b + 4 + 15 * k
            bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
            f = kd.sende_f(kd.kodiere(bits[None, :]), 0)
            zel = QAM(kd.qm).moduliere(f)
            X[:, r0, st.BIN[st.GERADE_I]] = st.REF
            for m in range(13):
                X[:, r0 + 1 + m] = st.datensymbol(zel[:, 40 * m:40 * (m + 1)], m)
            plan.append(("D", u, r0, k))
            bits_f[(u, k)] = np.asarray(f[0], dtype=np.int64)
        for sym in (18, 33, 48):
            X[:, b + sym] = st.datensymbol(st.qpsk(rng.integers(0, 2, (1, 80))), 0)
    x = st._symbol_zeit(X)
    x = np.concatenate([np.zeros((1, st.RAND)), x, np.zeros((1, st.RAND))], axis=1)
    r, _ = st.kanal(x, rng, esn0, cfo_hz=cfo)
    sr, si = sf.strom_aus_gleit(r, pegel_db=pegel)
    sr, si = sr[0], si[0]
    sch = dict(mitteln=0, sh_max=2, gerade=1, komplex=1)
    k = sf.Kontext(1)
    slots, gleich = [], []
    for art, u, sym, w in plan:
        n0 = st.RAND + st.SYM * sym
        if art == "sb":
            Z = rechne_f1(sr, si, n0, k, w)
            slots.append(neuer_schlitz_f1("dauer/%d/sb" % u, n0, w, k, Z, 1 if slots else 0))
        else:
            Z = rechne(sr, si, n0, 14, k, sch)
            slots.append(neuer_schlitz("dauer/%d/D%d" % (u, w), 14, n0, sch, k, Z, 1,
                                       jobzeit=n0 + D0_AUFTRAG if w == 0 else None))
            # Gegenprobe des Stroms: Vorzeichen der Softwerte gegen die gesendeten Bits (Softwert von Bit i der Zelle j
            # an i·520 + j, gesendet als Bit j·Qm + i)
            soft = Z["soft"][0].reshape(kd.qm, 520)
            gleich.append(float(((soft < 0) == (bits_f[(u, w)].reshape(520, kd.qm).T == 1)).mean()))
        k = Z["ktx"].kopie()
    return dict(name="dauer", sr=sr, si=si, slots=slots), min(gleich), int(k.n[0])


def fehler_f1_stroeme():
    """Fehlerfälle der Form 1. (a) verspäteter Auftrag (60 Abtastwerte nach dem SREF-Fenster): das SREF-Fenster wird
    noch geladen, das Fenster von SE0 ist dann älter als die Reserve des Ringpuffers → Fensterfehler (mess_fehl[0]),
    kein sw_start, keine Softwerte; danach ein gewöhnlicher Steuerbereich."""
    rng = np.random.default_rng([4251, 17])
    aus = []
    for i, (jz, erw) in enumerate(((65 + 60, 1), (None, 0))):
        z, bel, _ = sv._sb_zellen(rng, "al3", (0x2A5C,))
        x, nr = st.strom_c(z[None, :], rng, belegt=bel)
        r, _ = st.kanal(x, rng, 22.0, cfo_hz=70.0)
        sr, si = sf.strom_aus_gleit(r, pegel_db=-3.0)
        k = sf.Kontext(1)
        Z = rechne_f1(sr[0], si[0], nr, k, 7)
        aus.append(dict(name="spaet_f1/%d" % i, sr=sr[0], si=si[0], slots=[
            neuer_schlitz_f1("spaet_f1/%d" % i, nr, 7, k, None if erw else Z, 0, erw=erw,
                             jobzeit=None if jz is None else nr + jz)]))
    return aus


def stau_f1_strom(lesestart, abbruch):
    """Rückstau der Form 1 an der Grenze STAU_F1: drei Datenschlitze (256QAM) unmittelbar hintereinander, der Leser des
    Softwertpuffers steht – beide Bänke voll, der Demapper des dritten wartet, ng_eq nimmt nichts an. Unmittelbar danach
    der Steuerbereich: sein Auftrag an ng_eq steht an, während das Fenster von SE0 altert. lesestart = Abtastwert (ab
    dem n0 der SREF), ab dem der Leser wieder liest; rund 66 Abtastwerte später (Bank lesen, Demapper des dritten
    Schlitzes) ist ng_eq frei. abbruch = 1: erwartet wird der Abbruch bei STAU_F1 (mess_fehl[1], kein Auftrag an ng_eq,
    kein sw_start); 0: ng_eq wird knapp vorher frei, der Steuerbereich läuft bitgenau durch. Danach D0."""
    rng = np.random.default_rng([4252, 19])
    nrn = (12, 12, 13, 5)
    X = np.zeros((1, 63, st.NFFT), dtype=np.complex128)
    r0s = (1, 15, 29, 47)
    for nr, r0 in zip(nrn, r0s):
        kd = sf.kode(nr)
        zel = QAM(kd.qm).moduliere(kd.sende_f(kd.kodiere(rng.integers(0, 2, kd.k, dtype=np.uint8)[None, :]), 0))
        X[:, r0, st.BIN[st.GERADE_I]] = st.REF
        for m in range(13):
            X[:, r0 + 1 + m] = st.datensymbol(zel[:, 40 * m:40 * (m + 1)], m)
    z, bel, _ = sv._sb_zellen(rng, "al3", (0x2A5C,))
    for s, d in enumerate(st.LAGE_C):
        X[:, 45 + d] = st.datensymbol(z[None, 40 * s:40 * (s + 1)], st.ZEILE_C[s])
    X[:, 45, st.BIN[st.GERADE_I]] = st.REF
    x = st._symbol_zeit(X)
    x = np.concatenate([np.zeros((1, st.RAND)), x, np.zeros((1, st.RAND))], axis=1)
    r, _ = st.kanal(x, rng, 30.0, cfo_hz=-110.0)
    sr, si = sf.strom_aus_gleit(r, pegel_db=-3.0)
    sr, si = sr[0], si[0]
    k0 = sf.Kontext(1)
    slots = []
    for i, (nr, r0) in enumerate(zip(nrn[:3], r0s[:3])):
        n0 = st.RAND + st.SYM * r0
        slots.append(neuer_schlitz("stau_f1/%d" % i, nr, n0, VORGABE, k0, rechne(sr, si, n0, nr, k0, VORGABE)))
    nc = st.RAND + st.SYM * 45
    if abbruch:
        slots.append(neuer_schlitz_f1("stau_f1/sb", nc, 7, k0, rechne_f1(sr, si, nc, k0, 7, bis="R8"), 0, erw=2))
    else:
        slots.append(neuer_schlitz_f1("stau_f1/sb", nc, 7, k0, rechne_f1(sr, si, nc, k0, 7), 0))
    n0 = st.RAND + st.SYM * 47
    slots.append(neuer_schlitz("stau_f1/D0", nrn[3], n0, VORGABE, k0, rechne(sr, si, n0, nrn[3], k0, VORGABE)))
    return [dict(name="stau_f1", sr=sr, si=si, slots=slots, lesestop=0, lesestart=nc + lesestart)]


KURZ_F1 = ("sb/sb_000", "sb/sb_001", "sb/sb_002", "sb/sb_003", "sb/sb_004", "sb/sb_017", "sb/sb_018", "sb/sb_019",
           "sb/sb_020", "sb/sbfolge_001/s00", "sb/sbfolge_001/s01", "sb/sbfolge_001/s02", "sb/sbfolge_001/s03")


def kurz_f1_stroeme(s_std1):
    return [s for s in s_std1 if s["name"] in KURZ_F1]


def f2_tafeln():
    rom = []
    for zl in open(ROMS["FORM_FILE"]):
        zl = zl.split("//")[0].strip()
        if zl:
            rom.append(int(zl, 16))
    lage = [v - 256 if v & 0x80 else v for v in (w & 0xFF for w in rom[0x11:0x14])] if len(rom) == 144 else []
    merke("F2", "Formtafel schlitz_form.hex 0x11 … 0x13: Lage der SE = schlitz_fest.F1_LAGE (−2, −1, +1), Zahl 3 in 0x10",
          lage == list(sf.F1_LAGE) and rom[0x10] == 3, "Lagen %s" % lage)
    txt = open(HUELLE).read()
    m = re.search(r"parameter STAU_F1\s+= (\d+),", txt)
    sf1 = int(m.group(1)) if m else -1
    merke("F2", "Rückstaugrenze STAU_F1 der Form 1 liegt unter der Reserve des Ringpuffers", 136 < sf1 == STAU_F1 < RING_RESERVE,
          "STAU_F1 = %d Abtastwerte, Reserve %d; das Fenster von SE0 ist 136 alt, wenn das der SREF vollständig ist"
          % (sf1, RING_RESERVE))


STAU_AB = 48                       # Leserpause bis n0 der SREF + STAU_AB: Abbruch; mit STAU_AB − 1 knapp kein Abbruch
#                                    (gemessen mit --stau-suche, Raster 128; hängt an den Takten von Leser und Demapper)


def f3_vektoren():
    t0 = time.time()
    shutil.rmtree(VEK1, ignore_errors=True)
    liste = sv.steuersatz(VEK1, 1, False)
    n_sb = sum(1 for zl in liste if zl.startswith("sb_"))
    n_fo = sum(1 for zl in liste if zl.startswith("sbfolge_"))
    s_std1, abw, (n_kette, kette_ok) = f1_std_stroeme(VEK1)
    merke("F3", "Steuersatz (schlitz_vektoren.py --steuer, Startwert 1): 27 Steuerbereiche, 3 Folgen mit 24 Unterrahmen",
          (n_sb, n_fo) == (27, 3) and len(s_std1) == 51, "%d sb, %d Folgen, %d Steuerbereiche im Lauf, %.1f s"
          % (n_sb, n_fo, len(s_std1), time.time() - t0))
    merke("F3", "Modell empfange_steuer aus Strom und Kontext = Vektordateien je Steuerbereich (29 verglichen, 4 Eingang)", not abw,
          "%d Steuerbereiche; Abweichungen: %s" % (len(s_std1), "; ".join(abw[:5]) or "keine"))
    merke("F3", "Folgen: Kontext ein = Kontext aus des Vorgängers", kette_ok and n_kette == 21, "%d Übergänge" % n_kette)
    komb = sorted(set((x["maske"], int(x["Z"]["vorw"][0])) for s in s_std1 for x in s["slots"]))
    merke("F3", "Steuersatz: Masken 111, 011, 100 je in beiden Zweigen, dazu 001, 010, 101, 110",
          all((m, v) in komb for m in (7, 3, 4) for v in (0, 1)) and set(m for m, _ in komb) == set(range(1, 8)),
          "Maske/Zweig (1 = wiener): %s" % " ".join("%d/%d" % k for k in komb))
    t1 = time.time()
    s_dauer, gleich, n_ende = dauer_strom()
    nf1 = sum(1 for x in s_dauer["slots"] if x.get("form"))
    merke("F3", "Dauerlauf: 10 Unterrahmen mit je einem Steuerbereich und vier Datenschlitzen der Stufe 14, Kontextkette",
          len(s_dauer["slots"]) == 50 and nf1 == 10 and gleich > 0.97 and n_ende == 15,
          "%d Aufträge (%d Steuerbereiche), %d Abtastwerte; Vorzeichen der Softwerte der Datenschlitze = gesendete Bits zu "
          "mindestens %.2f %%; Kontextzähler am Ende %d; %.1f s" % (len(s_dauer["slots"]), nf1, len(s_dauer["sr"]),
                                                                    100.0 * gleich, n_ende, time.time() - t1))
    s_fe1 = fehler_f1_stroeme()
    s_sta, s_stk = stau_f1_strom(STAU_AB, 1), stau_f1_strom(STAU_AB - 1, 0)
    merke("F3", "Fehlerfälle Form 1: verspäteter Auftrag (Fensterfehler); Rückstau an der Grenze STAU_F1 (Abbruch, knapp davor)",
          len(s_fe1) == 2 and len(s_sta[0]["slots"]) == 5 and len(s_stk[0]["slots"]) == 5,
          "Leser liest wieder ab n0 der SREF + %d (Abbruch) bzw. + %d (knapp)" % (STAU_AB, STAU_AB - 1))
    return dict(std=s_std1, dauer=[s_dauer], fehler=s_fe1, stau=s_sta, knapp=s_stk)


# Name, Satz, Takte je Abtastwert (0 = 390/391), Störung (2 = CORDIC und Teiler, ohne Lader), Startwert, t0
LAEUFE_F1 = [("f1_128", "f1", 128, 0, 21, (1 << 32) - 30000),
             ("f1_390", "f1", 0, 0, 22, 4711),
             ("f1_128_stoer", "f1", 128, 2, 23, 777),
             ("f1_390_stoer", "f1", 0, 2, 24, (1 << 32) - 30000),
             ("dauer_128", "dauer", 128, 0, 25, (1 << 32) - 20000),
             ("dauer_390", "dauer", 0, 0, 26, 31),
             ("fehler_f1_128", "fehler_f1", 128, 0, 27, 99),
             ("stau_f1_128", "stau_f1", 128, 0, 28, 99),
             ("stau_knapp_128", "stau_knapp", 128, 0, 28, 99)]


def arten_f1():
    return ARTEN + (("Form 1: Softwertstrom sw_w_en/sw_w_addr/sw_w_data an ng_sw_rx (240 Werte in der Folge des Modells)", 2),
                    ("Form 1: sw_start mit sw_kenn/sw_maske im Takt von done, sw_ende nach {1, 119}, nichts an ng_softbuf", 2))


# Vergleichsarten ohne Prüfung in Läufen nur mit Steuerbereichen (kein θ; kein Softwertpuffer)
OHNE_F1 = (16, 24)


def f5_laeufe(exe, saetze):
    erg = {}
    for name, satz, cps, stoer, seed, t0 in LAEUFE_F1:
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, saetze[satz], aus, cps, stoer, seed, t0)
        erg[name] = (summe, os.path.join(aus, "sim.rpt"), sek)
        li = saetze[satz]["liste"]
        nf1 = sum(1 for x in li if x.get("form"))
        merke("F5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Aufträge (%d Steuerbereiche), %d Abtastwerte, cps %s%s, %s Werte verglichen, %s Fehler, %s Takte"
              % (sek, len(li), nf1, saetze[satz]["nstrom"], cps or "390/391", ", Störung an CORDIC und Teiler" if stoer else "",
                 zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "takte")[0]))
        nur_f1 = nf1 == len(li)
        mit_fehler = any(x["erw"] for x in li)
        ohne_sw = all(x["erw"] for x in li if x.get("form"))
        for k, (text, immer) in enumerate(arten_f1()):
            c, f, s = zahl(summe, "k%d" % k)
            if (immer == 0 and not mit_fehler) or (nur_f1 and k in OHNE_F1) or (ohne_sw and k in (27, 28)):
                continue
            merke("F5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        ke_soll = sum(x["kette"] for x in li)
        if ke_soll:
            merke("F5", "%s: Kontext aus dem Prüfling (geschlossene Schleife)" % name, zahl(summe, "kette")[0] == ke_soll,
                  "%s von %d Folgeaufträgen" % (zahl(summe, "kette")[0], ke_soll))
        if stoer:
            fc, fd_, cw = (zahl(summe, x)[0] or 0 for x in ("fremd_cordic", "fremd_div", "cq_warte"))
            merke("F5", "%s: fremde Auftraggeber an CORDIC und Teiler wirksam" % name, fc > 0 and fd_ > 0 and cw > 0,
                  "CORDIC %d, Teiler %d; %d Takte Warten der eigenen CORDIC-Aufträge" % (fc, fd_, cw))
        if mit_fehler:
            merke("F5", "%s: erwartete Fehler eingetreten (mess_fehl, Kontext zurückgesetzt, kein sw_start)" % name,
                  zahl(summe, "fehl_erw")[0] == sum(1 for x in li if x["erw"]) and zahl(summe, "slots")[0] == len(li),
                  "%s Aufträge mit erwartetem Fehler, %s von %d mit Kontext aus" % (zahl(summe, "fehl_erw")[0],
                                                                                 zahl(summe, "slots")[0], len(li)))
    return erg


RPT_F = ["nr", "maske", "vorw", "erw", "job", "dth", "hg", "wdone", "eqacc", "ld0", "fl0", "alt0", "ld1", "fl1", "alt1",
         "ld2", "fl2", "alt2", "ts2", "a", "kout", "done", "sw1", "swe", "dmf", "swe_done", "a_stau", "alter"]
PLAN_SWENDE = 1073 + 1066 + 250    # ng/fpga/einbau_plan_c.md §1.3 Nr. 1: SE2 laden und entzerren + E1 + Demapper
PLAN_ALTER = {"128": 162, "390/391": 145}   # Plan §1.3 Nr. 2


def rpt_f_lesen(pfad):
    aus = []
    try:
        for zl in open(pfad):
            t = zl.split()
            if t and t[0] == "F":
                aus.append(dict(zip(RPT_F, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


def f6_zeit(erg, saetze):
    """Messungen der Form 1 aus den Läufen ohne Störung: Tabelle, Prüfpunkte, Kennzahlen"""
    tab, kenn = [], {}
    for name, cps_txt in (("f1_128", "128"), ("f1_390", "390/391"), ("dauer_128", "128"), ("dauer_390", "390/391")):
        z = [x for x in rpt_f_lesen(erg[name][1]) if x["erw"] == 0]
        if not z:
            merke("F6", "Zeitbericht %s vorhanden" % name, False)
            continue

        def zeile(text, sel, f):
            w = [f(x) for x in sel]
            if w:
                tab.append((name, text, min(w), max(w), len(w)))
        m0 = [x for x in z if x["maske"] & 1]
        m1 = [x for x in z if x["maske"] & 2]
        m2 = [x for x in z if x["maske"] & 4]
        zeile("Auftrag an ng_eq angenommen (H fertig) nach T0", z, lambda x: x["eqacc"])
        zeile("SE0: Ladeauftrag angenommen nach T0", m0, lambda x: x["ld0"])
        zeile("SE0: Alter des Fensters beim Ladeauftrag (Abtastwerte)", m0, lambda x: x["alt0"])
        zeile("SE0: letzter FFT-Wert nach T0", m0, lambda x: x["fl0"])
        zeile("SE1: Ladeauftrag angenommen nach T0", m1, lambda x: x["ld1"])
        zeile("SE1: Alter des Fensters beim Ladeauftrag (Abtastwerte)", m1, lambda x: x["alt1"])
        zeile("SE1: letzter FFT-Wert nach T0", m1, lambda x: x["fl1"])
        zeile("SE2: Fenster vollständig (TS2) nach T0", m2, lambda x: x["ts2"])
        zeile("SE2: Ladeauftrag angenommen nach TS2", m2, lambda x: x["ld2"] - x["ts2"])
        zeile("SE2: Alter des Fensters beim Ladeauftrag (Abtastwerte)", m2, lambda x: x["alt2"])
        zeile("SE2: letzter FFT-Wert nach TS2", m2, lambda x: x["fl2"] - x["ts2"])
        for vw, zw in ((1, "wiener"), (0, "dreh")):
            sel = [x for x in m2 if x["vorw"] == vw]
            zeile("mit SE2, %s: Steigung a nach TS2" % zw, sel, lambda x: x["a"])
            zeile("mit SE2, %s: Kontext aus und Messwerte (kout_valid) nach TS2" % zw, sel, lambda x: x["kout"])
            zeile("mit SE2, %s: sw_start (done von ng_eq) nach TS2" % zw, sel, lambda x: x["done"])
            zeile("mit SE2, %s: sw_ende nach TS2" % zw, sel, lambda x: x["swe"])
            sel = [x for x in z if not x["maske"] & 4 and x["vorw"] == vw]
            zeile("ohne SE2 (KU …), %s: sw_start nach T0" % zw, sel, lambda x: x["done"])
            zeile("ohne SE2 (KU …), %s: sw_ende nach T0" % zw, sel, lambda x: x["swe"])
        zeile("erster Softwert nach sw_start", z, lambda x: x["sw1"] - x["done"])
        zeile("sw_ende nach sw_start", z, lambda x: x["swe_done"])
        zeile("Demapper wieder frei (alle 520 Zellen) nach sw_start", z, lambda x: x["dmf"] - x["done"])
        zeile("größtes Fensteralter beim Laden (Abtastwerte)", z, lambda x: x["alter"])
        if name.startswith("f1_"):
            folge = all((not x["maske"] & 1 or not x["maske"] & 2 or x["fl0"] < x["ld1"])
                        and (not x["maske"] & 2 or not x["maske"] & 4 or x["fl1"] < x["ld2"])
                        and (not x["maske"] & 1 or not x["maske"] & 4 or x["fl0"] < x["ld2"])
                        and (not x["maske"] & 1 or x["ld0"] > x["eqacc"]) and (not x["maske"] & 4 or x["ld2"] > x["ts2"]) for x in z)
            merke("F6", "%s: Fenster in der Folge −2, −1, +1 geladen (SE0, SE1 rückwirkend nach dem Auftrag an ng_eq, SE2 nach TS2)" % name,
                  folge, "%d Steuerbereiche; SE1 %d … %d Takte nach dem letzten FFT-Wert von SE0" % (
                      len(z), min([x["ld1"] - x["fl0"] for x in z if x["maske"] & 3 == 3] or [0]),
                      max([x["ld1"] - x["fl0"] for x in z if x["maske"] & 3 == 3] or [0])))
            a0 = [x["alt0"] for x in m0]
            merke("F6", "%s: Alter des SE0-Fensters beim Laden unter der Reserve des Ringpuffers (192, Plan §1.3 Nr. 2)" % name,
                  bool(a0) and max(a0) < RING_RESERVE, "%d … %d Abtastwerte (%d Steuerbereiche mit SE0; Plan: %d), Reserve %d"
                  % (min(a0), max(a0), len(a0), PLAN_ALTER[cps_txt], RING_RESERVE - max(a0)))
            sw = [x["swe"] for x in m2]
            merke("F6", "%s: sw_ende nach dem Ende des SE2-Fensters unter dem Ansatz des Plans (%d Takte, §1.3 Nr. 1)" % (name, PLAN_SWENDE),
                  bool(sw) and max(sw) < PLAN_SWENDE, "%d … %d Takte (wiener höchstens %d, dreh höchstens %d)"
                  % (min(sw), max(sw), max([x["swe"] for x in m2 if x["vorw"]] or [0]), max([x["swe"] for x in m2 if not x["vorw"]] or [0])))
            merke("F6", "%s: sw_ende genau 261 Takte nach sw_start, erster Softwert nach 21" % name,
                  all(x["swe_done"] == 261 and x["sw1"] - x["done"] == 21 for x in z), "%d Steuerbereiche" % len(z))
            dk = [x["done"] - x["kout"] for x in z]
            merke("F6", "%s: sw_start kommt nach mess_valid/kout_valid desselben Auftrags (Naht §4)" % name, min(dk) > 0,
                  "%d … %d Takte danach (wiener %d … %d, dreh %d … %d)" % (
                      min(dk), max(dk), min([x["done"] - x["kout"] for x in z if x["vorw"]] or [0]),
                      max([x["done"] - x["kout"] for x in z if x["vorw"]] or [0]),
                      min([x["done"] - x["kout"] for x in z if not x["vorw"]] or [0]),
                      max([x["done"] - x["kout"] for x in z if not x["vorw"]] or [0])))
            kenn[name] = dict(alt0=(min(a0), max(a0)), swe=(min(sw), max(sw)),
                              swe_w=max([x["swe"] for x in m2 if x["vorw"]] or [0]), swe_d=max([x["swe"] for x in m2 if not x["vorw"]] or [0]),
                              ku=max([x["swe"] for x in z if x["maske"] == 3] or [0]), eq=(min(x["eqacc"] for x in z), max(x["eqacc"] for x in z)))
        else:
            # Dauerlauf: kein mess_fehl (die Summenzeile verlangt je Auftrag mess_fehl = 0), Lasten nebeneinander
            li = saetze["dauer"]["liste"]
            summe = erg[name][0]
            zd = rpt_lesen(erg[name][1])
            a0 = [x["alt0"] for x in m0]
            merke("F6", "%s: Dauerlauf ohne mess_fehl – jeder Steuerbereich und jeder Datenschlitz der Stufe 14 = Modell" % name,
                  summe.startswith("NG_TB_SIM PASS") and zahl(summe, "fehl_erw")[0] == 0 and zahl(summe, "slots")[:2] == (len(li), len(li))
                  and zahl(summe, "fehler")[0] == 0 and len(z) == 10 and len(zd) == 40 and zahl(summe, "rueckstau")[0] == 0,
                  "%d Steuerbereiche und %d Datenschlitze in %d Unterrahmen, %s Werte verglichen, 0 Fehler; Demapper wartete nie auf "
                  "eine Bank" % (len(z), len(zd), len(z), zahl(summe, "werte")[0]))
            merke("F6", "%s: Dauerlauf – SE0-Fenster beim Laden unter 192; Fenster der Datenschlitze beim Laden frisch" % name,
                  bool(a0) and max(a0) < RING_RESERVE and max(x["alter"] for x in zd) < RING_RESERVE - 64,
                  "SE0-Alter %d … %d; größtes Fensteralter der Datenschlitze %d Abtastwerte (D0 mit Auftrag %d nach Schlitzbeginn)"
                  % (min(a0), max(a0), max(x["alter"] for x in zd), D0_AUFTRAG))
            kenn[name] = dict(alt0=(min(a0), max(a0)), swe=(min(x["swe"] for x in m2), max(x["swe"] for x in m2)))
    # Rückstau an der Grenze STAU_F1
    za = [x for x in rpt_f_lesen(erg["stau_f1_128"][1])]
    zk = [x for x in rpt_f_lesen(erg["stau_knapp_128"][1])]
    if za and zk:
        merke("F6", "Rückstau Form 1: Abbruch, sobald das Fenster von SE0 STAU_F1 = %d Abtastwerte alt ist (mess_fehl[1], kein sw_start)" % STAU_F1,
              za[0]["erw"] == 2 and za[0]["a_stau"] == STAU_F1, "Alter beim Abbruch %d Abtastwerte" % za[0]["a_stau"])
        merke("F6", "Rückstau Form 1 knapp unter der Grenze: ng_eq wird frei, SE0 wird noch vollständig geladen (res_ok), bitgenau",
              zk[0]["erw"] == 0 and zk[0]["a_stau"] == -1 and STAU_F1 - 2 <= zk[0]["alt0"] < RING_RESERVE,
              "Alter des SE0-Fensters beim Ladeauftrag %d Abtastwerte (Reserve des Ringpuffers %d)" % (zk[0]["alt0"], RING_RESERVE))
        kenn["stau"] = dict(abbruch=za[0]["a_stau"], knapp=zk[0]["alt0"])
    zf = rpt_f_lesen(erg["fehler_f1_128"][1])
    if zf:
        merke("F6", "Fensterfehler Form 1 (Auftrag 60 Abtastwerte zu spät): SE0-Fenster älter als die Reserve, kein sw_start",
              zf[0]["erw"] == 1 and zf[0]["alt0"] >= RING_RESERVE and zf[1]["erw"] == 0,
              "Alter des SE0-Fensters beim Ladeauftrag %d Abtastwerte; der Steuerbereich danach läuft bitgenau" % zf[0]["alt0"])
    return tab, kenn


MUTANTEN_F1 = (
    # Name, Satz, alt, neu (ng_rx_slot.v)
    ("f1_fenster_lage_64", "kurz_f1", "wire signed [15:0] f1_l65  = f1_o68 + 16'sd65;", "wire signed [15:0] f1_l65  = f1_o68 + 16'sd64;"),
    ("f1_tafel_wort_10", "kurz_f1", "form_rom[8'h11 + {6'd0, f1_nx}];", "form_rom[8'h10 + {6'd0, f1_nx}];"),
    ("f1_maske_alle_se_laden", "kurz_f1", "wire [2:0]         f1_rest = msk_r & (3'b111 << sym_r[1:0]);",
     "wire [2:0]         f1_rest = 3'b111 & (3'b111 << sym_r[1:0]);"),
    ("f1_vorw_immer_0", "kurz_f1", "vorw_r      <= (ktx_n != 4'd0);", "vorw_r      <= 1'b0;"),
    ("f1_vorw_immer_1", "kurz_f1", "vorw_r      <= (ktx_n != 4'd0);", "vorw_r      <= 1'b1;"),
    ("f1_form_nicht_an_eq", "kurz_f1", ".job_form({fb_r, fb_r ? f3_r : f1_r}), .job_maske(msk_r),",
     ".job_form(2'd0), .job_maske(msk_r),"),
    ("f1_fensteralter_aus_wend", "kurz_f1", "wd_r <= rb_t_wr + ~(ftaf ? wlast_r : wend_r) + {31'd0, !ftaf};",
     "wd_r <= rb_t_wr + ~wend_r + 32'd1;"),
    ("f1_weiche_softbuf_schreibt", "kurz_f1", ".w_en(w_en && !dm_f1_r),", ".w_en(w_en),"),
    ("f1_sw_ohne_grenze_120", "kurz_f1", "assign sw_w_en   = w_en && dm_sw_r && (w_addr[9:0] <= dm_zl_r);",
     "assign sw_w_en   = w_en && dm_sw_r;"),
    ("f1_sw_ende_bei_bit0", "kurz_f1", "sw_ende <= sw_w_en && (w_addr == {3'd1, dm_zl_r});", "sw_ende <= sw_w_en && (w_addr == {3'd0, dm_zl_r});"),
    ("f1_sw_maske_verkehrt", "kurz_f1", "assign sw_maske  = eq_msk_r;", "assign sw_maske  = ~eq_msk_r;"),
    ("f1_sw_start_trotz_fensterfehler", "fehler_f1", "assign sw_start  = e_done && eq_f1_r && !eq_drop_r;",
     "assign sw_start  = e_done && eq_f1_r;"),
    ("f1_softwerte_trotz_fensterfehler", "fehler_f1", "dm_sw_r   <= eq_f1_r && !eq_drop_r;", "dm_sw_r   <= eq_f1_r;"),
    ("f1_stau_grenze_der_form0", "stau_knapp", "wire spaet   = f1_r ? spaet1 : spaet0;", "wire spaet   = spaet0;"),
    ("f1_stau_ohne_abbruch", "stau_f1", "wire spaet   = f1_r ? spaet1 : spaet0;", "wire spaet   = f1_r ? 1'b0 : spaet0;"),
)


def f7_mutanten(exe, saetze):
    ctl = {"kurz_f1": (128, 2, 31, 4242), "fehler_f1": (128, 0, 27, 99), "stau_f1": (128, 0, 28, 99), "stau_knapp": (128, 0, 28, 99)}
    for satz in ctl:
        rc, summe, sek = sim(exe, saetze[satz], os.path.join(B, satz + "_mut"), *ctl[satz]) if exe else (1, "", 0)
        merke("F7", "Kontrolllauf %s ohne Mutant besteht" % satz, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%d Aufträge, %s Werte, %s Fehler, %.0f s" % (len(saetze[satz]["liste"]), zahl(summe, "werte")[0], zahl(summe, "fehler")[0], sek))
    for name, satz, alt, neu in MUTANTEN_F1:
        txt = open(HUELLE).read()
        if txt.count(alt) != 1:
            merke("F7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, os.path.basename(HUELLE))
        open(mq, "w").write(txt.replace(alt, neu))
        mexe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {HUELLE: mq})
        if mexe is None:
            merke("F7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(mexe, saetze[satz], mdir, *ctl[satz])
        merke("F7", "Mutant %s wird erkannt (Lauf %s)" % (name, satz), summe.startswith("NG_TB_SIM FAIL") or (rc2 != 0 and not summe),
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


def m2_vergleich(z):
    """Form 0 gegen den Stand M2: Summenzeilen der acht Läufe (Takte des Laufs, Prüfzahl und Fehler je Vergleichsart) und
    die Zeittabelle Zeichen für Zeichen wie in ergebnis.txt des Archivs"""
    try:
        with tarfile.open(STAND_M2) as tf:
            alt = tf.extractfile("ng/tb/rx_slot/ergebnis.txt").read().decode("utf-8").splitlines()
    except (OSError, KeyError) as e:
        merke("M2", "ergebnis.txt des Stands M2 lesbar (%s)" % os.path.relpath(STAND_M2, NG), False, str(e))
        return
    os.makedirs(os.path.join(B, "stand_m2"), exist_ok=True)
    open(os.path.join(B, "stand_m2", "ergebnis.txt"), "w").write("\n".join(alt) + "\n")
    laeufe = z.get("laeufe", {})
    for name in [x[0] for x in LAEUFE]:
        soll = [zl[len("  %s: " % name):] for zl in alt if zl.startswith("  %s: NG_TB_SIM" % name)]
        merke("M2", "Form 0, Lauf %s: Summenzeile (Takte, Prüfzahlen je Art) = Stand M2" % name,
              len(soll) == 1 and soll[0] == laeufe.get(name), "%s Takte" % zahl(laeufe.get(name, ""), "takte")[0])
    neu = ["  %-10s %-70s %7d … %7d  (%d Schlitze)" % tuple(x) for x in z.get("zeit", [])]
    a0 = [i for i, zl in enumerate(alt) if zl.startswith("Zeiten je Abschnitt")]
    soll = alt[a0[0] + 1: a0[0] + 1 + len(neu)] if a0 else []
    merke("M2", "Form 0: Zeittabelle der Läufe haupt_128 und haupt_390 (Takte je Abschnitt, min … max) = Stand M2",
          bool(neu) and soll == neu, "%d Zeilen" % len(neu))


# ---------------------------------------------------------------------------------------------------- Formen 2 und 3
# Meilenstein C3, Arbeitspaket C3.8 (ng/fpga/c3_naht.md §4.2, §4.3, §11; Rechenvorschrift ng/sim/schlitz_fest.py Kopf
# „Formen 2 und 3“). Fertiger Vektorsatz: ng/tb/eq_demap/vek_c3 (schlitz_vektoren.py ORDNER --block --start 1, Bericht C3.3).
VEKC3 = os.path.join(NG, "tb", "eq_demap", "vek_c3")
FB_N = {2: 9, 3: 4}
SWENDE_KOPF = {2: 2520, 3: 1790}   # sw_ende nach TSL, gerechnet im Kopf von ng_rx_slot.v („dreh“, ohne fremde Aufträge)
SWENDE_NAHT = {2: 1073 + 600 + 21 + 720, 3: 1073 + 330 + 21 + 320}   # c3_naht.md §11 Y4, Y6 (Schätzung dort)


def rechne_fb(sr, si, n0, ktx, form, bis="E3"):
    return sf.empfange_block(np.asarray(sr, dtype=np.int64)[None], np.asarray(si, dtype=np.int64)[None], n0, ktx, form,
                             mitteln=0, sh_max=2, bis=bis)


def soll_worte_fb(Z, form):
    """Soll-Datensatz eines Auftrags der Form 2 oder 3 (NS Worte) aus sf.empfange_block (bis „E3“; bis „R8“ für einen
    im Rückstau abgebrochenen: nur Referenzteil). Z = None: alles 0. Aufbau: Kopf von tb_rx_slot.v „Formen 2 und 3“."""
    if Z is None:
        return [0] * NS
    # Referenzteil, Mantissen und e_ref wie Form 1 (dort ohne den Teil der Blocksymbole gerechnet)
    s = soll_worte_f1({k: v for k, v in Z.items() if k != "soft"})
    if "soft" not in Z:
        return s
    N = FB_N[form]
    g = lambda f: Z[f][0]
    for n in range(N):
        for f in range(64):
            s[B_X + O_XD + 64 * n + f] = ((int(Z["Xr"][0, n, f]) & 0xFFFFFF) << 24) | (int(Z["Xi"][0, n, f]) & 0xFFFFFF)
        s[B_X + O_EXP + 1 + n] = int(Z["e"][0, 1 + n])
    o = lambda n: B_EQ + OE[n]
    for n in range(N):
        for i in range(44):
            s[o("Y") + 44 * n + i] = p18(g("Yr")[n, i], g("Yi")[n, i])
            s[o("Z") + 44 * n + i] = p18(g("z_r")[n, i], g("z_i")[n, i])
        s[o("ZP") + n] = p19(g("zp_r")[n], g("zp_i")[n])
        s[o("PHI") + n] = int(g("phi")[n])
        s[o("C") + n] = p18(g("c_r")[n], g("c_i")[n])
        s[o("ZR") + n] = p18(g("zr_r")[n], g("zr_i")[n])
        s[o("U") + n] = p18(g("u_r")[n], g("u_i")[n])
        s[o("D") + n] = p18(g("d_r")[n], g("d_i")[n])
        s[o("GA") + n] = int(g("gamma")[n])
        s[o("GG") + n] = int(g("Gamma")[n])
    for j in range(40 * N):
        s[o("ZEL") + j] = p18(g("zelle_r")[j], g("zelle_i")[j])
        s[o("XY") + j] = p18(g("x")[j], g("y")[j])
        s[o("G") + j] = int(g("G")[j])
        s[o("HA") + j] = (int(g("hx")[j]) << 4) | int(g("hy")[j])
    for f, n in F1_EQ_PLATZ.items():
        s[o("EQ") + n] = int(Z[f][0])
    for n, f in enumerate(sf.FB_E1_FELDER):
        s[B_EQ + O_F1 + n] = int(Z[f][0])
    soft = g("soft")                                   # (80·N,) Reihenfolge e = 2j + i
    n = 0
    for j in range(40 * N):
        for i in range(2):
            s[o("SW") + n] = (sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
            n += 1
    return s


def neuer_schlitz_fb(name, n0, form, ktx, Z, kette=0, erw=0, jobzeit=None, maske=0):
    """Ein Auftrag der Form 2 (Systemblock) oder 3 (Anfrage) im Lauf (n0 = erster Wert der Schutzzeit des
    Referenzsymbols im Stromstück); angelegte Stufe 0 wie von ng_rx_ctl (Naht §4.1)"""
    return dict(name=name, nr=0, qm=2, E=1040, n0=n0, sch=dict(F1_SCH), ktx=ktx, Z=Z, kette=kette, erw=erw,
                jobzeit=n0 if jobzeit is None else jobzeit, form=int(form), maske=int(maske),
                soll=soll_worte_fb(Z if erw != 1 else None, form))


def vergleiche_dateien_fb(d, Z, form):
    """Alle Vektordateien eines Falls bl_NNN bzw. blfolge_NNN/sSS (ohne die swb_*-Dateien von ng_sw_rx) gegen das Modell"""
    N = FB_N[form]
    d6 = sf.fb_tafel(form)["d6"]
    p = lambda n: os.path.join(d, n)
    g = lambda f: Z[f][0]
    abw = []
    for datei, fr, fi, w in F1_PAAR:
        r, i = sv.lies_paar(p(datei), w)
        if not (np.array_equal(r, np.asarray(g(fr)).ravel()) and np.array_equal(i, np.asarray(g(fi)).ravel())):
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
    if sv.lies(p("eq1.hex"), 64) != [int(Z[f][0]) for f in sf.FB_E1_FELDER]:
        abw.append("eq1.hex")
    if sv.lies(p("se.hex"), 64) != [v for n in range(N) for v in (int(g("phi")[n]), int(g("gamma")[n]), int(g("Gamma")[n]),
                                                                 int(d6[n]))]:
        abw.append("se.hex")
    if sv.lies(p("g.hex")) != [int(v) for v in g("G")]:
        abw.append("g.hex")
    if sv.lies(p("hart.hex")) != [(int(a) << 4) | int(b) for a, b in zip(g("hx"), g("hy"))]:
        abw.append("hart.hex")
    soft = g("soft")
    if sv.lies(p("soft_e.hex"), 6) != [int(v) for v in soft]:
        abw.append("soft_e.hex")
    if sv.lies(p("soft_schreib.hex")) != [(sf.pufferadresse(i, j) << 6) | (int(soft[2 * j + i]) & 0x3F)
                                         for j in range(40 * N) for i in range(2)]:
        abw.append("soft_schreib.hex")
    ka = sv.ktx_lies(d, "ktx_aus")
    kz = Z["ktx"]
    for f in ("n", "dtheta", "e", "nn", "cfr", "cfi"):
        if int(getattr(ka, f)[0]) != int(getattr(kz, f)[0]):
            abw.append("ktx_aus." + f)
    if not (np.array_equal(ka.hgr[0], kz.hgr[0]) and np.array_equal(ka.hgi[0], kz.hgi[0])):
        abw.append("ktx_aus_hg")
    return abw


def fb_fall(d):
    """Ein Fall des Blocksatzes aus seinem Ordner: Auftrag der Form 2/3 (info_bl.hex) oder – als Schritt einer Folge –
    ein Steuerbereich der Form 1 (info_sb.hex). → dict(form, sr, si, n0, ktx, maske, vorw0, info)"""
    sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
    ke = sv.ktx_lies(d, "ktx_ein")
    if os.path.isfile(os.path.join(d, "info_sb.hex")):
        info = sv.lies(os.path.join(d, "info_sb.hex"), 64)
        return dict(form=1, sr=sr, si=si, n0=info[3], ktx=ke, maske=info[1], vorw=info[2], info=info)
    info = sv.lies(os.path.join(d, "info_bl.hex"), 64)
    return dict(form=info[0], sr=sr, si=si, n0=info[3], ktx=ke, maske=0, vorw=info[2], info=info)


def fb_std_stroeme():
    """Blocksatz: je Fall bl_NNN ein Stromstück mit einem Auftrag; die Folgen blfolge_NNN (Steuerbereiche der Form 1 und
    Systemblöcke gemischt) als Kette über den Kontext des Prüflings"""
    ordner = sorted(os.path.join(VEKC3, d) for d in os.listdir(VEKC3) if d.startswith("bl_")) if os.path.isdir(VEKC3) else []
    for f in sorted(d for d in os.listdir(VEKC3) if d.startswith("blfolge_")) if os.path.isdir(VEKC3) else []:
        fo = os.path.join(VEKC3, f)
        ordner += [os.path.join(fo, s) for s in sorted(os.listdir(fo)) if s.startswith("s") and os.path.isdir(os.path.join(fo, s))]
    stroeme, abw_alle, n_kette, kette_ok = [], [], 0, True
    vor = None
    for d in ordner:
        name = "bl/" + os.path.relpath(d, VEKC3)
        x = fb_fall(d)
        kette = 0
        teile = name.split("/")
        if len(teile) == 3 and vor is not None and vor[0] == teile[1]:
            n_kette += 1
            ka, ke = vor[1], x["ktx"]
            kette_ok &= all(int(getattr(ka, f)[0]) == int(getattr(ke, f)[0]) for f in ("n", "dtheta", "e", "nn", "cfr", "cfi")) \
                and np.array_equal(ka.hgr, ke.hgr) and np.array_equal(ka.hgi, ke.hgi)
            kette = 1
        vor = (teile[1], sv.ktx_lies(d, "ktx_aus")) if len(teile) == 3 else None
        if x["form"] == 1:
            Z = rechne_f1(x["sr"], x["si"], x["n0"], x["ktx"], x["maske"])
            abw_alle += ["%s: %s" % (name, a) for a in vergleiche_dateien_f1(d, Z)]
            sl = neuer_schlitz_f1(name, x["n0"], x["maske"], x["ktx"], Z, kette)
        else:
            Z = rechne_fb(x["sr"], x["si"], x["n0"], x["ktx"], x["form"])
            abw_alle += ["%s: %s" % (name, a) for a in vergleiche_dateien_fb(d, Z, x["form"])]
            info = x["info"]
            if int(Z["vorw"][0]) != info[2] or (info[6], info[7]) != (0, 2) or info[8] != FB_N[x["form"]] \
                    or int(Z["verloren"][0]) != info[12] or int(Z["x0_sat"][0]) != info[14]:
                abw_alle.append("%s: info_bl" % name)
            sl = neuer_schlitz_fb(name, x["n0"], x["form"], x["ktx"], Z, kette)
        stroeme.append(dict(name=name, sr=x["sr"], si=x["si"], slots=[sl]))
    return stroeme, abw_alle, (n_kette, kette_ok)


WECHSEL = (("bl_000", None), ("bl_011", None), (None, 10), ("blfolge_000/s00", None), ("bl_001", None), (None, 0),
           ("bl_013", None), ("bl_004", None), ("blfolge_000/s01", None), ("bl_012", None))


def wechsel_strom():
    """Aufträge verschiedener Form unmittelbar hintereinander in EINEM Strom: die Stromstücke der Fälle sind an den
    Symbolgrenzen aneinandergesetzt – auf das letzte Symbol des einen Auftrags folgt ohne Lücke das erste des nächsten
    (Form 2: Referenz + 9 Symbole = 680 Abtastwerte, Form 3: 340, Form 0: 952, Form 1: SE0 … SE2 = 272 mit der SREF als
    drittem Symbol). Jeder Auftrag bekommt den Kontext seines Falls (keine Kette); das Soll rechnet das Modell auf dem
    zusammengesetzten Strom neu. Folge der Formen: 2, 3, 0, 1, 2, 0, 3, 2, 1, 3."""
    rng = np.random.default_rng([4254, 23])
    sr, si = [np.zeros(200, dtype=np.int64)], [np.zeros(200, dtype=np.int64)]
    pos = 200
    plan = []
    for fall, nr in WECHSEL:
        if fall is None:
            a, b, n0s = mehrfach_strom(rng, (nr,), 27.0, 90.0)
            teil = dict(form=0, sr=a, si=b, n0=n0s[0], ktx=sf.Kontext(1), nr=nr)
            vor, laenge = 0, 952
        else:
            teil = fb_fall(os.path.join(VEKC3, fall))
            vor, laenge = (136, 136) if teil["form"] == 1 else (0, 68 * (FB_N[teil["form"]] + 1))
        a0 = teil["n0"] - vor
        assert a0 >= 0 and teil["n0"] + laenge <= len(teil["sr"]), fall
        sr.append(np.asarray(teil["sr"][a0:teil["n0"] + laenge], dtype=np.int64))
        si.append(np.asarray(teil["si"][a0:teil["n0"] + laenge], dtype=np.int64))
        plan.append((fall or "form0_stufe%d" % nr, teil, pos + vor))
        pos += vor + laenge
    sr, si = np.concatenate(sr), np.concatenate(si)
    slots = []
    for fall, teil, n0 in plan:
        name = "wechsel/" + fall.replace("/", "_")
        if teil["form"] == 0:
            Z = rechne(sr, si, n0, teil["nr"], teil["ktx"], VORGABE)
            slots.append(neuer_schlitz(name, teil["nr"], n0, VORGABE, teil["ktx"], Z))
        elif teil["form"] == 1:
            Z = rechne_f1(sr, si, n0, teil["ktx"], teil["maske"])
            slots.append(neuer_schlitz_f1(name, n0, teil["maske"], teil["ktx"], Z))
        else:
            Z = rechne_fb(sr, si, n0, teil["ktx"], teil["form"])
            slots.append(neuer_schlitz_fb(name, n0, teil["form"], teil["ktx"], Z))
    return dict(name="wechsel", sr=sr, si=si, slots=slots)


def fehler_fb_stroeme():
    """Fehlerfälle der Formen 2/3. (a) verspäteter Auftrag Form 2 (215 Abtastwerte nach dem Referenzfenster): das
    Referenzfenster ist im Ringpuffer überschrieben → Fensterfehler (mess_fehl[0]), kein sw_start, keine Softwerte;
    (b) danach ein gewöhnlicher Auftrag Form 3; (c) Aufträge ohne Ergebnis (job_err): Form 2 mit Stufe 15 und Form 1 mit
    Maske 0."""
    a = fb_fall(os.path.join(VEKC3, "bl_000"))
    b = fb_fall(os.path.join(VEKC3, "bl_011"))
    Zb = rechne_fb(b["sr"], b["si"], b["n0"], b["ktx"], b["form"])
    k0 = sf.Kontext(1)
    leer = np.zeros(800, dtype=np.int64)
    ohne = lambda name, nr, form, maske, zeit: dict(name=name, nr=nr, qm=2, E=1040, n0=zeit, sch=dict(F1_SCH), ktx=k0, Z=None,
                                                    kette=0, erw=3, jobzeit=zeit, form=form, maske=maske, soll=[0] * NS)
    # hinter dem verspäteten Auftrag 600 Abtastwerte Ruhe: er läuft mit Fensterfehlern zu Ende, bevor (b) beginnt
    a["sr"] = np.concatenate([a["sr"], np.zeros(600, dtype=np.int64)])
    a["si"] = np.concatenate([a["si"], np.zeros(600, dtype=np.int64)])
    return [dict(name="spaet_fb/0", sr=a["sr"], si=a["si"], slots=[
                neuer_schlitz_fb("spaet_fb/0", a["n0"], a["form"], a["ktx"], None, 0, erw=1, jobzeit=a["n0"] + 65 + 215)]),
            dict(name="spaet_fb/1", sr=b["sr"], si=b["si"], slots=[neuer_schlitz_fb("spaet_fb/1", b["n0"], b["form"], b["ktx"], Zb)]),
            dict(name="ohne_fb", sr=leer, si=leer, slots=[ohne("ohne_fb/form2_stufe15", 15, 2, 0, 100),
                                                          ohne("ohne_fb/form1_maske0", 0, 1, 0, 300)])]


def stau_fb_strom():
    """Rückstau der Formen 2/3 an der Grenze STAU (wie Form 0): drei Datenschlitze (256QAM) unmittelbar hintereinander,
    der Leser des Softwertpuffers steht – beide Bänke voll, der Demapper des dritten wartet, ng_eq nimmt nichts an. Der
    vierte Schlitz wird als Systemblock (Form 2) beauftragt: sein Auftrag an ng_eq steht an, bis das Fenster des ersten
    Blocksymbols STAU = 128 Abtastwerte alt ist → Abbruch (mess_fehl[1], kein Auftrag an ng_eq, kein sw_start). Danach
    liest der Leser wieder; der fünfte Schlitz läuft als Anfrage (Form 3) bitgenau durch."""
    rng = np.random.default_rng([4255, 29])
    nrn = (12, 12, 13, 2, 3)
    sr, si, n0s = mehrfach_strom(rng, nrn, 30.0, 120.0)
    k0 = sf.Kontext(1)
    slots = [neuer_schlitz("stau_fb/%d" % i, nr, n0, VORGABE, k0, rechne(sr, si, n0, nr, k0, VORGABE))
             for i, (nr, n0) in enumerate(zip(nrn[:3], n0s[:3]))]
    slots.append(neuer_schlitz_fb("stau_fb/form2", n0s[3], 2, k0, rechne_fb(sr, si, n0s[3], k0, 2, bis="R8"), 0, erw=2))
    slots.append(neuer_schlitz_fb("stau_fb/form3", n0s[4], 3, k0, rechne_fb(sr, si, n0s[4], k0, 3)))
    return [dict(name="stau_fb", sr=sr, si=si, slots=slots, lesestop=0, lesestart=n0s[3] + 500)]


KURZ_FB = ("bl/bl_000", "bl/bl_001", "bl/bl_004", "bl/bl_011", "bl/bl_012", "bl/bl_013", "bl/bl_016", "bl/bl_024",
           "bl/bl_026", "bl/blfolge_002/s00", "bl/blfolge_002/s01", "bl/blfolge_002/s02")


def kurz_fb_stroeme(s_std):
    return [s for s in s_std if s["name"] in KURZ_FB]


def b2_tafeln():
    rom = []
    for zl in open(ROMS["FORM_FILE"]):
        zl = zl.split("//")[0].strip()
        if zl:
            rom.append(int(zl, 16))
    gut = len(rom) == 144
    for form in (2, 3):
        lage, zeile = sf.FORMEN[form]
        N = len(lage)
        w = rom[16 * form: 16 * form + 1 + N] if gut else []
        gut = gut and w[0] == N == FB_N[form] and [v & 0xFF for v in w[1:]] == list(lage) == list(range(1, N + 1)) \
            and [(v >> 8) & 0xF for v in w[1:]] == list(zeile)
    txt = open(HUELLE).read()
    m = re.search(r"wire \[3:0\] fb_n = f3_r \? 4'd(\d+) : 4'd(\d+);", txt)
    nn = (int(m.group(2)), int(m.group(1))) if m else (-1, -1)
    merke("B2", "Formtafel 0x20 … 0x29, 0x30 … 0x34: Zahl, Lage n + 1 und Zeile n = schlitz_fest.FORMEN; fb_n in ng_rx_slot = N",
          gut and nn == (FB_N[2], FB_N[3]), "N = %d (Form 2), %d (Form 3)" % nn)
    merke("B2", "Rückstaugrenze der Formen 2/3 ist STAU der Form 0 (Naht §4.2)", STAU + 16 < RING_RESERVE
          and "wire spaet   = f1_r ? spaet1 : spaet0;" in txt, "STAU = %d Abtastwerte" % STAU)


def b3_vektoren():
    t0 = time.time()
    s_std, abw, (n_kette, kette_ok) = fb_std_stroeme()
    li = [x for s in s_std for x in s["slots"]]
    n_bl = sum(1 for s in s_std if s["name"].startswith("bl/bl_"))
    n_fo = len(s_std) - n_bl
    merke("B3", "Blocksatz (ng/tb/eq_demap/vek_c3 = schlitz_vektoren.py --block, Startwert 1): 34 Aufträge, 3 Folgen mit 19 Schritten",
          (n_bl, n_fo) == (34, 19), "%d bl, %d Schritte der Folgen (davon %d Steuerbereiche Form 1), %.1f s"
          % (n_bl, n_fo, sum(1 for x in li if x["form"] == 1), time.time() - t0))
    merke("B3", "Modell empfange_block (bzw. empfange_steuer) aus Strom und Kontext = Vektordateien je Auftrag (29 verglichen, 4 Eingang)",
          not abw and len(li) == 53, "%d Aufträge; Abweichungen: %s" % (len(li), "; ".join(abw[:5]) or "keine"))
    merke("B3", "Folgen: Kontext ein = Kontext aus des Vorgängers", kette_ok and n_kette == 16, "%d Übergänge" % n_kette)
    komb = sorted(set((x["form"], int(x["Z"]["vorw"][0])) for x in li if x["form"] != 1))
    merke("B3", "Blocksatz: Formen 2 und 3 je in beiden Zweigen; Nullstrom, „verloren“ und Vorwissen „Ablage 0“ kommen vor",
          komb == [(2, 0), (2, 1), (3, 0), (3, 1)] and any(int(x["Z"]["verloren"][0]) for x in li)
          and any(int(x["Z"]["PD"][0]) == 0 for x in li if x["form"] != 1),
          "Form/Zweig (1 = wiener): %s" % " ".join("%d/%d" % k for k in komb))
    t1 = time.time()
    s_we = wechsel_strom()
    fo = [x.get("form", 0) for x in s_we["slots"]]
    merke("B3", "Wechsel: zehn Aufträge unmittelbar hintereinander in einem Strom, je zwei aufeinanderfolgende mit verschiedener Form",
          len(fo) == 10 and all(a != b for a, b in zip(fo, fo[1:])) and set(fo) == {0, 1, 2, 3},
          "Formen %s, %d Abtastwerte, %.1f s" % (" ".join(str(f) for f in fo), len(s_we["sr"]), time.time() - t1))
    s_fe = fehler_fb_stroeme()
    s_st = stau_fb_strom()
    merke("B3", "Fehlerfälle Formen 2/3: verspäteter Auftrag (Fensterfehler), job_err (Stufe 15; Form 1 mit Maske 0), Rückstau an STAU",
          len(s_fe) == 3 and len(s_st[0]["slots"]) == 5, "Leser liest wieder ab n0 des Systemblocks + 500")
    return dict(std=s_std, nur=[s for s in s_std if s["name"].startswith("bl/bl_")], wechsel=[s_we], fehler=s_fe, stau=s_st)


# Name, Satz, Takte je Abtastwert (0 = 390/391), Störung (1 = Lader, CORDIC, Teiler; 2 = CORDIC und Teiler), Startwert, t0
LAEUFE_FB = [("bl_128", "bl", 128, 0, 41, (1 << 32) - 30000),
             ("bl_390", "bl", 0, 0, 42, 4711),
             ("bl_128_stoer", "blnur", 128, 1, 43, 777),
             ("bl_390_stoer", "bl", 0, 2, 44, (1 << 32) - 30000),
             ("wechsel_128", "wechsel", 128, 0, 45, 99),
             ("wechsel_390", "wechsel", 0, 0, 46, 31),
             ("fehler_fb_128", "fehler_fb", 128, 0, 47, 99),
             ("stau_fb_128", "stau_fb", 128, 0, 48, 99)]


def arten_fb():
    return ARTEN + (("Formen 1–3: Softwertstrom sw_w_en/sw_w_addr/sw_w_data an ng_sw_rx (240 bzw. 80·N Werte in der Folge des Modells)", 2),
                    ("Formen 1–3: sw_start mit sw_kenn/sw_maske im Takt von done, sw_ende nach der letzten Zelle, nichts an ng_softbuf", 2))


def b5_laeufe(exe, saetze):
    erg = {}
    for name, satz, cps, stoer, seed, t0 in LAEUFE_FB:
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, saetze[satz], aus, cps, stoer, seed, t0)
        erg[name] = (summe, os.path.join(aus, "sim.rpt"), sek)
        li = saetze[satz]["liste"]
        nfb = sum(1 for x in li if x.get("form") in (2, 3))
        nf1 = sum(1 for x in li if x.get("form") == 1)
        merke("B5", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Aufträge (%d der Formen 2/3, %d Steuerbereiche), %d Abtastwerte, cps %s%s, %s Werte verglichen, %s Fehler, "
              "%s Takte" % (sek, len(li), nfb, nf1, saetze[satz]["nstrom"], cps or "390/391",
                            {0: "", 1: ", Störung an Lader, CORDIC und Teiler", 2: ", Störung an CORDIC und Teiler"}[stoer],
                            zahl(summe, "werte")[0], zahl(summe, "fehler")[0], zahl(summe, "takte")[0]))
        ohne_form0 = nfb + nf1 == len(li)
        mit_fehler = any(x["erw"] for x in li)
        ohne_sw = all(x["erw"] for x in li if x.get("form"))
        for k, (text, immer) in enumerate(arten_fb()):
            c, f, s = zahl(summe, "k%d" % k)
            if (immer == 0 and not mit_fehler) or (ohne_form0 and k in OHNE_F1) or (ohne_sw and k in (27, 28)):
                continue
            merke("B5", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster in Schlitz %s" % s))
        ke_soll = sum(x["kette"] for x in li)
        if ke_soll:
            merke("B5", "%s: Kontext aus dem Prüfling (geschlossene Schleife)" % name, zahl(summe, "kette")[0] == ke_soll,
                  "%s von %d Folgeaufträgen" % (zahl(summe, "kette")[0], ke_soll))
        if stoer:
            fc, fd_, fl, cw = (zahl(summe, x)[0] or 0 for x in ("fremd_cordic", "fremd_div", "fremd_lader", "cq_warte"))
            merke("B5", "%s: fremde Auftraggeber wirksam (CORDIC, Teiler%s)" % (name, ", Lader" if stoer == 1 else ""),
                  fc > 0 and fd_ > 0 and cw > 0 and (stoer != 1 or fl > 0),
                  "CORDIC %d, Teiler %d, Lader %d; %d Takte Warten der eigenen CORDIC-Aufträge" % (fc, fd_, fl, cw))
        if mit_fehler:
            merke("B5", "%s: erwartete Fehler eingetreten (mess_fehl, Kontext zurückgesetzt, kein sw_start; job_err)" % name,
                  zahl(summe, "fehl_erw")[0] == sum(1 for x in li if x["erw"])
                  and zahl(summe, "slots")[0] == sum(1 for x in li if x["erw"] != 3)
                  and zahl(summe, "job_err")[0] == sum(1 for x in li if x["erw"] == 3),
                  "%s Aufträge mit erwartetem Fehler, %s mit Kontext aus, job_err %s-mal" % (
                      zahl(summe, "fehl_erw")[0], zahl(summe, "slots")[0], zahl(summe, "job_err")[0]))
    return erg


RPT_B = ["nr", "form", "vorw", "erw", "n", "job", "dth", "hg", "wdone", "eqacc", "ts0", "ldacc", "fftlast", "a", "kout", "done",
         "sw1", "swe", "dmf", "swe_done", "a_stau", "alter"]


def rpt_b_lesen(pfad):
    aus = []
    try:
        for zl in open(pfad):
            t = zl.split()
            if t and t[0] == "B":
                aus.append(dict(zip(RPT_B, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


def b6_zeit(erg, saetze):
    """Messungen der Formen 2/3 aus den Läufen: Takte je Auftrag (Tabelle), Prüfpunkte, Kennzahlen"""
    tab, kenn = [], {}
    for name, cps_txt, sym in (("bl_128", "128", SYM_MIN), ("bl_390", "390/391", 26554), ("bl_128_stoer", "128", SYM_MIN),
                               ("wechsel_128", "128", SYM_MIN), ("wechsel_390", "390/391", 26554)):
        z = [x for x in rpt_b_lesen(erg[name][1]) if x["erw"] == 0]
        if not z:
            merke("B6", "Zeitbericht %s vorhanden" % name, False)
            continue

        def zeile(text, sel, f):
            w = [f(x) for x in sel]
            if w:
                tab.append((name, text, min(w), max(w), len(w)))
        zeile("Auftrag an ng_eq angenommen (H fertig) nach T0", z, lambda x: x["eqacc"])
        zeile("Blocksymbol: Ladeauftrag angenommen nach TS (größter Wert je Auftrag)", z, lambda x: x["ldacc"])
        zeile("Blocksymbol: letzter FFT-Wert nach TS (größter Wert je Auftrag)", z, lambda x: x["fftlast"])
        for form in (2, 3):
            for vw, zw in ((1, "wiener"), (0, "dreh")):
                sel = [x for x in z if x["form"] == form and x["vorw"] == vw]
                zeile("Form %d %s: Steigung a nach TSL" % (form, zw), sel, lambda x: x["a"])
                zeile("Form %d %s: Kontext aus und Messwerte (kout_valid) nach TSL" % (form, zw), sel, lambda x: x["kout"])
                zeile("Form %d %s: sw_start (done von ng_eq) nach TSL" % (form, zw), sel, lambda x: x["done"])
                zeile("Form %d %s: sw_ende nach TSL" % (form, zw), sel, lambda x: x["swe"])
                zeile("Form %d %s: Demapper wieder frei nach TSL" % (form, zw), sel, lambda x: x["dmf"])
        zeile("erster Softwert nach sw_start", z, lambda x: x["sw1"] - x["done"])
        zeile("größtes Fensteralter beim Laden (Abtastwerte)", z, lambda x: x["alter"])
        gestoert = name.endswith("_stoer")
        fl = max(x["fftlast"] for x in z)
        merke("B6", "%s: jedes Blocksymbol ist vor dem nächsten Fenster verarbeitet (letzter FFT-Wert + 94 Takte D1 < Symbol; Naht §11 Y3)" % name,
              fl + 94 < sym, "letzter FFT-Wert höchstens %d Takte nach TS, Symbol %d Takte, Reserve %d%s"
              % (fl, sym, sym - fl - 94, " (mit fremden Aufträgen an Lader, CORDIC, Teiler)" if gestoert else ""))
        merke("B6", "%s: sw_ende genau 21 + 80·N Takte nach sw_start (Form 2: 741, Form 3: 341), erster Softwert nach 21" % name,
              all(x["swe_done"] == 21 + 80 * x["n"] and x["sw1"] - x["done"] == 21 for x in z), "%d Aufträge" % len(z))
        dk = [x["done"] - x["kout"] for x in z]
        merke("B6", "%s: sw_start kommt nach mess_valid/kout_valid desselben Auftrags (Naht §4.2)" % name, min(dk) > 0,
              "%d … %d Takte danach" % (min(dk), max(dk)))
        if not gestoert:
            texte, gut = [], True
            for form in (2, 3):
                sw = [x["swe"] for x in z if x["form"] == form]
                if sw:
                    gut &= max(sw) <= 1.05 * SWENDE_KOPF[form]
                    texte.append("Form %d %d … %d (Kopf %d, Naht §11 %s %d)" % (form, min(sw), max(sw), SWENDE_KOPF[form],
                                                                              "Y4" if form == 2 else "Y6", SWENDE_NAHT[form]))
            merke("B6", "%s: Takte je Auftrag – sw_ende nach TSL höchstens wie im Kopf von ng_rx_slot.v gerechnet (+ 5 %%)" % name,
                  gut and bool(texte), "; ".join(texte))
            al = max(x["alter"] for x in z)
            merke("B6", "%s: Fenster der Blocksymbole beim Laden frisch (Reserve des Ringpuffers %d)" % (name, RING_RESERVE),
                  al < 64, "größtes Fensteralter %d Abtastwerte" % al)
            kenn[name] = {f: (min(x["swe"] for x in z if x["form"] == f), max(x["swe"] for x in z if x["form"] == f),
                              max([x["done"] for x in z if x["form"] == f and x["vorw"]] or [0]),
                              max([x["done"] for x in z if x["form"] == f and not x["vorw"]] or [0]))
                          for f in (2, 3) if any(x["form"] == f for x in z)}
    za = [x for x in rpt_b_lesen(erg["stau_fb_128"][1]) if x["erw"] != 3]
    if za:
        merke("B6", "Rückstau Formen 2/3: Abbruch, sobald das Fenster des ersten Blocksymbols STAU = %d Abtastwerte alt ist; der "
              "Auftrag danach läuft bitgenau" % STAU, len(za) == 2 and za[0]["erw"] == 2 and za[0]["a_stau"] == STAU
              and za[1]["erw"] == 0 and za[1]["a_stau"] == -1, "Alter beim Abbruch %d Abtastwerte" % za[0]["a_stau"])
        kenn["stau"] = za[0]["a_stau"]
    else:
        merke("B6", "Zeitbericht stau_fb_128 vorhanden", False)
    zf = [x for x in rpt_b_lesen(erg["fehler_fb_128"][1]) if x["erw"] != 3]       # ohne den Auftrag mit job_err
    if zf:
        merke("B6", "Fensterfehler Formen 2/3 (Auftrag 215 Abtastwerte nach dem Referenzfenster): kein sw_start; der Auftrag danach bitgenau",
              len(zf) == 2 and zf[0]["erw"] == 1 and zf[1]["erw"] == 0, "größtes Fensteralter beim Laden %d Abtastwerte" % zf[0]["alter"])
    else:
        merke("B6", "Zeitbericht fehler_fb_128 vorhanden", False)
    return tab, kenn


MUTANTEN_FB = (
    # Name, Satz, alt, neu (ng_rx_slot.v)
    ("fb_fenster_tafel_wort", "kurz_fb", "wire [31:0]        fb_wort = form_rom[{3'b001, f3_r, sym_r + 4'd1}];",
     "wire [31:0]        fb_wort = form_rom[{3'b001, f3_r, sym_r}];"),
    ("fb_zahl_form3_wie_form2", "kurz_fb", "wire [3:0] fb_n = f3_r ? 4'd4 : 4'd9;", "wire [3:0] fb_n = 4'd9;"),
    ("fb_zahl_form2_wie_form3", "kurz_fb", "wire [3:0] fb_n = f3_r ? 4'd4 : 4'd9;", "wire [3:0] fb_n = 4'd4;"),
    ("fb_form_an_eq_wie_c2", "kurz_fb", ".job_form({fb_r, fb_r ? f3_r : f1_r}), .job_maske(msk_r),",
     ".job_form({1'b0, f1_r}), .job_maske(msk_r),"),
    ("fb_form3_an_eq_als_form2", "kurz_fb", ".job_form({fb_r, fb_r ? f3_r : f1_r}), .job_maske(msk_r),",
     ".job_form({fb_r, fb_r ? 1'b0 : f1_r}), .job_maske(msk_r),"),
    ("fb_sw_grenze_wie_form1", "kurz_fb", "dm_zl_r   <= eq_fb_r ? (eq_f3_r ? 10'd159 : 10'd359) : 10'd119;",
     "dm_zl_r   <= 10'd119;"),
    ("fb_sw_grenze_form3_wie_form2", "kurz_fb", "dm_zl_r   <= eq_fb_r ? (eq_f3_r ? 10'd159 : 10'd359) : 10'd119;",
     "dm_zl_r   <= eq_fb_r ? 10'd359 : 10'd119;"),
    ("fb_softwerte_in_den_puffer", "kurz_fb", "eq_f1_r   <= f1_r || fb_r;      // Formen 1, 2, 3: Softwerte an ng_sw_rx",
     "eq_f1_r   <= f1_r;"),
    ("fb_fensteralter_aus_wend", "kurz_fb", "wd_r <= rb_t_wr + ~(ftaf ? wlast_r : wend_r) + {31'd0, !ftaf};",
     "wd_r <= rb_t_wr + ~(f1_r ? wlast_r : wend_r) + {31'd0, !f1_r};"),
    ("fb_vorw_immer_0", "kurz_fb", "vorw_r      <= (ktx_n != 4'd0);", "vorw_r      <= 1'b0;"),
    ("fb_vorw_immer_1", "kurz_fb", "vorw_r      <= (ktx_n != 4'd0);", "vorw_r      <= 1'b1;"),
    ("fb_job_err_wie_c2", "kurz_fb", "wire job_gut   = (job_stufe != 4'd15) && !((job_form == 2'd1) && (job_maske == 3'd0));",
     "wire job_gut   = (job_stufe != 4'd15) && !job_form[1] && !((job_form == 2'd1) && (job_maske == 3'd0));"),
    ("fb_sw_start_trotz_fensterfehler", "fehler_fb", "assign sw_start  = e_done && eq_f1_r && !eq_drop_r;",
     "assign sw_start  = e_done && eq_f1_r;"),
    ("fb_softwerte_trotz_fensterfehler", "fehler_fb", "dm_sw_r   <= eq_f1_r && !eq_drop_r;", "dm_sw_r   <= eq_f1_r;"),
    ("fb_job_err_ohne_maske0", "fehler_fb", "wire job_gut   = (job_stufe != 4'd15) && !((job_form == 2'd1) && (job_maske == 3'd0));",
     "wire job_gut   = (job_stufe != 4'd15);"),
    ("fb_stau_grenze_der_form1", "stau_fb", "wire spaet   = f1_r ? spaet1 : spaet0;", "wire spaet   = (f1_r || fb_r) ? spaet1 : spaet0;"),
    ("fb_stau_ohne_abbruch", "stau_fb", "end else if (spaet && eq_pend_r) begin", "end else if (spaet && eq_pend_r && !fb_r) begin"),
)


def b7_mutanten(exe, saetze):
    ctl = {"kurz_fb": (128, 2, 51, 4242), "fehler_fb": (128, 0, 47, 99), "stau_fb": (128, 0, 48, 99)}
    for satz in ctl:
        rc, summe, sek = sim(exe, saetze[satz], os.path.join(B, satz + "_mut"), *ctl[satz]) if exe else (1, "", 0)
        merke("B7", "Kontrolllauf %s ohne Mutant besteht" % satz, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%d Aufträge, %s Werte, %s Fehler, %.0f s" % (len(saetze[satz]["liste"]), zahl(summe, "werte")[0], zahl(summe, "fehler")[0], sek))
    for name, satz, alt, neu in MUTANTEN_FB:
        txt = open(HUELLE).read()
        if txt.count(alt) != 1:
            merke("B7", "Mutant %s: Fundstelle eindeutig" % name, False, "%d Fundstellen" % txt.count(alt))
            continue
        mdir = os.path.join(B, "mut_" + name)
        os.makedirs(mdir, exist_ok=True)
        mq = os.path.join(mdir, os.path.basename(HUELLE))
        open(mq, "w").write(txt.replace(alt, neu))
        mexe, rc, sek = bau(os.path.join(mdir, "obj_dir"), os.path.join(mdir, "bau.log"), {HUELLE: mq})
        if mexe is None:
            merke("B7", "Mutant %s: Bau" % name, False, "rc=%d" % rc)
            continue
        rc2, summe, sek2 = sim(mexe, saetze[satz], mdir, *ctl[satz])
        merke("B7", "Mutant %s wird erkannt (Lauf %s)" % (name, satz), summe.startswith("NG_TB_SIM FAIL") or (rc2 != 0 and not summe),
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)


def fall_text_fb(x):
    k = x["ktx"]
    return "%-30s %s, Zweig %s, %s%s" % (
        x["name"], {2: "Systemblock (Form 2, N = 9)", 3: "Anfrage (Form 3, N = 4)"}[x["form"]],
        "?" if x["Z"] is None or "vorw" not in x["Z"] else ("wiener" if int(x["Z"]["vorw"][0]) else "dreh"),
        "Kontext aus dem Prüfling" if x["kette"] else ("ohne Vorwissen" if int(k.n[0]) == 0 else "Kontext n = %d aus der Datei" % int(k.n[0])),
        {0: "", 1: ", erwartet: Fensterfehler (Auftrag zu spät), kein sw_start", 2: ", erwartet: Rückstau (STAU), kein sw_start",
         3: ", erwartet: kein Ergebnis (job_err)"}[x["erw"]])


def fall_text_c3(x):
    return fall_text_fb(x) if x.get("form") in (2, 3) and x["erw"] != 3 else (
        "%-30s Form %d, Stufe %d, Maske %d, erwartet: kein Ergebnis (job_err)" % (x["name"], x.get("form", 0), x["nr"], x.get("maske", 0))
        if x["erw"] == 3 else (fall_text_f1(x) if x.get("form") == 1 else fall_text(x)))


def formb_saetze():
    v = b3_vektoren()
    return {"bl": schreibe_satz(os.path.join(B, "satz_bl"), v["std"]),
            "blnur": schreibe_satz(os.path.join(B, "satz_blnur"), v["nur"]),
            "wechsel": schreibe_satz(os.path.join(B, "satz_wechsel"), v["wechsel"]),
            "fehler_fb": schreibe_satz(os.path.join(B, "satz_fehler_fb"), v["fehler"]),
            "stau_fb": schreibe_satz(os.path.join(B, "satz_stau_fb"), v["stau"]),
            "kurz_fb": schreibe_satz(os.path.join(B, "satz_kurz_fb"), kurz_fb_stroeme(v["std"]))}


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
    pr = z.get("pruef", []) + z.get("pruef_mut", []) + z.get("pruef_f", []) + z.get("pruef_mutf", []) \
        + z.get("pruef_b", []) + z.get("pruef_mutb", [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    alt_ = [p for p in pr if p[0].startswith("K")]
    neu_ = [p for p in pr if not p[0].startswith("K") and not p[0].startswith("B")]
    c3_ = [p for p in pr if p[0].startswith("B")]
    zeilen = ["ng/tb/rx_slot – Prüfstand ng_rx_slot (ganzer Empfänger des HNAP-NG-Datenschlitzes, Abtaststrom → Softwerte)",
              "Stand %s; Aufruf in Teilen (je unter 600 s, nacheinander): %s" % (z.get("datum", "?"), AUFRUF),
              "Teile: teil1 (K1–K6) %s, teil2 (F2–F6, M2) %s, teil3 (K7) %s, teil4 (F7) %s, teil5 (B2–B6) %s, teil6 (B7) %s"
              % tuple(z.get("datum_" + x, "nicht gelaufen") for x in ("teil1", "teil2", "teil3", "teil4", "teil5", "teil6")),
              "Bestand Form 0 (K1 … K7, Stand M2: 283): %d Prüfpunkte, %d fehlgeschlagen; neu für C1 (F2 … F7 Form 1 "
              "„Steuerbereich“, M2 Vergleich mit dem Stand M2): %d Prüfpunkte, %d fehlgeschlagen"
              % (len(alt_), sum(1 for p in alt_ if not p[2]), len(neu_), sum(1 for p in neu_ if not p[2])),
              "neu für C3 (B2 … B7 Formen 2 „Systemblock“ und 3 „Anfrage“, Arbeitspaket C3.8): %d Prüfpunkte, %d fehlgeschlagen"
              % (len(c3_), sum(1 for p in c3_ if not p[2])),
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
    zeilen += ["", "Läufe der Form 1 (k27 Softwertstrom sw_w_*, k28 sw_start/sw_ende/Weiche)"]
    for name, s in z.get("laeufe_f1", {}).items():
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
    zeilen += ["", "Form 1: Zeiten je Abschnitt (Takte bei 100 MHz bzw. Abtastwerte; T0 = Fenster der SREF vollständig (smp_stb "
               "des Werts n0 + 65), TS2 = Fenster von SE2 vollständig (n0 + 133); kleinster … größter Wert über die "
               "Steuerbereiche ohne erwarteten Fehler)"]
    for name, text, a, b_, nn in z.get("zeit_f1", []):
        zeilen.append("  %-10s %-70s %7d … %7d  (%d Steuerbereiche)" % (name, text, a, b_, nn))
    zeilen += ["", "Form 1: Kennzahlen"]
    zeilen += ["  " + x for x in z.get("kenn_f1", [])]
    zeilen += ["", "Läufe der Formen 2 und 3"]
    for name, s in z.get("laeufe_fb", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Formen 2 und 3: Takte je Auftrag (bei 100 MHz; T0 = Fenster der Referenz vollständig (smp_stb des Werts "
               "n0 + 65), TS = Fenster eines Blocksymbols (n0 + 68·(n + 1) + 65), TSL = das letzte; kleinster … größter "
               "Wert über die Aufträge ohne erwarteten Fehler)"]
    for name, text, a, b_, nn in z.get("zeit_fb", []):
        zeilen.append("  %-13s %-74s %7d … %7d  (%d Aufträge)" % (name, text, a, b_, nn))
    zeilen += ["", "Formen 2 und 3: Kennzahlen"]
    zeilen += ["  " + x for x in z.get("kenn_fb", [])]
    zeilen += ["", "Fälle der Formen 2 und 3 (Läufe bl_*; Reihenfolge im Strom)"]
    zeilen += ["  " + x for x in z.get("faelle_fb", [])]
    zeilen += ["", "Wechsel, Fehlerfälle und Rückstau der Formen 2 und 3 (Läufe wechsel_*, fehler_fb_128, stau_fb_128)"]
    zeilen += ["  " + x for x in z.get("faelle_fb2", [])]
    zeilen += ["", "Fälle der Form 1 (Läufe f1_*; Reihenfolge im Strom)"]
    zeilen += ["  " + x for x in z.get("faelle_f1", [])]
    zeilen += ["", "Dauerlauf (Läufe dauer_*; Reihenfolge im Strom)"]
    zeilen += ["  " + x for x in z.get("faelle_dauer", [])]
    zeilen += ["", "Fehlerfälle der Form 1 (Läufe fehler_f1_128, stau_f1_128, stau_knapp_128)"]
    zeilen += ["  " + x for x in z.get("faelle_fehler_f1", [])]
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
    shutil.rmtree(VEK1, ignore_errors=True)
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
         3: ", erwartet: kein Ergebnis (Reset im Schlitz bzw. Stufe 15)",
         4: ", erwartet: Reset nach dem Commit, Bank verworfen"}[x["erw"]])


def fall_text_f1(x):
    k = x["ktx"]
    return "%-26s Steuerbereich Maske %d (%s), Zweig %s, %s%s" % (
        x["name"], x["maske"], {7: "K0", 3: "KU", 4: "KT"}.get(x["maske"], "andere"),
        "?" if x["Z"] is None else ("wiener" if int(x["Z"]["vorw"][0]) else "dreh"),
        "Kontext aus dem Prüfling" if x["kette"] else ("ohne Vorwissen" if int(k.n[0]) == 0 else "Kontext n = %d aus der Datei" % int(k.n[0])),
        {0: "", 1: ", erwartet: Fensterfehler (Auftrag zu spät), kein sw_start", 2: ", erwartet: Rückstau (STAU_F1), kein sw_start"}[x["erw"]])


def form0_saetze():
    s_std, s_zus, s_nb, s_fe, s_rs, s_rl, s_rv, s_c4 = k3_vektoren()
    return {"haupt": schreibe_satz(os.path.join(B, "satz_haupt"), s_std + s_zus + s_nb),
            "fehler": schreibe_satz(os.path.join(B, "satz_fehler"), s_fe),
            "reset": schreibe_satz(os.path.join(B, "satz_reset"), s_rs),
            "reset_lesen": schreibe_satz(os.path.join(B, "satz_reset_lesen"), s_rl),
            "reset_voll": schreibe_satz(os.path.join(B, "satz_reset_voll"), s_rv),
            "kurz": schreibe_satz(os.path.join(B, "satz_kurz"), kurz_stroeme(s_std, s_zus, s_nb)),
            "c4": schreibe_satz(os.path.join(B, "satz_c4"), s_c4 + [s for s in s_std if s["name"].startswith("std/rx_")][:8]
                                + [s for s in s_fe if s["name"] == "spaet"]),
            "nref": schreibe_satz(os.path.join(B, "satz_nref"), nref_stroeme(s_std)[0])}


def form1_saetze():
    v = f3_vektoren()
    return {"f1": schreibe_satz(os.path.join(B, "satz_f1"), v["std"]),
            "dauer": schreibe_satz(os.path.join(B, "satz_dauer"), v["dauer"]),
            "fehler_f1": schreibe_satz(os.path.join(B, "satz_fehler_f1"), v["fehler"]),
            "stau_f1": schreibe_satz(os.path.join(B, "satz_stau_f1"), v["stau"]),
            "stau_knapp": schreibe_satz(os.path.join(B, "satz_stau_knapp"), v["knapp"]),
            "kurz_f1": schreibe_satz(os.path.join(B, "satz_kurz_f1"), kurz_f1_stroeme(v["std"]))}


def stau_suche(a, b):
    """Hilfe zum Einstellen von STAU_AB: Leserpause bis n0 der SREF + k für k = a … b − 1; je Lauf die Zeile F des
    Steuerbereichs (erwartet wird „kein Abbruch“, ein Abbruch zeigt sich als a_stau ≥ 0)"""
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
    for k in range(a, b):
        satz = schreibe_satz(os.path.join(B, "satz_stau_suche"), stau_f1_strom(k, 0))
        rc, summe, sek = sim(exe, satz, os.path.join(B, "stau_suche"), 128, 0, 28, 99)
        z = rpt_f_lesen(os.path.join(B, "stau_suche", "sim.rpt"))
        print("lesestart n0 + %d: %s; eqacc %s, Alter SE0 beim Laden %s, Alter beim Abbruch %s" % (
            k, summe.split(" werte")[0], z[0]["eqacc"] if z else "?", z[0]["alt0"] if z else "?", z[0]["a_stau"] if z else "?"), flush=True)
    aufraeumen()


def main():
    os.makedirs(LOG, exist_ok=True)
    z = zustand_lies()
    a = sys.argv[1:]
    if "--bericht" in a:                             # ergebnis.txt aus dem gespeicherten Zustand neu schreiben
        print(schreibe_ergebnis(z))
        return 0
    if "--synth" in a or "--synth-physopt" in a:
        if "--synth" in a:
            z["synth"] = synth()
        else:
            z["synth_physopt"] = synth("physopt")
        json.dump(z, open(ZUSTAND, "w"), indent=1)
        print(schreibe_ergebnis(z))
        return 0
    if "--stau-suche" in a:
        i = a.index("--stau-suche")
        stau_suche(int(a[i + 1]), int(a[i + 2]))
        return 0
    teile = [x for x in ("teil1", "teil2", "teil3", "teil4", "teil5", "teil6") if "--" + x in a]
    if not teile:
        teile = ["teil1", "teil2", "teil5"] if "--ohne-mutanten" in a else ["teil1", "teil2", "teil3", "teil4", "teil5", "teil6"]
    jetzt = lambda: datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    exe = None

    def bauen(zaehlen):
        e, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
        if zaehlen:
            merke("K4", "Verilator-Bau tb_rx_slot", e is not None, "rc=%d, %.0f s" % (rc, sek))
        return e
    saetze = None
    if "teil1" in teile:
        # ------------------------------------------------ Teil 1: Bestand K1 … K6 (Form 0)
        del pruef[:]
        k1_lint()
        k2_tafeln()
        saetze = form0_saetze()
        exe = bauen(True)
        laeufe, tab, vertraege = {}, [], []
        if exe:
            erg = k5_laeufe(exe, saetze)
            laeufe = {k: v[0] for k, v in erg.items()}
            tab, vertraege = k6_zeit(erg, saetze)
            k5_c4(exe, saetze["c4"])
            k5_nref(exe, saetze["nref"])
        z.update(datum=jetzt(), datum_teil1=jetzt(), pruef=list(pruef), laeufe=laeufe, zeit=tab,
                 vertraege=vertraege, faelle=["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["haupt"]["liste"])],
                 faelle_fehler=["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["fehler"]["liste"])]
                 + ["Reset-Lauf (Reset beim Abtastwert %d des Stroms):" % saetze["reset"]["rstidx"]]
                 + ["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["reset"]["liste"])]
                 + ["Reset nach dem Commit (Läufe reset_lesen_128, reset_voll_128; Reset beim Abtastwert %d, Leserpause %s):"
                    % (saetze["reset_voll"]["rstidx"], saetze["reset_voll"]["pause"])]
                 + ["%3d %s" % (i, fall_text(x)) for i, x in enumerate(saetze["reset_voll"]["liste"])])
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    if "teil3" in teile:
        # ------------------------------------------------ Teil 3: Mutanten des Bestands K7
        if saetze is None:
            saetze = form0_saetze()
        del pruef[:]
        if exe is None:
            exe = bauen(False)
        k7_mutanten(exe, saetze)
        z.update(datum=jetzt(), datum_teil3=jetzt(), pruef_mut=list(pruef))
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    s1 = None
    if "teil2" in teile:
        # ------------------------------------------------ Teil 2: Form 1 (F2 … F6) und Vergleich mit dem Stand M2
        del pruef[:]
        f2_tafeln()
        s1 = form1_saetze()
        if exe is None:
            exe = bauen(False)
        merke("F5", "Verilator-Bau tb_rx_slot (mit FORM_FILE)", exe is not None)
        laeufe1, tab1, kenn = {}, [], {}
        if exe:
            erg1 = f5_laeufe(exe, s1)
            laeufe1 = {k: v[0] for k, v in erg1.items()}
            tab1, kenn = f6_zeit(erg1, s1)
        m2_vergleich(z)
        kz = []
        for name in ("f1_128", "f1_390", "dauer_128", "dauer_390"):
            if name in kenn:
                v = kenn[name]
                kz.append("%s: Alter des SE0-Fensters beim Ladeauftrag %d … %d Abtastwerte; sw_ende %d … %d Takte nach dem "
                          "Ende des SE2-Fensters" % (name, v["alt0"][0], v["alt0"][1], v["swe"][0], v["swe"][1])
                          + ("" if "swe_w" not in v else " (wiener ≤ %d, dreh ≤ %d); Klasse KU: sw_ende ≤ %d Takte nach T0; "
                             "Auftrag an ng_eq %d … %d Takte nach T0" % (v["swe_w"], v["swe_d"], v["ku"], v["eq"][0], v["eq"][1])))
        if "stau" in kenn:
            kz.append("Rückstau: Abbruch bei Fensteralter %d (STAU_F1 = %d); knapp darunter wird SE0 mit Alter %d noch "
                      "vollständig geladen" % (kenn["stau"]["abbruch"], STAU_F1, kenn["stau"]["knapp"]))
        z.update(datum=jetzt(), datum_teil2=jetzt(), pruef_f=list(pruef), laeufe_f1=laeufe1, zeit_f1=tab1, kenn_f1=kz,
                 faelle_f1=["%3d %s" % (i, fall_text_f1(x)) for i, x in enumerate(s1["f1"]["liste"])],
                 faelle_dauer=["%3d %s" % (i, fall_text_f1(x) if x.get("form") else fall_text(x))
                               for i, x in enumerate(s1["dauer"]["liste"])],
                 faelle_fehler_f1=["%s %d %s" % (n_, i, fall_text_f1(x) if x.get("form") else fall_text(x))
                                   for n_ in ("fehler_f1", "stau_f1", "stau_knapp") for i, x in enumerate(s1[n_]["liste"])])
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    if "teil4" in teile:
        # ------------------------------------------------ Teil 4: Mutanten der Form 1 (F7)
        if s1 is None:
            s1 = form1_saetze()
        del pruef[:]
        if exe is None:
            exe = bauen(False)
        f7_mutanten(exe, s1)
        z.update(datum=jetzt(), datum_teil4=jetzt(), pruef_mutf=list(pruef))
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    sb = None
    if "teil5" in teile:
        # ------------------------------------------------ Teil 5: Formen 2 und 3 (B2 … B6)
        del pruef[:]
        b2_tafeln()
        sb = formb_saetze()
        if exe is None:
            exe = bauen(False)
        merke("B5", "Verilator-Bau tb_rx_slot", exe is not None)
        laeufe2, tab2, kenn2 = {}, [], {}
        if exe:
            erg2 = b5_laeufe(exe, sb)
            laeufe2 = {k: v[0] for k, v in erg2.items()}
            tab2, kenn2 = b6_zeit(erg2, sb)
        kz = []
        for name in ("bl_128", "bl_390", "wechsel_128", "wechsel_390"):
            for form in (2, 3):
                if form in kenn2.get(name, {}):
                    v = kenn2[name][form]
                    kz.append("%s, Form %d: sw_ende %d … %d Takte nach TSL (Kopf von ng_rx_slot.v: %d, Naht §11: %d); "
                              "sw_start höchstens %d (wiener) bzw. %d (dreh)" % (name, form, v[0], v[1], SWENDE_KOPF[form],
                                                                                 SWENDE_NAHT[form], v[2], v[3]))
        if "stau" in kenn2:
            kz.append("Rückstau: Abbruch bei Fensteralter %d (STAU = %d)" % (kenn2["stau"], STAU))
        z.update(datum=jetzt(), datum_teil5=jetzt(), pruef_b=list(pruef), laeufe_fb=laeufe2, zeit_fb=tab2, kenn_fb=kz,
                 faelle_fb=["%3d %s" % (i, fall_text_c3(x)) for i, x in enumerate(sb["bl"]["liste"])],
                 faelle_fb2=["%s %d %s" % (n_, i, fall_text_c3(x))
                             for n_ in ("wechsel", "fehler_fb", "stau_fb") for i, x in enumerate(sb[n_]["liste"])])
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    if "teil6" in teile:
        # ------------------------------------------------ Teil 6: Mutanten der Formen 2/3 (B7)
        if sb is None:
            sb = formb_saetze()
        del pruef[:]
        if exe is None:
            exe = bauen(False)
        b7_mutanten(exe, sb)
        z.update(datum=jetzt(), datum_teil6=jetzt(), pruef_mutb=list(pruef))
        json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
