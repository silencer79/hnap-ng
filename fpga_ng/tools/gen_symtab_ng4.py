#!/usr/bin/env python3
"""
gen_symtab_ng4.py - Symboltafel symtab_ng4 von HNAP-NG Stufe C, Meilenstein C3 (ng/fpga/einbau_plan_c.md §5.3 Zeile
C3.4; Naht ng/fpga/c3_naht.md §1 Nr. 3 und 4, §2.1, §2.2, §2.3)

  python3 tools/gen_symtab_ng4.py -o AUSGABEVERZEICHNIS [--h DATEI.h]     Tafel schreiben (und die C-Kopfdatei)
  python3 tools/gen_symtab_ng4.py --pruefe HEXDATEI [--h DATEI.h]          vorhandene Dateien gegen den Generator
  python3 tools/gen_symtab_ng4.py --tabelle                                die 25 geänderten Worte als Liste

Schreibt symtab_ng4.hex im Format von symtab_ng3.hex (Kopfzeilen "//", ein 12-bit-Wort je Zeile, 3 Hexstellen). Ziel
der RTL-Fassung ist ng/rtl/rom/ (die Software lädt die Tafel beim Start ins SYMTAB-Fenster; SYMTAB_FILE der Module
bleibt symtab_ng1.hex bis Stufe 3 und wird dort symtab_ng4.hex, c3_naht.md §1 Nr. 3). Mit --h entsteht zusätzlich die
C-Tafel hnap_symtab_ng4[256] über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (unverändert aufgerufen, Format wie
sw/gen/symtab_ng3.h). Ein Ausgabeverzeichnis muss angegeben werden (kein stilles Schreiben in einen fremden Baum).
Muster: tools/gen_symtab_ng3.py.

Herleitung aus symtab_ng3 (gen_symtab_ng3.gen_symtab_ng3, unverändert importiert; prüft sich selbst und symtab_ng2,
symtab_ng1): geändert werden genau 25 Worte (c3_naht.md §2.1, F). T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; Adresse T*64 + sym.
  Tafel            Symbol      alt (symtab_ng3)             neu     Bedeutung
  DL und DL-SF0    18, 33, 48  0x160, 0x1A0, 0x1E0          0x000   LEER (alte Pilotsymbole NUR_PILOT; der alte
                                                                    Frequenzregler entfällt)                    6 Worte
  DL-SF0           49          0x0C0                        0xB0A   Referenz des Systemblocks: Typ 11, first, Art 2
  DL-SF0           50 … 57     0x1E0 / 0x0C0 im Wechsel     0xC02   Blocksymbol 0 … 7: Typ 12, Art 2          8 Worte
  DL-SF0           58          0x1E0                        0xC06   Blocksymbol 8: Typ 12, last, Art 2
  DL-SF0           62          0x72C (SYNCINFO)             0x000   LEER
  UL und UL-SF0    32          0x87C (ULCTRL 1)             0x000   LEER bis C4 (c3_naht.md §0 Nr. 16)        2 Worte
  UL-SF0           53          0x92C (RA_REQ)               0xB0B   Referenz der Anfrage: Typ 11, first, Art 3
  UL-SF0           54, 55, 56  0xA04, 0x020, 0x000          0xC03   Blocksymbol 0, 1, 2: Typ 12, Art 3        3 Worte
  UL-SF0           57          0x020                        0xC07   Blocksymbol 3: Typ 12, last, Art 3
  UL-SF0           58          0x000                        0xA04   PTT_MARK mit last (stand bisher an 54, hinter
                                                                    dem letzten gesendeten Symbol des Bursts)
  Summe 6 + 1 + 8 + 1 + 1 + 2 + 1 + 3 + 1 + 1 = 25.
  Wortformat (hnap_symtab.v:9): [11:8] Typ, [7:6] slot, [5] pilot, [4] pn_reset, [3] first, [2] last, [1:0] Art.
  Art (c3_naht.md §1 Nr. 4): 0 Datenschlitz, 1 Steuerbereich, 2 Systemblock (nur DL-SF0), 3 Zugriff (nur UL-SF0).
  Art 2 und 3 stehen nur an Typ 11 (Referenz, first) und Typ 12 (Blocksymbol, das letzte mit last), slot-Feld 0; die
  Pilotzeile der Blocksymbole kommt aus dem Zähler m des Senders (0 … 8 bzw. 0 … 3), nicht aus dem slot-Feld.
Unverändert bleiben (c3_naht.md §2.1): DL 0 … 3 (Steuerbereich, Art 1), alle Datenschlitze, T1/T2 (UL 14, 30),
DL-SF0 59 … 61 und UL-SF0 50 … 52 (0x410, 0x500, 0x600 = S0A, S0B, S1), UL-SF0 49 (0xA28, PTT_MARK), DL 63.
Mit symtab_ng4 gibt es in der Tafel kein altes Pilotsymbol, kein DLCTRL, kein Sync-Info, kein ULCTRL und kein RA_REQ
mehr: aus dem alten Luftformat bleiben nur die Präambeln S0A, S0B, S1 und die beiden PTT_MARK.
ENTSCHEIDUNG (wie gen_symtab_ng2/ng3): Die Tafeldatei bleibt reines ASCII (Kommentare ohne Umlaute), weil $readmemh-Leser
der Werkzeuge sie lesen; die Erklärung steht hier. Typ 14 (NG_SOND, Plan §1.1) kommt erst mit C4 und fehlt hier.
ENTSCHEIDUNG: UL-SF0 59 und 61 behalten ihr Wort 0x020 (LEER mit gesetztem Pilotbit, aus symtab_v1 geerbt): die Naht
zählt sie nicht zu den 25 Worten; kein NG-Modul wertet das Pilotbit eines LEER-Eintrags aus.
Die Prüfungen in pruefe() brechen ab, wenn symtab_ng3 nicht die Werte der Spalte "alt" hat oder die neue Tafel von
dieser Beschreibung abweicht.
"""
import argparse
import os
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_symtab_ng as G1                               # noqa: E402  (nur gelesen, keine Änderung)
import gen_symtab_ng2 as G2                              # noqa: E402  (nur gelesen, keine Änderung)
import gen_symtab_ng3 as G3                              # noqa: E402  (nur gelesen, keine Änderung)
import gen_roms as G                                     # noqa: E402

T_NG_REF, T_NG_DATA, T_NG_TON = G1.T_NG_REF, G1.T_NG_DATA, G3.T_NG_TON      # 11, 12, 13
ART_DATEN, ART_STEUER, ART_SYSTEM, ART_ZUGRIFF = G2.ART_DATEN, G2.ART_STEUER, G2.ART_SYSTEM, G2.ART_ZUGRIFF   # 0 … 3
NAME = 'symtab_ng4.hex'
DESC = ('Symboltabelle ng4 (HNAP-NG Stufe C, C3): Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
        '[11:8] type (11 NG_REF/SREF/Blockreferenz, 12 NG_DATA/SE/Blocksymbol, 13 NG_TON, sonst wie v1) [7:6] slot '
        '[5] pilot [4] pn_reset [3] first_of_slot [2] last_of_slot [1:0] art (0 Datenschlitz, 1 Steuerbereich, '
        '2 Systemblock, 3 Zugriff); gegen symtab_ng3 25 Worte: DL/DL-SF0 18, 33, 48 = 0x000; DL-SF0 49 = 0xB0A, '
        '50..57 = 0xC02, 58 = 0xC06, 62 = 0x000; UL/UL-SF0 32 = 0x000; UL-SF0 53 = 0xB0B, 54..56 = 0xC03, '
        '57 = 0xC07, 58 = 0xA04')
SB_REF, SB_N = 49, 9                                     # Systemblock: Referenz DL-SF0/49, Blocksymbole 50 … 58
RA_REF, RA_N = 53, 4                                     # Anfrage: Referenz UL-SF0/53, Blocksymbole 54 … 57
DL_TAFELN, UL_TAFELN = (0, 1), (2, 3)


def aenderungen():
    """{(Tafel T, Symbol): (Wort in symtab_ng3, neues Wort)} - die 25 Worte der Naht §2.1, hier ausgeschrieben; die
    neuen Worte bildet gen_symtab_ng4() aus den Feldern, pruefe() vergleicht beides"""
    a = {}
    for t in DL_TAFELN:
        for sym, alt in ((18, 0x160), (33, 0x1A0), (48, 0x1E0)):
            a[(t, sym)] = (alt, 0x000)
    a[(1, SB_REF)] = (0x0C0, 0xB0A)
    for n in range(SB_N - 1):
        a[(1, SB_REF + 1 + n)] = (0x1E0 if n % 2 == 0 else 0x0C0, 0xC02)
    a[(1, SB_REF + SB_N)] = (0x1E0, 0xC06)
    a[(1, 62)] = (0x72C, 0x000)
    for t in UL_TAFELN:
        a[(t, 32)] = (0x87C, 0x000)
    a[(3, RA_REF)] = (0x92C, 0xB0B)
    for sym, alt in ((54, 0xA04), (55, 0x020), (56, 0x000)):
        a[(3, sym)] = (alt, 0xC03)
    a[(3, RA_REF + RA_N)] = (0x020, 0xC07)
    a[(3, 58)] = (0x000, 0xA04)
    return a


def gen_symtab_ng4():
    ng3 = G3.gen_symtab_ng3()                            # prüft sich selbst (gen_symtab_ng3.pruefe)
    ng4 = list(ng3)
    leer = G2.wort(G.T_LEER, 0, 0, 0, 0, 0, ART_DATEN)
    for t in DL_TAFELN:                                  # alte Pilotsymbole
        for sym in (18, 33, 48):
            ng4[t * 64 + sym] = leer
    # Systemblock (DL-SF0): Referenz und 9 Blocksymbole, Art 2, slot 0, pilot = pn = 0
    ng4[1 * 64 + SB_REF] = G2.wort(T_NG_REF, 0, 0, 0, 1, 0, ART_SYSTEM)
    for n in range(SB_N):
        ng4[1 * 64 + SB_REF + 1 + n] = G2.wort(T_NG_DATA, 0, 0, 0, 0, int(n == SB_N - 1), ART_SYSTEM)
    ng4[1 * 64 + 62] = leer                              # Sync-Info
    for t in UL_TAFELN:                                  # ULCTRL 1
        ng4[t * 64 + 32] = leer
    # Anfrage (UL-SF0): Referenz und 4 Blocksymbole, Art 3; PTT_MARK mit last hinter dem Burst
    ng4[3 * 64 + RA_REF] = G2.wort(T_NG_REF, 0, 0, 0, 1, 0, ART_ZUGRIFF)
    for n in range(RA_N):
        ng4[3 * 64 + RA_REF + 1 + n] = G2.wort(T_NG_DATA, 0, 0, 0, 0, int(n == RA_N - 1), ART_ZUGRIFF)
    ng4[3 * 64 + 58] = G2.wort(G.T_PTT_MARK, 0, 0, 0, 0, 1, ART_DATEN)
    pruefe(ng3, ng4)
    return ng4


def pruefe(ng3, ng4):
    """Gestalt der Tafel gegen c3_naht.md §2.1 (25 Worte, alte und neue Werte), §1 Nr. 4 (Art 2/3), §2.2, §2.3."""
    assert len(ng3) == len(ng4) == 256
    aend = aenderungen()
    assert len(aend) == 25
    # Ausgangslage: symtab_ng3 hat an den 25 Stellen die Werte der Spalte "alt"
    for (t, sym), (alt, _) in aend.items():
        assert ng3[t * 64 + sym] == alt, 'symtab_ng3 Tafel %d Symbol %d: 0x%03X statt 0x%03X' % (t, sym, ng3[t * 64 + sym], alt)
    geaendert = 0
    for a in range(256):
        t, sym = divmod(a, 64)
        assert ng4[a] >> 12 == 0, a
        if (t, sym) in aend:
            assert ng4[a] == aend[(t, sym)][1], (t, sym, hex(ng4[a]))
            assert ng4[a] != ng3[a], (t, sym)
            geaendert += 1
        else:
            assert ng4[a] == ng3[a], (t, sym)
    assert geaendert == 25 and sum(1 for a in range(256) if ng4[a] != ng3[a]) == 25
    e = [[G2.feld(ng4[t * 64 + s]) for s in range(64)] for t in range(4)]
    # Art 2 nur in DL-SF0 49 … 58, Art 3 nur in UL-SF0 53 … 57; je Referenz (Typ 11, first) und Blocksymbole (Typ 12,
    # das letzte mit last), slot 0, pilot = pn = 0
    for art, t, ref, n in ((ART_SYSTEM, 1, SB_REF, SB_N), (ART_ZUGRIFF, 3, RA_REF, RA_N)):
        stellen = [(tt, s) for tt in range(4) for s in range(64) if e[tt][s]['art'] == art]
        assert stellen == [(t, s) for s in range(ref, ref + n + 1)], (art, stellen)
        for j, s in enumerate(range(ref, ref + n + 1)):
            f = e[t][s]
            assert (f['typ'], f['slot'], f['pilot'], f['pn'], f['first'], f['last']) == \
                (T_NG_REF if j == 0 else T_NG_DATA, 0, 0, 0, int(j == 0), int(j == n)), (t, s, f)
    # Steuerbereich (Art 1) unverändert in DL und DL-SF0 0 … 3; UL-Tafeln ohne Art 1
    for t in range(4):
        art1 = [s for s in range(64) if e[t][s]['art'] == ART_STEUER]
        assert art1 == ([0, 1, 2, 3] if t in DL_TAFELN else []), (t, art1)
    # vom alten Luftformat bleiben nur die Präambeln und PTT_MARK (c3_naht.md §2.6)
    alt_typen = sorted(set(f['typ'] for t in range(4) for f in e[t]) - {G.T_LEER, T_NG_REF, T_NG_DATA, T_NG_TON})
    assert alt_typen == [G.T_S0A, G.T_S0B, G.T_S1, G.T_PTT_MARK], alt_typen
    for t, b in ((1, 59), (3, 50)):
        assert [ng4[t * 64 + b + j] for j in range(3)] == [0x410, 0x500, 0x600], t
    assert ng4[3 * 64 + 49] == 0xA28 and ng4[3 * 64 + 58] == 0xA04
    assert [s for s in range(64) if e[3][s]['typ'] == G.T_PTT_MARK] == [49, 58]
    assert e[3][49]['first'] == 1 and e[3][58]['last'] == 1
    # Datenschlitze: DL und UL je vier (DL-SF0 und UL-SF0 je drei) mit Referenz (Art 0, first) wie symtab_ng3
    for t, zahl in ((0, 4), (1, 3), (2, 4), (3, 3)):
        refs = [s for s in range(64) if e[t][s]['typ'] == T_NG_REF and e[t][s]['art'] == ART_DATEN]
        assert len(refs) == zahl and [e[t][s]['slot'] for s in refs] == list(range(zahl)), (t, refs)
        for s in refs:
            assert [e[t][s + 1 + j]['typ'] for j in range(13)] == [T_NG_DATA] * 13 and e[t][s + 13]['last'] == 1, (t, s)
    # Tonsymbole T1, T2 (Typ 13) unverändert in UL und UL-SF0; DL 63 LEER
    for t in UL_TAFELN:
        assert [s for s in range(64) if e[t][s]['typ'] == T_NG_TON] == [14, 30] and ng4[t * 64 + 14] == 0xD0C and \
            ng4[t * 64 + 30] == 0xD4C, t
    for t in DL_TAFELN:
        assert not any(f['typ'] == T_NG_TON for f in e[t]) and ng4[t * 64 + 63] == 0x000


def schreibe(outdir, words):
    os.makedirs(outdir, exist_ok=True)
    pfad = os.path.join(outdir, NAME)
    with open(pfad, 'w', newline='\n') as f:
        f.write('// %s - erzeugt von tools/gen_symtab_ng4.py (HNAP-NG Stufe C, C3); nicht von Hand aendern\n' % NAME)
        f.write('// %s\n' % DESC)
        f.write('// WIDTH=12 DEPTH=%d\n' % len(words))
        for w in words:
            f.write('%03x\n' % w)
    return pfad


def lies(pfad):
    with open(pfad) as f:
        return [int(z.split('//')[0].strip(), 16) for z in f if z.split('//')[0].strip()]


def kopfdatei(hexpfad, hpfad):
    """C-Tafel über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (Name hnap_symtab_ng4 aus dem Dateinamen)"""
    werkzeug = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sw', 'tools',
                                             'gen_symtab_h.py'))
    subprocess.check_call([sys.executable, werkzeug, hexpfad, hpfad, 'tools/gen_symtab_ng4.py (symtab_ng4.hex)'])


def tabelle(w):
    """die 25 geänderten Worte: Adresse, Tafel, Symbol, alt, neu"""
    tn = ('DL', 'DL-SF0', 'UL', 'UL-SF0')
    aus = []
    for (t, sym), (alt, neu) in sorted(aenderungen().items()):
        assert w[t * 64 + sym] == neu
        aus.append('%3d  %-6s %2d  0x%03X -> 0x%03X' % (t * 64 + sym, tn[t], sym, alt, neu))
    return aus


def main():
    ap = argparse.ArgumentParser(description='Symboltafel symtab_ng4 (HNAP-NG Stufe C, C3)')
    ap.add_argument('-o', '--outdir')
    ap.add_argument('--pruefe', metavar='HEXDATEI')
    ap.add_argument('--h', metavar='DATEI.h', help='C-Tafel (sw/gen/symtab_ng4.h) schreiben bzw. mit --pruefe vergleichen')
    ap.add_argument('--tabelle', action='store_true', help='die 25 gegen symtab_ng3 geänderten Worte ausgeben')
    a = ap.parse_args()
    w = gen_symtab_ng4()
    if a.tabelle:
        print('Adr  Tafel  Sym  alt (symtab_ng3) -> neu (symtab_ng4)')
        print('\n'.join(tabelle(w)))
        return 0
    if a.pruefe:
        ok = lies(a.pruefe) == w
        print('gen_symtab_ng4: %s %s' % (a.pruefe, 'gleich dem Generator' if ok else 'WEICHT AB'))
        if a.h:
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                hx = schreibe(d, w)
                hh = os.path.join(d, 'symtab_ng4.h')
                kopfdatei(hx, hh)
                g = open(hh).read() == open(a.h).read()
            print('gen_symtab_ng4: %s %s' % (a.h, 'gleich dem Generator' if g else 'WEICHT AB'))
            ok &= g
        return 0 if ok else 1
    if not a.outdir:
        ap.error('-o AUSGABEVERZEICHNIS, --pruefe HEXDATEI oder --tabelle angeben')
    pfad = schreibe(os.path.normpath(a.outdir), w)
    print('gen_symtab_ng4: %s' % pfad)
    if a.h:
        kopfdatei(pfad, a.h)
        print('gen_symtab_ng4: %s' % a.h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
