#!/usr/bin/env python3
"""run_m2.py – Prüfstand des NG-Empfangs im Kern (ng/fpga/einbau_plan.md §4 A9–A13, ng/fpga/einbau_m2.md §4): zwei Kerne
ng_core (Basisstation und Endgerät, tb_m2.v) mit der PS-Software aus fpga_ng/sw (m2_main.cpp, m2_glue.c). Jedes RXQ-Paket
beider Seiten wird Wort für Wort mit dem Rahmen-Empfangsmodell ng/sim/rahmen_fest_rx.py verglichen (0xA6 und 0xA5), der
Sendestrom der BS mit ng/sim/rahmen_fest.py, der alte Empfang des UE mit ng/tb/m1/ue_modell.py.

Aufruf (jeder Schritt unter 600 s; schwere Schritte nur in der Slice, siehe Makefile):
  run_m2.py --lint                 K1: Lint (ng_top, HNAP_DBG = 0, Board-Hülle mit drei Werkzeugen, Prüfstandshülle)
  run_m2.py --bau                  Kompilat build/obj
  run_m2.py --lauf A,B,…           Läufe simulieren (höchstens 4 nebeneinander) und auswerten -> build/erg/<name>.json
  run_m2.py --sim A,B,…            nur simulieren (lange Läufe: Auswertung danach mit --werte)
  run_m2.py --werte A,B,…          nur auswerten (Ströme der Läufe müssen noch da sein)
  run_m2.py --mutanten-bau a-b     Mutanten Nr. a … b bauen (nacheinander, -j 4)
  run_m2.py --mutanten-lauf a-b    ihre Läufe und Auswertung -> build/erg/mut_<Nr>.json
  run_m2.py --abschluss            ergebnis.txt aus allen build/erg/*.json, Baureste löschen
  run_m2.py --alles                alles nacheinander (rund 30 min, überschreitet 600 s)
Umgebungsvariable NG_RTL=<dir>: anderer Stand der ng_*-Module (C2.4; Vorgabe ng/rtl) - Bauordner build_<Name>, siehe unten.

Läufe (Szenario UL = beide Seiten mit der unveränderten MAC, Anmeldung am UE von Hand wie ng/tb/m1; Kanal: Verzögerung
3 Abtastwerte je Richtung; 128 Takte je Abtastwert, wenn nicht anders genannt; Ablaufplan je Lauf in build/lauf/<name>.plan):
  stufen      (a)(b) alle 15 Stufen nacheinander in beiden Richtungen (je 3 Unterrahmen), davor Broadcast mit bc_stufe;
              RA, ULCTRL
  last14      (c) Stufe 14: vier DL-Schlitze in Folge, dann vier UL-Schlitze in Folge, jeweils auch mit falscher
              Stufe im Empfänger (13 statt 14: jeder Schlitz braucht 20 Durchläufe) – kein verlorener Schlitz; dazu drei
              Arbiter-Proben (tb_m2.v, Eingang halt): altes Paket wartet auf NG-Paket und umgekehrt
  last14_390  (c) dasselbe kürzer mit 390/391 Takten je Abtastwert
  rausch_p/_m (d) alle 15 Stufen bei Es/N0 = Schwelle der Stufe + 3 dB, Pegel 0/−6/−12/−18 dB, Ablage +300 → +400 Hz
              bzw. −300 → −400 Hz (Sprung um 100 Hz mitten im Lauf)
  leer        (e) zugewiesene Schlitze ohne Sendung, USERTAB.valid = 0, Stufe 15 (USERTAB, UE_ID, NG_CFG), bc_stufe
              falsch, Kontext gelöscht
  stoer       (f) Paketstrom 0xA6 angehalten (Überlast, beide Seiten nacheinander), Sync-Verlust des UE mitten im Schlitz
  neustart    (f) tb_restart der BS mitten in einem UL-Schlitz (Abtaststrobes ausgesetzt)
  muster7     Prüfmuster Stufe 7 wie ng/tb/m1 (Sendestrom = rahmen_fest, keine Zuweisung: kein Paket 0xA6)
  echt        Anmeldung über die MAC (ohne Handeingriff), danach Stufenwechsel über mac_bs_set_mcs – Zusatz
  mut         Bezugslauf der Mutanten (g): Rauschen 20 dB, Ablage ±200 Hz, Broadcast, Stufen 2, 5, 8; mit dem
              unveränderten RTL muss er bestehen, mit jedem Mutanten in mindestens einem Prüfpunkt scheitern
Systemprobe M2 (Auswertung zusätzlich in m2_system.py; echter Ablauf = Anmeldung über die MAC ohne Handeingriff):
  sys_a … sys_d   (1) Anmeldung, Rahmen am TAP-Ersatz (m2_tap.c) in beiden Richtungen, alle 15 Stufen je Richtung durch
              die Stufenanfrage des UE wie hnap_pl -m/-u; jeder Rahmen muss unverändert ankommen (außer im Stufenwechsel
              der MAC), kein Paket mit falscher Prüfsumme außer bei ungleicher Stufe von Sender und Empfänger
  sys_dauer   (1) Dauerlauf über mehr als 20 Rahmen in Stufe 7, Rahmen 18 … 1514 Byte (MTU), jeder kommt an
  zeit_p2/_m1/_m2  Zeitlage des UL: Fenster der BS um +2/−1/−2 Abtastwerte verschoben (NG_N0_KORR_BS)
  takorr      UE mit --ta-korr -2 (Befund: der alte ULCTRL-Empfang verträgt das im Prüfstand nicht)
  st30_N, st90_N  (3) Kanal wie auf der gemessenen Strecke (Schwund 30 bzw. 90 Hz, 25 dB), Stufe N = 0, 2, 5, 7, 10, 12,
              14: Anteil richtig empfangener Schlitze DL und UL, daneben der Offline-Dekoder auf denselben Abtastwerten
  sys_strecke (3) echter Ablauf samt Stufenwechsel auf dem Streckenkanal (Rückfallregel der DL-Stufe in fpga_ng/sw)
Befunde des Funkversuchs M2 (m2_neustart.py; Auswertung ohne Modelle, nur Mitschrift):
  neu_ue, neu_bs (+ _alt)  Neustart der Software einer Seite ohne Hochlauf, mit Teil-Reset beim Start bzw. wie bis M2
  rf_a … rf_d   Rückfallregel der DL-Stufe ohne/mit Schonfrist, Quittung da/verloren
  --saett       Sendersättigung: Sendestrom der BS und Ratenwandler x8 nachgerechnet (Prüfpunkte K8)
Prüfpunkte: K1 Lint/Bau, K2 Lauf und Software, K3 Pakete = Modell, K4 Sendestrom/Sendebytes, K5 Abdeckung je Fall,
K6 Zeiten, K7 Mutanten, K8 Sendersättigung. Letzte Zeile von ergebnis.txt: NG_TB_RESULT m2 PASS|FAIL checks=<n> failed=<m>.
"""
import datetime
import json
import multiprocessing
import os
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
LAUF = os.path.join(B, "lauf")
LOG = os.path.join(B, "log")
MUT = os.path.join(B, "mut")
ERG = os.path.join(B, "erg")
ERGEBNIS = os.path.join(HERE, "ergebnis%s.txt" % RTL_NAME)
JOBS = 4
SYM = 68
SF_SMP = 4352
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
for _p in (os.path.join(NG, "sim"), os.path.join(NG, "tb", "m1"), os.path.join(WURZEL, "fpga", "model")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Es/N0 bei 1 % Blockfehlern je Stufe (ng/sim/ergebnis/leiter.txt:4-18, geschätzter Kanal, eine Sendung)
SCHWELLE = (-0.31, 1.19, 2.78, 4.49, 5.50, 7.49, 10.01, 11.32, 12.63, 14.88, 16.48, 18.13, 19.53, 21.50, 23.43)
IDX_VON_STUFE = [1, 2, 0] + list(range(3, 15))      # fpga_ng/sw/pl_tbs.c: Index 0 -> Stufe 2, 1 -> 0, 2 -> 1, n -> n
QREF_DL = {0: 4, 1: 19, 2: 34, 3: 49}               # erstes Symbol der DL-Schlitze (symtab_ng1)
QREF_UL = {0: 0, 1: 15, 2: 34, 3: 49}
VERZ = 3


# ---------------------------------------------------------------------------------------------------- Ablaufpläne
def stufenwechsel(K, stufe):
    """Wechsel beider Richtungen auf die Stufe, wirksam ab Unterrahmen K (DL und UL): die MAC der BS plant K beim
    SF_TICK (K − 1, 40); das UE entscheidet Schlitz 3 von K − 1 bei Symbol 49 und Schlitz 0 von K bei Symbol 4; der
    UL-Unterrahmen K liegt an der BS in der Sendezeit (K, 34) … (K + 1, 33), sein letzter Vorgänger-Schlitz beginnt
    bei (K, 19)."""
    i = IDX_VON_STUFE[stufe]
    return ["%d 30 B dlidx %d" % (K - 1, i), "%d 52 U dlidx %d" % (K - 1, i), "%d 52 U ulidx %d" % (K - 1, i),
            "%d 22 B ulidx %d" % (K, i)]


def plan_stufen(rausch=None):
    """alle 15 Stufen je 3 Unterrahmen ab K = 20; rausch = None | +1 | −1 (Vorzeichen der Ablage im DL)"""
    p = ["10 20 B verkehr 2 500", "10 20 U verkehr 2 500", "11 20 B rundruf 1 40", "17 20 B rundruf 0 40"]
    if rausch:
        # bis zur ersten Stufe: Stufe 2 mit Schwelle + 3 dB, Ablage 300 Hz (DL) bzw. −300 Hz (UL, gleicher Oszillator)
        p += ["0 0 M kanal 0 %.2f 0 %d" % (SCHWELLE[2] + 3, 300 * rausch), "0 0 M kanal 1 %.2f 0 %d" % (SCHWELLE[2] + 3, -300 * rausch)]
    for st in range(15):
        K = 20 + 3 * st
        p += stufenwechsel(K, st)
        if rausch:
            g = (0, -6, -12, -18)[(st + (0 if rausch > 0 else 2)) % 4]
            f = (300 if K < 41 else 400) * rausch          # Sprung um 100 Hz bei K = 41 (DL) bzw. (41, 34) (UL)
            # DL: Schlitz 3 von K − 1 ist am UE bei (K − 1, 63) + 20 Abtastwerte zu Ende. UL: die Empfangszeit der BS
            # liegt 34 Symbole + 17 Abtastwerte hinter der Sendezeit – Schlitz 3 des UL-Unterrahmens K − 1 endet bei
            # (K, 33) + 17, Schlitz 0 von K beginnt bei (K, 34) + 17: umgeschaltet wird im Leersymbol dazwischen
            p += ["%d 0 M kanal 0 %.2f %d %d" % (K, SCHWELLE[st] + 3, g, f),
                  "%d 34 M kanal 1 %.2f %d %d" % (K, SCHWELLE[st] + 3, g, -f)]
    return p


def plan_last14(kurz=False):
    """Stufe 14. 2 Rahmen zu 500 Byte je Unterrahmen füllen genau vier Schlitze (je Rahmen zwei Teilstücke). Die MAC
    weist DL-Schlitz 0/1 nicht zu, wenn der Nutzer im Unterrahmen davor UL-Schlitz 2/3 hatte (Halbduplex) – deshalb
    erst nur DL-Verkehr, dann nur UL-Verkehr (die erste UL-Anforderung geht mit dem ULCTRL von Unterrahmen 17 bzw. 25).
    Falsche Stufe im Empfänger (13 statt 14) an der Software vorbei: jeder Schlitz braucht 20 Durchläufe."""
    p = ["10 20 B verkehr 2 500", "10 20 U verkehr 0 60"] + stufenwechsel(12, 14)
    if not kurz:
        p += ["15 60 M stau 1 3",                                             # Arbiter: DLCTRL-Paket trifft in ein NG-Paket
              "17 60 M stau 1 2",                                             # Arbiter: NG-Wort wartet auf das DLCTRL-Paket
              "33 50 M stau 0 2",                                             # dasselbe an der BS (ULCTRL des Unterrahmens 33)
              "20 22 U wr 80 d12", "24 22 U wr 80 e12",                       # UE_ID.stufe_dl = 13, zurück auf 14
              "23 20 B verkehr 0 60", "23 20 U verkehr 2 500",                # ab K ≈ 27: vier UL-Schlitze in Folge
              "34 22 B wr 3008 1b", "39 22 B wr 3008 1d"]                     # USERTAB[2] = valid | 13 << 1, zurück
    else:
        p += ["15 20 B verkehr 0 60", "15 20 U verkehr 2 500", "24 22 B wr 3008 1b"]
    return p


def plan_leer():
    return ["10 20 B verkehr 2 500", "10 20 U verkehr 2 500", "18 20 B rundruf 1 300",
            "21 34 M aus 1 1", "23 34 M aus 1 0",              # UL stumm: zugewiesene Schlitze ohne Sendung
            "25 22 B wr 3008 0", "27 22 B wr 3008 5",          # USERTAB[2].valid = 0, zurück (valid, Stufe 2)
            "29 22 B wr 3008 1f", "31 22 B wr 3008 5",         # Stufe 15
            "33 22 U wr 80 f12", "35 22 U wr 80 212",          # UE_ID.stufe_dl = 15
            "37 22 U wr 150 30f", "39 22 U wr 150 305",        # NG_CFG.bc_stufe = 15, dann 5 (falsche Stufe)
            "41 22 U wr 150 302",
            "43 22 B wr c0 22"]                                # CTX_CMD: Kontext des Nutzers 2 löschen


def plan_stoer():
    return ["10 20 B verkehr 2 500", "10 20 U verkehr 2 500",
            "21 0 M stau 0 1", "24 0 M stau 0 0",              # BS: Paketstrom 0xA6 drei Unterrahmen angehalten
            "27 0 M stau 1 1", "30 0 M stau 1 0",              # UE ebenso
            "33 22 M aus 0 1", "41 0 M aus 0 0"]               # DL stumm ab Symbol 22 (mitten in Schlitz 1): Sync-Verlust


def plan_neustart():
    # (28, 10) Sendezeit der BS = Empfangszeit (27, 40): mitten im UL-Schlitz 2 (Symbole 34 … 47), den die MAC bei
    # reichlich UL-Verkehr in jedem Unterrahmen außer 0 und 2 zuweist; 60 Strobes > LOST_CLKS (4096 Takte)
    return ["10 20 B verkehr 1 60", "10 20 U verkehr 2 500", "28 10 M pause 0 60"]


def plan_echt():
    return ["12 20 B verkehr 2 500", "12 20 U verkehr 2 500", "26 30 B setmcs dl 5", "30 30 B setmcs ul 7"]


def plan_mut():
    return ["0 0 M kanal 0 20 0 200", "0 0 M kanal 1 20 0 -200", "10 20 B verkehr 2 500", "10 20 U verkehr 2 500",
            "11 20 B rundruf 1 40", "14 20 B rundruf 0 40"] + stufenwechsel(15, 5) + stufenwechsel(21, 8)


# ---------------------------------------------------------------------------------------------------- Systemprobe M2
import m2_system as ms           # noqa: E402

# größte Rahmenlänge am TAP-Ersatz je Stufe: rund zwei Drittel dessen, was die Stufe je Unterrahmen in einer Richtung
# trägt (ein Teilstück je Schlitz, TBS − 5 Byte; Stufe 0/1 höchstens 32 Teilstücke = 672/1216 Byte, pl_tbs.c)
TAP_LAENGE = {0: 30, 1: 60, 2: 120, 3: 160, 4: 200, 5: 250, 6: 350, 7: 400, 8: 450, 9: 550, 10: 600, 11: 700, 12: 750,
              13: 800, 14: 900}
SYS_SEG = 16                     # Unterrahmen je Stufe
TBS_BYTE = (26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433)      # ng_regs.yaml:49, pl_tbs.c


def rx_len(st):
    return TBS_BYTE[st]



SYS_K0 = 29                      # erste Anfrage; 29 + 16·n ≡ 5 (mod 8), siehe plan_sys
OHNE = ["0 0 B verkehr 0 60", "0 0 U verkehr 0 60"]      # kein Verkehr der Aktion verkehr (Vorgabe wie ng/tb/m1: 1 × 60)


def plan_sys(stufen_liste):
    """Echter Ablauf (hand = 0): Synchronisation, RA, Antwort im Broadcast-Schlitz, Anmeldung; ab K = 14 Rahmen am
    TAP-Ersatz in beiden Richtungen (Stufe 2 = Vorgabe); dann je Stufe ein Abschnitt von SYS_SEG Unterrahmen: das UE
    fordert die Stufe für DL und UL an (mac_ue_req_mcs_change wie hnap_pl -m/-u), die MAC der BS schaltet über ihre
    Nachricht und die Quittung um. Der Verkehr läuft durch; die Rahmenlänge ist ab dem Unterrahmen vor der Anfrage auf
    das begrenzt, was beide Stufen tragen.
    Zeitlage der Anfrage: die BS stellt USERTAB sofort um, das UE sendet noch 1 bis 2 Unterrahmen mit der alten Stufe –
    diese UL-Schlitze (samt der Bedarfsmeldung ul_req darin) gehen verloren. Kennt die BS dann keinen Bedarf mehr,
    teilt sie nichts mehr zu, und das UE kann nur noch im ULCTRL-Schlitz (einer je Rahmen, eine Nachricht) melden;
    dort stehen aber zuerst die Quittungen an, die es für jede wiederholte Stufennachricht der BS gebildet hat
    (Verhalten der unveränderten MAC; im ersten Entwurf dieses Laufs stand der UL so vom Wechsel auf Stufe 3 bis zum
    Laufende, 30 Unterrahmen). Deshalb der Stoß im UL vor der Anfrage; Anfrage in Unterrahmen 5 des Rahmens, der
    ULCTRL-Schlitz (Unterrahmen 1) folgt dann kurz nach dem Wechsel."""
    p = OHNE + ["14 12 B tap 1 18 %d" % TAP_LAENGE[2], "14 12 U tap 1 18 %d" % TAP_LAENGE[2]]
    K, vor = SYS_K0, 2
    for st in stufen_liste:
        lim = min(TAP_LAENGE[vor], TAP_LAENGE[st])
        i = IDX_VON_STUFE[st]
        # UL: ein Stoß von 3 Rahmen im Unterrahmen vor der Anfrage, jeder so groß wie vier Schlitze der kleineren der
        # beiden Stufen – solange die BS einen gemeldeten Bedarf kennt, teilt sie über den Wechsel hinweg weiter zu
        # (ohne ihn stockt der UL, siehe oben). Wenige große statt vieler kleiner Rahmen: gehen vier Rahmen in Folge
        # verloren, setzt die MAC (Folgenummer 2 bit) Teilstücke verschiedener Rahmen zusammen (im Entwurf mit 12
        # kleinen Rahmen einmal geschehen: ein Rahmen falsch abgeliefert).
        sto = min(1514, 4 * (rx_len(min(vor, st)) - 5))
        p += ["%d 12 B tap 1 18 %d" % (K - 1, lim), "%d 5 U tap 3 %d %d" % (K - 1, sto, sto), "%d 5 U tap 1 18 %d" % (K, lim),
              "%d 20 U reqmcs dl %d" % (K, i), "%d 20 U reqmcs ul %d" % (K, i),
              "%d 12 B tap 1 18 %d" % (K + 8, TAP_LAENGE[st]), "%d 12 U tap 1 18 %d" % (K + 8, TAP_LAENGE[st])]
        K += SYS_SEG
        vor = st
    p += ["%d 5 B tap 0 18 60" % (K - 4), "%d 5 U tap 0 18 60" % (K - 4)]      # die letzten Rahmen laufen noch aus
    return p, K + 1


def plan_dauer(st, k_bis):
    """Dauerlauf: ab K = 14 kurze Rahmen in beiden Richtungen; bei K = 21 fordert das UE die Stufe für DL und UL an
    (der UL läuft dann, die Anfrage geht im nächsten UL-Schlitz hinaus; vor der Anmeldung gestellt bräuchte sie zwei
    ULCTRL-Schlitze, einer je Rahmen – so gemessen im ersten Entwurf: Stufe erst ab K ≈ 34). Ab K = 29 jeden dritten
    Unterrahmen ein Rahmen von 18 … 1514 Byte je Richtung (jeder achte hat MTU-Größe) bis k_bis, danach kein neuer
    Verkehr: am Laufende muss jeder nach dem Stufenwechsel übergebene Rahmen angekommen sein."""
    i = IDX_VON_STUFE[st]
    sto = 4 * (rx_len(2) - 5)
    return OHNE + ["14 12 B tap 1 18 60", "14 12 U tap 1 18 60",
                   "20 5 U tap 3 %d %d" % (sto, sto), "21 5 U tap 1 18 60",
                   "21 20 U reqmcs dl %d" % i, "21 20 U reqmcs ul %d" % i,
                   "29 5 B tap 1 18 1514 3", "29 5 U tap 1 18 1514 3",
                   "%d 5 B tap 0 18 60" % k_bis, "%d 5 U tap 0 18 60" % k_bis]


def plan_strecke(st, hz, snr=26.0, pegel=-19.6, abl=22):
    """Kanal wie auf der gemessenen Strecke (m2_system.SCHWUND, ng/funk/m1_2026-11-27): Anmeldung von Hand und Stufe wie
    im Lauf stufen, ab K = 14 Rauschen und Schwund in beiden Richtungen, beide Richtungen voll belegt."""
    a = "%g %g %g %g %g" % ms.SCHWUND
    return ["0 0 M kanal 0 300 %g %d" % (pegel, abl), "0 0 M kanal 1 300 %g %d" % (pegel, -abl),
            "10 20 B verkehr 2 500", "10 20 U verkehr 2 500"] + stufenwechsel(13, st) + [
            "14 0 M kanal 0 %g %g %d" % (snr, pegel, abl), "14 34 M kanal 1 %g %g %d" % (snr, pegel, -abl),
            "14 0 M schwund 0 %d %s" % (hz, a), "14 34 M schwund 1 %d %s" % (hz, a)]


def plan_sys_strecke(st, hz, snr=26.0, pegel=-19.6, abl=22):
    """Echter Ablauf auf dem Streckenkanal: Schwund und Rauschen von Anfang an, Anmeldung über die MAC, Stufenanfrage
    des UE vor der Anmeldung (wie hnap_pl -m/-u), Rahmen am TAP-Ersatz."""
    a = "%g %g %g %g %g" % ms.SCHWUND
    i = IDX_VON_STUFE[st]
    p = OHNE + ["0 0 M kanal 0 %g %g %d" % (snr, pegel, abl), "0 0 M kanal 1 %g %g %d" % (snr, pegel, -abl),
                "0 0 M schwund 0 %d %s" % (hz, a), "0 0 M schwund 1 %d %s" % (hz, a),
                "14 12 B tap 1 18 %d" % TAP_LAENGE[2], "14 12 U tap 1 18 %d" % TAP_LAENGE[2]]
    # Anfrage vor der Anmeldung und – wie hnap_pl, dort alle 16 Rahmen, solange die MAC die Stufe nicht führt – wiederholt
    for K in (0, 40, 56, 72):
        p += ["%d 1 U reqmcs dl %d" % (K, i), "%d 1 U reqmcs ul %d" % (K, i)]
    return p


def plan_zeit():
    return ["10 20 B verkehr 2 500", "10 20 U verkehr 2 500"] + stufenwechsel(18, 10) + stufenwechsel(26, 14)


SYS_STUFEN = dict(sys_a=(0, 1, 3, 4), sys_b=(5, 6, 7, 8), sys_c=(9, 10, 11, 12), sys_d=(13, 14))
DAUER_ST, DAUER_BIS = 7, 190
STRECKE_STUFEN = (0, 2, 5, 7, 10, 12, 14)
SYSLAEUFE = [dict(name=n, scen="ul", max_sf=plan_sys(st)[1], hand=0, plan=plan_sys(st)[0], fall="s", stufen=(2,) + st)
             for n, st in SYS_STUFEN.items()] + [
    dict(name="sys_dauer", scen="ul", max_sf=DAUER_BIS + 10, hand=0, plan=plan_dauer(DAUER_ST, DAUER_BIS),
         fall="sd", stufe=DAUER_ST, obj="obj_t", tap_min=40),
    # Zeitlage des UL an der BS: Fenster der BS um ±2 Abtastwerte verschoben (NG_N0_KORR_BS, Kompilate obj_k2/obj_km2)
    dict(name="zeit_p2", scen="ul", max_sf=34, n0k_bs=2, obj="obj_k2", plan=plan_zeit(), fall="t", gut14=True),
    dict(name="zeit_m1", scen="ul", max_sf=34, n0k_bs=-1, obj="obj_km1", plan=plan_zeit(), fall="t", gut14=True),
    dict(name="zeit_m2", scen="ul", max_sf=34, n0k_bs=-2, obj="obj_km2", plan=plan_zeit(), fall="t", gut14=False),
    # UE sendet nach der Anmeldung 2 Abtastwerte später als beim RA-Burst (--ta-korr -2)
    dict(name="takorr", scen="ul", max_sf=34, ta_korr=-2, plan=plan_zeit(), fall="tk"),
    dict(name="sys_strecke", scen="ul", max_sf=96, hand=0, plan=plan_sys_strecke(5, 90), fall="sk", stufe=5, hz=90, seed=11,
         min_schlitze=5),
]
STRECKE = [dict(name="st%d_%d" % (hz, st), scen="ul", max_sf=80, plan=plan_strecke(st, hz), fall="k", stufe=st, hz=hz,
                seed=100 + hz + st, rueckfall=0) for hz in (30, 90) for st in STRECKE_STUFEN]

LAEUFE = [
    dict(name="stufen", scen="ul", max_sf=66, plan=plan_stufen(), fall="ab"),
    dict(name="last14", scen="ul", max_sf=43, plan=plan_last14(), fall="c"),
    dict(name="last14_390", scen="ul", max_sf=30, cps=390, plan=plan_last14(True), fall="c"),
    dict(name="rausch_p", scen="ul", max_sf=66, plan=plan_stufen(+1), seed=3, fall="d"),
    dict(name="rausch_m", scen="ul", max_sf=66, plan=plan_stufen(-1), seed=5, fall="d"),
    dict(name="leer", scen="ul", max_sf=48, plan=plan_leer(), fall="e"),
    dict(name="stoer", scen="ul", max_sf=60, plan=plan_stoer(), fall="f"),
    dict(name="neustart", scen="ul", max_sf=58, plan=plan_neustart(), fall="f"),
    dict(name="muster7", scen="muster", stufe=7, max_sf=24, n_cap=2, fall="m"),
    dict(name="echt", scen="ul", max_sf=40, hand=0, plan=plan_echt(), fall="z"),
] + SYSLAEUFE + STRECKE
# Befunde des Funkversuchs M2 (ng/funk/m2_2026-11-28): Neustart der Software, Rückfallregel (m2_neustart.py)
import m2_neustart as mn         # noqa: E402
LAEUFE += mn.LAEUFE
MUTLAUF = dict(name="mut", scen="ul", max_sf=27, plan=plan_mut(), fall="g")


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
def sim_einer(arg):
    L, vtb, lauf_dir = arg
    os.makedirs(lauf_dir, exist_ok=True)
    pre = os.path.join(lauf_dir, L["name"])
    a = [vtb, "romdir=" + os.path.join(os.path.dirname(vtb), "rom"), "out=" + pre]
    if "plan" in L:
        with open(pre + ".plan", "w") as f:
            f.write("# K SYM WER AKTION ARGUMENTE (m2_glue.c)\n" + "\n".join(L["plan"]) + "\n")
        a.append("plan=" + pre + ".plan")
    for k in ("scen", "stufe", "max_sf", "n_cap", "cps", "snr", "cfo_hz", "delay", "gain", "seed", "hand", "ta_korr", "rueckfall",
              "rst_alt", "schonfrist"):
        if k in L:
            a.append("%s=%s" % (k, L[k]))
    rc, aus, sek = lauf_cmd(a, pre + ".stdout", timeout=1500)
    return L["name"], rc, sek


# ---------------------------------------------------------------------------------------------------- Mitschrift
def lies_log(pfad):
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


def register(M, rx, von=0, bis=1 << 62):
    """Registerstand beider Seiten aus den Schreibzugriffen W der Mitschrift (jede Zeile trägt t_abs der Instanz):
    -> (regs_ue, regs_bs, info). Nur Zeilen mit von <= Takt < bis (Abschnitt eines Laufs mit Neustart der BS)."""
    W = [z for z in M.get("W", []) if von <= z[0] < bis]
    w0 = [z for z in W if z[1] == "0"]
    w1 = [z for z in W if z[1] == "1"]

    def verlauf(ws, adr):
        return rx.Verlauf(0, [(int(z[8]), int(z[3], 16)) for z in ws if int(z[2], 16) == adr])
    regs_ue = dict(ue_id=verlauf(w1, 0x080), ng_cfg=verlauf(w1, 0x150))
    reg = {0x090: 0, 0x094: 0, 0x098: 0, 0x09C: 0, 0x0A0: 0, 0x0A4: 0}
    mem = {}                                                # TXMEM der BS: (Parität, Slot) -> Bytes
    anf = [z for z in M.get("BSSCHED", []) if von <= z[0] < bis]
    end = [z for z in M.get("BSSCHEDEND", []) if von <= z[0] < bis]
    ws = sorted((z[0], int(z[2], 16), int(z[3], 16)) for z in w0 if int(z[2], 16) in reg or 0x2000 <= int(z[2], 16) < 0x3000)
    zuw, desc, nutz = {}, {}, {}
    wi = 0
    for a, e in zip(anf, end):
        K = int(a[1])
        while wi < len(ws) and ws[wi][0] <= e[0]:
            c, adr, v = ws[wi]
            if adr in reg:
                reg[adr] = v
            else:
                o = adr - 0x2000
                key = (o // 0x800, (o % 0x800) // 0x200)
                m = mem.setdefault(key, bytearray(512))
                i = o % 0x200
                m[i:i + 4] = v.to_bytes(4, "little")
            wi += 1
        commit = int(e[4]) == int(a[5]) + 1
        p = K & 1
        lo, hi, d = reg[0x090 + 8 * p], reg[0x094 + 8 * p], reg[0x0A0 + 4 * p]
        if commit:
            zuw[K] = [(lo >> (4 * j)) & 15 for j in range(8)] + [hi & 15, (hi >> 4) & 15]
            desc[K] = {s: ((d >> (8 * s + 7)) & 1, (d >> (8 * s + 3)) & 15, (d >> (8 * s + 1)) & 3) for s in range(4)}
            nutz[K] = {s: bytes(mem.get((p, s), bytearray(512))[:rx.LEN[desc[K][s][1]]]) for s in range(4)
                       if desc[K][s][0] and desc[K][s][1] < 15}
        else:
            zuw[K] = [0] * 10
            desc[K] = {}
            nutz[K] = {}
    # USERTAB-Wechsel dicht an einem Schlitzbeginn der BS (die MAC schreibt USERTAB, sobald sie die Stufenanfrage aus
    # dem vorigen UL-Schlitz gelesen hat – bei den unteren Stufen fällt das auf den nächsten Schlitzbeginn): die
    # Mitschrift kennt den Takt des Schreibzugriffs und den Takt des Schlitzbeginn-Ereignisses (NGEV, der Auftrag folgt
    # 3 Takte später). Liegt der Zugriff mehr als 8 Takte davor oder danach, steht fest, welchen Wert der Kern gelesen
    # hat; der Wechsel wird dann auf der Abtastachse aus dem Unsicherheitsfenster des Modells (UNS_BS) geschoben.
    # Innerhalb von ±8 Takten bleibt er stehen und das Modell meldet den Schlitz als unsicher.
    ro0 = [int(z[3], 16) for z in M.get("W", []) if z[1] == "0" and int(z[2], 16) == 0x068]
    ro0 = ro0[-1] if ro0 else 0
    rx0_ = 34 * SYM + (ro0 - 65536 if ro0 & 0x8000 else ro0)
    nge = sorted((z[0], int(z[2])) for z in M.get("NGEV", []) if z[1] == "0" and von <= z[0] < bis)
    ut = {}
    for z in w0:
        a = int(z[2], 16)
        if 0x3000 <= a < 0x3040:
            cw, tw = z[0], int(z[8])
            for ce, ta in nge:
                b = ta - ((ta - rx0_) % SYM)
                if -12 <= tw - b <= 12:
                    if cw < ce - 8:
                        tw = min(tw, b + rx.UNS_BS[0])
                    elif cw > ce + 8:
                        tw = max(tw, b + rx.UNS_BS[1] + 1)
                    break
            ut.setdefault((a - 0x3000) // 4, []).append((tw, int(z[3], 16)))
    cmd = [(int(z[8]), int(z[3], 16)) for z in w0 if int(z[2], 16) == 0x0C0]
    rx_off = [int(z[3], 16) for z in M.get("W", []) if z[1] == "0" and int(z[2], 16) == 0x068]
    ro = rx_off[-1] if rx_off else 0
    ro = ro - 65536 if ro & 0x8000 else ro
    regs_bs = dict(rx0=34 * SYM + ro, zuw=zuw, usertab={u: rx.Verlauf(0, v) for u, v in ut.items()}, ctx_cmd=cmd)
    # TXMEM des UE je COMMIT: Bytes der UL-Schlitze (Sollwert der Bytes an der BS)
    ul = []
    mem1, d1 = {}, {0: 0, 1: 0}
    for z in sorted(w1, key=lambda z: z[0]):
        adr, v = int(z[2], 16), int(z[3], 16)
        if 0x2000 <= adr < 0x3000:
            o = adr - 0x2000
            m = mem1.setdefault((o // 0x800, (o % 0x800) // 0x200), bytearray(512))
            m[o % 0x200:o % 0x200 + 4] = v.to_bytes(4, "little")
        elif adr in (0x0A0, 0x0A4):
            d1[(adr - 0x0A0) // 4] = v
        elif adr == 0x0AC:
            for p in (0, 1):
                if (v >> p) & 1:
                    for s in range(4):
                        b = (d1[p] >> (8 * s)) & 255
                        if b & 0x80 and ((b >> 3) & 15) < 15:
                            st = (b >> 3) & 15
                            ul.append(dict(takt=z[0], par=p, slot=s, stufe=st, bytes=bytes(mem1.get((p, s), bytearray(512))[:rx.LEN[st]])))
    return regs_ue, regs_bs, dict(desc=desc, nutz=nutz, ul=ul, rx_off=ro)


def strom_abschnitte(pfad):
    """Empfangsstrom {u32 t_abs, s16 I, s16 Q} -> Liste der Abschnitte (i, q) mit t_abs = 0, 1, 2, … (ein Neustart der
    Zeitbasis beginnt einen neuen Abschnitt)"""
    d = np.fromfile(pfad, dtype=[("t", "<u4"), ("i", "<i2"), ("q", "<i2")])
    if len(d) == 0:
        return []
    t = d["t"].astype(np.int64)
    br = [0] + [int(x) + 1 for x in np.nonzero(np.diff(t) != 1)[0]] + [len(d)]
    aus = []
    for a, b in zip(br[:-1], br[1:]):
        assert int(t[a]) == 0, (pfad, a, int(t[a]))
        aus.append((d["i"][a:b].astype(np.int64), d["q"][a:b].astype(np.int64)))
    return aus


def pkt_zeilen(M, inst, von=0, bis=1 << 62):
    """PKT-Zeilen der Instanz -> Liste (Takt, Text 'W0 … W4 Bytes', Felder der Software)"""
    aus = []
    for z in M.get("PKT", []):
        if z[1] == str(inst) and von <= z[0] < bis:
            aus.append((z[0], " ".join(z[10:15]) + " " + z[15], z))
    return aus


def gleiche_folge(ist, soll):
    """Reihenfolgetreuer Abgleich: jede Ist-Zeile muss die nächste gleiche Soll-Zeile sein. -> (Paare ist->soll,
    Index der ersten Ist-Zeile ohne Gegenstück oder None, fehlende Soll-Indizes)"""
    j = 0
    paare, fehl = [], []
    for i, z in enumerate(ist):
        k = j
        while k < len(soll) and soll[k] != z:
            k += 1
        if k == len(soll):
            return paare, i, fehl + list(range(j, len(soll)))
        fehl += list(range(j, k))
        paare.append((i, k))
        j = k + 1
    return paare, None, fehl + list(range(j, len(soll)))


def bs_alt_lauf(rx, m, i, q, rx0, zuw, cmds, ctxv, k_von):
    """Alter Empfang der BS (Modell rx.BsAlt, Instanz m) über einen Abschnitt des Stroms ab RX-Unterrahmen k_von – dieselbe
    Schleife wie in rahmen_fest_rx.bs_empfang, aber mit übergebener Instanz: nach einem Neustart der Zeitbasis läuft
    das Modell mit den Nutzerkontexten des ersten Abschnitts weiter (im RTL bleibt der alte Empfang ebenfalls, wie er
    ist; der Abtastindex des Modells ist t_abs − rx0). -> (Pakete 0xA5 dieses Abschnitts, ctx_valid am Ende)"""
    n = len(i)
    cmds = sorted(cmds, key=lambda x: x[0])
    ci = 0
    n_kan = len(m.kanal)
    K = k_von
    erst = True
    while rx0 + SF_SMP * K + SYM <= n:
        a = list(zuw.get(K, [0] * 10))
        for qq in range(64):
            b = rx0 + SYM * (64 * K + qq)
            if b < 0:
                continue
            if b + SYM > n:
                break
            if erst:
                m.n = b - rx0
                erst = False
            while ci < len(cmds) and cmds[ci][0] <= b:
                w = cmds[ci][1]
                uid, cmd = w & 15, (w >> 4) & 3
                if cmd == 1:
                    if m.c0_ok and m.c0_ctx is not None:
                        ctxv |= 1 << uid
                    m.binde(uid)
                elif cmd == 2:
                    m.loesche(uid)
                    ctxv &= ~(1 << uid)
                elif cmd == 3:
                    m.verwerfe()
                ci += 1
            e = rx.tafel_ul(K % 8, qq)
            uc = a[8 + e["slot"]] if e["typ"] == rx.T_ULCTRL else 0
            if uc and not (ctxv >> uc) & 1:
                uc = 0
            m.symbol_ng(K, qq, uc, list(zip([int(v) for v in i[b:b + SYM]], [int(v) for v in q[b:b + SYM]])))
        K += 1
    alt = []
    for c in m.kanal[n_kan:]:
        if c["art"] == "rach":
            w3 = ((c["rt"] & 0xFFFF) << 16) | ((c["e0"] >> 22) & 0xFFFF)
            alt.append(dict(magic=0xA5, worte=rx.a5_paket(6, 0, c["crc_ok"], c["frame"], 0, 0, c["cfo"], w3, c["plain"])))
        else:
            Kc = c["K"]
            alt.append(dict(magic=0xA5, worte=rx.a5_paket(5, c["user"], c["crc_ok"], (Kc // 8) & 0xFFFF, Kc % 8, c["slot"],
                                                          c["cfo"], 0, c["plain"])))
    return alt, ctxv


def ng_zeiten(M, inst):
    """Zeiten je dekodiertem Schlitz der Instanz aus NGJ/NGE/NGC/NGDJ/NGDE/NGP (Takte): Liste dict(stufe, its, ende,
    commit, dj, de, p) – ende = letzter Fensterwert am Kern, commit = Softwerte im Puffer, dj = Dekodierauftrag,
    de = letztes Byte, p = letztes Paketwort in der RXQ"""
    ev = []
    for art in ("NGJ", "NGE", "NGC", "NGDJ", "NGDE", "NGP", "NGRST"):
        for z in M.get(art, []):
            if z[1] == str(inst):
                ev.append((z[0], art, z[2:]))
    ev.sort(key=lambda e: e[0])
    ende, stufe = {}, {}
    commits = []
    cur = None
    aus = []
    for t, art, f in ev:
        if art == "NGJ":
            stufe[int(f[2]) & 15] = int(f[1])
        elif art == "NGE":
            ende[int(f[0]) & 15] = t
        elif art == "NGC":
            commits.append(t)
        elif art == "NGDJ":
            tag = int(f[0])
            cur = dict(stufe=int(f[1]), ende=ende.get(tag), dj=t, commit=max([c for c in commits if c <= t], default=None))
        elif art == "NGDE" and cur is not None:
            cur["its"] = int(f[0])
            cur["de"] = t
        elif art == "NGP" and cur is not None:
            cur["p"] = t
            aus.append(cur)
            cur = None
        elif art == "NGRST":
            cur = None
    return aus, commits


# ---------------------------------------------------------------------------------------------------- Auswertung
def tau_warnung(M, merke, Z):
    """Warnzeile der Zeitlage (fpga_ng/sw pl_bs_tau_pruefen, vom Prüfstand einmal am Laufende aufgerufen) gegen eine
    eigene Rechnung aus den UL-Paketen 0xA6 der BS: je Nutzer mit mindestens 20 Paketen (richtige Prüfsumme) Mittel von
    tau; Warnung genau dann, wenn es außerhalb -12 … +4 liegt, mit der Änderung round((tau + 4) / 8) (halbe weg von 0)."""
    import math
    je = {}
    for z in M.get("PKT", []):
        if z[1] == "0" and z[2] == "1" and z[3] == "4" and z[5] == "1":
            t = (int(z[13], 16) >> 16) & 0xFFFF
            je.setdefault(int(z[4]), []).append(t - 65536 if t & 0x8000 else t)
    soll = {}
    for u, ts in je.items():
        if len(ts) >= 20:
            m = sum(ts) / float(len(ts))
            if m < -12 or m > 4:
                x = (m + 4) / 8.0
                d = int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)
                soll[u] = d if d else (1 if m > -4 else -1)
    ist = {}
    for z in M.get("TAUZEILE", []):
        w = z[2:]
        try:
            u = int(w[w.index("Nutzer") + 1].rstrip(":"))
            ist[u] = int(w[w.index("um") + 1])
        except (ValueError, IndexError):
            ist[-1] = None
    n = M.get("TAUWARN", [[0, "0", "-1"]])[0]
    mittel = {u: round(sum(ts) / float(len(ts)), 2) for u, ts in je.items()}
    Z["tau_warn"] = dict(mittel=mittel, soll=soll, ist=ist)
    merke("K3", "BS: Warnzeile der Zeitlage (pl_bs_tau_pruefen) genau dann, wenn tau eines Nutzers im Mittel außerhalb -12 … +4 "
          "liegt, mit dem passenden --ta-korr", ist == soll and int(n[2]) == len(soll),
          "Mittel je Nutzer %s, Warnungen soll %s, ist %s" % (mittel, soll, ist))


def werte_lauf(L):
    """alle Prüfpunkte eines Laufs -> (Name, [(K, Text, ok, Wert)], Kennzahlen dict)"""
    P = []
    Z = dict(name=L["name"])

    def merke(k, text, ok, wert=""):
        P.append((k, "%s: %s" % (L["name"], text), bool(ok), str(wert)))

    try:
        if L["scen"] == "muster":
            import run_m1
            run_m1._werte_lauf(dict(L, dir=L.get("dir", LAUF)), merke, Z)
        _werte(L, merke, Z)
    except Exception as e:                                   # ein Auswertefehler ist ein nicht bestandener Prüfpunkt
        import traceback
        merke("K2", "Auswertung ohne Ausnahme", False, "%s: %s | %s" % (type(e).__name__, e,
                                                                         " / ".join(traceback.format_exc().splitlines()[-6:])))
    return L["name"], P, Z


def _werte(L, merke, Z):
    import rahmen_fest_rx as rx
    import rahmen_fest as rf
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = lies_log(pre + ".log")
    S = {int(z[1]): kv(z[2:]) for z in M.get("SUM", [])}
    if L.get("fall") in ("n", "r"):                         # Neustart der Software, Rückfallregel (m2_neustart.py)
        mn.werte(L, M, S, merke, Z)
        return
    cps = L.get("cps", 128)
    fall = L.get("fall", "")
    tau_warnung(M, merke, Z)
    ul_scen = L["scen"] == "ul"
    # ------------------------------------------------------------------ K2 Lauf und Software
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(kv(ende[1:]).get("cycles", "0"))
    sw = {int(z[1]): int(z[3]) for z in M.get("SWSTART", [])}
    offen = M.get("PLANOFFEN", []) + M.get("PLANERR", [])
    merke("K2", "Lauf beendet (stop = ende), Software beider Seiten gestartet, Ablaufplan vollständig ausgeführt",
          stop == "ende" and len(S) == 2 and sw == {0: 0, 1: 0} and not offen and M.get("PLAN0", [[0, "0", "0"]])[0][1:3] == ["0", "0"],
          "stop=%s, Takte=%d, Aktionen %d, offen %d" % (stop, Z["takte"], len(M.get("PLAN", [])), len(offen)))
    if len(S) != 2:
        return
    reg = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    # C1 (ng/fpga/c1_naht.md §1 Nr. 3, §9): der Kern meldet VERSION 3.0 und FEATURES mit Bit 7 (Steuerworte); dieser
    # Prüfstand fährt ihn mit der Software vom Stand M2, also mit NG_CFG.sw_en = 0 (bitgleich zum Stand M2)
    # C2 (ng/fpga/c2_naht.md §1 Nr. 4): ab C2 VERSION 4.0 und FEATURES mit Bit 8 (ton_harq); Sollwerte VER_SOLL/FEAT_SOLL
    merke("K2", "Kern meldet VERSION 0x%08X und FEATURES 0x%X (C1: Bit 7 Steuerworte, C2: Bit 8 Töne/HARQ), NG_CFG.sw_en = 0 "
          "(beide Kerne)" % (VER_SOLL, FEAT_SOLL),
          all(reg.get((k, 0x004)) == VER_SOLL and reg.get((k, 0x008)) == FEAT_SOLL and (reg.get((k, 0x150), 0x10) & 0x10) == 0
              for k in (0, 1)),
          "VERSION %s, FEATURES %s, NG_CFG %s" % (["%08x" % reg.get((k, 0x004), 0) for k in (0, 1)],
                                                   ["%02x" % reg.get((k, 0x008), 0) for k in (0, 1)],
                                                   ["%03x" % reg.get((k, 0x150), 0) for k in (0, 1)]))
    neustart = fall == "f" and L["name"] == "neustart"
    stoer = fall == "f"
    ok = all(int(S[k]["rxq_ovf"]) == 0 and int(S[k]["slverr"]) == 0 and all(int(S[k]["err%d" % b]) == 0 for b in (2, 3, 5, 6))
             for k in S) and (neustart or all(int(S[k]["tb_lost"]) == 0 for k in S))
    merke("K2", "kein FIFO-, Ring-, AXI-Fehler, RXQ nie übergelaufen, Zeitbasis nie verloren (beide Kerne)" + (
        " – außer dem gewollten Neustart der BS" if neustart else ""), ok, "rxq_ovf %s, slverr %s, tb_lost %s" % (
            [S[k]["rxq_ovf"] for k in (0, 1)], [S[k]["slverr"] for k in (0, 1)], [S[k]["tb_lost"] for k in (0, 1)]))
    # ------------------------------------------------------------------ Modell
    seg_u = strom_abschnitte(pre + ".ue_rx.bin")
    seg_b = strom_abschnitte(pre + ".bs_rx.bin")
    rst = [z[0] for z in M.get("TBRESTART", []) if z[1] == "0"]
    merke("K2", "Empfangsströme lückenlos (t_abs zählt je tb_stb um 1)" + (", BS mit genau einem Neustart" if neustart else ""),
          len(seg_u) == 1 and len(seg_b) == (2 if neustart else 1) and len(rst) == (1 if neustart else 0),
          "Abschnitte UE %d, BS %d, tb_restart der BS %d" % (len(seg_u), len(seg_b), len(rst)))
    if len(seg_u) != 1 or not seg_b:
        return
    ui, uq = seg_u[0]
    t_rst = rst[0] if (neustart and rst) else (1 << 62)
    # Sende-Unterrahmen der BS beim Neustart (für die stehen gebliebenen Zuweisungen): letzter Scheduler-Lauf davor
    # (der Neustart liegt bei Symbol 10, vor dem SF_TICK bei Symbol 40: der letzte Lauf galt dem laufenden Unterrahmen)
    k_rst = max([int(z[1]) for z in M.get("BSSCHED", []) if z[0] < t_rst], default=0)
    regs_ue, regs_bs, info = register(M, rx, 0, t_rst)
    if L.get("n0k_bs"):
        regs_bs["n0_korr"] = L["n0k_bs"]                     # Kompilat mit NG_N0_KORR_BS (Lauf takorr)
    r_ue = rx.ue_empfang(ui, uq, regs_ue, cps)
    r_bs = rx.bs_empfang(seg_b[0][0], seg_b[0][1], regs_bs, cps)
    lost = {0: int(S[0]["ng_err_slot"]), 1: int(S[1]["ng_err_slot"])}
    # ------------------------------------------------------------------ K3 Pakete = Modell
    kenn = {}
    for inst, r, n_strom, wer in ((1, r_ue, len(ui), "UE"), (0, r_bs, len(seg_b[0][0]), "BS")):
        bis = t_rst if inst == 0 else (1 << 62)
        ist = pkt_zeilen(M, inst, 0, bis)
        for magic, name, liste in ((0xA6, "0xA6 (NG-Datenschlitze)", r["ng"]), (0xA5, "0xA5 (Steuerkanäle)", r["alt"])):
            a = [z for z in ist if z[1].startswith("%02x" % magic)]
            soll = [rx.zeile(p) for p in liste]
            paare, bruch, fehl = gleiche_folge([z[1] for z in a], soll)
            # fehlen dürfen: Pakete, deren Zeit hinter dem Laufende liegt (noch unterwegs bzw. nicht mehr gelesen) –
            # und im Störfall genau so viele Schlitze, wie der Kern als verloren gemeldet hat
            rand = [j for j in fehl if liste[j]["zeit"] + 600 > n_strom]
            mitte = [j for j in fehl if j not in rand]
            erlaubt = lost[inst] if (stoer and magic == 0xA6) else 0
            if neustart and inst == 0:
                rand, mitte = fehl, []                       # der Abschnitt endet mit dem Neustart
            ok = bruch is None and len(mitte) == erlaubt and len(paare) > 0 if soll else (not a)
            if magic == 0xA6 and not soll and not a:
                ok = True
            text = "%d Pakete, %d Wort für Wort gleich dem Modell (%d Soll)" % (len(a), len(paare), len(soll))
            if bruch is not None:
                text += "; erste Abweichung Paket %d: ist %s" % (bruch, a[bruch][1][:100])
                j0 = paare[-1][1] + 1 if paare else 0
                if j0 < len(soll):
                    text += " | soll %s" % soll[j0][:100]
            if rand:
                text += "; %d Soll-Pakete am Laufende noch unterwegs" % len(rand)
            if mitte or erlaubt:
                text += "; %d Schlitze ohne Paket, vom Kern als verloren gemeldet %d" % (len(mitte), lost[inst])
            merke("K3", "%s %s Wort für Wort = rahmen_fest_rx" % (wer, name), ok, text)
            kenn[(inst, magic)] = dict(ist=a, soll=liste, paare=paare, mitte=mitte, rand=rand)
        uns = sum(bool(s["unsicher"]) for s in r["schlitze"])
        merke("K3", "%s: keine Entscheidung des Modells hängt an einem Registerwechsel dicht am Schlitzbeginn" % wer,
              uns == 0, "%d von %d NG_REF-Symbolen unsicher" % (uns, len(r["schlitze"])))
        Z["%s_ngref" % wer.lower()] = len(r["schlitze"])
    # Neustart: zweiter Abschnitt der BS – NG-Pakete gegen das Modell mit dem Kontextstand vom Ende des ersten
    if neustart and len(seg_b) == 2:
        _, regs_b2, _ = register(M, rx, t_rst, 1 << 62)
        ut = dict(regs_bs["usertab"])
        for u, v in regs_b2["usertab"].items():
            ut[u] = rx.Verlauf(ut[u](1 << 40) if u in ut else 0, v.aend)
        ut = {u: (v if u in regs_b2["usertab"] else rx.Verlauf(v(1 << 40))) for u, v in ut.items()}
        # Die RX-Zähler der BS beginnen nach dem Neustart im Unterrahmen −1 (RX = TX − 34 Symbole); die gelatchten
        # Zuweisungen bleiben stehen, bis der nächste Latch-Punkt sie ersetzt: Parität 1 für K = −1 (zuletzt gelatcht
        # für den alten Unterrahmen K1), Parität 0 für K = 0 (alter Unterrahmen K0)
        k_alt = sorted(regs_bs["zuw"])
        k1 = max([k for k in k_alt if k % 2 == 1 and k <= k_rst], default=None)
        k0 = max([k for k in k_alt if k % 2 == 0 and k <= k_rst], default=None)
        zuw2 = dict(regs_b2["zuw"])
        zuw2[-1] = regs_bs["zuw"].get(k1, [0] * 10)
        zuw2[0] = regs_bs["zuw"].get(k0, [0] * 10)
        schl = []
        i2, q2 = seg_b[1]
        K = -1
        while regs_bs["rx0"] + SF_SMP * K + SYM <= len(i2):
            for qq in range(64):
                b = regs_bs["rx0"] + SYM * (64 * K + qq)
                if b < 0:
                    continue
                sx_ = rx._bs_entscheid(K, qq, list(zuw2.get(K, [0] * 10)), r_bs["ctx_valid"], ut, b, 0)
                if sx_ is not None:
                    schl.append(sx_)
            K += 1
        rx.ng_schlitze(i2, q2, [x for x in schl if x["empfang"]])
        soll2 = rx._ng_pakete(schl, cps)
        a = [z for z in pkt_zeilen(M, 0, t_rst) if z[1].startswith("a6")]
        paare, bruch, fehl = gleiche_folge([z[1] for z in a], [rx.zeile(p) for p in soll2])
        rand = [j for j in fehl if soll2[j]["zeit"] + 600 > len(seg_b[1][0])]
        merke("K3", "BS nach dem Neustart der Zeitbasis (t_abs wieder ab 0): 0xA6 Wort für Wort = Modell, kein Schlitz fehlt",
              bruch is None and len(fehl) == len(rand) and len(paare) >= 4,
              "%d Pakete, %d gleich (%d Soll, %d am Laufende unterwegs)%s" % (len(a), len(paare), len(soll2), len(rand), (
                  "; erste Abweichung %s" % a[bruch][1][:90]) if bruch is not None else ""))
        Z["neustart_nach"] = (len(a), len(paare), len(soll2))
        kenn[(0, 0xA6)]["ist2"] = a
        # alte Pakete nach dem Neustart: Modell des alten Empfangs über beide Abschnitte mit derselben Instanz
        m_alt = rx.BsAlt()
        alt1, cv1 = bs_alt_lauf(rx, m_alt, seg_b[0][0], seg_b[0][1], regs_bs["rx0"], regs_bs["zuw"], regs_bs["ctx_cmd"], 0, 0)
        gleich1 = [rx.zeile(p) for p in alt1] == [rx.zeile(p) for p in r_bs["alt"]] and cv1 == r_bs["ctx_valid"]
        alt2, _ = bs_alt_lauf(rx, m_alt, i2, q2, regs_bs["rx0"], zuw2, regs_b2["ctx_cmd"], cv1, -1)
        a5 = [z[1] for z in pkt_zeilen(M, 0, t_rst) if z[1].startswith("a5")]
        s5 = [rx.zeile(p) for p in alt2]
        m5 = min(len(a5), len(s5))
        merke("K3", "BS nach dem Neustart der Zeitbasis: 0xA5 (ULCTRL) Wort für Wort = Modell des alten Empfangs, mit den "
              "Nutzerkontexten des ersten Abschnitts fortgesetzt", gleich1 and m5 >= 2 and a5[:m5] == s5[:m5] and
              len(a5) <= len(s5) <= len(a5) + 1, "%d Pakete, %d gleich (%d Soll); Schleife im ersten Abschnitt = "
              "rahmen_fest_rx.bs_empfang: %s%s" % (len(a5), sum(x == y for x, y in zip(a5, s5)), len(s5), gleich1, (
                  "; erste Abweichung ist %s soll %s" % next((x, y) for x, y in zip(a5, s5) if x != y)) if a5[:m5] != s5[:m5] else ""))
        Z["neustart_alt_nach"] = (len(a5), sum(x == y for x, y in zip(a5, s5)), len(s5))
    # alter Empfang des UE: Frequenzwort nach jedem Symbol = Modell
    eqd = [int(z[2]) for z in M.get("EQD", []) if int(z[1]) == 1]
    msym = [s[3] for s in r_ue["sym"]]
    m = min(len(eqd), len(msym))
    merke("K3", "UE alter Empfang: Frequenzwort nach jedem Symbol = ue_modell.py (alle Symbole, auch Typ 11/12)",
          m > 300 and eqd[:m] == msym[:m] and abs(len(eqd) - len(msym)) <= 2, "%d Symbole verglichen (RTL %d, Modell %d)" % (
              m, len(eqd), len(msym)))
    Z["sym_ue"] = m
    # Schatten der DLCTRL-Zuweisung (einbau_m2.md §4 Nr. 4), Zähler, Statistik der Software
    merke("K3", "UE: Schatten von dl_asg/dlc_pend in ng_rx_ctl = Original in hnap_slotctl bei jedem Schlitzbeginn und "
          "jedem Schlitzauftrag", int(S[1]["schatten"]) == 0 and int(S[1]["ng_ev"]) > 0, "%s Abweichungen bei %s "
          "Schlitzbeginnen" % (S[1]["schatten"], S[1]["ng_ev"]))
    for inst, wer in ((1, "UE"), (0, "BS")):
        a = pkt_zeilen(M, inst)
        ng = [z for z in a if z[1].startswith("a6")]
        okn = sum(1 for z in ng if (int(z[1].split()[1], 16) >> 8) & 1)
        c_ok, c_bad = reg.get((inst, 0x100), -1), reg.get((inst, 0x104), -1)
        p_ok, p_bad = int(S[inst]["ng_ok"]), int(S[inst]["ng_bad"])
        # die Register werden kurz vor dem Ende gelesen; Pakete, die danach noch fertig werden, zählt nur der Abgriff
        merke("K3", "%s: CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA zählen genau die Pakete 0xA6 (je Paket ein Puls)" % wer,
              0 <= p_ok - c_ok <= 1 and 0 <= p_bad - c_bad <= 1 and 0 <= p_ok - okn <= 2 and 0 <= p_bad - (len(ng) - okn) <= 2
              # ein Paket, das am Laufende gerade gebaut wird: sein Zählpuls (Prüfsumme) ist da, das Paketende noch nicht
              and abs(int(S[inst]["ng_pdone"]) - (p_ok + p_bad)) <= 1,
              "Register %d/%d, Pulse %d/%d, gelesene Pakete %d/%d" % (c_ok, c_bad, p_ok, p_bad, okn, len(ng) - okn))
        # die Software zerlegt 0xA6 richtig (pl_read_pkt): Felder der Mitschrift = Felder aus W0/W1
        falsch = 0
        for _, txt, z in ng:
            w = [int(x, 16) for x in txt.split()[:5]]
            soll_f = (1, (w[0] >> 20) & 15, (w[0] >> 16) & 15, (w[1] >> 8) & 1, w[0] & 0xFFF, w[1] >> 16, (w[1] >> 13) & 7,
                      (w[1] >> 11) & 3)
            if tuple(int(x) for x in z[2:10]) != soll_f or len(z[15]) != 2 * (w[0] & 0xFFF):
                falsch += 1
        plng = {int(z[2]): (int(z[3]), int(z[4])) for z in M.get("PLNG", []) if int(z[1]) == inst}
        je = {}
        for _, txt, z in ng:
            w = [int(x, 16) for x in txt.split()[:2]]
            st = (w[0] >> 12) & 15
            je[st] = (je.get(st, (0, 0))[0] + 1, je.get(st, (0, 0))[1] + (0 if (w[1] >> 8) & 1 else 1))
        merke("K3", "%s: Software liest 0xA6 richtig (pl_read_pkt: Typ, Nutzer, Prüfsumme, Länge, Rahmen, Unterrahmen, "
              "Slot, Bytezahl; pl_stats_ng je Stufe)" % wer, falsch == 0 and plng == je,
              "%d Pakete, %d mit falschen Feldern; Statistik je Stufe %s" % (len(ng), falsch, plng))
        Z["%s_ng" % wer.lower()] = (len(ng), okn)
        Z["%s_je_stufe" % wer.lower()] = {str(k): v for k, v in sorted(je.items())}
    # ------------------------------------------------------------------ K2 Fehlermerker des NG-Zweigs
    for inst, wer in ((1, "UE"), (0, "BS")):
        s = S[inst]
        harte = [int(s[k]) for k in ("ng_err_len", "ng_err_p", "ng_djerr", "ng_sjerr")]
        if stoer and not neustart:
            ok = sum(harte) == 0 and int(s["err7"]) == int(s["ng_err_slot"]) and int(s["ng_err_slot"]) == len(kenn[(inst, 0xA6)]["mitte"])
            merke("K2", "%s: jeder verlorene Schlitz meldet genau einen Puls ERR_STATUS.budget, sonst kein Fehlermerker" % wer,
                  ok, "budget %s, verloren gemeldet %s (davon mess_fehl %s), ohne Paket laut Modell %d, len/p/dj/sj %s" % (
                      s["err7"], s["ng_err_slot"], s["ng_fehl"], len(kenn[(inst, 0xA6)]["mitte"]), harte))
        else:
            ok = sum(harte) == 0 and int(s["err7"]) == 0 and int(s["ng_err_slot"]) == 0 and int(s["ng_fehl"]) == 0
            if not neustart:
                ok = ok and int(s["voll2"]) == 0 and int(s["ng_rst"]) == 0
            merke("K2", "%s: kein Budget-Fehler, kein verlorener Schlitz, kein Fehlermerker des NG-Zweigs%s" % (
                wer, "" if neustart else ", nie beide Bänke des Softwertpuffers voll"), ok,
                "budget %s, err_slot %s, mess_fehl %s, len/p/dj/sj %s, Takte mit zwei vollen Bänken %s" % (
                    s["err7"], s["ng_err_slot"], s["ng_fehl"], harte, s["voll2"]))
        Z["%s_wait" % wer.lower()] = (int(s["alt_wait_max"]), int(s["ng_wait_max"]))
    # ------------------------------------------------------------------ K4 Sendestrom der BS, Sendebytes
    if ul_scen:
        d = np.fromfile(pre + ".bs_tx.bin", dtype=[("a", "<i4"), ("i", "<i2"), ("q", "<i2")])
        if neustart:
            d = d[:int(np.nonzero(np.diff(d["a"]) != 1)[0][0]) + 1] if np.any(np.diff(d["a"]) != 1) else d
        n = len(d)
        teil = {K: dict(commit=bool(info["desc"][K]), assign=regs_bs["zuw"][K],
                        desc={s: v for s, v in info["desc"][K].items() if v[0] and v[1] < 15}, nutz=info["nutz"][K])
                for K in regs_bs["zuw"]}
        sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=cps, k_start=1, syncinfo=0x8080, teil=teil)
        k_bis = int(d["a"][-1]) // SF_SMP + 1
        r = rf.rahmen(sz, 0, k_bis)
        ne = (r["aus_i"][:n] != d["i"]) | (r["aus_q"][:n] != d["q"])
        merke("K4", "Sendestrom der BS am Kernausgang (MAC-Daten, alle Stufen) Wert für Wert = rahmen_fest",
              n > 4 * SF_SMP and int(d["a"][0]) == 0 and bool(np.all(np.diff(d["a"]) == 1)) and not ne.any(),
              "%d Werte, %d abweichend%s; %d DL-Schlitze mit Daten" % (n, int(ne.sum()), (
                  ", erste bei %d" % int(np.nonzero(ne)[0][0])) if ne.any() else "", len(r["schlitze"])))
        Z["tx_werte"] = n
        # Ende zu Ende: jedes Paket mit richtiger Prüfsumme trägt die Bytes, die die Gegenseite in TXMEM geschrieben hat
        D = 17 + VERZ
        ok = n_cmp = 0
        ohne = []
        abw = 0
        # Abschnitte der BS-Sendezeit auf der Zeitachse des UE: (Beginn, Ende, Sendebytes je (K, Slot))
        absch = [(0, len(seg_b[0][0]) if neustart else (1 << 62), info["nutz"])]
        if neustart and len(seg_b) == 2:
            pz = [int(z[2]) for z in M.get("PAUSE", []) if z[1] == "0"]
            _, _, info2 = register(M, rx, t_rst, 1 << 62)
            absch.append((len(seg_b[0][0]) + (pz[0] if pz else 0), 1 << 62, info2["nutz"]))
        for p in [x for x in kenn[(1, 0xA6)]["soll"]]:
            w = p["worte"]
            if not (w[1] >> 8) & 1:
                continue
            a = [x for x in absch if x[0] <= p["n0"] and p["n0"] + 950 <= x[1]]
            if not a:
                continue                                     # Schlitz über die Naht des Neustarts hinweg
            t0, _, nz = a[0]
            K = int(round((p["n0"] - t0 - D - SYM * QREF_DL[p["slot"]]) / float(SF_SMP)))
            n_cmp += 1
            by = bytes(rx.paket_bytes(p))
            sb = nz.get(K, {}).get(p["slot"])
            dn = p["n0"] - t0 - (rf._pos(K, QREF_DL[p["slot"]]) + D)
            abw = max(abw, abs(dn))
            if sb is not None and by == sb and abs(dn) <= 2:
                ok += 1
            else:
                ohne.append((K, p["slot"], dn))
        genau = fall in ("ab", "c", "e", "g", "z", "s", "sd", "t", "tk")
        merke("K4", "DL Ende zu Ende: jedes Paket mit richtiger Prüfsumme am UE = TXMEM-Bytes der BS-Software für "
              "(Unterrahmen, Slot), Schlitzlage = Sendeposition + %d%s" % (D, "" if genau else " ± 2 (Raster des UE)"),
              n_cmp > 0 and ok == n_cmp and (abw == 0 or not genau),
              "%d von %d, größte Abweichung der Lage %d%s" % (ok, n_cmp, abw, (", abweichend %s" % ohne[:4]) if ohne else ""))
        rx0 = regs_bs["rx0"]
        c0 = None
        ws0 = [z for z in M.get("W", []) if z[1] == "0" and z[0] < t_rst and int(z[8]) > 0]
        if ws0:
            c0 = float(np.median([z[0] - cps * int(z[8]) for z in ws0])) if cps != 390 else float(
                np.median([z[0] - 390.5 * int(z[8]) for z in ws0]))
        ok = n_cmp = 0
        ohne = []
        cpsf = 390.5 if cps == 390 else float(cps)
        for p in kenn[(0, 0xA6)]["soll"]:
            w = p["worte"]
            if not (w[1] >> 8) & 1:
                continue
            n_cmp += 1
            K = (p["n0"] - rx0) // SF_SMP
            t_b = c0 + cpsf * p["n0"]                         # Takt des Schlitzbeginns an der BS
            # der Scheduler-Lauf des UE für UL-Unterrahmen K liegt 20 … 70 Symbole vor dem Schlitz
            kand = [u for u in info["ul"] if u["slot"] == p["slot"] and u["par"] == K % 2 and 0 < t_b - u["takt"] < 90 * SYM * cpsf]
            by = bytes(rx.paket_bytes(p))
            if kand and by == kand[-1]["bytes"]:
                ok += 1
            else:
                ohne.append((K, p["slot"], len(kand)))
        merke("K4", "UL Ende zu Ende: jedes Paket mit richtiger Prüfsumme an der BS = TXMEM-Bytes der UE-Software für "
              "den Schlitz", n_cmp > 0 and ok == n_cmp if fall not in ("z", "tk") or n_cmp else True,
              "%d von %d%s" % (ok, n_cmp, (", abweichend %s" % ohne[:4]) if ohne else ""))
    # ------------------------------------------------------------------ K5 Abdeckung je Fall
    def typ_stufe(inst):
        """Zähler der gelesenen 0xA6-Pakete: (Typ, Stufe) -> [n, n mit crc_ok]"""
        c = {}
        for _, txt, z in kenn[(inst, 0xA6)]["ist"] + kenn[(inst, 0xA6)].get("ist2", []):
            w = [int(x, 16) for x in txt.split()[:2]]
            k = ((w[0] >> 20) & 15, (w[0] >> 12) & 15)
            c.setdefault(k, [0, 0])
            c[k][0] += 1
            c[k][1] += (w[1] >> 8) & 1
        return c
    cu, cb = (typ_stufe(1), typ_stufe(0)) if (1, 0xA6) in kenn else ({}, {})
    alt_b = [z for z in pkt_zeilen(M, 0) if z[1].startswith("a5")]
    n_ulc = sum(1 for z in alt_b if int(z[2][3]) == 5 and int(z[2][5]) == 1)
    n_ra = sum(1 for z in alt_b if int(z[2][3]) == 6 and int(z[2][5]) == 1)
    Z["ulctrl_ra"] = (n_ulc, n_ra)
    fin = M.get("FINAL", [])
    bsu = kv(fin[0][1:]) if fin else {}
    ueu = kv(fin[-1][1:]) if fin else {}
    Z["mac"] = (bsu.get("succ"), bsu.get("fail"), ueu.get("succ"), ueu.get("fail"))
    if fall in ("ab", "d"):
        dl = [cu.get((0, s), [0, 0]) for s in range(15)]
        ulp = [cb.get((4, s), [0, 0]) for s in range(15)]
        bc = cu.get((1, 2), [0, 0])
        if fall == "ab":
            merke("K5", "(a) DL: das UE empfängt in jeder der 15 Stufen (UE_ID.stufe_dl) mindestens 3 Schlitze, alle mit "
                  "richtiger Prüfsumme", all(x[0] >= 3 and x[0] == x[1] for x in dl), "je Stufe gelesen/richtig: %s" % (
                      " ".join("%d/%d" % tuple(x) for x in dl)))
            merke("K5", "(a) Broadcast mit NG_CFG.bc_stufe = 2: Pakete Typ 1, Nutzer 1, richtige Prüfsumme", bc[0] >= 4 and
                  bc[0] == bc[1], "%d gelesen, %d richtig" % tuple(bc))
            merke("K5", "(b) UL: die BS empfängt in jeder der 15 Stufen (USERTAB.ul_stufe, Nutzerkontext 2) mindestens 3 "
                  "Schlitze, alle richtig; daneben ULCTRL und RA", all(x[0] >= 3 and x[0] == x[1] for x in ulp) and
                  n_ulc >= 5 and n_ra == 1, "je Stufe gelesen/richtig: %s; ULCTRL %d, RA %d" % (
                      " ".join("%d/%d" % tuple(x) for x in ulp), n_ulc, n_ra))
            merke("K5", "(a)(b) MAC beider Seiten: jeder Kanal mit richtiger Prüfsumme angenommen, keiner verworfen",
                  bsu.get("fail") == "0" and ueu.get("fail") == "0" and int(bsu.get("succ", 0)) >= sum(x[1] for x in ulp) and
                  int(ueu.get("succ", 0)) >= sum(x[1] for x in dl), "BS succ/fail %s/%s, UE %s/%s" % Z["mac"])
        else:
            n_dl, r_dl = sum(x[0] for x in dl), sum(x[1] for x in dl)
            n_ul, r_ul = sum(x[0] for x in ulp), sum(x[1] for x in ulp)
            # Schwelle + 3 dB: Blockfehler < 1 % erwartet; verlangt wird, dass mindestens 9 von 10 Paketen richtig sind
            # und in jeder Stufe eines ankommt (die alten Steuerkanäle begrenzen bei den untersten Stufen die Zahl)
            merke("K5", "(d) Rauschen Schwelle + 3 dB, Ablage bis ±400 Hz mit Sprung um 100 Hz, Pegel 0 … −18 dB: DL in "
                  "jeder Stufe empfangen, mindestens 90 % richtig", all(x[0] >= 1 for x in dl) and r_dl >= 0.9 * n_dl,
                  "je Stufe gelesen/richtig: %s; Summe %d/%d" % (" ".join("%d/%d" % tuple(x) for x in dl), r_dl, n_dl))
            merke("K5", "(d) ebenso UL an der BS", all(x[0] >= 1 for x in ulp) and r_ul >= 0.9 * n_ul,
                  "je Stufe gelesen/richtig: %s; Summe %d/%d" % (" ".join("%d/%d" % tuple(x) for x in ulp), r_ul, n_ul))
            for inst, wer, r in ((1, "UE", r_ue), (0, "BS", r_bs)):
                vs = [s for s in r["schlitze"] if s.get("empfang") and s.get("vollst")]
                hz = [rx.sf.ablage_hz(s["dtheta"]) for s in vs]
                Z["%s_tau" % wer.lower()] = (min(s["tau8"] for s in vs), max(s["tau8"] for s in vs)) if vs else None
                Z["%s_its" % wer.lower()] = (float(np.mean([s["its"] for s in vs])), max(s["its"] for s in vs)) if vs else None
                Z["%s_hz" % wer.lower()] = (float(min(hz)), float(max(hz))) if hz else None
            st = M.get("PLSTAT", [])
            Z["sync"] = (S[1]["sync_gain"], S[1]["sync_loss"])
    if fall == "c":
        # längste Folge unmittelbar aufeinanderfolgender Schlitze (Abstand 15 Symbole) mit Paket, je Seite und Stufe
        def folge(r, st, crc=None):
            best = cur = 0
            letzt = None
            for s in r["schlitze"]:
                g = s.get("empfang") and s.get("vollst") and s["stufe"] == st and (crc is None or bool(s["crc_ok"]) == crc)
                if g and letzt is not None and s["n0"] - letzt in (15 * SYM, 19 * SYM):
                    cur += 1
                elif g:
                    cur = 1
                else:
                    cur = 0
                letzt = s["n0"] if g else None
                best = max(best, cur)
            return best
        f = dict(dl14=folge(r_ue, 14, True), ul14=folge(r_bs, 14, True), ul13=folge(r_bs, 13, False), dl13=folge(r_ue, 13, False))
        its13 = [s["its"] for r in (r_ue, r_bs) for s in r["schlitze"] if s.get("empfang") and s.get("vollst") and s["stufe"] == 13]
        Z["folgen"] = f
        merke("K5", "(c) Stufe 14, %d Takte je Abtastwert: vier Schlitze in Folge in beiden Richtungen, richtig dekodiert, "
              "kein verlorener Schlitz" % cps, f["dl14"] >= 4 and f["ul14"] >= 4, "längste Folge im kleinsten Abstand: DL %d, "
              "UL %d" % (f["dl14"], f["ul14"]))
        merke("K5", "(c) ungünstigster Fall der Dekodierzeit: Empfänger mit Stufe 13 statt 14 – jeder Schlitz 20 Durchläufe, "
              "mindestens vier in Folge, alle Pakete da (Prüfsumme falsch)", f["ul13"] >= 4 and (cps == 390 or f["dl13"] >= 4)
              and its13 and min(its13) == 20, "längste Folge UL %d, DL %d; Durchläufe %s" % (
                  f["ul13"], f["dl13"], sorted(set(its13))))
    if fall == "c" and cps == 128:
        w1, w0 = Z["ue_wait"], Z["bs_wait"]
        merke("K5", "RXQ-Arbiter unter Gleichzeitigkeit (Arbiter-Proben des Prüfstands): am UE wartet ein altes Paket auf "
              "ein laufendes NG-Paket und ein NG-Wort auf ein laufendes altes Paket, an der BS ein NG-Wort auf ein altes "
              "Paket – alle Pakete bleiben Wort für Wort gleich dem Modell (K3)", w1[0] > 0 and w1[1] > 0 and w0[1] > 0,
              "längste Wartezeit in Takten: UE alt %d, NG %d; BS alt %d, NG %d" % (w1[0], w1[1], w0[0], w0[1]))
    if fall == "e":
        pl = [(z[0], z[1:]) for z in M.get("PLAN", [])]

        def takt(p, wer, akt, a0=None, a1=None):
            for t, f in pl:
                if int(f[0]) == p and f[1] == wer and f[2] == akt and (a0 is None or f[3] == a0) and (a1 is None or f[4] == a1):
                    return t
            return None

        def pakete(inst, von, bis, typ=None):
            return [z for z in kenn[(inst, 0xA6)]["ist"] if von <= z[0] < bis and (typ is None or int(z[2][3]) == typ)]
        rnd = int(1.5 * SYM * 14 * cps)                        # ein Schlitz samt Dekodierung und Auslesen
        t_aus, t_an = takt(21 * 64 + 34, "M", "aus", "1", "1"), takt(23 * 64 + 34, "M", "aus", "1", "0")
        leer = [s for s in r_bs["schlitze"] if s.get("empfang") and s.get("vollst") and not s["crc_ok"]]
        nul = [s for s in leer if s["e_hi"] == 0]
        merke("K5", "(e) zugewiesene UL-Schlitze ohne Sendung (UL stumm): die BS liefert je Schlitz ein Paket mit falscher "
              "Prüfsumme, Wort für Wort wie das Modell", len(nul) >= 3 and t_aus is not None and
              len([z for z in pakete(0, t_aus, t_an + rnd) if int(z[2][5]) == 0]) >= len(nul) - 1,
              "%d Schlitze ohne Signal (E = 0) im Modell, Pakete mit crc_ok = 0 an der BS im Zeitraum %d" % (
                  len(nul), len([z for z in pakete(0, t_aus or 0, (t_an or 0) + rnd) if int(z[2][5]) == 0])))
        fenster = [("USERTAB.valid = 0", 0, takt(25 * 64 + 22, "B", "wr", "3008", "0"), takt(27 * 64 + 22, "B", "wr", "3008", "5"), 4),
                   ("USERTAB.ul_stufe = 15", 0, takt(29 * 64 + 22, "B", "wr", "3008", "1f"), takt(31 * 64 + 22, "B", "wr", "3008", "5"), 4),
                   ("UE_ID.stufe_dl = 15", 1, takt(33 * 64 + 22, "U", "wr", "80", "f12"), takt(35 * 64 + 22, "U", "wr", "80", "212"), 0),
                   ("NG_CFG.bc_stufe = 15", 1, takt(37 * 64 + 22, "U", "wr", "150", "30f"), takt(39 * 64 + 22, "U", "wr", "150", "305"), 1)]
        for name, inst, t0, t1, typ in fenster:
            if t0 is None or t1 is None:
                merke("K5", "(e) %s: Aktion im Ablaufplan gefunden" % name, False)
                continue
            # zugewiesene Schlitze im Fenster laut Modell (nicht empfangen), Pakete des Typs davor und danach
            drin = pakete(inst, t0 + rnd, t1, typ)
            vor = pakete(inst, t0 - 3 * SF_SMP * cps, t0, typ)
            nach = pakete(inst, t1 + rnd, t1 + rnd + 3 * SF_SMP * cps, typ)
            merke("K5", "(e) %s: kein Paket des Typs %d, solange der Wert steht; davor und danach wieder Pakete (nichts "
                  "hängt)" % (name, typ), not drin and len(vor) >= 1 and len(nach) >= 1,
                  "Pakete davor %d, im Fenster %d, danach %d" % (len(vor), len(drin), len(nach)))
        t5, t2 = takt(39 * 64 + 22, "U", "wr", "150", "305"), takt(41 * 64 + 22, "U", "wr", "150", "302")
        bc5 = [z for z in pakete(1, t5 or 0, (t2 or 0) + rnd, 1)]
        merke("K5", "(e) NG_CFG.bc_stufe = 5 gegen Broadcast der Stufe 2: Pakete Typ 1 mit Stufe 5, Länge 130, falscher "
              "Prüfsumme – Wort für Wort wie das Modell", t5 is not None and len(bc5) >= 1 and
              all(int(z[1].split()[0], 16) & 0xFFFF == 0x5082 and int(z[2][5]) == 0 for z in bc5 if z[0] > t5 + rnd),
              "%d Pakete, W0 %s" % (len(bc5), sorted(set(z[1].split()[0] for z in bc5))))
        tc = takt(43 * 64 + 22, "B", "wr", "c0", "22")
        nachc = pakete(0, (tc or 0) + rnd, 1 << 62) + [z for z in alt_b if z[0] > (tc or 0) + rnd and int(z[2][3]) == 5]
        zug = [s for s in r_bs["schlitze"] if s["user"] == 2 and not s.get("empfang") and s["n0"] > (len(seg_b[0][0]) - 4 * SF_SMP)]
        merke("K5", "(e) Kontext des Nutzers gelöscht (CTX_CMD): danach kein Paket 0xA6 und kein ULCTRL mehr, obwohl "
              "weiter zugewiesen wird", tc is not None and not nachc and len(zug) >= 2 and r_bs["ctx_valid"] == 0,
              "Pakete danach %d, zugewiesene Schlitze ohne Empfang in den letzten 4 Unterrahmen %d, ctx_valid %04x" % (
                  len(nachc), len(zug), r_bs["ctx_valid"]))
        nz = [s for r in (r_ue, r_bs) for s in r["schlitze"] if not s.get("empfang")]
        merke("K5", "(e) nicht zugewiesene Schlitze: kein Auftrag, kein Paket (Zahl der Schlitzaufträge im Kern = Modell)",
              abs(int(S[1]["ng_job"]) - sum(1 for s in r_ue["schlitze"] if s.get("empfang"))) <= 1 and
              abs(int(S[0]["ng_job"]) - sum(1 for s in r_bs["schlitze"] if s.get("empfang"))) <= 1,
              "Aufträge UE %s (Modell %d), BS %s (Modell %d); NG_REF ohne Empfang %d" % (
                  S[1]["ng_job"], sum(1 for s in r_ue["schlitze"] if s.get("empfang")), S[0]["ng_job"],
                  sum(1 for s in r_bs["schlitze"] if s.get("empfang")), len(nz)))
    if fall == "f" and not neustart:
        st = [(z[0], int(z[1]), int(z[2])) for z in M.get("STAU", [])]
        for inst, wer in ((0, "BS"), (1, "UE")):
            an = [t for t, k, v in st if k == inst and v == 1]
            ab = [t for t, k, v in st if k == inst and v == 0]
            k = kenn[(inst, 0xA6)]
            verl = [k["soll"][j] for j in k["mitte"]]
            nach = [z for z in k["ist"] if ab and z[0] > ab[0] + 6 * SF_SMP * cps]
            s = S[inst]
            merke("K5", "(f) Überlast an der %s (Paketstrom 0xA6 drei Unterrahmen angehalten): beide Bänke laufen voll, "
                  "Schlitze gehen mit Budget-Meldung verloren, danach kommt jedes Paket wieder" % wer,
                  len(an) == 1 and len(ab) == 1 and int(s["voll2"]) > 0 and int(s["ng_err_slot"]) >= 1 and len(nach) >= 6,
                  "angehalten %s Takte, verloren %s (mess_fehl %s), Takte mit zwei vollen Bänken %s, Pakete nach dem "
                  "Aufholen %d" % ((ab[0] - an[0]) if an and ab else "?", s["ng_err_slot"], s["ng_fehl"], s["voll2"], len(nach)))
        loss = [z for z in M.get("SYNCLOSS", []) if z[1] == "1"]
        gain = [z for z in M.get("SYNCGAIN", []) if z[1] == "1"]
        nach = [z for z in kenn[(1, 0xA6)]["ist"] if loss and z[0] > loss[0][0] and int(z[2][5]) == 1]
        merke("K5", "(f) Sync-Verlust des UE (DL ab Symbol 22 stumm, mitten in einem Schlitz): Verlust gemeldet, neu "
              "synchronisiert, danach wieder Pakete mit richtiger Prüfsumme – alles wie das Modell", len(loss) >= 1 and
              len(gain) >= 2 and len(nach) >= 4, "Sync-Verlust %d, Sync-Gewinn %d, richtige Pakete nach dem Verlust %d" % (
                  len(loss), len(gain), len(nach)))
    if neustart:
        s = S[0]
        n_gut = sum(1 for z in kenn[(0, 0xA6)].get("ist2", []) if int(z[2][5]) == 1)
        j_vor = sum(1 for z in M.get("NGJ", []) if z[1] == "0" and z[0] < t_rst)
        m_vor = sum(1 for z in M.get("NGM", []) if z[1] == "0" and z[0] < t_rst)
        merke("K5", "(f) tb_restart der BS mitten im UL-Schlitz: NG-Zweig neu gestartet, der angefangene Schlitz entfällt, "
              "die RXQ bleibt paketweise (jedes gelesene Paket gültig), danach wieder Pakete mit richtiger Prüfsumme",
              int(s["tb_restart"]) == 1 and int(s["ng_rst"]) == 1 and j_vor == m_vor + 1 and n_gut >= 8 and
              int(s["err7"]) == 0,
              "tb_restart %s, Neustart des NG-Zweigs %s, bis zum Neustart %d Schlitzaufträge und %d Messwerte (der "
              "angefangene Schlitz entfällt), 0xA6 nach dem Neustart %s (gelesen, gleich, Soll), davon mit richtiger "
              "Prüfsumme %d; alte Pakete nach dem Neustart %s (gelesen, gleich, Soll)" % (
                  s["tb_restart"], s["ng_rst"], j_vor, m_vor, Z.get("neustart_nach"), n_gut, Z.get("neustart_alt_nach")))
    if fall == "m":
        merke("K5", "Prüfmusterbetrieb: DLCTRL weist nichts zu – kein Schlitzauftrag, kein Paket 0xA6 auf beiden Seiten",
              int(S[1]["ng_job"]) == 0 and int(S[0]["ng_job"]) == 0 and int(S[1]["ng_ev"]) > 50 and
              not kenn[(1, 0xA6)]["ist"] and not kenn[(0, 0xA6)]["ist"], "NG_REF am UE %s, Aufträge %s/%s" % (
                  S[1]["ng_ev"], S[1]["ng_job"], S[0]["ng_job"]))
    if fall == "z":
        assoc = [z for z in M.get("UEASSOC", []) if z[2] == "1"]
        hand = M.get("HANDASSOC", [])
        dlst = sorted(set(k[1] for k in cu if k[0] == 0))
        ulst = sorted(set(k[1] for k in cb if k[0] == 4))
        merke("K5", "Zusatz: Anmeldung über die MAC ohne Handeingriff (Associate-Response im Broadcast-Schlitz), danach "
              "Datenverkehr und Stufenwechsel über mac_bs_set_mcs", not hand and len(assoc) == 1 and ueu.get("assoc") == "1"
              and 5 in dlst and 7 in ulst, "angemeldet in Unterrahmen %s als Nutzer %s; DL-Stufen %s, UL-Stufen %s; MAC "
              "BS succ/fail %s/%s, UE %s/%s" % ((assoc[0][1] if assoc else "-", assoc[0][3] if assoc else "-", dlst, ulst) + Z["mac"]))
    # ------------------------------------------------------------------ Systemprobe M2 (m2_system.py)
    if (1, 0xA6) in kenn and fall in ("s", "sd", "k", "sk", "t", "tk"):
        ms.werte(L, merke, Z, dict(M=M, S=S, kenn=kenn, info=info, regs_bs=regs_bs, cps=cps, reg=reg, ueu=ueu, bsu=bsu,
                                   ui=ui, uq=uq, bi=seg_b[0][0], bq=seg_b[0][1]))
    # ------------------------------------------------------------------ K6 Zeiten
    zt = {}
    res = []
    n_halt = 0
    for inst in (0, 1):
        za, commits = ng_zeiten(M, inst)
        # Schlitze, deren Paket der Prüfstand angehalten hat (Stau, Arbiter-Proben), zählen nicht zu den Zeiten
        sta = sorted((z[0], int(z[2])) for z in M.get("STAU", []) if z[1] == str(inst))
        halt = [(a[0], b[0]) for a, b in zip(sta[0::2], sta[1::2])] + ([(sta[-1][0], 1 << 62)] if len(sta) % 2 else [])
        frei = []
        for x in za:
            if "p" in x and any(a <= x["p"] and x["dj"] <= b + 400000 for a, b in halt):
                n_halt += 1
            else:
                frei.append(x)
        za = frei
        for x in za:
            if x.get("ende") is None or "p" not in x:
                continue
            e = zt.setdefault(x["stufe"], dict(n=0, ep=[], dp=[], ec=[]))
            e["n"] += 1
            e["ep"].append(x["p"] - x["ende"])
            e["dp"].append(x["p"] - x["dj"])
            if x.get("commit"):
                e["ec"].append(x["commit"] - x["ende"])
        # Reserve: Paket fertig bis zur Übernahme der Softwerte des nächsten Schlitzes im kleinsten Abstand
        for x in za:
            if "p" not in x:
                continue
            nxt = [c for c in commits if c > x["dj"]]
            if nxt and nxt[0] - (x.get("commit") or x["dj"]) < 20 * SYM * (cps + 1):
                res.append((nxt[0] - x["p"], x["stufe"], x.get("its", -1), nxt[0] - (x.get("commit") or x["dj"]), x["p"] - x["dj"]))
    Z["zeiten"] = {str(st): dict(n=e["n"], ep=(min(e["ep"]), max(e["ep"])), dp=(min(e["dp"]), max(e["dp"])),
                                 ec=(min(e["ec"]), max(e["ec"])) if e["ec"] else None) for st, e in sorted(zt.items())}
    if res:
        res.sort()
        Z["reserve"] = dict(min=res[0], n=len(res), halt=n_halt)
    if fall == "c" and res:
        r0 = res[0]
        merke("K6", "(c) %d Takte je Abtastwert: das Paket des vorigen Schlitzes ist in der RXQ, bevor die Softwerte des "
              "nächsten im Puffer stehen (eine Bank genügt)" % cps, r0[0] > 0, "kleinste Reserve %d Takte (Stufe %d, %d "
              "Durchläufe, Abstand der Übernahmen %d, Dekodierauftrag bis Paket %d), %d Schlitzpaare im kleinsten Abstand" % (
                  r0[0], r0[1], r0[2], r0[3], r0[4], len(res)))


# ---------------------------------------------------------------------------------------------------- Mutanten
MUTANTEN = [
    ("M1", "ng_rx_ctl.v", "localparam [31:0] OFF_UE  = N0_KORR_UE - 67;", "localparam [31:0] OFF_UE  = N0_KORR_UE - 66;",
     "ng_rx_ctl: Schlitzlage am UE um einen Abtastwert daneben (cur_n − 66)"),
    ("M2", "ng_rx_ctl.v", "asg_w[{2'b01, e_slot, 2'b00} +: 4]", "asg_w[{2'b00, e_slot, 2'b00} +: 4]",
     "ng_rx_ctl: BS nimmt das DL-Nibble statt des UL-Nibbles der Zuweisung"),
    ("M3", "ng_rx_ctl.v", "bs_cur_sf[0] ? lat_assign1 : lat_assign0;", "bs_cur_sf[0] ? lat_assign0 : lat_assign1;",
     "ng_rx_ctl: Zuweisung der falschen Parität"),
    ("M4", "ng_rx_ctl.v", "sj_stufe  <= ue_stufe;", "sj_stufe  <= bc_stufe;",
     "ng_rx_ctl: Unicast am UE mit bc_stufe statt UE_ID.stufe_dl"),
    ("M5", "ng_rx_ctl.v", "pk_parity    <= meta_q[2];", "pk_parity    <= meta_q[3];",
     "ng_rx_ctl: Parität im Paketkopf aus sf[1]"),
    ("M6", "ng_rx_ctl.v", "sj_dtheta <= dth_ue;", "sj_dtheta <= 32'd0;",
     "ng_rx_ctl: Startwert des Frequenzworts am UE 0 statt SYNC_CFO"),
    # (ein Mutant "UE wartet nicht auf das DLCTRL-Ergebnis" ist im Betrieb nicht erkennbar: das Ergebnis steht 17 126
    # Takte (128 Takte je Abtastwert) vor dem Ereignis von Schlitz 0, dlc_pend ist dort nie 1 – Lauf stufen)
    ("M7", "ng_rx_ctl.v", "dl_asg_r   <= ue_dl_asg;", "dl_asg_r   <= {ue_dl_asg[5:0], ue_dl_asg[7:6]};",
     "ng_rx_ctl: Schatten der DLCTRL-Zuweisung um einen Slot verschoben"),
    # die Marke zählt erst, wenn mehrere Schlitze warten (sonst ist der Kopf des vorigen schon gelesen): Lauf stoer
    ("M8", "ng_rx_ctl.v", "tag_r    <= tag_r + 4'd1;", "tag_r    <= tag_r;",
     "ng_rx_ctl: Marke wird nicht weitergezählt (Kopffelder wartender Schlitze überschrieben)", "stoer"),
    ("M9", "ng_rxq_pack.v", "rxcrc_r <= {rxcrc_r[7:0], in_data};", "rxcrc_r <= {in_data, rxcrc_r[15:8]};",
     "ng_rxq_pack: CRC-Bytes in falscher Reihenfolge"),
    ("M10", "ng_rxq_pack.v", "wire [31:0] w3 = {{7{tau_r[8]}}, tau_r, rssi_r};", "wire [31:0] w3 = {7'd0, tau_r, rssi_r};",
     "ng_rxq_pack: tau ohne Vorzeichenerweiterung"),
    ("M11", "ng_rxq_pack.v", "wire              nm_gross = |(yg_r[39:16] | yu_r[39:16]);",
     "wire              nm_gross = |(yg_r[39:17] | yu_r[39:17]);", "ng_rxq_pack: Normierung von W4 auf 17 statt 16 bit"),
    ("M12", "ng_rxq_pack.v", "4'd5:    f_len = 9'd130;", "4'd5:    f_len = 9'd129;",
     "ng_rxq_pack: Länge der Stufe 5 um ein Byte zu klein"),
    ("M13", "ng_rxq_pack.v", "if ((bpos_r == 2'd3) || (ridx_nx == len_r)) begin", "if (bpos_r == 2'd3) begin",
     "ng_rxq_pack: letztes Teilwort wird nicht abgeschlossen"),
    ("M14", "ng_rx_chain.v", ".mess_e_hi(ng_ld_energy[37:22])", ".mess_e_hi(ng_ld_energy[36:21])",
     "ng_rx_chain: Energie im Paketkopf um ein Bit verschoben"),
    ("M15", "ng_rx_chain.v", "be_cnt_crc[1] | ng_cnt_bad, be_cnt_crc[0] | ng_cnt_ok};", "be_cnt_crc[1] | ng_cnt_ok, be_cnt_crc[0] | ng_cnt_bad};",
     "ng_rx_chain: Zähler CRC OK/BAD vertauscht"),
    ("M16", "ng_core.v", "rq_own_r  <= g_rx ? 2'd0 : (g_ng ? 2'd1 : 2'd2);", "rq_own_r  <= g_rx ? 2'd0 : (g_ng ? 2'd2 : 2'd1);",
     "ng_core: RXQ-Arbiter merkt sich den falschen Erzeuger"),
    ("M17", "ng_core.v", ".bc_stufe(ng_cfg[3:0]),", ".bc_stufe(ng_cfg[7:4]),",
     "ng_core: bc_stufe aus NG_CFG[7:4]"),
    ("M18", "ng_core.v", ".stufe_dl(ue_id[11:8]),", ".stufe_dl({1'b0, ue_id[10:8]}),",
     "ng_core: stufe_dl nur 3 bit (Stufen ab 8 falsch)"),
    # C2.4, Rückweg (a) (geteilte Rechenwerke): Anker MA1, MA2, MA4, MA5 im Kopf von ng_rx_chain.v (Stand
    # ng/stand/c1b_rtl; im lebenden Baum erst nach dem Zusammenbau C2.11 - vorher "Mutation nicht angewandt").
    # Anker MA3 (wartender Neustart, "ng_abw_r  <= ng_abb && xw_bel;") fehlt hier mit Absicht: tb_restart kommt erst
    # nach 4 096 Takten ohne Abtaststrobe (hnap_timebase LOST_CLKS), dann läuft kein alter Auftrag mehr - im Lauf
    # neustart liegt der Neustart des NG-Zweigs einen Takt nach tb_restart, der Wartezweig ist in keinem Lauf erreichbar.
    ("M19", "ng_rx_chain.v", "own_r     <= la_y_r;", "own_r     <= !la_y_r;",
     "ng_rx_chain (Rückweg a): Ergebnis von Lader und FFT geht an den falschen Auftraggeber des alten Empfangs"),
    ("M20", "ng_rx_chain.v", "ld_eig_r <= ld_ausg_ende && !own_v_r;", "ld_eig_r <= 1'b0;",
     "ng_rx_chain (Rückweg a): Schattenregister der Energie folgt den eigenen Laderaufträgen nicht mehr (Kopfwert E)"),
    ("M21", "ng_rx_chain.v", "dq_d_r   <= dg_c ? c_din_d   : e_din_d;", "dq_d_r   <= dg_c ? e_din_d   : c_din_d;",
     "ng_rx_chain (Rückweg a): Teiler bekommt den Divisor des anderen Auftraggebers"),
    ("M22", "ng_rx_chain.v", "rb_t_wr <= t_abs[31:0] + 32'd1;", "rb_t_wr <= t_abs[31:0] + 32'd2;",
     "ng_rx_chain (Rückweg a): Schreibstand für Sync und Ablaufsteuerung um einen Abtastwert voraus"),
]


def mutant_bau(mu):
    name, datei, alt, neu, text = mu[:5]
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
                            os.path.join(d, "bau.log"), timeout=900)
    return name, text, rc == 0, "Bau rc=%d, %.0f s" % (rc, sek)


def mutant_lauf(mu):
    name, datei, alt, neu, text = mu[:5]
    d = os.path.join(MUT, name)
    vtb = os.path.join(d, "obj", "Vtb")
    if not os.path.exists(vtb):
        return name, text, False, "kein Kompilat"
    bezug = [x for x in LAEUFE + [MUTLAUF] if x["name"] == (mu[5] if len(mu) > 5 else "mut")][0]
    L = dict(bezug, dir=os.path.join(d, "lauf"))
    _, rc, sek = sim_einer((L, vtb, L["dir"]))
    if rc != 0:
        erg = (name, text, True, "Lauf rc=%d" % rc)
    else:
        _, P, _ = werte_lauf(L)
        bad = [t for (_, t, ok, _) in P if not ok]
        erg = (name, text, len(bad) > 0, "Lauf %s: %d von %d Prüfpunkten schlagen fehl: %s" % (L["name"], len(bad), len(P), "; ".join(
            b.split(": ", 1)[1][:70] for b in bad[:2])))
    with open(os.path.join(ERG, "mut_%s.json" % name), "w") as f:
        json.dump(erg, f)
    for wurzel in (os.path.join(d, "obj"), os.path.join(d, "rtl")):
        shutil.rmtree(wurzel, ignore_errors=True)
    for f in os.listdir(L["dir"]):
        if f.endswith(".bin"):
            os.remove(os.path.join(L["dir"], f))
    return erg


# ---------------------------------------------------------------------------------------------------- Schritte
def schritt_lint():
    P = []
    rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", FRTL, "--top-module", "ng_top",
                           os.path.join(RTL, "ng_top.v")], os.path.join(LOG, "lint_ng_top.log"))
    P.append(("K1", "lint ng_top mit allen Untermodulen (verilator -Wall)", rc == 0 and aus.strip() == "",
              "rc=%d, %d Zeilen" % (rc, len(aus.strip().splitlines()))))
    rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-GHNAP_DBG=0", "-y", RTL, "-y", FRTL, "--top-module",
                           "ng_top", os.path.join(RTL, "ng_top.v")], os.path.join(LOG, "lint_ng_top_dbg0.log"))
    P.append(("K1", "lint ng_top mit HNAP_DBG = 0", rc == 0 and aus.strip() == "", "rc=%d, %d Zeilen" % (
        rc, len(aus.strip().splitlines()))))
    for m in ("ng_rx_ctl", "ng_rxq_pack", "ng_rx_chain", "ng_sw_rx", "ng_core"):       # C1: + ng_sw_rx, ng_core
        rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", FRTL, "--top-module", m,
                               os.path.join(RTL, m + ".v")], os.path.join(LOG, "lint_%s.log" % m))
        P.append(("K1", "lint %s einzeln (verilator -Wall)" % m, rc == 0 and aus.strip() == "", "rc=%d, %d Zeilen" % (
            rc, len(aus.strip().splitlines()))))
    d = os.path.join(LOG, "lint3")
    os.makedirs(d, exist_ok=True)
    rc, aus, _ = lauf_cmd(["bash", os.path.join(FN, "tools", "lint.sh"), "-y", FRTL, "-y", RTL, "-t", "hnap_top_bd",
                           os.path.join(FN, "board", "hnap_top_bd.v")], os.path.join(LOG, "lint_hnap_top_bd.log"), cwd=d)
    letzte = [z for z in aus.splitlines() if z.startswith("HNAP_LINT_RESULT")]
    P.append(("K1", "Board-Hülle hnap_top_bd mit ng/rtl: drei Werkzeugstufen (iverilog -Wall, verilator -Wall, xvlog) wie "
              "fpga_ng/tb/ap41", rc == 0 and letzte and "PASS" in letzte[-1], letzte[-1] if letzte else "rc=%d" % rc))
    rc, aus, _ = lauf_cmd(["verilator", "--lint-only", "-Wall", "-Wno-UNUSEDSIGNAL", "-Wno-PINCONNECTEMPTY",
                           "-Wno-DECLFILENAME", "-Wno-PROCASSWIRE", "-y", RTL, "-y", FRTL, "--top-module", "tb_m2",
                           os.path.join(HERE, "tb_m2.v")], os.path.join(LOG, "lint_tb_m2.log"))
    P.append(("K1", "lint Prüfstandshülle tb_m2 (zwei ng_core, hierarchische Abgriffe, force für den Stau)",
              rc == 0 and aus.strip() == "", "rc=%d, %d Zeilen" % (rc, len(aus.strip().splitlines()))))
    json.dump(dict(P=P), open(os.path.join(ERG, "_lint.json"), "w"))
    return P


def schritt_bau():
    shutil.rmtree(OBJ, ignore_errors=True)
    rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ, RTL], os.path.join(LOG, "bau.log"), timeout=900)
    P = [("K1", "Bau: Verilator-Modell tb_m2 (zwei ng_core mit NG-Empfang), Rahmen, PS-Software fpga_ng/sw mit HNAP-MAC",
          rc == 0 and "bau ok" in aus, "rc=%d, %.0f s" % (rc, sek))]
    # Varianten für die Systemprobe: obj_k2/obj_km2 mit NG_N0_KORR_BS = ±2 (Läufe zeit_*), obj_t mit zwei Rechenfäden
    for name, zus, text in (("obj_k2", "-GN0K_BS=2", "NG_N0_KORR_BS = 2 (Lauf zeit_p2)"),
                            ("obj_km1", "-GN0K_BS=-1", "NG_N0_KORR_BS = -1 (Lauf zeit_m1)"),
                            ("obj_km2", "-GN0K_BS=-2", "NG_N0_KORR_BS = -2 (Lauf zeit_m2)"),
                            ("obj_t", "--threads 2", "zwei Rechenfäden (Dauerlauf sys_dauer, gleiche Mitschrift)")):
        d = os.path.join(B, name)
        shutil.rmtree(d, ignore_errors=True)
        rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), d, RTL, "kern", zus], os.path.join(LOG, "bau_%s.log" % name),
                                timeout=900)
        P.append(("K1", "Bau der Variante %s: %s" % (name, text), rc == 0 and "bau ok" in aus, "rc=%d, %.0f s" % (rc, sek)))
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau.json"), "w"))
    return P


def schritt_lauf(namen, nur_werten=False, nur_sim=False):
    laeufe = [L for L in LAEUFE + [MUTLAUF] if L["name"] in namen]
    sek = {}
    P = []
    if not nur_werten:
        # Kompilat je Lauf: build/obj; für zeit_* build/obj_k2 und obj_km2 (NG_N0_KORR_BS = ±2); für den Dauerlauf
        # build/obj_t (dasselbe Modell mit zwei Rechenfäden, gleiche Mitschrift). Höchstens 4 Rechenfäden zugleich:
        # ein Lauf mit zwei Fäden zählt doppelt.
        zwei = sum(1 for L in laeufe if L.get("obj") == "obj_t")
        with multiprocessing.Pool(max(1, JOBS - zwei)) as pool:
            erg = pool.map(sim_einer, [(L, os.path.join(B, L.get("obj", "obj"), "Vtb"), LAUF) for L in laeufe], chunksize=1)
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
        alt = {}
        pj = os.path.join(ERG, name + ".json")
        if nur_werten and os.path.exists(pj):
            alt = json.load(open(pj))
        ps = os.path.join(ERG, "_sim_%s.json" % name)
        if name not in sek and os.path.exists(ps):
            sek[name] = json.load(open(ps))["sek"]
        Z["sek"] = sek.get(name, alt.get("Z", {}).get("sek", 0))
        json.dump(dict(P=PP + [p for p in P if p[1].startswith(name + ":")], Z=Z), open(pj, "w"), default=str)
        P += PP
    return P


def aufraeumen():
    """Kompilate und alle Dateien über 1 MB in build/ löschen (CLAUDE.md, Platte); kleine Ergebnisdateien bleiben"""
    for d in [OBJ] + [os.path.join(B, x) for x in ("obj_k2", "obj_km1", "obj_km2", "obj_t")] + (
            [os.path.join(MUT, m) for m in os.listdir(MUT)] if os.path.isdir(MUT) else []):
        for u in ("v", "obj", "rtl", "c"):
            shutil.rmtree(os.path.join(d, u), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for f in dateien:
            p = os.path.join(wurzel, f)
            if not os.path.islink(p) and os.path.getsize(p) > (1 << 20):
                os.remove(p)


def schritt_abschluss():
    pruef, KZ = [], {}
    fehlt = []
    for n in ("_lint", "_bau"):
        p = os.path.join(ERG, n + ".json")
        if os.path.exists(p):
            pruef += [tuple(x) for x in json.load(open(p))["P"]]
        else:
            fehlt.append(n)
    for L in LAEUFE + [MUTLAUF]:
        p = os.path.join(ERG, L["name"] + ".json")
        if os.path.exists(p):
            j = json.load(open(p))
            pruef += [tuple(x) for x in j["P"]]
            KZ[L["name"]] = j["Z"]
        else:
            fehlt.append(L["name"])
    mres = []
    for mu in MUTANTEN:
        p = os.path.join(ERG, "mut_%s.json" % mu[0])
        if os.path.exists(p):
            e = json.load(open(p))
            mres.append(e)
            pruef.append(("K7", "Mutant %s (%s) erkannt" % (e[0], e[1]), bool(e[2]), e[3]))
        else:
            fehlt.append("mut_" + mu[0])
    ps = os.path.join(ERG, "_saett.json")
    if os.path.exists(ps):
        KZ["_saett"] = json.load(open(ps))
        st_ok, st_n = KZ["_saett"].get("selbsttest", (False, 0))
        g = KZ["_saett"]["gruppen"]
        pruef.append(("K8", "Sättigung (Befund 5): Ratenwandler-Modell = fpga_ng/tb/ap30/ap30_fir.py (300 Werte, mit Begrenzung)",
                      bool(st_ok) and st_n > 0, "gleich %s, begrenzte Werte im Test %d" % (st_ok, st_n)))
        pruef.append(("K8", "Sättigung: Sendestrom der BS in vier Lastfällen gerechnet (Stufe 14 voll, Stufe 14 wie s14_dauer, "
                      "Stufe 2 voll, Stufe 14 voll mit Prüfmuster)", len(g) == 4 and all(x["n_sf"] >= 1000 for x in g.values()),
                      "; ".join("%s: %d Unterrahmen, Kern %d, Ratenwandler %d begrenzt" % (k, x["n_sf"], x["sat_kern"], x["sat_dac"])
                                for k, x in sorted(g.items()))))
    else:
        fehlt.append("saett")
    for f in fehlt:
        pruef.append(("K2", "Schritt %s gelaufen" % f, False, "Ergebnis fehlt"))
    nfail = sum(1 for p in pruef if not p[2])
    res = "NG_TB_RESULT m2 %s checks=%d failed=%d" % ("PASS" if nfail == 0 else "FAIL", len(pruef), nfail)
    schreibe(pruef, KZ, mres, res)
    aufraeumen()
    print(res)
    return nfail


def schreibe(pruef, KZ, mres, res):
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    T = ["# ng/tb/m2 – NG-Empfang im Kern (Stand M2): zwei Kerne ng_core (BS, UE) mit der PS-Software fpga_ng/sw",
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     Schritte lint, bau, teil1 … teil11 (teil5 simuliert, teil5w wertet aus), saett, mut1 … mut4, abschluss von "
         "ng/tb/m2/Makefile (jeder für sich in hnap.slice, jeder unter 600 s)",
         "Werkzeuge:  %s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__),
         "RTL:        %s (NG_RTL; Vorgabe ng/rtl)" % RTL,
         "Sollwerte:  ng/sim/rahmen_fest_rx.py (RXQ-Pakete 0xA6 und 0xA5 beider Seiten), ng/sim/rahmen_fest.py (Sendestrom der BS), "
         "ng/tb/m1/ue_modell.py (alter Empfang des UE); Registerstand aus den Schreibzugriffen der Software (Mitschrift)",
         "Ergebnis:   " + res, "",
         "Läufe (Kanal: Verzögerung 3 Abtastwerte je Richtung; Pakete 0xA6 gelesen/mit richtiger Prüfsumme):"]
    for L in LAEUFE + [MUTLAUF]:
        Z = KZ.get(L["name"], {})
        T.append("  %-11s %-6s %3d Unterrahmen%s  UE %s  BS %s  ULCTRL/RA %s  NG_REF UE/BS %s/%s  [%.0f s]" % (
            L["name"], L["scen"], L["max_sf"], " cps=390" if L.get("cps") == 390 else "", Z.get("ue_ng", "-"), Z.get("bs_ng", "-"),
            Z.get("ulctrl_ra", "-"), Z.get("ue_ngref", "-"), Z.get("bs_ngref", "-"), float(Z.get("sek", 0) or 0)))
    T += ["", "Pakete 0xA6 je Stufe (gelesen, davon Prüfsumme falsch):"]
    for n in ("stufen", "rausch_p", "rausch_m", "last14", "last14_390"):
        Z = KZ.get(n, {})
        T.append("  %-11s UE %s" % (n, " ".join("%s:%d/%d" % (k, v[0], v[1]) for k, v in Z.get("ue_je_stufe", {}).items())))
        T.append("  %-11s BS %s" % ("", " ".join("%s:%d/%d" % (k, v[0], v[1]) for k, v in Z.get("bs_je_stufe", {}).items())))
    for n in ("rausch_p", "rausch_m"):
        Z = KZ.get(n, {})
        T.append("  %-11s Zeitlage tau8 UE %s BS %s; Durchläufe Mittel/max UE %s BS %s; Ablage Hz UE %s BS %s; Sync-Gewinn/-Verlust %s"
                 % (n, Z.get("ue_tau"), Z.get("bs_tau"), Z.get("ue_its"), Z.get("bs_its"), Z.get("ue_hz"), Z.get("bs_hz"), Z.get("sync")))
    T += ["", "Zeiten in Takten bei 100 MHz, kleinster … größter Wert (Lauf stufen, 128 Takte je Abtastwert, ohne Rauschen: 2 Durchläufe):",
          "  Stufe  Schlitze  Schlitzende → Softwerte im Puffer   Schlitzende → Paket in der RXQ   Dekodierauftrag → Paket in der RXQ"]
    for st, e in KZ.get("stufen", {}).get("zeiten", {}).items():
        T.append("  %5s  %8d  %12s … %-12s        %12d … %-12d    %12d … %-12d" % (
            st, e["n"], e["ec"][0] if e["ec"] else "-", e["ec"][1] if e["ec"] else "-", e["ep"][0], e["ep"][1], e["dp"][0], e["dp"][1]))
    T += ["", "Ungünstigster Fall (Läufe last14, last14_390: Stufe 14 und Stufe 13 mit 20 Durchläufen; Lauf rausch_*: mit Rauschen):"]
    for n in ("last14", "last14_390", "rausch_p", "rausch_m"):
        Z = KZ.get(n, {})
        for st, e in Z.get("zeiten", {}).items():
            if int(st) >= 12 or n.startswith("last"):
                T.append("  %-11s Stufe %2s: %3d Schlitze, Schlitzende → Paket %d … %d, Dekodierauftrag → Paket %d … %d" % (
                    n, st, e["n"], e["ep"][0], e["ep"][1], e["dp"][0], e["dp"][1]))
        if Z.get("reserve"):
            r0 = Z["reserve"]["min"]
            T.append("  %-11s Reserve bis zur Übernahme der nächsten Softwerte: mindestens %d Takte (Stufe %d, %d Durchläufe; "
                     "Abstand zweier Übernahmen %d, Belegung Dekodierauftrag → Paket %d), %d Paare" % (
                         n, r0[0], r0[1], r0[2], r0[3], r0[4], Z["reserve"]["n"]))
        if Z.get("folgen"):
            T.append("  %-11s längste Folgen im kleinsten Abstand: %s" % (n, Z["folgen"]))
    T += ["", "Arbiter der RXQ: längste Wartezeit eines Paketworts in Takten (alt wartet auf NG / NG wartet auf alt):"]
    T.append("  " + "; ".join("%s UE %s BS %s" % (n, KZ.get(n, {}).get("ue_wait"), KZ.get(n, {}).get("bs_wait")) for n in KZ))
    T += [""] + ms.system_text(KZ, [L["name"] for L in SYSLAEUFE])
    T += [""] + ms.tabelle(KZ, [L["name"] for L in STRECKE] + ["sys_strecke"])
    T += [""] + mn.text(KZ)
    T += ["", "Prüfpunkte:"]
    for k, name, ok, wert in pruef:
        T.append("  %-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", name, wert))
    T += ["", res]
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(T) + "\n")


def bereich(s):
    a, b = (s.split("-") + [s])[:2]
    return [m for m in MUTANTEN if int(a) <= int(m[0][1:]) <= int(b)]


def main():
    for d in (B, LAUF, LOG, MUT, ERG):
        os.makedirs(d, exist_ok=True)
    a = sys.argv[1:]

    def zeige(P):
        for k, t, ok, w in P:
            print("%-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", t, w), flush=True)
        return sum(1 for p in P if not p[2])
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--lint":
        return 1 if zeige(schritt_lint()) else 0
    if a[0] == "--bau":
        return 1 if zeige(schritt_bau()) else 0
    if a[0] in ("--lauf", "--werte", "--sim"):
        return 1 if zeige(schritt_lauf(a[1].split(","), a[0] == "--werte", a[0] == "--sim")) else 0
    if a[0] == "--mutanten-bau":
        n = 0
        for mu in bereich(a[1]):
            r = mutant_bau(mu)
            print("%s %s: %s" % (r[0], "gebaut" if r[2] else "FEHLER", r[3]), flush=True)
            n += 0 if r[2] else 1
        return 1 if n else 0
    if a[0] == "--mutanten-lauf":
        with multiprocessing.Pool(JOBS) as pool:
            erg = pool.map(mutant_lauf, bereich(a[1]), chunksize=1)
        for e in erg:
            print("%-4s %-9s %s | %s" % (e[0], "erkannt" if e[2] else "ÜBERSEHEN", e[1], e[3]), flush=True)
        return 0 if all(e[2] for e in erg) else 1
    if a[0] == "--abschluss":
        return 1 if schritt_abschluss() else 0
    if a[0] == "--saett":
        s = mn.saettigung(ERG, jobs=JOBS)
        print("\n".join(mn.saett_text(s)))
        print("Selbsttest Ratenwandler-Modell:", s["selbsttest"])
        return 0 if s["selbsttest"][0] else 1
    if a[0] == "--alles":
        schritt_lint()
        schritt_bau()
        for teil in ("stufen,last14,last14_390,muster7", "rausch_p,rausch_m,leer,echt", "stoer,neustart,mut,takorr",
                     "sys_a,sys_b,sys_c,sys_d", "sys_dauer,sys_strecke,zeit_p2", "st30_0,st30_2,st30_5,st30_7",
                     "st30_10,st30_12,st30_14,st90_0", "st90_2,st90_5,st90_7,st90_10", "st90_12,st90_14,zeit_m1,zeit_m2",
                     "neu_ue,neu_ue_alt,neu_bs,neu_bs_alt", "rf_a,rf_b,rf_c,rf_d"):
            schritt_lauf(teil.split(","))
        mn.saettigung(ERG, jobs=JOBS)
        for mu in MUTANTEN:
            mutant_bau(mu)
        with multiprocessing.Pool(JOBS) as pool:
            pool.map(mutant_lauf, MUTANTEN, chunksize=1)
        return 1 if schritt_abschluss() else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
