#!/usr/bin/env python3
"""run_spitze.py - Prüfstand ng/tb/spitze für ng/rtl/ng_spitze.v (Spitzenbegrenzung des Senders, Stand C4q)

  K1  verilator --lint-only -Wall für ng_spitze: Exit 0, keine Meldung
  K2  ng/rtl/rom/spitze_kern.hex gleicht der Ausgabe von ng/sim/spitze_fest.py rom
  K3  Bau tb_spitze (vier Übersetzer) und Lauf gegen die Vektoren aus ng/sim/spitze_fest.py vektoren: Ausgang Wert für
      Wert wie das Modell (drei Schwellen, zwei Taktmuster), Zähler, Durchreichen mit en = 0, err_ovr

Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT spitze PASS checks=<n> failed=0  (bzw. FAIL).
"""
import filecmp
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
RTL = os.path.join(NG, "rtl")
SIM = os.path.join(NG, "sim")
B = os.path.join(HERE, "build")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
JOBS = 4


def lauf(cmd, log, timeout=900, cwd=None):
    with open(log, "w") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=cwd)
    with open(log) as f:
        return r.returncode, f.read()


def main():
    os.makedirs(B, exist_ok=True)
    zeilen = ["Prüfstand ng/tb/spitze (ng_spitze, Stand C4q)", ""]
    n = f = 0

    rc, aus = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "--top-module", "ng_spitze",
                    os.path.join(RTL, "ng_spitze.v")], os.path.join(B, "lint.log"))
    ok = rc == 0 and not aus.strip()
    n += 1
    f += 0 if ok else 1
    zeilen.append("K1 lint ng_spitze: %s" % ("PASS" if ok else "FAIL (build/lint.log)"))

    umg = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    with open(os.path.join(B, "vektoren.log"), "w") as fh:
        r1 = subprocess.run([sys.executable, os.path.join(SIM, "spitze_fest.py"), "rom", B], stdout=fh,
                            stderr=subprocess.STDOUT, env=umg)
        r2 = subprocess.run([sys.executable, os.path.join(SIM, "spitze_fest.py"), "vektoren", B], stdout=fh,
                            stderr=subprocess.STDOUT, env=umg)
    ok = r1.returncode == 0 and filecmp.cmp(os.path.join(B, "spitze_kern.hex"),
                                            os.path.join(RTL, "rom", "spitze_kern.hex"), shallow=False)
    n += 1
    f += 0 if ok else 1
    zeilen.append("K2 spitze_kern.hex wie das Modell: %s" % ("PASS" if ok else "FAIL"))

    mdir = os.path.join(B, "obj")
    rc, aus = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "-j", str(JOBS), "--Mdir", mdir, "--top-module", "tb_spitze", "-o", "tb",
                    os.path.join(HERE, "tb_spitze.v"), os.path.join(RTL, "ng_spitze.v")],
                   os.path.join(B, "bau.log"))
    exe = os.path.join(mdir, "tb")
    if rc != 0 or not os.path.isfile(exe) or r2.returncode != 0:
        n += 1
        f += 1
        zeilen.append("K3 Bau oder Vektoren: FAIL (build/bau.log, build/vektoren.log)")
    else:
        rc, aus = lauf([exe], os.path.join(B, "sim.log"), cwd=B)
        m = re.search(r"NG_TB_RESULT spitze (PASS|FAIL) checks=(\d+) failed=(\d+)", aus)
        if not m:
            n += 1
            f += 1
            zeilen.append("K3 Lauf: FAIL (keine Ergebniszeile, build/sim.log)")
        else:
            n += int(m.group(2))
            f += int(m.group(3))
            zeilen.append("K3 Testbench: %s checks=%s failed=%s" % m.groups())
            zeilen += [z for z in aus.splitlines() if z.startswith(("FEHL", "INFO"))][:30]

    zeile = "NG_TB_RESULT spitze %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)
    zeilen += ["", zeile]
    with open(ERGEBNIS, "w") as fh:
        fh.write("\n".join(zeilen) + "\n")
    print(zeile)
    return 0 if f == 0 and n > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
