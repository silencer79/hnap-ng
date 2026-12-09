#!/usr/bin/env python3
"""run_stell.py - Prüfstand ng/tb/stell für ng/rtl/ng_stell.v (HNAP-NG C4.6)

  K1  verilator --lint-only -Wall wie im Zusammenbau (-y ng/rtl -y fpga_ng/rtl) für ng_stell: Exit 0, keine Meldung
  K2  Bau tb_stell (-j 4) und Lauf: alle Prüfpunkte der Testbench bestanden (c4_naht.md §2.6, §5.3; Plan C4.15)

Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT stell PASS checks=<n> failed=0  (bzw. FAIL).
Schwere Läufe nur in der Slice: fpga_ng/tb/run_all.sh -d ng/tb stell
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
FN = os.path.abspath(os.path.join(NG, "..", "fpga_ng"))
RTL = os.path.join(NG, "rtl")
B = os.path.join(HERE, "build")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
JOBS = 4


def lauf(cmd, log, timeout=600):
    with open(log, "w") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
    with open(log) as f:
        return r.returncode, f.read()


def main():
    os.makedirs(B, exist_ok=True)
    zeilen = ["Prüfstand ng/tb/stell (ng_stell am echten hnap_timebase und hnap_ptt, C4.6)", ""]
    n = f = 0

    rc, aus = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", os.path.join(FN, "rtl"),
                    "--top-module", "ng_stell", os.path.join(RTL, "ng_stell.v")], os.path.join(B, "lint.log"))
    ok = rc == 0 and not aus.strip()
    n += 1
    f += 0 if ok else 1
    zeilen.append("K1 lint ng_stell: %s" % ("PASS" if ok else "FAIL (build/lint.log)"))

    mdir = os.path.join(B, "obj")
    rc, aus = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "-j", str(JOBS), "--Mdir", mdir, "--top-module", "tb_stell", "-o", "tb",
                    os.path.join(HERE, "tb_stell.v"), os.path.join(RTL, "ng_stell.v"),
                    os.path.join(FN, "rtl", "hnap_timebase.v"), os.path.join(FN, "rtl", "hnap_ptt.v")],
                   os.path.join(B, "bau.log"), timeout=900)
    exe = os.path.join(mdir, "tb")
    if rc != 0 or not os.path.isfile(exe):
        n += 1
        f += 1
        zeilen.append("K2 Bau: FAIL (build/bau.log)")
    else:
        rc, aus = lauf([exe], os.path.join(B, "sim.log"))
        m = re.search(r"NG_TB_RESULT stell (PASS|FAIL) checks=(\d+) failed=(\d+)", aus)
        if not m:
            n += 1
            f += 1
            zeilen.append("K2 Lauf: FAIL (keine Ergebniszeile, build/sim.log)")
        else:
            n += int(m.group(2))
            f += int(m.group(3))
            zeilen.append("K2 Testbench: %s checks=%s failed=%s" % m.groups())
            zeilen += [z for z in aus.splitlines() if z.startswith("FEHL")][:30]

    zeile = "NG_TB_RESULT stell %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)
    zeilen += ["", zeile]
    with open(ERGEBNIS, "w") as fh:
        fh.write("\n".join(zeilen) + "\n")
    print(zeile)
    return 0 if f == 0 and n > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
