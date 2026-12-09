#!/usr/bin/env python3
"""schlitz_rom.py – erzeugt die Tabellen (ROM-Inhalte) für Sender und Empfänger des HNAP-NG-Datenschlitzes aus den
Konstanten des Festkommamodells ng/sim/schlitz_fest.py (verbindliche Quelle; dort stehen auch die Rechenvorschriften).

Aufruf (aus beliebigem Verzeichnis):
  python3 ng/rtl/gen/schlitz_rom.py [ORDNER]   schreibt ORDNER/schlitz_*.hex (Vorgabe ORDNER = ng/rtl/rom); deterministisch
  python3 ng/rtl/gen/schlitz_rom.py --pruefe   liest die Dateien in ng/rtl/rom zurück und vergleicht sie mit dem Modell;
                                               rechnet außerdem Kanalfilter, Mapper und Softwert-Tafel allein aus den
                                               Dateien nach und vergleicht mit schlitz_fest (Exit 0 = bestanden)

==================================================================================================== Dateiformat
Alle Dateien: Kopf aus //-Kommentarzeilen, dann eine Hexzahl je Zeile (Großbuchstaben, feste Stellenzahl, Zeile n =
Adresse n, für $readmemh). Vorzeichenbehaftete Werte im Zweierkomplement der angegebenen Breite.

schlitz_ref.hex     22 Worte × 2 bit (1 Stelle): Referenzfolge je geradem Träger j = 0 … 21 (Träger −22, −20, …, −2,
                    +2, …, +22, aufsteigend). Bit 0 = 1: Realteil −1, sonst +1; Bit 1 = 1: Imaginärteil −1, sonst +1.
                    Sender: X = (±EINHEIT, ±EINHEIT). Empfänger R5: a = Realteil, b = Imaginärteil von REF_j.
schlitz_pilot.hex   13 Worte × 4 bit (1 Stelle): Pilotvorzeichen des Datensymbols m = 0 … 12 (Symbol m + 1 des
                    Schlitzes). Bit p = 1: Pilot p negativ; p = 0 … 3 = Träger −17, −6, +6, +17.
schlitz_map.hex     32 Worte × 20 bit (5 Stellen): Zellwert s20.8 (I16-Einheiten) je Achsenmuster. Adresse =
                    2^(Qm/2) − 2 + Muster (Qm 2: 0 … 1, Qm 4: 2 … 5, Qm 6: 6 … 13, Qm 8: 14 … 29); Muster = die Bits der
                    Achse, erstes Bit der Zelle = höchstwertiges (I-Achse: Bits 0, 2, 4, 6 der Zelle; Q-Achse: 1, 3, 5, 7).
                    Adresse 30 = EINHEIT (Betrag je Achse des Referenzsymbols und der Piloten), Adresse 31 = 0.
schlitz_g33.hex     17 Worte × 18 bit (5 Stellen): Koeffizienten G33[k], k = 0 … 16, s18 mit 17 Bruchbits;
                    G33[k] = G33[32 − k] für k = 17 … 32. y[n] = sat16(rshr(Σ_k G33[k]·v[n − k], 17)).
schlitz_v.hex       1936 Worte × 12 bit (3 Stellen): Matrix V des Kanalfilters, s12 mit 11 Bruchbits (schlitz_fest.FEST).
                    Adresse = 484·w + 22·i + j: Matrix w = 0 … 3 (Auslegung 0, 8, 16, 24 dB), Zeile i = 0 … 21 (Träger
                    −22 … −1), Spalte j = 0 … 21 (gerade Träger aufsteigend). Zeilen i = 22 … 43 (Träger +1 … +22) aus der
                    Punktsymmetrie: V[w][i][j] = V[w][43 − i][21 − j], also Adresse 484·w + 483 − (22·(i − 22) + j):
                    die Adresse läuft für i = 0 … 21 vorwärts 0 … 483 und für i = 22 … 43 rückwärts 483 … 0.
schlitz_w64.hex     64 Worte × 36 bit (9 Stellen): 64. Einheitswurzeln, Wort = {cos, sin}(2πn/64) je s18 mit 16
                    Bruchbits (1,0 = 65536); die Worte 0 … 31 sind gleich fpga/rtl/rom/twiddle64.hex, 32 … 63 deren
                    Negative. Rampe je Träger k: n = (3·k) mod 64; R8: Hg' = hg·w[n], H = H'·conj(w[n]).
schlitz_ab2.hex, schlitz_ab4.hex, schlitz_ab6.hex, schlitz_ab8.hex
                    Softwert-Tafeln je Modulation (Qm = 2, 4, 6, 8), 2 / 8 / 32 / 64 Worte × 11 bit (3 Stellen):
                    Wort = {TA[4:0], TB[5:0]}, TA s5 (−8 … +8), TB s6 (−28 … +28). Adresse = {h, κ}: harter Index h der
                    Achse (Qm 2: 1 bit, Qm 4: 2 bit, Qm 6: 3 bit, Qm 8: 4 bit), Bit κ der Achse (Qm 2: keins, Qm 4:
                    1 bit, Qm 6 und 8: 2 bit; bei Qm 6 ist κ = 3 unbenutzt und 0).  T = TA·(x << 2) + 2·TB·G.
schlitz_vt.hex      64 Worte × 9 bit (3 Stellen): VT = round(256·v), Adresse = {sh_max[1:0], n[3:0]} (n = Schlitzzähler
                    des Kontexts am Schlitzanfang); ohne Mittelung (Schalter mitteln = 0) gilt die Zeile sh_max = 0 (256).
schlitz_konst.hex   Einzelkonstanten als 32-bit-Worte (8 Stellen), je Zeile mit Namen im Kommentar – zum Abgleich der
                    localparam im RTL: KC, KE, AQ je Qm; CW; GROB_SCHWELLE; KF68; C13; C182; N13; N182; EINHEIT;
                    SHTAB (16 × 2 bit, n = 0 in den Bits 1:0); SH_Y; N_Z; F_G; CAP; AUSSTEUERUNG; W_V; F_V.
"""
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HIER, "..", "..", "sim")))
import numpy as np                     # noqa: E402

import schlitz_fest as sf              # noqa: E402

ROM = os.path.normpath(os.path.join(HIER, "..", "rom"))
QMS = (2, 4, 6, 8)


def hexwort(v, bits):
    return "%0*X" % ((bits + 3) // 4, int(v) & ((1 << bits) - 1))


def inhalte():
    """→ dict Dateiname → (Breite in bit, Liste der Worte (ganze Zahlen, mit Vorzeichen), Kopfzeilen)"""
    t = sf.tabellen()
    P = sf.FEST
    d = {}
    d["schlitz_ref.hex"] = (2, [(1 if a < 0 else 0) | ((1 if b < 0 else 0) << 1) for a, b in zip(t["ref_a"], t["ref_b"])],
                            ["Referenzfolge: 22 gerade Traeger aufsteigend; Bit 0 = Realteil negativ, Bit 1 = Imaginaerteil negativ"])
    d["schlitz_pilot.hex"] = (4, [sum((1 if t["pil"][m][p] < 0 else 0) << p for p in range(4)) for m in range(13)],
                              ["Pilotvorzeichen je Datensymbol m = 0..12; Bit p = 1: Pilot p (Traeger -17, -6, +6, +17) negativ"])
    mp = []
    for qm in QMS:
        mp += [int(v) for v in t["map"][qm]]
    assert len(mp) == 30
    d["schlitz_map.hex"] = (sf.W_ZELLE, mp + [int(t["einheit"]), 0],
                            ["Mapper: Zellwert s20.8 je Achsenmuster, Adresse 2^(Qm/2) - 2 + Muster; 30 = EINHEIT, 31 = 0",
                             "Aussteuerung %d (Effektivwert in I16-Einheiten)" % sf.AUSSTEUERUNG])
    d["schlitz_g33.hex"] = (sf.W_G33, [int(v) for v in t["g33"][:17]],
                            ["Sendetiefpass G33: Koeffizienten k = 0..16, s18 mit 17 Bruchbits; G33[k] = G33[32-k]"])
    d["schlitz_v.hex"] = (P.w_v, [int(v) for v in t["v"][:, :22, :].reshape(-1)],
                          ["Kanalfilter-Matrix V, s%d mit %d Bruchbits; Adresse 484*w + 22*i + j, i = 0..21, j = 0..21;" % (P.w_v, P.f_v),
                           "Zeilen 22..43 aus der Punktsymmetrie V[w][i][j] = V[w][43-i][21-j]"])
    d["schlitz_w64.hex"] = (36, [((int(c) & 0x3FFFF) << 18) | (int(s) & 0x3FFFF) for c, s in zip(t["w64_r"], t["w64_i"])],
                            ["64. Einheitswurzeln: Wort = {cos, sin}(2 pi n/64) je s18 mit 16 Bruchbits"])
    for qm in QMS:
        m, L = qm // 2, 1 << (qm // 2)
        kb = {2: 0, 4: 1, 6: 2, 8: 2}[qm]
        w = [0] * (L << kb)
        for h in range(L):
            for k in range(m):
                w[(h << kb) | k] = ((int(t["ta"][qm][h, k]) & 0x1F) << 6) | (int(t["tb"][qm][h, k]) & 0x3F)
        d["schlitz_ab%d.hex" % qm] = (11, w, ["Softwert-Tafel Qm %d: Wort = {TA s5, TB s6}, Adresse = {harter Index h, Bit kappa (%d bit)}" % (qm, kb)])
    d["schlitz_vt.hex"] = (9, [int(t["vt"][s][n]) for s in range(4) for n in range(16)],
                           ["VT = round(256 v): Adresse {sh_max[1:0], n[3:0]}"])
    return d


def konstanten():
    """→ Liste (Name, Wert) für schlitz_konst.hex"""
    P = sf.FEST
    k = []
    for qm in QMS:
        k.append(("KC Qm %d" % qm, sf.KC[qm]))
    for qm in QMS:
        k.append(("KE Qm %d" % qm, sf.KE[qm]))
    for qm in QMS:
        k.append(("AQ Qm %d" % qm, sf.AQ[qm]))
    for i, c in enumerate(sf.CW):
        k.append(("CW %d" % i, c))
    k += [("GROB_SCHWELLE", sf.GROB_SCHWELLE), ("KF68", sf.KF68), ("C13", sf.C13), ("C182", sf.C182), ("N13", sf.N13),
          ("N182", sf.N182), ("EINHEIT", sf.einheit()), ("SHTAB (16 x 2 bit, n = 0 in den Bits 1:0)", sum(s << (2 * n) for n, s in enumerate(sf.SHTAB))),
          ("SH_Y", P.sh_y), ("N_Z", P.n_z), ("F_G", P.f_g), ("CAP", P.cap), ("AUSSTEUERUNG", sf.AUSSTEUERUNG),
          ("W_V", P.w_v), ("F_V", P.f_v)]
    return k


def schreibe(ordner):
    os.makedirs(ordner, exist_ok=True)
    for name, (bits, worte, kopf) in inhalte().items():
        with open(os.path.join(ordner, name), "w") as f:
            f.write("// %s - erzeugt von ng/rtl/gen/schlitz_rom.py aus ng/sim/schlitz_fest.py; nicht von Hand aendern\n" % name)
            for z in kopf:
                f.write("// %s\n" % z)
            f.write("// WIDTH=%d DEPTH=%d\n" % (bits, len(worte)))
            for w in worte:
                f.write(hexwort(w, bits) + "\n")
        print("%-20s %5d Worte x %2d bit" % (name, len(worte), bits))
    with open(os.path.join(ordner, "schlitz_konst.hex"), "w") as f:
        f.write("// schlitz_konst.hex - erzeugt von ng/rtl/gen/schlitz_rom.py aus ng/sim/schlitz_fest.py; nicht von Hand aendern\n")
        f.write("// Einzelkonstanten (32 bit) zum Abgleich der localparam im RTL\n")
        k = konstanten()
        f.write("// WIDTH=32 DEPTH=%d\n" % len(k))
        for name, wert in k:
            f.write("%s // %s = %d\n" % (hexwort(wert, 32), name, wert))
    print("%-20s %5d Worte x 32 bit" % ("schlitz_konst.hex", len(konstanten())))


def lies(pfad, bits):
    """Hexdatei → Liste ganzer Zahlen ohne Vorzeichen"""
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def vz(v, bits):
    return v - (1 << bits) if v >> (bits - 1) else v


def pruefe(ordner=ROM):
    ok = True

    def melde(name, gut):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", name))

    for name, (bits, worte, _) in inhalte().items():
        pfad = os.path.join(ordner, name)
        melde("%s gleich dem Modell" % name, os.path.exists(pfad) and lies(pfad, bits) == [w & ((1 << bits) - 1) for w in worte])
    pfad = os.path.join(ordner, "schlitz_konst.hex")
    melde("schlitz_konst.hex gleich dem Modell", os.path.exists(pfad) and lies(pfad, 32) == [v for _, v in konstanten()])
    if not ok:
        return False
    # Nachrechnung allein aus den Dateien
    rng = np.random.default_rng(1)
    P = sf.FEST
    v = [vz(x, P.w_v) for x in lies(os.path.join(ordner, "schlitz_v.hex"), P.w_v)]
    w64 = lies(os.path.join(ordner, "schlitz_w64.hex"), 36)
    wr = np.array([vz(x >> 18, 18) for x in w64], dtype=np.int64)
    wi = np.array([vz(x & 0x3FFFF, 18) for x in w64], dtype=np.int64)
    gut = True
    for w in range(4):
        hg = rng.integers(-(1 << 16), 1 << 16, (22, 2))
        # R8 wörtlich mit den Adressen des Dateiformats
        hp = []
        for j in range(22):
            n = (3 * sf.TRAEGER[sf.GERADE_I[j]]) % 64
            hp.append((sf.rshr(int(hg[j, 0]) * int(wr[n]) - int(hg[j, 1]) * int(wi[n]), 16),
                       sf.rshr(int(hg[j, 0]) * int(wi[n]) + int(hg[j, 1]) * int(wr[n]), 16)))
        H = []
        for i in range(44):
            ar = ai = 0
            for j in range(22):
                adr = 484 * w + 22 * i + j if i < 22 else 484 * w + 483 - (22 * (i - 22) + j)
                ar += v[adr] * hp[j][0]
                ai += v[adr] * hp[j][1]
            pr, pi = sf.rshr(ar, P.f_v), sf.rshr(ai, P.f_v)
            n = (3 * sf.TRAEGER[i]) % 64
            H.append((sf.rshr(pr * int(wr[n]) + pi * int(wi[n]), 16), sf.rshr(pi * int(wr[n]) - pr * int(wi[n]), 16)))
        # Modell: dieselbe Rechnung über die Tabellen von schlitz_fest
        hr, hi = hg[None, :, 0].astype(np.int64), hg[None, :, 1].astype(np.int64)
        a, b = sf.cmul(hr, hi, sf.W64_R[sf.RAMPE_G], sf.W64_I[sf.RAMPE_G])
        a, b = sf.rshr(a, 16), sf.rshr(b, 16)
        V = sf.v_tabelle(P.f_v, P.w_v)[w]
        pr, pi = sf.rshr((V[None] * a[:, None, :]).sum(2), P.f_v), sf.rshr((V[None] * b[:, None, :]).sum(2), P.f_v)
        mr, mi = sf.cmulk(pr, pi, sf.W64_R[sf.RAMPE_T], sf.W64_I[sf.RAMPE_T])
        mr, mi = sf.rshr(mr, 16), sf.rshr(mi, 16)
        gut &= [int(x) for x in mr[0]] == [h[0] for h in H] and [int(x) for x in mi[0]] == [h[1] for h in H]
    melde("Kanalfilter aus schlitz_v.hex und schlitz_w64.hex (Spiegeladresse, Rampen) gegen schlitz_fest", gut)
    mp = [vz(x, 20) for x in lies(os.path.join(ordner, "schlitz_map.hex"), 20)]
    snd = sf.Sender()
    gut = mp[30] == snd.einheit and mp[31] == 0
    for qm in QMS:
        bits = rng.integers(0, 2, (2, sf.ZELLEN * qm), dtype=np.uint8)
        zi, zq = snd.zellen(qm, bits)
        m = qm // 2
        for j in range(sf.ZELLEN):
            b = bits[0, j * qm:(j + 1) * qm]
            pi_ = sum(int(b[2 * k]) << (m - 1 - k) for k in range(m))
            pq_ = sum(int(b[2 * k + 1]) << (m - 1 - k) for k in range(m))
            gut &= mp[(1 << m) - 2 + pi_] == int(zi[0, j]) and mp[(1 << m) - 2 + pq_] == int(zq[0, j])
    melde("Mapper aus schlitz_map.hex gegen schlitz_fest.Sender.zellen", gut)
    gut = True
    for qm in QMS:
        tab = lies(os.path.join(ordner, "schlitz_ab%d.hex" % qm), 11)
        m, L = qm // 2, 1 << (qm // 2)
        kb = {2: 0, 4: 1, 6: 2, 8: 2}[qm]
        for h in range(L):
            for k in range(m):
                x = tab[(h << kb) | k]
                gut &= vz(x >> 6, 5) == int(sf.TA[qm][h, k]) and vz(x & 0x3F, 6) == int(sf.TB[qm][h, k])
    melde("Softwert-Tafeln aus schlitz_ab*.hex gegen schlitz_fest.TA/TB", gut)
    g = [vz(x, 18) for x in lies(os.path.join(ordner, "schlitz_g33.hex"), 18)]
    voll = g + g[:16][::-1]
    melde("G33 aus schlitz_g33.hex (gespiegelt) gegen schlitz_fest.g33; Summe %d (2^17 = 131072)" % sum(voll), voll == [int(x) for x in sf.g33()])
    tw = os.path.normpath(os.path.join(HIER, "..", "..", "..", "fpga", "rtl", "rom", "twiddle64.hex"))
    if os.path.exists(tw):
        melde("schlitz_w64.hex Worte 0..31 gleich fpga/rtl/rom/twiddle64.hex", lies(tw, 36) == w64[:32])
    print("PRUEFUNG %s" % ("BESTANDEN" if ok else "NICHT BESTANDEN"))
    return ok


if __name__ == "__main__":
    if "--pruefe" in sys.argv:
        sys.exit(0 if pruefe() else 1)
    schreibe(sys.argv[1] if len(sys.argv) > 1 else ROM)
