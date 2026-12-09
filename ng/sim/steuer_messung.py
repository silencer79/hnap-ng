#!/usr/bin/env python3
"""steuer_messung.py – Monte-Carlo-Messung der Steuerkanäle von HNAP-NG (Modell steuer.py). Jeder Aufruf misst einen
Teil mit höchstens 4 Prozessen (OMP_NUM_THREADS=1) in weniger als 600 s und hängt seine Zeilen an
ergebnis/steuer.tsv an; „auswertung“ schreibt daraus ergebnis/steuer.txt. Es/N0 je Datenzelle wie leiter.txt.

Aufrufe (ES = Liste der Es/N0 in dB, Komma getrennt; ein Prozess je Punkt):
  bler BED ART KODE ES [MAX]     Blockfehlerrate (BED, ART, KODE auch als Komma-Liste; ES auch als Bereich a:b:Schritt). BED: i (AWGN, Kanal bekannt) | ii (Schätzung aus einem REF, Ablage
                                 bekannt) | iii (wie ii, Ablage unbekannt und aus dem REF geschätzt; je Block zufällig
                                 0, ±200, ±400 Hz und Versatz −2 … +1) | iiif<Hz>v<n> (eine feste Kombination) |
                                 iv30 / iv90 (wie ii mit dem Schwund der Strecke, 30 bzw. 90 Hz).
                                 ART: SE (ein AL4-Wort; AL1 = SE0, AL2 = SE0 + SE1 aus demselben Wort, verschachtelt) |
                                 SB | RA. KODE: T3 | T2. Beide Dekoder (gleit, fest). MAX Blöcke je Punkt (Vorgabe 12000)
  korrektur BED ART ES            Teil K: Pilotkorrektur keine/mittel/dreh/gerade (T3, gleit)
  umlauf FMT KODE ES              Teil U: zyklischer Viterbi U = 2, 3, 4, 6 und ML, Gauß-Softwerte (AWGN, Kanal bekannt)
  skala BED ART KODE ES           Teil Q: Softbit-Skala Q = 8, 16, 24, 32, 48 für „fest“
  blind FALL ES [ZAHL]            Teil B: FALL rausch (SE leer) | fremd (4 AL1-Worte fremder Kennungen) |
                                  eigen1 / eigen4 (eigenes AL1-Wort in SE2 neben 3 fremden bzw. eigenes AL4-Wort);
                                  Kode T3 und T2, Dekoder gleit; Fehlannahmen und Verfehlungen je Unterrahmen
  ton FALL ES [ZAHL]              Teil T: FALL t1 … t5 (ein Sender, 1 … 5 Töne) | nachbar (Ziel −3 dB zwischen zwei
                                  Sendern +3 dB) | leer (leerer Ton zwischen zwei Sendern +3 dB) | voll (Ziel −3 dB,
                                  alle 43 übrigen Träger je ein Sender +3 dB) | vollleer; jeder Sender Versatz zufällig
                                  −2 … +2, Ablage ±100 Hz (Anhang: leer30 = ±30 Hz), Sendefilter G33
  ablage ES                       Teil A: Effektivwert des Ablagefehlers aus den Hälften eines REF (wahre Ablage ±400 Hz)
  auswertung                      ergebnis/steuer.txt aus ergebnis/steuer.tsv

Neue Lage (C1.1; steuer.py Abschnitt „Neue Lage“) – eigene Dateien ergebnis/steuer_c.tsv → ergebnis/steuer_c.txt, die
alte Lage (steuer.tsv/.txt) bleibt unberührt:
  cbler BED SENDUNG KODE ES [DEK] [MAX] [KORR]
                                 Blockfehlerrate der neuen Lage (DEK „-“ = Vorgabe). KORR (nur i/ii/iii/iv): Korrektur
                                 für alle Blöcke statt der Vorgabe, z. B. keine | wiener:0.05:0.01 (τ0:τ1) – Spalte var,
                                 gleiche Blöcke wie die Vorgabe (gepaarter Vergleich); die Tabelle nimmt nur var „-“. BED: i (Kanal bekannt) | ii (Schätzung aus der SREF,
                                 Ablage bekannt) | iin (Ablage nachgeführt: je Verbindung Ablage gleichverteilt ±400 Hz,
                                 14 Unterrahmen, gezählt ab dem 9., Kontext nur aus dem Steuerbereich, je Klasse ein
                                 eigener Kontext) | iii (Ablage unbekannt 0/±200/±400 Hz, Versatz −2 … +1, n = 0) |
                                 iv30 / iv90 (wie ii mit dem Schwund der Strecke). SENDUNG: 3al1 (drei AL1-Worte in SE0,
                                 SE1, SE2; Zeilen AL1 je SE und Klasse) | al3 (ein AL3-Wort; Zeilen AL3 K0, AL2 K0, AL2 KU
                                 aus dessen ersten 160 Bit). DEK: Komma-Liste fest/gleit (Vorgabe T2 fest, T3 gleit).
                                 ES auch als Bereich a:b:Schritt; ein Prozess je Punkt. MAX Blöcke je Punkt (12000).
  cblind FALL ES [ZAHL]          Blindsuche (T2 fest): leer (Steuerbereich ohne Steuerwort, Piloten gesendet; Fehlannahme
                                 je Kennung über 1024 Prüfkennungen und für 0xFFFF/0xFFFE, je Klasse) | k0 (eigenes AL3-
                                 Wort) | ku (eigenes AL2-Wort, fremdes AL1 in SE2) | kt (eigenes AL1 in SE2, fremde AL1 in
                                 SE0/SE1): verfehlt / falsch / direkt je Unterrahmen
  cablage FALL ES                Restablage der Nachführung je Klasse (wie iin, ohne Dekoder; 4000 Verbindungen):
                                 FALL voll (AL3-Wort) | leer (ohne Steuerwort, Piloten gesendet) | leer0 (ohne Piloten)
  stufe0 BED ES [MAX]            Stufe 0 (QPSK 1/5, Datenschlitz, schlitz_fest bitgenau + ldpc_fest) im Kanal dieses
                                 Modells: BED ii (Ablage bekannt) | iii | iv30 | iv90 wie oben (ohne Kanalmittelung)
  causwertung                    ergebnis/steuer_c.txt aus ergebnis/steuer_c.tsv
  Zufallsfolgen: je Punkt aus (Teil, Bedingung, Sendung, Kode, Es/N0, Lauf); Lauf = Umgebung STEUER_C_LAUF (Vorgabe 0).
  Wiederholt man einen Punkt mit gleichem Lauf, gilt in der Auswertung nur die letzte Zeile (keine Doppelzählung
  gleicher Blöcke); mit neuem Lauf kommen neue Blöcke dazu und werden addiert.

C3.3 (einbau_plan_c.md §5.3; Formen 2 und 3, Blockarten 1 und 2, T3 mit ng_tbv – alles in Festkomma: schlitz_fest
Kopf „Formen 2 und 3“, steuer_fest Kopf „T3 und Blockarten“, tbv_fest) – eigene Dateien ergebnis/steuer_c3.tsv →
ergebnis/steuer_c3.txt; alle Teile oben bleiben unberührt:
  c3blk ART BED ES [MAX]         Systemblock (ART SB) bzw. Anfrage (RA), gepaart: dieselben Abtastströme durch den
                                 Gleitkomma-Weg von steuer.txt (steuer.empfang_geschaetzt → viterbi_gleit T3) und den
                                 Festkomma-Weg (schlitz_fest Form 2/3 → Softwerte s6 → Ringsumme, Softbit {z, m}, ng_tbv,
                                 Prüfsumme, block ≠ 0). BED: ii (Ablage bekannt) | iii (Ablage 0/±200/±400 Hz und Versatz
                                 −2 … +1 unbekannt, Kontext n = 0) | iv30 / iv90 (wie ii mit dem Schwund der Strecke) |
                                 iin (nur SB: Ablage je Verbindung ±400 Hz, Kontext nachgeführt aus 8 Steuerbereichen je
                                 Rahmen und den Systemblöcken selbst, eingeschwungen) | v30 / v100 (Vorwissen „Ablage 0“,
                                 wahre Ablage ±30 bzw. ±100 Hz: Kontext n = 1, dtheta = 0) | o30 / o100 (dieselbe Ablage
                                 ohne Vorwissen, Kontext n = 0). In den Zweigen ohne Vorwissen zusätzlich der
                                 Gleitkomma-Weg mit der Steigung der Naht (dreh_ref, Spalte f_gref).
  c3sw BED SENDUNG ES [MAX]      Steuerworte mit T3 ganz in Festkomma (Form 1 → ng_tbv) je Zeile und Klasse wie cbler:
                                 BED ii | iin (14 Unterrahmen je Verbindung, gezählt ab dem 9., Festkomma-Kontext);
                                 SENDUNG 3al1 | al3. Daraus die Schwellen für ngm_dci.c (Naht C3 §13 N14).
  c3rausch ART FALL [ZAHL]       Formen 2/3 ohne Sendesignal, ART SB | RA: FALL rausch (weißes Rauschen), eins (Abtastwerte
                                 −1, 0, +1), stille (Nullstrom); beide Zweige (mit und ohne Vorwissen); gezählt: Prüfsumme
                                 stimmt, block = 0, gültig gemeldet. ZAHL Blöcke je Prozess (4 Prozesse, Vorgabe 50000).
  c3auswertung                   ergebnis/steuer_c3.txt aus ergebnis/steuer_c3.tsv
  Umgebung: STEUER_C3_LAUF (Vorgabe 0) wählt neue Zufallsfolgen – Zeilen verschiedener Läufe werden addiert, bei
  gleichem Lauf gilt die letzte; STEUER_C3_FRIST (Vorgabe 420 s) = Rechenzeit je Aufruf (auf die Punkte verteilt,
  höchstens 4 Prozesse); STEUER_C3_TSV / STEUER_C3_TXT leiten die Dateien um (Probeläufe).
"""
import os
import sys
import time
import zlib
from multiprocessing import Pool

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import steuer as st                               # noqa: E402

TSV = os.environ.get("STEUER_TSV", os.path.join(HIER, "ergebnis", "steuer.tsv"))      # Umleitung nur für Probeläufe
TXT = os.environ.get("STEUER_TXT", os.path.join(HIER, "ergebnis", "steuer.txt"))
KOPF = "teil\tbed\tfmt\tkode\tdek\tvar\tesn0_db\tbloecke\tfehler\trate\tzeit_s\n"
FRIST = 540.0                                     # s je Aufruf
STAPEL = 1000
ZIEL_FEHLER = 100
CFO_III = (0.0, 200.0, -200.0, 400.0, -400.0)
VERSATZ_III = (-2, -1, 0, 1)
STUFE0_1PROZ = -0.31                              # leiter.txt:4 (QPSK 1/5, 1 %, Schätzung aus einer Sendung)


def _rng(*schluessel):
    return np.random.default_rng(zlib.crc32(repr(schluessel).encode()))


def _bed(bed, B, rng):
    """Bedingung → (kanal-Argumente, Empfang-Argumente, bekannt?)"""
    if bed == "i":
        return {}, None, True
    if bed == "ii":
        return {}, dict(vorwissen=True), False
    if bed.startswith("iv"):
        return dict(schwund_hz=float(bed[2:])), dict(vorwissen=True), False
    if bed == "iii":
        return dict(cfo_hz=rng.choice(CFO_III, B), versatz=rng.choice(VERSATZ_III, B)), dict(vorwissen=False), False
    if bed.startswith("iiif"):
        f, v = bed[4:].split("v")
        return dict(cfo_hz=float(f), versatz=int(v)), dict(vorwissen=False), False
    raise ValueError(bed)


def _formate(art):
    return ("AL1", "AL2", "AL4") if art == "SE" else (art,)


def _empfang(bed, art, kode, es, B, rng, korrektur=None):
    """ein Stapel: Sendebits und Softwerte (B, E) des Blocks"""
    fmt = "AL4" if art == "SE" else art
    K = st.FORMATE[fmt][0]
    nutz = st.zufall_nutz(rng, B, fmt)
    ek = rng.integers(1, 0xFFF0, B)
    bits = st.block_bits(nutz, fmt, ek)
    E = 80 * len(st.LAGE[art])
    x, nr = st.strom(st.sende_bits(bits, kode, E), art, rng)
    kw, ew, bek = _bed(bed, B, rng)
    r, Hk = st.kanal(x, rng, es, **kw)
    if bek:
        llr = st.empfang_bekannt(r, nr, art, Hk, es)
    else:
        llr = st.empfang_geschaetzt(r, nr, art, korrektur=korrektur, pegel_db=0.0 if es >= 10 else -6.0, **ew)
    return bits, llr, K


def _zeile(teil, bed, fmt, kode, dek, var, es, b, f, zeit):
    return "%s\t%s\t%s\t%s\t%s\t%s\t%.2f\t%d\t%d\t%.6g\t%.0f\n" % (teil, bed, fmt, kode, dek, var, es, b, f, f / max(b, 1), zeit)


# ---------------------------------------------------------------------------------------------------- Teile
def _fertig(z):
    """Punkt eines Formats fertig: genug Fehler, über 50 % oder nach 4000 Blöcken unter 0,2 %"""
    return z[0] >= STAPEL and (z[1] >= ZIEL_FEHLER or z[1] > 0.5 * z[0] or (z[0] >= 4000 and z[1] < 0.002 * z[0]))


def punkt_bler(a):
    bed, art, kode, es, mx, frist = a
    rng = _rng("bler", bed, art, kode, es)
    t0 = time.time()
    zaehl = {(f, d): [0, 0] for f in _formate(art) for d in ("gleit", "fest")}
    while True:
        bits, llr, K = _empfang(bed, art, kode, es, STAPEL, rng)
        for fmt in _formate(art):
            for dek in ("gleit", "fest"):
                z = zaehl[(fmt, dek)]
                if _fertig(z):
                    continue
                dec = st.dekodiere(llr[:, :st.E_von(fmt)], kode, K, dek, q=st.SKALA_FEST[fmt])
                z[0] += STAPEL
                z[1] += int((dec != bits).any(1).sum())
        offen = [z for z in zaehl.values() if not _fertig(z)]
        n = max(z[0] for z in zaehl.values())
        if not offen or n >= mx or time.time() - t0 > frist:
            break
    return [_zeile("bler", bed, f, kode, d, "-", es, z[0], z[1], time.time() - t0) for (f, d), z in zaehl.items()]


def punkt_korrektur(a):
    bed, art, es, mx, frist = a
    rng = _rng("korrektur", bed, art, es)
    t0 = time.time()
    arten = ("keine", "mittel", "dreh", "gerade", "wiener", "wiener:0.06:0.01", "wiener:0.3:0.06")
    zaehl = {(f, k): [0, 0] for f in _formate(art) for k in arten}
    while time.time() - t0 < frist and min(z[0] for z in zaehl.values()) < mx:
        zust = rng.bit_generator.state
        for k in arten:
            rng.bit_generator.state = zust                                  # gleiche Blöcke für alle Korrekturen
            bits, llr, K = _empfang(bed, art, "T3", es, STAPEL, rng, korrektur=k)
            for fmt in _formate(art):
                dec = st.dekodiere(llr[:, :st.E_von(fmt)], "T3", K)
                zaehl[(fmt, k)][0] += STAPEL
                zaehl[(fmt, k)][1] += int((dec != bits).any(1).sum())
    return [_zeile("K", bed, f, "T3", "gleit", k, es, z[0], z[1], time.time() - t0) for (f, k), z in zaehl.items()]


def punkt_umlauf(a):
    fmt, kode, es, mx, frist = a
    rng = _rng("umlauf", fmt, kode, es)
    t0 = time.time()
    K = st.FORMATE[fmt][0]
    # gleit: U2 … U6, ML; fest (Q = 24): F3/F4/F6 = Arithmetik und Ablauf von hnap_viterbi27 mit U = 3/4/6,
    # o6 = U 6 mit Anfang 0 und bestem Endzustand, o6m = wie o6 mit voller Zweigmetrik (Σ + 1) >> 0 statt >> 5
    vars_ = ("U2", "U3", "U4", "U6", "ML", "F3", "F4", "F6", "o6", "o6m")
    zaehl = {v: [0, 0] for v in vars_}
    n = len(st.POLY[kode])
    while time.time() - t0 < frist and zaehl["ML"][0] < mx:
        bb = rng.integers(0, 2, (STAPEL, K), dtype=np.uint8)
        e = st.anpassen(st.kodiere(bb, kode), st.E_von(fmt))
        n0 = 10 ** (-es / 10)
        llr = ((2 * np.sqrt(2.0) / n0) * ((1 - 2.0 * e) / np.sqrt(2) + rng.standard_normal(e.shape) * np.sqrt(n0 / 2))).astype(np.float32)
        sb = st.softbits_fest(st.zurueck(llr, n, K), st.SKALA_FEST[fmt])
        for v in vars_:
            if v == "ML":
                dec = st.dekodiere(llr, kode, K, "ml")
            elif v.startswith("U"):
                dec = st.dekodiere(llr, kode, K, U=int(v[1:]))
            elif v.startswith("F"):
                dec = st.viterbi_fest(sb, kode, U=int(v[1:]))
            else:
                dec = st.viterbi_fest(sb, kode, U=6, wie_fpga=False, schieb=0 if v == "o6m" else 5)
            zaehl[v][0] += STAPEL
            zaehl[v][1] += int((dec != bb).any(1).sum())
    return [_zeile("U", "i", fmt, kode, "fest" if v[0] in "Fo" else "gleit", v, es, z[0], z[1], time.time() - t0)
            for v, z in zaehl.items()]


def punkt_skala(a):
    bed, art, kode, es, mx, frist = a
    rng = _rng("skala", bed, art, kode, es)
    t0 = time.time()
    qs = (8.0, 16.0, 24.0, 32.0, 48.0)
    zaehl = {(f, q): [0, 0] for f in _formate(art) for q in qs}
    zg = {f: [0, 0] for f in _formate(art)}
    while time.time() - t0 < frist and zg[_formate(art)[0]][0] < mx:
        bits, llr, K = _empfang(bed, art, kode, es, STAPEL, rng)
        for fmt in _formate(art):
            dec = st.dekodiere(llr[:, :st.E_von(fmt)], kode, K)
            zg[fmt][0] += STAPEL
            zg[fmt][1] += int((dec != bits).any(1).sum())
            for q in qs:
                dec = st.dekodiere(llr[:, :st.E_von(fmt)], kode, K, "fest", q=q)
                zaehl[(fmt, q)][0] += STAPEL
                zaehl[(fmt, q)][1] += int((dec != bits).any(1).sum())
    aus = [_zeile("Q", bed, f, kode, "fest", "q%g" % q, es, z[0], z[1], time.time() - t0) for (f, q), z in zaehl.items()]
    return aus + [_zeile("Q", bed, f, kode, "gleit", "-", es, z[0], z[1], time.time() - t0) for f, z in zg.items()]


def punkt_blind(a):
    fall, es, zahl, frist, teil = a
    rng = _rng("blind", fall, es, teil)
    t0 = time.time()
    aus = []
    for kode in ("T3", "T2"):
        n = falsch = verfehlt = direkt = 0
        while n < zahl and time.time() - t0 < frist / 2 * (1 if kode == "T3" else 2):
            B = STAPEL
            eigen = rng.integers(1, 0xFFF0, B)
            fremd = (eigen[:, None] + rng.integers(1, 0xFFE0, (B, 4))) % 0xFFF0 + 1     # nie gleich der eigenen
            nutz = rng.integers(0, 2, (B, 4, 20), dtype=np.uint8)
            if fall == "rausch":
                z = np.zeros((B, 160), dtype=np.complex128)
            elif fall in ("fremd", "eigen1"):
                ek = fremd.copy()
                if fall == "eigen1":
                    ek[:, 2] = eigen
                z = np.concatenate([st.sende_bits(st.steuerwort(nutz[:, s], ek[:, s]), kode, 80) for s in range(4)], axis=1)
            elif fall == "eigen4":
                z = st.sende_bits(st.steuerwort(nutz[:, 2], eigen), kode, 320)
            else:
                raise ValueError(fall)
            x, nr = st.strom(z, "SE", rng)
            r, _ = st.kanal(x, rng, es)
            llr = st.empfang_geschaetzt(r, nr, "SE", vorwissen=True)
            gef, nb, welch, tr = st.blindsuche(llr, kode, eigen)
            gesendet = fall in ("eigen1", "eigen4")
            if gesendet:
                richtig = gef & (nb == nutz[:, 2]).all(1)
                falsch += int((gef & ~richtig).sum())
                verfehlt += int((~gef).sum())
                c = 2 if fall == "eigen1" else 6
                fmt, se = st.KANDIDATEN[c]
                dec = st.dekodiere(np.concatenate([llr[:, 80 * s:80 * (s + 1)] for s in se], axis=1), kode, 36)
                direkt += int(((dec[:, :20] != nutz[:, 2]).any(1) | (st.kennung_aus(dec) != eigen)).sum())
            else:
                falsch += int(gef.sum())
            n += B
        aus.append(_zeile("B", fall, "SE", kode, "gleit", "falsch", es, n, falsch, time.time() - t0))
        if fall in ("eigen1", "eigen4"):
            aus.append(_zeile("B", fall, "SE", kode, "gleit", "verfehlt", es, n, verfehlt, time.time() - t0))
            aus.append(_zeile("B", fall, "SE", kode, "gleit", "direkt", es, n, direkt, time.time() - t0))
    return aus


def punkt_ablage(a):
    """Teil A: Fehler der Ablageschätzung aus den Hälften EINES REF (wie Anfangsschlitz), wahre Ablage gleichverteilt ±400 Hz"""
    es, mx, frist = a
    rng = _rng("ablage", es)
    t0 = time.time()
    fehler = []
    while len(fehler) < mx and time.time() - t0 < frist:
        nutz = st.zufall_nutz(rng, STAPEL, "AL4")
        x, nr = st.strom(st.sende_bits(st.steuerwort(nutz, rng.integers(1, 0xFFF0, STAPEL)), "T3", 320), "SE", rng)
        cfo = rng.uniform(-400.0, 400.0, STAPEL)
        r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
        _, zw = st.empfang_geschaetzt(r, nr, "SE", vorwissen=False, pegel_db=0.0 if es >= 10 else -6.0, zwischen=True)
        fehler.extend((st.sf.ablage_hz(zw["Z"]["dtheta"]) - cfo).tolist())
    f = np.asarray(fehler)
    return [_zeile("A", "iii", "SE", "-", "-", "rms_hz=%.1f" % np.sqrt(np.mean(f * f)), es, len(f), int((np.abs(f) > 100).sum()),
                   time.time() - t0)]


def _ton_sender(fall, B, rng):
    """Fall = Grundname + wahlweise Betrag der Ablage in Hz (leer30 = leer mit ±30 Hz; Vorgabe 100 Hz)"""
    hz = 100.0
    if not fall.startswith("t"):
        kern = fall.rstrip("0123456789")
        hz, fall = (float(fall[len(kern):]) if fall != kern else 100.0), kern

    def zuf():
        return dict(versatz=rng.integers(-2, 3, B), cfo_hz=rng.choice([-hz, hz], B))
    ziel = 10
    if fall.startswith("t"):
        T = int(fall[1:])
        return [dict(traeger=list(st.TON_TRAEGER[:T]), **zuf())], list(st.TON_TRAEGER[:T]), None
    nachb = [9, 11] if fall in ("nachbar", "leer") else [i for i in range(st.NT) if i != ziel]
    s = [dict(traeger=[i], pegel_db=3.0, **zuf()) for i in nachb]
    if fall in ("nachbar", "voll"):
        return s + [dict(traeger=[ziel], pegel_db=-3.0, **zuf())], [ziel], None
    return s, [], ziel


def punkt_ton(a):
    fall, es, zahl, frist = a
    rng = _rng("ton", fall, es)
    t0 = time.time()
    n = verf = fa = nfa = 0
    while n < zahl and time.time() - t0 < frist:
        B = 2000
        sender, gesendet, leer = _ton_sender(fall, B, rng)
        erk, _, _ = st.toene(sender, es, B, rng)
        if gesendet:
            verf += int((~erk[:, gesendet]).sum())
            n += B * len(gesendet)
        else:
            n += B
        if leer is not None:
            fa += int(erk[:, leer].sum())
            nfa += B
        elif fall.startswith("t"):
            rest = [i for i in range(st.NT) if i not in gesendet]
            fa += int(erk[:, rest].sum())
            nfa += B * len(rest)
    aus = []
    if fall.rstrip("0123456789") not in ("leer", "vollleer"):
        aus.append(_zeile("T", fall, "Ton", "-", "-", "verfehlt", es, n, verf, time.time() - t0))
    if nfa:
        aus.append(_zeile("T", fall, "Ton", "-", "-", "fehlalarm", es, nfa, fa, time.time() - t0))
    return aus


# ---------------------------------------------------------------------------------------------------- Auswertung
def lies():
    z = []
    if not os.path.exists(TSV):
        return z
    for s in open(TSV).read().splitlines()[1:]:
        f = s.split("\t")
        z.append(dict(teil=f[0], bed=f[1], fmt=f[2], kode=f[3], dek=f[4], var=f[5], es=float(f[6]), b=int(f[7]),
                      f=int(f[8])))
    return z


def kurve(zeilen, **sel):
    """zusammengefasste Punkte (es, Blöcke, Fehler) einer Auswahl, nach Es/N0 sortiert"""
    d = {}
    for z in zeilen:
        if all(z[k] == v for k, v in sel.items()):
            p = d.setdefault(z["es"], [0, 0])
            p[0] += z["b"]
            p[1] += z["f"]
    return [(e, b, f) for e, (b, f) in sorted(d.items())]


def schwelle(pkt, ziel):
    """Es/N0 beim Schnitt mit ziel (linear in log10 der Rate, wie fec_vergleich.schwelle); None, wenn nicht eingegrenzt"""
    p = [(e, max(f, 0.5) / b) for e, b, f in pkt]
    for (e0, r0), (e1, r1) in zip(p, p[1:]):
        if r0 >= ziel > r1:
            return e0 + (np.log10(ziel) - np.log10(r0)) / (np.log10(r1) - np.log10(r0)) * (e1 - e0)
    return None


def _u(pkt, ziel):
    """grobe Unsicherheit der Schwelle (dB): ±1 σ der Fehlerzahl an den beiden einschließenden Punkten"""
    p = [(e, b, f) for e, b, f in pkt]
    for (e0, b0, f0), (e1, b1, f1) in zip(p, p[1:]):
        r0, r1 = max(f0, 0.5) / b0, max(f1, 0.5) / b1
        if r0 >= ziel > r1:
            st_ = (np.log10(r0) - np.log10(r1)) / (e1 - e0)                 # Dekaden je dB
            s = np.sqrt(1 / max(f0, 1) + 1 / max(f1, 1)) / 2 / np.log(10)
            return s / st_, min(f0, f1), b0 + b1
    return None


def anstieg(pkt, ziel):
    """Es/N0, bei dem eine steigende Rate ziel zum ersten Mal überschreitet (linear in log10); None, wenn nicht"""
    p = [(e, max(f, 0.5) / b) for e, b, f in pkt]
    for (e0, r0), (e1, r1) in zip(p, p[1:]):
        if r0 < ziel <= r1:
            return e0 + (np.log10(ziel) - np.log10(r0)) / (np.log10(r1) - np.log10(r0)) * (e1 - e0)
    return None


def auswertung():
    zl = lies()
    aus = []

    def w(s=""):
        aus.append(s)

    def sw(bed, fmt, kode, dek="gleit", ziel=0.01, teil="bler"):
        return schwelle(kurve(zl, teil=teil, bed=bed, fmt=fmt, kode=kode, dek=dek), ziel)

    def fz(v, nk=2):
        return "  –  " if v is None else ("%+.*f" % (nk, v))

    def d(a, b):
        return None if (a is None or b is None) else b - a

    pe = {"AL1": "+3,9  (PE:83)", "AL2": "+0,05 (PE:83)", "AL4": "−3,3  (PE:83)", "SB": "−5,0  (PE:109)",
          "RA": "−3,55 (PE:110)"}
    zellen = {"AL1": 40, "AL2": 80, "AL4": 160, "SB": 360, "RA": 160}
    FMT = ("AL1", "AL2", "AL4", "SB", "RA")
    BED = ("i", "ii", "iii", "iv30", "iv90")
    s = {(f, k, dk, b): sw(b, f, k, dk) for f in FMT for k in ("T3", "T2") for dk in ("gleit", "fest") for b in BED}
    tk = {f: schwelle(kurve(zl, teil="T", bed=f, var="verfehlt"), 0.01) for f in ("t1", "t2", "t3", "t4", "t5", "nachbar", "voll")}
    fa = {(f, z): anstieg(kurve(zl, teil="T", bed=f, var="fehlalarm"), z)
          for f in ("leer", "leer30", "leer10", "vollleer", "vollleer30") for z in (3e-3, 1e-2)}
    abl = {z["es"]: z["var"].split("=")[1] for z in zl if z["teil"] == "A"}

    w("HNAP-NG Steuerkanäle (Stufe C) – Schwellen gemessen mit ng/sim/steuer_messung.py (Modell steuer.py), Rohdaten steuer.tsv.")
    w("Es/N0 je Datenzelle wie leiter.txt. 1-%-Schwelle der Blockfehlerrate in dB, Dekoder gleit (zyklischer Viterbi U = 4);")
    w("„fest“ = Arithmetik des vorhandenen hnap_viterbi27 (u8-Softbits, 4-bit-Zweigmetrik). (i) AWGN, Kanal bekannt; (ii) Kanal und")
    w("Rauschen aus EINEM NG-REF, Ablage bekannt; (iii) wie (ii), Ablage unbekannt (0/±200/±400 Hz) und Versatz −2…+1; (iv) wie")
    w("(ii) mit dem Schwund der Strecke (m2_system.py:27) bei 30/90 Hz. Reserve = Stufe 0 (QPSK 1/5, −0,31 dB bei 1 %, leiter.txt:4)")
    w("minus Schwelle (ii) gleit; positiv = Steuerkanal trägt weiter. Entwurf PE = ng/mac/protokoll_entwurf.md (40 Träger: 36/72/")
    w("144 Zellen für AL1/2/4, 324 für den Systemblock, 144 für die RA; einbau_plan.md:155 nennt die Neurechnung offen).")
    w("")
    w("Format Kode Zellen | Entwurf 1 %     | (i) bek. | (ii) gesch. | (ii) fest | (iii) Abl.+Vers. | (iv) 30 Hz | (iv) 90 Hz | Reserve (ii)")
    for f in FMT:
        for k in ("T3", "T2"):
            g = lambda b, dk="gleit": s[(f, k, dk, b)]                     # noqa: E731
            w("%-4s   %s  %4d  | %-14s |  %s  |   %s    |  %s   |      %s       |   %s   |   %s   |   %s" % (
                f, k, zellen[f], pe[f], fz(g("i")), fz(g("ii")), fz(g("ii", "fest")), fz(g("iii")), fz(g("iv30")),
                fz(g("iv90")), fz(d(g("ii"), STUFE0_1PROZ))))
    w("Ton, 1 je Sender   | −3,6 (PE:16, 99,1 %% bei −3,5: PE:96) | Verfehlrate 1 %% bei P_FA 1e-3 je Ton: %s dB (G33, Versatz ±2, ±100 Hz);"
      " Reserve %s" % (fz(tk["t1"]), fz(d(tk["t1"], STUFE0_1PROZ))))
    w("Ton, 5 je Sender   | +3,4 (PE:96)    | %s dB je Ton (Leistung geteilt); 2/3/4 Töne: %s / %s / %s dB" % (
        fz(tk["t5"]), fz(tk["t2"]), fz(tk["t3"]), fz(tk["t4"])))
    w("Ton −3 dB, Nachbarn +3 dB          | %s dB zwischen zwei Sendern, %s dB bei allen 43 übrigen Trägern belegt (Nennpegel)" % (
        fz(tk["nachbar"]), fz(tk["voll"])))
    # ------------------------------------------------------------------ Folgerungen (höchstens 12 Zeilen)
    g = lambda f, k, b="ii", dk="gleit": s[(f, k, dk, b)]                  # noqa: E731
    r4, r4f = d(g("AL4", "T3"), STUFE0_1PROZ), d(g("AL4", "T2", dk="fest"), STUFE0_1PROZ)
    w("")
    w("Folgerungen (Zahlen aus der Tabelle und den Teilen unten):")
    w("1 Kode: T3 ist bei (ii) um %s / %s / %s dB (AL1/AL2/AL4) besser als T2, bei 90 Hz um %s dB (AL4), gegen T2 „fest“ (vorhandener" % (
        fz(d(g("AL1", "T3"), g("AL1", "T2"))), fz(d(g("AL2", "T3"), g("AL2", "T2"))), fz(d(g("AL4", "T3"), g("AL4", "T2"))),
        fz(d(g("AL4", "T3", "iv90"), g("AL4", "T2", "iv90")))))
    w("  Viterbi) um %s dB (AL4, ii); gleit gegen fest %s … %s dB. Reserve AL4: T3 %s, T2 fest %s dB → Empfehlung T3 (Viterbi mit 3 Soft-" % (
        fz(d(g("AL4", "T3"), g("AL4", "T2", dk="fest"))),
        fz(min(d(g(f, k), g(f, k, dk="fest")) for f in FMT for k in ("T3", "T2"))),
        fz(max(d(g(f, k), g(f, k, dk="fest")) for f in FMT for k in ("T3", "T2"))), fz(r4), fz(r4f)))
    w("  bits je Schritt, 9-bit-Pfadmetrik); Rückfall T2 mit hnap_viterbi27 unverändert (zyklische Softbit-Adresse, 222 Schritte) reicht auch.")
    w("2 AL4 reicht: (ii) %s dB = %s dB vor Stufe 0 (einmalige Schätzung), %s dB vor Stufe 0 mit Nachführung (−1,86 dB, NF:6). AL8" % (
        fz(g("AL4", "T3")), fz(r4), fz(d(g("AL4", "T3"), -1.86))))
    w("  (8 SE) gibt es in 4 Steuersymbolen nicht und ist nicht nötig; je Verdopplung gewinnt man %s dB (AL2→AL4, ii)." % (
        fz(d(g("AL4", "T3"), g("AL2", "T3")))))
    w("3 Ohne Vorwissen der Ablage (iii) braucht AL4 %s dB (%s dB schlechter als ii, %s dB hinter Stufe 0), die RA-Anfrage %s dB; Ablage-" % (
        fz(g("AL4", "T3", "iii")), fz(d(g("AL4", "T3"), g("AL4", "T3", "iii"))), fz(d(STUFE0_1PROZ, g("AL4", "T3", "iii"))),
        fz(g("RA", "T3", "iii"))))
    w("  fehler aus einem REF %s / %s / %s Hz (eff., −3 / 0 / +10 dB, Teil A) → DL-Ablage nachführen und den UL-Sender damit vorkorrigieren." % (
        abl.get(-3.0, "–"), abl.get(0.0, "–"), abl.get(10.0, "–")))
    w("4 Schwund 90 Hz: AL4 T3 %s dB, Systemblock %s dB, RA %s dB (ii: %s / %s / %s) – das Schwundloch bestimmt die Schwelle." % (
        fz(g("AL4", "T3", "iv90")), fz(g("SB", "T3", "iv90")), fz(g("RA", "T3", "iv90")), fz(g("AL4", "T3")), fz(g("SB", "T3")),
        fz(g("RA", "T3"))))
    w("5 Ton trägt: 1 Ton %s dB (%s dB vor Stufe 0), 5 Töne %s dB. Aber die Ablage benachbarter Sender leckt in den leeren Ton: P_FA 1e-2" % (
        fz(tk["t1"]), fz(d(tk["t1"], STUFE0_1PROZ)), fz(tk["t5"])))
    w("  ab %s dB (2 Nachbarn) bzw. %s dB (alle Träger belegt); mit ±30 Hz ab %s / %s dB, ±10 Hz ab %s dB → UL-Ablage ≤ 10–30 Hz nachführen." % (
        fz(fa[("leer", 1e-2)], 1), fz(fa[("vollleer", 1e-2)], 1), fz(fa[("leer30", 1e-2)], 1), fz(fa[("vollleer30", 1e-2)], 1),
        fz(fa[("leer10", 1e-2)], 1)))
    br = kurve(zl, teil="B", bed="rausch", kode="T3", var="falsch")
    bf = kurve(zl, teil="B", bed="fremd", kode="T3", var="falsch")
    bv = kurve(zl, teil="B", bed="eigen4", kode="T3", var="verfehlt")
    bd = kurve(zl, teil="B", bed="eigen4", kode="T3", var="direkt")
    if br and bf and bv and bd:
        w("6 Blindsuche (7 Kandidaten, T3): Fehlannahme je Unterrahmen %.1e (SE leer) / %.1e (fremde Worte), Theorie 7·2^−16 = 1,1e-4;" % (
            br[0][2] / br[0][1], bf[0][2] / bf[0][1]) + " verfehlt %.2e statt %.2e direkt (AL4, %+.1f dB)." % (
            bv[0][2] / bv[0][1], bd[0][2] / bd[0][1], bv[0][0]))
    # ------------------------------------------------------------------ Einzelheiten
    w("")
    w("=" * 130)
    w("Einzelheiten. AL1/AL2 stammen aus dem gesendeten AL4-Wort (verschachtelte Ratenanpassung): AL1 = SE0 (4 Symbole vor dem REF),")
    w("AL2 = SE0 + SE1 – die ungünstigste Lage. Empfang „geschätzt“: schlitz_fest.empfange(bis=R8) am REF (DL 4), Pilotkorrektur")
    w("„wiener“ mit, „dreh“ ohne Vorwissen der Ablage (Teil K); Softbits für „fest“ mit Q = 24 (Teil Q), U = 6.")
    w("")
    w("±1σ der 1-%-Schwelle aus der Fehlerzahl der einschließenden Punkte, größter Wert über Formate, Kodes und Dekoder: " + "; ".join(
        "(%s) ±%.2f dB" % (b_, max(u_[0] for u_ in (_u(kurve(zl, teil="bler", bed=b_, fmt=f, kode=k, dek=dk), 0.01) for f in FMT
                                                     for k in ("T3", "T2") for dk in ("gleit", "fest")) if u_ is not None))
        for b_ in BED))
    w("Zahl der Blöcke und Fehler an den Punkten, die die 1-%-Schwelle (ii) einschließen, und ±1σ der Schwelle aus der Fehlerzahl:")
    for f in FMT:
        txt = []
        for k in ("T3", "T2"):
            for dk in ("gleit", "fest"):
                u = _u(kurve(zl, teil="bler", bed="ii", fmt=f, kode=k, dek=dk), 0.01)
                txt.append("%s/%s %s" % (k, dk, "–" if u is None else "±%.2f dB (≥ %d Fehler, %d Blöcke)" % u))
        w("  %-4s %s" % (f, "; ".join(txt)))
    w("Schwund: Kurven mit steilem Abbruch, dort 0,25-dB-Punkte; Blöcke und Fehler je Punkt in steuer.tsv.")
    w("")
    w("1-%-Schwelle „fest“ (Arithmetik hnap_viterbi27) je Bedingung (i)/(ii)/(iii)/(iv30)/(iv90), dahinter Verlust gegen gleit:")
    for f in FMT:
        w("  %-4s %s" % (f, " | ".join("%s %s (%s)" % (k, " / ".join(fz(s[(f, k, "fest", b)]) for b in BED),
                                                     " / ".join(fz(d(s[(f, k, "gleit", b)], s[(f, k, "fest", b)])) for b in BED))
                                      for k in ("T3", "T2"))))
    w("T3 gegen T2 (Schwelle T2 − T3 in dB, gleit) je Bedingung (i)/(ii)/(iii)/(iv30)/(iv90); T3 gleit gegen T2 fest:")
    for f in FMT:
        w("  %-4s %s | %s" % (f, " / ".join(fz(d(s[(f, "T3", "gleit", b)], s[(f, "T2", "gleit", b)])) for b in BED),
                              " / ".join(fz(d(s[(f, "T3", "gleit", b)], s[(f, "T2", "fest", b)])) for b in BED)))
    w("10-%-Schwelle (gleit), (i)/(ii)/(iii)/(iv30)/(iv90):")
    for f in FMT:
        w("  %-4s %s" % (f, "; ".join("%s %s" % (k, " / ".join(fz(sw(b, f, k, ziel=0.1)) for b in BED)) for k in ("T3", "T2"))))
    if abl:
        w("")
        w("Teil A – Ablage aus den Hälften EINES REF (wahre Ablage gleichverteilt ±400 Hz, 20 000 Blöcke je Punkt), Effektivwert des")
        w("Fehlers und Anteil |Fehler| > 100 Hz: " + "; ".join("%+.0f dB %s Hz, %s" % (z["es"], z["var"].split("=")[1], "%.0f %%" % (100.0 * z["f"] / z["b"]))
                                                                for z in sorted([z for z in zl if z["teil"] == "A"], key=lambda z: z["es"])))
    k = [z for z in zl if z["teil"] == "K"]
    if k:
        w("")
        w("Teil K – Pilotkorrektur (T3, gleit, je Punkt dieselben Blöcke), Fehler/Blöcke für keine / mittel / dreh / gerade /")
        w("wiener (τ0 0,15, τ1 0,03, festgelegt) / wiener τ 0,06/0,01 / wiener τ 0,3/0,06:")
        for bed, f, es in sorted({(z["bed"], z["fmt"], z["es"]) for z in k}):
            vals = []
            for var in ("keine", "mittel", "dreh", "gerade", "wiener", "wiener:0.06:0.01", "wiener:0.3:0.06"):
                p = kurve(k, bed=bed, fmt=f, var=var, es=es)
                vals.append("%d/%d" % (p[0][2], p[0][1]) if p else "–")
            w("  %-5s %-4s %+5.1f dB: %s" % (bed, f, es, "  ".join(vals)))
    u = [z for z in zl if z["teil"] == "U"]
    if u:
        w("")
        w("Teil U – Umläufe des zyklischen Viterbi (AWGN, Gauß-Softwerte), Fehler für gleit U2 / U3 / U4 / U6 / ML | fest (Q 24)")
        w("wie hnap_viterbi27 mit U = 3 / 4 / 6 | U 6 mit Anfang 0 und bestem Endzustand, Zweigmetrik >> 5 / >> 0:")
        for f, kd, es in sorted({(z["fmt"], z["kode"], z["es"]) for z in u}):
            vals = []
            for var in ("U2", "U3", "U4", "U6", "ML", "F3", "F4", "F6", "o6", "o6m"):
                p = kurve(u, fmt=f, kode=kd, var=var, es=es)
                vals.append("%d" % p[0][2] if p else "–")
            nb = kurve(u, fmt=f, kode=kd, var="ML", es=es)
            w("  %-4s %s %+5.1f dB (%d Blöcke): %s | %s | %s" % (f, kd, es, nb[0][1] if nb else 0, " / ".join(vals[:5]),
                                                              " / ".join(vals[5:8]), " / ".join(vals[8:])))
        for f, kd in sorted({(z["fmt"], z["kode"]) for z in u}):
            sl = {v: schwelle(kurve(u, fmt=f, kode=kd, var=v), 0.01) for v in ("U3", "U4", "ML")}
            if all(v is not None for v in sl.values()):
                w("  %-4s %s: 1-%%-Schwelle U3 %+.2f, U4 %+.2f, ML %+.2f dB" % (f, kd, sl["U3"], sl["U4"], sl["ML"]))
    q = [z for z in zl if z["teil"] == "Q"]
    if q:
        w("")
        w("Teil Q – Softbit-Skala Q für „fest“ (ii, 6000 Blöcke je Punkt), Fehler für Q = 8 / 16 / 24 / 32 / 48 (in Klammern gleit):")
        for bed, f, kd, es in sorted({(z["bed"], z["fmt"], z["kode"], z["es"]) for z in q}):
            vals = []
            for var in ("q8", "q16", "q24", "q32", "q48", "-"):
                p = kurve(q, bed=bed, fmt=f, kode=kd, var=var, es=es)
                vals.append("%d" % p[0][2] if p else "–")
            w("  %-3s %-4s %s %+5.1f dB: %s (%s)" % (bed, f, kd, es, " / ".join(vals[:5]), vals[5]))
    ie = [z for z in zl if z["teil"] == "bler" and z["bed"].startswith("iiif") and z["dek"] == "gleit"]
    if ie:
        w("")
        w("(iii) je feste Kombination Ablage f (Hz) / Versatz v (Abtastwerte), T3 gleit, Fehler/Blöcke:")
        for f, kd, es in sorted({(z["fmt"], z["kode"], z["es"]) for z in ie}):
            vals = ["%s %d/%d" % (z["bed"][3:], z["f"], z["b"])
                    for z in sorted([z for z in ie if z["fmt"] == f and z["kode"] == kd and z["es"] == es], key=lambda z: z["bed"])]
            w("  %-4s %s %+5.1f dB: %s" % (f, kd, es, ", ".join(vals)))
    b = [z for z in zl if z["teil"] == "B"]
    if b:
        w("")
        w("Teil B – Blindsuche des UE über die 7 Kandidaten (gleit, Bedingung ii), je Unterrahmen. rausch = SE leer; fremd = 4 AL1-Worte")
        w("fremder Kennungen; eigen1 = eigenes AL1-Wort in SE2 neben 3 fremden; eigen4 = eigenes AL4-Wort. falsch = ein Kandidat mit")
        w("der eigenen Kennung, aber anderem Inhalt angenommen; verfehlt = eigenes Wort nicht gefunden; direkt = Blockfehler des")
        w("richtigen Kandidaten allein (Theorie für falsch bei rausch: 7·2^−16 = 1,07e-4):")
        for fall, kd, es in sorted({(z["bed"], z["kode"], z["es"]) for z in b}):
            vals = []
            for var in ("falsch", "verfehlt", "direkt"):
                p = kurve(b, bed=fall, kode=kd, var=var, es=es)
                if p:
                    vals.append("%s %d/%d = %.2e" % (var, p[0][2], p[0][1], p[0][2] / p[0][1]))
            w("  %-7s %s %+5.1f dB: %s" % (fall, kd, es, "; ".join(vals)))
    t = [z for z in zl if z["teil"] == "T"]
    if t:
        w("")
        w("Teil T – Tonsymbol: Schwelle c = %.2f·N̂0 (N̂0 aus M = %d Rauschzellen, P_FA 1e-3 je Ton); jeder Sender G33, Versatz zufällig" % (
            st.ton_schwelle(), st.M_RAUSCH))
        w("−2…+2, Ablage ±100 Hz (Anhang 30/10: ±30/±10 Hz). Es/N0:Rate je Punkt (Zahl der Töne je Punkt in steuer.tsv).")
        w("P_FA steigt über 3e-3 / 1e-2 ab: " + "; ".join("%s %s / %s dB" % (f, fz(fa[(f, 3e-3)], 1), fz(fa[(f, 1e-2)], 1))
                                                         for f in ("leer", "leer30", "leer10", "vollleer", "vollleer30")))
        for fall in ("t1", "t2", "t3", "t4", "t5", "nachbar", "nachbar30", "voll", "leer", "leer30", "leer10", "vollleer",
                     "vollleer30"):
            for var in ("verfehlt", "fehlalarm"):
                p = kurve(t, bed=fall, var=var)
                if p:
                    w("  %-10s %-9s %s" % (fall, var, "  ".join("%+.0f:%.1e" % (e, f_ / b_) for e, b_, f_ in p)))
    with open(TXT, "w") as fo:
        fo.write("\n".join(aus) + "\n")
    print("\n".join(aus))


# ==================================================================================================== Neue Lage (C1.1)
TSV_C = os.environ.get("STEUER_C_TSV", os.path.join(HIER, "ergebnis", "steuer_c.tsv"))     # Umleitung für Probeläufe
TXT_C = os.environ.get("STEUER_C_TXT", os.path.join(HIER, "ergebnis", "steuer_c.txt"))
KOPF_C = "teil\tbed\tfmt\tse\tklasse\tkode\tdek\tvar\tesn0_db\tbloecke\tfehler\trate\tlauf\tzeit_s\n"
LAUF_C = int(os.environ.get("STEUER_C_LAUF", "0"))
T_C, EIN_C = int(os.environ.get("STEUER_C_T", "14")), int(os.environ.get("STEUER_C_EIN", "8"))   # (ii-n): Unterrahmen je
#                                                   Verbindung, gezählt ab Unterrahmen EIN_C (Umgebung nur für Prüfläufe)
ZIEL_FEHLER_C = 100
ZEILEN_C = {"3al1": (("AL1", (0,), "K0"), ("AL1", (0,), "KU"), ("AL1", (1,), "K0"), ("AL1", (1,), "KU"),
                     ("AL1", (2,), "K0"), ("AL1", (2,), "KT")),
            "al3": (("AL3", (0, 1, 2), "K0"), ("AL2", (0, 1), "K0"), ("AL2", (0, 1), "KU"))}
STUFE0 = {"A": -0.31, "f": -0.91, "fkb": -1.86}   # leiter.txt:4, nachfuehrung.txt:6 (Spalten A, f, fkb)
PLAN_C = {"AL1": 3.29, "AL2": 0.42, "AL3": -0.98}  # einbau_plan_c.md §2.3 (T2 fest, ii)


def _se_text(se):
    return "".join(str(s) for s in se)


def _zeile_c(teil, bed, fmt, se, kl, kode, dek, var, es, b, f, zeit):
    return "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%.2f\t%d\t%d\t%.6g\t%d\t%.0f\n" % (
        teil, bed, fmt, se, kl, kode, dek, var, es, b, f, f / max(b, 1), LAUF_C, zeit)


def _pegel(es):
    return 0.0 if es >= 10 else -6.0


def _sendung_c(sendung, kode, B, rng):
    """→ Zellen (B, 120) und Sollworte je SE (Liste von 3 × (B, 36); bei al3 dreimal dasselbe Wort)"""
    if sendung == "3al1":
        worte = [st.steuerwort(st.zufall_nutz(rng, B, "AL1"), rng.integers(1, 0xFFF0, B)) for _ in range(3)]
        return np.concatenate([st.sende_bits(w, kode, 80) for w in worte], axis=1), worte
    w = st.steuerwort(st.zufall_nutz(rng, B, "AL1"), rng.integers(1, 0xFFF0, B))
    return st.sende_bits(w, kode, 240), [w, w, w]


def _bed_c(bed, B, rng):
    """Bedingung → (kanal-Argumente, Vorwissen der Ablage, Kanal bekannt?)"""
    if bed == "i":
        return {}, True, True
    if bed == "ii":
        return {}, True, False
    if bed.startswith("iv"):
        return dict(schwund_hz=float(bed[2:])), True, False
    if bed == "iii":
        return dict(cfo_hz=rng.choice(CFO_III, B), versatz=rng.choice(VERSATZ_III, B)), False, False
    if bed.startswith("iiif"):                                              # feste Kombination, z. B. iiif0v0
        f, v = bed[4:].split("v")
        return dict(cfo_hz=float(f), versatz=int(v)), False, False
    raise ValueError(bed)


def _dekodiere_zeile(llr, zeile, kode, dek):
    fmt, se, _ = zeile
    return st.dekodiere(np.concatenate([llr[:, 80 * s:80 * (s + 1)] for s in se], axis=1), kode, 36, dek,
                        q=st.SKALA_FEST_C)


def _fertig_c(z):
    return z[0] >= STAPEL and (z[1] >= ZIEL_FEHLER_C or z[1] > 0.5 * z[0] or (z[0] >= 4000 and z[1] < 0.002 * z[0]))


def punkt_cbler(a):
    bed, sendung, kode, deks, es, mx, frist, korr = a
    rng = _rng("cbler", bed, sendung, kode, es, LAUF_C)      # ohne korr: alle Korrekturen sehen dieselben Blöcke
    t0 = time.time()
    zeilen = [z for z in ZEILEN_C[sendung] if bed != "i" or z[2] == "K0"]
    klassen = sorted({z[2] for z in zeilen})
    zaehl = {(z, d): [0, 0] for z in zeilen for d in deks}
    abl = {k: [0.0, 0, 0, 0] for k in klassen}                # Σ Rest², Zahl, |Rest| > 100 Hz, verloren
    B = STAPEL

    def zaehle(llr, worte, k):
        for z in zeilen:
            if z[2] != k:
                continue
            for d in deks:
                c = zaehl[(z, d)]
                if _fertig_c(c):
                    continue
                dec = _dekodiere_zeile(llr, z, kode, d)
                c[0] += B
                c[1] += int((dec != worte[z[1][0]]).any(1).sum())

    while True:
        if bed == "iin":
            cfo = rng.uniform(-400.0, 400.0, B)
            ktx = {k: st.sf.Kontext(B) for k in klassen}
            for t in range(T_C):
                zl, worte = _sendung_c(sendung, kode, B, rng)
                x, nr = st.strom_c(zl, rng)
                r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
                for k in klassen:
                    llr, info = st.empfang_c(r, nr, st.KLASSEN_C[k], ktx=ktx[k], pegel_db=_pegel(es))
                    if t >= EIN_C:
                        rest = st.sf.ablage_hz(ktx[k].dtheta) - cfo
                        abl[k][0] += float((rest ** 2).sum())
                        abl[k][1] += B
                        abl[k][2] += int((np.abs(rest) > 100).sum())
                        abl[k][3] += int(info["Z"]["verloren"].sum())
                        zaehle(llr, worte, k)
                    ktx[k] = st.kontext_c(ktx[k], info)
        else:
            zl, worte = _sendung_c(sendung, kode, B, rng)
            x, nr = st.strom_c(zl, rng)
            kw, vw, bek = _bed_c(bed, B, rng)
            r, Hk = st.kanal(x, rng, es, **kw)
            for k in klassen:
                if bek:
                    llr = st.empfang_bekannt_c(r, nr, Hk, es)
                else:
                    llr, _ = st.empfang_c(r, nr, st.KLASSEN_C[k], vorwissen=vw, korrektur=korr, pegel_db=_pegel(es))
                zaehle(llr, worte, k)
        offen = [c for c in zaehl.values() if not _fertig_c(c)]
        n = max(c[0] for c in zaehl.values())
        if not offen or n >= mx or time.time() - t0 > frist:
            break
    zeit = time.time() - t0
    aus = [_zeile_c("bler", bed, z[0], _se_text(z[1]), z[2], kode, d, korr or "-", es, c[0], c[1], zeit)
           for (z, d), c in zaehl.items()]
    if bed == "iin":
        aus += [_zeile_c("An", bed, sendung, "-", k, kode, "-", "rms_hz=%.1f;verloren=%d" % (np.sqrt(v[0] / max(v[1], 1)), v[3]),
                         es, v[1], v[2], zeit) for k, v in abl.items()]
    return aus


def punkt_cablage(a):
    """Restablage der Nachführung (Kontext vor dem Unterrahmen gegen die wahre Ablage), je Klasse"""
    fall, es, zahl, frist = a
    rng = _rng("cablage", fall, es, LAUF_C)
    t0 = time.time()
    B = STAPEL
    abl = {k: [0.0, 0, 0, 0] for k in st.KLASSEN_C}
    while min(v[1] for v in abl.values()) < zahl * (T_C - EIN_C) and time.time() - t0 < frist:
        cfo = rng.uniform(-400.0, 400.0, B)
        ktx = {k: st.sf.Kontext(B) for k in st.KLASSEN_C}
        for t in range(T_C):
            if fall == "voll":
                zl, _ = _sendung_c("al3", "T2", B, rng)
                x, nr = st.strom_c(zl, rng)
            else:
                x, nr = st.strom_c(np.zeros((B, 120), dtype=np.complex128), rng, belegt=(False, False, False),
                                   piloten_immer=(fall == "leer"))
            r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
            for k, mk in st.KLASSEN_C.items():
                _, info = st.empfang_c(r, nr, mk, ktx=ktx[k], pegel_db=_pegel(es))
                if t >= EIN_C:
                    rest = st.sf.ablage_hz(ktx[k].dtheta) - cfo
                    abl[k][0] += float((rest ** 2).sum())
                    abl[k][1] += B
                    abl[k][2] += int((np.abs(rest) > 100).sum())
                    abl[k][3] += int(info["Z"]["verloren"].sum())
                ktx[k] = st.kontext_c(ktx[k], info)
    zeit = time.time() - t0
    return [_zeile_c("A", fall, "-", "e%d" % EIN_C, k, "-", "-", "rms_hz=%.1f;verloren=%d" % (np.sqrt(v[0] / max(v[1], 1)), v[3]),
                     es, v[1], v[2], zeit) for k, v in abl.items()]


def punkt_cblind(a):
    fall, es, zahl, frist, teil = a
    rng = _rng("cblind", fall, es, teil, LAUF_C)
    t0 = time.time()
    B = STAPEL
    n = 0
    if fall == "leer":
        pruef = np.sort(rng.choice(np.arange(1, 0xFFFE), 1024, replace=False))
        sonder = (0xFFFF, 0xFFFE)
        hits = {k: 0 for k in st.KLASSEN_C}
        hs = {(k, e): 0 for k in st.KLASSEN_C for e in sonder}
        while n < zahl and time.time() - t0 < frist:
            x, nr = st.strom_c(np.zeros((B, 120), dtype=np.complex128), rng, belegt=(False, False, False))
            r, _ = st.kanal(x, rng, es)
            for k, mk in st.KLASSEN_C.items():
                llr, _ = st.empfang_c(r, nr, mk, pegel_db=_pegel(es))
                kenn, inh = st.blindsuche_c(llr, "T2", k)
                lesb = st.lesbar_c(k)
                # verschiedene (Kennung, Inhalt) je Unterrahmen, Kennung unter den Prüfkennungen
                paare = set()
                for c in lesb:
                    im = np.isin(kenn[:, c], pruef)
                    for b_ in np.nonzero(im)[0]:
                        paare.add((int(b_), int(kenn[b_, c]), int(inh[b_, c])))
                hits[k] += len(paare)
                for e in sonder:
                    hs[(k, e)] += int((st.annahme_c(kenn, inh, e) > 0).sum())
            n += B
        zeit = time.time() - t0
        pz = "p%d" % teil                                   # Prozessnummer (eigene Zufallsfolge) im Feld se
        aus = [_zeile_c("B", fall, "-", pz, k, "T2", "fest", "falsch_je_kennung", es, n * len(pruef), h, zeit)
               for k, h in hits.items()]
        aus += [_zeile_c("B", fall, "-", pz, k, "T2", "fest", "falsch_%04X" % e, es, n, h, zeit) for (k, e), h in hs.items()]
        return aus
    kl = {"k0": "K0", "ku": "KU", "kt": "KT"}[fall]
    verf = falsch = direkt = 0
    while n < zahl and time.time() - t0 < frist:
        eigen = rng.integers(1, 0xFFF0, B)
        fremd = (eigen[:, None] + rng.integers(1, 0xFFE0, (B, 3))) % 0xFFF0 + 1          # nie gleich der eigenen
        nutz = st.zufall_nutz(rng, B, "AL1")
        wort = st.steuerwort(nutz, eigen)
        fw = [st.sende_bits(st.steuerwort(st.zufall_nutz(rng, B, "AL1"), fremd[:, s]), "T2", 80) for s in range(3)]
        if fall == "k0":
            zl, se = st.sende_bits(wort, "T2", 240), (0, 1, 2)
        elif fall == "ku":
            zl, se = np.concatenate([st.sende_bits(wort, "T2", 160), fw[2]], axis=1), (0, 1)
        else:
            zl, se = np.concatenate([fw[0], fw[1], st.sende_bits(wort, "T2", 80)], axis=1), (2,)
        x, nr = st.strom_c(zl, rng)
        r, _ = st.kanal(x, rng, es)
        llr, _ = st.empfang_c(r, nr, st.KLASSEN_C[kl], pegel_db=_pegel(es))
        kenn, inh = st.blindsuche_c(llr, "T2", kl)
        anz, ri, fa = st.annahme_c(kenn, inh, eigen, st.zahl_von(nutz))
        verf += int((~ri).sum())
        falsch += int((fa > 0).sum())
        c = st.KANDIDATEN_C.index(({1: "AL1", 2: "AL2", 3: "AL3"}[len(se)], se))
        direkt += int(((inh[:, c] != st.zahl_von(nutz)) | (kenn[:, c] != eigen)).sum())
        n += B
    zeit = time.time() - t0
    return [_zeile_c("B", fall, {3: "AL3", 2: "AL2", 1: "AL1"}[len(se)], _se_text(se), kl, "T2", "fest", v, es, n, w, zeit)
            for v, w in (("verfehlt", verf), ("falsch", falsch), ("direkt", direkt))]


def punkt_stufe0(a):
    """Stufe 0 (QPSK 1/5) im Datenschlitz: Gleitkomma-Sender des Schlitzes, Kanal dieses Modells (st.kanal: Ablage,
    Versatz, Schwund), Festkomma-Empfänger schlitz_fest.empfange (mitteln = 0; ii/iv: Kontext n = 1 mit wahrer Ablage 0,
    iii: n = 0), Dekoder ldpc_fest (schlitz_fest.dekodiere)"""
    bed, es, mx, frist = a
    from qam import QAM
    rng = _rng("stufe0", bed, es, LAUF_C)
    t0 = time.time()
    sf = st.sf
    kd = sf.kode(0)
    q = QAM(kd.qm)
    B = 500
    z = [0, 0]
    while z[0] < mx and time.time() - t0 < frist and not (z[0] >= 2000 and (z[1] >= 100 or z[1] > 0.5 * z[0]
                                                                         or (z[0] >= 6000 and z[1] < 0.002 * z[0]))):
        bits = rng.integers(0, 2, (B, kd.k), dtype=np.uint8)
        x = sf._SL.sende(q.moduliere(kd.sende_f(kd.kodiere(bits), 0)))
        x = np.concatenate([np.zeros((B, st.RAND)), x, np.zeros((B, st.RAND))], axis=1)
        kw, vw, _ = _bed_c(bed, B, rng)
        r, _ = st.kanal(x, rng, es, **kw)
        sr, si = sf.strom_aus_gleit(r, _pegel(es))
        Z = sf.empfange(sr, si, st.RAND, kd.qm, st.kontext_neu(B, vw), mitteln=0)
        dec, _, _ = sf.dekodiere(0, Z["soft"])
        z[0] += B
        z[1] += int((dec != bits).any(1).sum())
    return [_zeile_c("S0", bed, "Stufe0", "-", "-", "LDPC", "fest", "-", es, z[0], z[1], time.time() - t0)]


# ---------------------------------------------------------------------------------------------------- Auswertung C
def lies_c():
    """Zeilen von steuer_c.tsv; bei gleichem Schlüssel (Teil, Bedingung, Format, SE, Klasse, Kode, Dekoder, Variante,
    Es/N0, Lauf) gilt die letzte Zeile (Wiederholung mit gleichen Zufallsfolgen zählt nicht doppelt)"""
    d = {}
    if not os.path.exists(TSV_C):
        return []
    for s in open(TSV_C).read().splitlines()[1:]:
        f = s.split("\t")
        z = dict(teil=f[0], bed=f[1], fmt=f[2], se=f[3], klasse=f[4], kode=f[5], dek=f[6], var=f[7], es=float(f[8]),
                 b=int(f[9]), f=int(f[10]), lauf=int(f[12]))
        schl = (z["teil"], z["bed"], z["fmt"], z["se"], z["klasse"], z["kode"], z["dek"],
                z["var"] if not z["var"].startswith("rms") else "rms", z["es"], z["lauf"])
        d[schl] = z
    return list(d.values())


def causwertung():
    zl = lies_c()
    aus = []

    def w(s=""):
        aus.append(s)

    def fz(v, nk=2):
        return "  –  " if v is None else ("%+.*f" % (nk, v))

    def sw(bed, fmt, se, kl, kode="T2", dek="fest", ziel=0.01):
        return schwelle(kurve(zl, teil="bler", bed=bed, fmt=fmt, se=se, klasse=kl, kode=kode, dek=dek, var="-"), ziel)

    def su(bed, fmt, se, kl, kode="T2", dek="fest"):
        u = _u(kurve(zl, teil="bler", bed=bed, fmt=fmt, se=se, klasse=kl, kode=kode, dek=dek, var="-"), 0.01)
        return None if u is None else u[0]

    BED = ("i", "ii", "iin", "iii", "iv30", "iv90")
    ZEI = (("AL1", "0", "K0", 40), ("AL1", "0", "KU", 40), ("AL1", "1", "K0", 40), ("AL1", "1", "KU", 40),
           ("AL1", "2", "K0", 40), ("AL1", "2", "KT", 40), ("AL2", "01", "K0", 80), ("AL2", "01", "KU", 80),
           ("AL3", "012", "K0", 120))
    s0 = {b: schwelle(kurve(zl, teil="S0", bed=b), 0.01) for b in ("ii", "iii", "iv30", "iv90")}
    w("HNAP-NG Steuerworte in der NEUEN Lage (einbau_plan_c.md §0 Nr. 1: SE0 = DL 0, SE1 = DL 1, SREF = DL 2, SE2 = DL 3) –")
    w("gemessen mit ng/sim/steuer_messung.py (Teile cbler, cblind, cablage, stufe0), Modell steuer.py Abschnitt „Neue Lage“,")
    w("Rohdaten steuer_c.tsv. 1-%-Schwelle der Blockfehlerrate, Es/N0 je Datenzelle in dB (wie leiter.txt). Kode T2 „fest“ =")
    w("Arithmetik des vorhandenen hnap_viterbi27 (u8-Softbits Q = 24, 222 Schritte), der Kode von C1. Bedingungen: (i) Kanal")
    w("bekannt; (ii) Kanal und Rauschen aus der SREF, Ablage bekannt; (ii-n) Ablage nachgeführt über Unterrahmen mit dem")
    w("Kontext (Steigung aus dem Steuerbereich, eingeschwungen: Unterrahmen 9–14, Ablage je Verbindung ±400 Hz, nur der")
    w("Steuerbereich führt nach, je Klasse eigener Kontext); (iii) Ablage unbekannt (0/±200/±400 Hz) und Versatz −2…+1;")
    w("(iv) wie (ii) mit dem Schwund der Strecke 30/90 Hz. Klasse = gehörte SE (K0 alle, KU ohne SE2, KT nur SE2); die")
    w("Korrektur läuft über die gehörten SE mit ihren wahren Lagen −2, −1, +1. Plan = einbau_plan_c.md §2.3 (Lage PE bzw.")
    w("interpoliert). Abstand = Stufe 0 minus Schwelle (ii-n), positiv = das Steuerwort trägt weiter als Stufe 0. Gesendet sind")
    w("stets alle drei SE (3 × AL1 bzw. ein AL3-Wort, AL2 = dessen erste 160 Bit), Piloten in jedem SE (steuer.PILOTEN_IMMER_C).")
    w("")
    w("Format Zellen Klasse |  (i)  |  (ii)  | (ii-n) | (iii)  | (iv)30 | (iv)90 | Plan (ii) Abw. | Abstand (ii-n) zu Stufe 0")
    w("                     |       |        |        |        |        |        |                | −0,31 / −0,91 / −1,86 dB")
    for fmt, se, kl, zz in ZEI:
        v = {b: sw(b, fmt, se, "K0" if b == "i" else kl) for b in BED}
        p = PLAN_C[fmt]
        w("%-3s %-4s  %3d   %-2s  | %s | %s  | %s  | %s  | %s  | %s  | %+.2f %s | %s / %s / %s" % (
            fmt, "SE" + se if fmt == "AL1" else "", zz, kl, fz(v["i"]), fz(v["ii"]), fz(v["iin"]), fz(v["iii"]),
            fz(v["iv30"]), fz(v["iv90"]), p, fz(None if v["ii"] is None else v["ii"] - p),
            *(fz(None if v["iin"] is None else s_ - v["iin"]) for s_ in (STUFE0["A"], STUFE0["f"], STUFE0["fkb"]))))
    w("Stufe 0 (QPSK 1/5, Datenschlitz, schlitz_fest + ldpc_fest, gleicher Kanal):        (ii) %s | (iii) %s | (iv)30 %s |"
      " (iv)90 %s" % (fz(s0["ii"]), fz(s0["iii"]), fz(s0["iv30"]), fz(s0["iv90"])))
    w("  Vergleich: leiter.txt:4 −0,31 (eine Sendung, Ablage geschätzt, Versatz 0), nachfuehrung.txt:6 −0,91 (f) / −1,86 (fkb).")
    w("Abstand zu Stufe 0 in derselben Bedingung (Stufe 0 minus Steuerwort, dB), (ii) / (iii) / (iv)30 / (iv)90:")
    for fmt, se, kl, zz in ZEI:
        w("  %-3s %-4s %-2s  %s" % (fmt, "SE" + se if fmt == "AL1" else "", kl, " / ".join(
            fz(None if (s0[b] is None or sw(b, fmt, se, kl) is None) else s0[b] - sw(b, fmt, se, kl)) for b in ("ii", "iii", "iv30", "iv90"))))
    t3 = [(fmt, se, kl) for fmt, se, kl, _ in ZEI if kurve(zl, teil="bler", bed="ii", fmt=fmt, se=se, klasse=kl, kode="T3", dek="gleit")]
    if t3:
        w("T3 gleit (eigener Dekoder ab C3) in (ii), Plan §2.3 T3 fest AL1/AL2/AL3 +2,93/−0,16/−1,65; gemessen, in Klammern Gewinn gegen T2 fest: " + "; ".join(
            "%s%s %s %s (%s)" % (f_, " SE" + s_ if f_ == "AL1" else "", k_, fz(sw("ii", f_, s_, k_, "T3", "gleit")),
                                fz(None if (sw("ii", f_, s_, k_) is None or sw("ii", f_, s_, k_, "T3", "gleit") is None) else
                                   sw("ii", f_, s_, k_) - sw("ii", f_, s_, k_, "T3", "gleit"))) for f_, s_, k_ in t3))
    t2g = [(fmt, se, kl) for fmt, se, kl, _ in ZEI if kurve(zl, teil="bler", bed="ii", fmt=fmt, se=se, klasse=kl, kode="T2", dek="gleit")]
    if t2g:
        w("T2 gleit in (ii) (Vergleich mit steuer.txt): " + "; ".join(
            "%s%s %s %s" % (f_, " SE" + s_ if f_ == "AL1" else "", k_, fz(sw("ii", f_, s_, k_, "T2", "gleit"))) for f_, s_, k_ in t2g))
    # ------------------------------------------------------------------ Folgerungen
    w("")
    w("FOLGERUNGEN")
    for z in FOLGERUNGEN_C(zl, sw, s0, fz):
        w(z)
    # ------------------------------------------------------------------ Einzelheiten
    w("")
    w("=" * 130)
    w("Einzelheiten")
    w("±1σ der 1-%-Schwelle aus der Fehlerzahl der einschließenden Punkte (T2 fest), je Bedingung größter Wert über die Zeilen: " + "; ".join(
        "(%s) ±%.2f dB" % (b_, max([u_ for u_ in (su(b_, f_, s_, "K0" if b_ == "i" else k_) for f_, s_, k_, _ in ZEI) if u_ is not None] or [float("nan")]))
        for b_ in BED))
    w("Blöcke und Fehler je Punkt (Es/N0:Fehler/Blöcke), T2 fest:")
    for fmt, se, kl, _ in ZEI:
        for b_ in BED:
            p = kurve(zl, teil="bler", bed=b_, fmt=fmt, se=se, klasse="K0" if b_ == "i" else kl, kode="T2", dek="fest", var="-")
            if p and not (b_ == "i" and kl != "K0"):
                w("  %-3s %-3s %-2s %-4s %s" % (fmt, se, kl, b_, "  ".join("%+.2f:%d/%d" % (e, f_, b0) for e, b0, f_ in p)))
    a_ = [z for z in zl if z["teil"] in ("A", "An")]
    if a_:
        w("")
        w("Restablage der Nachführung (Kontext vor dem Unterrahmen minus wahre Ablage, Unterrahmen 9–14, Ablage ±400 Hz je")
        w("Verbindung, nur der Steuerbereich führt nach). Effektivwert in Hz, Anteil |Rest| > 100 Hz, Neuanfänge der Grobaufsicht:")
        for teil, fall, ein in sorted({(z["teil"], z["bed"] if z["teil"] == "A" else z["fmt"], z["se"]) for z in a_}):
            for kl in ("K0", "KU", "KT"):
                pk = sorted([z for z in a_ if z["teil"] == teil and (z["bed"] if teil == "A" else z["fmt"]) == fall and z["klasse"] == kl
                             and z["se"] == ein], key=lambda z: z["es"])
                if pk:
                    w("  %-16s %-2s %s" % (("cablage " + fall + ("" if ein in ("-", "e8") else " " + ein) if teil == "A" else "iin " + fall), kl, "  ".join(
                        "%+.1f dB: %s Hz, %.1f %%, %s" % (z["es"], z["var"].split(";")[0].split("=")[1], 100.0 * z["f"] / max(z["b"], 1),
                                                       z["var"].split(";")[1].replace("=", " ")) for z in pk)))
        w("  Vergleich ohne Nachführung (eine Referenz, Hälften, steuer.txt:71): −3 dB 699 Hz, 0 dB 369 Hz, +3 dB 226 Hz, +10 dB 89 Hz.")
    b = [z for z in zl if z["teil"] == "B"]
    if b:
        w("")
        w("Blindsuche der neuen Lage (T2 fest, Bedingung ii, Annahmeregel §2.1 Nr. 8). leer = Steuerbereich ohne Steuerwort (Piloten")
        w("gesendet): Fehlannahme je Unterrahmen und Kennung, gemittelt über 1024 Prüfkennungen (Theorie Zahl der lesbaren")
        w("Kandidaten · 2^−16: K0 7,6e-5, KU 4,6e-5, KT 1,5e-5) und eigens für 0xFFFF/0xFFFE. k0/ku/kt = eigenes Wort der Klasse")
        w("(K0 AL3; KU AL2 mit fremdem AL1 in SE2; KT AL1 in SE2 mit fremden AL1 in SE0/SE1): verfehlt = eigenes Wort nicht")
        w("angenommen, falsch = Wort mit eigener Kennung und anderem Inhalt angenommen, direkt = Blockfehler des passenden")
        w("Kandidaten allein.")
        for fall, kl, es in sorted({(z["bed"], z["klasse"], z["es"]) for z in b}):
            vals = []
            for var in sorted({z["var"] for z in b if z["bed"] == fall and z["klasse"] == kl and z["es"] == es}):
                p = kurve(b, bed=fall, klasse=kl, es=es, var=var)                # Summe über Prozesse und Läufe
                vals.append("%s %d/%d = %.2e" % (var, p[0][2], p[0][1], p[0][2] / max(p[0][1], 1)))
            w("  %-5s %-2s %+5.2f dB: %s" % (fall, kl, es, "; ".join(vals)))
    s0p = [z for z in zl if z["teil"] == "S0"]
    if s0p:
        w("")
        w("Stufe 0 je Punkt (Es/N0:Fehler/Blöcke): " + "; ".join(
            "%s %s" % (b_, "  ".join("%+.2f:%d/%d" % (e, f_, b0) for e, b0, f_ in kurve(s0p, bed=b_))) for b_ in ("ii", "iii", "iv30", "iv90")
            if kurve(s0p, bed=b_)) + "; Gegenprobe Ablage 0, Versatz 0 (iiif0v0, Schwelle %s dB, leiter.txt:4 −0,31): %s" % (
            fz(schwelle(kurve(s0p, bed="iiif0v0"), 0.01)), "  ".join("%+.2f:%d/%d" % (e, f_, b0) for e, b0, f_ in kurve(s0p, bed="iiif0v0"))))
    kv = sorted({(z["bed"], z["fmt"], z["se"], z["klasse"], z["es"]) for z in zl if z["teil"] == "bler" and z["var"] != "-"}
                & {(z["bed"], z["fmt"], z["se"], z["klasse"], z["es"]) for z in zl if z["teil"] == "bler" and z["var"] == "-"
                   and z["kode"] == "T2" and z["dek"] == "fest"})
    if kv:
        w("")
        w("Korrektur im Vergleich (gleiche Blöcke wie die Vorgabe „wiener“ τ0 0,15 / τ1 0,03; je Variante bis 100 Fehler, daher")
        w("verschiedene Blockzahlen – die ersten Blöcke sind gemeinsam). Fehler/Blöcke = Rate:")
        for bed_, f_, se_, kl_, es_ in kv:
            vals = []
            for var in ["-"] + sorted({z["var"] for z in zl if z["teil"] == "bler" and z["var"] != "-"}):
                p = kurve(zl, teil="bler", bed=bed_, fmt=f_, se=se_, klasse=kl_, kode="T2", dek="fest", var=var, es=es_)
                if p:
                    vals.append("%s %d/%d = %.2f %%" % ("wiener (Vorgabe)" if var == "-" else var, p[0][2], p[0][1], 100.0 * p[0][2] / p[0][1]))
            w("  %-4s %-3s %-3s %-2s %+5.2f dB: %s" % (bed_, f_, se_, kl_, es_, "; ".join(vals)))
    with open(TXT_C, "w") as fo:
        fo.write("\n".join(aus) + "\n")
    print("\n".join(aus))


def FOLGERUNGEN_C(zl, sw, s0, fz):
    """Folgerungen (höchstens 10 Zeilen); alle Zahlen aus steuer_c.tsv über sw (1-%-Schwelle T2 fest, Vorgabe-Korrektur)"""
    def g(b, f, s, k, kode="T2", dek="fest"):
        return sw(b, f, s, "K0" if b == "i" else k, kode, dek)

    def rng_(vals):
        v = [x for x in vals if x is not None]
        return (min(v), max(v)) if v else (None, None)

    def rest(kl, es, ein="-"):
        z = [z for z in zl if z["teil"] == "A" and z["bed"] == "voll" and z["klasse"] == kl and z["es"] == es and z["se"] == ein]
        return z[-1]["var"].split(";")[0].split("=")[1] if z else "–"

    def leer0():
        z = [z for z in zl if z["teil"] == "A" and z["bed"] == "leer0" and z["klasse"] == "K0"]
        return (z[-1]["var"].split(";")[0].split("=")[1], z[-1]["var"].split("=")[2], z[-1]["b"] // 6) if z else ("–", "–", 0)

    def kv(bed, f, se, kl, es, var):
        p = kurve(zl, teil="bler", bed=bed, fmt=f, se=se, klasse=kl, kode="T2", dek="fest", var=var, es=es)
        return 100.0 * p[0][2] / p[0][1] if p else float("nan")

    ZEI = (("AL1", "0", "K0"), ("AL1", "0", "KU"), ("AL1", "1", "K0"), ("AL1", "1", "KU"), ("AL1", "2", "K0"), ("AL1", "2", "KT"),
           ("AL2", "01", "K0"), ("AL2", "01", "KU"), ("AL3", "012", "K0"))
    a1 = rng_([g("ii", "AL1", s, k) for _, s, k in ZEI[:6]])
    a1n = {k: max(x for x in [g("iin", "AL1", s, kk) for _, s, kk in ZEI[:6] if kk == k] if x is not None) for k in ("K0", "KU", "KT")}
    dn = rng_([None if (g("iin", f, s, k) is None or g("ii", f, s, k) is None) else g("iin", f, s, k) - g("ii", f, s, k) for f, s, k in ZEI])
    al3n, al3, al2n_ku, al2n_k0 = g("iin", "AL3", "012", "K0"), g("ii", "AL3", "012", "K0"), g("iin", "AL2", "01", "KU"), g("iin", "AL2", "01", "K0")
    d = lambda a, b: None if (a is None or b is None) else a - b                                      # noqa: E731
    up = lambda x: None if x is None else np.ceil(x * 10 - 1e-9) / 10.0                                # noqa: E731
    t3 = [d(g("ii", f, s, k), g("ii", f, s, k, "T3", "gleit")) for f, s, k in ZEI]
    l0 = leer0()
    z = []
    z.append("1 Plan §2.3 (T2 fest, ii): AL1 +3,29 → gemessen %s … %s (je SE und Klasse), AL2 +0,42 → %s (K0) / %s (KU), AL3 −0,98 → %s; keine"
             % (fz(a1[0]), fz(a1[1]), fz(g("ii", "AL2", "01", "K0")), fz(g("ii", "AL2", "01", "KU")), fz(al3)))
    z.append("  Abweichung über 0,5 dB (Regel C1.1). Nachführung aus dem Steuerbereich allein kostet gegen ideales Vorwissen %s … %s dB." % (
        fz(dn[0]), fz(dn[1])))
    z.append("2 Regel §1.2 (d) mit nachgeführter Ablage (ii-n): KT (AL1 in SE2) braucht %s dB – „+3,3 dB“ stimmt bis auf %s dB; KU mit AL2 braucht %s"
             % (fz(g("iin", "AL1", "2", "KT")), fz(d(g("iin", "AL1", "2", "KT"), 3.3)), fz(al2n_ku)))
    z.append("  dB – „+0,4 dB“ ist %s dB zu niedrig. Vorschlag: KT ab %s dB, KU (U2) ab %s dB." % (
        fz(d(al2n_ku, 0.4)), fz(up(g("iin", "AL1", "2", "KT")), 1), fz(up(al2n_ku), 1)))
    z.append("3 Schwellen für ngm_dci.c (Bündelungswahl, (ii-n), T2 fest, auf 0,1 dB aufgerundet): K0 AL1 %s (bestes SE1 %s), AL2 %s, AL3 %s;"
             " KU AL1 %s, AL2 %s; KT AL1 %s dB." % (fz(up(a1n["K0"]), 1), fz(up(g("iin", "AL1", "1", "K0")), 1), fz(up(al2n_k0), 1),
                                                  fz(up(al3n), 1), fz(up(a1n["KU"]), 1), fz(up(al2n_ku), 1), fz(up(a1n["KT"]), 1)))
    z.append("4 Stufe 0: AL3 (ii-n) %s dB liegt %s dB vor −0,31 (eine Sendung), %s gegen −0,91 (nachgeführt), %s gegen −1,86 (Kanalmittelung);"
             " Schwund 90 Hz:" % (fz(al3n), fz(d(-0.31, al3n)), fz(d(-0.91, al3n)), fz(d(-1.86, al3n))))
    z.append("  AL3 %s gegen Stufe 0 %s (%s dB), 30 Hz %s gegen %s – im 90-Hz-Schwund der Strecke ist das Steuerwort das schwächste Glied."
             % (fz(g("iv90", "AL3", "012", "K0")), fz(s0["iv90"]), fz(d(s0["iv90"], g("iv90", "AL3", "012", "K0"))),
                fz(g("iv30", "AL3", "012", "K0")), fz(s0["iv30"])))
    z.append("5 Restablage (K0/KU/KT, eff.): −3 dB %s/%s/%s, 0 dB %s/%s/%s, +3 dB %s/%s/%s, +10 dB %s/%s/%s Hz; ohne SE-Piloten läuft sie weg (%s Hz)."
             % tuple([rest(k, e) for e in (-3.0, 0.0, 3.0, 10.0) for k in ("K0", "KU", "KT")] + [l0[0]]))
    z.append("6 T3 gleit (C3) gewinnt %s … %s dB (AL1), %s (AL2), %s (AL3). Vorgabe „wiener“ τ 0,15/0,03 kostet in (ii) gegen „keine“ gepaart"
             " AL3 −1 dB %.2f %% statt %.2f %%;" % (fz(rng_(t3[:6])[0]), fz(rng_(t3[:6])[1]), fz(rng_(t3[6:8])[1]), fz(t3[8]),
                                                    kv("ii", "AL3", "012", "K0", -1.0, "-"), kv("ii", "AL3", "012", "K0", -1.0, "keine")))
    z.append("  τ 0,05/0,01 holt das (%.2f %%), verliert aber im 90-Hz-Schwund bei AL2 (%.2f %% statt %.2f %%) – Wahl der τ für C1.2 offen." % (
        kv("ii", "AL3", "012", "K0", -1.0, "wiener:0.05:0.01"), kv("iv90", "AL2", "01", "K0", 8.5, "wiener:0.05:0.01"),
        kv("iv90", "AL2", "01", "K0", 8.5, "-")))
    return z


# ---------------------------------------------------------------------------------------------------- C3.3: Formen 2/3, T3 fest
TSV_C3 = os.environ.get("STEUER_C3_TSV", os.path.join(HIER, "ergebnis", "steuer_c3.tsv"))   # Umleitung für Probeläufe
TXT_C3 = os.environ.get("STEUER_C3_TXT", os.path.join(HIER, "ergebnis", "steuer_c3.txt"))
KOPF_C3 = ("teil\tbed\tfmt\tklasse\tesn0_db\tbloecke\tf_gleit\tf_fest\tf_beide\tf_gref\tcrc_ok\tnull\tgueltig\t"
           "falsch_gueltig\tx0_sat\tverloren\trest2_hz\tlauf\tzeit_s\tf_fq\n")
# f_fq (letzte Spalte, nur blk; fehlt in den Zeilen des ersten Laufs): Blockfehler des Gleitkomma-Dekoders auf den
# Festkomma-Softwerten s6 – trennt den Verlust der Softwerte (schlitz_fest) von dem des Softbits und des Dekoders ng_tbv
LAUF_C3 = int(os.environ.get("STEUER_C3_LAUF", "0"))
FRIST_C3 = float(os.environ.get("STEUER_C3_FRIST", "420"))
SF_JE_SB = 8                                      # Steuerbereiche je Rahmen zwischen zwei Systemblöcken (iin)
RAHMEN_IIN = 3                                    # gezählte Systemblöcke je Verbindung (iin), nach 8 Steuerbereichen Einschwingen
ZEILEN_C3 = {"3al1": (("AL1 SE0", 0, "K0", 0), ("AL1 SE0", 0, "KU", 0), ("AL1 SE1", 1, "K0", 1), ("AL1 SE1", 1, "KU", 1),
                      ("AL1 SE2", 2, "K0", 2), ("AL1 SE2", 2, "KT", 2)),
             "al3": (("AL3", 4, "K0", 0), ("AL2", 3, "K0", 0), ("AL2", 3, "KU", 0))}     # (Name, Kandidat, Klasse, Sollwort)
REST_C3 = {"v30": 30.0, "v100": 100.0, "o30": 30.0, "o100": 100.0}


def _zeile_c3(teil, bed, fmt, kl, es, c, zeit):
    """c = dict der Zähler (fehlende: −1)"""
    g = lambda k: c.get(k, -1)
    return "%s\t%s\t%s\t%s\t%.2f\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%.6g\t%d\t%.0f\t%d\n" % (
        teil, bed, fmt, kl, es, c["n"], g("fg"), g("ff"), g("fb"), g("fr"), g("crc"), g("null"), g("gueltig"), g("falsch"),
        g("x0"), g("verl"), c.get("rest2", -1.0), LAUF_C3, zeit, g("fq"))


def punkt_c3blk(a):
    """Systemblock/Anfrage gepaart Gleitkomma (steuer.txt) gegen Festkomma, ein Punkt"""
    import schlitz_fest as sf
    import steuer_fest as sw
    art, bed, es, mx, frist = a
    ba = {"SB": 1, "RA": 2}[art]
    form = sw.FORM_BLOCKART[ba]
    K = st.FORMATE[art][0]
    E = sw.E_BLOCK[ba]
    rng = _rng("c3blk", art, bed, es, LAUF_C3)
    t0 = time.time()
    B = STAPEL
    c = dict(n=0, fg=0, ff=0, fb=0, fr=0, crc=0, null=0, gueltig=0, falsch=0, x0=0, verl=0, rest2=0.0, fq=0)
    ohne = bed in ("iii", "o30", "o100")            # Zweig ohne Vorwissen („dreh“)
    if not ohne:
        c["fr"] = -1

    def zaehle(Z, bits):
        R = sw.empfang_block(Z["soft"], ba)
        ff = (R["bits"] != bits).any(1)
        fg = (st.dekodiere(sw.gleit_llr_block(Z), "T3", K) != bits).any(1)
        c["n"] += B
        c["ff"] += int(ff.sum())
        c["fg"] += int(fg.sum())
        c["fb"] += int((ff & fg).sum())
        c["fq"] += int((st.dekodiere(Z["soft"].astype(np.float32), "T3", K) != bits).any(1).sum())
        if ohne:
            c["fr"] += int((st.dekodiere(sw.gleit_llr_block(Z, "dreh_ref"), "T3", K) != bits).any(1).sum())
        c["crc"] += int(R["crc_ok"].sum())
        c["null"] += int(R["null"].sum())
        c["gueltig"] += int(R["gueltig"].sum())
        c["falsch"] += int((R["gueltig"] & ff).sum())
        c["x0"] += int(Z["x0_sat"].sum())
        c["verl"] += int(Z["verloren"].sum())

    def block(kw, ktx):
        bits = st.block_bits(st.zufall_nutz(rng, B, art), art)
        x, nr = st.strom(st.sende_bits(bits, "T3", E), art, rng)
        r, _ = st.kanal(x, rng, es, **kw)
        sr, si = sf.strom_aus_gleit(r, pegel_db=_pegel(es))
        return sf.empfange_block(sr, si, nr, ktx, form), bits

    while c["n"] < mx and time.time() - t0 < frist:
        if bed == "iin":
            assert art == "SB", "iin nur für den Systemblock (die BS hat für die Anfrage keinen Kontext)"
            cfo = rng.uniform(-400.0, 400.0, B)
            ktx = sf.Kontext(B)
            for rahmen in range(RAHMEN_IIN + 1):
                for t in range(SF_JE_SB):                                   # Steuerbereiche (Form 1, K0) führen den Kontext nach
                    if rahmen == RAHMEN_IIN and t >= 1:
                        break
                    zl, _ = _sendung_c("al3", "T3", B, rng)
                    x, nr = st.strom_c(zl, rng)
                    r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
                    sr, si = sf.strom_aus_gleit(r, pegel_db=_pegel(es))
                    ktx = sf.empfange_steuer(sr, si, nr, ktx, 7)["ktx"]
                    if rahmen >= 1 and t == 0:                              # Systemblock in SF0 hinter dem Steuerbereich
                        c["rest2"] += float(((sf.ablage_hz(ktx.dtheta) - cfo) ** 2).sum())
                        Z, bits = block(dict(cfo_hz=cfo), ktx)
                        zaehle(Z, bits)
                        ktx = Z["ktx"]
        else:
            if bed == "ii":
                kw, ktx = {}, st.kontext_neu(B, True)
            elif bed.startswith("iv"):
                kw, ktx = dict(schwund_hz=float(bed[2:])), st.kontext_neu(B, True)
            elif bed == "iii":
                kw, ktx = dict(cfo_hz=rng.choice(CFO_III, B), versatz=rng.choice(VERSATZ_III, B)), sf.Kontext(B)
            elif bed in REST_C3:
                kw = dict(cfo_hz=REST_C3[bed] * rng.choice([-1.0, 1.0], B))
                ktx = sf.kontext_vorw0(B) if bed[0] == "v" else sf.Kontext(B)
            else:
                raise ValueError(bed)
            Z, bits = block(kw, ktx)
            zaehle(Z, bits)
    return [_zeile_c3("blk", bed, art, "-", es, c, time.time() - t0)]


def punkt_c3sw(a):
    """Steuerworte mit T3 ganz in Festkomma je Zeile und Klasse, ein Punkt"""
    import schlitz_fest as sf
    import steuer_fest as sw
    bed, sendung, es, mx, frist = a
    rng = _rng("c3sw", bed, sendung, es, LAUF_C3)
    t0 = time.time()
    B = STAPEL
    zeilen = ZEILEN_C3[sendung]
    klassen = sorted({z[2] for z in zeilen})
    maske = {k: sum(1 << s_ for s_ in st.KLASSEN_C[k]) for k in klassen}
    zl = {z: dict(n=0, ff=0, verl=0, rest2=0.0) for z in zeilen}

    def zaehle(Z, worte, k, rest=None):
        for z in zeilen:
            if z[2] != k:
                continue
            c = zl[z]
            c["n"] += B
            c["ff"] += int((sw.sw_bits_t3(Z["soft"], z[1]) != worte[z[3]]).any(1).sum())
            c["verl"] += int(Z["verloren"].sum())
            if rest is not None:
                c["rest2"] += float((rest ** 2).sum())

    while max(c["n"] for c in zl.values()) < mx and time.time() - t0 < frist:
        if bed == "iin":
            cfo = rng.uniform(-400.0, 400.0, B)
            ktx = {k: sf.Kontext(B) for k in klassen}
            for t in range(T_C):
                x, nr, worte, _ = sw._strom(rng, B, sendung, "T3")
                r, _ = st.kanal(x, rng, es, cfo_hz=cfo)
                sr, si = sf.strom_aus_gleit(r, pegel_db=_pegel(es))
                for k in klassen:
                    Z = sf.empfange_steuer(sr, si, nr, ktx[k], maske[k])
                    if t >= EIN_C:
                        zaehle(Z, worte, k, sf.ablage_hz(ktx[k].dtheta) - cfo)
                    ktx[k] = Z["ktx"]
        elif bed == "ii":
            x, nr, worte, _ = sw._strom(rng, B, sendung, "T3")
            r, _ = st.kanal(x, rng, es)
            sr, si = sf.strom_aus_gleit(r, pegel_db=_pegel(es))
            for k in klassen:
                zaehle(sf.empfange_steuer(sr, si, nr, st.kontext_neu(B, True), maske[k]), worte, k)
        else:
            raise ValueError(bed)
    zeit = time.time() - t0
    return [_zeile_c3("sw", bed, z[0], z[2], es, dict(c, rest2=c["rest2"] if bed == "iin" else -1.0), zeit)
            for z, c in zl.items()]


def punkt_c3rausch(a):
    """Formen 2/3 ohne Sendesignal: Anteil der Blöcke mit stimmender Prüfsumme, block = 0, gültig"""
    import schlitz_fest as sf
    import steuer_fest as sw
    art, fall, zweig, zahl, frist, j = a
    ba = {"SB": 1, "RA": 2}[art]
    form = sw.FORM_BLOCKART[ba]
    rng = _rng("c3rausch", art, fall, zweig, j, LAUF_C3)
    t0 = time.time()
    B = 2 * STAPEL
    x0, nr = st.strom(np.zeros((1, sw.E_BLOCK[ba] // 2), dtype=np.complex128), art, rng)
    L = x0.shape[1]
    c = dict(n=0, crc=0, null=0, gueltig=0, x0=0, verl=0)
    while c["n"] < zahl and time.time() - t0 < frist:
        if fall == "rausch":                                                # weißes Rauschen mit der Leistung von Es/N0 = 0 dB
            r, _ = st.kanal(np.zeros((B, L)), rng, 0.0)
            sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0)
        elif fall == "eins":
            sr, si = rng.integers(-1, 2, (B, L)), rng.integers(-1, 2, (B, L))
        elif fall == "stille":
            sr, si = np.zeros((B, L), dtype=np.int64), np.zeros((B, L), dtype=np.int64)
        else:
            raise ValueError(fall)
        ktx = sf.Kontext(B) if zweig == "dreh" else (sf.kontext_vorw0(B) if art == "RA" else st.kontext_neu(B, True))
        Z = sf.empfange_block(sr, si, nr, ktx, form)
        R = sw.empfang_block(Z["soft"], ba)
        c["n"] += B
        c["crc"] += int(R["crc_ok"].sum())
        c["null"] += int(R["null"].sum())
        c["gueltig"] += int(R["gueltig"].sum())
        c["x0"] += int(Z["x0_sat"].sum())
        c["verl"] += int(Z["verloren"].sum())
        if fall == "stille" and c["n"] >= 2 * B:                           # Stille ist deterministisch
            break
    return [_zeile_c3("rausch", "%s-%s" % (fall, zweig), art, "p%d" % j, 0.0, c, time.time() - t0)]


# ---------------------------------------------------------------------------------------------------- Auswertung C3.3
C3_SPALTEN = ("n", "fg", "ff", "fb", "fr", "crc", "null", "gueltig", "falsch", "x0", "verl")
ST_BEZUG = {("SB", "ii"): (-3.43, -3.28), ("SB", "iii"): (-0.38, -0.33), ("SB", "iv30"): (4.32, 4.39), ("SB", "iv90"): (2.95, 2.99),
            ("RA", "ii"): (-3.10, -3.01), ("RA", "iii"): (0.21, 0.31), ("RA", "iv30"): (4.81, 4.84), ("RA", "iv90"): (5.10, 5.16)}
#           steuer.txt:16, 18 (T3 gleit) und :55, 56 (T3 „fest“ mit der Arithmetik von hnap_viterbi27)
T2_IIN = {("AL1 SE0", "K0"): 3.37, ("AL1 SE0", "KU"): 3.25, ("AL1 SE1", "K0"): 3.11, ("AL1 SE1", "KU"): 3.17,
          ("AL1 SE2", "K0"): 3.41, ("AL1 SE2", "KT"): 3.36, ("AL2", "K0"): 0.67, ("AL2", "KU"): 0.75, ("AL3", "K0"): -0.86}
#           steuer_c.txt:15-23, Spalte (ii-n), T2 fest
C31_N14 = {("K0", "AL1"): 3.1, ("K0", "AL2"): 0.0, ("K0", "AL3"): -1.6, ("KU", "AL1"): 3.0, ("KU", "AL2"): 0.1,
           ("KT", "AL1"): 3.1}                    # tbv_c3.txt N14 (C3.1, aus T2 (ii-n) und dem Gewinn in (ii) abgeleitet)
C31_II = {("AL1 SE0", "K0"): (2.83, 0.03), ("AL2", "K0"): (-0.17, 0.03), ("AL3", "K0"): (-1.70, 0.02)}
#           tbv_c3.txt Teil F: T3 fest (ii), 1-%-Schwelle und ±1σ


def lies_c3():
    """→ {(teil, bed, fmt, klasse, es): dict der Zähler}, über die Läufe addiert (bei gleichem Lauf gilt die letzte Zeile)"""
    roh = {}
    for z in open(TSV_C3):
        if z.startswith("teil\t"):
            continue
        f = z.rstrip("\n").split("\t")
        key = (f[0], f[1], f[2], f[3], float(f[4]))
        roh[key + (int(f[17]),)] = [int(v) for v in f[5:16]] + [float(f[16]), float(f[18])] + [int(f[19]) if len(f) > 19 else -1]
    d = {}
    for k, v in roh.items():
        e = d.setdefault(k[:5], dict({s_: 0 for s_ in C3_SPALTEN}, rest2=0.0, zeit=0.0, laeufe=0, q=None))
        for s_, w in zip(C3_SPALTEN, v[:11]):
            e[s_] = -1 if (w < 0 or e[s_] < 0) else e[s_] + w
        e["rest2"] = -1.0 if (v[11] < 0 or e["rest2"] < 0) else e["rest2"] + v[11]
        e["zeit"] += v[12]
        e["laeufe"] += 1
        if v[13] >= 0:                                                      # Zeilen mit f_fq: eigene Zähler (gepaart mit fq)
            q = e["q"] or dict(n=0, fg=0, ff=0, fr=0, fq=0)
            q["n"] += v[0]
            q["fg"] += v[1]
            q["ff"] += v[2]
            q["fr"] = -1 if (v[4] < 0 or q["fr"] < 0) else q["fr"] + v[4]
            q["fq"] += v[13]
            e["q"] = q
    return d


def _versatz_c3(pa, pb, fa, fb):
    """waagrechter Abstand (dB) der Kurve fb von der Kurve fa aus zwei Punkten pa, pb = (es, Zähler): −ln(p_b/p_a)/Steigung
    von fa, über beide Punkte gemittelt. → Wert oder None"""
    (ea, ca), (eb, cb) = pa, pb
    if min(ca[fa], ca[fb], cb[fa], cb[fb]) <= 0 or ca[fa] * cb["n"] <= cb[fa] * ca["n"]:
        return None
    s_ = (np.log(cb[fa] / cb["n"]) - np.log(ca[fa] / ca["n"])) / (eb - ea)
    return float(-0.5 * (np.log(ca[fb] / ca[fa]) + np.log(cb[fb] / cb[fa])) / s_)


def _schwelle_c3(pkt, feld, ziel=0.01):
    """1-%-Schwelle durch log-lineare Interpolation zwischen den einschließenden Punkten, ±1σ aus den Fehlerzahlen.
    pkt: sortierte Liste (es, Zähler). → (Schwelle, σ, (es_a, es_b)) oder None"""
    for (ea, ca), (eb, cb) in zip(pkt, pkt[1:]):
        if ca[feld] < 0 or cb[feld] < 0 or ca["n"] == 0 or cb["n"] == 0:
            continue
        pa, pb = ca[feld] / ca["n"], cb[feld] / cb["n"]
        if pa >= ziel > pb and pb > 0:
            la, lb = np.log(pa), np.log(pb)
            s_ = (lb - la) / (eb - ea)
            x = ea + (np.log(ziel) - la) / s_
            w = (x - ea) / (eb - ea)
            sig = np.sqrt(((1 - w) ** 2) / ca[feld] + (w ** 2) / cb[feld]) / abs(s_)
            return float(x), float(sig), (ea, eb)
    return None


def _diff_c3(pkt, sg, fa="fg", fb="ff"):
    """gepaarte Differenz der Schwellen (fb − fa) an der Stelle der Schwelle sg von fa: Δ = −ln(p_b/p_a)/Steigung an den
    beiden einschließenden Punkten (gewichtet); σ aus den ungleich entschiedenen Blöcken (McNemar; ohne die Zahl der
    gemeinsamen Fehler – Feld fb fehlt bei f_gref – als unabhängig gerechnet). → (Δ, σ) oder None"""
    if sg is None:
        return None
    ea, eb = sg[2]
    ca = [c for e, c in pkt if e == ea][0]
    cb = [c for e, c in pkt if e == eb][0]
    if min(ca[fa], ca[fb], cb[fa], cb[fb]) <= 0:
        return None
    w = (sg[0] - ea) / (eb - ea)
    s_ = (np.log(cb[fa] / cb["n"]) - np.log(ca[fa] / ca["n"])) / (eb - ea)
    if s_ >= 0:
        return None
    d, v = 0.0, 0.0
    for c, g in ((ca, 1 - w), (cb, w)):
        d += g * np.log(c[fb] / c[fa])
        gemeinsam = c["fb"] if (fa, fb) == ("fg", "ff") and c["fb"] >= 0 else 0
        v += g * g * ((c[fa] - gemeinsam) + (c[fb] - gemeinsam)) / (c[fa] * c[fb])
    return float(-d / s_), float(np.sqrt(v) / abs(s_))


def _auf01(x):
    """auf 0,1 dB aufrunden (zur sicheren Seite)"""
    return float(np.ceil(x * 10.0 - 1e-9) / 10.0) + 0.0     # + 0.0: kein „−0.0“


def c3auswertung():
    d = lies_c3()
    aus = []
    w = aus.append
    fz = lambda s_: "%+.2f (±%.2f)" % (s_[0], s_[1]) if s_ else "    –        "
    dz = lambda s_: "%+.3f (±%.3f)" % s_ if s_ else "      –        "

    def punkte(teil, bed, fmt, kl="-"):
        return sorted((k[4], v) for k, v in d.items() if k[:4] == (teil, bed, fmt, kl))

    w("HNAP-NG C3.3: Formen 2 und 3 (Systemblock, Anfrage), Blockarten 1 und 2 und Steuerworte mit T3 in Festkomma –")
    w("gemessen mit ng/sim/steuer_messung.py (Teile c3blk, c3sw, c3rausch, c3auswertung), Rohdaten steuer_c3.tsv.")
    w("Festkomma-Weg = schlitz_fest (Form 1: F0–F4; Formen 2/3: G0–G4) → Softwerte s6 → steuer_fest (Ringsumme, Softbit")
    w("{z, m} nach TV E3) → tbv_fest (ng_tbv: 9 bit Pfadmetrik, U = 4) → Prüfsumme; Blockfehler = dekodierte Blockbit ≠")
    w("gesendete. Gleitkomma-Weg = steuer.empfang_geschaetzt (Pilotkorrektur „wiener“ mit, „dreh“ ohne Vorwissen) →")
    w("steuer.viterbi_gleit T3 – so ist steuer.txt:16, 18 gemessen; beide Wege sehen dieselben Abtastströme (gepaart).")
    w("„gleit N“ = Gleitkomma mit der Steigung der Naht (Paar mit der Referenz als Stützstelle, schlitz_fest G2-3).")
    w("1-%-Schwelle der Blockfehlerrate, Es/N0 je Datenzelle in dB, log-linear zwischen den einschließenden Punkten")
    w("(±1σ aus den Fehlerzahlen); Δ = gepaarte Differenz an der Gleitkomma-Schwelle (σ nach McNemar). Bedingungen wie")
    w("steuer.txt: (ii) Kanal und Rauschen aus EINER Referenz, Ablage bekannt; (iii) Ablage 0/±200/±400 Hz und Versatz")
    w("−2 … +1 unbekannt; (iv) wie (ii) mit dem Schwund der Strecke 30/90 Hz; (ii-n) Ablage je Verbindung ±400 Hz,")
    w("Kontext nachgeführt (Systemblock: 8 Steuerbereiche je Rahmen und die Systemblöcke selbst; Steuerworte: 14")
    w("Unterrahmen, gezählt ab dem 9., nur der Steuerbereich führt nach).")
    w("")
    # ------------------------------------------------------------ 1 Systemblock, Anfrage
    w("1 SYSTEMBLOCK (Form 2, Blockart 1, 9 Symbole, 720 Sendebit) UND ANFRAGE (Form 3, Blockart 2, 4 Symbole, 320 Sendebit)")
    w("Art Bed.  | gleit (±1σ)    | gleit N (±1σ)  | fest (±1σ)     | Δ fest − gleit     | Δ fest − gleit N   | steuer.txt gleit/fest alt | Blöcke je Punkt")
    schw = {}
    dmax = None
    dmaxn = None
    for art in ("SB", "RA"):
        for bed in ("ii", "iin", "iii", "iv30", "iv90", "v30", "v100", "o30", "o100"):
            pkt = punkte("blk", bed, art)
            if not pkt:
                continue
            sg, sr_, sf_ = _schwelle_c3(pkt, "fg"), _schwelle_c3(pkt, "fr"), _schwelle_c3(pkt, "ff")
            dg, dr = _diff_c3(pkt, sg), _diff_c3(pkt, sr_, "fr", "ff")
            schw[(art, bed)] = (sg, sr_, sf_, dg, dr)
            bz = ST_BEZUG.get((art, bed))
            if dg and (dmax is None or dg[0] > dmax[0]):
                dmax = dg + (art, bed)
            if dr and (dmaxn is None or dr[0] > dmaxn[0]):
                dmaxn = dr + (art, bed)
            w("%-3s %-5s | %-14s | %-14s | %-14s | %-18s | %-18s | %-25s | %s" % (
                art, bed, fz(sg), fz(sr_), fz(sf_), dz(dg), dz(dr), "%+.2f / %+.2f" % bz if bz else "–",
                " ".join("%+.1f:%d" % (e, c["n"]) for e, c in pkt)))
    w("")
    n = 1
    if dmax:
        gr = max(dmax[0] + 2 * dmax[1], dmaxn[0] + 2 * dmaxn[1] if dmaxn else -9.0)
        w("%d Größte gepaarte Abweichung Festkomma − Gleitkomma der 1-%%-Schwelle über alle Zeilen: %+.3f dB (±%.3f, %s %s) gegen"
          " den Gleitkomma-Weg von steuer.txt%s; Vorgabe C3.3 höchstens +0,2 dB: %s (größter Wert + 2σ = %+.3f dB)." % (
              n, dmax[0], dmax[1], dmax[2], dmax[3],
              " und %+.3f dB (±%.3f, %s %s) gegen Gleitkomma mit derselben Steigung (gleit N, Zweige ohne Vorwissen)" % dmaxn
              if dmaxn else "", "erfüllt" if gr <= 0.2 else "NICHT sicher erfüllt", gr))
        n += 1
    teile = []
    for art in ("SB", "RA"):
        for bed in ("ii", "iii", "iv30", "iv90"):
            x = schw.get((art, bed))
            if x and x[2] and (art, bed) in ST_BEZUG:
                teile.append("%s %s %+.2f (steuer.txt gleit %+.2f: %+.2f)" % (art, bed, x[2][0], ST_BEZUG[(art, bed)][0],
                                                                          x[2][0] - ST_BEZUG[(art, bed)][0]))
    if teile:
        w("%d Schwellen „T3 fest“ (ng_tbv, ganze Kette in Festkomma) gegen die Gleitkomma-Zahlen von steuer.txt:16, 18 (andere"
          " Blöcke): %s." % (n, "; ".join(teile)))
        n += 1
    teile = []
    for art in ("SB", "RA"):
        for bed in ("iii", "o30", "o100"):
            x = schw.get((art, bed))
            if x and x[0] and x[1]:
                teile.append("%s %s %+.2f dB" % (art, bed, x[1][0] - x[0][0]))
    if teile:
        w("%d Steigung mit der Referenz als Stützstelle (Naht §4.3) gegen steuer._korrektur „dreh“ (nur innere Paare), beide in"
          " Gleitkomma, Schwelle N − Schwelle alt: %s." % (n, "; ".join(teile)))
        n += 1
    x = schw.get(("SB", "iin"))
    y = schw.get(("SB", "ii"))
    if x and x[2]:
        pk = punkte("blk", "iin", "SB")
        w("%d Systemblock mit nachgeführter Ablage (ii-n): fest %s dB%s; Restablage des Kontexts vor dem Systemblock (eff.): %s." % (
            n, fz(x[2]), ", das sind %+.2f dB gegen (ii)" % (x[2][0] - y[2][0]) if y and y[2] else "",
            ", ".join("%+.1f dB %.0f Hz" % (e, np.sqrt(c["rest2"] / max(c["n"], 1))) for e, c in pk if c["rest2"] >= 0)))
        n += 1
    teile = []
    for bed, text in (("ii", "Ablage 0"), ("v30", "±30 Hz"), ("v100", "±100 Hz")):
        x = schw.get(("RA", bed))
        if x and x[2]:
            teile.append("%s %+.2f" % (text, x[2][0]))
    teile2 = []
    for bed, text in (("o30", "±30 Hz"), ("o100", "±100 Hz"), ("iii", "0/±200/±400 Hz mit Versatz")):
        x = schw.get(("RA", bed))
        if x and x[2]:
            teile2.append("%s %+.2f" % (text, x[2][0]))
    if teile or teile2:
        w("%d Anfrage, Schwelle fest in dB – mit der Annahme „Ablage 0“ (NG_SYNC.ra_vorw = 1) bei wahrer Ablage: %s; ohne"
          " Vorwissen (ra_vorw = 0): %s." % (n, ", ".join(teile) or "–", ", ".join(teile2) or "–"))
        n += 1
    teile = []
    for art in ("SB", "RA"):
        for bed in ("ii", "iin", "iii", "iv30", "iv90", "v30", "v100", "o30", "o100"):
            pq = [(e, c["q"]) for e, c in punkte("blk", bed, art) if c["q"]]
            x = schw.get((art, bed))
            if len(pq) < 2 or not x or not x[2]:
                continue
            pq.sort(key=lambda t: abs(t[0] - x[2][0]))                      # die zwei Punkte nächst der Schwelle fest
            pa, pb = sorted(pq[:2])
            bez = "fr" if pa[1]["fr"] >= 0 else "fg"
            v1, v2 = _versatz_c3(pa, pb, bez, "fq"), _versatz_c3(pa, pb, "fq", "ff")
            if v1 is not None and v2 is not None:
                teile.append("%s %s %+.3f/%+.3f" % (art, bed, v1, v2))
    if teile:
        w("%d Zerlegung des Abstands Festkomma − Gleitkomma an den zwei Punkten um die Schwelle (Spalte f_fq = Gleitkomma-Dekoder"
          " auf den Festkomma-Softwerten s6; ohne Vorwissen gegen „gleit N“), in dB: Softwerte (schlitz_fest E1, s6) / Softbit"
          " {z, m} und Dekoder ng_tbv: %s." % (n, "; ".join(teile)))
        n += 1
    w("%d Unsicherheit: ±1σ wie angegeben aus den Fehlerzahlen, die Blöcke als unabhängig gerechnet. In (ii-n) teilen sich"
      " mehrere gezählte Blöcke eine Verbindung (Systemblock 3, Steuerworte 6 je Verbindung mit derselben Ablage): dort ist"
      " die wahre Unsicherheit größer, höchstens das √3- bzw. √6-Fache (Schätzung: vollständig abhängige Blöcke)." % n)
    n += 1
    x0 = sum(max(v["x0"], 0) for k, v in d.items() if k[0] in ("blk", "rausch"))
    nb = sum(v["n"] for k, v in d.items() if k[0] in ("blk", "rausch"))
    fa = sum(max(v["falsch"], 0) for k, v in d.items() if k[0] == "blk")
    nf = sum(v["ff"] for k, v in d.items() if k[0] == "blk")
    w("%d Sättigung von X0 (schlitz_fest G2-6): %d von %d Aufträgen der Formen 2/3. Falsch angenommen (gültig gemeldet, aber"
      " anderer Block) mit Sendesignal: %d von %d Blockfehlern (SB und RA zusammen; je Zeile unten)." % (n, x0, nb, fa, nf))
    n += 1
    w("")
    # ------------------------------------------------------------ 2 Rauschen und Stille
    w("2 FORMEN 2 UND 3 OHNE SENDESIGNAL (Festkomma): Anteil der Aufträge mit stimmender Prüfsumme, mit block = 0 und gültig")
    w("gemeldet (gültig = Prüfsumme stimmt ∧ block ≠ 0, Naht §0 Nr. 20). rausch = weißes Rauschen (Pegel wie Es/N0 0 dB),")
    w("eins = Abtastwerte −1/0/+1, stille = Nullstrom; Zweig wiener = mit Vorwissen (UE-Kontext n = 1 bzw. „Ablage 0“), dreh = ohne.")
    w("Art Fall    Zweig  | Aufträge | Prüfsumme stimmt     | block = 0        | gültig gemeldet (95 %)          | Erwartung")
    for art in ("SB", "RA"):
        erw = 2.0 ** -16 if art == "SB" else 2.0 ** -8
        for fall in ("rausch", "eins", "stille"):
            for zweig in ("wiener", "dreh"):
                zz = [v for k, v in d.items() if k[0] == "rausch" and k[1] == "%s-%s" % (fall, zweig) and k[2] == art]
                if not zz:
                    continue
                N_ = sum(v["n"] for v in zz)
                crc, nul, gu = (sum(v[f] for v in zz) for f in ("crc", "null", "gueltig"))
                lo, hi = _poisson95(gu)
                w("%-3s %-7s %-6s | %8d | %7d = %.2e | %7d = %.1e | %5d = %.2e (%.1e … %.1e) | %s" % (
                    art, fall, zweig, N_, crc, crc / N_, nul, nul / N_, gu, gu / N_, lo / N_, hi / N_,
                    "keiner" if fall == "stille" else "2^-%d = %.2e" % (16 if art == "SB" else 8, erw)))
    nd = {}
    for art in ("SB", "RA"):
        zz = [v for k, v in d.items() if k[0] == "rausch" and k[1] in ("rausch-dreh", "eins-dreh") and k[2] == art]
        if zz:
            nd[art] = (sum(v["null"] for v in zz), sum(v["n"] for v in zz))
    if len(nd) == 2:
        w("Ohne die Regel block ≠ 0 meldete der Zweig ohne Vorwissen auf Rauschen den Block aus lauter Nullen als gültig:"
          " Systemblock %d von %d = %.2f %%, Anfrage %d von %d = %.2f %% (kleine Softwerte fallen in die Totzone des Softbits,"
          " |S| ≤ 1; im Zweig „dreh“ schrumpft der Faktor u = G0 mit dem Mittel der Pilotsummen). Mit der Regel bleibt der"
          " Anteil gültig gemeldeter Blöcke bei 2^-16 bzw. 2^-8; auf Stille ist es keiner." % (
              nd["SB"][0], nd["SB"][1], 100.0 * nd["SB"][0] / nd["SB"][1], nd["RA"][0], nd["RA"][1],
              100.0 * nd["RA"][0] / nd["RA"][1]))
    w("")
    # ------------------------------------------------------------ 3 Steuerworte T3 fest je Klasse
    w("3 STEUERWORTE MIT T3 GANZ IN FESTKOMMA (Form 1 → ng_tbv), je Zeile wie steuer_c.txt:15-23")
    w("Format   Klasse | (ii) fest (±1σ) | (ii-n) fest (±1σ) | T2 fest (ii-n) steuer_c.txt | Gewinn T3 | Restablage (ii-n) am 1-%-Punkt | Punkte (ii-n) Es/N0:Fehler/Blöcke")
    sn = {}
    for sendung in ("3al1", "al3"):
        for name, kand, kl, _ in ZEILEN_C3[sendung]:
            p2, pn = punkte("sw", "ii", name, kl), punkte("sw", "iin", name, kl)
            if not p2 and not pn:
                continue
            s2, s_n = _schwelle_c3(p2, "ff"), _schwelle_c3(pn, "ff")
            sn[(name, kl)] = s_n
            rest = "–"
            if s_n:
                cc = [c for e, c in pn if e in s_n[2]]
                rest = "%.0f … %.0f Hz" % tuple(sorted(np.sqrt(c["rest2"] / max(c["n"], 1)) for c in cc))
            t2 = T2_IIN[(name, kl)]
            w("%-8s %-6s | %-15s | %-17s | %+.2f                       | %-9s | %-30s | %s" % (
                name, kl, fz(s2), fz(s_n), t2, "%+.2f" % (t2 - s_n[0]) if s_n else "–", rest,
                "  ".join("%+.1f:%d/%d" % (e, c["ff"], c["n"]) for e, c in pn)))
    w("")
    kls = {"K0": {"AL1": ("AL1 SE0", "AL1 SE1", "AL1 SE2"), "AL2": ("AL2",), "AL3": ("AL3",)},
           "KT": {"AL1": ("AL1 SE2",)}, "KU": {"AL1": ("AL1 SE0", "AL1 SE1"), "AL2": ("AL2",)}}
    n14 = {}
    for kl, al in kls.items():
        for a_, namen in al.items():
            ws = [sn.get((nm, kl)) for nm in namen]
            if all(ws):
                schl = max(ws, key=lambda s_: s_[0])
                n14[(kl, a_)] = (schl[0], schl[1], namen[ws.index(schl)])
    if n14:
        w("Schwellen der Kandidatenwahl (Naht C3 §13 N14): je Klasse und Bündelung das schlechteste gelesene SE in (ii-n), auf")
        w("0,1 dB aufgerundet; in Klammern der Wert von C3.1 (tbv_c3.txt N14, aus T2 (ii-n) und dem Gewinn in (ii) abgeleitet):")
        for kl in ("K0", "KT", "KU"):
            w("  %s: %s" % (kl, "; ".join("%s %+.1f dB (gemessen %+.2f ±%.2f an %s; C3.1 %+.1f)" % (
                a_, _auf01(n14[(kl, a_)][0]), n14[(kl, a_)][0], n14[(kl, a_)][1], n14[(kl, a_)][2], C31_N14[(kl, a_)])
                for a_ in ("AL1", "AL2", "AL3") if (kl, a_) in n14)))
        if len(n14) == 6:
            g = lambda kl, a_: "%.1f" % _auf01(n14[(kl, a_)][0]) if (kl, a_) in n14 else "NGM_NICHT_LESBAR"
            w("C-Initialisierer für ng/mac/src/ngm_dci.c (ersetzt AL_SCHWELLE):")
            w("/* 1-%-Schwellen T3 fest (ii-n) der neuen Lage in dB, [Klasse K0, KT, KU][AL] (ng/sim/ergebnis/steuer_c3.txt Teil 3) */")
            w("static const double AL_SCHWELLE[3][4] = {")
            w("    { 0.0, %s, %s, %s },  /* K0 */" % (g("K0", "AL1"), g("K0", "AL2"), g("K0", "AL3")))
            w("    { 0.0, %s, NGM_NICHT_LESBAR, NGM_NICHT_LESBAR },  /* KT: nur SE2 */" % g("KT", "AL1"))
            w("    { 0.0, %s, %s, NGM_NICHT_LESBAR },  /* KU: SE0, SE1, SE0+1 */" % (g("KU", "AL1"), g("KU", "AL2")))
            w("};")
            ab = max(abs(_auf01(n14[k][0]) - C31_N14[k]) for k in n14)
            w("Größte Abweichung der aufgerundeten Werte von der Ableitung in C3.1: %.1f dB." % ab)
    teile = []
    for (name, kl), ref in C31_II.items():
        s2 = _schwelle_c3(punkte("sw", "ii", name, kl), "ff")
        if s2:
            teile.append("%s %s %+.2f ±%.2f (C3.1 %+.2f ±%.2f)" % (name, kl, s2[0], s2[1], ref[0], ref[1]))
    if teile:
        w("Gegenprobe (ii) gegen C3.1 Teil F (tbv_c3.txt, andere Blöcke): %s. Für AL1 SE0 K0 stützt steuer_c.txt:36 den neuen"
          " Wert: T3 gleit +2,86 dB plus Festkomma-Abstand +0,05 dB (tbv_c3.txt Teil F) = +2,91 dB." % "; ".join(teile))
    x = schw.get(("SB", "iin"))
    if x and x[2] and sn.get(("AL3", "K0")):
        w("Reichweite im Vergleich, alles (ii-n) in Festkomma: Systemblock %+.2f dB, Steuerwort AL3 (Anmeldeantwort, K0) %+.2f dB –"
          " der Systemblock trägt %.2f dB weiter als das Wort, mit dem die BS die Anmeldung beantwortet." % (
              x[2][0], sn[("AL3", "K0")][0], sn[("AL3", "K0")][0] - x[2][0]))
    w("")
    # ------------------------------------------------------------ Rohdaten
    w("=" * 130)
    w("Rohdaten (über die Läufe addiert). blk: Es/N0: Blöcke, Fehler gleit / gleit N / fest / beide (gleit und fest), dann")
    w("Prüfsumme stimmt / gültig / falsch angenommen, X0-Sättigungen, verloren (Grobaufsicht):")
    for art in ("SB", "RA"):
        for bed in ("ii", "iin", "iii", "iv30", "iv90", "v30", "v100", "o30", "o100"):
            for e, c in punkte("blk", bed, art):
                q = c["q"]
                w("  blk %-2s %-5s %+5.2f dB: %7d  %5d / %5s / %5d / %5d   %7d / %7d / %3d   x0 %d  verloren %d  (%.0f s, %d Läufe)%s" % (
                    art, bed, e, c["n"], c["fg"], "–" if c["fr"] < 0 else c["fr"], c["ff"], c["fb"], c["crc"], c["gueltig"],
                    c["falsch"], c["x0"], c["verl"], c["zeit"], c["laeufe"],
                    "  | mit f_fq: %d Blöcke, gleit %d / gleit N %s / f_fq %d / fest %d" % (
                        q["n"], q["fg"], "–" if q["fr"] < 0 else q["fr"], q["fq"], q["ff"]) if q else ""))
    w("sw (Steuerworte T3 fest): Es/N0: Fehler/Blöcke, verloren:")
    for bed in ("ii", "iin"):
        for sendung in ("3al1", "al3"):
            for name, kand, kl, _ in ZEILEN_C3[sendung]:
                pk = punkte("sw", bed, name, kl)
                if pk:
                    w("  sw %-3s %-8s %-2s: %s" % (bed, name, kl, "  ".join("%+.2f:%d/%d,%d" % (e, c["ff"], c["n"], c["verl"])
                                                                           for e, c in pk)))
    zeit = sum(v["zeit"] for v in d.values())
    w("Rechenzeit aller Punkte zusammen %.0f CPU-s (%d Zeilen)." % (zeit, len(d)))
    open(TXT_C3, "w").write("\n".join(aus) + "\n")
    print("\n".join(aus))


def _poisson95(k):
    """95-%-Bereich der Erwartung zu k gezählten Ereignissen (Poisson, Näherung nach Wilson-Hilferty; k = 0: 0 … 3,69)"""
    if k == 0:
        return 0.0, 3.69
    lo = k * (1 - 1 / (9.0 * k) - 1.96 / (3.0 * np.sqrt(k))) ** 3
    hi = (k + 1) * (1 - 1 / (9.0 * (k + 1)) + 1.96 / (3.0 * np.sqrt(k + 1))) ** 3
    return float(lo), float(hi)


# ---------------------------------------------------------------------------------------------------- Hauptteil
def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    teil = sys.argv[1]
    if teil == "auswertung":
        auswertung()
        return
    if teil == "causwertung":
        causwertung()
        return
    if teil == "c3auswertung":
        c3auswertung()
        return
    a = sys.argv[2:]

    def esl(s):
        if ":" in s:                                                         # Bereich a:b:Schritt
            a0, b0, d0 = (float(x) for x in s.split(":"))
            return [round(float(x), 2) for x in np.arange(a0, b0 + d0 / 2, d0)]
        return [float(x) for x in s.split(",")]

    # Aufträge ohne Frist; die Frist je Punkt wird unten eingesetzt (Stelle „F“)
    if teil == "bler":
        mx = int(a[4]) if len(a) > 4 else 12000
        auftr = [(b, r, k, e, mx, "F") for b in a[0].split(",") for r in a[1].split(",") for k in a[2].split(",")
                 for e in esl(a[3])]
        fn = punkt_bler
    elif teil == "korrektur":
        auftr = [(b, r, e, 4000, "F") for b in a[0].split(",") for r in a[1].split(",") for e in esl(a[2])]
        fn = punkt_korrektur
    elif teil == "umlauf":
        auftr = [(f, k, e, 12000, "F") for f in a[0].split(",") for k in a[1].split(",") for e in esl(a[2])]
        fn = punkt_umlauf
    elif teil == "skala":
        auftr, fn = [(a[0], a[1], a[2], e, 6000, "F") for e in esl(a[3])], punkt_skala
    elif teil == "blind":
        zahl = int(a[2]) if len(a) > 2 else 100000
        # „rausch“ und „fremd“: vier Prozesse mit verschiedenen Zufallsfolgen, je zahl Unterrahmen
        auftr = [(a[0], e, zahl, "F", j) for e in esl(a[1]) for j in range(4 if a[0] in ("rausch", "fremd") else 1)]
        fn = punkt_blind
    elif teil == "ablage":
        auftr, fn = [(e, 20000, "F") for e in esl(a[0])], punkt_ablage
    elif teil == "ton":
        zahl = int(a[2]) if len(a) > 2 else 40000
        auftr, fn = [(f, e, zahl, "F") for f in a[0].split(",") for e in esl(a[1])], punkt_ton
    elif teil == "cbler":
        deks = None if len(a) < 5 or a[4] == "-" else tuple(a[4].split(","))
        mx = int(a[5]) if len(a) > 5 else 12000
        korr = a[6] if len(a) > 6 else None
        assert korr is None or a[0] != "iin", "Korrektur-Variante nur für i, ii, iii, iv"
        auftr = [(b, s, k, deks or (("fest",) if k == "T2" else ("gleit",)), e, mx, "F", korr) for b in a[0].split(",")
                 for s in a[1].split(",") for k in a[2].split(",") for e in esl(a[3])]
        fn = punkt_cbler
    elif teil == "cblind":
        zahl = int(a[2]) if len(a) > 2 else 20000
        # „leer“: vier Prozesse mit verschiedenen Zufallsfolgen, je zahl Unterrahmen
        auftr = [(a[0], e, zahl, "F", j) for e in esl(a[1]) for j in range(4 if a[0] == "leer" else 1)]
        fn = punkt_cblind
    elif teil == "cablage":
        auftr, fn = [(f, e, 4000, "F") for f in a[0].split(",") for e in esl(a[1])], punkt_cablage
    elif teil == "stufe0":
        mx = int(a[2]) if len(a) > 2 else 12000
        auftr, fn = [(b, e, mx, "F") for b in a[0].split(",") for e in esl(a[1])], punkt_stufe0
    elif teil == "c3blk":
        mx = int(a[3]) if len(a) > 3 else 20000
        auftr, fn = [(r, b, e, mx, "F") for r in a[0].split(",") for b in a[1].split(",") for e in esl(a[2])], punkt_c3blk
    elif teil == "c3sw":
        mx = int(a[3]) if len(a) > 3 else 12000
        auftr, fn = [(b, s, e, mx, "F") for b in a[0].split(",") for s in a[1].split(",") for e in esl(a[2])], punkt_c3sw
    elif teil == "c3rausch":
        zahl = int(a[2]) if len(a) > 2 else 50000
        # vier Prozesse mit verschiedenen Zufallsfolgen je Zweig (Stille: einer); zwei Zweige nacheinander
        auftr = [(r, f, z, zahl, "F", j) for r in a[0].split(",") for f in a[1].split(",") for z in ("wiener", "dreh")
                 for j in range(1 if f == "stille" else 4)]
        fn = punkt_c3rausch
    else:
        raise SystemExit("unbekannter Teil %s" % teil)
    proz = min(4, len(auftr))
    c3 = teil in ("c3blk", "c3sw", "c3rausch")
    frist = (FRIST_C3 if c3 else FRIST) / -(-len(auftr) // proz)
    auftr = [tuple(frist if v == "F" else v for v in t) for t in auftr]
    ziel, kopf = (TSV_C, KOPF_C) if teil in ("cbler", "cblind", "cablage", "stufe0") else (TSV, KOPF)
    if c3:
        ziel, kopf = TSV_C3, KOPF_C3
    neu = not os.path.exists(ziel)
    t0 = time.time()
    with Pool(proz) as pool, open(ziel, "a") as tsv:
        if neu:
            tsv.write(kopf)
        for zeilen in pool.imap_unordered(fn, auftr):
            for z in zeilen:
                tsv.write(z)
                sys.stdout.write(z)
            tsv.flush()
            sys.stdout.flush()
    print("Laufzeit %.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
