#!/usr/bin/env python3
"""run_ldpc_dec.py – Prüfstand des vollständigen LDPC-Decoders ng/rtl/ng_ldpc_dec.v von HNAP-NG (Eingangsstufe
ng_ldpc_dec_in.v mit Ratenrückgewinnung und Wiederholungspuffer ng_ldpc_dec_harq.v, Kern ng_ldpc_dec_core.v mit
ng_ldpc_dec_spur.v, ng_ldpc_dec_vz.v, ng_ldpc_dec_ram.v, ROM ng_ldpc_rom.v) gegen das Festkommamodell ng/sim/ldpc_fest.py.

Aufruf (schwere Läufe, nur in der Slice, nacheinander):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec all
      (= run_ldpc_dec.py; Vektoren mit 4 Prozessen, Verilator-Bau mit -j 4, 4 Simulationsläufe gleichzeitig)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec mutanten
      (= run_ldpc_dec.py --mutanten: veränderte Eingangsstufen müssen als FAIL erkannt werden; Abschnitt „Mutanten“)
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec synth
      (= run_ldpc_dec.py --synth: Vivado 2022.2 out of context bei 10 ns; Abschnitt „Synthese“)

Ablauf von „all“ (Prüfpunkte, jeder zählt in checks):
  K1  verilator --lint-only -Wall für ng_ldpc_dec, ng_ldpc_dec_in, ng_ldpc_dec_harq: Rückgabe 0, keine Meldung
  K2  ROM-Dateien in ng/rtl/rom aktuell (ldpc_rom.erzeuge); Umlauf-Tabelle (ldpc_rom.schreibe_umlauf) erzeugt
  K3  Fälle: je Stufe die 9 Decoder-Fälle von ldpc_vektoren.schreibe_dekoder (schnell, spaet, nicht, ir2, ir3, ir4,
      ir_nie, zwei, neu – Folgen mit 1 bis 4 Sendungen rv 0, 2, 3, 1 nahe der Schwelle, zwei verschränkte Plätze,
      Platz mit „neue Daten“ neu belegt) und eigene Fälle mit Sollwerten aus ldpc_fest.Zustand:
        zeit  rv 0, 2, 3, 1 mit Zufallswerten (kein Abbruch, 20 Durchläufe): Taktmessung erste und vierte Sendung
        wdh   rv 0, 0, 2 (dieselbe Redundanzversion zweimal), nahe der Schwelle
        satt  (Stufen 0, 9, 14) 9 x rv0 mit |q| = 31 gleichen Vorzeichens, dann einmal umgekehrt: Sättigung bei ±255
        zeit3 rv 0, 1, 2, 3 mit Zufallswerten (20 Durchläufe): rv3 als letzte Sendung hat das größte c0 – ungünstigster
              Fall der Takte (Befund der Gegenprüfung: 229 440 statt der früher genannten 229 410 Takte)
        zeit31 (Stufen 0, 13, 14) wie zeit3 mit job_maxit = 31 (Sollwerte aus ldpc_fest mit max_it 31; der Port
              erlaubt 31 Durchläufe, Gegenprüfung: 346 832 Takte)
      Umlauf-Lauf: Kode k 208, E 4160, QPSK (E > R, ldpc_rom.UMLAUF) auf Stufenplatz 15 einer Prüftabelle: rv 0, 2,
      3, 1 nahe der Schwelle, rv0 allein, Zufallswerte rv 0, 2, 3, 1 – verschränkt mit Fällen der Stufen 0 und 4.
      Je Sendung zusätzlich sSS_pufv.hex: Pufferinhalt mit Merker „abgedeckt“ (Positionen der seit „neue Daten“
      empfangenen Redundanzversionen; nicht abgedeckte Positionen sind im Modell 0, das wird mitgeprüft).
  K4  Auftragslisten: Fälle gemischt über alle Stufen, bis zu 4 Fälle gleichzeitig auf den 8 Plätzen verschränkt;
      Plätze werden bevorzugt mit einer anderen Stufe neu belegt; ist der Platz leer oder hatte eine andere Stufe,
      bekommt die erste Sendung mit Wahrscheinlichkeit 1/2 neu = 0 (muss wie neu = 1 wirken). 3 Aufträge mit dem
      leeren Stufenplatz 15 (job_err) auf belegten Plätzen. Liste B zusätzlich mit Resets mitten in einer Sendung
      (danach sind alle Plätze leer: alle laufenden Fälle beginnen von vorn, mit neu = 0 oder 1).
  K5  Verilator-Bau des Prüfstands tb_ldpc_dec.v
  K6  Läufe „voll“ (Liste A, Latenz 1, ohne Lücken, Aufträge direkt hintereinander – Taktmessung), „luecken1“
      (Liste A, Latenz zufällig 1 … 12 – über SB_OFFEN = 8 –, zufälliges out_ready), „luecken2“ (Liste B mit Resets,
      Latenz 1 … 5, zufälliges out_ready, Pausen, zufällige Anfangswerte aller Register und Speicher) und „umlauf“
      (Liste U mit der Umlauf-Tabelle, Latenz 1 … 3, zufälliges out_ready); dazu „latenz7“, „latenz8“, „latenz12“
      (Liste A, feste Latenz 7 = SB_OFFEN − 1, 8 = SB_OFFEN, 12 > SB_OFFEN, ohne Lücken – Befund der Gegenprüfung zur
      Grenze der offenen Anforderungen). Höchstens 4 Simulationen gleichzeitig. Je Lauf die Summenzeile und je Auftrag
      ein Prüfpunkt (Anforderungen, Kernauftrag mit Zeilenmaske, Laden, Startinhalt und Softwertspeicher nach jedem
      Durchlauf, Nutzbytes, out_last, Durchläufe, Merker, Pufferinhalt aller abgedeckten Positionen, Zustand des Platzes)
  K7  Takte (Läufe „voll“ mit L = 1 und „latenzL“): jeder Auftrag = 30 + c0 + L + E + B + T_Kern mit
      B = ((E − 1) div SB_OFFEN)·max(0, L + 1 − SB_OFFEN) (Kopf ng_ldpc_dec.v; T_Kern taktgenau nach
      run_ldpc_dec_core.takte_modell); je Stufe erste und vierte Sendung der Fälle zeit und zeit3 ≤ 398 438 Takte;
      größter gemessener Wert mit 20 bzw. 31 Durchläufen = größter Wert der Formel über alle Stufen und alle rv der
      letzten Sendung (alle Zeilen)
  K8  Pufferplatz („alter Inhalt wirkt nicht“ ausdrücklich): Zahl der bestandenen Sendungen auf Plätzen, die vorher
      eine andere Stufe hatten (neu = 1 und neu = 0), auf leeren Plätzen (Start, nach Reset) mit neu = 0, mit neue
      Daten auf demselben Platz und derselben Stufe, mit schon empfangener Redundanzversion, mit Umlauf (E > R);
      jede Art muss vorkommen und in allen Läufen bestehen
Schreibt ergebnis.txt (Aufruf, Ergebniszeile, Takte je Stufe gegen das Budget, Läufe, Prüfpunkte; die Abschnitte
Mutanten und Synthese bleiben erhalten) und druckt als letzte Zeile
  NG_TB_RESULT ldpc_dec PASS checks=<n> failed=0     (bzw. FAIL … failed=<m>)
Danach Baureste löschen: build/vek, build/obj_dir (auch in mut_*), alle Dateien über 1 MB in build/.
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import contextlib      # noqa: E402
import datetime        # noqa: E402
import io              # noqa: E402
import multiprocessing  # noqa: E402
import re              # noqa: E402
import shutil          # noqa: E402
import subprocess      # noqa: E402
import sys             # noqa: E402
import time            # noqa: E402

import numpy as np     # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
RTL = os.path.join(NG, "rtl")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
VEK = os.path.join(B, "vek")
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
MODULE = ("ng_ldpc_dec", "ng_ldpc_dec_in", "ng_ldpc_dec_harq")
QUELLEN = [os.path.join(RTL, m + ".v") for m in ("ng_ldpc_dec", "ng_ldpc_dec_in", "ng_ldpc_dec_harq", "ng_ldpc_dec_core",
                                                  "ng_ldpc_dec_spur", "ng_ldpc_dec_vz", "ng_ldpc_dec_ram")]
ROMV = os.path.join(RTL, "ng_ldpc_rom.v")
TB = os.path.join(HERE, "tb_ldpc_dec.v")
KANTEN = os.path.join(RTL, "rom", "ldpc_kanten.hex")
TABELLE = os.path.join(RTL, "rom", "ldpc_tabelle.hex")
SLICE = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/ldpc_dec "
AUFRUF, AUFRUF_MUT, AUFRUF_SYNTH = SLICE + "all", SLICE + "mutanten", SLICE + "synth"
BUDGET = 398438
JOBS = 4
START = 1                       # Startwert von ldpc_vektoren.schreibe_dekoder
H = 8                           # Pufferplätze im Prüfstand
SB_OFFEN = 8
AKTIV_MAX = 4                   # gleichzeitig laufende Fälle
SATT_STUFEN = (0, 9, 14)
ZEIT31_STUFEN = (0, 13, 14)     # Fall zeit31 (job_maxit = 31)
RV_ZEIT3 = (0, 1, 2, 3)         # Folge der Fälle zeit3/zeit31: rv3 zuletzt
UMLAUF_STUFEN = (0, 4)          # Fälle dieser Stufen laufen im Umlauf-Lauf mit
MAX_RESETS = 24
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, os.path.join(RTL, "gen"))
sys.path.insert(0, os.path.join(NG, "tb", "ldpc_dec_core"))
import ldpc_fest as lf          # noqa: E402
import ldpc_rom                 # noqa: E402
import ldpc_vektoren as lv      # noqa: E402
import run_ldpc_dec_core as rk  # noqa: E402  (takte_modell: Takte des Kerns, taktgenau)
import stufen                   # noqa: E402

F = lf.FEST
F31 = lf.Param(F.wk, F.wl, F.wr, F.norm, max_it=31, ncb_max=F.ncb_max, skala6=F.skala6, skala_faktor=F.skala_faktor)
NSTUFEN = len(stufen.STUFEN)
UMLAUF_TAB = os.path.join(B, "ldpc_tabelle_umlauf.hex")
pruef = []                      # (K, Name, ok, Messwert)


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    if not ok or not k.endswith("j"):
        print("%-4s %-56s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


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


def lies_hex(pfad):
    with open(pfad) as f:
        return [int(z, 16) for z in f.read().split()]


def hexdatei(pfad, werte, bits, stellen):
    m = (1 << bits) - 1
    with open(pfad, "w") as f:
        f.write("".join("%0*X\n" % (stellen, int(v) & m) for v in werte))


def spuren(zc):
    """P des Kerns: 4, wenn 4 | Zc, sonst 2"""
    return 4 if zc % 4 == 0 else 2


def maske_zahl(m):
    return sum(1 << r for r in range(len(m)) if m[r])


def abdeckung(kd, rvs):
    """Positionen d, die eine der Sendungen rvs abdeckt (ldpc_fest Kopf (2))"""
    cov = np.zeros(kd.ncb, dtype=bool)
    for rv in rvs:
        cov[kd.pos[rv]] = True
    return cov


def kode_info(kd, nr):
    return {"nr": nr, "zc": kd.zc, "p": spuren(kd.zc), "e": kd.e, "ncb": kd.ncb, "bytes": kd.k // 8,
            "c0": [int(kd.pos[rv][0] + 2 * kd.zc) // kd.zc for rv in range(4)], "umlauf": bool(kd.umlauf)}


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for name in MODULE:
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "--top-module", name] + QUELLEN,
                          os.path.join(LOG, "lint_%s.log" % name))
        merke("K1", "lint_%s (verilator -Wall)" % name, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_rom():
    k, t, _, _ = ldpc_rom.erzeuge()
    gleich = lies_hex(KANTEN) == [x & ldpc_rom.MASKE18 for x in k] and lies_hex(TABELLE) == [x & ldpc_rom.MASKE18 for x in t]
    merke("K2", "ROM-Dateien in ng/rtl/rom aktuell", gleich, "ldpc_rom.erzeuge()")
    with contextlib.redirect_stdout(io.StringIO()):
        p = ldpc_rom.schreibe_umlauf(B)
    tu = lies_hex(p)
    f = ldpc_rom.felder(tu, 15)
    kd = lf.Kode(k=ldpc_rom.UMLAUF["k"], e=ldpc_rom.UMLAUF["e"], qm=ldpc_rom.UMLAUF["qm"])
    ok = tu[:24 * 15] == lies_hex(TABELLE)[:24 * 15] and f["zc"] == kd.zc and f["e"] > f["R"] and kd.umlauf
    merke("K2", "Umlauf-Tabelle (Platz 15: k 208, E 4160, QPSK)", ok,
          "BG%d Zc %d, R %d, E/R %.2f" % (f["bg"], f["zc"], f["R"], f["e"] / f["R"]))


# ---------------------------------------------------------------------------------------------------- K3 Fälle
def erwartung(kd, datensaetze, sendungen, par=F):
    """wie ldpc_vektoren.dekoder_fall, für ein beliebiges Kode-Objekt (auch den Umlauf-Kode)"""
    plaetze = {}
    aus = []
    for s in sendungen:
        z = plaetze.setdefault(s["platz"], lf.Zustand(kd, par))
        maske = z.sendung(s["q"], s["rv"], s["neu"])
        dec, its, mk, zus = z.dekodiere(protokoll=True)
        aus.append({"puffer": z.puffer.copy(), "maske": maske.copy(), "app": [a[0] for a in zus["app"]], "aus": dec[0],
                    "its": int(its[0]), "merker": bool(mk[0]), "rvs": list(z.rvs), "n_app": kd.n_app(maske),
                    "richtig": bool((dec[0] == datensaetze[s["datensatz"]]).all())})
    return aus


def schreibe_fall(ordner, kd, nr, art, datensaetze, sendungen, par=F):
    erg = erwartung(kd, datensaetze, sendungen, par)
    os.makedirs(ordner, exist_ok=True)
    sd = []
    for i, (s, e) in enumerate(zip(sendungen, erg)):
        p = os.path.join(ordner, "s%02d_" % i)
        hexdatei(p + "soft.hex", s["q"], 6, 2)
        cov = abdeckung(kd, e["rvs"])
        assert not np.any(e["puffer"][~cov]), "Modell: nicht abgedeckte Position ungleich 0"
        hexdatei(p + "pufv.hex", (cov.astype(np.int64) << 9) | (e["puffer"].astype(np.int64) & 0x1FF), 10, 3)
        hexdatei(p + "app.hex", np.concatenate(e["app"]), 9, 3)
        hexdatei(p + "aus.hex", lf.bits_zu_bytes(e["aus"]), 8, 2)
        sd.append({"rv": int(s["rv"]), "neu": int(s["neu"]), "lplatz": int(s["platz"]), "soft": p + "soft.hex",
                   "pufv": p + "pufv.hex", "app": p + "app.hex", "aus": p + "aus.hex", "its": e["its"],
                   "merker": int(e["merker"]), "n": e["n_app"], "maske": maske_zahl(e["maske"]),
                   "rset": sum(1 << r for r in set(e["rvs"])), "ncov": int(cov.sum()), "richtig": int(e["richtig"]),
                   "maxit": par.max_it})
    return {"nr": nr, "art": art, "quelle": "eigen", "kode": kode_info(kd, nr), "sendungen": sd}


def faelle_vektoren(nr, d):
    """Decoder-Fälle von ldpc_vektoren.schreibe_dekoder (Dateien unverändert) + Pufferinhalt mit Abdeckung"""
    with contextlib.redirect_stdout(io.StringIO()):
        zeilen = lv.schreibe_dekoder(d, START, [nr], True)
    kd = lf.Kode(nr)
    faelle = []
    for fi, zeile in enumerate(zeilen):
        fd = os.path.join(d, "dek_%03d" % fi)
        info = lies_hex(os.path.join(fd, "info.hex"))
        assert info[0] == nr
        plaetze = {}
        sd = []
        for s in range(info[2]):
            rv, neu, platz, _ = info[3 + 4 * s: 7 + 4 * s]
            if neu:
                plaetze[platz] = []
            plaetze.setdefault(platz, []).append(rv)
            p = os.path.join(fd, "s%02d_" % s)
            its, merker, n_app, richtig = lies_hex(p + "erg.hex")
            puffer = np.array(lies_hex(p + "puffer.hex"), dtype=np.int64)
            cov = abdeckung(kd, plaetze[platz])
            assert len(puffer) == kd.ncb and not np.any(puffer[~cov]), "Abdeckung passt nicht zum Pufferinhalt"
            hexdatei(p + "pufv.hex", (cov.astype(np.int64) << 9) | puffer, 10, 3)
            sd.append({"rv": rv, "neu": neu, "lplatz": platz, "soft": p + "soft.hex", "pufv": p + "pufv.hex",
                       "app": p + "app.hex", "aus": p + "aus.hex", "its": its, "merker": merker, "n": n_app,
                       "maske": lies_hex(p + "maske.hex")[0], "rset": sum(1 << r for r in set(plaetze[platz])),
                       "ncov": int(cov.sum()), "richtig": richtig})
        faelle.append({"nr": nr, "art": zeile.split()[1], "quelle": "vek", "kode": kode_info(kd, nr), "sendungen": sd})
    return faelle


def faelle_eigen(nr, d):
    kd = lf.Kode(nr)
    rng = np.random.default_rng([20261127, 11, nr])
    f = []
    null = [np.zeros(kd.k, dtype=np.uint8)]
    q = [rng.integers(-31, 32, kd.e) for _ in range(4)]
    sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": q[i]} for i, rv in enumerate(lv.RV_FOLGE)]
    f.append(schreibe_fall(os.path.join(d, "zeit"), kd, nr, "zeit", null, sd))
    bits = rng.integers(0, 2, (1, kd.k), dtype=np.uint8)
    cw = kd.kodiere(bits)
    es = lv.LEITER_1PROZENT[nr] - 2.0
    qs = [lv._kanal(kd, cw, rv, es, rng)[0] for rv in (0, 0, 2)]
    sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": qs[i]} for i, rv in enumerate((0, 0, 2))]
    f.append(schreibe_fall(os.path.join(d, "wdh"), kd, nr, "wdh", [bits[0]], sd))
    if nr in SATT_STUFEN:
        s = rng.choice(np.array([-31, 31]), kd.e)
        sd = [{"rv": 0, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": s if i < 9 else -s} for i in range(10)]
        f.append(schreibe_fall(os.path.join(d, "satt"), kd, nr, "satt", null, sd))
    # zeit3 / zeit31: rv3 als letzte Sendung (größtes c0), mit 20 bzw. 31 Durchläufen (neue Zufallszahlen hinten
    # angehängt: die Fälle davor bleiben gleich)
    for art, par in (("zeit3", F), ("zeit31", F31)):
        if art == "zeit31" and nr not in ZEIT31_STUFEN:
            continue
        q3 = [rng.integers(-31, 32, kd.e) for _ in range(4)]
        sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": q3[i]} for i, rv in enumerate(RV_ZEIT3)]
        f.append(schreibe_fall(os.path.join(d, art), kd, nr, art, null, sd, par))
    return f


def _faelle_stufe(nr):
    d = os.path.join(VEK, "st_%02d" % nr)
    os.makedirs(d, exist_ok=True)
    return nr, faelle_vektoren(nr, d) + faelle_eigen(nr, d)


def _faelle_umlauf(_):
    u = ldpc_rom.UMLAUF
    kd = lf.Kode(k=u["k"], e=u["e"], qm=u["qm"])
    d = os.path.join(VEK, "umlauf")
    rng = np.random.default_rng([20261127, 13])
    f = []
    for art, es, rvs in (("u_ir", -11.0, lv.RV_FOLGE), ("u_rv0", -8.5, (0,)), ("u_ir2", -12.0, (0, 3))):
        bits = rng.integers(0, 2, (1, kd.k), dtype=np.uint8)
        cw = kd.kodiere(bits)
        sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": lv._kanal(kd, cw, rv, es, rng)[0]}
              for i, rv in enumerate(rvs)]
        f.append(schreibe_fall(os.path.join(d, art), kd, 15, art, [bits[0]], sd))
    sd = [{"rv": rv, "neu": int(i == 0), "platz": 0, "datensatz": 0, "q": rng.integers(-31, 32, kd.e)}
          for i, rv in enumerate(lv.RV_FOLGE)]
    f.append(schreibe_fall(os.path.join(d, "u_zeit"), kd, 15, "u_zeit", [np.zeros(kd.k, dtype=np.uint8)], sd))
    return 15, f


def k3_faelle():
    t0 = time.time()
    with multiprocessing.Pool(JOBS) as pool:
        erg = dict(pool.map(_faelle_stufe, list(range(NSTUFEN)), chunksize=1) + [_faelle_umlauf(0)])
    for nr in range(NSTUFEN):
        fl = erg[nr]
        arten = [x["art"] for x in fl]
        ns = sum(len(x["sendungen"]) for x in fl)
        erst = {}
        for x in fl:
            if x["art"] in ("ir2", "ir3", "ir4"):
                ok_i = [i for i, s in enumerate(x["sendungen"]) if s["richtig"] and s["merker"]]
                erst[x["art"]] = ok_i[0] + 1 if ok_i else 0
        zeit = [x for x in fl if x["art"] == "zeit"][0]["sendungen"]
        zeit3 = [x for x in fl if x["art"] == "zeit3"][0]["sendungen"]
        zeit31 = [x for x in fl if x["art"] == "zeit31"]
        ok = {"schnell", "spaet", "nicht", "zwei", "neu", "zeit", "wdh", "zeit3"} <= set(arten) \
            and all(erst.get(a) == int(a[2]) for a in ("ir2", "ir3", "ir4")) and len(zeit) == 4 \
            and all(s["its"] == 20 for s in zeit + zeit3) and len(zeit3) == 4 \
            and [s["rv"] for s in zeit3] == list(RV_ZEIT3) \
            and len(zeit31) == (1 if nr in ZEIT31_STUFEN else 0) \
            and all(s["its"] == 31 and s["maxit"] == 31 for x in zeit31 for s in x["sendungen"])
        merke("K3", "Fälle Stufe %2d" % nr, ok, "%d Fälle (%s), %d Sendungen; erst richtig nach Sendung %s; zeit %s; "
              "zeit3 %s%s" % (len(fl), " ".join(arten), ns, " ".join("%s:%d" % kv for kv in sorted(erst.items())),
                              "/".join("%d" % s["its"] for s in zeit), "/".join("%d" % s["its"] for s in zeit3),
                              "".join("; zeit31 " + "/".join("%d" % s["its"] for s in x["sendungen"]) for x in zeit31)))
    fu = erg[15]
    merke("K3", "Fälle Umlauf (Platz 15, E > R)", len(fu) == 4 and all(x["kode"]["umlauf"] for x in fu),
          " ".join("%s(%s)" % (x["art"], ",".join("%d/%d" % (s["its"], s["richtig"]) for s in x["sendungen"]))
                   for x in fu))
    merke("K3", "Fälle erzeugt", True, "%.0f s" % (time.time() - t0))
    return erg


# ---------------------------------------------------------------------------------------------------- K4 Auftragslisten
def bremse(e, lat):
    """B = ((E − 1) div SB_OFFEN)·max(0, L + 1 − SB_OFFEN): Takte, um die die Grenze der offenen Anforderungen
    Phase 3 bei fester Latenz L bremst (Kopf ng_ldpc_dec.v)"""
    return ((e - 1) // SB_OFFEN) * max(0, lat + 1 - SB_OFFEN)


def takte_soll(fall, s, lat=1):
    """T = 30 + c0 + L + E + B + T_Kern (Kopf ng_ldpc_dec.v); (Vorlauf, T)"""
    k = fall["kode"]
    vor = 30 + k["c0"][s["rv"]] + lat + k["e"] + bremse(k["e"], lat)
    if fall["nr"] >= NSTUFEN:
        return vor, None
    b = {"nr": fall["nr"], "p": k["p"], "maske": s["maske"], "n": s["n"], "its": s["its"], "bytes": k["bytes"]}
    return vor, vor + rk.takte_modell(b)


def plane(faelle, seed, resets=False, leer=3):
    """Verschränkte Auftragsliste: bis zu AKTIV_MAX Fälle gleichzeitig auf den H Plätzen"""
    rng = np.random.default_rng(seed)
    reihe = [faelle[i] for i in rng.permutation(len(faelle))]
    n_send = sum(len(f["sendungen"]) for f in faelle)
    leer_bei = set(int(x) for x in rng.choice(np.arange(10, max(11, n_send)), min(leer, max(0, n_send - 10)),
                                              replace=False)) if leer else set()
    letzte = [None] * H         # Stufe, mit der der Platz zuletzt belegt wurde (None: leer)
    frei = set(range(H))
    aktiv, jobs = [], []
    pi, n_reset, seit = 0, 0, 0
    while pi < len(reihe) or aktiv:
        while pi < len(reihe) and len(aktiv) < AKTIV_MAX:
            f = reihe[pi]
            lpl = sorted({s["lplatz"] for s in f["sendungen"]})
            if len(lpl) > len(frei):
                break
            zu = {}
            for lp in lpl:
                kand = sorted(frei)
                anders = [p for p in kand if letzte[p] is not None and letzte[p] != f["nr"]]
                wahl = anders if anders and rng.random() < 0.7 else kand
                p = int(rng.choice(wahl))
                frei.discard(p)
                zu[lp] = p
            aktiv.append({"fall": f, "i": 0, "pl": zu})
            pi += 1
        a = aktiv[int(rng.integers(len(aktiv)))]
        f = a["fall"]
        s = f["sendungen"][a["i"]]
        gp = a["pl"][s["lplatz"]]
        neu, flip = s["neu"], False
        if neu and letzte[gp] != f["nr"] and rng.random() < 0.5:
            neu, flip = 0, True
        job = {"typ": 0, "fall": f, "s": s, "platz": gp, "neu": neu, "flip": flip, "vorher": letzte[gp], "rdel": 0}
        if resets and seit >= 10 and n_reset < MAX_RESETS and rng.random() < 0.06:
            vor, tsoll = takte_soll(f, s)
            tsoll = tsoll or vor + 2000
            x = rng.random()
            if x < 0.4:
                job["rdel"] = int(rng.integers(2, vor))
            elif x < 0.6:
                job["rdel"] = int(rng.integers(vor, vor + 93 + s["n"]))
            else:
                job["rdel"] = int(rng.integers(vor + 93 + s["n"], tsoll - 1))
            job["typ"] = 2
            jobs.append(job)
            n_reset += 1
            seit = 0
            letzte = [None] * H
            for b in aktiv:
                b["i"] = 0
            continue
        jobs.append(job)
        seit += 1
        letzte[gp] = f["nr"]
        a["i"] += 1
        if a["i"] == len(f["sendungen"]):
            aktiv.remove(a)
            frei.update(a["pl"].values())
        if len(jobs) in leer_bei:
            jobs.append({"typ": 1, "platz": int(rng.integers(H)), "rv": int(rng.integers(4)), "neu": int(rng.integers(2))})
    return jobs


def schreibe_jobs(jobs, pfad):
    with open(pfad, "w") as f:
        for j in jobs:
            if j["typ"] == 1:
                f.write("1 15 4 %d %d %d 20 0 0 0 0 0 0 0 0 0 - - - -\n" % (j["rv"], j["neu"], j["platz"]))
                continue
            s, k = j["s"], j["fall"]["kode"]
            f.write("%d %d %d %d %d %d %d %d %d %d %d %d %d %X %X %d %s %s %s %s\n" % (
                j["typ"], j["fall"]["nr"], k["p"], s["rv"], j["neu"], j["platz"], s.get("maxit", F.max_it), k["e"],
                k["ncb"], s["n"],
                k["bytes"], s["its"], s["merker"], s["maske"], s["rset"], j["rdel"], s["soft"], s["pufv"], s["app"],
                s["aus"]))


def maxapp_von(jobs):
    return max([(j["s"]["its"] + 1) * j["s"]["n"] for j in jobs if j["typ"] != 1] + [16]) + 16


def k4_listen(erg):
    alle = [f for nr in range(NSTUFEN) for f in erg[nr]]
    la = plane(alle, 4711)
    lb = plane(alle, 4712, resets=True)
    lu = plane(erg[15] + [f for nr in UMLAUF_STUFEN for f in erg[nr] if f["art"] in ("ir4", "neu", "zwei", "wdh")],
               4713, leer=0)
    listen = {"A": la, "B": lb, "U": lu}
    for name, jl in listen.items():
        schreibe_jobs(jl, os.path.join(B, "auftraege_%s.txt" % name))
        typ = [j["typ"] for j in jl]
        anders = sum(1 for j in jl if j["typ"] == 0 and j["vorher"] is not None and j["vorher"] != j["fall"]["nr"])
        merke("K4", "Auftragsliste %s" % name, len(jl) > 0,
              "%d Aufträge: %d Sendungen, %d leer (job_err), %d mit Reset; %d auf Plätzen mit vorher anderer Stufe, "
              "davon %d mit neu = 0" % (len(jl), typ.count(0), typ.count(1), typ.count(2), anders,
                                        sum(1 for j in jl if j["typ"] == 0 and j["flip"] and j["vorher"] is not None)))
    return listen


# ---------------------------------------------------------------------------------------------------- K5, K6
def k5_bau(ordner=None, quellen=None, kz="K5", maxapp=300000):
    ordner = ordner or B
    mdir = os.path.join(ordner, "obj_dir")
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_ldpc_dec", "-o", "tb", '-GKANTEN_DATEI="%s"' % KANTEN,
                         '-GTABELLE_DATEI="%s"' % TABELLE, "-GMAXAPP=%d" % maxapp, "-GH=%d" % H,
                         "-GSB_OFFEN=%d" % SB_OFFEN, TB, ROMV] + (quellen or QUELLEN),
                        os.path.join(ordner, "verilator_bau.log"), timeout=900)
    exe = os.path.join(mdir, "tb")
    if kz:
        merke(kz, "Verilator-Bau tb_ldpc_dec", rc == 0 and os.path.isfile(exe), "rc=%d, %.0f s" % (rc, sek))
    return exe if rc == 0 and os.path.isfile(exe) else None


# Name, Liste, Latenz (0 = fest 1, K > 0 zufällig 1 … K, K < 0 fest −K), bp, jgap, seed, zufällige Anfangswerte,
# Umlauf-Tabelle. Die Reihenfolge der ersten vier ist fest (mutanten() benutzt PLAN[1] und PLAN[3]).
PLAN = (("voll", "A", 0, 0, 0, 1, False, False), ("luecken1", "A", 12, 1, 0, 3, False, False),
        ("luecken2", "B", 5, 1, 1, 7, True, False), ("umlauf", "U", 3, 1, 0, 11, False, True),
        ("latenz7", "A", -(SB_OFFEN - 1), 0, 0, 13, False, False), ("latenz8", "A", -SB_OFFEN, 0, 0, 17, False, False),
        ("latenz12", "A", -12, 0, 0, 19, False, False))
# Läufe mit fester Latenz und ohne Lücken: Takte je Auftrag nach der Formel geprüft (K7); Latenz L
TAKT_LAEUFE = {"voll": 1, "latenz7": SB_OFFEN - 1, "latenz8": SB_OFFEN, "latenz12": 12}


def sim_args(liste, n, pre, lat, bp, jgap, seed, zufall_init, tab):
    a = ["+jobs=" + liste, "+njobs=%d" % n, "+lat=%d" % lat, "+bp=%d" % bp, "+jgap=%d" % jgap, "+seed=%d" % seed,
         "+rpt=" + pre + ".rpt", "+sum=" + pre + ".sum"]
    if tab:
        a.append("+tabelle=" + UMLAUF_TAB)
    if zufall_init:
        a += ["+verilator+rand+reset+2", "+verilator+seed+%d" % (1000 + seed)]
    return a


def lies_lauf(pre):
    try:
        summe = open(pre + ".sum").read().strip()
    except OSError:
        summe = ""
    zeilen = []
    try:
        with open(pre + ".rpt") as f:
            zeilen = [[int(x) for x in z.split()] for z in f if z.strip()]
    except OSError:
        pass
    return summe, zeilen


def job_ok(j, z):
    """Prüfpunkt eines Auftrags aus der rpt-Zeile: (ok, Text)"""
    if j["typ"] == 1:
        return z[1] == 1 and z[5] == 24 and z[6] == -1 and sum(z[7:17]) == 0, "leer: job_err nach %d Takten" % z[5]
    if j["typ"] == 2:
        return z[1] == 2 and z[15] == 0, "Reset nach %d Takten, Anforderungsfehler %d" % (j["rdel"], z[15])
    s = j["s"]
    ok = z[2] == j["fall"]["nr"] and z[3] == s["its"] and z[4] == s["merker"] and z[5] > 0 and sum(z[7:17]) == 0 \
        and z[17] == (s["its"] + 1) * s["n"] and z[18] == s["its"] and z[19] == s["ncov"]
    return ok, ("Durchläufe %d/%d, Merker %d/%d, Takte %d, Fehler Byte %d last %d Durchlauf %d Merker %d Speicher %d "
                "Puffer %d Zustand %d Laden %d Anforderung %d Maske %d; Worte %d/%d, Puffer %d/%d"
                % (z[3], s["its"], z[4], s["merker"], z[5], z[7], z[8], z[9], z[10], z[11], z[12], z[13], z[14], z[15],
                   z[16], z[17], (s["its"] + 1) * s["n"], z[19], s["ncov"]))


def k6_laeufe(exe, listen, plan=PLAN):
    """Simulationsläufe, höchstens JOBS gleichzeitig (in Wellen)"""
    fertig = []
    for w in range(0, len(plan), JOBS):
        t0 = time.time()
        procs = []
        for name, ln, lat, bp, jgap, seed, zi, tab in plan[w: w + JOBS]:
            pre = os.path.join(B, "sim_" + name)
            for e in (".rpt", ".sum"):
                if os.path.exists(pre + e):
                    os.remove(pre + e)
            logf = open(pre + ".log", "wb")
            jl = listen[ln]
            procs.append((name, ln, pre, logf, time.time(), subprocess.Popen(
                [exe] + sim_args(os.path.join(B, "auftraege_%s.txt" % ln), len(jl), pre, lat, bp, jgap, seed, zi, tab),
                stdout=logf, stderr=subprocess.STDOUT)))
        for name, ln, pre, logf, ts, p in procs:
            try:
                rc = p.wait(timeout=max(1.0, 1500 - (time.time() - t0)))
            except subprocess.TimeoutExpired:
                p.kill()
                rc = 124
            logf.close()
            fertig.append((name, ln, pre, rc, time.time() - ts))
    erg = {}
    for name, ln, pre, rc, sek in fertig:
        summe, zeilen = lies_lauf(pre)
        jl = listen[ln]
        merke("K6", "Lauf %s (Liste %s): Summenzeile" % (name, ln),
              rc == 0 and summe.startswith("NG_TB_SIM PASS") and len(zeilen) == len(jl),
              "%s (rc=%d, %.0f s)" % (summe or "keine Summenzeile", rc, sek))
        for i, j in enumerate(jl):
            if i < len(zeilen):
                ok, wert = job_ok(j, zeilen[i])
            else:
                ok, wert = False, "fehlt"
            art = "leer" if j["typ"] == 1 else "%s/%d" % (j["fall"]["art"], j["fall"]["sendungen"].index(j["s"]) + 1)
            merke("K6j", "%s Auftrag %d Stufe %s %s" % (name, i, j.get("fall", {}).get("nr", 15), art), ok, wert)
        erg[name] = (summe, zeilen, sek)
    return erg


# ---------------------------------------------------------------------------------------------------- K7, K8
def takte_max_formel(its):
    """größtes T der Formel (L = 1) über alle Stufen und alle rv der letzten Sendung, mit allen Zeilen (Maske nach
    rv 0–3: größte mögliche Maske, N und Kerntakte hängen nur von ihr ab, c0 nur vom rv der letzten Sendung) und
    its Durchläufen: (T, Stufe, rv)"""
    best = (0, None, None)
    for nr in range(NSTUFEN):
        kd = lf.Kode(nr)
        m = kd.maske(list(range(4)))
        fall = {"nr": nr, "kode": kode_info(kd, nr)}
        for rv in range(4):
            t = takte_soll(fall, {"rv": rv, "maske": maske_zahl(m), "n": kd.n_app(m), "its": its})[1]
            if t > best[0]:
                best = (t, nr, rv)
    return best


ZEIT_SPALTEN = (("zeit", 0, "erste Sendung (rv0)"), ("zeit", 3, "vierte Sendung (rv 0,2,3,1)"),
                ("zeit3", 3, "vierte Sendung (rv 0,1,2,3)"), ("zeit31", 3, "vierte Sendung (rv 0,1,2,3), max_it 31"))


def k7_takte(listen, erg):
    """Takte je Auftrag in den Läufen mit fester Latenz (TAKT_LAEUFE); Tabelle und Höchstwerte aus „voll“"""
    jl = listen["A"]
    tab = {}
    gross = {}
    for name, lat in TAKT_LAEUFE.items():
        if name not in erg or len(erg[name][1]) != len(jl):
            merke("K7", "Takte Lauf %s (L = %d)" % (name, lat), False, "kein vollständiger Lauf")
            continue
        n_gl = n_vor = n_bl = 0
        abw = []
        zuschlag = {}
        for i, (j, z) in enumerate(zip(jl, erg[name][1])):
            if j["typ"] != 0:
                continue
            n_bl += 1
            vor, tsoll = takte_soll(j["fall"], j["s"], lat)
            n_vor += z[6] == vor
            if z[5] == tsoll:
                n_gl += 1
            elif len(abw) < 5:
                abw.append("Auftrag %d Stufe %d %s: %d statt %d (Vorlauf %d/%d)" % (
                    i, j["fall"]["nr"], j["fall"]["art"], z[5], tsoll, z[6], vor))
            e = j["fall"]["kode"]["e"]
            zuschlag[e] = bremse(e, lat)
            if name != "voll":
                continue
            idx = j["fall"]["sendungen"].index(j["s"])
            if j["fall"]["art"] in ("zeit", "zeit3", "zeit31"):
                tab.setdefault(j["fall"]["nr"], {})[(j["fall"]["art"], idx)] = (z[5], j)
            its = j["s"]["its"]
            if its == j["s"].get("maxit", F.max_it) and z[5] > gross.get(its, (0, None))[0]:
                gross[its] = (z[5], j)
        merke("K7", "Takte %s (L = %d) = 30+c0+L+E+B+T_Kern" % (name, lat), n_gl == n_bl and n_vor == n_bl,
              "%d von %d Aufträgen taktgenau, Vorlauf gleich bei %d; B je E: %s%s" % (
                  n_gl, n_bl, n_vor, ", ".join("%d: %d" % kv for kv in sorted(zuschlag.items())),
                  ("; " + "; ".join(abw)) if abw else ""))
    zeilen_tab = []
    for nr in range(NSTUFEN):
        e = tab.get(nr, {})
        for art, idx, name in ZEIT_SPALTEN:
            if art == "zeit31" and nr not in ZEIT31_STUFEN:
                continue
            t, j = e.get((art, idx), (0, None))
            soll = 31 if art == "zeit31" else 20
            ok = j is not None and 0 < t <= BUDGET and j["s"]["its"] == soll
            merke("K7", "Takte Stufe %2d %s ≤ %d" % (nr, name, BUDGET), ok,
                  "%d Takte = %.1f %% (%d Durchläufe)" % (t, 100.0 * t / BUDGET, soll))
        zeilen_tab.append((nr, e))
    for its in (20, 31):
        t_f, nr_f, rv_f = takte_max_formel(its)
        t_m, j_m = gross.get(its, (0, None))
        ok = j_m is not None and t_m == t_f and j_m["fall"]["nr"] == nr_f and j_m["s"]["rv"] == rv_f
        wert = "Formel über alle Stufen und rv: %d Takte (Stufe %d, rv%d zuletzt) = %.1f %%" % (
            t_f, nr_f, rv_f, 100.0 * t_f / BUDGET)
        if j_m is not None:
            wert = "gemessen %d Takte (Stufe %d, Fall %s, Sendung %d rv%d) = %.1f %%; %s" % (
                t_m, j_m["fall"]["nr"], j_m["fall"]["art"], j_m["fall"]["sendungen"].index(j_m["s"]) + 1,
                j_m["s"]["rv"], 100.0 * t_m / BUDGET, wert)
        merke("K7", "größter Wert mit %d Durchläufen = Formel-Maximum" % its, ok, wert)
    return zeilen_tab


def k8_alter_inhalt(listen, erg):
    zaehl = {}
    for name, ln in ((p[0], p[1]) for p in PLAN):
        if name not in erg:
            continue
        zl = erg[name][1]
        for i, j in enumerate(listen[ln]):
            if j["typ"] != 0 or i >= len(zl):
                continue
            ok = job_ok(j, zl[i])[0]
            nr = j["fall"]["nr"]
            arten = []
            if j["vorher"] is not None and j["vorher"] != nr:
                arten.append("andere Stufe, neu = %d" % j["neu"])
            if j["flip"] and j["vorher"] is None:
                arten.append("leerer Platz (Start/Reset), neu = 0")
            idx = j["fall"]["sendungen"].index(j["s"])
            if j["fall"]["art"] in ("wdh", "satt") and j["s"]["rv"] in [x["rv"] for x in j["fall"]["sendungen"][:idx]]:
                arten.append("Redundanzversion doppelt")
            if j["fall"]["kode"]["umlauf"]:
                arten.append("Umlauf E > R")
            if j["fall"]["art"] == "neu" and j["fall"]["sendungen"].index(j["s"]) == 1:
                arten.append("neue Daten, gleiche Stufe, gleicher Platz")
            for a in arten:
                n, g = zaehl.get(a, (0, 0))
                zaehl[a] = (n + 1, g + ok)
    for a in ("andere Stufe, neu = 1", "andere Stufe, neu = 0", "leerer Platz (Start/Reset), neu = 0",
              "neue Daten, gleiche Stufe, gleicher Platz", "Redundanzversion doppelt", "Umlauf E > R"):
        n, g = zaehl.get(a, (0, 0))
        merke("K8", "Pufferplatz: %s" % a, n > 0 and n == g, "%d von %d Sendungen bestanden (alle Läufe)" % (g, n))


# ---------------------------------------------------------------------------------------------------- Bericht
ABSCHNITTE = (("--- Mutanten", "--- Ende Mutanten", "make mutanten"), ("--- Synthese", "--- Ende Synthese", "make synth"))


def abschnitt_alt(a, e):
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        return None
    if a in text and e in text:
        return text[text.index(a): text.index(e) + len(e)]
    return None


def abschnitt_setzen(a, e, inhalt):
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        text = ""
    if a in text and e in text:
        text = text[: text.index(a)] + inhalt + text[text.index(e) + len(e):]
    else:
        zeilen = text.rstrip("\n").split("\n")
        if zeilen and zeilen[-1].startswith("NG_TB_RESULT"):
            text = "\n".join(zeilen[:-1]) + "\n" + inhalt + "\n\n" + zeilen[-1] + "\n"
        else:
            text = text + "\n" + inhalt + "\n"
    with open(ERGEBNIS, "w") as f:
        f.write(text)


def bericht(tab, erg, listen, ergebniszeile, werkzeuge):
    z = []
    z.append("# ng/tb/ldpc_dec – Prüfstand vollständiger LDPC-Decoder ng/rtl/ng_ldpc_dec.v (ng_ldpc_dec_in.v, "
             "ng_ldpc_dec_harq.v,")
    z.append("# Kern ng_ldpc_dec_core.v mit spur/vz/ram, ng_ldpc_rom.v) gegen das Festkommamodell ng/sim/ldpc_fest.py")
    z.append("Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    z.append("Aufruf:     %s" % AUFRUF)
    z.append("Werkzeuge:  %s" % werkzeuge)
    z.append("Ergebnis:   %s" % ergebniszeile)
    z.append("Parameter:  H = %d Pufferplätze, SB_OFFEN = %d; Satz %r" % (H, SB_OFFEN, F))
    z.append("")
    z.append("Takte je Stufe (Lauf „voll“, Fälle zeit und zeit3: Zufallswerte, kein Abbruch, 20 Durchläufe; Annahme des")
    z.append("Auftrags bis Übernahme des letzten Bytes, beide mitgezählt; Softwert-Latenz 1 Takt, Ausgabe ohne Lücken;")
    z.append("Budget %d Takte = 15 Symbole). Erste Sendung rv0; vierte Sendung rv1 nach rv 0, 2, 3 (zeit) und rv3 nach"
             % BUDGET)
    z.append("rv 0, 1, 2 (zeit3), beide mit allen Zeilen. Zerlegung: Vorlauf = 30 + c0 + 1 + E (Tabelle, Spalte von g0,")
    z.append("Anfordern und Addieren), Kern = Takte ng_ldpc_dec_core (93 + N + Durchläufe + Ausgabe). Rechts die Sendungen")
    z.append("aus ldpc_vektoren mit Merker 1: Anzahl, mittlere Takte.")
    z.append("Nr Stufe       BG  Zc P    E |  erste: Zeilen    N Vorlauf    Takte Anteil |  vierte rv1: Zeilen    N Vorlauf"
             "    Takte Anteil |  vierte rv3: Vorlauf    Takte Anteil | dekodiert: n  Takte Mittel")
    gross = (None, 0, "")
    z31 = []
    for nr, e in tab:
        kd = lf.Kode(nr)
        teile = []
        for art, idx, _ in ZEIT_SPALTEN:
            t, j = e.get((art, idx), (0, None))
            if art == "zeit31":
                if j is not None:
                    z31.append("  Stufe %2d: vierte Sendung rv3 nach rv 0, 1, 2, alle Zeilen, 31 Durchläufe: %d Takte = "
                               "%.1f %% (Vorlauf %d)" % (nr, t, 100.0 * t / BUDGET, takte_soll(j["fall"], j["s"])[0]))
                continue
            if j is None:
                teile.append("        -    -       -        -     -  ")
                continue
            vor = takte_soll(j["fall"], j["s"])[0]
            nz = bin(j["s"]["maske"]).count("1")
            if art == "zeit3":
                teile.append("        %6d %8d %5.1f %%" % (vor, t, 100.0 * t / BUDGET))
            else:
                teile.append("        %3d %5d %6d %8d %5.1f %%" % (nz, j["s"]["n"], vor, t, 100.0 * t / BUDGET))
            if t > gross[1]:
                gross = (nr, t, "rv%d zuletzt" % j["s"]["rv"])
        gut = []
        if "voll" in erg:
            for j, zz in zip(listen["A"], erg["voll"][1]):
                if j["typ"] == 0 and j["fall"]["nr"] == nr and j["fall"]["quelle"] == "vek" and j["s"]["merker"]:
                    gut.append(zz[5])
        z.append("%2d %-11s  %d %3d %d %4d |%s |    %s |    %s |          %2d %8.0f" % (
            nr, stufen.STUFEN[nr][2], kd.bg, kd.zc, spuren(kd.zc), kd.e, teile[0], teile[1], teile[2], len(gut),
            float(np.mean(gut)) if gut else 0.0))
    if gross[0] is not None:
        z.append("Größter Wert mit 20 Durchläufen: Stufe %d (%s), %d Takte = %.1f %% des Budgets." % (
            gross[0], gross[2], gross[1], 100.0 * gross[1] / BUDGET))
    if z31:
        z.append("Mit job_maxit = 31 (der Port erlaubt es; Fall zeit31, Lauf „voll“):")
        z.extend(z31)
    z.append("Feste Latenz L ≥ SB_OFFEN bremst die Anforderungen: B = ((E − 1) div %d)·(L + 1 − %d) Takte mehr (Läufe"
             % (SB_OFFEN, SB_OFFEN))
    z.append("latenz8/latenz12, K7); bei L ≤ %d gilt B = 0 (Lauf latenz7)." % (SB_OFFEN - 1))
    z.append("")
    z.append("Läufe (Takte = Takte des ganzen Simulationslaufs):")
    for name, ln, lat, bp, jgap, seed, zi, tab_u in PLAN:
        if name in erg:
            z.append("  %-9s Liste %s, Latenz %s, out_ready %s, Pausen %s%s%s:" % (
                name, ln, "1" if lat == 0 else ("fest %d" % -lat if lat < 0 else "1 … %d" % lat),
                "zufällig" if bp else "1", "ja" if jgap else "nein",
                ", zufällige Anfangswerte" if zi else "", ", Umlauf-Tabelle" if tab_u else ""))
            z.append("            %s  [%.0f s]" % (erg[name][0], erg[name][2]))
    z.append("")
    z.append("Prüfpunkte (Einzelaufträge K6j – je Lauf und Auftrag: Anforderungen, Kernauftrag mit Zeilenmaske, Laden,")
    z.append("Startinhalt und Softwertspeicher nach jedem Durchlauf, Nutzbytes, out_last, Durchläufe, Merker, Pufferinhalt")
    z.append("aller abgedeckten Positionen, Zustand des Platzes – zusammengefasst):")
    for k, name, ok, wert in pruef:
        if not k.endswith("j"):
            z.append("  %-4s %-56s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    nj = [p for p in pruef if p[0] == "K6j"]
    z.append("  K6j  Einzelaufträge: %d von %d bestanden" % (sum(1 for p in nj if p[2]), len(nj)))
    fehl = [p for p in pruef if p[0].endswith("j") and not p[2]]
    z.append("  fehlgeschlagene Einzelaufträge: %s" % ("keine" if not fehl else "%d, die ersten: %s" % (
        len(fehl), "; ".join("%s (%s)" % (p[1], p[3]) for p in fehl[:8]))))
    z.append("")
    for a, e, ziel in ABSCHNITTE:
        alt = abschnitt_alt(a, e)
        z.append(alt if alt else "%s (%s)\nnoch nicht gelaufen\n%s" % (a, ziel, e))
        z.append("")
    z.append(ergebniszeile)
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(z) + "\n")


def aufraeumen():
    """Baureste löschen: Vektoren, obj_dir, alle Dateien über 1 MB; kleine Ergebnisdateien bleiben"""
    shutil.rmtree(VEK, ignore_errors=True)
    for wurzel, ordner, _ in os.walk(B):
        if "obj_dir" in ordner:
            shutil.rmtree(os.path.join(wurzel, "obj_dir"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            try:
                if os.path.getsize(p) > 1 << 20:
                    os.remove(p)
            except OSError:
                pass


def werkzeug_versionen():
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    return "%s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__)


def vorbereiten():
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(VEK, exist_ok=True)


def alles():
    vorbereiten()
    tab, erg, listen = [], {}, {}
    try:
        k1_lint()
        k2_rom()
        faelle = k3_faelle()
        listen = k4_listen(faelle)
        exe = k5_bau(maxapp=max(maxapp_von(jl) for jl in listen.values()))
        if exe:
            erg = k6_laeufe(exe, listen)
            if "voll" in erg and len(erg["voll"][1]) == len(listen["A"]):
                tab = k7_takte(listen, erg)
            else:
                merke("K7", "Takte je Stufe", False, "kein vollständiger Lauf „voll“")
            k8_alter_inhalt(listen, erg)
    except Exception as e:                                           # noqa: BLE001
        import traceback
        traceback.print_exc()
        merke("K0", "Ablauf", False, "Ausnahme: %r" % e)
    finally:
        aufraeumen()
    n = len(pruef)
    nf = sum(1 for p in pruef if not p[2])
    zeile = "NG_TB_RESULT ldpc_dec %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", n, nf)
    bericht(tab, erg, listen, zeile, werkzeug_versionen())
    print(zeile, flush=True)
    return nf == 0


# ---------------------------------------------------------------------------------------------------- Mutanten
MUTANTEN = (
    # Name, Datei, [(alt, neu), …] – jeder Mutant muss in den Läufen luecken1 (Liste A) oder umlauf als FAIL auffallen
    ("neue_daten_wirkungslos", "ng_ldpc_dec_in.v",
     [("wire        frisch = neu || !bel || (zq[53:50] != stufe);", "wire        frisch = !bel || (zq[53:50] != stufe);")]),
    ("stufenwechsel_nicht_erkannt", "ng_ldpc_dec_in.v",
     [("wire        frisch = neu || !bel || (zq[53:50] != stufe);", "wire        frisch = neu || !bel;")]),
    ("abdeckung_ignoriert", "ng_ldpc_dec_in.v",
     [("wire        gilt   = |(rset & cov);", "wire        gilt   = |rset;")]),
    ("umlauf_ohne_wiederholung", "ng_ldpc_dec_in.v",
     [("wire        a0_g   = gilt || ({1'b0, na} >= rlen);", "wire        a0_g   = gilt;")]),
    ("fuellbits_null", "ng_ldpc_dec_in.v",
     [("((b2_k == 2'd1) ? 9'h0FF : 9'h000)", "9'h000")]),
    ("ohne_saettigung", "ng_ldpc_dec_in.v",
     [("a3_s <= sat9(a2_sum);", "a3_s <= a2_sum[8:0];")]),
    ("maske_ohne_sendung", "ng_ldpc_dec_in.v",
     [("if (col >= kbf)\n", "if (col > 7'd70)\n")]),
    ("umlauf_falsche_position", "ng_ldpc_dec_in.v",
     [("                        da  <= 13'd0;\n", "                        da  <= 13'd1;\n")]),
    ("ncb_grenze_eins_weiter", "ng_ldpc_dec_in.v",
     [("wire        b_r    = !b_p && !b_f && (db < ncb);", "wire        b_r    = !b_p && !b_f && (db <= ncb);")]),
    ("anforderungen_unbegrenzt", "ng_ldpc_dec_in.v",
     [("(offen != OFFEN_I[4:0])", "1'b1")]),
    ("menge_ohne_neue_rv", "ng_ldpc_dec_in.v",
     [("rset    <= rset | rv_bit;", "rset    <= rset;")]),
)


def mutanten():
    """Veränderte Eingangsstufen gegen Liste A (Latenz 1 … 12, zufälliges out_ready) und Liste U (Umlauf)"""
    global pruef
    vorbereiten()
    t0 = time.time()
    zeilen = []
    n_ok = 0
    try:
        k2_rom()
        faelle = k3_faelle()
        listen = k4_listen(faelle)
        ok_vek = all(p[2] for p in pruef)
        pruef = []
        maxapp = max(maxapp_von(jl) for jl in listen.values())
        plan = (PLAN[1], PLAN[3])
        vorb = []
        for name, datei, ers in MUTANTEN:
            d = os.path.join(B, "mut_" + name)
            os.makedirs(d, exist_ok=True)
            quelle = open(os.path.join(RTL, datei)).read()
            eindeutig = all(quelle.count(a) == 1 for a, _ in ers)
            for a, n in ers:
                quelle = quelle.replace(a, n)
            with open(os.path.join(d, datei), "w") as f:
                f.write(quelle)
            qs = [os.path.join(d, datei) if os.path.basename(q) == datei else q for q in QUELLEN]
            exe = k5_bau(d, qs, kz=None, maxapp=maxapp) if eindeutig else None
            vorb.append((name, d, eindeutig, exe))
        for i in range(0, len(vorb), 2):                          # je 2 Mutanten x 2 Läufe gleichzeitig
            procs = []
            for name, d, eindeutig, exe in vorb[i: i + 2]:
                if not exe:
                    zeilen.append("  %-32s FEHLER %s" % (name, "Textstelle nicht eindeutig" if not eindeutig else "Bau gescheitert"))
                    continue
                pp = []
                for lname, ln, lat, bp, jgap, seed, zi, tab in plan:
                    pre = os.path.join(d, lname)
                    logf = open(pre + ".log", "wb")
                    jl = listen[ln]
                    pp.append((lname, ln, pre, logf, subprocess.Popen(
                        [exe] + sim_args(os.path.join(B, "auftraege_%s.txt" % ln), len(jl), pre, lat, bp, jgap, seed,
                                         zi, tab), stdout=logf, stderr=subprocess.STDOUT)))
                procs.append((name, pp))
            for name, pp in procs:
                fail, txt = False, []
                for lname, ln, pre, logf, p in pp:
                    try:
                        p.wait(timeout=1200)
                    except subprocess.TimeoutExpired:
                        p.kill()
                    logf.close()
                    summe, zl = lies_lauf(pre)
                    n_bl = sum(1 for j, z in zip(listen[ln], zl) if not job_ok(j, z)[0])
                    f = not summe.startswith("NG_TB_SIM PASS")
                    fail |= f
                    txt.append("%s: %s, Aufträge mit Abweichung %d von %d" % (lname, "FAIL" if f else "PASS", n_bl,
                                                                            len(listen[ln])))
                n_ok += fail
                zeilen.append("  %-32s %-15s %s" % (name, "erkannt (FAIL)" if fail else "NICHT ERKANNT", "; ".join(txt)))
                print(zeilen[-1], flush=True)
        if not ok_vek:
            zeilen.append("  Vektoren unvollständig (K2/K3/K4 nicht bestanden)")
            n_ok = -1
    finally:
        aufraeumen()
    kopf = "%s (make mutanten, %s, %.0f s): %d von %d erkannt\nAufruf: %s\nJede Zeile ändert eine Stelle von " \
           "ng_ldpc_dec_in.v und läuft gegen Liste A (Latenz 1 … 12, zufälliges out_ready)\nund Liste U (Umlauf-Tabelle); " \
           "jeder Mutant muss in mindestens einem der beiden Läufe als FAIL auffallen." % (
               ABSCHNITTE[0][0], datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), time.time() - t0, n_ok,
               len(MUTANTEN), AUFRUF_MUT)
    abschnitt_setzen(ABSCHNITTE[0][0], ABSCHNITTE[0][1], kopf + "\n" + "\n".join(zeilen) + "\n" + ABSCHNITTE[0][1])
    print("NG_TB_MUTANTEN %d von %d erkannt" % (n_ok, len(MUTANTEN)))
    return n_ok == len(MUTANTEN)


# ---------------------------------------------------------------------------------------------------- Synthese
def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    out = os.path.join(B, "synth")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    rc, _, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-log", os.path.join(out, "vivado.log"), "-source",
                       os.path.join(HERE, "synth_ooc.tcl"), "-tclargs", NG, out], os.path.join(out, "stdout.txt"),
                      cwd=out, timeout=2400)
    try:
        summe = open(os.path.join(out, "summary.txt")).read().strip()
    except OSError:
        summe = "keine summary.txt (rc=%d)" % rc
    a, e, _ = ABSCHNITTE[1]
    abschnitt_setzen(a, e, "%s (make synth, %s, %.0f s, rc=%d)\nAufruf: %s\n%s\n%s" % (
        a, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), sek, rc, AUFRUF_SYNTH, summe, e))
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
    if "--mutanten" in sys.argv:
        sys.exit(0 if mutanten() else 1)
    sys.exit(0 if alles() else 1)
