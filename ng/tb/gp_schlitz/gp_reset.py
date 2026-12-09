#!/usr/bin/env python3
"""gp_reset.py – Gegenprüfung: Reset von ng_rx_slot in den Phasen, die die Prüfstände der Autoren nicht treffen
(E1 vor kout_valid, E2 im Demapper, Lesen des Softwertpuffers, volle Bank bei angehaltenem Leser), jeweils mit dem
Original und mit dem eingebauten Fehler F2 (Belegung des Softwertpuffers ohne Reset).

Strom: Schlitz A (Stufe 10, Reset bei A.n0 + rel), 200 Abtastwerte Pause, Schlitz B (Stufe 13). Zuerst ein Lauf ohne
Reset (A und B normal), aus dessen Zeitbericht die Phase jedes Resetpunkts folgt (Takt nach TS13 = (rel − 949) · 128).
Der Prüfstand tb_rx_slot.v kennt für A nur „erw = 3: kein Kontext aus, kein Commit, nichts gelesen“; bei einem Reset
nach kout_valid bzw. nach dem Lesebeginn schlagen deshalb für A die Bedingungen 11–13 (Kontext aus bei erw = 3), 50/52
mit Wachhund (ein Kontext aus mehr als erwartet), 55 und beim Lesen 31 an – das ist eine Grenze des Prüfstands, kein
Fehler. Bewertet wird: Original = genau diese Meldungen für Schlitz 0, Schlitz 1 (B) fehlerfrei; F2 = zusätzliche
Meldungen. Gebaut wird gegen eine Kopie des Prüfstands (build/tb_rx_slot_rs.v), deren Leser im Auslösetakt und in den
Resettakten ruht und dort ankommende Antworten nicht zählt (Wettlauf im Original, siehe tb_ohne_lesewettlauf; Läufe mit
dem Original: log/gp_reset_lauf1_wettlauf.*, mit nur der ersten Hälfte der Änderung: log/gp_reset_lauf2_wettlauf.*).
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 python3 gp_reset.py
"""
import json
import os
import re
import shutil
import sys

GP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GP)
sys.dont_write_bytecode = True
import numpy as np                     # noqa: E402
import gp_faelle as gf                 # noqa: E402  (setzt die Pfade von run_rx_slot auf build/rx)

rr, sf, sv = gf.rr, gf.sf, gf.sv
V = rr.VORGABE


def strom(name, rel, erw_a=3, pause=None):
    rng = np.random.default_rng([20261127, 191])
    _, sa, qa, n0a = sv.kette(rng, 10, 26.0, 0.0, 0, 150.0)
    _, sb, qb, n0b = sv.kette(rng, 13, 30.0, 0.0, 0, -150.0)
    k0 = sf.Kontext(1)
    sr = np.concatenate([sa, np.zeros(200, dtype=np.int64), sb])
    si = np.concatenate([qa, np.zeros(200, dtype=np.int64), qb])
    nb = len(sa) + 200 + n0b
    za = rr.rechne(sr, si, n0a, 10, k0, V)
    zb = rr.rechne(sr, si, nb, 13, k0, V)
    st = dict(name=name, sr=sr, si=si, slots=[rr.neuer_schlitz(name + "/A", 10, n0a, V, k0, za, erw=erw_a),
                                              rr.neuer_schlitz(name + "/B", 13, nb, V, k0, zb)])
    if rel:
        st["rstidx"] = n0a + rel
    if pause:
        st["lesestop"], st["lesestart"] = n0a + pause[0], n0a + pause[1]
    return [st]


def meldungen(aus):
    try:
        z = open(os.path.join(aus, "sim.log")).read().splitlines()
    except OSError:
        return []
    return [l for l in z if l.startswith("FEHL") or l.startswith("WACHHUND")]


def kurz(ml):
    """Meldungen → Menge (Schlitz, Art, Bedingung/Wort)"""
    s = set()
    for l in ml:
        m = re.match(r"FEHL Art (\d+) Schlitz (\d+) (Bedingung|Wort) (\d+)", l)
        s.add((int(m.group(2)), int(m.group(1)), m.group(3)[0] + m.group(4)) if m else (-1, -1, l[:40]))
    return sorted(s)


def tb_ohne_lesewettlauf():
    """Kopie von tb_rx_slot.v, deren Leser im Takt des Resets und während der 4 Resettakte ruht. Im Original nimmt der
    Leser im Auslösetakt noch r_valid (Wert vor dem Reset) bzw. stellt eine Anforderung, die der Prüfling im Reset
    verwirft – danach ist seine Warteschlange verschoben. Das ist ein Wettlauf des Prüfstands, nicht des Prüflings."""
    q = open(rr.TB).read()
    alt = "            case (ls)\n            L_IDLE: begin"
    assert q.count(alt) == 1
    q = q.replace(alt, "            if (rst_m == 3'd0 && !(smp_stb && rstidx != 0 && {32'd0, t_abs - t0} == rstidx))\n" + alt)
    # Antworten, die im Auslösetakt oder in den Resettakten noch aus der Leitung kommen, gehören zu Anforderungen vor
    # dem Reset; der Original-Prüfstand leert seine Warteschlange schon im Auslösetakt und zählt sie dann falsch zu.
    alt2 = "            if (sb_valid) begin"
    assert q.count(alt2) == 1
    q = q.replace(alt2, "            if (sb_valid && rst_m == 3'd0 && !(smp_stb && rstidx != 0 && {32'd0, t_abs - t0} == rstidx)) begin")
    ziel = os.path.join(GP, "build", "tb_rx_slot_rs.v")
    open(ziel, "w").write(q)
    return ziel


def main():
    erg = {}
    rr.TB = tb_ohne_lesewettlauf()
    exe, rc, sek = rr.bau(os.path.join(rr.B, "obj_rs"), os.path.join(rr.LOG, "bau_rs.log"))
    assert exe, rc
    name, datei, alt, neu, text = gf.FEHLER[1]
    q = os.path.join(rr.RTL, datei)
    mq = os.path.join(gf.MUT, name + "_" + datei)
    assert open(q).read().count(alt) == 1
    open(mq, "w").write(open(q).read().replace(alt, neu))
    mexe, rc, sek = rr.bau(os.path.join(rr.B, "obj_rs_f2"), os.path.join(rr.LOG, "bau_rs_f2.log"), {q: mq})
    assert mexe, rc
    # Bezug ohne Reset: Zeiten von A und B
    s0 = rr.schreibe_satz(os.path.join(rr.B, "satz_rs_ohne"), strom("rs_ohne", 0, erw_a=0))
    r = gf.laufe(exe, s0, "rs_ohne_128", 128, 0, 71, 4242)
    r["rpt"] = [l for l in open(os.path.join(rr.B, "rs_ohne_128", "sim.rpt")).read().splitlines() if l.startswith("T ")]
    erg["rs_ohne"] = r
    print(json.dumps(r, ensure_ascii=False), flush=True)
    faelle = (("rs_e1", 961, None), ("rs_e2", 979, None), ("rs_lesen", 1004, None), ("rs_voll", 1004, (900, 1100)))
    for fname, rel, pause in faelle:
        satz = rr.schreibe_satz(os.path.join(rr.B, "satz_" + fname), strom(fname, rel, pause=pause))
        for ex, e in (("original", exe), ("F2", mexe)):
            nm = "%s_%s" % (fname, ex)
            r = gf.laufe(e, satz, nm, 128, 0, 72, 4242)
            ml = meldungen(os.path.join(rr.B, nm))
            r["rel"], r["takt_nach_TS13"], r["meldungen"] = rel, (rel - 949) * 128, kurz(ml)
            r["schlitz1_fehler"] = [m for m in r["meldungen"] if m[0] != 0]
            erg[nm] = r
            print(json.dumps(r, ensure_ascii=False), flush=True)
    json.dump(erg, open(os.path.join(GP, "log", "gp_reset.json"), "w"), indent=1, ensure_ascii=False)
    for d in ("obj_rs", "obj_rs_f2"):
        shutil.rmtree(os.path.join(rr.B, d), ignore_errors=True)
    for wurzel, _, dateien in os.walk(rr.B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > (1 << 20):
                os.remove(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
