#!/usr/bin/env python3
"""run_c2.py – Prüfstand C2 (ng/fpga/einbau_plan_c.md §5.2, Arbeitspakete C2.12 Quellen / C2.15 Läufe): zwei Kerne ng_core
(Stand C2, tb_c2.v) mit hnap_ng als Koroutinen (c2_main.cpp, c2_glue.c, fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c, pl_common.c) –
Musterbetrieb mit Tönen (NG_CFG.ton_en, Tafel symtab_ng3) und neue MAC mit Wiederholung und Tönen (NG_CFG 0x372).

GESCHRIEBEN IN C2.12, GELAUFEN UND NACHGEZOGEN IN C2.15 (2026-11-29). Die Hilfsfunktionen (Mitschrift lesen, Pakete,
Modellvergleich je Erzeuger, Laufzeitmessung, Verkehr, Streckenkanal) kommen aus ng/tb/c1/run_c1.py, das hier als Modul
geladen wird (dort unverändert). Laufzeiten und Kanalwerte unten sind gemessen (build/erg/_sim_*.json, ergebnis.txt).

Aufruf (jeder Schritt unter 500 s; schwere Schritte nur in der Slice, siehe Makefile):
  run_c2.py --bau                  Kompilat build/obj (bau.sh, Verilator -j 4)
  run_c2.py --bau-mac              Kompilat Vtb_mac (bau_mac.sh; braucht --bau)
  run_c2.py --sw                   fpga_ng/sw: hnap_ng nativ (NG_MAC=0 und 1) und für ARM (arm-static-c2), Aufrufprüfung der
                                   neuen Schalter
  run_c2.py --sim A,B,…            Läufe simulieren (höchstens 4 nebeneinander) -> build/lauf/<name>.*
  run_c2.py --werte A,B,…          Läufe auswerten -> build/erg/<name>.json
  run_c2.py --lauf A,B,…           beides
  run_c2.py --gegenprobe           Ergebnisse der Gegenproben in ng/tb/c1 und ng/tb/m2 lesen (K9; Läufe: Makefile)
  run_c2.py --mutanten-bau         Kompilate der drei Mutanten (Liste MUTANTEN; rund 2 min), danach
  run_c2.py --mutanten             ihre Läufe nebeneinander und die Auswertung (K10; rund 7,5 min)
  run_c2.py --abschluss            ergebnis.txt aus build/erg/*.json, Baureste löschen; letzte Zeile
                                   NG_TB_RESULT c2 PASS|FAIL checks=<n> failed=<m>
  run_c2.py --plan NAME            nur den Ablaufplan eines Laufs ausgeben (ohne Simulation; Gegenlesen)
Läufe (Kanal: Verzögerung 3 Abtastwerte, 128 Takte je Abtastwert, wenn nicht anders genannt; Einstellung von C2 über die
Planzeile "0 0 B c2cfg …", Kopf von c2_glue.c). Laufzeit gemessen: 5,0 … 5,2 s je Unterrahmen im Musterbetrieb, 5,2 … 5,7 s
mit MAC (Raster 128); 14,4 bzw. 17,0 s im Raster 390/391:
  Musterbetrieb (Plan C2.15):
    ton_e      Art E (einzeln, T2): 16 Unterrahmen "dl" (Worte in SE2, je Rahmen ein Bezugsschlitz U0), dann 16 "beide"
               (abwechselnd DL/UL ohne U2), Anforderung alle 6 Unterrahmen; ohne Rauschen                 46 SF, 230 s
    ton_b      Art B (gebündelt, T2), sonst wie ton_e, Anforderung alle 5 Unterrahmen                     46 SF, 232 s
    ton_f      Art F (früh, T1; DL nur D0/D1), "dl" dann "beide" (dort sendet das UE U0 und U1 um T1)      46 SF, 236 s
    ton_sr     Art E mit Anforderung jeden zweiten Unterrahmen, UL von Anfang an mit Rauschen nahe der Tonschwelle
               (Es/N0 +4,5 dB: 1-%-Schwelle von fünf Tönen +3,43 dB, C2-Naht §10 H17 a)                    46 SF, 238 s
    aus        harq_en = ton_en = 0 (keine Zeile c2cfg): Musterbetrieb "beide" wie ng/tb/c1, kein Paket Typ 8  40 SF, 200 s
    ton_e_390  wie ton_e im Betriebsraster 390/391, "beide" ab K 20, Anforderung alle 4 Unterrahmen        30 SF, 431 s
  MAC (Kompilat Vtb_mac; harq_en = ton_en = 1, Fristen wie ng/tb/c1 MAC_CFG_K; Anmeldung bei K 19):
    harq_dl    DL fest Stufe 4, DL-Rauschen 4,6 dB (gemessen 29,9 % Erstfehler), DL-Verkehr K 22 … 52      80 SF, 425 s
    harq_ul    UL fest Stufe 4, UL-Rauschen 4,8 dB (gemessen 28,9 % Erstfehler), UL-Verkehr K 22 … 52      80 SF, 428 s
    harq_14    Raster 390/391, UL fest Stufe 14 bei 9,5 dB (NGM_S10_N Stufe 14: n = 3 11,57 dB, n = 4 7,96 dB – die
               vierte Sendung trägt), UL-Rahmen ab K 12; eigene Fristen für eine frühe Anmeldung (K 11)     28 SF, 477 s
    st90       Streckenkanal 90 Hz, 26 dB (wie mac_st90 von ng/tb/c1), Verkehr in beiden Richtungen         84 SF, 480 s
    wortschwelle  Anmeldung und Verkehr bei 6 dB, ab K 30 Abfall auf 2,5 dB in beiden Richtungen: AL1-Worte 1 dB unter
               ihrer Schwelle, bis Δ_SW und die Kanalgüte-Meldung die Bündelung anheben – verfehlte Worte werden
               Verzögerung statt Verlust (H16)                                                              84 SF, 435 s
    zwang      beide Richtungen 6 dB ab K 14; ab K 42 erzwungen zwei Stufen über der tragenden (Aktion zwang 2:
               gemessen DL 4 -> 6, UL 3 -> 5)                                                               84 SF, 441 s
    sr         einzelne UL-Rahmen aus der Ruhe (alle 6 Unterrahmen einer): Anforderungston statt Abfrage     80 SF, 439 s
    rauschsprung  PROVOZIERTER Verlust: Rauschsprung von rauschfrei auf 9 dB nach der Anmeldung (K 22) – die BS bleibt bei
               Stufe 14, im UL trägt erst die vierte Sendung, deren Dekodierzeit im Raster 128 den Schlitzabstand
               überschreitet: Rückstau an der BS (4 Verlustpakete = CNT_VERLOREN_STAU); der DL ist tot           84 SF, 440 s
Prüfpunkte: K1 Bau, K2 Lauf und Software (Verlustzähler, CNT_LATE, CNT_COMMIT_DROP, CNT_TX_SAT = 0 in jedem Lauf außer
rauschsprung), K3 Töne im Musterbetrieb (Erwartung der BS in Python nachgerechnet aus BSPLAN, erkannt/verpasst/falsch je
Tonpaket nach der Anlaufzeit, Tonregel des UE, Klasse KT), K4 Pakete beider Seiten samt Typ 8 = ng/sim/rahmen_fest_rx.py
(je Erzeuger: Typ 10, Daten, Ton; Verlustpakete als Menge) und Sendestrom beider Seiten = ng/sim/rahmen_fest.py (Szenario
aus der Mitschrift: sende_modell), K5 Zähler und Register (CNT_TON beider Seiten, CNT_HARQ_KOMB, NG_CFG, Tafel), K6 Fristen
Z1, Z2, Z6, Z8 der C2-Naht §8 (gemessen über die Abgriffe d_c2_*), ue_t2_akt gegen das Modell und die Laufzeitmessung der
Software, K7 MAC (Anmeldung, Wiederholung, Erstfehler, Restfehler, Anforderung, Zwang), K8 Rahmenbuch (kein Rahmen doppelt,
außer der Reihe oder verändert; "fehlt" nur, wenn Blöcke abgebrochen wurden), K9 Gegenproben ng/tb/c1 und ng/tb/m2.

ENTSCHEIDUNGEN C2.15 (jede an ihrer Stelle im Code begründet; Messwerte in ergebnis.txt und build/log):
  (1) ton_sr: UL-Rauschen von K 0 an statt ab K 16 (Rauschsprung mit altem Rauschbezug war nicht der Prüfinhalt).
  (2) harq_14 im UL statt im DL: im DL bleibt ein Wort, dessen Blöcke alle falsch sind, ohne Ton und ohne Nachweis, die BS
      wiederholt mit rv 0 (C2-Naht §10 H4) – vier Sendungen rv 0 tragen Stufe 14 erst ab 17,58 dB.
  (3) wortschwelle und zwang: Rauschen vor der Anmeldung (K 14), sonst kennt die BS nur die rauschfreie Kanalgüte und
      kommt von Stufe 14 nicht mehr weg; zwang bei 6 dB, damit die erzwungene Stufe im Raster 128 dekodierbar bleibt.
  (4) Mindestzahlen der Tonläufe nach Quittungsart und Lauflänge; "aus": falsche UL-Pakete nur vor dem ersten gesendeten.
  (5) Verlustprüfung (Zähler, CNT_LATE, CNT_TX_SAT) in jedem Lauf, nicht nur in den Läufen ohne Rauschen.
  (6) Verlustpakete werden gegen das Modell als Menge verglichen (wie ng/tb/c1 Lauf verlust).
  (7) Neu: Sendestrom beider Seiten gegen rahmen_fest, Lauf ton_e_390, Lauf rauschsprung, Schritt gegenprobe.
"""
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
RTL = os.path.abspath(os.environ.get("NG_RTL") or os.path.join(NG, "rtl"))
RTL_NAME = "" if RTL == os.path.join(NG, "rtl") else "_" + os.path.basename(RTL)
B = os.path.join(HERE, "build" + RTL_NAME)
OBJ = os.path.join(B, "obj")
LAUF = os.path.join(B, "lauf")
LOG = os.path.join(B, "log")
ERG = os.path.join(B, "erg")
ERGEBNIS = os.path.join(HERE, "ergebnis%s.txt" % RTL_NAME)
JOBS = 4
SYM = 68
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# ng/tb/c1/run_c1.py als Modul (Hilfsfunktionen; es fügt ng/sim, ng/tb/m2, ng/tb/m1, fpga/model selbst in sys.path ein)
_spec = importlib.util.spec_from_file_location("run_c1", os.path.join(NG, "tb", "c1", "run_c1.py"))
c1 = importlib.util.module_from_spec(_spec)
sys.modules["run_c1"] = c1
_spec.loader.exec_module(c1)

SRTON = 22                                              # PL_C2_SRTON
BEZUG_SF = 4                                            # PL_C2_BEZUG_SF
QART = {"E": 0, "B": 1, "F": 2}
WARM = 26                                               # Töne werden ab diesem Unterrahmen der BS streng geprüft: das UE
                                                        # ist nach K 8 … 16 synchron (run_c1.py), danach braucht die BS den
                                                        # ersten Bezugsschlitz (sf 4 -> K 20) für den Rauschring
MAC_CFG_K = "0 0 B maccfg 8 40 60 8"                    # wie ng/tb/c1: Anlauf 8, verloren 40, inaktiv 60, bereit 8
ANM_K = 32                                              # Anmeldung spätestens (C1.16 gemessen: K 19)
GRENZE = 26                                             # c2_glue.c TICK_GRENZE: Rahmenbuch wertet bis so viele Ticks vor Ende


# ---------------------------------------------------------------------------------------------------- Läufe
def lauf_ton(name, art, sr, extra=(), max_sf=46, wechsel=28, **kw):
    """Musterbetrieb mit Tönen: K 12 … 27 dl, K 28 … 43 beide (Stufe 2); Umschalten bei (27, 40), wirksam ab K 28
    (wechsel = erster Unterrahmen der Phase "beide")"""
    plan = ["0 0 B c2cfg ton=%s srton=%d sr=%d" % (art, SRTON, sr), "%d 40 B muster beide 2 1 -1" % (wechsel - 1),
            "%d 40 U muster beide -1 -1" % (wechsel - 1)]
    L = dict(name=name, muster="dl", stufe=2, al=1, kand=-1, ue_al=-1, plan=plan + list(extra), max_sf=max_sf, fall="ton",
             ton=art, sr=sr, wechsel_k=wechsel, streng=True)
    L.update(kw)
    return L


def lauf_mac(name, plan, max_sf, pruef, c2cfg="harq=1 toene=1", maccfg=MAC_CFG_K, **kw):
    L = dict(name=name, scen="mac", vtb="Vtb_mac", muster="dl", stufe=2, plan=[maccfg, "0 0 B c2cfg " + c2cfg] + plan,
             max_sf=max_sf, pruef=pruef, fall="mac", streng=True)
    L.update(kw)
    return L


def rauschen(k, dl=None, ul=None):
    """Kanal ab Unterrahmen k: Es/N0 in dB je Richtung (None = unverändert); UL am Beginn des UL-Unterrahmens (Symbol 34)"""
    p = []
    if dl is not None:
        p.append("%d 0 M kanal 0 %.2f 0 0" % (k, dl))
    if ul is not None:
        p.append("%d 34 M kanal 1 %.2f 0 0" % (k, ul))
    return p


LAEUFE = [
    lauf_ton("ton_e", "E", 6),
    lauf_ton("ton_b", "B", 5),
    lauf_ton("ton_f", "F", 6),
    # Rauschen nur im UL (die Töne und der Bezugsschlitz), der DL bleibt sauber: das UE sendet jeden erwarteten Ton.
    # C2.15: das Rauschen steht vom ersten Unterrahmen an (vorher ab K 16). Gemessen mit dem Sprung bei K 16
    # (build/log/ton_sr_sprung.txt): der Rauschring hielt dann die rauschfreien Referenzen von K 4 und K 12, und die BS meldete
    # in K 16 … 19 je Tonsymbol 40 … 44 Töne, in K 20 … 28 noch 13 … 28, erst ab K 30 (nach acht neuen Referenzen in der
    # Phase "beide") 0 … 1 falsche – Wort für Wort gleich rahmen_fest_rx, also kein Fehler der Tonerkennung, sondern die
    # Trägheit des Rauschbezugs über acht Referenzen (ton_fest E-T4). Ein Rauschsprung ist nicht der Prüfinhalt dieses Laufs.
    lauf_ton("ton_sr", "E", 2, extra=rauschen(0, ul=4.5), streng=False, seed=7),
    dict(name="aus", muster="beide", stufe=2, al=1, kand=0, ue_al=-1, plan=[], max_sf=40, fall="aus", streng=True),
    # C2.15: Musterbetrieb mit Tönen im Betriebsraster 390/391 (Fristen Z1, Z6, Z8 im Raster des Geräts). 30 Unterrahmen
    # (gemessen 431 s = 14,4 s je Unterrahmen), deshalb die Phase "beide" schon ab K 20 und die Wertung der Töne ab K 13: ohne
    # Rauschen steht der Rauschbezug mit dem ersten Bezugsschlitz des synchronen UE (K 12).
    lauf_ton("ton_e_390", "E", 4, max_sf=30, wechsel=20, cps=390, warm=13),
]
V = c1.verkehr
LAEUFE_MAC = [
    # C2.15: DL 4,6 statt 4,8 dB – gemessen bei 4,8 dB 18,5 % Erstfehler im DL (22 von 119) und 28,9 % im UL (33 von 114)
    lauf_mac("harq_dl", V(22, (2, 300, 600, 1), (1, 60, 60, 8)) + ["21 0 B stufe 4 -1"] + rauschen(22, dl=4.6) +
             V(52, None, None), 80, ["harq", "dl"], streng=False, seed=11),
    lauf_mac("harq_ul", V(22, (1, 60, 60, 8), (2, 300, 600, 1)) + ["21 0 B stufe -1 4"] + rauschen(22, ul=4.8) +
             V(52, None, None), 80, ["harq", "ul"], streng=False, seed=12),
    # harq_14 im Raster 390/391 (17,2 s je Unterrahmen): mit den Fristen der anderen Läufe stünde die Anmeldung erst bei K 19
    # und der Lauf bräuchte über 600 s. Deshalb ohne Anlaufsperre und mit Sperre "bereit" 1 (maccfg 0 40 60 1): erwartet
    # RA-Burst im Unterrahmen 1 des zweiten Rahmens (K 9), angemeldet bei K 11 (SCHÄTZUNG aus den Zeiten von C1.16: Sync im
    # ersten Unterrahmen 0 nach dem Start des UE, Antwort zwei Unterrahmen nach dem Burst) – rutscht der Burst auf K 17,
    # reicht die Zeit nicht für vier Sendungen und der Prüfpunkt "vierte Sendung" fällt. DL-Verkehr ab K 12, sobald die BS
    # die Adresse des UE kennt (Grußrahmen); vier Sendungen brauchen 7 Unterrahmen (Umlauf 2, C2-Naht §8).
    # C2.15: harq_14 läuft im UL (vorher DL). Grund, gemessen im ersten Lauf zwang (build/log/werte3_sprung.txt, Stufe 14 bei
    # 9 dB in beiden Richtungen): im DL bleibt ein Wort, dessen Blöcke alle falsch sind, ohne Ton und damit "ohne Nachweis"
    # – die BS wiederholt nach C2-Naht §10 H4 mit RV-Index 0, und vier Sendungen rv 0 tragen Stufe 14 erst ab 17,58 dB
    # (NGM_S10_WDH_N): DL-Wiederholung richtig/falsch 0/43. Im UL hat jede Sendung mit Signal den Nachweis, die Folge
    # rv 0, 2, 3, 1 läuft, und die vierte Sendung trägt ab 7,96 dB (NGM_S10_N): dort 11 Blöcke nach vier Sendungen richtig.
    lauf_mac("harq_14", ["10 0 B stufe -1 14"] + rauschen(13, ul=9.5) + V(12, None, (1, 400, 400, 1)) + V(18, None, None), 28,
             ["harq", "ul", "vier"], maccfg="0 0 B maccfg 0 40 60 1", streng=False, seed=14, cps=390, kurz=True),
    lauf_mac("st90", c1.plan_strecke(90) + V(22, (1, 100, 600, 2), (1, 100, 600, 2)) + V(56, None, None), 84, ["harq"],
             streng=False, seed=190),
    # C2.15, beide Läufe neu ausgelegt nach dem ersten Lauf (build/log/werte3_sprung.txt, Mitschrift build/lauf_s14):
    # Dort kam das Rauschen erst NACH der Anmeldung (K 24 bzw. K 22, Sprung von rauschfrei auf −0,7 bzw. 9 dB). Die BS
    # kannte als Kanalgüte nur den rauschfreien Wert (45 dB), blieb in beiden Richtungen bei Stufe 14 und AL1, und weil
    # sie snr_ul nur aus richtigen UL-Paketen und die DL-Kanalgüte nur aus UL-Blöcken lernt, kam sie davon nicht mehr weg
    # (wortschwelle: 0 von 13 DL-Rahmen, Nutzer als inaktiv entfernt; bei −0,7 dB verlor das UE zudem dreimal die
    # Synchronisation des alten Sync-Kanals; zwang: tragende Stufe 14, 0 von 5 DL-Rahmen, an der BS 4 Schlitze im Rückstau).
    # Jetzt steht das Rauschen vor der Anmeldung (K 14, wie plan_strecke), so dass Kanalgüte und Stufenwahl dazu passen:
    #   wortschwelle  Anmeldung und Verkehr bei 6 dB, ab K 30 Abfall auf 2,5 dB in beiden Richtungen: die BS sendet zunächst
    #                 weiter AL1-Worte (1-%-Schwelle 3,3 … 3,5 dB, ngm_dci.c AL_SCHWELLE) – 1 dB unter ihrer Schwelle –, bis
    #                 Δ_SW und die nächste Kanalgüte-Meldung die Bündelung anheben. Das Wort an der AL3-Schwelle (−0,8 dB)
    #                 ist mit dem alten Sync-Kanal nicht fahrbar (Sync-Verlust nach einem Rahmen, oben).
    #   zwang         6 dB in beiden Richtungen: der Planer trägt Stufe 3 … 4, erzwungen 5 … 6 – im Raster 128 passt die
    #                 Dekodierzeit nur bis Stufe 5 sicher in den Schlitzabstand (C2-Naht §8 Z9).
    lauf_mac("wortschwelle", rauschen(14, dl=6.0, ul=6.0) + rauschen(30, dl=2.5, ul=2.5) +
             V(26, (1, 60, 120, 2), (1, 60, 120, 2)) + V(54, None, None), 84, ["harq", "wort"], streng=False, seed=21),
    lauf_mac("zwang", rauschen(14, dl=6.0, ul=6.0) + V(24, (2, 300, 600, 1), (2, 300, 600, 1)) + ["42 0 B zwang 2"] +
             V(56, None, None), 84, ["harq", "zwang"], streng=False, seed=31),
    lauf_mac("sr", V(26, None, (1, 100, 100, 6)) + V(52, None, None), 80, ["sr"]),
    # C2.15: der erste Lauf "zwang" als eigener Lauf mit PROVOZIERTEM Verlust – Rauschsprung von rauschfrei auf 9 dB nach der
    # Anmeldung. Die BS bleibt bei Stufe 14 (oben); im UL trägt erst die vierte Sendung (rv 0, 2, 3, 1; 7,96 dB), und im
    # Raster 128 überschreitet deren Dekodierzeit (229 410 Takte, ng/tb/ldpc_dec/ergebnis.txt) den Schlitzabstand von
    # 130 560 Takten: Rückstau an der BS (C2-Naht §8 Z9). Prüfinhalt: Verlustpakete der Ursache 2 = CNT_VERLOREN_STAU,
    # Pakete samt Verlustpaketen = Modell, Kombination bis zur vierten Sendung, Rahmenbuch UL; der DL ist in diesem Lauf
    # tot (Stufe 14 bei 9 dB ohne Nachweis: nur rv 0) – dort gilt nur "kein Rahmen doppelt oder außer der Reihe".
    # Der Ablaufplan ist wörtlich der des ersten Laufs zwang (samt der dort wirkungslosen Aktion zwang: tragende Stufe 14).
    lauf_mac("rauschsprung", rauschen(22, dl=9.0, ul=9.0) + V(24, (2, 300, 600, 1), (2, 300, 600, 1)) + ["42 0 B zwang 2"] +
             V(56, None, None), 84, ["harq", "ul", "vier", "stau", "dl_tot"], streng=False, seed=31),
]
ALLE = LAEUFE + LAEUFE_MAC
TEILE = {1: ["ton_e", "ton_b", "ton_f", "aus"], 2: ["ton_sr", "harq_dl", "harq_ul", "sr"],
         3: ["st90", "wortschwelle", "zwang", "rauschsprung"], 4: ["harq_14", "ton_e_390"]}


# ---------------------------------------------------------------------------------------------------- Simulation
def sim_einer(arg):
    L, vtb, lauf_dir = arg
    os.makedirs(lauf_dir, exist_ok=True)
    pre = os.path.join(lauf_dir, L["name"])
    prog = os.path.join(os.path.dirname(vtb), L["vtb"]) if L.get("vtb") else vtb
    a = [prog, "romdir=" + os.path.join(os.path.dirname(vtb), "rom"), "out=" + pre, "scen=" + L.get("scen", "muster")]
    with open(pre + ".plan", "w") as f:
        f.write("# K SYM WER AKTION ARGUMENTE (c2_glue.c)\n" + "\n".join(L["plan"]) + "\n")
    a.append("plan=" + pre + ".plan")
    for k in ("muster", "stufe", "al", "kand", "ue_al", "ue_kand", "ek", "ta", "max_sf", "cps", "seed"):
        if k in L:
            a.append("%s=%s" % (k, L[k]))
    rc, aus, sek = c1.lauf_cmd(a, pre + ".stdout", timeout=900)
    return L["name"], rc, sek


# ---------------------------------------------------------------------------------------------------- Mitschrift
def kv_alle(M, art):
    """Zeilen 'ART inst schlüssel=wert …' je Instanz zusammengefügt (C2STAT und MACSTAT stehen in mehreren Zeilen)"""
    d = {}
    for z in M.get(art, []):
        if len(z) < 2:
            continue
        try:
            inst = int(z[1])
        except ValueError:
            inst = z[1]
        d.setdefault(inst, {}).update(c1.kv(z[2:]))
    return d


def zahl(d, k, vorgabe=0):
    try:
        return int(d.get(k, vorgabe))
    except (TypeError, ValueError):
        return vorgabe


def tonspur(M):
    """Zeilen TONSPUR -> (bs, ue): bs = [dict(J, y, verloren, rb, maske, soll, plan, pegel={t: byte})],
    ue = [dict(K, art, zu, alle, ok, d3, t1, sr1, t2, sr2, regel, wert)] (Formate: phy_ng_bs.c bs_ton_paket, phy_ng_ue.c
    ue_ton_lauf)"""
    bs, ue = [], []
    for z in M.get("TONSPUR", []):
        t = z[1:]
        if len(t) >= 16 and t[1] == "TON" and t[2] == "BS":
            pg = {}
            for x in t[16:]:
                if "=" in x:
                    a, b = x.split("=")
                    pg[int(a)] = int(b)
            bs.append(dict(takt=z[0], J=int(t[3]), y=int(t[4][1:]) - 1, verloren=int(t[6]), rb=int(t[8]), maske=int(t[10], 16),
                           soll=int(t[12], 16), plan=int(t[14]), pegel=pg))
        elif len(t) >= 25 and t[1] == "TON" and t[2] == "UE":
            ue.append(dict(takt=z[0], K=int(t[3]), art=t[5], zu=int(t[7], 16), alle=int(t[9], 16), ok=int(t[11], 16), d3=t[13],
                           t1=int(t[15], 16), sr1=int(t[17]), t2=int(t[19], 16), sr2=int(t[21]), regel=t[23],
                           wert=int(t[25], 16) if len(t) > 25 else 0))
    return bs, ue


def bsplan(M):
    """BSPLAN -> {K: dict(commit, dl = Maske der DL-Schlitze mit Länge > 0, ul = Maske der RX_DESC mit Stufe < 15, takt)}"""
    P = {}
    for z in M.get("BSPLAN", []):
        K = int(z[1])
        dl = sum(1 << s for s in range(4) if int(z[17 + s]) > 0)
        ul = sum(1 << s for s in range(4) if (int(z[9 + s], 16) >> 12) != 15)
        P[K] = dict(commit=int(z[2]), dl=dl if int(z[2]) else 0, ul=ul if int(z[2]) else 0, takt=z[0])
    return P


def soll_toene(art, P, J, y):
    """Erwartete Quittungstöne der BS für das Tonsymbol y (0 = T1, 1 = T2) von UL J, unabhängig von phy_ng_bs.c aus den
    Plänen gerechnet (C2-Naht §2.2, §2.3 mit „jeder Block richtig“): (Maske Töne 0 … 7, Ersatzton 2q* + 1 oder None)"""
    a, v = P.get(J), P.get(J - 1)
    if a is None or (y == 1 and v is None):
        return None, None
    if y == 1 and art in ("E", "B"):
        S = (a["dl"] & 7) | (v["dl"] & 8)
    elif y == 0 and art == "F":
        S = 0 if (a["dl"] & 0xC) else (a["dl"] & 3)
    else:
        S = 0
    if art == "E":
        return sum(1 << (2 * q) for q in range(4) if (S >> q) & 1), None
    if S:
        q = min(q for q in range(4) if (S >> q) & 1)
        return 1 << (2 * q), 2 * q + 1
    return 0, None


# ---------------------------------------------------------------------------------------------------- Modell (C2.6)
def register_c2(M, rx):
    """Registerstand beider Seiten für rahmen_fest_rx (C2-Naht §13 Nr. 3, 4; Bericht C2.6): wie run_c1.register_c1, dazu
    UE: t2_akt (Abgriff T2AKT), ng_harq (Schreibzugriffe 0x1F4), ng_rst; BS: ng_ton (Verlauf 0x1F0), tafel 'ng3' mit ton_en,
    ng_rst. Verlustliste: Typ 8 unter 't1'/'t2' (nie unter dem Schlitz), Typ 10 mit verloren 5 gar nicht (KTU folgt aus den
    Pegeln)."""
    regs_ue, regs_bs = c1.register_c1(M, rx)
    W = M.get("W", [])

    def liste(inst, adr):
        return [(int(z[8]), int(z[3], 16)) for z in W if z[1] == str(inst) and int(z[2], 16) == adr]

    def verlust(inst):
        v = {}
        for p in c1.pakete(M, inst):
            x = c1.w5(p)["verloren"] if p["c"] else 0
            if not x:
                continue
            if p["type"] == 10:
                if x != 5:
                    v[(p["frame"], p["sf"], "sw")] = x
            elif p["type"] == 8:
                v[(p["frame"], p["sf"], "t2" if p["slot"] else "t1")] = x
            else:
                v[(p["frame"], p["sf"], p["slot"])] = x
        return v
    regs_ue["verlust"] = verlust(1)
    regs_bs["verlust"] = verlust(0)
    regs_ue["t2_akt"] = rx.Verlauf(0, [(int(z[3]), int(z[2])) for z in M.get("T2AKT", []) if z[1] == "1"])
    regs_ue["ng_harq"] = liste(1, 0x1F4)
    regs_ue["ng_rst"] = [int(z[2]) for z in M.get("NGRST", []) if z[1] == "1"]
    regs_bs["ng_rst"] = [int(z[2]) for z in M.get("NGRST", []) if z[1] == "0"]
    nt = liste(0, 0x1F0)
    if nt:
        regs_bs["ng_ton"] = rx.Verlauf(getattr(rx, "NG_TON_RESET", 0x003C2480), nt)
    cfg_bs = [int(z[3], 16) for z in W if z[1] == "0" and int(z[2], 16) == 0x150]
    if cfg_bs and (cfg_bs[-1] & 0x40):
        regs_bs["tafel"] = "ng3"
    return regs_ue, regs_bs


def modell_c2(L, M, pre, merke, Z):
    """Pakete beider Seiten Wort für Wort gegen rahmen_fest_rx (Stand C2): je Erzeuger – UE: Typ 10, Daten; BS: Daten, Ton
    (c_daten und c_ton des Modells sind exakte Folgen, die gemischte Folge c nur geschätzt, Bericht C2.6)"""
    try:
        import rahmen_fest_rx as rx
    except Exception as e:                               # noqa: BLE001
        merke("K4", "Modell rahmen_fest_rx ladbar", False, "%s: %s" % (type(e).__name__, e))
        return
    if not getattr(rx, "C2", False):
        merke("K4", "Modell rahmen_fest_rx mit C2-Teil (Kennung C2, Bericht C2.6)", False, "rahmen_fest_rx.C2 fehlt")
        return
    seg_u = c1.strom_abschnitte(pre + ".ue_rx.bin")
    seg_b = c1.strom_abschnitte(pre + ".bs_rx.bin")
    merke("K2", "Empfangsströme lückenlos (je ein Abschnitt)", len(seg_u) == 1 and len(seg_b) == 1,
          "Abschnitte UE %d, BS %d" % (len(seg_u), len(seg_b)))
    if len(seg_u) != 1 or len(seg_b) != 1:
        return
    cps = L.get("cps", 128)
    regs_ue, regs_bs = register_c2(M, rx)
    r_ue = rx.ue_empfang(seg_u[0][0], seg_u[0][1], regs_ue, cps)
    r_bs = rx.bs_empfang(seg_b[0][0], seg_b[0][1], regs_bs, cps)

    def typ(p):
        return (p["worte"][0] >> 20) & 15
    for inst, r, n_strom, wer in ((1, r_ue, len(seg_u[0][0]), "UE"), (0, r_bs, len(seg_b[0][0]), "BS")):
        ist_p = [p for p in c1.pakete(M, inst) if p["c"]]
        soll_p = r.get("c", [])
        if wer == "UE":
            gruppen = [("Typ 10", [p["text"] for p in ist_p if p["type"] == 10], [p for p in soll_p if typ(p) == 10]),
                       ("Daten", [p["text"] for p in ist_p if p["type"] != 10], [p for p in soll_p if typ(p) != 10])]
        else:
            gruppen = [("Daten", [p["text"] for p in ist_p if p["type"] != 8],
                        r.get("c_daten", [p for p in soll_p if typ(p) != 8])),
                       ("Ton (Typ 8)", [p["text"] for p in ist_p if p["type"] == 8],
                        r.get("c_ton", [p for p in soll_p if typ(p) == 8]))]
        # C2.15 (wie C1.16, Lauf verlust): Verlustpakete der Datenschlitze (W5.verloren 1 … 4, len 0) werden als Menge
        # verglichen – ng_rx_ctl gibt ein vorgemerktes Verlustpaket vor dem Paket der nächsten Bank ab, es überholt nach
        # einem Rückstau die Datenpakete der Bänke; das Modell ordnet in Schlitzfolge (C2-Naht §5.3 E5).
        def verl(w):
            return 1 <= ((w[5] >> 4) & 7) <= 4
        nd = 1 if wer == "UE" else 0
        ist_d = [p for p in ist_p if p["type"] not in (8, 10)]
        soll_d = gruppen[nd][2]
        if any(verl(p["w"]) for p in ist_d) or any(verl(p["worte"]) for p in soll_d):
            gruppen[nd] = ("Daten ohne Verlustpakete", [p["text"] for p in ist_d if not verl(p["w"])],
                           [p for p in soll_d if not verl(p["worte"])])
            gruppen.append(("Verlustpakete (als Menge)", sorted(p["text"] for p in ist_d if verl(p["w"])),
                            sorted([p for p in soll_d if verl(p["worte"])], key=lambda p: c1.zeile6(p["worte"]))))
        ok, text, n_gleich = True, "%d Pakete 0xA7 (%d Soll)" % (len(ist_p), len(soll_p)), 0
        for name, ist, sp in gruppen:
            soll = [c1.zeile6(p["worte"]) for p in sp]
            paare, bruch, fehl = c1.gleiche_folge(ist, soll)
            rand = [j for j in fehl if sp[j].get("zeit", 0) + 600 > n_strom]
            mitte = [j for j in fehl if j not in rand]
            n_gleich += len(paare)
            # leer und richtig: BS ohne Tonpakete im Lauf aus; BS ohne Datenpakete gibt es in C2 nicht (Bezugsschlitz)
            leer_ok = not ist and not soll and (name.startswith("Ton") and L.get("fall") == "aus")
            ok &= bruch is None and not mitte and (len(paare) > 0 or leer_ok)
            text += "; %s: %d ist, %d Wort für Wort gleich, %d Soll" % (name, len(ist), len(paare), len(soll))
            if bruch is not None:
                text += ", erste Abweichung Paket %d: ist %s" % (bruch, ist[bruch][:150])
                j0 = paare[-1][1] + 1 if paare else 0
                if j0 < len(soll):
                    text += " | soll %s" % soll[j0][:150]
            if mitte:
                text += ", %d Soll-Pakete fehlen mitten im Lauf (erstes: %s)" % (len(mitte), soll[mitte[0]][:150])
            if rand:
                text += ", %d am Laufende unterwegs" % len(rand)
        merke("K4", "%s: Pakete 0xA7 Wort für Wort = rahmen_fest_rx (je Erzeuger)" % wer, ok, text)
        Z["modell_%s" % wer.lower()] = (len(ist_p), n_gleich, len(soll_p))
    # Zähler des Modells gegen die Register (Schlüssel nach Bericht C2.6; fehlt einer im Modell, wird nur berichtet)
    Z["modell_zaehler"] = dict(cnt_ton_bs=r_bs.get("cnt_ton"), cnt_komb_bs=r_bs.get("cnt_komb"), cnt_komb_ue=r_ue.get("cnt_komb"))


# ---------------------------------------------------------------------------------------------------- Sendestrom (C2.15)
def _schreibzugriffe(M, inst):
    """Zeilen W der Instanz in Zeitfolge -> [(Takt, Adresse, Wert, laufender Sende-Unterrahmen, Sendeposition)]; die Zeile
    trägt die Sendezeitbasis der Instanz beim Schreibzugriff (c2_main.cpp sw_wr; das UE beginnt bei Rahmen −1)"""
    aus = []
    for z in M.get("W", []):
        if z[1] != str(inst):
            continue
        fr = int(z[4])
        fr = fr - 65536 if fr >= 32768 else fr
        k = fr * 8 + int(z[5])
        aus.append((z[0], int(z[2], 16), int(z[3], 16), k, (k * 64 + int(z[6])) * 68 + int(z[7])))
    aus.sort(key=lambda x: x[0])
    return aus


def _tx_teile(ws, LEN, bs):
    """Inhalt je Sende-Unterrahmen aus den Schreibzugriffen: mit jedem COMMIT[p] (0x0AC) der Stand von TX_DESC<p>, TXMEM der
    Parität p (Adresse 0x2000 + 0x800·p + 0x200·Schlitz) und – BS – SW_TAB<p> mit den Ringen (Schlitz 3 ab Byte 448 + 16·k)
    für den nächsten Unterrahmen (die BS plant am Tick DL K/50 den Unterrahmen K + 1, das UE schreibt in UL K − 1 für UL K).
    -> ({K: teil}, Zahl der COMMIT mit unerwarteter Parität)"""
    reg, mem, teil, schief = {}, {}, {}, 0
    for takt, adr, v, kcur, pos in ws:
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
                schief += 1
                K += 1
            d = reg.get(0x0A0 + 4 * p, 0)
            desc = {s_: ((d >> (8 * s_ + 7)) & 1, (d >> (8 * s_ + 3)) & 15, (d >> (8 * s_ + 1)) & 3) for s_ in range(4)}
            desc = {s_: x for s_, x in desc.items() if x[0] and x[1] < 15}
            t = dict(commit=True, desc=desc,
                     nutz={s_: bytes(mem.get((p, s_), bytearray(512))[:LEN[x[1]]]) for s_, x in desc.items()})
            if bs:
                w = reg.get(0x1B0 + 4 * p, 0)
                r3 = mem.get((p, 3), bytearray(512))
                t["sw"] = [((w >> (4 * k)) & 7, list(r3[448 + 16 * k:464 + 16 * k])) if (w >> (4 * k + 3)) & 1 else None
                           for k in range(3)]
                t["ring_l"] = (w >> 16) & 127
            teil[K] = t
    return teil, schief


def sende_modell(L, M, pre, merke, Z):
    """K4 (C2.15): Sendestrom beider Seiten am Kernausgang Wert für Wert gegen ng/sim/rahmen_fest.py. Das Szenario des
    Modells entsteht allein aus der Mitschrift:
      BS  je COMMIT SW_TAB<p> samt Ringen, TX_DESC<p> (mit rv der Wiederholungen) und TXMEM; verglichen ab Sendeposition 0.
      UE  je COMMIT TX_DESC<p> und TXMEM; je Steuerbereich ue_dlctrl (Zeile DLCSTB: Zuteilung der UL-Schlitze [11:8] und
          Art je DL-Schlitz [7:0] = Ereignis A der Tonregel); q_ok_stb (Zeile QOK) und die Schreibzugriffe auf UE_TON mit
          ihrer Sendeposition (Takt -> Position über den nächstliegenden Schreibzugriff des UE, ± 1 Abtastwert – das Modell
          meldet Ereignisse dicht an einem Punkt P oder B als unsicher); RA-Burst aus RADONE und UE_RACH. Verglichen ab
          dem ersten Unterrahmen, dessen Steuerbereich das UE gelesen hat (davor läuft seine Sendezeitbasis frei).
    Dazu aus dem Tonteil des Modells: CNT_TON des UE = Summe der gesendeten Töne, Flanken von ue_t2_akt (Abgriff T2AKT)."""
    import numpy as np
    import rahmen_fest as rf
    import rahmen_fest_rx as rx
    cps = L.get("cps", 128)
    cpsf = 390.625 if cps == 390 else 128.0
    ton = L.get("fall") != "aus"
    ro = lambda pfad: np.fromfile(pfad, dtype=[("a", "<i4"), ("i", "<i2"), ("q", "<i2")])     # noqa: E731
    # ------------------------------------------------------------------ BS
    ws0 = _schreibzugriffe(M, 0)
    teil, schief = _tx_teile(ws0, rx.LEN, True)
    si = [v for _, adr, v, _, _ in ws0 if adr == 0x088]
    d = ro(pre + ".bs_tx.bin")
    n = len(d)
    k_bis = int(d["a"][-1]) // rf.SF_SMP + 1
    sz = dict(rolle="bs", sw_en=1, win_en=1, lp_en=1, latch_lead=2, cps=cps, k_start=1, syncinfo=si[-1] if si else 0x8080,
              teil=teil)
    r = rf.rahmen(sz, 0, k_bis)
    ne = (r["aus_i"][:n] != d["i"]) | (r["aus_q"][:n] != d["q"])
    wdh = sum(1 for x in r["schlitze"] if x["rv"])
    merke("K4", "BS: Sendestrom am Kernausgang Wert für Wert = rahmen_fest (Steuerbereich aus SW_TAB und den Ringen, "
          "DL-Schlitze aus TX_DESC samt rv und TXMEM)", n > 4 * rf.SF_SMP and int(d["a"][0]) == 0 and
          bool(np.all(np.diff(d["a"]) == 1)) and not ne.any() and not schief,
          "%d Werte, %d abweichend%s; %d DL-Schlitze mit Daten, davon %d mit rv ≠ 0, %d Unterrahmen mit Steuerworten" % (
              n, int(ne.sum()), (", erste bei %d (K %d, Symbol %d)" % (
                  int(np.nonzero(ne)[0][0]), int(np.nonzero(ne)[0][0]) // rf.SF_SMP,
                  int(np.nonzero(ne)[0][0]) % rf.SF_SMP // 68)) if ne.any() else "", len(r["schlitze"]), wdh, len(r["steuer"])))
    Z["tx_bs"] = (n, int(ne.sum()), len(r["schlitze"]), wdh)
    # ------------------------------------------------------------------ UE
    ws1 = _schreibzugriffe(M, 1)
    teil, schief = _tx_teile(ws1, rx.LEN, False)
    anker = [(t, p) for t, adr, v, k, p in ws1 if k >= 0]

    def pos_von(takt):
        """Sendeposition des UE zum Takt: vom zeitlich nächsten Schreibzugriff aus gerechnet"""
        i = min(range(len(anker)), key=lambda j: abs(anker[j][0] - takt))
        return anker[i][1] + int(round((takt - anker[i][0]) / cpsf))
    k0 = None
    for z in M.get("DLCSTB", []):
        if z[1] != "1":
            continue
        v = int(z[2], 16)
        K = int(z[3]) * 8 + ((v >> 24) & 7)
        if (int(z[4]) - ((v >> 24) & 7)) % 8 == 1:          # Zählerstand schon im nächsten Unterrahmen
            K -= 8 if int(z[4]) == 0 else 0
        k0 = K if k0 is None else k0
        t = teil.setdefault(K, dict(commit=False))
        t.update(ul=(v >> 8) & 15 if (v >> 16) & 1 else 0, uc=0, crc=1, dl=v & 0xFF)
    if k0 is None:
        merke("K4", "UE: Sendestrom am Kernausgang = rahmen_fest", False, "kein Steuerbereich gelesen (keine Zeile DLCSTB)")
        return
    for z in M.get("QOK", []):
        if z[1] != "1":
            continue
        q, sfn, p = int(z[2]), int(z[3]), pos_von(z[0])
        K = p // rf.SF_SMP + 1                                # das Paket von DL K kommt in UL K − 1 … UL K
        while K % 8 != sfn:
            K -= 1
        teil.setdefault(K, dict(commit=False)).setdefault("q_ok", {})[q] = p
    ra = {}
    r84 = 0
    for t, adr, v, k, p in ws1:
        if adr == 0x084:
            r84 = v if v else r84
    for z in M.get("RADONE", []):
        if z[1] == "1":
            fr = int(z[2])
            fr = fr - 65536 if fr >= 32768 else fr
            vor = [v for t, adr, v, k, p in ws1 if adr == 0x084 and v and t <= z[0]]
            if vor:
                ra[fr * 8 + int(z[3])] = (vor[-1] & 0xFF, (vor[-1] >> 8) & 0xFF)
    d = ro(pre + ".ue_tx.bin")
    a = d["a"].astype(np.int64)
    p0 = rf._pos(k0, 0)
    vorher = np.nonzero(a < p0)[0]
    i0 = int(vorher[-1]) + 1 if len(vorher) else 0
    k_bis = int(a[-1]) // rf.SF_SMP + 1
    sz = dict(rolle="ue", sw_en=1, ton_en=1 if ton else 0, win_en=1, lp_en=1, latch_lead=2, cps=cps, ptt_lead=68, ptt_tail=34,
              k_start=k0, teil=teil, ra=ra,
              # alle Schreibzugriffe auf UE_TON in Zeitfolge; die vor der Synchronisation (frei laufende Sendezeitbasis,
              # auch der Zugriff vor dem Start mit der Quittungsart) liegen vor allen Tonpunkten des Vergleichs
              ue_ton=[(p if k >= k0 - 1 else rf._pos(k0 - 2, 0), v) for t, adr, v, k, p in ws1 if adr == 0x1E0])
    r = rf.rahmen(sz, k0, k_bis)
    idx = a[i0:] - p0
    ne = (r["aus_i"][idx] != d["i"][i0:]) | (r["aus_q"][idx] != d["q"][i0:])
    spr = int(np.sum(np.diff(a[i0:]) != 1))
    toene = r.get("toene", [])
    gesendet = [t for t in toene if t["send"]]
    uns = sum(1 for t in toene if t["unsicher"])
    erste = ""
    if ne.any():
        j = int(np.nonzero(ne)[0][0])
        erste = ", erste bei Position %d (K %d, Symbol %d, Abtastwert %d)" % (
            int(a[i0 + j]), int(a[i0 + j]) // rf.SF_SMP, int(a[i0 + j]) % rf.SF_SMP // 68, int(a[i0 + j]) % 68)
    merke("K4", "UE: Sendestrom am Kernausgang Wert für Wert = rahmen_fest (UL-Schlitze aus TX_DESC samt rv und TXMEM, "
          "Tonsymbole T1/T2 nach der Tonregel aus ue_dlctrl und q_ok_stb, RA-Burst)", len(idx) > 4 * rf.SF_SMP and
          not ne.any() and not schief and (len(gesendet) > 0 or not ton),
          "%d Werte ab K %d, %d abweichend%s; %d UL-Schlitze mit Daten, davon %d mit rv ≠ 0; Tonsymbole %d, davon gesendet "
          "%d mit zusammen %d Tönen, unsicher %d; RA-Bursts %d; Sprünge der Sendeposition %d" % (
              len(idx), k0, int(ne.sum()), erste, len(r["schlitze"]), sum(1 for x in r["schlitze"] if x["rv"]), len(toene),
              len(gesendet), sum(t["n"] for t in gesendet), uns, len(ra), spr))
    Z["tx_ue"] = (len(idx), int(ne.sum()), len(r["schlitze"]), len(gesendet), uns, spr)
    if ton:
        REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
        cnt = REG.get((1, 0x198), -1)
        # der letzte Unterrahmen des Modells kann über das Laufende hinausreichen (höchstens zwei Tonsymbole zu 5 Tönen)
        merke("K5", "UE: CNT_TON = Summe der gesendeten Töne des Modells rahmen_fest (cnt_ton_tx)",
              0 <= r.get("cnt_ton_tx", -99) - cnt <= 10, "CNT_TON %d, Modell %d" % (cnt, r.get("cnt_ton_tx", -1)))
        # ue_t2_akt: Flanken des Abgriffs (t_abs des UE) gegen das Modell (Sendepositionen): Zahl und Abstand je Paar
        ist = [(int(z[3]), int(z[2])) for z in M.get("T2AKT", []) if z[1] == "1"]
        an = [t for t, v in ist if v == 1]
        ab = [t for t, v in ist if v == 0 and t > 0]
        soll = r.get("t2_akt", [])
        dauer_i = sorted(b_ - a_ for a_, b_ in zip(an, ab))
        dauer_s = sorted(b_ - a_ for a_, b_ in soll)[:len(dauer_i)]
        Z["t2_akt"] = (len(an), len(soll), dauer_i[:1], dauer_s[:1])
        merke("K6", "UE: ue_t2_akt (Klasse KT) wie das Modell rahmen_fest – gleich viele Pegel, jeder vom Punkt P von T2 bis "
              "zum Latch-Punkt von Symbol 63 (gleiche Dauer in Abtastwerten)", 0 <= len(soll) - len(an) <= 1 and
              all(abs(x - y) <= 1 for x, y in zip(dauer_i, sorted(b_ - a_ for a_, b_ in soll))),
              "Abgriff %d Pegel, Modell %d; Dauer Abgriff %s, Modell %s Abtastwerte" % (
                  len(an), len(soll), sorted(set(dauer_i)), sorted(set(b_ - a_ for a_, b_ in soll))))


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


def fristen(M, merke, Z, art, cps=128):
    """K6: Fristen der C2-Naht §8 aus den Abgriffen d_c2_* (c2_main.cpp): Z1 Prüfsumme von D2 -> Punkt B von T2, Z2
    Prüfsumme von D1 -> Punkt B von T1 (Art F), Z6 Tonpaket T1 bei der Software vor dem Plan für K = J + 1, Z8 ue_t2_akt ->
    nächster Schlitzauftrag des Steuerbereichs (Form 1), Soll mindestens 272 Abtastwerte.
    Z1/Z2: gemessen wird der Abstand von q_ok_stb zum nächsten Punkt B desselben Tonsymbols. D2 endet 16 Symbole vor T2, D1
    15 Symbole vor T1 – liegt der Abstand über 17 Symbolen, hat die Prüfsumme ihren Punkt B verfehlt und erst den des
    nächsten Unterrahmens getroffen (dann FAIL im Lauf ohne Rauschen; mit Wiederholung der vierten Sendung zulässig, Z2)."""
    sym_takte = 68 * (390.625 if cps == 390 else 128)
    qok = [(int(z[5]), int(z[2])) for z in M.get("QOK", []) if z[1] == "1"]              # (Takt, Schlitz)
    tonb = [(int(z[5]), int(z[2]), int(z[3])) for z in M.get("TONB", []) if z[1] == "1"]  # (Takt, Symbol, PTT)

    def reserve(schlitz, y):
        r = []
        for t, s in qok:
            if s != schlitz:
                continue
            nach = [tb for tb, yy, ptt in tonb if yy == y and tb >= t]
            if nach:
                r.append(min(nach) - t)
        return r
    z1, z2 = reserve(2, 1), reserve(1, 0)
    Z["z1_takte"] = (min(z1), max(z1), len(z1)) if z1 else None
    Z["z2_takte"] = (min(z2), max(z2), len(z2)) if z2 else None
    if art in ("E", "B", "mac"):
        spaet = [x for x in z1 if x > 17 * sym_takte]
        merke("K6", "Z1: Prüfsumme von D2 liegt vor dem Punkt B des zugehörigen T2 (Reserve in Takten gemessen)",
              (art == "mac" and not z1) or (bool(z1) and min(z1) > 0 and (not spaet or art == "mac")),
              "Reserve min/max %s Takte über %d Pakete, davon %d nach ihrem Punkt B (Naht §8: gerechnet 15 632 im Raster 128)" % (
                  ("%d/%d" % (min(z1), max(z1))) if z1 else "-", len(z1), len(spaet)))
    if art == "F":
        spaet = [x for x in z2 if x > 17 * sym_takte]
        merke("K6", "Z2: Prüfsumme von D1 liegt vor dem Punkt B von T1 (Art F)", bool(z2) and min(z2) > 0 and not spaet,
              "Reserve min/max %s Takte über %d Pakete, davon %d nach ihrem Punkt B (Naht §8: gerechnet 6 928 im Raster 128)" % (
                  ("%d/%d" % (min(z2), max(z2))) if z2 else "-", len(z2), len(spaet)))
    # Z6: Reihenfolge Tonpaket T1 (PKT Typ 8, slot 0) gegen die Planzeile BSPLAN K = J + 1 in der Mitschrift der Software
    P = bsplan(M)
    frueh = spaet = 0
    for p in c1.pakete(M, 0):
        if p["c"] and p["type"] == 8 and p["slot"] == 0:
            J = [K for K in P if (K - 1) % 8 == p["sf"] and ((K - 1) >> 3) & 0xFFFF == p["frame"]]
            if not J:
                continue
            if p["takt"] < P[J[0]]["takt"]:
                frueh += 1
            else:
                spaet += 1
    tkq = [int(z[3]) for z in M.get("TKQ", []) if z[1] == "0"]
    tfd = [int(z[3]) for z in M.get("TFD", []) if z[1] == "0"]
    dauer = [min(q for q in tkq if q >= f) - f for f in tfd if any(q >= f for q in tkq)]
    Z["z6"] = dict(t1_vor_plan=frueh, t1_nach_plan=spaet, erkennung_takte=(min(dauer), max(dauer)) if dauer else None)
    merke("K6", "Z6: Tonpakete entstehen (je Tonfenster t_fft_done -> k_req) und T1 erreicht die Software vor oder nach dem "
          "Plan (nur gemessen; verfehlt es den Tick, wirkt es einen Unterrahmen später, H6)", bool(dauer) or art == "aus",
          "T1 vor dem Plan %d, danach %d; Erkennung %s Takte (Naht §4.4: gezählt 840)" % (
              frueh, spaet, ("%d … %d" % (min(dauer), max(dauer))) if dauer else "-"))
    # Z8: ue_t2_akt gesetzt -> nächster Schlitzauftrag Form 1 des UE (NGF inst form maske n0 t_abs phase)
    t2 = [int(z[3]) for z in M.get("T2AKT", []) if z[1] == "1" and z[2] == "1"]
    ngf = [int(z[5]) for z in M.get("NGF", []) if z[1] == "1" and z[2] == "1"]
    z8 = [min(n for n in ngf if n >= t) - t for t in t2 if any(n >= t for n in ngf)]
    Z["z8_abtastwerte"] = (min(z8), max(z8), len(z8)) if z8 else None
    if art in ("E", "B"):
        merke("K6", "Z8: ue_t2_akt steht mindestens 272 Abtastwerte vor dem Schlitzauftrag des Steuerbereichs", bool(z8) and
              min(z8) >= 272, "Abstand min/max %s Abtastwerte über %d Tonsymbole" % (
                  ("%d/%d" % (min(z8), max(z8))) if z8 else "-", len(z8)))


def _werte(L, merke, Z):
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = c1.lies_log(pre + ".log")
    C = {int(z[1]): {k: int(v, 16) if k == "err_or" else int(v) for k, v in c1.kv(z[2:]).items()} for z in M.get("C1STAT", [])}
    C2 = kv_alle(M, "C2STAT")
    REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    fall = L.get("fall")
    # ------------------------------------------------------------------ K2 Lauf und Software
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = c1.kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(c1.kv(ende[1:]).get("cycles", "0"))
    sw = {int(z[1]): int(z[3]) for z in M.get("SWSTART", [])}
    merke("K2", "Lauf endet am Soll-Unterrahmen, Software beider Seiten gestartet, Ablaufplan ohne Fehler",
          stop == "ende" and sw.get(0) == 0 and sw.get(1) == 0 and not M.get("PLANERR") and not M.get("GLUEERR") and
          not M.get("PLANOFFEN"), "stop=%s, SWSTART %s, PLANERR %d, GLUEERR %d, PLANOFFEN %d" % (
              stop, sw, len(M.get("PLANERR", [])), len(M.get("GLUEERR", [])), len(M.get("PLANOFFEN", []))))
    harq = zahl(C2.get(0, {}), "harq"), zahl(C2.get(1, {}), "harq")
    ton = zahl(C2.get(0, {}), "ton"), zahl(C2.get(1, {}), "ton")
    soll_cfg = 0x312 if fall == "aus" else (0x352 if fall == "ton" else 0x372)
    merke("K5", "NG_CFG beider Seiten wie eingestellt (Musterbetrieb mit Tönen 0x352, MAC 0x372, aus 0x312), VERSION >= 4.0 und "
          "FEATURES[8]", REG.get((0, 0x150)) == soll_cfg and REG.get((1, 0x150)) == soll_cfg and
          (REG.get((0, 0x004), 0) >> 16) >= 4 and (REG.get((0, 0x008), 0) >> 8) & 1 == 1,
          "NG_CFG BS/UE 0x%03x/0x%03x, VERSION 0x%08x, FEATURES 0x%x, Schalter harq %s ton %s" % (
              REG.get((0, 0x150), 0), REG.get((1, 0x150), 0), REG.get((0, 0x004), 0), REG.get((0, 0x008), 0), harq, ton))
    st = {int(z[1]): c1.kv(z[2:]) for z in M.get("SYMTAB", [])}
    merke("K5", "Symboltafel im PL = geladene Tafel (symtab_ng3 mit ton_en, sonst symtab_ng2)", all(
        st.get(i, {}).get("diff") == "0" and st.get(i, {}).get("tafel") == ("ng2" if fall == "aus" else "ng3") for i in (0, 1)),
        str(st))
    # ------------------------------------------------------------------ K4 Modell, K6 Laufzeit der Software
    modell_c2(L, M, pre, merke, Z)
    sende_modell(L, M, pre, merke, Z)
    c1.pruefe_laufzeit(M, merke, Z)
    # ------------------------------------------------------------------ Zähler der PL gegen die Mitschrift
    b2, u2 = C2.get(0, {}), C2.get(1, {})
    toene_bs = zahl(b2, "ton_toene0") + zahl(b2, "ton_toene1")
    toene_ue = sum(zahl(u2, "t1_q%d" % q) for q in range(4)) + sum(zahl(u2, "t2_q%d" % q) for q in range(8)) + \
        zahl(u2, "t1_sr") + zahl(u2, "t2_sr")
    cnt_bs, cnt_ue = REG.get((0, 0x198), -1), REG.get((1, 0x198), -1)
    Z["cnt_ton"] = dict(bs=cnt_bs, bs_pakete=toene_bs, ue=cnt_ue, ue_gelesen=toene_ue)
    # das UE liest UE_TON einmal je Unterrahmen: die Töne der letzten ein bis zwei Unterrahmen fehlen in der Summe
    # (höchstens 5 je Tonsymbol, C2-Naht §2.3); Töne vor dem ersten Lesen gibt es nicht
    merke("K5", "CNT_TON beider Seiten = Mitschrift (BS: Summe der Töne der Tonpakete, genau; UE: Summe der gelesenen "
          "gesendeten Töne, bis auf die letzten Unterrahmen)", cnt_bs == toene_bs and 0 <= cnt_ue - toene_ue <= 20 and
          (fall != "aus" or (cnt_bs == 0 and cnt_ue == 0)),
          "BS CNT_TON %d, Tonpakete %d; UE CNT_TON %d, gelesen %d" % (cnt_bs, toene_bs, cnt_ue, toene_ue))
    pk_bs, pk_ue = [p for p in c1.pakete(M, 0) if p["c"]], [p for p in c1.pakete(M, 1) if p["c"]]
    komb_ist = [sum(1 for p in pk if p["type"] in (0, 1, 4) and p["len"] and not c1.w5(p)["neu"]) for pk in (pk_bs, pk_ue)]
    Z["cnt_komb"] = dict(bs=REG.get((0, 0x19C), -1), ue=REG.get((1, 0x19C), -1), pakete=komb_ist)
    # CNT_HARQ_KOMB zählt Dekodieraufträge mit neu = 0; jedes solche Paket (auch mit falscher Prüfsumme) trägt W5.neu = 0.
    # Ein Auftrag am Laufende kann noch ohne Paket sein (+1).
    merke("K5", "CNT_HARQ_KOMB beider Seiten = Pakete mit W5.neu = 0 (bis auf einen laufenden Auftrag am Ende)", all(
        0 <= REG.get((i, 0x19C), -1) - komb_ist[i] <= 1 for i in (0, 1)), "BS %d (Pakete %d), UE %d (Pakete %d)" % (
            REG.get((0, 0x19C), -1), komb_ist[0], REG.get((1, 0x19C), -1), komb_ist[1]))
    err = [(i, hex(C.get(i, {}).get("err_or", 0))) for i in (0, 1)]
    Z["err_or"] = err
    # C2.15: in jedem Lauf (auch mit Rauschen oder Schwund – beides provoziert keinen Verlust im PL): die vier Verlustzähler
    # beider Seiten 0 und kein Paket mit W5.verloren 1 … 4, CNT_LATE und CNT_COMMIT_DROP 0, kein Plan und keine Zuteilung zu
    # spät, Sender nie begrenzt (CNT_TX_SAT, ERR_STATUS.tx_sat). Bis C2.12 nur in den Läufen ohne Rauschen und ohne CNT_LATE.
    verl_reg = [[REG.get((i, a), -1) for a in (0x188, 0x18C, 0x190, 0x194)] for i in (0, 1)]
    verl_pk = [sum(1 for p in pk if 1 <= c1.w5(p)["verloren"] <= 4) for pk in (pk_bs, pk_ue)]
    late = [REG.get((i, 0x128), -1) for i in (0, 1)]
    drop = [REG.get((i, 0x12C), -1) for i in (0, 1)]
    sat = [REG.get((i, 0x138), -1) for i in (0, 1)]
    cb_, cu_ = C.get(0, {}), C.get(1, {})
    spaet_sw = [cb_.get("plaene_spaet", -1), cu_.get("ul_spaet", -1), cb_.get("late_skip", -1), cu_.get("late_skip", -1),
                cb_.get("late_abort", -1), cu_.get("late_abort", -1)]
    Z["verloren"] = dict(zaehler_bs=verl_reg[0], zaehler_ue=verl_reg[1], pakete=verl_pk, cnt_late=late, cnt_commit_drop=drop,
                         cnt_tx_sat=sat)
    if "stau" in L.get("pruef", []):
        stau_pk = sum(1 for p in pk_bs if c1.w5(p)["verloren"] == 2)
        merke("K2", "provoziert (Dekodierzeit der vierten Sendung in Stufe 14 über dem Schlitzabstand im Raster 128): Rückstau "
              "an der BS – CNT_VERLOREN_STAU = Zahl der Verlustpakete mit Ursache 2 (mindestens 1), alle anderen "
              "Verlustzähler beider Seiten 0; CNT_LATE und CNT_COMMIT_DROP 0, nichts zu spät; Sender nie begrenzt",
              verl_reg[0][1] == stau_pk >= 1 and verl_pk[0] == stau_pk and verl_pk[1] == 0 and
              [verl_reg[0][0]] + verl_reg[0][2:] + verl_reg[1] == [0] * 7 and late == [0, 0] and drop == [0, 0] and
              all(v == 0 for v in spaet_sw) and sat == [0, 0],
              "CNT_VERLOREN F/S/A/D BS %s UE %s, Verlustpakete BS/UE %s (Ursache 2 an der BS: %d); CNT_LATE %s, "
              "CNT_COMMIT_DROP %s, zu spät %s; CNT_TX_SAT %s, ERR_STATUS %s" % (
                  verl_reg[0], verl_reg[1], verl_pk, stau_pk, late, drop, spaet_sw, sat, err))
    else:
        merke("K2", "nichts provoziert: CNT_VERLOREN_FENSTER/STAU/AUFTRAG/DEKODER beider Seiten 0 und kein Paket mit "
              "W5.verloren 1 … 4; CNT_LATE und CNT_COMMIT_DROP 0, kein Plan und keine Zuteilung zu spät; Sender nie begrenzt "
              "(CNT_TX_SAT 0)",
              all(v == 0 for r in verl_reg for v in r) and verl_pk == [0, 0] and late == [0, 0] and drop == [0, 0] and
              all(v == 0 for v in spaet_sw) and sat == [0, 0] and
              not any(C.get(i, {}).get("err_or", 0) & 0x10 for i in (0, 1)),
              "CNT_VERLOREN F/S/A/D BS %s UE %s, Verlustpakete BS/UE %s; CNT_LATE %s, CNT_COMMIT_DROP %s, zu spät (Pläne, "
              "UL, übersprungen BS/UE, abgebrochen BS/UE) %s; CNT_TX_SAT %s, ERR_STATUS %s" % (
                  verl_reg[0], verl_reg[1], verl_pk, late, drop, spaet_sw, sat, err))
    if fall == "ton":
        _werte_ton(L, M, merke, Z, C, C2, pk_bs)
    elif fall == "aus":
        # C2.15: wie in ng/tb/c1 (Bericht C1.11) erteilt die BS vom ersten Unterrahmen an UL-Schlitze; bis das UE
        # synchron ist, sendet es sie nicht, und die BS meldet sie mit falscher Prüfsumme (gemessen 31 = 7·4 + 3 wie in
        # ng/tb/c1 muster_beide). Geprüft wird deshalb: nach dem ersten richtigen UL-Paket ist keines mehr falsch.
        ul_d = [p for p in pk_bs if p["type"] != 8]
        erst = next((i for i, p in enumerate(ul_d) if p["crc_ok"] and p["len"]), len(ul_d))
        spaet_f = sum(1 for p in ul_d[erst:] if not (p["crc_ok"] and p["len"]))
        merke("K3", "aus: kein Paket Typ 8, kein Ton gesendet, Musterbetrieb wie ng/tb/c1 (DL richtig; UL richtig ab dem ersten "
              "gesendeten Schlitz – davor erteilt die BS Schlitze, die das noch nicht synchrone UE nicht sendet)",
              not [p for p in pk_bs if p["type"] == 8] and C.get(0, {}).get("rx_ok", 0) > 20 and
              C.get(1, {}).get("rx_ok", 0) > 20 and spaet_f == 0 and C.get(0, {}).get("rx_falsch", 99) == erst and
              C.get(0, {}).get("rx_muster", 1) + C.get(1, {}).get("rx_falsch", 1) + C.get(1, {}).get("rx_muster", 1) == 0,
              "Typ 8: %d; BS UL richtig/falsch/Muster %s/%s/%s, davon falsch vor dem ersten richtigen %d und danach %d; UE DL "
              "%s/%s/%s" % (len([p for p in pk_bs if p["type"] == 8]), C.get(0, {}).get("rx_ok"), C.get(0, {}).get("rx_falsch"),
                           C.get(0, {}).get("rx_muster"), erst, spaet_f, C.get(1, {}).get("rx_ok"), C.get(1, {}).get("rx_falsch"),
                           C.get(1, {}).get("rx_muster")))
        fristen(M, merke, Z, "aus", L.get("cps", 128))
    else:
        _werte_mac(L, M, merke, Z, C, C2, REG)
    Z["zeilen"] = [" ".join(z[2:])[:1500] for z in M.get("C1ZEILE", []) + M.get("MACZEILE", [])]


def _werte_ton(L, M, merke, Z, C, C2, pk_bs):
    """K3: Musterbetrieb mit Tönen"""
    art, streng = L["ton"], L.get("streng", False)
    bs, ue = tonspur(M)
    P = bsplan(M)
    b2, u2 = C2.get(0, {}), C2.get(1, {})
    ende = L["max_sf"] - 3
    warm = L.get("warm", WARM)
    n_pk = len([p for p in pk_bs if p["type"] == 8])
    merke("K3", "die BS liefert je Tonsymbol ein Paket Typ 8 und die Andockschicht wertet jedes (Zeilen TONSPUR = Pakete)",
          n_pk > 2 * (L["max_sf"] - 12) - 8 and len(bs) == n_pk, "Pakete Typ 8 %d, TONSPUR %d, Unterrahmen %d" % (
              n_pk, len(bs), L["max_sf"]))
    # Erwartung der BS in Python nachgerechnet (unabhängig von phy_ng_bs.c) und Wertung je Tonpaket nach der Anlaufzeit
    abw, verpasst, falsch_q, falsch_s, erk, soll_n, sr_n, t1_falsch, ohne_rb = [], 0, 0, 0, 0, 0, 0, 0, 0
    pegel = []
    for t in bs:
        if not (warm <= t["J"] < ende):
            continue
        soll, alt = soll_toene(art, P, t["J"], t["y"])
        if soll is None:
            continue
        if t["plan"] and soll != t["soll"]:
            abw.append((t["J"], t["y"], hex(soll), hex(t["soll"])))
        m = t["maske"]
        if t["rb"] == 0:
            ohne_rb += 1
        verbraucht = 0
        for tn in range(8):
            if not (soll >> tn) & 1:
                continue
            soll_n += 1
            if (m >> tn) & 1:
                erk += 1
                verbraucht |= 1 << tn
                pegel.append(t["pegel"].get(tn, 0))
            elif alt is not None and (m >> alt) & 1:
                erk += 1
                sr_n += 1
                verbraucht |= 1 << alt
                pegel.append(t["pegel"].get(alt, 0))
            else:
                verpasst += 1
        if (m >> SRTON) & 1:
            sr_n += 1
            verbraucht |= 1 << SRTON
        rest = m & ~verbraucht
        fq, fs = bin(rest & 0xFF).count("1"), bin(rest >> 8).count("1")
        if t["y"] == 0:
            t1_falsch += fq + fs
        else:
            falsch_q += fq
            falsch_s += fs
    Z["toene"] = dict(soll=soll_n, erkannt=erk, verpasst=verpasst, falsch_t2=(falsch_q, falsch_s), falsch_t1=t1_falsch, sr=sr_n,
                      ohne_rauschbezug=ohne_rb, pegel_db=(min(pegel) / 2.0, sum(pegel) / 2.0 / len(pegel), max(pegel) / 2.0)
                      if pegel else None)
    # Mindestzahl (C2.15, nach Messung gesetzt): Art E trägt je DL-Schlitz einen Ton (gemessen 38 in K 26 … 42), die
    # gebündelten Arten B und F tragen je Tonsymbol höchstens einen (gemessen 15 bzw. 17 bei 17 Tonsymbolen im Fenster) –
    # die Schätzung "über 20" aus C2.12 galt nur für Art E.
    soll_min = 20 if art == "E" else 10
    merke("K3", "Erwartung der BS (Feld soll der Zeile TONSPUR) = Rechnung aus BSPLAN nach C2-Naht §2.2/§2.3", not abw and
          soll_n > soll_min, "%d erwartete Quittungstöne in K %d … %d (mindestens %d); Abweichungen %s" % (
              soll_n, warm, ende - 1, soll_min + 1, abw[:4]))
    if streng:
        merke("K3", "ohne Rauschen: jeder erwartete Quittungston erkannt, kein falscher Ton in T2, jedes Tonpaket mit "
              "Rauschbezug", verpasst == 0 and falsch_q == 0 and falsch_s == 0 and ohne_rb == 0,
              "erkannt %d von %d, verpasst %d, falsch in T2 %d/%d (Töne 0–7 / 8–43), in T1 %d (neben eigenem U0/U1 erwartet, "
              "Naht H17 d – nur berichtet), ohne Rauschbezug %d; Pegel min/mittel/max %s dB" % (
                  erk, soll_n, verpasst, falsch_q, falsch_s, t1_falsch, ohne_rb, Z["toene"]["pegel_db"]))
    else:
        merke("K3", "mit Rauschen nahe der Tonschwelle: mindestens die Hälfte der erwarteten Quittungstöne erkannt, höchstens "
              "2 falsche Töne in T2 (Fehlalarm je leerem Ton 4,8e-4, Naht H8)", soll_n > 0 and 2 * erk >= soll_n and
              falsch_q + falsch_s <= 2, "erkannt %d von %d, verpasst %d, falsch %d/%d, T1 %d" % (
                  erk, soll_n, verpasst, falsch_q, falsch_s, t1_falsch))
    # Seite des UE: Tonregel aus den eigenen Prüfsummen, gesendete Töne, Klasse, Anforderung
    gl, ab, of = zahl(u2, "regel_gleich"), zahl(u2, "regel_abw"), zahl(u2, "regel_offen")
    merke("K3", "UE: gesendete Töne (UE_TON[29:16]) = Tonregel aus den eigenen Prüfsummen (Naht §2.3) in jedem Unterrahmen",
          ab == 0 and gl > L["max_sf"] - 20, "gleich %d, abweichend %d, offen %d; Zeilen mit regel a: %s" % (
              gl, ab, of, [(t["K"], hex(t["t1"]), hex(t["t2"]), hex(t["zu"]), hex(t["ok"])) for t in ue if t["regel"] == "a"][:4]))
    kt, ktu = zahl(u2, "sw_kt"), zahl(u2, "sw_ktu")
    merke("K3", "Klasse des UE: mit Art E/B nach jedem quittierten DL-Unterrahmen KT (W5.maske 100), nie KTU; mit Art F nie KT",
          (kt > (L["max_sf"] - 12) // 2 if art in ("E", "B") else kt == 0) and ktu == 0,
          "KT %d, KTU %d, Typ 10 %s, nicht lesbar %s, Treffer %s" % (
              kt, ktu, C.get(1, {}).get("sw_pakete"), C.get(1, {}).get("nicht_lesbar"), C.get(1, {}).get("treffer")))
    so = sum(C.get(1, {}).get("soll_al%d" % a, 0) for a in (1, 2, 3))
    tr = sum(C.get(1, {}).get("treffer_al%d" % a, 0) for a in (1, 2, 3))
    # Mindestzahlen nach der Lauflänge (C2.15; für 46 Unterrahmen wie in C2.12: über 20 Worte, über 40 DL-Pakete)
    merke("K3", "UE trifft die Worte des Musters (in SE2 bei Art E/B) und empfängt die DL-Schlitze richtig",
          so > L["max_sf"] - 26 + (16 if L["max_sf"] < 46 else 0) and
          (tr == so if streng else tr >= so - 3) and C.get(1, {}).get("rx_ok", 0) > L["max_sf"] - 6 and
          C.get(1, {}).get("rx_falsch", 1) + C.get(1, {}).get("rx_muster", 1) == 0,
          "Treffer %d von %d lesbaren, DL richtig/falsch/Muster %s/%s/%s, UL an der BS richtig/falsch %s/%s" % (
              tr, so, C.get(1, {}).get("rx_ok"), C.get(1, {}).get("rx_falsch"), C.get(1, {}).get("rx_muster"),
              C.get(0, {}).get("rx_ok"), C.get(0, {}).get("rx_falsch")))
    sg = zahl(u2, "sr_gesetzt")
    sr_bs = zahl(b2, "sr_erkannt0") + zahl(b2, "sr_erkannt1")
    merke("K3", "Anforderung: das UE setzt sr alle %d Unterrahmen, die BS erkennt den SR-Ton %d bzw. den Ton 2q* + 1" % (
        L["sr"], SRTON), sg > 3 and (sr_bs >= sg - 3 if streng else 2 * sr_bs >= sg - 3) and sr_bs <= sg,
        "gesetzt %d, an der BS erkannt %d (davon ab K %d: %d), beim Lesen noch offen %d" % (
            sg, sr_bs, warm, sr_n, zahl(u2, "sr_offen")))
    Z["bs_c2"] = {k: b2.get(k) for k in ("q_soll0", "q_soll1", "q_erkannt0", "q_erkannt1", "q_verpasst0", "q_verpasst1",
                                           "q_falsch0", "q_falsch1", "s_falsch0", "s_falsch1", "ton_ohne_bezug0",
                                           "ton_ohne_bezug1", "ton_unbekannt0", "ton_unbekannt1")}
    fristen(M, merke, Z, art, L.get("cps", 128))


def _werte_mac(L, M, merke, Z, C, C2, REG):
    """K7 MAC mit Wiederholung und Tönen, K8 Rahmenbuch"""
    pruef = L.get("pruef", [])
    MS = kv_alle(M, "MACSTAT")
    mb, mu = MS.get(0, {}), MS.get(1, {})
    TAP = kv_alle(M, "TAPERG")
    b2, u2 = C2.get(0, {}), C2.get(1, {})
    anm = [(int(z[1]), z[4], int(z[5])) for z in M.get("UEMAC", []) if z[3] == "1"]
    k_anm = anm[0][0] if anm else None
    Z["anmeldungen"] = (k_anm, anm[0][1] if anm else None, anm[0][2] if anm else None)
    merke("K7", "Anmeldung über den alten RA-Burst bis K %d, eine Anmeldung, Nutzer am Ende vorhanden" % ANM_K,
          k_anm is not None and k_anm <= ANM_K and zahl(mb, "anmeldungen") == 1 and zahl(mb, "nutzer") == 1,
          "angemeldet bei K %s, Anmeldungen %s, Nutzer %s, RA %s" % (k_anm, mb.get("anmeldungen"), mb.get("nutzer"),
                                                                    mb.get("ra_ein")))
    Z["dl"] = (zahl(mu, "dl_ok"), zahl(mu, "dl_falsch"), zahl(mu, "dl_verloren"))
    Z["ul"] = (zahl(mb, "ul_ok"), zahl(mb, "ul_falsch"), zahl(mb, "ul_verloren"), zahl(mb, "ul_ohne_signal"))
    Z["harq"] = dict(dl=(zahl(mb, "dl_neu"), zahl(mb, "dl_wdh"), zahl(mb, "dl_quittiert"), zahl(mb, "dl_abgebrochen")),
                     ul=(zahl(mb, "ul_neu"), zahl(mb, "ul_wdh"), zahl(mb, "ul_zugestellt"), zahl(mb, "ul_abgebrochen")),
                     dl_erst=(zahl(mb, "dl_erst_ok"), zahl(mb, "dl_erst_falsch")),
                     ul_erst=(zahl(mb, "ul_erst_ok"), zahl(mb, "ul_erst_falsch")),
                     sendungen_ue=[zahl(u2, "sendungen%d" % i) for i in range(4)],
                     sendungen_bs=[zahl(b2, "sendungen%d" % i) for i in range(4)],
                     kt=zahl(u2, "sw_kt"), ktu=zahl(u2, "sw_ktu"), sr=(zahl(mu, "sr_gesetzt"), zahl(mb, "sr_erkannt"),
                                                                    zahl(mb, "sr_zuteilungen")),
                     art=[zahl(mb, "art_%s" % a) for a in ("e", "b", "f", "aus")])
    # Buchführung der Wiederholung (Bericht C2.7): neu = beendet + offen
    merke("K7", "HARQ-Buchführung der BS geht auf: DL neu = quittiert + abgebrochen + offen, UL neu = zugestellt + abgebrochen "
          "+ offen", zahl(mb, "dl_neu") == zahl(mb, "dl_quittiert") + zahl(mb, "dl_abgebrochen") + zahl(mb, "dl_offen") and
          zahl(mb, "ul_neu") == zahl(mb, "ul_zugestellt") + zahl(mb, "ul_abgebrochen") + zahl(mb, "ul_offen"),
          "DL %s offen %s, UL %s offen %s" % (Z["harq"]["dl"], mb.get("dl_offen"), Z["harq"]["ul"], mb.get("ul_offen")))
    merke("K7", "kein Zustand KTU am UE (Regel (a) des Planers), W5.prozess = Prozess aus dem Wort, Tonregel des UE ohne "
          "Abweichung", zahl(u2, "sw_ktu") == 0 and zahl(mu, "dl_w5_abweichung") == 0 and
          (zahl(u2, "regel_abw") == 0 or not L.get("streng")), "KTU %s, KT %s, W5 abweichend %s, Tonregel gleich/abweichend/"
          "offen %s/%s/%s" % (u2.get("sw_ktu"), u2.get("sw_kt"), mu.get("dl_w5_abweichung"), u2.get("regel_gleich"),
                              u2.get("regel_abw"), u2.get("regel_offen")))
    if "harq" in pruef:
        for ri, neu, wdh, eo, ef in (("dl", "dl_neu", "dl_wdh", "dl_erst_ok", "dl_erst_falsch"),
                                     ("ul", "ul_neu", "ul_wdh", "ul_erst_ok", "ul_erst_falsch")):
            if ri not in pruef:
                continue
            n, w, a, f = zahl(mb, neu), zahl(mb, wdh), zahl(mb, eo), zahl(mb, ef)
            # Erstfehlerrate am Empfänger aus den Paketen (W5.neu = 1; DL am UE, UL an der BS – dort samt der Schlitze ohne
            # Signal); die Wertungen der äußeren Schleife der MAC (a, f) werden daneben berichtet (mit fester Stufe wertet
            # die MAC womöglich nicht). Schätzung "rund 30 % Erstfehler": die Kurve ist steil (NGM_S10_N), deshalb weite
            # Grenzen 5 … 80 %; im Lauf mit der vierten Sendung fällt jede Erstsendung (mindestens 50 %).
            c = u2 if ri == "dl" else b2
            pa, pf = zahl(c, "erst_ok"), zahl(c, "erst_falsch")
            rate = 100.0 * pf / (pa + pf) if pa + pf else -1.0
            lo, hi = (50.0, 100.0) if "vier" in pruef else (5.0, 80.0)
            merke("K7", "%s: Wiederholungen gesendet, Erstfehlerrate der Pakete (W5.neu = 1) zwischen %.0f und %.0f %%"
                  % (ri.upper(), lo, hi), n > (1 if L.get("kurz") else 20) and w > 0 and lo <= rate <= hi,
                  "MAC: neu %d, Wiederholungen %d, Wertungen der äußeren Schleife richtig/falsch %d/%d; Pakete Erstsendung "
                  "richtig/falsch %d/%d = %.1f %% Erstfehler" % (n, w, a, f, pa, pf, rate))
        sx = Z["harq"]["sendungen_ue"] if "dl" in pruef else Z["harq"]["sendungen_bs"]
        if "dl" in pruef or "ul" in pruef:
            merke("K7", "Pakete mit Kombination kommen richtig an (W5.sendungen >= 1 mit richtiger Prüfsumme)%s" % (
                ", auch nach drei kombinierten Sendungen (vierte Sendung)" if "vier" in pruef else ""),
                sum(sx[1:]) > 0 and ("vier" not in pruef or sx[3] > 0), "richtige Pakete nach W5.sendungen 0/1/2/3: %s" % sx)
    if "wort" in pruef:
        merke("K7", "an der Wortschwelle: verfehlte Worte kommen vor (DL-Sendungen ohne Nachweis oder UL ohne Signal) und "
              "werden wiederholt", zahl(mb, "dl_ohne_nachweis") + zahl(mb, "ul_ohne_signal") > 0 and
              zahl(mb, "dl_wdh") + zahl(mb, "ul_wdh") > 0, "DL ohne Nachweis %s, UL ohne Signal %s, Wdh DL/UL %s/%s, Worte "
              "ganz ohne Ton %s" % (mb.get("dl_ohne_nachweis"), mb.get("ul_ohne_signal"), mb.get("dl_wdh"), mb.get("ul_wdh"),
                                    mb.get("dl_worte_verfehlt")))
    if "zwang" in pruef:
        zw = [z for z in M.get("ZWANG", [])]
        ok = bool(zw) and int(zw[0][3]) == 3 and int(zw[0][4]) == min(14, int(zw[0][6]) + 2) and \
            int(zw[0][5]) == min(14, int(zw[0][7]) + 2)
        Z["zwang"] = zw[0][1:] if zw else None
        merke("K7", "Zwang: zwei Stufen über der tragenden je Richtung eingestellt (pl_ngbs_mac_zwang), danach Wiederholungen",
              ok and zahl(mb, "dl_wdh") + zahl(mb, "ul_wdh") > 0, "ZWANG kk plus rc dl ul t_dl t_ul = %s; Wdh DL/UL %s/%s" % (
                  zw[0][1:] if zw else "-", mb.get("dl_wdh"), mb.get("ul_wdh")))
    if "sr" in pruef:
        # Verzögerung UL-Rahmen: TAPTX (Strömung 1) -> TAPRX in Unterrahmen der BS (Takte / 557 056 im Raster 128)
        tx = {int(z[2]): z[0] for z in M.get("TAPTX", []) if z[1] == "1" and len(z) > 4 and z[4] == "1"}
        rx_ = {int(z[2]): z[0] for z in M.get("TAPRX", []) if z[1] == "1" and z[2].isdigit()}
        sf_t = c1.SF_TAKTE[390 if L.get("cps") == 390 else 128]
        dv = [(rx_[n] - tx[n]) / float(sf_t) for n in tx if n in rx_ and n > 0]         # Rahmen 0 ist der Grußrahmen
        Z["sr_verzug_sf"] = (min(dv), sum(dv) / len(dv), max(dv), len(dv)) if dv else None
        # Modell PE:191: 26 ms = 1,5 Unterrahmen bis zum Schlitzende; mit Dekodierung und TAP bis 4 Unterrahmen zugelassen.
        # Die Abfrage reihum käme bei einem Nutzer nur alle 16 Unterrahmen (H13).
        merke("K7", "Anforderung: UL-Rahmen aus der Ruhe lösen SR-Töne aus, die BS erkennt sie und teilt zu; der Rahmen ist im "
              "Mittel nach höchstens 4 Unterrahmen am Netz", zahl(mu, "sr_gesetzt") > 0 and zahl(mb, "sr_erkannt") > 0 and
              zahl(mb, "sr_zuteilungen") > 0 and bool(dv) and sum(dv) / len(dv) <= 4.0,
              "SR gesetzt (UE-MAC) %s, erkannt %s, Zuteilungen %s; Verzug min/mittel/max %s Unterrahmen über %d Rahmen" % (
                  mu.get("sr_gesetzt"), mb.get("sr_erkannt"), mb.get("sr_zuteilungen"),
                  ("%.2f/%.2f/%.2f" % Z["sr_verzug_sf"][:3]) if dv else "-", len(dv)))
    # ------------------------------------------------------------------ K8 Rahmenbuch
    for f, ab_key in (("dl", "dl_abgebrochen"), ("ul", "ul_abgebrochen")):
        t = TAP.get(f, {})
        fehlt, ab = zahl(t, "fehlt"), zahl(mb, ab_key) + (zahl(mu, "dl_nie_richtig") if f == "dl" else 0)
        Z["tap_%s" % f] = (zahl(t, "gegeben"), zahl(t, "angekommen"), fehlt)
        # ein abgebrochener Block trägt höchstens die Segmente weniger Rahmen (kleinster Rahmen 22 Byte, größter Block 433):
        # grobe Schranke 8 Rahmen je Block
        merke("K8", "Rahmenbuch %s: kein Rahmen doppelt, außer der Reihe, verändert, fremd oder unzulässig; es fehlt keiner, "
              "außer Blöcke wurden abgebrochen" % f.upper(), all(zahl(t, k) == 0 for k in ("doppelt", "reihenfolge", "inhalt",
                                                                                         "fremd", "unzulaessig")) and
              (fehlt == 0 or (not L.get("streng") and fehlt <= 8 * ab)) and
              (zahl(t, "angekommen") > 0 or zahl(t, "gegeben") == 0 or (f == "dl" and "dl_tot" in pruef)),
              "gegeben %s, ganz %s, angekommen %s, fehlt %d (abgebrochene Blöcke %d), unterwegs %s, doppelt %s, Reihenfolge %s, "
              "Blockenden zugestellt/abgebrochen %s/%s" % (t.get("gegeben"), t.get("ganz"), t.get("angekommen"), fehlt, ab,
                                                          t.get("unterwegs"), t.get("doppelt"), t.get("reihenfolge"),
                                                          t.get("blk_zugestellt"), t.get("blk_abgebrochen")))
    if M.get("TAPFEHL"):
        Z["tap_fehler"] = " ".join(M["TAPFEHL"][0][1:])
    fristen(M, merke, Z, "mac", L.get("cps", 128))


# ---------------------------------------------------------------------------------------------------- Schritte
def schritt_bau():
    shutil.rmtree(OBJ, ignore_errors=True)
    rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ, RTL], os.path.join(LOG, "bau.log"), timeout=900)
    P = [("K1", "Bau: Verilator-Modell tb_c2 (zwei ng_core, Stand C2), Rahmen, hnap_ng im Musterbetrieb (ohne MAC)",
          rc == 0 and "bau ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, aus.strip().splitlines()[-1][:200] if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau.json"), "w"))
    return P


def schritt_bau_mac():
    rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), OBJ], os.path.join(LOG, "bau_mac.log"), timeout=900)
    P = [("K1", "Bau MAC: Vtb_mac = Rahmen + Modell + hnap_ng mit neuer MAC (HNAP_NG_MAC = 1, ng/mac/src) und TAP-Ersatz c2_tap.c",
          rc == 0 and "bau mac ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, " / ".join(aus.strip().splitlines()[-3:])[:300]
                                                                  if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau_mac.json"), "w"))
    return P


def schritt_sw():
    """fpga_ng/sw: hnap_ng nativ ohne und mit MAC, alles für ARM (arm-static-c2); Aufrufprüfung der neuen Schalter"""
    P = []
    nat, nat_mac, arm = os.path.join(B, "sw", "native"), os.path.join(B, "sw", "native_mac"), os.path.join(B, "sw", "arm")
    for d in (nat, nat_mac, arm):
        shutil.rmtree(d, ignore_errors=True)
    mk = "make"
    schritte = [("hnap_ng nativ ohne MAC (NG_MAC=0)", [mk, "-C", SW, "-j", "4", "OUT=" + nat, "ng"], os.path.join(nat, "hnap_ng")),
                ("hnap_ng nativ mit MAC (NG_MAC=1)", [mk, "-C", SW, "-j", "4", "OUT=" + nat_mac, "NG_MAC=1", "ng"],
                 os.path.join(nat_mac, "hnap_ng")),
                ("alles für ARM, statisch (arm-static-c2: hnap_pl, hnapctl, hnap_ng, hnap_ng_mac)",
                 [mk, "-C", SW, "-j", "4", "ARM_OUT=" + arm, "arm-static-c2"], os.path.join(arm, "hnap_ng_mac"))]
    for text, cmd, ziel in schritte:
        rc, aus, sek = c1.lauf_cmd(cmd, os.path.join(LOG, "sw_%s.log" % os.path.basename(os.path.dirname(ziel))), timeout=480)
        warn = sum(1 for z in aus.splitlines() if "warning:" in z)
        P.append(("K1", "Software: %s" % text, rc == 0 and os.path.exists(ziel), "rc=%d, %.0f s, %d Warnungen" % (rc, sek, warn)))
    hn, hm = os.path.join(nat, "hnap_ng"), os.path.join(nat_mac, "hnap_ng")
    if os.path.exists(hn) and os.path.exists(hm):
        r = [c1.lauf_cmd(a, None, timeout=20)[0] for a in (
            [hn, "--help"], [hn, "-r", "bs", "--muster", "dl", "--ton", "X"], [hn, "-r", "bs", "--ton", "E"],
            [hn, "-r", "bs", "--muster", "dl", "--srton", "9"], [hm, "-r", "bs", "--zwang", "2", "--stufe", "3"],
            [hm, "-r", "bs", "--quittung", "Q"], [hn, "-r", "bs", "--muster", "dl", "--kein-harq"])]
        P.append(("K1", "hnap_ng: Hilfe Exit 0; falsches --ton, --ton ohne --muster, --srton ohne --ton, --zwang mit --stufe, "
                  "falsche --quittung, --kein-harq mit --muster je Exit 2", r == [0, 2, 2, 2, 2, 2, 2], "Exit %s" % r))
    json.dump(dict(P=P), open(os.path.join(ERG, "_sw.json"), "w"))
    return P


def schritt_lauf(namen, nur_werten=False, nur_sim=False):
    laeufe = [L for L in ALLE if L["name"] in namen]
    P, sek = [], {}
    if not nur_werten:
        with multiprocessing.Pool(JOBS) as pool:
            erg = pool.map(sim_einer, [(L, os.path.join(OBJ, "Vtb"), LAUF) for L in laeufe], chunksize=1)
        for n, rc, s in erg:
            sek[n] = s
            json.dump(dict(sek=s, rc=rc), open(os.path.join(ERG, "_sim_%s.json" % n), "w"))
            if rc != 0:
                P.append(("K2", "%s: Simulation läuft durch" % n, False, "rc=%d" % rc))
        if nur_sim:
            return P + [("K2", "%s: simuliert (Auswertung mit --werte)" % n, rc == 0, "%.0f s" % s) for n, rc, s in erg]
    with multiprocessing.Pool(JOBS) as pool:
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


GEGEN = [("c1", ["_bau", "_bau_mac", "muster_dl", "muster_ul", "muster_beide", "sprung", "ablage300", "anmeldung", "beide"],
          "Betrieb C1 (harq_en = ton_en = 0, NG_CFG 0x312) mit dem RTL und der Software von C2"),
         ("m2", ["_lint", "stufen", "last14", "last14_390", "muster7"], "alter Betrieb (sw_en = 0, hnap_pl) mit dem RTL von C2")]


def schritt_gegenprobe():
    """K9 (C2.15, Auftrag Nr. 3): Gegenproben in ng/tb/c1 und ng/tb/m2. Die Läufe fahren deren eigene Skripte (Aufrufe im Kopf
    und im Makefile); hier werden nur ihre Ergebnisdateien build/erg/<lauf>.json gelesen: vorhanden, jünger als jede Datei
    von ng/rtl und jede Quelle von fpga_ng/sw und ng/mac/src, kein fehlgeschlagener Prüfpunkt."""
    import glob
    quellen = glob.glob(os.path.join(RTL, "*.v")) + glob.glob(os.path.join(RTL, "rom", "*.hex")) + \
        glob.glob(os.path.join(SW, "*.[ch]")) + glob.glob(os.path.join(NG, "mac", "src", "*.[ch]"))
    t_q = max(os.path.getmtime(q) for q in quellen)
    P = []
    for tb, namen, text in GEGEN:
        for n in namen:
            pf = os.path.join(NG, "tb", tb, "build" + RTL_NAME, "erg", n + ".json")
            if not os.path.exists(pf):
                P.append(("K9", "Gegenprobe ng/tb/%s %s: %s" % (tb, n.lstrip("_"), text), False, "Ergebnis fehlt: %s" % pf))
                continue
            pp = json.load(open(pf))["P"]
            fehl = [x for x in pp if not x[2]]
            alt = os.path.getmtime(pf) < t_q
            P.append(("K9", "Gegenprobe ng/tb/%s %s: %s" % (tb, n.lstrip("_"), text), not fehl and not alt and len(pp) > 0,
                      "%d Prüfpunkte, %d fehlgeschlagen%s; Ergebnis vom %s%s" % (
                          len(pp), len(fehl), (" (erster: %s)" % fehl[0][1][:120]) if fehl else "",
                          datetime.datetime.fromtimestamp(os.path.getmtime(pf)).strftime("%Y-%m-%d %H:%M"),
                          " – ÄLTER als die Quellen" if alt else "")))
    json.dump(dict(P=P), open(os.path.join(ERG, "_gegenprobe.json"), "w"))
    return P


# ---------------------------------------------------------------------------------------------------- Mutanten (C2.15)
# Empfindlichkeit der Systemprobe: je Mutant eine Kopie von ng/rtl mit EINER geänderten Zeile, eigenes Kompilat, ein Lauf,
# dieselbe Auswertung. Erkannt = der genannte Prüfpunkt des Laufs schlägt fehl. (name, Datei, alt, neu, Lauf, Text, Prüfpunkt)
MUTANTEN = [
    ("m_komb", "ng_rx_ctl.v", "dj_neu       <= neu_w;", "dj_neu       <= 1'b1;", "harq_ul",
     "ng_rx_ctl: jeder Dekodierauftrag mit neu = 1 (keine Kombination der Wiederholungen)", "BS: Pakete 0xA7"),
    ("m_ok", "ng_tx_ctl.v", "wire [3:0] b_ok    = {tok3_r, tok_r} & b_s;", "wire [3:0] b_ok    = b_s;", "harq_dl",
     "ng_tx_ctl: Quittungston für jeden zugeteilten Schlitz ohne Blick auf die Prüfsumme", "UE: Sendestrom"),
    ("m_pegel", "ng_ton_det.v", "localparam signed [17:0] KP     = 18'sd1541;", "localparam signed [17:0] KP     = 18'sd1540;",
     "ton_e", "ng_ton_det: Pegelbyte mit dem Faktor 1540 statt 1541", "BS: Pakete 0xA7"),
]
MUT = os.path.join(B, "mut")


def schritt_mut_bau():
    """Kompilate der Mutanten (nacheinander, je bau.sh mit -j 4 und bei MAC-Läufen bau_mac.sh; rund 40 s je Mutant)"""
    import glob
    P = []
    shutil.rmtree(MUT, ignore_errors=True)
    for name, datei, alt, neu, lauf, text, pp in MUTANTEN:
        d = os.path.join(MUT, name)
        os.makedirs(os.path.join(d, "rtl"))
        for f in glob.glob(os.path.join(RTL, "*.v")):
            shutil.copy(f, os.path.join(d, "rtl"))
        q = os.path.join(d, "rtl", datei)
        t = open(q).read()
        n = t.count(alt)
        if n == 1:
            open(q, "w").write(t.replace(alt, neu))
        rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), os.path.join(d, "obj"), os.path.join(d, "rtl")],
                                   os.path.join(LOG, "mut_%s_bau.log" % name), timeout=900)
        L = [x for x in ALLE if x["name"] == lauf][0]
        if rc == 0 and L.get("vtb"):
            rc, aus, sek = c1.lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), os.path.join(d, "obj")],
                                       os.path.join(LOG, "mut_%s_bau_mac.log" % name), timeout=900)
        P.append(("K10", "Mutant %s gebaut (%s, Anker genau einmal)" % (name, datei), n == 1 and rc == 0,
                  "Anker %d-mal, rc=%d" % (n, rc)))
    json.dump(dict(P=P), open(os.path.join(ERG, "_mut_bau.json"), "w"))
    return P


def _mut_einer(m):
    name, datei, alt, neu, lauf, text, pp = m
    d = os.path.join(MUT, name)
    L = dict([x for x in ALLE if x["name"] == lauf][0], dir=os.path.join(d, "lauf"))
    n, rc, sek = sim_einer((L, os.path.join(d, "obj", "Vtb"), os.path.join(d, "lauf")))
    if rc != 0:
        return name, rc, sek, None
    return name, rc, sek, werte_lauf(L)[1]


def schritt_mutanten():
    """Läufe der Mutanten nebeneinander (höchstens 4), Auswertung wie im Hauptlauf; danach build/mut löschen"""
    with multiprocessing.Pool(min(JOBS, len(MUTANTEN))) as pool:
        erg = pool.map(_mut_einer, MUTANTEN, chunksize=1)
    P = []
    for (name, datei, alt, neu, lauf, text, pp), (_, rc, sek, PP) in zip(MUTANTEN, erg):
        fehl = [x for x in (PP or []) if not x[2]]
        ziel = [x for x in fehl if pp in x[1]]
        P.append(("K10", "Mutant %s erkannt – %s; Lauf %s, erwartet: Prüfpunkt „%s …“ schlägt fehl" % (name, text, lauf, pp),
                  rc == 0 and bool(ziel), "rc=%d, %.0f s; %d von %d Prüfpunkten fehlgeschlagen: %s" % (
                      rc, sek, len(fehl), len(PP or []), "; ".join("%s %s" % (x[0], x[1].split(": ", 1)[-1][:70]) for x in fehl)[:900])))
    json.dump(dict(P=P), open(os.path.join(ERG, "_mutanten.json"), "w"))
    shutil.rmtree(MUT, ignore_errors=True)
    return P


def aufraeumen():
    """Kompilate und alle Dateien über 1 MB in build/ löschen (CLAUDE.md, Platte); kleine Ergebnisdateien bleiben"""
    for u in ("v", "c", "cm"):
        shutil.rmtree(os.path.join(OBJ, u), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for f in dateien:
            p = os.path.join(wurzel, f)
            if not os.path.islink(p) and os.path.getsize(p) > (1 << 20):
                os.remove(p)


def schritt_abschluss():
    pruef, KZ, fehlt = [], {}, []
    for n in ("_bau", "_sw", "_bau_mac", "_gegenprobe", "_mut_bau", "_mutanten"):
        p = os.path.join(ERG, n + ".json")
        if os.path.exists(p):
            pruef += [tuple(x) for x in json.load(open(p))["P"]]
        else:
            fehlt.append(n)
    for L in ALLE:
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
    res = "NG_TB_RESULT c2 %s checks=%d failed=%d" % ("PASS" if nfail == 0 else "FAIL", len(pruef), nfail)
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    T = ["# ng/tb/c2 – zwei Kerne ng_core (Stand C2) mit hnap_ng: Musterbetrieb mit Tönen und neue MAC mit Wiederholung und Tönen",
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     Schritte bau, sw, bau_mac, teil1 … teil4, werte1 … werte4, gegenprobe, abschluss von ng/tb/c2/Makefile (jeder "
         "für sich in hnap.slice); die Gegenproben selbst laufen in ng/tb/c1 und ng/tb/m2 (Makefile, Schritt gegenprobe)",
         "Werkzeuge:  %s, Python %s" % (v, sys.version.split()[0]),
         "Sollwerte:  ng/sim/rahmen_fest_rx.py (Stand C2: Pakete 0xA7 beider Seiten samt Typ 8 und der HARQ-Felder), "
         "ng/sim/rahmen_fest.py (Sendestrom beider Seiten am Kernausgang samt Tonsymbolen, Szenario aus der Mitschrift), "
         "Erwartung der Töne in Python aus den Plänen der BS nachgerechnet (C2-Naht §2.2, §2.3)",
         "Ergebnis:   " + res, "", "Läufe (Kennzahlen aus build/erg/<name>.json):"]
    for L in ALLE:
        Z = KZ.get(L["name"], {})
        T.append("  %-13s %-5s %3d Unterrahmen%s  [%.0f s]" % (L["name"], L.get("scen", "muster"), L["max_sf"],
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
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(T) + "\n")
    aufraeumen()
    print(res)
    return nfail


def main():
    a = sys.argv[1:]

    def zeige(P):
        for k, t, ok, w in P:
            print("%-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", t, w), flush=True)
        return sum(1 for p in P if not p[2])
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--plan" and len(a) > 1:
        for L in ALLE:
            if L["name"] == a[1]:
                print("# %s: %s max_sf=%d\n%s" % (L["name"], {k: v for k, v in L.items() if k not in ("plan", "name")}, L["max_sf"],
                                                 "\n".join(L["plan"])))
                return 0
        return 2
    for d in (B, LAUF, LOG, ERG):
        os.makedirs(d, exist_ok=True)
    if a[0] == "--bau":
        return 1 if zeige(schritt_bau()) else 0
    if a[0] == "--bau-mac":
        return 1 if zeige(schritt_bau_mac()) else 0
    if a[0] == "--sw":
        return 1 if zeige(schritt_sw()) else 0
    if a[0] in ("--lauf", "--werte", "--sim") and len(a) > 1:
        namen = a[1].split(",")
        unbekannt = [n for n in namen if n not in [L["name"] for L in ALLE]]
        if unbekannt:
            print("unbekannte Läufe: %s" % unbekannt)
            return 2
        return 1 if zeige(schritt_lauf(namen, a[0] == "--werte", a[0] == "--sim")) else 0
    if a[0] == "--mutanten-bau":
        return 1 if zeige(schritt_mut_bau()) else 0
    if a[0] == "--mutanten":
        return 1 if zeige(schritt_mutanten()) else 0
    if a[0] == "--gegenprobe":
        return 1 if zeige(schritt_gegenprobe()) else 0
    if a[0] == "--abschluss":
        return 1 if schritt_abschluss() else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
