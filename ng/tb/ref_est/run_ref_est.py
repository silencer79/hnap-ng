#!/usr/bin/env python3
"""run_ref_est.py – Prüfstand des Referenzschätzers und Kanalfilters des HNAP-NG-Empfängers
(ng/rtl/ng_ref_est.v: R2–R7 und Kontextfilter K; ng/rtl/ng_wiener.v: R8). Unverändert aus fpga/rtl eingebunden:
hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco), hnap_fft64, hnap_cordic.

Aufruf (schwere Läufe nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ref_est all
      (= python3 ng/tb/ref_est/run_ref_est.py; Verilator mit -j 4, Läufe nacheinander, danach Mutanten)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ref_est synth
      (= run_ref_est.py --synth: Vivado 2022.2 out of context, ng_ref_est und ng_wiener je für sich, Synthese +
       Implementierung bei 10 ns; trägt das Ergebnis in den Abschnitt „Synthese" von ergebnis.txt ein)
  python3 run_ref_est.py --ohne-mutanten   lässt K7 weg

Sollwerte: ausschließlich aus dem Festkommamodell ng/sim/schlitz_fest.py. Die Fälle schreibt
ng/sim/schlitz_vektoren.py (standardsatz mit Startwert 1 und empfaenger_fall für die Zusatzfälle); dieses Skript liest
jeden Fall zurück, rechnet ihn mit schlitz_fest.empfange neu (bis E1, damit die Steigung a und der Kontext aus
feststehen), prüft, dass die Dateien dem Modell entsprechen, und schreibt die Sollwerte der Läufe.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall je neues Modul: Rückgabe 0 und keine Meldung
  K2  Tafeln und Konstanten: schlitz_rom.py --pruefe; localparam GROB_SCHWELLE, KF68, CW0–2 = schlitz_konst.hex = Modell;
      schlitz_ref/vt/v/w64.hex wie im RTL gelesen = Modelltafeln; Rampenindizes und SHTAB wie im RTL = Modell
  K3  Vektoren: Standardsatz (45 Empfängerfälle, 5 Folgen mit 38 Schlitzen) = ergebnis/schlitz_fest_vektoren.log;
      Zusatzfälle (Eckwert Hg = +2^17, Sättigung von nnA und hgA, negatives de, verloren, sh = 0, Steigung a am Rand);
      jeder Schlitz aus seinen Dateien mit dem Modell neu gerechnet = Dateien; Kontextkette der Folgen;
      C4-Zusatzsatz vek_c4 (schlitz_vektoren.py --c4: getrennter Kontext m/tau, Zeitlagewächter); in allen Fällen
      verglichen: pus, sprung (bei hg_valid), kout_m, kout_tau (Soll-Worte 35 … 38)
  K4  Verilator-Bau tb_ref_est.v
  K5  Läufe (LAEUFE): Summenzeile PASS und je Vergleichsart 0 Fehler
  K6  Zeit: Takte je Schritt aus dem Lauf ohne Störung; Referenzsymbol gesamt (Fenster vollständig → H fertig) < 8 704
  K7  Mutanten: der Lauf „kurz" muss jeden als FAIL melden
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT ref_est PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, alle Dateien über 1 MB in build/.
"""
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
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
FPGA = os.path.abspath(os.path.join(NG, "..", "fpga"))
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ZUSTAND = os.path.join(B, "zustand.json")
TB = os.path.join(HERE, "tb_ref_est.v")
MODULE = ["ng_ref_est", "ng_wiener"]
NEU = [os.path.join(RTL, m + ".v") for m in MODULE]
BESTAND = [os.path.join(FPGA, "rtl", m + ".v") for m in ("hnap_rx_ringbuf", "hnap_rx_load", "hnap_nco", "hnap_fft64",
                                                        "hnap_cordic")]
ROMS = {"SIN_FILE": os.path.join(FPGA, "rtl", "rom", "sin1024.hex"),
        "TW_FILE": os.path.join(FPGA, "rtl", "rom", "twiddle64.hex"),
        "REF_FILE": os.path.join(ROM, "schlitz_ref.hex"), "VT_FILE": os.path.join(ROM, "schlitz_vt.hex"),
        "V_FILE": os.path.join(ROM, "schlitz_v.hex"), "W64_FILE": os.path.join(ROM, "schlitz_w64.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ref_est all"
AUFRUF_SYNTH = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ref_est synth"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM_MIN = 68 * CPS_MIN             # 8 704 Takte: kleinste Symbolzeit
PAPIER_REF = 2760                  # ng/fpga/schlitz_architektur.md:8 (Schätzung „Referenzsymbol ≈ 2 760 Takte")
JOBS = 4
NS = 824                           # Worte je Soll-Datensatz (tb_ref_est.v)
O_ROH, O_FFT, O_Y0, O_HG, O_HGM, O_HGP, O_HP, O_H, O_GK, O_GS, O_KHG = 40, 168, 296, 384, 428, 472, 516, 604, 692, 736, 780
SKALARE = ["kor_r", "kor_i", "cm_r", "cm_i", "p_c", "dtheta", "cf_r", "cf_i", "p_g", "verloren", "PG", "PU", "ct_r",
           "ct_i", "p_t", "tau8", "sh", "p_d", "dr_r", "dr_i", "nn", "PH", "mh", "mn", "vn", "wahl"]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import schlitz_fest as sf         # noqa: E402
import schlitz_vektoren as sv     # noqa: E402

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


# Kontext aus: seit 2026-11-27 sättigt das Modell hg' selbst auf s18 (schlitz_fest.py „Kontext aus", gleiche Stelle wie
# kout_hg in ng_ref_est.v). Die früheren Hilfen w18/sat18/ktx_sat18 (Umlauf der Kontextdatei nachbilden, Sättigung im
# Prüfstand) sind entfallen: Kontextdatei, Kontextkette und Sollwert kout_hg kommen unverändert aus dem Modell.


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for m in MODULE:
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", m, os.path.join(RTL, m + ".v")],
                          os.path.join(LOG, "lint_%s.log" % m))
        merke("K1", "lint %s (verilator -Wall)" % m, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def rampe_g_rtl(j):
    """Nachbildung der Verilog-Funktion rampe_g in ng_wiener.v (6-bit-Arithmetik)"""
    k = (42 + 2 * j) & 63 if j < 11 else (2 * j - 20) & 63
    return (k + ((k & 31) << 1)) & 63


def rampe_t_rtl(i):
    k = (i - 22) & 63 if i < 22 else (i - 21) & 63
    return (k + ((k & 31) << 1)) & 63


def shtab_rtl(n):
    return 0 if n == 0 else 1 if n == 1 else 2 if n <= 4 else 3


def k2_tafeln():
    rc, aus, _ = lauf([sys.executable, os.path.join(RTL, "gen", "schlitz_rom.py"), "--pruefe"],
                      os.path.join(LOG, "schlitz_rom_pruefe.log"))
    merke("K2", "schlitz_rom.py --pruefe", rc == 0 and "PRUEFUNG BESTANDEN" in aus, "rc=%d" % rc)
    konst = {}
    for z in open(os.path.join(ROM, "schlitz_konst.hex")):
        m = re.match(r"([0-9A-F]+) // (.*) = (-?\d+)", z.strip())
        if m:
            konst[m.group(2)] = int(m.group(3))
    txt = open(os.path.join(RTL, "ng_ref_est.v")).read()

    def lp(name):
        m = re.search(r"localparam\s+(?:signed\s+)?\[[^\]]*\]\s+%s\s*=\s*\d+'s?d(\d+)" % name, txt)
        return int(m.group(1)) if m else None
    rtl = [lp("GROB_SCHWELLE"), lp("KF68"), lp("CW0"), lp("CW1"), lp("CW2")]
    kon = [konst.get("GROB_SCHWELLE"), konst.get("KF68"), konst.get("CW 0"), konst.get("CW 1"), konst.get("CW 2")]
    mod = [sf.GROB_SCHWELLE, sf.KF68] + list(sf.CW)
    merke("K2", "localparam GROB_SCHWELLE, KF68, CW0–2 = schlitz_konst.hex = Modell", rtl == kon == mod,
          "RTL %s / Datei %s / Modell %s" % (rtl, kon, mod))
    ref = lies_rom(ROMS["REF_FILE"])
    vt = lies_rom(ROMS["VT_FILE"])
    v = [vz(x, 12) for x in lies_rom(ROMS["V_FILE"])]
    w = lies_rom(ROMS["W64_FILE"])
    vm = sf.v_tabelle(sf.FEST.f_v, sf.FEST.w_v)
    ok_ref = len(ref) == 22 and all(((r & 1) != 0) == (a < 0) and ((r & 2) != 0) == (b < 0)
                                    for r, a, b in zip(ref, sf.REF_A, sf.REF_B))
    ok_vt = len(vt) == 64 and all(vt[(s << 4) | n] == sf.VT[s][n] for s in range(4) for n in range(16))
    # V wie in ng_wiener gelesen: Zeile i < 22 vorwärts, i ≥ 22 rückwärts ab 484·w + 483
    ok_v = len(v) == 1936
    for wa in range(4):
        for i in range(44):
            for j in range(22):
                adr = 484 * wa + (22 * i + j if i < 22 else 483 - (22 * (i - 22) + j))
                ok_v &= v[adr] == vm[wa][i][j]
    ok_w = len(w) == 64 and all(vz(x >> 18, 18) == sf.W64_R[n] and vz(x & 0x3FFFF, 18) == sf.W64_I[n] for n, x in enumerate(w))
    ok_r = (all(rampe_g_rtl(j) == sf.RAMPE_G[j] for j in range(22)) and all(rampe_t_rtl(i) == sf.RAMPE_T[i] for i in range(44))
            and all(shtab_rtl(n) == sf.SHTAB[n] for n in range(16)))
    merke("K2", "Tafeln ref/vt/v/w64 wie im RTL gelesen = Modell", ok_ref and ok_vt and ok_v and ok_w,
          "22 / 64 / 1936 (44 × 22 × 4 mit Spiegeladresse) / 64 Worte")
    merke("K2", "Rampenindizes (rampe_g, rampe_t) und SHTAB wie im RTL = Modell", ok_r, "22 + 44 + 16 Werte")
    for k, p in ROMS.items():
        if not os.path.isfile(p):
            merke("K2", "ROM-Datei %s vorhanden" % k, False, p)


# ---------------------------------------------------------------------------------------------------- K3 Vektoren
def zusatzfaelle(ordner):
    """Eigene Fälle über schlitz_vektoren.empfaenger_fall (Sollwerte aus schlitz_fest). → Liste (Ordner, a, Text)"""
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
    # Z0: Ton auf Träger −16 (REF_3 = −1 + j), Phase 135° am FFT-Ausgang → Y0 = (−2^17, 2^17 − 1), Hg_r = +2^17;
    #     zweiter Ton auf dem Nachbarträger −14, damit der Eckwert in ct auch mit einem Faktor ≠ 0 vorkommt;
    #     t0 so, dass das Fenster den 32-bit-Umlauf überdeckt
    n0, L, k, A = 40, 1100, -16, 20000.0
    t = np.arange(L)
    x = A * np.exp(1j * (2 * np.pi * k * t / 64.0 + 0.75 * np.pi - 2 * np.pi * k * (n0 + 2) / 64.0))
    x += 3000.0 * np.exp(1j * (2 * np.pi * (k + 2) * t / 64.0 + 0.3))
    sr = np.clip(np.round(x.real), -32768, 32767).astype(np.int64)
    si = np.clip(np.round(x.imag), -32768, 32767).astype(np.int64)
    d = os.path.join(ordner, "zusatz_000")
    Z = sv.empfaenger_fall(d, 2, sr, si, n0, sf.Kontext(1), {}, None, (1 << 32) - 50)
    ecke = int((Z["Hg_r"] == (1 << 17)).sum() + (Z["Hg_i"] == (1 << 17)).sum())
    # Kontext aus an den Eckstellen: hg = Hg = +2^17 (Anfangsschlitz), hg' im Kontext = 2^17 − 1 (Sättigung im Modell;
    # das RTL muss über kout_hg dasselbe liefern - Vergleich im Lauf)
    eck = (Z["hg_r"][0] == (1 << 17), Z["hg_i"][0] == (1 << 17))
    ksat = int((Z["ktx"].hgr[0][eck[0]] == (1 << 17) - 1).sum() + (Z["ktx"].hgi[0][eck[1]] == (1 << 17) - 1).sum())
    aus.append((d, None, "Ton Träger −16, Y0 gesättigt, Hg = +2^17 an %d Stellen, hg = +2^17 an %d, im Kontext "
                         "hg' = 2^17 − 1 an %d, Fenster über den 32-bit-Umlauf" % (ecke, int(eck[0].sum() + eck[1].sum()),
                                                                                ksat)))
    # Z1: derselbe Strom mit dem Kontext aus von Z0 (hg' gesättigt auf s18, wie ihn Modell und Kontextspeicher
    #     weitergeben), Mittelung
    k1 = Z["ktx"].kopie()
    d = os.path.join(ordner, "zusatz_001")
    Z = sv.empfaenger_fall(d, 2, sr, si, n0, k1, {"sh_max": 2}, None, 7)
    ecke = int((np.abs(Z["hg_r"]) >= (1 << 17)).sum() + (np.abs(Z["hg_i"]) >= (1 << 17)).sum())
    aus.append((d, None, "Z0 mit Kontext aus von Z0 (n = 1, Mittelung, sh = 1); |hg| = 2^17 an %d Stellen" % ecke))
    # Z2: Signal 30 dB unter Nennpegel (e_ref > ktx_e): nnA und hgA sättigen; Grobaufsicht mit cf am Rand
    bits, sr, si, n0 = sv.kette(rng, 7, 20.0, -30.0, 0, 150.0, None, 33)
    hr, hi = zuf_hg()
    k2 = ktx(4, hz(150.0), 0, (1 << 39) + 12345, -(1 << 23), (1 << 23) - 1, hr, hi)
    d = os.path.join(ordner, "zusatz_002")
    Z = sv.empfaenger_fall(d, 7, sr, si, n0, k2, {"sh_max": 3}, bits, 0)
    aus.append((d, None, "Pegel −30 dB, ktx n 4, e 0, nn 2^39 + 12345, cf am Rand: e_ref %d, nn' %d, verloren %d"
                % (Z["e"][0, 0], Z["ktx"].nn[0], Z["verloren"][0])))
    # Z3: negatives de (ktx_e 14, e_ref 0), nn = 2^40 − 1, n = 15, sh_max 3
    bits, sr, si, n0 = sv.kette(rng, 10, 22.0, 0.0, 0, -200.0, None, 12)
    hr, hi = zuf_hg()
    k3 = ktx(15, hz(-200.0), 14, (1 << 40) - 1, 1234, -4321, hr, hi)
    d = os.path.join(ordner, "zusatz_003")
    Z = sv.empfaenger_fall(d, 10, sr, si, n0, k3, {"sh_max": 3}, bits, 0)
    aus.append((d, None, "de = %d (ktx_e 14), nn 2^40 − 1, n 15, sh_max 3" % (Z["e"][0, 0] - 14)))
    # Z4: Grobaufsicht schlägt an (cf = −2^23 gegen positive Korrelation)
    bits, sr, si, n0 = sv.kette(rng, 2, 15.0, 0.0, 0, 50.0, None, 20)
    k4 = ktx(2, hz(50.0), 0, 10 ** 9, -(1 << 23), 0, np.zeros(sf.NG), np.zeros(sf.NG))
    d = os.path.join(ordner, "zusatz_004")
    Z = sv.empfaenger_fall(d, 2, sr, si, n0, k4, {}, bits, 0)
    aus.append((d, None, "cf = −2^23: verloren %d, Kontext aus n %d dtheta %d" % (Z["verloren"][0], Z["ktx"].n[0], Z["ktx"].dtheta[0])))
    # Z5: sh_max = 0 (Gewicht 1, hg = Hg über den K-Weg)
    bits, sr, si, n0 = sv.kette(rng, 12, 28.0, 0.0, 0, 80.0, None, 9)
    hr, hi = zuf_hg()
    k5 = ktx(5, hz(80.0), 0, 3 * 10 ** 9, 5000, 6000, hr, hi)
    d = os.path.join(ordner, "zusatz_005")
    Z = sv.empfaenger_fall(d, 12, sr, si, n0, k5, {"sh_max": 0}, bits, 0)
    aus.append((d, None, "sh_max 0, n 5: sh %d" % Z["sh"][0]))
    # Z6, Z7: Steigung a am Rand (a ist Eingang aus E1; Sollwert nach schlitz_fest.py Zeile „k2.dtheta = …")
    for nr_z, (n, a) in enumerate(((7, -(1 << 17)), (1, (1 << 17) - 1))):
        bits, sr, si, n0 = sv.kette(rng, 5, 18.0, 0.0, 0, -120.0, None, 15)
        hr, hi = zuf_hg()
        kk = ktx(n, hz(-120.0), 0, 2 * 10 ** 9, 100, -100, hr, hi)
        d = os.path.join(ordner, "zusatz_%03d" % (6 + nr_z))
        Z = sv.empfaenger_fall(d, 5, sr, si, n0, kk, {"sh_max": 3}, bits, 0)
        aus.append((d, a, "Steigung a = %d statt %d (n %d, sh %d)" % (a, Z["a"][0], n, Z["sh"][0])))
    # Z8 … Z11: Grobaufsicht genau an der Schwelle (verloren = |p_g| > GROB_SCHWELLE): p_g = ±61 681 gibt verloren 0,
    #     ±61 682 gibt verloren 1. cf ein ist so gewählt, dass cf' = cf + rshr(cm − cf, 2) die gewünschte Phase hat
    #     (Bauart aus ng/tb/gp_schlitz/gp_faelle.py). Zähler n = 15 bzw. 3: bei n = 15 muss n' auf 15 stehen bleiben.
    bits, sr, si, n0 = sv.kette(rng, 2, 25.0, 0.0, 0, 300.0, None, 11)
    Z0 = sf.empfange(sr[None], si[None], n0, 2, sf.Kontext(1), bis="E1")
    for nr_z, (ziel, n) in enumerate(((sf.GROB_SCHWELLE, 15), (-sf.GROB_SCHWELLE, 3), (sf.GROB_SCHWELLE + 1, 3),
                                      (-sf.GROB_SCHWELLE - 1, 15))):
        kk = Z0["ktx"].kopie()
        kk.n[0] = n
        Zt = sf.empfange(sr[None], si[None], n0, 2, kk, bis="E1")
        tr, ti = grob_ziel(ziel)
        kk.cfr[0], kk.cfi[0] = cf_fuer(tr, int(Zt["cm_r"][0])), cf_fuer(ti, int(Zt["cm_i"][0]))
        d = os.path.join(ordner, "zusatz_%03d" % (8 + nr_z))
        Z = sv.empfaenger_fall(d, 2, sr, si, n0, kk, {}, bits, 0)
        aus.append((d, None, "Grobaufsicht an der Schwelle: p_g %d (Ziel %d), verloren %d, n %d → n' %d"
                    % (Z["p_g"][0], ziel, Z["verloren"][0], n, Z["ktx"].n[0])))
    return aus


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


def schlitz_ordner(std):
    """Alle Schlitze des Standardsatzes in Ablaufreihenfolge: rx_NNN, dann folge_NNN/sSS"""
    aus = sorted(os.path.join(std, d) for d in os.listdir(std) if d.startswith("rx_"))
    for f in sorted(d for d in os.listdir(std) if d.startswith("folge_")):
        fo = os.path.join(std, f)
        aus += [os.path.join(fo, s) for s in sorted(os.listdir(fo)) if s.startswith("s")]
    return aus


def soll_satz(d, a_ueber=None):
    """Liest einen Fall, rechnet ihn mit dem Modell neu und vergleicht mit den Dateien. → (Slot-Worte, kin, Soll, Strom,
    Abweichungen, Kontext aus, Kontext ein, Info)"""
    info = sv.lies(os.path.join(d, "info.hex"), 64)
    sr, si = sv.lies_paar(os.path.join(d, "strom.hex"), 16)
    ke = sv.ktx_lies(d, "ktx_ein")
    tsw = sv.c4_schalter(d)
    Z = sf.empfange(sr[None], si[None], info[3], info[1], ke, mitteln=info[6], sh_max=info[7], gerade=info[8],
                    komplex=info[9], bis="E1", tau_sprung=tsw)
    abw = []
    if os.path.isfile(os.path.join(d, "c4.hex")) and sv.lies(os.path.join(d, "c4.hex"), 64) != [
            tsw, int(Z["PUS"][0]), int(Z["sprung"][0]), int(Z["km"][0]), int(Z["sh_k"][0]), int(Z["PUA"][0])]:
        abw.append("c4.hex")
    # Dateien = Modell
    ref = sv.lies(os.path.join(d, "ref.hex"), 64)
    if ref != [int(Z[f][0]) for f in sv.REF_FELDER]:
        abw.append("ref.hex")
    for datei, fr, fi, w in (("y0.hex", "Y0r", "Y0i", 18), ("hg.hex", "Hg_r", "Hg_i", 18), ("hgm.hex", "hg_r", "hg_i", 18),
                             ("hgp.hex", "Hgp_r", "Hgp_i", 18), ("hp.hex", "Hp_r", "Hp_i", 18), ("h.hex", "H_r", "H_i", 18),
                             ("roh.hex", "roh_r", "roh_i", 16)):
        r, i = sv.lies_paar(os.path.join(d, datei), w)
        mr = np.array([vz(int(v) & ((1 << w) - 1), w) for v in Z[fr][0]])
        mi = np.array([vz(int(v) & ((1 << w) - 1), w) for v in Z[fi][0]])
        if not (np.array_equal(r, mr) and np.array_equal(i, mi)):
            abw.append(datei)
    fr_, fi_ = sv.lies_paar(os.path.join(d, "fft.hex"), 24)
    if not (np.array_equal(fr_[:64], Z["X0r"][0]) and np.array_equal(fi_[:64], Z["X0i"][0])):
        abw.append("fft.hex")
    if sv.lies(os.path.join(d, "gk.hex")) != [int(v) for v in Z["gk"][0]] or sv.lies(os.path.join(d, "gs.hex")) != [int(v) for v in Z["gs"][0]]:
        abw.append("gk/gs.hex")
    if sv.lies(os.path.join(d, "wien.hex"), 64) != [int(Z["nh"][0]), int(Z["SZ"][0])]:
        abw.append("wien.hex")
    if sv.lies(os.path.join(d, "exp.hex"))[0] != int(Z["e"][0, 0]):
        abw.append("exp.hex")
    eq = sv.lies(os.path.join(d, "eq.hex"), 64)
    if eq[sv.EQ_FELDER.index("a")] != int(Z["a"][0]):
        abw.append("eq.hex a")
    ka = sv.ktx_lies(d, "ktx_aus")
    for f in ("n", "dtheta", "e", "nn", "cfr", "cfi"):
        if int(getattr(ka, f)[0]) != int(getattr(Z["ktx"], f)[0]):
            abw.append("ktx_aus." + f)
    if not (np.array_equal(ka.hgr[0], Z["ktx"].hgr[0]) and np.array_equal(ka.hgi[0], Z["ktx"].hgi[0])):
        abw.append("ktx_aus_hg")
    if ka.m is not None and (int(ka.m[0]) != int(Z["ktx"].m[0]) or int(ka.tau[0]) != int(Z["ktx"].tau[0])):
        abw.append("ktx_aus_c4")
    # Sollwerte
    a = int(Z["a"][0]) if a_ueber is None else int(a_ueber)
    kd = Z["ktx"].dtheta[0]
    if a_ueber is not None and not Z["verloren"][0]:
        sh = int(Z["sh"][0])
        kd = sf.wrap(np.int64(Z["dtheta"][0] + sf.rshr(np.int64(a) * sf.KF68, 10 + sh)), 32)   # schlitz_fest.py, Kontext aus
    s = [0] * NS
    for i, f in enumerate(SKALARE):
        s[i] = int(Z[f][0])
    s[26], s[27], s[28] = int(Z["e"][0, 0]), int(Z["nh"][0]), int(Z["SZ"][0])
    kz = Z["ktx"]
    s[29], s[30], s[31], s[32], s[33], s[34] = int(kz.n[0]), int(kd), int(kz.e[0]), int(kz.nn[0]), int(kz.cfr[0]), int(kz.cfi[0])

    def paare(o, r, i):
        for n, (x, y) in enumerate(zip(r, i)):
            s[o + 2 * n], s[o + 2 * n + 1] = int(x), int(y)
    paare(O_ROH, Z["roh_r"][0], Z["roh_i"][0])
    paare(O_FFT, Z["X0r"][0], Z["X0i"][0])
    paare(O_Y0, Z["Y0r"][0], Z["Y0i"][0])
    paare(O_HG, Z["Hg_r"][0], Z["Hg_i"][0])
    paare(O_HGM, Z["hg_r"][0], Z["hg_i"][0])
    paare(O_HGP, Z["Hgp_r"][0], Z["Hgp_i"][0])
    paare(O_HP, Z["Hp_r"][0], Z["Hp_i"][0])
    paare(O_H, Z["H_r"][0], Z["H_i"][0])
    for n in range(44):
        s[O_GK + n], s[O_GS + n] = int(Z["gk"][0][n]), int(Z["gs"][0][n])
    paare(O_KHG, kz.hgr[0], kz.hgi[0])
    # C4: PUS, sprung; kout_m, kout_tau (ohne getrennten Kontext rechnet das RTL mit ktx_m = ktx_n: m' nach Kopf „C4“)
    s[35], s[36] = int(Z["PUS"][0]), int(Z["sprung"][0])
    s[37], s[38] = c4_kout(Z, kz, info[6])
    c4w = 0 if ke.m is None else ((1 << 17) | (int(tsw) << 13) | (int(ke.m[0]) << 9) | (int(ke.tau[0]) & 0x1FF))
    slot = [info[4], info[3], info[5] & 0xFFFFFFFF, 0, int(ke.n[0]), int(ke.dtheta[0]) & 0xFFFFFFFF, int(ke.e[0]),
            int(ke.nn[0]), int(ke.cfr[0]), int(ke.cfi[0]), info[6], info[7], a, 0, 0, c4w]
    kin = [((int(r) & 0x3FFFF) << 18) | (int(i) & 0x3FFFF) for r, i in zip(ke.hgr[0], ke.hgi[0])]
    strom = [((int(r) & 0xFFFF) << 16) | (int(i) & 0xFFFF) for r, i in zip(sr, si)]
    return slot, kin, s, strom, abw, ka, ke, info, Z


def c4_kout(Z, kz, mitteln):
    """(kout_m, kout_tau) des RTL nach schlitz_fest.py Kopf „C4“ C4; ohne getrennten Kontext mit km = n"""
    if kz.m is not None:
        return int(kz.m[0]), int(kz.tau[0])
    m_e = 0 if Z["sprung"][0] else int(Z["km"][0])
    return (0 if Z["verloren"][0] else (min(m_e + 1, sf.KTX_M_MAX) if mitteln else 1)), int(Z["tau8"][0])


def k3_vektoren():
    t0 = time.time()
    std = os.path.join(VEK, "std")
    sv.standardsatz(std, 1, False, True)
    # gleich dem Vektorsatz des Vorgängers (Empfänger- und Folgenzeilen von faelle.txt = schlitz_fest_vektoren.log)
    alt = [z.rstrip("\n") for z in open(os.path.join(NG, "sim", "ergebnis", "schlitz_fest_vektoren.log"))
           if z.startswith("rx_") or z.startswith("folge_")]
    neu = [z.rstrip("\n") for z in open(os.path.join(std, "faelle.txt")) if z.startswith("rx_") or z.startswith("folge_")]
    merke("K3", "Standardsatz (Startwert 1) = ergebnis/schlitz_fest_vektoren.log", alt == neu and len(neu) == 50,
          "%d Zeilen (45 Empfängerfälle, 5 Folgen), %.1f s" % (len(neu), time.time() - t0))
    zus = zusatzfaelle(os.path.join(VEK, "zusatz"))
    for d, a, txt in zus:
        print("     %s: %s" % (os.path.basename(d), txt))
    ecke = [txt for d, a, txt in zus if "zusatz_000" in d][0]
    m = re.search(r"Hg = \+2\^17 an (\d+) Stellen, hg = \+2\^17 an (\d+), im Kontext hg' = 2\^17 − 1 an (\d+)", ecke)
    merke("K3", "Zusatzfall Z0 erreicht den Eckwert Hg = hg = +2^17, Kontext hg' = 2^17 − 1 (Modell sättigt)",
          m is not None and int(m.group(1)) > 0 and int(m.group(1)) == int(m.group(2)) == int(m.group(3)), ecke)
    grob = [txt for d, a, txt in zus if "Schwelle" in txt]
    soll_g = ["p_g 61681 (Ziel 61681), verloren 0, n 15 → n' 15", "p_g -61681 (Ziel -61681), verloren 0, n 3 → n' 4",
              "p_g 61682 (Ziel 61682), verloren 1, n 3 → n' 0", "p_g -61682 (Ziel -61682), verloren 1, n 15 → n' 0"]
    merke("K3", "Zusatzfälle Z8–Z11: Grobaufsicht genau an der Schwelle, Zähler n = 15 bleibt 15",
          len(grob) == 4 and all(g.endswith(s) for g, s in zip(grob, soll_g)), "; ".join(g.split(": ", 1)[1] for g in grob))
    c4 = os.path.join(VEK, "c4")
    zc4 = sv.vek_c4(c4, 1)
    for z in zc4:
        print("     " + z)
    merke("K3", "C4-Zusatzsatz vek_c4: Wächter löst aus und nicht aus (beide Vorzeichen), m = 15, Kontext aus ohne "
          "Mittelung, verloren", len(zc4) == 10 and sum(" sprung 1 " in z for z in zc4) == 3
          and sum(" verloren 1 " in z for z in zc4) == 1 and any("m' 15" in z for z in zc4),
          "%d Fälle (ng/sim/schlitz_vektoren.py --c4)" % len(zc4))
    faelle = [(d, None) for d in schlitz_ordner(std)] + [(d, a) for d, a, _ in zus] \
        + [(os.path.join(c4, x), None) for x in sorted(os.listdir(c4)) if x.startswith("c4_")]
    saetze, abw_alle = [], []
    for nr, (d, a) in enumerate(faelle):
        slot, kin, s, strom, abw, ka, ke, info, Z = soll_satz(d, a)
        slot[13] = nr
        saetze.append(dict(ordner=os.path.relpath(d, VEK), slot=slot, kin=kin, soll=s, strom=strom, ka=ka, ke=ke,
                           mit=int(info[6] and ke.n[0] > 0), anf=int(ke.n[0] == 0), qm=info[1]))
        abw_alle += ["%s: %s" % (os.path.relpath(d, VEK), x) for x in abw]
    merke("K3", "jeder Schlitz aus seinen Dateien mit dem Modell neu gerechnet = Dateien", not abw_alle,
          "%d Schlitze; Abweichungen: %s" % (len(saetze), "; ".join(abw_alle[:5]) or "keine"))
    # Kontextkette der Folgen: Kontext ein von sSS+1 = Kontext aus von sSS (folge_004: vor s04 um +3765 Hz verstellt)
    kette_ok, n_kette, n_verst = True, 0, 0
    for x, y in zip(saetze, saetze[1:]):
        if x["ordner"].split("/")[1] != y["ordner"].split("/")[1] or not y["ordner"].split("/")[1].startswith("folge_"):
            continue
        n_kette += 1
        gleich = all(int(getattr(x["ka"], f)[0]) == int(getattr(y["ke"], f)[0]) for f in ("n", "e", "nn", "cfr", "cfi")) \
            and np.array_equal(x["ka"].hgr, y["ke"].hgr) and np.array_equal(x["ka"].hgi, y["ke"].hgi)
        dd = sf.wrap(np.int64(y["ke"].dtheta[0] - x["ka"].dtheta[0]), 32)
        if dd != 0:
            n_verst += 1
            gleich &= y["ordner"].endswith("folge_004/s04") and dd == int(round((1 << 32) / sf.SYM))
        kette_ok &= gleich
    merke("K3", "Folgen: Kontext ein = Kontext aus des Vorgängers (außer der Verstellung)", kette_ok and n_verst == 1,
          "%d Übergänge, %d verstellt (folge_004/s04, +3765 Hz)" % (n_kette, n_verst))
    # Kette im Prüfstand: Folgeschlitze nehmen den Kontext aus dem Prüfling (außer nach der Verstellung)
    for x, y in zip(saetze, saetze[1:]):
        fx, fy = x["ordner"].split("/"), y["ordner"].split("/")
        if len(fy) == 3 and fy[1].startswith("folge_") and fx[1] == fy[1] and y["ordner"] != "std/folge_004/s04":
            y["slot"][14] = 1
    n_mit = sum(x["mit"] for x in saetze)
    n_anf = sum(x["anf"] for x in saetze)
    n_ohne = len(saetze) - n_mit - n_anf
    merke("K3", "Fälle mit und ohne Vorwissen", n_mit > 0 and n_anf > 0,
          "%d Schlitze: %d ohne Vorwissen (n = 0), %d mit Mittelung, %d mit n > 0 ohne Mittelung"
          % (len(saetze), n_anf, n_mit, n_ohne))
    return saetze


def lauf_dateien(ordner, saetze):
    os.makedirs(ordner, exist_ok=True)
    slots, kin, soll, strom = [], [], [], []
    for x in saetze:
        sl = list(x["slot"])
        sl[3] = len(strom)
        slots += sl
        kin += x["kin"]
        soll += x["soll"]
        strom += x["strom"]
    p = lambda n: os.path.join(ordner, n)
    open(p("slots.hex"), "w").write(hex64(slots))
    open(p("kin.hex"), "w").write("".join("%09X\n" % v for v in kin))
    open(p("soll.hex"), "w").write(hex64(soll))
    open(p("strom.hex"), "w").write("".join("%08X\n" % v for v in strom))
    return len(saetze), len(strom)


# ---------------------------------------------------------------------------------------------------- K4, K5
# Name, Auswahl, Takte je Abtastwert (0 = 390/391), Störung, Startwert
LAEUFE = [("voll_128", "alle", 128, 0, 1),
          ("voll_390_stoer", "alle", 0, 1, 2)]


def bau(mdir, log, quellen=None):
    q = quellen or {}
    dateien = [TB] + [q.get(f, f) for f in NEU] + BESTAND
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_ref_est", "-o", "tb"]
                        + ['-G%s="%s"' % (k, v) for k, v in ROMS.items()] + dateien, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, ordner, n, cps, stoer, seed):
    p = lambda x: os.path.join(ordner, x)
    args = ["+slots=" + p("slots.hex"), "+strom=" + p("strom.hex"), "+kin=" + p("kin.hex"), "+soll=" + p("soll.hex"),
            "+rpt=" + p("sim.rpt"), "+sum=" + p("sim.sum"), "+nslot=%d" % n, "+cps=%d" % cps, "+stoer=%d" % stoer,
            "+seed=%d" % seed]
    rc, aus, sek = lauf([exe] + args, p("sim.log"), timeout=900)
    try:
        summe = open(p("sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def zahl(summe, schl):
    m = re.search(r"\b%s=(-?\d+)(?:/(-?\d+))?" % schl, summe)
    return (int(m.group(1)), int(m.group(2)) if m.group(2) else None) if m else (None, None)


ARTEN = (("roh", "Rohfenster am Ladeausgang (Kette Ringpuffer → Lader)"),
         ("fft", "FFT-Ausgang des gemischten Referenzsymbols"),
         ("lader", "res_exp = e_ref, res_ok, kein FFT-Überlauf"),
         ("y0", "Y0 je Träger (44)"),
         ("hg", "Hg dieses Schlitzes, s19 (22)"),
         ("beob", "Zwischenwerte c, cm, p_c, cf', p_g, PG/PU, ct, p_t, p_d, dr, nn, PH, mh/mn, vn, wahl"),
         ("dtheta", "Frequenzwort dtheta (dtheta_valid)"),
         ("erg", "Ausgänge bei hg_valid: wahl, tau8, PG, PU, PH, nn, sh, verloren, e_ref, PUS, sprung"),
         ("khg", "Kontext aus hg' (Schreibport und Kontextspeicher danach)"),
         ("ktx", "Kontext aus n', dtheta', e', nn', cf', m', tau'"),
         ("wiener", "ng_wiener: Hg', H', H, gk/gs, nh/SZ"),
         ("wport", "ng_wiener: nh, SZ bei done; H und gs über den Leseport"),
         ("prot", "Ablauf: Ereigniszahlen je Schlitz, Bereitschaft, err_raw, Wachhund"))


def k5_laeufe(exe, saetze):
    erg = {}
    for name, wahl, cps, stoer, seed in LAEUFE:
        ordner = os.path.join(B, name)
        n, ns = lauf_dateien(ordner, saetze)
        rc, summe, sek = sim(exe, ordner, n, cps, stoer, seed)
        erg[name] = (summe, sek, os.path.join(ordner, "sim.rpt"))
        merke("K5", "Lauf %s: Summenzeile" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Schlitze, %d Abtastwerte, cps %s%s, %s Werte verglichen, %s Takte"
              % (sek, n, ns, cps or "390/391", ", Störung" if stoer else "", zahl(summe, "werte")[0], zahl(summe, "takte")[0]))
        ke_soll = sum(1 for x in saetze if x["slot"][14])
        merke("K5", "%s: Folgen mit dem Kontext aus dem Prüfling (geschlossene Schleife)" % name,
              zahl(summe, "kette")[0] == ke_soll and ke_soll > 0,
              "%s von %d Folgeschlitzen (folge_004/s04 nach der Verstellung aus der Datei)" % (zahl(summe, "kette")[0], ke_soll))
        if stoer:
            cw, aw, fr, af = (zahl(summe, x)[0] for x in ("cq_warte", "ca_warte", "fremd", "a_frueh"))
            merke("K5", "%s: Störung wirksam (fremde CORDIC-Aufträge, frühes a)" % name,
                  cw and fr and af and cw > 0 and fr > 0 and af > 0,
                  "%s fremde Aufträge, %s Takte Warten auf cq_ready, %s Takte auf ca_valid, a vor hg_valid in %s Schlitzen"
                  % (fr, cw, aw, af))
        for schl, text in ARTEN:
            ist, f = zahl(summe, schl)
            merke("K5", "%s: %s" % (name, text), ist is not None and ist > 0 and f == 0, "%s Werte, %s Fehler" % (ist, f))
    return erg


# ---------------------------------------------------------------------------------------------------- K6 Zeit
RPT_FELDER = ["nr", "anf", "mit", "rawjob", "rawlast", "rawdone", "c", "dth", "fftjob", "fftlast", "pgpu", "ct", "pt",
              "dr", "nn", "ph", "wahl", "wdone", "a", "kout", "a_frueh"]


def rpt_lesen(pfad):
    aus = []
    try:
        for z in open(pfad):
            t = z.split()
            if t and t[0] == "T":
                aus.append(dict(zip(RPT_FELDER, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


SCHRITTE = [("R1 Rohfenster laden (Laderauftrag → done, hnap_rx_load)", "rawjob", "rawdone"),
            ("R2 c fertig nach dem letzten Rohwert", "rawlast", "c"),
            ("R3 mant24 + CORDIC p_c → dtheta_valid", "c", "dth"),
            ("R4 FFT-Laderauftrag → letzter FFT-Wert (Lader + hnap_fft64)", "fftjob", "fftlast"),
            ("R5 Y0 → PG, PU, Hg (nach dem letzten FFT-Wert)", "fftlast", "pgpu"),
            ("R6 ct, CORDIC p_t, tau8", "pgpu", "pt"),
            ("K  Kontextfilter (K1, CORDIC p_d und dr, K2) bzw. ohne Mittelung", "pt", "nn"),
            ("R7a PH und Kontext-Schreiben", "nn", "ph"),
            ("R7b Matrixwahl → hg_valid", "ph", "wahl"),
            ("R8 ng_wiener (hg_valid → done)", "wahl", "wdone"),
            ("R5–R7 mit K nach dem letzten FFT-Wert (ng_ref_est)", "fftlast", "wahl"),
            ("Kontext aus (a_valid → kout_valid)", "a", "kout")]


def k6_zeit(erg):
    summe, _, rpt = erg["voll_128"]
    z = rpt_lesen(rpt)
    tab = []
    if not z:
        merke("K6", "Zeitbericht voll_128 vorhanden", False, rpt)
        return tab, None
    for text, a, b in SCHRITTE:
        for gruppe, sel in (("alle", z), ("mit Mittelung", [x for x in z if x["mit"]]), ("ohne", [x for x in z if not x["mit"]])):
            w = [x[b] - x[a] for x in sel if x[a] >= 0 and x[b] >= 0 and not (a == "a" and x["a_frueh"])]
            if w and (gruppe == "alle" or (a, b) in (("pt", "nn"), ("fftlast", "wahl"))):
                tab.append((text, gruppe, min(w), max(w), len(w)))
    ges = [x["wdone"] for x in z]
    ges_mit = [x["wdone"] for x in z if x["mit"]]
    ges_ohne = [x["wdone"] for x in z if not x["mit"]]
    gmax = max(ges)
    merke("K6", "Referenzsymbol gesamt (Fenster vollständig → H fertig) < 8 704 Takte", gmax < SYM_MIN,
          "%d … %d Takte (mit Mittelung bis %d, ohne bis %d) = höchstens %.1f %% von 8 704; Papierentwurf ≈ %d"
          % (min(ges), gmax, max(ges_mit) if ges_mit else -1, max(ges_ohne) if ges_ohne else -1, 100.0 * gmax / SYM_MIN,
             PAPIER_REF))
    dth = [x["dth"] for x in z]
    merke("K6", "dtheta_valid vor dem Ende des Referenzsymbols", max(dth) < SYM_MIN,
          "%d … %d Takte nach dem vollständigen Fenster" % (min(dth), max(dth)))
    return tab, dict(gmin=min(ges), gmax=gmax, mit=max(ges_mit) if ges_mit else -1, ohne=max(ges_ohne) if ges_ohne else -1,
                     dth=(min(dth), max(dth)), n=len(z))


# ---------------------------------------------------------------------------------------------------- K7 Mutanten
MUTANTEN = (
    # Name, Datei, alt, neu (der Lauf „kurz" muss jeden Mutanten als FAIL melden)
    ("hgR_ohne_rundung", "ng_ref_est", "(p0_40 + 40'sd32768) >>> 16", "(p0_40 + 40'sd0) >>> 16"),
    ("eckwert_ct_ohne_umformung", "ng_ref_est", "prv_re <= (cur_r == ECKE);", "prv_re <= 1'b0;"),
    ("eckwert_ph_ohne_umformung", "ng_ref_est", "hgv_re <= (hgq_r == ECKE);", "hgv_re <= 1'b0;"),
    ("grob_gewicht_n", "ng_ref_est", "shc      <= min2(shtab(ktx_n - 4'd1), sh_max);", "shc      <= min2(shtab(ktx_n), sh_max);"),
    ("nnA_ohne_saettigung", "ng_ref_est", "nna[39] ? {1'b0, 40'hFF_FFFF_FFFF} : {nna[39:0], 1'b0}", "{nna[39:0], 1'b0}"),
    ("tau8_minus_15", "ng_ref_est", "-pt_s - 10'sd16", "-pt_s - 10'sd15"),
    ("vt_ohne_schalter", "ng_ref_est", "vt_rom[{msw ? shmax : 2'd0, me}]", "vt_rom[{shmax, me}]"),
    ("dtheta_ohne_sh", "ng_ref_est", "4'd10 + {2'd0, sh}", "4'd10"),
    ("v_spiegel_ohne_halt", "ng_wiener", "else if (!((i2 == 6'd21) && (j2 == 5'd21)))", "else"),
    ("sz_minus_12", "ng_wiener", "(sz2 - 6'd14)", "(sz2 - 6'd12)"),
    ("rampe_ohne_conj", "ng_wiener", "o_x1 = xa18(hp_q[35:18]); o_y1 = w_tm[17:0];",
     "o_x1 = xa18(hp_q[35:18]); o_y1 = w_t[17:0];"),
    # Befunde der Gegenprüfung (ng/tb/gp_schlitz, F1 und F3) und die Sättigung des Kontexts hg'
    ("grob_groessergleich", "ng_ref_est", "verloren <= !anf && (pg_abs > GROB_SCHWELLE);",
     "verloren <= !anf && (pg_abs >= GROB_SCHWELLE);"),
    ("n_laeuft_um", "ng_ref_est", "((kn == 4'd15) ? 4'd15 : (kn + 4'd1))", "(kn + 4'd1)"),
    ("kontext_hg_umlaufend", "ng_ref_est", "hgv_re ? 18'sd131071 : hgv_r[17:0]", "hgv_r[17:0]"),
)


def kurz_auswahl(saetze):
    """kleine Auswahl, in der jeder Mutant auffallen muss: Zusatzfälle, einige Einzelfälle, Folgenschlitze"""
    wahl = [x for x in saetze if x["ordner"].startswith("zusatz")]
    wahl += [x for x in saetze if x["ordner"] in ("std/rx_002", "std/rx_011", "std/rx_025", "std/rx_028")]
    wahl += [x for x in saetze if x["ordner"] in ("std/folge_000/s01", "std/folge_000/s02", "std/folge_003/s02",
                                                   "std/folge_004/s06")]
    aus = []
    for x in wahl:                                   # Einzelschlitze: Kontext ein aus der Datei, nicht aus der Kette
        y = dict(x)
        y["slot"] = list(x["slot"])
        y["slot"][14] = 0
        aus.append(y)
    return aus


def k7_mutanten(saetze, exe):
    ordner = os.path.join(B, "kurz_mut")
    n, _ = lauf_dateien(ordner, kurz_auswahl(saetze))
    # Kontrolle: der Lauf „kurz" ohne Mutant besteht
    rc, summe, sek = sim(exe, ordner, n, 128, 0, 3) if exe else (1, "", 0)
    merke("K7", "Kontrolllauf kurz ohne Mutant besteht", rc == 0 and summe.startswith("NG_TB_SIM PASS"),
          "%d Schlitze, %s Werte, %s Fehler" % (n, zahl(summe, "werte")[0], zahl(summe, "fehler")[0]))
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
        p = lambda x: os.path.join(ordner, x)
        args = ["+slots=" + p("slots.hex"), "+strom=" + p("strom.hex"), "+kin=" + p("kin.hex"), "+soll=" + p("soll.hex"),
                "+rpt=" + os.path.join(mdir, "sim.rpt"), "+sum=" + os.path.join(mdir, "sim.sum"), "+nslot=%d" % n,
                "+cps=128", "+stoer=0", "+seed=3"]
        rc2, _, sek2 = lauf([exe] + args, os.path.join(mdir, "sim.log"), timeout=600)
        try:
            summe = open(os.path.join(mdir, "sim.sum")).read().strip()
        except OSError:
            summe = ""
        merke("K7", "Mutant %s (%s) wird erkannt" % (name, modul), summe.startswith("NG_TB_SIM FAIL") or rc2 != 0,
              "%s Fehler, Bau %.0f s, Lauf %.0f s" % (zahl(summe, "fehler")[0], sek, sek2))
        shutil.rmtree(os.path.join(mdir, "obj_dir"), ignore_errors=True)
    return n


# ---------------------------------------------------------------------------------------------------- Synthese
SYNTH_TCL = r"""
# erzeugt von run_ref_est.py: Out-of-context-Synthese und Implementierung eines Moduls (xc7z020clg400-1, 10 ns)
set ng   [lindex $argv 0]
set top  [lindex $argv 1]
set out  [lindex $argv 2]
file mkdir $out
cd $out
foreach f {schlitz_ref.hex schlitz_vt.hex schlitz_v.hex schlitz_w64.hex} {
    file copy -force $ng/rtl/rom/$f $out/$f
}
set xdc [open $out/takt.xdc w]
puts $xdc {create_clock -name clk -period 10.000 [get_ports clk]}
puts $xdc {set_input_delay -clock clk 2.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $xdc {set_output_delay -clock clk 2.000 [get_ports -filter {DIRECTION == OUT}]}
close $xdc
read_verilog [list $ng/rtl/$top.v]
read_xdc -mode out_of_context $out/takt.xdc
synth_design -top $top -part xc7z020clg400-1 -mode out_of_context -generic BEOB=0
report_utilization -file $out/synth_util.rpt
set wns_syn [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
opt_design
place_design
route_design
report_utilization -file $out/impl_util.rpt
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


def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    sd = os.path.join(B, "synth")
    os.makedirs(sd, exist_ok=True)
    tcl = os.path.join(sd, "synth_ooc.tcl")
    open(tcl, "w").write(SYNTH_TCL)
    teile = []
    for m in MODULE:
        out = os.path.join(sd, m)
        rc, aus, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-nolog", "-source", tcl, "-tclargs", NG, m, out],
                            os.path.join(sd, m + ".log"), cwd=sd, timeout=1800)
        try:
            s = open(os.path.join(out, "summary.txt")).read()
        except OSError:
            s = "keine Zusammenfassung (rc=%d)" % rc
        teile.append("%s (%.0f s, rc %d):\n%s" % (m, sek, rc, "\n".join("  " + z for z in s.strip().splitlines())))
        # Bauteile aufräumen (große Dateien)
        for w, _, ds in os.walk(out):
            for dn in ds:
                pf = os.path.join(w, dn)
                if os.path.getsize(pf) > 1 << 20:
                    os.remove(pf)
    shutil.rmtree(os.path.join(sd, ".Xil"), ignore_errors=True)
    return "\n".join(teile)


# ---------------------------------------------------------------------------------------------------- Bericht
def zustand_lies():
    try:
        return json.load(open(ZUSTAND))
    except (OSError, ValueError):
        return {}


def schreibe_ergebnis(z):
    pr = z.get("pruef", [])
    n, f = len(pr), sum(1 for p in pr if not p[2])
    zeilen = ["ng/tb/ref_est – Prüfstand ng_ref_est (R2–R7, Kontextfilter) und ng_wiener (R8)",
              "Stand %s; Aufruf: %s" % (z.get("datum", "?"), AUFRUF),
              "Sollwerte: ng/sim/schlitz_fest.py (Satz FEST) über ng/sim/schlitz_vektoren.py; Bestand aus fpga/rtl "
              "unverändert (hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_fft64, hnap_cordic).", "",
              "Prüfpunkte"]
    for k, name, ok, wert in pr:
        zeilen.append("  %-4s %-66s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands)"]
    for name, s in z.get("laeufe", {}).items():
        zeilen.append("  %s: %s" % (name, s))
    zeilen += ["", "Fälle (Standardsatz Startwert 1 und Zusatzfälle; Reihenfolge im Lauf)"]
    zeilen += ["  " + t for t in z.get("faelle", [])]
    zeilen += ["", "Zeiten je Schritt im Lauf voll_128 (Takte bei 100 MHz; min … max über die Schlitze)"]
    for text, gruppe, a, b, nn in z.get("zeit", []):
        zeilen.append("  %-62s %-14s %6d … %6d  (%d Schlitze)" % (text, gruppe, a, b, nn))
    g = z.get("zeit_ges")
    if g:
        zeilen.append("  Referenzsymbol gesamt (Fenster vollständig im Ringpuffer → ng_wiener done): %d … %d Takte; mit "
                      "Mittelung bis %d, ohne bis %d; Grenze 8 704 (68 × CPS_MIN), Papierentwurf ≈ %d"
                      % (g["gmin"], g["gmax"], g["mit"], g["ohne"], PAPIER_REF))
        zeilen.append("  dtheta_valid: %d … %d Takte nach dem vollständigen Fenster" % tuple(g["dth"]))
    zeilen += ["", "Synthese (make synth; Vivado 2022.2, out of context, BEOB = 0)", z.get("synth", "  nicht gelaufen")]
    zeilen += ["", "NG_TB_RESULT ref_est %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    shutil.rmtree(VEK, ignore_errors=True)            # Vektorsatz: in K3 in wenigen Sekunden neu erzeugt (19 MB)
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
        z["synth"] = synth()
        json.dump(z, open(ZUSTAND, "w"), indent=1)
        print(schreibe_ergebnis(z))
        return 0
    k1_lint()
    k2_tafeln()
    saetze = k3_vektoren()
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
    merke("K4", "Verilator-Bau tb_ref_est", exe is not None, "rc=%d, %.0f s" % (rc, sek))
    laeufe, tab, ges = {}, [], None
    if exe:
        erg = k5_laeufe(exe, saetze)
        laeufe = {k: v[0] for k, v in erg.items()}
        tab, ges = k6_zeit(erg)
    if "--ohne-mutanten" not in sys.argv:
        k7_mutanten(saetze, exe)
    z.update(datum=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), pruef=pruef, laeufe=laeufe, zeit=tab,
             zeit_ges=ges, faelle=["%3d %-22s Qm %d %s%s" % (x["slot"][13], x["ordner"], x["qm"],
                                                           "ohne Vorwissen" if x["anf"] else ("mit Mittelung" if x["mit"]
                                                                                              else "n > 0, ohne Mittelung"),
                                                           ", Kontext aus dem Prüfling" if x["slot"][14] else "")
                                   for x in saetze])
    json.dump(z, open(ZUSTAND, "w"), indent=1)
    zeile = schreibe_ergebnis(z)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
