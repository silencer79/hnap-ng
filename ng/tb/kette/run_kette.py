#!/usr/bin/env python3
"""run_kette.py – Prüfstand der ganzen Kette des HNAP-NG-Datenschlitzes:
Nutzbytes → ng_ldpc_enc → ng_tx_slot → Kanal im Prüfstand → ng_rx_slot → ng_ldpc_dec → Nutzbytes
(ng_ldpc_rom gemeinsam; aus fpga/rtl unverändert: hnap_fft64, hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_cordic,
hnap_divu).

Aufruf (schwere Läufe nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/kette all
      (= python3 ng/tb/kette/run_kette.py; Verilator mit -j 4, Läufe nacheinander)

Sollwerte: Modellkette ng/sim/ldpc_fest.py (Kodierer, Decoder mit Wiederholungspuffer) und ng/sim/schlitz_fest.py
(Sender S1–S5, Empfänger E0–E3). Der Kanal ist ganzzahlig festgelegt (Kopf von tb_kette.v) und wird hier mit denselben
Formeln auf den Sollstrom des Senders angewandt; Drehzeiger (Pegel, Ablage) und Rauschen stehen je Abtastwert in
kanal.hex. Damit sind alle Ergebnisse vorhersagbar: Empfängereingang, Softwerte, Kontext, dekodierte Bytes,
Durchläufe, Merker.

Schlitze des Laufs (PLAN): alle 15 Stufen einzeln 3 dB über ihrer Schwelle; zwei Wiederholungen mit Zusatzredundanz
(rv 0 scheitert, rv 0 + rv 2 gelingt; Stufen 10 und 14); eine Folge von 6 Schlitzen der Stufe 0 unter der Schwelle
ohne Vorwissen, unmittelbar aufeinander, mit Kontextkette; drei Schlitze 256QAM unmittelbar aufeinander.

Prüfpunkte (jeder zählt in checks):
  K1  Modellkette: Plan, Wiederholungen (rv 0 falsch, danach richtig), Folge mit Vorwissen, Sättigung am Eingang
  K2  Verilator-Bau tb_kette.v
  K3  Läufe mit 390/391 und mit 128 Takten je Abtastwert: Summenzeile PASS, je Vergleichsart 0 Fehler; Ergebnisse
      beider Läufe gleich; Gegenprobe mit einem verfälschten Sollbyte
  K4  Zeit: Schlitzende → Softwerte im Puffer → dekodierte Bytes; Reserve zum Budget von 15 Symbolen
Formen 2 „Systemblock“ und 3 „Anfrage“ (Meilenstein C3, Arbeitspaket C3.8): K1 … K4 bleiben; neu dahinter
  B1  Modellkette des Blocklaufs: sechs QPSK-Schlitze unmittelbar hintereinander, empfangen mit den Formen 2, 0, 3, 2,
      0, 3 (je zwei aufeinanderfolgende verschieden), Kontextkette über alle Aufträge; Vorzeichen der Softwerte der
      Formen 2/3 = gesendete Bits
  B3  Läufe block_390 und block_128: Softwertstrom sw_w_* der Formen 2/3 = schlitz_fest.empfange_block, Kontext aus
      je Auftrag, Datenschlitze dazwischen dekodiert wie im Modell
  B4  Takte je Auftrag der Formen 2 und 3 (Fenster des letzten Blocksymbols → Kontext aus, sw_start, sw_ende)
Schreibt ergebnis.txt und druckt als letzte Zeile  NG_TB_RESULT kette PASS checks=<n> failed=0  (bzw. FAIL).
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
FROM = os.path.join(FPGA, "rtl", "rom")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
TB = os.path.join(HERE, "tb_kette.v")
NEU = [os.path.join(RTL, m + ".v") for m in (
    "ng_rx_slot", "ng_ref_est", "ng_wiener", "ng_eq", "ng_demap_ml", "ng_softbuf",
    "ng_tx_slot", "ng_mapper", "ng_cellmap", "ng_ofdm_tx", "ng_txlp",
    "ng_ldpc_enc", "ng_ldpc_rom", "ng_ldpc_dec", "ng_ldpc_dec_in", "ng_ldpc_dec_harq", "ng_ldpc_dec_core",
    "ng_ldpc_dec_spur", "ng_ldpc_dec_vz", "ng_ldpc_dec_ram")]
BESTAND = [os.path.join(FPGA, "rtl", m + ".v") for m in ("hnap_rx_ringbuf", "hnap_rx_load", "hnap_nco", "hnap_fft64",
                                                        "hnap_cordic", "hnap_divu")]
ROMS = {"SIN_FILE": os.path.join(FROM, "sin1024.hex"), "TW_FILE": os.path.join(FROM, "twiddle64.hex"),
        "TWTX_FILE": os.path.join(FROM, "twiddle64_tx_s20p18.hex"),
        "MAP_FILE": os.path.join(ROM, "schlitz_map.hex"), "G33_FILE": os.path.join(ROM, "schlitz_g33.hex"),
        "REF_FILE": os.path.join(ROM, "schlitz_ref.hex"), "VT_FILE": os.path.join(ROM, "schlitz_vt.hex"),
        "V_FILE": os.path.join(ROM, "schlitz_v.hex"), "W64_FILE": os.path.join(ROM, "schlitz_w64.hex"),
        "PIL_FILE": os.path.join(ROM, "schlitz_pilot.hex"), "AB2_FILE": os.path.join(ROM, "schlitz_ab2.hex"),
        "AB4_FILE": os.path.join(ROM, "schlitz_ab4.hex"), "AB6_FILE": os.path.join(ROM, "schlitz_ab6.hex"),
        "AB8_FILE": os.path.join(ROM, "schlitz_ab8.hex"), "KANTEN_DATEI": os.path.join(ROM, "ldpc_kanten.hex"),
        "TABELLE_DATEI": os.path.join(ROM, "ldpc_tabelle.hex"), "FORM_FILE": os.path.join(ROM, "schlitz_form.hex")}
AUFRUF = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/kette all"
CPS_MIN = 128                      # fpga/docs/ARCHITEKTUR.md:354
SYM = 68
BUDGET_SYM = 15                    # Dekodierbudget: 15 Symbole (ng/rtl/ng_ldpc_dec.v:56, 398 438 Takte bei 100 MHz)
BUDGET_ECHT = 398438
JOBS = 4
NSK = 5248
O_AUS, O_NUTZ, O_SE = 16, 512, 1024
F_K = 14                           # Bruchbits des Drehzeigers im Kanal
# Es/N0 bei 1 % Blockfehlern je Stufe (ng/sim/ergebnis/leiter.txt:4-18, geschätzter Kanal, eine Sendung)
SCHWELLE = (-0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43)
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import ldpc_fest as lf            # noqa: E402
import schlitz_fest as sf         # noqa: E402
import stufen                     # noqa: E402

VORGABE = dict(mitteln=1, sh_max=2, gerade=1, komplex=1)
pruef = []


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-70s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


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


def hex64(werte):
    return "".join("%016X\n" % (int(v) & ((1 << 64) - 1)) for v in werte)


# Kontext aus: seit 2026-11-27 sättigt das Modell hg' selbst auf s18 (schlitz_fest.py „Kontext aus", gleiche Stelle wie
# kout_hg in ng_ref_est.v); die frühere Hilfe ktx_s18 (Sättigung im Prüfstand) ist entfallen.


# ---------------------------------------------------------------------------------------------------- Plan
def plan():
    """Schlitzliste: Stufe, rv, neu, Pufferplatz, Kette, Es/N0, Pegel, Ablage, Abstand zum Vorgänger in Symbolen,
    Nutzdaten wie Schlitz (für Wiederholungen), Gruppe"""
    p = []

    def neu(gruppe, nr, esn0, pegel=0.0, cfo=0.0, rv=0, neu_=1, platz=0, kette=0, abstand=15, wie=None, sch=None,
            phase=0.0):
        p.append(dict(gruppe=gruppe, nr=nr, esn0=esn0, pegel=pegel, cfo=cfo, rv=rv, neu=neu_, platz=platz, kette=kette,
                      abstand=abstand, wie=wie, sch=dict(VORGABE, **(sch or {})), phase=phase))
    # A: alle 15 Stufen einzeln, 3 dB über der Schwelle, ohne Vorwissen
    for nr in range(15):
        neu("stufen", nr, SCHWELLE[nr] + 3.0, pegel=-6.0 if nr < 5 else 0.0, cfo=150.0 - 20.0 * nr, platz=nr % 8,
            phase=0.07 * nr)
    # B: Wiederholung mit Zusatzredundanz – rv 0 unter der Schwelle einer Sendung, rv 2 mit denselben Nutzdaten
    for nr, esn0, platz in ((10, 12.5, 5), (14, 19.0, 6)):
        neu("wiederholung", nr, esn0, cfo=-90.0, platz=platz, abstand=24)
        neu("wiederholung", nr, esn0, cfo=-90.0, rv=2, neu_=0, platz=platz, kette=1, wie=len(p) - 1, abstand=15)
    # C: Stufe 0 unter der Schwelle ohne Vorwissen, 6 Schlitze unmittelbar aufeinander, Kontextkette
    for i in range(6):
        neu("vorwissen", 0, -1.2, pegel=-6.0, cfo=-230.0, platz=1, kette=1 if i else 0, abstand=14 if i else 24, phase=0.3)
    # D: drei Schlitze 256QAM unmittelbar aufeinander (längster Demapper und Decoder), Kontextkette
    for i, nr in enumerate((14, 13, 12)):
        neu("nachbar", nr, SCHWELLE[nr] + 4.0, cfo=60.0, platz=2 + i, kette=1 if i else 0, abstand=14 if i else 24,
            phase=0.6)
    P = 2
    for i, x in enumerate(p):
        if i:
            P += x["abstand"]
        x["P"] = P
        x["n0"] = SYM * P + 17                      # 1 Abtastwert Vorausrechnung + 16 Laufzeit von G33
    return p


def sender_strom(p, rng):
    """Nutzbits, Sendebits und Sollstrom des Senders je tb_stb (nach G33, wie ng_tx_slot ihn ausgibt)"""
    Q = p[-1]["P"] + 14 + 16                         # Nachlauf: der letzte Schlitz wird noch dekodiert
    S = SYM * Q
    xr = np.zeros((1, Q, 64), dtype=np.int64)
    xi = np.zeros((1, Q, 64), dtype=np.int64)
    snd = sf.Sender()
    for x in p:
        kd = sf.kode(x["nr"])
        x["qm"], x["k"], x["E"] = kd.qm, kd.k, kd.e
        x["bits"] = p[x["wie"]]["bits"] if x["wie"] is not None else rng.integers(0, 2, kd.k, dtype=np.uint8)
        f = kd.sende_f(kd.kodiere(x["bits"][None, :]), x["rv"])
        s = snd.sende(kd.qm, f, tiefpass=False)
        xr[0, x["P"]:x["P"] + 14], xi[0, x["P"]:x["P"] + 14] = s["roh_r"][0], s["roh_i"][0]
    vr, vi = sf.Sender.fenster(xr, xi)                 # Fenster W1, s16
    yr, yi = sf.Sender.tiefpass(vr[:, :S], vi[:, :S])  # G33, s16; Ausgang n gehört zum Eingang n − 16
    z = np.zeros(1, dtype=np.int64)
    return np.concatenate([z, yr[0, :S - 1]]), np.concatenate([z, yi[0, :S - 1]]), S


def kanal_tafel(p, S, rng):
    """Je Abtastwert Drehzeiger (c, s) mit F_K Bruchbits und Rauschen (ni, nq); Abschnitt je Schlitz ab n0 − 12"""
    c = np.zeros(S, dtype=np.int64)
    s = np.zeros(S, dtype=np.int64)
    ni = np.zeros(S, dtype=np.int64)
    nq = np.zeros(S, dtype=np.int64)
    k = np.arange(S)
    for i, x in enumerate(p):
        a = 0 if i == 0 else x["n0"] - 12
        b = S if i == len(p) - 1 else p[i + 1]["n0"] - 12
        g = 10 ** (x["pegel"] / 20.0)
        ph = 2 * np.pi * (x["cfo"] * k[a:b] / sf.FS + x["phase"])
        c[a:b] = np.round(g * np.cos(ph) * (1 << F_K))
        s[a:b] = np.round(g * np.sin(ph) * (1 << F_K))
        sig = sf.AUSSTEUERUNG * g * np.sqrt(10 ** (-x["esn0"] / 10.0) * (64.0 / 44.0) / 2.0)
        ni[a:b] = np.clip(np.round(sig * rng.standard_normal(b - a)), -32768, 32767)
        nq[a:b] = np.clip(np.round(sig * rng.standard_normal(b - a)), -32768, 32767)
    return c, s, ni, nq


def kanal(tr, ti, c, s, ni, nq):
    """wie tb_kette.v: rx = sat16(((tx·(c + js) + 2^13) >> 14) + Rauschen)"""
    h = 1 << (F_K - 1)
    yr = ((tr * c - ti * s + h) >> F_K) + ni
    yi = ((tr * s + ti * c + h) >> F_K) + nq
    nsat = int(((np.abs(yr) > 32767) | (np.abs(yi) > 32767)).sum())
    return np.clip(yr, -32768, 32767), np.clip(yi, -32768, 32767), nsat


def c4_soll(Z, mitteln):
    """C4.7 (Soll-Worte 12 … 15): PUS, sprung, kout_m, kout_tau des Prüflings mit den Ruhewerten ktx_m = ktx_n,
    ktx_tau = 0, job_tau_sprung = 0 (schlitz_fest.py Kopf „C4“ mit km = n; sprung = 0)"""
    m_e = 0 if Z["sprung"][0] else int(Z["km"][0])
    m2 = 0 if Z["verloren"][0] else (min(m_e + 1, sf.KTX_M_MAX) if mitteln else 1)
    return [int(Z["PUS"][0]), int(Z["sprung"][0]), m2, int(Z["tau8"][0])]


def modellkette(p, rr, ri):
    """Empfänger und Decoder je Schlitz in der Reihenfolge des Plans; Kontextkette und Wiederholungspuffer wie im
    Prüfstand. Zusätzlich je Schlitz derselbe Empfang ohne Vorwissen (nur zur Auskunft)."""
    k = sf.Kontext(1)
    plaetze = {}
    for x in p:
        ke = k if x["kette"] else sf.Kontext(1)
        sch = x["sch"]
        Z = sf.empfange(rr[None], ri[None], x["n0"], x["qm"], ke, mitteln=sch["mitteln"], sh_max=sch["sh_max"],
                        gerade=sch["gerade"], komplex=sch["komplex"])
        k = Z["ktx"].kopie()
        kd = sf.kode(x["nr"])
        if x["neu"] or x["platz"] not in plaetze or plaetze[x["platz"]].kode is not kd:
            plaetze[x["platz"]] = lf.Zustand(kd, lf.FEST)
            neu = True
        else:
            neu = False
        zst = plaetze[x["platz"]]
        zst.sendung(Z["soft"][0].astype(lf.FEST.typ), x["rv"], neu)
        bits, its, merker, _ = zst.dekodiere()
        x["soft"] = [int(v) for v in Z["soft"][0]]
        x["aus"] = [int(v) for v in lf.bits_zu_bytes(bits[0])]
        x["nutz"] = [int(v) for v in lf.bits_zu_bytes(x["bits"])]
        x["its"], x["merker"] = int(its[0]), int(merker[0])
        x["richtig"] = int(x["aus"] == x["nutz"])
        x["kaus"] = [int(Z["ktx"].n[0]), int(Z["ktx"].dtheta[0]), int(Z["ktx"].e[0]), int(Z["ktx"].nn[0]),
                     int(Z["ktx"].cfr[0]), int(Z["ktx"].cfi[0]), int(Z["tau8"][0]), int(Z["wahl"][0])]
        x["c4"] = c4_soll(Z, sch["mitteln"])
        x["ablage"] = float(sf.ablage_hz(Z["dtheta"][0]))
        x["verloren"] = int(Z["verloren"][0])
        # Eckwert im gemittelten Kanal hg selbst (der Kontext aus ist seit 2026-11-27 im Modell auf s18 gesättigt und
        # hielte +2^17 nicht mehr)
        x["eck"] = int((np.abs(Z["hg_r"]) >= (1 << 17)).sum() + (np.abs(Z["hg_i"]) >= (1 << 17)).sum())
        # ohne Vorwissen (nur Auskunft; eine Sendung für sich)
        if x["kette"]:
            Z0 = sf.empfange(rr[None], ri[None], x["n0"], x["qm"], sf.Kontext(1), mitteln=sch["mitteln"],
                             sh_max=sch["sh_max"], gerade=sch["gerade"], komplex=sch["komplex"])
            b0, _, _ = sf.dekodiere(x["nr"], Z0["soft"])
            x["richtig_ohne"] = int((b0[0] == x["bits"]).all())
        else:
            x["richtig_ohne"] = None


def schreibe_satz(ordner, p, tafel, rr, ri):
    os.makedirs(ordner, exist_ok=True)
    slots, byts, soll = [], [], []
    for i, x in enumerate(p):
        sch = x["sch"]
        slots += [x["nr"], x["qm"], x["E"], x["P"], x["rv"], x["neu"], x["platz"], x["kette"], x["n0"], len(byts),
                  len(x["nutz"]), sch["mitteln"], sch["sh_max"], sch["gerade"], sch["komplex"], i | (x.get("form", 0) << 16)]
        byts += x["nutz"]
        s = [0] * NSK
        s[0], s[1], s[2], s[3] = x["its"], x["merker"], len(x["aus"]), x["richtig"]
        s[4:12] = x["kaus"]
        s[12:16] = x["c4"]
        s[O_AUS:O_AUS + len(x["aus"])] = x["aus"]
        s[O_NUTZ:O_NUTZ + len(x["nutz"])] = x["nutz"]
        s[O_SE:O_SE + len(x["soft"])] = x["soft"]      # Form 0: E Softwerte in Reihenfolge e; Formen 2/3: 80·N Schreibworte
        soll += s
    c, s_, ni, nq = tafel
    q = lambda n: os.path.join(ordner, n)
    open(q("slots.hex"), "w").write(hex64(slots))
    open(q("bytes.hex"), "w").write("".join("%02X\n" % v for v in byts))
    open(q("soll.hex"), "w").write(hex64(soll))
    open(q("kanal.hex"), "w").write("".join("%04X%04X%04X%04X\n" % (int(a) & 0xFFFF, int(b) & 0xFFFF, int(d) & 0xFFFF, int(e) & 0xFFFF)
                                            for a, b, d, e in zip(c, s_, ni, nq)))
    open(q("rx.hex"), "w").write("".join("%04X%04X\n" % (int(a) & 0xFFFF, int(b) & 0xFFFF) for a, b in zip(rr, ri)))
    return dict(ordner=ordner, nslot=len(p), nkanal=len(rr), nbytes=len(byts))


def k1_modell():
    rng = np.random.default_rng([4246, 11])
    p = plan()
    tr, ti, S = sender_strom(p, rng)
    tafel = kanal_tafel(p, S, rng)
    rr, ri, nsat = kanal(tr, ti, *tafel)
    modellkette(p, rr, ri)
    st = [x for x in p if x["gruppe"] == "stufen"]
    merke("K1", "Plan: alle 15 Stufen einzeln, vom Modell richtig dekodiert", sorted(x["nr"] for x in st) == list(range(15))
          and all(x["richtig"] for x in st),
          "%d Schlitze, Es/N0 = Schwelle (ng/sim/ergebnis/leiter.txt) + 3 dB, Durchläufe %s"
          % (len(st), " ".join(str(x["its"]) for x in st)))
    wd = [x for x in p if x["gruppe"] == "wiederholung"]
    ok = all(a["richtig"] == 0 and b["richtig"] == 1 and b["wie"] is not None for a, b in zip(wd[0::2], wd[1::2]))
    merke("K1", "Wiederholung: rv 0 scheitert, rv 0 + rv 2 gelingt (Modell)", ok and len(wd) == 4,
          "; ".join("Stufe %d bei %.1f dB: rv0 %s (%d Durchläufe), rv0+rv2 %s (%d Durchläufe)"
                    % (a["nr"], a["esn0"], "richtig" if a["richtig"] else "falsch", a["its"],
                       "richtig" if b["richtig"] else "falsch", b["its"]) for a, b in zip(wd[0::2], wd[1::2])))
    vw = [x for x in p if x["gruppe"] == "vorwissen"]
    mit = [x["richtig"] for x in vw]
    ohne = [x["richtig"] if x["richtig_ohne"] is None else x["richtig_ohne"] for x in vw]
    merke("K1", "Folge mit Vorwissen (Stufe 0, %.1f dB, 6 Schlitze im kleinsten Abstand)" % vw[0]["esn0"],
          len(vw) == 6 and sum(mit) >= sum(ohne) and sum(mit) >= 4 and vw[-1]["kaus"][0] == 6,
          "richtig je Schlitz mit Kontextkette %s, dieselben Schlitze ohne Vorwissen %s; Zähler n am Ende %d, "
          "Ablage %+.0f Hz gegen %+.0f Hz im Kanal" % (" ".join(map(str, mit)), " ".join(map(str, ohne)), vw[-1]["kaus"][0],
                                                   vw[-1]["ablage"], vw[-1]["cfo"]))
    nb = [x for x in p if x["gruppe"] == "nachbar"]
    merke("K1", "256QAM unmittelbar aufeinander: vom Modell richtig dekodiert", len(nb) == 3 and all(x["richtig"] for x in nb),
          "Stufen %s, Durchläufe %s" % (" ".join(str(x["nr"]) for x in nb), " ".join(str(x["its"]) for x in nb)))
    merke("K1", "kein Schlitz verloren gemeldet, kein Eckwert ±2^17 im gemittelten Kanal hg", not any(x["verloren"] or x["eck"] for x in p),
          "%d Schlitze, %d Abtastwerte, Empfängereingang %d-mal auf s16 begrenzt" % (len(p), S, nsat))
    satz = schreibe_satz(os.path.join(B, "satz"), p, tafel, rr, ri)
    return p, satz


# ---------------------------------------------------------------------------------------------------- Bau, Läufe
def bau(mdir, log):
    os.makedirs(os.path.dirname(mdir), exist_ok=True)
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_kette", "-o", "tb"]
                        + ['-G%s="%s"' % (k, v) for k, v in ROMS.items()] + [TB] + NEU + BESTAND, log, timeout=900)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def sim(exe, satz, aus, cps, t0, soll=None):
    os.makedirs(aus, exist_ok=True)
    p = lambda x: os.path.join(satz["ordner"], x)
    args = ["+slots=" + p("slots.hex"), "+bytes=" + p("bytes.hex"), "+kanal=" + p("kanal.hex"), "+rx=" + p("rx.hex"),
            "+soll=" + (soll or p("soll.hex")), "+rpt=" + os.path.join(aus, "sim.rpt"), "+sum=" + os.path.join(aus, "sim.sum"),
            "+nslot=%d" % satz["nslot"], "+nkanal=%d" % satz["nkanal"], "+nbytes=%d" % satz["nbytes"], "+cps=%d" % cps,
            "+t0=%X" % t0]
    rc, _, sek = lauf([exe] + args, os.path.join(aus, "sim.log"), timeout=900)
    try:
        summe = open(os.path.join(aus, "sim.sum")).read().strip()
    except OSError:
        summe = ""
    return rc, summe, sek


def zahl(summe, schl):
    m = re.search(r"\b%s=(-?\d+)(?:/(-?\d+))?(?:/(-?\d+))?" % schl, summe)
    return tuple(int(g) if g is not None else None for g in m.groups()) if m else (None, None, None)


ARTEN = ("Empfängereingang je Abtastwert (Kodierer + Sender + Kanal = Modell)",
         "Softwerte an der Leseseite des Puffers, wie der Decoder sie holt",
         "Decoder: Bytes, Durchläufe, Merker, Zahl der Bytes = ldpc_fest",
         "Nutzbytes: dekodiert = gesendet genau in den Schlitzen, in denen auch das Modell richtig dekodiert",
         "Kontext aus (n, dtheta, e, nn, cf, m, tau), Zeitlage tau8, Matrixwahl, PUS, sprung je Schlitz",
         "Ablauf: Reihenfolge der Bänke, Freigabe, Fehlermerker von Sender, Empfänger, Kodierer, Decoder")
LAEUFE = (("kette_390", 0, (1 << 32) - 9000), ("kette_128", 128, 4711))
RPT = ["nr", "stufe", "rv", "its", "merker", "richtig", "kout", "commit", "warte", "erstes", "dec", "gesamt"]


def rpt_lesen(pfad):
    aus = []
    try:
        for z in open(pfad):
            t = z.split()
            if t and t[0] == "T":
                aus.append(dict(zip(RPT, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


def k3_laeufe(exe, p, satz):
    erg = {}
    for name, cps, t0 in LAEUFE:
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, satz, aus, cps, t0)
        erg[name] = (summe, rpt_lesen(os.path.join(aus, "sim.rpt")), sek)
        merke("K3", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Schlitze, cps %s, %s Werte verglichen, %s Fehler, %s Takte, %s Abtastwerte"
              % (sek, satz["nslot"], cps or "390/391", zahl(summe, "werte")[0], zahl(summe, "fehler")[0],
                 zahl(summe, "takte")[0], zahl(summe, "proben")[0]))
        for k, text in enumerate(ARTEN):
            c, f, s = zahl(summe, "k%d" % k)
            merke("K3", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster bei %s" % s))
        z = erg[name][1]
        soll_r = sum(x["richtig"] for x in p)
        merke("K3", "%s: richtig dekodierte Schlitze wie im Modell" % name,
              zahl(summe, "richtig")[0] == soll_r and [x["richtig"] for x in z] == [x["richtig"] for x in p],
              "%s von %d (Modell %d); falsch: %s" % (zahl(summe, "richtig")[0], len(p), soll_r,
                                                    ", ".join("%d (%s Stufe %d rv %d)" % (i, x["gruppe"], x["nr"], x["rv"])
                                                              for i, x in enumerate(p) if not x["richtig"]) or "keiner"))
    a, b_ = erg["kette_390"][1], erg["kette_128"][1]
    gleich = len(a) == len(b_) == len(p) and all(x[f] == y[f] for x, y in zip(a, b_) for f in ("its", "merker", "richtig"))
    merke("K3", "Ergebnisse mit 390/391 und mit 128 Takten je Abtastwert gleich (Kern-Vertrag)", gleich,
          "%d Schlitze: Durchläufe, Merker, richtig" % len(a))
    # Gegenprobe: ein verfälschtes Sollbyte muss auffallen
    txt = open(os.path.join(satz["ordner"], "soll.hex")).read().split("\n")
    pos = NSK * 7 + O_NUTZ + 3
    txt[pos] = "%016X" % (int(txt[pos], 16) ^ 0x10)
    falsch = os.path.join(B, "gegenprobe", "soll.hex")
    os.makedirs(os.path.dirname(falsch), exist_ok=True)
    open(falsch, "w").write("\n".join(txt))
    rc, summe, sek = sim(exe, satz, os.path.join(B, "gegenprobe"), 128, 4711, soll=falsch)
    merke("K3", "Gegenprobe: ein verfälschtes Nutzbyte im Soll (Schlitz 7) wird gemeldet",
          summe.startswith("NG_TB_SIM FAIL") and zahl(summe, "fehler")[0] == 1 and zahl(summe, "k3")[1:] == (1, 7),
          "%s Fehler, Art Nutzbytes %s" % (zahl(summe, "fehler")[0], zahl(summe, "k3")))
    return erg


def k4_zeit(erg, p):
    tab = []
    for name, cps, _ in LAEUFE:
        z = erg[name][1]
        if len(z) != len(p):
            merke("K4", "Zeitbericht %s vollständig" % name, False, "%d Zeilen" % len(z))
            continue
        sym = SYM * (cps or 390.625)
        budget = BUDGET_SYM * sym

        def zeile(text, sel, f):
            w = [z[i][f] for i in sel]
            if w:
                j = sel[int(np.argmax(w))]
                tab.append((name, text, min(w), max(w), len(w), "Stufe %d rv %d, %d Durchläufe" % (p[j]["nr"], p[j]["rv"], z[j]["its"])))
        alle = list(range(len(p)))
        erste = [i for i in alle if p[i]["neu"]]
        zweite = [i for i in alle if not p[i]["neu"]]
        zeile("Kontext aus nach dem Schlitzende", alle, "kout")
        zeile("Softwerte im Puffer (w_commit) nach dem Schlitzende", alle, "commit")
        zeile("Dekodierauftrag angenommen nach w_commit (Warten auf den Decoder)", alle, "warte")
        zeile("Decoder: Auftrag → erstes Byte, erste Sendung", erste, "erstes")
        zeile("Decoder: Auftrag → letztes Byte, erste Sendung", erste, "dec")
        zeile("Decoder: Auftrag → letztes Byte, zweite Sendung (rv 0 + rv 2)", zweite, "dec")
        zeile("Schlitzende → letztes dekodiertes Byte, erste Sendung", erste, "gesamt")
        zeile("Schlitzende → letztes dekodiertes Byte, zweite Sendung", zweite, "gesamt")
        g = max(x["gesamt"] for x in z)
        merke("K4", "%s: Schlitzende → dekodierte Bytes innerhalb von 15 Symbolen" % name, g < budget,
              "höchstens %d Takte gegen %d (15 Symbole bei %s Takten je Abtastwert): Reserve %d Takte = %.1f %%"
              % (g, budget, cps or "390,625", budget - g, 100.0 * (budget - g) / budget))
        w = max(x["warte"] for x in z)
        merke("K4", "%s: der Decoder ist frei, wenn die Softwerte eines Schlitzes im Puffer stehen" % name, w < sym,
              "Dekodierauftrag höchstens %d Takte nach w_commit (kein Rückstau; der Prüfstand verlangt mess_fehl = 0)" % w)
    return tab


# ---------------------------------------------------------------------------------------------------- Formen 2 und 3
# Meilenstein C3, Arbeitspaket C3.8 (ng/fpga/c3_naht.md §0 Nr. 9, §4.2): Systemblock und Anfrage sind im Sender und im
# Empfänger „die ersten 9 bzw. 4 Datensymbole eines Datenschlitzes“. Die Kette sendet deshalb gewöhnliche QPSK-Schlitze
# (Stufe 0 … 4) und beauftragt den Empfänger für einige mit job_form = 2 bzw. 3: die Softwerte der ersten 9 bzw. 4
# Datensymbole kommen dann an sw_w_* und müssen gleich schlitz_fest.empfange_block sein – und ihr Vorzeichen muss die
# gesendeten Bits wiedergeben. Dazwischen laufen Datenschlitze der Form 0 mit Kontextkette über alle Aufträge.
FB_N = {2: 9, 3: 4}
FB_SCH = dict(mitteln=0, sh_max=2, gerade=1, komplex=1)   # Kontext wie im UE-Empfang (c1_naht.md §6.1: mitteln = 0)
SWENDE_KOPF = {2: 2520, 3: 1790}   # sw_ende nach TSL, gerechnet im Kopf von ng_rx_slot.v („dreh“)


def plan_block():
    """Schlitzliste des Blocklaufs: Felder wie plan(), dazu form (Empfangsform 0, 2, 3). Alle Aufträge unmittelbar
    hintereinander bis auf den letzten; je zwei aufeinanderfolgende haben verschiedene Form."""
    p = []

    def neu(nr, form, esn0, cfo, kette, abstand, platz=0, pegel=-6.0, phase=0.0):
        p.append(dict(gruppe="block", nr=nr, esn0=esn0, pegel=pegel, cfo=cfo, rv=0, neu=1, platz=platz, kette=kette,
                      abstand=abstand, wie=None, sch=dict(FB_SCH), phase=phase, form=form))
    neu(0, 2, 12.0, 120.0, 0, 24, phase=0.11)            # Systemblock ohne Vorwissen („dreh“)
    neu(2, 0, 9.0, 120.0, 1, 14, platz=1, phase=0.11)    # Datenschlitz mit dem Kontext des Systemblocks
    neu(1, 3, 6.0, 120.0, 1, 14, phase=0.11)             # Anfrage mit Vorwissen („wiener“)
    neu(4, 2, 9.0, 120.0, 1, 14, phase=0.11)             # Systemblock mit Vorwissen („wiener“)
    neu(10, 0, 20.0, 120.0, 1, 14, platz=2, pegel=0.0, phase=0.11)
    neu(3, 3, 8.0, -200.0, 0, 24, phase=0.4)             # Anfrage ohne Vorwissen („dreh“)
    P = 2
    for i, x in enumerate(p):
        if i:
            P += x["abstand"]
        x["P"] = P
        x["n0"] = SYM * P + 17
    return p


def modellkette_block(p, rr, ri):
    """wie modellkette, aber Aufträge mit form 2/3 über schlitz_fest.empfange_block (kein Decoder)"""
    k = sf.Kontext(1)
    for x in p:
        ke = k if x["kette"] else sf.Kontext(1)
        sch = x["sch"]
        kd = sf.kode(x["nr"])
        x["nutz"] = [int(v) for v in lf.bits_zu_bytes(x["bits"])]
        if x["form"]:
            N = FB_N[x["form"]]
            Z = sf.empfange_block(rr[None], ri[None], x["n0"], ke, x["form"], mitteln=sch["mitteln"], sh_max=sch["sh_max"])
            soft = Z["soft"][0]                                             # (80·N,) Reihenfolge e = 2j + i
            x["soft"] = [(sf.pufferadresse(e % 2, e // 2) << 6) | (int(soft[e]) & 0x3F) for e in range(80 * N)]
            # Sendebit e der QPSK-Zelle j = e div 2 ist Bit e der Sendefolge f
            f = np.asarray(kd.sende_f(kd.kodiere(x["bits"][None, :]), x["rv"])[0], dtype=np.int64)[:80 * N]
            x["vz_gleich"] = float(((soft < 0) == (f == 1)).mean())
            x["vorw"], x["x0_sat"] = int(Z["vorw"][0]), int(Z["x0_sat"][0])
            x["aus"], x["its"], x["merker"], x["richtig"] = [], 0, 0, 0
        else:
            Z = sf.empfange(rr[None], ri[None], x["n0"], x["qm"], ke, mitteln=sch["mitteln"], sh_max=sch["sh_max"],
                            gerade=sch["gerade"], komplex=sch["komplex"])
            zst = lf.Zustand(kd, lf.FEST)
            zst.sendung(Z["soft"][0].astype(lf.FEST.typ), x["rv"], True)
            bits, its, merker, _ = zst.dekodiere()
            x["soft"] = [int(v) for v in Z["soft"][0]]
            x["aus"] = [int(v) for v in lf.bits_zu_bytes(bits[0])]
            x["its"], x["merker"] = int(its[0]), int(merker[0])
            x["richtig"] = int(x["aus"] == x["nutz"])
            x["vz_gleich"], x["vorw"], x["x0_sat"] = None, None, 0
        k = Z["ktx"].kopie()
        x["kaus"] = [int(Z["ktx"].n[0]), int(Z["ktx"].dtheta[0]), int(Z["ktx"].e[0]), int(Z["ktx"].nn[0]),
                     int(Z["ktx"].cfr[0]), int(Z["ktx"].cfi[0]), int(Z["tau8"][0]), int(Z["wahl"][0])]
        x["c4"] = c4_soll(Z, sch["mitteln"])
        x["verloren"] = int(Z["verloren"][0])
        x["richtig_ohne"] = None


def b1_modell():
    rng = np.random.default_rng([4256, 31])
    p = plan_block()
    tr, ti, S = sender_strom(p, rng)
    tafel = kanal_tafel(p, S, rng)
    rr, ri, nsat = kanal(tr, ti, *tafel)
    modellkette_block(p, rr, ri)
    fo = [x["form"] for x in p]
    fb = [x for x in p if x["form"]]
    merke("B1", "Blocklauf: sechs Aufträge, je zwei aufeinanderfolgende mit verschiedener Form (2, 0, 3, 2, 0, 3); QPSK-Schlitze",
          fo == [2, 0, 3, 2, 0, 3] and all(a != b for a, b in zip(fo, fo[1:])) and all(x["qm"] == 2 for x in fb),
          "Stufen %s, %d Abtastwerte, Empfängereingang %d-mal auf s16 begrenzt" % (" ".join(str(x["nr"]) for x in p), S, nsat))
    merke("B1", "Modell: Vorzeichen der Softwerte der Formen 2/3 = gesendete Bits der ersten 9 bzw. 4 Datensymbole",
          all(x["vz_gleich"] is not None and x["vz_gleich"] > 0.97 for x in fb) and not any(x["verloren"] for x in p),
          "Anteil gleich je Auftrag: %s; Zweige (1 = wiener) %s" % (" ".join("%.3f" % x["vz_gleich"] for x in fb),
                                                                   " ".join(str(x["vorw"]) for x in fb)))
    d0 = [x for x in p if not x["form"]]
    merke("B1", "Modell: Datenschlitze zwischen den Blöcken mit dem Kontext der Kette richtig dekodiert; beide Zweige der Formen 2/3",
          len(d0) == 2 and all(x["richtig"] for x in d0) and set(x["vorw"] for x in fb) == {0, 1},
          "Durchläufe %s" % " ".join(str(x["its"]) for x in d0))
    satz = schreibe_satz(os.path.join(B, "satz_block"), p, tafel, rr, ri)
    return p, satz


ART_B = "Formen 2/3: Softwertstrom sw_w_addr/sw_w_data (80·N Werte), sw_start, sw_ende = schlitz_fest.empfange_block"
LAEUFE_B = (("block_390", 0, 777), ("block_128", 128, (1 << 32) - 5000))
RPT_B = ["nr", "form", "n", "kout", "sws", "swe"]


def rpt_b_lesen(pfad):
    aus = []
    try:
        for z in open(pfad):
            t = z.split()
            if t and t[0] == "B":
                aus.append(dict(zip(RPT_B, [int(v) for v in t[1:]])))
    except OSError:
        pass
    return aus


def b3_laeufe(exe, p, satz):
    erg, tab = {}, []
    for name, cps, t0 in LAEUFE_B:
        aus = os.path.join(B, name)
        rc, summe, sek = sim(exe, satz, aus, cps, t0)
        z0, zb = rpt_lesen(os.path.join(aus, "sim.rpt")), rpt_b_lesen(os.path.join(aus, "sim.rpt"))
        erg[name] = (summe, z0, sek)
        merke("B3", "Lauf %s: Summenzeile PASS" % name, rc == 0 and summe.startswith("NG_TB_SIM PASS"),
              "%.0f s, %d Aufträge, cps %s, %s Werte verglichen, %s Fehler, %s Takte, %s Abtastwerte"
              % (sek, satz["nslot"], cps or "390/391", zahl(summe, "werte")[0], zahl(summe, "fehler")[0],
                 zahl(summe, "takte")[0], zahl(summe, "proben")[0]))
        for k, text in enumerate(ARTEN + (ART_B,)):
            c, f, s = zahl(summe, "k%d" % k)
            merke("B3", "%s: %s" % (name, text), c is not None and c > 0 and f == 0,
                  "%s Prüfungen, %s Fehler%s" % (c, f, "" if not f else ", erster bei %s" % s))
        d0 = [x for x in p if not x["form"]]
        merke("B3", "%s: Datenschlitze zwischen den Blöcken richtig dekodiert wie im Modell" % name,
              zahl(summe, "richtig")[0] == sum(x["richtig"] for x in d0) and zahl(summe, "slots")[:2] == (len(d0), len(p))
              and [x["richtig"] for x in z0] == [x["richtig"] for x in d0],
              "%s von %d Datenschlitzen, %d Aufträge der Formen 2/3" % (zahl(summe, "richtig")[0], len(d0), len(zb)))
        if len(zb) == len(p) - len(d0):
            for form in (2, 3):
                sel = [x for x in zb if x["form"] == form]
                for text, f in (("Kontext aus nach TSL", "kout"), ("sw_start nach TSL", "sws"), ("sw_ende nach TSL", "swe")):
                    w = [x[f] for x in sel]
                    tab.append((name, "Form %d: %s" % (form, text), min(w), max(w), len(w), "N = %d" % FB_N[form]))
            merke("B4", "%s: Takte je Auftrag – sw_ende nach TSL höchstens wie im Kopf von ng_rx_slot.v gerechnet (+ 5 %%); "
                  "sw_ende 21 + 80·N nach sw_start" % name,
                  all(x["swe"] <= 1.05 * SWENDE_KOPF[x["form"]] and x["swe"] - x["sws"] == 21 + 80 * x["n"] and x["sws"] > x["kout"] > 0
                      for x in zb),
                  "; ".join("Form %d: %d … %d (Kopf %d)" % (f_, min(x["swe"] for x in zb if x["form"] == f_),
                                                              max(x["swe"] for x in zb if x["form"] == f_), SWENDE_KOPF[f_])
                            for f_ in (2, 3)))
        else:
            merke("B4", "Zeitbericht %s vollständig" % name, False, "%d Zeilen B" % len(zb))
    return erg, tab


# ---------------------------------------------------------------------------------------------------- Bericht
def schreibe_ergebnis(p, laeufe, tab, datum, pb=(), laeufe_b=None, tab_b=()):
    n, f = len(pruef), sum(1 for x in pruef if not x[2])
    zeilen = ["ng/tb/kette – Prüfstand der ganzen Kette: ng_ldpc_enc → ng_tx_slot → Kanal → ng_rx_slot → ng_ldpc_dec",
              "Stand %s; Aufruf: %s" % (datum, AUFRUF),
              "Sollwerte: Modellkette ng/sim/ldpc_fest.py + ng/sim/schlitz_fest.py; Kanal ganzzahlig (Kopf von tb_kette.v), "
              "Drehzeiger und Rauschen je Abtastwert vorberechnet. ng_rx_slot läuft hier mit BEOB = 0 (wie in der Synthese).",
              "", "Prüfpunkte"]
    for k, name, ok, wert in pruef:
        zeilen.append("  %-4s %-72s %s  %s" % (k, name, "OK  " if ok else "FAIL", wert))
    zeilen += ["", "Läufe (Summenzeilen des Prüfstands; k0 … k5 = Prüfungen/Fehler/erste Stelle je Vergleichsart)"]
    for name, s in laeufe.items():
        zeilen.append("  %s: %s" % (name, s[0]))
    zeilen += ["", "Zeiten (Takte bei 100 MHz; kleinster … größter Wert, in Klammern der Schlitz mit dem größten Wert)"]
    for name, text, a, b_, nn, wo in tab:
        zeilen.append("  %-10s %-66s %7d … %7d  (%d Schlitze; %s)" % (name, text, a, b_, nn, wo))
    zeilen += ["", "Schlitze des Laufs: Nr Gruppe Stufe rv neu Platz Kette P Es/N0 Pegel Ablage | Modell: Durchläufe Merker richtig"
               " (ohne Vorwissen) | Lauf 390/391: Decoder Takte, Schlitzende → letztes Byte | Lauf 128: ebenso"]
    za = laeufe.get("kette_390", ("", []))[1]
    zb = laeufe.get("kette_128", ("", []))[1]
    for i, x in enumerate(p):
        t = "  %2d %-12s Stufe %2d rv %d neu %d Platz %d Kette %d P %3d %5.1f dB %+5.1f dB %+5.0f Hz | %2d %d %d%s" % (
            i, x["gruppe"], x["nr"], x["rv"], x["neu"], x["platz"], x["kette"], x["P"], x["esn0"], x["pegel"], x["cfo"],
            x["its"], x["merker"], x["richtig"], "" if x["richtig_ohne"] is None else " (%d)" % x["richtig_ohne"])
        for z in (za, zb):
            if i < len(z):
                t += " | %6d %6d" % (z[i]["dec"], z[i]["gesamt"])
        zeilen.append(t)
    zeilen += ["", "Blocklauf (Formen 2 und 3, C3.8) – Summenzeilen (k6 = Softwertstrom sw_w_*)"]
    for name, s in (laeufe_b or {}).items():
        zeilen.append("  %s: %s" % (name, s[0]))
    zeilen += ["", "Blocklauf: Takte je Auftrag (TSL = Fenster des letzten Blocksymbols am Empfänger vollständig)"]
    for name, text, a, b_, nn, wo in tab_b:
        zeilen.append("  %-10s %-66s %7d … %7d  (%d Aufträge; %s)" % (name, text, a, b_, nn, wo))
    zeilen += ["", "Blocklauf: Nr Stufe Empfangsform Kette P Es/N0 Pegel Ablage | Modell: Zweig (1 = wiener), Vorzeichen der "
               "Softwerte = gesendete Bits bzw. Durchläufe Merker richtig"]
    for i, x in enumerate(pb):
        zeilen.append("  %2d Stufe %2d Form %d Kette %d P %3d %5.1f dB %+5.1f dB %+5.0f Hz | %s" % (
            i, x["nr"], x["form"], x["kette"], x["P"], x["esn0"], x["pegel"], x["cfo"],
            ("Zweig %d, %.3f" % (x["vorw"], x["vz_gleich"])) if x["form"] else "%2d %d %d" % (x["its"], x["merker"], x["richtig"])))
    zeilen += ["", "NG_TB_RESULT kette %s checks=%d failed=%d" % ("PASS" if f == 0 and n > 0 else "FAIL", n, f)]
    open(ERGEBNIS, "w").write("\n".join(zeilen) + "\n")
    return zeilen[-1]


def aufraeumen():
    for w, ds, fs in os.walk(B):
        for dn in list(ds):
            if dn == "obj_dir":
                shutil.rmtree(os.path.join(w, dn), ignore_errors=True)
        for fn in fs:
            pf = os.path.join(w, fn)
            if os.path.isfile(pf) and os.path.getsize(pf) > 1 << 20:
                os.remove(pf)


def main():
    os.makedirs(LOG, exist_ok=True)
    p, satz = k1_modell()
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "bau.log"))
    merke("K2", "Verilator-Bau tb_kette (Kodierer, Sender, Empfänger, Decoder)", exe is not None, "rc=%d, %.0f s" % (rc, sek))
    erg, tab = {}, []
    if exe:
        erg = k3_laeufe(exe, p, satz)
        tab = k4_zeit(erg, p)
    # ------------------------------------------------ Formen 2 und 3 (neu für C3.8)
    pb, satz_b = b1_modell()
    erg_b, tab_b = {}, []
    if exe:
        erg_b, tab_b = b3_laeufe(exe, pb, satz_b)
    zeile = schreibe_ergebnis(p, erg, tab, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), pb, erg_b, tab_b)
    aufraeumen()
    print(zeile)
    return 0 if " PASS " in zeile else 1


if __name__ == "__main__":
    sys.exit(main())
