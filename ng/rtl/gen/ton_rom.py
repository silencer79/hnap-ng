#!/usr/bin/env python3
"""ton_rom.py – erzeugt die Tafel der Tonsymbole T1/T2 von HNAP-NG (Stufe C, Meilenstein C2) aus dem Festkommamodell
ng/sim/ton_fest.py (Kopf „Tafeln“: TON_TRAEGER/TRAEGER_TON, BIN, TON_AMP); das Modell ist die verbindliche Quelle, dort
stehen die Rechenvorschriften. Format und Inhalt legt ng/fpga/c2_naht.md §2.1 fest (F); neben schlitz_rom.py und
steuer_rom.py, die unverändert bleiben (Arbeitspaket C2.5, einbau_plan_c.md §5.2).

Aufruf (aus beliebigem Verzeichnis, unter 1 s):
  python3 ng/rtl/gen/ton_rom.py [ORDNER]            schreibt ORDNER/schlitz_ton.hex (Tontafel 3, Stand C2) und
                                                    ORDNER/schlitz_ton4.hex (Tontafel 4, C3.25) (Vorgabe ORDNER =
                                                    ng/rtl/rom); deterministisch
  python3 ng/rtl/gen/ton_rom.py --pruefe [ORDNER]   liest ORDNER/schlitz_ton.hex zurück, vergleicht mit dem Modell und
                                                    mit den Zahlen der Naht (§2.1 Tabelle, §2.4 Amplituden, §11 Nr. 4 bis
                                                    6) und rechnet die Leseregeln der beiden Leser allein aus der Datei
                                                    nach; danach dasselbe für schlitz_ton4.hex gegen Tafel 4 des Modells
                                                    (Exit 0 = beide bestanden)

C3.25 (nach der Luftprobe 3): schlitz_ton4.hex hat dasselbe Format und dieselben Amplituden; nur die Tonnummer je
FFT-Platz ist die der Tafel 4 (ton_fest.py Kopf „Tafel 4“: TON_K4). Welche Datei ng_ofdm_tx und ng_ton_det lesen,
bestimmt ihr Parameter TON_FILE (Vorgabe schlitz_ton.hex; Tafel 4 setzt der Zusammenbau der Stufe 2). Die Ausgabe für
Tafel 3 ist Byte für Byte die des Stands C2.

==================================================================================================== Dateiformat
Wie steuer_rom.py: Kopf aus //-Kommentarzeilen, dann eine Hexzahl je Zeile (Großbuchstaben, 6 Stellen, Zeile n =
Adresse n, für $readmemh).

schlitz_ton.hex  80 Worte × 24 bit:
  0 … 63    je FFT-Platz b: [7] Träger gültig (b = k mod 64 eines der 44 Nutzträger k = −22 … −1, +1 … +22), [5:0] Ton t
            auf diesem Träger: Träger-Index i (k aufsteigend, i = 0 … 43; b = i + 42 für i < 22, b = i − 21 sonst),
            t = TRAEGER_TON[i] = (17·i) mod 44, umgekehrt i = TON_TRAEGER[t] = (13·t) mod 44. Bit [6] und [23:8] = 0.
            Plätze 0 (Gleichanteil) und 23 … 41 (Rand): Wort 0.
  64 … 72   TON_AMP[n], n = 0 … 8: Komponente (I = Q, 45°) jedes gesetzten Tons am IFFT-Eingang, wenn das Symbol n Töne
            trägt; s22 mit 8 Bruchbits, positiv (< 2^21); n = 0: 0. TON_AMP[n] = round(316 312·√(22/n)).
  73 … 79   0 (frei)

Leseregeln (so rechnet --pruefe sie aus der Datei nach):
  ng_ofdm_tx (c2_naht.md §3.3, ton_fest S-T1/S-T2): n = popcount(job_ton) + job_sr; n = 0 oder n > 8 oder job_send = 0
            → Nullsymbol. Sonst je Platz b mit w = Wort b: gesetzt ⇔ w[7] ∧ ((w[5:0] < 8 ∧ job_ton[w[5:0]]) ∨ (job_sr ∧
            w[5:0] = job_srton)) → X[b] = (A, A) mit A = Wort 64 + n, sonst 0.
  ng_ton_det (ton_fest E-T10): Platz b mit w[7] = 1 trägt Ton t = w[5:0]; Maskenbit t (Bit t mod 8 von Byte t div 8) und
            Pegelbyte 6 + t gehören zu diesem Platz.
ENTSCHEIDUNG: Die Tafeldatei bleibt reines ASCII (Kommentare ohne Umlaute) wie alle Dateien in ng/rtl/rom.
"""
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HIER, "..", "..", "sim")))
import numpy as np                     # noqa: E402

import ton_fest as tf                  # noqa: E402

ROM = os.path.normpath(os.path.join(HIER, "..", "rom"))
NAME = "schlitz_ton.hex"
NAME4 = "schlitz_ton4.hex"             # Tontafel 4 (C3.25)
TIEFE, BREITE = 80, 24
ADR_AMP = 64
N_AMP = 9                              # TON_AMP[0 … 8]

# Zahlen der Naht (c2_naht.md §2.1 Tabelle: Ton t -> Träger k -> FFT-Platz b; §2.4 A_n) – Gegenprobe, nicht Quelle
NAHT_TON_K_B = {0: (-22, 42), 1: (-9, 55), 2: (5, 5), 3: (18, 18), 4: (-14, 50), 5: (-1, 63), 6: (13, 13), 7: (-19, 45),
                8: (-6, 58), 9: (8, 8), 10: (21, 21), 11: (-11, 53), 12: (3, 3), 13: (16, 16), 14: (-16, 48),
                15: (-3, 61), 16: (11, 11), 22: (1, 1), 25: (-5, 59), 26: (9, 9), 27: (22, 22), 35: (-7, 57),
                36: (7, 7), 37: (20, 20), 38: (-12, 52), 39: (2, 2), 40: (15, 15), 41: (-17, 47), 42: (-4, 60),
                43: (10, 10)}
NAHT_AMP = {1: 1483635, 2: 1049088, 3: 856577, 4: 741817, 5: 663502, 6: 605691, 7: 560761, 8: 524544}
NAHT_SR_FREI = (8, 9, 10, 11, 12, 13, 14, 15, 16, 22, 25, 26, 27, 35, 36, 37, 38, 39, 40, 41, 42, 43)


def hexwort(v, bits):
    return "%0*X" % ((bits + 3) // 4, int(v) & ((1 << bits) - 1))


def ton_worte(tafel=3):
    """→ Liste (Wert, Kommentar oder None) für schlitz_ton.hex (tafel = 3) bzw. schlitz_ton4.hex (4), allein aus
    ton_fest"""
    tt = tf.tontafel(tafel)
    w = [(0, None)] * TIEFE
    for i in range(tf.NT):
        b = int(tf.BIN[i])
        t = int(tt.traeger_ton[i])
        assert 0 <= b < tf.NFFT and 0 <= t < tf.NT and int(tt.ton_traeger[t]) == i
        w[b] = ((1 << 7) | t, "Platz %d: k %+d, Ton %d" % (b, int(tf.TRAEGER[i]), t))
    assert len(tf.TON_AMP) == N_AMP
    for n in range(N_AMP):
        a = int(tf.TON_AMP[n])
        assert 0 <= a < (1 << (tf.W_TZELLE - 1))
        w[ADR_AMP + n] = (a, "TON_AMP[%d] = %d" % (n, a))
    for adr in range(ADR_AMP + N_AMP, TIEFE):
        w[adr] = (0, "frei")
    return w


def schreibe(ordner):
    os.makedirs(ordner, exist_ok=True)
    w = ton_worte()
    pfad = os.path.join(ordner, NAME)
    with open(pfad, "w", newline="\n") as f:
        f.write("// %s - erzeugt von ng/rtl/gen/ton_rom.py aus ng/sim/ton_fest.py; nicht von Hand aendern\n" % NAME)
        f.write("// Worte 0-63 je FFT-Platz b: [7] Traeger gueltig, [5:0] Ton t; Worte 64-72 TON_AMP[0..8] (s22.8, I = Q);"
                " 73-79 frei (Format: Kopf von ton_rom.py, c2_naht.md 2.1)\n")
        f.write("// WIDTH=%d DEPTH=%d\n" % (BREITE, TIEFE))
        for v, c in w:
            f.write(hexwort(v, BREITE) + (" // %s\n" % c if c else "\n"))
    print("%s %4d Worte x %d bit" % (NAME, TIEFE, BREITE))
    w4 = ton_worte(4)
    pfad4 = os.path.join(ordner, NAME4)
    with open(pfad4, "w", newline="\n") as f:
        f.write("// %s - erzeugt von ng/rtl/gen/ton_rom.py aus ng/sim/ton_fest.py (Tontafel 4, C3.25); nicht von Hand "
                "aendern\n" % NAME4)
        f.write("// Worte 0-63 je FFT-Platz b: [7] Traeger gueltig, [5:0] Ton t der Tafel 4; Worte 64-72 TON_AMP[0..8] "
                "(s22.8, I = Q); 73-79 frei (Format wie schlitz_ton.hex: Kopf von ton_rom.py, c2_naht.md 2.1)\n")
        f.write("// WIDTH=%d DEPTH=%d\n" % (BREITE, TIEFE))
        for v, c in w4:
            f.write(hexwort(v, BREITE) + (" // %s\n" % c if c else "\n"))
    print("%s %4d Worte x %d bit" % (NAME4, TIEFE, BREITE))
    return pfad


def lies(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def sender_aus_datei(fw, job_ton, job_sr, job_srton, job_send=1):
    """Leseregel ng_ofdm_tx (c2_naht.md §3.3) allein aus den Worten der Datei → (Xr, Xi) je Platz b"""
    n = bin(job_ton & 0xFF).count("1") + (1 if job_sr else 0)
    x = [0] * 64
    if job_send and 0 < n <= 8:
        a = fw[ADR_AMP + n]
        for b in range(64):
            w = fw[b]
            t = w & 0x3F
            if (w >> 7) & 1 and ((t < 8 and (job_ton >> t) & 1) or (job_sr and t == job_srton)):
                x[b] = a
    return x, list(x)


def pruefe(ordner=ROM):
    ok = True

    def melde(name, gut):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", name))

    pfad = os.path.join(ordner, NAME)
    melde("%s gleich dem Modell ton_fest.py" % NAME, os.path.exists(pfad) and lies(pfad) == [v for v, _ in ton_worte()])
    if not ok:
        print("PRUEFUNG NICHT BESTANDEN")
        return False
    fw = lies(pfad)
    melde("80 Worte, alle < 2^24; Bit 6 und [23:8] der Plätze 0 … 63 frei",
          len(fw) == TIEFE and max(fw) < (1 << BREITE) and all(w & ~0xBF == 0 for w in fw[:64]))
    gueltig = [b for b in range(64) if (fw[b] >> 7) & 1]
    melde("44 gültige Plätze 1 … 22 und 42 … 63; Platz 0 und 23 … 41 Wort 0",
          gueltig == list(range(1, 23)) + list(range(42, 64)) and all(fw[b] == 0 for b in [0] + list(range(23, 42))))
    melde("Tonnummern der gültigen Plätze = 0 … 43, jede genau einmal",
          sorted(fw[b] & 0x3F for b in gueltig) == list(range(44)))
    # Zuordnung allein aus der Datei: Platz b → Träger k (b < 32: k = b, sonst k = b − 64) → Index i → Ton t
    t_von_b = {b: fw[b] & 0x3F for b in gueltig}
    k_von_b = {b: (b if b < 32 else b - 64) for b in gueltig}
    i_von_k = {k: (k + 22 if k < 0 else k + 21) for k in k_von_b.values()}
    melde("Ton t = 17·i mod 44 und Träger i = 13·t mod 44 aus der Datei (Plan §1.1)",
          all(t_von_b[b] == (17 * i_von_k[k_von_b[b]]) % 44 and (13 * t_von_b[b]) % 44 == i_von_k[k_von_b[b]]
              for b in gueltig))
    b_von_t = {t: b for b, t in t_von_b.items()}
    melde("Tabelle der Naht §2.1 (Quittungstöne 0 … 7 und 22 SR-Töne: Träger k und FFT-Platz b)",
          all(k_von_b[b_von_t[t]] == k and b_von_t[t] == b for t, (k, b) in NAHT_TON_K_B.items()))
    melde("SR-Töne der Naht §2.1 = ton_fest.SR_FREI (22 Töne)", tuple(tf.SR_FREI) == NAHT_SR_FREI)
    melde("Amplituden der Naht §2.4: A_1 … A_8 = 1 483 635 … 524 544, A_0 = 0, Worte 73 … 79 = 0",
          fw[ADR_AMP] == 0 and all(fw[ADR_AMP + n] == a for n, a in NAHT_AMP.items())
          and all(v == 0 for v in fw[ADR_AMP + N_AMP:]))
    # Leseregel ng_ofdm_tx gegen ton_fest.ton_zellen (S-T2): alle Masken aus 0 … 4 Quittungstönen mit und ohne SR-Ton,
    # dazu zufällige Masken bis n = 8 und die Grenzfälle n = 0, n > 8, job_send = 0
    rng = np.random.default_rng(13)
    gut = True
    faelle = 0
    for job_ton in range(256):
        for job_sr, srton in [(0, 0)] + [(1, int(s)) for s in (8, 22, 43, int(rng.choice(tf.SR_FREI)))]:
            n = bin(job_ton).count("1") + job_sr
            xr, xi = sender_aus_datei(fw, job_ton, job_sr, srton)
            if n > 8:
                gut &= not any(xr)
                continue
            maske = np.zeros(tf.NT, dtype=bool)
            for t in range(8):
                maske[t] = bool((job_ton >> t) & 1)
            if job_sr:
                maske[srton] = True
            mr, mi = tf.ton_zellen(maske[None, :])
            gut &= list(mr[0]) == xr and list(mi[0]) == xi
            faelle += 1
    gut &= not any(sender_aus_datei(fw, 0x0F, 1, 22, job_send=0)[0])
    gut &= not any(sender_aus_datei(fw, 0xFF, 1, 22)[0])                       # n = 9 > 8: Nullsymbol
    melde("Leseregel ng_ofdm_tx (§3.3) aus der Datei = ton_fest.ton_zellen bitgleich (%d Masken; n = 0, n > 8, "
          "job_send = 0 → Nullsymbol)" % faelle, gut)
    # Rechenbeispiele der Naht §11
    x4, _ = sender_aus_datei(fw, 0x51, 1, 22)                                 # Nr. 4: Töne 0, 4, 6, 22
    melde("Naht §11 Nr. 4: job_ton 0x51, SR-Ton 22 → n = 4, A_4 = 741 817 auf den Plätzen 1, 13, 42, 50",
          [b for b in range(64) if x4[b]] == [1, 13, 42, 50] and set(v for v in x4 if v) == {741817})
    x5, _ = sender_aus_datei(fw, 0x02, 0, 0)                                  # Nr. 5: Ton 1
    x6, _ = sender_aus_datei(fw, 0x04, 0, 0)                                  # Nr. 6: Ton 2
    melde("Naht §11 Nr. 5/6: Ton 1 → Platz 55, Ton 2 → Platz 5, je A_1 = 1 483 635",
          [b for b in range(64) if x5[b]] == [55] and x5[55] == 1483635 and [b for b in range(64) if x6[b]] == [5])
    # Leseregel ng_ton_det (E-T10): Maskenbyte aus erkannten Trägern über die Datei = Modell (TON_TRAEGER)
    gut = True
    for _ in range(200):
        erk = rng.random(tf.NT) < 0.3                                         # erkannt je Träger i
        bytes_datei = [0] * 6
        for b in gueltig:
            k = k_von_b[b]
            if erk[i_von_k[k]]:
                t = t_von_b[b]
                bytes_datei[t >> 3] |= 1 << (t & 7)
        m = erk[tf.TON_TRAEGER]
        bytes_modell = [sum(int(m[8 * j + q]) << q for q in range(8) if 8 * j + q < tf.NT) for j in range(6)]
        gut &= bytes_datei == bytes_modell
    melde("Leseregel ng_ton_det (E-T10) aus der Datei: Maskenbytes = Modell (200 Zufallsfälle)", gut)
    ok4 = pruefe4(ordner, fw)
    ok &= ok4
    print("PRUEFUNG %s" % ("BESTANDEN" if ok else "NICHT BESTANDEN"))
    return ok


def pruefe4(ordner, fw3):
    """schlitz_ton4.hex gegen Tafel 4 des Modells (ton_fest.py Kopf „Tafel 4“); fw3 = Worte von schlitz_ton.hex"""
    ok = True

    def melde(name, gut):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", name))

    T4 = tf.TAFEL4
    pfad = os.path.join(ordner, NAME4)
    melde("%s gleich dem Modell ton_fest.py (Tafel 4)" % NAME4,
          os.path.exists(pfad) and lies(pfad) == [v for v, _ in ton_worte(4)])
    if not ok:
        return False
    fw = lies(pfad)
    gueltig = [b for b in range(64) if (fw[b] >> 7) & 1]
    melde("Tafel 4: 80 Worte; 44 gültige Plätze 1 … 22 und 42 … 63 wie Tafel 3; Tonnummern 0 … 43 je einmal; Amplituden "
          "und freie Worte gleich schlitz_ton.hex",
          len(fw) == TIEFE and all(w & ~0xBF == 0 for w in fw[:64]) and gueltig == list(range(1, 23)) + list(range(42, 64))
          and all(fw[b] == 0 for b in [0] + list(range(23, 42))) and sorted(fw[b] & 0x3F for b in gueltig) == list(range(44))
          and fw[ADR_AMP:] == fw3[ADR_AMP:])
    k_von_t = {fw[b] & 0x3F: (b if b < 32 else b - 64) for b in gueltig}       # allein aus der Datei
    melde("Tafel 4: Ton → Träger k aus der Datei = TON_K4; Quittungstöne 0 … 7 auf k = −15, −16, +8, +7, −8, −7, +15, +16",
          [k_von_t[t] for t in range(44)] == list(tf.TON_K4)
          and [k_von_t[t] for t in range(8)] == [-15, -16, 8, 7, -8, -7, 15, 16])
    qk = [k_von_t[t] for t in range(8)]
    nachbar = sorted(t for t in range(8, 44) if any(abs(k_von_t[t] - k) == 1 for k in qk))
    mitte = sorted(t for t in range(8, 44) if abs(k_von_t[t]) <= 3)
    frei = [t for t in range(8, 44) if t not in nachbar and t not in mitte]
    melde("Tafel 4 aus der Datei: kein Quittungston und kein freier SR-Ton auf k = ±1 … ±3; gesperrt Nachbarn %s und "
          "Mitte %s; frei %d Töne = ton_fest.SR_FREI4" % (nachbar, mitte, len(frei)),
          all(abs(k) > 3 for k in qk) and nachbar == list(range(30, 38)) and mitte == list(range(38, 44))
          and frei == list(tf.SR_FREI4) and len(frei) >= 20 and tuple(nachbar + mitte) == tuple(tf.SR_GESPERRT4))
    rng = np.random.default_rng(14)
    gut = True
    faelle = 0
    for job_ton in range(256):
        for job_sr, srton in [(0, 0)] + [(1, int(s)) for s in (8, 22, 29, int(rng.choice(tf.SR_FREI4)))]:
            n = bin(job_ton).count("1") + job_sr
            xr, xi = sender_aus_datei(fw, job_ton, job_sr, srton)
            if n > 8:
                gut &= not any(xr)
                continue
            maske = np.zeros(tf.NT, dtype=bool)
            for t in range(8):
                maske[t] = bool((job_ton >> t) & 1)
            if job_sr:
                maske[srton] = True
            mr, mi = tf.ton_zellen(maske[None, :], tafel=4)
            gut &= list(mr[0]) == xr and list(mi[0]) == xi
            faelle += 1
    melde("Tafel 4: Leseregel ng_ofdm_tx (§3.3) aus der Datei = ton_fest.ton_zellen(tafel = 4) bitgleich (%d Masken)"
          % faelle, gut)
    x4, _ = sender_aus_datei(fw, 0x51, 1, 8)                                  # Töne 0, 4, 6 und SR-Ton 8
    melde("Tafel 4: job_ton 0x51, SR-Ton 8 → n = 4, A_4 = 741 817 auf den Plätzen 15, 49, 52, 56 (k = +15, −15, −12, −8)",
          [b for b in range(64) if x4[b]] == [15, 49, 52, 56] and set(v for v in x4 if v) == {741817})
    i_von_k = {k: (k + 22 if k < 0 else k + 21) for k in k_von_t.values()}
    gut = True
    for _ in range(200):
        erk = rng.random(tf.NT) < 0.3                                         # erkannt je Träger i
        bytes_datei = [0] * 6
        for b in gueltig:
            if erk[i_von_k[b if b < 32 else b - 64]]:
                t = fw[b] & 0x3F
                bytes_datei[t >> 3] |= 1 << (t & 7)
        m = erk[T4.ton_traeger]
        bytes_modell = [sum(int(m[8 * j + q]) << q for q in range(8) if 8 * j + q < tf.NT) for j in range(6)]
        gut &= bytes_datei == bytes_modell
    melde("Tafel 4: Leseregel ng_ton_det (E-T10) aus der Datei: Maskenbytes = Modell (200 Zufallsfälle)", gut)
    return ok


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--pruefe"]
    ordner = args[0] if args else ROM
    if "--pruefe" in sys.argv:
        sys.exit(0 if pruefe(ordner) else 1)
    schreibe(ordner)
