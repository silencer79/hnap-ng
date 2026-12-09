#!/usr/bin/env python3
"""run_vorverz.py - Prüfstand ng/tb/vorverz für ng/rtl/ng_vorverz.v (Vorverzerrung des Senders, Stand C4r)

  K1  verilator --lint-only -Wall für ng_vorverz: Exit 0, keine Meldung
  K2  Vektoren aus ng/sim/vorverz_fest.py vektoren (Selbstprüfung des Modells: Einheit gibt den Eingang zurück,
      Zufall und Vorverzerrung laufen teils an den Anschlag, p_q erreicht 2^31)
  K3  LAT (localparam in ng/rtl/ng_vorverz.v) höchstens 10 (ng/fpga/c4r_naht.md §2)
  K4  Bau tb_vorverz (vier Übersetzer, Parameter LAT aus K3) und Lauf: Ausgang Wert für Wert wie das Modell mit drei
      Tafeln, je ein Wert pro Takt und mit Lücken, Latenz LAT, sat und sat_clr, en = 0 reicht im selben Takt durch,
      Tafel nach dem Laden = Einheit, Schreiben der Tafel über tab_we

Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT vorverz PASS checks=<n> failed=0  (bzw. FAIL).
"""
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
LAT_MAX = 10


def lauf(cmd, log, timeout=900, cwd=None, env=None):
    with open(log, "w") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=cwd, env=env)
    with open(log) as f:
        return r.returncode, f.read()


def main():
    os.makedirs(B, exist_ok=True)
    zeilen = ["Prüfstand ng/tb/vorverz (ng_vorverz, Stand C4r)", ""]
    n = f = 0

    rc, aus = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "--top-module", "ng_vorverz",
                    os.path.join(RTL, "ng_vorverz.v")], os.path.join(B, "lint.log"))
    ok = rc == 0 and not aus.strip()
    n += 1
    f += 0 if ok else 1
    zeilen.append("K1 lint ng_vorverz: %s" % ("PASS" if ok else "FAIL (build/lint.log)"))

    umg = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    rc, aus = lauf([sys.executable, os.path.join(SIM, "vorverz_fest.py"), "vektoren", B],
                   os.path.join(B, "vektoren.log"), env=umg)
    ok_vek = rc == 0
    n += 1
    f += 0 if ok_vek else 1
    zeilen.append("K2 Vektoren aus dem Modell: %s" % ("PASS" if ok_vek else "FAIL (build/vektoren.log)"))
    zeilen += ["   " + z for z in aus.splitlines() if ok_vek]

    with open(os.path.join(RTL, "ng_vorverz.v")) as fh:
        m = re.search(r"localparam\s+integer\s+LAT\s*=\s*(\d+)\s*;", fh.read())
    lat = int(m.group(1)) if m else -1
    ok = 1 <= lat <= LAT_MAX
    n += 1
    f += 0 if ok else 1
    zeilen.append("K3 LAT = %d (höchstens %d): %s" % (lat, LAT_MAX, "PASS" if ok else "FAIL"))

    mdir = os.path.join(B, "obj")
    rc, aus = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "-j", str(JOBS), "--Mdir", mdir, "--top-module", "tb_vorverz", "-o", "tb",
                    "-GLAT=%d" % lat, os.path.join(HERE, "tb_vorverz.v"), os.path.join(RTL, "ng_vorverz.v")],
                   os.path.join(B, "bau.log"))
    exe = os.path.join(mdir, "tb")
    if rc != 0 or not os.path.isfile(exe) or not ok_vek or lat < 1:
        n += 1
        f += 1
        zeilen.append("K4 Bau oder Vektoren: FAIL (build/bau.log, build/vektoren.log)")
    else:
        rc, aus = lauf([exe], os.path.join(B, "sim.log"), cwd=B)
        m = re.search(r"NG_TB_RESULT vorverz (PASS|FAIL) checks=(\d+) failed=(\d+)", aus)
        if not m:
            n += 1
            f += 1
            zeilen.append("K4 Lauf: FAIL (keine Ergebniszeile, build/sim.log)")
        else:
            n += int(m.group(2))
            f += int(m.group(3))
            zeilen.append("K4 Testbench: %s checks=%s failed=%s" % m.groups())
            zeilen += [z for z in aus.splitlines() if z.startswith(("FEHL", "INFO"))][:30]

    zeile = "NG_TB_RESULT vorverz %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)
    zeilen += ["", zeile]
    with open(ERGEBNIS, "w") as fh:
        fh.write("\n".join(zeilen) + "\n")
    print(zeile)
    return 0 if f == 0 and n > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
