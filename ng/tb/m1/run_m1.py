#!/usr/bin/env python3
"""run_m1.py – Generalprobe für den Funkversuch M1 (ng/fpga/einbau_plan.md §4 A5) in der Simulation: zwei Kerne ng_core
(Basisstation und Endgerät, tb_m1.v) mit der PS-Software aus fpga_ng/sw (m1_main.cpp, m1_glue.c).

Aufruf (schwerer Lauf, nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/m1 all
  run_m1.py --nur NAME[,NAME]    nur diese Läufe (ohne Mutanten und Rechnungen), zur Fehlersuche
  run_m1.py --ohne-bau           vorhandenes Kompilat build/obj benutzen
  run_m1.py --teil 1|2|3|4       in vier Schritten, jeder unter 600 s (make teil1 … teil4 – nacheinander, jeder in
                                 der Slice): 1 = Lint, Bau, die ersten 7 Läufe; 2 = die übrigen Läufe, Auswertung
                                 aller Läufe; 3 = Rechnungen K7/K8; 4 = Mutanten, ergebnis.txt, Aufräumen. Der
                                 Zwischenstand steht in build/zustand.pkl. (Mit dem NG-Empfang im Kern brauchen die 13
                                 Simulationen zusammen 535 s statt vorher rund 250 s.)
Stand M2 (NG-Empfang im Kern, ng/fpga/einbau_m2.md): im Lauf ul liefern jetzt beide Seiten Pakete 0xA6 – das UE die
DL-Schlitze (Typ 0/1), die BS die UL-Schlitze (Typ 4); die Prüfpunkte K5/K6 verlangen das (vorher: kein 0xA6). Der
bitgenaue Vergleich der Pakete gegen ng/sim/rahmen_fest_rx.py steht in ng/tb/m2.

Läufe (build/lauf/<name>.*; je Lauf Mitschrift .log und die Abtastströme beider Kerne):
  m0, m2, m7, m10, m14   BS mit Prüfmuster der Stufe ("hnap_pl -r bs --ng-muster STUFE"), UE mit der unveränderten
                          Software, 128 Takte je Abtastwert, 40 Unterrahmen, 6 Aufnahmen mit hnap_iqcap am UE
  m2_390                  dasselbe mit 390/391 Takten je Abtastwert (20 Unterrahmen)
  rausch                  Stufe 2 mit Rauschen (15 dB), Ablage +300 Hz, Verzögerung 5, Pegel −6 dB
  f_p100, f_m100          Stufe 7, Sprung der Frequenzablage um +100 Hz am Anfang von Unterrahmen 18 bzw. um −100 Hz
                          gleich hinter dessen Pilotsymbol 3 (15 Symbole bis zum nächsten Piloten; einbau_m1.md §7 Nr. 9)
  w1l0, w0l1              NG_CFG = 0x102 bzw. 0x202 (nur Fenster bzw. nur Tiefpass): Verdrahtung in ng_core
  ul                      beide Seiten mit der MAC, Anmeldung am UE von Hand: ULCTRL, UL-Schlitze, RA
  top14                   zwei ng_top (Kern + Ratenwandler + Async-FIFOs, l_clk 20 MHz) statt zweier ng_core, Stufe 14,
                          RX_OFFSET_SMP = UL_OFFSET_SMP = 35

Prüfpunkte (jeder zählt in checks; Sollwerte nur aus Modellen, nie aus dem RTL):
  K1  Lint ng_top und der Prüfstandshülle, Bau
  K2  je Lauf: Software startet (FEATURES 0x1BF, VERSION 0x0004_0000 – Stand C2; Stände c1a_rtl/c1b_rtl 0xBF, 0x0003_0000 –, NG_CFG zurückgelesen, Tafel der PL = Tafel der
      Software), Lauf endet ohne Zeitgrenze, keine Budget-/FIFO-/AXI-Fehler, CNT_LATE = 0
  K3  Basisstation sendet: Abtaststrom am Kernausgang Wert für Wert = ng/sim/rahmen_fest.py (Prüfmuster der Software,
      Zähler aus der Mitschrift der Software), Sättigungen, Coder-Aufträge, kein err_vec; Takte ant_stb -> tx_stb
  K4  Offline-Dekoder ng/sim/m1_auswertung.py: alle Schlitze des Sendestroms, des Empfangsstroms am UE und der
      iqcap-Aufnahmen gefunden und richtig (Prüfsumme, Prüfmuster, Zähler lückenlos); Aufnahme = Kernstrom
  K5  Endgerät (alter Empfang): synchronisiert, Sync-Info in jedem Rahmen, DLCTRL in jedem Unterrahmen, stabil über
      mindestens 3 Rahmen, keine Fehlauslösung der S0-Suche, Typ 11/12 löst keinen Kanal aus; Sync-Ereignisse,
      Frequenzwort nach jedem Symbol und dekodierte Bytes bitgleich zum Modell ue_modell.py (fpga/model/hnap_fxp mit
      symtab_ng1)
  K6  Basisstation als Empfänger: RA-Burst erkannt (rach_timing = 2·Verzögerung), UL-Symbole Typ 11/12 ohne Lader-,
      Entzerrer-, Backend-Auftrag; Lauf ul: ULCTRL dekodiert, UL-Schlitze des UE offline dekodiert
  K7  Offline-Dekoder mit Rauschen, Ablage, Zeitversatz, Pegel in Stücken von 8192 Abtastwerten (iqcap-Format)
  K8  S0-Suche gegen das Referenzsymbol (einbau_m1.md §7 Nr. 10), Nachführung bei Frequenzsprung (Nr. 9) – Modell
  K9  Mutanten in ng_core / ng_axil_regs: jeder muss in mindestens einem Prüfpunkt auffallen
Schreibt ergebnis.txt, letzte Zeile  NG_TB_RESULT m1 PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: Kompilate und alle Dateien über 1 MB in build/.
"""
import datetime
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
WURZEL = os.path.abspath(os.path.join(NG, ".."))
FN = os.path.join(WURZEL, "fpga_ng")
# C2.4 (Rückweg (a), Messstand C1b): Verzeichnis der ng_*-Module über die Umgebungsvariable NG_RTL (Vorgabe unverändert
# ng/rtl). ENTSCHEIDUNG: mit einem anderen Verzeichnis liegen Kompilate, Läufe und Ergebnisse in build_<Name> statt
# build und die Ergebnisdatei heißt ergebnis_<Name>.txt (<Name> = letzter Pfadteil, z. B. c1b_rtl) - die Ergebnisse des
# lebenden Baums bleiben stehen und lassen sich daneben vergleichen. Lint, Bau (bau.sh bekommt das Verzeichnis als
# zweites Argument und nimmt die Tafeln aus dessen rom/) und Mutanten benutzen dasselbe Verzeichnis.
RTL = os.path.abspath(os.environ.get("NG_RTL") or os.path.join(NG, "rtl"))
RTL_NAME = "" if RTL == os.path.join(NG, "rtl") else "_" + os.path.basename(RTL)
# C2.11: Sollwerte VERSION/FEATURES des Kerns (ng/fpga/c2_naht.md §1 Nr. 4: 0x0004_0000, 0x1BF mit HNAP_DBG). Die
# eingefrorenen Stände vor C2 (NG_RTL = ng/stand/c1a_rtl, c1b_rtl) melden weiter 0x0003_0000 / 0xBF.
VER_SOLL, FEAT_SOLL = (0x00030000, 0xBF) if RTL_NAME in ("_c1a_rtl", "_c1b_rtl") else (0x00040000, 0x1BF)
FRTL = os.path.join(FN, "rtl")
B = os.path.join(HERE, "build" + RTL_NAME)
OBJ = os.path.join(B, "obj")
OBJ_TOP = os.path.join(B, "obj_top")
LAUF = os.path.join(B, "lauf")
LOG = os.path.join(B, "log")
MUT = os.path.join(B, "mut")
ERGEBNIS = os.path.join(HERE, "ergebnis%s.txt" % RTL_NAME)
AUSW = os.path.join(NG, "sim", "m1_auswertung.py")
AUFRUF = ("systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/m1 teil1 (danach teil2, "
          "teil3, teil4; jeder Schritt unter 600 s)")
JOBS = 4
SF_SMP = 4352
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, os.path.join(NG, "sim"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(WURZEL, "fpga", "model"))
from hnap_fxp import crc            # noqa: E402  (nur gelesen: Entwürfelung der Steuerkanal-Bytes für den Vergleich)

# Schwelle Es/N0 bei 1 % Blockfehlern, Festkomma ohne Vorwissen: ng/sim/ergebnis/schlitz_fest.txt Teil A, Spalte F
SCHWELLE = {0: -0.35, 2: 2.85, 7: 11.38, 10: 16.50, 14: 23.53}
STUFEN_M1 = (0, 2, 7, 10, 14)
VERZ = 3.0                                        # Verzögerung des Kanals je Richtung in den Läufen ohne Angabe

LAEUFE = [
    dict(name="m0", scen="muster", stufe=0, max_sf=40, n_cap=6),
    dict(name="m2", scen="muster", stufe=2, max_sf=40, n_cap=6),
    dict(name="m7", scen="muster", stufe=7, max_sf=40, n_cap=6),
    dict(name="m10", scen="muster", stufe=10, max_sf=40, n_cap=6),
    dict(name="m14", scen="muster", stufe=14, max_sf=40, n_cap=6),
    dict(name="m2_390", scen="muster", stufe=2, max_sf=20, cps=390),
    dict(name="rausch", scen="muster", stufe=2, max_sf=40, snr=15.0, cfo_hz=300.0, delay=5.0, gain=0.5, seed=7),
    dict(name="f_p100", scen="muster", stufe=7, max_sf=40, cfo_step_hz=100.0, cfo_step_sf=18),
    dict(name="f_m100", scen="muster", stufe=7, max_sf=40, cfo_step_hz=-100.0, cfo_step_sf=18, cfo_step_sym=4),
    dict(name="w1l0", scen="muster", stufe=7, max_sf=6, ng_cfg=0x102),
    dict(name="w0l1", scen="muster", stufe=10, max_sf=6, ng_cfg=0x202),
    dict(name="ul", scen="ul", stufe=2, max_sf=56),
    # zwei ng_top (Kern + Ratenwandler, Async-FIFOs, l_clk 20 MHz = 160 Takte je Abtastwert), Kanal bei 2,048 MS/s;
    # RX_OFFSET_SMP = UL_OFFSET_SMP = 35 (Laufzeit Ratenwandler 18 + Sendetiefpass 17, einbau_m1.md §5)
    dict(name="top14", scen="muster", stufe=14, max_sf=32, n_cap=3, cps=160, top=1, rx_off=35, ul_off=35),
]


def lauf_cmd(cmd, log, cwd=None, timeout=3600, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    if log:
        with open(log, "wb") as f:
            f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


# ---------------------------------------------------------------------------------------------------- Simulation
def sim_args(L, vtb, lauf_dir):
    a = [vtb, "romdir=" + os.path.join(os.path.dirname(vtb), "rom"), "out=" + os.path.join(lauf_dir, L["name"])]
    for k in ("scen", "stufe", "max_sf", "n_cap", "cps", "snr", "cfo_hz", "delay", "gain", "seed", "cfo_step_hz",
              "cfo_step_sf", "cfo_step_sym", "ng_cfg", "rx_off", "ul_off"):
        if k in L:
            a.append("%s=%s" % (k, L[k]))
    return a


def sim_einer(arg):
    L, vtb, lauf_dir = arg
    if L.get("top"):
        vtb = os.path.join(OBJ_TOP, "Vtb")
    os.makedirs(lauf_dir, exist_ok=True)
    rc, aus, sek = lauf_cmd(sim_args(L, vtb, lauf_dir), os.path.join(lauf_dir, L["name"] + ".stdout"), timeout=2400)
    return L["name"], rc, sek


# ---------------------------------------------------------------------------------------------------- Mitschrift
def lies_log(pfad):
    """Mitschrift -> dict Art -> Liste der Zeilen (Felder ab der Art, Takt vorn)"""
    M = {}
    with open(pfad, errors="replace") as f:
        for z in f:
            t = z.split()
            if len(t) < 2 or not t[0].isdigit():
                continue
            M.setdefault(t[1], []).append([int(t[0])] + t[2:])
    return M


def kv(felder):
    d = {}
    for t in felder:
        if "=" in t:
            k, v = t.split("=", 1)
            d[k] = v
    return d


def summen(M):
    return {int(z[1]): kv(z[2:]) for z in M.get("SUM", [])}


def strom(pfad):
    return np.fromfile(pfad, dtype=[("a", "<i4"), ("i", "<i2"), ("q", "<i2")])


def versatz_korr(d, u):
    """Versatz (Abtastwerte) des Empfangsstroms des UE gegen den Sendestrom der BS aus der Kreuzkorrelation eines
    Stücks mit Signal (beide Zeitbasen zählen dieselben Strobes ab 0)"""
    nz = np.nonzero((d["i"] != 0) | (d["q"] != 0))[0]
    if len(nz) == 0 or len(u) < nz[0] + 9000:
        return None
    a = int(nz[0]) + 2000
    x = d["i"][a:a + 4096].astype(np.float64) + 1j * d["q"][a:a + 4096].astype(np.float64)
    best, lag = -1.0, None
    for l in range(0, 80):
        y = u["i"][a + l:a + l + 4096].astype(np.float64) + 1j * u["q"][a + l:a + l + 4096].astype(np.float64)
        c = abs(np.vdot(x, y))
        if c > best:
            best, lag = c, l
    return lag


def symbolgruppen(M, inst):
    """Empfangs-Ablauf der Instanz: je Tafelantwort ST (sf, sym, Eintrag) die bis zur nächsten folgenden Aufträge.
    -> Liste dict(sf, sym, typ, pilot, ld, eq, eq_pilot, bj [Typen])"""
    ev = []
    for art in ("ST", "LD", "EQ", "BJ"):
        for z in M.get(art, []):
            if int(z[1]) == inst:
                ev.append((z[0], art, z[2:]))
    ev.sort(key=lambda e: e[0])
    G = []
    for t, art, f in ev:
        if art == "ST":
            ent = int(f[2], 16)
            G.append(dict(sf=int(f[0]), sym=int(f[1]), typ=(ent >> 8) & 15, pilot=(ent >> 5) & 1, ld=0, eq=0,
                          eq_pilot=0, bj=[], t=t))
        elif G:
            if art == "LD":
                G[-1]["ld"] += 1
            elif art == "EQ":
                G[-1]["eq"] += 1
                G[-1]["eq_pilot"] += int(f[0])
            else:
                G[-1]["bj"].append(int(f[0]))
    return G


# ---------------------------------------------------------------------------------------------------- Auswertung je Lauf
def szenario_bs(L, M):
    """Szenario für rahmen_fest aus der Mitschrift der Software: je Scheduler-Lauf Ziel-Unterrahmen und Zählerstand"""
    import rahmen_fest as rf
    stufe = L["stufe"]
    ng_cfg = L.get("ng_cfg", 0x302)
    teil = {}
    anf = M.get("BSSCHED", [])
    end = M.get("BSSCHEDEND", [])
    for a, e in zip(anf, end):
        K, z0, c0 = int(a[1]), int(a[3]), int(a[5])
        z1, c1 = int(e[3]), int(e[4])
        n = z1 - z0
        teil[K] = dict(commit=(c1 == c0 + 1), assign=[0] * 10, desc={s: (1, stufe, 0) for s in range(n)},
                       nutz={s: rf.muster(stufe, z0 + s) for s in range(n)}, z0=z0)
    return dict(rolle="bs", win_en=(ng_cfg >> 8) & 1, lp_en=(ng_cfg >> 9) & 1, latch_lead=2, cps=L.get("cps", 128),
                k_start=1, syncinfo=0x8080, teil=teil)


def dekodiere(pfad, stufe, mit_muster=True):
    import m1_auswertung as ma
    zeilen, summe = ma.werte(ma.lade(pfad), stufe, mit_muster, aus=lambda s: None)
    return zeilen, summe


def werte_lauf(L):
    """alle Prüfpunkte eines Laufs -> (Name, [(K, Text, ok, Wert)], Kennzahlen dict)"""
    P = []
    Z = dict(name=L["name"])

    def merke(k, text, ok, wert=""):
        P.append((k, "%s: %s" % (L["name"], text), bool(ok), str(wert)))

    try:
        _werte_lauf(L, merke, Z)
    except Exception as e:                                   # ein Auswertefehler ist ein nicht bestandener Prüfpunkt
        import traceback
        merke("K2", "Auswertung ohne Ausnahme", False, "%s: %s | %s" % (type(e).__name__, e,
                                                                         traceback.format_exc().splitlines()[-3].strip()))
    return L["name"], P, Z


def _werte_lauf(L, merke, Z):
    import rahmen_fest as rf
    import ue_modell as um
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = lies_log(pre + ".log")
    S = summen(M)
    stufe = L["stufe"]
    muster_lauf = L["scen"] == "muster"
    delay = L.get("delay", VERZ)
    # ------------------------------------------------------------------ K2 Software und Lauf
    ende = M.get("END", [[0, "", "", "stop=?"]])[0]
    stop = kv(ende[1:]).get("stop", "?")
    try:
        ausgabe = open(pre + ".stdout", errors="replace").read().strip()
    except OSError:
        ausgabe = "?"
    # die Ausgabe der Simulation muss leer sein: keine Meldung von $readmemh (ROM-Datei fehlt), keine der MAC
    merke("K2", "Lauf beendet (stop = ende, beide Instanzen mit Abschluss), Simulation ohne Meldung (alle ROM-Dateien "
          "gefunden)", stop == "ende" and len(S) == 2 and (ausgabe == "" or not muster_lauf),
          "stop=%s, Takte=%s, %d Zeilen Ausgabe" % (stop, kv(ende[1:]).get("cycles", "?"), len(ausgabe.splitlines())))
    Z["takte"] = int(kv(ende[1:]).get("cycles", "0"))
    sw = {int(z[1]): int(z[3]) for z in M.get("SWSTART", [])}
    st0 = {int(z[1]): kv(z[2:]).get("diff") for z in M.get("SYMTAB0", [])}
    st1 = {int(z[1]): kv(z[2:]).get("diff") for z in M.get("SYMTAB", [])}
    rd = {}
    for z in M.get("R", []):
        rd.setdefault((int(z[1]), int(z[2], 16)), []).append(int(z[3], 16))
    ng_cfg = L.get("ng_cfg", 0x302)
    ok = all(sw.get(k) == 0 for k in (0, 1)) and all(rd.get((k, 0x008), [0])[0] == FEAT_SOLL for k in (0, 1)) and \
        all(rd.get((k, 0x004), [0])[0] == VER_SOLL for k in (0, 1)) and \
        all(rd.get((k, 0x150), [0])[0] == ng_cfg for k in (0, 1))
    # C1: Sollwerte des Kerns ab C1 (ng_core.v: VERSION 0x0003_0000, FEATURES Bit 7 Steuerworte); vorher 0x3F / 0x00020000
    # C2.11: Sollwerte ab C2 (ng_core.v: VERSION 0x0004_0000, FEATURES Bit 8 ton_harq) aus VER_SOLL/FEAT_SOLL
    merke("K2", "Software beider Seiten startet: FEATURES 0x%X (Bit 5 NG, Bit 6 TRACE = 0, Bit 7 Steuerworte, ab C2 Bit 8 Töne/HARQ), "
          "VERSION 0x%08X, NG_CFG zurückgelesen" % (FEAT_SOLL, VER_SOLL), ok, "rc=%s FEATURES=%s VERSION=%s NG_CFG=%s" % (
              sw, ["%x" % rd.get((k, 0x008), [0])[0] for k in (0, 1)], ["%08x" % rd.get((k, 0x004), [0])[0] for k in (0, 1)],
              ["%03x" % rd.get((k, 0x150), [0])[0] for k in (0, 1)]))
    merke("K2", "Symboltafel der PL nach Reset = Tafel der Software (symtab_ng1), am Ende unverändert",
          all(st0.get(k) == "0" and st1.get(k) == "0" for k in (0, 1)), "vorher %s, nachher %s" % (st0, st1))
    reg = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    pl = {int(z[1]): kv(z[3:]) for z in M.get("PLSTAT", [])}
    fehler = {k: {b: int(S[k].get("err%d" % b, -1)) for b in (2, 3, 5, 6, 7)} for k in S}
    ok = all(v == 0 for k in fehler for v in fehler[k].values()) and all(int(S[k]["rxq_ovf"]) == 0 and
                                                                         int(S[k]["slverr"]) == 0 and
                                                                         int(S[k]["tb_lost"]) == 0 for k in S)
    merke("K2", "kein Budget-, FIFO-, Ring-, AXI-Fehler, Zeitbasis nie verloren (beide Kerne)", ok,
          "err_in[7:2] ohne tx_sat %s, rxq_ovf %s, slverr %s" % (fehler, [S[k]["rxq_ovf"] for k in S],
                                                                 [S[k]["slverr"] for k in S]))
    cl = [reg.get((k, 0x128), -1) for k in (0, 1)]
    cd = [reg.get((k, 0x12C), -1) for k in (0, 1)]
    spaet = [pl.get(k, {}).get("skip", "?") for k in (0, 1)]
    if muster_lauf:
        merke("K2", "CNT_LATE = CNT_COMMIT_DROP = 0, kein ausgelassener Scheduler-Lauf", cl == [0, 0] and cd == [0, 0] and
              spaet[0] == "0", "CNT_LATE %s, CNT_COMMIT_DROP %s, BS skip %s, UE skip %s" % (cl, cd, spaet[0], spaet[1]))
    else:
        merke("K2", "BS: CNT_LATE = CNT_COMMIT_DROP = 0, kein ausgelassener Scheduler-Lauf", cl[0] == 0 and cd[0] == 0 and
              spaet[0] == "0", "CNT_LATE %s, CNT_COMMIT_DROP %s, skip BS/UE %s" % (cl, cd, spaet))
    lat = [(int(S[k]["ant_tx_min"]), int(S[k]["ant_tx_max"])) for k in (0, 1)]
    merke("K3", "Kern antwortet 10 Takte nach ant_stb (Vertrag von ng_top: < 16)", lat[0] == (10, 10) and
          (lat[1] == (10, 10) or int(S[1]["txsmp"]) == 0), "BS %s, UE %s (min, max)" % (lat[0], lat[1]))
    Z["lat"] = lat[0]
    # ------------------------------------------------------------------ K3 Sendestrom der BS
    d = strom(pre + ".bs_tx.bin")
    Z["werte"] = len(d)
    luecken = bool(len(d)) and bool(np.all(np.diff(d["a"]) == 1)) and int(d["a"][0]) == 0
    zeilen_bs = []
    if muster_lauf:
        sz = szenario_bs(L, M)
        k_bis = int(d["a"][-1]) // SF_SMP + 1
        r = rf.rahmen(sz, 0, k_bis)
        n = len(d)
        ne = (r["aus_i"][:n] != d["i"]) | (r["aus_q"][:n] != d["q"])
        merke("K3", "Sendepositionen lückenlos ab 0, Abtaststrom I/Q am Kernausgang = rahmen_fest", luecken and
              not ne.any() and n > 4 * SF_SMP, "%d Werte, %d abweichend%s" % (n, int(ne.sum()), (
                  ", erste bei %d" % int(np.nonzero(ne)[0][0])) if ne.any() else ""))
        sat_soll = int(r["aus_sat"][:n].sum())
        sat_ist = int(S[0]["tx_sat"])
        merke("K3", "Sättigungen (tx_sat von ng_tx_top, CNT_TX_SAT) = Modell", sat_ist == sat_soll and
              reg.get((0, 0x138), -1) == sat_soll, "ist %d, CNT_TX_SAT %d, soll %d" % (sat_ist, reg.get((0, 0x138), -1), sat_soll))
        Z["sat"] = sat_soll
        cj = [(int(z[2]), int(z[3])) for z in M.get("CJ", []) if int(z[1]) == 0]
        soll = [(j[0], j[1] if j[0] in (0, 3) else 0) for (_, _, j) in r["auftraege"]]
        cj2 = [(k, s if k in (0, 3) else 0) for k, s in cj]
        m = min(len(cj2), len(soll))
        # das Modell rechnet den angeschnittenen letzten Unterrahmen zu Ende (bis zu 5 Aufträge mehr)
        merke("K3", "Coder-Aufträge der BS (Art, Stufe) in Reihenfolge = Modell", m > 0 and cj2[:m] == soll[:m] and
              0 <= len(soll) - len(cj2) <= 6, "%d ist, %d soll (letzter Unterrahmen angeschnitten)" % (len(cj2), len(soll)))
        Z["auftraege"] = len(cj2)
        merke("K3", "kein err_vec (ng_tx_ctl, ng_mapper, ng_txlp), Modell sagt keinen voraus", int(S[0]["errvec"]) == 0 and
              sum(r["fehler"].values()) == 0, "Pulse %s, Modell %s" % (S[0]["errvec"], {b: v for b, v in r["fehler"].items() if v}))
        nsched = len(M.get("BSSCHED", []))
        ncommit = sum(1 for t in sz["teil"].values() if t["commit"])
        merke("K3", "jeder Scheduler-Lauf der Software endet mit COMMIT", nsched == ncommit and nsched >= L["max_sf"] - 1,
              "%d Läufe, %d COMMIT, %s Muster-Schlitze" % (nsched, ncommit, pl.get(0, {}).get("muster", "?")))
        Z["sched"] = nsched
        # ------------------------------------------------------------------ K4 Offline-Dekoder auf dem Sendestrom
        lage_soll = {}
        qref = {0: 4, 1: 19, 2: 34, 3: 49}
        versatz = 17 if sz["lp_en"] else 0
        for sl in r["schlitze"]:
            p = rf._pos(sl["k"], qref[sl["slot"]]) + versatz
            if p + 950 <= n:
                lage_soll[p] = sz["teil"][sl["k"]]["z0"] + sl["slot"]
        zeilen_bs, su = dekodiere(pre + ".bs_tx.bin", stufe)
        gef = {z["lage"]: z["z"] for z in zeilen_bs if z["crc"] and z["muster"]}
        merke("K4", "m1_auswertung auf dem Sendestrom: alle Schlitze an der Soll-Lage, Prüfsumme, Muster, Zähler",
              gef == lage_soll and su["schlitze"] == len(lage_soll) and len(lage_soll) > 0,
              "%d gefunden, %d richtig, %d soll; verworfen %d, abgeschnitten %d" % (su["schlitze"], len(gef), len(lage_soll),
                                                                                su["verworfen"], su["abgeschnitten"]))
        Z["schlitze_tx"] = len(lage_soll)
        Z["snr_tx"] = float(np.mean([z["snr"] for z in zeilen_bs])) if zeilen_bs else float("nan")
        Z["its_tx"] = float(np.mean([z["its"] for z in zeilen_bs])) if zeilen_bs else float("nan")
        if L["max_sf"] < 12:
            return                                              # Kurzlauf: nur der Sender (das UE findet noch keinen Sync-Block)
    else:
        merke("K3", "Sendepositionen der BS lückenlos ab 0", luecken, "%d Werte" % len(d))
    # ------------------------------------------------------------------ Empfangsstrom des UE
    u = np.fromfile(pre + ".ue_rx.bin", dtype=[("t", "<u4"), ("i", "<i2"), ("q", "<i2")])
    stetig = bool(len(u)) and int(u["t"][0]) == 0 and bool(np.all(np.diff(u["t"].astype(np.int64)) == 1))
    # Versatz Empfangsindex des UE gegen Sendeposition der BS: beide Zeitbasen starten mit demselben Strobe
    D = None
    Dk = versatz_korr(d, u)
    if muster_lauf:
        zeilen_ue, su2 = dekodiere(pre + ".ue_rx.bin", stufe)
        gef_ue = {z["z"]: z["lage"] for z in zeilen_ue if z["crc"] and z["muster"]}
        if gef_ue and lage_soll:
            inv = {zz: p for p, zz in lage_soll.items()}
            dd = sorted(set(gef_ue[zz] - inv[zz] for zz in gef_ue if zz in inv))
            D = dd[len(dd) // 2] if dd else None
        soll_ue = set(zz for p, zz in lage_soll.items() if D is not None and p + D + 950 <= len(u))
        rauschen = L.get("snr", 300.0) < 300.0
        merke("K4", "m1_auswertung auf dem Empfangsstrom des UE (hinter dem Kanal): alle Schlitze richtig",
              stetig and set(gef_ue) == soll_ue and su2["schlitze"] == len(soll_ue) and len(soll_ue) > 0 and
              (L.get("top") or (D == Dk and D == int(round(delay)))),
              "%d gefunden, %d richtig, %d soll; Versatz %s Abtastwerte; Störabstand Mittel %.1f dB, Ablage Mittel %+.0f Hz, "
              "Durchläufe Mittel %.1f" % (su2["schlitze"], len(gef_ue), len(soll_ue), D,
                                         np.mean([z["snr"] for z in zeilen_ue]) if zeilen_ue else float("nan"),
                                         np.mean([z["ablage"] for z in zeilen_ue]) if zeilen_ue else float("nan"),
                                         np.mean([z["its"] for z in zeilen_ue]) if zeilen_ue else float("nan")))
        Z["versatz"] = D
        Z["snr_rx"] = float(np.mean([z["snr"] for z in zeilen_ue])) if zeilen_ue else float("nan")
        Z["ablage_rx"] = float(np.mean([z["ablage"] for z in zeilen_ue])) if zeilen_ue else float("nan")
        # iqcap-Aufnahmen: Inhalt = Kernstrom, alle ganz enthaltenen Schlitze richtig
        if L.get("n_cap", 0):
            import m1_auswertung as ma
            caps = M.get("CAP", [])
            auf = ma.lade(pre + ".iqcap.txt") if os.path.exists(pre + ".iqcap.txt") else []
            gleich, soll_cap, n_soll = 0, [], 0
            lage_ue = {p + D: zz for p, zz in lage_soll.items()} if D is not None else {}
            for c, (name, ci, cq) in zip(caps, auf):
                t0 = int(kv(c[2:])["t0"])
                # voller Index: letzter Stand t <= jetzt mit t = t0 (mod 65536); "jetzt" = Empfangsindex beim Eintrag
                jetzt = int(round(c[0] / float(Z["takte"]) * len(u)))
                t = t0 + ((jetzt - t0) // 65536) * 65536
                if 0 <= t and t + len(ci) <= len(u) and np.array_equal(ci, u["i"][t:t + len(ci)]) and \
                        np.array_equal(cq, u["q"][t:t + len(cq)]):
                    gleich += 1
                soll_cap.append(sorted(zz for p, zz in lage_ue.items() if p - t + 2 >= 0 and p - t + 950 <= len(ci)))
                n_soll += len(soll_cap[-1])
            zc, sc = ma.werte(auf, stufe, True, aus=lambda s: None)
            ist_cap = [sorted(z["z"] for z in zc if z["aufnahme"] == a and z["crc"] and z["muster"]) for a in range(len(auf))]
            merke("K4", "Aufnahmen mit hnap_iqcap (RXRING, Textformat von iqcap): Inhalt = Empfangsstrom am Kern",
                  len(auf) == L["n_cap"] and gleich == len(auf) and all(len(a[1]) == 8192 for a in auf),
                  "%d Aufnahmen, %d bitgleich zum Kernstrom" % (len(auf), gleich))
            merke("K4", "m1_auswertung auf den Aufnahmen: jeder ganz enthaltene Schlitz richtig, kein falscher",
                  ist_cap == soll_cap and sc["schlitze"] == n_soll and n_soll > 0,
                  "%d Schlitze in %d Aufnahmen gefunden, %d soll, abgeschnitten %d" % (sc["schlitze"], len(auf), n_soll,
                                                                                   sc["abgeschnitten"]))
            Z["cap_schlitze"] = n_soll
    # ------------------------------------------------------------------ K5 Endgerät: alter Empfang
    sy = [(int(z[2]), int(z[3]), int(z[4]), int(z[5]), int(z[6])) for z in M.get("SY", []) if int(z[1]) == 1]
    gain = [z for z in M.get("SYNCGAIN", []) if int(z[1]) == 1]
    loss = [z for z in M.get("SYNCLOSS", []) if int(z[1]) == 1]
    acq = [e for e in sy if e[0] == 4 and e[3]]
    det = [e for e in sy if e[0] == 1]
    pk = [z for z in M.get("PKT", []) if int(z[1]) == 1]
    dlc = [z for z in M.get("DLCSTB", []) if int(z[1]) == 1]
    n_ue = len(u)
    if D is None:
        D = Dk if Dk is not None else int(round(delay))
    D = D + 17                 # ab hier: Empfangsindex des UE gegen die Sendezeitbasis der BS (Kanal + G33: 16 + 1)
    # Rahmen mit vollständig empfangenem Sync-Block (S0A … SYNCINFO von Unterrahmen K = 8j) und Unterrahmen mit DLCTRL
    k_sync = [K for K in range(8, L["max_sf"], 8) if (K * 64 + 63) * 68 + D + 400 <= n_ue]
    erste = acq[0][1] if acq else None
    K_erst = (erste - D) // SF_SMP if erste is not None else None
    merke("K5", "UE synchronisiert am ersten Sync-Block der BS (Unterrahmen 8), einmal je Rahmen neu", bool(gain) and
          K_erst == 8 and len(acq) == len(k_sync), "erste Akquisition bei Empfangsindex %s (BS-Unterrahmen %s), %d "
          "Akquisitionen, %d Sync-Blöcke" % (erste, K_erst, len(acq), len(k_sync)))
    si = [z for z in pk if int(z[3]) == 2]
    si_ok = [z for z in si if int(z[5]) == 1 and z[-1][:4] == "8080"]
    merke("K5", "Sync-Info in jedem Rahmen dekodiert (Prüfsumme, Inhalt 0x80 0x80)", len(si_ok) == len(k_sync) and
          len(si) == len(k_sync) and len(k_sync) >= (3 if L["max_sf"] >= 40 else 1), "%d von %d" % (len(si_ok), len(k_sync)))
    k_dl = [K for K in range(9, L["max_sf"]) if (K * 64 + 3) * 68 + D + 400 <= n_ue]
    folge = [int(z[4]) for z in dlc]
    crc_dl = [(int(z[2], 16) >> 16) & 1 for z in dlc]
    merke("K5", "DLCTRL in jedem Unterrahmen nach der Synchronisation dekodiert (Folge lückenlos, Prüfsumme)",
          folge == [K % 8 for K in k_dl] and all(crc_dl) and len(k_dl) > 0, "%d von %d, Prüfsumme falsch %d" % (
              len(dlc), len(k_dl), crc_dl.count(0)))
    Z["dlctrl"] = (len(dlc), len(k_dl))
    Z["syncinfo"] = (len(si_ok), len(k_sync))
    Z["rahmen_stabil"] = (k_dl[-1] - 8) / 8.0 if k_dl else 0.0
    merke("K5", "stabil: kein Sync-Verlust, kein abgebrochener S1-Versuch (16 Fehlversuche), Zeitbasis ohne großen Sprung "
          "nach der ersten Epoche", not loss and int(S[1]["sy_reset"]) == 0 and int(S[1]["sync_loss"]) == 0 and
          int(S[1]["epoch"]) == len(acq), "Sync-Verlust %d, S1-Reset %s, Epochenbefehle %s, über %.1f Rahmen" % (
              len(loss), S[1]["sy_reset"], S[1]["epoch"], Z["rahmen_stabil"]))
    # Fehlauslösung: jede Detektion muss im Sync-Block liegen (S0A/S0B, Unterrahmen 8j Symbol 59/60) und zur Akquisition führen
    falsch = [e[1] for e in det if not (((e[1] - D) // SF_SMP) % 8 == 0 and 59 <= ((e[1] - D) % SF_SMP) // 68 <= 61)]
    merke("K5", "S0-Suche: jede Detektion liegt auf S0A/S0B, keine auf einem NG-Symbol", not falsch and
          len(det) == len(acq), "%d Detektionen, %d Akquisitionen, %s SEEK-Auswertungen ohne Detektion, falsch %s" % (
              len(det), len(acq), S[1]["sy_seek"], falsch[:4]))
    Z["seek"] = int(S[1]["sy_seek"])
    G = symbolgruppen(M, 1)
    ng = [g for g in G if g["typ"] in (11, 12)]
    ng_ok = all(g["ld"] == 1 and g["eq"] == 1 and g["eq_pilot"] == 0 and not g["bj"] for g in ng[:-1])
    bj_alle = [t for g in G for t in g["bj"]]
    pk_alt = [z for z in pk if int(z[2]) == 0]                 # M2: Pakete 0xA5 (0xA6 kommen aus dem NG-Zweig)
    merke("K5", "UE: Symbole Typ 11/12 laufen im alten Pfad wie LEER durch Lader und Entzerrer (pilot = 0), kein "
          "Backend-Auftrag", ng_ok and len(ng) > 100 and set(bj_alle) <= {2, 3} and len(bj_alle) == len(pk_alt),
          "%d Symbole Typ 11/12, Backend-Aufträge %d (Typen %s) = Pakete 0xA5 %d" % (
              len(ng), len(bj_alle), sorted(set(bj_alle)), len(pk_alt)))
    Z["ng_sym_ue"] = len(ng)
    letzte = dlc[-1][0] if dlc else 0
    merke("K5", "UE hängt nicht: letzter DLCTRL im letzten Unterrahmen, Symbole bis zum Ende verarbeitet",
          Z["takte"] - letzte < 1.2 * SF_SMP * (L.get("cps", 128) + 1) and len(G) > 0 and
          Z["takte"] - G[-1]["t"] < 3 * 68 * (L.get("cps", 128) + 1), "letzter DLCTRL %d Takte vor dem Ende, letztes "
          "Symbol %d Takte" % (Z["takte"] - letzte, Z["takte"] - (G[-1]["t"] if G else 0)))
    # bitgleich zum Modell
    mo = um.lauf(u["i"], u["q"])
    eqd = [int(z[2]) for z in M.get("EQD", []) if int(z[1]) == 1]
    msym = [s[3] for s in mo["sym"]]
    m = min(len(eqd), len(msym))
    kan_ist = [("syncinfo" if int(z[3]) == 2 else "dlctrl", int(z[5]), z[-1]) for z in pk if int(z[3]) in (2, 3)]
    kan_soll = [(a, int(c), "".join("%02x" % b for b in crc.descramble(by))) for a, _, c, by, _ in mo["kan"]]
    mk = min(len(kan_ist), len(kan_soll))
    merke("K5", "UE bitgleich zum Modell (fpga/model/hnap_fxp mit symtab_ng1): Sync-Ereignisse, Frequenzwort nach jedem "
          "Symbol, dekodierte Bytes", [e[:4] for e in sy] == [e[:4] for e in mo["sync"]][:len(sy)] and
          abs(len(sy) - len(mo["sync"])) <= 2 and m > 500 and eqd[:m] == msym[:m] and abs(len(eqd) - len(msym)) <= 2 and
          mk > 0 and kan_ist[:mk] == kan_soll[:mk] and abs(len(kan_ist) - len(kan_soll)) <= 1 and
          int(S[1]["sy_seek"]) == mo["n_seek"],
          "Sync-Ereignisse %d/%d, Symbole %d/%d, Kanäle %d/%d, SEEK %s/%d" % (len(sy), len(mo["sync"]), len(eqd), len(msym),
                                                                           len(kan_ist), len(kan_soll), S[1]["sy_seek"],
                                                                           mo["n_seek"]))
    Z["sym_ue"] = len(eqd)
    # Frequenzwort: größte Abweichung vom Sollwert der Strecke nach dem Einschwingen (Hz)
    if eqd:
        f_soll = L.get("cfo_hz", 0.0)
        hz = np.array(eqd, dtype=np.float64) * 256000.0 / 4294967296.0
        Z["dtheta_hz"] = (float(hz[len(hz) // 4:].min()), float(hz[len(hz) // 4:].max()), f_soll)
    if "cfo_step_hz" in L:
        st = M.get("CFOSTEP", [[0]])[0][0]
        # Symbole nach dem Sprung: Zeit bis das Frequenzwort auf 10 Hz am neuen Wert liegt
        tq = [(z[0], int(z[2]) * 256000.0 / 4294967296.0) for z in M.get("EQD", []) if int(z[1]) == 1]
        nach = [(t, f) for t, f in tq if t >= st]
        ziel = L.get("cfo_hz", 0.0) + L["cfo_step_hz"]
        ein = next((i for i, (t, f) in enumerate(nach) if all(abs(g - ziel) < 10.0 for _, g in nach[i:i + 64])), None)
        dl_nach = [z for z in dlc if z[0] >= st]
        merke("K5", "Sprung der Frequenzablage um %+.0f Hz: DLCTRL weiter in jedem Unterrahmen, Regler folgt" %
              L["cfo_step_hz"], ein is not None and all((int(z[2], 16) >> 16) & 1 for z in dl_nach) and len(dl_nach) >= 20,
              "auf ±10 Hz nach %s Symbolen, größter Fehler nach dem Sprung %.0f Hz, DLCTRL danach %d ohne Fehler" % (
                  ein, max(abs(f - ziel) for _, f in nach) if nach else -1, len(dl_nach)))
        Z["sprung"] = (L["cfo_step_hz"], ein)
    # ------------------------------------------------------------------ K6 Basisstation als Empfänger
    Gb = symbolgruppen(M, 0)
    ngb = [g for g in Gb if g["typ"] in (11, 12)]
    merke("K6", "BS: UL-Symbole Typ 11/12 ohne Lader-, Entzerrer- und Backend-Auftrag", len(ngb) > 100 and
          all(g["ld"] == 0 and g["eq"] == 0 and not g["bj"] for g in ngb), "%d Symbole Typ 11/12, Aufträge darin %d" % (
              len(ngb), sum(g["ld"] + g["eq"] + len(g["bj"]) for g in ngb)))
    Z["ng_sym_bs"] = len(ngb)
    ra_ue = [z for z in M.get("RADONE", []) if int(z[1]) == 1]
    ra_bs = [z for z in M.get("RACHEV", []) if int(z[1]) == 0]
    pk0 = [z for z in M.get("PKT", []) if int(z[1]) == 0]
    asc = [z for z in pk0 if int(z[3]) == 6]
    # der letzte Burst kann hinter dem Laufende liegen
    zeiten = sorted(set(int(z[2]) for z in ra_bs))
    Z["rach_timing"] = zeiten
    merke("K6", "RA: jeder Burst des UE wird an der BS erkannt und dekodiert, rach_timing = 2·Verzögerung" + (
        " (mit RX_OFFSET_SMP = UL_OFFSET_SMP = 35 über die Ratenwandler)" if L.get("top") else ""),
          len(ra_ue) >= 1 and len(ra_ue) - 1 <= len(ra_bs) <= len(ra_ue) and len(asc) == len(ra_bs) and
          all(int(z[5]) == 1 for z in asc) and zeiten == [int(round(2 * delay))],
          "%d Bursts gesendet, %d erkannt, %d Pakete mit Prüfsumme, rach_timing %s (soll %d)" % (
              len(ra_ue), len(ra_bs), sum(int(z[5]) for z in asc), zeiten, int(round(2 * delay))))
    Z["ra"] = (len(ra_ue), len(ra_bs))
    if muster_lauf:
        merke("K6", "BS im Prüfmusterbetrieb: Kontext des Nutzers aus dem RA gebunden, keine anderen Pakete",
              pl.get(0, {}).get("bind") == "1" and all(int(z[3]) == 6 for z in pk0) and
              set(len(g["bj"]) for g in Gb) <= {0, 1}, "bind=%s rebind=%s, Pakete an der BS %d" % (
                  pl.get(0, {}).get("bind"), pl.get(0, {}).get("rebind"), len(pk0)))
        return
    # ------------------------------------------------------------------ Lauf ul
    hand = M.get("HANDASSOC", [])
    cj1 = [(z[0], int(z[2]), int(z[3]), int(z[5]), int(z[6])) for z in M.get("CJ", []) if int(z[1]) == 1]
    ulc_tx = [c for c in cj1 if c[1] == 4]
    uls_tx = [c for c in cj1 if c[1] == 3]
    ulc_rx = [z for z in pk0 if int(z[3]) == 5]
    # die MAC der BS teilt einem Nutzer je Rahmen einen ULCTRL-Slot zu (H/mac/mac_bs.c): einer je Rahmen ist alles
    n_rahmen = (L["max_sf"] - int(hand[0][1])) // 8 if hand else 0
    merke("K6", "Lauf ul: Anmeldung gesetzt, UE sendet ULCTRL (einen je Rahmen) und UL-Schlitze (NG, Stufe 2)",
          len(hand) == 1 and n_rahmen >= 4 and n_rahmen - 1 <= len(ulc_tx) <= n_rahmen + 1 and len(uls_tx) >= 10 and
          all(c[2] == 2 for c in uls_tx), "ULCTRL gesendet %d in %d Rahmen seit der Anmeldung, UL-Schlitze gesendet %d, "
          "Stufen %s" % (len(ulc_tx), n_rahmen, len(uls_tx), sorted(set(c[2] for c in uls_tx))))
    merke("K6", "Lauf ul: BS dekodiert jeden ULCTRL des UE (Prüfsumme richtig)", len(ulc_tx) - 1 <= len(ulc_rx) <= len(ulc_tx)
          and all(int(z[5]) == 1 for z in ulc_rx) and len(ulc_rx) >= 4, "%d gesendet, %d empfangen, Prüfsumme falsch %d" % (
              len(ulc_tx), len(ulc_rx), sum(1 for z in ulc_rx if int(z[5]) != 1)))
    # ULCTRL in einem Unterrahmen, in dem das UE vorher einen eigenen NG-Schlitz gesendet hat (Slot 0/1 vor Symbol 30)
    nach_ng = 0
    for c in ulc_tx:
        if any(x[1] == 3 and 0 < c[0] - x[0] < 34 * 68 * (L.get("cps", 128) + 1) for x in cj1):
            nach_ng += 1
    Z["ulctrl_nach_ng"] = nach_ng
    # neue Felder im Betrieb: USERTAB[2] = valid | Stufe 2 << 1 | ctx_valid << 5, UE_ID = userid 2 | associated | Stufe 2 << 8
    ut2 = [int(z[3], 16) for z in M.get("USERTAB", []) if int(z[1]) == 0 and int(z[2]) == 2]
    merke("K6", "Lauf ul: die Software trägt die Stufe in die neuen Felder ein (USERTAB[2] = 0x25, UE_ID = 0x212)",
          ut2 == [0x25] and reg.get((1, 0x080)) == 0x212, "USERTAB[2] = %s, UE_ID = %s" % (
              ["%02x" % v for v in ut2], "%03x" % reg.get((1, 0x080), 0xFFF)))
    # M2: die BS empfängt die UL-Schlitze (0xA6 Typ 4, Nutzer 2, Stufe 2); der alte Pfad liefert weiter nur Typ 5/6
    pk0_alt = [z for z in pk0 if int(z[2]) == 0]
    pk0_ng = [z for z in pk0 if int(z[2]) == 1]
    andere = [z for z in pk0_alt if int(z[3]) not in (5, 6)] + [
        z for z in pk0_ng if int(z[3]) != 4 or int(z[4]) != 2 or (int(z[10], 16) >> 12) & 15 != 2 or int(z[6]) != 65]
    bjb = [t for g in Gb for t in g["bj"]]
    merke("K6", "Lauf ul: an der BS aus dem alten Pfad nur ULCTRL- und RA-Pakete (Backend-Aufträge nur Typ 5/6), aus dem "
          "NG-Zweig nur 0xA6 Typ 4 des Nutzers 2 in Stufe 2 (65 Byte)", not andere and set(bjb) <= {5, 6} and
          len(bjb) == len(pk0_alt) and len(pk0_ng) > 0, "Pakete 0xA5 %d, 0xA6 %d, andere %d, Backend-Typen %s" % (
              len(pk0_alt), len(pk0_ng), len(andere), sorted(set(bjb))))
    ng_gut = [z for z in pk0_ng if int(z[5]) == 1]
    tau = sorted(set(int(z[13], 16) >> 16 for z in pk0_ng))
    merke("K6", "Lauf ul (M2): die BS empfängt jeden UL-Schlitz des UE (Zahl der Pakete 0xA6 = gesendete Schlitze, "
          "höchstens der letzte fehlt), Prüfsumme richtig, Zeitlage tau = 0", len(uls_tx) - 1 <= len(pk0_ng) <= len(uls_tx)
          and len(ng_gut) == len(pk0_ng) and tau == [0], "%d gesendet, %d empfangen, %d mit richtiger Prüfsumme, tau %s" % (
              len(uls_tx), len(pk0_ng), len(ng_gut), tau))
    pk1_ng = [z for z in pk if int(z[2]) == 1]
    dls_tx = [z for z in M.get("CJ", []) if int(z[1]) == 0 and int(z[2]) == 0]
    merke("K6", "Lauf ul (M2): das UE empfängt die DL-Schlitze der MAC (0xA6 Typ 0 des Nutzers 2 und Typ 1 Broadcast, "
          "Stufe 2), Prüfsumme richtig", len(pk1_ng) >= 10 and all(int(z[5]) == 1 and int(z[3]) in (0, 1) and
                                                                 (int(z[10], 16) >> 12) & 15 == 2 for z in pk1_ng) and
          len(dls_tx) - 1 <= len(pk1_ng) <= len(dls_tx), "%d DL-Schlitze kodiert, %d Pakete 0xA6 am UE (Typen %s)" % (
              len(dls_tx), len(pk1_ng), sorted(set(int(z[3]) for z in pk1_ng))))
    Z["ng_pakete"] = (len(pk1_ng), len(pk0_ng))
    # ULCTRL direkt nach einem eigenen NG-Schlitz (Slot 1 endet bei Symbol 28, ULCTRL bei 30/32)
    je_sf = {}
    for c in cj1:
        je_sf.setdefault((c[3],), []).append(c[1])
    fin = {z[0]: z[1:] for z in M.get("FINAL", [])}
    bsu = kv(M.get("FINAL", [[0, "", ""]])[0][1:]) if M.get("FINAL") else {}
    merke("K6", "Lauf ul: MAC der BS zählt die ULCTRL-Kanäle und (M2) die UL-Datenkanäle des Nutzers, kein Fehlempfang",
          int(bsu.get("succ", 0)) == len(ulc_rx) + len(ng_gut) and int(bsu.get("fail", 1)) == 0,
          "chan_rx_succ %s (ULCTRL %d + UL-Daten %d), chan_rx_fail %s" % (bsu.get("succ"), len(ulc_rx), len(ng_gut),
                                                                         bsu.get("fail")))
    Z["ulctrl"] = (len(ulc_tx), len(ulc_rx))
    Z["ul_schlitze"] = len(uls_tx)
    # Offline: UL-Schlitze des UE und DL-Schlitze der BS (MAC-Daten: nur Prüfsumme)
    zu, su = dekodiere(pre + ".ue_tx.bin", 2, False)
    merke("K6", "Lauf ul: m1_auswertung dekodiert die UL-Schlitze des UE aus seinem Sendestrom (Prüfsumme der MAC)",
          len(uls_tx) - 1 <= su["schlitze"] <= len(uls_tx) and su["crc_ok"] == su["schlitze"] and su["schlitze"] >= 10,
          "%d Schlitze gefunden, %d mit richtiger Prüfsumme, %d Coder-Aufträge" % (su["schlitze"], su["crc_ok"], len(uls_tx)))
    zb, sb = dekodiere(pre + ".bs_tx.bin", 2, False)
    dls = [(int(z[2]), int(z[3])) for z in M.get("CJ", []) if int(z[1]) == 0 and int(z[2]) == 0]
    merke("K6", "Lauf ul: m1_auswertung dekodiert die DL-Schlitze der MAC aus dem Sendestrom der BS",
          len(dls) - 1 <= sb["schlitze"] <= len(dls) and sb["crc_ok"] == sb["schlitze"] and sb["schlitze"] >= 10 and
          all(s == 2 for _, s in dls) and sb["leer"] > 50, "%d Schlitze mit Daten gefunden, %d mit richtiger Prüfsumme, %d "
          "Coder-Aufträge; %d leere Schlitze (nur Referenzsymbol und Piloten) erkannt" % (
              sb["schlitze"], sb["crc_ok"], len(dls), sb["leer"]))
    Z["ul_dek"] = (su["schlitze"], su["crc_ok"])
    Z["dl_dek"] = (sb["schlitze"], sb["crc_ok"], sb["leer"])


# ---------------------------------------------------------------------------------------------------- K7 Kanal
def kanal_stufe(stufe):
    """Sendestrom des Laufs m<stufe> durch einen Kanal wie auf der Strecke, in Stücken von 8192 Abtastwerten mit
    zufälligem Beginn, als iqcap-Text; Auswertung über die Kommandozeile von m1_auswertung.py.
    -> (Stufe, Prüfpunkt-Tupel, Kennzahlen)"""
    import m1_auswertung as ma
    name = "m%d" % stufe
    d = strom(os.path.join(LAUF, name + ".bs_tx.bin"))
    x = d["i"].astype(np.float64) + 1j * d["q"].astype(np.float64)
    # Soll: Schlitze des ungestörten Stroms
    zeilen, _ = ma.werte([(name, d["i"].astype(np.int64), d["q"].astype(np.int64))], stufe, True, aus=lambda s: None)
    lage = {z["lage"]: z["z"] for z in zeilen if z["crc"] and z["muster"]}
    p_schlitz = float(np.mean([z["pegel"] for z in zeilen])) ** 2 if zeilen else 8196.0 ** 2
    esn0 = SCHWELLE[stufe] + 3.0
    rng = np.random.default_rng(1000 + stufe)
    n_stueck = 60
    pfad = os.path.join(LAUF, "kanal_%d.iqcap.txt" % stufe)
    soll, wahl, bed = [], [], []
    with open(pfad, "w") as f:
        for c in range(n_stueck):
            a = int(rng.integers(64, len(x) - 8192 - 64))
            frac = float(rng.random())                           # Zeitversatz 0 … 1 Abtastwert (Abtastphase des Empfängers)
            cfo = float(rng.uniform(-400.0, 400.0))
            g_db = float(rng.uniform(-18.0, 1.0))
            g = 10 ** (g_db / 20.0)
            seg = x[a - 64:a + 8192 + 64]
            X = np.fft.fft(seg)
            fr = np.fft.fftfreq(len(seg))
            y = np.fft.ifft(X * np.exp(-2j * np.pi * fr * frac))[64:64 + 8192]
            y = y * g * np.exp(1j * (2 * np.pi * rng.random() + 2 * np.pi * cfo / 256000.0 * np.arange(8192)))
            sig2 = p_schlitz * g * g * 10 ** (-esn0 / 10.0) * 64.0 / 44.0
            y = y + np.sqrt(sig2 / 2) * (rng.standard_normal(8192) + 1j * rng.standard_normal(8192)) + (30 - 20j)
            yi = np.clip(np.round(y.real), -32768, 32767).astype(np.int64)
            yq = np.clip(np.round(y.imag), -32768, 32767).astype(np.int64)
            f.write("# t0=%d len=8192\n" % (a & 0xFFFF))
            f.write("".join("%d %d\n" % (int(u), int(v)) for u, v in zip(yi, yq)))
            # sicher enthalten / am Rand (darf fehlen oder gefunden werden)
            sicher = sorted(zz for p, zz in lage.items() if p - a >= 4 and p - a + 956 <= 8192)
            rand = sorted(zz for p, zz in lage.items() if (p - a >= -4 and p - a + 946 <= 8192) and zz not in sicher)
            soll.append(sicher)
            wahl.append(rand)
            bed.append((a, frac, cfo, g_db))
    tsv = os.path.join(LAUF, "kanal_%d.tsv" % stufe)
    rc, aus, sek = lauf_cmd([sys.executable, AUSW, "--stufe", str(stufe), "--tsv", tsv, pfad],
                            os.path.join(LOG, "kanal_%d.log" % stufe))
    ist = [[] for _ in range(n_stueck)]
    falsch = 0
    snr, abl, its, abl_err = [], [], [], []
    for z in open(tsv).read().splitlines()[1:]:
        t = z.split("\t")
        c = int(t[0])
        if t[10] == "1" and t[11] == "1":
            ist[c].append(int(t[12]))
            snr.append(float(t[7]))
            its.append(int(t[8]))
            abl_err.append(float(t[5]) - bed[c][2])
        else:
            falsch += 1
    fehlt = sum(len(set(s) - set(i)) for s, i in zip(soll, ist))
    zuviel = sum(len(set(i) - set(s) - set(w)) for s, i, w in zip(soll, ist, wahl))
    n_soll = sum(len(s) for s in soll)
    zeile = aus.strip().splitlines()[-1] if aus.strip() else ""
    ok = rc == 0 and fehlt == 0 and zuviel == 0 and falsch == 0 and n_soll > 200
    K = dict(stufe=stufe, esn0=esn0, n_soll=n_soll, fehlt=fehlt, zuviel=zuviel, falsch=falsch,
             gefunden=sum(len(i) for i in ist), snr=float(np.mean(snr)) if snr else float("nan"),
             its=float(np.mean(its)) if its else float("nan"), its_max=max(its) if its else 0,
             abl=float(np.mean(abl_err)) if abl_err else float("nan"),
             abl_s=float(np.std(abl_err)) if abl_err else float("nan"), sek=sek)
    os.remove(pfad)
    return stufe, ("K7", "Stufe %d bei Es/N0 %.2f dB (Schwelle + 3 dB), Ablage ±400 Hz, Pegel −18 … +1 dB, Bruchteil-"
                   "Zeitversatz, Gleichanteil: %d Stücke zu 8192 Werten, jeder ganz enthaltene Schlitz richtig" % (
                       stufe, esn0, n_stueck), ok,
                   "%d soll, %d gefunden, fehlt %d, zu viel %d, falsch dekodiert %d; Störabstand gemessen %.1f dB, "
                   "Durchläufe Mittel %.1f (max %d), Ablage je Schlitz gegen den Sollwert: Mittel %+.0f Hz, Streuung %.0f Hz" % (
                       n_soll, K["gefunden"], fehlt, zuviel, falsch, K["snr"], K["its"], K["its_max"], K["abl"],
                       K["abl_s"])), K


def echte_aufnahmen():
    """Suche von m1_auswertung auf den Aufnahmen des Funkversuchs vom 2026-11-27 (ng/funk/aufnahmen, Board 2, iqcap):
    der Abspielstrom hatte dasselbe Referenzsymbol, die Nutzlast ein anderes Format (keine Prüfsumme der MAC) – geprüft
    wird deshalb nur die Lage: gegen funkversuch.zykluslage (Summe über die 8 Schlitzlagen des Zyklus). Aufnahmen ohne
    den Strom (alter Betrieb des Bestands auf dem Kanal) dürfen keinen Kandidaten liefern."""
    import m1_auswertung as ma
    import funkversuch as fv
    pfad = os.path.join(NG, "funk", "aufnahmen", "flach_nennpegel.txt.gz")
    auf = ma.lade(pfad)
    mit = ohne = lage_ok = n_schl = falsch = 0
    g_ohne, g_mit = 0.0, 1.0
    for name, i, q in auf:
        i = i - int(np.round(i.mean()))
        q = q - int(np.round(q.mean()))
        x = i.astype(np.float64) + 1j * q.astype(np.float64)
        orte, _ = ma.suche(i, q)
        p, g = fv.zykluslage(x)
        m = ma.guete(x)
        if g > 3.0:                                             # Strom vorhanden (Güte der Zykluslage 0 … 8)
            mit += 1
            soll = sorted(int((p + o) % fv.ZYK) for o in fv.OFFS)
            soll = [a for a in soll if a + ma.VORLAUF >= 0 and a + ma.BEDARF <= len(i)]
            ist = [n0 for n0, _ in orte]
            if len(ist) == len(soll) and all(abs(a - b) <= 1 for a, b in zip(ist, soll)):
                lage_ok += 1
            n_schl += len(ist)
            if orte:
                g_mit = min(g_mit, min(gg for _, gg in orte))
        else:
            ohne += 1
            falsch += len(orte)
            g_ohne = max(g_ohne, float(m.max()))
    ok = mit >= 30 and lage_ok == mit and ohne >= 30 and falsch == 0
    return ("K7", "echte Aufnahmen des Funkversuchs vom 2026-11-27 (flach_nennpegel, %d Aufnahmen): Schlitzlagen = "
            "funkversuch.zykluslage, kein Kandidat ohne NG-Strom" % len(auf), ok,
            "%d Aufnahmen mit Strom: %d mit allen Lagen richtig, %d Schlitze, kleinste Güte %.2f; %d Aufnahmen ohne Strom "
            "(alter Betrieb): %d Kandidaten, größte Güte %.2f (Schwelle 0,25)" % (mit, lage_ok, n_schl, g_mit, ohne, falsch,
                                                                              g_ohne))


# ---------------------------------------------------------------------------------------------------- K8 Rechnungen
def s0_rechnung(arg):
    """S0-Suche des Bestands über einen ganzen Rahmen des Sendestroms an jeder Abtaststelle (einbau_m1.md §7 Nr. 10)"""
    import ue_modell as um
    name, snr_db = arg
    d = strom(os.path.join(LAUF, name + ".bs_tx.bin"))
    i = d["i"].astype(np.float64)
    q = d["q"].astype(np.float64)
    if snr_db is not None:
        rng = np.random.default_rng(5)
        s = 8196.0 * 10 ** (-snr_db / 20.0) / np.sqrt(2)
        i = i + s * rng.standard_normal(len(i))
        q = q + s * rng.standard_normal(len(q))
    i = np.clip(np.round(i), -32768, 32767).astype(np.int64)
    q = np.clip(np.round(q), -32768, 32767).astype(np.int64)
    von, bis = 16 * SF_SMP, 24 * SF_SMP                      # ein Rahmen (Unterrahmen 16 … 23), Fensterende n
    erg = um.s0_suche(i, q, von, bis)
    # Symboltyp des Fensters: das Fenster n−63 … n liegt (um 17 Werte G33 verschoben) in den Symbolen …
    tab = {}
    kl = dict(ref=[0.0, 0], ng=[0.0, 0], alt=[0.0, 0], s0=[0.0, 0])
    import rahmen_fest as rf
    for n, det, verh in erg:
        p = n - 17 - 32                                       # Fenstermitte im Sendestrom
        K, qs = p // SF_SMP, (p % SF_SMP) // 68
        typ = rf.tafel("bs", K)[qs]["typ"]
        # Fenster n−63 … n im Sendestrom: n−80 … n−17; berührt es S0A/S0B (Unterrahmen 8j, Symbole 59, 60), zählt es zu S0
        s0a = (K - K % 8) * SF_SMP + 59 * 68
        s0_nah = any(b <= n - 17 and n - 80 < b + 136 for b in (s0a, s0a + 8 * SF_SMP))
        art = "s0" if s0_nah else "ref" if typ == 11 else "ng" if typ == 12 else "alt"
        kl[art][0] = max(kl[art][0], verh)
        kl[art][1] += int(det)
    return name, snr_db, {a: tuple(v) for a, v in kl.items()}, len(erg)


def raster_rechnung(name):
    """UE-Modell mit allen 64 Lagen des SEEK-Rasters gegen den Rahmen (Strom ab verschiedenen Anfängen): Zeitpunkt der
    ersten Akquisition und Detektionen, die nicht zur Akquisition führen"""
    import ue_modell as um
    d = strom(os.path.join(LAUF, name + ".bs_tx.bin"))
    n = 17 * SF_SMP                                           # Unterrahmen 0 … 16: zwei Sync-Blöcke (8, 16)
    aus = []
    for a in range(0, 64, 1):
        r = um.lauf(d["i"][a:n], d["q"][a:n])
        det = [e for e in r["sync"] if e[0] == 1]
        acq = [e for e in r["sync"] if e[0] == 4 and e[3]]
        k1 = ((acq[0][1] + a - 17) // SF_SMP) if acq else -1
        aus.append((a, len(det), len(acq), k1, sum(1 for e in r["sync"] if e[0] == 4 and e[4])))
    return name, aus


def sprung_rechnung(arg):
    """Frequenzsprung nach der Synchronisation, Modell des alten Empfangs auf dem ungestörten Empfangsstrom (Nr. 9)"""
    import ue_modell as um
    name, hz, q0 = arg
    u = np.fromfile(os.path.join(LAUF, name + ".ue_rx.bin"), dtype=[("t", "<u4"), ("i", "<i2"), ("q", "<i2")])
    x = u["i"].astype(np.float64) + 1j * u["q"].astype(np.float64)
    # Sprung in Unterrahmen 18 (Rahmen 2): q0 = 0 am Anfang (Piloten in Symbol 0, 1, 3 folgen sofort, wie Lauf f_p100),
    # q0 = 4 gleich hinter dem Pilotsymbol 3 (nächster Pilot erst 15 Symbole später, wie Lauf f_m100)
    n0 = 18 * SF_SMP + q0 * 68 + 20
    ph = np.zeros(len(x))
    ph[n0:] = 2 * np.pi * hz / 256000.0 * np.arange(len(x) - n0)
    y = x * np.exp(1j * ph)
    r = um.lauf(np.round(y.real).astype(np.int64), np.round(y.imag).astype(np.int64))
    # DLCTRL der Unterrahmen 18 … 23 (bis zur neuen Synchronisation in Unterrahmen 24) und danach
    vor = [k for k in r["kan"] if k[0] == "dlctrl" and n0 <= k[4] < 24 * SF_SMP]
    nach = [k for k in r["kan"] if k[0] == "dlctrl" and k[4] >= 25 * SF_SMP]
    si = [k for k in r["kan"] if k[0] == "syncinfo" and k[4] >= n0]
    sym = [(s[4], s[3] * 256000.0 / 4294967296.0) for s in r["sym"] if s[4] >= n0 and s[4] < 24 * SF_SMP]
    ein = next((j for j in range(len(sym)) if all(abs(f - hz) < 10.0 for _, f in sym[j:j + 64])), None)
    rest = max(abs(f - hz) for _, f in sym[-64:]) if sym else float("nan")
    return hz, (sum(1 for k in vor if k[2]), len(vor)), (sum(1 for k in nach if k[2]), len(nach)), \
        (sum(1 for k in si if k[2]), len(si)), ein, rest, q0


# ---------------------------------------------------------------------------------------------------- K9 Mutanten
W1L0 = dict(name="w1l0", scen="muster", stufe=7, max_sf=6, ng_cfg=0x102)
W0L1 = dict(name="w0l1", scen="muster", stufe=10, max_sf=6, ng_cfg=0x202)
UL = dict(name="ul", scen="ul", stufe=2, max_sf=56)
# (Name, Datei, alt, neu, Beschreibung, Lauf) - der Lauf hat dieselben Einstellungen wie im Hauptsatz und besteht dort
MUTANTEN = [
    ("M1", "ng_core.v", ".win_en(ng_cfg[8]), .lp_en(ng_cfg[9]),", ".win_en(ng_cfg[9]), .lp_en(ng_cfg[9]),",
     "ng_core: win_en aus NG_CFG[9] statt [8]", W0L1),
    ("M2", "ng_core.v", ".win_en(ng_cfg[8]), .lp_en(ng_cfg[9]),", ".win_en(ng_cfg[8]), .lp_en(ng_cfg[8]),",
     "ng_core: lp_en aus NG_CFG[8] statt [9]", W1L0),
    # C2.11: Anker auf den Wortlaut von ng_core.v ab C2 nachgezogen (stand seit C1 noch auf 3F/23; nicht neu gefahren)
    ("M3", "ng_core.v", "32'h0000_01BF : 32'h0000_01A3;", "32'h0000_019F : 32'h0000_0183;",
     "ng_core: FEATURES ohne Bit 5 (NG)", W1L0),
    ("M4", "ng_core.v", ".a_ten(lrom_a_ten), .a_taddr(lrom_a_taddr), .a_tdata(lrom_a_tdata),",
     ".a_ten(lrom_a_ten), .a_taddr(lrom_a_taddr ^ 10'd1), .a_tdata(lrom_a_tdata),",
     "ng_core: Tabellenadresse von ng_ldpc_rom Port a verfälscht", W1L0),
    ("M5", "ng_axil_regs.v", "M_TX_DESC = 32'hFEFE_FEFE", "M_TX_DESC = 32'hF0F0_F0F0",
     "ng_axil_regs: TX_DESC mit der alten Maske (Stufenbit 0 und rv fehlen)", W1L0),
    ("M6", "ng_core.v", 'SYMTAB_FILE     = "symtab_ng1.hex"', 'SYMTAB_FILE     = "symtab_v1.hex"',
     "ng_core: Symboltafel-Vorgabe symtab_v1 (alte Tafel im ROM)", W1L0),
    ("M7", "ng_core.v", ".rx_smp(rx_smp), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),",
     ".rx_smp(rx_smp), .lat_assign0(lat_assign1), .lat_assign1(lat_assign0),",
     "ng_core: gelatchte Zuweisungen mit vertauschter Parität an die Empfangskette (ULCTRL-Nutzer falsch)", UL),
]


def mutant(arg):
    """Bau eines Mutanten (nacheinander aufgerufen), Lauf, Auswertung -> (Name, Text, erkannt, Wert)"""
    name, datei, alt, neu, text, L = arg
    d = os.path.join(MUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "rtl"))
    for f in os.listdir(RTL):
        if f.endswith(".v"):
            shutil.copy(os.path.join(RTL, f), os.path.join(d, "rtl", f))
    p = os.path.join(d, "rtl", datei)
    s = open(p).read()
    if s.count(alt) != 1:
        return name, text, False, "Mutation nicht angewandt (%d Fundstellen)" % s.count(alt)
    open(p, "w").write(s.replace(alt, neu))
    rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), os.path.join(d, "obj"), os.path.join(d, "rtl")],
                            os.path.join(d, "bau.log"), timeout=1800)
    if rc != 0:
        return name, text, False, "Bau rc=%d" % rc
    return name, text, None, d


def mutant_lauf(arg):
    name, text, d, L = arg
    L = dict(L)
    L["dir"] = os.path.join(d, "lauf")
    _, rc, sek = sim_einer((L, os.path.join(d, "obj", "Vtb"), L["dir"]))
    if rc != 0:
        return name, text, True, "Lauf rc=%d" % rc
    _, P, _ = werte_lauf(L)
    bad = [t for (_, t, ok, _) in P if not ok]
    return name, text, len(bad) > 0, "%d von %d Prüfpunkten schlagen fehl: %s" % (len(bad), len(P), "; ".join(
        b.split(": ", 1)[1][:60] for b in bad[:2]))


# ---------------------------------------------------------------------------------------------------- Hauptablauf
def aufraeumen():
    """Kompilate und alle Dateien über 1 MB in build/ löschen (CLAUDE.md, Platte); kleine Ergebnisdateien bleiben"""
    for d in [OBJ, OBJ_TOP] + ([os.path.join(MUT, m) for m in os.listdir(MUT)] if os.path.isdir(MUT) else []):
        shutil.rmtree(os.path.join(d, "v"), ignore_errors=True)
        shutil.rmtree(os.path.join(d, "obj"), ignore_errors=True)
        shutil.rmtree(os.path.join(d, "rtl"), ignore_errors=True)
        shutil.rmtree(os.path.join(d, "c"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for f in dateien:
            p = os.path.join(wurzel, f)
            if not os.path.islink(p) and os.path.getsize(p) > (1 << 20):
                os.remove(p)


def main():
    import pickle
    nur = None
    ohne_bau = "--ohne-bau" in sys.argv
    if "--nur" in sys.argv:
        nur = sys.argv[sys.argv.index("--nur") + 1].split(",")
    teil = int(sys.argv[sys.argv.index("--teil") + 1]) if "--teil" in sys.argv else 0     # 0 = alles in einem Lauf
    t_start = time.time()
    for d in (B, LAUF, LOG, MUT):
        os.makedirs(d, exist_ok=True)
    pruef = []
    zustand = os.path.join(B, "zustand.pkl")
    KZ, extra, sek_sim, dauer_vor = {}, {}, {}, 0.0
    if teil in (2, 3, 4):
        with open(zustand, "rb") as f:
            st = pickle.load(f)
        if st["teil"] != teil - 1:
            print("Zwischenstand ist von Teil %d, erwartet %d" % (st["teil"], teil - 1))
            return 2
        pruef, KZ, extra, sek_sim, dauer_vor = st["pruef"], st["KZ"], st["extra"], st["sek_sim"], st["dauer"]

    def merke(k, name, ok, wert=""):
        pruef.append((k, name, bool(ok), str(wert)))
        print("%-4s %-100s %s %s" % (k, name[:100], "OK  " if ok else "FAIL", wert), flush=True)

    # ------------------------------------------------------------------ K1 Lint, Bau
    if nur is None and teil in (0, 1):
        rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", FRTL, "--top-module", "ng_top",
                               os.path.join(RTL, "ng_top.v")], os.path.join(LOG, "lint_ng_top.log"))
        merke("K1", "lint ng_top mit Untermodulen (verilator -Wall)", rc == 0 and aus.strip() == "", "rc=%d, %d Zeilen" % (
            rc, len(aus.strip().splitlines())))
        rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-GHNAP_DBG=0", "-y", RTL, "-y", FRTL, "--top-module",
                               "ng_top", os.path.join(RTL, "ng_top.v")], os.path.join(LOG, "lint_ng_top_dbg0.log"))
        merke("K1", "lint ng_top mit HNAP_DBG = 0 (FEATURES 0x23)", rc == 0 and aus.strip() == "", "rc=%d, %d Zeilen" % (
            rc, len(aus.strip().splitlines())))
        rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-Wno-UNUSEDSIGNAL", "-Wno-PINCONNECTEMPTY",
                               "-Wno-DECLFILENAME", "-y", RTL, "-y", FRTL, "--top-module", "tb_m1",
                               os.path.join(HERE, "tb_m1.v")], os.path.join(LOG, "lint_tb_m1.log"))
        merke("K1", "lint Prüfstandshülle tb_m1 (zwei ng_core, hierarchische Abgriffe)", rc == 0 and aus.strip() == "",
              "rc=%d, %d Zeilen" % (rc, len(aus.strip().splitlines())))
    if not ohne_bau and teil in (0, 1):
        shutil.rmtree(OBJ, ignore_errors=True)
        rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ, RTL], os.path.join(LOG, "bau.log"), timeout=1800)
        merke("K1", "Bau: Verilator-Modell tb_m1, Rahmen, PS-Software fpga_ng/sw mit HNAP-MAC", rc == 0 and
              "bau ok" in aus, "rc=%d, %.0f s" % (rc, sek))
        if rc != 0:
            print(aus[-3000:])
        if nur is None or any(L.get("top") and L["name"] in nur for L in LAEUFE):
            shutil.rmtree(OBJ_TOP, ignore_errors=True)
            rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ_TOP, RTL, "top"],
                                    os.path.join(LOG, "bau_top.log"), timeout=1800)
            merke("K1", "Bau mit zwei ng_top (Kern + Ratenwandler, Async-FIFOs, l_clk-Logik)", rc == 0 and "bau ok" in aus,
                  "rc=%d, %.0f s" % (rc, sek))
    vtb = os.path.join(OBJ, "Vtb")
    laeufe = [L for L in LAEUFE if nur is None or L["name"] in nur]
    if teil in (0, 1, 2):
        # ------------------------------------------------------------------ Simulationen (4 nebeneinander)
        sims = laeufe if (teil == 0 or nur is not None) else (laeufe[:7] if teil == 1 else laeufe[7:])
        t0 = time.time()
        with multiprocessing.Pool(JOBS) as pool:
            erg = pool.map(sim_einer, [(L, vtb, LAUF) for L in sims], chunksize=1)
        sek_sim.update({n: s for n, _, s in erg})
        for n, rc, s in erg:
            if rc != 0:
                merke("K2", "%s: Simulation läuft durch" % n, False, "rc=%d" % rc)
        print("Simulationen: %.0f s" % (time.time() - t0), flush=True)
    if teil in (0, 2) or (teil == 1 and nur is not None):
        # ------------------------------------------------------------------ Auswertung je Lauf
        with multiprocessing.Pool(JOBS) as pool:
            ausw = pool.map(werte_lauf, laeufe, chunksize=1)
        for name, P, Z in ausw:
            KZ[name] = Z
            for k, t, ok, w in P:
                merke(k, t, ok, w)
    if nur is None and teil in (0, 2):
        # ------------------------------------------------------------------ K3: 128 und 390/391 Takte, gleicher Strom
        a, b = strom(os.path.join(LAUF, "m2.bs_tx.bin")), strom(os.path.join(LAUF, "m2_390.bs_tx.bin"))
        n = min(len(a), len(b))
        merke("K3", "m2 / m2_390: 128 und 390/391 Takte je Abtastwert liefern denselben Sendestrom",
              n > 15 * SF_SMP and np.array_equal(a["i"][:n], b["i"][:n]) and np.array_equal(a["q"][:n], b["q"][:n]),
              "%d Werte verglichen" % n)
    if nur is None and teil in (0, 3):
        # ------------------------------------------------------------------ K7 Kanal
        with multiprocessing.Pool(JOBS) as pool:
            kan = pool.map(kanal_stufe, STUFEN_M1, chunksize=1)
        extra["kanal"] = {}
        for stufe, P, K in kan:
            merke(*P)
            extra["kanal"][stufe] = K
        P = echte_aufnahmen()
        merke(*P)
        extra["echt"] = P[3]
        # ------------------------------------------------------------------ K8 S0-Suche, Raster, Frequenzsprung
        with multiprocessing.Pool(JOBS) as pool:
            s0 = pool.map(s0_rechnung, [("m0", None), ("m14", None), ("m7", 10.0), ("m2", 3.0)], chunksize=1)
            ras = pool.map(raster_rechnung, ["m2", "m14"], chunksize=1)
            spr = pool.map(sprung_rechnung, [("m7", h, q0) for q0 in (0, 4) for h in (
                25, 50, 75, 100, 110, 117, 125, 135, 150, 200, 250, -50, -100, -117, -125, -150, -250)], chunksize=1)
        extra["s0"], extra["raster"], extra["sprung"] = s0, ras, spr
        det_ref = sum(e[2]["ref"][1] for e in s0)
        det_ng = sum(e[2]["ng"][1] + e[2]["alt"][1] for e in s0)
        det_s0 = min(e[2]["s0"][1] for e in s0)
        mx_ref = max(e[2]["ref"][0] for e in s0)
        mx_ng = max(e[2]["ng"][0] for e in s0)
        merke("K8", "S0-Suche an jeder Abtaststelle eines Rahmens (4 Ströme, 139 264 Fenster): keine Detektion auf "
              "NG_REF, NG_DATA oder alten Symbolen außer S0", det_ref == 0 and det_ng == 0 and det_s0 > 0,
              "Detektionen auf NG_REF %d, sonst %d, auf S0A/S0B je Strom >= %d; größtes |P|/(22,4·E): NG_REF %.3f, "
              "NG_DATA %.3f" % (det_ref, det_ng, det_s0, mx_ref, mx_ng))
        ok_r = all(all(z[2] == 2 and z[1] == 2 and z[3] == 8 and z[4] == 0 for z in aus) for _, aus in ras)
        merke("K8", "UE-Modell mit allen 64 Lagen des SEEK-Rasters: erste Akquisition im ersten Sync-Block, jede "
              "Detektion führt zur Akquisition", ok_r, "; ".join("%s: Detektionen %s, Akquisitionen %s" % (
                  n, sorted(set(z[1] for z in aus)), sorted(set(z[2] for z in aus))) for n, aus in ras))
        gut100 = all(v[1][0] == v[1][1] and v[2][0] == v[2][1] and v[4] is not None for v in spr if abs(v[0]) <= 100)
        merke("K8", "Frequenzsprung bis ±100 Hz (Modell, beide Lagen des Sprungs): DLCTRL in jedem Unterrahmen, Regler "
              "schwingt ein", gut100, "; ".join("%+d Hz/Symbol %d: %d/%d, ein nach %s" % (v[0], v[6], v[1][0], v[1][1], v[4])
                                               for v in spr if abs(v[0]) in (50, 100)))
    if nur is None and teil in (0, 4):
        # ------------------------------------------------------------------ K9 Mutanten
        bau = []
        for mu in MUTANTEN:
            r = mutant(mu)
            if r[2] is None:
                bau.append((r[0], r[1], r[3], mu[5]))
            else:
                merke("K9", "Mutant %s (%s) erkannt" % (r[0], r[1]), False, r[3])
        with multiprocessing.Pool(JOBS) as pool:
            mres = pool.map(mutant_lauf, bau, chunksize=1)
        extra["mutanten"] = mres
        for name, text, erkannt, wert in mres:
            merke("K9", "Mutant %s (%s) erkannt" % (name, text), erkannt, wert)
    # ------------------------------------------------------------------ Ergebnisdatei
    nfail = sum(1 for p in pruef if not p[2])
    dauer = dauer_vor + time.time() - t_start
    if teil in (1, 2, 3):
        with open(zustand, "wb") as f:
            pickle.dump(dict(teil=teil, pruef=pruef, KZ=KZ, extra=extra, sek_sim=sek_sim, dauer=dauer), f)
        print("Teil %d: %d Prüfpunkte bisher, %d fehlgeschlagen (Zwischenstand build/zustand.pkl)" % (teil, len(pruef), nfail))
        return 0 if nfail == 0 else 1
    res = "NG_TB_RESULT m1 %s checks=%d failed=%d" % ("PASS" if nfail == 0 else "FAIL", len(pruef), nfail)
    if nur is None:
        schreibe(pruef, KZ, extra, sek_sim, res, dauer)
        aufraeumen()
    print(res)
    return 0 if nfail == 0 else 1


def schreibe(pruef, KZ, extra, sek_sim, res, dauer):
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    T = []
    T.append("# ng/tb/m1 – Generalprobe Funkversuch M1: zwei Kerne ng_core (BS, UE) mit der PS-Software fpga_ng/sw")
    T.append("Lauf:       %s, %.0f s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), dauer))
    T.append("Aufruf:     " + AUFRUF)
    T.append("Werkzeuge:  %s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__))
    T.append("Ergebnis:   " + res)
    T.append("")
    T.append("Läufe (128 Takte je Abtastwert, Kanal: Verzögerung 3 Abtastwerte je Richtung, ohne Rauschen – wenn nicht "
             "anders genannt):")
    for L in LAEUFE:
        Z = KZ.get(L["name"], {})
        zus = ", ".join("%s=%s" % (k, L[k]) for k in ("top", "cps", "snr", "cfo_hz", "delay", "gain", "cfo_step_hz",
                                                         "cfo_step_sym", "ng_cfg", "rx_off") if k in L)
        T.append("  %-7s %-6s Stufe %2d  %2d Unterrahmen  Takte=%-9s BS-Werte=%-6s Schlitze=%-4s DLCTRL=%s Sync-Info=%s "
                 "RA=%s [%.0f s]%s" % (L["name"], L["scen"], L["stufe"], L["max_sf"], Z.get("takte", "?"), Z.get("werte", "?"),
                                      Z.get("schlitze_tx", "-"), "%d/%d" % Z["dlctrl"] if "dlctrl" in Z else "?",
                                      "%d/%d" % Z["syncinfo"] if "syncinfo" in Z else "?",
                                      "%d/%d" % Z["ra"] if "ra" in Z else "?", sek_sim.get(L["name"], 0),
                                      ("  (" + zus + ")") if zus else ""))
    T.append("")
    T.append("Sender (Läufe m0 … m14): Abtaststrom der BS am Kernausgang bitgleich zu ng/sim/rahmen_fest.py; Offline-Dekoder")
    T.append("  ng/sim/m1_auswertung.py auf dem ungestörten Strom:")
    for s in STUFEN_M1:
        Z = KZ.get("m%d" % s, {})
        T.append("  Stufe %2d: %s Werte, %s Schlitze gefunden und richtig, Störabstand der Formung (W1 + G33) %.1f dB, "
                 "Durchläufe %.1f; Sättigungen %s; Aufnahmen: %s Schlitze in 6 Aufnahmen" % (
                     s, Z.get("werte", "?"), Z.get("schlitze_tx", "?"), Z.get("snr_tx", float("nan")),
                     Z.get("its_tx", float("nan")), Z.get("sat", "?"), Z.get("cap_schlitze", "?")))
    if "kanal" in extra:
        T.append("")
        T.append("Offline-Dekoder mit Kanal (je Stufe 60 Stücke zu 8192 Abtastwerten mit zufälligem Beginn aus dem Sendestrom,")
        T.append("  Es/N0 = Schwelle (ng/sim/ergebnis/schlitz_fest.txt Teil A, Festkomma ohne Vorwissen) + 3 dB, Ablage gleichverteilt")
        T.append("  ±400 Hz, Pegel −18 … +1 dB gegen Nennpegel, Zeitversatz 0 … 1 Abtastwert, Gleichanteil 30 − 20j):")
        for s in STUFEN_M1:
            K = extra["kanal"][s]
            T.append("  Stufe %2d  Es/N0 %6.2f dB: %3d Schlitze ganz enthalten, %3d gefunden und richtig, fehlt %d, falsch "
                     "%d; gemessener Störabstand %.1f dB, Durchläufe %.1f (max %d), Ablage je Schlitz gegen Soll %+.0f Hz "
                     "(Streuung %.0f Hz)" % (
                         s, K["esn0"], K["n_soll"], K["gefunden"], K["fehlt"], K["falsch"] + K["zuviel"], K["snr"],
                         K["its"], K["its_max"], K["abl"], K["abl_s"]))
    if "echt" in extra:
        T.append("  Echte Aufnahmen (ng/funk/aufnahmen/flach_nennpegel.txt.gz, nur die Suche): " + extra["echt"])
    T.append("")
    T.append("Endgerät, alter Empfang (je Lauf: DLCTRL dekodiert/erwartet, Sync-Info, Rahmen seit der Synchronisation,")
    T.append("  Symbole Typ 11/12 ohne Kanal, Frequenzwort nach dem Einschwingen min/max in Hz gegen den Sollwert):")
    for L in LAEUFE:
        Z = KZ.get(L["name"], {})
        if "dlctrl" not in Z:
            continue
        dh = Z.get("dtheta_hz", (float("nan"), float("nan"), 0.0))
        T.append("  %-7s DLCTRL %d/%d, Sync-Info %d/%d, %.1f Rahmen, %d NG-Symbole, %d Symbole bitgleich zum Modell, "
                 "Frequenzwort %+.1f … %+.1f Hz (Soll %+.0f)%s" % (
                     L["name"], Z["dlctrl"][0], Z["dlctrl"][1], Z["syncinfo"][0], Z["syncinfo"][1], Z.get("rahmen_stabil", 0),
                     Z.get("ng_sym_ue", 0), Z.get("sym_ue", 0), dh[0], dh[1], dh[2],
                     (", Sprung %+.0f Hz: auf ±10 Hz nach %s Symbolen" % Z["sprung"]) if "sprung" in Z else ""))
    if "s0" in extra:
        T.append("")
        T.append("S0-Suche gegen das neue Format (einbau_m1.md §7 Nr. 10; fpga/model/hnap_fxp/sync.py, Schwelle |P| > 22,4·E,")
        T.append("  ein Rahmen = 34 816 Fensterlagen je Strom; Spalten: größtes |P|/(22,4·E) / Zahl der Detektionen):")
        for name, snr, kl, n in extra["s0"]:
            T.append("  %-4s %-18s NG_REF %.3f / %d   NG_DATA %.3f / %d   alte Symbole ohne S0 %.3f / %d   S0A/S0B %.3f / %d" % (
                name, "ohne Rauschen" if snr is None else "Rauschen %.0f dB" % snr, kl["ref"][0], kl["ref"][1], kl["ng"][0],
                kl["ng"][1], kl["alt"][0], kl["alt"][1], kl["s0"][0], kl["s0"][1]))
        for name, aus in extra["raster"]:
            T.append("  %-4s UE-Modell, 64 Lagen des SEEK-Rasters, Unterrahmen 0 … 16: Detektionen je Lage %s, Akquisitionen %s, "
                     "erste Akquisition in Unterrahmen %s" % (name, sorted(set(z[1] for z in aus)),
                                                             sorted(set(z[2] for z in aus)), sorted(set(z[3] for z in aus))))
    if "sprung" in extra:
        T.append("")
        T.append("Nachführung der Frequenzablage (einbau_m1.md §7 Nr. 9; Modell des alten Empfangs, Sprung in Unterrahmen 18,")
        T.append("  neue Synchronisation in Unterrahmen 24): DLCTRL richtig bis zur neuen Synchronisation / danach, Sync-Info,")
        T.append("  Symbole bis das Frequenzwort auf ±10 Hz am neuen Wert bleibt, Restfehler am Ende des Rahmens:")
        for q0 in (0, 4):
            T.append("  Sprung %s:" % ("am Anfang des Unterrahmens (Piloten in Symbol 0, 1, 3 folgen)" if q0 == 0 else
                                       "hinter dem Pilotsymbol 3 (15 Symbole bis zum nächsten Piloten)"))
            for hz, vor, nach, si, ein, rest, qq in sorted(extra["sprung"], key=lambda v: (abs(v[0]), v[0])):
                if qq != q0:
                    continue
                T.append("  %+5d Hz: DLCTRL %d/%d, danach %d/%d, Sync-Info %d/%d, eingeschwungen nach %s Symbolen, Rest "
                         "%.0f Hz" % (hz, vor[0], vor[1], nach[0], nach[1], si[0], si[1], "-" if ein is None else ein, rest))
    Zt = KZ.get("top14", {})
    if Zt:
        T.append("")
        T.append("Mit Plattformrand (Lauf top14: zwei ng_top, Ratenwandler x8 / :8, Async-FIFOs, l_clk 20 MHz, Stufe 14):")
        T.append("  Kern antwortet %s Takte nach ant_stb (Vertrag < 16); rach_timing %s bei Verzögerung 3 mit RX_OFFSET_SMP = "
                 "UL_OFFSET_SMP = 35" % (Zt.get("lat"), Zt.get("rach_timing")))
        T.append("  -> Laufzeit Kernausgang BS -> Kerneingang (LAT_LOOP) = 35 Abtastwerte (18 Ratenwandler + 17 Sendetiefpass);")
        T.append("  Offline-Dekoder: %s Schlitze im Sendestrom, Empfangsstrom des UE hinter beiden Ratenwandlern: Störabstand "
                 "%.1f dB, Aufnahmen %s Schlitze" % (Zt.get("schlitze_tx"), Zt.get("snr_rx", float("nan")), Zt.get("cap_schlitze")))
    Zu = KZ.get("ul", {})
    if Zu:
        T.append("")
        T.append("Basisstation als Empfänger (Lauf ul): ULCTRL gesendet/dekodiert %s, UL-Schlitze des UE %s (offline dekodiert %s),"
                 % ("%d/%d" % Zu["ulctrl"] if "ulctrl" in Zu else "?", Zu.get("ul_schlitze", "?"),
                    "%d, Prüfsumme %d" % Zu["ul_dek"] if "ul_dek" in Zu else "?"))
        T.append("  RA gesendet/erkannt %s, UL-Symbole Typ 11/12 an der BS %s ohne Auftrag; DL-Schlitze der MAC offline %s" % (
            "%d/%d" % Zu["ra"] if "ra" in Zu else "?", Zu.get("ng_sym_bs", "?"),
            "%d mit Daten, Prüfsumme %d, %d leere erkannt" % Zu["dl_dek"] if "dl_dek" in Zu else "?"))

    if "mutanten" in extra:
        T.append("")
        T.append("Mutanten:")
        for name, text, erkannt, wert in extra["mutanten"]:
            T.append("  %s %-70s %s  %s" % (name, text, "erkannt" if erkannt else "NICHT erkannt", wert))
    T.append("")
    T.append("Prüfpunkte:")
    for k, name, ok, wert in pruef:
        T.append("  %-4s %-118s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    T.append("")
    T.append(res)
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(T) + "\n")


if __name__ == "__main__":
    sys.exit(main())
