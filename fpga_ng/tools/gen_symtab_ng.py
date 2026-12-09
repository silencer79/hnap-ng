#!/usr/bin/env python3
"""
gen_symtab_ng.py - Symboltabelle symtab_ng1 von HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.1-§1.3)

  python3 tools/gen_symtab_ng.py -o AUSGABEVERZEICHNIS

Schreibt symtab_ng1.hex im Format von tools/gen_roms.py (Kopfzeilen "//", ein 12-bit-Wort je Zeile, 3 Hexstellen).
Ziel der RTL-Fassung ist ng/rtl/rom/ (INIT_FILE von hnap_symtab in ng_core); die Software erzeugt daraus mit
sw/tools/gen_symtab_h.py ihre Tafel sw/gen/symtab_ng1.h (Start: SYMTAB-Fenster schreiben und prüfen, ARCH §9 F10).
Ein Ausgabeverzeichnis muss angegeben werden (kein stilles Schreiben in einen fremden Baum).

Herleitung aus der Tabelle v1.0.0 (gen_roms.gen_symtab, unverändert importiert):
  - jedes Datenschlitz-Symbol (Typ DATA) wird zum NG-Symbol: das erste Symbol des Schlitzes (first_of_slot)
    wird NG_REF (Typ 11), die 13 folgenden NG_DATA (Typ 12); slot, first_of_slot und last_of_slot bleiben,
    pilot = pn_reset = 0 (NG-Symbole tragen eigene Piloten aus fester Tafel und verbrauchen die alte Pilot-PN
    nicht, einbau_plan.md §5 Nr. 5)
  - alles andere bleibt bitgleich: DLCTRL, reines Pilotsymbol 3+15s, DL-SF0 48...63 (Slot 3 frei, Sync-Block),
    ULCTRL 30/32, RA-Block UL-SF0 49...54, Schutz- und Leersymbole
Ergebnis: DL und DL-SF0 4+15s NG_REF, 5+15s ... 17+15s NG_DATA (DL-SF0 nur Slot 0-2); UL und UL-SF0
15s(+4 für s >= 2) NG_REF, die 13 Folgesymbole NG_DATA (UL-SF0 nur Slot 0-2).
Die Prüfungen unten brechen ab, wenn v1 nicht mehr die erwartete Gestalt hat.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_roms as G                                     # noqa: E402  (nur gelesen, keine Änderung)

T_NG_REF, T_NG_DATA = 11, 12                             # hnap_symtab.v:7-8 (Typen 11-15 frei), einbau_plan.md §1.2
NAME = 'symtab_ng1.hex'
DESC = ('Symboltabelle ng1 (HNAP-NG Stufe A): Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
        '[11:8] type (11 NG_REF, 12 NG_DATA, sonst wie v1) [7:6] slot [5] pilot [4] pn_reset [3] first_of_slot '
        '[2] last_of_slot [1:0] 0')


def feld(w):
    return {'typ': (w >> 8) & 15, 'slot': (w >> 6) & 3, 'pilot': (w >> 5) & 1, 'pn': (w >> 4) & 1,
            'first': (w >> 3) & 1, 'last': (w >> 2) & 1}


def gen_symtab_ng1():
    v1 = G.gen_symtab()
    assert len(v1) == 256
    ng = []
    for w in v1:
        f = feld(w)
        if f['typ'] != G.T_DATA:
            ng.append(w)
            continue
        typ = T_NG_REF if f['first'] else T_NG_DATA
        ng.append(G.symtab_word(typ, f['slot'], 0, 0, f['first'], f['last']))
    pruefe(v1, ng)
    return ng


def pruefe(v1, ng):
    """Gestalt der Tabelle gegen einbau_plan.md §1.3 und ARCH §5.1."""
    L, B = G.SLOT_LEN, G.SLOT_LEN + G.SLOT_GUARD                 # 14, 15
    soll = {}                                                    # (T, sym) -> (typ, slot, first, last)
    for t in (0, 1):                                             # DL, DL-SF0
        for s in range(G.NUM_SLOT if t == 0 else G.NUM_SLOT - 1):
            b = G.DLCTRL_LEN + G.SLOT_GUARD + s * B + 1          # 4 + 15 s
            for m in range(L):
                soll[(t, b + m)] = (T_NG_REF if m == 0 else T_NG_DATA, s, int(m == 0), int(m == L - 1))
    for t in (2, 3):                                             # UL, UL-SF0
        for s in range(G.NUM_SLOT if t == 2 else G.NUM_SLOT - 1):
            b = s * B + (4 if s >= 2 else 0)                     # 15 s (+4 für s >= 2)
            for m in range(L):
                soll[(t, b + m)] = (T_NG_REF if m == 0 else T_NG_DATA, s, int(m == 0), int(m == L - 1))
    assert len(soll) == 2 * (4 + 3) * L                          # 196 NG-Einträge
    for a in range(256):
        t, sym = divmod(a, 64)
        f = feld(ng[a])
        if (t, sym) in soll:
            typ, slot, first, last = soll[(t, sym)]
            assert feld(v1[a])['typ'] == G.T_DATA, (t, sym)
            assert (f['typ'], f['slot'], f['first'], f['last'], f['pilot'], f['pn']) == (typ, slot, first, last, 0, 0), (t, sym, f)
        else:
            assert ng[a] == v1[a], (t, sym)
            assert f['typ'] not in (G.T_DATA, T_NG_REF, T_NG_DATA), (t, sym)
        assert ng[a] >> 12 == 0 and ng[a] & 3 == 0


def schreibe(outdir, words):
    os.makedirs(outdir, exist_ok=True)
    pfad = os.path.join(outdir, NAME)
    with open(pfad, 'w', newline='\n') as f:
        f.write('// %s - erzeugt von tools/gen_symtab_ng.py (HNAP-NG Stufe A); nicht von Hand aendern\n' % NAME)
        f.write('// %s\n' % DESC)
        f.write('// WIDTH=12 DEPTH=%d\n' % len(words))
        for w in words:
            f.write('%03x\n' % w)
    return pfad


def main():
    ap = argparse.ArgumentParser(description='Symboltabelle symtab_ng1 (HNAP-NG Stufe A)')
    ap.add_argument('-o', '--outdir', required=True)
    a = ap.parse_args()
    pfad = schreibe(os.path.normpath(a.outdir), gen_symtab_ng1())
    print('gen_symtab_ng: %s' % pfad)
    return 0


if __name__ == '__main__':
    sys.exit(main())
