#!/usr/bin/env python3
"""vergleich_c2.py – C3.12: die Läufe der Schritte 1, 2 und 6 (szenarien, szenarien_sw, szenarien_ton; Tafeln symtab_ng1
… ng3, ohne die Kanäle von C3) einmal mit dem RTL des Stands C2 (ng/stand/c2_rtl, Prüfstand tb_tx_top.v des Stands C2 aus
ng/stand/c2_fertig_2026-11-29.tar.gz) und einmal mit dem lebenden RTL (Kompilat von Schritt 1, build/obj_dir/tb)
simulieren und vergleichen: Mitschrift o.log Zeile für Zeile samt Takt (ohne die Zeilen WB, U1, SB, die nur der
Prüfstand C3 schreibt), Abtaststrom o.smp (I, Q, Sättigung, tx_first, PTT) und Summen o.sum (ohne N_SB_TX).
Kein Prüfpunkt; das Ergebnis steht in build/erg/c2_vergleich.json und geht über --abschluss in ergebnis.txt ein (mit den
sha256 der Sender-Quellen; passen sie nicht mehr, vermerkt der Abschluss den Vergleich als veraltet).

Aufruf (in der Slice, zwei Simulationen nebeneinander, Bau mit -j 4):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- python3 ng/tb/tx_top/vergleich_c2.py --bau
  … vergleich_c2.py --laeufe NAME[,NAME …]      (je Aufruf unter 500 s: Bestand, sw_*, ton_* getrennt)
  … vergleich_c2.py --zusammenfassen            (build/erg/c2_vergleich.json aus build/c2/teil_*.txt)
"""
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_argv, sys.argv = sys.argv, [sys.argv[0]]
import run_tx_top as T          # noqa: E402

NG = T.NG
C2 = os.path.join(T.B, "c2")
TAR = os.path.join(NG, "stand", "c2_fertig_2026-11-29.tar.gz")
C2RTL = os.path.join(NG, "stand", "c2_rtl")
NUR_C3 = ("WB", "U1", "SB")
QUELLEN = ("ng_tx_ctl.v", "ng_tx_coder.v", "ng_tx_top.v", "ng_ofdm_tx.v", "ng_tx_slot.v", "ng_axil_regs.v")


def sha_quellen():
    return {q: hashlib.sha256(open(os.path.join(T.RTL, q), "rb").read()).hexdigest()[:16] for q in QUELLEN}


def bau():
    os.makedirs(C2, exist_ok=True)
    with tarfile.open(TAR) as t:
        f = t.extractfile("ng/tb/tx_top/tb_tx_top.v")
        open(os.path.join(C2, "tb_tx_top.v"), "wb").write(f.read())
    md = os.path.join(C2, "obj_dir")
    shutil.rmtree(md, ignore_errors=True)
    rc, aus, sek = T.lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(T.JOBS), "--Mdir", md,
                           "--top-module", "tb_tx_top", "-o", "tb", "-y", C2RTL, "-y", T.FRTL, "-y", T.COMMON,
                           '-GROM_DIR="%s/"' % os.path.join(T.FRTL, "rom"), '-GNROM_DIR="%s/"' % os.path.join(C2RTL, "rom"),
                           os.path.join(C2, "tb_tx_top.v")], os.path.join(C2, "bau.log"), timeout=1800)
    print("Bau Stand C2: rc %d, %.0f s" % (rc, sek))
    return rc


def lies(pfad):
    try:
        return open(pfad).read().splitlines()
    except OSError:
        return None


def laeufe(namen):
    exe2, exe3 = os.path.join(C2, "obj_dir", "tb"), os.path.join(T.B, "obj_dir", "tb")
    T.LAUF = os.path.join(C2, "lauf")
    alle = {r["name"]: r for r in T.szenarien() + T.szenarien_sw() + T.szenarien_ton()}
    zeilen = []
    for n in namen:
        d, args = T.vorbereiten(alle[n])
        procs = []
        for tag, exe in (("c2", exe2), ("c3", exe3)):
            a = [x if not x.startswith("+out=") else "+out=" + os.path.join(d, tag) for x in args]
            for e in (".smp", ".log", ".sum"):
                if os.path.exists(os.path.join(d, tag + e)):
                    os.remove(os.path.join(d, tag + e))
            procs.append(subprocess.Popen([exe] + a, stdout=open(os.path.join(d, tag + ".out"), "w"),
                                          stderr=subprocess.STDOUT))
        rc = [p.wait(timeout=900) for p in procs]
        l2 = lies(os.path.join(d, "c2.log")) or []
        l3a = lies(os.path.join(d, "c3.log")) or []
        l3 = [z for z in l3a if z.split()[:1] and z.split()[0] not in NUR_C3]
        s2, s3 = lies(os.path.join(d, "c2.smp")), lies(os.path.join(d, "c3.smp"))
        m2 = lies(os.path.join(d, "c2.sum")) or []
        m3 = [z for z in (lies(os.path.join(d, "c3.sum")) or []) if not z.startswith("N_SB_TX")]
        diff = [z for z in difflib.unified_diff(l2, l3, lineterm="", n=0) if z[:1] in "+-" and z[:3] not in ("+++", "---")]
        zeilen.append("%-11s rc %s; o.log %s (%d Zeilen, %d Differenzzeilen); o.smp %s (%d Werte); o.sum %s" % (
            n, rc, "gleich" if l2 == l3 and l2 else "ANDERS", len(l2), len(diff),
            "gleich" if s2 == s3 and s2 else "ANDERS", len(s2 or []), "gleich" if m2 == m3 and m2 else "ANDERS"))
        zeilen += ["    %s %s" % ("Stand C2:" if z[0] == "-" else "Stand C3:", z[1:]) for z in diff[:16]]
        print(zeilen[-1 - min(len(diff), 16)], flush=True)
        for tag in ("c2", "c3"):
            for e in (".smp", ".log"):
                if os.path.exists(os.path.join(d, tag + e)):
                    os.remove(os.path.join(d, tag + e))
    with open(os.path.join(C2, "teil_%s.txt" % namen[0]), "w") as f:
        f.write("\n".join(zeilen) + "\n")


def zusammenfassen():
    z = []
    for fn in sorted(os.listdir(C2)):
        if fn.startswith("teil_") and fn.endswith(".txt"):
            z += open(os.path.join(C2, fn)).read().splitlines()
    os.makedirs(T.ERG, exist_ok=True)
    json.dump(dict(sha=sha_quellen(), zeilen=z), open(os.path.join(T.ERG, "c2_vergleich.json"), "w"), ensure_ascii=False)
    print("%d Zeilen nach build/erg/c2_vergleich.json" % len(z))


if __name__ == "__main__":
    if "--bau" in _argv:
        sys.exit(bau())
    if "--laeufe" in _argv:
        laeufe(_argv[_argv.index("--laeufe") + 1].split(","))
    if "--zusammenfassen" in _argv:
        zusammenfassen()
