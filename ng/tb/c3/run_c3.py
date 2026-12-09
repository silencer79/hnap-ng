#!/usr/bin/env python3
"""run_c3.py – Prüfstand C3 (ng/fpga/einbau_plan_c.md §5.3: Quellen C3.14, Läufe C3.16 Stufe 1, C3.18 Stufe 2, später C3.21,
C3.22): zwei Kerne ng_core im Stand C3 (tb_c3.v) mit hnap_ng als Koroutinen (c3_main.cpp, c3_glue.c, fpga_ng/sw/phy_ng_bs.c,
phy_ng_ue.c, pl_common.c; pl_cfg.c3 = 1 wie das Programm hnap_ng des Stands C3).

GESCHRIEBEN IN C3.14 (2026-11-29), NOCH NIE GELAUFEN (Schreibspur: kein Bau, keine Simulation). Alle Laufzeiten, Grenzen und
Kanalwerte der neuen Läufe sind Schätzungen (Rechenweg je Lauf im Kommentar); gemessen sind nur die Zeiten je Unterrahmen von
ng/tb/c2 (Raster 128: 5,0 … 5,2 s im Musterbetrieb, 5,2 … 5,7 s mit MAC; Raster 390/391: 14,4 bzw. 17,0 s – ng/tb/c2/Makefile:9-10).
Die Hilfsfunktionen und die Auswertung der Szenarien von C2 kommen aus ng/tb/c2/run_c2.py (als Modul geladen, dort unverändert;
es lädt seinerseits ng/tb/c1/run_c1.py).

Stufe des Abbaus (c3_naht.md §8): Umgebungsvariable C3_STUFE = 1 (Vorgabe) oder 2; sie wählt das Kompilat (build_s<stufe>, bau.sh
mit -DC3_STUFE2 ab Stufe 2) und welche Läufe laufen dürfen. Jeder Lauf trägt seine Stufe (Schlüssel stufe_c3).

Aufruf (jeder Schritt unter 500 s; schwere Schritte nur in der Slice, siehe Makefile):
  run_c3.py --bau | --bau-mac | --sw          Kompilate (bau.sh, bau_mac.sh) bzw. fpga_ng/sw (arm-static-c3 bzw. -stufe1)
  run_c3.py --sim A,B | --werte A,B | --lauf A,B   Läufe (höchstens C3_JOBS = 2 nebeneinander: Plan §5.3 "Simulationen höchstens
                                              zwei nebeneinander, bis der Speicherverlauf eines Laufs mit dem C3-Kern gemessen ist")
  run_c3.py --teil NAME                       die Läufe eines Teils (Tafel TEILE), Simulation und Auswertung
  run_c3.py --gegenprobe                      Ergebnisse von ng/tb/m2 (lint, teil1) und ng/tb/m1 (teil1) lesen (C3.16)
  run_c3.py --mutanten-bau | --mutanten       Mutanten der Andockschicht dieser Stufe (Liste MUTANTEN; Kopie von fpga_ng/sw)
  run_c3.py --abschluss                       ergebnis.txt (und ergebnis_s<stufe>.txt), letzte Zeile
                                              NG_TB_RESULT c3 PASS|FAIL checks=<n> failed=<m>; Baureste löschen
  run_c3.py --plan NAME | --liste | --selbsttest   ohne Simulation: Ablaufplan, Läufe/Teile, Prüfung der Szenarien (Python, < 1 s)

Läufe der Stufe 1 (C3.16: "die Szenarien von ng/tb/c2 mit T3-Worten, Tafel symtab_ng3, --ra-alt"): t3_<name> für jeden Lauf von
ng/tb/c2 (ton_e, ton_b, ton_f, ton_sr, aus, ton_e_390, harq_dl, harq_ul, harq_14, st90, wortschwelle, zwang, sr, rauschsprung) mit
der Planzeile "0 0 B c3cfg c3=1 ra_alt=1" und dem SR-Ton 8 statt 22 (LP3 Befund 1); dazu
  t3_befund5   LP3 Befund 5 nachgestellt (Plan §5.3 nach LP3 Nr. 4): MAC, Quittungsart F fest, Raster 390/391, DL-Stufe 1 fest bei
               DL-Rauschen 1,0 dB (AL3 und Stufen 0 … 2 an der Schwelle, SCHÄTZUNG aus ngm_dci.c AL_SCHWELLE_T3 K0/AL3 −1,5 dB und
               Stufe 0 −0,31 dB, LT:4); Prüfpunkt "Tonregel abweichend 0" und die Frist Z2 (Prüfsumme D1 vor Punkt B von T1)
Läufe der Stufe 2 (C3.18, VORBEREITET – braucht C3.17 und das Rahmenmodell C3.4; Inhalt nach Plan §5.3 Zeile C3.18):
  s2_sync      Musterbetrieb dl ohne Rauschen: erste Akquisition, Neusuche je Rahmen, Systemblock je Rahmen
  s2_frei      Rauschen an der Sync-Grenze (0 dB), dann −6 dB mit halt 2 (Verlust nach drei Rahmen), dann wieder +20 dB
  s2_sb        Systemblock je Rahmen, erst dl, dann beide mit U1 in UL-SF0 (Paket Typ 11 "nicht hörbar")
  s2_sb_schwelle  Systemblock an der Schwelle (−2,4 dB, C3.3 steuer_c3.txt mit nachgeführter Ablage) nach der Synchronisation
  s2_aus       Musterbetrieb beide ohne Töne und ohne Systemblock (sb = 0)
  s2_ra_v1, s2_ra_v0, s2_ra_30, s2_ra_100, s2_ra_versatz   Musterbetrieb mit Anfrage in jedem Rahmen (hnap_ng --anfrage 1):
               ra_vorw 1 bzw. 0, UL-Ablage 30/100 Hz, Verzögerung 17 Abtastwerte je Richtung
  s2_anm_a, s2_anm_b, s2_anm_c   MAC: je drei Anmeldungen (Neustart des UE), zusammen 9 ≥ 8 Neuanmeldungen
  s2_neustart_bs, s2_neustart_ue  Neustart der Software je Seite, Wiederanmeldung (BS: über die erzwungene Neusuche, Y11)
Prüfpunkte: K1 Bau, K2 Lauf und Verluste, K3 Töne (wie ng/tb/c2), K4 Pakete beider Seiten und Sendestrom gegen ng/sim/rahmen_fest_rx.py
und rahmen_fest.py MIT C3-TEIL (C3.4; ohne ihn FAIL mit Hinweis), K5 Register (NG_CFG, VERSION >= 5.0, FEATURES[10], Tafel, SW_TAB.
ring_l = 108), K6 Fristen (Y1: sw_fertig nach Ende DL 3 mit T3 gemessen; ng_tbv Annahme bis tv_out_last ≤ 36·K + 104; Z1, Z2, Z6,
Z8 wie C2), K7 MAC (wie C2; Stufe 2: Anmeldung über die Anfrage, Zeitlage danach), K8 Rahmenbuch, K9 Gegenprobe, K11 C3 (Systemblock,
Anfrage, Synchronisation, Zeilen "[BS|UE] C3 …").

ENTSCHEIDUNGEN C3.14 (an ihrer Stelle im Code begründet):
  (1) ng/tb/c3 nimmt die Szenarien von ng/tb/c2 wörtlich (Plan) und ändert nur die Einstellung (c3cfg) und den SR-Ton.
  (2) Das Rahmenmodell bekommt die Einstellung von C3 über zusätzliche Schlüssel der Registerstände (REGS_C3 unten); die Namen
      sind ein VORSCHLAG an C3.4 – C3.16 gleicht sie an rahmen_fest_rx an (eine Stelle: regs_c3).
  (3) Typ 11/12 mit Verlust stehen in der Verlustliste des Modells unter (Rahmen, sf, "sb") bzw. (Rahmen, sf, "ra").
  (4) Läufe der Stufe 2 sind nur vorbereitet: ihre Schwellen und Zeitachsen sind Schätzungen, ihre Hierarchienamen (tb_c3.v,
      C3_STUFE2) stammen aus der Naht.

C3-NACHTRAG (C3.14n, 2026-11-29; c3_naht.md "Entschieden am 2026-11-29 08:20"; geschrieben, nicht gelaufen):
  - c3cfg kennt zusätzlich sync_thr=HEX (SYNC_THR fest an BS und UE, ohne Umschaltung; ohne den Schlüssel wie hnap_ng: Stufe 2 BS
    0x28F64000, UE 0x5C297D71 mit Umschaltung S3; Stufe 1 beide den Rücksetzwert) und schleife=N, erstfehler=N, kg_glatt=N (MAC
    der BS, Vorgabe 0 wie gemischt/abfrage_frei/ul_leer – die Läufe setzen ihre Werte selbst). Die Mitschrift hat je
    Schreibzugriff der Andockschicht auf SYNC_THR eine Zeile "SYNCTHR inst wert grund kk=N" und REG 0x07C am Laufende.
  - neuer Prüfpunkt K11 SYNC_THR in jedem Lauf (c3_sync_thr): fest – je Seite nur Schreibzugriffe beim Start; S3 – BS fest
    0x28F64000, UE Start 0x5C297D71, nach der ersten Akquisition (AKQ3 nach Start oder Verlust) 0x28F64000 binnen eines
    Unterrahmens, nach jedem Verlust (VERL3) wieder 0x5C297D71, am Laufende der zuletzt geschriebene Wert im Register.
  - der Selbsttest prüft die Schlüssel der Planzeile c3cfg (Tafel C3CFG_SCHLUESSEL, wie c3_glue.c c3cfg_lesen) und einen Wert
    sync_thr (beide 16-bit-Hälften ≠ 0).
"""
import copy
import datetime
import importlib.util
import json
import multiprocessing
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
WURZEL = os.path.abspath(os.path.join(NG, ".."))
FN = os.path.join(WURZEL, "fpga_ng")
SW = os.path.join(FN, "sw")
STUFE = int(os.environ.get("C3_STUFE", "1"))
RTL = os.path.abspath(os.environ.get("NG_RTL") or os.path.join(NG, "rtl"))
RTL_NAME = "" if RTL == os.path.join(NG, "rtl") else "_" + os.path.basename(RTL)
B = os.path.join(HERE, "build_s%d%s" % (STUFE, RTL_NAME))
OBJ = os.path.join(B, "obj")
OBJ_TOP = os.path.join(B, "obj_top")                    # C4.16: Kompilat mit zwei ng_top (schritt_bau_top)
LAUF = os.path.join(B, "lauf")
LOG = os.path.join(B, "log")
ERG = os.path.join(B, "erg")
ERGEBNIS = os.path.join(HERE, "ergebnis%s.txt" % RTL_NAME)
JOBS = max(1, min(4, int(os.environ.get("C3_JOBS", "2"))))
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ng/tb/c2/run_c2.py als Modul (dort unverändert; es lädt ng/tb/c1/run_c1.py und fügt ng/sim usw. in sys.path ein)
_spec = importlib.util.spec_from_file_location("run_c2", os.path.join(NG, "tb", "c2", "run_c2.py"))
c2 = importlib.util.module_from_spec(_spec)
sys.modules["run_c2"] = c2
_spec.loader.exec_module(c2)
c1 = c2.c1

SRTON_C2 = c2.SRTON                                     # 22 (PL_C2_SRTON)
SRTON = 8                                               # PL_C3_SRTON (fpga_ng/sw/phy_pl.h): Ton 8, k = −6 (Tafel 3) bzw. −12 (4)
c2.SRTON = SRTON                                        # die Auswertung der Töne von run_c2 rechnet mit dem SR-Ton des Laufs
# Rechenzeit je Unterrahmen (gemessen in ng/tb/c2, Makefile:9-10) für die Prüfung der Teile gegen 500 s; mit dem C3-Kern
# SCHÄTZUNG +10 % (ng_tbv statt Viterbi, Formen 2/3 – nicht gemessen)
SEK_SF = {("muster", 128): 5.2 * 1.1, ("mac", 128): 5.7 * 1.1, ("muster", 390): 14.4 * 1.1, ("mac", 390): 17.0 * 1.1}
TEIL_MAX_S = 500.0
LAUF_ZIEL_S = 490.0                                     # Kappung der Lauflänge (kappe): geschätzt höchstens 490 s je Lauf
DL3_FRIST_128 = 14048                                   # C3-Naht Y1: D0-Auftrag spätestens 14 048 Takte nach Ende DL 3
DL3_VORGABE_128 = 9014                                  # dto.: an der Zeitvorgabe des Dekoders erwartet (S)
TBV_VORGABE = {36: 1400, 64: 2408, 34: 1328}            # C3-Naht §5.2: 36·K + 104


def kappe(L):
    """ENTSCHEIDUNG C3.14: Lauflänge so kappen, dass ein Lauf nach SEK_SF höchstens LAUF_ZIEL_S dauert (zwei Läufe je Teil
    nebeneinander, jeder Teil unter 500 s). Trifft die Läufe von ng/tb/c2 mit 78 … 84 Unterrahmen (MAC, Raster 128: 78) und
    harq_14 (28 -> 26); die ursprüngliche Länge steht in max_sf_c2. Ihre Pläne enden vorher (letzte Aktion K 56)."""
    sek = SEK_SF[("mac" if L.get("scen") == "mac" else "muster", 390 if L.get("cps") == 390 else 128)]
    n = int(LAUF_ZIEL_S // sek)
    if L["max_sf"] > n:
        L["max_sf_c2"] = L["max_sf"]
        L["max_sf"] = n
    return L


def c3cfg(**kw):
    return "0 0 B c3cfg " + " ".join("%s=%s" % (k, v) for k, v in sorted(kw.items()))


# C3-Nachtrag: Schlüssel der Planzeile c3cfg (wie ng/tb/c3/c3_glue.c c3cfg_lesen) und die Werte von SYNC_THR (fpga_ng/sw/phy_pl.h
# PL_SYNC_THR_FREI = Rücksetzwert HNAP_SYNC_THR_RESET, PL_SYNC_THR_SYNCHRON)
C3CFG_SCHLUESSEL = {"c3", "ra_alt", "sb", "zelle", "bs_tx", "ra_ziel", "b_kode", "gemischt", "abfrage_frei", "ul_leer", "halt",
                    "fenster", "ra_vorw", "neusuche", "anfrage", "sync_thr", "schleife", "erstfehler", "kg_glatt",
                    # C4.16 (c3_glue.c, Struktur C4)
                    "c4", "mitteln", "fein", "tau_sprung", "ktx_bs", "pu_mitte", "ul_snr_soll", "ta8", "pegel", "nutzer",
                    "sond", "gruppe",                    # C4b (c3_glue.c): --sond P, --gruppe 0|1
                    "ra_leise"}                          # C4m (c3_glue.c): --ra-leise 0|1 am UE
SYNC_THR_FREI = 0x5C297D71
SYNC_THR_SYNCHRON = 0x28F64000


def c3cfg_schluessel(L):
    """Schlüssel der Planzeile c3cfg eines Laufs als dict (Texte; leer ohne die Zeile)"""
    p = L.get("plan") or [""]
    if not p[0].startswith("0 0 B c3cfg"):
        return {}
    return dict(x.split("=", 1) for x in p[0].split()[4:] if "=" in x)


# ---------------------------------------------------------------------------------------------------- Läufe Stufe 1
def _t3(L):
    """Lauf von ng/tb/c2 als Lauf der Stufe 1: T3-Worte, symtab_ng3, --ra-alt, SR-Ton 8 (Kopf)"""
    L = copy.deepcopy(L)
    L["name"] = "t3_" + L["name"]
    L["stufe_c3"] = 1
    L["ra_alt"] = 1
    plan = [z.replace("srton=%d" % SRTON_C2, "srton=%d" % SRTON) for z in L["plan"]]
    L["plan"] = [c3cfg(c3=1, ra_alt=1)] + plan
    return kappe(L)


LAEUFE_T3 = [_t3(L) for L in c2.ALLE]
V = c1.verkehr
# LP3 Befund 5 (Kopf): MAC mit fester Quittungsart F im Raster 390/391; Anmeldung früh wie harq_14 (maccfg 0 40 60 1), DL-Stufe 1
# fest, DL-Rauschen 1,0 dB ab K 10, DL-Verkehr ab K 12. 26 Unterrahmen (SCHÄTZUNG 26 × 18,7 s = 486 s).
LAEUFE_T3.append(c2.lauf_mac("t3_befund5", ["10 0 B stufe 1 -1"] + c2.rauschen(10, dl=1.0) + V(12, (2, 60, 120, 1), None),
                             26, ["harq", "befund5"], c2cfg="harq=1 toene=1 quittung=F", maccfg="0 0 B maccfg 0 40 60 1",
                             streng=False, seed=55, cps=390, kurz=True))
LAEUFE_T3[-1]["plan"] = [c3cfg(c3=1, ra_alt=1)] + LAEUFE_T3[-1]["plan"]
LAEUFE_T3[-1].update(stufe_c3=1, ra_alt=1)


# ---------------------------------------------------------------------------------------------------- Läufe Stufe 2
def _s2_muster(name, art, plan, max_sf, fall, **kw):
    L = dict(name=name, muster=art, stufe=2, al=1, kand=-1, ue_al=-1, max_sf=max_sf, fall=fall, streng=True, stufe_c3=2,
             ra_alt=0, plan=[c3cfg(c3=1, ra_alt=0, **kw.pop("c3", {}))] + plan)
    L.update(kw)
    return kappe(L)


def _s2_mac(name, plan, max_sf, pruef, c3=None, maccfg=c2.MAC_CFG_K, **kw):
    L = c2.lauf_mac(name, plan, max_sf, pruef, maccfg=maccfg, **kw)
    L["plan"] = [c3cfg(c3=1, ra_alt=0, **(c3 or {}))] + L["plan"]
    L.update(stufe_c3=2, ra_alt=0)
    return kappe(L)


def _neustart(k, wer, pause_us=2000):
    return ["%d 10 %s neustart %d" % (k, wer, pause_us)]


LAEUFE_S2 = [
    # Stufe 2, Musterbetrieb (Plan C3.18). Zeitachsen SCHÄTZUNG nach ng/tb/c2: das UE ist nach K 8 … 16 synchron.
    _s2_muster("s2_sync", "dl", [], 40, "sync"),
    # frei: K 0 … 15 rauschfrei (Akquisition), K 16 … 39 0 dB (C3.2 Probe: 57 von 120 Fenstern mit Akquisition bei 0 dB,
    # c3.2-sync-modell.md Kernzahlen) – Freilauf ohne Verlust (halt 2 erlaubt zwei Rahmen ohne Akquisition in Folge, das trifft
    # bei 0 dB mit rund 0,53² = 28 % je Rahmenpaar: Verluste möglich, nur gezählt); K 40 … 63 −6 dB (0 von 120) – Verlust nach
    # drei Rahmen; ab K 64 wieder rauschfrei – Wiederfinden.
    _s2_muster("s2_frei", "dl", c2.rauschen(16, dl=0.0) + c2.rauschen(40, dl=-6.0) + c2.rauschen(64, dl=100.0), 84, "frei",
               c3=dict(halt=2), streng=False, seed=61),
    _s2_muster("s2_sb", "dl", ["27 40 B muster beide 2 1 -1", "27 40 U muster beide -1 -1"], 52, "sb"),
    _s2_muster("s2_sb_schwelle", "dl", c2.rauschen(24, dl=-2.4), 84, "sb_schwelle", streng=False, seed=62),
    _s2_muster("s2_aus", "beide", [], 40, "aus", kand=0, c3=dict(sb=0)),
    # ra (Plan C3.18, Musterbetrieb): das UE sendet in jedem Rahmen eine Anfrage (hnap_ng --anfrage 1, Kennung 0x5A0000 | EK,
    # TIMING_ADVANCE 0), die BS wertet jedes Paket Typ 12; mit und ohne ra_vorw, UL-Ablage 30 und 100 Hz (Kanal cfo_hz: DL +,
    # UL −; ohne LO-Nachstimmung im Prüfstand), Versatz über die Verzögerung je Richtung (17 Abtastwerte: rach_timing rund 34 +
    # Offsets, im Bereich −16 … +64; SCHÄTZUNG). 40 Unterrahmen = 5 Rahmen, das UE ist nach K 8 … 16 synchron.
    _s2_muster("s2_ra_v1", "dl", [], 40, "ra", ta=0, c3=dict(anfrage=1)),
    _s2_muster("s2_ra_v0", "dl", [], 40, "ra", ta=0, c3=dict(anfrage=1, ra_vorw=0)),
    _s2_muster("s2_ra_30", "dl", [], 40, "ra", ta=0, c3=dict(anfrage=1), cfo_hz=30.0),
    _s2_muster("s2_ra_100", "dl", [], 40, "ra", ta=0, c3=dict(anfrage=1), cfo_hz=100.0),
    _s2_muster("s2_ra_versatz", "dl", [], 40, "ra", ta=0, c3=dict(anfrage=1), delay=17.0),
    # Stufe 2, MAC (Plan C3.18 anmeldung, neustart_bs, neustart_ue). Anmeldung erwartet bis K 48 (SCHÄTZUNG: Akquisition
    # bis K 16, Systemblock einen Rahmen später, Sperre "bereit" 8, RA-Burst im nächsten SF1, Antwort binnen 2 Rahmen).
    # je drei Anmeldungen in 80 Unterrahmen: Neustart des UE bei K 30 und K 55 (SCHÄTZUNG: Wiederanmeldung in rund 20 Unterrahmen)
    _s2_mac("s2_anm_a", _neustart(30, "U") + _neustart(55, "U"), 80, ["anmeldung"], c2cfg="harq=1 toene=1", seed=71),
    _s2_mac("s2_anm_b", _neustart(30, "U") + _neustart(55, "U"), 80, ["anmeldung"], c2cfg="harq=1 toene=1", seed=72,
            delay=9.0),
    _s2_mac("s2_anm_c", _neustart(30, "U") + _neustart(55, "U"), 80, ["anmeldung"], c2cfg="harq=1 toene=1", seed=73,
            delay=13.0),
    # Neustart der BS bei K 34: die BS beginnt mit neuer Zeitbasis, das UE sieht 8 Steuerbereiche ohne Signal und erzwingt die
    # Neusuche (neusuche 8 statt 24, damit der Lauf unter 500 s bleibt), verliert die Anmeldung nach 24 Unterrahmen ohne eigenes
    # Wort (maccfg verloren 24) und meldet sich neu an (SCHÄTZUNG bis K 76).
    # C3.18 (gemessen): nach dem Neustart der BS liest das UE deren Signal im verschobenen Raster mit einem SNR der SREF von
    # −3,8 … −7,1 dB (W4 der Pakete Typ 10, K 41 … 78) – jeder Rahmen hat Steuerbereiche über −6 dB, die Folge "ohne
    # Signal" erreicht höchstens 5, die erzwungene Neusuche kommt nie. Damit der Lauf die Wiederanmeldung prüft, verliert das
    # UE die Synchronisation über den Freilauf (halt 2: Verlust nach drei Rahmen ohne Akquisition, Naht Y11).
    _s2_mac("s2_neustart_bs", _neustart(34, "B"), 84, ["neustart_bs"], c3=dict(neusuche=8, halt=2), c2cfg="harq=1 toene=1",
            maccfg="0 0 B maccfg 8 24 60 8", streng=False),
    _s2_mac("s2_neustart_ue", _neustart(36, "U"), 80, ["neustart_ue"], c2cfg="harq=1 toene=1", streng=False),
]


# ---------------------------------------------------------------------------------------------------- Läufe Stufe 3
def _s3(L):
    """C3.21: Lauf der Stufe 2 unverändert als Lauf der Stufe 3 „Abbau“ (gleiche Pläne, Grenzen und Prüfpunkte; Kompilat
    build_s3 mit -DC3_STUFE3, Modell mit stufe_c3 = 3)"""
    L = copy.deepcopy(L)
    L["name"] = "s3_" + L["name"][3:]
    L["stufe_c3"] = 3
    return L


LAEUFE_S3 = [_s3(L) for L in LAEUFE_S2]


# ---------------------------------------------------------------------------------------------------- Läufe C4 (C4.16)
# Systemprobe des Stands C4 ohne Sondierung und Gruppe, Kompilat der Stufe 3 (C3_STUFE=3). Die Schalter gehen über die
# Planzeile c3cfg (Schlüssel c4, mitteln, tau_sprung, ktx_bs, pu_mitte, fein, ul_snr_soll, ta8, pegel, nutzer; c3_glue.c) an
# die Andockschicht und die MAC wie die Optionen von hnap_ng. Geprüft wird an der Wirkung (_werte_c4), nicht gegen das
# Rahmenmodell. Zusätzliche Aktionen des Plans: U stell TA8 PEGEL, B mittel HEX, B ktx IDX hg_neu|clr|wahl, M versatz R N.
def _c4_muster(name, art, plan, max_sf, fall, c3=None, **kw):
    L = _s2_muster(name, art, plan, max_sf, fall, c3=dict(c4=1, **(c3 or {})), **kw)
    L["stufe_c3"] = 3
    return L


def _c4_ton(name, pu_mitte):
    """wie ton_sr von ng/tb/c2 (Art E, Rauschen im UL nahe der Tonschwelle 4,5 dB, seed 7) mit c4 und pu_mitte"""
    L = c2.lauf_ton(name, "E", 2, extra=c2.rauschen(0, ul=4.5), streng=False, seed=7)
    L["plan"] = [c3cfg(c3=1, ra_alt=0, c4=1, pu_mitte=pu_mitte)] + \
        [z.replace("srton=%d" % SRTON_C2, "srton=%d" % SRTON) for z in L["plan"]]
    L.update(name=name, fall="c4_pu", stufe_c3=3, ra_alt=0, vergleich="c4_pu0" if pu_mitte else None)
    return kappe(L)


C4_RAUSCH_DL = -2.5                                     # Es/N0 im DL ab K 16 nahe der Schwelle von Stufe 0 (bei −1,0 dB gemessen: 1 falscher von 213 DL-Schlitzen mit und ohne Mittelung – zu weit weg)
C4_SPRUNG_DL = 8.0                                      # Es/N0 im DL des Laufs c4_sprung (Kommentar dort)
C4_TA0 = 48                                             # Grundwert 6 Abtastwerte = --ta 6 des Prüfstands (c3_main.cpp: 2 · 3)
C4_TOP_OFF = 35                                         # RX_OFFSET_SMP = UL_OFFSET_SMP mit ng_top (ng/tb/m1 top14, einbau_m1.md §5)
C4_TA0_TOP = C4_TA0                                     # mit den Offsets 35 wie im Kernbetrieb (vorher Offsets 17: alle UL falsch)
C4_TA8 = [(0, C4_TA0_TOP), (15, C4_TA0_TOP + 1), (18, C4_TA0_TOP + 9), (21, C4_TA0_TOP + 7), (24, C4_TA0_TOP + 8),
          (27, C4_TA0_TOP)]                     # (K, Zeitvorhalt in 1/8): +1/8, +8/8, −2/8 und +1/8 über den Übertrag, −8/8
C4_PEGEL = [(0, 0), (20, 4), (28, 24), (36, 48)]                    # (K, NG_PEGEL in 0,25 dB)
C4_KTX_BS = (18, 26, 36)                                # Nutzer 18 (≥ 16: prüft den Index ng_sj_kenn[7:4]), hg_neu bei K 26, clr bei K 36
LAEUFE_C4 = [
    _c4_muster("c4_ktx_ue", "dl", c2.rauschen(16, dl=C4_RAUSCH_DL), 64, "c4_ktx_ue", c3=dict(mitteln=1), stufe=0, al=3,
               streng=False, seed=81, vergleich="c4_ktx_ue0"),
    _c4_muster("c4_ktx_ue0", "dl", c2.rauschen(16, dl=C4_RAUSCH_DL), 64, "c4_ktx_ue", c3=dict(mitteln=0), stufe=0, al=3,
               streng=False, seed=81),
    # Sprung der Epoche um +1 Abtastwert bei K 30 und zurück bei K 44 in beiden Richtungen (Aktion M versatz)
    # c4_sprung mit −2,5 dB wie c4_ktx_ue (gemessen 2026-11-29): der Wächter löst ohne Sprung schon 43-mal bis K 30 aus
    # (tau8 je Schlitz streut bei −2,5 dB über −9 … +14 Achtel; Kurzprobe C4.1 Teil G, Schätzer "w4": 3 046 von 4 500
    # Fehlauslösungen bei −2 dB) – m kommt nie über 5. Der Lauf prüft den Wächter deshalb bei C4_SPRUNG_DL (Probe Teil G:
    # 60 von 4 500 bei 8 dB); offen für C4.2: tau_sprung bzw. der Schätzer des Wächters an der Schwelle von Stufe 0.
    _c4_muster("c4_sprung", "dl", c2.rauschen(16, dl=C4_SPRUNG_DL) + ["30 0 M versatz 0 1", "30 0 M versatz 1 1",
                                                                     "44 0 M versatz 0 0", "44 0 M versatz 1 0"], 64,
               "c4_sprung", c3=dict(mitteln=1, tau_sprung=4), stufe=0, al=3, streng=False, seed=81, sprung_k=(30, 44)),
    _c4_muster("c4_ktx_bs", "ul", ["2 0 B mittel %x" % (1 << C4_KTX_BS[0]), "2 0 B ktx %d wahl" % C4_KTX_BS[0],
                                   "%d 0 B ktx %d hg_neu" % (C4_KTX_BS[1], C4_KTX_BS[0]),
                                   "%d 0 B ktx %d clr" % (C4_KTX_BS[2], C4_KTX_BS[0])], 48, "c4_ktx_bs",
               c3=dict(ktx_bs=1, nutzer=C4_KTX_BS[0]), stufe=0),
    _c4_ton("c4_pu", 1),
    _c4_ton("c4_pu0", 0),
    _c4_muster("c4_ta8", "beide", ["%d 0 U stell %d 0" % (k, t) for k, t in C4_TA8[1:]], 31, "c4_ta8", c3=dict(ta8=C4_TA0_TOP),
               top=1, cps=390),                         # Raster des Geräts: bei cps 160 lief die TX-FIFO mit ta_frac 7 leer                                  # mit ng_top: nur dort wirkt der Bruchteil ta_frac (TX-FIFO)
    _c4_muster("c4_pegel", "beide", ["%d 0 U stell %d %d" % (k, C4_TA0, p) for k, p in C4_PEGEL[1:]], 44, "c4_pegel",
               c3=dict(ta8=C4_TA0)),
]
# MAC mit feiner Nachführung: UL mit Rauschen 30 dB, Soll des UL-SNR 26 dB (am Gerät 26), Verkehr in beiden Richtungen
_L = _s2_mac("c4_fein", c2.rauschen(0, ul=30.0) + V(26, (1, 60, 300, 2), (1, 60, 300, 2)) + V(62, None, None), 72, [],
             c3=dict(c4=1, fein=1, ul_snr_soll=26), c2cfg="harq=1 toene=1", seed=91)
_L.update(stufe_c3=3, fall="c4_fein", top=1, snr=30.0)   # ohne Rauschen hängt das gemessene UL-SNR nicht am Pegel: die
#                                                        Regelung lief bis zum Anschlag 31,75 dB (gemessen)
             # mit ng_top: nur dort wirkt der Bruchteil (Rauschen wirkt dort nicht)
LAEUFE_C4.append(_L)


# C4b (Zusammenbau Sondierung/Gruppe): MAC mit --fein wie c4_fein (ng_top, UL-Rauschen 30 dB, Soll 26 dB), dazu --sond 8 an
# beiden Seiten. c4_sond: UE ohne Verkehr, --gruppe 0 (Gegenprobe: kein Wort Format G). c4_gruppe: Verkehr wie c4_fein und
# --gruppe 1; ein Wort Format G braucht nach RG3 (ngm_plan.c Kopf "C4b") eine Sondierung seit dem letzten Gruppenbefehl, darum
# eine Sondierung, hier mit P = 4 (mehr Sondierungen in der Ruhe nach dem Verkehr). Ohne Abweichung verlangt RZ2/RP2 keinen
# Schritt (gemessen: τ −4/8, SNR ≈ Soll, 0 Worte G); darum stellt das ruhende UE bei K 63 seinen Zeitvorhalt selbst um +8/8
# (Aktion U stell, wie eine Drift; ein Versatz M versatz um 1 Abtastwert ist mit ng_top bei 2,048 MS/s nur 1/8 und wirkte
# nicht). Die BS misst das an der Sondierung und stellt es über Format G zurück. Gegenprobe --sond 0: c4_fein (c4_teil5).
C4_SOND_P = 8
C4_GRUPPE_P = 4
C4_GRUPPE_VERSATZ_K = 63
C4_GRUPPE_TA8 = 53 + 8                                  # c4_fein regelt NG_TA auf 53 (gemessen), Pegel 24


def _c4_b4(name, plan, max_sf, gruppe, seed, sond=C4_SOND_P):
    L = _s2_mac(name, c2.rauschen(0, ul=30.0) + plan, max_sf, [],
                c3=dict(c4=1, fein=1, ul_snr_soll=26, sond=sond, gruppe=gruppe), c2cfg="harq=1 toene=1", seed=seed)
    L.update(stufe_c3=3, fall=name, top=1, snr=30.0)
    return L


LAEUFE_C4.append(_c4_b4("c4_sond", [], 76, 0, 92))
LAEUFE_C4.append(_c4_b4("c4_gruppe", V(26, (1, 60, 300, 2), (1, 60, 300, 2)) + V(62, None, None) +
                        ["%d 0 U stell %d 24" % (C4_GRUPPE_VERSATZ_K, C4_GRUPPE_TA8)], 76, 1, 91, sond=C4_GRUPPE_P))


# C4m (Anmeldung mit leisem Beginn, --ra-leise 1 am UE; ngm_ue.c ra_pegel_stellen): MAC mit --fein wie c4_fein (ng_top, Soll des
# UL-SNR 26 dB). Der Prüfstand hat den Rahmenregler von hnap_ng nicht (pl_ngue_rp5), also keine grobe Stufe: die leise Anfrage
# (NGM_RA_LEISE_DB = 36 dB) geht mit NG_PEGEL 127 = 31,75 dB hinaus, die BS rechnet trotzdem mit 36 dB.
#   c4_leise_fern: SNR 20 dB – die leise Anfrage (−11,75 dB) geht unter, die zweite mit voller Leistung meldet an,
#                  Anfangsdämpfung 0 (20 dB liegt unter dem Soll).
#   c4_leise_nah:  SNR 50 dB – schon die leise Anfrage (18,25 dB) meldet an; Anfangsdämpfung 36 + SNR − 26 ≈ 28 dB, danach
#                  Verkehr wie c4_fein. Gemessen 2026-12-02: Anfrage K 32, Antwort mit 30 dB, am Laufende 26 dB.
# Die Läufe enden nach kappe() bei K 72: fern meldet sich mit der zweiten Anfrage bei K 56 an (leise K 32, drei Rahmen später).
C4_LEISE_DIG_DB = 31.75                                 # NG_PEGEL 127 (pl_write_stell begrenzt auf 127)
C4_LEISE_LAUT = 6.28e7                                  # mittlere Leistung der vollen Anfrage im Sendestrom des UE (gemessen
#                                                         2026-12-02 in c4_leise_fern: 62 817 415; Datenbursts ohne Dämpfung 6,41e7)


def _c4_leise(name, snr, plan, seed, vergleich=None):
    L = _s2_mac(name, c2.rauschen(0, ul=30.0) + plan, 72, [], c3=dict(c4=1, fein=1, ul_snr_soll=26, ra_leise=1),
                c2cfg="harq=1 toene=1", seed=seed)
    L.update(stufe_c3=3, fall="c4_leise", top=1, snr=snr, vergleich=vergleich)
    return L


LAEUFE_C4.append(_c4_leise("c4_leise_fern", 20.0, [], 93))
LAEUFE_C4.append(_c4_leise("c4_leise_nah", 50.0, V(40, (1, 60, 300, 2), (1, 60, 300, 2)) + V(62, None, None), 94,
                           vergleich="c4_leise_fern"))
ALLE = LAEUFE_T3 + LAEUFE_S2 + LAEUFE_S3 + LAEUFE_C4
TEILE = {
    "t3_teil1": ["t3_ton_e", "t3_ton_b"], "t3_teil2": ["t3_ton_f", "t3_aus"], "t3_teil3": ["t3_ton_sr", "t3_harq_dl"],
    "t3_teil4": ["t3_harq_ul", "t3_sr"], "t3_teil5": ["t3_st90", "t3_wortschwelle"], "t3_teil6": ["t3_zwang", "t3_rauschsprung"],
    "t3_teil7": ["t3_harq_14", "t3_ton_e_390"], "t3_teil8": ["t3_befund5"],
    "s2_teil1": ["s2_sync", "s2_aus"], "s2_teil2": ["s2_frei", "s2_sb"], "s2_teil3": ["s2_sb_schwelle", "s2_ra_30"],
    "s2_teil4": ["s2_ra_v1", "s2_ra_v0"], "s2_teil5": ["s2_ra_100", "s2_ra_versatz"], "s2_teil6": ["s2_anm_a", "s2_anm_b"],
    "s2_teil7": ["s2_anm_c"], "s2_teil8": ["s2_neustart_bs", "s2_neustart_ue"],
}
TEILE.update({"s3" + t[2:]: ["s3" + n[2:] for n in v] for t, v in list(TEILE.items()) if t.startswith("s2_")})
# C4.16 (C3_STUFE=3); c4_teil2 liest für c4_sprung die Mitschrift von c4_ktx_ue aus c4_teil1
TEILE.update({"c4_teil1": ["c4_ktx_ue", "c4_ktx_ue0"], "c4_teil2": ["c4_sprung", "c4_ktx_bs"], "c4_teil3": ["c4_pu", "c4_pu0"],
              "c4_teil4": ["c4_ta8", "c4_pegel"], "c4_teil5": ["c4_fein"],
              "c4_teil6": ["c4_sond", "c4_gruppe"],           # C4b; die Gegenprobe liest die Mitschrift von c4_fein (c4_teil5)
              "c4_teil7": ["c4_leise_fern", "c4_leise_nah"]})  # C4m


def lauf(name):
    for L in ALLE:
        if L["name"] == name:
            return L
    return None


def dauer_s(L):
    """SCHÄTZUNG der Simulationszeit (Kopf, SEK_SF)"""
    return L["max_sf"] * SEK_SF[("mac" if L.get("scen") == "mac" else "muster", 390 if L.get("cps") == 390 else 128)]


# ---------------------------------------------------------------------------------------------------- Simulation
def sim_einer(arg):
    L, vtb, lauf_dir = arg
    if L.get("top") and not L.get("mut"):                # der Mutant bringt sein eigenes Kompilat mit ng_top mit
        vtb = os.path.join(OBJ_TOP, "Vtb")                # C4.16: Kompilat mit ng_top (schritt_bau_top)
    os.makedirs(lauf_dir, exist_ok=True)
    pre = os.path.join(lauf_dir, L["name"])
    prog = os.path.join(os.path.dirname(vtb), L["vtb"]) if L.get("vtb") else vtb
    a = [prog, "romdir=" + os.path.join(os.path.dirname(vtb), "rom"), "out=" + pre, "scen=" + L.get("scen", "muster")]
    with open(pre + ".plan", "w") as f:
        f.write("# K SYM WER AKTION ARGUMENTE (c3_glue.c)\n" + "\n".join(L["plan"]) + "\n")
    a.append("plan=" + pre + ".plan")
    for k in ("muster", "stufe", "al", "kand", "ue_al", "ue_kand", "ek", "ta", "max_sf", "cps", "seed", "delay", "cfo_hz"):
        if k in L:
            a.append("%s=%s" % (k, L[k]))
    if L.get("top"):                                     # C4.16: Laufzeit Ratenwandler 18 + Sendetiefpass 17 (ng/tb/m1 top14)
        a += ["rx_off=%d" % C4_TOP_OFF, "ul_off=%d" % C4_TOP_OFF]
        if "snr" in L:                                   # C4.16: Rauschen im Kanalmodell (mit ng_top wirkt M kanal nicht)
            a.append("snr=%s" % L["snr"])
    rc, aus, sek = c1.lauf_cmd(a, pre + ".stdout", timeout=900)
    return L["name"], rc, sek


# ---------------------------------------------------------------------------------------------------- Modell (C3.4)
def regs_c3(L):
    """Einstellung von C3 für das Rahmenmodell (ENTSCHEIDUNG (2) im Kopf: Vorschlag an C3.4, eine Stelle zum Angleichen)"""
    return dict(c3=1, stufe_c3=L.get("stufe_c3", 1), kode="T3", tafel="ng3" if L.get("ra_alt", 1) else "ng4",
                ra_alt=L.get("ra_alt", 1), srton=SRTON)


def modell_c3(L, M, pre, merke, Z):
    """K4: Pakete beider Seiten (c2.modell_c2) und Sendestrom (c2.sende_modell) gegen das Rahmenmodell MIT C3-Teil (C3.4).
    Die Registerstände von run_c2 werden um regs_c3 ergänzt; die Verlustliste trägt Typ 11/12 unter "sb"/"ra" (Kopf, (3))."""
    try:
        import rahmen_fest_rx as rx
        import rahmen_fest as rf
    except Exception as e:                               # noqa: BLE001
        merke("K4", "Modelle rahmen_fest_rx/rahmen_fest ladbar", False, "%s: %s" % (type(e).__name__, e))
        return
    if not getattr(rx, "C3", False) or not getattr(rf, "C3", False):
        merke("K4", "Rahmenmodell mit C3-Teil (rahmen_fest_rx.C3 und rahmen_fest.C3, Arbeitspaket C3.4: T3-Worte, Stufe 1 als "
              "eigener Schalter, Systemblock, Anfrage)", False, "rahmen_fest_rx.C3 = %s, rahmen_fest.C3 = %s" % (
                  getattr(rx, "C3", None), getattr(rf, "C3", None)))
        return
    orig = c2.register_c2

    # C3.18: NG_SYNC (0x154) und SYNC_THR (0x07C) je Seite aus den Schreibzugriffen (Zeile W, letztes Feld t_abs der Instanz)
    # ans Modell. SYNC_THR schaltet das UE seit dem C3-Nachtrag um (S3: nach der Akquisition 0x28F64000, nach dem Verlust
    # 0x5C297D71); rahmen_fest_rx._Sucher nimmt nur einen festen Wert – hier gilt je Suche der Wert, der bei ihrem
    # Startindex im Register stand (die Andockschicht schreibt binnen eines Abtastwerts nach AKQ3/VERL3, vor dem nächsten
    # Suchstart).
    def w_verlauf(inst, adr):
        return sorted((int(z[8]), int(z[3], 16)) for z in M.get("W", []) if z[1] == str(inst) and int(z[2], 16) == adr
                      and len(z) > 8)

    class ThrVerlauf(int):
        verlauf = ()

    def thr_reg(inst):
        v = w_verlauf(inst, 0x07C)
        if not v:
            return None
        anfang = [w for t, w in v if t <= 0]
        x = ThrVerlauf(anfang[-1] if anfang else rx.SYNC_THR_RESET)
        x.verlauf = v
        return x

    class SucherC3(rx._Sucher):
        def __init__(self, i, q, thr_reg=rx.SYNC_THR_RESET):
            super().__init__(i, q, thr_reg)
            self.verlauf = list(getattr(thr_reg, "verlauf", ()))

        def suche(self, start_n, lim_n, t_ende):
            if self.verlauf:
                from hnap_fxp import sync as fsync
                w = [x for t, x in self.verlauf if t <= start_n]
                if w:
                    cd, cs = w[-1] & 0xFFFF, (w[-1] >> 16) & 0xFFFF
                    self.fe.sync.thr_det = fsync.THR_DET if cd == 32113 else rx.math.isqrt(cd << 26)
                    self.fe.sync.thr_sync = fsync.THR_SYNC if cs == 23593 else rx.math.isqrt(cs << 26)
            return super().suche(start_n, lim_n, t_ende)

    def register(M_, rx_):
        regs_ue, regs_bs = orig(M_, rx_)
        for inst, r in ((1, regs_ue), (0, regs_bs)):
            r.update(regs_c3(L))
            if L.get("stufe_c3", 1) >= 2:
                ns = w_verlauf(inst, 0x154)
                if ns:
                    r["ng_sync"] = ns
                th = thr_reg(inst)
                if th is not None:
                    r["sync_thr"] = th
                # Meldeverzug V des Suchendes (rahmen_fest_rx Kopf "Stufe 2": Schätzung ⌈1707/cps⌉ = 14 im Raster 128).
                # Gemessen in s2_frei: VERL3 bei t_abs 213213, letzte Auswertung der begrenzten Suche 213204 -> V = 9;
                # die freie Suche danach beginnt bei 213276 (Raster der SEEK-Detektion SY kind 1 bei 282652). V bestimmt
                # nur diesen Startindex (Kopf "Grenze des eigenen Detektors").
                if L.get("cps", 128) == 128:
                    r["sync_verzug"] = 9
            v = r.get("verlust", {})
            for p in c1.pakete(M_, inst):
                if p["c"] and p["type"] in (11, 12) and c1.w5(p)["verloren"]:
                    v.pop((p["frame"], p["sf"], p["slot"]), None)
                    v[(p["frame"], p["sf"], "sb" if p["type"] == 11 else "ra")] = c1.w5(p)["verloren"]
            r["verlust"] = v
        return regs_ue, regs_bs
    c2.register_c2 = register
    sucher_orig = rx._Sucher
    rx._Sucher = SucherC3
    # C3.18: die BS-Gruppe "Daten" von run_c2 nimmt das Soll aus c_daten (nur Datenpakete); die Pakete Typ 12 (Anfrage) stehen
    # nur in der gemischten Folge c. Sie kommen als eigener Erzeuger dazu (gleiche_folge_c3 vergleicht sie für sich).
    bs_orig = rx.bs_empfang

    def bs_empfang(*a, **k):
        r = bs_orig(*a, **k)
        if "c_daten" in r:
            blk = [p for p in r.get("c", []) if ((p["worte"][0] >> 20) & 15) in (11, 12)]
            r["c_daten"] = list(r["c_daten"]) + [p for p in blk if p not in r["c_daten"]]
        return r
    rx.bs_empfang = bs_empfang
    # C3.16: mit c3 = 1 schreibt die Andockschicht BS_SYNCINFO (0x088) nicht mehr (pl_common.c, c3_naht.md §12 "Start");
    # das Register behält seinen Resetwert 0 (ng_axil_regs.v, HNAP_BS_SYNCINFO_RESET). c2.sende_modell nimmt ohne
    # Schreibzugriff 0x8080 an (Stand C2 schrieb immer) – hier ohne Schreibzugriff den Resetwert ans Modell geben.
    si_geschrieben = any(adr == 0x088 for _, adr, _, _, _ in c2._schreibzugriffe(M, 0))
    rahmen_orig = rf.rahmen
    # C3.18: c2.sende_modell nimmt Töne an, außer im Lauf "aus" (ng/tb/c2: nur dort ton_en = 0). Die Musterläufe der Stufe 2
    # fahren mit NG_CFG 0x312 (ton_en = NG_CFG[6] = 0, c3_register) – das Modell bekommt ton_en aus dem letzten
    # Schreibzugriff des UE auf NG_CFG (0x150), wie ng_core es seit Stufe 2 ohne Verundung an ng_tx_top gibt.
    cfg_ue = [v for _, adr, v, _, _ in c2._schreibzugriffe(M, 1) if adr == 0x150]
    ton_ue = (cfg_ue[-1] >> 6) & 1 if cfg_ue else None

    # C3.18: c2.sende_modell kennt die Schalter des C3-Teils nicht. Ab Stufe 2 bekommt das Modell c3, stufe_c3 und
    # tafel = "ng4" (regs_c3), die BS je Rahmen den Systemblock teil[K]["sb"] (SW_TAB<p>[12] valid, [31:24] l, Ring im TXMEM
    # der Parität p, Schlitz 2 ab Byte 448; rahmen_fest Kopf "Systemblock") und das UE je RA-Burst ra3[K] (l = 0x084[6:0],
    # Ring im TXMEM Parität 0, Schlitz 3 ab Byte 448; Kopf "Anfrage"), beides aus den Schreibzugriffen wie c2._tx_teile.
    def sb_teile():
        reg, mem, aus = {}, {}, {}
        for _, adr, v, kcur, _ in c2._schreibzugriffe(M, 0):
            if 0x2000 <= adr < 0x3000:
                o = adr - 0x2000
                m = mem.setdefault((o // 0x800, (o % 0x800) // 0x200), bytearray(512))
                m[o % 0x200:o % 0x200 + 4] = v.to_bytes(4, "little")
                continue
            reg[adr] = v
            if adr != 0x0AC:
                continue
            for p in (0, 1):
                if not (v >> p) & 1:
                    continue
                K = kcur + 1
                if K & 1 != p:
                    K += 1
                w = reg.get(0x1B0 + 4 * p, 0)
                aus[K] = dict(valid=(w >> 12) & 1, l=(w >> 24) & 0xFF,
                              ring=list(mem.get((p, 2), bytearray(512))[448:512]))
        return aus

    def ra3_ue(ra):
        ws1 = c2._schreibzugriffe(M, 1)
        aus = {}
        for z in M.get("RADONE", []):
            if z[1] != "1":
                continue
            fr = int(z[2])
            fr = fr - 65536 if fr >= 32768 else fr
            K = fr * 8 + int(z[3])
            if K not in ra:
                continue
            mem, r84 = bytearray(512), 0
            for t, adr, v, _, _ in ws1:
                if t > z[0]:
                    break
                if 0x2600 <= adr < 0x2800:
                    mem[adr - 0x2600:adr - 0x2600 + 4] = v.to_bytes(4, "little")
                elif adr == 0x084 and v:
                    r84 = v
            aus[K] = dict(l=r84 & 0x7F, ring=list(mem[448:512]))
        return aus

    def rahmen(sz, *a, **k):
        if sz.get("rolle") == "bs" and not si_geschrieben:
            sz = dict(sz, syncinfo=0)
        if L.get("stufe_c3", 1) >= 2:
            sz = dict(sz, **{x: y for x, y in regs_c3(L).items() if x in ("c3", "stufe_c3", "tafel")})
            if sz.get("rolle") == "ue" and ton_ue is not None:
                sz["ton_en"] = ton_ue
            if sz.get("rolle") == "bs":
                sb = sb_teile()
                teil = {K: (dict(t, sb=sb[K]) if K in sb and K % 8 == 0 else t) for K, t in sz.get("teil", {}).items()}
                sz["teil"] = teil
            if sz.get("rolle") == "ue" and sz.get("ra"):
                sz["ra3"] = ra3_ue(sz["ra"])
                sz["ra"] = {}
        return rahmen_orig(sz, *a, **k)
    rf.rahmen = rahmen
    try:
        # C3.18: im Muster "dl" sendet das UE ohne Töne (NG_CFG 0x312) nichts, das an der BS ein Paket 0xA7 ergibt; den
        # Bezugsschlitz, der in C2 an der BS immer Datenpakete lieferte, gibt es ab Stufe 2 nicht mehr (ng_slotctl). Dann
        # ist "kein Paket, Modell auch keins" richtig (run_c2 erlaubt das leere Ergebnis nur für Töne im Lauf "aus").
        def merke_c3(k, name, ok, text):
            if (not ok and k == "K4" and name.startswith("BS: Pakete 0xA7") and L.get("stufe_c3", 1) >= 2 and
                    L.get("muster") == "dl" and ton_ue == 0 and text.startswith("0 Pakete 0xA7 (0 Soll)")):
                ok, text = True, text + " (Muster dl ohne Töne: an der BS leer, wie das Modell)"
            return merke(k, name, ok, text)
        # c2.modell_c2/c2.sende_modell schalten ihre Tonerwartung nur über fall == "aus" ab; ab Stufe 2 gilt dafür NG_CFG[6]
        # des UE (sonst nutzen beide fall nicht)
        L_s = dict(L, fall="aus") if L.get("stufe_c3", 1) >= 2 and ton_ue == 0 else L
        # C3.18: Pakete Typ 11/12 (Systemblock, Anfrage) kommen aus einem anderen Erzeuger als die Datenpakete (Typ 0 aus
        # ng_rx_ctl); run_c2 legt sie in die Gruppe "Daten" (alle Typen außer 8 und 10). Die Paketzeiten zwischen den
        # Erzeugern schätzt das Modell nur (c3.4-rahmenmodell.md "Offen"): s2_sb gab das "nicht hörbar"-Paket Typ 11 im RTL
        # nach, im Modell vor dem Datenpaket von DL-Schlitz 2. Verglichen wird deshalb je Erzeuger: Typ 11/12 für sich.
        gf_orig = c1.gleiche_folge

        def gleiche_folge_c3(ist, soll):
            blk = lambda z: z[2:3] in ("b", "c")                         # noqa: E731  (Kopf a7b… = Typ 11, a7c… = Typ 12)
            if not any(blk(z) for z in list(ist) + list(soll)):
                return gf_orig(ist, soll)
            paare, bruch, fehl = [], None, []
            for wahl in (False, True):
                ii = [i for i, z in enumerate(ist) if blk(z) == wahl]
                jj = [j for j, z in enumerate(soll) if blk(z) == wahl]
                p, b, f = gf_orig([ist[i] for i in ii], [soll[j] for j in jj])
                paare += [(ii[a], jj[c]) for a, c in p]
                fehl += [jj[c] for c in f]
                if b is not None:
                    bruch = ii[b] if bruch is None else min(bruch, ii[b])
            return sorted(paare, key=lambda x: x[1]), bruch, sorted(fehl)
        c1.gleiche_folge = gleiche_folge_c3
        try:
            c2.modell_c2(L_s, M, pre, merke_c3, Z)
        finally:
            c1.gleiche_folge = gf_orig
        c2.sende_modell(L_s, M, pre, merke, Z)
    finally:
        c2.register_c2 = orig
        rx._Sucher = sucher_orig
        rx.bs_empfang = bs_orig
        rf.rahmen = rahmen_orig


# ---------------------------------------------------------------------------------------------------- Auswertung
def werte_lauf(L):
    P, Z = [], dict(name=L["name"])

    def merke(k, text, ok, wert=""):
        P.append((k, "%s: %s" % (L["name"], text), bool(ok), str(wert)))
    try:
        _werte(L, merke, Z)
    except Exception as e:                               # noqa: BLE001  (ein Auswertefehler ist ein nicht bestandener Prüfpunkt)
        import traceback
        merke("K2", "Auswertung ohne Ausnahme", False, "%s: %s | %s" % (type(e).__name__, e,
                                                                       " / ".join(traceback.format_exc().splitlines()[-6:])))
    return L["name"], P, Z


def frist_y1(M, merke, Z, cps):
    """K6 Y1 (C3-Naht §11, Plan §1.3 Nr. 1 mit T3): sw_fertig nach dem Ende von DL 3 wie run_c1 (Zeilen NGF Form 1, SWF) und die
    Zeit des Dekoders je Auftrag (TVJ … TVL gegen 36·K + 104)"""
    cps_ex = 390.625 if cps == 390 else 128.0
    ngf = [(int(z[0]), int(z[2]), int(z[3]), int(z[4]), int(z[5]), int(z[6])) for z in M.get("NGF", []) if z[1] == "1"]
    swf = [(int(z[0]), int(z[2]), int(z[3])) for z in M.get("SWF", []) if z[1] == "1"]
    f1 = [j for j in ngf if j[1] == 1]
    d_sw, j = [], 0
    for cyc_f, ta_f, ph_f in swf:                        # wie ng/tb/c1/run_c1.py:1068-1075
        while j + 1 < len(f1) and f1[j + 1][0] < cyc_f:
            j += 1
        if not f1 or f1[j][0] > cyc_f:
            continue
        cyc_a, _, _, n0, ta_a, ph_a = f1[j]
        d_sw.append(cyc_f - (cyc_a - ph_a + (n0 + 136 - ta_a) * cps_ex))
    Z["y1_sw_fertig_takte"] = (round(min(d_sw)), round(max(d_sw)), len(d_sw)) if d_sw else None
    frist = DL3_FRIST_128 if cps != 390 else None
    merke("K6", "Y1 mit T3: sw_fertig nach dem Ende von DL 3 vor dem Auftrag D0 (Raster 128: Frist 14 048 Takte, an der "
          "Zeitvorgabe des Dekoders erwartet 9 014; Raster 390/391 nur gemessen)", len(d_sw) > 4 and
          (frist is None or max(d_sw) <= frist), "sw_fertig %s … %s Takte nach Ende DL 3 (%d Steuerbereiche; Naht Y1: %d)" % (
              round(min(d_sw)) if d_sw else "-", round(max(d_sw)) if d_sw else "-", len(d_sw), DL3_VORGABE_128))
    tv = {}
    for z in M.get("TVL", []):
        tv.setdefault(int(z[2]), []).append(int(z[3]))
    Z["tbv_takte"] = {k: (min(v), max(v), len(v)) for k, v in sorted(tv.items())}
    zu_lang = {k: max(v) for k, v in tv.items() if k in TBV_VORGABE and max(v) > TBV_VORGABE[k]}
    merke("K6", "ng_tbv: jeder Auftrag von der Annahme bis tv_out_last in höchstens 36·K + 104 Takten (1 400 / 2 408 / 1 328; "
          "C3-Naht §5.2) und nur K = 36, 64, 34", bool(tv) and not zu_lang and set(tv) <= set(TBV_VORGABE),
          "je K (min, max, Zahl) %s; über der Vorgabe %s" % (Z["tbv_takte"], zu_lang or "keiner"))


def c3_register(L, M, merke, Z, REG):
    """K5: Stand C3 im Kern und die Einstellung der Software"""
    stufe1 = L.get("ra_alt", 1)
    soll_cfg = 0x312 if L.get("fall") in ("aus", "sync", "frei", "sb", "sb_schwelle", "ra") else (0x352 if L.get("fall") == "ton"
                                                                                           else 0x372)
    ver, feat = REG.get((0, 0x004), 0), REG.get((0, 0x008), 0)
    merke("K5", "NG_CFG beider Seiten wie eingestellt (Musterbetrieb 0x312, mit Tönen 0x352, MAC 0x372), VERSION >= 5.0, "
          "FEATURES[10]", REG.get((0, 0x150)) == soll_cfg and REG.get((1, 0x150)) == soll_cfg and (ver >> 16) >= 5 and
          (feat >> 10) & 1 == 1, "NG_CFG BS/UE 0x%03x/0x%03x, VERSION 0x%08x, FEATURES 0x%x" % (
              REG.get((0, 0x150), 0), REG.get((1, 0x150), 0), ver, feat))
    st = {int(z[1]): c1.kv(z[2:]) for z in M.get("SYMTAB", [])}
    tafel = "ng3" if stufe1 else "ng4"
    merke("K5", "Symboltafel im PL = geladene Tafel (%s)" % tafel, all(
        st.get(i, {}).get("diff") == "0" and st.get(i, {}).get("tafel") == tafel for i in (0, 1)), str(st))
    rl = [int(z[5]) for z in M.get("BSSB", []) if z[2] == "1"]
    sw_tab = [int(z[3], 16) for z in M.get("W", []) if z[1] == "0" and int(z[2], 16) in (0x1B0, 0x1B4)]
    rl_reg = sorted({(w >> 16) & 0x7F for w in sw_tab if w & 0xFFF})
    merke("K5", "Steuerworte im Kode T3: jeder Plan mit COMMIT nennt Ringlänge 108, jedes SW_TAB mit Worten ring_l = 108",
          bool(rl) and set(rl) == {108} and rl_reg in ([108], []), "Pläne %d, Ringlängen %s; SW_TAB ring_l %s" % (
              len(rl), sorted(set(rl)), rl_reg))
    ng_sync = REG.get((1, 0x154))
    merke("K5", "NG_SYNC beider Seiten wie eingestellt (Vorgabe 0x0001_0410)", ng_sync is not None and
          REG.get((0, 0x154)) == ng_sync, "BS 0x%08x UE 0x%08x" % (REG.get((0, 0x154), 0), ng_sync or 0))


def c3_systemblock(L, M, merke, Z, C3S):
    """K11: Systemblock (Stufe 2) und Zeilen "[BS|UE] C3 …" """
    b3, u3 = C3S.get(0, {}), C3S.get(1, {})
    Z["c3"] = dict(bs={k: b3.get(k) for k in ("sb_geplant", "sb_gesendet", "ra_pakete", "ra_gueltig", "ra_timing_min",
                                               "ra_timing_max", "ra_kennung_fremd")},
                   ue={k: u3.get(k) for k in ("sb_pakete", "sb_gueltig", "sb_falsch", "sb_verloren", "sb_nicht_hoerbar",
                                               "sb_abweichend", "neusuche", "anfragen")})
    zeilen = [" ".join(z[2:]) for z in M.get("C3ZEILE", [])]
    merke("K11", "Zeilen \"[BS] C3 …\" und \"[UE] C3 …\" am Laufende vorhanden (Formate im Kopf von phy_ng_bs.c/phy_ng_ue.c)",
          any(z.startswith("[BS] C3 ") for z in zeilen) and any(z.startswith("[UE] C3 ") for z in zeilen),
          " | ".join(z[:300] for z in zeilen))
    if L.get("ra_alt", 1):
        merke("K11", "Stufe 1 (--ra-alt): kein Systemblock geplant, kein Paket Typ 11 oder 12",
              c2.zahl(b3, "sb_geplant") == 0 and c2.zahl(u3, "sb_pakete") == 0 and c2.zahl(b3, "ra_pakete") == 0,
              "BS sb_geplant %s ra_pakete %s, UE sb_pakete %s" % (b3.get("sb_geplant"), b3.get("ra_pakete"), u3.get("sb_pakete")))
        return
    rahmen = L["max_sf"] // 8
    sb_plan = [z for z in M.get("BSSB", []) if z[3] == "1"]
    if c3cfg_schluessel(L).get("sb") == "0":
        # Lauf ohne Systemblock (c3cfg sb=0, z. B. s2_aus): dann darf keiner geplant oder gesendet werden
        merke("K11", "BS: ohne Systemblock (sb = 0) kein Plan mit Systemblock und kein SBTX",
              not sb_plan and not M.get("SBTX"), "Pläne mit Systemblock %d, SBTX %d" % (len(sb_plan),
                                                                                         len(M.get("SBTX", []))))
    else:
        merke("K11", "BS: ein Systemblock je Rahmen (Pläne mit K mod 8 = 0, alle mit COMMIT) und SBTX je gesendetem",
              len(sb_plan) >= rahmen - 1 and all(z[2] == "1" for z in sb_plan) and
              len(M.get("SBTX", [])) >= len(sb_plan) - 2, "Pläne mit Systemblock %d (Rahmen %d), SBTX %d" % (
                  len(sb_plan), rahmen, len(M.get("SBTX", []))))
    if L.get("fall") in ("sync", "sb", "aus") or "anmeldung" in L.get("pruef", []):
        g, f = c2.zahl(u3, "sb_gueltig"), c2.zahl(u3, "sb_falsch")
        # C3.18: die Zähler des UE (C3STAT) laufen ab dem letzten Start seiner Software (SWSTART 1 … kk=K nach Neustart)
        kk = [int(z[-1].split("=")[1]) for z in M.get("SWSTART", []) if z[1] == "1" and z[-1].startswith("kk=")]
        rahmen_ue = (L["max_sf"] - max(kk)) // 8 if kk else rahmen
        merke("K11", "UE ohne Rauschen: jeder gelesene Systemblock gültig, Inhalt wie gesendet (Zelle, Rahmenfolge)",
              ((g >= rahmen_ue - 4 and g >= 1) or L.get("fall") == "aus") and f == 0 and c2.zahl(u3, "sb_abweichend") == 0,
              "gültig %d, falsch %d, abweichend %s, verloren %s, nicht hörbar %s" % (g, f, u3.get("sb_abweichend"),
                                                                                    u3.get("sb_verloren"),
                                                                                    u3.get("sb_nicht_hoerbar")))
    if L.get("fall") == "sb":
        merke("K11", "UE mit U1 in UL-SF0 (Muster beide): Pakete Typ 11 \"nicht hörbar\" (W5.verloren 5), ohne Auftrag",
              c2.zahl(u3, "sb_nicht_hoerbar") >= 1, "nicht hörbar %s" % u3.get("sb_nicht_hoerbar"))
    if L.get("fall") == "ra":
        n_ra, g_ra = c2.zahl(b3, "ra_pakete"), c2.zahl(b3, "ra_gueltig")
        rt = (c2.zahl(b3, "ra_timing_min", -999), c2.zahl(b3, "ra_timing_max", 999))
        merke("K11", "ra: das UE sendet je Rahmen eine Anfrage, die BS liefert je Anfrage ein Paket Typ 12, alle gültig mit der "
              "Kennung des Musters, rach_timing im Bereich −16 … +64 und höchstens 2 Abtastwerte Spanne",
              c2.zahl(u3, "anfragen") >= rahmen - 3 and n_ra >= c2.zahl(u3, "anfragen") - 2 and g_ra == n_ra and
              c2.zahl(b3, "ra_kennung_fremd") == 0 and -16 <= rt[0] <= rt[1] <= 64 and rt[1] - rt[0] <= 2,
              "UE Anfragen %s; BS Typ 12 %d (gültig %d, falsch %s, verloren %s, Kennung fremd %s), rach_timing %d … %d" % (
                  u3.get("anfragen"), n_ra, g_ra, b3.get("ra_falsch"), b3.get("ra_verloren"), b3.get("ra_kennung_fremd"), rt[0],
                  rt[1]))


def c3_sync(L, M, merke, Z):
    """K11: Synchronisation der Stufe 2 aus den Abgriffen (EPO3, AKQ3, VERL3, CSY, ST3)"""
    if L.get("stufe_c3", 1) < 2:
        return
    akq = [int(z[2]) for z in M.get("AKQ3", []) if z[1] == "1"]
    verl = [int(z[2]) for z in M.get("VERL3", []) if z[1] == "1"]
    csy = [int(z[2], 16) for z in M.get("CSY", []) if z[1] == "1"]
    bits = [sum(1 for c in csy if (c >> b) & 1) for b in range(5)]
    Z["sync"] = dict(akquisitionen=len(akq), verluste=len(verl), cnt_sy=bits, epochen=len(M.get("EPO3", [])))
    fall = L.get("fall")
    if fall in ("sync", "sb", "aus", "ra") or L.get("scen") == "mac" and "neustart_bs" not in L.get("pruef", []):
        merke("K11", "ohne Störung: je Rahmen eine angenommene Akquisition, kein Verlust, keine verworfene Akquisition",
              len(akq) >= L["max_sf"] // 8 - 3 and not verl and bits[1] == 0 and bits[2] == 0,
              "Akquisitionen %d, Verluste %d, cnt_sy frei/abgel/verlust/det/s1 %s" % (len(akq), len(verl), bits))
    if fall == "frei":
        merke("K11", "frei: Rahmen ohne Akquisition im Freilauf gezählt, Verlust bei −6 dB, danach wiedergefunden",
              bits[0] > 0 and bits[2] >= 1 and akq and verl and max(akq) > max(verl),
              "cnt_sy %s, Akquisitionen %d (letzte t_abs %s), Verluste %d (letzter %s)" % (
                  bits, len(akq), max(akq) if akq else "-", len(verl), max(verl) if verl else "-"))


def c3_sync_thr(L, M, merke, Z, REG):
    """K11 (C3-Nachtrag, C3-Naht A1 "SYNC_THR: S3"): Zeilen SYNCTHR (c3_glue.c thr_bs/thr_ue) und REG 0x07C am Laufende.
    Fest (c3cfg sync_thr oder Stufe 1 mit dem Rücksetzwert): je Seite nur Schreibzugriffe beim Start (auch nach einem Neustart
    der Software). S3 (Stufe 2 ohne festen Wert): BS beim Start 0x28F64000; UE beim Start 0x5C297D71, nach der ersten
    Akquisition (AKQ3 nach dem Start oder nach einem Verlust) 0x28F64000, nach jedem Verlust (VERL3) wieder 0x5C297D71 – die
    Folge der Werte gleich der aus den Abgriffen gerechneten (die letzte Umschaltung darf fehlen, wenn ihre Akquisition im
    letzten Unterrahmen vor dem Laufende lag); nach der Akquisition binnen eines Unterrahmens (die erste Neusuche beginnt erst
    beim Symbol 48 des nächsten Rahmens, phy_ng_ue.c Kopf "C3-Nachtrag")."""
    sk = c3cfg_schluessel(L)
    if sk.get("c3", "1") == "0":                         # Stand C2 (c3 = 0): die Andockschicht fasst SYNC_THR nicht an
        return
    fest = int(sk.get("sync_thr", "0"), 0)
    thr = {0: [], 1: []}
    for z in M.get("SYNCTHR", []):
        thr.setdefault(int(z[1]), []).append((int(z[0]), int(z[2], 16), z[3]))
    reg = [REG.get((i, 0x07C)) for i in (0, 1)]
    Z["sync_thr"] = dict(bs=["%08x %s" % (w, g) for _, w, g in thr[0]][:8], ue=["%08x %s" % (w, g) for _, w, g in thr[1]][:24],
                         reg=["%08x" % r if r is not None else "-" for r in reg])
    if fest or L.get("ra_alt", 1):
        soll = fest or SYNC_THR_FREI
        merke("K11", "SYNC_THR fest (%s 0x%08x): je Seite nur Schreibzugriffe beim Start, am Laufende im Register" % (
              "c3cfg sync_thr" if fest else "Stufe 1: Rücksetzwert", soll),
              all(thr[i] and all(w == soll and g == "start" for _, w, g in thr[i]) for i in (0, 1)) and reg == [soll, soll],
              str(Z["sync_thr"]))
        return
    merke("K11", "SYNC_THR der BS fest 0x28F64000 (C3-Naht A1): nur beim Start geschrieben, am Laufende im Register",
          bool(thr[0]) and all(w == SYNC_THR_SYNCHRON and g == "start" for _, w, g in thr[0]) and reg[0] == SYNC_THR_SYNCHRON,
          "BS %s, REG 0x07C %s" % (Z["sync_thr"]["bs"], Z["sync_thr"]["reg"][0]))
    ev = sorted([(t, 0, "start") for t, _, g in thr[1] if g == "start"] +
                [(int(z[0]), 1, "akq") for z in M.get("AKQ3", []) if z[1] == "1"] +
                [(int(z[0]), 1, "verl") for z in M.get("VERL3", []) if z[1] == "1"])
    soll, synchron = [], False
    for t, _, art in ev:
        if art == "start":
            soll.append((t, SYNC_THR_FREI, art))
            synchron = False
        elif art == "akq" and not synchron:
            soll.append((t, SYNC_THR_SYNCHRON, art))
            synchron = True
        elif art == "verl" and synchron:
            soll.append((t, SYNC_THR_FREI, art))
            synchron = False
    ist = thr[1]
    sv, iv = [w for _, w, _ in soll], [w for _, w, _ in ist]
    takt_sf = 64 * 68 * (390.625 if L.get("cps") == 390 else 128.0)
    # die letzte Umschaltung darf nur fehlen, wenn ihre Akquisition im letzten Unterrahmen vor dem Laufende lag (Z["takte"] aus END)
    gleich = sv == iv or (len(sv) == len(iv) + 1 and sv[:-1] == iv and soll[-1][2] == "akq" and
                          soll[-1][0] > Z.get("takte", 0) - takt_sf)
    spaet = [i[0] - s[0] for s, i in zip(soll, ist) if s[2] == "akq"]
    Z["sync_thr"]["umschalt_takte_max"] = max(spaet) if spaet else None
    merke("K11", "SYNC_THR des UE mit Umschaltung S3 (C3-Naht A1): Start 0x5C297D71, nach der ersten Akquisition 0x28F64000 "
          "binnen eines Unterrahmens, nach jedem Verlust wieder 0x5C297D71 (Folge aus AKQ3/VERL3), am Laufende der zuletzt "
          "geschriebene Wert im Register",
          bool(ist) and gleich and all(0 <= d < takt_sf for d in spaet) and reg[1] == ist[-1][1],
          "Soll %s, Ist %s (Gründe %s); nach der Akquisition höchstens %s Takte (Grenze %.0f); REG 0x07C %s" % (
              ["%08x" % w for w in sv][:24], ["%08x" % w for w in iv][:24], [g for _, _, g in ist][:24],
              max(spaet) if spaet else "-", takt_sf, Z["sync_thr"]["reg"][1]))


def neustart_lauf(L):
    """Lauf mit Neustart der Software einer Seite (Planzeile "<K> <sym> B|U neustart <µs>")"""
    return any(len(z.split()) > 3 and z.split()[3] == "neustart" for z in L.get("plan", []))


def anmeldungen_ue(M):
    """Unterrahmen, in denen das UE angemeldet wurde (UEMAC Feld 3 von 0 auf 1; auch nach einem Neustart)"""
    anm = [(int(z[1]), z[3]) for z in M.get("UEMAC", [])]
    wechsel = [k for (k, a), (_, a0) in zip(anm[1:], anm[:-1]) if a == "1" and a0 == "0"]
    if anm and anm[0][1] == "1":
        wechsel = [anm[0][0]] + wechsel
    return wechsel


def c3_anfrage(L, M, merke, Z, C3S, MS):
    """K11/K7: Anmeldung über Systemblock und Anfrage (Stufe 2), Zeitlage danach in −8 … −1 Achteln (C3-Naht §2.5)"""
    if L.get("scen") != "mac" or L.get("ra_alt", 1):
        return
    b3, mb, mu = C3S.get(0, {}), MS.get(0, {}), MS.get(1, {})
    anm = [(int(z[1]), z[3]) for z in M.get("UEMAC", [])]
    wechsel = [k for (k, a), (_, a0) in zip(anm[1:], anm[:-1]) if a == "1" and a0 == "0"]
    if anm and anm[0][1] == "1":
        wechsel = [anm[0][0]] + wechsel
    Z["anmeldungen_c3"] = wechsel
    soll_anm = 3 if "anmeldung" in L.get("pruef", []) else (2 if L.get("pruef", [None])[0] in ("neustart_bs", "neustart_ue")
                                                           else 1)
    merke("K7", "Anmeldung über Systemblock und Anfrage: %d Anmeldung(en) des UE, an der BS Pakete Typ 12 gültig" % soll_anm,
          len(wechsel) >= soll_anm and c2.zahl(b3, "ra_gueltig") >= 1 and c2.zahl(mb, "anmeldungen") >= 1,
          "angemeldet bei K %s; Typ 12 gültig/falsch/verloren %s/%s/%s; MAC Anmeldungen %s, ra_crc %s, ra_fremd %s; UE ra_serien "
          "%s, ra_gesperrt %s" % (wechsel, b3.get("ra_gueltig"), b3.get("ra_falsch"), b3.get("ra_verloren"),
                                  mb.get("anmeldungen"), mb.get("ra_crc"), mb.get("ra_fremd"), mu.get("ra_serien"),
                                  mu.get("ra_gesperrt")))
    # Zeitlage der ersten UL-Pakete nach jeder Anmeldung (W3 tau der BS, 1/8 Abtastwert; C3-Naht §2.5: −8 … −1)
    pk = [p for p in c1.pakete(M, 0) if p["c"] and p["type"] == 4 and p["len"] and p["crc_ok"]]
    tau = []
    for p in pk:
        t = (p["w"][3] >> 16) & 0xFFFF
        tau.append(t - 65536 if t >= 32768 else t)
    Z["tau8_ul"] = (min(tau), max(tau), len(tau)) if tau else None
    merke("K7", "Zeitlage der UL-Pakete nach der Anmeldung in −8 … −1 Achteln (TA9 = 8·rach_timing + τ8 + 4, C3-Naht §2.5)",
          bool(tau) and min(tau) >= -8 and max(tau) <= -1, "tau8 min/max %s über %d Pakete" % (
              ("%d/%d" % (min(tau), max(tau))) if tau else "-", len(tau)))


def _werte(L, merke, Z):
    if str(L.get("fall", "")).startswith("c4_"):
        return _werte_c4(L, merke, Z)                    # C4.16: eigene Auswertung an der Wirkung
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = c1.lies_log(pre + ".log")
    C = {int(z[1]): {k: int(v, 16) if k == "err_or" else int(v) for k, v in c1.kv(z[2:]).items()} for z in M.get("C1STAT", [])}
    C2S = c2.kv_alle(M, "C2STAT")
    C3S = c2.kv_alle(M, "C3STAT")
    MS = c2.kv_alle(M, "MACSTAT")
    REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    fall = L.get("fall")
    cps = L.get("cps", 128)
    # ------------------------------------------------------------------ K2 Lauf und Software (wie run_c2)
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = c1.kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(c1.kv(ende[1:]).get("cycles", "0"))
    sw = {}
    for z in M.get("SWSTART", []):
        sw.setdefault(int(z[1]), int(z[3]))
    merke("K2", "Lauf endet am Soll-Unterrahmen, Software beider Seiten gestartet (pl_c3_bitstrom), Ablaufplan ohne Fehler",
          stop == "ende" and sw.get(0) == 0 and sw.get(1) == 0 and not M.get("PLANERR") and not M.get("GLUEERR") and
          not M.get("PLANOFFEN"), "stop=%s, SWSTART %s, PLANERR %d, GLUEERR %d, PLANOFFEN %d" % (
              stop, sw, len(M.get("PLANERR", [])), len(M.get("GLUEERR", [])), len(M.get("PLANOFFEN", []))))
    c3_register(L, M, merke, Z, REG)
    # ------------------------------------------------------------------ K4 Modell, K6 Fristen
    # C3.18: Läufe mit Neustart der Software (Planzeile "neustart") haben keine lückenlosen Empfangsströme (ng_rst); wie in
    # ng/tb/c1 (Festlegung C1.15, run_c1.py "if not neu: modell_c1") dort kein Vergleich mit dem Rahmenmodell, und die
    # Laufzeitzeile zählt nur ab dem letzten Start (c1.pruefe_laufzeit neu)
    neu = neustart_lauf(L)
    if not neu:
        modell_c3(L, M, pre, merke, Z)
    c1.pruefe_laufzeit(M, merke, Z, neu=neu)
    frist_y1(M, merke, Z, cps)
    # ------------------------------------------------------------------ K2 Verluste (wie run_c2: in jedem Lauf außer rauschsprung)
    pk_bs, pk_ue = [p for p in c1.pakete(M, 0) if p["c"]], [p for p in c1.pakete(M, 1) if p["c"]]
    verl_reg = [[REG.get((i, a), -1) for a in (0x188, 0x18C, 0x190, 0x194)] for i in (0, 1)]
    verl_pk = [sum(1 for p in pk if 1 <= c1.w5(p)["verloren"] <= 4) for pk in (pk_bs, pk_ue)]
    late = [REG.get((i, 0x128), -1) for i in (0, 1)]
    drop = [REG.get((i, 0x12C), -1) for i in (0, 1)]
    sat = [REG.get((i, 0x138), -1) for i in (0, 1)]
    Z["verloren"] = dict(zaehler_bs=verl_reg[0], zaehler_ue=verl_reg[1], pakete=verl_pk, cnt_late=late, cnt_commit_drop=drop,
                         cnt_tx_sat=sat)
    if "stau" not in L.get("pruef", []) and fall not in ("frei", "sb_schwelle"):
        merke("K2", "nichts provoziert: CNT_VERLOREN_* beider Seiten 0, kein Paket mit W5.verloren 1 … 4, CNT_LATE und "
              "CNT_COMMIT_DROP 0, Sender nie begrenzt (CNT_TX_SAT 0)",
              all(v == 0 for r in verl_reg for v in r) and verl_pk == [0, 0] and late == [0, 0] and drop == [0, 0] and
              sat == [0, 0], "CNT_VERLOREN BS %s UE %s, Verlustpakete %s, CNT_LATE %s, CNT_COMMIT_DROP %s, CNT_TX_SAT %s" % (
                  verl_reg[0], verl_reg[1], verl_pk, late, drop, sat))
    # ------------------------------------------------------------------ K3/K7 wie run_c2, K11 C3
    if fall == "ton":
        c2._werte_ton(L, M, merke, Z, C, C2S, pk_bs)
    elif fall == "mac":
        if not L.get("ra_alt", 1):
            c2.ANM_K = 56                                # Stufe 2: neue Anmeldung später als der alte RA-Burst (SCHÄTZUNG, Kopf)
        if neu:
            # run_c2 verlangt genau eine Anmeldung und einen Nutzer; mit Neustart des UE meldet es sich je Start neu an (die
            # Zahl prüft c3_anfrage), und die BS räumt den alten Nutzer erst nach der Frist von maccfg. Hier bleibt: die
            # erste Anmeldung bis K ANM_K, die MAC der BS zählt so viele Anmeldungen wie das UE (Wechsel in UEMAC).
            # die Zähler der BS laufen ab ihrem letzten Start: nach einem Neustart der BS zählen nur die Anmeldungen danach
            kb = [int(z[-1].split("=")[1]) for z in M.get("SWSTART", []) if z[1] == "0" and z[-1].startswith("kk=")]
            n_ue = len([k for k in anmeldungen_ue(M) if not kb or k > max(kb)])

            def merke_mac(k, name, ok, text):
                if k == "K7" and name.startswith("Anmeldung über den alten RA-Burst"):
                    import re
                    m = re.match(r"angemeldet bei K (\S+), Anmeldungen (\S+),", text)
                    ok = bool(m) and m.group(1).isdigit() and int(m.group(1)) <= c2.ANM_K and m.group(2) == str(n_ue)
                    name = "erste Anmeldung bis K %d, an der BS so viele Anmeldungen wie Anmeldungen des UE (%d; mit " \
                           "Neustart)" % (c2.ANM_K, n_ue)
                return merke(k, name, ok, text)
            c2._werte_mac(L, M, merke_mac, Z, C, C2S, REG)
        else:
            c2._werte_mac(L, M, merke, Z, C, C2S, REG)
        if "befund5" in L.get("pruef", []):
            u2 = C2S.get(1, {})
            merke("K7", "LP3 Befund 5 (Art F, AL3, Stufen 0–2 an der Schwelle, Raster 390/391): das UE sendet in jedem "
                  "Unterrahmen den Ton, den seine Prüfsummen verlangen (Tonregel abweichend 0)",
                  c2.zahl(u2, "regel_gleich") > 10 and c2.zahl(u2, "regel_abw") == 0,
                  "Tonregel gleich/abweichend/offen %s/%s/%s" % (u2.get("regel_gleich"), u2.get("regel_abw"),
                                                                u2.get("regel_offen")))
    elif fall in ("aus",):
        c2.fristen(M, merke, Z, "aus", cps)
    c3_systemblock(L, M, merke, Z, C3S)
    c3_sync(L, M, merke, Z)
    c3_sync_thr(L, M, merke, Z, REG)                     # C3-Nachtrag (Kopf)
    c3_anfrage(L, M, merke, Z, C3S, MS)
    Z["zeilen"] = [" ".join(z[2:])[:1500] for z in M.get("C1ZEILE", []) + M.get("MACZEILE", []) + M.get("C3ZEILE", [])]


# ---------------------------------------------------------------------------------------------------- Auswertung C4 (C4.16)
def _c4_lies(name, verz=None):
    """Mitschrift eines Laufs: M, C1STAT je Instanz, C4KTX-Folgen [(kk, m, cnt_ktx_neu)] je Instanz"""
    M = c1.lies_log(os.path.join(verz or LAUF, name + ".log"))
    C = {int(z[1]): {k: int(v, 16) if k == "err_or" else int(v) for k, v in c1.kv(z[2:]).items()} for z in M.get("C1STAT", [])}
    kt = {0: [], 1: []}
    for z in M.get("C4KTX", []):
        kt[int(z[1])].append((int(z[2]), (int(z[3], 16) >> 4) & 15, int(z[4])))
    return M, C, kt


def _c4_tau(M, k_ab=0, alle=False):
    """(K, tau in 1/8) der richtigen UL-Datenpakete an der BS (Typ 4, W3.tau), K = frame · 8 + sf; alle: auch mit falscher
    Prüfsumme (die Zeitlage kommt aus dem Referenzsymbol)"""
    aus = []
    for p in c1.pakete(M, 0):
        if p["c"] and p["type"] == 4 and (p["crc_ok"] or alle):
            k = p["frame"] * 8 + p["sf"]
            t = (p["w"][3] >> 16) & 0xFFFF
            if k >= k_ab:
                aus.append((k, t - 65536 if t >= 32768 else t))
    return aus


def _c4_ul_verlust(M, k_von, k_bis):
    """UL-Schlitze des Plans (BSPLAN mit COMMIT, RX_DESC.stufe ≠ 15) gegen richtige Pakete Typ 4 (frame, sf, slot); der
    Versatz zwischen Plan-K und Paket-K wird als der mit den meisten Treffern bestimmt. Rückgabe (Versatz, geplant, fehlt-Liste)"""
    soll = set()
    for z in M.get("BSPLAN", []):
        if z[2] != "1":
            continue
        for s in range(4):
            if (int(z[9 + s], 16) >> 12) & 15 != 15:
                soll.add((int(z[1]), s))
    ist = {(p["frame"] * 8 + p["sf"], p["slot"]) for p in c1.pakete(M, 0) if p["c"] and p["type"] == 4 and p["crc_ok"]}
    best = max(range(-3, 4), key=lambda d: len({(k + d, s) for k, s in soll} & ist))
    geplant = sorted((k + best, s) for k, s in soll if k_von <= k + best < k_bis)
    return best, len(geplant), [x for x in geplant if x not in ist]


def _c4_leistung(pfad, n_min=500):
    """mittlere Leistung der Sendeabtastwerte ≠ 0 je Unterrahmen kk der Sendezeitbasis (Datei *.ue_tx.bin, c3_main.cpp)"""
    import numpy as np
    d = np.fromfile(pfad, dtype=np.dtype([("a", "<u4"), ("i", "<i2"), ("q", "<i2")]))
    kk = d["a"].astype(np.int64)
    kk = np.where(kk >= 2 ** 31, kk - 2 ** 32, kk) // (64 * 68)
    p = d["i"].astype(np.float64) ** 2 + d["q"].astype(np.float64) ** 2
    aus = {}
    for k in np.unique(kk[p > 0]):
        sel = (kk == k) & (p > 0)
        if sel.sum() > n_min:
            aus[int(k)] = (float(p[sel].mean()), int(sel.sum()))
    return aus


def _werte_c4(L, merke, Z):
    name, fall = L["name"], L["fall"]
    M, C, kt = _c4_lies(name, L.get("dir"))             # Mutant: eigene Mitschrift (vorher immer die des Hauptlaufs)
    REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = c1.kv(ende[1:]).get("stop", "?")
    sw = {}
    for z in M.get("SWSTART", []):
        sw.setdefault(int(z[1]), int(z[3]))
    merke("K2", "Lauf endet am Soll-Unterrahmen, Software beider Seiten gestartet, Ablaufplan ohne Fehler, Stand C4 eingestellt "
          "(Zeile C4CFG)", stop == "ende" and sw.get(0) == 0 and sw.get(1) == 0 and not M.get("PLANERR") and
          not M.get("GLUEERR") and not M.get("PLANOFFEN") and bool(M.get("C4CFG")),
          "stop=%s, SWSTART %s, PLANERR %d, GLUEERR %d, PLANOFFEN %d, C4CFG %s" % (
              stop, sw, len(M.get("PLANERR", [])), len(M.get("GLUEERR", [])), len(M.get("PLANOFFEN", [])),
              " ".join(M["C4CFG"][0][1:]) if M.get("C4CFG") else "-"))
    Z["c4zeilen"] = [" ".join(z[2:])[:600] for z in M.get("C4ZEILE", [])]
    c_ue, c_bs = C.get(1, {}), C.get(0, {})
    Z["dl"] = dict(rx_ok=c_ue.get("rx_ok"), rx_falsch=c_ue.get("rx_falsch"), treffer=c_ue.get("treffer"),
                   sw_pakete=c_ue.get("sw_pakete"))
    Z["ul"] = dict(rx_ok=c_bs.get("rx_ok"), rx_falsch=c_bs.get("rx_falsch"), rx_fremd=c_bs.get("rx_fremd"))
    m1 = kt[1]
    Z["m_ue"] = [(k, m) for k, m, _ in m1][::4]
    if fall == "c4_ktx_ue":
        mmax = max([m for _, m, _ in m1] or [0])
        i0 = next((i for i, (_, m, _) in enumerate(m1) if m == mmax), len(m1))
        halt = all(m == mmax for _, m, _ in m1[i0:])
        neu = m1[-1][2] if m1 else -1
        if L.get("vergleich"):
            merke("K12", "UE mit --mitteln 1: NG_KTX_ST.m läuft über 1 bis zum Anschlag und bleibt dort, CNT_KTX_NEU bleibt "
                  "ohne Sprung 0", mmax >= 2 and halt and neu == 0, "m höchstens %d, erreicht bei K %s und gehalten %s; "
                  "CNT_KTX_NEU %d; m je K (jeder 4.) %s" % (mmax, m1[i0][0] if i0 < len(m1) else "-", halt, neu, Z["m_ue"][:20]))
            Mr, Cr, ktr = _c4_lies(L["vergleich"])
            r = Cr.get(1, {})
            merke("K12", "Empfang mit Mittelung nicht schlechter als %s (--mitteln 0, gleicher Startwert): richtige DL-Schlitze "
                  "und Treffer der Steuerworte je ≥" % L["vergleich"],
                  c_ue.get("rx_ok", -1) >= r.get("rx_ok", 1 << 30) and c_ue.get("treffer", -1) >= r.get("treffer", 1 << 30),
                  "DL richtig %s gegen %s, falsch %s gegen %s; Treffer %s gegen %s (Steuerbereiche %s/%s)" % (
                      c_ue.get("rx_ok"), r.get("rx_ok"), c_ue.get("rx_falsch"), r.get("rx_falsch"), c_ue.get("treffer"),
                      r.get("treffer"), c_ue.get("sw_pakete"), r.get("sw_pakete")))
        else:
            merke("K12", "UE mit --mitteln 0: m bleibt ≤ 1, CNT_KTX_NEU 0", mmax <= 1 and neu == 0,
                  "m höchstens %d, CNT_KTX_NEU %d" % (mmax, neu))
    elif fall == "c4_sprung":
        j1, j2 = L["sprung_k"]
        Mr, Cr, ktr = _c4_lies("c4_ktx_ue")
        mref = max([m for _, m, _ in ktr[1]] or [0])

        def fenster(a, b):
            return [(k, m, n) for k, m, n in m1 if a <= k < b]
        n_vor = max([n for _, _, n in fenster(0, j1)] or [0])
        n_1 = max([n for _, _, n in fenster(j1, j2)] or [0])
        n_2 = max([n for _, _, n in fenster(j2, 10 ** 6)] or [0])
        neu1 = min([m for _, m, _ in fenster(j1, j1 + 3)] or [99])
        neu2 = min([m for _, m, _ in fenster(j2, j2 + 3)] or [99])
        hoch1 = max([m for _, m, _ in fenster(j1 + 3, j2)] or [0])
        hoch2 = max([m for _, m, _ in fenster(j2 + 3, 10 ** 6)] or [0])
        merke("K12", "Wächter (tau_sprung 4): je Sprung der Epoche um ±1 Abtastwert zählt CNT_KTX_NEU, m beginnt neu (≤ 1 "
              "in den drei Unterrahmen danach) und läuft wieder bis zum Anschlag von c4_ktx_ue (%d)" % mref,
              n_vor == 0 and n_1 > n_vor and n_2 > n_1 and neu1 <= 1 and neu2 <= 1 and hoch1 >= mref and hoch2 >= mref,
              "CNT_KTX_NEU vor/nach +1/nach −1: %d/%d/%d; m kleinster danach %d/%d, größter danach %d/%d; m je K %s" % (
                  n_vor, n_1, n_2, neu1, neu2, hoch1, hoch2, [(k, m) for k, m, _ in m1 if j1 - 2 <= k <= j1 + 6]))
        r = Cr.get(1, {})
        verl = [z for z in M.get("SYNCLOSS", []) if z[1] == "1"]
        dl_nach = [p for p in c1.pakete(M, 1) if p["c"] and p["type"] in (0, 1) and p["frame"] * 8 + p["sf"] >= j1]
        f_nach = sum(1 for p in dl_nach if not p["crc_ok"])
        merke("K12", "der Empfang hält: UE ohne Verlust der Synchronisation, ab dem ersten Sprung höchstens 5 %% der DL-Schlitze "
              "falsch, Steuerworte bis auf 2 getroffen (SCHÄTZUNG der Grenzen; DL %.1f dB)" % C4_SPRUNG_DL,
              not verl and f_nach <= 0.05 * max(1, len(dl_nach)) and c_ue.get("treffer", 0) >= c_ue.get("soll_al3", 99) - 2,
              "SYNCLOSS %d, DL-Schlitze ab K %d %d, davon falsch %d; gesamt richtig %s, falsch %s; Treffer %s von %s" % (
                  len(verl), j1, len(dl_nach), f_nach, c_ue.get("rx_ok"), c_ue.get("rx_falsch"), c_ue.get("treffer"),
                  c_ue.get("soll_al3")))
    elif fall == "c4_ktx_bs":
        ix, k_hg, k_clr = C4_KTX_BS
        m0 = kt[0]
        Z["m_bs"] = [(k, m) for k, m, _ in m0]

        def mx(a, b, f=max, d=0):
            return f([m for k, m, _ in m0 if a <= k < b] or [d])
        vor_hg, vor_clr = mx(8, k_hg), mx(k_hg + 3, k_clr)
        nach_hg, nach_clr = mx(k_hg, k_hg + 1, min, 99), mx(k_clr, k_clr + 1, min, 99)
        merke("K12", "BS mit --ktx-bs 1, NG_MITTEL nur Bit %d (Nutzer %d der UL-Musterschlitze): NG_KTX_ST.m der Verbindung "
              "%d läuft über 1, hg_neu (K %d) und clr (K %d) setzen m zurück, danach läuft es wieder hoch" % (ix, ix, ix, k_hg,
                                                                                                         k_clr),
              vor_hg >= 2 and vor_clr >= 2 and nach_hg < vor_hg and nach_clr < vor_clr and mx(k_clr + 3, 10 ** 6) >= 2,
              "m vor/nach hg_neu %d/%d, vor/nach clr %d/%d, danach %d; m je K %s" % (vor_hg, nach_hg, vor_clr, nach_clr,
                                                                                    mx(k_clr + 3, 10 ** 6), Z["m_bs"]))
        ul = [p for p in c1.pakete(M, 0) if p["c"] and p["type"] == 4 and p["frame"] * 8 + p["sf"] >= 12]
        uf = sum(1 for p in ul if not p["crc_ok"])
        merke("K12", "UL-Schlitze an der BS ab K 12 (UE synchron) richtig: ohne Rauschen keiner falsch, keiner mit fremder "
              "Kennung", len(ul) > 100 and uf == 0 and c_bs.get("rx_fremd", 1) == 0,
              "UL-Pakete ab K 12 %d, davon falsch %d; gesamt richtig %s, falsch %s (vor der Synchronisation des UE), fremd %s" % (
                  len(ul), uf, c_bs.get("rx_ok"), c_bs.get("rx_falsch"), c_bs.get("rx_fremd")))
    elif fall == "c4_pu":
        C2S = c2.kv_alle(M, "C2STAT")
        pk_bs = [p for p in c1.pakete(M, 0) if p["c"]]
        c2._werte_ton(L, M, merke, Z, C, C2S, pk_bs)
        pm = 1 if L.get("vergleich") else 0               # 2026-12-02: der Vergleich unten trennt "pu_mitte wirkungslos" nicht
        zbs = [z for z in Z["c4zeilen"] if "[BS] C4" in z]
        merke("K12", "BS: NG_KTX_CFG zeigt pu_mitte = %d (Zeile \"[BS] C4\")" % pm, bool(zbs) and all(
            ("pu_mitte %d" % pm) in z for z in zbs), "; ".join(z[:110] for z in zbs[:2]))
        if L.get("vergleich"):
            Zr = {}
            Mr, Cr, _ = _c4_lies(L["vergleich"])
            c2._werte_ton(lauf(L["vergleich"]), Mr, lambda *a, **k: None, Zr, Cr, c2.kv_alle(Mr, "C2STAT"),
                          [p for p in c1.pakete(Mr, 0) if p["c"]])
            t, tr = Z["toene"], Zr["toene"]
            merke("K12", "BS mit --pu-mitte 1: Töne erkannt wie im Vergleichslauf %s (pu_mitte 0): nicht mehr verpasste, nicht "
                  "mehr falsche" % L["vergleich"], t["verpasst"] <= tr["verpasst"] and
                  sum(t["falsch_t2"]) <= sum(tr["falsch_t2"]) and t["falsch_t1"] <= tr["falsch_t1"],
                  "erkannt %d/%d gegen %d/%d, verpasst %d gegen %d, falsch T2 %s gegen %s, T1 %d gegen %d" % (
                      t["erkannt"], t["soll"], tr["erkannt"], tr["soll"], t["verpasst"], tr["verpasst"], t["falsch_t2"],
                      tr["falsch_t2"], t["falsch_t1"], tr["falsch_t1"]))
    elif fall == "c4_ta8":
        tau = _c4_tau(M, alle=True)                       # mit ng_top sind alle UL-Pakete falsch (Kopf, Bericht C4.16)
        stufen, mittel = C4_TA8, []
        for i, (k, t8) in enumerate(stufen):
            kb = stufen[i + 1][0] if i + 1 < len(stufen) else L["max_sf"]
            w = [t for kk, t in tau if (k + 1 if i else 10) <= kk < kb]
            mittel.append((k, t8, len(w), sum(w) / len(w) if w else None, min(w) if w else None, max(w) if w else None))
        Z["tau_stufen"] = mittel
        ok = all(m[3] is not None for m in mittel)
        abw = []
        for a, b in zip(mittel, mittel[1:]):
            if a[3] is not None and b[3] is not None:
                abw.append(round((b[3] - a[3]) + (b[1] - a[1]), 3))
        merke("K12", "Treppe --ta8 %s: die Zeitlage der UL-Pakete (W3.tau, auch mit falscher Prüfsumme) an der BS folgt jedem "
              "Schritt um den Sollbetrag ± 1/8; TX-FIFO ohne Fehler (keine Zeile ERRIN)" % (
            [t for _, t in stufen]), ok and all(abs(x) <= 1.0 for x in abw) and not M.get("ERRIN"),
            "ERRIN %d; Abweichung je Schritt (1/8) %s; je Stufe (K, ta8, Pakete, tau mittel, min, max) %s" % (
                len(M.get("ERRIN", [])), abw, [(k, t, n, round(m, 2) if m is not None else None, a, b)
                                               for k, t, n, m, a, b in mittel]))
        d, n_soll, fehlt = _c4_ul_verlust(M, 12, L["max_sf"] - 3)
        uf = sum(1 for p in c1.pakete(M, 0) if p["c"] and p["type"] == 4 and not p["crc_ok"] and p["frame"] * 8 + p["sf"] >= 12)
        merke("K12", "kein UL-Schlitz ab K 12 geht durch einen Schritt verloren (Plan gegen richtige Pakete Typ 4), keiner falsch",
              not fehlt and uf == 0, "geplant %d (Versatz Plan/Paket %+d), fehlen %s; falsch ab K 12 %d (gesamt %s); "
              "CNT_TX_SAT UE %s" % (n_soll, d, fehlt[:12], uf, c_bs.get("rx_falsch"), REG.get((1, 0x138))))
    elif fall == "c4_pegel":
        P = _c4_leistung(os.path.join(L.get("dir", LAUF), name + ".ue_tx.bin"))
        ks = sorted(P)
        stufen = C4_PEGEL
        # Versatz Sendezeitbasis des UE gegen K der BS: der erste Unterrahmen mit mehr als 0,5 dB unter dem Mittel davor
        p0 = sorted(P[k][0] for k in ks if k < stufen[1][0] - 2)
        p0 = p0[len(p0) // 2] if p0 else 0.0
        k_ab = next((k for k in ks if k >= stufen[1][0] - 12 and p0 and P[k][0] < p0 * 10 ** (-0.05)), None)
        off = (k_ab - stufen[1][0]) if k_ab is not None else 0
        pl = []
        for i, (k, pg) in enumerate(stufen):
            kb = stufen[i + 1][0] if i + 1 < len(stufen) else L["max_sf"] - 2
            w = [P[x] for x in ks if (k + off + 2 if i else 10 + off) <= x < kb + off - 1]
            e = sum(a * n for a, n in w) / sum(n for _, n in w) if w else None
            pl.append((k, pg, len(w), e))
        import math
        db = [(pg, round(10 * math.log10(e / pl[0][3]), 3) if e and pl[0][3] else None) for _, pg, _, e in pl]
        Z["pegel_db"] = db
        merke("K12", "Treppe --pegel %s: der Effektivwert des UE-Sendestroms sinkt um 0,25 dB je Schritt (± 0,1 dB)" % (
            [p for _, p in stufen]), all(x is not None and abs(x + 0.25 * pg) <= 0.1 for pg, x in db[1:]),
            "gemessen (pegel, dB gegen Stufe 0) %s; Unterrahmen je Stufe %s; Versatz UE/BS %+d" % (
                db, [n for _, _, n, _ in pl], off))
        d, n_soll, fehlt = _c4_ul_verlust(M, 12, L["max_sf"] - 3)
        uf = sum(1 for p in c1.pakete(M, 0) if p["c"] and p["type"] == 4 and not p["crc_ok"] and p["frame"] * 8 + p["sf"] >= 12)
        merke("K12", "UL-Schlitze ab K 12 (UE synchron) bleiben richtig: keiner fehlt, keiner falsch", not fehlt and uf == 0,
              "geplant %d (Versatz %+d), fehlen %s; falsch ab K 12 %d (gesamt %s, vor der Synchronisation), CNT_TX_SAT UE %s" % (
                  n_soll, d, fehlt[:12], uf, c_bs.get("rx_falsch"), REG.get((1, 0x138))))
    elif fall == "c4_fein":
        c2.ANM_K = 56
        C2S = c2.kv_alle(M, "C2STAT")
        c2._werte_mac(L, M, merke, Z, C, C2S, REG)
        k_anm = Z.get("anmeldungen", (None,))[0]
        tau = _c4_tau(M, (k_anm or 0) + 8)
        rahmen = {}
        for k, t in tau:
            rahmen.setdefault(k // 8, []).append(t)
        mittel = [(r, sum(v) / len(v)) for r, v in sorted(rahmen.items())]
        gut = [m for _, m in mittel if abs(m - (-4)) <= 2]
        einzel = [t for _, t in tau if abs(t + 4) <= 2]
        Z["tau_rahmen"] = [(r, round(m, 2)) for r, m in mittel]
        merke("K12", "Zeitlage der UL-Pakete an der BS ab 8 Unterrahmen nach der Anmeldung im Soll −4 ± 2/8 in mindestens 95 % "
              "der Mittel (Rahmen-Mittel zu 8 Unterrahmen: der Lauf ist kürzer als eine Sekunde)",
              k_anm is not None and len(mittel) >= 3 and len(gut) >= 0.95 * len(mittel),
              "angemeldet bei K %s; Rahmen im Soll %d von %d, Pakete im Soll %d von %d; Rahmen-Mittel %s" % (
                  k_anm, len(gut), len(mittel), len(einzel), len(tau), Z["tau_rahmen"]))
        import re
        zue = " ".join(Z["c4zeilen"])
        m = re.search(r"geschrieben \+(\d+) wirksam \+(\d+)", zue)
        merke("K12", "Stellbefehle des UE geschrieben und wirksam (Zeile \"[UE] C4\"), Zeile \"[BS] C4\" vorhanden",
              bool(m) and int(m.group(1)) > 0 and int(m.group(2)) > 0 and "[BS] C4" in zue,
              "; ".join(Z["c4zeilen"])[:900])


    elif fall in ("c4_sond", "c4_gruppe"):
        _werte_c4b(L, M, merke, Z, C, REG)
    elif fall == "c4_leise":
        _werte_c4m(L, M, merke, Z)


# ---------------------------------------------------------------------------------------------------- Auswertung C4m
def _c4_bursts(P):
    """Sendebursts des UE aus _c4_leistung: benachbarte Unterrahmen zusammengefasst, [(kk, mittlere Leistung, Abtastwerte)]"""
    aus = []
    for k in sorted(P):
        p, n = P[k]
        if aus and k - aus[-1][3] <= 1:
            k0, p0, n0, _ = aus[-1]
            aus[-1] = (k0, (p0 * n0 + p * n) / (n0 + n), n0 + n, k)
        else:
            aus.append((k, p, n, k))
    return [(k, p, n) for k, p, n, _ in aus]


def _werte_c4m(L, M, merke, Z):
    """C4m: Anmeldung mit leisem Beginn. Vor der Anmeldung sendet das UE nur Anfragen: die ersten Bursts der Sendedatei sind
    die Anfragen (Zahl = ngm_ue_stat.ra_gesendet)."""
    import math
    import re
    name = L["name"]
    nah = bool(L.get("vergleich"))
    MS = c2.kv_alle(M, "MACSTAT")
    mb, mu = MS.get(0, {}), MS.get(1, {})

    def z(d, k):
        try:
            return int(d.get(k, -1))
        except ValueError:
            return -1
    rd = [int(x[2]) * 8 + int(x[3]) for x in M.get("RADONE", []) if x[1] == "1"]      # K je gesendeter Anfrage
    B = _c4_bursts(_c4_leistung(os.path.join(L.get("dir", LAUF), name + ".ue_tx.bin"), 60))
    n_ra = z(mu, "ra_gesendet")
    ra = B[:n_ra] if n_ra > 0 else []
    db = lambda a, b: round(10 * math.log10(a / b), 2) if a > 0 and b > 0 else None
    zeilen = " ".join(zl for zl in Z["c4zeilen"] if zl.startswith("[UE]"))
    pg = [int(x) for x in re.findall(r"NG_PEGEL soll (\d+) ist", zeilen)]
    Z["leise"] = dict(radone_k=rd, bursts=[(k, round(p, 1), n) for k, p, n in B[:6]], ng_pegel=pg,
                      ue={k: z(mu, k) for k in ("ra_gesendet", "ra_leise", "anmeldungen")},
                      bs={k: z(mb, k) for k in ("ra_ein", "ra_leise", "anmeldungen", "ul_ok", "ul_falsch")})
    stand = "UE %s, BS %s, Anfragen bei K %s" % (Z["leise"]["ue"], Z["leise"]["bs"], rd)
    if not nah:
        merke("K12", "fern (SNR 20 dB): angemeldet nach zwei Anfragen, davon eine leise; die BS hat nur die volle gehört "
              "(ra_ein 1, ra_leise 0)", z(mu, "anmeldungen") == 1 and n_ra == 2 and z(mu, "ra_leise") == 1 and
              z(mb, "anmeldungen") == 1 and z(mb, "ra_ein") == 1 and z(mb, "ra_leise") == 0, stand)
        d = db(ra[0][1], ra[1][1]) if len(ra) == 2 else None
        ab = (ra[1][0] - ra[0][0]) if len(ra) == 2 else None
        dl = db(ra[1][1], C4_LEISE_LAUT) if len(ra) == 2 else None
        merke("K12", "Sendestrom des UE: die erste Anfrage liegt %.2f dB unter der zweiten (± 0,5 dB; NG_PEGEL 127), die zweite "
              "hat die volle Leistung (Bezugswert C4_LEISE_LAUT ± 0,5 dB) und folgt frühestens 3 Rahmen später" % C4_LEISE_DIG_DB,
              d is not None and abs(d + C4_LEISE_DIG_DB) <= 0.5 and dl is not None and abs(dl) <= 0.5 and
              ab is not None and ab >= 24,
              "gemessen %s dB, zweite gegen den Bezugswert %s dB, Abstand %s Unterrahmen; Bursts (kk, Leistung, Abtastwerte) %s" % (
                  d, dl, ab, Z["leise"]["bursts"]))
        merke("K12", "Anfangsdämpfung 0 nach der vollen Anfrage: NG_PEGEL soll 0 (Zeile \"[UE] C4\")",
              bool(pg) and pg[-1] == 0, "NG_PEGEL soll %s" % pg)
    else:
        merke("K12", "nah (SNR 50 dB): angemeldet mit der ersten, leisen Anfrage; die BS zählt die Anmeldung als leise",
              z(mu, "anmeldungen") == 1 and n_ra == 1 and z(mu, "ra_leise") == 1 and z(mb, "anmeldungen") == 1 and
              z(mb, "ra_leise") == 1, stand)
        d = db(ra[0][1], C4_LEISE_LAUT) if ra else None
        merke("K12", "Sendestrom des UE: die Anfrage liegt %.2f dB unter der vollen Anfrage (Bezugswert C4_LEISE_LAUT, im Lauf %s "
              "geprüft; ± 0,5 dB)" % (C4_LEISE_DIG_DB, L["vergleich"]), d is not None and abs(d + C4_LEISE_DIG_DB) <= 0.5,
              "gemessen %s dB; Bursts (kk, Leistung, Abtastwerte) %s" % (d, Z["leise"]["bursts"]))
        merke("K12", "Anfangsdämpfung absolut aus der leisen Anfrage (36 + SNR − Soll): NG_PEGEL soll am Laufende 22 … 30 dB "
              "(Zeile \"[UE] C4\")", bool(pg) and 88 <= pg[-1] <= 120, "NG_PEGEL soll %s (0,25 dB)" % pg)
        merke("K12", "UL nach der Anmeldung mit dieser Dämpfung richtig: mindestens 5 Blöcke, keiner falsch",
              z(mb, "ul_ok") >= 5 and z(mb, "ul_falsch") == 0, stand)


# ---------------------------------------------------------------------------------------------------- Auswertung C4b
def _c4_snr(w4):
    """SNR in dB aus W4 {sum_yg, sum_yu} wie pl_ng_snr_db (pl_common.c)"""
    import math
    yg, yu = w4 >> 16, w4 & 0xFFFF
    if yu == 0:
        return None
    return 10.0 * math.log10(max((yg - yu) / (2.0 * yu), 1e-3))


def _c4_s16(v):
    return v - 65536 if v >= 32768 else v


def _c4_pak9(M):
    """Pakete Typ 9 der BS: (K, nutzer, verloren, tau8, snr)"""
    aus = []
    for p in c1.pakete(M, 0):
        if p["c"] and p["type"] == 9:
            aus.append((p["frame"] * 8 + p["sf"], (p["w"][5] >> 16) & 63, (p["w"][5] >> 4) & 7,
                        _c4_s16((p["w"][3] >> 16) & 0xFFFF), _c4_snr(p["w"][4])))
    return aus


def _c4_gw_treffer(M):
    """K der Pakete Typ 10 am UE mit einem Treffer der Kennungsart 3 (Format G)"""
    return [p["frame"] * 8 + p["sf"] for p in c1.pakete(M, 1)
            if p["c"] and p["type"] == 10 and any(t["art"] == 3 for t in c1.treffer_aus(p))]


import re


def _werte_c4b(L, M, merke, Z, C, REG):
    """C4b: Sondierung (c4_sond) und Gruppenbefehl (c4_gruppe) an der Wirkung; Gegenprobe gegen c4_fein (--sond 0, --gruppe 0)"""
    name, fall = L["name"], L["fall"]
    c2.ANM_K = 56
    C2S = c2.kv_alle(M, "C2STAT")
    zue0 = " ".join(" ".join(z[2:]) for z in M.get("C4ZEILE", []) if z[1] == "1")
    m0 = re.search(r"gesendet \+(\d+) \(sond_st\)", zue0)
    n_ks = int(m0.group(1)) if m0 else -1

    def merke_ks(kid, text, ok, mess):
        # C4b: Klasse KS (rx_ctl-Kopf): je gesendeter Sondierung ist der Steuerbereich danach am UE "nicht hörbar" (Typ 10
        # mit verloren 5, von der Software als KTU gezählt) – erwartet genau einmal je Sondierung, nicht 0
        if text.startswith("kein Zustand KTU"):
            mk = re.match(r"KTU (\d+), KT \d+, W5 abweichend (\d+)", mess)
            text = "Zustand KTU am UE nur aus Klasse KS (= Zahl der gesendeten Sondierungen), " + text[len("kein Zustand KTU am UE "):]
            ok = bool(mk) and int(mk.group(1)) == n_ks and int(mk.group(2)) == 0 and \
                ("abweichend/offen" not in mess or re.search(r"offen \d+/0/", mess) is not None or not L.get("streng"))
            mess = mess + "; Sondierungen gesendet %d" % n_ks
        merke(kid, text, ok, mess)
    c2._werte_mac(L, M, merke_ks, Z, C, C2S, REG)
    k_anm = Z.get("anmeldungen", (None,))[0]
    zbs = " ".join(z for z in Z["c4zeilen"] if z.startswith("[BS]"))
    zue = " ".join(z for z in Z["c4zeilen"] if z.startswith("[UE]"))

    def zahl(mu, t):
        m = re.search(mu, t)
        return int(m.group(1)) if m else None
    S = dict(geplant=zahl(r"geplant \+(\d+)", zbs), pakete=zahl(r"Pakete \+(\d+)", zbs),
             signal=zahl(r"mit Signal \+(\d+)", zbs), verloren=zahl(r"mit Signal \+\d+ verloren \+(\d+)", zbs),
             cnt_bs=zahl(r"\), CNT_SOND \+(\d+); Gruppenworte", zbs), gw_bs=zahl(r"Gruppenworte gesendet \+(\d+)", zbs),
             gehoert=zahl(r"sond_gehoert \+(\d+)", zbs), stumm=zahl(r"sond_stumm \+(\d+)", zbs),
             gw_ta=zahl(r"gw_ta \+(\d+)", zbs), gw_tpc=zahl(r"gw_tpc \+(\d+)", zbs),
             s_wr=zahl(r"Sondierungen gesetzt \+(\d+)", zue), s_st=zahl(r"gesendet \+(\d+) \(sond_st\)", zue),
             cnt_ue=zahl(r"\(sond_st\), CNT_SOND \+(\d+)", zue), gw_ue=zahl(r"Gruppenworte getroffen \+(\d+)", zue))
    P9 = _c4_pak9(M)
    sig = [x for x in P9 if x[2] == 0 and x[4] is not None and x[4] >= -6.0]
    gwt = _c4_gw_treffer(M)
    Z["c4b"] = S
    Z["typ9"] = [(k, u, v, t, round(r, 1) if r is not None else None) for k, u, v, t, r in P9]
    Z["gw_treffer_k"] = gwt
    c_ue, c_bs = C.get(1, {}), C.get(0, {})
    ok_s = all(S[k] is not None for k in ("geplant", "pakete", "signal", "cnt_bs", "s_wr", "s_st", "cnt_ue"))
    merke("K13", "Sondierung am UE: UE_TON.sond geschrieben, Sondiersymbole gesendet (UE_TON.sond_st) und gezählt (CNT_SOND am UE "
          "= Zahl der gesetzten Sondierungen ± 1)",
          ok_s and S["s_wr"] > 0 and S["s_st"] > 0 and S["cnt_ue"] > 0 and abs(S["cnt_ue"] - S["s_wr"]) <= 1,
          "gesetzt %s, sond_st %s, CNT_SOND UE %s" % (S["s_wr"], S["s_st"], S["cnt_ue"]))
    # der letzte Plan des Laufs kann sein Paket nicht mehr liefern (Laufende): geplant − 1 als Nenner
    n_soll = max(1, (S["geplant"] or 0) - 1)
    merke("K13", "BS: Pakete Typ 9 mit Signal (verloren 0, SNR ≥ −6 dB) in ≥ 95 % der geplanten Sondierungen (ohne den letzten "
          "Plan am Laufende), CNT_SOND der BS = Pakete Typ 9, ein Nutzer in allen Paketen (der einzige), MAC: ≥ 95 % gehört",
          ok_s and S["geplant"] > 0 and len(sig) >= 0.95 * n_soll and S["cnt_bs"] == len(P9) == S["pakete"] and
          len({u for _, u, _, _, _ in P9}) == 1 and S["gehoert"] is not None and S["gehoert"] >= 0.95 * n_soll,
          "geplant %s, Pakete %d (Software %s), mit Signal %d (Software %s), verloren %s, CNT_SOND BS %s; MAC gehört/stumm %s/%s; "
          "Pakete %s" % (S["geplant"], len(P9), S["pakete"], len(sig), S["signal"], S["verloren"], S["cnt_bs"], S["gehoert"],
                         S["stumm"], Z["typ9"][:12]))
    # τ und SNR gegen die Datenschlitze desselben Laufs (Typ 4, richtig, nach der Anmeldung); ohne Datenschlitze gegen das Soll
    d4 = [(p["frame"] * 8 + p["sf"], _c4_s16((p["w"][3] >> 16) & 0xFFFF), _c4_snr(p["w"][4])) for p in c1.pakete(M, 0)
          if p["c"] and p["type"] == 4 and p["crc_ok"] and (k_anm is None or p["frame"] * 8 + p["sf"] >= k_anm)]
    d4 = [x for x in d4 if x[2] is not None]
    k_v = C4_GRUPPE_VERSATZ_K if fall == "c4_gruppe" else 10 ** 6
    s_vor = [x for x in sig if x[0] < k_v]
    if s_vor:
        t9 = sum(x[3] for x in s_vor) / len(s_vor)
        r9 = sum(x[4] for x in s_vor) / len(s_vor)
    else:
        t9 = r9 = None
    if d4:
        t4, r4, bez = sum(x[1] for x in d4) / len(d4), sum(x[2] for x in d4) / len(d4), "Datenschlitze (%d)" % len(d4)
    else:
        t4, r4, bez = -4.0, 26.0, "Soll (keine Datenschlitze)"
    merke("K13", "τ und SNR der Sondierung plausibel gegen %s: |Δτ| ≤ 2/8, |ΔSNR| ≤ 4 dB" % bez,
          t9 is not None and abs(t9 - t4) <= 2.0 and abs(r9 - r4) <= 4.0,
          "Sondierung τ %s/8 SNR %s dB; %s τ %.2f/8 SNR %.1f dB" % (
              "-" if t9 is None else "%.2f" % t9, "-" if r9 is None else "%.1f" % r9, bez, t4, r4))
    verl = {k: c_ue.get(k, 0) + c_bs.get(k, 0) for k in ("rx_falsch", "rx_verl", "verl_f", "verl_s", "verl_a", "verl_d", "verl_x")}
    merke("K13", "kein DL-/UL-Schlitz geht durch die Sondierung zusätzlich verloren (Klasse KS): beide Seiten ohne falsche oder "
          "verlorene Schlitze; Pakete Typ 10 'nicht hörbar' am UE genau einmal je gesendeter Sondierung",
          sum(verl.values()) == 0 and c_ue.get("sw_verloren", 0) == S["s_st"],
          "%s, sw_verloren UE %s (Sondierungen %s), DL rx_ok %s, UL rx_ok %s" % (verl, c_ue.get("sw_verloren"), S["s_st"],
                                                                                 c_ue.get("rx_ok"), c_bs.get("rx_ok")))
    if fall == "c4_sond":
        merke("K13", "Gegenprobe --gruppe 0: kein Wort Format G gesendet oder getroffen",
              S["gw_bs"] == 0 and (S["gw_ue"] or 0) == 0 and not gwt,
              "BS gesendet %s, UE getroffen %s, Treffer Kennungsart 3 %d" % (S["gw_bs"], S["gw_ue"], len(gwt)))
        try:
            Mf = c1.lies_log(os.path.join(LAUF, "c4_fein.log"))
            n9, ng = len(_c4_pak9(Mf)), len(_c4_gw_treffer(Mf))
            da = bool(Mf.get("END"))
        except (OSError, IOError):
            n9 = ng = None
            da = False
        merke("K13", "Gegenprobe --sond 0/--gruppe 0 (Mitschrift c4_fein aus c4_teil5): kein Paket Typ 9, kein Treffer Format G",
              da and n9 == 0 and ng == 0, "c4_fein: Mitschrift %s, Pakete Typ 9 %s, Treffer Kennungsart 3 %s" % (
                  "da" if da else "fehlt", n9, ng))
    else:
        ist = []
        for z in M.get("C4KTX", []):
            if z[1] == "1" and len(z) >= 7:
                ist.append((int(z[2]), _c4_s16(int(z[5], 16) >> 16), (int(z[6], 16) >> 16) & 0x7F))
        wechsel = [(ist[i][0], ist[i - 1][1:], ist[i][1:]) for i in range(1, len(ist)) if ist[i][1:] != ist[i - 1][1:]]
        g0 = min(gwt) if gwt else None
        nach_g = [w for w in wechsel if g0 is not None and w[0] >= g0 and any(0 <= w[0] - k <= 8 for k in gwt)]
        Z["ist_wechsel"] = wechsel
        merke("K13", "Gruppenbefehl: Worte Format G gesendet (BS) und am UE getroffen (Zähler der Software und Treffer der "
              "Kennungsart 3 im Paket Typ 10), getroffen ≤ gesendet",
              (S["gw_bs"] or 0) > 0 and (S["gw_ue"] or 0) > 0 and S["gw_ue"] <= S["gw_bs"] and len(gwt) > 0,
              "gesendet %s (MAC gw_ta %s, gw_tpc %s), getroffen %s, Treffer K %s" % (S["gw_bs"], S["gw_ta"], S["gw_tpc"],
                                                                                    S["gw_ue"], gwt[:16]))
        merke("K13", "Wirkung: NG_TA.ist bzw. NG_PEGEL.ist ändern sich höchstens 8 Unterrahmen nach einem Treffer Format G "
              "(nach der eigenen Verstellung des UE bei K %d)" % C4_GRUPPE_VERSATZ_K,
              len(nach_g) > 0, "Wechsel (K, alt, neu) nach Treffern %s; alle Wechsel %s" % (nach_g[:8], wechsel[:12]))
        t_nach = [x[3] for x in sig if x[0] >= C4_GRUPPE_VERSATZ_K + 2]
        Z["tau9_nach_versatz"] = t_nach
        tau = _c4_tau(M, (k_anm or 0) + 8)
        einzel = [t for _, t in tau if abs(t + 4) <= 2]
        merke("K13", "Verkehr wie c4_fein: UL-Pakete nach der Anmeldung im Soll −4 ± 2/8 (≥ 95 %%); Sondierung nach dem "
              "Verstellen des Zeitvorhalts (K %d) gemessen" % C4_GRUPPE_VERSATZ_K,
              len(tau) >= 5 and len(einzel) >= 0.95 * len(tau), "UL-Pakete im Soll %d von %d; τ der Sondierung nach dem Sprung %s"
              % (len(einzel), len(tau), t_nach))


# ---------------------------------------------------------------------------------------------------- Schritte
def schritt_bau():
    shutil.rmtree(OBJ, ignore_errors=True)
    env = dict(os.environ, C3_STUFE=str(STUFE))
    rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ, RTL], os.path.join(LOG, "bau.log"), timeout=900,
                               env=env)
    P = [("K1", "Bau Stufe %d: Verilator-Modell tb_c3 (zwei ng_core, Stand C3), Rahmen, hnap_ng im Musterbetrieb" % STUFE,
          rc == 0 and "bau ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, aus.strip().splitlines()[-1][:200] if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau.json"), "w"))
    return P


def schritt_bau_top():
    """C4.16: Kompilat mit zwei ng_top (bau.sh … top: Ratenwandler, TX-FIFO mit dem Bruchteil ta_frac, Kanal bei 2,048 MS/s)
    in build_s<stufe>/obj_top, dazu Vtb_mac; für die Läufe mit top = 1 (c4_ta8, c4_fein)"""
    shutil.rmtree(OBJ_TOP, ignore_errors=True)
    env = dict(os.environ, C3_STUFE=str(STUFE))
    rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ_TOP, RTL, "top"], os.path.join(LOG, "bau_top.log"),
                               timeout=900, env=env)
    P = [("K1", "Bau Stufe %d mit ng_top (Plattformrand, Bruchteil des Zeitvorhalts)" % STUFE, rc == 0 and "bau ok" in aus,
          "rc=%d, %.0f s; %s" % (rc, sek, aus.strip().splitlines()[-1][:200] if aus.strip() else ""))]
    if P[0][2]:
        rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), OBJ_TOP], os.path.join(LOG, "bau_top_mac.log"),
                                   timeout=900)
        P.append(("K1", "Bau MAC mit ng_top: Vtb_mac", rc == 0 and "bau mac ok" in aus, "rc=%d, %.0f s" % (rc, sek)))
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau_top.json"), "w"))
    return P


def schritt_bau_mac():
    rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), OBJ], os.path.join(LOG, "bau_mac.log"), timeout=900)
    P = [("K1", "Bau MAC: Vtb_mac = Rahmen + Modell + hnap_ng mit neuer MAC (HNAP_NG_MAC = 1) und TAP-Ersatz c3_tap.c",
          rc == 0 and "bau mac ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, " / ".join(aus.strip().splitlines()[-3:])[:300]
                                                                  if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau_mac.json"), "w"))
    return P


def schritt_sw():
    """fpga_ng/sw: hnap_ng nativ ohne und mit MAC, alles für ARM (arm-static-c3 bzw. arm-static-c3-stufe1 ohne symtab_ng4.h);
    Aufrufprüfung der neuen Schalter (alle ohne Gerät: Exit 2 vor pl_open)"""
    P = []
    nat, nat_mac, arm = os.path.join(B, "sw", "native"), os.path.join(B, "sw", "native_mac"), os.path.join(B, "sw", "arm")
    for d in (nat, nat_mac, arm):
        shutil.rmtree(d, ignore_errors=True)
    mk = "make"
    ziel_arm = "arm-static-c3" if STUFE >= 2 else "arm-static-c3-stufe1"
    schritte = [("hnap_ng nativ ohne MAC (NG_MAC=0)", [mk, "-C", SW, "-j", "4", "OUT=" + nat, "ng"], os.path.join(nat, "hnap_ng")),
                ("hnap_ng nativ mit MAC (NG_MAC=1)", [mk, "-C", SW, "-j", "4", "OUT=" + nat_mac, "NG_MAC=1", "ng"],
                 os.path.join(nat_mac, "hnap_ng")),
                ("alles für ARM, statisch (%s: hnapctl, iqcap, iqplay, hnap_ng, hnap_ng_mac)" % ziel_arm,
                 [mk, "-C", SW, "-j", "4", "ARM_OUT_C3=" + arm, ziel_arm], os.path.join(arm, "hnap_ng_mac"))]
    for text, cmd, ziel in schritte:
        rc, aus, sek = c1.lauf_cmd(cmd, os.path.join(LOG, "sw_%s.log" % os.path.basename(os.path.dirname(ziel))), timeout=480)
        warn = sum(1 for z in aus.splitlines() if "warning:" in z)
        P.append(("K1", "Software: %s" % text, rc == 0 and os.path.exists(ziel), "rc=%d, %.0f s, %d Warnungen" % (rc, sek, warn)))
    hn, hm = os.path.join(nat, "hnap_ng"), os.path.join(nat_mac, "hnap_ng")
    if os.path.exists(hn) and os.path.exists(hm):
        r = [c1.lauf_cmd(a, None, timeout=20)[0] for a in (
            [hn, "--help"], [hn, "-r", "bs", "--zelle", "0"], [hn, "-r", "bs", "--b-kode", "4"],
            [hn, "-r", "bs", "--muster", "dl", "--gemischt", "2"], [hm, "-r", "bs", "--ul-leer", "300"],
            [hm, "-r", "bs", "--sync-halt", "32"], [hm, "-r", "bs", "--ra-vorw", "2"], [hm, "-r", "ue", "--neusuche", "-1"],
            [hn, "-r", "ue", "--sync-thr", "0x0000ffff"], [hm, "-r", "bs", "--erstfehler", "3"])]   # C3-Nachtrag
        P.append(("K1", "hnap_ng (C3): Hilfe Exit 0; --zelle 0, --b-kode 4, --gemischt mit --muster, --ul-leer 300, --sync-halt 32, "
                  "--ra-vorw 2, --neusuche -1, --sync-thr 0x0000ffff (obere Hälfte 0), --erstfehler 3 je Exit 2",
                  r == [0, 2, 2, 2, 2, 2, 2, 2, 2, 2], "Exit %s" % r))
    json.dump(dict(P=P), open(os.path.join(ERG, "_sw.json"), "w"))
    return P


def schritt_lauf(namen, nur_werten=False, nur_sim=False):
    laeufe = [lauf(n) for n in namen]
    falsch = [L["name"] for L in laeufe if L.get("stufe_c3", 1) != STUFE]
    if falsch:
        return [("K2", "Läufe %s gehören zu einer anderen Stufe als das Kompilat (C3_STUFE = %d)" % (falsch, STUFE), False, "")]
    P, sek = [], {}
    if not nur_werten:
        with multiprocessing.Pool(min(JOBS, len(laeufe))) as pool:
            erg = pool.map(sim_einer, [(L, os.path.join(OBJ, "Vtb"), LAUF) for L in laeufe], chunksize=1)
        for n, rc, s in erg:
            sek[n] = s
            json.dump(dict(sek=s, rc=rc), open(os.path.join(ERG, "_sim_%s.json" % n), "w"))
            if rc != 0:
                P.append(("K2", "%s: Simulation läuft durch" % n, False, "rc=%d" % rc))
        if nur_sim:
            return P + [("K2", "%s: simuliert (Auswertung mit --werte)" % n, rc == 0, "%.0f s" % s) for n, rc, s in erg]
    with multiprocessing.Pool(min(JOBS, len(laeufe))) as pool:
        ausw = pool.map(werte_lauf, laeufe, chunksize=1)
    for name, PP, Z in ausw:
        ps = os.path.join(ERG, "_sim_%s.json" % name)
        if name not in sek and os.path.exists(ps):
            sek[name] = json.load(open(ps))["sek"]
        Z["sek"] = sek.get(name, 0)
        json.dump(dict(P=PP + [p for p in P if p[1].startswith(name + ":")], Z=Z), open(os.path.join(ERG, name + ".json"), "w"),
                  default=str)
        P += PP
    return P


GEGEN = [("m2", ["_lint", "stufen", "last14", "last14_390", "muster7"],
          "alter Betrieb (sw_en = 0) mit dem RTL der Stufe 1, unverändert bis auf VERSION/FEATURES (C3.16)"),
         ("m1", ["teil1"], "alter Betrieb, ng/tb/m1 teil1 (C3.16)")]


def schritt_gegenprobe():
    """K9 (C3.16): Ergebnisse von ng/tb/m2 (lint, teil1) und ng/tb/m1 (teil1) lesen; vorhanden, jünger als ng/rtl, ohne Fehlschlag.
    Die Dateinamen der Ergebnisse von ng/tb/m1 sind aus ng/tb/c2 übernommen und NICHT nachgelesen (m1 teil1: build/erg/teil1.json
    ist eine Annahme) – C3.16 prüft sie."""
    import glob
    quellen = glob.glob(os.path.join(RTL, "*.v")) + glob.glob(os.path.join(RTL, "rom", "*.hex"))
    t_q = max(os.path.getmtime(q) for q in quellen)
    P = []
    for tb, namen, text in GEGEN:
        for n in namen:
            pf = os.path.join(NG, "tb", tb, "build" + RTL_NAME, "erg", n + ".json")
            if not os.path.exists(pf):
                P.append(("K9", "Gegenprobe ng/tb/%s %s: %s" % (tb, n.lstrip("_"), text), False, "Ergebnis fehlt: %s" % pf))
                continue
            pp = json.load(open(pf)).get("P", [])
            fehl = [x for x in pp if not x[2]]
            alt = os.path.getmtime(pf) < t_q
            P.append(("K9", "Gegenprobe ng/tb/%s %s: %s" % (tb, n.lstrip("_"), text), not fehl and not alt and len(pp) > 0,
                      "%d Prüfpunkte, %d fehlgeschlagen%s%s" % (len(pp), len(fehl), (" (erster: %s)" % fehl[0][1][:120])
                                                               if fehl else "", " – ÄLTER als ng/rtl" if alt else "")))
    json.dump(dict(P=P), open(os.path.join(ERG, "_gegenprobe.json"), "w"))
    return P


# ---------------------------------------------------------------------------------------------------- Mutanten (C3.14)
# Empfindlichkeit der Systemprobe für die Andockschicht des Stands C3: je Mutant eine Kopie von fpga_ng/sw (Quellen, gen/, tools/)
# mit EINER geänderten Zeile, eigenes Kompilat (bau.sh mit C3_SW, bei MAC-Läufen bau_mac.sh), ein Lauf, dieselbe Auswertung.
# Erkannt = ein Prüfpunkt des Laufs, der den Text enthält, schlägt fehl. Mutanten des RTL der Stufen 1/2 (ng_tbv, ng_sw_rx,
# ng_slotctl) kommen mit C3.16/C3.18 bzw. C3.22 dazu (ihre Anker stehen in Dateien, die beim Schreiben in Arbeit waren).
# (name, Datei unter fpga_ng/sw, alt, neu, Lauf, Text, Prüfpunkt, Stufe)
MUTANTEN = [
    ("m_ring_t2", "phy_ng_bs.c", "if (pl_ngbs_c3(b)) (void)ngm_dci_ring_t3(", "if (0) (void)ngm_dci_ring_t3(", "t3_ton_e",
     "Musterbetrieb der BS sendet Ringe T2 bei SW_TAB.ring_l 108", "UE trifft die Worte", 1),
    ("m_sb_aus", "pl_common.c", "    if (sb_valid) w |= HNAP_SW_TAB0_SB_VALID_MASK", "    if (0) w |= HNAP_SW_TAB0_SB_VALID_MASK",
     "s2_sync", "SW_TAB ohne sb_valid: kein Systemblock", "ein Systemblock je Rahmen", 2),
    ("m_ra_ring", "phy_ng_ue.c", "                pl_write_ring(u->dev, 0, 0, aus.ra_ring);\n",
     "                /* Mutant: Ring der Anfrage nicht geschrieben */\n", "s2_anm_a", "UE löst die Anfrage ohne ihren Ring aus",
     "Anmeldung über Systemblock und Anfrage", 2),
    # C3-Nachtrag (C3.14n, A1): die Andockschicht des UE schaltet SYNC_THR nach sync_gain/sync_loss nie um
    ("m_thr_s3", "phy_ng_ue.c",
     "        ue_sync_thr(u, synchron ? PL_SYNC_THR_SYNCHRON : PL_SYNC_THR_FREI, synchron ? \"gain\" : \"loss\");\n",
     "        (void)synchron;                                      /* Mutant: keine Umschaltung S3 */\n", "s2_sync",
     "UE schaltet SYNC_THR nach der ersten Akquisition nicht auf 0x28F64000 um", "SYNC_THR des UE mit Umschaltung S3", 2),
]
# Stufe 3 (2026-12-02, Stand C4l): die Mutanten der Stufe 2 auf den Läufen s3_* (gleiche Läufe, _s3) und je einer für die
# Funktionen von C4 der Andockschicht auf den Läufen c4_* (Kontext/Mittelung, Kontextbefehl, Stellwerte NG_TA/NG_PEGEL,
# Stellbefehl der MAC, Sondierung an UE und BS, Gruppenbefehl). Läufe mit top = 1 bekommen ein eigenes Kompilat mit ng_top.
# pu_mitte: der Vergleich in c4_pu verlangt nur "nicht schlechter"; seit 2026-12-02 prüft der Lauf das Bit in NG_KTX_CFG
# (m_c4_pu_mitte) – die Wirkung im PL bleibt ohne trennenden Prüfpunkt. Ohne Mutant: NG_MITTEL und die Kontextbefehle der
# BS über die MAC, die Empfangsregelungen C4i/C4l (wirken nur mit Funkteil; Prüfstand ng/tb/bsagc).
MUTANTEN += [(n, d, a, b, "s3_" + l[3:], t, pp, 3) for n, d, a, b, l, t, pp, st in MUTANTEN if st == 2]
MUTANTEN += [
    ("m_c4_ktxcfg", "pl_common.c", "pl_wr(dev, HNAP_REG_NG_KTX_CFG, cfg->ng_ktx_cfg ? cfg->ng_ktx_cfg : ",
     "pl_wr(dev, HNAP_REG_NG_KTX_CFG, 0 ? cfg->ng_ktx_cfg : ", "c4_ktx_ue",
     "NG_KTX_CFG beim Start immer mit der Vorgabe (ohne mitteln)", "UE mit --mitteln 1", 3),
    ("m_c4_hg_neu", "pl_common.c", "HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, idx & 63u) | HNAP_NG_KTX_ST_HG_NEU_MASK);",
     "HNAP_FLD_PREP(HNAP_NG_KTX_ST_IDX, idx & 63u));", "c4_ktx_bs",
     "pl_ktx_hg_neu schreibt das Befehlsbit hg_neu nicht", "BS mit --ktx-bs 1", 3),
    ("m_c4_pegel", "pl_common.c", "HNAP_FLD_PREP(HNAP_NG_PEGEL_SOLL, pegel > 127u ? 127u : pegel)",
     "HNAP_FLD_PREP(HNAP_NG_PEGEL_SOLL, 0u * pegel)", "c4_pegel",
     "pl_write_stell schreibt NG_PEGEL.soll immer 0", "Treppe --pegel", 3),
    ("m_c4_ta_frac", "pl_common.c", "HNAP_FLD_PREP(HNAP_NG_TA_SOLL, ta8 & 0xFFFFu)",
     "HNAP_FLD_PREP(HNAP_NG_TA_SOLL, ta8 & 0xFFF8u)", "c4_ta8",
     "pl_write_stell schreibt NG_TA.soll ohne den Bruchteil (ganze Abtastwerte)", "Treppe --ta8", 3),
    ("m_c4_stell", "phy_ng_ue.c", "    if (r->stell) {\n        int t8 = r->angemeldet",
     "    if (0 && r->stell) {\n        int t8 = r->angemeldet", "c4_fein",
     "UE schreibt die Stellbefehle der MAC nicht", "Stellbefehle des UE geschrieben und wirksam", 3),
    ("m_c4_sond", "phy_ng_ue.c", "            sond = 1;                                       /* C4b: einmal je Sondierung",
     "            sond = 0;                                       /* Mutant; C4b: einmal je Sondierung", "c4_sond",
     "UE setzt UE_TON.sond nie", "Sondierung am UE", 3),
    ("m_c4_rx_sond", "phy_ng_bs.c", "        pl_write_rx_sond(b->dev, par, p->sond_gueltig, p->sond_nutzer);",
     "        pl_write_rx_sond(b->dev, par, 0, p->sond_nutzer);", "c4_sond",
     "BS schreibt RX_SOND immer mit valid = 0", "BS: Pakete Typ 9 mit Signal", 3),
    ("m_c4_g_gilt", "phy_ng_ue.c", "        if (pl_ngue_c4(u) && r.g_gilt)", "        if (0 && r.g_gilt)", "c4_gruppe",
     "UE schreibt NG_UE_ID ohne g_gilt und Gruppe", "Gruppenbefehl: Worte Format G", 3),
    ("m_c4_pu_mitte", "pl_common.c", "HNAP_FLD_PREP(HNAP_NG_KTX_CFG_PU_MITTE, pu_mitte ? 1u : 0u)",
     "HNAP_FLD_PREP(HNAP_NG_KTX_CFG_PU_MITTE, 0u * (unsigned)pu_mitte)", "c4_pu",
     "NG_KTX_CFG ohne das Bit pu_mitte", "NG_KTX_CFG zeigt pu_mitte", 3),
    ("m_c4_leise_dig", "phy_ng_ue.c", "    return d < 0 ? 0u : d > 127 ? 127u : (unsigned)d;",
     "    return d < 0 ? 0u : d > 127 ? 0u : (unsigned)d;", "c4_leise_fern",
     "ue_c4_digital: Dämpfung über 31,75 dB wird zu 0 (die leise Anfrage geht mit voller Leistung hinaus)",
     "Sendestrom des UE: die erste Anfrage", 3),
]
MUT = os.path.join(B, "mut")


def schritt_mut_bau():
    """Kompilate der Mutanten dieser Stufe (nacheinander, bau.sh -j 4 und bei MAC-Läufen bau_mac.sh)"""
    P = []
    shutil.rmtree(MUT, ignore_errors=True)
    for name, datei, alt, neu, lname, text, pp, st in MUTANTEN:
        if st != STUFE:
            continue
        d = os.path.join(MUT, name)
        shutil.copytree(SW, os.path.join(d, "sw"), ignore=shutil.ignore_patterns("build", "deploy", "inbetriebnahme", "*.o"))
        q = os.path.join(d, "sw", datei)
        t = open(q, encoding="utf-8").read()
        n = t.count(alt)
        if n == 1:
            open(q, "w", encoding="utf-8").write(t.replace(alt, neu))
        env = dict(os.environ, C3_STUFE=str(STUFE), C3_SW=os.path.join(d, "sw"))
        L = lauf(lname)
        rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), os.path.join(d, "obj"), RTL] +
                                   (["top"] if L.get("top") else []),      # Läufe mit ng_top: eigenes Kompilat des Mutanten
                                   os.path.join(LOG, "mut_%s_bau.log" % name), timeout=900, env=env)
        if rc == 0 and L.get("vtb"):
            rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), os.path.join(d, "obj")],
                                       os.path.join(LOG, "mut_%s_bau_mac.log" % name), timeout=900, env=env)
        for u in ("v", "c", "cm"):                           # Platte: die Programme sind gebunden, Zwischenstände weg
            shutil.rmtree(os.path.join(d, "obj", u), ignore_errors=True)
        for f in ("c3_main.o", "pl_io_sim.o", "chan_model.o"):
            if os.path.exists(os.path.join(d, "obj", f)):
                os.remove(os.path.join(d, "obj", f))
        P.append(("K10", "Mutant %s gebaut (%s, Anker genau einmal)" % (name, datei), n == 1 and rc == 0, "Anker %d-mal, rc=%d" % (
            n, rc)))
    json.dump(dict(P=P), open(os.path.join(ERG, "_mut_bau.json"), "w"))
    return P


def _mut_einer(m):
    name, datei, alt, neu, lname, text, pp, st = m
    d = os.path.join(MUT, name)
    L = dict(lauf(lname), dir=os.path.join(d, "lauf"), mut=1)
    n, rc, sek = sim_einer((L, os.path.join(d, "obj", "Vtb"), os.path.join(d, "lauf")))
    if rc != 0:
        return name, rc, sek, None
    return name, rc, sek, werte_lauf(L)[1]


def schritt_mutanten():
    """Läufe der Mutanten dieser Stufe (C3_JOBS nebeneinander), Auswertung wie im Hauptlauf; danach build_s<stufe>/mut löschen"""
    ms = [m for m in MUTANTEN if m[7] == STUFE]
    if not ms:
        return []
    with multiprocessing.Pool(min(JOBS, len(ms))) as pool:
        erg = pool.map(_mut_einer, ms, chunksize=1)
    P = []
    for (name, datei, alt, neu, lname, text, pp, st), (_, rc, sek, PP) in zip(ms, erg):
        fehl = [x for x in (PP or []) if not x[2]]
        ziel = [x for x in fehl if pp in x[1]]
        P.append(("K10", "Mutant %s erkannt – %s; Lauf %s, erwartet: Prüfpunkt „%s …“ schlägt fehl" % (name, text, lname, pp),
                  rc == 0 and bool(ziel), "rc=%d, %.0f s; %d von %d Prüfpunkten fehlgeschlagen: %s" % (
                      rc, sek, len(fehl), len(PP or []), "; ".join("%s %s" % (x[0], x[1].split(": ", 1)[-1][:70])
                                                                     for x in fehl)[:900])))
    json.dump(dict(P=P), open(os.path.join(ERG, "_mutanten.json"), "w"))
    shutil.rmtree(MUT, ignore_errors=True)
    return P


def aufraeumen():
    """Kompilate und alle Dateien über 1 MB in build_s<stufe>/ löschen (CLAUDE.md, Platte); kleine Ergebnisdateien bleiben"""
    for u in ("v", "c", "cm"):
        shutil.rmtree(os.path.join(OBJ, u), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for f in dateien:
            p = os.path.join(wurzel, f)
            if not os.path.islink(p) and os.path.getsize(p) > (1 << 20):
                os.remove(p)


def schritt_abschluss():
    pruef, KZ, fehlt = [], {}, []
    for n in ("_bau", "_sw", "_bau_mac", "_gegenprobe", "_mut_bau", "_mutanten") if STUFE == 1 else \
            ("_bau", "_sw", "_bau_mac", "_mut_bau", "_mutanten"):
        p = os.path.join(ERG, n + ".json")
        if os.path.exists(p):
            pruef += [tuple(x) for x in json.load(open(p))["P"]]
        else:
            fehlt.append(n)
    laeufe = [L for L in ALLE if L.get("stufe_c3", 1) == STUFE]
    for L in laeufe:
        p = os.path.join(ERG, L["name"] + ".json")
        if os.path.exists(p):
            j = json.load(open(p))
            pruef += [tuple(x) for x in j["P"]]
            KZ[L["name"]] = j["Z"]
        else:
            fehlt.append(L["name"])
    for f in fehlt:
        pruef.append(("K2", "Schritt %s gelaufen" % f, False, "Ergebnis fehlt"))
    nfail = sum(1 for p in pruef if not p[2])
    res = "NG_TB_RESULT c3 %s checks=%d failed=%d" % ("PASS" if nfail == 0 else "FAIL", len(pruef), nfail)
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    T = ["# ng/tb/c3 – zwei Kerne ng_core (Stand C3, Stufe %d des Abbaus) mit hnap_ng des Stands C3" % STUFE,
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     Schritte von ng/tb/c3/Makefile mit C3_STUFE=%d, jeder für sich in hnap.slice" % STUFE,
         "Werkzeuge:  %s, Python %s" % (v, sys.version.split()[0]),
         "Sollwerte:  ng/sim/rahmen_fest_rx.py und rahmen_fest.py mit C3-Teil (C3.4), Fristen der C3-Naht §11, Erwartung der Töne "
         "wie ng/tb/c2",
         "Ergebnis:   " + res, "", "Läufe (Kennzahlen aus %s/erg/<name>.json):" % os.path.basename(B)]
    for L in laeufe:
        Z = KZ.get(L["name"], {})
        T.append("  %-16s %-5s %3d Unterrahmen%s  [%.0f s]" % (L["name"], L.get("scen", "muster"), L["max_sf"],
                                                                " cps=390" if L.get("cps") == 390 else "", float(Z.get("sek", 0) or 0)))
        for k in sorted(Z):
            if k not in ("name", "sek", "zeilen", "takte"):
                T.append("      %s: %s" % (k, str(Z[k])[:600]))
        for z in Z.get("zeilen", []):
            T.append("      %s" % z[:1500])
    T += ["", "Prüfpunkte:"]
    for k, name, ok, wert in pruef:
        T.append("  %-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", name, wert))
    T += ["", res]
    for pfad in (ERGEBNIS, os.path.join(HERE, "ergebnis_s%d%s.txt" % (STUFE, RTL_NAME))):
        with open(pfad, "w") as f:
            f.write("\n".join(T) + "\n")
    aufraeumen()
    print(res)
    return nfail


# ---------------------------------------------------------------------------------------------------- Selbsttest (ohne Simulation)
def selbsttest():
    """Szenarien prüfen: Namen eindeutig, jede Planzeile "K SYM WER AKTION …" mit bekannter Aktion, Zeile c3cfg vorne, jeder
    Lauf in genau einem Teil, Stufe einheitlich je Teil, geschätzte Dauer je Teil unter 500 s (C3_JOBS = 2 nebeneinander)"""
    fehler = []
    AKT = {"B": {"muster", "c2cfg", "c3cfg", "maccfg", "verkehr", "stufe", "zwang", "wechsel", "neustart", "wr", "ton",
                 "mittel", "ktx"},                      # C4.16: mittel, ktx, stell, versatz
           "U": {"muster", "verkehr", "neustart", "wr", "ton", "sr", "ktx_schritt", "stell"},
           "M": {"kanal", "aus", "pause", "stau", "slot", "schwund", "versatz"}}
    namen = [L["name"] for L in ALLE]
    if len(set(namen)) != len(namen):
        fehler.append("Laufnamen doppelt")
    for L in ALLE:
        if not L["plan"] or not L["plan"][0].startswith("0 0 B c3cfg"):
            fehler.append("%s: erste Planzeile ist nicht c3cfg" % L["name"])
        for z in L["plan"]:
            t = z.split()
            if len(t) < 4 or not t[0].lstrip("-").isdigit() or not t[1].isdigit() or t[2] not in AKT or t[3] not in AKT[t[2]]:
                fehler.append("%s: Planzeile %r" % (L["name"], z))
        if "srton=%d" % SRTON_C2 in " ".join(L["plan"]):
            fehler.append("%s: SR-Ton noch %d" % (L["name"], SRTON_C2))
        sk = c3cfg_schluessel(L)                        # C3-Nachtrag: Schlüssel der Zeile c3cfg und ein Wert sync_thr
        if set(sk) - C3CFG_SCHLUESSEL:
            fehler.append("%s: c3cfg mit unbekannten Schlüsseln %s" % (L["name"], sorted(set(sk) - C3CFG_SCHLUESSEL)))
        if "sync_thr" in sk:
            try:
                st = int(sk["sync_thr"], 0)
            except ValueError:
                st = 0
            if not (0 < st <= 0xFFFFFFFF and st & 0xFFFF and st >> 16):
                fehler.append("%s: c3cfg sync_thr=%s (beide 16-bit-Hälften ≠ 0 verlangt)" % (L["name"], sk["sync_thr"]))
    zugeteilt = [n for v in TEILE.values() for n in v]
    for n in namen:
        if zugeteilt.count(n) != 1:
            fehler.append("%s: in %d Teilen" % (n, zugeteilt.count(n)))
    for t, v in TEILE.items():
        st = {lauf(n).get("stufe_c3") for n in v}
        if len(st) != 1:
            fehler.append("%s: gemischte Stufen %s" % (t, st))
        d = [dauer_s(lauf(n)) for n in v]
        wellen = -(-len(d) // 2)                         # zwei nebeneinander
        schaetz = max(d) * wellen
        if schaetz > TEIL_MAX_S:
            fehler.append("%s: geschätzt %.0f s > %.0f s" % (t, schaetz, TEIL_MAX_S))
    for f in fehler:
        print("SELBSTTEST FEHLER", f)
    print("RUN_C3_SELBSTTEST %s laeufe=%d teile=%d fehler=%d" % ("PASS" if not fehler else "FAIL", len(ALLE), len(TEILE),
                                                                   len(fehler)))
    return len(fehler)


def main():
    a = sys.argv[1:]

    def zeige(P):
        for k, t, ok, w in P:
            print("%-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", t, w), flush=True)
        return sum(1 for p in P if not p[2])
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--selbsttest":
        return 1 if selbsttest() else 0
    if a[0] == "--liste":
        for t, v in TEILE.items():
            print("%-9s %s  (geschätzt je Lauf %s s)" % (t, ",".join(v), ", ".join("%.0f" % dauer_s(lauf(n)) for n in v)))
        return 0
    if a[0] == "--plan" and len(a) > 1:
        L = lauf(a[1])
        if not L:
            return 2
        print("# %s: %s max_sf=%d\n%s" % (L["name"], {k: v for k, v in L.items() if k not in ("plan", "name")}, L["max_sf"],
                                         "\n".join(L["plan"])))
        return 0
    for d in (B, LAUF, LOG, ERG):
        os.makedirs(d, exist_ok=True)
    if a[0] == "--bau":
        return 1 if zeige(schritt_bau()) else 0
    if a[0] == "--bau-mac":
        return 1 if zeige(schritt_bau_mac()) else 0
    if a[0] == "--bau-top":
        return 1 if zeige(schritt_bau_top()) else 0
    if a[0] == "--sw":
        return 1 if zeige(schritt_sw()) else 0
    if a[0] == "--teil" and len(a) > 1 and a[1] in TEILE:
        return 1 if zeige(schritt_lauf(TEILE[a[1]])) else 0
    if a[0] in ("--lauf", "--werte", "--sim") and len(a) > 1:
        namen = a[1].split(",")
        unbekannt = [n for n in namen if not lauf(n)]
        if unbekannt:
            print("unbekannte Läufe: %s" % unbekannt)
            return 2
        return 1 if zeige(schritt_lauf(namen, a[0] == "--werte", a[0] == "--sim")) else 0
    if a[0] == "--gegenprobe":
        return 1 if zeige(schritt_gegenprobe()) else 0
    if a[0] == "--mutanten-bau":
        return 1 if zeige(schritt_mut_bau()) else 0
    if a[0] == "--mutanten":
        return 1 if zeige(schritt_mutanten()) else 0
    if a[0] == "--abschluss":
        return 1 if schritt_abschluss() else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
