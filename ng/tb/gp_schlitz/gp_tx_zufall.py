#!/usr/bin/env python3
"""gp_tx_zufall.py – Sender ng_tx_slot mit zufälligem Anfangszustand aller Register und Speicher
(Verilator --x-initial unique, Laufzeit +verilator+rand+reset+2): hängt das Ergebnis an einem Register, das der
synchrone Reset nicht setzt? Benutzt Prüfstand und Läufe der Autoren (Kopie in nachlauf/tx_slot), eigener Bauordner.
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 python3 gp_tx_zufall.py
"""
import json
import os
import shutil
import sys

GP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(GP, "nachlauf", "tx_slot"))
sys.dont_write_bytecode = True
import run_tx_slot as rt               # noqa: E402

rt.B = os.path.join(GP, "build", "tx")
rt.LOG = os.path.join(rt.B, "log")
rt.VEK = os.path.join(rt.B, "vek")
os.makedirs(rt.LOG, exist_ok=True)
os.makedirs(rt.VEK, exist_ok=True)
_lauf = rt.lauf
EXTRA = []


def lauf_extra(cmd, log, cwd=None, timeout=900):
    if cmd and os.path.basename(cmd[0]) == "tb":
        cmd = cmd + EXTRA
    return _lauf(cmd, log, cwd, timeout)


rt.lauf = lauf_extra


def main():
    plaene = rt.k3_vektoren()
    exe, rc, sek = rt.bau(os.path.join(rt.B, "obj_dir"), os.path.join(rt.LOG, "bau.log"))
    assert exe, rc
    erg = []
    for seed in (1, 2):
        EXTRA[:] = ["+verilator+rand+reset+2", "+verilator+seed+%d" % (500 + seed)]
        for name, pl, cps, gap, src, win, lp, rate, sd in rt.LAEUFE:
            ordner = os.path.join(rt.B, "%s_z%d" % (name, seed))
            n = rt.lauf_dateien(ordner, plaene[pl], win, lp, rate)
            rc, summe, sek = rt.sim(exe, name, ordner, n, cps, gap, src, win, lp, rate, sd, os.path.join(ordner, "sim"))
            r = dict(lauf=name, zufall=seed, ok=rc == 0 and summe.startswith("NG_TB_SIM PASS"), sek=round(sek, 1),
                     summe=summe[:300])
            erg.append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
    json.dump(erg, open(os.path.join(GP, "log", "gp_tx_zufall.json"), "w"), indent=1, ensure_ascii=False)
    shutil.rmtree(os.path.join(rt.B, "obj_dir"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(rt.B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > (1 << 20):
                os.remove(p)
    return 0 if all(r["ok"] for r in erg) else 1


if __name__ == "__main__":
    sys.exit(main())
