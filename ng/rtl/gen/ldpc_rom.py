#!/usr/bin/env python3
"""ldpc_rom.py – erzeugt die ROM-Inhalte des LDPC-Wegs von HNAP-NG (Kodierer ng_ldpc_enc.v, später der Decoder):
Basisgraph-ROM (Kantenliste), Zeigertabelle und Stufentabelle. Quelle sind dieselben Tabellen wie in der Simulation:
ng/sim/ldpc_fest.py (kantenliste, Kode, stufe_info; dahinter nrldpc.lade_sionna mit ng/ext/sionna_bg/5G_bg{1,2}.csv und
stufen.groessen), mit dem festgelegten NCB_MAX = 8192 (ldpc_fest.NCB_MAX).

Aufruf (aus beliebigem Verzeichnis):
  python3 ng/rtl/gen/ldpc_rom.py [ORDNER]   schreibt ORDNER/ldpc_kanten.hex und ORDNER/ldpc_tabelle.hex
                                            (Vorgabe ORDNER = ng/rtl/rom); deterministisch
  python3 ng/rtl/gen/ldpc_rom.py --pruefe   Selbstprüfung, Exit 0 = bestanden: Felder gegen ldpc_fest, und der Rechenweg
                                            von ng_ldpc_enc.v (Wortbreite W, Trichterschieber, Kern über die Summe der
                                            vier Kernzeilen, Ausgabe über den Ringindex) allein aus den ROM-Worten gegen
                                            ldpc_fest.Kode.kodiere/sende_f, alle 15 Stufen × rv 0–3 × 4 Nutzlasten
  python3 ng/rtl/gen/ldpc_rom.py --liste    Stufentabelle und Kodierer-Kennzahlen als Klartext
  python3 ng/rtl/gen/ldpc_rom.py --umlauf ORDNER   nur für den Prüfstand: ORDNER/ldpc_tabelle_umlauf.hex = Tabellen-ROM
                                            mit einem Kode auf Platz 15, bei dem E > R (Umlauf) und E/Qm > R ist
                                            (k 208, E 4160, QPSK); die Stufentabelle selbst hat E ≤ R

==================================================================================================== Dateiformat
Beide Dateien: eine Hexzahl je Zeile, 5 Stellen (18 bit, ohne Vorzeichen), Großbuchstaben, Zeile n = Adresse n, volle
Tiefe (für $readmemh). 18 bit = Breite eines Blockspeichers im 18-bit-Betrieb.

ldpc_kanten.hex – Kanten-ROM, 4096 Worte × 18 bit (Adresse 12 bit):
  Wort = [17] 0 | [16] L, letzte Kante der Zeile | [15:9] Basisspalte c (0 … Nsp−1) | [8:0] Verschiebung s mod Zc
  Bits [15:0] sind genau das Kantenwort von ng/sim/ldpc_vektoren.py (tab/kanten.hex: Spalte << 9 | Verschiebung).
  Reihenfolge: die 14 Paare (BG, Zc) der Stufentabelle aufsteigend (ldpc_fest.paare(): BG1 vor BG2, Zc aufsteigend),
  je Paar ALLE M Zeilen 0 … M−1 (BG1 46, BG2 42 – auch die Erweiterungszeilen für Zusatzredundanz), je Zeile die Kanten
  aufsteigend nach Spalte (= Kantenreihenfolge des Decoders, ldpc_fest Kopf (6), und des Kodierers). Zeilen und Paare
  lückenlos hintereinander; 3591 Kanten belegt, Rest 0.
  Bedeutung: Prüfgleichung j (0 … Zc−1) der Zeile r verknüpft je Kante das Kodebit n = c·Zc + (j + s) mod Zc.

ldpc_tabelle.hex – Tabellen-ROM, 1024 Worte × 18 bit (Adresse 10 bit):
    0 … 383   Stufentabelle: 16 Plätze zu 24 Worten, Stufe n ab Adresse 24·n. Platz 15 ist leer (alle Worte 0);
              Zc = 0 heißt „Platz unbelegt“ (ng_ldpc_enc meldet dann job_err).
  384 … 1013  Zeigertabelle: je Paar (Reihenfolge wie im Kanten-ROM) M + 1 Worte. Wort r = 0 … M−1:
              [17:12] Grad d_r (Kanten der Zeile r), [11:0] Adresse der ersten Kante der Zeile r im Kanten-ROM.
              Wort M: [11:0] Ende (Adresse hinter der letzten Kante des Paares), [17:12] 0.
              Kanten der Zeile r: Zeiger[r][11:0] … Zeiger[r+1][11:0] − 1; die letzte trägt L = 1.
  1014 … 1023 0.

  Stufenplatz, Wort i (alle Werte ohne Vorzeichen):
     0 BG (1 oder 2)            1 Zc                     2 Qm (Bits je Zelle)        3 k (Nutzbits samt Prüfsumme)
     4 k/8 (Nutzbytes)          5 E (Sendebits)
     6 C' = (E/Qm) mod R        Schrittweite des Bitverschachtelers im Ring ohne Füllbits
     7 K = Kbf·Zc               8 nF = K − k (Füllbits)  9 Fa = k − 2·Zc (erste Füllposition d im Ring)
    10 Ncb = min(Nmutter, NCB_MAX), Nmutter = 66·Zc (BG1) bzw. 50·Zc (BG2)
    11 R = Ncb − nF             Länge des Rings ohne Füllbits
    12 … 15 k0(rv 0 … 3) = ⌊f_rv·Ncb/Nmutter⌋·Zc (TS 38.212 Tabelle 5.4.2.1-2, wie ldpc_fest)
    16 … 19 g0(rv 0 … 3): Index der ersten Nicht-Füllposition ab k0 (zyklisch) im Ring ohne Füllbits
    20 Zeigerbasis: Adresse im Tabellen-ROM des Zeigers für Zeile 0 des Paares (BG, Zc)
    21 rl = max(3, ⌊(Ncb + 2·Zc − 1)/Zc⌋ − Kbf): letzte Zeile, die der Kodierer rechnet (Spalte Kbf + rl enthält
       die letzte Ringposition; der Kodierer rechnet unabhängig von rv immer den ganzen Ring)
    22 a' = (Zc − a) mod Zc: Kernverschiebung, p0 = rot(λ0 ⊕ λ1 ⊕ λ2 ⊕ λ3, a') mit rot(x, s)[i] = x[(i + s) mod Zc],
       λr = Summe der Informationskanten der Kernzeile r; a = die Verschiebung der Spalte Kbf, die in den Zeilen 0–3
       ungerade oft vorkommt (BG1 hier a = 0, BG2 hier a = 1)
    23 Stufennummer n (Kontrollwort)
  Abgeleitet (nicht gespeichert): Kbf = 22/10, M = 46/42, Nsp = 68/52 aus BG; Wortbreite des Kodierers
  W = 2^lw = größte Zweierpotenz ≤ 8, die Zc teilt; Zw = Zc/W.

Rechenvorschrift Ringindex (gilt für Kodierer und Decoder): Ringposition d = 0 … Ncb−1 ↔ Kodebit d + 2·Zc;
Füllpositionen [Fa, Fa + nF). Ring ohne Füllbits: Index G = 0 … R−1, d(G) = G für G < Fa, sonst G + nF. Strombit e[n]
(n = 0 … E−1) der Sendung rv liegt bei d(G), G = (g0(rv) + n) mod R (= ldpc_fest Kopf (2), auch mit Umlauf).
Sendebit f[t], t = i + j·Qm, ist e[i·E/Qm + j] (TS 38.212 §5.4.2.2); in Sendereihenfolge: G_j = (g0 + j) mod R, je i
weiter um C' (mod R).

Python-Schnittstelle: kanten_rom(), tabelle_rom(), felder(tabelle, nr), kodiere_wie_rtl(kanten, tabelle, nr, rv, bytes).
"""
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HIER, "..", ".."))
sys.path.insert(0, os.path.join(NG, "sim"))
import ldpc_fest as lf                                   # noqa: E402
import stufen                                            # noqa: E402

K_TIEFE = 4096            # Kanten-ROM
T_TIEFE = 1024            # Tabellen-ROM
STUFE_WORTE = 24
STUFE_PLAETZE = 16
ZEIGER_START = STUFE_WORTE * STUFE_PLAETZE               # 384
CM_TIEFE = 2048           # Kodebit-Speicher von ng_ldpc_enc (Worte zu 8 bit)
ACC_TIEFE = 64            # Akkumulator von ng_ldpc_enc (Worte)
MASKE18 = (1 << 18) - 1
FELDER = ("bg", "zc", "qm", "k", "k_bytes", "e", "c_ring", "K", "nf", "fa", "ncb", "R", "k0_0", "k0_1", "k0_2", "k0_3",
          "g0_0", "g0_1", "g0_2", "g0_3", "zeigerbasis", "rl", "a_kern", "nr")
assert len(FELDER) == STUFE_WORTE


def wortbreite_log(zc):
    """lw: W = 2^lw = größte Zweierpotenz ≤ 8, die Zc teilt (wie ng_ldpc_enc.v)"""
    lw = 0
    while lw < 3 and zc % (2 << lw) == 0:
        lw += 1
    return lw


def bg_konst(bg):
    """(Kbf, M, Nsp)"""
    M, nsp, kbf = lf.BG_DIM[bg]
    return kbf, M, nsp


def kern_verschiebung(kl, kbf, zc):
    """a' aus den Kernzeilen 0–3; prüft dabei die Kernstruktur, die ng_ldpc_enc.v voraussetzt"""
    zaehl = {}
    for r in range(4):
        for c, s in kl[r]:
            if c >= kbf:
                assert c < kbf + 4, "Kernzeile %d greift über die Kernspalten hinaus" % r
                zaehl[(c, s)] = zaehl.get((c, s), 0) + 1
    ungerade = [cs for cs, n in zaehl.items() if n % 2]
    assert len(ungerade) == 1 and ungerade[0][0] == kbf, "Summe der Kernzeilen ergibt nicht P^a·p0: %r" % ungerade
    return (zc - ungerade[0][1]) % zc


def pruefe_struktur(kl, kbf, M):
    """Voraussetzungen des Kodierers: Zeilen 0–2 bestimmen p1–p3 durch Einsetzen, Zeilen ≥ 4 je eine Erweiterungsspalte;
    die zu bestimmende Spalte ist jeweils die letzte Kante der Zeile (Verschiebung 0), alle anderen Spalten sind dann
    schon bekannt; in den Zeilen 0–3 ist die letzte Kante eine Kernspalte."""
    for r in range(M):
        cs = [c for c, _ in kl[r]]
        assert cs == sorted(cs) and len(set(cs)) == len(cs)
        c_l, s_l = kl[r][-1]
        if r < 3:
            assert (c_l, s_l) == (kbf + r + 1, 0) and all(c < kbf + r + 1 for c in cs[:-1]), "Kernzeile %d" % r
        elif r == 3:
            assert c_l >= kbf
        else:
            assert (c_l, s_l) == (kbf + r, 0) and all(c < kbf + 4 for c in cs[:-1]), "Zeile %d" % r


# ---------------------------------------------------------------------------------------------------- Inhalte
def kanten_rom():
    """→ (Worte [K_TIEFE], Paare [(bg, zc)], Zeigertabelle je Paar [(adresse, grad)] mit M + 1 Einträgen)"""
    worte, paare, zeiger = [], [], []
    for bg, zc in lf.paare():
        kbf, M, nsp = bg_konst(bg)
        kl = lf.kantenliste(bg, zc)
        assert len(kl) == M
        pruefe_struktur(kl, kbf, M)
        z = []
        for r in range(M):
            z.append((len(worte), len(kl[r])))
            for t, (c, s) in enumerate(kl[r]):
                assert 0 <= c < nsp < 128 and 0 <= s < zc < 512
                worte.append(((t == len(kl[r]) - 1) << 16) | (c << 9) | s)
        z.append((len(worte), 0))
        paare.append((bg, zc))
        zeiger.append(z)
    assert len(worte) <= K_TIEFE, "Kanten-ROM zu klein: %d" % len(worte)
    return worte + [0] * (K_TIEFE - len(worte)), paare, zeiger


def zeigerbasen(zeiger):
    zbasis, a = [], ZEIGER_START
    for z in zeiger:
        zbasis.append(a)
        a += len(z)
    assert a <= T_TIEFE, "Tabellen-ROM zu klein: %d" % a
    return zbasis


def felder_kode(kd, nr, paare, zbasis):
    """24 Felder (FELDER) eines Stufenplatzes aus ldpc_fest.Kode kd; prüft die Voraussetzungen von ng_ldpc_enc.v"""
    bg, zc, k, e, qm = kd.bg, kd.zc, kd.k, kd.e, kd.qm
    kbf, M, nsp = bg_konst(bg)
    K, ncb, R = kd.K, kd.ncb, kd.ring_laenge
    nf = K - k
    fa = k - 2 * zc
    assert K == kbf * zc and R == ncb - nf and fa >= 0 and fa + nf <= ncb
    assert e % qm == 0
    g0 = []
    for rv in range(4):
        d0 = int(kd.pos[rv][0])
        g = d0 if d0 < fa else d0 - nf
        assert 0 <= g < R
        g0.append(g)
    pi = paare.index((bg, zc))
    kl = lf.kantenliste(bg, zc)
    rl = max(3, (ncb + 2 * zc - 1) // zc - kbf)
    assert kbf + rl < nsp
    f = {"bg": bg, "zc": zc, "qm": qm, "k": k, "k_bytes": k // 8, "e": e, "c_ring": (e // qm) % R, "K": K,
         "nf": nf, "fa": fa, "ncb": ncb, "R": R, "zeigerbasis": zbasis[pi], "rl": rl,
         "a_kern": kern_verschiebung(kl, kbf, zc), "nr": nr}
    for rv in range(4):
        f["k0_%d" % rv] = kd.k0[rv]
        f["g0_%d" % rv] = g0[rv]
    for n in FELDER:
        assert 0 <= f[n] <= MASKE18, (nr, n, f[n])
    lw = wortbreite_log(zc)
    zw = zc >> lw
    assert zw <= ACC_TIEFE - 1 and (kbf + rl + 1) * zw <= CM_TIEFE, "Kodierer-Speicher reicht nicht: Platz %d" % nr
    assert k % 8 == 0 and (k >> lw) << lw == k and k // 8 < 512 and e < 8192 and ncb <= 16383 and qm <= 8
    return f


def stufen_felder(paare, zeiger):
    """→ Liste je Stufe 0 … 14: dict mit den 24 Feldern (FELDER)"""
    zbasis = zeigerbasen(zeiger)
    return [felder_kode(lf.Kode(nr), nr, paare, zbasis) for nr in range(len(stufen.STUFEN))]


# Nur für den Prüfstand (ldpc_tabelle_umlauf.hex, Option --umlauf): Platz 15 mit einem Kode, bei dem E größer als der
# Ring ist (Umlauf, TS 38.212 §5.4.2.1) und E/Qm größer als R (C' = (E/Qm) mod R ≠ E/Qm). Die Stufentabelle selbst hat
# keinen solchen Fall (E ≤ R in allen 15 Stufen).
UMLAUF = {"k": 208, "e": 4160, "qm": 2}


def tabelle_rom(paare, zeiger, umlauf=False):
    t = [0] * T_TIEFE
    plaetze = stufen_felder(paare, zeiger)
    if umlauf:
        kd = lf.Kode(k=UMLAUF["k"], e=UMLAUF["e"], qm=UMLAUF["qm"])
        plaetze.append(felder_kode(kd, 15, paare, zeigerbasen(zeiger)))
    for f in plaetze:
        for i, n in enumerate(FELDER):
            t[STUFE_WORTE * f["nr"] + i] = f[n]
    a = ZEIGER_START
    for z in zeiger:
        for adr, grad in z:
            assert adr < 4096 and grad < 64
            t[a] = (grad << 12) | adr
            a += 1
    return t


def erzeuge():
    k, paare, zeiger = kanten_rom()
    return k, tabelle_rom(paare, zeiger), paare, zeiger


def schreibe_umlauf(ordner):
    """Prüfstand: Tabellen-ROM mit dem Umlauf-Kode auf Platz 15 → ORDNER/ldpc_tabelle_umlauf.hex"""
    _, paare, zeiger = kanten_rom()
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, "ldpc_tabelle_umlauf.hex")
    with open(pfad, "w") as f:
        f.write("".join("%05X\n" % (x & MASKE18) for x in tabelle_rom(paare, zeiger, umlauf=True)))
    return pfad


def felder(tab, nr):
    """Stufenplatz nr aus dem Tabellen-ROM lesen → dict"""
    return {n: tab[STUFE_WORTE * nr + i] for i, n in enumerate(FELDER)}


def schreibe(ordner):
    k, t, paare, zeiger = erzeuge()
    os.makedirs(ordner, exist_ok=True)
    for name, w in (("ldpc_kanten.hex", k), ("ldpc_tabelle.hex", t)):
        with open(os.path.join(ordner, name), "w") as f:
            f.write("".join("%05X\n" % (x & MASKE18) for x in w))
    return len(paare), zeiger[-1][-1][0]


# ---------------------------------------------------------------------------------------------------- Rechenweg RTL
def kodiere_wie_rtl(kanten, tab, nr, rv, nutzbytes, speicher=None):
    """Rechenweg von ng_ldpc_enc.v Wort für Wort, nur aus den ROM-Worten → Sendebits f[0 … E−1] (Liste)"""
    f = felder(tab, nr)
    bg, zc, qm = f["bg"], f["zc"], f["qm"]
    if zc == 0:
        return None
    kbf = 22 if bg == 1 else 10
    nsp = 68 if bg == 1 else 52
    lw = wortbreite_log(zc)
    W = 1 << lw
    zw = zc >> lw
    mw = W - 1                                           # Bitindex im Wort
    mwert = (1 << W) - 1                                 # Wortinhalt
    cm = [0] * CM_TIEFE
    coltab = [(c * zw) % CM_TIEFE for c in range(nsp)]
    # Eingang: Byte j, Bit 7 zuerst = Kodebit 8j; Wort w hält die Kodebits w·W … w·W + W − 1 (Bit b = Kodebit w·W + b)
    wa = 0
    for b in nutzbytes:
        rev = int("{:08b}".format(int(b))[::-1], 2)
        for q in range(8 >> lw):
            cm[wa] = (rev >> (q * W)) & mwert
            wa += 1
    for _ in range(f["nf"] >> lw):
        cm[wa] = 0
        wa += 1

    def lauf(acc, c, s, erste):
        q0, o = s >> lw, s & mw
        basis = coltab[c]
        q = q0
        vorher = None
        for n in range(zw + 1):
            wort = cm[basis + q]
            q = 0 if q == zw - 1 else q + 1
            if n:
                stueck = (((wort << W) | vorher) >> o) & mwert
                acc[n - 1] = stueck if erste else acc[n - 1] ^ stueck
            vorher = wort

    def schreibe_spalte(acc, c):
        for m in range(zw):
            cm[coltab[c] + m] = acc[m]

    ptr0 = tab[f["zeigerbasis"]] & 0xFFF
    acc = [0] * ACC_TIEFE
    # Phase A: Informationskanten der Zeilen 0–3 → λ0 ⊕ λ1 ⊕ λ2 ⊕ λ3 nach Spalte Kbf
    ea, row, erste = ptr0, 0, True
    while True:
        w = kanten[ea]
        c, s, last = (w >> 9) & 0x7F, w & 0x1FF, (w >> 16) & 1
        if not last and c < kbf:
            lauf(acc, c, s, erste)
            erste = False
        elif last:
            if row == 3:
                break
            row += 1
        ea += 1
    schreibe_spalte(acc, kbf)
    # Phase A2: p0 = rot(Spalte Kbf, a')
    lauf(acc, kbf, f["a_kern"], True)
    schreibe_spalte(acc, kbf)
    # Phase CD: Zeilen 0 … rl ohne Zeile 3, je Zeile alle Kanten außer der letzten → Spalte der letzten Kante
    ea, row, erste = ptr0, 0, True
    while True:
        w = kanten[ea]
        c, s, last = (w >> 9) & 0x7F, w & 0x1FF, (w >> 16) & 1
        if row == 3:
            if last:
                if f["rl"] == 3:
                    break
                row += 1
        elif not last:
            lauf(acc, c, s, erste)
            erste = False
        else:
            schreibe_spalte(acc, c)
            if row == f["rl"]:
                break
            row += 1
            erste = True
        ea += 1
    # Ausgabe in Sendereihenfolge über den Ringindex
    aus = []
    g = gj = f["g0_%d" % rv]
    i = 0
    for t in range(f["e"]):
        d = g if g < f["fa"] else g + f["nf"]
        c = d + 2 * zc
        aus.append((cm[c >> lw] >> (c & mw)) & 1)
        if i == qm - 1:
            i = 0
            gj = 0 if gj + 1 == f["R"] else gj + 1
            g = gj
        else:
            i += 1
            g = g + f["c_ring"]
            if g >= f["R"]:
                g -= f["R"]
    if speicher is not None:
        speicher[:] = cm
    return aus


# ---------------------------------------------------------------------------------------------------- Prüfung, Liste
def pruefe():
    befunde = 0

    def melde(ok, text):
        nonlocal befunde
        befunde += not ok
        print("   %s %s" % ("ok    " if ok else "FEHLER", text), flush=True)

    k, t, paare, zeiger = erzeuge()
    print("a) Kanten-ROM und Zeigertabelle gegen ldpc_fest.kantenliste (alle Zeilen, alle 14 Paare)")
    for p, (bg, zc) in enumerate(paare):
        kl = lf.kantenliste(bg, zc)
        zb = ZEIGER_START + sum(len(z) for z in zeiger[:p])
        ok = True
        for r in range(len(kl)):
            a0, a1 = t[zb + r] & 0xFFF, t[zb + r + 1] & 0xFFF
            ok &= (t[zb + r] >> 12) == len(kl[r]) == a1 - a0
            ok &= [((k[a] >> 9) & 0x7F, k[a] & 0x1FF) for a in range(a0, a1)] == kl[r]
            ok &= [(k[a] >> 16) & 1 for a in range(a0, a1)] == [0] * (len(kl[r]) - 1) + [1]
            ok &= all(k[a] >> 17 == 0 for a in range(a0, a1))
        melde(ok, "Paar BG%d Zc %3d: %d Zeilen, %d Kanten ab %d" % (bg, zc, len(kl), sum(map(len, kl)), t[zb] & 0xFFF))
    print("b) Stufentabelle gegen ldpc_fest.stufe_info / Kode (Positionsfolgen aller rv über den Ringindex)")
    for nr in range(len(stufen.STUFEN)):
        f = felder(t, nr)
        s = lf.stufe_info(nr)
        kd = lf.Kode(nr)
        ok = all(f[a] == s[b] for a, b in (("bg", "bg"), ("zc", "zc"), ("qm", "qm"), ("k", "k"), ("e", "e"),
                                            ("K", "K"), ("nf", "fuell"), ("ncb", "ncb"), ("R", "ring")))
        ok &= [f["k0_%d" % rv] for rv in range(4)] == s["k0"] and f["nr"] == nr and f["k_bytes"] == s["k"] // 8
        pos_ok = True
        for rv in range(4):
            n = np.arange(f["e"])
            g = (f["g0_%d" % rv] + n) % f["R"]
            d = np.where(g < f["fa"], g, g + f["nf"])
            pos_ok &= bool(np.array_equal(d, kd.pos[rv]))
        melde(ok and pos_ok, "Stufe %2d: Felder %s, Positionsfolgen rv0–3 über g0/R/Fa/nF %s" % (nr, ok, pos_ok))
    melde(all(x == 0 for x in t[STUFE_WORTE * 15: STUFE_WORTE * 16]), "Platz 15 leer (Zc = 0)")
    print("c) Rechenweg von ng_ldpc_enc.v aus den ROM-Worten gegen ldpc_fest.Kode.kodiere/sende_f")
    rng = np.random.default_rng(20261127)
    for nr in range(len(stufen.STUFEN)):
        kd = lf.Kode(nr)
        nb = np.concatenate([rng.integers(0, 256, (2, kd.k // 8)), np.zeros((1, kd.k // 8), int),
                             np.full((1, kd.k // 8), 255)]).astype(np.uint8)
        cw = kd.kodiere(lf.bytes_zu_bits(nb, kd.k))
        ok = True
        for rv in range(4):
            soll = kd.sende_f(cw, rv)
            for b in range(nb.shape[0]):
                ok &= kodiere_wie_rtl(k, t, nr, rv, nb[b]) == [int(x) for x in soll[b]]
        f = felder(t, nr)
        melde(ok, "Stufe %2d BG%d Zc %3d W %d: 4 Nutzlasten × rv 0–3 bitgleich %s" % (nr, f["bg"], f["zc"],
                                                                                    1 << wortbreite_log(f["zc"]), ok))
    print("d) Umlauf (nur Prüfstand): Platz 15 = k %d, E %d, Qm %d; Rechenweg gegen ldpc_fest.Kode" % (
        UMLAUF["k"], UMLAUF["e"], UMLAUF["qm"]))
    tu = tabelle_rom(paare, zeiger, umlauf=True)
    ok = tu[:STUFE_WORTE * 15] == t[:STUFE_WORTE * 15] and tu[ZEIGER_START:] == t[ZEIGER_START:]
    kd = lf.Kode(k=UMLAUF["k"], e=UMLAUF["e"], qm=UMLAUF["qm"])
    f = felder(tu, 15)
    nb = np.concatenate([rng.integers(0, 256, (2, kd.k // 8)), np.zeros((1, kd.k // 8), int),
                         np.full((1, kd.k // 8), 255)]).astype(np.uint8)
    cw = kd.kodiere(lf.bytes_zu_bits(nb, kd.k))
    for rv in range(4):
        soll = kd.sende_f(cw, rv)
        for b in range(nb.shape[0]):
            ok &= kodiere_wie_rtl(k, tu, 15, rv, nb[b]) == [int(x) for x in soll[b]]
    melde(ok and kd.umlauf and f["e"] // f["qm"] > f["R"],
          "BG%d Zc %d, R %d, E/R %.2f, C' = %d (E/Qm = %d): 4 Nutzlasten × rv 0–3 bitgleich %s"
          % (f["bg"], f["zc"], f["R"], f["e"] / f["R"], f["c_ring"], f["e"] // f["qm"], ok))
    print("Befunde: %d" % befunde)
    return befunde


def liste():
    k, t, paare, zeiger = erzeuge()
    print("Kanten-ROM: %d Kanten von %d; Tabellen-ROM: Zeigertabelle %d … %d von %d"
          % (zeiger[-1][-1][0], K_TIEFE, ZEIGER_START,
             ZEIGER_START + sum(len(z) for z in zeiger) - 1, T_TIEFE))
    print("Nr BG  Zc Qm    k  E/Qm' K   nF   Fa   Ncb    R  k0(rv0..3)           g0(rv0..3)           ZB  rl a'  W  Zw")
    for nr in range(len(stufen.STUFEN)):
        f = felder(t, nr)
        lw = wortbreite_log(f["zc"])
        print("%2d  %d %3d  %d %4d  %4d %4d %4d %4d  %4d %4d  %-20s %-20s %3d %2d %2d %2d %2d"
              % (nr, f["bg"], f["zc"], f["qm"], f["k"], f["c_ring"], f["K"], f["nf"], f["fa"], f["ncb"], f["R"],
                 [f["k0_%d" % r] for r in range(4)], [f["g0_%d" % r] for r in range(4)], f["zeigerbasis"], f["rl"],
                 f["a_kern"], 1 << lw, f["zc"] >> lw))


def main():
    a = sys.argv[1:]
    if "--pruefe" in a:
        sys.exit(1 if pruefe() else 0)
    if "--liste" in a:
        liste()
        return
    if "--umlauf" in a:
        print("geschrieben: %s" % schreibe_umlauf(a[a.index("--umlauf") + 1]))
        return
    if a and a[0].startswith("-"):
        print(__doc__)
        return
    ordner = a[0] if a else os.path.join(NG, "rtl", "rom")
    npaar, nkant = schreibe(ordner)
    print("geschrieben: %s/ldpc_kanten.hex (%d Paare, %d Kanten), %s/ldpc_tabelle.hex" % (ordner, npaar, nkant, ordner))


if __name__ == "__main__":
    main()
