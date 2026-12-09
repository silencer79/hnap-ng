#!/usr/bin/env python3
"""
gen_symtab_ng3.py - Symboltafel symtab_ng3 von HNAP-NG Stufe C, Meilenstein C2 (ng/fpga/einbau_plan_c.md §1.1, §5.2
Zeile C2.5; Naht ng/fpga/c2_naht.md §1 Nr. 2)

  python3 tools/gen_symtab_ng3.py -o AUSGABEVERZEICHNIS [--h DATEI.h]     Tafel schreiben (und die C-Kopfdatei)
  python3 tools/gen_symtab_ng3.py --pruefe HEXDATEI [--h DATEI.h]          vorhandene Dateien gegen den Generator

Schreibt symtab_ng3.hex im Format von symtab_ng2.hex (Kopfzeilen "//", ein 12-bit-Wort je Zeile, 3 Hexstellen). Ziel
der RTL-Fassung ist ng/rtl/rom/ (die Software lädt die Tafel beim Start ins SYMTAB-Fenster, genau dann, wenn sie
NG_CFG.ton_en = 1 setzt; sonst symtab_ng2 bzw. symtab_ng1; SYMTAB_FILE von hnap_symtab bleibt symtab_ng1.hex). Mit --h
entsteht zusätzlich die C-Tafel hnap_symtab_ng3[256] über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (unverändert
aufgerufen, Format wie sw/gen/symtab_ng2.h). Ein Ausgabeverzeichnis muss angegeben werden (kein stilles Schreiben in
einen fremden Baum). Muster: tools/gen_symtab_ng2.py.

Herleitung aus symtab_ng2 (gen_symtab_ng2.gen_symtab_ng2, unverändert importiert; prüft sich selbst und symtab_ng1):
geändert werden genau vier Worte (c2_naht.md §1 Nr. 2, F) - UL und UL-SF0 (Tafeln T = 2 und 3):
  UL 14  T1   Typ 13 NG_TON, slot 0, first, last, Art 0   0x000 -> 0xD0C   (war das leere Symbol zwischen U0 und U1)
  UL 30  T2   Typ 13 NG_TON, slot 1, first, last, Art 0   0x83C -> 0xD4C   (war ULCTRL 0)
  pilot = pn_reset = 0. Das slot-Feld eines Typ-13-Eintrags ist die Nummer des Tonsymbols: 0 = T1, 1 = T2; 2, 3
  reserviert (wie LEER). first/last = 1: ein Tonsymbol ist ein Kanal aus einem Symbol.
Alle anderen 252 Worte bleiben bitgleich zu symtab_ng2 - insbesondere UL 32 (ULCTRL 1, 0x87C, bis C4 in der Tafel,
bei sw_en = 1 nie zugeteilt), UL 29 und 31 (leer um T2), der Steuerbereich DL 0 … 3 und die NG-Datenschlitze.
  Wortformat (hnap_symtab.v:9): [11:8] Typ, [7:6] slot, [5] pilot, [4] pn_reset, [3] first, [2] last, [1:0] Art.
  Typ 13 kennt der alte Empfang nicht (hnap_slotctl_bs / hnap_slotctl werten nur die Typen 2, 3, 7, 8 aus) und behandelt
  ihn wie LEER; in allen NG-Modulen ist Typ 13 bei ton_en = 0 oder sw_en = 0 ebenfalls LEER (c2_naht.md §1 Nr. 2).
ENTSCHEIDUNG (wie gen_symtab_ng2): Die Tafeldatei bleibt reines ASCII (Kommentare ohne Umlaute), weil $readmemh-Leser
der Werkzeuge sie lesen; die Erklärung steht hier. Typ 14 (NG_SOND, Plan §1.1) kommt erst mit C4 und fehlt hier.
Die Prüfungen in pruefe() brechen ab, wenn symtab_ng2 nicht mehr die erwartete Gestalt hat oder die neue Tafel von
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
import gen_roms as G                                     # noqa: E402

T_NG_TON = 13                                            # Plan §1.1 (frei waren 13 … 15, hnap_symtab.v:7-8)
ART_DATEN = G2.ART_DATEN                                 # 0
NAME = 'symtab_ng3.hex'
DESC = ('Symboltabelle ng3 (HNAP-NG Stufe C, C2): Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
        '[11:8] type (11 NG_REF/SREF, 12 NG_DATA/SE, 13 NG_TON, sonst wie v1) [7:6] slot (Typ 13: 0 = T1, 1 = T2) '
        '[5] pilot [4] pn_reset [3] first_of_slot [2] last_of_slot [1:0] art; '
        'UL/UL-SF0 14 = T1 0xD0C, 30 = T2 0xD4C, sonst = symtab_ng2')
# Tonsymbole: UL-Symbol -> (slot = Nummer des Tonsymbols, Wort aus symtab_ng2, neues Wort laut Naht)
TON = {14: (0, 0x000, 0xD0C), 30: (1, 0x83C, 0xD4C)}   # c2_naht.md §1 Nr. 2
UL_TAFELN = (2, 3)                                       # UL, UL-SF0


def gen_symtab_ng3():
    ng2 = G2.gen_symtab_ng2()                            # prüft sich selbst (gen_symtab_ng2.pruefe)
    ng3 = list(ng2)
    for t in UL_TAFELN:
        for sym, (slot, _, _) in TON.items():
            ng3[t * 64 + sym] = G2.wort(T_NG_TON, slot, 0, 0, 1, 1, ART_DATEN)
    pruefe(ng2, ng3)
    return ng3


def pruefe(ng2, ng3):
    """Gestalt der Tafel gegen einbau_plan_c.md §1.1 und c2_naht.md §1 Nr. 2, §0 Nr. 7."""
    assert len(ng2) == len(ng3) == 256
    # Ausgangslage in symtab_ng2: UL 14 leer, UL 30/32 ULCTRL 0/1, UL 29/31 leer - in UL und UL-SF0
    for t in UL_TAFELN:
        for sym, (_, alt, _) in TON.items():
            assert ng2[t * 64 + sym] == alt, (t, sym, hex(ng2[t * 64 + sym]))
        assert G1.feld(ng2[t * 64 + 14])['typ'] == G.T_LEER and G1.feld(ng2[t * 64 + 30])['typ'] == G.T_ULCTRL
        assert ng2[t * 64 + 32] == 0x87C and G1.feld(ng2[t * 64 + 32])['typ'] == G.T_ULCTRL
        assert ng2[t * 64 + 29] == 0 and ng2[t * 64 + 31] == 0
    geaendert = 0
    for a in range(256):
        t, sym = divmod(a, 64)
        f = G2.feld(ng3[a])
        assert ng3[a] >> 12 == 0, a
        if t in UL_TAFELN and sym in TON:
            slot, _, neu = TON[sym]
            assert (f['typ'], f['slot'], f['pilot'], f['pn'], f['first'], f['last'], f['art']) == \
                (T_NG_TON, slot, 0, 0, 1, 1, ART_DATEN), (t, sym, f)
            assert ng3[a] == neu, (t, sym, hex(ng3[a]))
            geaendert += 1
        else:
            assert ng3[a] == ng2[a], (t, sym)
            assert f['typ'] != T_NG_TON, (t, sym)
    assert geaendert == 4
    # je UL-Unterrahmen genau zwei Tonsymbole: T1 (slot 0) vor T2 (slot 1); T1 liegt zwischen U0 (0 … 13) und U1
    # (15 … 28), T2 zwischen den leeren Symbolen 29 und 31; DL-Tafeln unverändert
    for t in UL_TAFELN:
        e = [G2.feld(ng3[t * 64 + s]) for s in range(64)]
        ton = [s for s in range(64) if e[s]['typ'] == T_NG_TON]
        assert ton == [14, 30] and [e[s]['slot'] for s in ton] == [0, 1], ton
        assert e[13]['last'] == 1 and e[15]['first'] == 1 and e[13]['slot'] == 0 and e[15]['slot'] == 1
        assert G1.feld(ng3[t * 64 + 32])['typ'] == G.T_ULCTRL
    for t in (0, 1):
        assert ng3[t * 64:(t + 1) * 64] == ng2[t * 64:(t + 1) * 64]


def schreibe(outdir, words):
    os.makedirs(outdir, exist_ok=True)
    pfad = os.path.join(outdir, NAME)
    with open(pfad, 'w', newline='\n') as f:
        f.write('// %s - erzeugt von tools/gen_symtab_ng3.py (HNAP-NG Stufe C, C2); nicht von Hand aendern\n' % NAME)
        f.write('// %s\n' % DESC)
        f.write('// WIDTH=12 DEPTH=%d\n' % len(words))
        for w in words:
            f.write('%03x\n' % w)
    return pfad


def lies(pfad):
    with open(pfad) as f:
        return [int(z.split('//')[0].strip(), 16) for z in f if z.split('//')[0].strip()]


def kopfdatei(hexpfad, hpfad):
    """C-Tafel über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (Name hnap_symtab_ng3 aus dem Dateinamen)"""
    werkzeug = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sw', 'tools',
                                             'gen_symtab_h.py'))
    subprocess.check_call([sys.executable, werkzeug, hexpfad, hpfad, 'tools/gen_symtab_ng3.py (symtab_ng3.hex)'])


def main():
    ap = argparse.ArgumentParser(description='Symboltafel symtab_ng3 (HNAP-NG Stufe C, C2)')
    ap.add_argument('-o', '--outdir')
    ap.add_argument('--pruefe', metavar='HEXDATEI')
    ap.add_argument('--h', metavar='DATEI.h', help='C-Tafel (sw/gen/symtab_ng3.h) schreiben bzw. mit --pruefe vergleichen')
    a = ap.parse_args()
    w = gen_symtab_ng3()
    if a.pruefe:
        ok = lies(a.pruefe) == w
        print('gen_symtab_ng3: %s %s' % (a.pruefe, 'gleich dem Generator' if ok else 'WEICHT AB'))
        if a.h:
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                hx = schreibe(d, w)
                hh = os.path.join(d, 'symtab_ng3.h')
                kopfdatei(hx, hh)
                g = open(hh).read() == open(a.h).read()
            print('gen_symtab_ng3: %s %s' % (a.h, 'gleich dem Generator' if g else 'WEICHT AB'))
            ok &= g
        return 0 if ok else 1
    if not a.outdir:
        ap.error('-o AUSGABEVERZEICHNIS oder --pruefe HEXDATEI angeben')
    pfad = schreibe(os.path.normpath(a.outdir), w)
    print('gen_symtab_ng3: %s' % pfad)
    if a.h:
        kopfdatei(pfad, a.h)
        print('gen_symtab_ng3: %s' % a.h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
