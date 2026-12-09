#!/usr/bin/env python3
"""tbv_messung.py – Messprogramm zum T3-Dekoder ng_tbv (HNAP-NG, Meilenstein C3): Festkomma (ng/sim/tbv_fest.py) gegen
Gleitkomma (steuer.viterbi_gleit) gegen T2 heute (hnap_viterbi27, steuer_fest), Abhängigkeit von Metrikbreite, Umläufen,
Softbit-Skala und Softbit-Breite, falsch angenommene Blöcke; Ausgabe ng/sim/ergebnis/tbv_c3.txt.

Aufrufe (aus ng/sim, immer mit OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1):
  python3 tbv_messung.py --schnell [--aus DATEI]          Funktionsprobe mit wenigen Blöcken, ein Prozess, unter 60 s;
                                                          schreibt nur mit --aus eine Datei (sonst nur Ausgabe)
  python3 tbv_messung.py [--prozesse N] [--teile ABCDEFG] [--bloecke N] [--aus DATEI] [--roh DATEI] [--zeitgrenze S]
                                                          voller Lauf → ergebnis/tbv_c3.txt (Vorgabe)
  Voller Lauf auf dem Rechner der Bauspur in der Slice (CLAUDE.md), in Teilen unter 600 s je Befehl (C3.1, 2026-11-29):
    cd <HNAP_ROOT>/ng/sim && OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \\
    timeout 570 systemd-run --user --scope --quiet --collect --slice=hnap.slice -- python3 tbv_messung.py --prozesse 4 \\
    --roh ROHDATEI --zeitgrenze 420
  denselben Befehl wiederholen, bis „insgesamt 7250/7250 fertig“ dasteht (4 Aufrufe); jeder Aufruf schreibt
  ergebnis/tbv_c3.txt neu (bis zum letzten mit „ZWISCHENSTAND“). Ein Aufruf ohne offene Stapel wertet nur die Rohdatei aus.
  --prozesse höchstens 4 (Vorgabe 4); --bloecke = Blöcke je Punkt der Teile A–D und F/G (Vorgabe 40 000 bzw. 20 000;
  Teil E bleibt bei seinen festen Zahlen); --teile wählt Teile (Vorgabe alle, ABCDEFG). --roh DATEI: Fortsetzung (JSON:
  Kennung des Plans, fertige Stapel, Zählerstände; alle 20 s und am Ende geschrieben; ein neuer Aufruf mit denselben
  Schaltern rechnet nur die offenen Stapel). --zeitgrenze S: nach S Sekunden keinen neuen Stapel mehr auflegen, die
  laufenden (höchstens 4 s) noch fertig rechnen. Fester Zufallsstartwert: jeder Stapel zieht seine Zufallszahlen aus
  crc32("tbv_c3|Teil|Fall|Es/N0|Stapel") – das Ergebnis hängt nicht von der Zahl der Prozesse und der Teilung ab
  (geprüft 2026-11-29: Teile A und G mit 600 Blöcken je Punkt, zwei Aufrufe mit 4 Prozessen = ein Aufruf mit einem
  Prozess, Ausgabe bis auf die Schlusszeile gleich).

Laufzeit (gemessen 2026-11-29 auf dem Rechner der Bauspur, ein Prozess, Stapel 1 000 Blöcke; Teile A–D mit 22
  Dekodern je Block): A–D Steuerwort/Anfrage 1,98 s, Systemblock 3,59 s je Stapel; E 0,21 s (SB 0,39 s); B (+10 dB)
  0,33 s; F/G 0,58 s je Stapel. 7 250 Stapel: A–D 1 280 × 1,98 + 320 × 3,59 ≈ 3 690 CPU-s, E 3 000 × 0,21 + 1 000 × 0,39
  + 200 × 0,20 ≈ 1 060 CPU-s, F/G 9 Zeilen × 8 Punkte × 20 Stapel = 1 440 × 0,58 ≈ 835 CPU-s; zusammen ≈ 5 590 CPU-s.
  Voller Lauf mit 4 Prozessen: 4 Aufrufe zu 421 + 424 + 420 + 329 s = 1 594 s ≈ 27 min Wandzeit; größter RSS je Aufruf
  0,10 … 0,22 GB (/usr/bin/time über Haupt- und Arbeitsprozesse), --schnell 22 s und 0,16 GB.

==================================================================================================== Bedingungen
  Kanal „(i)“: QPSK im Rauschkanal, Kanal und N0 bekannt, Es/N0 je Datenzelle wie steuer.txt (i) (tbv_fest.gauss_softwerte):
  LLR = 2√2·y/n0, Softwert q = sat6(⌊4√2·LLR + ½⌋) wie der Demapper (Form 1). Für T2 und T3 dieselben Nutzbit und
  dieselben Rauschwerte je Sendebit (gepaart), nur der Kode und damit die Sendebit unterscheiden sich.
  Steuerwort: 20 Nutzbit, Kennung zufällig 1 … 0xFFEF; Blockfehler = 36 Blockbit ≠ gesendet (ohne Kennungsprüfung, wie
  steuer_fest); falsch angenommen = Prüfsumme stimmt (SW: Kennung = eigene; SB/RA: crc_ok), Inhalt falsch.
  Teile F/G „(ii)“: Steuerwort über die Festkomma-Kette Form 1 (schlitz_fest.empfange_steuer, Kanal und Rauschen aus der
  SREF, Ablage bekannt, gehörte SE nach der Klasse der Zeile) wie steuer_fest.py messung ii; T2 und T3 mit denselben
  Startwerten für Daten, Phase und Rauschen (gepaart über die Abtastwerte).

==================================================================================================== Teile
  A  1-%- und 10-%-Punkt je Fall (AL1, AL2, AL3, SB, RA): T3 fest (Vorgabe tbv_fest.VORGABE), T3 gleit (Gleitkomma-LLR,
     U = 4), T3 gleit(q) (Gleitkomma auf den s6-Softwerten: trennt die Rundung der Softwerte von der Arithmetik des
     Dekoders), T3 u8 (Arithmetik von hnap_viterbi27, so ist „T3 fest“ in Plan §2.3 gemessen), T2 heute (hnap_viterbi27,
     222 Schritte; für SB/RA der Rückfall des Plans §2.1 Nr. 14, U = 6). Δ gepaart (σ nach McNemar).
  B  Metrikbreite W = 8, 9, 10 bei VM 12; dazu W = 8 mit VM 6 (Skala 3/16, beweisbar sicher); Blockfehler bei +10 dB.
  C  Umläufe U = 2, 3, 4, 6 (fest und gleit) mit den Takten des Dekoders (4 Schmetterlinge).
  D  Softbit-Skala a = 1/4, 5/16, 3/8 (Vorgabe), 7/16, 1/2, 3/4 bei VM 12; Softbit-Breite VM 7 (s4), 12, 15 (s5), 31
     (s6) mit Sättigung bei |S| ≈ 31 (Skala 29/128, 3/8, 31/64, 1) und der kleinsten sicheren Metrikbreite (9, 9, 10, 11).
  E  Falsch angenommene Blöcke: reines Rauschen (Rauschpegel des Punktes „1-%-Punkt − 1,5 dB“) für T3 fest und T2 heute,
     gegen die Rechnung 2^−16 (SW, SB) bzw. 2^−8 (RA); mit Signal aus allen Blöcken der Teile A (jede Variante).
  F  Steuerwort (ii) über Form 1: AL1 SE0, AL2, AL3 in Klasse K0 – T3 fest, T3 gleit, T2 heute; Bezug steuer_c.txt:36.
  G  (Zusatz C3.1, für C3-Naht N14) die übrigen Zeilen von steuer_c.txt:15-23 ebenso: AL1 SE1/SE2 in K0, AL1 SE0/SE1
     und AL2 in KU (Maske 3), AL1 SE2 in KT (Maske 4). Daraus der Abschnitt „N14“: Schwellen T3 fest (ii-n) je Klasse und
     Bündelung = T2 fest (ii-n) aus steuer_c.txt minus gepaart gemessener Gewinn, als C-Initialisierer für ngm_dci.c.
  Prüfpunkte (einbau_plan_c.md §5.3 C3.1) stehen am Ende der Auswertung: Teil A Δ fest − gleit ≤ 0,15 dB, Teil E gegen
  2^−16/2^−8, Teil F gegen steuer_c.txt:36 und den Gewinn aus Plan §2.3.
Berichtigt 2026-11-29 (C3.1): Verweis der T3-Schwellen (ii) auf steuer_c.txt:36 (stand :41); Δ ohne fallende Kurve
  zwischen den Punkten (gleiche Fehlerquote) gibt kein Δ statt einer Division durch 0. Ergänzt: Maske und Sollwort je
  Zeile (für Teil G nötig; die drei Zeilen von Teil F rechnen wie vorher mit Maske 7 und Kandidat 0/3/4).
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../.."))
import math
import os
import sys
import time
import zlib

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import steuer as st                               # noqa: E402
import tbv_fest as tb                             # noqa: E402

AUS_VORGABE = os.path.join(HIER, "ergebnis", "tbv_c3.txt")
FAELLE = tb.FAELLE                                # AL1, AL2, AL3, SB, RA
# ≈ 1-%-Punkt von T3 gleit in (i): steuer.txt:10, 12, 16, 18 (AL1 +2,04, AL2 −1,30, SB −5,15, RA −4,57); AL3 aus AL2 und
# AL4 (−4,26, steuer.txt:14) log₂-linear in der Zellenzahl: −1,30 − 0,585·2,96 = −3,03 (L)
MITTE = {"AL1": 2.0, "AL2": -1.3, "AL3": -3.0, "SB": -5.2, "RA": -4.6}
VERSATZ = (-2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5)       # Gitter um MITTE (10-%-Punkt ≈ −1,3 dB, T2 bis +0,6 dB)
VERSATZ_SCHNELL = (-1.5, 0.0, 1.0)
HOCH_DB = 10.0
# Teil F (Klasse K0, Auftrag C3.1) und Teil G (übrige Zeilen von steuer_c.txt für N14): ≈ 1-%-Punkt T3 gleit (ii),
# steuer_c.txt:36 (AL1 SE0 K0 +2,86, SE0 KU +2,75, SE1 K0 +2,73, SE1 KU +2,78, SE2 K0 +2,97, SE2 KT +2,86, AL2 K0/KU
# −0,21, AL3 K0 −1,77). Maske der gehörten SE je Klasse nach steuer.KLASSEN_C (K0 7, KU 3, KT 4). Dazu je Zeile T2 fest
# (ii) und (ii-n) aus steuer_c.txt:15-23 (Spalten „(ii)“, „(ii-n)“) und T3 gleit (ii) aus steuer_c.txt:36.
#           Name          Sendung Kand. Mitte  Maske Teil Klasse AL   SC-Zeile T2 (ii) T2 (ii-n) T3 gleit (ii)
ZEILEN_F = (("AL1 SE0",    "3al1", 0,  2.9, 7, "F", "K0", 1, 15, 3.30, 3.37, 2.86),
            ("AL2",        "al3",  3, -0.2, 7, "F", "K0", 2, 21, 0.61, 0.67, -0.21),
            ("AL3",        "al3",  4, -1.8, 7, "F", "K0", 3, 23, -0.90, -0.86, -1.77),
            ("AL1 SE1",    "3al1", 1,  2.7, 7, "G", "K0", 1, 17, 3.06, 3.11, 2.73),
            ("AL1 SE2",    "3al1", 2,  3.0, 7, "G", "K0", 1, 19, 3.37, 3.41, 2.97),
            ("AL1 SE0 KU", "3al1", 0,  2.8, 3, "G", "KU", 1, 16, 3.16, 3.25, 2.75),
            ("AL1 SE1 KU", "3al1", 1,  2.8, 3, "G", "KU", 1, 18, 3.13, 3.17, 2.78),
            ("AL2 KU",     "al3",  3, -0.2, 3, "G", "KU", 2, 22, 0.59, 0.75, -0.21),
            ("AL1 SE2 KT", "3al1", 2,  2.9, 4, "G", "KT", 1, 20, 3.29, 3.36, 2.86))
ZF = {z[0]: z for z in ZEILEN_F}
# heute in ngm_dci.c:51-58 (T2 fest (ii-n), steuer_c.txt FOLGERUNGEN 3) und C3-Naht §13 N14 (Schätzung T3 fest bis C3.1/C3.3)
DCI_T2 = {("K0", 1): 3.5, ("K0", 2): 0.7, ("K0", 3): -0.8, ("KU", 1): 3.3, ("KU", 2): 0.8, ("KT", 1): 3.4}
DCI_N14 = {("K0", 1): 3.2, ("K0", 2): 0.0, ("K0", 3): -1.6, ("KU", 1): 3.0, ("KU", 2): 0.1, ("KT", 1): 3.1}
GRENZE_A = 0.15                                   # Prüfpunkt Teil A: fest höchstens 0,15 dB über gleit (C3-Naht §16)
STAPEL = 1000                                     # Blöcke je Arbeitspaket (2000 sind je Block 20 % langsamer)
N_VOLL, N_SCHNELL = 40000, 400
N_F_VOLL, N_F_SCHNELL = 20000, 300
N_HOCH_VOLL, N_HOCH_SCHNELL = 2000, 200
N_RAUSCH_VOLL = {"AL1": 1000000, "AL2": 1000000, "AL3": 1000000, "SB": 1000000, "RA": 200000}
N_RAUSCH_SCHNELL = 2000

P = tb.VORGABE
#            Name               Teil  Rechnung   Parameter
VARIANTEN = (("T3 fest", "A", "fest", P),
             ("T3 gleit", "A", "gleit", 4),
             ("T3 gleit(q)", "A", "gleit_q", 4),
             ("T3 u8", "A", "t3u8", None),
             ("T2 heute", "A", "t2", None),
             ("W 8", "B", "fest", P.kopie(w=8)),
             ("W 10", "B", "fest", P.kopie(w=10)),
             ("W 8 / VM 6", "B", "fest", tb.Par(vm=6, ks=3, sh=4, w=8)),
             ("U 2", "C", "fest", P.kopie(u=2)),
             ("U 3", "C", "fest", P.kopie(u=3)),
             ("U 6", "C", "fest", P.kopie(u=6)),
             ("gleit U 2", "C", "gleit", 2),
             ("gleit U 3", "C", "gleit", 3),
             ("gleit U 6", "C", "gleit", 6),
             ("a 1/4", "D", "fest", P.kopie(ks=1, sh=2)),
             ("a 5/16", "D", "fest", P.kopie(ks=5, sh=4)),
             ("a 7/16", "D", "fest", P.kopie(ks=7, sh=4)),
             ("a 1/2", "D", "fest", P.kopie(ks=1, sh=1)),
             ("a 3/4", "D", "fest", P.kopie(ks=3, sh=2)),
             ("VM 7 (s4)", "D", "fest", tb.Par(vm=7, ks=29, sh=7, w=9)),
             ("VM 15 (s5)", "D", "fest", tb.Par(vm=15, ks=31, sh=6, w=10)),
             ("VM 31 (s6)", "D", "fest", tb.Par(vm=31, ks=1, sh=0, w=11)))
VAR = {v[0]: v for v in VARIANTEN}
HOCH_VAR = ("T3 fest", "W 8", "W 10", "W 8 / VM 6")
assert all(v[3] is None or not isinstance(v[3], tb.Par) or v[3].sicher() or v[0] == "W 8" for v in VARIANTEN)


def _seed(*teile):
    return zlib.crc32(("tbv_c3|" + "|".join(str(t) for t in teile)).encode())


def _softwerte(e, n, es):
    """Sendebits e (B, E), Rauschen n (B, E) ~ N(0, 1) → (LLR, q) wie tbv_fest.gauss_softwerte"""
    n0 = 10.0 ** (-es / 10.0)
    y = (1.0 - 2.0 * e) / math.sqrt(2.0) + n * math.sqrt(n0 / 2.0)
    L = 2.0 * math.sqrt(2.0) * y / n0
    return L, np.clip(np.floor(4.0 * math.sqrt(2.0) * L + 0.5), -31, 31).astype(np.int64)


def _rechne(name, art, q3, L3, q2):
    _, _, rech, par = VAR[name]
    K = tb.ARTEN[art]
    if rech == "fest":
        return tb.kette(q3, art, par)["bits"]
    if rech == "gleit":
        return tb.gleit(L3, art, par)
    if rech == "gleit_q":
        return tb.gleit(q3 / (4.0 * math.sqrt(2.0)), art, par)
    if rech == "t3u8":
        return tb.t3_u8(q3, art)
    if rech == "t2":
        return tb.t2_heute(q2, K)
    raise ValueError(rech)


def _zaehle(erg, key, bits, soll, pruef_ok, f_ref=None):
    fehl = (bits != soll).any(1)
    c = erg.setdefault(key, [0, 0, 0, 0])
    c[0] += len(fehl)
    c[1] += int(fehl.sum())
    c[2] += int((fehl & pruef_ok).sum())
    c[3] += int((fehl & f_ref).sum()) if f_ref is not None else 0
    return fehl


def _pruef_ok(bits, art, ek):
    return (tb.pruefe(bits, art) == ek) if art == "SW" else tb.pruefe(bits, art).astype(bool)


# ---------------------------------------------------------------------------------------------------- Arbeitspakete
def job_abcd(a):
    """Teile A–D: ein Stapel B Blöcke eines Falls bei Es/N0 es, alle gewählten Varianten auf denselben Blöcken"""
    fall, es, stapel, B, namen, teil = a
    art, E = tb.E_FALL[fall]
    K = tb.ARTEN[art]
    rng = np.random.default_rng(_seed(teil, fall, "%.2f" % es, stapel))
    nutz = rng.integers(0, 2, (B, tb.NUTZ[art]), dtype=np.uint8)
    ek = rng.integers(1, 0xFFF0, B) if art == "SW" else None
    blk = tb.block_bits(nutz, art, ek)
    n = rng.standard_normal((B, E))
    e3 = tb.sendebits(tb.kodiere_ring(blk, art), E)
    L3, q3 = _softwerte(e3, n, es)
    e2 = tb.sendebits(tb.t2_ring(blk), E)
    _, q2 = _softwerte(e2, n, es)
    erg = {}
    f_ref = None
    for name in namen:
        bits = _rechne(name, art, q3, L3, q2)
        f = _zaehle(erg, (teil, fall, es, name), bits, blk, _pruef_ok(bits, art, ek), f_ref)
        if name == "T3 fest":
            f_ref = f
            erg[(teil, fall, es, name)][3] = int(f.sum())
    return erg


def job_rausch(a):
    """Teil E: reines Rauschen, Prüfsumme stimmt?"""
    fall, stapel, B = a
    art, E = tb.E_FALL[fall]
    K = tb.ARTEN[art]
    es = MITTE[fall] - 1.5
    rng = np.random.default_rng(_seed("E", fall, stapel))
    ek = rng.integers(1, 0xFFF0, B) if art == "SW" else None
    n = rng.standard_normal((B, E))
    n0 = 10.0 ** (-es / 10.0)
    L = 2.0 * math.sqrt(2.0) * (n * math.sqrt(n0 / 2.0)) / n0              # keine Sendung: y = Rauschen allein
    q = np.clip(np.floor(4.0 * math.sqrt(2.0) * L + 0.5), -31, 31).astype(np.int64)
    erg = {}
    for name, bits in (("T3 fest", tb.kette(q, art)["bits"]), ("T2 heute", tb.t2_heute(q, K))):
        ok = _pruef_ok(bits, art, ek)
        c = erg.setdefault(("E", fall, es, name), [0, 0, 0, 0])
        c[0] += B
        c[1] += B
        c[2] += int(ok.sum())
    return erg


def job_hoch(a):
    """Teil B bei +10 dB: Varianten der Metrikbreite"""
    fall, stapel, B = a
    return job_abcd((fall, HOCH_DB, stapel, B, HOCH_VAR, "H"))


def job_form1(a):
    """Teile F/G: Steuerwort über Form 1 (ii) in der Klasse der Zeile (Maske der gehörten SE); T3 und T2 mit denselben
    Startwerten (gepaart über die Abtastwerte)"""
    zeile, es, stapel, B = a
    import schlitz_fest as sf
    import steuer_fest as sfe
    _, sendung, c, _, maske = ZF[zeile][:5]
    s_strom, s_kanal = _seed("F", zeile, "%.2f" % es, stapel, "strom"), _seed("F", zeile, "%.2f" % es, stapel, "kanal")
    erg = {}
    f_ref = None
    soll = None
    for kode in ("T3", "T2"):
        x, nr, worte, _ = sfe._strom(np.random.default_rng(s_strom), B, sendung, kode)
        r, _ = st.kanal(x, np.random.default_rng(s_kanal), es)
        sr, si = sf.strom_aus_gleit(r, pegel_db=0.0 if es >= 10 else -6.0)
        Z = sf.empfange_steuer(sr, si, nr, st.kontext_neu(B, True), maske)
        # 3al1: das AL1-Wort im SE des Kandidaten c (0, 1, 2 = SE0, SE1, SE2); al3: das AL3-Wort (Kandidaten 3, 4)
        soll = worte[c] if sendung == "3al1" else worte[0]
        q = tb.kandidat_q(Z["soft"], c)
        if kode == "T3":
            bits = tb.kette(q, "SW")["bits"]
            f_ref = _zaehle(erg, ("F", zeile, es, "T3 fest"), bits, soll, np.zeros(B, dtype=bool))
            erg[("F", zeile, es, "T3 fest")][3] = int(f_ref.sum())
            llr, _ = sfe.gleit_llr(Z, maske)
            g = tb.gleit(tb.kandidat_q(llr, c), "SW")
            _zaehle(erg, ("F", zeile, es, "T3 gleit"), g, soll, np.zeros(B, dtype=bool), f_ref)
        else:
            bits = tb.t2_heute(q, 36)
            _zaehle(erg, ("F", zeile, es, "T2 heute"), bits, soll, np.zeros(B, dtype=bool), f_ref)
    return erg


def _lauf(a):
    job, args = a
    return {"abcd": job_abcd, "rausch": job_rausch, "hoch": job_hoch, "form1": job_form1}[job](args)


# ---------------------------------------------------------------------------------------------------- Auswertung
def schwelle(pkt, ziel):
    """pkt: sortiert [(es, B, F)] → (Schwelle dB, σ) log-linear zwischen den einschließenden Punkten (erster Durchgang von
    unten), σ aus den Fehlerzahlen; ("<", es) wenn schon der erste Punkt darunter liegt, (">", es) wenn keiner"""
    if not pkt:
        return None
    if pkt[0][2] / pkt[0][1] < ziel:
        return ("<", pkt[0][0])
    for (ea, Ba, Fa), (eb, Bb, Fb) in zip(pkt, pkt[1:]):
        pa, pb = Fa / Ba, Fb / Bb
        if pa >= ziel > pb:
            if Fb == 0:
                return ("<", eb)
            la, lb = math.log(pa), math.log(pb)
            s = (lb - la) / (eb - ea)
            x = ea + (math.log(ziel) - la) / s
            w = (x - ea) / (eb - ea)
            sig = math.sqrt((1 - w) ** 2 / max(Fa, 1) + w ** 2 / max(Fb, 1)) / abs(s)
            return (x, sig)
    return (">", pkt[-1][0])


def differenz(ref, var, sref, beide):
    """gepaarte Differenz der 1-%-Schwellen var − ref an der Stelle der Bezugsschwelle sref: Δ = −ln(p_var/p_ref)/Steigung
    der Bezugskurve, gewichtet über die beiden einschließenden Punkte; σ nach McNemar aus den ungleichen Blöcken.
    ref/var: {es: (B, F, …)}, beide: {es: Blöcke, die in beiden falsch sind} → (Δ, σ) oder None"""
    if sref is None or isinstance(sref[0], str):
        return None
    es_l = sorted(ref)
    for ea, eb in zip(es_l, es_l[1:]):
        if ea <= sref[0] <= eb:
            break
    else:
        return None
    (Ba, Fa, _), (Bb, Fb, _) = ref[ea], ref[eb]
    if Fa == 0 or Fb == 0 or ea not in var or eb not in var:
        return None
    s = (math.log(Fb / Bb) - math.log(Fa / Ba)) / (eb - ea)
    if s >= 0:                                    # Kurve fällt zwischen den Punkten nicht (zu wenige Fehler): kein Δ
        return None
    w = (sref[0] - ea) / (eb - ea)
    d = v = 0.0
    for es, g in ((ea, 1 - w), (eb, w)):
        Br, Fr, _ = ref[es]
        Bv, Fv, _ = var[es]
        if Fv == 0:
            return None
        n2 = beide.get(es, 0)
        d += g * math.log(Fv / Fr)
        v += g * g * ((Fr - n2) + (Fv - n2)) / (Fr * Fv)
    return -d / s, math.sqrt(v) / abs(s)


def fs(s, breite=12):
    """Schwelle → Text fester Breite: „+2.23 ±0.22“, „< -0.30“ (schon der erste Punkt darunter), „> +3.90“ (nie erreicht)"""
    if s is None:
        t = "–"
    elif isinstance(s[0], str):
        t = "%s %+.2f" % s
    else:
        t = "%+.2f ±%.2f" % s
    return t.ljust(breite)


def fz(s):
    """nur der Wert der Schwelle (7 Zeichen)"""
    if s is None:
        return "–".ljust(7)
    if isinstance(s[0], str):
        return ("%s%+.1f" % s).ljust(7)
    return ("%+.2f" % s[0]).ljust(7)


def fd(d, breite=14):
    return (("%+.3f ±%.3f" % d) if d else "–").ljust(breite)


def _wert(s):
    return None if s is None or isinstance(s[0], str) else s[0]


def auswertung(erg, info):
    out = []
    w = out.append
    w("HNAP-NG T3-Dekoder ng_tbv (Meilenstein C3) – gemessen mit ng/sim/tbv_messung.py, Modell ng/sim/tbv_fest.py.")
    w("Vorgabe (%s): Softbit Vorzeichen-Betrag m = min((3·|S| + 4) >> 3, 12) aus der Ringsumme S der s6-Softwerte," % P.name())
    w("Zweigmetrik Σ[c ≠ z]·m (0 … 36), Pfadmetrik u9 modulo 512 ohne Normierung, Anfang alle 0, bester Endzustand, Nutzbit ab")
    w("t0 = ⌊3K/2⌋. %s" % info["kopf"])
    w("Kanal (i): QPSK im Rauschkanal, Kanal und N0 bekannt, Es/N0 je Datenzelle, q = sat6(⌊4√2·LLR + ½⌋); T2 und T3 mit denselben")
    w("Nutzbit und Rauschwerten. (ii): Form 1 (schlitz_fest), Kanal und Rauschen aus der SREF, Ablage bekannt, Klasse je Zeile.")
    w("Schwellen in dB log-linear zwischen den einschließenden Punkten, ±1σ aus den Fehlerzahlen; „< x“: Schwelle unter x (erster")
    w("Punkt schon darunter oder der Punkt dahinter ohne Fehler), „> x“: bis x nicht erreicht. Δ gepaart auf denselben Blöcken an")
    w("der Bezugsschwelle (σ nach McNemar), positiv = schlechter als der Bezug.")
    w("")

    def pkt_von(teil, fall, name):
        return sorted((k[2], v[0], v[1]) for k, v in erg.items() if k[0] == teil and k[1] == fall and k[3] == name)

    def pd(teil, fall, name):
        return {k[2]: (v[0], v[1], v[3]) for k, v in erg.items() if k[0] == teil and k[1] == fall and k[3] == name}

    def bd(teil, fall, name):
        """Blöcke, die in name UND in T3 fest falsch sind, je Es/N0"""
        return {k[2]: v[3] for k, v in erg.items() if k[0] == teil and k[1] == fall and k[3] == name}

    def sw(teil, fall, name, ziel=0.01):
        p = pkt_von(teil, fall, name)
        return schwelle(p, ziel) if p else None

    def dv(teil, fall, name):
        """Δ = Variante − T3 fest an der Schwelle von T3 fest"""
        if not pd(teil, fall, name):
            return None
        return differenz(pd(teil, fall, "T3 fest"), pd(teil, fall, name), sw(teil, fall, "T3 fest"), bd(teil, fall, name))

    def dg(teil, fall, name):
        """Δ = T3 fest − Bezug an der Schwelle des Bezugs"""
        if not pd(teil, fall, name):
            return None
        return differenz(pd(teil, fall, name), pd(teil, fall, "T3 fest"), sw(teil, fall, name), bd(teil, fall, name))

    hat = lambda teil, name: any(k[0] == teil and k[3] == name for k in erg)
    zus = {}
    # ------------------------------------------------------------------ A
    if hat("ABCD", "T3 fest") and hat("ABCD", "T3 gleit"):
        w("A  Festkomma gegen Gleitkomma gegen T2 heute, (i). 1-%- und 10-%-Punkt in dB. ST = steuer.txt (i): T3 gleit :10-19,")
        w("   T2 fest :52-56 (andere Blöcke, alte Lage; AL3 dort nicht gemessen). Gewinn = T2 heute − T3 fest (1 %).")
        w("   Fall  T3 fest 1 %   10 %    T3 gleit 1 %  10 %    Δ fest−gleit   Δ fest−gleit(q) T3 u8   Δ u8−fest      T2 heute 1 %  10 %    Gewinn  ST gleit/T2")
        st_ref = {"AL1": "+2.04/+2.38", "AL2": "-1.30/-0.77", "AL3": "–", "SB": "-5.15/-4.75", "RA": "-4.57/-4.03"}
        dmax, gew_l = None, []
        for fall in FAELLE:
            if not pd("ABCD", fall, "T3 fest"):
                continue
            s1, s10 = sw("ABCD", fall, "T3 fest"), sw("ABCD", fall, "T3 fest", 0.1)
            g1, g10 = sw("ABCD", fall, "T3 gleit"), sw("ABCD", fall, "T3 gleit", 0.1)
            d, dq = dg("ABCD", fall, "T3 gleit"), dg("ABCD", fall, "T3 gleit(q)")
            if d and (dmax is None or d[0] > dmax[0]):
                dmax = (d[0], d[1], fall)
            if d is None:
                zus.setdefault("a_fehlt", []).append(fall)
            if _wert(s1) is not None and _wert(g1) is not None:
                zus.setdefault("a_diff", []).append((_wert(s1) - _wert(g1), fall))
            u1, du = sw("ABCD", fall, "T3 u8"), dv("ABCD", fall, "T3 u8")
            t1, t10 = sw("ABCD", fall, "T2 heute"), sw("ABCD", fall, "T2 heute", 0.1)
            gew = _wert(t1) - _wert(s1) if _wert(t1) is not None and _wert(s1) is not None else None
            if gew is not None:
                gew_l.append((gew, fall))
            w("   %-4s  %s %s %s %s %s %s %s %s %s %s %-7s %s" % (
                fall, fs(s1), fz(s10), fs(g1), fz(g10), fd(d), fd(dq), fz(u1), fd(du), fs(t1), fz(t10),
                ("%+.2f" % gew) if gew is not None else "–", st_ref[fall]))
        zus.update(dmax=dmax, gewinne=gew_l)
        w("")
    # ------------------------------------------------------------------ B
    if hat("ABCD", "W 8") or hat("H", "W 8"):
        w("B  Metrikbreite W (Pfadmetrik modulo 2^W, beweisbar exakt nur bei 7·3·VM < 2^(W−1), tbv_fest Kopf E6): 1-%-Punkt")
        w("   und Δ gegen W 9 (Vorgabe, VM 12), dazu Blockfehler bei +%g dB (Spanne der Metriken ist bei sicheren Softbits am größten)." % HOCH_DB)
        w("   Fall  W 9 1 %%       +%gdB      W 8 1 %%  Δ W8−W9         +%gdB      W 10 Δ          W 8/VM 6 1 %%  Δ               +%gdB" % (HOCH_DB, HOCH_DB, HOCH_DB))
        for fall in FAELLE:
            if not pd("ABCD", fall, "T3 fest"):
                continue
            h = lambda n: ("%d/%d" % (erg[("H", fall, HOCH_DB, n)][1], erg[("H", fall, HOCH_DB, n)][0])) \
                if ("H", fall, HOCH_DB, n) in erg else "–"
            w("   %-4s  %s %-10s %s %s %-10s %s %s %s %-10s" % (
                fall, fs(sw("ABCD", fall, "T3 fest")), h("T3 fest"), fz(sw("ABCD", fall, "W 8")), fd(dv("ABCD", fall, "W 8")),
                h("W 8"), fd(dv("ABCD", fall, "W 10")), fs(sw("ABCD", fall, "W 8 / VM 6")), fd(dv("ABCD", fall, "W 8 / VM 6")),
                h("W 8 / VM 6")))
        w("")
    # ------------------------------------------------------------------ C
    if hat("ABCD", "U 2"):
        w("C  Umläufe U: Δ des 1-%-Punkts gegen U 4 (fest, gepaart) und 1-%-Punkt gleit; Takte des Dekoders je Auftrag (4 Schmetter-")
        w("   linge, tbv_fest.takte; Vorgabe ≤ 1 400 je Steuerwort-Kandidat).")
        w("   Fall  U 2 Δ fest      gleit   U 3 Δ fest      gleit   U 4 fest 1 %  gleit   U 6 Δ fest      gleit   Takte U 2/3/4/6")
        for fall in FAELLE:
            if not pd("ABCD", fall, "T3 fest"):
                continue
            art = tb.E_FALL[fall][0]
            z = "   %-4s " % fall
            for u in (2, 3, 4, 6):
                g = sw("ABCD", fall, "T3 gleit" if u == 4 else "gleit U %d" % u)
                if u == 4:
                    z += " %s %s" % (fs(sw("ABCD", fall, "T3 fest")), fz(g))
                else:
                    z += " %s %s" % (fd(dv("ABCD", fall, "U %d" % u), 15), fz(g))
            z += " " + "/".join(str(tb.takte(art, par=P.kopie(u=u))["dekoder"]) for u in (2, 3, 4, 6))
            w(z)
        w("")
    # ------------------------------------------------------------------ D
    if hat("ABCD", "a 1/4"):
        namen = ("a 1/4", "a 5/16", "a 7/16", "a 1/2", "a 3/4", "VM 7 (s4)", "VM 15 (s5)", "VM 31 (s6)")
        w("D  Softbit-Skala a (m = min(⌊a·|S| + ½⌋, VM), Vorgabe a = 3/8) und Softbit-Breite (VM 7/12/15/31 mit Sättigung bei")
        w("   |S| ≈ 31, Skala 29/128, 3/8, 31/64, 1; W 9/9/10/11): Δ des 1-%-Punkts gegen die Vorgabe, gepaart.")
        w("   Fall  " + " ".join("%-14s" % n for n in namen))
        for fall in FAELLE:
            if pd("ABCD", fall, "T3 fest"):
                w("   %-4s  " % fall + " ".join(fd(dv("ABCD", fall, n)) for n in namen))
        w("")
    # ------------------------------------------------------------------ E
    if hat("E", "T3 fest") or hat("ABCD", "T3 fest"):
        w("E  Falsch angenommene Blöcke (Prüfsumme stimmt, Inhalt falsch). Rechnung 2^−16 = 1,53e-5 (SW Kennung, SB CRC16), 2^−8")
        w("   = 3,91e-3 (RA CRC8). Rauschen: keine Sendung, Rauschpegel des Punktes „1-%-Punkt − 1,5 dB“, Anteil an allen Blöcken")
        w("   mit 95-%-Bereich (Poisson). Signal: über alle Punkte der Teile A–D, falsch angenommen / Blockfehler.")
        w("   Fall  Rauschen T3 fest                       Rauschen T2 heute                      Signal T3 fest      T3 gleit            T2 heute")
        e_urt = []
        for fall in FAELLE:
            z = "   %-4s " % fall
            for name in ("T3 fest", "T2 heute"):
                c = [v for k, v in erg.items() if k[0] == "E" and k[1] == fall and k[3] == name]
                if c:
                    B, _, fa, _ = c[0]
                    lo, hi = _poisson95(fa)
                    z += " %-38s" % ("%d/%d = %.2e [%.1e, %.1e]" % (fa, B, fa / B, lo / B, hi / B))
                    if name == "T3 fest":
                        p = 2.0 ** (-8 if fall == "RA" else -16)
                        e_urt.append("%s %.2e (Rechnung %.2e, %s)" % (fall, fa / B, p, "im 95-%-Bereich" if lo / B <= p <= hi / B
                                                                        else ("darüber" if p < lo / B else "darunter")))
                else:
                    z += " %-38s" % "–"
            for name in ("T3 fest", "T3 gleit", "T2 heute"):
                c = [v for k, v in erg.items() if k[0] == "ABCD" and k[1] == fall and k[3] == name]
                F = sum(x[1] for x in c)
                fa = sum(x[2] for x in c)
                z += " %-19s" % (("%d/%d" % (fa, F)) if c else "–")
            w(z)
        w("   Dazu tbv_fest Selbsttest 11: Softwerte alle 0 ergeben den Nullblock, der CRC16/CRC8 besteht (SB und RA „gültig“;")
        w("   in PL und MAC deshalb ungültig, C3-Naht §0 Nr. 20).")
        if e_urt:
            zus["e_urteil"] = "auf reinem Rauschen falsch angenommen, T3 fest: " + "; ".join(e_urt)
        w("")
    # ------------------------------------------------------------------ F
    zf = {}
    if hat("F", "T3 fest"):
        w("F  Steuerwort (ii) über Form 1 (Festkomma-Empfang schlitz_fest), T2 und T3 gepaart über die Abtastwerte. Klasse =")
        w("   gehörte SE (K0 alle, KU SE0 + SE1, KT nur SE2; steuer.KLASSEN_C); Teil F = Zeilen K0 AL1 SE0/AL2/AL3, Teil G = übrige.")
        w("   Vergleich: steuer_c.txt:36 T3 gleit (ii) (Modell steuer.py, andere Blöcke), steuer_c.txt:15-23 T2 fest (ii); Plan §2.3")
        w("   (ii) T3 fest +2,93/−0,16/−1,65, T2 fest +3,29/+0,42/−0,98, Gewinn 0,36/0,58/0,66 (Lage PE bzw. interpoliert).")
        w("   Gewinn = T2 heute − T3 fest (1 %); Δ T3−T2 = gepaarte Differenz an der T2-Schwelle (negativ = T3 besser).")
        w("   Zeile       Kl.  T3 fest 1 %   10 %    T3 gleit 1 %  Δ fest−gleit   T2 heute 1 %  10 %    Gewinn  Δ T3−T2 gepaart  SC:36  SC T2(ii)")
        for z in ZEILEN_F:
            zeile = z[0]
            if not pd("F", zeile, "T3 fest"):
                continue
            s1, t1, g1 = sw("F", zeile, "T3 fest"), sw("F", zeile, "T2 heute"), sw("F", zeile, "T3 gleit")
            gew = _wert(t1) - _wert(s1) if _wert(t1) is not None and _wert(s1) is not None else None
            d32 = dg("F", zeile, "T2 heute")
            dfg = dg("F", zeile, "T3 gleit")
            zf[zeile] = dict(s1=_wert(s1), t1=_wert(t1), g1=_wert(g1), gew=gew, d32=d32, dfg=dfg)
            w("   %-10s  %s  %s %s %s %s %s %s %-7s %s %+.2f  %+.2f" % (
                zeile, z[6], fs(s1), fz(sw("F", zeile, "T3 fest", 0.1)), fs(g1), fd(dfg), fs(t1),
                fz(sw("F", zeile, "T2 heute", 0.1)), ("%+.2f" % gew) if gew is not None else "–", fd(d32, 16), z[11], z[9]))
        w("")
    # ------------------------------------------------------------------ N14
    if zf:
        w("N14 Schwellen T3 fest (ii-n) für ngm_dci.c AL_SCHWELLE (C3-Naht §13 N14; Planer: Bündelung je Klasse ab dieser Es/N0).")
        w("   Weg 1 (wie N14): T2 fest (ii-n) aus steuer_c.txt:15-23 minus Gewinn T3 fest gegen T2 heute (Teil F/G, (ii), gepaart).")
        w("   Weg 2: T3 fest (ii) aus Teil F/G plus ((ii-n) − (ii)) von T2 fest aus steuer_c.txt. Je Klasse und Bündelung gilt das")
        w("   größte der gelesenen SE (wie FOLGERUNGEN 3 in steuer_c.txt), auf 0,1 dB aufgerundet; Wert = größerer der beiden Wege.")
        w("   Zeile       Kl.  T2 (ii-n) SC  Gewinn   Weg 1    T3 fest (ii)  (ii-n)−(ii)  Weg 2")
        wahl = {}
        for z in ZEILEN_F:
            zeile, kl, al, sc, t2ii, t2iin = z[0], z[6], z[7], z[8], z[9], z[10]
            r = zf.get(zeile)
            if not r or r["gew"] is None or r["s1"] is None:
                continue
            w1, w2 = t2iin - r["gew"], r["s1"] + (t2iin - t2ii)
            wahl.setdefault((kl, al), []).append((max(w1, w2), zeile))
            w("   %-10s  %s  %+.2f (:%d)   %+.2f    %+.2f    %+.2f         %+.2f        %+.2f" % (
                zeile, kl, t2iin, sc, r["gew"], w1, r["s1"], t2iin - t2ii, w2))
        auf = lambda x: math.ceil(round(x * 10, 6)) / 10.0
        w("   Ergebnis je Klasse/Bündelung (aufgerundet; in Klammern die maßgebende Zeile; heute T2 fest in ngm_dci.c:54-58; N14 = Schätzung):")
        n14 = {}
        for (kl, al), lst in sorted(wahl.items()):
            x, zeile = max(lst)
            n14[(kl, al)] = auf(x)
            w("     %s AL%d  %+.1f dB  (%s %+.2f; heute %+.1f; N14 %+.1f)" % (kl, al, auf(x), zeile, x, DCI_T2[(kl, al)],
                                                                         DCI_N14[(kl, al)]))
        zus["n14"] = n14
        if len(n14) == len(DCI_T2):
            g = lambda kl, al: "%.1f" % n14[(kl, al)] if (kl, al) in n14 else "NGM_NICHT_LESBAR"
            w("   C-Initialisierer (ngm_dci.c, Reihenfolge der Zeilen K0, KT, KU wie heute):")
            w("     /* 1-%-Schwellen T3 fest (ii-n) der neuen Lage in dB, [Klasse K0, KT, KU][AL] (ng/sim/ergebnis/tbv_c3.txt N14) */")
            w("     static const double AL_SCHWELLE[3][4] = {")
            w("         { 0.0, %s, %s, %s },  /* K0 */" % (g("K0", 1), g("K0", 2), g("K0", 3)))
            w("         { 0.0, %s, NGM_NICHT_LESBAR, NGM_NICHT_LESBAR },  /* KT: nur SE2 */" % g("KT", 1))
            w("         { 0.0, %s, %s, NGM_NICHT_LESBAR },  /* KU: SE0, SE1, SE0+1 */" % (g("KU", 1), g("KU", 2)))
            w("     };")
        else:
            w("   C-Initialisierer: nicht vollständig (es fehlen Zeilen von Teil G).")
        w("")
    # ------------------------------------------------------------------ Prüfpunkte
    if zus.get("dmax") or zf:
        w("Prüfpunkte C3.1 (einbau_plan_c.md §5.3):")
        if zus.get("dmax"):
            d = zus["dmax"]
            fehlt = zus.get("a_fehlt", [])
            urteil = ("NICHT BESTANDEN" if d[0] > GRENZE_A else
                      ("UNVOLLSTÄNDIG (kein Δ für %s)" % ", ".join(fehlt) if fehlt else "BESTANDEN"))
            w("   Teil A: größte Abweichung T3 fest − T3 gleit (gepaart) %+.3f dB (±%.3f, %s) – Grenze +%.2f dB: %s" % (
                d[0], d[1], d[2], GRENZE_A, urteil))
            if zus.get("a_diff"):
                x = max(zus["a_diff"])
                w("           ungepaart (Schwelle fest − Schwelle gleit): größte %+.2f dB (%s); alle: %s" % (
                    x[0], x[1], ", ".join("%s %+.2f" % (f, v) for v, f in zus["a_diff"])))
        if zus.get("e_urteil"):
            w("   Teil E: %s" % zus["e_urteil"])
        if zf:
            for zeile in ("AL1 SE0", "AL2", "AL3"):
                r = zf.get(zeile)
                if r and r["s1"] is not None and r["g1"] is not None:
                    w("   Teil F %-7s: T3 fest %+.2f, T3 gleit %+.2f gegen SC:36 %+.2f (Abweichung gleit %+.2f); Gewinn gegen T2 heute %s"
                      " (Plan §2.3: 0,33 … 0,72)" % (zeile, r["s1"], r["g1"], ZF[zeile][11], r["g1"] - ZF[zeile][11],
                                                    ("%+.2f" % r["gew"]) if r["gew"] is not None else "–"))
        w("")
    # ------------------------------------------------------------------ Rohdaten
    w("Rohdaten je Teil, Fall, Variante: Es/N0:Blöcke/Blockfehler/falsch angenommen/beide falsch (mit T3 fest)")
    for teil in ("ABCD", "H", "E", "F"):
        for fall, name in sorted({(k[1], k[3]) for k in erg if k[0] == teil}):
            pk = sorted((k[2], v) for k, v in erg.items() if k[0] == teil and k[1] == fall and k[3] == name)
            w("  %-4s %-8s %-12s %s" % (teil, fall, name, "  ".join("%+.1f:%d/%d/%d/%d" % (e, *c) for e, c in pk)))
    # ------------------------------------------------------------------ Schlusszeile
    teile = []
    if zus.get("dmax"):
        d = zus["dmax"]
        teile.append("größte Abweichung T3 fest − gleit %+.3f dB (±%.3f, %s)" % (d[0], d[1], d[2]))
    if zus.get("gewinne"):
        g = zus["gewinne"]
        teile.append("Gewinn T3 fest gegen T2 heute %+.2f … %+.2f dB" % (min(x[0] for x in g), max(x[0] for x in g)))
    w8 = [erg[k] for k in erg if k[0] == "H" and k[3] == "W 8"]
    w9 = [erg[k] for k in erg if k[0] == "H" and k[3] == "T3 fest"]
    if w8 and w9:
        teile.append("bei +%g dB falsch: W 9 %d/%d, W 8 %d/%d" % (HOCH_DB, sum(c[1] for c in w9), sum(c[0] for c in w9),
                                                              sum(c[1] for c in w8), sum(c[0] for c in w8)))
    w("")
    if len(info.get("laeufe") or []) > 1:
        w("Teilläufe (Fortsetzung über --roh): %s" % "; ".join(
            "%s %.0f s %d Stapel" % (l["start"], l["s"], l["stapel"]) for l in info["laeufe"]))
    art = "SCHNELLLAUF (nur Funktionsprobe, Zahlen nicht belastbar)" if info["schnell"] else "ENDE"
    if info.get("stand"):
        art = info["stand"] + " (Lauf nicht fertig)"
    w("TBV_C3 %s: %d Blöcke, %.0f s, %d Prozesse%s" % (art, info["bloecke"], info["zeit"], info["prozesse"],
                                                     ("; " + "; ".join(teile)) if teile else ""))
    return "\n".join(out) + "\n"


def _poisson95(k):
    """95-%-Bereich (näherungsweise, Wilson-Hilferty) für eine Poisson-Zahl k"""
    if k == 0:
        return 0.0, 3.69
    lo = k * (1 - 1 / (9 * k) - 1.96 / (3 * math.sqrt(k))) ** 3
    k1 = k + 1
    hi = k1 * (1 - 1 / (9 * k1) + 1.96 / (3 * math.sqrt(k1))) ** 3
    return lo, hi


# ---------------------------------------------------------------------------------------------------- Ablauf
def plane(schnell, teile, bloecke):
    jobs = []
    versatz = VERSATZ_SCHNELL if schnell else VERSATZ
    nab = bloecke or (N_SCHNELL if schnell else N_VOLL)
    nf = bloecke and min(bloecke, N_F_VOLL) or (N_F_SCHNELL if schnell else N_F_VOLL)
    namen = tuple(v[0] for v in VARIANTEN if v[1] in teile or v[0] == "T3 fest")
    if any(t in teile for t in "ABCD"):
        for fall in FAELLE:
            for dv in versatz:
                es = round(MITTE[fall] + dv, 2)
                for s, b in _stapel(nab):
                    jobs.append(("abcd", (fall, es, s, b, namen, "ABCD")))
    if "B" in teile:
        for fall in FAELLE:
            for s, b in _stapel(N_HOCH_SCHNELL if schnell else N_HOCH_VOLL):
                jobs.append(("hoch", (fall, s, b)))
    if "E" in teile:
        for fall in FAELLE:
            for s, b in _stapel(N_RAUSCH_SCHNELL if schnell else N_RAUSCH_VOLL[fall]):
                jobs.append(("rausch", (fall, s, b)))
    for z in ZEILEN_F:
        zeile, mitte, teil_z = z[0], z[3], z[5]
        if teil_z in teile:
            for dv in versatz:
                for s, b in _stapel(nf):
                    jobs.append(("form1", (zeile, round(mitte + dv, 2), s, b)))
    return jobs


def _stapel(n, groesse=STAPEL):
    aus = []
    s = 0
    while n > 0:
        b = min(groesse, n)
        aus.append((s, b))
        n -= b
        s += 1
    return aus


def _info(schnell, erg, zeit, prozesse, teile, bloecke, stand):
    n_bl = sum(v[0] for k, v in erg.items() if k[3] == "T3 fest")
    kopf = "Teile %s, %s." % (teile, "Schnelllauf %d Blöcke je Punkt" % (bloecke or N_SCHNELL) if schnell else
                              "%d Blöcke je Punkt (A–D), %d (F, G)" % (bloecke or N_VOLL,
                                                                       bloecke and min(bloecke, N_F_VOLL) or N_F_VOLL))
    return dict(schnell=schnell, bloecke=n_bl, zeit=zeit, prozesse=prozesse, kopf=kopf, stand=stand)


# ---------------------------------------------------------------------------------------------------- Rohdatei
# Fortsetzung (--roh DATEI): die Rohdatei hält die Kennung des Plans (sha256 über die Liste der Stapel), die Nummern der
# fertigen Stapel und deren Zählerstände. Ein neuer Aufruf mit derselben Rohdatei und denselben Schaltern rechnet nur
# die offenen Stapel; --zeitgrenze S legt nach S Sekunden keinen neuen Stapel mehr auf (die laufenden werden fertig).
# So lässt sich der volle Lauf in Teile unter 600 s schneiden, ohne dass ein Abbruch Rechenzeit kostet. Weil jeder Stapel
# seinen Startwert aus seinem Namen zieht, ist das Ergebnis gleich dem eines Laufs am Stück.
def _plan_kennung(jobs):
    import hashlib
    return hashlib.sha256(repr(jobs).encode()).hexdigest()


def _roh_lesen(pfad, kennung):
    import json
    with open(pfad) as f:
        d = json.load(f)
    if d.get("plan") != kennung:
        raise SystemExit("Rohdatei %s gehört zu einem anderen Plan (Schalter --teile/--bloecke/--schnell?)" % pfad)
    erg = {(k[0], k[1], k[2], k[3]): list(v) for k, v in d["erg"]}
    return erg, set(d["fertig"]), dict(zeit=d.get("zeit", 0.0), laeufe=d.get("laeufe", []))


def _roh_schreiben(pfad, kennung, n_jobs, fertig, erg, zeit, laeufe):
    import json
    d = dict(plan=kennung, n_jobs=n_jobs, fertig=sorted(fertig), zeit=zeit, laeufe=laeufe,
             erg=[[list(k), v] for k, v in sorted(erg.items(), key=lambda kv: repr(kv[0]))])
    tmp = pfad + ".neu"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, pfad)


def _addiere(erg, e):
    for k, v in e.items():
        c = erg.setdefault(k, [0, 0, 0, 0])
        for j in range(4):
            c[j] += v[j]


def main(argv):
    schnell = "--schnell" in argv
    prozesse = 1 if schnell else 4
    if "--prozesse" in argv:
        prozesse = int(argv[argv.index("--prozesse") + 1])
    if prozesse < 1 or prozesse > 4:
        raise SystemExit("--prozesse 1 … 4 (CLAUDE.md: Rechenlast)")
    teile = argv[argv.index("--teile") + 1].upper() if "--teile" in argv else "ABCDEFG"
    bloecke = int(argv[argv.index("--bloecke") + 1]) if "--bloecke" in argv else None
    aus = argv[argv.index("--aus") + 1] if "--aus" in argv else (None if schnell else AUS_VORGABE)
    roh = argv[argv.index("--roh") + 1] if "--roh" in argv else None
    grenze = float(argv[argv.index("--zeitgrenze") + 1]) if "--zeitgrenze" in argv else None
    jobs = plane(schnell, teile, bloecke)
    kennung = _plan_kennung(jobs)
    erg, fertig, vorher = {}, set(), dict(zeit=0.0, laeufe=[])
    if roh and os.path.exists(roh):
        erg, fertig, vorher = _roh_lesen(roh, kennung)
    offen = [i for i in range(len(jobs)) if i not in fertig]
    print("Plan %s…: %d Stapel, davon %d fertig, %d offen; %d Prozesse%s" % (
        kennung[:12], len(jobs), len(fertig), len(offen), prozesse,
        (", Zeitgrenze %.0f s" % grenze) if grenze else ""), flush=True)
    t0 = time.time()
    if aus:
        os.makedirs(os.path.dirname(os.path.abspath(aus)), exist_ok=True)
    n_neu = 0
    t_meld = t_roh = t0

    def nimm(i, e):
        nonlocal n_neu, t_meld, t_roh
        _addiere(erg, e)
        fertig.add(i)
        n_neu += 1
        jetzt = time.time()
        if not schnell and (jetzt - t_meld >= 30 or len(fertig) == len(jobs)):
            print("  %d/%d Stapel, %.0f s" % (len(fertig), len(jobs), jetzt - t0), flush=True)
            t_meld = jetzt
        if roh and jetzt - t_roh >= 20:               # Zwischenstand, falls der Lauf abbricht
            _roh_schreiben(roh, kennung, len(jobs), fertig, erg, vorher["zeit"] + jetzt - t0, vorher["laeufe"])
            t_roh = jetzt

    zeit_ok = lambda: grenze is None or time.time() - t0 < grenze
    it = iter(offen)
    if prozesse == 1:
        for i in it:
            if not zeit_ok():
                break
            nimm(i, _lauf(jobs[i]))
    else:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
        laufend = {}
        with ProcessPoolExecutor(prozesse, mp_context=mp.get_context("fork")) as ex:
            def nachlegen():
                while len(laufend) < prozesse and zeit_ok():
                    i = next(it, None)
                    if i is None:
                        return
                    laufend[ex.submit(_lauf, jobs[i])] = i
            nachlegen()
            while laufend:
                erledigt, _ = wait(list(laufend), return_when=FIRST_COMPLETED)
                for f in erledigt:
                    nimm(laufend.pop(f), f.result())
                nachlegen()
    dauer = time.time() - t0
    laeufe = vorher["laeufe"] + ([dict(start=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0)), s=round(dauer, 1),
                                       stapel=n_neu, prozesse=prozesse)] if n_neu else [])
    zeit = vorher["zeit"] + (dauer if n_neu else 0.0)   # ein Aufruf ohne offene Stapel wertet nur neu aus
    if roh:
        _roh_schreiben(roh, kennung, len(jobs), fertig, erg, zeit, laeufe)
    stand = None if len(fertig) == len(jobs) else "ZWISCHENSTAND %d/%d Stapel" % (len(fertig), len(jobs))
    pz = max([l["prozesse"] for l in laeufe] or [prozesse])
    info = _info(schnell, erg, zeit, pz, teile, bloecke, stand)
    info["laeufe"] = laeufe
    txt = auswertung(erg, info)
    print(txt, end="")
    if aus:
        with open(aus, "w") as f:
            f.write(txt)
        print("geschrieben: %s" % aus)
    print("dieser Aufruf: %d Stapel in %.0f s; insgesamt %d/%d fertig" % (n_neu, dauer, len(fertig), len(jobs)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--hilfe", "--help"):
        print(__doc__)
    else:
        main(sys.argv[1:])
