#!/usr/bin/env python3
"""gp_sender.py – Gegenprüfung: Festkomma-Sender (schlitz_fest.Sender) gegen den Gleitkomma-Sender schlitz.Schlitz.sende
und Kreuzempfang (Gleitkomma-Sender → Festkomma-Empfänger, Festkomma-Sender → Gleitkomma-Empfänger).

Unabhängig von den Prüfständen der Autoren: eigene Bits, eigene Zuordnung über qam.QAM und schlitz.Schlitz, eigener
Vergleich. Leicht (wenige Sekunden).
  python3 ng/tb/gp_schlitz/gp_sender.py  > ng/tb/gp_schlitz/log/gp_sender.log
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import os
import sys

NG = HNAP_ROOT + "/ng"
sys.path.insert(0, os.path.join(NG, "sim"))
sys.dont_write_bytecode = True
import numpy as np                     # noqa: E402
import schlitz_fest as sf              # noqa: E402
import schlitz                         # noqa: E402
import stufen                          # noqa: E402
import ldpc_fest as lf                 # noqa: E402
from qam import QAM                    # noqa: E402

SL = schlitz.Schlitz(n_pilot=4, n_seite=22)
RAND = schlitz.RAND
fehl = 0


def pruef(text, ok, wert=""):
    global fehl
    fehl += 0 if ok else 1
    print("%-4s %-78s %s" % ("OK" if ok else "FAIL", text, wert), flush=True)


def bits_f(rng, nr, B):
    kd = sf.kode(nr)
    nutz = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
    cw = kd.kodiere(nutz)
    return nutz, kd.sende_f(cw, 0).astype(np.int64), kd


def gleit_X(zellen):
    """IFFT-Eingang wie schlitz.Schlitz.sende (dort nicht herausgeführt): (B, 14, 64) komplex"""
    B = zellen.shape[0]
    X = np.zeros((B, 14, 64), dtype=np.complex128)
    X[:, 0, SL.gerade % 64] = SL.ref
    X[:, 1:, SL.daten % 64] = zellen.reshape(B, 13, len(SL.daten))
    X[:, 1:, SL.pilot % 64] = SL.pwert[None]
    return X


def gleit_dekodiere(nr, ent, n0z):
    kd = sf.kode(nr)
    f = sf.SKALA_FAKTOR[kd.qm]
    par = lf.FEST if f == 1.0 else lf.Param(skala_faktor=f)
    llr = QAM(kd.qm).demoduliere(ent, 1.0) / np.repeat(n0z, kd.qm, axis=1).astype(np.float32)
    q = kd.quantisiere(kd.entschachtle(llr), lf.FEST)
    puf = kd.neuer_puffer(ent.shape[0], lf.FEST)
    kd.addiere(puf, q, 0, lf.FEST)
    bits, its, merker, _ = kd.dekodiere(kd.start(puf, lf.FEST), kd.maske([0]), lf.FEST)
    return bits, llr


def main():
    rng = np.random.default_rng(20261127)
    tx = sf.Sender()
    E1 = tx.einheit
    # ------------------------------------------------------------------ 1. Raster, Zellen, Vorzeichen, Pilotlage
    print("1. Festkomma-Sender gegen schlitz.Schlitz.sende (alle 15 Stufen, je 4 Schlitze)")
    for nr in range(15):
        nutz, bf, kd = bits_f(rng, nr, 4)
        zel = QAM(kd.qm).moduliere(bf)                         # Gleitkomma-Zellen, mittlere Leistung 1
        s = tx.sende(kd.qm, bf, tiefpass=False)
        Xf = (s["X_r"] + 1j * s["X_i"]) / E1                   # Festkomma-Raster in Einheiten der Pilotamplitude
        Xg = gleit_X(zel)
        abw = np.abs(Xf - Xg).max()
        null = np.abs(Xf[:, :, [k for k in range(64) if k not in set(SL.traeger % 64)]]).max()
        # Zeitsignal ohne G33: Abtastwert n ≠ 0 jeder Periode (n = 0 trägt das Fenster W1)
        xg = SL.sende(zel) * sf.AUSSTEUERUNG                    # mittlere Abtastleistung 1 → Effektivwert 8196
        vf = (s["vor_i"][:, :952] + 1j * s["vor_q"][:, :952]).reshape(4, 14, 68)
        vg = xg.reshape(4, 14, 68)
        e = vf[:, :, 1:] - vg[:, :, 1:]
        evm = 10 * np.log10(np.mean(np.abs(e) ** 2) / np.mean(np.abs(vg[:, :, 1:]) ** 2))
        # Fenster W1 am Abtastwert 0: (x_p[60] + x_{p−1}[0]) / 2
        w1 = vg[:, :, 0].copy()
        w1[:, 1:] = (vg[:, 1:, 0] + vg[:, :-1, 4]) / 2.0          # x_{p−1}[0] = Abtastwert 4 der Vorperiode
        w1[:, 0] = vg[:, 0, 0] / 2.0
        e0 = np.abs(vf[:, :, 0] - w1).max()
        pruef("Stufe %2d Qm %d: Raster = schlitz.py (Zellen, REF, Piloten, Nullplätze), Zeitsignal" % (nr, kd.qm),
              abw < 2e-5 and null == 0 and evm < -75 and e0 < 2.0,
              "max|ΔX| %.1e, Nullplätze %g, Zeitsignal %.1f dB, W1-Wert max %.2f LSB" % (abw, null, evm, e0))
    # ------------------------------------------------------------------ 2. Gleitkomma-Sender → Festkomma-Empfänger
    print("2. Gleitkomma-Sender schlitz.sende → Kanal (50 dB, ±1500 Hz, Zeitlage ±1, Pegel −3 dB) → Festkomma-Empfänger → ldpc_fest")
    for nr in (0, 4, 5, 8, 9, 11, 12, 14):
        B = 24
        nutz, bf, kd = bits_f(rng, nr, B)
        x = SL.sende(QAM(kd.qm).moduliere(bf))
        cfo = rng.uniform(-1500, 1500, B)
        r = np.empty((B, x.shape[1] + 2 * RAND), dtype=np.complex128)
        for b in range(B):
            r[b:b + 1], _ = schlitz.kanal(x[b:b + 1], rng, 50.0, versatz=int(rng.integers(-1, 2)), cfo_hz=cfo[b],
                                          rueck=2, n_seite=22)
        sr, si = sf.strom_aus_gleit(r, -3.0)
        Z = sf.empfange(sr, si, RAND, kd.qm, sf.Kontext(B))
        bits, its, merker = sf.dekodiere(nr, Z["soft"])
        be = (bits != nutz).any(1).sum()
        e_ref = kd.sende_e(kd.kodiere(nutz), 0)
        hart = (Z["soft"] < 0).astype(np.uint8)
        bitf = int((hart != e_ref).sum())
        null = int((Z["soft"] == 0).sum())
        pruef("Stufe %2d: Blockfehler 0 von %d, harte Entscheidung der Softwerte = Strom e" % (nr, B),
              be == 0 and bitf == 0, "Blockfehler %d, Bitfehler hart %d (Softwert 0: %d), Merker %d"
              % (be, bitf, null, int(np.sum(merker))))
    # ------------------------------------------------------------------ 3. Festkomma-Sender → Gleitkomma-Empfänger
    print("3. Festkomma-Sender (mit und ohne G33) → Gleitkomma-Empfänger schlitz.py (phase_glatt = −1) → ldpc_fest")
    for nr in (0, 4, 5, 8, 9, 11, 12, 14):
        B = 16
        nutz, bf, kd = bits_f(rng, nr, B)
        s = tx.sende(kd.qm, bf)
        for name, si_, sq_, lz in (("ohne G33", s["vor_i"], s["vor_q"], 0), ("mit G33", s["nach_i"], s["nach_q"], 16)):
            v = (si_ + 1j * sq_).astype(np.complex128) / sf.AUSSTEUERUNG
            r = np.zeros((B, 952 + 2 * RAND), dtype=np.complex128)
            st = v[:, lz:lz + 952 + RAND]
            r[:, RAND:RAND + st.shape[1]] = st
            r += 1e-3 * (rng.standard_normal(r.shape) + 1j * rng.standard_normal(r.shape))   # −57 dB: n0 > 0
            ent, n0z, tau, cfo, n0 = SL.empfange(r, phase_glatt=-1)
            bits, llr = gleit_dekodiere(nr, ent, n0z)
            be = (bits != nutz).any(1).sum()
            hart = (llr < 0).astype(np.int64)
            bitf = int((hart != bf).sum())
            zel = QAM(kd.qm).moduliere(bf)
            evm = 10 * np.log10(np.mean(np.abs(ent - zel) ** 2))
            # mit G33: Fehlervektor der Formung rund −36,5 dB (ergebnis/schlitz_fest.txt Teil D: −37,3 dB nach idealem
            # Empfänger); bei 256QAM sind daher einzelne harte Fehler erlaubt (≤ 1e-4), Blockfehler nicht
            grenze = 0 if lz == 0 else int(1e-4 * bf.size)
            pruef("Stufe %2d %s: Blockfehler 0 von %d, harte Entscheidung = Bits f (≤ %d)" % (nr, name, B, grenze),
                  be == 0 and bitf <= grenze,
                  "Blockfehler %d, Bitfehler hart %d, Fehlervektor %.1f dB, Zeitlage %.2f, Ablage %.1f Hz"
                  % (be, bitf, evm, float(np.mean(tau)), float(np.mean(cfo))))
    print("GP_SENDER %s fehler=%d" % ("PASS" if fehl == 0 else "FAIL", fehl))
    return 0 if fehl == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
