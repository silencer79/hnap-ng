#!/usr/bin/env python3
"""nachfuehrung_fest_messung.py – Messung der Nachführung über Unterrahmen in Festkomma (HNAP-NG, Meilenstein C4).

Modell: ng/sim/nachfuehrung_fest.py (Ablauf, Strecke, Dekoder) über ng/sim/schlitz_fest.py (Kopf „C4“). Messplan:
ng/fpga/c4_naht.md §13 (Teile A … G), einbau_plan_c.md §5.4 Zeile C4.2. Geschrieben und kurz geprobt in C4.1; den vollen
Lauf fährt C4.2 (Bauspur). Jeder Aufruf hängt seine Zeilen an ergebnis/nachfuehrung_fest.tsv an; „auswertung“ schreibt
daraus ergebnis/nachfuehrung_fest.txt. Es/N0 je Datenzelle wie leiter.txt; Schwelle = Es/N0 bei 1 % Fehlern.

Aufrufe (OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1):
  python3 nachfuehrung_fest_messung.py TEIL[,TEIL…] [--prozesse N] [--frist S] [--lauf K]
        TEIL = A … G (alle Unterteile) oder ein Unterteil (Liste unten, z. B. A.s0). N Prozesse (Vorgabe 3, höchstens 3
        nach einbau_plan_c.md §5.4; mit N = 1 rechnet der Aufruf ohne Prozessvorrat im eigenen Prozess). S = Rechenzeit
        des ganzen Aufrufs in Sekunden (Vorgabe 530): sie wird auf die Messpunkte verteilt, ein Punkt beginnt keinen
        Stapel mehr, der seine Frist überschritte, und nach S Sekunden beginnt kein Punkt mehr (er fehlt dann, der Aufruf
        meldet es). Mit der Vorgabe bleibt ein Aufruf unter 590 s (der längste Stapel dauert 52 s). K (Vorgabe 0) wählt neue
        Zufallsfolgen: Zeilen verschiedener Läufe werden in der Auswertung addiert, bei gleichem Lauf gilt die letzte.
  python3 nachfuehrung_fest_messung.py --probe       ein Prozess, unter 60 s: je Teil ein kleiner Punkt →
                                                     ergebnis/nachfuehrung_fest_probe.txt (nicht in die .tsv)
  python3 nachfuehrung_fest_messung.py --liste       Unterteile, Zahl der Punkte, Empfänger
  python3 nachfuehrung_fest_messung.py auswertung    ergebnis/nachfuehrung_fest.txt aus ergebnis/nachfuehrung_fest.tsv
  Umgebung: NACHF_TSV / NACHF_TXT leiten die beiden Dateien um (Probeläufe).

Teile (Empfänger eines Punkts rechnen immer auf DENSELBEN Strömen – gepaarter Vergleich; je Verbindung 14 Unterrahmen
bzw. Schlitze, gezählt ab dem 9.; Ablage je Verbindung gleichverteilt ±400 Hz am UE, ±100 Hz an der BS):
  A  Daten am ruhenden Kanal. A.s0, A.s2, A.s5, A.s10, A.s14: nur Datenschlitze auf dem Kontext (bs_folge, Abstand 1 –
     der Aufbau von schlitz_fest.txt Teil A „mit Vorwissen“), Empfänger ohne (kein Kontext), aus1/aus2/aus3 (Ablage
     nachgeführt, Kanal nicht gemittelt, sh_max 1/2/3), ein1/ein2/ein3 (mit Kanalmittelung). A.u0, A.u10: der Ablauf
     des UE (Steuerbereich und D0 auf einem Kontext), aus2/ein2; bei Stufe 0 auch das AL3-Wort.
     Bezug schlitz_fest.txt Teil A: ohne −0,35 / 2,85 / 16,50 / 23,53 dB, ein2 −1,91 / 2,05 / 15,92 / 22,84 dB
     (Stufen 0 / 2 / 10 / 14); Erwartung ± 0,1 dB.
  B  Steuerworte T3 mit Mittelung der SREF. B.al3: AL3 K0, AL2 K0, AL2 KU; B.al1: AL1 K0, KU (SE0), KT (SE2); je
     aus/ein; Kontext nur aus der SREF („sref“) und mit vier Datenschlitzen je Unterrahmen („d4“, nur K0). B.sb:
     Systemblock (Form 2) alle 8 Unterrahmen zwischen den Steuerbereichen, 3 gezählte je Verbindung.
     Bezug steuer_c3.txt Teil 3 (ohne Mittelung): AL3 K0 −1,59, AL2 K0 −0,07, Systemblock −2,40 dB.
  C  Schwund 30 und 90 Hz (steuer.SCHWUND, durchlaufend): C.s0 (Stufe 0 und AL3), C.s5, C.s10; aus1, aus2, ein1, ein2
     → Schwellen mitteln_ein_db / mitteln_aus_db der Regel RM1 und sh_max.
  D  BS mit Kontext je Nutzer, Stufe 0, Abstand 1, 2, 4, 8, 64 Unterrahmen: D.r ruhend, D.f30 Schwund 30 Hz; ohne,
     aus2, ein2. Erwartung für den Kontext allein (ohne − aus2) 0,60 dB (nachfuehrung.txt:6, A gegen f).
  E  Störungen vor dem 17. von 24 Unterrahmen: Zeitschritt 1/8, 2/8, 8/8, Pegelschritt +1, +3, −3 dB (Signal) und
     +3 dB (Verstärkung des Empfängers), Frequenzschritt 30 und 100 Hz, dazu „nichts“; Empfänger aus, ein, ein+hg
     (hg_neu zum Ereignis), ein+w4 (Wächter 4 Achtel). Fehler je Unterrahmen nach dem Ereignis (@+0 … @+7) und davor
     (@vor: Unterrahmen 13 … 16). E.s0: Stufe 0 und AL3 bei −1,5 dB; E.s10: Stufe 10 bei 16,5 dB.
  F  Zweite Rauschsumme: Mittel(PUS)/Mittel(PU) und Streuung, weißes Rauschen und mit dem Buckel BUCKEL_LP3, ohne und
     mit Referenzsignal (0 … 30 dB), mit Vorwissen (n = 1, kein Mischen) und im Anfangsschlitz (n = 0).
  G  Zeitlagewächter am UE (nur Steuerbereich): G.fa Fehlauslösungen je Schlitz gegen Es/N0 für tau_sprung 3, 4, 6, 8,
     12, 15; G.erk Erkennung eines Sprungs um ±8 Achtel im selben Schlitz; G.preis Stufe 0 und AL3 mit Mittelung und
     Wächter 0 / 3 / 4 / 6 / 15 (was die Fehlauslösungen kosten). Dazu als Vorschlag (NICHT Teil der Rechenvorschrift,
     Funktion halbband): Zeitlage des neuen Kanals gegen das Kanalmittel aus den zwei Bandhälften, Schwellen 3, 4, 6
     Achtel („H3“, „H4“, „H6“) – siehe Befund im Kopf von nachfuehrung_fest.py.

Zeilen der .tsv: teil, fall, empf, groesse (block | wort | sb | block@+d … | falsch | erkannt | PUS/PU …), es_db,
n (Zahl der Blöcke, Worte, Schlitze, Referenzen), k (Fehler bzw. Auslösungen), wert (Hilfsgröße: Restablage des
Frequenzworts in Hz effektiv, Verhältnis, Streuung), lauf, zeit_s.

Laufzeit und Speicher für C4.2 (gemessen in C4.1 am 2026-11-29 mit einzelnen Stapeln in einem Prozess, auf den Stapel
zu 200 Verbindungen umgerechnet; die Frist begrenzt jeden Aufruf, die Zahlen sagen, wie viel Statistik er sammelt):
  Unterteil  Punkte  Dauer eines Stapels            ergibt je Punkt und Empfänger bei 3 Prozessen und 530 s (rund)
  A.s0          7    9 … 20 s (1200 Blöcke)         18 000 Blöcke
  A.s2          5    wie A.s0 … A.s5 (nicht gemessen)
  A.s5          5    17 … 37 s                      14 000 Blöcke
  A.s10         5    zwischen A.s5 und A.s14 (nicht gemessen)
  A.s14         5    20 … 52 s                      10 000 Blöcke
  A.u0, A.u10   7+5  4 … 7 s (Stufe 0)              in einem Aufruf über 20 000 Blöcke
  B.al3        20    sref 2,4 s, d4 12 s            sref 40 000, d4 8 000 Worte
  B.al1        14    sref 2,4 s, d4 6,4 s           mit B.sb in einem Aufruf: sref 40 000, d4 16 000 Worte
  B.sb          5    2,6 s (600 Systemblöcke)       19 000 Systemblöcke
  C.s0         22    8 … 17 s                       6 000 … 10 000 Blöcke und Worte
  C.s5         22    (nicht gemessen, wie C.s0 … C.s10)
  C.s10        24    rund 19 s                      4 000 Blöcke
  D.r          35    5,5 … 12,5 s                   5 000 … 10 000 Blöcke
  D.f30        30    5 … 9,5 s                      7 000 … 12 000 Blöcke
  E.s0         10    15 s (200 je Unterrahmen-Lage) 2 000 je Lage
  E.s10         7    (nicht gemessen, rund 30 s)    1 000 je Lage
  F            20    unter 1 s je Punkt (4 000 Referenzen)
  G.fa, G.erk  10+14 2 s (1800 Schlitze / 200 Sprünge)   mit F in einem Aufruf: 30 000 Schlitze, 3 600 Sprünge
  G.preis       3    17 … 24 s                      30 000 Blöcke
  Speicher: ein Prozess 107 … 117 MB (gemessen am größten Stapel: A.s14 und E.s0 mit 200 Verbindungen), drei Prozesse
  also unter 0,4 GB. Die Kurzprobe (--probe, Stapel 100) braucht 40 s und 111 … 114 MB.
Voller Lauf für C4.2 – 17 Aufrufe nacheinander, jeder unter 590 s (zusammen rund 2,6 h), danach die Auswertung:
  for t in A.s0 A.s2 A.s5 A.s10 A.s14 A.u0,A.u10 B.al3 B.al1,B.sb C.s0 C.s5 C.s10 D.r D.f30 E.s0 E.s10 F,G.fa,G.erk G.preis; do
      OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python3 nachfuehrung_fest_messung.py $t --prozesse 3 --frist 530
  done
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python3 nachfuehrung_fest_messung.py auswertung
  (schwere Läufe nach den Rechnerregeln in die Slice: systemd-run --user --scope --quiet --collect --slice=hnap.slice -- …)
Übersicht in 7 Aufrufen (A B C D E F G je einmal, je unter 590 s): reicht für ± 0,3 dB, in Teil A an den Stufen 10 und 14
nur ein Stapel je Punkt. Mehr Statistik: dieselben Aufrufe mit --lauf 1, --lauf 2 … wiederholen.
"""
import os
import sys
import time
import zlib

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import nachfuehrung_fest as nf                    # noqa: E402
import schlitz_fest as sf                         # noqa: E402

TSV = os.environ.get("NACHF_TSV", os.path.join(HIER, "ergebnis", "nachfuehrung_fest.tsv"))
TXT = os.environ.get("NACHF_TXT", os.path.join(HIER, "ergebnis", "nachfuehrung_fest.txt"))
PROBE = os.path.join(HIER, "ergebnis", "nachfuehrung_fest_probe.txt")
KOPF = "teil\tfall\tempf\tgroesse\tes_db\tn\tk\twert\tlauf\tzeit_s\n"
FRIST = 530.0                                     # s je Aufruf (längster Stapel 52 s: der Aufruf bleibt unter 590 s)
PROZESSE = 3
STAPEL = 200                                      # Verbindungen je Stapel
T_F, AB = 14, 8                                   # Unterrahmen bzw. Schlitze je Verbindung; gezählt ab dem 9.
T_E, T_EREIGNIS = 24, 16                          # Teil E: Unterrahmen je Verbindung, Ereignis vor dem 17.
CFO_UE, CFO_BS = 400.0, 100.0                     # Ablage je Verbindung gleichverteilt ± diesen Wert (Hz)
ZIEL_K = 200                                      # ein Punkt endet, wenn jeder Empfänger so viele Fehler hat
MAX_N = 60000                                     # … oder so viele Blöcke
TAU_SPRUNG_G = (3, 4, 6, 8, 12, 15)
H_SCHWELLEN = (3, 4, 6)
FELD = {"block": "blockfehler", "wort": "wortfehler", "sb": "sbfehler"}

E_A = (("ohne", dict(ktx=0)), ("aus1", dict(mitteln=0, sh_max=1)), ("aus2", dict(mitteln=0, sh_max=2)),
       ("aus3", dict(mitteln=0, sh_max=3)), ("ein1", dict(mitteln=1, sh_max=1)), ("ein2", dict(mitteln=1, sh_max=2)),
       ("ein3", dict(mitteln=1, sh_max=3)))
E_2 = (("aus2", dict(mitteln=0, sh_max=2)), ("ein2", dict(mitteln=1, sh_max=2)))
E_C = (("aus1", dict(mitteln=0, sh_max=1)), ("aus2", dict(mitteln=0, sh_max=2)), ("ein1", dict(mitteln=1, sh_max=1)),
       ("ein2", dict(mitteln=1, sh_max=2)))
E_D = (("ohne", dict(ktx=0)), ("aus2", dict(mitteln=0, sh_max=2)), ("ein2", dict(mitteln=1, sh_max=2)))
E_E = (("aus", dict(mitteln=0)), ("ein", dict(mitteln=1)), ("ein+hg", dict(mitteln=1, befehle={T_EREIGNIS: dict(hg_neu=1)})),
       ("ein+w4", dict(mitteln=1, tau_sprung=4)))
E_G = (("aus", dict(mitteln=0)),) + tuple(("ein w%d" % w, dict(mitteln=1, tau_sprung=w)) for w in (0, 3, 4, 6, 15))
EREIGNISSE_E = (("nichts", {}), ("zeit1", dict(versatz8=1)), ("zeit2", dict(versatz8=2)), ("zeit8", dict(versatz8=8)),
                ("pegel+1", dict(pegel_db=1.0)), ("pegel+3", dict(pegel_db=3.0)), ("pegel-3", dict(pegel_db=-3.0)),
                ("agc+3", dict(agc_db=3.0)), ("freq30", dict(cfo_hz=30.0)), ("freq100", dict(cfo_hz=100.0)))
TEILE = {"A": ("A.s0", "A.s2", "A.s5", "A.s10", "A.s14", "A.u0", "A.u10"), "B": ("B.al3", "B.al1", "B.sb"),
         "C": ("C.s0", "C.s5", "C.s10"), "D": ("D.r", "D.f30"), "E": ("E.s0", "E.s10"), "F": ("F",),
         "G": ("G.fa", "G.erk", "G.preis")}
# Bezugswerte (1-%-Schwellen in dB) mit Fundstelle, nur für den Text der Auswertung
BEZUG_A = {0: (-0.35, -1.91), 2: (2.85, 2.05), 10: (16.50, 15.92), 14: (23.53, 22.84)}     # schlitz_fest.txt Teil A (F, Fnk)
BEZUG_B = {"AL3 K0": -1.59, "AL2 K0": -0.07, "sb": -2.40}                                  # steuer_c3.txt:68, :74, :86


def _es(a, b, d):
    return [round(float(x), 2) for x in np.arange(a, b + d / 2.0, d)]


ES_A = {0: _es(-2.5, 0.5, 0.5), 2: _es(1.0, 3.0, 0.5), 5: _es(6.0, 8.0, 0.5), 10: _es(15.0, 17.0, 0.5),
        14: _es(22.0, 24.0, 0.5)}
ES_C = {0: _es(0.0, 10.0, 1.0), 5: _es(8.0, 18.0, 1.0), 10: _es(17.0, 28.0, 1.0)}


def _rng(*schluessel):
    return np.random.default_rng(zlib.crc32(repr(schluessel).encode()))


def _mit(empf, **mehr):
    return [(l, dict(s, **mehr)) for l, s in empf]


# ---------------------------------------------------------------------------------------------------- Messpunkte
def auftraege(name):
    """Unterteil → Liste der Messpunkte (dicts aus einfachen Werten; Frist, Lauf und Stapelgröße setzt main)"""
    def folge(teil, fall, art, es, empf, groessen, kanal, plan=None, abstand=1, T=T_F, ab=AB):
        return dict(fn="folge", teil=teil, fall=fall, art=art, es=es, empf=empf, groessen=groessen, kanal=kanal,
                    plan=plan, abstand=abstand, T=T, ab=ab)

    if name.startswith("A.s"):
        nr = int(name[3:])
        return [folge("A", "bs s%d" % nr, "bs", es, _mit(E_A, stufe=nr), ("block",), dict(cfo_streu_hz=CFO_UE))
                for es in ES_A[nr]]
    if name.startswith("A.u"):
        nr = int(name[3:])
        return [folge("A", "ue s%d" % nr, "ue", es, _mit(E_2, stufe=nr), ("block", "wort") if nr == 0 else ("block",),
                      dict(cfo_streu_hz=CFO_UE), plan=[(0,)]) for es in ES_A[nr]]
    if name in ("B.al3", "B.al1"):
        zeilen = (("AL3", "K0"), ("AL2", "K0"), ("AL2", "KU")) if name == "B.al3" else (("AL1", "K0"), ("AL1", "KU"), ("AL1", "KT"))
        esl = _es(-3.5, 1.0, 0.5) if name == "B.al3" else _es(1.0, 4.0, 0.5)
        aus = []
        for pn, plan in (("sref", [()]), ("d4", [(0, 1, 2, 3)])):
            empf = [("%s %s %s" % (bu, kl, e), dict(buendelung=bu, klasse=kl, mitteln=m, dek_daten=0))
                    for bu, kl in zeilen if pn == "sref" or kl == "K0" for e, m in (("aus", 0), ("ein", 1))]
            aus += [folge("B", "%s %s" % (name[2:], pn), "ue", es, empf, ("wort",), dict(cfo_streu_hz=CFO_UE), plan=plan)
                    for es in esl]
        return aus
    if name == "B.sb":
        return [folge("B", "sb sref", "ue", es, list(E_2), ("sb",), dict(cfo_streu_hz=CFO_UE), plan=[("SB",)] + [()] * 7,
                      T=25, ab=8) for es in _es(-3.5, -1.5, 0.5)]
    if name.startswith("C.s"):
        nr = int(name[3:])
        return [folge("C", "s%d f%d" % (nr, fs), "ue", es, _mit(E_C, stufe=nr), ("block", "wort") if nr == 0 else ("block",),
                      dict(cfo_streu_hz=CFO_UE, schwund_hz=float(fs)), plan=[(0,)]) for fs in (30, 90) for es in ES_C[nr]]
    if name in ("D.r", "D.f30"):
        fs, esl = (0.0, ES_A[0]) if name == "D.r" else (30.0, _es(3.0, 8.0, 1.0))
        return [folge("D", "ab%d %s" % (ab, "ruhend" if name == "D.r" else "f30"), "bs", es, _mit(E_D, stufe=0), ("block",),
                      dict(cfo_streu_hz=CFO_BS, schwund_hz=fs), abstand=ab) for ab in (1, 2, 4, 8, 64) for es in esl]
    if name in ("E.s0", "E.s10"):
        nr, es = (0, -1.5) if name == "E.s0" else (10, 16.5)
        wahl = [e for e in EREIGNISSE_E if nr == 0 or e[0] in ("nichts", "zeit1", "zeit2", "zeit8", "pegel+1", "pegel+3", "freq100")]
        return [dict(fn="stoerung", teil="E", fall="s%d %s" % (nr, en), es=es, stufe=nr, ereignis=ev,
                     groessen=("block", "wort") if nr == 0 else ("block",)) for en, ev in wahl]
    if name == "F":
        return [dict(fn="pus", teil="F", fall="%s %s %s" % ("buckel" if bk else "weiss", "n1" if vw else "n0",
                                                           "ohne Signal" if sig is None else "Signal"),
                     es=0.0 if sig is None else sig, buckel=bk, signal=sig is not None, vorw=vw)
                for sig in (None, 0.0, 10.0, 20.0, 30.0) for bk in (0, 1) for vw in (1, 0)]
    if name == "G.fa":
        return [dict(fn="waechter", teil="G", fall="fa", es=es, sprung=0)
                for es in (-4.0, -2.0, 0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 15.0, 20.0)]
    if name == "G.erk":
        return [dict(fn="waechter", teil="G", fall="erk%+d" % d, es=es, sprung=d) for d in (8, -8)
                for es in (-2.0, 0.0, 2.0, 4.0, 6.0, 8.0, 10.0)]
    if name == "G.preis":
        return [folge("G", "preis", "ue", es, list(E_G), ("block", "wort"), dict(cfo_streu_hz=CFO_UE), plan=[(0,)])
                for es in (-2.0, -1.5, -1.0)]
    raise SystemExit("unbekannter Teil %s (Teile: %s)" % (name, ", ".join(n for t in TEILE.values() for n in t)))


def _zeile(a, empf, groesse, n, k, wert, zeit):
    return "%s\t%s\t%s\t%s\t%.2f\t%d\t%d\t%.6g\t%d\t%.0f\n" % (a["teil"], a["fall"], empf, groesse, a["es"], n, k, wert,
                                                                 a["lauf"], zeit)


class _Uhr:
    """Frist eines Punkts: kein neuer Stapel, wenn er die Frist des Punkts oder das Ende des Aufrufs überschritte"""

    def __init__(self, a):
        self.t0, self.frist, self.ende, self.stapel = time.time(), a["frist"], a["ende"], 0

    def weiter(self):
        jetzt = time.time()
        if self.stapel == 0:
            return jetzt < self.ende
        je = (jetzt - self.t0) / self.stapel
        return jetzt - self.t0 + je <= self.frist and jetzt + je <= self.ende

    def zeit(self):
        return time.time() - self.t0


def punkt_folge(a):
    """Teile A, B, C, D und G.preis: Fehlerzahlen der Empfänger eines Punkts auf denselben Strömen"""
    uhr = _Uhr(a)
    emp, B, ab = a["empf"], a["stapel"], a["ab"]
    z = {(l, g): [0, 0] for l, _ in emp for g in a["groessen"]}
    rest = {l: [0.0, 0] for l, _ in emp}
    while uhr.weiter():
        rng = _rng(a["teil"], a["fall"], a["es"], a["lauf"], uhr.stapel)
        sch = [dict(s, dek_ab=ab) for _, s in emp]
        if a["art"] == "ue":
            R = nf.ue_folge(rng, B, a["es"], a["T"], a["plan"], a["kanal"], sch)
        else:
            R = nf.bs_folge(rng, B, a["es"], a["T"], a["abstand"], a["kanal"], sch)
        for (l, _), r in zip(emp, R):
            for g in a["groessen"]:
                f = r[FELD[g]][ab:]
                z[(l, g)][0] += int((f >= 0).sum())
                z[(l, g)][1] += int((f == 1).sum())
            if a["art"] == "ue":                                            # Frequenzwort der Aufträge gegen die wahre Ablage
                d = (sf.ablage_hz(r["dtheta"][ab:]) - r["cfo_hz"][ab:, None, :])[r["da"][ab:]]
            else:
                d = sf.ablage_hz(r["dtheta"][ab:]) - r["cfo_hz"][ab:]
            rest[l][0] += float((d ** 2).sum())
            rest[l][1] += d.size
        uhr.stapel += 1
        if min(v[0] for v in z.values()) >= a["max_n"] or min(v[1] for v in z.values()) >= ZIEL_K:
            break
    zeit = uhr.zeit()
    return [_zeile(a, l, g, n, k, np.sqrt(rest[l][0] / max(rest[l][1], 1)), zeit) for (l, g), (n, k) in z.items() if n]


def punkt_stoerung(a):
    """Teil E: Fehler je Unterrahmen vor (@vor) und nach (@+0 … ) einem Ereignis der Strecke, vier Empfänger"""
    uhr = _Uhr(a)
    B, t0 = a["stapel"], T_EREIGNIS
    emp = _mit(E_E, stufe=a["stufe"], dek_ab=t0 - 4)
    lagen = ["vor"] + ["%+d" % d for d in range(T_E - t0)]
    z = {(l, g, w): [0, 0] for l, _ in emp for g in a["groessen"] for w in lagen}
    while uhr.weiter():
        rng = _rng(a["teil"], a["fall"], a["es"], a["lauf"], uhr.stapel)
        R = nf.ue_folge(rng, B, a["es"], T_E, [(0,)], dict(cfo_streu_hz=CFO_UE), [s for _, s in emp],
                        {t0: a["ereignis"]} if a["ereignis"] else None)
        for (l, _), r in zip(emp, R):
            for g in a["groessen"]:
                f = r[FELD[g]] if g == "wort" else r[FELD[g]][:, 0]
                for w in lagen:
                    teil = f[t0 - 4:t0] if w == "vor" else f[t0 + int(w)]
                    z[(l, g, w)][0] += int((teil >= 0).sum())
                    z[(l, g, w)][1] += int((teil == 1).sum())
        uhr.stapel += 1
        if min(v[0] for v in z.values()) >= a["max_n"]:
            break
    zeit = uhr.zeit()
    return [_zeile(a, l, "%s@%s" % (g, w), n, k, 0.0, zeit) for (l, g, w), (n, k) in z.items() if n]


def punkt_pus(a):
    """Teil F: Mittel(PUS)/Mittel(PU) und Streuung der beiden Summen über einzelne Referenzen"""
    t0 = time.time()
    if time.time() >= a["ende"]:
        return []
    B = 20 * a["stapel"]
    P = nf.pus_probe(_rng(a["teil"], a["fall"], a["es"], a["lauf"]), B, a["es"], buckel=bool(a["buckel"]),
                     signal=a["signal"], cfo_hz=0.0, vorwissen=bool(a["vorw"]))
    pu, pus = P["PU"].astype(np.float64), P["PUS"].astype(np.float64)
    zeit = time.time() - t0
    return [_zeile(a, "-", "PUS/PU", B, 0, pus.mean() / pu.mean(), zeit),
            _zeile(a, "-", "streu PU", B, 0, pu.std() / pu.mean(), zeit),
            _zeile(a, "-", "streu PUS", B, 0, pus.std() / pus.mean(), zeit)]


def halbband(Z, ktx):
    """VORSCHLAG, nicht Teil der Rechenvorschrift (Gleitkomma): Zeitlage des neuen Kanals Hg gegen das Kanalmittel hg
    des Kontexts aus den zwei Bandhälften. S− = Σ_{j=0…10} Hg_j·conj(hg_j) (Träger −22 … −2), S+ = Σ_{j=11…21} (+2 … +22);
    w = arg(S+·conj(S−)); die Schwerpunkte der Hälften liegen 24 Träger auseinander, ein Versatz um d Achtel dreht w um
    −2π·24·d/512. → geschätzter Versatz in Achteln (B,), 0 ohne Kanalmittel (m = 0). Eindeutig bis ±10,7 Achtel."""
    p = (Z["Hg_r"] + 1j * Z["Hg_i"]) * (ktx.hgr - 1j * ktx.hgi)
    h = sf.NG // 2
    w = np.angle(p[:, h:].sum(1) * np.conj(p[:, :h].sum(1)))
    return np.where(ktx.m > 0, -w * 512.0 / (2 * np.pi * 24.0), 0.0)


def punkt_waechter(a):
    """Teil G: Auslösungen des Wächters je Schlitz (sprung = 0: alle sind Fehlauslösungen; sonst Erkennung des
    Sprungs im selben Schlitz) für mehrere tau_sprung, dazu der Vorschlag halbband mit den Schwellen H_SCHWELLEN"""
    uhr = _Uhr(a)
    B, T, ts = a["stapel"], 10, 8
    emp = [("w%d" % w, dict(mitteln=1, tau_sprung=w, dek_ab=99)) for w in TAU_SPRUNG_G]
    emp.append(("H", dict(mitteln=1, tau_sprung=0, dek_ab=99, sonde=halbband)))
    namen = [l for l, _ in emp[:-1]] + ["H%d" % h for h in H_SCHWELLEN]
    z = {l: [0, 0] for l in namen}
    streu = [0.0, 0.0, 0]
    gr = "erkannt" if a["sprung"] else "falsch"
    while uhr.weiter():
        rng = _rng(a["teil"], a["fall"], a["es"], a["lauf"], uhr.stapel)
        R = nf.ue_folge(rng, B, a["es"], T, [()], dict(cfo_streu_hz=CFO_UE), [s for _, s in emp],
                        {ts: dict(versatz8=a["sprung"])} if a["sprung"] else None)
        wahl = slice(ts, ts + 1) if a["sprung"] else slice(1, None)
        for (l, _), r in zip(emp[:-1], R[:-1]):
            f = r["sprung"][wahl, 0]
            z[l][0] += f.size
            z[l][1] += int((f != 0).sum())
        h = R[-1]["sonde"][wahl, 0]
        for hs in H_SCHWELLEN:
            z["H%d" % hs][0] += h.size
            z["H%d" % hs][1] += int((np.abs(h) >= hs).sum())
        streu[0] += float(R[0]["tau8"][1:ts, 0].var()) * B
        streu[1] += float(R[-1]["sonde"][1:ts, 0].var()) * B
        streu[2] += B
        uhr.stapel += 1
        if min(v[0] for v in z.values()) >= a["max_n"]:
            break
    zeit = uhr.zeit()
    if not streu[2]:
        return []
    return [_zeile(a, l, gr, n, k, np.sqrt(streu[1 if l[0] == "H" else 0] / streu[2]), zeit) for l, (n, k) in z.items()]


PUNKT = {"folge": punkt_folge, "stoerung": punkt_stoerung, "pus": punkt_pus, "waechter": punkt_waechter}


def punkt(a):
    return PUNKT[a["fn"]](a)


# ---------------------------------------------------------------------------------------------------- Auswertung
def lies(pfad=None):
    """→ dict (teil, fall, empf, groesse, es) → [n, k, Σ wert·n]; bei gleichem Lauf gilt die letzte Zeile, verschiedene
    Läufe werden addiert"""
    roh = {}
    pfad = pfad or TSV
    if os.path.exists(pfad):
        for s in open(pfad, encoding="utf-8").read().splitlines()[1:]:
            f = s.split("\t")
            if len(f) != 10 or f[0] == "teil":
                continue
            roh[(f[0], f[1], f[2], f[3], float(f[4]), int(f[8]))] = (int(f[5]), int(f[6]), float(f[7]))
    d = {}
    for (teil, fall, empf, gr, es, _), (n, k, w) in roh.items():
        p = d.setdefault((teil, fall, empf, gr, es), [0, 0, 0.0])
        p[0] += n
        p[1] += k
        p[2] += w * n
    return d


def kurve(d, teil, fall, empf, gr):
    return sorted((es, v[0], v[1]) for (t, f, e, g, es), v in d.items() if (t, f, e, g) == (teil, fall, empf, gr))


def schwelle(pkt, ziel=0.01):
    """Es/N0 beim Schnitt mit ziel (linear in log10 der Rate zwischen den einschließenden Punkten) und die grobe
    Unsicherheit aus der Fehlerzahl dieser Punkte; (None, None), wenn nicht eingeschlossen"""
    for (e0, n0, k0), (e1, n1, k1) in zip(pkt, pkt[1:]):
        r0, r1 = max(k0, 0.5) / n0, max(k1, 0.5) / n1
        if r0 >= ziel > r1:
            st_ = (np.log10(r0) - np.log10(r1)) / (e1 - e0)
            s = e0 + (np.log10(r0) - np.log10(ziel)) / st_
            return s, np.sqrt(1.0 / max(k0, 1) + 1.0 / max(k1, 1)) / 2 / np.log(10) / st_
    return None, None


def _namen(d, teil, gr=None, stelle=1):
    """Fälle (stelle 1) bzw. Empfänger (2) eines Teils in der Reihenfolge der Datei"""
    aus = []
    for k in d:
        if k[0] == teil and (gr is None or k[3] == gr) and k[stelle] not in aus:
            aus.append(k[stelle])
    return aus


def _tafel_schwellen(p, d, teil, gr, faelle=None):
    """Tabelle der 1-%-Schwellen: Zeilen = Fälle, Spalten = Empfänger; darunter die Messpunkte"""
    faelle = [f for f in (faelle or _namen(d, teil, gr)) if any(k[:2] == (teil, f) and k[3] == gr for k in d)]
    if not faelle:
        p("  (keine Zeilen)")
        return {}
    empf = []
    for f in faelle:
        for e in [k[2] for k in d if k[:2] == (teil, f) and k[3] == gr]:
            if e not in empf:
                empf.append(e)
    br = max(8, max(len(e) for e in empf) + 1)
    p("  %-14s|%s" % ("Fall", "".join("%*s" % (br, e) for e in empf)))
    aus = {}
    for f in faelle:
        zl = []
        for e in empf:
            s, u = schwelle(kurve(d, teil, f, e, gr))
            aus[(f, e)] = s
            zl.append("%*s" % (br, "–" if s is None else "%.2f" % s))
        p("  %-14s|%s" % (f, "".join(zl)))
    p("  Messpunkte (Es/N0: Fehler/Zahl; ± der Schwelle in Klammern):")
    for f in faelle:
        for e in empf:
            pkt = kurve(d, teil, f, e, gr)
            if pkt:
                s, u = schwelle(pkt)
                p("    %-12s %-12s%s %s" % (f, e, "" if u is None else " (±%.2f)" % u,
                                           "  ".join("%+.1f:%d/%d" % (es, k, n) for es, n, k in pkt)))
    return aus


def _diff(p, sw, text, paare):
    """Zeile mit Differenzen von Schwellen: paare = [(Fall, Empfänger a, Empfänger b)] oder [(Fall, a, b, Name)] → a − b;
    Paare, zu denen es keine Messpunkte gibt, entfallen"""
    teile = []
    for paar in paare:
        f, ea, eb = paar[:3]
        if (f, ea) not in sw or (f, eb) not in sw:
            continue
        a, b = sw[(f, ea)], sw[(f, eb)]
        teile.append("%s %s" % (paar[3] if len(paar) > 3 else f, "–" if a is None or b is None else "%+.2f" % (a - b)))
    if teile:
        p("  %s: %s" % (text, "; ".join(teile)))


def _tafel_raten(p, d, teil, faelle, gr_liste, empf=None, breit=13):
    """Tabelle von Raten k/n in Prozent: je Fall Zeilen = Größen, Spalten = Empfänger (ein Es/N0 je Fall)"""
    for f in faelle:
        el = empf or [e for e in _namen(d, teil, None, 2) if any(k[:3] == (teil, f, e) for k in d)]
        esl = sorted({k[4] for k in d if k[:2] == (teil, f)})
        for es in esl:
            p("  %s bei %+.1f dB%s" % (f, es, "".join("%*s" % (breit, e) for e in el)))
            for g in gr_liste:
                zl = []
                for e in el:
                    v = d.get((teil, f, e, g, es))
                    zl.append("%*s" % (breit, "–" if not v or not v[0] else "%.2f%% /%d" % (100.0 * v[1] / v[0], v[0])))
                if any(z.strip() != "–" for z in zl):
                    p("    %-16s%s" % (g, "".join(zl)))


def auswertung(pfad=None, ziel=None):
    d = lies(pfad)
    aus = []

    def p(s=""):
        aus.append(s)

    p("Nachführung über Unterrahmen in Festkomma (ng/sim/nachfuehrung_fest.py über schlitz_fest.py Kopf „C4“) – Messung")
    p("ng/sim/nachfuehrung_fest_messung.py, Rohdaten %s. Schwelle = Es/N0 bei 1 %% Fehlern (linear in log10 zwischen"
      % os.path.basename(pfad or TSV))
    p("den einschließenden Punkten), – = nicht eingeschlossen oder nicht gemessen. Empfänger eines Falls rechnen auf")
    p("denselben Strömen. ohne = kein Kontext (Stand C3 der BS); aus<s> = Ablage nachgeführt, Kanal nicht gemittelt,")
    p("sh_max s; ein<s> = mit Kanalmittelung. Zeilen der Datei nach dem Zusammenfassen der Läufe: %d." % len(d))
    p()
    p("=" * 110)
    p("TEIL A – Daten am ruhenden Kanal, Blockfehler. „bs s<Stufe>“: nur Datenschlitze auf dem Kontext (Aufbau wie")
    p("  schlitz_fest.txt Teil A „mit Vorwissen“); „ue s<Stufe>“: Steuerbereich und D0 je Unterrahmen auf einem Kontext.")
    sw = _tafel_schwellen(p, d, "A", "block")
    _diff(p, sw, "Gewinn des Kontexts allein (ohne − aus2)", [("bs s%d" % n, "ohne", "aus2") for n in (0, 2, 5, 10, 14)])
    _diff(p, sw, "Gewinn der Kanalmittelung (aus2 − ein2)", [(f, "aus2", "ein2") for f in _namen(d, "A", "block")])
    _diff(p, sw, "sh_max 1 statt 2 mit Mittelung (ein1 − ein2)", [("bs s%d" % n, "ein1", "ein2") for n in (0, 2, 5, 10, 14)])
    _diff(p, sw, "sh_max 3 statt 2 mit Mittelung (ein3 − ein2)", [("bs s%d" % n, "ein3", "ein2") for n in (0, 2, 5, 10, 14)])
    for n, (b0, b1) in sorted(BEZUG_A.items()):
        if ("bs s%d" % n, "ohne") not in sw:
            continue
        a0, a1 = sw.get(("bs s%d" % n, "ohne")), sw.get(("bs s%d" % n, "ein2"))
        p("  Bezug schlitz_fest.txt Teil A, Stufe %2d: ohne %+.2f (hier %s), mit Mittelung %+.2f (hier %s)" % (
            n, b0, "–" if a0 is None else "%+.2f, Abstand %+.2f" % (a0, a0 - b0), b1,
            "–" if a1 is None else "%+.2f, Abstand %+.2f" % (a1, a1 - b1)))
    if any(k[0] == "A" and k[3] == "wort" for k in d):
        p("  AL3-Wort im Ablauf „ue s0“ (Klasse K0, derselbe Kontext wie D0), Wortfehler:")
        _tafel_schwellen(p, d, "A", "wort")
    p()
    p("=" * 110)
    p("TEIL B – Steuerworte T3 und Systemblock mit Mittelung der SREF, Wort- bzw. Blockfehler. „sref“: Kontext nur aus")
    p("  dem Steuerbereich; „d4“: dazu vier Datenschlitze je Unterrahmen (nur Klasse K0).")
    sw = {}
    for gruppe in ("al3", "al1"):
        sw.update(_tafel_schwellen(p, d, "B", "wort", [f for f in _namen(d, "B", "wort") if f.startswith(gruppe)]))
    _diff(p, sw, "Gewinn der Mittelung (aus − ein)",
          [(f, e[:-3] + "aus", e, "%s %s" % (f, e[:-4])) for f in _namen(d, "B", "wort") for e in _namen(d, "B", "wort", 2)
           if e.endswith("ein")])
    for name, b in (("AL3 K0", BEZUG_B["AL3 K0"]), ("AL2 K0", BEZUG_B["AL2 K0"])):
        a = sw.get(("al3 sref", name + " aus"))
        p("  Bezug steuer_c3.txt Teil 3 (ohne Mittelung), %s: %+.2f (hier %s)" % (
            name, b, "–" if a is None else "%+.2f, Abstand %+.2f" % (a, a - b)))
    sb = _tafel_schwellen(p, d, "B", "sb")
    _diff(p, sb, "Systemblock, Gewinn der Mittelung (aus2 − ein2)", [("sb sref", "aus2", "ein2")])
    a = sb.get(("sb sref", "aus2"))
    p("  Bezug steuer_c3.txt (Systemblock iin): %+.2f (hier %s)" % (BEZUG_B["sb"], "–" if a is None else "%+.2f" % a))
    a3 = sw.get(("al3 sref", "AL3 K0 ein"))
    s0 = schwelle(kurve(d, "A", "bs s0", "ein2", "block"))[0]
    p("  Prüfpunkt C4.2: Schwelle AL3 mit Mittelung (%s) nicht über der von Stufe 0 mit Mittelung (%s; Bezug −1,91)" % (
        "–" if a3 is None else "%+.2f" % a3, "–" if s0 is None else "%+.2f" % s0))
    p()
    p("=" * 110)
    p("TEIL C – Schwund 30 / 90 Hz (durchlaufend), Ablauf des UE mit D0; „s<Stufe> f<Hz>“. Blockfehler:")
    sw = _tafel_schwellen(p, d, "C", "block")
    _diff(p, sw, "Mittelung mit sh_max 2 (aus2 − ein2; positiv = Mittelung hilft)", [(f, "aus2", "ein2") for f in _namen(d, "C", "block")])
    _diff(p, sw, "Mittelung mit sh_max 1 (aus1 − ein1)", [(f, "aus1", "ein1") for f in _namen(d, "C", "block")])
    if any(k[0] == "C" and k[3] == "wort" for k in d):
        p("  AL3-Wort (Klasse K0) im selben Ablauf, Wortfehler:")
        sw = _tafel_schwellen(p, d, "C", "wort")
        _diff(p, sw, "Mittelung mit sh_max 2 (aus2 − ein2)", [(f, "aus2", "ein2") for f in _namen(d, "C", "wort")])
    p("  Für RM1 (C4-Naht §10): die Mittelung lohnt, wo aus − ein positiv ist; Vorgabe der Naht ein unter +8 dB, aus über")
    p("  +10 dB. Auf einer Strecke mit diesem Schwund gilt die Zeile ihrer Schwundfrequenz.")
    p()
    p("=" * 110)
    p("TEIL D – BS, Stufe 0, ein UL-Schlitz alle „ab<n>“ Unterrahmen (17 ms), ruhend und mit Schwund 30 Hz. Blockfehler:")
    sw = _tafel_schwellen(p, d, "D", "block")
    _diff(p, sw, "Gewinn des Kontexts allein (ohne − aus2; Erwartung 0,60 dB, nachfuehrung.txt:6)",
          [(f, "ohne", "aus2") for f in _namen(d, "D", "block")])
    _diff(p, sw, "Gewinn mit Mittelung (ohne − ein2)", [(f, "ohne", "ein2") for f in _namen(d, "D", "block")])
    p()
    p("=" * 110)
    p("TEIL E – Störungen vor dem 17. Unterrahmen: Fehlerrate / Zahl je Unterrahmen danach (@+0 = der erste), @vor = die")
    p("  vier Unterrahmen davor. aus = ohne Mittelung, ein = mit, ein+hg = mit hg_neu zum Ereignis, ein+w4 = Wächter 4.")
    for gr in ("block", "wort"):
        gl = ["%s@vor" % gr] + ["%s@%+d" % (gr, i) for i in range(T_E - T_EREIGNIS)]
        if any(k[0] == "E" and k[3] in gl for k in d):
            p("  %s:" % {"block": "Blockfehler D0", "wort": "Wortfehler AL3"}[gr])
            _tafel_raten(p, d, "E", [f for f in _namen(d, "E") if any(k[:2] == ("E", f) and k[3] in gl for k in d)], gl,
                         [e for e, _ in E_E])
    p()
    p("=" * 110)
    p("TEIL F – zweite Rauschsumme: Mittel(PUS)/Mittel(PU) (weißes Rauschen: 1; Buckel ohne Mischen: 1/1,24 = 0,806),")
    p("  relative Streuung einer einzelnen Summe. n1 = Kontext mit Vorwissen (kein Mischen), n0 = Anfangsschlitz.")
    for f in _namen(d, "F"):
        for es in sorted({k[4] for k in d if k[:2] == ("F", f)}):
            v = [d.get(("F", f, "-", g, es)) for g in ("PUS/PU", "streu PU", "streu PUS")]
            if all(v):
                p("  %-28s %5.1f dB: PUS/PU %.4f  Streuung PU %.3f  PUS %.3f  (%d Referenzen)" % (
                    f, es, v[0][2] / v[0][0], v[1][2] / v[1][0], v[2][2] / v[2][0], v[0][0]))
    p()
    p("=" * 110)
    p("TEIL G – Zeitlagewächter am UE (nur Steuerbereich, Mittelung ein). w<s> = Regel der Naht |tau8 − tau| ≥ s Achtel;")
    p("  H<s> = Vorschlag halbband (Zeitlage gegen das Kanalmittel, nicht Teil der Rechenvorschrift), Schwelle s Achtel.")
    spalten = ["w%d" % w for w in TAU_SPRUNG_G] + ["H%d" % h for h in H_SCHWELLEN]
    for f, gr, text in (("fa", "falsch", "Fehlauslösungen je Schlitz ohne Sprung (Ziel der Naht: höchstens 1 % bei −2 dB)"),
                        ("erk+8", "erkannt", "Sprung um +8 Achtel im selben Schlitz erkannt (Ziel: mindestens 99 % bei 0 dB)"),
                        ("erk-8", "erkannt", "Sprung um −8 Achtel im selben Schlitz erkannt")):
        esl = sorted({k[4] for k in d if k[:2] == ("G", f)})
        if not esl:
            continue
        p("  %s:" % text)
        p("    Es/N0  |%s | Streuung tau8, H (Achtel)" % "".join("%9s" % s for s in spalten))
        for es in esl:
            zl = []
            for s in spalten:
                v = d.get(("G", f, s, gr, es))
                zl.append("%9s" % ("–" if not v or not v[0] else "%.2f%%" % (100.0 * v[1] / v[0])))
            v0, vh = d.get(("G", f, spalten[0], gr, es)), d.get(("G", f, "H%d" % H_SCHWELLEN[0], gr, es))
            p("    %+5.1f  |%s | %s, %s  (%s Schlitze)" % (es, "".join(zl), "–" if not v0 or not v0[0] else "%.1f" % (v0[2] / v0[0]),
                                                         "–" if not vh or not vh[0] else "%.1f" % (vh[2] / vh[0]),
                                                         "–" if not v0 else v0[0]))
    if any(k[:2] == ("G", "preis") for k in d):
        p("  Was die Auslösungen kosten – Stufe 0 (D0) und AL3 mit Mittelung, Wächter 0 (aus) / 3 / 4 / 6 / 15, Rate / Zahl:")
        _tafel_raten(p, d, "G", ["preis"], ["block", "wort"], [e for e, _ in E_G])
    text = "\n".join(aus) + "\n"
    with open(ziel or TXT, "w", encoding="utf-8") as f:
        f.write(text)
    sys.stdout.write(text)


# ---------------------------------------------------------------------------------------------------- Aufrufe
def _unterteile(text):
    aus = []
    for t in text.split(","):
        aus += list(TEILE[t]) if t in TEILE else [t]
    return aus


def liste():
    for t, namen in TEILE.items():
        for n in namen:
            au = auftraege(n)
            a = au[0]
            empf = [l for l, _ in a["empf"]] if "empf" in a else {"stoerung": [l for l, _ in E_E], "pus": ["-"],
                                                                 "waechter": ["w%d" % w for w in TAU_SPRUNG_G] + ["H%d" % h for h in H_SCHWELLEN]}[a["fn"]]
            print("%-8s %3d Punkte, Es/N0 %s; Fälle: %s; Empfänger: %s" % (
                n, len(au), sorted({x["es"] for x in au}), ", ".join(dict.fromkeys(x["fall"] for x in au)), ", ".join(empf)))


def probe():
    """ein Prozess, unter 60 s: je Teil ein kleiner Punkt (Stapel 100) → ergebnis/nachfuehrung_fest_probe.txt"""
    import resource
    t0 = time.time()
    wahl = (("A.s0", -1.5, None), ("B.al3", -2.0, "al3 sref"), ("C.s0", 6.0, "s0 f30"), ("D.r", -1.5, "ab4 ruhend"),
            ("E.s0", -1.5, "s0 zeit8"), ("F", 0.0, "buckel n1 ohne Signal"), ("F", 0.0, "buckel n0 ohne Signal"),
            ("G.fa", -2.0, None), ("G.fa", 8.0, None), ("G.erk", 0.0, "erk+8"), ("G.preis", -1.5, None))
    aus = ["Kurzprobe nachfuehrung_fest_messung.py --probe, %s; ein Prozess, je Teil ein Punkt mit Stapeln zu 100" % (
        time.strftime("%Y-%m-%d %H:%M")),
        "Verbindungen und 3 s Frist (mindestens ein Stapel). Die Zahlen belegen nur, dass jeder Teil rechnet – die Messung",
        "ist C4.2. Spalten: " + KOPF.strip().replace("\t", " | "), ""]
    for name, es, fall in wahl:
        a = [x for x in auftraege(name) if x["es"] == es and (fall is None or x["fall"] == fall)][0]
        a.update(frist=3.0, ende=time.time() + 3600.0, lauf=0, stapel=100, max_n=MAX_N)
        t1 = time.time()
        zeilen = punkt(a)
        aus.append("%s (%.1f s)" % (name, time.time() - t1))
        aus += ["  " + z.strip().replace("\t", " | ") for z in zeilen]
    aus.append("")
    aus.append("Laufzeit %.1f s, größter Speicher des Prozesses %.0f MB" % (
        time.time() - t0, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0))
    text = "\n".join(aus) + "\n"
    with open(PROBE, "w", encoding="utf-8") as f:
        f.write(text)
    sys.stdout.write(text)


def main():
    arg = sys.argv[1:]
    if not arg:
        print(__doc__)
        return
    if arg[0] == "--probe":
        probe()
        return
    if arg[0] == "--liste":
        liste()
        return
    if arg[0] == "auswertung":
        auswertung()
        return

    def wert(name, vorgabe, typ):
        return typ(arg[arg.index(name) + 1]) if name in arg else vorgabe

    proz = max(1, min(PROZESSE, wert("--prozesse", PROZESSE, int)))
    frist, lauf = wert("--frist", FRIST, float), wert("--lauf", 0, int)
    auftr = [a for n in _unterteile(arg[0]) for a in auftraege(n)]
    t0 = time.time()
    je = frist / -(-len(auftr) // proz)
    for a in auftr:
        a.update(frist=je, ende=t0 + frist, lauf=lauf, stapel=STAPEL, max_n=MAX_N)
    neu = not os.path.exists(TSV)
    zahl = 0
    with open(TSV, "a", encoding="utf-8") as tsv:
        if neu:
            tsv.write(KOPF)

        def schreibe(zeilen):
            nonlocal zahl
            zahl += bool(zeilen)
            for z in zeilen:
                tsv.write(z)
                sys.stdout.write(z)
            tsv.flush()
            sys.stdout.flush()

        if proz == 1:
            for a in auftr:
                schreibe(punkt(a))
        else:
            from multiprocessing import Pool
            with Pool(proz) as pool:
                for zeilen in pool.imap_unordered(punkt, auftr):
                    schreibe(zeilen)
    print("Laufzeit %.0f s, %d von %d Punkten gemessen (%.1f s je Punkt, %d Prozesse)%s" % (
        time.time() - t0, zahl, len(auftr), je, proz,
        "" if zahl == len(auftr) else " – FRIST ZU KURZ: die übrigen Punkte in einem eigenen Aufruf nachholen"))


if __name__ == "__main__":
    main()
