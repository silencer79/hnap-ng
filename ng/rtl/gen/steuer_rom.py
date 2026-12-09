#!/usr/bin/env python3
"""steuer_rom.py – erzeugt die Tafeln des Steuerbereichs (Form 1) und seit C3.3 der Formen 2 und 3 (Systemblock,
Anfrage) und des Kodes T3 von HNAP-NG aus den Festkommamodellen ng/sim/schlitz_fest.py (Kopf „Form 1“ und „Formen 2
und 3“: FORMEN, f1_tafel, fb_tafel) und ng/sim/steuer_fest.py (SW_PERM, KAND, SW_PERM3); die Modelle sind die
verbindliche Quelle, dort stehen die Rechenvorschriften. Neben ng/rtl/gen/schlitz_rom.py (Datenschlitz), das
unverändert bleibt.

Aufruf (aus beliebigem Verzeichnis, unter 1 s):
  python3 ng/rtl/gen/steuer_rom.py [ORDNER]    schreibt ORDNER/schlitz_form.hex, ORDNER/sw_perm.hex und
                                              ORDNER/sw_perm3.hex (Vorgabe ORDNER = ng/rtl/rom); deterministisch
  python3 ng/rtl/gen/steuer_rom.py --pruefe [ORDNER]
                                              liest die drei Dateien zurück (Vorgabe ng/rtl/rom), vergleicht mit den
                                              Modellen und rechnet F2 (E1 Form 1), G2 (E1 Formen 2/3) und die Adressen
                                              der Dekoder allein aus den Dateien nach (Exit 0 = bestanden)

ENTSCHEIDUNG C3.3 (weicht in einer Einzelheit von ng/fpga/c3_naht.md §4.3 ab): schlitz_form.hex bleibt 144 Worte lang.
Die Konstanten der Formen 2 und 3 stehen in den bisher freien letzten sechs Worten ihrer Formblöcke (0x2A … 0x2F,
0x3A … 0x3F) statt in neuen Abschnitten hinter 0x8F. Grund: ng_eq.v und ng_rx_slot.v des Stands C2 lesen die Datei in
ein Feld [0:143]; mit einem längeren Inhalt bricht jede Simulation des unveränderten RTL ab ($readmemh, „file address
beyond bounds of array“). Kein vorhandenes Wort ändert seinen Wert, kein vorhandenes Modul liest die neuen Worte.

==================================================================================================== Dateiformat
Wie schlitz_rom.py: Kopf aus //-Kommentarzeilen, dann eine Hexzahl je Zeile (Großbuchstaben, feste Stellenzahl, Zeile n
= Adresse n, für $readmemh); vorzeichenbehaftete Felder im Zweierkomplement ihrer Breite.

sw_perm.hex      72 Worte × 7 bit (2 Stellen): Adresse c = 36·Strom + k (Kodebit k = 0 … 35 des Stroms 0 = Polynom 0x6D
                 bzw. 1 = 0x4F) → Ringplatz r = 0 … 71 (Ring[r] = Sendebit e_r, Ratenanpassung TS 36.212 §5.1.4.2,
                 steuer.rm_index(2, 36, 72)); gleich ng/fpga/c1_naht.md §7.2. ng_sw_rx beantwortet die Softbit-
                 Anforderung i des Viterbi (i = 0 … 443) mit u8[sw_perm[36·(i mod 2) + ((i div 2) mod 36)]].

sw_perm3.hex     256 Worte × 8 bit (2 Stellen), Kode T3 (C3; ng/fpga/c3_naht.md §6.1, §10 Nr. 5): Adresse
                 {Blockart[1:0], k[5:0]} → Ringplatz perm_K[k] des Kodebits k von Strom 0 (Polynom 0x6D); Strom i
                 (0x4F, 0x57) liegt bei perm_K[k] + i·K. Blockart 0 Steuerwort (K = 36, Ring 108), 1 Systemblock (K = 64,
                 Ring 192), 2 Anfrage (K = 34, Ring 102); übrige Worte 0. = steuer_fest.SW_PERM3 = tbv_fest.TBV_PERM.
                 ng_sw_rx beantwortet die Anforderung (tv_sb_strom, tv_sb_k) von ng_tbv mit dem Softbit-Wort {z, m} des
                 Ringplatzes sw_perm3[{Blockart, k}] + K·Strom. sw_perm.hex (T2) bleibt für den Stand C2 unverändert.

schlitz_form.hex 144 Worte × 32 bit (8 Stellen), drei Abschnitte:
  0x00 … 0x3F    Formtafel, 16 Worte je Form f = 0 … 3 ab 16·f: Wort 0 = Zahl N_f der Blocksymbole; Wort 1 + n
                 (n = 0 … N_f − 1) = {11'd0, zeile[3:0] in Bit 11:8, lage s8 in Bit 7:0}: Lage des n-ten Blocksymbols
                 in Symbolen ab dem Referenzsymbol (Fensterende n0 + 68·lage + 65) und seine Pilotzeile (Adresse in
                 schlitz_pilot.hex); übrige Worte 0. Form 0 Datenschlitz (+1 … +13, Zeile m), Form 1 Steuerbereich
                 (−2, −1, +1; Zeilen 0, 1, 2), Form 2 Systemblock (+1 … +9, Zeile n) und Form 3 RA-Anfrage (+1 … +4,
                 Zeile n) nach einbau_plan_c.md §1.1 und c3_naht.md §2.2, §2.3.
                 Seit C3.3 dazu der Schätzer der Formen f = 2, 3 (schlitz_fest Kopf „Formen 2 und 3“ G2, fb_tafel) in
                 den Worten 16·f + 10 … 16·f + 15 (0x2A … 0x2F, 0x3A … 0x3F; vorher 0):
                 +10  {D6_3, D6_2, D6_1, D6_0} je s8 (D6_n in Bit 8n + 7 : 8n)    Lagegewicht 6·Δ_n = 3·(2n − (N − 1))
                 +11  {D6_7, D6_6, D6_5, D6_4};  +12  {24'd0, D6_8}                (n ≥ N: 0)
                 +13  {A1[15:0] Bit 31:16, A0[15:0] Bit 15:0}
                 +14  {3'd0, K0[4:0] Bit 28:24, 1'b0, CN0[22:0]}
                 +15  {3'd0, K1[4:0] Bit 28:24, 1'b0, CN1[22:0]}
                 D2_n = D6_n/3 = 2n − (N − 1) (Dreher φ_n = wrap18(rshr(a·D2_n, 1))) und das Paar der Steigung mit
                 der Referenz brauchen keine Tafel. Die Worte 0x35 … 0x39 bleiben 0.
  0x40 … 0x7F    Schätzer Form 1 je maske m = 0 … 7, 8 Worte ab 0x40 + 8·m (maske 0: alles 0 = kein Auftrag):
                 +0  {25'd0, pR2 Bit 6, p1R Bit 5, p01 Bit 4, N[3:0]}     Paare der Steigung, Zahl der gehörten SE
                 +1  {8'd0, D6_2 s8 Bit 23:16, D6_1 s8 Bit 15:8, D6_0 s8 Bit 7:0}   6·Δ_s (Lage minus Schwerpunkt)
                 +2, +3, +4  DQ_0, DQ_1, DQ_2 je s18 in Bit 17:0 (= round(2^16·D6_s/6))
                 +5  {A1[15:0] Bit 31:16, A0[15:0] Bit 15:0}
                 +6  {3'd0, K0[4:0] Bit 28:24, 1'b0, CN0[22:0]}
                 +7  {3'd0, K1[4:0] Bit 28:24, 1'b0, CN1[22:0]}
  0x80 … 0x8F    Einzelkonstanten (je Zeile mit Namen im Kommentar): KC[2], KE[2], AQ[2] (Skala und Gewicht wie Form 0
                 mit Qm 2), W_NQ (Sättigung von NQ22), τ0·2^16, τ1·2^16 (Auskunft), Softbit-Versatz 127, -Faktor 17,
                 -Schiebung 2, -Obergrenze 254, Ringlänge 72, Viterbi-Schritte 222, erster Ausgabeschritt 90,
                 Zahl der Kandidaten 5, Kandidatentafel {n_c[1:0], s0_c[1:0]} je 4 bit (Kandidat c in Bit 4c + 3 : 4c),
                 0.
"""
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HIER, "..", "..", "sim")))
import numpy as np                     # noqa: E402

import schlitz_fest as sf              # noqa: E402
import steuer_fest as sw               # noqa: E402

ROM = os.path.normpath(os.path.join(HIER, "..", "rom"))


def hexwort(v, bits):
    return "%0*X" % ((bits + 3) // 4, int(v) & ((1 << bits) - 1))


def _feld(v, bits):
    return int(v) & ((1 << bits) - 1)


def form_worte():
    """→ Liste (Wert, Kommentar oder None) für schlitz_form.hex"""
    w = []
    for f in range(4):
        lage, zeile = sf.FORMEN[f]
        blk = [(len(lage), "Form %d: Zahl der Blocksymbole" % f)]
        blk += [((_feld(z, 4) << 8) | _feld(l, 8), "Form %d Symbol %d: Zeile %d, Lage %+d" % (f, n, z, l))
                for n, (l, z) in enumerate(zip(lage, zeile))]
        blk += [(0, None)] * (16 - len(blk))
        if f in sf.FB_FORMEN:                                               # C3.3: Schätzer der Formen 2, 3 (Worte +10 … +15)
            t = sf.fb_tafel(f)
            d6 = list(t["d6"]) + [0] * (12 - t["N"])
            assert all(v == (0, None) for v in blk[10:16]) and t["N"] <= 9
            for j in range(3):
                blk[10 + j] = (sum(_feld(d6[4 * j + i], 8) << (8 * i) for i in range(4)),
                               "Form %d: D6_%d..%d %s" % (f, 4 * j, 4 * j + 3, tuple(d6[4 * j:4 * j + 4])))
            blk[13] = ((t["a1"] << 16) | t["a0"], "Form %d: A1 %d, A0 %d" % (f, t["a1"], t["a0"]))
            blk[14] = ((t["k0"] << 24) | t["cn0"], "Form %d: K0 %d, CN0 %d" % (f, t["k0"], t["cn0"]))
            blk[15] = ((t["k1"] << 24) | t["cn1"], "Form %d: K1 %d, CN1 %d" % (f, t["k1"], t["cn1"]))
        w += blk
    for m in range(8):
        if m == 0:
            w += [(0, "maske 0: kein Auftrag")] + [(0, None)] * 7
            continue
        t = sf.f1_tafel(m)
        w.append(((t["pr2"] << 6) | (t["p1r"] << 5) | (t["p01"] << 4) | t["N"],
                  "maske %d: N %d, p01 %d, p1R %d, pR2 %d" % (m, t["N"], t["p01"], t["p1r"], t["pr2"])))
        w.append((sum(_feld(t["d6"][s], 8) << (8 * s) for s in range(3)), "maske %d: D6 %s" % (m, t["d6"])))
        for s in range(3):
            w.append((_feld(t["dq"][s], 18), "maske %d: DQ_%d %d" % (m, s, t["dq"][s])))
        w.append(((t["a1"] << 16) | t["a0"], "maske %d: A1 %d, A0 %d" % (m, t["a1"], t["a0"])))
        w.append(((t["k0"] << 24) | t["cn0"], "maske %d: K0 %d, CN0 %d" % (m, t["k0"], t["cn0"])))
        w.append(((t["k1"] << 24) | t["cn1"], "maske %d: K1 %d, CN1 %d" % (m, t["k1"], t["cn1"])))
    k = [("KC[2]", sf.KC[2]), ("KE[2]", sf.KE[2]), ("AQ[2]", sf.AQ[2]), ("W_NQ", sf.F1_W_NQ),
         ("TAU0*2^16", int(round(sf.F1_TAU0 * 65536))), ("TAU1*2^16", int(round(sf.F1_TAU1 * 65536))),
         ("Softbit-Versatz", 127), ("Softbit-Faktor", 17), ("Softbit-Schiebung", 2), ("Softbit-Obergrenze", 254),
         ("Ringlaenge", sw.RING), ("Viterbi-Schritte", sw.SCHRITTE), ("erster Ausgabeschritt", sw.T0),
         ("Zahl der Kandidaten", len(sw.KAND)),
         ("Kandidaten {n[1:0], s0[1:0]} je 4 bit", sum(((n << 2) | s0) << (4 * c) for c, (s0, n) in enumerate(sw.KAND))),
         ("frei", 0)]
    w += [(v, "%s = %d" % (n, v)) for n, v in k]
    assert len(w) == 144
    return w


def schreibe(ordner):
    os.makedirs(ordner, exist_ok=True)
    w = form_worte()
    with open(os.path.join(ordner, "schlitz_form.hex"), "w") as f:
        f.write("// schlitz_form.hex - erzeugt von ng/rtl/gen/steuer_rom.py aus ng/sim/schlitz_fest.py und steuer_fest.py;"
                " nicht von Hand aendern\n")
        f.write("// Formtafel 0x00-0x3F (darin Schaetzer Form 2 0x2A-0x2F, Form 3 0x3A-0x3F), Schaetzer Form 1 je maske"
                " 0x40-0x7F, Einzelkonstanten 0x80-0x8F (Format: Kopf von steuer_rom.py)\n")
        f.write("// WIDTH=32 DEPTH=%d\n" % len(w))
        for v, c in w:
            f.write(hexwort(v, 32) + (" // %s\n" % c if c else "\n"))
    with open(os.path.join(ordner, "sw_perm.hex"), "w") as f:
        f.write("// sw_perm.hex - erzeugt von ng/rtl/gen/steuer_rom.py aus ng/sim/steuer_fest.py; nicht von Hand aendern\n")
        f.write("// Kodebit c = 36*Strom + k -> Ringplatz (TS 36.212 5.1.4.2, Ring 72); = ng/fpga/c1_naht.md 7.2\n")
        f.write("// WIDTH=7 DEPTH=72\n")
        for v in sw.SW_PERM:
            f.write(hexwort(v, 7) + "\n")
    p3 = perm3_worte()
    with open(os.path.join(ordner, "sw_perm3.hex"), "w") as f:
        f.write("// sw_perm3.hex - erzeugt von ng/rtl/gen/steuer_rom.py aus ng/sim/steuer_fest.py (SW_PERM3 = tbv_fest.TBV_PERM);"
                " nicht von Hand aendern\n")
        f.write("// Kode T3: Adresse {Blockart[1:0], k[5:0]} -> Ringplatz des Kodebits k von Strom 0 (Strom i: + i*K);"
                " Blockart 0 K=36, 1 K=64, 2 K=34; = ng/fpga/c3_naht.md 10 Nr. 5\n")
        f.write("// WIDTH=8 DEPTH=256\n")
        for v in p3:
            f.write(hexwort(v, 8) + "\n")
    print("schlitz_form.hex %4d Worte x 32 bit" % len(w))
    print("sw_perm.hex      %4d Worte x  7 bit" % len(sw.SW_PERM))
    print("sw_perm3.hex     %4d Worte x  8 bit" % len(p3))


def perm3_worte():
    """→ 256 Worte von sw_perm3.hex: Adresse {Blockart[1:0], k[5:0]} → Ringplatz von Kodebit k des Stroms 0"""
    w = [0] * 256
    for b in range(3):
        for k, v in enumerate(sw.SW_PERM3[b]):
            w[(b << 6) | k] = int(v)
    return w


def lies(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def vz(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


def tafel_fb_aus_datei(fw, f):
    """Konstanten des Schätzers der Form f = 2, 3 allein aus den Worten von schlitz_form.hex"""
    b = 16 * f
    N = fw[b]
    d6 = tuple(vz((fw[b + 10 + n // 4] >> (8 * (n % 4))) & 0xFF, 8) for n in range(N))
    return dict(form=f, N=N, lage=tuple(vz(fw[b + 1 + n] & 0xFF, 8) for n in range(N)),
                zeile=tuple((fw[b + 1 + n] >> 8) & 0xF for n in range(N)), d6=d6, d2=tuple(v // 3 for v in d6),
                a0=fw[b + 13] & 0xFFFF, a1=fw[b + 13] >> 16, cn0=fw[b + 14] & 0x7FFFFF, k0=(fw[b + 14] >> 24) & 0x1F,
                cn1=fw[b + 15] & 0x7FFFFF, k1=(fw[b + 15] >> 24) & 0x1F)


def tafel_aus_datei(fw, m):
    """Form-1-Konstanten einer maske allein aus den Worten von schlitz_form.hex"""
    b = 0x40 + 8 * m
    t = dict(maske=m, N=fw[b] & 0xF, p01=(fw[b] >> 4) & 1, p1r=(fw[b] >> 5) & 1, pr2=(fw[b] >> 6) & 1,
             d6=tuple(vz((fw[b + 1] >> (8 * s)) & 0xFF, 8) for s in range(3)),
             dq=tuple(vz(fw[b + 2 + s] & 0x3FFFF, 18) for s in range(3)),
             a0=fw[b + 5] & 0xFFFF, a1=fw[b + 5] >> 16, cn0=fw[b + 6] & 0x7FFFFF, k0=(fw[b + 6] >> 24) & 0x1F,
             cn1=fw[b + 7] & 0x7FFFFF, k1=(fw[b + 7] >> 24) & 0x1F)
    return t


def pruefe(ordner=ROM):
    ok = True

    def melde(name, gut):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", name))

    pf, pp = os.path.join(ordner, "schlitz_form.hex"), os.path.join(ordner, "sw_perm.hex")
    p3 = os.path.join(ordner, "sw_perm3.hex")
    melde("schlitz_form.hex gleich dem Modell", os.path.exists(pf) and lies(pf) == [_feld(v, 32) for v, _ in form_worte()])
    melde("sw_perm.hex gleich dem Modell und der Naht", os.path.exists(pp) and lies(pp) == [int(v) for v in sw.SW_PERM]
          and lies(pp)[:36] == list(sw.NAHT_PERM0))
    if not ok:
        return False
    fw = lies(pf)
    perm = lies(pp)
    # Formtafel
    gut = True
    for f in range(4):
        lage, zeile = sf.FORMEN[f]
        gut &= fw[16 * f] == len(lage) and all(vz(fw[16 * f + 1 + n] & 0xFF, 8) == l and (fw[16 * f + 1 + n] >> 8) & 0xF == z
                                                 for n, (l, z) in enumerate(zip(lage, zeile)))
    melde("Formtafel: Zahl, Lage und Pilotzeile je Form", gut)
    # E1 Form 1 allein aus den Dateikonstanten nachgerechnet (zufällige Eingänge von ng_eq, alle Masken, beide Zweige)
    rng = np.random.default_rng(7)
    gut = True
    B = 300
    for m in range(1, 8):
        t = tafel_aus_datei(fw, m)
        t_m = sf.f1_tafel(m)
        gut &= all(t[k] == t_m[k] for k in t)
        Xr = rng.integers(-(1 << 22), 1 << 22, (B, 3, 64)) >> rng.integers(0, 12, (B, 1, 1))
        Xi = rng.integers(-(1 << 22), 1 << 22, (B, 3, 64)) >> rng.integers(0, 12, (B, 1, 1))
        e_se = rng.integers(0, 6, (B, 3))
        eref = rng.integers(0, 6, B)
        Hr = rng.integers(-(1 << 17), 1 << 17, (B, 44)) >> rng.integers(0, 8, (B, 1))
        Hi = rng.integers(-(1 << 17), 1 << 17, (B, 44)) >> rng.integers(0, 8, (B, 1))
        nh = sf.bl(np.bitwise_or.reduce(np.abs(Hr) | np.abs(Hi), axis=1))
        SZ = np.maximum(0, 2 * nh - sf.FEST.n_z)
        gs = sf.schieb(Hr * Hr + Hi * Hi, (SZ - sf.FEST.f_g)[:, None])
        nn = rng.integers(0, 1 << 38, B) >> rng.integers(0, 38, B)
        PH = rng.integers(0, 1 << 39, B) >> rng.integers(0, 20, B)
        vw = rng.integers(0, 2, B)
        a = sf.steuer_ab_d1(Xr, Xi, e_se, eref, Hr, Hi, gs, SZ, nn, PH, m, vw)
        b = sf.steuer_ab_d1(Xr, Xi, e_se, eref, Hr, Hi, gs, SZ, nn, PH, m, vw, tafel=dict(t_m, **t))
        gut &= all(np.array_equal(a[k], b[k]) for k in a)
    melde("F1–F3 aus den Konstanten von schlitz_form.hex = Modell (7 Masken × 300 zufällige Eingänge, beide Zweige)", gut)
    # Viterbi-Adressen aus sw_perm.hex
    adr = [perm[36 * (i & 1) + ((i >> 1) % 36)] for i in range(2 * sw.SCHRITTE)]
    melde("Softbit-Anforderung i → Ringplatz aus sw_perm.hex = steuer_fest.VIT_ADR (444 Adressen)", adr == list(sw.VIT_ADR))
    k = fw[0x80:0x90]
    melde("Einzelkonstanten (KC/KE/AQ Qm 2, Softbit 127/17/2/254, Ring 72, 222 Schritte, Ausgabe ab 90, Kandidaten)",
          k[0] == sf.KC[2] and k[1] == sf.KE[2] and k[2] == sf.AQ[2] and k[3] == sf.F1_W_NQ and k[6:10] == [127, 17, 2, 254]
          and k[10:14] == [72, 222, 90, 5])
    # ---------------------------------------------------------------- C3.3: Formen 2 und 3, sw_perm3
    melde("schlitz_form.hex hat 144 Worte (ng_eq.v/ng_rx_slot.v des Stands C2 lesen [0:143])", len(fw) == 144)
    gut = True
    for f in sf.FB_FORMEN:
        t = tafel_fb_aus_datei(fw, f)
        t_m = sf.fb_tafel(f)
        gut &= all(t[k_] == t_m[k_] for k_ in t) and all(v == 0 for v in fw[16 * f + 1 + t["N"]:16 * f + 10])
        gut &= all(d == 3 * (2 * n - (t["N"] - 1)) for n, d in enumerate(t["d6"]))
        N = t["N"]
        Xr = rng.integers(-(1 << 22), 1 << 22, (B, N, 64)) >> rng.integers(0, 12, (B, 1, 1))
        Xi = rng.integers(-(1 << 22), 1 << 22, (B, N, 64)) >> rng.integers(0, 12, (B, 1, 1))
        e_bl = rng.integers(0, 6, (B, N))
        eref = rng.integers(0, 6, B)
        Hr = rng.integers(-(1 << 17), 1 << 17, (B, 44)) >> rng.integers(0, 8, (B, 1))
        Hi = rng.integers(-(1 << 17), 1 << 17, (B, 44)) >> rng.integers(0, 8, (B, 1))
        nh = sf.bl(np.bitwise_or.reduce(np.abs(Hr) | np.abs(Hi), axis=1))
        SZ = np.maximum(0, 2 * nh - sf.FEST.n_z)
        gs = sf.schieb(Hr * Hr + Hi * Hi, (SZ - sf.FEST.f_g)[:, None])
        nn = rng.integers(0, 1 << 38, B) >> rng.integers(0, 38, B)
        PH = rng.integers(0, 1 << 39, B) >> rng.integers(0, 20, B)
        vw = rng.integers(0, 2, B)
        a = sf.block_ab_d1(Xr, Xi, e_bl, eref, Hr, Hi, gs, SZ, nn, PH, f, vw)
        b = sf.block_ab_d1(Xr, Xi, e_bl, eref, Hr, Hi, gs, SZ, nn, PH, f, vw, tafel=dict(t_m, **t))
        gut &= all(np.array_equal(a[k_], b[k_]) for k_ in a)
    melde("G1–G3 der Formen 2 und 3 aus den Konstanten von schlitz_form.hex (Worte 16f + 10 … 15) = Modell (2 × 300 "
          "zufällige Eingänge, beide Zweige); D6_n = 3·(2n − (N − 1))", gut)
    q3 = lies(p3) if os.path.exists(p3) else []
    gut = q3 == perm3_worte() and len(q3) == 256
    if gut:
        for b_, art in enumerate(sw.BLOCKART):
            K = sw.tv.ARTEN[art]
            gut &= q3[(b_ << 6):(b_ << 6) + K] == list(sw.NAHT_PERM3[b_]) and not any(q3[(b_ << 6) + K:(b_ + 1) << 6])
            gut &= [q3[(b_ << 6) | k_] + K * i for i in range(3) for k_ in range(K)] == [int(v) for v in sw.tv.TBV_PERM[art]]
        gut &= not any(q3[192:])
    melde("sw_perm3.hex gleich dem Modell und der Naht C3 §10 Nr. 5; Ringplatz von Strom i = Wort + i·K = tbv_fest.TBV_PERM "
          "(108 + 192 + 102 Adressen); übrige Worte 0", gut)
    print("PRUEFUNG %s" % ("BESTANDEN" if ok else "NICHT BESTANDEN"))
    return ok


if __name__ == "__main__":
    if "--pruefe" in sys.argv:
        rest = [a for a in sys.argv[1:] if a != "--pruefe"]
        sys.exit(0 if pruefe(rest[0] if rest else ROM) else 1)
    schreibe(sys.argv[1] if len(sys.argv) > 1 else ROM)
