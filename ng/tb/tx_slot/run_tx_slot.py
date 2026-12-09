#!/usr/bin/env python3
"""run_tx_slot.py – Prüfstand des Senders des HNAP-NG-Datenschlitzes ng/rtl/ng_tx_slot.v
(ng_mapper, ng_cellmap, ng_ofdm_tx, ng_txlp; dazu unverändert aus fpga/rtl: hnap_fft64, im Prüfstand hnap_rate_tx).

Aufruf (schwerer Lauf, nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_slot all
      (= python3 ng/tb/tx_slot/run_tx_slot.py; Verilator-Bau mit -j 4, Läufe nacheinander)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_slot synth
      (= run_tx_slot.py --synth: Vivado 2022.2 out of context, Synthese + Implementierung bei 10 ns; trägt das
       Ergebnis in den Abschnitt „Synthese“ von ergebnis.txt ein)

Sollwerte: ausschließlich aus dem Festkommamodell ng/sim/schlitz_fest.py. Je Schlitz schreibt
ng/sim/schlitz_vektoren.py (sender_fall) die Vektoren (Zellen, IFFT-Eingang, IFFT-Ausgang, Abtastwerte vor und nach
G33); daraus setzt dieses Skript die Sollwerte eines Laufs zusammen. Die Abtastströme mehrerer Schlitze entstehen mit
schlitz_fest.Sender.fenster und .tiefpass über die aneinandergereihten Symbolperioden (Lücken = Nullperioden), für
einzeln stehende Schlitze nachweislich gleich den Dateien vor.hex/nach.hex von sender_fall (K3).

Ablauf von „all“ (Prüfpunkte K1–K8, jeder zählt in checks):
  K1  verilator --lint-only -Wall je neues Modul (mit hnap_fft64): Rückgabe 0 und keine Meldung
  K2  ng/rtl/gen/schlitz_rom.py --pruefe besteht; EINHEIT in ng_ofdm_tx.v = schlitz_konst.hex; Drehfaktoren
      fpga/rtl/rom/twiddle64_tx_s20p18.hex = Modell (fft64.twiddle_table(18)); ROM-Dateien gelesen wie im RTL
  K3  Vektoren: Standardsatz der Sender-Fälle von schlitz_vektoren.standardsatz (18 Fälle, Startwert 1, gleiche
      Zufallsfolge; Spitzen und Sättigungen gleich ergebnis/schlitz_fest_vektoren.log), Folge aller 15 Stufen aus
      Zufallsnutzlasten (ldpc_fest, rv 0); Ströme der Einzelschlitze = sender_fall vor.hex/nach.hex
  K4  Verilator-Bau tb_tx_slot.v
  K5  Läufe (siehe LAEUFE): je Lauf Summenzeile und je Vergleichsart ein Prüfpunkt (Bits, Zellen, IFFT-Eingang,
      IFFT-Ausgang, vor G33, nach G33, Ratenwandler, Fehlerpulse)
  K6  Zeit: Symbol-Aufträge (Annahme → job_done) und Reserve bis zum nächsten sym_start, Mapper je Datensymbol =
      5 + 40·(Qm + 2), Tiefpass je Abtastwert ≤ CPS_MIN, Laufzeiten tb_stb → pre_stb 3 und → tx_stb 4 Takte
  K7  Kern-Vertrag: Läufe mit 128 und mit 390/391 Takten je Abtastwert liefern dieselben Ausgaben
  K8  Mutanten (Fenster, Pilotzeile, Achsenzuordnung, Pilotplatz, G33-Spiegelung, G33-Rundung): der Lauf „kurz“ muss
      jeden als FAIL melden
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT tx_slot PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, alle Dateien über 1 MB in build/.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
FPGA = os.path.abspath(os.path.join(NG, "..", "fpga"))
RTL = os.path.join(NG, "rtl")
ROM = os.path.join(RTL, "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
TB = os.path.join(HERE, "tb_tx_slot.v")
MODULE = ["ng_tx_slot", "ng_mapper", "ng_cellmap", "ng_ofdm_tx", "ng_txlp"]
NEU = [os.path.join(RTL, m + ".v") for m in MODULE]
FFT = os.path.join(FPGA, "rtl", "hnap_fft64.v")
RATE = os.path.join(FPGA, "rtl", "hnap_rate_tx.v")
ENC = os.path.join(RTL, "ng_ldpc_enc.v")
LROM = os.path.join(RTL, "ng_ldpc_rom.v")
ROMS = {"TW_FILE": os.path.join(FPGA, "rtl", "rom", "twiddle64_tx_s20p18.hex"),
        "MAP_FILE": os.path.join(ROM, "schlitz_map.hex"), "REF_FILE": os.path.join(ROM, "schlitz_ref.hex"),
        "PILOT_FILE": os.path.join(ROM, "schlitz_pilot.hex"), "G33_FILE": os.path.join(ROM, "schlitz_g33.hex"),
        "PEGEL_FILE": os.path.join(ROM, "schlitz_pegel.hex"),
        "FIR_FILE": os.path.join(FPGA, "rtl", "rom", "fir129.hex"),
        "KANTEN_DATEI": os.path.join(ROM, "ldpc_kanten.hex"), "TABELLE_DATEI": os.path.join(ROM, "ldpc_tabelle.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_slot all"
AUFRUF_SYNTH = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_slot synth"
SYM_TAKTE = 26562                  # 68 Abtastwerte bei 256 kS/s und 100 MHz (26 562,5)
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM_MIN = 68 * CPS_MIN             # 8 704
JOBS = 4
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(FPGA, "model"))
import ldpc_fest as lf            # noqa: E402
import schlitz_fest as sf         # noqa: E402
import schlitz_vektoren as sv     # noqa: E402
import stufen                     # noqa: E402
sys.path.insert(0, os.path.join(NG, "rtl", "gen"))
import pegel_rom                  # noqa: E402  C4.9: Rechenvorschrift der Sendeverstärkung
from hnap_fxp import fft64 as fx_fft64   # noqa: E402

pruef = []                         # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-58s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


def lauf(cmd, log, cwd=None, timeout=900):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


def lies_rom(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def vz(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


def schreibe_hex(pfad, werte, stellen):
    m = (1 << (4 * stellen)) - 1
    with open(pfad, "w") as f:
        f.write("".join("%0*X\n" % (stellen, int(v) & m) for v in werte))


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for m in MODULE:
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", m] + NEU + [FFT],
                          os.path.join(LOG, "lint_%s.log" % m))
        merke("K1", "lint %s (verilator -Wall)" % m, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_rom():
    rc, aus, _ = lauf([sys.executable, os.path.join(RTL, "gen", "schlitz_rom.py"), "--pruefe"],
                      os.path.join(LOG, "schlitz_rom_pruefe.log"))
    merke("K2", "schlitz_rom.py --pruefe", rc == 0 and "PRUEFUNG BESTANDEN" in aus, "rc=%d" % rc)
    konst = {}
    for z in open(os.path.join(ROM, "schlitz_konst.hex")):
        m = re.match(r"([0-9A-F]+) // (.*) = (-?\d+)", z.strip())
        if m:
            konst[m.group(2)] = int(m.group(3))
    m = re.search(r"EINHEIT\s*=\s*20'sd(\d+)", open(os.path.join(RTL, "ng_ofdm_tx.v")).read())
    merke("K2", "EINHEIT ng_ofdm_tx.v = schlitz_konst.hex = Modell", m and int(m.group(1)) == konst.get("EINHEIT")
          == sf.einheit(), "%s / %s / %d" % (m.group(1) if m else "?", konst.get("EINHEIT"), sf.einheit()))
    tw = lies_rom(ROMS["TW_FILE"])
    c, s = fx_fft64.twiddle_table(sf.TWF_TX)
    merke("K2", "twiddle64_tx_s20p18.hex = fft64.twiddle_table(18)",
          len(tw) == 32 and all(vz(w >> 20, 20) == c[t] and vz(w & 0xFFFFF, 20) == s[t] for t, w in enumerate(tw)),
          "32 Worte")
    ref = lies_rom(ROMS["REF_FILE"])
    pil = lies_rom(ROMS["PILOT_FILE"])
    g33 = [vz(x, 18) for x in lies_rom(ROMS["G33_FILE"])]
    ok = (len(ref) == 22 and len(pil) == 13 and len(g33) == 17
          and all(((r & 1) != 0) == (a < 0) and ((r & 2) != 0) == (b < 0) for r, a, b in zip(ref, sf.REF_A, sf.REF_B))
          and all(((pil[m] >> p) & 1) == (sf.PIL[m][p] < 0) for m in range(13) for p in range(4))
          and g33 + g33[:16][::-1] == [int(x) for x in sf.g33()])
    merke("K2", "Tafeln ref/pilot/g33 wie im RTL gelesen = Modell", ok,
          "22 / 13 / 17 Worte, Σ|G33| = %d" % int(np.abs(sf.g33()).sum()))


# ---------------------------------------------------------------------------------------------------- K3 Vektoren
def slot_vektoren(ordner, nr, f, nutzbits=None):
    """Ein Schlitz über schlitz_vektoren.sender_fall; liest die geschriebenen Dateien zurück (Sollwerte des Laufs)"""
    sv.sender_fall(ordner, nr, f, nutzbits=nutzbits)
    p = lambda n: os.path.join(ordner, n)
    d = {"nr": nr, "qm": stufen.groessen(nr)[0], "f": np.asarray(f, dtype=np.int64)}
    d["zelle_i"], d["zelle_q"] = sv.lies_paar(p("zellen.hex"), 20)
    d["X_r"], d["X_i"] = sv.lies_paar(p("x.hex"), 20)
    rr, ri = sv.lies_paar(p("roh.hex"), sf.W_IFFT)
    d["roh_r"], d["roh_i"] = rr.reshape(14, 64), ri.reshape(14, 64)
    d["vor_i"], d["vor_q"] = sv.lies_paar(p("vor.hex"), 16)
    d["nach_i"], d["nach_q"] = sv.lies_paar(p("nach.hex"), 16)
    d["info"] = sv.lies(p("info.hex"), 64)
    d["bytes"] = np.array(sv.lies(p("nutz.hex")), dtype=np.int64) if nutzbits is not None else None
    return d


def standard_tx(ordner):
    """Sender-Fälle von schlitz_vektoren.standardsatz(start = 1) mit derselben Zufallsfolge"""
    rng = np.random.default_rng([4242, 1])
    faelle = [(nr, "zufall") for nr in range(15)] + [(14, "spitze"), (0, "null"), (4, "eins")]
    aus = []
    for n, (nr, art) in enumerate(faelle):
        kd = sf.kode(nr)
        if art == "zufall":
            bits = rng.integers(0, 2, kd.k, dtype=np.uint8)
            f = kd.sende_f(kd.kodiere(bits[None, :]), 0)[0]
        else:
            bits = None
            if art == "null":
                f = np.zeros(kd.e, dtype=np.uint8)
            elif art == "eins":
                f = np.ones(kd.e, dtype=np.uint8)
            else:
                f = np.tile(np.array([0, 0, 1, 1, 1, 1, 1, 1], dtype=np.uint8), sf.ZELLEN)
        d = slot_vektoren(os.path.join(ordner, "tx_%03d" % n), nr, f, bits)
        d["art"] = art
        aus.append(d)
    return aus


def folge_tx(ordner):
    """Alle 15 Stufen aus Zufallsnutzlasten (ldpc_fest, rv 0); Reihenfolge und Lücken siehe FOLGE"""
    rng = np.random.default_rng(20261127)
    aus = []
    for n, (nr, _) in enumerate(FOLGE):
        kd = sf.kode(nr)
        by = rng.integers(0, 256, (1, kd.k // 8), dtype=np.uint8)
        bits = lf.bytes_zu_bits(by, kd.k)
        f = kd.sende_f(kd.kodiere(bits), 0)[0]
        d = slot_vektoren(os.path.join(ordner, "tx_%03d" % n), nr, f, bits[0])
        d["art"] = "folge"
        aus.append(d)
    return aus


# Folge: (Stufe, Nullperioden vor dem Schlitz); 0 = unmittelbar nach dem vorigen Schlitz
FOLGE = [(1, 0), (6, 0), (11, 0), (14, 0), (0, 1), (9, 0), (13, 2), (5, 0), (3, 0), (8, 0), (12, 0), (10, 0), (7, 1),
         (2, 0), (4, 0)]
P0 = 3                             # erste Startperiode (Kodierer im Lauf braucht bis zu 11 413 Takte, 2 Perioden reichen)


def plan_aus(slots, luecken):
    plan, P = [], P0
    for d, g in zip(slots, luecken):
        P += g
        plan.append(dict(d, P=P))
        P += 14
    return plan


def rate_tx_modell(xi, xq):
    """hnap_rate_tx nach seinem Kopfkommentar (fpga/rtl/hnap_rate_tx.v:6-10): v[8n+p] = Σ_k c[p+8k]·x[n−k],
    y = sat16(trunc0(v / 2^14)); → Worte {sat, I16, Q16} in Ausgabefolge"""
    c = np.array([vz(x, 16) for x in lies_rom(ROMS["FIR_FILE"])], dtype=np.int64)
    assert len(c) == 129
    N = len(xi)
    y = np.zeros((N, 8, 2), dtype=np.int64)
    s = np.zeros((N, 8), dtype=np.int64)
    for p in range(8):
        for k, x in enumerate((xi, xq)):
            v = np.convolve(np.asarray(x, dtype=np.int64), c[p::8])[:N]
            t = sf.fx_trunc0(v, 14)
            y[:, p, k] = sf.sat(t, 16)
            s[:, p] |= (t != y[:, p, k]).astype(np.int64)
    return [(int(s[n, p]) << 32) | ((int(y[n, p, 0]) & 0xFFFF) << 16) | (int(y[n, p, 1]) & 0xFFFF)
            for n in range(N) for p in range(8)]


def stroeme(plan, Q, win, lp, pegel=0):
    """Sollströme je tb_stb ab dem ersten: vor G33 (ng_ofdm_tx) und nach G33 (ng_tx_slot), Worte {first, sat, I, Q}"""
    xr = np.zeros((1, Q, 64), dtype=np.int64)
    xi = np.zeros((1, Q, 64), dtype=np.int64)
    S = 68 * Q
    first = np.zeros(S, dtype=np.int64)
    for sl in plan:
        P = sl["P"]
        xr[0, P:P + 14], xi[0, P:P + 14] = sl["roh_r"], sl["roh_i"]
        first[68 * P] = 1
    if win:
        vr, vi = sf.Sender.fenster(xr, xi, begrenzen=False)
        vr, vi = vr[0, :S], vi[0, :S]
    else:
        idx = (np.arange(68) + 60) % 64
        vr = sf.fx_trunc0(xr[0][:, idx], 8).reshape(-1)
        vi = sf.fx_trunc0(xi[0][:, idx], 8).reshape(-1)
    v16r, v16i = sf.sat(vr, 16), sf.sat(vi, 16)
    vsat = ((vr != v16r) | (vi != v16i)).astype(np.int64)
    if lp:
        yr, yi = sf.Sender.tiefpass(v16r[None], v16i[None], begrenzen=False)
        yr, yi = yr[0, :S - 1], yi[0, :S - 1]
        y16r, y16i = sf.sat(yr, 16), sf.sat(yi, 16)
        ysat = ((yr != y16r) | (yi != y16i)).astype(np.int64)
        # C4.9: Sendeverstärkung hinter dem Tiefpass, bitgenau nach pegel_rom.verstaerke (p = 0: unverändert)
        y16r = np.asarray(pegel_rom.verstaerke(y16r, pegel), dtype=np.int64)
        y16i = np.asarray(pegel_rom.verstaerke(y16i, pegel), dtype=np.int64)
        z = np.zeros(1, dtype=np.int64)
        nr_, ni_ = np.concatenate([z, y16r]), np.concatenate([z, y16i])
        nsat, nfirst = np.concatenate([z, ysat]), np.concatenate([z, first[:-1]])
    else:
        nr_, ni_, nsat, nfirst = v16r, v16i, vsat, first
    wort = lambda f, s, a, b: (f << 33) | (s << 32) | ((a & 0xFFFF) << 16) | (b & 0xFFFF)
    return wort(first, vsat, v16r, v16i), wort(nfirst, nsat, nr_, ni_), (v16r, v16i), (nr_, ni_)


def lauf_dateien(ordner, plan, win, lp, rate, pegel=0):
    """Alle Dateien eines Laufs; → dict der Anzahlen für die Plusargs"""
    os.makedirs(ordner, exist_ok=True)
    Q = plan[-1]["P"] + 15
    jobs, bits, byts, ci, cq, xr, xi, rr, ri = [], [], [], [], [], [], [], [], []
    nbit = nbyte = 0
    for sl in plan:
        nb = 0 if sl["bytes"] is None else len(sl["bytes"])
        e = len(sl["f"])
        jobs += [sl["nr"], sl["qm"], e, sl["P"], nbit, nbyte, nb, 0]
        last = np.zeros(e, dtype=np.int64)
        last[-1] = 1
        bits.append((last << 1) | sl["f"])
        if nb:
            byts.append(sl["bytes"])
        nbit += e
        nbyte += nb
        ci.append(sl["zelle_i"]), cq.append(sl["zelle_q"])
        xr.append(sl["X_r"]), xi.append(sl["X_i"])
        rr.append(sl["roh_r"].reshape(-1)), ri.append(sl["roh_i"].reshape(-1))
    vor, nach, _, (nr_, ni_) = stroeme(plan, Q, win, lp, pegel)
    p = lambda n: os.path.join(ordner, n)
    schreibe_hex(p("jobs.hex"), jobs, 8)
    schreibe_hex(p("bits.hex"), np.concatenate(bits), 1)
    schreibe_hex(p("bytes.hex"), np.concatenate(byts) if byts else [0], 2)
    sv.paar(p("cells.hex"), np.concatenate(ci), np.concatenate(cq), 20)
    sv.paar(p("x.hex"), np.concatenate(xr), np.concatenate(xi), 20)
    sv.paar(p("roh.hex"), np.concatenate(rr), np.concatenate(ri), sf.W_IFFT)
    schreibe_hex(p("vor.hex"), vor, 9)
    schreibe_hex(p("nach.hex"), nach, 9)
    nd2m = 0
    if rate:
        d2m = rate_tx_modell(nr_, ni_)
        schreibe_hex(p("d2m.hex"), d2m, 9)
        nd2m = len(d2m)
    else:
        schreibe_hex(p("d2m.hex"), [0], 9)
    return {"nslot": len(plan), "nbits": nbit, "nbytes": nbyte, "ncells": 520 * len(plan), "nx": 14 * 64 * len(plan),
            "nvor": len(vor), "nnach": len(nach), "nd2m": nd2m, "Q": Q,
            "sat_vor": int(((vor >> 32) & 1).sum()), "sat_nach": int(((nach >> 32) & 1).sum())}


def k3_vektoren():
    t0 = time.time()
    std = standard_tx(os.path.join(VEK, "std"))
    # gleich dem Vektorsatz des Vorgängers: Spitze und Sättigungen je Fall wie ergebnis/schlitz_fest_vektoren.log
    log = os.path.join(NG, "sim", "ergebnis", "schlitz_fest_vektoren.log")
    soll = {}
    for z in open(log):
        m = re.match(r"(tx_\d{3}) .*Sättigungen vor/nach G33 (\d+)/(\d+), Spitze nach G33 (\d+)", z)
        if m:
            soll[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    gleich = len(soll) == 18
    for n, d in enumerate(std):
        sp = int(max(np.abs(d["nach_i"]).max(), np.abs(d["nach_q"]).max()))
        gleich &= soll.get("tx_%03d" % n) == (d["info"][7], d["info"][8], sp)
    merke("K3", "Standardsatz Sender 18 Fälle = schlitz_fest_vektoren.log", gleich,
          "Spitze/Sättigungen je Fall, %.1f s" % (time.time() - t0))
    fol = folge_tx(os.path.join(VEK, "folge"))
    merke("K3", "Folge 15 Stufen (Zufallsnutzlast, ldpc_fest rv 0)", len(fol) == 15,
          "Stufen %s" % " ".join(str(nr) for nr, _ in FOLGE))
    plaene = {"einzeln": plan_aus(std, [0] + [1] * 17),
              "folge": plan_aus(fol, [g for _, g in FOLGE]),
              "kurz": plan_aus(fol[:4], [0, 0, 0, 0])}
    # einzeln stehende Schlitze: Ausschnitte der Sollströme = sender_fall vor.hex / nach.hex
    vor, nach, _, _ = stroeme(plaene["einzeln"], plaene["einzeln"][-1]["P"] + 15, 1, 1)
    ok = True
    for sl in plaene["einzeln"]:
        a = 68 * sl["P"]
        v = vor[a:a + 953]
        w = nach[a + 1:a + 1 + 985]
        ok &= ([vz((x >> 16) & 0xFFFF, 16) for x in v] == list(sl["vor_i"]) and [vz(x & 0xFFFF, 16) for x in v] == list(sl["vor_q"])
               and [vz((x >> 16) & 0xFFFF, 16) for x in w] == list(sl["nach_i"])
               and [vz(x & 0xFFFF, 16) for x in w] == list(sl["nach_q"]))
    merke("K3", "Sollströme einzeln = sender_fall vor.hex/nach.hex (18 Schlitze)", ok, "953 + 985 Werte je Schlitz")
    return plaene


# ---------------------------------------------------------------------------------------------------- K4, K5
# Name, Plan, Takte je Abtastwert (0 = 390/391), Lücken, Quelle (0 Datei, 1 ng_ldpc_enc), win_en, lp_en, Ratenwandler,
# Startwert
LAEUFE = [("einzeln_128", "einzeln", 128, 0, 0, 1, 1, 0, 1),
          ("einzeln_390", "einzeln", 0, 1, 0, 1, 1, 1, 2),
          ("folge_128", "folge", 128, 1, 0, 1, 1, 0, 3),
          ("folge_390", "folge", 0, 1, 0, 1, 1, 1, 4),
          ("ohne_fenster", "kurz", 128, 1, 0, 0, 1, 0, 5),
          ("ohne_tiefpass", "kurz", 128, 0, 0, 1, 0, 0, 6),
          ("kodierer_128", "folge", 128, 1, 1, 1, 1, 0, 7),
          ("kodierer_390", "folge", 0, 0, 1, 1, 1, 1, 8),
          ("pegel_1", "kurz", 128, 1, 0, 1, 1, 0, 9),           # C4.9: Sendeverstärkung, Dämpfung je Lauf in PEGEL
          ("pegel_24", "kurz", 0, 0, 0, 1, 1, 1, 10),
          ("pegel_127", "kurz", 128, 0, 0, 1, 1, 0, 11),
          ("pegel_ohne_tiefpass", "kurz", 128, 0, 0, 1, 0, 0, 12)]
PEGEL = {"pegel_1": 1, "pegel_24": 24, "pegel_127": 127, "pegel_ohne_tiefpass": 4}   # C4.9, sonst 0


def bau(mdir, log, quellen=None):
    q = quellen or {}
    dateien = [TB] + [q.get(f, f) for f in NEU] + [FFT, RATE, ENC, LROM]
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_tx_slot", "-o", "tb"]
                        + ['-G%s="%s"' % (k, v) for k, v in ROMS.items()] + dateien, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, name, ordner, n, cps, gap, src, win, lp, rate, seed, pre, pegel=0):
    p = lambda x: os.path.join(ordner, x)
    args = ["+jobs=" + p("jobs.hex"), "+bits=" + p("bits.hex"), "+bytes=" + p("bytes.hex"), "+cells=" + p("cells.hex"),
            "+x=" + p("x.hex"), "+roh=" + p("roh.hex"), "+vor=" + p("vor.hex"), "+nach=" + p("nach.hex"),
            "+d2m=" + p("d2m.hex"), "+rpt=" + pre + ".rpt", "+sum=" + pre + ".sum"]
    args += ["+%s=%d" % (k, n[k]) for k in ("nslot", "nbits", "nbytes", "ncells", "nx", "nvor", "nnach", "nd2m")]
    args += ["+cps=%d" % cps, "+gap=%d" % gap, "+src=%d" % src, "+win=%d" % win, "+lp=%d" % lp, "+rate=%d" % rate,
             "+seed=%d" % seed, "+pegel=%d" % pegel]
    rc, aus, sek = lauf([exe] + args, pre + ".log", timeout=900)
    try:
        summe = open(pre + ".sum").read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def zahl(summe, schl):
    m = re.search(r"\b%s=(-?\d+)(?:/(-?\d+))?" % schl, summe)
    return (int(m.group(1)), int(m.group(2)) if m.group(2) else None) if m else (None, None)


def bereich(summe, schl):
    m = re.search(r"\b%s=(-?\d+)\.\.(-?\d+)" % schl, summe)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def k5_laeufe(exe, plaene):
    erg = {}
    for name, pl, cps, gap, src, win, lp, rate, seed in LAEUFE:
        ordner = os.path.join(B, name)
        pg = PEGEL.get(name, 0)
        n = lauf_dateien(ordner, plaene[pl], win, lp, rate, pg)
        rc, summe, sek = sim(exe, name, ordner, n, cps, gap, src, win, lp, rate, seed, os.path.join(ordner, "sim"), pg)
        erg[name] = (summe, sek, n, os.path.join(ordner, "sim.rpt"))
        merke("K5", "Lauf %s: Summenzeile" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Schlitze, %d Perioden, cps %s%s%s%s" % (sek, n["nslot"], n["Q"], cps or "390/391",
                                                                     ", Lücken" if gap else "", ", Kodierer" if src else "",
                                                                     ", Ratenwandler" if rate else ""))
        for schl, fehl, art in (("bits", "bitfehler", "Bitstrom am Eingang (Sendereihenfolge f, last)"),
                                ("zellen", "zellfehler", "Zellen ng_mapper"),
                                ("ifft_ein", "ifft_ein_fehler", "IFFT-Eingang (64 Plätze je Symbol, je einmal)"),
                                ("ifft_aus", "ifft_aus_fehler", "IFFT-Ausgang s27.8"),
                                ("vor", "vor_fehler", "Abtastwerte vor G33 {first, sat, I, Q}"),
                                ("nach", "nach_fehler", "Abtastwerte nach G33 {first, sat, I, Q}")):
            ist, soll = zahl(summe, schl)
            f, _ = zahl(summe, fehl)
            merke("K5", "%s: %s" % (name, art), ist is not None and ist >= soll and soll > 0 and f == 0,
                  "%s Werte, %s Fehler" % (soll, f))
        if rate:
            ist, soll = zahl(summe, "d2m")
            f, _ = zahl(summe, "d2m_fehler")
            ro, _ = zahl(summe, "rate_ovr")
            merke("K5", "%s: hnap_rate_tx-Ausgang (Formel Kopf hnap_rate_tx.v), err_ovr" % name,
                  ist is not None and ist >= soll > 0 and f == 0 and ro == 0, "%s Werte, %s Fehler, err_ovr %s" % (soll, f, ro))
        e, _ = zahl(summe, "err")
        je, _ = zahl(summe, "job_err")
        merke("K5", "%s: err_vec und job_err bleiben 0" % name, e == 0 and je == 0, "err %s, job_err %s" % (e, je))
    return erg


def rpt_lesen(pfad):
    jobs, reserve, mapper, vorlauf = [], [], [], []
    try:
        for z in open(pfad):
            t = z.split()
            if t[0] == "K":
                vorlauf.append((int(t[2]), int(t[3])))
            elif t[0] == "J":
                jobs.append((int(t[2]), int(t[3]), int(t[4])))
            elif t[0] == "R":
                reserve.append(int(t[1]))
            elif t[0] == "M":
                mapper.append((int(t[2]), int(t[3]), int(t[4])))
    except OSError:
        pass
    return jobs, reserve, mapper, vorlauf


def k6_zeit(erg):
    tab = []
    alle_ok = True
    for name, (summe, _, _, rpt) in erg.items():
        jobs, reserve, mapper, vorlauf = rpt_lesen(rpt)
        jr, _ = zahl(summe, "job_ref_max")
        jd, _ = zahl(summe, "job_dat_max")
        rmin, _ = zahl(summe, "reserve_min")
        lpm, _ = zahl(summe, "lp_max")
        lpre = bereich(summe, "lat_pre")
        ltx = bereich(summe, "lat_tx")
        tab.append((name, jr, jd, rmin, lpm, lpre, ltx, jobs, mapper, vorlauf))
        if jr is None:
            alle_ok = False
            continue
        cps = [l for l in LAEUFE if l[0] == name][0][2]
        periode = 68 * cps if cps else 68 * 390
        merke("K6", "%s: Symbol-Aufträge fertig vor dem nächsten sym_start" % name,
              rmin is not None and 0 < rmin and max(jr, jd) < periode,
              "längster %d Takte (REF %d), kleinste Reserve %d Takte von %d" % (max(jr, jd), jr, rmin, periode))
        merke("K6", "%s: Laufzeit tb_stb → pre_stb 3, → tx_stb 4 Takte" % name, lpre == (3, 3) and ltx == (4, 4),
              "pre %s, tx %s" % (lpre, ltx))
        merke("K6", "%s: G33 je Abtastwert ≤ CPS_MIN" % name, lpm is not None and 0 < lpm < CPS_MIN, "%s Takte" % lpm)
        merke("K6", "%s: G33 mit Verstärkung 72 Takte (C4-Naht §5.2, Z3)" % name, lpm == 72, "%s Takte" % lpm)
        # Mapper ohne Wartetakte = Formel des Kopfs von ng_mapper.v
        okm = True
        for st, takte, warte in mapper:
            qm = stufen.groessen(st)[0]
            if warte == 0:
                okm &= takte == 5 + 40 * (qm + 2)
        nw = sum(1 for m in mapper if m[2] == 0)
        if nw:
            merke("K6", "%s: Mapper sym_start → sym_done = 5 + 40·(Qm + 2) Takte" % name, okm,
                  "%d Datensymbole ohne Wartetakte am Biteingang geprüft" % nw)
        if vorlauf:
            vm = min(v for _, v in vorlauf)
            merke("K6", "%s: Kodierer-Vorlauf > 0 (erstes Bit bereit, bevor der Mapper es verlangt)" % name, vm > 0,
                  "kleinster Vorlauf %d Takte (Stufe %d)" % (vm, min(vorlauf, key=lambda x: x[1])[0]))
    return tab


def k7_kernvertrag(erg):
    for a, b in (("einzeln_128", "einzeln_390"), ("folge_128", "folge_390"), ("kodierer_128", "kodierer_390")):
        sa, sb = erg.get(a, ("",))[0], erg.get(b, ("",))[0]
        ok = sa.startswith("NG_TB_SIM PASS") and sb.startswith("NG_TB_SIM PASS")
        merke("K7", "%s und %s: gleiche Ausgaben (beide bitgleich zu denselben Sollwerten)" % (a, b), ok,
              "vor %s / nach %s Werte" % (zahl(sa, "vor")[1], zahl(sa, "nach")[1]))


MUTANTEN = (
    # Name, Datei, alt, neu (der Lauf „kurz“ muss jeden Mutanten als FAIL melden)
    ("fenster_ohne_halbierung", "ng_ofdm_tx", "w_re   = wb_re[DW:9];", "w_re   = wb_re[DW-1:8];"),
    ("pilotzeile_versetzt", "ng_ofdm_tx", "jm_r   <= mcnt_r;", "jm_r   <= mcnt_r + 4'd1;"),
    ("achsen_vertauscht", "ng_mapper", "if (k_r[0])", "if (!k_r[0])"),
    ("pilotplatz_falsch", "ng_cellmap", "6'd58:   pidx = 2'd1;", "6'd57:   pidx = 2'd1;"),
    ("g33_spiegel_falsch", "ng_txlp", "(5'd0 - a_k_r[4:0])", "(5'd31 - a_k_r[4:0])"),
    ("g33_ohne_rundung", "ng_txlp", "48'sd65536", "48'sd0"),
)


def k8_mutanten(plaene):
    ordner = os.path.join(B, "kurz_mut")
    n = lauf_dateien(ordner, plaene["kurz"], 1, 1, 0)
    for name, modul, alt, neu in MUTANTEN:
        quelle = open(os.path.join(RTL, modul + ".v")).read()
        if quelle.count(alt) != 1:
            merke("K8", "Mutant %s" % name, False, "Textstelle nicht eindeutig")
            continue
        d = os.path.join(B, "mut_" + name)
        os.makedirs(d, exist_ok=True)
        mv = os.path.join(d, modul + ".v")
        with open(mv, "w") as f:
            f.write(quelle.replace(alt, neu))
        exe, rc, _ = bau(os.path.join(d, "obj_dir"), os.path.join(d, "bau.log"), {os.path.join(RTL, modul + ".v"): mv})
        if not exe:
            merke("K8", "Mutant %s" % name, False, "Bau rc=%d" % rc)
            continue
        rc, summe, _ = sim(exe, name, ordner, n, 128, 0, 0, 1, 1, 0, 1, os.path.join(d, "kurz"))
        fehl = [zahl(summe, s)[0] for s in ("zellfehler", "ifft_ein_fehler", "ifft_aus_fehler", "vor_fehler", "nach_fehler")]
        merke("K8", "Mutant %s erkannt" % name, summe.startswith("NG_TB_SIM FAIL"),
              "Fehler Zellen/IFFT-Ein/IFFT-Aus/vor/nach %s" % "/".join(str(x) for x in fehl))
        shutil.rmtree(os.path.join(d, "obj_dir"), ignore_errors=True)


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


def bericht(erg, tab, zeile, werkzeuge):
    z = ["# ng/tb/tx_slot – Prüfstand Sender des Datenschlitzes ng/rtl/ng_tx_slot.v (ng_mapper, ng_cellmap, ng_ofdm_tx,"
         " ng_txlp; hnap_fft64 und hnap_rate_tx aus fpga/rtl) gegen ng/sim/schlitz_fest.py",
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     %s" % AUFRUF, "Werkzeuge:  %s" % werkzeuge, "Ergebnis:   %s" % zeile, ""]
    z.append("Läufe (Takte gesamt = Takte des ganzen Simulationslaufs; Werte = je Vergleichsart verglichene Werte):")
    for name, (summe, sek, n, _) in erg.items():
        z.append("  %-14s %s  [%.0f s; Sättigungen vor/nach G33 im Sollstrom %d/%d]" % (name, summe, sek, n["sat_vor"],
                                                                                         n["sat_nach"]))
    z.append("")
    z.append("Zeit je Symbol (Takte bei 100 MHz; Symbolzeit 26 562 Takte, kleinste Symbolzeit 68 · CPS_MIN = 8 704,")
    z.append("fpga/docs/ARCHITEKTUR.md:354, 1194). Symbol-Auftrag = Annahme durch ng_ofdm_tx bis job_done (Mapper, Vorbelegen,")
    z.append("IFFT); Reserve = job_done bis zum sym_start, an dem das Symbol gesendet wird (hängt von der Annahmezeit ab).")
    z.append("Lauf            REF max  DATA max  Anteil an 8 704 / 26 562   Reserve min   G33 je Wert   tb_stb→pre/tx")
    for name, jr, jd, rmin, lpm, lpre, ltx, _, _, _ in tab:
        if jr is None:
            z.append("  %-14s keine Messung" % name)
            continue
        m = max(jr, jd)
        z.append("  %-14s %6d  %8d     %5.1f %% / %5.1f %%         %8d   %6d Takte   %s / %s" % (
            name, jr, jd, 100.0 * m / SYM_MIN, 100.0 * m / SYM_TAKTE, rmin, lpm, lpre[0], ltx[0]))
    z.append("")
    z.append("Symbol-Auftrag DATA je Modulation und Mapper je Datensymbol (Lauf kodierer_128: ng_ldpc_enc im Lauf, 128 Takte")
    z.append("je Abtastwert, Schlitze unmittelbar nacheinander; kleinster … größter Wert):")
    fol = [t for t in tab if t[0] == "kodierer_128"]
    if fol:
        jobs, mapper = fol[0][7], fol[0][8]
        for qm in (2, 4, 6, 8):
            jd = [t for typ, st, t in jobs if typ == 12 and stufen.groessen(st)[0] == qm]
            mp = [t for st, t, w in mapper if stufen.groessen(st)[0] == qm and w == 0]
            if jd:
                z.append("  Qm %d: Symbol-Auftrag %d … %d Takte (%.1f %% von 8 704, %.1f %% von 26 562), Mapper %s Takte"
                         " (Formel 5 + 40·(Qm + 2) = %d)" % (qm, min(jd), max(jd), 100.0 * max(jd) / SYM_MIN,
                                                            100.0 * max(jd) / SYM_TAKTE,
                                                            "%d … %d" % (min(mp), max(mp)) if mp else "–", 5 + 40 * (qm + 2)))
        w = [m[2] for m in mapper]
        z.append("  Wartetakte am Biteingang je Datensymbol: größter Wert %d, Datensymbole mit Wartetakten %d von %d"
                 % (max(w) if w else -1, sum(1 for x in w if x), len(w)))
    for kn in ("kodierer_128", "kodierer_390"):
        kod = [t for t in tab if t[0] == kn]
        if kod and kod[0][9]:
            z.append("  Kodierer-Vorlauf %s (Takte vom ersten angebotenen Bit eines Kodierauftrags bis zur ersten Bitanfrage"
                     " des Mappers für diesen Schlitz), je Schlitz in Folge: %s" % (kn, ", ".join(
                         "St %d: %d" % v for v in kod[0][9])))
    z.append("")
    z.append("Prüfpunkte:")
    for k, name, ok, wert in pruef:
        z.append("  %-4s %-58s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    z.append("")
    alt = synth_abschnitt_alt()
    z.append(alt if alt else "%s (make synth)\nnoch nicht gelaufen\n%s" % (SYN_A, SYN_E))
    z.append("")
    z.append(zeile)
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
                if os.path.getsize(p) > 1 << 20 or d.endswith(".gch"):
                    os.remove(p)
            except OSError:
                pass


def werkzeug_versionen():
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    return "%s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__)


def alles(mutanten=True):
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)
    erg, tab = {}, []
    try:
        k1_lint()
        k2_rom()
        plaene = k3_vektoren()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "verilator_bau.log"))
        merke("K4", "Verilator-Bau tb_tx_slot", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        if exe:
            erg = k5_laeufe(exe, plaene)
            tab = k6_zeit(erg)
            k7_kernvertrag(erg)
            if mutanten:
                k8_mutanten(plaene)
    except Exception as e:                                           # noqa: BLE001
        import traceback
        traceback.print_exc()
        merke("K0", "Ablauf", False, "Ausnahme: %r" % e)
    finally:
        aufraeumen()
    n = len(pruef)
    nf = sum(1 for p in pruef if not p[2])
    zeile = "NG_TB_RESULT tx_slot %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", n, nf)
    bericht(erg, tab, zeile, werkzeug_versionen())
    print(zeile, flush=True)
    return nf == 0


# ---------------------------------------------------------------------------------------------------- Synthese
def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    out = os.path.join(B, "synth")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    rc, _, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-log", os.path.join(out, "vivado.log"), "-source",
                       os.path.join(HERE, "synth_ooc.tcl"), "-tclargs", NG, FPGA, out], os.path.join(out, "stdout.txt"),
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
    sys.exit(0 if alles("--ohne-mutanten" not in sys.argv) else 1)
