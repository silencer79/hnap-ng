#!/usr/bin/env python3
"""run_ldpc_enc.py – Prüfstand des LDPC-Kodierers ng/rtl/ng_ldpc_enc.v (mit ng/rtl/ng_ldpc_rom.v) von HNAP-NG.

Aufruf (schwerer Lauf, nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_enc all
      (= python3 ng/tb/ldpc_enc/run_ldpc_enc.py; Verilator-Bau mit -j 4, Läufe nacheinander)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_enc synth
      (= run_ldpc_enc.py --synth: Vivado 2022.2 out of context, Synthese + Implementierung bei 10 ns; trägt das
       Ergebnis in den Abschnitt „Synthese“ von ergebnis.txt ein)

Ablauf von „all“ (Prüfpunkte K1–K7, jeder zählt in checks):
  K1  verilator --lint-only -Wall für ng_ldpc_enc.v und ng_ldpc_rom.v: Rückgabe 0 und keine Meldung
  K2  ng/rtl/gen/ldpc_rom.py --pruefe besteht; neu erzeugte ROM-Dateien sind gleich ng/rtl/rom/*.hex
  K3  ROM-Inhalt gegen die Tabellen von ng/sim/ldpc_vektoren.py (tab/kanten.hex, zeilen.hex, paare.hex, stufen.hex)
  K4  Vektoren in build/vek: ldpc_vektoren.schreibe_kodierer (je Stufe × rv eine Zufallsnutzlast, Sollbits f.hex),
      dazu je Stufe × rv zwei weitere Zufallsnutzlasten, nur Nullen, nur Einsen mit Sollbits aus
      ldpc_fest.Kode.kodiere/sende_f (derselbe Weg wie ldpc_vektoren.kodierer_fall; für die f.hex-Nutzlast gegengeprüft);
      300 Aufträge und 2 mit dem unbelegten Stufenplatz 15, gemischt
  K5  Verilator-Bau des Prüfstands tb_ldpc_enc.v
  K6  Läufe „voll“ (keine Lücken, out_ready = 1, Aufträge direkt hintereinander – Taktmessung), „luecken1“ und
      „luecken2“ (zufällige Lücken am Byte-Eingang, zufälliges out_ready, zufällige Pausen zwischen Aufträgen, zwei
      Startwerte): je Lauf und Auftrag ein Prüfpunkt (alle E Bits, out_last), dazu je Lauf die Summenzeile des
      Prüfstands (Bytezahl, job_err, Protokoll, Port b des ROM)
  K7  Takte je Stufe aus „voll“ (größter Wert über rv und Nutzlasten) ≤ 53 125 (2 Symbole), kleinster = größter Wert
      = Formel im Kopf von ng_ldpc_enc.v
  K8  Mutanten von ng_ldpc_enc.v (Kerndrehung, Füllbits, Trichter, Verschachteler, erste Kante): der Lauf „voll“
      muss jeden als FAIL melden
  K9  Umlauf: Tabellen-ROM mit einem Prüfkode auf Platz 15 (ldpc_rom.py --umlauf: k 208, E 4160, QPSK; E > R und
      E/Qm > R, kommt in der Stufentabelle nicht vor), rv 0–3 × Zufall/Nullen/Einsen, dazwischen zwei reguläre
      Aufträge; Läufe ohne und mit Lücken
Schreibt ergebnis.txt (Aufruf, Ergebniszeile, Takte je Stufe, Prüfpunkte, Synthese) und druckt als letzte Zeile
  NG_TB_RESULT ldpc_enc PASS checks=<n> failed=0     (bzw. FAIL … failed=<m>)
Danach Baureste löschen: build/obj_dir, alle Dateien über 1 MB in build/.
"""
import datetime
import filecmp
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
RTL = os.path.join(NG, "rtl")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
ENC = os.path.join(RTL, "ng_ldpc_enc.v")
ROMV = os.path.join(RTL, "ng_ldpc_rom.v")
TB = os.path.join(HERE, "tb_ldpc_enc.v")
KANTEN = os.path.join(RTL, "rom", "ldpc_kanten.hex")
TABELLE = os.path.join(RTL, "rom", "ldpc_tabelle.hex")
GEN = os.path.join(RTL, "gen", "ldpc_rom.py")
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_enc all"
AUFRUF_SYNTH = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_enc synth"
BUDGET = 53125
JOBS = 4
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(RTL, "gen"))
import ldpc_fest as lf          # noqa: E402
import ldpc_rom                 # noqa: E402
import ldpc_vektoren as lv      # noqa: E402
import stufen                   # noqa: E402

pruef = []                      # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    if not ok or not k.endswith("j"):
        print("%-4s %-46s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


def lauf(cmd, log, cwd=None, timeout=900, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


def lies_hex(pfad):
    with open(pfad) as f:
        return [int(z, 16) for z in f.read().split()]


def schreibe_hex(pfad, werte, stellen):
    with open(pfad, "w") as f:
        f.write("".join("%0*X\n" % (stellen, int(v)) for v in werte))


# ---------------------------------------------------------------------------------------------------- K1–K3
def k1_lint():
    for name, datei in (("ng_ldpc_enc", ENC), ("ng_ldpc_rom", ROMV)):
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", name, datei],
                          os.path.join(LOG, "lint_%s.log" % name))
        merke("K1", "lint_%s (verilator -Wall)" % name, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_rom():
    rc, aus, _ = lauf([sys.executable, GEN, "--pruefe"], os.path.join(LOG, "ldpc_rom_pruefe.log"))
    m = re.search(r"Befunde: (\d+)", aus)
    merke("K2", "ldpc_rom.py --pruefe", rc == 0 and m and m.group(1) == "0", "rc=%d, %s" % (rc, m.group(0) if m else "?"))
    ordner = os.path.join(B, "rom")
    rc, _, _ = lauf([sys.executable, GEN, ordner], os.path.join(LOG, "ldpc_rom_erzeuge.log"))
    gleich = rc == 0 and all(filecmp.cmp(os.path.join(ordner, n), os.path.join(RTL, "rom", n), shallow=False)
                             for n in ("ldpc_kanten.hex", "ldpc_tabelle.hex"))
    merke("K2", "ROM-Dateien in ng/rtl/rom aktuell", gleich, "rc=%d" % rc)


def k3_tabellen():
    lv.schreibe_tabellen(VEK)
    t = os.path.join(VEK, "tab")
    kanten, zeilen, paare, st = (lies_hex(os.path.join(t, n)) for n in ("kanten.hex", "zeilen.hex", "paare.hex",
                                                                         "stufen.hex"))
    krom, trom = lies_hex(KANTEN), lies_hex(TABELLE)
    ok_k = len(krom) == 4096 and all((krom[a] & 0xFFFF) == kanten[a] for a in range(len(kanten))) \
        and all(x == 0 for x in krom[len(kanten):]) and all(x >> 17 == 0 for x in krom)
    # letzte Kante: genau die Adressen vor jedem Zeilenanfang (je Paar M + 1 Einträge in zeilen.hex)
    letzte = set()
    n_paar = len(paare) // 8
    for p in range(n_paar):
        M, z0 = paare[8 * p + 3], paare[8 * p + 6]
        for r in range(M):
            letzte.add(zeilen[z0 + r + 1] - 1)
    ok_l = all(((krom[a] >> 16) & 1) == (a in letzte) for a in range(len(kanten)))
    merke("K3", "Kanten-ROM = tab/kanten.hex, Merker L", ok_k and ok_l, "%d Kanten, %d Zeilen" % (len(kanten), len(letzte)))
    zt = trom[ldpc_rom.ZEIGER_START: ldpc_rom.ZEIGER_START + len(zeilen)]
    ok_z = [x & 0xFFF for x in zt] == zeilen
    for p in range(n_paar):
        M, z0 = paare[8 * p + 3], paare[8 * p + 6]
        ok_z &= all((zt[z0 + r] >> 12) == zeilen[z0 + r + 1] - zeilen[z0 + r] for r in range(M)) and zt[z0 + M] >> 12 == 0
    merke("K3", "Zeigertabelle = tab/zeilen.hex, Grad", ok_z, "%d Zeiger ab %d" % (len(zeilen), ldpc_rom.ZEIGER_START))
    ok_s = True
    for nr in range(len(stufen.STUFEN)):
        w = st[24 * nr: 24 * nr + 24]
        f = ldpc_rom.felder(trom, nr)
        ok_s &= (f["nr"], f["qm"], f["k"], f["k_bytes"], f["e"], f["bg"], f["zc"], f["K"], f["nf"], f["ncb"],
                 f["k0_0"], f["k0_1"], f["k0_2"], f["k0_3"], f["R"]) == tuple(w[i] for i in (0, 1, 2, 3, 4, 5, 6, 9, 10,
                                                                                            12, 13, 14, 15, 16, 17))
        ok_s &= f["zeigerbasis"] == ldpc_rom.ZEIGER_START + paare[8 * w[20] + 6] and f["fa"] == f["k"] - 2 * f["zc"]
        ok_s &= f["c_ring"] == (f["e"] // f["qm"]) % f["R"]
    ok_s &= all(x == 0 for x in trom[24 * 15: 24 * 16])
    merke("K3", "Stufentabelle = tab/stufen.hex", ok_s, "15 Stufen, Platz 15 leer")


# ---------------------------------------------------------------------------------------------------- K4 Vektoren
def schreibe_auftraege(reihe, ordner):
    """jobs.hex, bytes.hex, bits.hex für tb_ldpc_enc.v → (Bytes, Bits)"""
    jobs, alle_b, alle_f = [], [], []
    nbyte = nbit = 0
    for a in reihe:
        jobs += [a["nr"], a["rv"], len(a["bytes"]), len(a["bits"]), nbyte, nbit]
        alle_b.append(a["bytes"])
        alle_f.append(a["bits"])
        nbyte += len(a["bytes"])
        nbit += len(a["bits"])
    schreibe_hex(os.path.join(ordner, "jobs.hex"), jobs, 8)
    schreibe_hex(os.path.join(ordner, "bytes.hex"), np.concatenate(alle_b), 2)
    schreibe_hex(os.path.join(ordner, "bits.hex"), np.concatenate(alle_f), 1)
    return nbyte, nbit

def k4_vektoren():
    t0 = time.time()
    lv.schreibe_kodierer(VEK, 1)
    auftraege = []
    konsistent = True
    for nr in range(len(stufen.STUFEN)):
        kd = lf.Kode(nr)
        nb = kd.k // 8
        for rv in range(4):
            d = os.path.join(VEK, "kod_%03d" % (4 * nr + rv))
            info = lies_hex(os.path.join(d, "info.hex"))
            assert info[:4] == [nr, rv, nb, kd.e]
            p0 = np.array(lies_hex(os.path.join(d, "nutz.hex")), dtype=np.uint8)
            f0 = lies_hex(os.path.join(d, "f.hex"))
            rng = np.random.default_rng([20261127, nr, rv])
            last = np.stack([p0, rng.integers(0, 256, nb, dtype=np.uint8), rng.integers(0, 256, nb, dtype=np.uint8),
                             np.zeros(nb, np.uint8), np.full(nb, 255, np.uint8)])
            cw = kd.kodiere(lf.bytes_zu_bits(last, kd.k))
            f = kd.sende_f(cw, rv)
            konsistent &= [int(x) for x in f[0]] == f0
            for i, art in enumerate(("vek", "zufall1", "zufall2", "null", "eins")):
                auftraege.append({"nr": nr, "rv": rv, "art": art, "bytes": last[i], "bits": f[i]})
    merke("K4", "Sollbits = ldpc_vektoren f.hex (60 Fälle)", konsistent, "%.1f s" % (time.time() - t0))
    rng = np.random.default_rng(42)
    reihe = [auftraege[i] for i in rng.permutation(len(auftraege))]
    reihe.insert(0, {"nr": 15, "rv": 0, "art": "leer", "bytes": np.zeros(0, np.uint8), "bits": np.zeros(0, np.uint8)})
    reihe.insert(151, {"nr": 15, "rv": 3, "art": "leer", "bytes": np.zeros(0, np.uint8), "bits": np.zeros(0, np.uint8)})
    nbyte, nbit = schreibe_auftraege(reihe, B)
    merke("K4", "Aufträge erzeugt", len(reihe) == 302,
          "%d Aufträge (15 Stufen × rv 0–3 × 5 Nutzlasten + 2 leer), %d Bytes, %d Bits" % (len(reihe), nbyte, nbit))
    return reihe, nbyte, nbit


# ---------------------------------------------------------------------------------------------------- K5–K7
def k5_bau(ordner=None, tabelle=TABELLE, kz="K5", name="Verilator-Bau tb_ldpc_enc"):
    mdir = os.path.join(ordner or B, "obj_dir")
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_ldpc_enc", "-o", "tb",
                         '-GKANTEN_DATEI="%s"' % KANTEN, '-GTABELLE_DATEI="%s"' % tabelle, TB, ROMV, ENC],
                        os.path.join(ordner or LOG, "verilator_bau.log"), timeout=900)
    exe = os.path.join(mdir, "tb")
    merke(kz, name, rc == 0 and os.path.isfile(exe), "rc=%d, %.0f s" % (rc, sek))
    return exe if rc == 0 else None


def k6_lauf(exe, name, reihe, nbyte, nbit, gap, bp, jgap, seed, ordner=None, kz="K6"):
    ordner = ordner or B
    pre = os.path.join(ordner, "sim_" + name)
    args = ["+jobs=" + os.path.join(ordner, "jobs.hex"), "+bytes=" + os.path.join(ordner, "bytes.hex"),
            "+bits=" + os.path.join(ordner, "bits.hex"), "+njobs=%d" % len(reihe), "+nbytes=%d" % nbyte, "+nbits=%d" % nbit,
            "+gap=%d" % gap, "+bp=%d" % bp, "+jgap=%d" % jgap, "+seed=%d" % seed, "+rpt=" + pre + ".rpt",
            "+sum=" + pre + ".sum"]
    rc, aus, sek = lauf([exe] + args, pre + ".log", timeout=900)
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
    ok_lauf = rc == 0 and summe.startswith("NG_TB_SIM PASS") and len(zeilen) == len(reihe)
    merke(kz, "Lauf %s: Summenzeile" % name, ok_lauf, "%s (%.0f s)" % (summe or "keine Summenzeile", sek))
    for i, a in enumerate(reihe):
        if i < len(zeilen):
            z = zeilen[i]
            ok = z[1] == a["nr"] and z[2] == a["rv"] and z[6] == 0 and z[7] == 0 and (len(a["bits"]) == 0 or z[5] > 0)
            wert = "Takte %d, Bitfehler %d, last %d" % (z[5], z[6], z[7])
        else:
            ok, wert = False, "fehlt"
        merke(kz + "j", "%s Auftrag %d Stufe %d rv %d %s" % (name, i, a["nr"], a["rv"], a["art"]), ok, wert)
    return zeilen, summe, sek


def takte_formel(nr):
    """Takte nach der Formel im Kopf von ng_ldpc_enc.v (Zeitverhalten)"""
    f = ldpc_rom.felder(lies_hex(TABELLE), nr)
    zc = f["zc"]
    lw = ldpc_rom.wortbreite_log(zc)
    zw = zc >> lw
    kbf = 22 if f["bg"] == 1 else 10
    kl = lf.kantenliste(f["bg"], zc)
    n_r = n_u = 0
    for r in range(4):                                       # Phase A
        for i, (c, _) in enumerate(kl[r]):
            if i < len(kl[r]) - 1 and c < kbf:
                n_r += 1
            elif i < len(kl[r]) - 1 or r < 3:
                n_u += 1
    for r in range(f["rl"] + 1):                             # Phase CD
        if r == 3:
            n_u += len(kl[r])
        else:
            n_r += len(kl[r]) - 1
    n_s = f["rl"] + 1
    return 45 + (f["k"] >> lw) + (f["nf"] >> lw) + f["e"] + n_r * (zw + 2) + 2 * n_u + n_s * (zw + 5) + 2 * zw


def k7_takte(reihe, zeilen):
    je = {}
    for a, z in zip(reihe, zeilen):
        if a["nr"] < 15:
            je.setdefault(a["nr"], []).append(z[5])
    tab = []
    for nr in range(len(stufen.STUFEN)):
        f = ldpc_rom.felder(lies_hex(TABELLE), nr)
        lw = ldpc_rom.wortbreite_log(f["zc"])
        t = je.get(nr, [0])
        tf = takte_formel(nr)
        tab.append((nr, stufen.STUFEN[nr][2], f["bg"], f["zc"], 1 << lw, f["k_bytes"], f["e"], f["rl"], min(t), max(t),
                    tf))
        merke("K7", "Takte Stufe %2d ≤ %d, = Formel" % (nr, BUDGET), 0 < max(t) <= BUDGET and min(t) == max(t) == tf,
              "%d … %d, Formel %d" % (min(t), max(t), tf))
    return tab


MUTANTEN = (
    # Name, alt, neu (in ng_ldpc_enc.v; der Prüfstand muss jeden Mutanten im Lauf „voll“ als FAIL erkennen)
    ("kern_ohne_drehung", "wire [8:0] a_teil   = teile(ash, lw);", "wire [8:0] a_teil   = teile(9'd0, lw);"),
    ("fuell_nicht_ueberspringen", "d1 <= (og < fa) ? og : (og + {2'b00, nf});", "d1 <= og;"),
    ("trichter_ohne_versatz", "stueck <= fenster(tr_v, a2_o) & maske(lw);", "stueck <= fenster(tr_v, 3'd0) & maske(lw);"),
    ("verschachteler_qm1", "wire        oi_wrap  = ({1'b0, oi} == (qm - 4'd1));",
     "wire        oi_wrap  = ({1'b0, oi} == 4'd0);"),
    ("erste_kante_xor", "acc[acc_a] <= a3_f ? stueck : (acc_q ^ stueck);", "acc[acc_a] <= acc_q ^ stueck;"),
)


def k8_mutanten(reihe, nbyte, nbit):
    quelle = open(ENC).read()
    for name, alt, neu in MUTANTEN:
        if quelle.count(alt) != 1:
            merke("K8", "Mutant %s" % name, False, "Textstelle nicht eindeutig")
            continue
        d = os.path.join(B, "mut_" + name)
        os.makedirs(d, exist_ok=True)
        mv = os.path.join(d, "ng_ldpc_enc.v")
        with open(mv, "w") as f:
            f.write(quelle.replace(alt, neu))
        mdir = os.path.join(d, "obj_dir")
        rc, _, _ = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_ldpc_enc", "-o", "tb", '-GKANTEN_DATEI="%s"' % KANTEN,
                         '-GTABELLE_DATEI="%s"' % TABELLE, TB, ROMV, mv], os.path.join(d, "bau.log"))
        if rc != 0:
            merke("K8", "Mutant %s" % name, False, "Bau rc=%d" % rc)
            continue
        pre = os.path.join(d, "voll")
        lauf([os.path.join(mdir, "tb"), "+jobs=" + os.path.join(B, "jobs.hex"), "+bytes=" + os.path.join(B, "bytes.hex"),
              "+bits=" + os.path.join(B, "bits.hex"), "+njobs=%d" % len(reihe), "+nbytes=%d" % nbyte,
              "+nbits=%d" % nbit, "+rpt=" + pre + ".rpt", "+sum=" + pre + ".sum"], pre + ".log", timeout=900)
        try:
            summe = open(pre + ".sum").read().strip()
        except OSError:
            summe = "keine Summenzeile"
        m = re.search(r"bitfehler=(\d+)", summe)
        merke("K8", "Mutant %s erkannt" % name, summe.startswith("NG_TB_SIM FAIL"),
              "Bitfehler %s" % (m.group(1) if m else "?"))
        shutil.rmtree(mdir, ignore_errors=True)


def k9_umlauf():
    """Umlauf: Prüf-Tabellen-ROM mit Platz 15 = k 208, E 4160, QPSK (E > R, E/Qm > R), dazwischen zwei reguläre Stufen"""
    ordner = os.path.join(B, "umlauf")
    os.makedirs(ordner, exist_ok=True)
    tab = ldpc_rom.schreibe_umlauf(ordner)
    u = ldpc_rom.UMLAUF
    kd = lf.Kode(k=u["k"], e=u["e"], qm=u["qm"])
    rng = np.random.default_rng(915)
    reihe = []
    for rv in range(4):
        nb = np.stack([rng.integers(0, 256, kd.k // 8, dtype=np.uint8), np.zeros(kd.k // 8, np.uint8),
                       np.full(kd.k // 8, 255, np.uint8)])
        f = kd.sende_f(kd.kodiere(lf.bytes_zu_bits(nb, kd.k)), rv)
        for i, art in enumerate(("zufall", "null", "eins")):
            reihe.append({"nr": 15, "rv": rv, "art": "umlauf_" + art, "bytes": nb[i], "bits": f[i]})
    for pos, (nr, rv) in ((4, (0, 1)), (9, (14, 2))):
        k2 = lf.Kode(nr)
        nb = rng.integers(0, 256, (1, k2.k // 8), dtype=np.uint8)
        reihe.insert(pos, {"nr": nr, "rv": rv, "art": "zufall", "bytes": nb[0],
                           "bits": k2.sende_f(k2.kodiere(lf.bytes_zu_bits(nb, k2.k)), rv)[0]})
    nbyte, nbit = schreibe_auftraege(reihe, ordner)
    merke("K9", "Umlauf-Fälle erzeugt", kd.umlauf and len(reihe) == 14,
          "Platz 15: BG%d Zc %d, R %d, E %d (%.2f Ringlängen), 12 Aufträge + 2 reguläre"
          % (kd.bg, kd.zc, kd.ring_laenge, kd.e, kd.e / kd.ring_laenge))
    exe = k5_bau(ordner, tab, "K9", "Verilator-Bau mit Umlauf-Tabelle")
    if exe:
        for name, gap, bp, jgap, seed in (("umlauf_voll", 0, 0, 0, 1), ("umlauf_luecken", 1, 1, 1, 3)):
            k6_lauf(exe, name, reihe, nbyte, nbit, gap, bp, jgap, seed, ordner, "K9")


# ---------------------------------------------------------------------------------------------------- Bericht
SYN_A, SYN_E = "--- Synthese", "--- Ende Synthese"


def synth_abschnitt_alt():
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        return None
    if SYN_A in text and SYN_E in text:
        return text[text.index(SYN_A): text.index(SYN_E) + len(SYN_E)]
    return None


def bericht(tab, laeufe, ergebniszeile, werkzeuge):
    z = []
    z.append("# ng/tb/ldpc_enc – Prüfstand LDPC-Kodierer ng/rtl/ng_ldpc_enc.v + ng/rtl/ng_ldpc_rom.v (HNAP-NG)")
    z.append("Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    z.append("Aufruf:     %s" % AUFRUF)
    z.append("Werkzeuge:  %s" % werkzeuge)
    z.append("Ergebnis:   %s" % ergebniszeile)
    z.append("")
    z.append("Takte je Stufe (Lauf „voll“: Annahme des Auftrags bis Übernahme des letzten Bits, beide mitgezählt; Ein- und")
    z.append("Ausgabe ohne Lücken; je Stufe 4 rv × 5 Nutzlasten, kleinster … größter Wert; Grenze 53 125 = 2 Symbole):")
    z.append("Nr Stufe       BG  Zc  W  k/8    E  rl   Takte min   max  Anteil  Formel (Kopf ng_ldpc_enc.v)")
    for nr, name, bg, zc, w, kb, e, rl, tmin, tmax, tf in tab:
        z.append("%2d %-11s  %d %3d  %d  %3d %4d  %2d  %10d %5d  %5.1f %%  %6d" % (nr, name, bg, zc, w, kb, e, rl, tmin,
                                                                                tmax, 100.0 * tmax / BUDGET, tf))
    z.append("")
    z.append("Läufe (Takte gesamt = Takte des ganzen Simulationslaufs):")
    for name, summe, sek in laeufe:
        z.append("  %-9s %s  [%.0f s]" % (name, summe, sek))
    z.append("")
    z.append("Prüfpunkte (Einzelaufträge K6j/K9j – je Lauf und Auftrag alle E Bits und out_last – zusammengefasst):")
    for k, name, ok, wert in pruef:
        if not k.endswith("j"):
            z.append("  %-4s %-46s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    for kz in ("K6j", "K9j"):
        nj = [p for p in pruef if p[0] == kz]
        z.append("  %-4s Einzelaufträge: %d von %d bestanden" % (kz, sum(1 for p in nj if p[2]), len(nj)))
    z.append("  fehlgeschlagene Einzelaufträge: %s"
             % (", ".join(p[1] for p in pruef if p[0].endswith("j") and not p[2]) or "keine"))
    z.append("")
    alt = synth_abschnitt_alt()
    z.append(alt if alt else "%s (make synth)\nnoch nicht gelaufen\n%s" % (SYN_A, SYN_E))
    z.append("")
    z.append(ergebniszeile)
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(z) + "\n")


def aufraeumen():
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


def alles():
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)
    try:
        k1_lint()
        k2_rom()
        k3_tabellen()
        reihe, nbyte, nbit = k4_vektoren()
        exe = k5_bau()
        laeufe, tab = [], []
        if exe:
            zeilen_voll = None
            for name, gap, bp, jgap, seed in (("voll", 0, 0, 0, 1), ("luecken1", 1, 1, 1, 1), ("luecken2", 1, 1, 1, 7)):
                zeilen, summe, sek = k6_lauf(exe, name, reihe, nbyte, nbit, gap, bp, jgap, seed)
                laeufe.append((name, summe, sek))
                if name == "voll":
                    zeilen_voll = zeilen
            if zeilen_voll and len(zeilen_voll) == len(reihe):
                tab = k7_takte(reihe, zeilen_voll)
            else:
                merke("K7", "Takte je Stufe", False, "kein vollständiger Lauf „voll“")
            k8_mutanten(reihe, nbyte, nbit)
        k9_umlauf()
    except Exception as e:                                           # noqa: BLE001
        merke("K0", "Ablauf", False, "Ausnahme: %r" % e)
        tab, laeufe = [], []
    finally:
        aufraeumen()
    n = len(pruef)
    nf = sum(1 for p in pruef if not p[2])
    zeile = "NG_TB_RESULT ldpc_enc %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", n, nf)
    bericht(tab, laeufe, zeile, werkzeug_versionen())
    print(zeile, flush=True)
    return nf == 0


# ---------------------------------------------------------------------------------------------------- Synthese
def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    out = os.path.join(B, "synth")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    rc, _, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-log", os.path.join(out, "vivado.log"), "-source",
                       os.path.join(HERE, "synth_ooc.tcl"), "-tclargs", NG, out], os.path.join(out, "stdout.txt"),
                      cwd=out, timeout=1800)
    try:
        summe = open(os.path.join(out, "summary.txt")).read().strip()
    except OSError:
        summe = "keine summary.txt (rc=%d)" % rc
    abschnitt = "%s (make synth, %s, %.0f s, rc=%d)\nAufruf: %s\n%s\n%s" % (
        SYN_A, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), sek, rc, AUFRUF_SYNTH, summe, SYN_E)
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        text = ""
    if SYN_A in text and SYN_E in text:
        text = text[: text.index(SYN_A)] + abschnitt + text[text.index(SYN_E) + len(SYN_E):]
    else:
        text = text + "\n" + abschnitt + "\n"
    with open(ERGEBNIS, "w") as f:
        f.write(text)
    # Baureste der Synthese: nur Berichte und Zusammenfassung behalten
    for wurzel, _, dateien in os.walk(out):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > 1 << 20 or d.endswith(".dcp"):
                os.remove(p)
    shutil.rmtree(os.path.join(out, ".Xil"), ignore_errors=True)
    print(summe)
    return rc == 0


if __name__ == "__main__":
    if "--synth" in sys.argv:
        sys.exit(0 if synth() else 1)
    sys.exit(0 if alles() else 1)
