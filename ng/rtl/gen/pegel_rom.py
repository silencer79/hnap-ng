#!/usr/bin/env python3
"""pegel_rom.py – erzeugt die Tafel der Sendeverstärkung von HNAP-NG (Stufe C, Meilenstein C4) und ist zugleich die
verbindliche Rechenvorschrift der Verstärkung (Funktion verstaerke). Festgelegt in ng/fpga/c4_naht.md §5.2 (Tafel,
Rechenvorschrift, Ort hinter dem Sendetiefpass in ng_txlp) und §12 Nr. 8 (Rechenbeispiel); Arbeitspaket C4.3
(einbau_plan_c.md §5.4). Neben schlitz_rom.py, steuer_rom.py und ton_rom.py, die unverändert bleiben. Diese Datei hängt
an keinem Modell: die Tafel entsteht allein aus der Formel der Naht. Nutzer: ng_txlp (Parameter PEGEL_FILE, C4.9),
rahmen_fest.py (Sendestrom mit Verstärkung, „ganzzahlig nach pegel_rom.verstaerke“, C4.5), ng/tb/tx_slot (C4.15:
„Verstärkung = pegel_rom.verstaerke“).

Aufruf (aus beliebigem Verzeichnis, ein Prozess, unter 1 s):
  python3 ng/rtl/gen/pegel_rom.py [ORDNER]             schreibt ORDNER/schlitz_pegel.hex (Vorgabe ORDNER = ng/rtl/rom);
                                                       deterministisch
  python3 ng/rtl/gen/pegel_rom.py --pruefe [ORDNER]    liest ORDNER/schlitz_pegel.hex zurück, vergleicht mit dem
                                                       Generator und rechnet die Leseregel von ng_txlp allein aus der
                                                       Datei nach (Exit 0 = bestanden)
  python3 ng/rtl/gen/pegel_rom.py --tabelle            128 Zeilen: p, Soll in dB, G[p] dezimal und hex, Ist in dB,
                                                       Abweichung
  python3 ng/rtl/gen/pegel_rom.py --selbsttest         Zahlen der Naht (§5.2, §12 Nr. 8) und Eigenschaften der
                                                       Rechenvorschrift, ohne die Datei (Exit 0 = bestanden)
Aus Python (sys.path um ng/rtl/gen erweitern): import pegel_rom; pegel_rom.G (Tupel der 128 Worte),
pegel_rom.tafel(), pegel_rom.verstaerke(y, p, en=1), pegel_rom.PEGEL_MAX = 127.

==================================================================================================== Rechenvorschrift
p       Dämpfung in 0,25 dB, u7: 0 … 127 = 0 … −31,75 dB (NG_PEGEL [6:0], Eingang pegel [6:0] von ng_txlp; Naht §5.2,
        §6). Das UE setzt nach der Anmeldeantwort NG_PEGEL = 4 × Anfangsdämpfung in dB (Naht §2.5).
G[p]    = round(32768 · 10^(−p/80)), u16. G[0] = 32768 = 0x8000 (Verstärkung 1), G[127] = 847.
out     = sat_16(rshr(y · G[p], 15)) je Komponente (I und Q getrennt), y = s16-Ausgang des Sendetiefpasses (S5 von
        ng/sim/schlitz_fest.py), rshr(x, 15) = (x + 2^14) >> 15 mit arithmetischer Schiebung (= schlitz_fest.rshr).
        p = 0 gibt y unverändert ((y · 2^15 + 2^14) >> 15 = y). Mit en = 0 (Tiefpass aus,
        NG_CFG.txlp_en) wirkt die Verstärkung nicht: out = y (Naht §5.2, F der Naht).
Wertebereich (L, --selbsttest erschöpfend über alle 65 536 Werte von y und alle 128 Stufen): |y · G[p]| ≤ 2^30, das
        Ergebnis vor sat_16 liegt immer in −32 768 … 32 767 – sat_16 greift nie (größter Betrag 32 768 bei y = −32 768,
        p = 0). Die Naht schreibt sat_16 vor; das Modell behält es.
Rundung (L): rshr rundet halbe Werte nach +∞, nicht vom Nullpunkt weg. Beispiel p = 4, y = ±16 384: y · G = ±478 494 720
        = ±14 602,5 · 2^15 → out = +14 603 bzw. −14 602. Das RTL rechnet deshalb mit Vorzeichen (Zweierkomplement) und
        der Rundungskonstante 2^14, nicht mit Betrag und Vorzeichen.
Hinweis für ng_txlp (C4.9): G[0] = 0x8000 ist +32 768 – das Wort ist VORZEICHENLOS zu lesen, als Operand des
        Multiplizierers also {2'b00, G[15:0]} (s18, passt an den B-Eingang 18 bit des DSP48E1 wie G33); als s16
        gelesen gäbe p = 0 das Ergebnis −y (--pruefe zeigt es). Produkt s16 × s18, mit 2^14 vorgeladen, Ergebnis =
        Bits [30:15] des Akkumulators (Wertebereich oben); „zwei Produkte mehr im selben DSP, 72 statt 70 Takte“ (Naht
        §5.2, Z3) ist Sache des RTL.
Tafelwerte (L, --tabelle): größte Abweichung einer Stufe G[p] von ihrem Soll −p/4 dB 0,00453 dB (bei p = 123; Naht
        §5.2: „0,0045 dB“); größte Abweichung des Schritts zweier Nachbarstufen von 0,25 dB 0,00897 dB (p = 123 → 124).
        Σ G = 1 125 932. Kein Wert 32768 · 10^(−p/80) liegt näher als 0,0013 an einem halben Wert: jede übliche
        Rundung (round, floor(x + 0,5)) gibt dieselbe Tafel.

==================================================================================================== Dateiformat
Wie ton_rom.py: Kopf aus //-Kommentarzeilen, dann eine Hexzahl je Zeile (Großbuchstaben, 4 Stellen, Zeile n =
Adresse n, für $readmemh), dahinter ein Kommentar „// p n: -x.xx dB“.
schlitz_pegel.hex  128 Worte × 16 bit (u16): Wort p = G[p], p = 0 … 127. Wort 0 = 8000. Gelesen in ng_txlp mit
                   $readmemh(PEGEL_FILE, …, 0, 127) in ein Feld reg [15:0] [0:127] (LUT-ROM; Naht §5.2: Tafel 128 × 16
                   im LUT).
ENTSCHEIDUNG (C4.3): Die Tafeldatei bleibt reines ASCII (Kommentare ohne Umlaute) wie alle Dateien in ng/rtl/rom.
ENTSCHEIDUNG (C4.3): verstaerke() prüft ihre Eingänge (y in −32 768 … 32 767, p in 0 … 127, ganzzahlig) und wirft
        sonst ValueError – ein Modell, das ungesättigte Werte oder einen falschen Registerwert übergibt, fällt so auf,
        statt still eine Tafel zu überlaufen. y und p dürfen Zahlen oder numpy-Felder (gleiche oder verträgliche
        Gestalt) sein; zwei Zahlen geben eine Zahl (int), sonst ein Feld int64.
"""
import math
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
import numpy as np                     # noqa: E402

ROM = os.path.normpath(os.path.join(HIER, "..", "rom"))
NAME = "schlitz_pegel.hex"
TIEFE, BREITE = 128, 16
PEGEL_MAX = TIEFE - 1                  # NG_PEGEL [6:0]
SCHRITT_DB = 0.25
EINS = 1 << 15                         # G[0] = 32768 = Verstärkung 1
SCHIEB = 15                            # rshr(y · G, 15)

# Zahlen der Naht (c4_naht.md §5.2, §12 Nr. 8) – Gegenprobe, nicht Quelle
NAHT_G = {0: 32768, 1: 31838, 4: 29205, 24: 16423, 127: 847}
NAHT_SUMME = 1125932
NAHT_ABW_DB = 0.0045                   # „größte Abweichung einer Stufe von 0,25 dB“ (auf 4 Stellen gerundet)
NAHT_BEISPIEL = (4, 20000, 17825)      # p, y, out


def g_wert(p):
    """G[p] = round(32768 · 10^(−p/80)) als floor(x + 1/2); Abstand zum halben Wert ≥ 0,0013 (L, --selbsttest)"""
    return int(math.floor(EINS * 10.0 ** (-p / 80.0) + 0.5))


def tafel():
    """→ Liste der 128 Worte G[0 … 127]"""
    return [g_wert(p) for p in range(TIEFE)]


G = tuple(tafel())
_G_FELD = np.array(G, dtype=np.int64)


def soll_db(p):
    return -SCHRITT_DB * p if p else 0.0


def ist_db(p, g=None):
    return 20.0 * math.log10((G[p] if g is None else g) / EINS)


def _rshr15(x):
    """rshr(x, 15) = (x + 2^14) >> 15, arithmetisch (wie schlitz_fest.rshr)"""
    return (x + (1 << (SCHIEB - 1))) >> SCHIEB


def _sat16(x):
    return np.clip(x, -(1 << 15), (1 << 15) - 1)


def verstaerke(y, p, en=1):
    """out = sat_16(rshr(y · G[p], 15)) je Komponente (c4_naht.md §5.2); en = 0: out = y.
    y: s16 (Zahl oder Feld), p: 0 … 127 (Zahl oder Feld); zwei Zahlen → int, sonst Feld int64"""
    skalar = np.isscalar(y) and np.isscalar(p)
    ya = np.asarray(y)
    pa = np.asarray(p)
    if ya.dtype.kind not in "iub" or pa.dtype.kind not in "iub":
        raise ValueError("verstaerke: y und p müssen ganzzahlig sein")
    ya = ya.astype(np.int64)
    pa = pa.astype(np.int64)
    if ya.size and (ya.min() < -(1 << 15) or ya.max() > (1 << 15) - 1):
        raise ValueError("verstaerke: y außerhalb s16")
    if pa.size and (pa.min() < 0 or pa.max() > PEGEL_MAX):
        raise ValueError("verstaerke: p außerhalb 0 … %d" % PEGEL_MAX)
    if not en:
        out = ya.copy()
    else:
        out = _sat16(_rshr15(ya * _G_FELD[pa]))
    return int(out) if skalar else out


def hexwort(v, bits):
    return "%0*X" % ((bits + 3) // 4, int(v) & ((1 << bits) - 1))


def schreibe(ordner):
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, NAME)
    with open(pfad, "w", newline="\n") as f:
        f.write("// %s - erzeugt von ng/rtl/gen/pegel_rom.py; nicht von Hand aendern\n" % NAME)
        f.write("// Sendeverstaerkung G[p] = round(32768 * 10^(-p/80)), p = 0..127 = Daempfung 0 .. -31.75 dB in 0.25 dB;"
                " u16, vorzeichenlos lesen (0x8000 = +32768); out = sat16(rshr(y * G[p], 15)) (c4_naht.md 5.2)\n")
        f.write("// WIDTH=%d DEPTH=%d\n" % (BREITE, TIEFE))
        for p, g in enumerate(G):
            f.write("%s // p %d: %.2f dB\n" % (hexwort(g, BREITE), p, soll_db(p)))
    print("%s %4d Worte x %d bit" % (NAME, TIEFE, BREITE))
    return pfad


def lies(pfad):
    aus = []
    for z in open(pfad):
        z = z.split("//")[0].strip()
        if z:
            aus.append(int(z, 16))
    return aus


def leseregel_aus_datei(fw, y, p):
    """Leseregel ng_txlp allein aus den Worten der Datei: B = {2'b00, Wort p} (vorzeichenlos), Produkt mit y (s16),
    + 2^14, arithmetisch >> 15, auf s16 begrenzt"""
    b = np.int64(fw[p] & 0xFFFF)
    v = (np.asarray(y, dtype=np.int64) * b + (1 << 14)) >> 15
    return np.clip(v, -32768, 32767)


def _melder():
    zustand = {"ok": True}

    def melde(name, gut):
        zustand["ok"] &= bool(gut)
        print("  %-4s %s" % ("gut" if gut else "FEHL", name))
    return zustand, melde


def pruefe(ordner=ROM):
    zustand, melde = _melder()
    pfad = os.path.join(ordner, NAME)
    melde("%s gleich dem Generator" % NAME, os.path.exists(pfad) and lies(pfad) == list(G))
    if not zustand["ok"]:
        print("PRUEFUNG NICHT BESTANDEN")
        return False
    fw = lies(pfad)
    kopf = [z for z in open(pfad) if z.startswith("//")]
    melde("Kopf 'WIDTH=16 DEPTH=128', 128 Worte, alle < 2^16, reines ASCII",
          any("WIDTH=%d DEPTH=%d" % (BREITE, TIEFE) in z for z in kopf) and len(fw) == TIEFE
          and max(fw) < (1 << BREITE) and min(fw) > 0 and all(ord(c) < 128 for c in open(pfad).read()))
    melde("Wort 0 = 0x8000, Worte streng fallend, Wort 127 = 847 (aus der Datei)",
          fw[0] == 0x8000 and all(fw[p + 1] < fw[p] for p in range(TIEFE - 1)) and fw[PEGEL_MAX] == 847)
    y = np.arange(-32768, 32768, dtype=np.int64)
    gut = True
    for p in range(TIEFE):
        gut &= bool(np.array_equal(leseregel_aus_datei(fw, y, p), verstaerke(y, p)))
    melde("Leseregel ng_txlp aus der Datei = verstaerke() für alle 65 536 Werte von y und alle 128 Stufen", gut)
    melde("p = 0 aus der Datei: out = y für alle y", bool(np.array_equal(leseregel_aus_datei(fw, y, 0), y)))
    falsch = (y * np.int64(fw[0] - 0x10000 if fw[0] >> 15 else fw[0]) + (1 << 14)) >> 15
    melde("Wort 0 als s16 gelesen gäbe −y (daher vorzeichenlos lesen): out(y = 1000) = %d" % int(falsch[32768 + 1000]),
          int(falsch[32768 + 1000]) == -1000)
    p, yb, ob = NAHT_BEISPIEL
    melde("Naht §12 Nr. 8 aus der Datei: p = %d, y = %d → out = %d" % (p, yb, ob),
          int(leseregel_aus_datei(fw, yb, p)) == ob and fw[p] == NAHT_G[p])
    print("PRUEFUNG %s" % ("BESTANDEN" if zustand["ok"] else "NICHT BESTANDEN"))
    return zustand["ok"]


def selbsttest():
    zustand, melde = _melder()
    melde("G[0] = 32768 (Naht §5.2, §13)", G[0] == 32768)
    melde("Σ G = %d (Naht: 1 125 932)" % sum(G), sum(G) == NAHT_SUMME)
    melde("Werte der Naht §5.2: G[1] = 31838, G[4] = 29205, G[24] = 16423, G[127] = 847",
          all(G[p] == g for p, g in NAHT_G.items()))
    melde("128 Worte, alle in 1 … 32768 (u16), streng fallend",
          len(G) == TIEFE and min(G) >= 1 and max(G) == EINS and all(G[p + 1] < G[p] for p in range(TIEFE - 1)))
    abst = min(abs((EINS * 10.0 ** (-p / 80.0)) % 1.0 - 0.5) for p in range(TIEFE))
    melde("kein Tafelwert näher als 0,001 an einem halben Wert (kleinster Abstand %.4f): Rundung eindeutig" % abst,
          abst > 0.001 and list(G) == [int(round(EINS * 10.0 ** (-p / 80.0))) for p in range(TIEFE)])
    abw = [abs(ist_db(p) - soll_db(p)) for p in range(TIEFE)]
    pmax = abw.index(max(abw))
    melde("größte Abweichung einer Stufe von −p/4 dB: %.5f dB bei p = %d (Naht: 0,0045 dB)" % (max(abw), pmax),
          abs(round(max(abw), 4) - NAHT_ABW_DB) < 1e-9)
    schritt = [abs(ist_db(p) - ist_db(p + 1) - SCHRITT_DB) for p in range(TIEFE - 1)]
    melde("größte Abweichung des Schritts zweier Nachbarstufen von 0,25 dB: %.5f dB (p = %d → %d), unter 0,01 dB"
          % (max(schritt), schritt.index(max(schritt)), schritt.index(max(schritt)) + 1), max(schritt) < 0.01)
    p, yb, ob = NAHT_BEISPIEL
    melde("Naht §12 Nr. 8: p = 4 (−1 dB), y = 20000 → out = %d (Soll 17825); als Zahl: (20000 · 29205 + 2^14) >> 15 = %d"
          % (verstaerke(yb, p), (yb * 29205 + (1 << 14)) >> 15),
          verstaerke(yb, p) == ob and (yb * 29205 + (1 << 14)) >> 15 == ob and isinstance(verstaerke(yb, p), int))
    y = np.arange(-32768, 32768, dtype=np.int64)
    melde("p = 0: out = y für alle 65 536 Werte von y", bool(np.array_equal(verstaerke(y, 0), y)))
    roh_min, roh_max = 0, 0
    for q in range(TIEFE):
        roh = _rshr15(y * np.int64(G[q]))
        roh_min, roh_max = min(roh_min, int(roh.min())), max(roh_max, int(roh.max()))
    melde("sat_16 greift nie: rshr(y · G[p], 15) über alle y und p in %d … %d" % (roh_min, roh_max),
          roh_min >= -32768 and roh_max <= 32767)
    gut = True
    for q in range(TIEFE):
        o = verstaerke(y, q)
        gut &= bool(np.all(np.abs(o) <= np.abs(y)))                          # Dämpfung, auch mit der Rundung
    melde("Dämpfung: |out| ≤ |y| für alle y und alle p", gut)
    melde("Rundung nach +∞: p = 4, y = ±16384 → +14603 / −14602",
          verstaerke(16384, 4) == 14603 and verstaerke(-16384, 4) == -14602)
    melde("en = 0: out = y (Naht §5.2, F)",
          verstaerke(-1234, 77, en=0) == -1234 and bool(np.array_equal(verstaerke(y, 127, en=0), y)))
    rng = np.random.default_rng(5)
    ys = rng.integers(-32768, 32768, 4000)
    ps = rng.integers(0, TIEFE, 4000)
    feld = verstaerke(ys, ps)
    einzeln = [verstaerke(int(a), int(b)) for a, b in zip(ys, ps)]
    melde("Felder und Einzelwerte gleich (4000 Zufallspaare, y und p als Feld)", list(int(v) for v in feld) == einzeln)
    melde("Rundung = Zahlenrechnung mit Python-int (4000 Zufallspaare)",
          einzeln == [max(-32768, min(32767, (int(a) * G[int(b)] + 16384) >> 15)) for a, b in zip(ys, ps)])
    fehler = 0
    for arg in ((32768, 0), (-32769, 0), (0, -1), (0, 128), (1.5, 0), (0, 2.0)):
        try:
            verstaerke(*arg)
        except ValueError:
            fehler += 1
    melde("Eingänge außerhalb s16 bzw. 0 … 127 oder nicht ganzzahlig → ValueError (6 Fälle)", fehler == 6)
    try:
        sys.path.insert(0, os.path.normpath(os.path.join(HIER, "..", "..", "sim")))
        import schlitz_fest as sf      # nur gelesen: Rundung rshr wie im Festkommamodell
        x = rng.integers(-(1 << 31), 1 << 31, 20000)
        melde("rshr(x, 15) gleich schlitz_fest.rshr (20 000 Zufallswerte)",
              bool(np.array_equal(_rshr15(x), sf.rshr(x, SCHIEB))))
    except ImportError as e:
        melde("schlitz_fest.rshr nicht ladbar (%s)" % e, False)
    print("SELBSTTEST %s" % ("BESTANDEN" if zustand["ok"] else "NICHT BESTANDEN"))
    return zustand["ok"]


def tabelle():
    aus = ["  p   Soll/dB      G[p]   hex     Ist/dB    Abw/dB"]
    for p in range(TIEFE):
        aus.append("%3d  %8.2f  %8d  %04X  %9.5f  %+8.5f" % (p, soll_db(p), G[p], G[p], ist_db(p), ist_db(p) - soll_db(p)))
    aus.append("Summe G = %d" % sum(G))
    return aus


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ordner = args[0] if args else ROM
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    if "--tabelle" in sys.argv:
        print("\n".join(tabelle()))
        sys.exit(0)
    if "--pruefe" in sys.argv:
        sys.exit(0 if pruefe(ordner) else 1)
    schreibe(ordner)
