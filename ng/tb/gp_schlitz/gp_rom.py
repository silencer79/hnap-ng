#!/usr/bin/env python3
"""gp_rom.py – Gegenprüfung der Sender-Tafeln in ng/rtl/rom direkt gegen das Gleitkomma-Vorbild (schlitz.py, qam.py),
ohne den Umweg über schlitz_fest.py: Referenzfolge, Pilotvorzeichen, Mapper-Pegel (Gray-Zuordnung TS 38.211).
  python3 ng/tb/gp_schlitz/gp_rom.py
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import os
import sys

NG = HNAP_ROOT + "/ng"
sys.path.insert(0, os.path.join(NG, "sim"))
sys.dont_write_bytecode = True
import numpy as np                     # noqa: E402
import schlitz                         # noqa: E402
from qam import QAM                    # noqa: E402

ROM = os.path.join(NG, "rtl", "rom")
fehl = 0


def lies(name, w):
    v = [int(z, 16) for z in open(os.path.join(ROM, name)) if z.strip() and not z.startswith("//")]
    return [x - (1 << w) if x >> (w - 1) else x for x in v] if w else v


def pruef(text, ok, wert=""):
    global fehl
    fehl += 0 if ok else 1
    print("%-4s %-70s %s" % ("OK" if ok else "FAIL", text, wert))


SL = schlitz.Schlitz(n_pilot=4, n_seite=22)
ref = lies("schlitz_ref.hex", 0)
soll = [(1 if r.real < 0 else 0) | (2 if r.imag < 0 else 0) for r in SL.ref]
pruef("schlitz_ref.hex = schlitz.referenz(22) (Vorzeichen Re/Im, 22 gerade Träger aufsteigend)", ref == soll,
      "%d Einträge, gerade Träger %s … %s" % (len(ref), SL.gerade[0], SL.gerade[-1]))
pil = lies("schlitz_pilot.hex", 0)
soll = [sum(1 << p for p in range(4) if SL.pwert[m, p].real < 0) for m in range(13)]
pruef("schlitz_pilot.hex = schlitz.pwert (13 Symbole × 4 Piloten, Bit p = Pilot p negativ)", pil == soll,
      "Pilotlage %s" % list(SL.pilot))
mp = lies("schlitz_map.hex", 20)
einheit = mp[30]
ok, abw = True, 0.0
for qm in (2, 4, 6, 8):
    q = QAM(qm)
    L = 1 << (qm // 2)
    for muster in range(L):
        wert = mp[L - 2 + muster] / einheit
        abw = max(abw, abs(wert - q.pegel[muster]))
        ok &= np.sign(wert) == np.sign(q.pegel[muster])
pruef("schlitz_map.hex: Pegel je Achsenmuster = qam.QAM.pegel (Einheit = Adresse 30)", ok and abw < 1e-5 and mp[31] == 0,
      "größte Abweichung %.1e, EINHEIT %d" % (abw, einheit))
print("GP_ROM %s fehler=%d" % ("PASS" if fehl == 0 else "FAIL", fehl))
sys.exit(1 if fehl else 0)
