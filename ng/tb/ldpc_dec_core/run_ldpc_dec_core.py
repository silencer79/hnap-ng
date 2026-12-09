#!/usr/bin/env python3
"""run_ldpc_dec_core.py – Prüfstand des LDPC-Decoderkerns ng/rtl/ng_ldpc_dec_core.v (mit ng_ldpc_dec_spur.v,
ng_ldpc_dec_vz.v, ng_ldpc_dec_ram.v und ng_ldpc_rom.v) von HNAP-NG gegen das Festkommamodell ng/sim/ldpc_fest.py.

Aufruf (schwere Läufe, nur in der Slice, nacheinander):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core all
      (= run_ldpc_dec_core.py; Vektoren mit 4 Prozessen, Verilator-Bau mit -j 4, 3 Simulationsläufe gleichzeitig)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core mutanten
      (= run_ldpc_dec_core.py --mutanten: veränderte Kerne müssen als FAIL erkannt werden; Abschnitt „Mutanten“)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core icarus
      (= run_ldpc_dec_core.py --icarus: derselbe Prüfstand mit Icarus Verilog, kleine Blockliste; Abschnitt „Icarus“)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core synth
      (= run_ldpc_dec_core.py --synth: Vivado 2022.2 out of context bei 10 ns; Abschnitt „Synthese“)

Ablauf von „all“ (Prüfpunkte, jeder zählt in checks):
  K1  verilator --lint-only -Wall für die vier Decoder-Module: Rückgabe 0 und keine Meldung
  K2  ROM-Dateien in ng/rtl/rom sind aktuell (ldpc_rom.erzeuge); Grenzen des Kerns je Stufe: Zc gerade, k und K
      Vielfache von P, Bankadressen (Kbf + rl + 1)·Zc/P ≤ 4096, Nachrichtenworte (rl + 1)·Zc/P ≤ 2048, Grad 3 … 19
  K3  Vektoren: ldpc_vektoren.schreibe_dekoder für alle 15 Stufen (je Stufe die Fälle schnell, spaet, nicht, ir2,
      ir3, ir4, ir_nie, zwei, neu nahe der Schwelle; jede Sendung ist ein Block mit eigener Zeilenmaske), je Stufe
      mindestens 20 Blöcke, darunter schnell/spät/nicht dekodierte und Masken für rv0 allein und für mehrere
      Sendungen. Dazu je Stufe Zusatzblöcke mit Sollwerten aus ldpc_fest.Kode.dekodiere:
        zeit_rv0   Rauschen, Maske rv0, 20 Durchläufe (Taktmessung „nur rv0“)
        zeit_alle  Rauschen, Maske nach rv 0, 2, 3, 1, 20 Durchläufe (Taktmessung „alle benutzten Zeilen“)
        alle46     Werte gleichverteilt −255 … +255, alle 46 Maskenbits gesetzt (Soll: Zeilen 0 … rl), max_it 4
        klein      Werte −3 … +3 (viele Nullen und gleiche Minima), Maske rv0, max_it 6
        null       alles 0 außer Füllbits: Soll 1 Durchlauf, Merker 1, alle Nutzbits 0
        luecke     Maske nur rv3 (Zeilen 0–3 und ein Block weiter hinten, dazwischen unbenutzte), max_it 3 bzw. 1
        maxit31    (Stufen 0 und 4) Rauschen, Maske rv0, max_it 31
      und 2 Aufträge mit dem unbelegten Stufenplatz 15 (job_err). Reihenfolge gemischt (Stufen und P wechseln).
  K4  Verilator-Bau des Prüfstands tb_ldpc_dec_core.v
  K5  Läufe „voll“ (Laden und Ausgabe ohne Lücken, Aufträge direkt hintereinander – Taktmessung), „luecken1“
      (zufällige Lücken beim Laden, zufälliges out_ready, Aufträge direkt hintereinander) und „luecken2“ (dazu
      zufällige Pausen vor Aufträgen, anderer Startwert, zufällige Anfangswerte aller Register und Speicher, in
      jedem 5. Block ein Reset mitten im Ablauf mit anschließender Wiederholung des Blocks):
      je Lauf die Summenzeile und je Block ein Prüfpunkt (alle Nutzbytes, out_last, Durchläufe, Merker, ganzer
      Softwertspeicher nach jedem Durchlauf)
  K6  Takte je Stufe aus „voll“: zeit_rv0 und zeit_alle ≤ 398 438 (15 Symbole); jeder Block = Formel im Kopf von
      ng_ldpc_dec_core.v (taktgenau)
  K7  Aufträge direkt hintereinander: in „voll“ und „luecken1“ wird jeder Auftrag im Takt nach dem letzten Byte des
      vorigen Blocks angenommen
Schreibt ergebnis.txt (Aufruf, Ergebniszeile, Takte je Stufe gegen das Budget, Prüfpunkte; die Abschnitte Mutanten,
Icarus und Synthese bleiben erhalten) und druckt als letzte Zeile
  NG_TB_RESULT ldpc_dec_core PASS checks=<n> failed=0     (bzw. FAIL … failed=<m>)
Danach Baureste löschen: build/vek und build/zus (Vektoren), build/obj_dir, alle Dateien über 1 MB in build/.
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import contextlib      # noqa: E402
import datetime        # noqa: E402
import filecmp         # noqa: E402
import io              # noqa: E402
import math            # noqa: E402
import multiprocessing  # noqa: E402
import re              # noqa: E402
import shutil          # noqa: E402
import subprocess      # noqa: E402
import sys             # noqa: E402
import time            # noqa: E402

import numpy as np     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
RTL = os.path.join(NG, "rtl")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ZUS = os.path.join(B, "zus")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
MODULE = ("ng_ldpc_dec_core", "ng_ldpc_dec_spur", "ng_ldpc_dec_vz", "ng_ldpc_dec_ram")
QUELLEN = [os.path.join(RTL, m + ".v") for m in MODULE]
ROMV = os.path.join(RTL, "ng_ldpc_rom.v")
TB = os.path.join(HERE, "tb_ldpc_dec_core.v")
KANTEN = os.path.join(RTL, "rom", "ldpc_kanten.hex")
TABELLE = os.path.join(RTL, "rom", "ldpc_tabelle.hex")
SLICE = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec_core "
AUFRUF, AUFRUF_MUT, AUFRUF_SYNTH, AUFRUF_IVL = SLICE + "all", SLICE + "mutanten", SLICE + "synth", SLICE + "icarus"
BUDGET = 398438
JOBS = 4
START = 1                       # Startwert von ldpc_vektoren.schreibe_dekoder
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(RTL, "gen"))
import ldpc_fest as lf          # noqa: E402
import ldpc_rom                 # noqa: E402
import stufen                   # noqa: E402

NSTUFEN = len(stufen.STUFEN)
pruef = []                      # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    if not ok or not k.endswith("j"):
        print("%-4s %-52s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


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


def lies_hex(pfad):
    with open(pfad) as f:
        return [int(z, 16) for z in f.read().split()]


def spuren(zc):
    """P des Kerns: 4, wenn 4 | Zc, sonst 2"""
    return 4 if zc % 4 == 0 else 2


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for i, name in enumerate(MODULE):
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", name] + QUELLEN[i:],
                          os.path.join(LOG, "lint_%s.log" % name))
        merke("K1", "lint_%s (verilator -Wall)" % name, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_grenzen():
    k, t, _, _ = ldpc_rom.erzeuge()
    gleich = lies_hex(KANTEN) == [x & ldpc_rom.MASKE18 for x in k] and lies_hex(TABELLE) == [x & ldpc_rom.MASKE18 for x in t]
    merke("K2", "ROM-Dateien in ng/rtl/rom aktuell", gleich, "ldpc_rom.erzeuge()")
    for nr in range(NSTUFEN):
        f = ldpc_rom.felder(t, nr)
        zc, rl = f["zc"], f["rl"]
        p = spuren(zc)
        zq = zc // p
        kbf = 22 if f["bg"] == 1 else 10
        kl = lf.kantenliste(f["bg"], zc)
        grade = [len(x) for x in kl]
        bank, worte = (kbf + rl + 1) * zq, (rl + 1) * zq
        ok = zc % 2 == 0 and f["k"] % p == 0 and f["K"] % p == 0 and bank <= 4096 and worte <= 2048 \
            and 3 <= min(grade) and max(grade) <= 19 and (kbf + rl + 1) * zc < 16384 and f["k"] % 8 == 0
        merke("K2", "Grenzen Stufe %2d" % nr, ok, "Zc %d, P %d, Bankadressen %d ≤ 4096, Nachrichtenworte %d ≤ 2048, "
              "Grad %d … %d" % (zc, p, bank, worte, min(grade), max(grade)))


# ---------------------------------------------------------------------------------------------------- K3 Vektoren
def _vektoren_stufe(nr):
    import ldpc_vektoren as lv
    d = os.path.join(VEK, "st_%02d" % nr)
    os.makedirs(d, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        zeilen = lv.schreibe_dekoder(d, START, [nr], True)
    return nr, zeilen


def maske_zahl(m):
    return sum(1 << r for r in range(len(m)) if m[r])


def schritt_fuer(i, n):
    """Ladereihenfolge: aufsteigend, absteigend oder gestreut (Schritt teilerfremd zu n)"""
    if i % 3 == 0:
        return 1
    if i % 3 == 1:
        return n - 1
    s = int(n * 0.381966) | 1
    while math.gcd(s, n) != 1:
        s += 2
    return s


def bloecke_aus_vektoren(nr, zeilen):
    """Jede Sendung eines Decoder-Falls von ldpc_vektoren ist ein Block: Startinhalt und Abzüge aus sSS_app.hex"""
    kd = lf.Kode(nr)
    aus = []
    for fall, zeile in enumerate(zeilen):
        d = os.path.join(VEK, "st_%02d" % nr, "dek_%03d" % fall)
        art = zeile.split()[1]
        info = lies_hex(os.path.join(d, "info.hex"))
        assert info[0] == nr
        for s in range(info[2]):
            p = os.path.join(d, "s%02d_" % s)
            its, merker, n_app, richtig = lies_hex(p + "erg.hex")
            mz = lies_hex(p + "maske.hex")[0]
            aus.append({"nr": nr, "art": "%s/%d" % (art, s + 1), "maske": mz, "maxit": lf.FEST.max_it, "n": n_app,
                        "bytes": kd.k // 8, "its": its, "merker": merker, "richtig": richtig, "fapp": p + "app.hex",
                        "faus": p + "aus.hex", "soll_zeilen": [r for r in range(kd.M) if (mz >> r) & 1],
                        "rv0": mz == maske_zahl(kd.maske([0])), "quelle": "vek"})
    return aus


def zusatzblock(nr, art, L, maske_soll, maske_job, maxit, rng_name):
    """Block mit Sollwerten aus ldpc_fest.Kode.dekodiere (ein Block, Protokoll des Softwertspeichers)"""
    kd = lf.Kode(nr)
    par = lf.Param(wk=lf.FEST.wk, wl=lf.FEST.wl, wr=lf.FEST.wr, norm=lf.FEST.norm, max_it=maxit)
    bits, its, mk, zus = kd.dekodiere(L[None, :], maske_soll, par, protokoll=True)
    n_app = kd.n_app(maske_soll)
    assert len(zus["app"]) == int(its[0]) + 1 and zus["app"][0].shape[1] == n_app
    os.makedirs(ZUS, exist_ok=True)
    p = os.path.join(ZUS, "st%02d_%s_" % (nr, rng_name))
    with open(p + "app.hex", "w") as f:
        f.write("".join("%03X\n" % (int(v) & 0x1FF) for a in zus["app"] for v in a[0]))
    with open(p + "aus.hex", "w") as f:
        f.write("".join("%02X\n" % int(v) for v in lf.bits_zu_bytes(bits[0])))
    return {"nr": nr, "art": art, "maske": maske_job, "maxit": maxit, "n": n_app, "bytes": kd.k // 8, "its": int(its[0]),
            "merker": int(mk[0]), "richtig": -1, "fapp": p + "app.hex", "faus": p + "aus.hex",
            "soll_zeilen": [int(r) for r in np.nonzero(maske_soll)[0]], "rv0": False, "quelle": "zus"}


def zusatzbloecke(nr):
    kd = lf.Kode(nr)
    F = lf.FEST
    rng = np.random.default_rng([20261127, 7, nr])
    f = ldpc_rom.felder(lies_hex(TABELLE), nr)
    m0, m4 = kd.maske([0]), kd.maske([0, 2, 3, 1])
    aus = []

    def start(puffer):
        return kd.start(np.asarray(puffer, dtype=F.typ)[None, :], F)[0]

    rauschen = lambda: np.clip(np.rint(rng.standard_normal(kd.ncb) * 10), -255, 255)          # noqa: E731
    aus.append(zusatzblock(nr, "zeit_rv0", start(rauschen()), m0, maske_zahl(m0), F.max_it, "zeit_rv0"))
    aus.append(zusatzblock(nr, "zeit_alle", start(rauschen()), m4, maske_zahl(m4), F.max_it, "zeit_alle"))
    m_rl = np.zeros(kd.M, dtype=bool)
    m_rl[: f["rl"] + 1] = True
    aus.append(zusatzblock(nr, "alle46", start(rng.integers(-255, 256, kd.ncb)), m_rl, (1 << 46) - 1, 4, "alle46"))
    aus.append(zusatzblock(nr, "klein", start(rng.integers(-3, 4, kd.ncb)), m0, maske_zahl(m0), 6, "klein"))
    m02 = kd.maske([0, 2])
    aus.append(zusatzblock(nr, "null", start(np.zeros(kd.ncb)), m02, maske_zahl(m02), F.max_it, "null"))
    m3 = kd.maske([3])
    aus.append(zusatzblock(nr, "luecke", start(rauschen()), m3, maske_zahl(m3), 3 if nr % 2 == 0 else 1, "luecke"))
    if nr in (0, 4):
        aus.append(zusatzblock(nr, "maxit31", start(rauschen()), m0, maske_zahl(m0), 31, "maxit31"))
    return aus


def k3_vektoren():
    t0 = time.time()
    with multiprocessing.Pool(JOBS) as pool:
        erg = dict(pool.map(_vektoren_stufe, range(NSTUFEN), chunksize=1))
    alle = []
    for nr in range(NSTUFEN):
        bl = bloecke_aus_vektoren(nr, erg[nr])
        arten = {b["art"].split("/")[0] for b in bl}
        n_rv0 = sum(1 for b in bl if b["rv0"])
        n_gut = sum(1 for b in bl if b["richtig"] and b["merker"])
        n_nicht = sum(1 for b in bl if not b["merker"])
        its_gut = [b["its"] for b in bl if b["richtig"] and b["merker"]]
        ok = len(bl) >= 20 and {"schnell", "spaet", "nicht"} <= arten and n_rv0 >= 3 and len(bl) - n_rv0 >= 3 \
            and n_gut >= 2 and n_nicht >= 1
        merke("K3", "Vektoren Stufe %2d (ldpc_vektoren)" % nr, ok,
              "%d Blöcke aus %d Fällen (%s); Maske rv0 allein %d, mehrere Sendungen %d; dekodiert %d (Durchläufe "
              "%d … %d), nicht dekodiert %d" % (len(bl), len(erg[nr]), " ".join(sorted(arten)), n_rv0, len(bl) - n_rv0,
                                                 n_gut, min(its_gut or [0]), max(its_gut or [0]), n_nicht))
        zb = zusatzbloecke(nr)
        z = {b["art"]: b for b in zb}
        ok = z["zeit_rv0"]["its"] == 20 and z["zeit_alle"]["its"] == 20 and z["null"]["its"] == 1 \
            and z["null"]["merker"] == 1 and z["alle46"]["its"] == 4 and ("maxit31" not in z or z["maxit31"]["its"] == 31)
        merke("K3", "Zusatzblöcke Stufe %2d (ldpc_fest.dekodiere)" % nr, ok,
              " ".join("%s(%d,M%d)" % (b["art"], b["its"], b["merker"]) for b in zb))
        alle += bl + zb
    rng = np.random.default_rng(4711)
    reihe = [alle[i] for i in rng.permutation(len(alle))]
    leer = {"nr": 15, "art": "leer", "maske": 15, "maxit": 20, "n": 0, "bytes": 0, "its": 0, "merker": 0, "richtig": -1,
            "fapp": "-", "faus": "-", "soll_zeilen": [], "rv0": False, "quelle": "leer"}
    reihe.insert(0, dict(leer))
    reihe.insert(len(reihe) // 2, dict(leer))
    for i, b in enumerate(reihe):
        b["schritt"] = schritt_fuer(i, b["n"]) if b["n"] else 1
        b["p"] = spuren(lf.Kode(b["nr"]).zc) if b["nr"] < NSTUFEN else 4
    merke("K3", "Blockliste", len(reihe) == len(alle) + 2,
          "%d Blöcke (%d aus ldpc_vektoren, %d Zusatzblöcke) + 2 leere Aufträge, %.0f s"
          % (len(alle), sum(1 for b in alle if b["quelle"] == "vek"), sum(1 for b in alle if b["quelle"] == "zus"),
             time.time() - t0))
    return reihe


def schreibe_liste(reihe, pfad):
    with open(pfad, "w") as f:
        for b in reihe:
            f.write("%d %d %X %d %d %d %d %d %d %s %s\n" % (b["nr"], b["p"], b["maske"], b["maxit"], b["n"], b["bytes"],
                                                           b["its"], b["merker"], b["schritt"], b["fapp"], b["faus"]))


# ---------------------------------------------------------------------------------------------------- K4, K5
def k4_bau(ordner=None, quellen=None, kz="K4", name="Verilator-Bau tb_ldpc_dec_core", maxapp=300000):
    ordner = ordner or B
    mdir = os.path.join(ordner, "obj_dir")
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_ldpc_dec_core", "-o", "tb", '-GKANTEN_DATEI="%s"' % KANTEN,
                         '-GTABELLE_DATEI="%s"' % TABELLE, "-GMAXAPP=%d" % maxapp, TB, ROMV] + (quellen or QUELLEN),
                        os.path.join(ordner, "verilator_bau.log"), timeout=900)
    exe = os.path.join(mdir, "tb")
    if kz:
        merke(kz, name, rc == 0 and os.path.isfile(exe), "rc=%d, %.0f s" % (rc, sek))
    return exe if rc == 0 and os.path.isfile(exe) else None


def sim_args(liste, n, pre, gap, bp, jgap, seed, zufall_init, rstn=0):
    a = ["+jobs=" + liste, "+njobs=%d" % n, "+gap=%d" % gap, "+bp=%d" % bp, "+jgap=%d" % jgap, "+seed=%d" % seed,
         "+rstn=%d" % rstn, "+rpt=" + pre + ".rpt", "+sum=" + pre + ".sum"]
    if zufall_init:
        a += ["+verilator+rand+reset+2", "+verilator+seed+%d" % (1000 + seed)]
    return a


def lies_lauf(pre):
    try:
        summe = open(pre + ".sum").read().strip()
    except OSError:
        summe = ""
    zeilen = []
    try:
        with open(pre + ".rpt") as f:
            zeilen = [[int(x) for x in z.split()] for z in f if z.strip()]
    except OSError:
        pass
    return summe, zeilen


def k5_laeufe(exe, reihe, liste):
    """Drei Läufe gleichzeitig (je ein Prozess)"""
    plan = (("voll", 0, 0, 0, 1, False, 0), ("luecken1", 1, 1, 0, 3, False, 0), ("luecken2", 1, 1, 1, 7, True, 5))
    t0 = time.time()
    procs = []
    for name, gap, bp, jgap, seed, zi, rstn in plan:
        pre = os.path.join(B, "sim_" + name)
        for e in (".rpt", ".sum"):
            if os.path.exists(pre + e):
                os.remove(pre + e)
        logf = open(pre + ".log", "wb")
        procs.append((name, pre, logf, time.time(),
                      subprocess.Popen([exe] + sim_args(liste, len(reihe), pre, gap, bp, jgap, seed, zi, rstn),
                                       stdout=logf, stderr=subprocess.STDOUT)))
    erg = {}
    for name, pre, logf, ts, p in procs:
        try:
            rc = p.wait(timeout=max(1.0, 1500 - (time.time() - t0)))
        except subprocess.TimeoutExpired:
            p.kill()
            rc = 124
        logf.close()
        sek = time.time() - ts
        summe, zeilen = lies_lauf(pre)
        ok_lauf = rc == 0 and summe.startswith("NG_TB_SIM PASS") and len(zeilen) == len(reihe)
        merke("K5", "Lauf %s: Summenzeile" % name, ok_lauf, "%s (rc=%d, %.0f s)" % (summe or "keine Summenzeile", rc, sek))
        if name == "luecken2":
            m = re.search(r"resets=(\d+)", summe)
            merke("K5", "Lauf %s: Resets mitten im Block" % name, bool(m) and int(m.group(1)) >= len(reihe) // 6,
                  "%s Blöcke nach einem Reset mitten im Ablauf wiederholt" % (m.group(1) if m else "?"))
        for i, b in enumerate(reihe):
            if i < len(zeilen):
                z = zeilen[i]
                if b["n"] == 0:
                    ok, wert = z[1] == 15 and z[4] == -1 and sum(z[5:10]) == 0, "leer"
                else:
                    ok = z[1] == b["nr"] and z[2] == b["its"] and z[3] == b["merker"] and z[4] > 0 \
                        and z[5] == z[6] == z[7] == z[8] == z[9] == 0 and z[10] == b["its"] * b["n"] and z[11] == b["its"]
                    wert = "Durchläufe %d/%d, Merker %d/%d, Takte %d, Fehler Byte %d last %d Durchlauf %d Merker %d " \
                           "Speicher %d von %d Worten" % (z[2], b["its"], z[3], b["merker"], z[4], z[5], z[6], z[7], z[8],
                                                          z[9], z[10])
            else:
                ok, wert = False, "fehlt"
            merke("K5j", "%s Block %d Stufe %d %s" % (name, i, b["nr"], b["art"]), ok, wert)
        erg[name] = (summe, zeilen, sek)
    return erg


# ---------------------------------------------------------------------------------------------------- K6, K7 Takte
def takte_modell(b):
    """Takte nach dem Ablauf der Steuerung von ng_ldpc_dec_core.v (Annahme des Auftrags bis letztes Byte, beide
    mitgezählt, ohne Lücken) – gleich der Formel im Kopf, solange zwischen benutzten Zeilen höchstens d + 8
    unbenutzte liegen; hier wird der Ablauf Takt für Takt nachgezählt (auch für Masken mit größeren Lücken)."""
    kd = lf.Kode(b["nr"])
    f = ldpc_rom.felder(lies_hex(TABELLE), b["nr"])
    p = b["p"]
    zq = kd.zc // p
    rl = f["rl"]
    maske = b["maske"]
    t_it = None
    # ein Durchlauf: Takt 0 = S_IT0
    jetzt, frei_ab, row = 1, 1, 0                      # S_ROW im Takt 1
    while True:
        while row <= rl and (maske >> row) != 0 and not (maske >> row) & 1:
            jetzt += 1
            row += 1
        if (maske >> row) == 0 or row > rl:
            feuer = max(jetzt + 1, frei_ab)            # S_ITE
            t_it = feuer + 1
            break
        d = len(kd.kl[row])
        feuer = max(jetzt + 4, frei_ab)                # S_PTR 3 Takte, dann S_WAIT
        tl = feuer + d * zq                            # letzte Kante der Schicht (H0)
        frei_ab = tl + d + 13
        jetzt = tl + 1
        row += 1
    return 93 + b["n"] + b["its"] * t_it + b["bytes"] * (24 // p + 1)


def takte_formel(b):
    """Formel im Kopf von ng_ldpc_dec_core.v"""
    kd = lf.Kode(b["nr"])
    p = b["p"]
    zq = kd.zc // p
    return 93 + b["n"] + b["its"] * (6 + sum(len(kd.kl[r]) * (zq + 1) + 13 for r in b["soll_zeilen"])) \
        + b["bytes"] * (24 // p + 1)


def k6_takte(reihe, zeilen):
    n_gleich = n_formel = n_bl = 0
    abw = []
    je = {}
    for i, (b, z) in enumerate(zip(reihe, zeilen)):
        if b["n"] == 0:
            continue
        n_bl += 1
        tm = takte_modell(b)
        if z[4] == tm:
            n_gleich += 1
        elif len(abw) < 5:
            abw.append("Block %d Stufe %d %s: %d statt %d" % (i, b["nr"], b["art"], z[4], tm))
        n_formel += takte_formel(b) == z[4]
        je.setdefault(b["nr"], {}).setdefault(b["art"].split("/")[0], []).append((z[4], b))
    merke("K6", "Takte jedes Blocks = Ablauf der Steuerung", n_gleich == n_bl,
          "%d von %d Blöcken taktgenau%s; = Formel im Kopf bei %d (übrige: Masken mit langen Lücken)"
          % (n_gleich, n_bl, ("; " + "; ".join(abw)) if abw else "", n_formel))
    tab = []
    for nr in range(NSTUFEN):
        kd = lf.Kode(nr)
        e = {}
        for art in ("zeit_rv0", "zeit_alle"):
            t, b = je.get(nr, {}).get(art, [(0, None)])[0]
            e[art] = (t, b)
            ok = b is not None and 0 < t <= BUDGET and b["its"] == 20 and t == takte_formel(b)
            merke("K6", "Takte Stufe %2d %s ≤ %d" % (nr, art, BUDGET), ok,
                  "%d Takte = %.1f %% (20 Durchläufe, %d Zeilen, N %d)"
                  % (t, 100.0 * t / BUDGET, len(b["soll_zeilen"]) if b else 0, b["n"] if b else 0))
        vek = [(t, b) for art, l in je.get(nr, {}).items() for t, b in l if b["quelle"] == "vek"]
        gut = [(t, b) for t, b in vek if b["merker"]]
        tab.append({"nr": nr, "name": stufen.STUFEN[nr][2], "bg": kd.bg, "zc": kd.zc, "p": spuren(kd.zc),
                    "rv0": e["zeit_rv0"], "alle": e["zeit_alle"],
                    "gut_n": len(gut), "gut_max": max([t for t, _ in gut] or [0]),
                    "gut_mittel": float(np.mean([t for t, _ in gut])) if gut else 0.0,
                    "gut_its": float(np.mean([b["its"] for _, b in gut])) if gut else 0.0})
    return tab


def k7_hintereinander(reihe, erg):
    for name in ("voll", "luecken1"):
        zeilen = erg[name][1]
        # Pause = Takte vom letzten Byte des vorigen Blocks bis zur Annahme; nach einem leeren Auftrag (job_err,
        # keine Ausgabe) zählt sie ab dem Block davor und ist deshalb länger
        nach_block = [z[12] for i, z in enumerate(zeilen) if i > 0 and reihe[i - 1]["n"]]
        nach_leer = [z[12] for i, z in enumerate(zeilen) if i > 0 and not reihe[i - 1]["n"]]
        merke("K7", "Aufträge direkt hintereinander (%s)" % name, len(nach_block) > 0 and set(nach_block) == {1},
              "%d Aufträge im Takt nach dem letzten Byte des vorigen Blocks angenommen (Pause min %d, max %d); "
              "nach leerem Auftrag: %s Takte" % (nach_block.count(1), min(nach_block or [0]), max(nach_block or [0]),
                                                  nach_leer))


# ---------------------------------------------------------------------------------------------------- Bericht
ABSCHNITTE = (("--- Mutanten", "--- Ende Mutanten", "make mutanten"), ("--- Synthese", "--- Ende Synthese", "make synth"),
              ("--- Icarus", "--- Ende Icarus", "make icarus"))


def abschnitt_alt(a, e):
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        return None
    if a in text and e in text:
        return text[text.index(a): text.index(e) + len(e)]
    return None


def abschnitt_setzen(a, e, inhalt):
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        text = ""
    if a in text and e in text:
        text = text[: text.index(a)] + inhalt + text[text.index(e) + len(e):]
    else:
        zeilen = text.rstrip("\n").split("\n")
        if zeilen and zeilen[-1].startswith("NG_TB_RESULT"):
            text = "\n".join(zeilen[:-1]) + "\n" + inhalt + "\n\n" + zeilen[-1] + "\n"
        else:
            text = text + "\n" + inhalt + "\n"
    with open(ERGEBNIS, "w") as f:
        f.write(text)


def bericht(tab, erg, reihe, ergebniszeile, werkzeuge):
    z = []
    z.append("# ng/tb/ldpc_dec_core – Prüfstand LDPC-Decoderkern ng/rtl/ng_ldpc_dec_core.v (+ ng_ldpc_dec_spur.v, "
             "ng_ldpc_dec_vz.v,")
    z.append("# ng_ldpc_dec_ram.v, ng_ldpc_rom.v) gegen das Festkommamodell ng/sim/ldpc_fest.py (HNAP-NG)")
    z.append("Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    z.append("Aufruf:     %s" % AUFRUF)
    z.append("Werkzeuge:  %s" % werkzeuge)
    z.append("Ergebnis:   %s" % ergebniszeile)
    z.append("")
    z.append("Takte je Stufe (Lauf „voll“: Annahme des Auftrags bis Übernahme des letzten Bytes, beide mitgezählt; Laden")
    z.append("N Werte mit 1 Wert je Takt und Ausgabe ohne Lücken; Budget %d Takte = 15 Symbole). „nur rv0“ und „alle“" % BUDGET)
    z.append("sind die Zusatzblöcke zeit_rv0 und zeit_alle mit 20 Durchläufen (ungünstigster Fall: Abbruch greift nicht);")
    z.append("„alle“ = alle Zeilen, die nach den Sendungen rv 0, 2, 3, 1 benutzt werden. Rechts die dekodierten Blöcke")
    z.append("aus ldpc_vektoren (Merker 1, alle Masken): Anzahl, mittlere Durchläufe, mittlere und größte Taktzahl.")
    z.append("Nr Stufe       BG  Zc P | nur rv0: Zeilen    N   Takte Anteil | alle: Zeilen    N   Takte Anteil | dekodiert:"
             "  n  Durchl.  Takte Mittel     max")
    for e in tab:
        t0, b0 = e["rv0"]
        t4, b4 = e["alle"]
        z.append("%2d %-11s  %d %3d %d |             %3d %5d %7d %5.1f %% |          %3d %5d %7d %5.1f %% |           %3d"
                 "   %5.1f       %8.0f %7d"
                 % (e["nr"], e["name"], e["bg"], e["zc"], e["p"], len(b0["soll_zeilen"]) if b0 else 0, b0["n"] if b0 else 0,
                    t0, 100.0 * t0 / BUDGET, len(b4["soll_zeilen"]) if b4 else 0, b4["n"] if b4 else 0, t4,
                    100.0 * t4 / BUDGET, e["gut_n"], e["gut_its"], e["gut_mittel"], e["gut_max"]))
    if tab:
        g = max(tab, key=lambda e: e["alle"][0])
        z.append("Größter Wert: Stufe %d, %d Takte = %.1f %% des Budgets." % (g["nr"], g["alle"][0],
                                                                           100.0 * g["alle"][0] / BUDGET))
    z.append("")
    z.append("Läufe (Takte = Takte des ganzen Simulationslaufs):")
    for name in ("voll", "luecken1", "luecken2"):
        if name in erg:
            z.append("  %-9s %s  [%.0f s]" % (name, erg[name][0], erg[name][2]))
    z.append("")
    z.append("Prüfpunkte (Einzelblöcke K5j – je Lauf und Block: alle Nutzbytes, out_last, Durchläufe, Merker, ganzer")
    z.append("Softwertspeicher nach jedem Durchlauf – zusammengefasst):")
    for k, name, ok, wert in pruef:
        if not k.endswith("j"):
            z.append("  %-4s %-52s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    nj = [p for p in pruef if p[0] == "K5j"]
    z.append("  K5j  Einzelblöcke: %d von %d bestanden" % (sum(1 for p in nj if p[2]), len(nj)))
    fehl = [p for p in pruef if p[0].endswith("j") and not p[2]]
    z.append("  fehlgeschlagene Einzelblöcke: %s" % ("keine" if not fehl else "%d, die ersten: %s" % (
        len(fehl), "; ".join("%s (%s)" % (p[1], p[3]) for p in fehl[:8]))))
    z.append("")
    for a, e, ziel in ABSCHNITTE:
        alt = abschnitt_alt(a, e)
        z.append(alt if alt else "%s (%s)\nnoch nicht gelaufen\n%s" % (a, ziel, e))
        z.append("")
    z.append(ergebniszeile)
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(z) + "\n")


def aufraeumen():
    """Baureste löschen: Vektoren (neu erzeugbar, groß), obj_dir, alle Dateien über 1 MB; kleine Ergebnisdateien bleiben"""
    for d in (VEK, ZUS):
        shutil.rmtree(d, ignore_errors=True)
    for wurzel, ordner, _ in os.walk(B):
        if "obj_dir" in ordner:
            shutil.rmtree(os.path.join(wurzel, "obj_dir"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            try:
                if os.path.getsize(p) > 1 << 20:
                    os.remove(p)
            except OSError:
                pass


def werkzeug_versionen():
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    return "%s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__)


def maxapp_von(reihe):
    return max((b["its"] + 1) * b["n"] for b in reihe) + 16


def alles():
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)
    tab, erg, reihe = [], {}, []
    try:
        k1_lint()
        k2_grenzen()
        reihe = k3_vektoren()
        liste = os.path.join(B, "bloecke.txt")
        schreibe_liste(reihe, liste)
        exe = k4_bau(maxapp=maxapp_von(reihe))
        if exe:
            erg = k5_laeufe(exe, reihe, liste)
            zv = erg["voll"][1]
            if len(zv) == len(reihe):
                tab = k6_takte(reihe, zv)
                k7_hintereinander(reihe, erg)
            else:
                merke("K6", "Takte je Stufe", False, "kein vollständiger Lauf „voll“")
    except Exception as e:                                           # noqa: BLE001
        import traceback
        traceback.print_exc()
        merke("K0", "Ablauf", False, "Ausnahme: %r" % e)
    finally:
        aufraeumen()
    n = len(pruef)
    nf = sum(1 for p in pruef if not p[2])
    zeile = "NG_TB_RESULT ldpc_dec_core %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", n, nf)
    bericht(tab, erg, reihe, zeile, werkzeug_versionen())
    print(zeile, flush=True)
    return nf == 0


# ---------------------------------------------------------------------------------------------------- Mutanten
# Gleichwertige Veränderungen: zwei Regeln des Modells wirken nur auf die gestauchte Ablage, nicht auf R, L oder
# die Ausgabe – der Lauf muss PASS bleiben (sonst stimmt die Begründung nicht):
#   Q = 0 zählt positiv:  ist ein Q_t = 0, dann ist m1 = 0, also rho1 = 0 und alle anderen Kanten bekommen R = 0,
#                         gleich mit welchem Vorzeichen; die Kante selbst bekommt (sigma_t xor pi)·rho2, und sigma_t
#                         und pi kippen gemeinsam.
#   t* = erstes Minimum:  bei gleichem Minimum ist m2 = m1, also rho2 = rho1 – welche Kante t* heißt, ist gleich.
GLEICHWERTIG = (
    ("null_zaehlt_negativ", "ng_ldpc_dec_spur.v",
     [("s2_sg    <= s1_q[8];", "s2_sg    <= s1_q[8] || (s1_q == 9'd0);")]),
    ("letztes_minimum", "ng_ldpc_dec_spur.v",
     [("if (s2_a < m1) begin", "if (s2_a <= m1) begin")]),
)

MUTANTEN = (
    # Name, Datei, [(alt, neu), …] – jeder Mutant muss im Lauf ohne Lücken als FAIL erkannt werden
    ("norm_aufgerundet", "ng_ldpc_dec_spur.v",
     [("wire [9:0] m1_mal3 = {2'b00, m1} + {1'b0, m1, 1'b0};", "wire [9:0] m1_mal3 = {2'b00, m1} + {1'b0, m1, 1'b0} + 10'd3;"),
      ("wire [9:0] m2_mal3 = {2'b00, m2} + {1'b0, m2, 1'b0};", "wire [9:0] m2_mal3 = {2'b00, m2} + {1'b0, m2, 1'b0} + 10'd3;")]),
    ("vorzeichen_ohne_paritaet", "ng_ldpc_dec_spur.v",
     [("f_sg <= sgv ^ {19{par}};", "f_sg <= sgv;")]),
    ("fuellgrenze_eins_spaeter", "ng_ldpc_dec_core.v",
     [("wire h4_fa = ({1'b0, h4_aa} >= kq) && ({1'b0, h4_aa} < kkq);",
       "wire h4_fa = ({1'b0, h4_aa} > kq) && ({1'b0, h4_aa} < kkq);"),
      ("wire h4_fb = ({1'b0, h4_ab} >= kq) && ({1'b0, h4_ab} < kkq);",
       "wire h4_fb = ({1'b0, h4_ab} > kq) && ({1'b0, h4_ab} < kkq);")]),
    ("bank_ohne_adresse_b", "ng_ldpc_dec_core.v",
     [("wire [11:0] rd_a   = h4_v ? (h4_nb[x] ? h4_ab : h4_aa) : oa;", "wire [11:0] rd_a   = h4_v ? h4_aa : oa;")]),
    ("saettigung_minus256", "ng_ldpc_dec_spur.v",
     [("sat9 = (x[9:8] != 2'b11 || x[7:0] == 8'd0) ? 9'h101 : x[8:0];",
       "sat9 = (x[9:8] != 2'b11 || x[7:0] == 8'd0) ? 9'h100 : x[8:0];")]),
    ("zweites_minimum_fehlt", "ng_ldpc_dec_spur.v",
     [("w1_mag   <= (w0_t == f_ts) ? f_r2 : f_r1;", "w1_mag   <= f_r1;")]),
    ("abbruch_ohne_vorzeichenwechsel", "ng_ldpc_dec_spur.v",
     [("assign w2_unruhig = w2_v && ((hn != w2_alt) || (w2_last && par_n));",
       "assign w2_unruhig = w2_v && (w2_last && par_n);")]),
    ("abbruch_ohne_paritaet", "ng_ldpc_dec_spur.v",
     [("assign w2_unruhig = w2_v && ((hn != w2_alt) || (w2_last && par_n));",
       "assign w2_unruhig = w2_v && (hn != w2_alt);")]),
    ("fuellbits_ohne_schreibsperre", "ng_ldpc_dec_core.v",
     [("wr_we <= w2_v && akt[x] && !(wr_b ? w2_fb : w2_fa);", "wr_we <= w2_v && akt[x];")]),
    ("erster_durchlauf_mit_alten_nachrichten", "ng_ldpc_dec_spur.v",
     [("s0_mag   <= it1 ? 6'd0 : ((v_t == alt_ts) ? alt_r2 : alt_r1);",
       "s0_mag   <= (v_t == alt_ts) ? alt_r2 : alt_r1;")]),
    ("schichten_ueberlappen", "ng_ldpc_dec_core.v",
     [("assign w2_ende = w2_v && w2_llast;", "assign w2_ende = h4_v && h4_k[7];")]),
    ("rotator_rueckweg", "ng_ldpc_dec_core.v",
     [("wire [1:0]  von_s  = (nr - w2_sr) & pm;", "wire [1:0]  von_s  = (nr + w2_sr) & pm;")]),
    ("zeilen_ueber_rl", "ng_ldpc_dec_core.v",
     [("if (mrest == 46'd0 || row > rl) begin", "if (mrest == 46'd0 || row > 6'd45) begin")]),
    ("max_it_fest", "ng_ldpc_dec_core.v",
     [("if (ruhig || it >= maxit) begin", "if (ruhig || it >= 5'd20) begin")]),
)


def mutanten():
    """Veränderte Kerne gegen die ganze Blockliste (Lauf ohne Lücken): MUTANTEN müssen FAIL ergeben, GLEICHWERTIG PASS"""
    global pruef
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)
    t0 = time.time()
    zeilen = []
    n_ok = 0
    alle = [(m, False) for m in MUTANTEN] + [(m, True) for m in GLEICHWERTIG]
    try:
        reihe = k3_vektoren()
        ok_vek = all(p[2] for p in pruef)
        pruef = []
        liste = os.path.join(B, "bloecke.txt")
        schreibe_liste(reihe, liste)
        maxapp = maxapp_von(reihe)
        vorb = []
        for (name, datei, ers), gleich in alle:
            d = os.path.join(B, "mut_" + name)
            os.makedirs(d, exist_ok=True)
            quelle = open(os.path.join(RTL, datei)).read()
            eindeutig = all(quelle.count(a) == 1 for a, _ in ers)
            for a, n in ers:
                quelle = quelle.replace(a, n)
            with open(os.path.join(d, datei), "w") as f:
                f.write(quelle)
            qs = [os.path.join(d, datei) if os.path.basename(q) == datei else q for q in QUELLEN]
            exe = k4_bau(d, qs, kz=None, maxapp=maxapp) if eindeutig else None
            vorb.append((name, d, eindeutig, exe, gleich))
        for i in range(0, len(vorb), 3):                          # je 3 Läufe gleichzeitig
            procs = []
            for name, d, eindeutig, exe, gleich in vorb[i: i + 3]:
                pre = os.path.join(d, "voll")
                if exe:
                    logf = open(pre + ".log", "wb")
                    procs.append((name, pre, logf, gleich, subprocess.Popen(
                        [exe] + sim_args(liste, len(reihe), pre, 0, 0, 0, 1, False), stdout=logf, stderr=subprocess.STDOUT)))
                else:
                    zeilen.append("  %-40s FEHLER %s" % (name, "Textstelle nicht eindeutig" if not eindeutig else "Bau gescheitert"))
            for name, pre, logf, gleich, p in procs:
                try:
                    p.wait(timeout=1200)
                except subprocess.TimeoutExpired:
                    p.kill()
                logf.close()
                summe, zl = lies_lauf(pre)
                n_bl = sum(1 for z, b in zip(zl, reihe) if b["n"] and (sum(z[5:10]) or z[2] != b["its"] or z[4] < 0))
                fail = summe.startswith("NG_TB_SIM FAIL")
                bestanden = summe.startswith("NG_TB_SIM PASS") if gleich else fail
                n_ok += bestanden
                if gleich:
                    text = "gleichwertig, bleibt PASS" if bestanden else "NICHT GLEICHWERTIG (FAIL)"
                else:
                    text = "erkannt (FAIL)" if bestanden else "NICHT ERKANNT"
                m = re.search(r"bytefehler=\d+ .*speicherfehler=\d+", summe)
                zeilen.append("  %-40s %-26s Blöcke mit Abweichung %3d von %d; %s"
                              % (name, text, n_bl, sum(1 for b in reihe if b["n"]), m.group(0) if m else "keine Summenzeile"))
                print(zeilen[-1], flush=True)
        if not ok_vek:
            zeilen.append("  Vektoren unvollständig (K3 nicht bestanden)")
            n_ok = -1
    finally:
        aufraeumen()
    kopf = "%s (make mutanten, %s, %.0f s): %d von %d wie erwartet\nAufruf: %s\nJede Zeile ändert eine Stelle des " \
           "RTL und läuft gegen die ganze Blockliste (Lauf ohne Lücken). %d Mutanten müssen als FAIL\nerkannt werden; " \
           "%d gleichwertige Veränderungen (Regeln, die nur die gestauchte Ablage betreffen: „Q = 0 zählt positiv“,\n" \
           "„t* = erstes Minimum“; Begründung in run_ldpc_dec_core.py) müssen PASS bleiben." % (
               ABSCHNITTE[0][0], datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), time.time() - t0, n_ok, len(alle),
               AUFRUF_MUT, len(MUTANTEN), len(GLEICHWERTIG))
    abschnitt_setzen(ABSCHNITTE[0][0], ABSCHNITTE[0][1], kopf + "\n" + "\n".join(zeilen) + "\n" + ABSCHNITTE[0][1])
    print("NG_TB_MUTANTEN %d von %d wie erwartet" % (n_ok, len(alle)))
    return n_ok == len(alle)


# ---------------------------------------------------------------------------------------------------- Synthese
def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    out = os.path.join(B, "synth")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    rc, _, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-log", os.path.join(out, "vivado.log"), "-source",
                       os.path.join(HERE, "synth_ooc.tcl"), "-tclargs", NG, out], os.path.join(out, "stdout.txt"),
                      cwd=out, timeout=2400)
    try:
        summe = open(os.path.join(out, "summary.txt")).read().strip()
    except OSError:
        summe = "keine summary.txt (rc=%d)" % rc
    a, e, _ = ABSCHNITTE[1]
    abschnitt_setzen(a, e, "%s (make synth, %s, %.0f s, rc=%d)\nAufruf: %s\n%s\n%s" % (
        a, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), sek, rc, AUFRUF_SYNTH, summe, e))
    for wurzel, _, dateien in os.walk(out):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > 1 << 20 or d.endswith(".dcp"):
                os.remove(p)
    shutil.rmtree(os.path.join(out, ".Xil"), ignore_errors=True)
    print(summe)
    return rc == 0


# ---------------------------------------------------------------------------------------------------- Icarus
IVL_STUFEN = (0, 4, 12)         # P = 2, BG1 mit Grad 19, größtes Zc


def icarus():
    """Gegenprobe mit einem zweiten Simulator (Icarus Verilog, vier Zustände: unbestimmte Anfangswerte von Registern
    und Speichern bleiben x und fielen im Vergleich auf). Kleine Blockliste: Stufen IVL_STUFEN, je die ersten 3 Blöcke
    aus ldpc_vektoren (schnell, spät, nicht dekodiert) und alle Zusatzblöcke; mit Lücken, zufälligem out_ready,
    Pausen und Resets mitten im Block."""
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)
    t0 = time.time()
    summe, rc, rcb, sek, reihe = "", -1, -1, 0.0, []
    try:
        for nr in IVL_STUFEN:
            _, zeilen = _vektoren_stufe(nr)
            reihe += bloecke_aus_vektoren(nr, zeilen)[:3] + zusatzbloecke(nr)
        for i, b in enumerate(reihe):
            b["schritt"] = schritt_fuer(i, b["n"])
            b["p"] = spuren(lf.Kode(b["nr"]).zc)
        d = os.path.join(B, "icarus")
        os.makedirs(d, exist_ok=True)
        liste = os.path.join(d, "bloecke.txt")
        schreibe_liste(reihe, liste)
        vvp = os.path.join(d, "tb.vvp")
        rcb, aus, _ = lauf(["iverilog", "-g2012", "-o", vvp, "-s", "tb_ldpc_dec_core",
                            '-Ptb_ldpc_dec_core.KANTEN_DATEI="%s"' % KANTEN, '-Ptb_ldpc_dec_core.TABELLE_DATEI="%s"' % TABELLE,
                            "-Ptb_ldpc_dec_core.MAXAPP=%d" % maxapp_von(reihe), TB, ROMV] + QUELLEN,
                           os.path.join(d, "iverilog_bau.log"))
        if rcb == 0:
            pre = os.path.join(d, "sim")
            rc, _, sek = lauf(["vvp", "-n", vvp] + sim_args(liste, len(reihe), pre, 1, 1, 1, 5, False, 4),
                              pre + ".log", timeout=1500)
            summe, _ = lies_lauf(pre)
    finally:
        aufraeumen()
    try:
        v = subprocess.run(["iverilog", "-V"], stdout=subprocess.PIPE, text=True).stdout.splitlines()[0]
    except (OSError, IndexError):
        v = "iverilog ?"
    a, e, _ = ABSCHNITTE[2]
    abschnitt_setzen(a, e, "%s (make icarus, %s, %.0f s)\nAufruf: %s\n%s; Bau rc=%d, Lauf rc=%d, %.0f s\n"
                     "%d Blöcke (Stufen %s: je 3 aus ldpc_vektoren und alle Zusatzblöcke), Lücken beim Laden, zufälliges "
                     "out_ready, Pausen, Resets mitten im Block\n%s\n%s" % (
                         a, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), time.time() - t0, AUFRUF_IVL, v, rcb, rc, sek,
                         len(reihe), ", ".join(map(str, IVL_STUFEN)), summe or "keine Summenzeile", e))
    print(summe or "keine Summenzeile")
    return summe.startswith("NG_TB_SIM PASS")


if __name__ == "__main__":
    if "--icarus" in sys.argv:
        sys.exit(0 if icarus() else 1)
    if "--synth" in sys.argv:
        sys.exit(0 if synth() else 1)
    if "--mutanten" in sys.argv:
        sys.exit(0 if mutanten() else 1)
    sys.exit(0 if alles() else 1)
