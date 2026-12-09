"""gp_gemein.py – gemeinsame Hilfen der LDPC-Gegenprüfung (ng/tb/gp_ldpc): Pfade, Verilator-Bau, Aufräumen.

Schwere Läufe nur über systemd-run in hnap.slice (CLAUDE.md); die Skripte selbst rufen Verilator mit -j 4 auf und
werden als Ganzes in die Slice gelegt.
"""
import os
import shutil
import subprocess
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HIER, "..", ".."))
SIM = os.path.join(NG, "sim")
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
BUILD = os.path.join(HIER, "build")
LOG = os.path.join(HIER, "log")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

KANTEN = os.path.join(ROM, "ldpc_kanten.hex")
TABELLE = os.path.join(ROM, "ldpc_tabelle.hex")
DEC_QUELLEN = [os.path.join(RTL, n) for n in ("ng_ldpc_rom.v", "ng_ldpc_dec.v", "ng_ldpc_dec_in.v", "ng_ldpc_dec_harq.v",
                                              "ng_ldpc_dec_core.v", "ng_ldpc_dec_spur.v", "ng_ldpc_dec_vz.v",
                                              "ng_ldpc_dec_ram.v")]
ENC_QUELLEN = [os.path.join(RTL, n) for n in ("ng_ldpc_rom.v", "ng_ldpc_enc.v")]


def lauf(cmd, logdatei=None, timeout=900, env=None):
    t = time.time()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout, env=env)
    if logdatei:
        with open(logdatei, "w") as f:
            f.write(" ".join(cmd) + "\n" + p.stdout)
    return p.returncode, p.stdout, time.time() - t


def baue(tb, quellen, mdir, top, params=(), logdatei=None):
    """Verilator --binary --timing -j 4; Rückgabe (rc, Pfad der ausführbaren Datei, Sekunden)"""
    os.makedirs(mdir, exist_ok=True)
    cmd = ["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", "4", "--Mdir", mdir, "--top-module", top]
    cmd += ['-G%s' % p for p in params]
    cmd += [tb] + quellen
    rc, aus, sek = lauf(cmd, logdatei)
    return rc, os.path.join(mdir, "V" + top), sek


def aufraeumen(ordner):
    """obj-Ordner und alle Dateien über 1 MB im eigenen Bauordner löschen (CLAUDE.md, Platte)"""
    if not os.path.isdir(ordner):
        return
    for wurzel, dirs, dateien in os.walk(ordner, topdown=True):
        for d in list(dirs):
            if d.startswith("obj"):
                shutil.rmtree(os.path.join(wurzel, d), ignore_errors=True)
                dirs.remove(d)
        for n in dateien:
            p = os.path.join(wurzel, n)
            try:
                if os.path.getsize(p) > 1_000_000:
                    os.remove(p)
            except OSError:
                pass
