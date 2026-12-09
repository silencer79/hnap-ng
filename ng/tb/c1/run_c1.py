#!/usr/bin/env python3
"""run_c1.py – Prüfstand C1 (ng/fpga/einbau_plan_c.md §5.1, Arbeitspakete C1.10 Quellen / C1.11 Läufe): zwei Kerne ng_core
(Stand C1, tb_c1.v = tb_m2.v) mit hnap_ng im Musterbetrieb als Koroutinen (c1_main.cpp = Rahmen von ng/tb/m2, c1_glue.c,
fpga_ng/sw/phy_ng_bs.c, phy_ng_ue.c, pl_common.c), NG_CFG.sw_en = 1, Tafel symtab_ng2, Streckenkanal.

Aufruf (jeder Schritt unter 600 s; schwere Schritte nur in der Slice, siehe Makefile):
  run_c1.py --bau                  Kompilat build/obj (bau.sh, Verilator -j 4)
  run_c1.py --sw                   fpga_ng/sw: hnap_pl unverändert, hnap_ng nativ (NG_MAC=0 und 1) und für ARM (arm-static-ng)
  run_c1.py --lauf A,B,…           Läufe simulieren (höchstens 4 nebeneinander) und auswerten -> build/erg/<name>.json
  run_c1.py --sim A,B,… | --werte A,B,…   nur simulieren bzw. nur auswerten
  run_c1.py --abschluss            ergebnis.txt aus build/erg/*.json, Baureste löschen; letzte Zeile
                                   NG_TB_RESULT c1 PASS|FAIL checks=<n> failed=<m>
Läufe (Kanal: Verzögerung 3 Abtastwerte je Richtung, 128 Takte je Abtastwert, wenn nicht anders genannt; Ablaufplan je Lauf in
build/lauf/<name>.plan; die BS schaltet ihre Einstellung beim SF_TICK des Vorgänger-Unterrahmens um, Aktion "B muster"):
  muster_dl     DL-Wort mit allen DL-Schlitzen, Stufe 0 und 14, je Kandidat SE0, SE1, SE2, SE0+1, alle (AL1 ×3, AL2, AL3)
  muster_ul     UL-Wort mit allen vier UL-Schlitzen (Klasse KU), Stufe 0 und 14, Kandidaten SE0, SE1, SE0+1, dazu SE2 und
                alle (dann ohne U2, damit das UE SE2 hört)
  muster_beide  DL- und UL-Wort: AL1 (SE0 + SE1), AL2 und AL3 (abwechselnd DL/UL, AL3 ohne U2), Stufe 0 und 14
  muster_390    wie muster_beide (AL1, AL2, AL3 in Stufe 14, AL3 in Stufe 0; mit AL1/AL2 Klasse KU, mit AL3 Klasse K0 und fünf
                Kandidaten), 390/391 Takte je Abtastwert (Fristen im Betriebsraster, so läuft das Gerät)
  rausch        beide Richtungen mit Rauschen: AL2 bei Schwelle + 0,5 dB, dann AL3 bei Schwelle + 0,5 dB (T2 fest (ii),
                einbau_plan_c.md:134), Stufe 0
  st30, st90    Streckenkanal (Schwund 30/90 Hz, 26 dB, Pegel −19,6 dB, Ablage ±22 Hz, ng/tb/m2/m2_system.SCHWUND), Muster
                beide, Kandidat je Unterrahmen nach Tafel (--al 0 an beiden Seiten), Stufe 5
  sprung        ohne Rauschen: Ablage +100 Hz (DL) / −100 Hz (UL), dann −100/+100 Hz, dann ein LO-Schritt des UE um −100 Hz
                (Kanal wieder 0, Kontext über NG_KTX zurückgenommen wie hnap_ng nach der Nachstimmung)
  ablage300     ohne Rauschen, Vorgriff auf das Gerät: Ablage +300 Hz (DL) / −300 Hz (UL) vom Start an (auch bei der
                Synchronisation), Muster beide mit Kandidat nach Tafel (AL1, AL2), Stufe 2; der Empfangskontext NG_KTX schwingt
                ein, bei K = 30 stimmt das UE seinen LO um +290 Hz nach (Kanal danach ±10 Hz, Kontext über NG_KTX zurückgenommen)
Prüfpunkte: K1 Bau (Kompilat, Software nativ/ARM), K2 Lauf und Software, K3 Muster Ende zu Ende (Worte, Ringe, Treffer, DL- und
UL-Muster, Zähler der PL, Zerlegung der Pakete, Klasse KU/K0 je Steuerbereich, ERR_STATUS, Empfangskontext im Lauf ablage300),
K4 Pakete = Modell rahmen_fest_rx (Stand C1; Typ 10 und Datenpakete je Erzeuger verglichen, der Pegel ue_u2_akt kommt aus dem
Abgriff des Kerns), K6 Fristen (Plan §1.3 Nr. 1, 2, 3, 6; Nr. 1 und 2 im Kern gemessen über die Abgriffe d_c1_* von tb_c1.v).
Entscheidungen der Systemprobe C1.11 (bei den Stellen im Text begründet): (1) Vergleich je Erzeuger statt in gemischter Folge;
(2) ein Lauf ohne UL-Zuteilung hat an der BS 0 Pakete 0xA7 – richtig, wenn das Modell 0 erwartet; (3) das UE zählt ein Wort in
SE2, das es in Klasse KU nach einer Weiterschaltung der BS nicht hören konnte, als verfehlt – zulässig; (4) Grenze für das
Alter des SE0-Fensters 183 Abtastwerte (Abbruch STAU_F1 = 184, ng/tb/rx_slot); (5) der Lauf muster_390 hat zusätzlich AL3 in
den Stufen 14 und 0 (Klasse K0 mit fünf Kandidaten im Betriebsraster).

MAC-Läufe (Arbeitspaket C1.15 bereitet sie vor, C1.16 fährt sie; Kompilat Vtb_mac aus bau_mac.sh, scen=mac, beide Seiten mit
der neuen MAC ng/mac/src über phy_ng_bs.c/phy_ng_ue.c mit HNAP_NG_MAC = 1, TAP-Ersatz mit Rahmenbuch c1_tap.c; Fristen der MAC
für den Prüfstand verkürzt, Aktion maccfg, c1_glue.c):
  run_c1.py --bau-mac              Vtb_mac (braucht das Kompilat von --bau)
  run_c1.py --sw-mac               hnap_ng mit MAC für ARM (arm-static-ng NG_MAC=1)
  run_c1.py --abschluss-mac        ergebnis.txt über alle Läufe (Muster und MAC), sonst wie --abschluss
  anmeldung     Anmeldung über den alten RA-Burst, wenig Verkehr in beide Richtungen; Zeitvorhalt = rach_timing, Zeitlage
  stufen        alle 15 Stufen je Richtung (feste Stufe über ngm_bs_stufe_fest, je 4 Unterrahmen, DL aufwärts, UL abwärts)
  wechsel       in jedem Unterrahmen eine andere Stufe je Richtung (Aktion wechsel): kein Fehlpaket am Wechsel
  voll_ul       UL-Volllast (4 Rahmen je Unterrahmen angeboten), DL wenig; dabei U2 (Klasse KU)
  voll_dl       DL-Volllast, UL wenig
  beide         Volllast in beiden Richtungen
  mac_st30/90   Streckenkanal wie st30/st90 (Schwund 30/90 Hz, 26 dB) mit MAC und mittlerem Verkehr – mit Verlusten
  neustart      Neustart der UE-Software: neue Anmeldung, die BS räumt den alten Nutzer (Frist 30 Unterrahmen)
  neustart_bs   Neustart der BS-Software: das UE merkt den Verlust (Frist 24 Unterrahmen) und meldet sich neu an
  verlust       C1.16: Verlustpakete im ganzen Kern – Stau vor der RXQ am UE und an der BS (Ursache Rückstau), belegter
                Schlitzablauf an der BS (Ursachen verfallener Auftrag und Fensterfehler); Pakete mit len 0 und W5.verloren,
                Zähler CNT_VERLOREN_*, Zählung der Software, Betrieb danach; das Modell bekommt die Verlustliste
  mac_390       C1.16: Anmeldung und Verkehr mit MAC im Raster 390/391 (Betriebsraster des Geräts)
Zeitachse C1.16: außer in anmeldung und mac_st30/90 ist die Anlaufsperre der BS 8 statt 16 Unterrahmen (Anmeldung bei K 19
statt 43), damit jeder Lauf unter 600 s bleibt; Kopf von LAEUFE_MAC.
Prüfpunkte der MAC-Läufe: K2 wie oben, K4 wie oben (ohne die Neustart-Läufe: Empfangsströme mit Lücke), K6 Laufzeitmessung
der Software (Interrupt bis COMMIT; auch im Musterbetrieb), K7 MAC (Anmeldung, Pakete, Stufen, Durchsatz, Neustart, Zähler
der PL samt CNT_VERLOREN_* = 0 und CNT_TX_SAT = 0, Verlustpakete im Lauf verlust), K8 Rahmenbuch
(jeder ganz gesendete Rahmen genau einmal, unverändert und in Reihenfolge am Ziel; ohne Rauschen streng, mit Schwund
ohne "fehlt").
Sollwerte: Pakete Wort für Wort aus ng/sim/rahmen_fest_rx.py (Stand C1, Arbeitspaket C1.3; Schnittstelle im Kopf von
modell_c1 unten), Ringe aus ng/sim/steuer.py (steuerwort, kodiere "T2", anpassen 72), Muster und CRC16 aus fpga/model/hnap_fxp/crc.py.
"""
import datetime
import json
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
SW = os.path.join(FN, "sw")
# C2.4 (Rückweg (a), Messstand C1b): Verzeichnis der ng_*-Module über die Umgebungsvariable NG_RTL (Vorgabe unverändert
# ng/rtl). ENTSCHEIDUNG: mit einem anderen Verzeichnis liegen Kompilate, Läufe und Ergebnisse in build_<Name> statt
# build und die Ergebnisdatei heißt ergebnis_<Name>.txt (<Name> = letzter Pfadteil, z. B. c1b_rtl) - die Ergebnisse des
# lebenden Baums bleiben stehen und lassen sich daneben vergleichen. Der Bau (bau.sh bekommt das Verzeichnis als
# zweites Argument und nimmt die Tafeln aus dessen rom/) benutzt dieses Verzeichnis.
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
SF_SMP = 4352
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
for _p in (os.path.join(NG, "sim"), os.path.join(NG, "tb", "m2"), os.path.join(NG, "tb", "m1"), os.path.join(WURZEL, "fpga", "model")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 1-%-Schwellen der Steuerworte, T2 fest (ii), dB je Datenzelle (einbau_plan_c.md:134; AL3 interpoliert)
AL_SCHWELLE = {1: 3.29, 2: 0.42, 3: -0.98}
TBS_BYTE = (26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433)      # ng_regs.yaml, pl_tbs.c
KAND_AL = (1, 1, 1, 2, 3)
KAND_SE = (1, 2, 4, 3, 7)
ROT_K0 = (0, 3, 4, 1, 3, 4, 2, 4)                       # pl_common.c pl_c1_worte (al = 0)
ROT_KU = (0, 3, 1, 3, 0, 3, 1, 3)
EK = 0x1234
NUTZER = 2                                              # PL_C1_NUTZER
UE_LAST_SYM = 64 - 2 - (68 + 1 + 67) // 68 - 1          # phy_ng_ue.c ue_last_sym bei LATCH_LEAD 2, PTT.lead 68 -> 59
BS_LAST_SYM = 64 - 2 - 1                                # phy_ng_bs.c bs_last_sym -> 61
SF_TAKTE = {128: SF_SMP * 128, 390: int(SF_SMP * 390.625)}


# ---------------------------------------------------------------------------------------------------- Musterbetrieb (Python)
def schlitze(ul, sf):
    """Datenschlitze im (UL-)Unterrahmen sf (symtab_ng1: DL-SF0 ohne D3, UL-SF0 ohne U3; pl_ng_schlitz_da)"""
    return 0b0111 if sf % 8 == 0 else 0b1111


def worte_py(art, al, kand, K, dlm=15, ulm=15):
    """Nachbau von pl_c1_worte (pl_common.c): [(r, kand, maske)]"""
    sf = K % 8
    dl, ul = art in ("dl", "beide"), art in ("ul", "beide")
    dm, um = dlm & schlitze(0, sf), ulm & schlitze(1, sf)
    if kand >= 0:
        k1 = kand
    elif al == 0:
        k1 = (ROT_KU if ul else ROT_K0)[sf]
    else:
        k1 = {2: 3, 3: 4}.get(al, 0)
    o2, kd, ku, mdl, mul = False, k1, k1, dl, ul
    if dl and ul:
        if KAND_AL[k1] == 1:
            ku, o2 = (1 if k1 == 0 else 0), k1 == 2
        else:
            o2 = bool(KAND_SE[k1] & 4)
            mdl = (K & 1) == 0
            mul = not mdl
    elif ul:
        o2 = bool(KAND_SE[k1] & 4)
    if o2:
        um &= ~4
    w = []
    if mdl and dm:
        w.append((0, kd, dm))
    if mul and um:
        w.append((1, ku, um))
    return w


def crc16_nutz(n):
    """CRC16 0x1021, Register 0, 20 Nutzbit MSB zuerst (c1_naht.md §7.1; ngm_dci_crc16)"""
    reg = 0
    for t in range(19, -1, -1):
        fb = ((reg >> 15) ^ (n >> t)) & 1
        reg = ((reg << 1) & 0xFFFF) ^ (0x1021 if fb else 0)
    return reg


def block(n, kennung):
    return ((n & 0xFFFFF) << 16) | (crc16_nutz(n & 0xFFFFF) ^ kennung)


def nutz_zerlegen(n):
    return dict(r=(n >> 19) & 1, maske=(n >> 15) & 15, stufe=(n >> 11) & 15, harq=(n >> 8) & 7, ndi=(n >> 4) & 15,
                rv=(n >> 2) & 3, f=n & 3)


_RING = {}


def ring_py(n, kennung):
    """Ringbytes 0 … 8 aus ng/sim/steuer.py (steuerwort, kodiere T2, anpassen 72); geprüft an c1_naht.md §7.2"""
    key = (n, kennung)
    if key not in _RING:
        import steuer as sp
        nb = np.array([[(n >> (19 - i)) & 1 for i in range(20)]], dtype=np.int64)
        r = sp.anpassen(sp.kodiere(sp.steuerwort(nb, np.array([kennung])), "T2"), 72)[0]
        by = [0] * 9
        for j in range(72):
            if r[j]:
                by[j // 8] |= 1 << (j % 8)
        _RING[key] = by
    return _RING[key]


def muster_bytes(n, z):
    """pl_ng_muster: Byte 0–3 = z (MSB zuerst), Byte i = (z + i) & 0xFF, dann CRC16 der MAC (liquid), oberes Byte zuerst"""
    from hnap_fxp import crc
    d = [(z >> 24) & 255, (z >> 16) & 255, (z >> 8) & 255, z & 255] + [(z + i) & 255 for i in range(4, n - 2)]
    c = crc.crc16(d)
    return d + [(c >> 8) & 255, c & 255]


# ---------------------------------------------------------------------------------------------------- Ablaufpläne
def abschnitte(art, liste, k0=12, n=3):
    """Abschnitte [(stufe, kand)] zu je n Unterrahmen ab K = k0; Umschalten bei (K − 1, 40), wirksam ab K"""
    p, K, verlauf = [], k0, []
    for st, kand in liste:
        p.append("%d 40 B muster %s %d -1 %d" % (K - 1, art, st, kand))
        verlauf.append((K, st, -1, kand))
        K += n
    return p, K, verlauf


def lauf_muster(name, art, liste, n, **kw):
    p, K, v = abschnitte(art, liste, 12, n)
    L = dict(name=name, muster=art, stufe=liste[0][0], al=1, kand=liste[0][1], ue_al=-1, plan=p, verlauf=v, max_sf=K + 3,
             fall="m", streng=True)
    L.update(kw)
    return L


def plan_rausch():
    e2, e3 = AL_SCHWELLE[2] + 0.5, AL_SCHWELLE[3] + 0.5
    p = ["10 0 M kanal 0 %.2f 0 0" % e2, "10 34 M kanal 1 %.2f 0 0" % e2,
         "23 40 B muster beide 0 -1 4", "24 0 M kanal 0 %.2f 0 0" % e3, "24 34 M kanal 1 %.2f 0 0" % e3]
    return p, [(24, 0, -1, 4)]


def plan_strecke(hz, snr=26.0, pegel=-19.6, abl=22):
    import m2_system as ms
    a = "%g %g %g %g %g" % ms.SCHWUND
    return ["0 0 M kanal 0 300 %g %d" % (pegel, abl), "0 0 M kanal 1 300 %g %d" % (pegel, -abl),
            "14 0 M kanal 0 %g %g %d" % (snr, pegel, abl), "14 34 M kanal 1 %g %g %d" % (snr, pegel, -abl),
            "14 0 M schwund 0 %d %s" % (hz, a), "14 34 M schwund 1 %d %s" % (hz, a)]


def plan_sprung():
    # LO-Schritt des UE um −100 Hz bei K = 32: Empfang und Sendung des UE um +100 Hz verschoben (Kanal wieder 0), der Kontext
    # wird wie in hnap_ng um den Schritt zurückgenommen (pl_ngue_lo_schritt(−100): Δθ − (−100 Hz))
    return ["16 0 M kanal 0 300 0 100", "16 0 M kanal 1 300 0 -100",
            "24 0 M kanal 0 300 0 -100", "24 0 M kanal 1 300 0 100",
            "32 0 M kanal 0 300 0 0", "32 0 M kanal 1 300 0 0", "32 0 U ktx_schritt -100"]


def plan_ablage(abl, rest, k_s):
    # Vorgriff auf das Gerät (C1.11): der Oszillator des UE liegt um abl Hz daneben (DL +abl, UL −abl ab dem Start, auch für
    # die Synchronisation). Bei K = k_s stimmt das UE seinen LO um abl − rest nach (Kanal danach ±rest) und nimmt den Schritt
    # wie hnap_ng aus dem Empfangskontext (pl_ngue_lo_schritt über NG_KTX).
    return ["0 0 M kanal 0 300 0 %d" % abl, "0 0 M kanal 1 300 0 %d" % -abl,
            "%d 0 M kanal 0 300 0 %d" % (k_s, rest), "%d 0 M kanal 1 300 0 %d" % (k_s, -rest),
            "%d 0 U ktx_schritt %d" % (k_s, abl - rest)]


DL_LISTE = [(st, k) for st in (0, 14) for k in (0, 1, 2, 3, 4)]
UL_LISTE = [(st, k) for st in (0, 14) for k in (0, 1, 3, 2, 4)]
BE_LISTE = [(st, k) for st in (0, 14) for k in (0, 3, 4)]
_pr, _vr = plan_rausch()
LAEUFE = [
    lauf_muster("muster_dl", "dl", DL_LISTE, 3),
    lauf_muster("muster_ul", "ul", UL_LISTE, 3),
    lauf_muster("muster_beide", "beide", BE_LISTE, 4),
    lauf_muster("muster_390", "beide", [(14, 0), (14, 3), (14, 4), (0, 4)], 4, cps=390),
    dict(name="rausch", muster="beide", stufe=0, al=1, kand=3, ue_al=-1, plan=_pr, verlauf=_vr, max_sf=38, fall="r",
         streng=False, seed=3),
    dict(name="st30", muster="beide", stufe=5, al=0, kand=-1, ue_al=0, plan=plan_strecke(30), verlauf=[], max_sf=40, fall="k",
         streng=False, seed=130),
    dict(name="st90", muster="beide", stufe=5, al=0, kand=-1, ue_al=0, plan=plan_strecke(90), verlauf=[], max_sf=40, fall="k",
         streng=False, seed=190),
    dict(name="sprung", muster="beide", stufe=2, al=1, kand=0, ue_al=-1, plan=plan_sprung(), verlauf=[], max_sf=40, fall="s",
         streng=False, ereignisse=(16, 24, 32)),
    dict(name="ablage300", muster="beide", stufe=2, al=0, kand=-1, ue_al=0, plan=plan_ablage(300, 10, 30), verlauf=[],
         max_sf=44, fall="a", streng=False, ereignisse=(30,), ablage=300, rest=10, k_schritt=30),
]


# ---------------------------------------------------------------------------------------------------- MAC-Läufe (C1.15/C1.16)
# Zeitachse (Schätzung, nicht gemessen; K = Sendesymbole der BS / 64, läuft über einen Neustart weiter): erste
# Synchronisation des UE nach dem ersten Unterrahmen 0 mit Sync-Symbolen (K 8 … 16), Kontext n >= 1 nach dem ersten
# Steuerbereich, Sperre 8 Unterrahmen, RA-Burst beim nächsten Unterrahmen 1, Anlaufsperre der BS 16 Unterrahmen, Antwort
# im übernächsten Unterrahmen -> angemeldet etwa K 30 … 40. Deshalb Verkehr ab K 20 (die Erzeuger warten auf Anmeldung und
# Adresse) und erste Anmeldung spätestens K 56 als Prüfgrenze.
ANM_SPAETESTENS = 56
MAC_CFG = "0 0 B maccfg 16 40 60 8"                       # Anlauf, verloren (UE), inaktiv (BS), Sperre "bereit" (c1_glue.c)
# C1.16, gemessen (build/lauf/anmeldung.stdout, Zeilen UEMAC): mit Anlaufsperre 16 fällt der erste RA-Burst (UE-Unterrahmen 9
# = K 17, RA-Paket der BS in K 16) noch in die Sperre, der zweite kommt nach dem Zurückweichen in UE-Unterrahmen 33,
# angemeldet ist das UE bei K 43. So bleibt es im Lauf anmeldung (Anlaufsperre und Zurückweichen sind dort Prüfinhalt).
# Alle anderen Läufe nehmen die Anlaufsperre 8: der erste Burst wird angenommen, die Anmeldung steht rund 24 Unterrahmen
# früher, die Abschnitte danach sind gleich lang wie vorher. Grund: gemessen 4,0 … 4,9 s Laufzeit je Unterrahmen
# (build/erg/_sim_*.json: wechsel 96 in 417 s, stufen 120 in 523 s, neustart_bs 124 in 583 s) – Läufe über rund 110
# Unterrahmen stoßen an die 600 s je Befehl. Prüfgrenze der ersten Anmeldung dort: K 32.
MAC_CFG_K = "0 0 B maccfg 8 40 60 8"
ANM_K = 32


def verkehr(k, dl, ul):
    """dl/ul = (N, L1, L2, P) oder None (aus)"""
    p = []
    for wer, v in (("B", dl), ("U", ul)):
        p.append("%d 0 %s verkehr %s" % (k, wer, ("%d %d %d %d" % v) if v else "0 0 0"))
    return p


def plan_stufen():
    # erst nach der Anmeldung (mit MAC_CFG_K gemessen bei K 19, Kopf) und dem ersten DL-Verkehr: ab K 28, je 4 Unterrahmen
    p = [MAC_CFG_K] + verkehr(20, (1, 40, 100, 1), (1, 40, 100, 1))
    for s in range(15):                                  # DL aufwärts, UL abwärts
        p.append("%d 0 B stufe %d %d" % (28 + 4 * s, s, 14 - s))
    p += ["88 0 B stufe -1 -1"] + verkehr(88, None, None)
    return p


def plan_neustart(wer, cfg):
    # C1.16: Zeitachse um 18 Unterrahmen vorgezogen (Anlaufsperre 8, Kopf): Verkehr K 20 … 36, Neustart bei K 42 (6
    # Unterrahmen ohne neuen Verkehr davor; die Schlangen sind bei diesem Verkehr nach 2 Unterrahmen leer), Verkehr wieder
    # K 48 … 96, Laufende 108. Gemessen mit dem alten Plan (Neustart bei K 54): das UE ist nach seinem Neustart 13
    # Unterrahmen später wieder angemeldet, nach dem Neustart der BS 35 Unterrahmen später (Frist "verloren" 24).
    return [cfg] + verkehr(20, (1, 60, 300, 2), (1, 60, 300, 2)) + verkehr(36, None, None) + \
        ["42 0 %s neustart 2000" % wer] + verkehr(48, (1, 60, 300, 2), (1, 60, 300, 2)) + verkehr(96, None, None)


def plan_verlust():
    # C1.16, Verlustpakete auf Systemebene (offen aus C1.11). Zwei Eingriffe des Prüfstands (c1_glue.c, tb_c1.v):
    #   M stau I  hält den Paketstrom 0xA7 vor der RXQ an (Zuteilung g_ng des RXQ-Arbiters auf 0) – der Fall "die Software
    #             holt die RXQ nicht ab". Erkundung C1.16: Rückstau (Ursache 2) entsteht erst beim vierten Schlitz in Folge
    #             (ein Paket steht im Paketbau, zwei Bänke des Softwertpuffers sind voll, der dritte Schlitz steht im
    #             Demapper); mit Volllast in beiden Richtungen teilt die MAC je Richtung nur zwei Schlitze zu – kein
    #             Verlust. Hält der Stau länger als bis zum nächsten Rückstau derselben Seite, überschreibt der zweite
    #             Verlust den vorgemerkten ersten (Kopf ng_rx_ctl.v: nur der Zähler zählt beide) – deshalb kurze Fenster.
    #   M slot I  der Schlitzablauf ng_rx_slot nimmt keinen Auftrag an (job_ready = 0): der angeordnete Auftrag verfällt am
    #             nächsten Schlitzbeginn (Ursache 3), der nächste wird mehr als 190 Abtastwerte nach seinem Referenzfenster
    #             angenommen und verliert es (Ursache 1). Ohne Eingriff sind diese beiden im Kern nicht zu erreichen.
    # Zwei Phasen: DL-Last (D0 … D3 am UE) mit Stau am UE, dann UL-Last (U0 … U3 an der BS, Klasse KU) mit belegtem
    # Schlitzablauf und Stau an der BS. Angeboten wird knapp die Kapazität (2 Rahmen von 850 … 900 Byte je Unterrahmen
    # gegen 4 Blöcke zu 431 Byte), damit die Schlange beim Richtungswechsel leer ist. Zeiten in Sendesymbolen der BS:
    # UL-Symbol u des UL-Unterrahmens K liegt an der BS bei DL (K, u + 34), also U0 = (K, 34 … 47), U1 = (K, 49 … 62),
    # U2 = (K + 1, 4 … 17), U3 = (K + 1, 19 … 32).
    p = [MAC_CFG_K] + verkehr(20, (2, 850, 900, 1), (1, 60, 60, 8)) + verkehr(VERLUST_WENDE, (1, 60, 60, 8), (2, 850, 900, 1))
    for akt, inst, (k0, s0), (k1, s1) in VERLUST_EINGRIFFE:
        p += ["%d %d M %s %d 1" % (k0, s0, akt, inst), "%d %d M %s %d 0" % (k1, s1, akt, inst)]
    # dritte Phase nach den Eingriffen: mittlerer Verkehr in beiden Richtungen (Prüfpunkt "der Betrieb läuft weiter")
    return p + verkehr(VERLUST_DANACH, (1, 300, 600, 1), (1, 300, 600, 1)) + verkehr(VERLUST_ENDE - 8, None, None)


# (Aktion, Instanz, Beginn (K, Symbol), Ende (K, Symbol)); Instanz 1 = UE, 0 = BS. Gemessen in den Erkundungsläufen von
# C1.16 (Zeilen NGERR der Mitschrift build/lauf/verlust.log):
#   stau UE (30, 0) … (30, 60):   Typ 10 steht im Paketbau, D0 und D1 füllen die Bänke, D2 steht im Demapper, D3 -> Stau
#                                 (ein Verlust; mit dem Fenster (36, 30) … (38, 0) waren es zwei, aber nur ein Paket)
#   slot BS (50, 46) … (51, 9):   U1 von UL 50 (ab (50, 49)) verfällt bei (51, 4) -> Auftrag; U2 wird 5 Symbole nach seinem
#                                 Beginn angenommen (274 Abtastwerte nach dem Referenzfenster, Grenze 190) -> Fenster.
#                                 Nicht in einem Unterrahmen 0 (dort gibt es U1 und U3 nicht).
#   stau BS (54, 30) … (55, 30):  erster Rückstau an der BS bei (55, 23) – U3 von UL 54 –, der zweite käme bei (55, 38)
VERLUST_EINGRIFFE = [("stau", 1, (30, 0), (30, 60)), ("slot", 0, (50, 46), (51, 9)), ("stau", 0, (54, 30), (55, 30))]
VERLUST_WENDE = 40
VERLUST_DANACH = 60
VERLUST_ENDE = 78


def lauf_mac(name, plan, max_sf, pruef, streng=True, **kw):
    L = dict(name=name, scen="mac", vtb="Vtb_mac", muster="dl", stufe=2, plan=plan, verlauf=[], max_sf=max_sf, pruef=pruef,
             streng=streng)
    L.update(kw)
    return L


LAEUFE_MAC = [
    lauf_mac("anmeldung", [MAC_CFG] + verkehr(20, (1, 60, 200, 4), (1, 60, 200, 4)) + verkehr(52, None, None), 64,
             ["ta", "tau"]),
    lauf_mac("stufen", plan_stufen(), 100, ["alle_stufen"], anm_bis=ANM_K),
    lauf_mac("wechsel", [MAC_CFG_K] + verkehr(20, (1, 40, 300, 1), (1, 40, 300, 1)) + ["28 0 B wechsel 1", "68 0 B wechsel 0"] +
             verkehr(68, None, None), 80, ["wechsel"], mess=(28, 68), anm_bis=ANM_K),
    # Durchsatzgrenzen: Schätzung nach ng/tb/mac_sim (einzel_dl/einzel_ul >= 2,0/2,5 gute Schlitze je Unterrahmen, beide
    # Richtungen 1,5/1,2), hier etwas niedriger angesetzt (kurzes Messfenster, Anlauf der Kanalgüte). Gemessen in C1.16
    # (ergebnis.txt): voll_ul UL 3,5, voll_dl DL 3,4, beide DL 2,0 / UL 1,9 – die Grenzen bleiben als untere Schranken.
    lauf_mac("voll_ul", [MAC_CFG_K] + verkehr(20, (1, 60, 60, 8), (4, 1000, 1500, 1)) + verkehr(56, None, None), 68,
             ["durchsatz", "ku"], mess=(28, 56), dl_min=0.0, ul_min=2.0, anm_bis=ANM_K),
    lauf_mac("voll_dl", [MAC_CFG_K] + verkehr(20, (4, 1000, 1500, 1), (1, 60, 60, 8)) + verkehr(56, None, None), 68,
             ["durchsatz"], mess=(28, 56), dl_min=2.0, ul_min=0.0, anm_bis=ANM_K),
    lauf_mac("beide", [MAC_CFG_K] + verkehr(20, (4, 1000, 1500, 1), (4, 1000, 1500, 1)) + verkehr(56, None, None), 68,
             ["durchsatz"], mess=(28, 56), dl_min=1.0, ul_min=1.0, anm_bis=ANM_K),
    lauf_mac("mac_st30", [MAC_CFG] + plan_strecke(30) + verkehr(20, (1, 100, 600, 2), (1, 100, 600, 2)) +
             verkehr(86, None, None), 100, [], streng=False, seed=130),
    lauf_mac("mac_st90", [MAC_CFG] + plan_strecke(90) + verkehr(20, (1, 100, 600, 2), (1, 100, 600, 2)) +
             verkehr(86, None, None), 100, [], streng=False, seed=190),
    lauf_mac("neustart", plan_neustart("U", "0 0 B maccfg 8 40 30 8"), 108, ["neu_ue"], anm_bis=ANM_K),
    lauf_mac("neustart_bs", plan_neustart("B", "0 0 B maccfg 8 24 60 8"), 108, ["neu_bs"], anm_bis=ANM_K),
    lauf_mac("verlust", plan_verlust(), VERLUST_ENDE, ["verlust"], streng=False, anm_bis=ANM_K),
    # C1.16: die MAC im Betriebsraster des Geräts (390/391 Takte je Abtastwert wie muster_390): Anmeldung, COMMIT beider
    # Seiten und Verkehr in beiden Richtungen. Kurz, weil das Raster rund dreimal so viel Laufzeit je Unterrahmen kostet
    # (muster_390: 31 Unterrahmen in 387 s, build/erg/_sim_muster_390.json).
    # Gemessen: 38 Unterrahmen in 559 s (14,7 s je Unterrahmen) – deshalb 34 Unterrahmen, Verkehr K 20 … 28.
    lauf_mac("mac_390", [MAC_CFG_K] + verkehr(20, (1, 200, 600, 1), (1, 200, 600, 1)) + verkehr(28, None, None), 34,
             ["ta", "tau"], cps=390, anm_bis=ANM_K),
]
ALLE = LAEUFE + LAEUFE_MAC


def lauf_cmd(cmd, log, cwd=None, timeout=3600, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    except OSError as e:
        rc, aus = 127, str(e).encode()
    if log:
        with open(log, "wb") as f:
            f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


# ---------------------------------------------------------------------------------------------------- Simulation
def sim_einer(arg):
    L, vtb, lauf_dir = arg
    os.makedirs(lauf_dir, exist_ok=True)
    pre = os.path.join(lauf_dir, L["name"])
    prog = os.path.join(os.path.dirname(vtb), L["vtb"]) if L.get("vtb") else vtb      # MAC-Läufe: Vtb_mac (bau_mac.sh)
    a = [prog, "romdir=" + os.path.join(os.path.dirname(vtb), "rom"), "out=" + pre, "scen=" + L.get("scen", "muster")]
    with open(pre + ".plan", "w") as f:
        f.write("# K SYM WER AKTION ARGUMENTE (c1_glue.c)\n" + "\n".join(L["plan"]) + "\n")
    a.append("plan=" + pre + ".plan")
    for k in ("muster", "stufe", "al", "kand", "ue_al", "ue_kand", "ek", "ta", "max_sf", "cps", "seed", "snr", "cfo_hz", "delay"):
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


def pakete(M, inst):
    """PKT-Zeilen der Instanz -> Liste dict(takt, c, type, userid, crc_ok, len, frame, sf, slot, w[6], b[bytes], text)"""
    aus = []
    for z in M.get("PKT", []):
        if z[1] != str(inst):
            continue
        w = [int(x, 16) for x in z[10:16]]
        b = bytes.fromhex(z[16]) if z[16] != "-" else b""
        aus.append(dict(takt=z[0], c=int(z[2]), type=int(z[3]), userid=int(z[4]), crc_ok=int(z[5]), len=int(z[6]),
                        frame=int(z[7]), sf=int(z[8]), slot=int(z[9]), w=w, b=b, text=" ".join(z[10:16]) + " " + z[16]))
    return aus


def treffer_aus(p):
    """Paket Typ 10: Treffer (block, kand, art) aus den Nutzbytes (c1_naht.md §7.6)"""
    t = []
    for i in range(len(p["b"]) // 8):
        x = p["b"][8 * i:8 * i + 8]
        blk = x[0] | (x[1] << 8) | (x[2] << 16) | (x[3] << 24) | ((x[4] & 15) << 32)
        t.append(dict(block=blk, kand=x[5] & 7, art=x[6] & 3))
    return t


def w5(p):
    v = p["w"][5]
    return dict(kennung=v >> 16, prozess=(v >> 13) & 7, neu=(v >> 12) & 1, sendungen=(v >> 10) & 3, platz=(v >> 7) & 7,
                verloren=(v >> 4) & 7, maske=v & 7)


def strom_abschnitte(pfad):
    d = np.fromfile(pfad, dtype=[("t", "<u4"), ("i", "<i2"), ("q", "<i2")])
    if len(d) == 0:
        return []
    t = d["t"].astype(np.int64)
    br = [0] + [int(x) + 1 for x in np.nonzero(np.diff(t) != 1)[0]] + [len(d)]
    return [(d["i"][a:b].astype(np.int64), d["q"][a:b].astype(np.int64)) for a, b in zip(br[:-1], br[1:])]


def gleiche_folge(ist, soll):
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


# ---------------------------------------------------------------------------------------------------- Laufzeitmessung (C1.16)
ZEIT_RE = {0: re.compile(r"Plan µs mittel/max (\d+|-)/(\d+|-) \((\d+) COMMIT(?:, spätestens in Symbol (\d+))?\)"),
           1: re.compile(r"Antwort µs mittel/max (\d+|-)/(\d+|-) \((\d+) COMMIT(?:, spätestens in Symbol (\d+))?\)")}


def laufzeit(M, art="C1ZEILE"):
    """Laufzeitmessung der Andockschicht aus der Zeile über den Lauf (phy_ng_bs.c/phy_ng_ue.c, Kopf "Laufzeitmessung"):
    {inst: (mittel µs, max µs, Zahl der COMMIT, spätestes Symbol)}; µs = simulierte Zeit (pl_io_sim.cpp)"""
    aus = {}
    for z in M.get(art, []):
        inst = int(z[1])
        m = ZEIT_RE[inst].search(" ".join(z[2:]))
        if m:
            g = m.groups()
            aus[inst] = (int(g[0]) if g[0] != "-" else None, int(g[1]) if g[1] != "-" else None, int(g[2]),
                         int(g[3]) if g[3] is not None else None)
    return aus


def pruefe_laufzeit(M, merke, Z, neu=False):
    """Prüfpunkt K6: die Software misst je COMMIT die Zeit vom Interrupt (BS: SF_TICK, UE: Steuerbereich) bis zum COMMIT und
    das Sendesymbol der letzten TB_TX-Lesung davor. Gegenprobe an der Mitschrift: Zahl = Schreibzugriffe auf COMMIT (0x0AC),
    spätestes Symbol = spätestes Sendesymbol dieser Zugriffe (die Lesung liegt 0 oder 1 Symbol davor). neu: nach einem
    Neustart der Software zählt die Zeile nur ab dem letzten Start."""
    lz = laufzeit(M)
    ok, text = True, []
    for inst, wer, name in ((0, "BS", "Plan"), (1, "UE", "Antwort")):
        com = [int(z[6]) for z in M.get("W", []) if z[1] == str(inst) and int(z[2], 16) == 0x0AC]
        e = lz.get(inst)
        if e is None:
            ok = False
            text.append("%s: Angabe \"%s µs mittel/max\" fehlt in der Zeile" % (wer, name))
            continue
        mi, mx, n, sym = e
        if n == 0:
            ok &= not com or neu
            text.append("%s: 0 COMMIT (Mitschrift %d)" % (wer, len(com)))
            continue
        ok &= (n == len(com) or (neu and 0 < n <= len(com))) and mi is not None and 0 < mi <= mx < 17000 and \
            sym is not None and (neu or 0 <= max(com) - sym <= 1)
        text.append("%s: %s µs mittel/max %s/%s über %d COMMIT (Mitschrift %d), spätestens in Symbol %s (Mitschrift %d)" % (
            wer, name, mi, mx, n, len(com), sym, max(com) if com else -1))
    Z["laufzeit"] = {("BS", "UE")[k]: v for k, v in lz.items()}
    merke("K6", "Laufzeitmessung der Software (Interrupt bis COMMIT, simulierte µs; am Gerät CLOCK_MONOTONIC): Zahl der "
          "COMMIT und spätestes Sendesymbol wie die Mitschrift", ok, "; ".join(text))


# ---------------------------------------------------------------------------------------------------- Modell (C1.3)
def zeile6(worte):
    """Text "W0 … W5 Bytes" eines Pakets 0xA7 aus seinen Worten (Nutzworte ab W6, Byte i in [8·(i mod 4) + 7 : …])"""
    ln = worte[0] & 0xFFF
    b = [(worte[6 + i // 4] >> (8 * (i % 4))) & 255 for i in range(ln)]
    return " ".join("%08x" % x for x in worte[:6]) + " " + ("".join("%02x" % x for x in b) if b else "-")


def register_c1(M, rx):
    """Registerstand beider Seiten aus den Schreibzugriffen W (t_abs der Instanz) und den Plänen BSPLAN der BS"""
    W = M.get("W", [])

    def verlauf(inst, adr):
        return rx.Verlauf(0, [(int(z[8]), int(z[3], 16)) for z in W if z[1] == str(inst) and int(z[2], 16) == adr])

    def liste(inst, adr):
        return [(int(z[8]), int(z[3], 16)) for z in W if z[1] == str(inst) and int(z[2], 16) == adr]
    # Pegel ue_u2_akt des UE-Kerns (Abgriff d_c1_u2, Zeile U2AKT inst pegel t_abs): Klasse KU/K0 des Steuerbereichs
    u2 = rx.Verlauf(0, [(int(z[3]), int(z[2])) for z in M.get("U2AKT", []) if z[1] == "1"])
    # Verlustliste für das Modell (C1.16; rahmen_fest_rx Kopf: verlust = {(Rahmen, sf, Schlitz | "sw"): Ursache 1 … 4}): die
    # Pakete beider Seiten mit W5.verloren ≠ 0. Das Modell bildet daraus das Verlustpaket nur, wenn es den Schlitz selbst
    # für angeordnet hält (Steuerwort bzw. RX_DESC), und rechnet den Kontext danach wie das PL (n = 0 nach Fenster/Stau).
    def verlust(inst):
        v = {}
        for p in pakete(M, inst):
            x = w5(p)["verloren"] if p["c"] else 0
            if x:
                v[(p["frame"], p["sf"], "sw" if p["type"] == 10 else p["slot"])] = x
        return v
    regs_ue = dict(sw_en=1, ng_cfg=verlauf(1, 0x150), ng_ue_id=verlauf(1, 0x1E4), ta=verlauf(1, 0x070),
                   ng_ktx=liste(1, 0x1E8), ng_ktx_st=liste(1, 0x1EC), u2_akt=u2, verlust=verlust(1))
    ro = [int(z[3], 16) for z in W if z[1] == "0" and int(z[2], 16) == 0x068]
    ro = ro[-1] if ro else 0
    ro = ro - 65536 if ro & 0x8000 else ro
    rxd, sw = {}, {}
    for z in M.get("BSPLAN", []):
        if int(z[2]):
            K = int(z[1])
            rxd[K] = [int(x, 16) for x in z[9:13]]
            sw[K] = [(int(z[3 + 2 * i]), int(z[4 + 2 * i], 16)) for i in range(3)]
    regs_bs = dict(sw_en=1, rx0=34 * SYM + ro, rx_desc=rxd, sw=sw, ng_cfg=verlauf(0, 0x150), verlust=verlust(0))
    return regs_ue, regs_bs


def modell_c1(L, M, pre, merke, Z):
    """Pakete beider Seiten Wort für Wort gegen rahmen_fest_rx (Stand C1, Arbeitspaket C1.3). Erwartete Schnittstelle
    (Festlegung dieses Prüfstands, mit C1.3 abzugleichen):
      rahmen_fest_rx.C1 = True
      ue_empfang(i, q, regs, cps) mit regs: sw_en = 1, ng_cfg/ng_ue_id/ta = Verlauf über t_abs, ng_ktx = [(t_abs, Δθ)] und
          ng_ktx_st = [(t_abs, Wort)] (Schreibzugriffe NG_KTX/NG_KTX_ST)
      bs_empfang(i, q, regs, cps) mit regs: sw_en = 1, rx0, rx_desc = {K: [vier 16-bit-Einträge]} und sw = {K: [(kand, nutz)
          ×3]} (mit COMMIT für den TX-Unterrahmen K gelatcht; fehlt K: kein Empfang), ng_cfg
      Ergebnis je Seite: "c" = Liste dict(worte=[W0 … W5, Nutzworte], zeit) der Pakete 0xA7 (Typ 0/1/4 samt verlorener
          Schlitze mit len 0, Typ 10) in der Reihenfolge, in der ng_rxq_pack sie liefert."""
    try:
        import rahmen_fest_rx as rx
    except Exception as e:                               # noqa: BLE001
        merke("K4", "Modell rahmen_fest_rx ladbar", False, "%s: %s" % (type(e).__name__, e))
        return
    if not getattr(rx, "C1", False):
        merke("K4", "Modell rahmen_fest_rx mit C1-Teil (Pakete 0xA7, Steuerworte; Arbeitspaket C1.3)", False,
              "rahmen_fest_rx.C1 fehlt - Vergleich Wort für Wort nicht möglich")
        return
    seg_u = strom_abschnitte(pre + ".ue_rx.bin")
    seg_b = strom_abschnitte(pre + ".bs_rx.bin")
    merke("K2", "Empfangsströme lückenlos (je ein Abschnitt)", len(seg_u) == 1 and len(seg_b) == 1,
          "Abschnitte UE %d, BS %d" % (len(seg_u), len(seg_b)))
    if len(seg_u) != 1 or len(seg_b) != 1:
        return
    cps = L.get("cps", 128)
    regs_ue, regs_bs = register_c1(M, rx)
    r_ue = rx.ue_empfang(seg_u[0][0], seg_u[0][1], regs_ue, cps)
    r_bs = rx.bs_empfang(seg_b[0][0], seg_b[0][1], regs_bs, cps)
    # Entscheidung C1.11 (Bericht C1.3 Nr. 6): Pakete Typ 10 (Erzeuger ng_sw_rx) und Datenpakete (Erzeuger ng_rx_ctl) werden
    # je Erzeuger verglichen - deren Folge ist im Modell exakt; die Mischung beider Ströme hängt an geschätzten Zeiten des
    # Modells (reihe_unsicher) und wird nur als Zahl berichtet. Die BS hat nur Datenpakete; in einem Lauf ohne UL-Zuteilung
    # (muster dl) sind dort 0 Pakete richtig, wenn auch das Modell 0 erwartet.
    for inst, r, n_strom, wer in ((1, r_ue, len(seg_u[0][0]), "UE"), (0, r_bs, len(seg_b[0][0]), "BS")):
        ist_p = [p for p in pakete(M, inst) if p["c"]]
        soll_p = r.get("c", [])
        gruppen = [("Typ 10", [p["text"] for p in ist_p if p["type"] == 10],
                    [p for p in soll_p if ((p["worte"][0] >> 20) & 15) == 10]),
                   ("Daten", [p["text"] for p in ist_p if p["type"] != 10],
                    [p for p in soll_p if ((p["worte"][0] >> 20) & 15) != 10])]
        if "verlust" in L.get("pruef", []):
            # Entscheidung C1.16 (Lauf verlust): Die Verlustpakete der Datenschlitze (len 0) werden als Menge verglichen,
            # nicht an ihrer Stelle in der Folge. ng_rx_ctl gibt ein vorgemerktes Verlustpaket vor dem Paket der nächsten
            # Bank ab (Kopf ng_rx_ctl.v, "abgegeben in D_IDLE vor der nächsten Bank"); nach einem Rückstau überholt es so
            # die Datenpakete, die noch in den Bänken stehen. Das Modell ordnet in Schlitzfolge; die Naht legt die Stelle
            # nicht fest (c1_naht.md §6.2 "Verloren"). Verlorene Steuerbereiche (Typ 10) bleiben in ihrer Folge.
            def verl(w):
                return (w[5] >> 4) & 7
            ist_d = [p for p in ist_p if p["type"] != 10]
            soll_d = [p for p in soll_p if ((p["worte"][0] >> 20) & 15) != 10]
            gruppen[1] = ("Daten ohne Verlustpakete", [p["text"] for p in ist_d if not verl(p["w"])],
                          [p for p in soll_d if not verl(p["worte"])])
            ist_v = sorted(p["text"] for p in ist_d if verl(p["w"]))
            soll_v = sorted([p for p in soll_d if verl(p["worte"])], key=lambda p: zeile6(p["worte"]))
            gruppen.append(("Verlustpakete (als Menge)", ist_v, soll_v))
        ok, text, n_gleich = True, "%d Pakete 0xA7 (%d Soll)" % (len(ist_p), len(soll_p)), 0
        for name, ist, sp in gruppen:
            soll = [zeile6(p["worte"]) for p in sp]
            paare, bruch, fehl = gleiche_folge(ist, soll)
            rand = [j for j in fehl if sp[j].get("zeit", 0) + 600 > n_strom]
            mitte = [j for j in fehl if j not in rand]
            n_gleich += len(paare)
            leer_ok = not ist and not soll and (name == "Typ 10" and wer == "BS" or name == "Daten" and (
                (wer == "BS" and L["muster"] == "dl") or (wer == "UE" and L["muster"] == "ul")))
            if name.startswith("Verlustpakete"):
                leer_ok = False                          # im Lauf verlust muss jede Seite mindestens ein Verlustpaket haben
            ok &= bruch is None and not mitte and (len(paare) > 0 or leer_ok)
            text += "; %s: %d ist, %d Wort für Wort gleich, %d Soll" % (name, len(ist), len(paare), len(soll))
            if bruch is not None:
                text += ", erste Abweichung Paket %d: ist %s" % (bruch, ist[bruch][:110])
                j0 = paare[-1][1] + 1 if paare else 0
                if j0 < len(soll):
                    text += " | soll %s" % soll[j0][:110]
            if mitte:
                text += ", %d Soll-Pakete fehlen mitten im Lauf (erstes: %s)" % (len(mitte), soll[mitte[0]][:110])
            if rand:
                text += ", %d am Laufende unterwegs" % len(rand)
        # gemischte Folge (nur Bericht)
        gem, _, _ = gleiche_folge([p["text"] for p in ist_p], [zeile6(p["worte"]) for p in soll_p])
        text += "; in der gemischten Folge des Modells (geschätzte Zeiten) %d von %d an ihrer Stelle" % (len(gem), len(ist_p))
        merke("K4", "%s: Pakete 0xA7 Wort für Wort = rahmen_fest_rx (je Erzeuger: Typ 10, Daten)" % wer, ok, text)
        Z["modell_%s" % wer.lower()] = (len(ist_p), n_gleich, len(soll_p))
    Z["modell_ktx"] = dict(n=r_ue.get("ktx", {}).get("n"), dth=r_ue.get("ktx", {}).get("dth"))


# ---------------------------------------------------------------------------------------------------- Auswertung
def einstellung(L, K):
    """Einstellung der BS (art, stufe, al, kand) für den Unterrahmen K (Anfang aus dem Lauf, dann die Abschnitte)"""
    e = (L["muster"], L["stufe"], L.get("al", 1), L.get("kand", -1))
    for k0, st, al, kand in L.get("verlauf", []):
        if K >= k0:
            e = (L["muster"], st, al, kand)
    return e


def werte_lauf(L):
    P, Z = [], dict(name=L["name"])

    def merke(k, text, ok, wert=""):
        P.append((k, "%s: %s" % (L["name"], text), bool(ok), str(wert)))
    try:
        if L.get("scen") == "mac":
            _werte_mac(L, merke, Z)
        else:
            _werte(L, merke, Z)
    except Exception as e:                               # noqa: BLE001  (ein Auswertefehler ist ein nicht bestandener Prüfpunkt)
        import traceback
        merke("K2", "Auswertung ohne Ausnahme", False, "%s: %s | %s" % (type(e).__name__, e,
                                                                       " / ".join(traceback.format_exc().splitlines()[-6:])))
    return L["name"], P, Z


def _werte(L, merke, Z):
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = lies_log(pre + ".log")
    S = {int(z[1]): kv(z[2:]) for z in M.get("SUM", [])}
    C = {int(z[1]): {k: int(v, 16) if k == "err_or" else int(v) for k, v in kv(z[2:]).items()} for z in M.get("C1STAT", [])}
    REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    cps = L.get("cps", 128)
    sf_takte = SF_TAKTE[390 if cps == 390 else 128]
    streng = L.get("streng", False)
    # ------------------------------------------------------------------ K2 Lauf und Software
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(kv(ende[1:]).get("cycles", "0"))
    sw = {int(z[1]): int(z[3]) for z in M.get("SWSTART", [])}
    offen = M.get("PLANOFFEN", []) + M.get("PLANERR", [])
    merke("K2", "Lauf beendet (stop = ende), hnap_ng beider Seiten gestartet (sw_en = 1), Ablaufplan vollständig ausgeführt",
          stop == "ende" and sw == {0: 0, 1: 0} and not offen and len(S) == 2 and len(C) == 2,
          "stop=%s, Takte=%d, SWSTART %s, offen %d" % (stop, Z["takte"], sw, len(offen)))
    if len(S) != 2 or len(C) != 2:
        return
    g = kv(M.get("GLUE", [[0]])[0][1:])
    ver = {k: REG.get((k, 0x004), 0) for k in (0, 1)}
    feat = {k: REG.get((k, 0x008), 0) for k in (0, 1)}
    merke("K2", "Bitstrom C1 (VERSION >= 0x0003_0000, FEATURES[7]) und Tafel symtab_ng2 = symtab_ng1 + c1_naht.md §1 Nr. 2, "
          "in beiden Kernen geladen", all((ver[k] >> 16) >= 3 and (feat[k] >> 7) & 1 for k in (0, 1)) and g.get("symtab_ng2") == "1"
          and g.get("ng2_abw") == "0" and all(z[2] == "diff=0" for z in M.get("SYMTAB", [])) and len(M.get("SYMTAB", [])) == 2,
          "VERSION %s FEATURES %s, symtab_ng2 %s Abweichungen %s, SYMTAB %s" % (
              ["%08x" % ver[k] for k in (0, 1)], ["%02x" % feat[k] for k in (0, 1)], g.get("symtab_ng2"), g.get("ng2_abw"),
              [z[2] for z in M.get("SYMTAB", [])]))
    ok = all(int(S[k]["rxq_ovf"]) == 0 and int(S[k]["slverr"]) == 0 and int(S[k]["tb_lost"]) == 0 and
             all(int(S[k]["err%d" % b]) == 0 for b in (2, 3, 5, 6)) for k in S)
    merke("K2", "kein FIFO-, Ring-, AXI-Fehler, RXQ nie übergelaufen, Zeitbasis nie verloren (beide Kerne)", ok,
          "rxq_ovf %s, slverr %s, tb_lost %s" % ([S[k]["rxq_ovf"] for k in (0, 1)], [S[k]["slverr"] for k in (0, 1)],
                                                 [S[k]["tb_lost"] for k in (0, 1)]))
    merke("K2", "Zeilen von hnap_ng beider Seiten vorhanden (C1ZEILE, C1ABSCHLUSS)",
          sorted({z[1] for z in M.get("C1ZEILE", [])}) == ["0", "1"] and len(M.get("C1ABSCHLUSS", [])) >= 8,
          "; ".join(" ".join(z[2:])[:160] for z in M.get("C1ZEILE", [])))
    Z["zeilen"] = [" ".join(z[2:]) for z in M.get("C1ZEILE", [])]
    # ------------------------------------------------------------------ Pakete, Pläne
    pu, pb = pakete(M, 1), pakete(M, 0)
    plaene = [z for z in M.get("BSPLAN", [])]
    plan_k = {int(z[1]): z for z in plaene if int(z[2])}
    # Software zerlegt 0xA7 richtig (pl_read_pkt): Felder der Mitschrift = Felder aus W0/W1, Bytezahl = len
    falsch = 0
    for p in pu + pb:
        if not p["c"]:
            continue
        w = p["w"]
        soll = ((w[0] >> 20) & 15, (w[0] >> 16) & 15, (w[1] >> 8) & 1, w[0] & 0xFFF, w[1] >> 16, (w[1] >> 13) & 7, (w[1] >> 11) & 3)
        if (p["type"], p["userid"], p["crc_ok"], p["len"], p["frame"], p["sf"], p["slot"]) != soll or len(p["b"]) != p["len"] or \
                (w[0] >> 24) != 0xA7:
            falsch += 1
    nc = sum(1 for p in pu + pb if p["c"])
    na = sum(1 for p in pu + pb if not p["c"] and (p["w"][0] >> 24) == 0xA6)
    merke("K3", "Software liest 0xA7 richtig (pl_read_pkt: Magic, Typ, Nutzer, Prüfsumme, Länge, Rahmen, Unterrahmen, Schlitz, "
          "Bytezahl) und es kommt kein 0xA6 (sw_en = 1)", falsch == 0 and nc > 0 and na == 0,
          "%d Pakete 0xA7, %d falsch zerlegt, %d Pakete 0xA6" % (nc, falsch, na))
    # BS: Pläne gegen den Musterbetrieb (pl_c1_worte nachgebaut), DL-Längen, RX_DESC
    plan_falsch, n_plan = [], 0
    for K, z in sorted(plan_k.items()):
        n_plan += 1
        art, st, al, kand = einstellung(L, K)
        soll = worte_py(art, al, kand, K)
        ist = [(int(z[3 + 2 * i]), int(z[4 + 2 * i], 16)) for i in range(3) if int(z[3 + 2 * i]) >= 0]
        ok = len(ist) == len(soll)
        dlz = [int(x, 16) for x in z[13:17]]
        dll = [int(x) for x in z[17:21]]
        rxd = [int(x, 16) for x in z[9:13]]
        for (r, ks, msk), (ki, n) in zip(soll, ist):
            f = nutz_zerlegen(n)
            ok &= ki == ks and f["r"] == r and f["maske"] == msk and f["stufe"] == st and f["ndi"] == (8 | soll[0][1]) and \
                f["rv"] == 0 and f["harq"] == 0
            for s in range(4):
                if r == 0:
                    ok &= (((msk >> s) & 1) == (dll[s] > 0)) and (dll[s] in (0, TBS_BYTE[st]))
                    if (msk >> s) & 1:
                        ok &= dlz[s] == ((((K >> 3) & 0xFFF) << 20) | ((K & 7) << 16) | (s << 12) | st)
                else:
                    ok &= rxd[s] == (((st << 12) | (1 << 9) | NUTZER) if (msk >> s) & 1 else 0xF000)
        if not any(r == 1 for r, _, _ in soll):
            ok &= all(x == 0xF000 for x in rxd)
        if not any(r == 0 for r, _, _ in soll):
            ok &= all(x == 0 for x in dll)
        if not ok:
            plan_falsch.append(K)
    merke("K3", "BS: Steuerworte, DL-Schlitze (Zählmuster, Länge) und RX_DESC jedes Plans wie der Musterbetrieb verlangt "
          "(pl_c1_worte in Python nachgebaut)", n_plan > 0 and not plan_falsch,
          "%d Pläne mit COMMIT, abweichend %s" % (n_plan, plan_falsch[:8]))
    # BS: Ringe im TXMEM = steuer.py (c1_naht.md §7.2); Selbstprobe des Bezugs an den Prüfvektoren der Naht
    selbst = ring_py(0x8A153, 0x1234) == [0xa9, 0x52, 0xde, 0xf8, 0x37, 0x1b, 0xee, 0xcc, 0x1c] and \
        ring_py(0x48C24, 0xFFFE) == [0xad, 0x09, 0xf4, 0x75, 0x0c, 0x00, 0x29, 0xb7, 0x6c]
    ev = sorted([(z[0], 0, z) for z in M.get("W", []) if z[1] == "0" and (0x27C0 <= int(z[2], 16) < 0x27F0 or
                                                                          0x2FC0 <= int(z[2], 16) < 0x2FF0)] +
                [(z[0], 1, z) for z in plaene], key=lambda e: (e[0], e[1]))
    mem, n_ring, ring_falsch = {}, 0, []
    for _, art_e, z in ev:
        if art_e == 0:
            a = int(z[2], 16)
            par, rest = (0, a - 0x27C0) if a < 0x2800 else (1, a - 0x2FC0)
            m = mem.setdefault((par, rest // 16), bytearray(16))
            m[rest % 16:rest % 16 + 4] = int(z[3], 16).to_bytes(4, "little")
        elif int(z[2]):
            K = int(z[1])
            for i in range(3):
                if int(z[3 + 2 * i]) < 0:
                    continue
                n_ring += 1
                m = mem.get((K & 1, i), bytearray(16))
                if list(m[:9]) != ring_py(int(z[4 + 2 * i], 16), EK) or any(m[9:16]):
                    ring_falsch.append((K, i))
    merke("K3", "BS: Ring jedes gesendeten Worts im TXMEM (Schlitz 3, Byte 448 + 16·k) = steuer.py (T2, 72), Bytes 9–15 = 0; "
          "Bezug geprüft an den Vektoren von c1_naht.md §7.2", selbst and n_ring > 0 and not ring_falsch,
          "Selbstprobe %s, %d Ringe, abweichend %s" % (selbst, n_ring, ring_falsch[:6]))
    # ------------------------------------------------------------------ UE: Steuerbereich je Unterrahmen gegen die Worte der BS
    plan_takt = sorted((z[0], int(z[1])) for z in plaene if int(z[2]))
    worte_k = {K: [(int(z[3 + 2 * i]), int(z[4 + 2 * i], 16)) for i in range(3) if int(z[3 + 2 * i]) >= 0] for K, z in plan_k.items()}

    def k_bs(takt):
        k = None
        for t, K in plan_takt:
            if t < takt:
                k = K
            else:
                break
        return k
    st_ue = [(z[0], int(z[1]), int(z[3], 16), int(z[5])) for z in M.get("UESTEUER", [])]
    u2 = set()                                          # BS-Unterrahmen, deren UL das UE mit U2 gesendet hat
    for t, K, msk, com in st_ue:
        kb = k_bs(t)
        if kb is not None and com and msk & 4:
            u2.add(kb)
    sw10 = [p for p in pu if p["c"] and p["type"] == 10]
    n_tr = sum(len(treffer_aus(p)) for p in sw10)
    soll_n = getroffen_n = falsch_tr = verpasst = 0
    verpasst_k = []
    erstes = None
    tr_je_al, soll_je_al = {1: 0, 2: 0, 3: 0}, {1: 0, 2: 0, 3: 0}
    for p in sw10[1:-1]:                                 # erstes und letztes Paket nicht (Einschwingen, Laufende)
        kb = k_bs(p["takt"])
        if kb is None or kb not in worte_k:
            continue
        tr = treffer_aus(p)
        if erstes is None and tr:
            erstes = kb
        bl = {block(n, EK): (k, n) for k, n in worte_k[kb]}
        for t in tr:
            if t["art"] != 0 or t["block"] not in bl:
                falsch_tr += 1
        if erstes is None:
            continue
        hit = {t["block"] for t in tr}
        for k, n in worte_k[kb]:
            if (kb - 1) in u2 and KAND_SE[k] & 4:
                continue                                 # Klasse KU: SE2 nicht gehört (Plan §1.2)
            al = KAND_AL[k]
            soll_je_al[al] += 1
            soll_n += 1
            if block(n, EK) in hit:
                tr_je_al[al] += 1
                getroffen_n += 1
            else:
                verpasst += 1
                verpasst_k.append(kb)
    Z["treffer"] = dict(soll=soll_n, getroffen=getroffen_n, je_al={a: (tr_je_al[a], soll_je_al[a]) for a in (1, 2, 3)})
    merke("K3", "UE: kein Treffer, der nicht gesendet wurde (Kennungsart 0, Block = Wort der BS dieses Unterrahmens)",
          falsch_tr == 0 and len(sw10) > 4, "%d Pakete Typ 10, %d Treffer, %d falsch" % (len(sw10), n_tr, falsch_tr))
    if streng:
        merke("K3", "UE ohne Rauschen: jedes lesbare Wort der BS getroffen (AL1/AL2/AL3, Klasse aus der eigenen U2-Sendung)",
              soll_n > 10 and verpasst == 0, "AL1 %d/%d, AL2 %d/%d, AL3 %d/%d, verpasst in %s" % (
                  tr_je_al[1], soll_je_al[1], tr_je_al[2], soll_je_al[2], tr_je_al[3], soll_je_al[3], verpasst_k[:8]))
    elif L.get("fall") in ("s", "a"):
        # Erwartung (Schätzung): nach jedem Sprung höchstens 2 Unterrahmen mit verpassten Worten, am Laufende alles getroffen
        ereig = L.get("ereignisse", ())
        nach = all(not [k for k in verpasst_k if e + 2 <= k < (ereig[i + 1] if i + 1 < len(ereig) else 10 ** 9)]
                   for i, e in enumerate(ereig))
        merke("K3", "UE nach Ablagesprung ±100 Hz und LO-Schritt: ab dem zweiten Unterrahmen danach jedes Wort getroffen "
              "(Erwartung, nicht gerechnet)", soll_n > 10 and nach and not [k for k in verpasst_k if k < ereig[0]],
              "verpasst in %s; AL1 %d/%d" % (verpasst_k[:12], tr_je_al[1], soll_je_al[1]))
    # Software des UE zählt wie die Mitschrift
    cu = C[1]
    merke("K3", "UE: Software zählt Pakete Typ 10 und Treffer wie die Mitschrift (pl_ngue_*)",
          0 <= len(sw10) - cu["sw_pakete"] <= 1 and cu["treffer"] <= n_tr and n_tr - cu["treffer"] <= 5 and cu["sw_ohne_paket"] == 0,
          "Typ 10: Mitschrift %d, Software %d; Treffer %d/%d; ohne Paket %d" % (len(sw10), cu["sw_pakete"], n_tr, cu["treffer"],
                                                                               cu["sw_ohne_paket"]))
    if streng:
        # Entscheidung C1.11: Das UE kennt eine Weiterschaltung der BS erst aus dem ersten Treffer danach. Schaltet die BS
        # auf einen Kandidaten mit SE2, während das UE in Klasse KU ist, hört es dieses Wort nicht und zählt es noch unter
        # der alten Einstellung als verfehlt (nicht als "nicht lesbar"). Zulässig sind deshalb so viele verfehlte Worte, wie
        # die Mitschrift nicht hörbare Worte zeigt (blind), abzüglich der von der Software selbst so gezählten.
        blind = sum(1 for p in sw10 for k, n in worte_k.get(k_bs(p["takt"]), [])
                    if (k_bs(p["takt"]) - 1) in u2 and KAND_SE[k] & 4)
        verfehlt_sw = sum(cu["soll_al%d" % a] - cu["treffer_al%d" % a] for a in (1, 2, 3))
        merke("K3", "UE ohne Rauschen: Trefferquote der Software 100 %, nichts unerwartet (verfehlt zählt nur ein Wort in SE2, "
              "das das UE in Klasse KU nach einer Weiterschaltung der BS nicht hören konnte)",
              cu["soll_al1"] + cu["soll_al2"] + cu["soll_al3"] > 0 and cu["unerwartet"] == 0 and
              0 <= verfehlt_sw <= max(0, blind - cu["nicht_lesbar"]),
              "AL1 %d/%d AL2 %d/%d AL3 %d/%d, unerwartet %d, nicht lesbar %d; in KU nicht hörbar laut Mitschrift %d" % (
                  cu["treffer_al1"], cu["soll_al1"], cu["treffer_al2"], cu["soll_al2"], cu["treffer_al3"], cu["soll_al3"],
                  cu["unerwartet"], cu["nicht_lesbar"], blind))
    # Typ 10 lückenlos je Unterrahmen
    luecken = sum(1 for a, b in zip(sw10, sw10[1:]) if (b["sf"] - a["sf"]) % 8 != 1)
    if streng:                                           # mit Schwund/Rauschen darf das UE die Synchronisation verlieren
        merke("K3", "UE: je Unterrahmen genau ein Paket Typ 10 (sf lückenlos) und der Interrupt danach",
              len(sw10) > 4 and luecken == 0 and abs(cu["dlctrl"] - len(sw10)) <= 1,
              "%d Pakete, %d Lücken, Interrupts %d" % (len(sw10), luecken, cu["dlctrl"]))
    else:
        merke("K3", "UE: zu jedem Paket Typ 10 ein Interrupt", len(sw10) > 4 and abs(cu["dlctrl"] - len(sw10)) <= 1,
              "%d Pakete, %d Lücken (Sync-Verlust zulässig), Interrupts %d" % (len(sw10), luecken, cu["dlctrl"]))
    Z["sw10"] = (len(sw10), luecken)
    # ------------------------------------------------------------------ DL-Muster am UE
    alle_z = {}
    for K, z in plan_k.items():
        for s in range(4):
            if int(z[17 + s]):
                alle_z[int(z[13 + s], 16)] = (K, s, int(z[17 + s]))
    dl = [p for p in pu if p["c"] and p["type"] in (0, 1)]
    dl_ok = dl_bad = dl_mu = dl_ver = 0
    gesehen = set()
    for p in dl:
        if w5(p)["verloren"] or p["len"] == 0:
            dl_ver += 1
            continue
        z = int.from_bytes(p["b"][:4], "big") if len(p["b"]) >= 4 else -1
        if not p["crc_ok"]:
            dl_bad += 1
        elif z not in alle_z or list(p["b"]) != muster_bytes(p["len"], z) or w5(p)["kennung"] != EK or p["type"] != 0:
            dl_mu += 1
        else:
            dl_ok += 1
            gesehen.add(z)
    def dl_gehoert(K):
        """DL-Wort des Unterrahmens K für das UE lesbar (Klasse KU nach U2-Sendung in K − 1: SE2 nicht gehört)"""
        for k2, n2 in worte_k.get(K, []):
            if nutz_zerlegen(n2)["r"] == 0:
                return not ((K - 1) in u2 and KAND_SE[k2] & 4)
        return False
    kmax = max(plan_k) if plan_k else 0
    erw = [zz for zz, (K, s, ln) in alle_z.items() if erstes is not None and erstes < K < kmax - 2 and dl_gehoert(K)]
    fehlt = [alle_z[zz][:2] for zz in erw if zz not in gesehen]
    Z["dl"] = (dl_ok, dl_bad, dl_mu, dl_ver)
    merke("K3", "UE: jedes DL-Paket mit richtiger Prüfsumme trägt das Zählmuster eines gesendeten Schlitzes (Pakettyp 0, W5.kennung "
          "= EK)", dl_mu == 0 and (dl_ok > 0 or L["muster"] == "ul"), "richtig %d, Prüfsumme falsch %d, Muster falsch %d, "
          "verloren %d" % (dl_ok, dl_bad, dl_mu, dl_ver))
    if streng and L["muster"] != "ul":
        merke("K3", "UE ohne Rauschen: jeder DL-Schlitz eines gehörten Worts kommt richtig an, keiner falsch oder verloren",
              not fehlt and dl_bad == 0 and dl_ver == 0 and len(erw) > 4, "%d erwartet, fehlend %s" % (len(erw), fehlt[:6]))
    # ------------------------------------------------------------------ UL-Muster an der BS
    # UL-Sendungen des UE: (Takt, z) und je BS-Unterrahmen K die gesendeten Schlitze (K über den Takt der Zeile UESTEUER)
    ue_z, gesendet = [], set()
    for z in M.get("UESTEUER", []):
        if not int(z[5]):
            continue
        kb = k_bs(z[0])
        for s in range(4):
            x = int(z[6 + s], 16)
            if x:
                ue_z.append((z[0], x))
                if kb is not None:
                    gesendet.add((kb, s))
    ul = [p for p in pb if p["c"] and p["type"] == 4]
    ul_ok = ul_bad = ul_mu = ul_ver = 0
    ul_gesehen = set()
    spaet = []                                           # Schlitze, die das UE gesendet hat, an der BS nicht richtig
    for p in ul:
        K_p = p["frame"] * 8 + p["sf"]                   # RX-Unterrahmen der BS = TX-Unterrahmen K (rahmen_fest_rx, rx0)
        mit = (K_p, p["slot"]) in gesendet
        if w5(p)["verloren"] or p["len"] == 0:
            ul_ver += 1
            if mit:
                spaet.append(("verloren", K_p, p["slot"]))
            continue
        z = int.from_bytes(p["b"][:4], "big") if len(p["b"]) >= 4 else -1
        if not p["crc_ok"]:
            ul_bad += 1
            if mit:
                spaet.append(("Prüfsumme", K_p, p["slot"]))
        elif list(p["b"]) != muster_bytes(p["len"], z) or (z >> 8) & 1 != 1 or w5(p)["kennung"] != NUTZER:
            ul_mu += 1
        else:
            ul_ok += 1
            ul_gesehen.add(z)
    ul_erw = [z for t, z in ue_z if t < Z["takte"] - 2 * sf_takte]
    ul_fehlt = [z for z in ul_erw if z not in ul_gesehen]
    Z["ul"] = (ul_ok, ul_bad, ul_mu, ul_ver)
    merke("K3", "BS: jedes UL-Paket mit richtiger Prüfsumme trägt das Zählmuster des UE (Richtung 1, W5.kennung = Nutzer %d)" % NUTZER,
          ul_mu == 0 and (ul_ok > 0 or L["muster"] == "dl"), "richtig %d, Prüfsumme falsch %d, Muster falsch %d, verloren %d" % (
              ul_ok, ul_bad, ul_mu, ul_ver))
    if streng and L["muster"] != "dl":
        merke("K3", "BS ohne Rauschen: jeder vom UE gesendete UL-Schlitz kommt richtig an (keiner davon mit falscher "
              "Prüfsumme oder verloren)", len(ul_erw) > 4 and not ul_fehlt and not spaet,
              "%d gesendet (ohne Laufende), fehlend %d, danach falsch/verloren %s" % (len(ul_erw), len(ul_fehlt), spaet[:6]))
    if L.get("fall") in ("s", "a"):
        # Läufe mit Ablage ohne Rauschen (C1.11): außerhalb von 3 Unterrahmen ab jedem Ereignis (Sprung der Ablage, LO-Schritt)
        # darf kein DL-Paket und kein vom UE gesendeter UL-Schlitz falsch oder verloren sein. UL-Schlitze, die die BS erteilt,
        # das UE aber nicht gesendet hat (vor der Synchronisation, verfehltes Wort), zählen hier nicht.
        tk = {K: t for t, K in plan_takt}
        fenster = [(tk.get(e, 0), tk.get(e + 3, 10 ** 18)) for e in L.get("ereignisse", ())]

        def ausser(t):
            return not any(a_ <= t < b_ for a_, b_ in fenster)

        def schlecht(p):
            return bool(w5(p)["verloren"]) or p["len"] == 0 or not p["crc_ok"]
        dl_s = [p for p in dl if schlecht(p)]
        ul_s = [p for p in ul if schlecht(p) and (p["frame"] * 8 + p["sf"], p["slot"]) in gesendet]
        dl_a = [(p["frame"] * 8 + p["sf"], p["slot"]) for p in dl_s if ausser(p["takt"])]
        ul_a = [(p["frame"] * 8 + p["sf"], p["slot"]) for p in ul_s if ausser(p["takt"])]
        merke("K3", "ohne Rauschen mit Ablage: außerhalb von 3 Unterrahmen ab jedem Ereignis kein DL-Paket und kein vom UE "
              "gesendeter UL-Schlitz falsch oder verloren", not dl_a and not ul_a and dl_ok > 0 and ul_ok > 0,
              "DL richtig %d, falsch/verloren %d (davon außerhalb %s); UL richtig %d, gesendet und falsch/verloren %d (davon "
              "außerhalb %s); von der BS erteilt, vom UE nicht gesendet und deshalb falsch: %d" % (
                  dl_ok, len(dl_s), dl_a[:6], ul_ok, len(ul_s), ul_a[:6], ul_bad + ul_ver - len(ul_s)))
    # ------------------------------------------------------------------ Zähler der PL gegen die Mitschrift
    leer = sum(1 for p in sw10 if not treffer_aus(p) and not w5(p)["verloren"])
    tr_reg, leer_reg = REG.get((1, 0x180), -1), REG.get((1, 0x184), -1)
    merke("K3", "UE: CNT_SW_TREFFER = Treffer, CNT_SW_LEER = Pakete Typ 10 ohne Treffer (Mitschrift; am Laufende höchstens ein "
          "Unterrahmen mehr im Zähler)", 0 <= tr_reg - n_tr <= 5 and 0 <= leer_reg - leer <= 1,
          "CNT_SW_TREFFER %d / %d, CNT_SW_LEER %d / %d" % (tr_reg, n_tr, leer_reg, leer))
    for inst, liste, wer in ((1, pu, "UE"), (0, pb, "BS")):
        ver = [0, 0, 0, 0]
        for p in liste:
            v = w5(p)["verloren"] if p["c"] else 0
            if 1 <= v <= 4:
                ver[v - 1] += 1
        reg = [REG.get((inst, 0x188 + 4 * i), -1) for i in range(4)]
        merke("K3", "%s: CNT_VERLOREN_FENSTER/STAU/AUFTRAG/DEKODER = Pakete mit W5.verloren 1/2/3/4" % wer,
              all(0 <= reg[i] - ver[i] <= 1 for i in range(4)) and (not streng or sum(reg) == 0), "Zähler %s, Pakete %s" % (reg, ver))
        late = REG.get((inst, 0x128), -1)
        cs = C[inst]
        merke("K3", "%s: CNT_LATE = 0, kein Plan bzw. keine Zuteilung zu spät geschrieben" % wer,
              late == 0 and cs["plaene_spaet"] == 0 and cs["ul_spaet"] == 0 and cs["late_skip"] == 0 and cs["late_abort"] == 0,
              "CNT_LATE %d, zu spät: Pläne %d, UL %d, übersprungen %d, abgebrochen %d" % (
                  late, cs["plaene_spaet"], cs["ul_spaet"], cs["late_skip"], cs["late_abort"]))
    cb = C[0]
    merke("K3", "BS: Software zählt Pläne und Worte wie die Mitschrift", cb["plaene"] == n_plan and
          cb["worte_al1"] + cb["worte_al2"] + cb["worte_al3"] == sum(len(v) for v in worte_k.values()),
          "Pläne %d/%d, Worte %d/%d" % (cb["plaene"], n_plan, cb["worte_al1"] + cb["worte_al2"] + cb["worte_al3"],
                                        sum(len(v) for v in worte_k.values())))
    # ------------------------------------------------------------------ K6 Fristen (Plan §1.3)
    dlc = [int(z[5]) for z in M.get("DLCSTB", []) if z[1] == "1"]
    bs_c = [int(z[6]) for z in M.get("W", []) if z[1] == "0" and int(z[2], 16) == 0x0AC]
    ue_c = [int(z[6]) for z in M.get("W", []) if z[1] == "1" and int(z[2], 16) == 0x0AC]
    Z["fristen"] = dict(dlc=(min(dlc), max(dlc)) if dlc else None, bs_commit=(min(bs_c), max(bs_c)) if bs_c else None,
                        ue_commit=(min(ue_c), max(ue_c)) if ue_c else None)
    merke("K6", "Nr. 1: Steuerworte am UE ausgewertet (Interrupt) spätestens in DL-Symbol 7 – der D0-Auftrag darf bis 190 "
          "Abtastwerte nach dem Referenzfenster DL 4 warten (ng_rx_slot.v:21)", dlc and max(dlc) <= 7,
          "DL-Symbol beim Interrupt %s … %s" % (min(dlc) if dlc else "-", max(dlc) if dlc else "-"))
    merke("K6", "Nr. 6: COMMIT der BS vor Symbol %d (SF_TICK bei 50)" % (BS_LAST_SYM + 1), bs_c and max(bs_c) <= BS_LAST_SYM,
          "Sendesymbol beim COMMIT %s … %s, Reserve %s Symbole" % (min(bs_c) if bs_c else "-", max(bs_c) if bs_c else "-",
                                                                   BS_LAST_SYM - max(bs_c) if bs_c else "-"))
    if L["muster"] != "dl":
        merke("K6", "Nr. 3: COMMIT des UE vor Symbol %d des UL-Vorgänger-Unterrahmens (Zeitschutz wie phy_pl_ue.c)" % UE_LAST_SYM,
              ue_c and max(ue_c) < UE_LAST_SYM, "Sendesymbol beim COMMIT %s … %s, Reserve %s Symbole" % (
                  min(ue_c) if ue_c else "-", max(ue_c) if ue_c else "-", UE_LAST_SYM - 1 - max(ue_c) if ue_c else "-"))
    pruefe_laufzeit(M, merke, Z)
    # ------------------------------------------------------------------ K6 gemessen im Kern (Abgriffe d_c1_*, C1.11)
    cps_ex = 390.625 if cps == 390 else 128.0
    ngf = [(z[0], int(z[2]), int(z[3]), int(z[4]), int(z[5]), int(z[6])) for z in M.get("NGF", []) if z[1] == "1"]
    swf = [(z[0], int(z[2]), int(z[3])) for z in M.get("SWF", []) if z[1] == "1"]
    f1 = [j for j in ngf if j[1] == 1]
    d_sw, j = [], 0
    for cyc_f, ta_f, ph_f in swf:                        # sw_fertig gegen das Ende von DL 3 = n0(SREF) + 136
        while j + 1 < len(f1) and f1[j + 1][0] < cyc_f:
            j += 1
        if not f1 or f1[j][0] > cyc_f:
            continue
        cyc_a, _, _, n0, ta_a, ph_a = f1[j]
        ende_dl3 = cyc_a - ph_a + (n0 + 136 - ta_a) * cps_ex
        d_sw.append(cyc_f - ende_dl3)
    # Auftrag D0 (Form 0, n0 = n0(SREF) + 136): Annahme gegen das Ende seines Referenzfensters (n0 + 66)
    sref_n0 = {j[3] for j in f1}
    w_d0 = [j[4] - (j[3] + 66) for j in ngf if j[1] == 0 and (j[3] - 136) in sref_n0]
    w_dx = [j[4] - (j[3] + 66) for j in ngf if j[1] == 0 and (j[3] - 136) not in sref_n0]
    w_f1 = [j[4] - (j[3] + 66) for j in f1]
    Z["fristen"].update(sw_fertig_takte=(round(min(d_sw)), round(max(d_sw))) if d_sw else None,
                        d0_auftrag=(min(w_d0), max(w_d0)) if w_d0 else None)
    merke("K6", "Nr. 1 gemessen: sw_fertig nach dem Ende von DL 3 (Plan: 9 279 Takte bei 5 Kandidaten und freiem Viterbi; "
          "± 1 Abtastwert) und Annahme des Auftrags D0 höchstens 190 Abtastwerte nach seinem Referenzfenster "
          "(ng_rx_slot.v:21)", len(d_sw) > 4 and (L["muster"] == "ul" or (w_d0 and max(w_d0) <= 190)),
          "sw_fertig %s … %s Takte nach Ende DL 3 (%d Steuerbereiche); Auftrag D0 %s … %s Abtastwerte nach dem Referenzfenster "
          "(%d Aufträge, Reserve %s); D1–D3 %s … %s; Auftrag Form 1 %s … %s nach dem SREF-Fenster" % (
              round(min(d_sw)) if d_sw else "-", round(max(d_sw)) if d_sw else "-", len(d_sw),
              min(w_d0) if w_d0 else "-", max(w_d0) if w_d0 else "-", len(w_d0), 190 - max(w_d0) if w_d0 else "-",
              min(w_dx) if w_dx else "-", max(w_dx) if w_dx else "-", min(w_f1) if w_f1 else "-", max(w_f1) if w_f1 else "-"))
    ld = {}
    for z in M.get("F1LD", []):
        if z[1] == "1":
            ld.setdefault(int(z[2]) - 1, []).append(int(z[3]))
    Z["fristen"]["se_alter"] = {se: (min(v), max(v)) for se, v in sorted(ld.items())}
    merke("K6", "Nr. 2 gemessen: Alter des SE0-Fensters beim Ladeauftrag höchstens 183 Abtastwerte (Abbruch bei STAU_F1 = 184, "
          "Ringpuffer 192; Plan: 162 im Raster 128, 145 im Betrieb)", 0 in ld and len(ld[0]) > 4 and max(ld[0]) <= 183,
          "; ".join("SE%d %d … %d (%d Fenster)" % (se, min(v), max(v), len(v)) for se, v in sorted(ld.items())) or "kein Ladeauftrag")
    # Klasse des UE je Steuerbereich: W5.maske = 011 genau dann, wenn das UE U2 des Vorgänger-Unterrahmens gesendet hat
    # (UESTEUER: K fortlaufend aus dem Paket Typ 10, commit, Maske mit Bit 2) - prüft, dass ng_rx_ctl ue_u2_akt beim Ereignis
    # SREF richtig abtastet (Naht §3, §4; in ng/tb/tx_top und ng/tb/sw_rx nicht prüfbar)
    u2_k = {K for _, K, msk, com in st_ue if com and msk & 4}
    kl_falsch, n_ku, n_k0 = [], 0, 0
    for p in sw10:
        Kp = p["frame"] * 8 + p["sf"]
        soll_m = 3 if (Kp - 1) in u2_k else 7
        n_ku += soll_m == 3
        n_k0 += soll_m == 7
        if w5(p)["maske"] != soll_m:
            kl_falsch.append((Kp, w5(p)["maske"]))
    Z["klassen"] = (n_k0, n_ku)
    merke("K3", "UE: Klasse je Steuerbereich (W5.maske des Pakets Typ 10) = KU (011) genau nach einer eigenen U2-Sendung im "
          "Vorgänger-Unterrahmen, sonst K0 (111); die Software zählt die Klasse KU ebenso (Zeile \"Klasse KU\")",
          not kl_falsch and len(sw10) > 4 and (L["muster"] == "dl" or n_ku > 0) and 0 <= n_ku - cu.get("sw_ku", -9) <= 1,
          "K0 %d, KU %d Steuerbereiche (Software: KU %s); abweichend (K, maske) %s" % (n_k0, n_ku, cu.get("sw_ku", "-"),
                                                                                       kl_falsch[:6]))
    # ERR_STATUS: ODER aller von der Software gelesenen Werte (err_or) und der Stand am Laufende
    err_or = {k: C[k]["err_or"] for k in (0, 1)}
    err_reg = {k: REG.get((k, 0x048), -1) for k in (0, 1)}
    sat = {k: REG.get((k, 0x138), -1) for k in (0, 1)}
    merke("K3", "ERR_STATUS beider Seiten über den ganzen Lauf 0 (kein late_commit, rxq_ovf, FIFO, tx_sat, ring_ovr, budget)",
          all(err_or[k] == 0 and err_reg[k] == 0 for k in (0, 1)),
          "ODER der gelesenen ERR_STATUS BS 0x%02x UE 0x%02x, am Laufende 0x%02x/0x%02x, CNT_TX_SAT %d/%d" % (
              err_or[0], err_or[1], err_reg[0], err_reg[1], sat[0], sat[1]))
    # ------------------------------------------------------------------ Kontext (NG_KTX): Verlauf und Lauf ablage300
    kx = [(z[0], int(z[2]), int(z[3]) * 256000.0 / 4294967296.0, int(z[4])) for z in M.get("KX", []) if z[1] == "1"]
    Z["ktx"] = dict(n_max=max([k[1] for k in kx], default=0), hz_ende=round(kx[-1][2], 1) if kx else None)
    if L.get("fall") == "a":
        # Erwartung: vor dem LO-Schritt steht der Kontext bei der Ablage des Kanals (n am Anschlag), nach dem Schritt beim Rest
        abl, rest, k_s = L["ablage"], L["rest"], L["k_schritt"]
        t_s = [z[0] for z in M.get("KTXSCHRITT", [])]
        t_s = t_s[0] if t_s else None
        # die Zeile KTXSCHRITT steht nach dem Schreibzugriff: das Register trägt den neuen Wert schon einige Takte davor
        vor = [k for k in kx if t_s is not None and t_s - 3 * sf_takte <= k[0] < t_s - 5000]
        nach = [k for k in kx if t_s is not None and k[0] > Z["takte"] - 3 * sf_takte]
        erst = [k for k in kx if k[1] >= 1]
        ok_v = bool(vor) and all(abs(k[2] - abl) <= 5.0 and k[1] >= 8 for k in vor)
        ok_n = bool(nach) and all(abs(k[2] - rest) <= 5.0 and k[1] >= 1 for k in nach)
        merke("K3", "UE mit %+d Hz Ablage (DL +, UL −): der Empfangskontext schwingt ein (NG_KTX = Ablage ± 5 Hz, n >= 8 in den "
              "3 Unterrahmen vor dem LO-Schritt) und steht nach dem LO-Schritt um %+d Hz mit Rücknahme über NG_KTX beim Rest "
              "%+d Hz ± 5 Hz" % (abl, abl - rest, rest), ok_v and ok_n and len(t_s and [1] or []) == 1,
              "Kontext läuft ab Takt %s (n = %s); vor dem Schritt %s Hz, n %s; am Laufende %s Hz, n %s; Schritte %d" % (
                  erst[0][0] if erst else "-", erst[0][1] if erst else "-",
                  "%.1f … %.1f" % (min(k[2] for k in vor), max(k[2] for k in vor)) if vor else "-",
                  "%d … %d" % (min(k[1] for k in vor), max(k[1] for k in vor)) if vor else "-",
                  "%.1f … %.1f" % (min(k[2] for k in nach), max(k[2] for k in nach)) if nach else "-",
                  "%d … %d" % (min(k[1] for k in nach), max(k[1] for k in nach)) if nach else "-", len(M.get("KTXSCHRITT", []))))
        # UL an der BS: Ablage aus W2 vor und nach dem Schritt (Messpunkt d: nach der Nachstimmung ± 30 Hz)
        ulh = [(p["takt"], ((p["w"][2] ^ 0x80000000) - 0x80000000) * 256000.0 / 4294967296.0) for p in ul
               if p["crc_ok"] and p["len"]]
        v_ = [h for t, h in ulh if t_s is not None and t < t_s]
        n_ = [h for t, h in ulh if t_s is not None and t > t_s + 2 * sf_takte]
        merke("K3", "BS: UL-Ablage aus W2 vor dem LO-Schritt %+d Hz ± 10 Hz, danach %+d Hz ± 10 Hz (Messpunkt d: Soll ± 30 Hz)" % (
            -abl, -rest), bool(v_) and bool(n_) and all(abs(h + abl) <= 10 for h in v_) and all(abs(h + rest) <= 10 for h in n_),
            "vorher %s Hz (%d Pakete), nachher %s Hz (%d Pakete)" % (
                "%.1f … %.1f" % (min(v_), max(v_)) if v_ else "-", len(v_), "%.1f … %.1f" % (min(n_), max(n_)) if n_ else "-",
                len(n_)))
    # ------------------------------------------------------------------ K4 Modell
    modell_c1(L, M, pre, merke, Z)


# ---------------------------------------------------------------------------------------------------- Auswertung MAC (C1.16)
def _werte_mac(L, merke, Z):
    """MAC-Lauf (scen=mac): Mitschrift von c1_glue.c (UEMAC, MACSTAT, TAPERG, TAPRX, SWSTOP/SWSTART, PKT) – Kopf der Datei"""
    pre = os.path.join(L.get("dir", LAUF), L["name"])
    M = lies_log(pre + ".log")
    S = {int(z[1]): kv(z[2:]) for z in M.get("SUM", [])}
    C = {int(z[1]): {k: int(v, 16) if k == "err_or" else int(v) for k, v in kv(z[2:]).items()} for z in M.get("C1STAT", [])}
    REG = {(int(z[1]), int(z[2], 16)): int(z[3], 16) for z in M.get("REG", [])}
    cps = L.get("cps", 128)
    sf_takte = SF_TAKTE[390 if cps == 390 else 128]
    streng = L.get("streng", False)
    pruef = L.get("pruef", [])
    neu = "neu_ue" in pruef or "neu_bs" in pruef
    # ------------------------------------------------------------------ K2 Lauf und Software
    ende = M.get("END", [[0, "stop=?"]])[0]
    stop = kv(ende[1:]).get("stop", "?")
    Z["takte"] = int(kv(ende[1:]).get("cycles", "0"))
    swst = [(int(z[1]), int(z[3])) for z in M.get("SWSTART", [])]
    offen = M.get("PLANOFFEN", []) + M.get("PLANERR", []) + M.get("GLUEERR", [])
    merke("K2", "MAC: Lauf beendet (stop = ende), jeder Start der Software beider Seiten rc 0 (auch nach Neustart), Ablaufplan "
          "vollständig", stop == "ende" and len(swst) >= 2 and all(rc == 0 for _, rc in swst) and {i for i, _ in swst} == {0, 1}
          and not offen and len(S) == 2 and len(C) == 2,
          "stop=%s, Takte=%d, SWSTART %s, offen/Fehler %s" % (stop, Z["takte"], swst, [" ".join(map(str, z))[:60] for z in offen[:3]]))
    if len(S) != 2 or len(C) != 2:
        return
    g = kv(M.get("GLUE", [[0]])[0][1:])
    ver = {k: REG.get((k, 0x004), 0) for k in (0, 1)}
    feat = {k: REG.get((k, 0x008), 0) for k in (0, 1)}
    merke("K2", "MAC: Bitstrom C1 (VERSION >= 0x0003_0000, FEATURES[7]), symtab_ng2 geladen",
          all((ver[k] >> 16) >= 3 and (feat[k] >> 7) & 1 for k in (0, 1)) and g.get("symtab_ng2") == "1"
          and g.get("ng2_abw") == "0" and all(z[2] == "diff=0" for z in M.get("SYMTAB", [])),
          "VERSION %s FEATURES %s, symtab_ng2 %s Abweichungen %s" % (["%08x" % ver[k] for k in (0, 1)],
                                                                     ["%02x" % feat[k] for k in (0, 1)], g.get("symtab_ng2"),
                                                                     g.get("ng2_abw")))
    bits = (2, 5, 6) if neu else (2, 3, 5, 6)              # Neustart: in der Pause läuft der Sender leer (afifo_tx_unf)
    ok = all(int(S[k]["rxq_ovf"]) == 0 and int(S[k]["slverr"]) == 0 and all(int(S[k]["err%d" % b]) == 0 for b in bits)
             for k in S) and (neu or all(int(S[k]["tb_lost"]) == 0 for k in S))
    merke("K2", "MAC: kein FIFO-, Ring-, AXI-Fehler, RXQ nie übergelaufen%s" % (" (Neustart: ohne afifo_tx_unf und Zeitbasis)"
                                                                               if neu else ", Zeitbasis nie verloren"), ok,
          "rxq_ovf %s, slverr %s, tb_lost %s" % ([S[k]["rxq_ovf"] for k in (0, 1)], [S[k]["slverr"] for k in (0, 1)],
                                                 [S[k]["tb_lost"] for k in (0, 1)]))
    MS = {int(z[1]): {k: int(v) for k, v in kv(z[2:]).items()} for z in M.get("MACSTAT", [])}
    TE = {z[1]: {k: int(v) for k, v in kv(z[2:]).items()} for z in M.get("TAPERG", [])}
    Z["zeilen"] = [" ".join(z[2:]) for z in M.get("MACZEILE", [])]
    if len(MS) != 2 or sorted(TE) != ["dl", "ul"]:
        merke("K7", "MAC: Abschluss der Mitschrift (MACSTAT beider Seiten, TAPERG dl/ul)", False, "MACSTAT %s, TAPERG %s" % (
            sorted(MS), sorted(TE)))
        return
    mb, mu = MS[0], MS[1]
    # ------------------------------------------------------------------ K7 Anmeldung
    um = [(z[0], int(z[1]), int(z[3]), int(z[4], 16), int(z[5])) for z in M.get("UEMAC", [])]   # Takt, kk, angemeldet, ek, ta
    anm, vor = [], 0
    for t, kk, a, ek, ta in um:
        if a and not vor:
            anm.append((t, kk, ek, ta))
        vor = a
    Z["anmeldungen"] = [(kk, "%04x" % ek, ta) for _, kk, ek, ta in anm]
    erst = anm[0] if anm else None
    anm_bis = L.get("anm_bis", ANM_SPAETESTENS)
    merke("K7", "MAC: UE über den alten RA-Burst angemeldet, erste Anmeldung bis Unterrahmen %d (Kopf LAEUFE_MAC)"
          % anm_bis, erst is not None and erst[1] <= anm_bis,
          "Anmeldungen (K, EK, TA) %s; RA-Bursts %d, RA an der BS %d (Anlaufsperre %d)" % (
              Z["anmeldungen"], mu["ra_gesendet"], mb["ra_ein"], mb["ra_anlauf"]))
    if erst is None:
        return
    t_anm = erst[0]
    kk_takt = {}
    for t, kk, _, _, _ in um:
        kk_takt.setdefault(kk, t)

    def takt_von(kk):
        ks = [k for k in kk_takt if k >= kk]
        return kk_takt[min(ks)] if ks else Z["takte"]
    # ------------------------------------------------------------------ K7 Pakete
    pu, pb = pakete(M, 1), pakete(M, 0)

    def stufe(p):
        return (p["w"][0] >> 12) & 15
    dl = [p for p in pu if p["c"] and p["type"] in (0, 1) and p["takt"] > t_anm]
    dl_ok = [p for p in dl if p["crc_ok"] and p["len"] and not w5(p)["verloren"]]
    dl_bad = [p for p in dl if not p["crc_ok"] and p["len"] and not w5(p)["verloren"]]
    dl_ver = [p for p in dl if w5(p)["verloren"] or not p["len"]]
    ul = [p for p in pb if p["c"] and p["type"] == 4]
    ul_ok = [p for p in ul if p["crc_ok"] and p["len"] and not w5(p)["verloren"]]
    Z["dl"] = (len(dl_ok), len(dl_bad), len(dl_ver))
    Z["ul"] = (len(ul_ok), mb["ul_falsch"], mb["ul_verloren"], mb["ul_ohne_signal"])
    st_dl = sorted({stufe(p) for p in dl_ok})
    st_ul = sorted({stufe(p) for p in ul_ok})
    Z["stufen"] = (st_dl, st_ul)
    merke("K7", "MAC: Daten in beiden Richtungen (DL-Pakete am UE und UL-Pakete an der BS mit richtiger Prüfsumme)",
          len(dl_ok) > 0 and len(ul_ok) > 0, "DL %d (Stufen %s), UL %d (Stufen %s)" % (len(dl_ok), st_dl, len(ul_ok), st_ul))
    if streng:
        # Festlegungen (C1.15): Schlitze, die beim Neustart einer Seite gerade liefen (± 2 Unterrahmen um SWSTOP), und
        # höchstens 4 UL-Blöcke der BS-MAC zählen bei den Neustart-Läufen nicht; "ohne Signal" ist ohne Neustart bis zu
        # 4 je Anmeldung zulässig (die BS fragt den neuen Nutzer schon im Plan der Anmeldeantwort und im folgenden ab,
        # bevor das UE seine EK kennt bzw. bevor ng_sw_rx sie übernommen hat – diese Worte verfehlt es sicher)
        stopp0 = M.get("SWSTOP", [])
        t_neu0 = stopp0[0][0] if stopp0 else None

        def ausserhalb(p):
            return t_neu0 is None or not (t_neu0 - 2 * sf_takte <= p["takt"] <= t_neu0 + 2 * sf_takte)
        dl_bad_r = [p for p in dl_bad if ausserhalb(p)]
        dl_ver_r = [p for p in dl_ver if ausserhalb(p)]
        ul_grenze = 4 if neu else 0
        merke("K7", "MAC ohne Rauschen: nach der Anmeldung kein DL-Paket mit falscher Prüfsumme oder verloren, kein UL-Block mit "
              "falscher Prüfsumme oder verloren (MAC der BS)%s" % ("" if neu else ", UL ohne Signal höchstens 4 je Anmeldung"),
              not dl_bad_r and not dl_ver_r and mb["ul_falsch"] <= ul_grenze and mb["ul_verloren"] <= ul_grenze and
              (neu or mb["ul_ohne_signal"] <= 4 * len(anm)),
              "DL falsch %d verloren %d (am Neustart %d/%d); UL falsch %d verloren %d ohne Signal %d; UE: DL falsch/verloren "
              "laut MAC %d/%d" % (len(dl_bad_r), len(dl_ver_r), len(dl_bad) - len(dl_bad_r), len(dl_ver) - len(dl_ver_r),
                                  mb["ul_falsch"], mb["ul_verloren"], mb["ul_ohne_signal"], mu["dl_falsch"], mu["dl_verloren"]))
        cb, cu = C[0], C[1]
        late = (REG.get((0, 0x128), -1), REG.get((1, 0x128), -1))
        drop = (REG.get((0, 0x12C), -1), REG.get((1, 0x12C), -1))
        merke("K7", "MAC: kein Plan der BS und keine UL-Zuteilung des UE zu spät%s" % ("" if neu else
                                                                                      ", CNT_LATE und CNT_COMMIT_DROP beider Seiten 0"),
              cb["plaene_spaet"] == 0 and cu["ul_spaet"] == 0 and cb["late_skip"] == 0 and cb["late_abort"] == 0 and
              cu["late_skip"] == 0 and cu["late_abort"] == 0 and (neu or (late == (0, 0) and drop == (0, 0))),
              "Pläne zu spät %d, UL zu spät %d, übersprungen %d/%d, abgebrochen %d/%d; CNT_LATE %s, CNT_COMMIT_DROP %s; "
              "verworfene Pläne (MAC) %d" % (cb["plaene_spaet"], cu["ul_spaet"], cb["late_skip"], cu["late_skip"],
                                              cb["late_abort"], cu["late_abort"], late, drop, mb["plaene_verworfen"]))
    # ------------------------------------------------------------------ K7 Zähler der PL: verlorene Schlitze (C1.16)
    verl_pk, verl_reg = {}, {}
    for inst, liste in ((1, pu), (0, pb)):
        ver = [0, 0, 0, 0]
        for p in liste:
            v = w5(p)["verloren"] if p["c"] else 0
            if 1 <= v <= 4:
                ver[v - 1] += 1
        verl_pk[inst] = ver
        verl_reg[inst] = [REG.get((inst, 0x188 + 4 * i), -1) for i in range(4)]
    Z["verloren"] = dict(pakete_ue=verl_pk[1], zaehler_ue=verl_reg[1], pakete_bs=verl_pk[0], zaehler_bs=verl_reg[0])
    if "verlust" not in pruef:
        merke("K7", "MAC: nichts provoziert – CNT_VERLOREN_FENSTER/STAU/AUFTRAG/DEKODER beider Seiten 0 und kein Paket mit "
              "W5.verloren", all(v == 0 for k in (0, 1) for v in verl_pk[k] + verl_reg[k]),
              "Zähler UE %s BS %s, Pakete UE %s BS %s" % (verl_reg[1], verl_reg[0], verl_pk[1], verl_pk[0]))
    pruefe_laufzeit(M, merke, Z, neu=neu)
    # Sender (C1.16): mit der Weißung der Blöcke (ng/mac/src/ngm_pdu.c, Kopf) darf der Sender nie begrenzen. Ohne sie
    # zählte CNT_TX_SAT in jedem MAC-Lauf (stufen: BS 33, UE 5 in 120 Unterrahmen, Mitschrift vom 2026-11-28 13:39), und
    # im Lauf neustart_bs ging daran ein Block der Stufe 14 ohne Rauschen verloren.
    sat = (REG.get((0, 0x138), -1), REG.get((1, 0x138), -1))
    merke("K7", "MAC: Sender nie begrenzt – CNT_TX_SAT beider Seiten 0, ERR_STATUS.tx_sat nie gesetzt (Weißung der Blöcke)",
          sat == (0, 0) and not (C[0]["err_or"] & 0x10) and not (C[1]["err_or"] & 0x10),
          "CNT_TX_SAT BS %d UE %d; ODER der gelesenen ERR_STATUS BS 0x%02x UE 0x%02x" % (sat[0], sat[1], C[0]["err_or"],
                                                                                         C[1]["err_or"]))
    # ------------------------------------------------------------------ K7 je Lauf
    if "verlust" in pruef:
        _werte_verlust(L, M, merke, Z, pu, pb, C, REG, mb, mu, verl_pk, verl_reg, sf_takte)
    if "ta" in pruef:
        ta = REG.get((1, 0x070), -1)
        rt = mb["rach_timing"]
        merke("K7", "MAC: TIMING_ADVANCE des UE = rach_timing der BS (± Stellbefehle der Zeitlage-Regelung, ganze Abtastwerte)",
              rt >= 0 and abs(ta - rt) <= mb["ta_befehle"], "TIMING_ADVANCE %d, rach_timing %d, Stellbefehle %d" % (
                  ta, rt, mb["ta_befehle"]))
    if "tau" in pruef:
        tau = [((p["w"][3] >> 16) ^ 0x8000) - 0x8000 for p in ul_ok]
        m = sum(tau) / len(tau) if tau else 99
        merke("K7", "MAC: Zeitlage der UL-Pakete an der BS im brauchbaren Fenster −16 … +8 Achtel (phy_pl.h PL_TAU_GUT_*)",
              tau and -16 <= m <= 8, "Mittel %.1f/8 (%s … %s) über %d Pakete" % (m, min(tau) if tau else "-",
                                                                                 max(tau) if tau else "-", len(tau)))
        Z["tau"] = m
    if "alle_stufen" in pruef:
        merke("K7", "MAC: alle 15 Stufen je Richtung vom Planer in Steuerworten vergeben und mit richtiger Prüfsumme angekommen",
              st_dl == list(range(15)) and st_ul == list(range(15)), "DL %s, UL %s" % (st_dl, st_ul))
    if "wechsel" in pruef:
        a, b = L.get("mess", (0, 10 ** 9))
        ta_, tb_ = takt_von(a), takt_von(b)
        n_dl = sorted({stufe(p) for p in dl_ok if ta_ <= p["takt"] <= tb_})
        n_ul = sorted({stufe(p) for p in ul_ok if ta_ <= p["takt"] <= tb_})
        merke("K7", "MAC: Stufe je Unterrahmen gewechselt – mindestens 10 verschiedene Stufen je Richtung im Wechselabschnitt "
              "angekommen, kein Fehlpaket (streng, oben)", len(n_dl) >= 10 and len(n_ul) >= 10, "DL %s, UL %s, Wechsel %d" % (
                  n_dl, n_ul, len(M.get("WECHSEL", []))))
    if "durchsatz" in pruef:
        a, b = L.get("mess", (0, 10 ** 9))
        a = max(a, erst[1] + 8)
        ta_, tb_ = takt_von(a), takt_von(b)
        n = max(1, b - a)
        r_dl = sum(1 for p in dl_ok if ta_ <= p["takt"] <= tb_) / n
        r_ul = sum(1 for p in ul_ok if ta_ <= p["takt"] <= tb_) / n
        Z["durchsatz"] = (round(r_dl, 2), round(r_ul, 2))
        merke("K7", "MAC: Blöcke mit richtiger Prüfsumme je Unterrahmen im Messfenster DL >= %.1f, UL >= %.1f (Schätzung, Kopf "
              "LAEUFE_MAC)" % (L.get("dl_min", 0.0), L.get("ul_min", 0.0)),
              r_dl >= L.get("dl_min", 0.0) and r_ul >= L.get("ul_min", 0.0),
              "DL %.2f, UL %.2f je Unterrahmen über K %d … %d; Stufen DL %s UL %s" % (r_dl, r_ul, a, b, st_dl, st_ul))
    if "ku" in pruef:
        u2 = sum(1 for z in M.get("UESTEUER", []) if int(z[5]) and int(z[3], 16) & 4)
        merke("K7", "MAC: UL-Schlitz U2 vergeben und gesendet (Klasse KU, Regel §1.2 d)", u2 > 0, "%d Unterrahmen mit U2" % u2)
    if "neu_ue" in pruef or "neu_bs" in pruef:
        stopp = [z for z in M.get("SWSTOP", [])]
        t_neu = stopp[0][0] if stopp else Z["takte"]
        nach = [a_ for a_ in anm if a_[0] > t_neu]
        rx = [(z[0], int(z[1])) for z in M.get("TAPRX", []) if len(z) >= 5 and z[4].isdigit()]
        an_dl = sum(1 for t, f in rx if t > t_neu and f == 0)
        an_ul = sum(1 for t, f in rx if t > t_neu and f == 1)
        if "neu_ue" in pruef:
            merke("K7", "MAC: nach dem Neustart der UE-Software neu angemeldet, die BS hat den alten Nutzer entfernt und kennt "
                  "genau einen", len(stopp) == 1 and nach and mb["inaktiv_entfernt"] >= 1 and mb["nutzer"] == 1,
                  "Neustarts %d, Anmeldungen danach %s, entfernt %d, Nutzer %d" % (len(stopp), [(k, "%04x" % e) for _, k, e, _ in nach],
                                                                                  mb["inaktiv_entfernt"], mb["nutzer"]))
        else:
            merke("K7", "MAC: nach dem Neustart der BS-Software merkt das UE den Verlust und meldet sich neu an",
                  len(stopp) == 1 and nach and mu["anmeldung_verloren"] >= 1 and mb["nutzer"] == 1,
                  "Neustarts %d, Anmeldungen danach %s, Anmeldung verloren %d, Nutzer %d" % (
                      len(stopp), [(k, "%04x" % e) for _, k, e, _ in nach], mu["anmeldung_verloren"], mb["nutzer"]))
        merke("K7", "MAC: nach dem Neustart Rahmen in beiden Richtungen angekommen", an_dl > 0 and an_ul > 0,
              "DL %d, UL %d Rahmen nach dem Neustart" % (an_dl, an_ul))
    # ------------------------------------------------------------------ K8 Rahmenbuch
    for f in ("dl", "ul"):
        e = TE[f]
        sauber = e["doppelt"] == 0 and e["reihenfolge"] == 0 and e["inhalt"] == 0 and e["fremd"] == 0 and e["unzulaessig"] == 0
        text = ("gegeben %d (abgewiesen %d, verworfen %d), ganz gesendet %d, angekommen %d, fehlt %d, unterwegs %d, in der "
                "Schlange %d; doppelt %d, Reihenfolge %d, Inhalt %d, fremd %d, unzulässig %d" % (
                    e["gegeben"], e["abgewiesen"], e["verworfen"], e["ganz"], e["angekommen"], e["fehlt"], e["unterwegs"],
                    e["schlange"], e["doppelt"], e["reihenfolge"], e["inhalt"], e["fremd"], e["unzulaessig"]))
        if M.get("TAPFEHL"):
            text += "; zuerst: " + " ".join(M["TAPFEHL"][0][1:])[:120]
        Z["tap_" + f] = (e["gegeben"], e["angekommen"], e["fehlt"])
        if streng:
            merke("K8", "MAC %s: jeder aufgegebene und ganz gesendete Rahmen kommt genau einmal, unverändert und in Reihenfolge "
                  "an; keiner, der abgewiesen oder verworfen wurde" % f.upper(), sauber and e["fehlt"] == 0 and e["angekommen"] > 0,
                  text)
        else:
            merke("K8", "MAC %s mit Schwund: kein Rahmen doppelt, verändert, außer der Reihe oder unzulässig; Rahmen kommen an "
                  "(Verluste ohne Wiederholung zulässig, gezählt)" % f.upper(), sauber and e["angekommen"] > 0, text)
    # ------------------------------------------------------------------ K4 Modell (Plan §5.1 C1.16: jedes Paket = rahmen_fest_rx)
    # wie im Musterbetrieb (register_c1 liest NG_UE_ID/NG_KTX aus den Schreibzugriffen und RX_DESC/Worte aus BSPLAN); mit
    # Neustart sind die Empfangsströme nicht lückenlos – dort nicht (Festlegung C1.15)
    if not neu:
        modell_c1(L, M, pre, merke, Z)


def _werte_verlust(L, M, merke, Z, pu, pb, C, REG, mb, mu, verl_pk, verl_reg, sf_takte):
    """Lauf verlust (C1.16, offen aus C1.11): Verlustpakete im ganzen Kern. Der Paketstrom 0xA7 vor der RXQ wird angehalten
    (Zeilen STAU inst 0|1 der Mitschrift); geprüft werden die Pakete mit len 0 und Ursache in W5.verloren, die Zähler der PL,
    die Zählung der Software (Andockschicht und MAC) und der Betrieb danach. Das Modell bekommt die Verlustliste über
    register_c1 (K4 unten: jedes Paket, auch jedes Verlustpaket, Wort für Wort)."""
    NAME = ("Fenster", "Stau", "Auftrag", "Dekoder")
    stau = [(z[0], int(z[1]), int(z[2])) for z in M.get("STAU", [])] + \
        [(z[0], int(z[1]), int(z[2])) for z in M.get("SLOTHALT", [])]
    stau.sort()
    fenster = {}
    for inst in (0, 1):
        an = [t for t, i, on in stau if i == inst and on]
        ab = [t for t, i, on in stau if i == inst and not on]
        fenster[inst] = list(zip(an, ab))
    n_slot = len(M.get("SLOTHALT", []))
    merke("K7", "verlust: Eingriffe ausgeführt – Paketstrom vor der RXQ an beiden Seiten angehalten und wieder gelöst (Zeilen "
          "STAU), Schlitzablauf einer Seite belegt und wieder frei (Zeilen SLOTHALT)",
          all(len(fenster[k]) >= 1 for k in (0, 1)) and all(len([1 for t, i, on in stau if i == k]) % 2 == 0 for k in (0, 1))
          and len(M.get("STAU", [])) >= 4 and n_slot >= 2 and n_slot % 2 == 0,
          "UE %s, BS %s (Takte von … bis); STAU %d, SLOTHALT %d Zeilen" % (fenster[1], fenster[0], len(M.get("STAU", [])), n_slot))
    # Verlustpakete: Form (Naht §7.5/§7.6) und Zeit (frühestens mit dem ersten Halt dieser Seite)
    form_falsch, n_ver, frueh = [], 0, []
    ursachen = set()
    for inst, liste in ((1, pu), (0, pb)):
        t0 = fenster[inst][0][0] if fenster[inst] else 0
        for p in liste:
            v = w5(p)["verloren"] if p["c"] else 0
            if not v:
                continue
            n_ver += 1
            ursachen.add((("BS", "UE")[inst], "Steuerbereich" if p["type"] == 10 else "Daten", NAME[v - 1] if 1 <= v <= 4 else "?"))
            if p["len"] != 0 or p["crc_ok"] or p["b"] or any(p["w"][2:5]) or not 1 <= v <= 4:
                form_falsch.append((inst, p["frame"], p["sf"], p["slot"], v))
            if p["takt"] < t0:
                frueh.append((inst, p["frame"], p["sf"], p["slot"], v))
    arten = sorted({u[2] for u in ursachen})
    Z["verlust"] = dict(pakete=n_ver, ursachen=sorted(ursachen))
    merke("K7", "verlust: mindestens zwei der vier Ursachen (Fenster, Stau, Auftrag, Dekoder) im Kern provoziert; jedes "
          "Verlustpaket hat len 0, crc_ok 0, W2–W4 = 0 und die Ursache in W5.verloren; keines vor dem ersten Halt",
          len(arten) >= 2 and not form_falsch and not frueh,
          "%d Verlustpakete, Ursachen %s; je Seite/Art %s; Form falsch %s, zu früh %s" % (
              n_ver, arten, sorted(ursachen), form_falsch[:4], frueh[:4]))
    merke("K7", "verlust: CNT_VERLOREN_FENSTER/STAU/AUFTRAG/DEKODER = Zahl der Pakete mit W5.verloren 1/2/3/4, je Seite genau",
          all(verl_reg[k] == verl_pk[k] for k in (0, 1)) and n_ver > 0,
          "UE Zähler %s Pakete %s; BS Zähler %s Pakete %s" % (verl_reg[1], verl_pk[1], verl_reg[0], verl_pk[0]))
    # Software: Andockschicht zählt Datenpakete je Ursache (C1STAT verl_f/s/a/d), Pakete Typ 10 mit Verlust (sw_verloren);
    # die MAC bucht die verlorenen Datenschlitze (ngm_*_stat ul_verloren, dl_verloren)
    dat = {inst: [sum(1 for p in liste if p["c"] and p["type"] != 10 and w5(p)["verloren"] == v) for v in (1, 2, 3, 4)]
           for inst, liste in ((1, pu), (0, pb))}
    sw_v = sum(1 for p in pu if p["c"] and p["type"] == 10 and w5(p)["verloren"])
    cs = {k: [C[k]["verl_f"], C[k]["verl_s"], C[k]["verl_a"], C[k]["verl_d"]] for k in (0, 1)}
    merke("K7", "verlust: die Software zählt richtig – Andockschicht je Ursache = Datenpakete mit W5.verloren, Pakete Typ 10 "
          "mit Verlust = sw_verloren; MAC: BS ul_verloren und UE dl_verloren = verlorene Datenschlitze",
          cs[0] == dat[0] and cs[1] == dat[1] and C[1]["sw_verloren"] == sw_v and C[0]["verl_x"] == 0 and C[1]["verl_x"] == 0
          and mb["ul_verloren"] == sum(dat[0]) and mu["dl_verloren"] == sum(dat[1]),
          "Andockschicht F/S/A/D: UE %s (Pakete %s), BS %s (Pakete %s); Typ 10 verloren %d (Software %d); MAC: BS ul_verloren "
          "%d, UE dl_verloren %d" % (cs[1], dat[1], cs[0], dat[0], sw_v, C[1]["sw_verloren"], mb["ul_verloren"],
                                    mu["dl_verloren"]))
    # Betrieb danach: ab 4 Unterrahmen nach dem letzten Lösen kein Fehlpaket, Rahmen kommen in beiden Richtungen an
    t_ruhe = max([b for k in (0, 1) for _, b in fenster[k]] or [0]) + 4 * sf_takte
    dl_n = [p for p in pu if p["c"] and p["type"] in (0, 1) and p["takt"] > t_ruhe]
    ul_n = [p for p in pb if p["c"] and p["type"] == 4 and p["takt"] > t_ruhe]
    sw_n = [p for p in pu if p["c"] and p["type"] == 10 and p["takt"] > t_ruhe]

    def schlecht(p):
        return bool(w5(p)["verloren"]) or p["len"] == 0 or not p["crc_ok"]
    dl_s, ul_s = [p for p in dl_n if schlecht(p)], [p for p in ul_n if schlecht(p)]
    sw_s = [p for p in sw_n if w5(p)["verloren"]]
    rx = [(z[0], int(z[1])) for z in M.get("TAPRX", []) if len(z) >= 5 and z[4].isdigit()]
    an_dl = sum(1 for t, f in rx if t > t_ruhe and f == 0)
    an_ul = sum(1 for t, f in rx if t > t_ruhe and f == 1)
    merke("K7", "verlust: der Betrieb läuft weiter – ab 4 Unterrahmen nach dem letzten Lösen kein Fehlpaket (DL am UE, UL an "
          "der BS, Steuerbereich) und Rahmen in beiden Richtungen am Ziel",
          len(dl_n) > 4 and len(ul_n) > 4 and len(sw_n) > 4 and not dl_s and not ul_s and not sw_s and an_dl > 0 and an_ul > 0,
          "danach DL %d Pakete (%d schlecht), UL %d (%d schlecht), Typ 10 %d (%d verloren); Rahmen DL %d, UL %d" % (
              len(dl_n), len(dl_s), len(ul_n), len(ul_s), len(sw_n), len(sw_s), an_dl, an_ul))


# ---------------------------------------------------------------------------------------------------- Schritte
def schritt_bau():
    shutil.rmtree(OBJ, ignore_errors=True)
    rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau.sh"), OBJ, RTL], os.path.join(LOG, "bau.log"), timeout=900)
    P = [("K1", "Bau: Verilator-Modell tb_c1 (zwei ng_core, Stand C1), Rahmen, hnap_ng im Musterbetrieb (ohne MAC)",
          rc == 0 and "bau ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, aus.strip().splitlines()[-1][:160] if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau.json"), "w"))
    return P


def schritt_sw():
    """fpga_ng/sw: hnap_pl wie bisher, hnap_ng nativ ohne und mit MAC, hnap_ng für ARM (statisch); Ausgaben unter build/sw"""
    P = []
    nat, nat_mac, arm = os.path.join(B, "sw", "native"), os.path.join(B, "sw", "native_mac"), os.path.join(B, "sw", "arm")
    for d in (nat, nat_mac, arm):
        shutil.rmtree(d, ignore_errors=True)
    schritte = [("hnap_pl nativ (Regeln unverändert)", ["make", "-C", SW, "-j", "4", "OUT=" + nat, os.path.join(nat, "hnap_pl")],
                 os.path.join(nat, "hnap_pl")),
                ("hnap_ng nativ ohne MAC (NG_MAC=0)", ["make", "-C", SW, "-j", "4", "OUT=" + nat, "ng"], os.path.join(nat, "hnap_ng")),
                ("hnap_ng nativ mit MAC (NG_MAC=1)", ["make", "-C", SW, "-j", "4", "OUT=" + nat_mac, "NG_MAC=1", "ng"],
                 os.path.join(nat_mac, "hnap_ng")),
                ("hnap_ng für ARM, statisch (arm-static-ng)", ["make", "-C", SW, "-j", "4", "ARM_OUT=" + arm, "arm-static-ng"],
                 os.path.join(arm, "hnap_ng"))]
    for text, cmd, ziel in schritte:
        rc, aus, sek = lauf_cmd(cmd, os.path.join(LOG, "sw_%s.log" % os.path.basename(os.path.dirname(ziel))), timeout=600)
        warn = sum(1 for z in aus.splitlines() if "warning:" in z)
        P.append(("K1", "Software: %s" % text, rc == 0 and os.path.exists(ziel), "rc=%d, %.0f s, %d Warnungen" % (rc, sek, warn)))
    # Musterbetrieb ohne Gerät: Aufruf prüfen (Exit 2 bei falschen Optionen, Hilfe Exit 0)
    hn = os.path.join(nat, "hnap_ng")
    if os.path.exists(hn):
        r1 = lauf_cmd([hn, "--help"], None, timeout=20)[0]
        r2 = lauf_cmd([hn, "-r", "bs", "--muster", "xx"], None, timeout=20)[0]
        r3 = lauf_cmd([hn, "-r", "ue"], None, timeout=20)[0]
        P.append(("K1", "hnap_ng: Hilfe Exit 0, falsches --muster Exit 2, ohne --muster und ohne MAC Exit 2", (r1, r2, r3) == (0, 2, 2),
                  "Exit %d/%d/%d" % (r1, r2, r3)))
    json.dump(dict(P=P), open(os.path.join(ERG, "_sw.json"), "w"))
    return P


def schritt_bau_mac():
    """Kompilat Vtb_mac der MAC-Läufe (bau_mac.sh; braucht das Kompilat von --bau)"""
    rc, aus, sek = lauf_cmd(["bash", os.path.join(HERE, "bau_mac.sh"), OBJ], os.path.join(LOG, "bau_mac.log"), timeout=900)
    P = [("K1", "Bau MAC: Vtb_mac = Rahmen + Modell + hnap_ng mit neuer MAC (HNAP_NG_MAC = 1, ng/mac/src) und TAP-Ersatz c1_tap.c",
          rc == 0 and "bau mac ok" in aus, "rc=%d, %.0f s; %s" % (rc, sek, " / ".join(aus.strip().splitlines()[-3:])[:300]
                                                                  if aus.strip() else ""))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_bau_mac.json"), "w"))
    return P


def schritt_sw_mac():
    """hnap_ng mit neuer MAC für ARM (arm-static-ng NG_MAC=1) – das Programm der Luftprobe 2"""
    arm = os.path.join(B, "sw", "arm_mac")
    shutil.rmtree(arm, ignore_errors=True)
    rc, aus, sek = lauf_cmd(["make", "-C", SW, "-j", "4", "ARM_OUT=" + arm, "NG_MAC=1", "arm-static-ng"],
                            os.path.join(LOG, "sw_arm_mac.log"), timeout=600)
    warn = sum(1 for z in aus.splitlines() if "warning:" in z)
    P = [("K1", "Software: hnap_ng mit MAC für ARM, statisch (arm-static-ng NG_MAC=1)", rc == 0 and
          os.path.exists(os.path.join(arm, "hnap_ng")), "rc=%d, %.0f s, %d Warnungen" % (rc, sek, warn))]
    json.dump(dict(P=P), open(os.path.join(ERG, "_sw_mac.json"), "w"))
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


def aufraeumen():
    """Kompilate und alle Dateien über 1 MB in build/ löschen (CLAUDE.md, Platte); kleine Ergebnisdateien bleiben"""
    for u in ("v", "c", "cm"):
        shutil.rmtree(os.path.join(OBJ, u), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for f in dateien:
            p = os.path.join(wurzel, f)
            if not os.path.islink(p) and os.path.getsize(p) > (1 << 20):
                os.remove(p)


def schritt_abschluss(mac=False):
    """mac = False: nur der Musterbetrieb (C1.11, wie bisher); mac = True: alle Läufe samt MAC (C1.16)"""
    pruef, KZ, fehlt = [], {}, []
    for n in ("_bau", "_sw") + (("_bau_mac", "_sw_mac") if mac else ()):
        p = os.path.join(ERG, n + ".json")
        if os.path.exists(p):
            pruef += [tuple(x) for x in json.load(open(p))["P"]]
        else:
            fehlt.append(n)
    laeufe = ALLE if mac else LAEUFE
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
    res = "NG_TB_RESULT c1 %s checks=%d failed=%d" % ("PASS" if nfail == 0 else "FAIL", len(pruef), nfail)
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    T = ["# ng/tb/c1 – zwei Kerne ng_core (Stand C1) mit hnap_ng im Musterbetrieb%s (NG_CFG.sw_en = 1, symtab_ng2)" % (
             " und mit der neuen MAC (ng/mac/src, TAP-Ersatz mit Rahmenbuch)" if mac else ""),
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     Schritte bau, sw, teil1, teil2%s von ng/tb/c1/Makefile (jeder für sich in hnap.slice, jeder unter "
         "600 s)" % (", bau_mac, sw_mac, teil3, werte3, teil4, werte4, teil5, werte5, abschluss_mac" if mac else ", abschluss"),
         "Werkzeuge:  %s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__),
         "Sollwerte:  ng/sim/rahmen_fest_rx.py (Stand C1: Pakete 0xA7 beider Seiten), ng/sim/steuer.py (Ringe), Musterbetrieb in Python "
         "nachgebaut (pl_c1_worte), CRC16 fpga/model/hnap_fxp/crc.py",
         "Ergebnis:   " + res, "", "Läufe (Treffer der lesbaren Worte je Bündelung AL1/AL2/AL3; DL/UL richtig/Prüfsumme falsch/"
         "Muster falsch/verloren; Fristen = Symbol beim Interrupt (UE) bzw. beim COMMIT):"]
    for L in laeufe:
        Z = KZ.get(L["name"], {})
        if L.get("scen") == "mac":
            T.append("  %-12s mac   %3d Unterrahmen%s  Anmeldungen (K, EK, TA) %s  DL gut/falsch/verloren %s  UL gut/falsch/"
                     "verloren/ohne Signal %s  Stufen DL/UL %s  Durchsatz %s  Rahmen dl/ul (gegeben, angekommen, fehlt) %s/%s  "
                     "Verlust (Zähler und Pakete F/S/A/D) %s  Laufzeit (µs mittel, max, COMMIT, Symbol) %s  [%.0f s]" % (
                         L["name"], L["max_sf"], " cps=390" if L.get("cps") == 390 else "", Z.get("anmeldungen", "-"),
                         Z.get("dl", "-"), Z.get("ul", "-"), Z.get("stufen", "-"), Z.get("durchsatz", "-"), Z.get("tap_dl", "-"),
                         Z.get("tap_ul", "-"), Z.get("verloren", "-"), Z.get("laufzeit", "-"), float(Z.get("sek", 0) or 0)))
            for z in Z.get("zeilen", []):
                T.append("      %s" % z[:1600])
            continue
        t = Z.get("treffer", {}).get("je_al", {})
        T.append("  %-12s %-5s %3d Unterrahmen%s  Treffer %s  DL %s  UL %s  Fristen %s  [%.0f s]" % (
            L["name"], L["muster"], L["max_sf"], " cps=390" if L.get("cps") == 390 else "",
            " ".join("AL%s %s/%s" % (a, v[0], v[1]) for a, v in sorted(t.items())), Z.get("dl", "-"), Z.get("ul", "-"),
            Z.get("fristen", "-"), float(Z.get("sek", 0) or 0)))
        for z in Z.get("zeilen", []):
            T.append("      %s" % z[:400])
    T += ["", "Fristen (Plan §1.3) je Lauf oben: dlc = DL-Symbol beim Interrupt Steuerbereich, bs_commit/ue_commit = Sendesymbol beim "
          "COMMIT, sw_fertig_takte = Takte von Ende DL 3 bis sw_fertig (negativ: Klasse KU, fertig vor dem Ende von DL 3), "
          "d0_auftrag = Annahme des Auftrags D0 in Abtastwerten nach seinem Referenzfenster (negativ = davor; Grenze +190), "
          "se_alter = Alter der SE-Fenster beim Ladeauftrag in Abtastwerten (Grenze 183). Nicht gemessen: Nr. 4 (Quittungston, C2).",
          ("MAC-Läufe (C1.16): Anmeldungen als (Unterrahmen K der BS, EK, TIMING_ADVANCE); Laufzeit = Messung der Software vom "
           "Interrupt bis zum COMMIT in simulierten µs (am Gerät CLOCK_MONOTONIC) und spätestes Sendesymbol beim COMMIT; Lauf "
           "verlust: Verlustpakete mit W5.verloren je Ursache Fenster/Stau/Auftrag/Dekoder (F/S/A/D) gegen CNT_VERLOREN_*; die "
           "Blöcke der MAC sind geweißt (ng/mac/src/ngm_pdu.c), CNT_TX_SAT ist in allen MAC-Läufen 0.") if mac else
          "Nicht Teil von C1.11 (Musterbetrieb): die MAC-Läufe von C1.16 (Schritte bau_mac, teil3 … teil5, abschluss_mac).",
          "", "Prüfpunkte:"]
    for k, name, ok, wert in pruef:
        T.append("  %-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", name, wert))
    T += ["", res]
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(T) + "\n")
    aufraeumen()
    print(res)
    return nfail


def main():
    for d in (B, LAUF, LOG, ERG):
        os.makedirs(d, exist_ok=True)
    a = sys.argv[1:]

    def zeige(P):
        for k, t, ok, w in P:
            print("%-3s %-4s %s | %s" % (k, "OK" if ok else "FAIL", t, w), flush=True)
        return sum(1 for p in P if not p[2])
    if not a:
        print(__doc__)
        return 2
    if a[0] == "--bau":
        return 1 if zeige(schritt_bau()) else 0
    if a[0] == "--sw":
        return 1 if zeige(schritt_sw()) else 0
    if a[0] in ("--lauf", "--werte", "--sim") and len(a) > 1:
        return 1 if zeige(schritt_lauf(a[1].split(","), a[0] == "--werte", a[0] == "--sim")) else 0
    if a[0] == "--abschluss":
        return 1 if schritt_abschluss() else 0
    if a[0] == "--bau-mac":
        return 1 if zeige(schritt_bau_mac()) else 0
    if a[0] == "--sw-mac":
        return 1 if zeige(schritt_sw_mac()) else 0
    if a[0] == "--abschluss-mac":
        return 1 if schritt_abschluss(mac=True) else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
