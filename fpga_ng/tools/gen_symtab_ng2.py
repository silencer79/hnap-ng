#!/usr/bin/env python3
"""
gen_symtab_ng2.py - Symboltafel symtab_ng2 von HNAP-NG Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §1.1,
Naht ng/fpga/c1_naht.md §1 Nr. 2)

  python3 tools/gen_symtab_ng2.py -o AUSGABEVERZEICHNIS [--h DATEI.h]     Tafel schreiben (und die C-Kopfdatei)
  python3 tools/gen_symtab_ng2.py --pruefe HEXDATEI [--h DATEI.h]          vorhandene Dateien gegen den Generator

Schreibt symtab_ng2.hex im Format von symtab_ng1.hex (Kopfzeilen "//", ein 12-bit-Wort je Zeile, 3 Hexstellen).
Ziel der RTL-Fassung ist ng/rtl/rom/ (INIT_FILE von hnap_symtab, wenn das PL mit sw_en = 1 laufen soll; die Software
lädt die Tafel beim Start ins SYMTAB-Fenster, fpga_ng/sw/pl_common.c). Mit --h entsteht zusätzlich die C-Tafel
hnap_symtab_ng2[256] über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (unverändert aufgerufen, Format wie
sw/gen/symtab_ng1.h). Ein Ausgabeverzeichnis muss angegeben werden (kein stilles Schreiben in einen fremden Baum).

Herleitung aus symtab_ng1 (gen_symtab_ng.gen_symtab_ng1, unverändert importiert): geändert werden nur die Symbole
0 … 3 von DL und DL-SF0 (Tafeln T = 0 und 1), alle anderen 248 Worte bleiben bitgleich – insbesondere UL 30/32
(ULCTRL, in C1 bei sw_en = 1 nie zugeteilt), die alten Pilotsymbole DL 18/33/48 (bis C3) und der Sync-Block von
DL-SF0; Systemblock (C3) und Töne (C2) fehlen noch.
  Wortformat (hnap_symtab.v:9): [11:8] Typ, [7:6] slot, [5] pilot, [4] pn_reset, [3] first, [2] last,
  [1:0] Art (neu, bisher 0): 0 Datenschlitz, 1 Steuerbereich, 2 Systemblock, 3 Zugriff (Plan §1.1).
  DL 0  SE0   Typ 12, slot 0, first, Art 1   0xC09
  DL 1  SE1   Typ 12, slot 1, Art 1          0xC41
  DL 2  SREF  Typ 11, slot 0, Art 1          0xB01   (die BS sendet sie immer)
  DL 3  SE2   Typ 12, slot 2, last, Art 1    0xC85
  pilot = pn_reset = 0 (NG-Symbole tragen eigene Piloten und verbrauchen die alte Pilot-PN nicht). Das slot-Feld
  der SE ist die Pilotzeile 0, 1, 2 (ng_ofdm_tx, Naht §3) und die Nummer des SE (Lage −2, −1, +1 um die SREF).
  first/last begrenzen den Kanal "Steuerbereich" in ng_tx_ctl (Plan §2.1 Nr. 3: Einträge Art 1 von first bis last).
ENTSCHEIDUNG: Die Tafeldatei bleibt reines ASCII wie alle Dateien in ng/rtl/rom (Kommentare ohne Umlaute), weil
$readmemh-Leser der Werkzeuge sie lesen; die Erklärung steht hier.
Die Prüfungen in pruefe() brechen ab, wenn symtab_ng1 nicht mehr die erwartete Gestalt hat oder die neue Tafel von
dieser Beschreibung abweicht (Muster gen_symtab_ng.py:57-82).
"""
import argparse
import os
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_symtab_ng as G1                               # noqa: E402  (nur gelesen, keine Änderung)
import gen_roms as G                                     # noqa: E402

T_NG_REF, T_NG_DATA = G1.T_NG_REF, G1.T_NG_DATA          # 11, 12
ART_DATEN, ART_STEUER, ART_SYSTEM, ART_ZUGRIFF = 0, 1, 2, 3
NAME = 'symtab_ng2.hex'
DESC = ('Symboltabelle ng2 (HNAP-NG Stufe C, C1): Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
        '[11:8] type (11 NG_REF/SREF, 12 NG_DATA/SE, sonst wie v1) [7:6] slot [5] pilot [4] pn_reset '
        '[3] first_of_slot [2] last_of_slot [1:0] art (0 Datenschlitz, 1 Steuerbereich); '
        'DL/DL-SF0 0..3 = SE0 0xC09, SE1 0xC41, SREF 0xB01, SE2 0xC85, sonst = symtab_ng1')
# Steuerbereich: Symbol -> (Typ, slot, first, last); Art 1, pilot = pn = 0
STEUER = {0: (T_NG_DATA, 0, 1, 0), 1: (T_NG_DATA, 1, 0, 0), 2: (T_NG_REF, 0, 0, 0), 3: (T_NG_DATA, 2, 0, 1)}
STEUER_WORT = {0: 0xC09, 1: 0xC41, 2: 0xB01, 3: 0xC85}  # c1_naht.md §1 Nr. 2


def wort(typ, slot, pilot, pn, first, last, art):
    return G.symtab_word(typ, slot, pilot, pn, first, last) | art


def feld(w):
    f = G1.feld(w)
    f['art'] = w & 3
    return f


def gen_symtab_ng2():
    ng1 = G1.gen_symtab_ng1()                            # prüft sich selbst (gen_symtab_ng.pruefe)
    ng2 = list(ng1)
    for t in (0, 1):                                     # DL, DL-SF0
        for sym, (typ, slot, first, last) in STEUER.items():
            ng2[t * 64 + sym] = wort(typ, slot, 0, 0, first, last, ART_STEUER)
    pruefe(ng1, ng2)
    return ng2


def pruefe(ng1, ng2):
    """Gestalt der Tafel gegen einbau_plan_c.md §1.1 und c1_naht.md §1 Nr. 2."""
    assert len(ng1) == len(ng2) == 256
    # Ausgangslage in symtab_ng1 (Plan §1.1, Spalte "heute"): DL 0/1 DLCTRL, DL 2 LEER, DL 3 NUR_PILOT in DL und DL-SF0
    for t in (0, 1):
        f = [G1.feld(ng1[t * 64 + s]) for s in range(4)]
        assert [x['typ'] for x in f] == [G.T_DLCTRL, G.T_DLCTRL, G.T_LEER, G.T_NUR_PILOT], (t, f)
    geaendert = 0
    for a in range(256):
        t, sym = divmod(a, 64)
        f = feld(ng2[a])
        assert ng2[a] >> 12 == 0, a
        if t in (0, 1) and sym in STEUER:
            typ, slot, first, last = STEUER[sym]
            assert (f['typ'], f['slot'], f['pilot'], f['pn'], f['first'], f['last'], f['art']) == \
                (typ, slot, 0, 0, first, last, ART_STEUER), (t, sym, f)
            assert ng2[a] == STEUER_WORT[sym], (t, sym, hex(ng2[a]))
            geaendert += 1
        else:
            assert ng2[a] == ng1[a], (t, sym)
            assert f['art'] == ART_DATEN, (t, sym)
    assert geaendert == 8
    # UL unverändert: 30/32 bleiben ULCTRL (in C1 nie zugeteilt), die Datenschlitze NG_REF/NG_DATA wie ng1
    for t in (2, 3):
        assert ng2[t * 64:(t + 1) * 64] == ng1[t * 64:(t + 1) * 64]
    assert G1.feld(ng2[2 * 64 + 30])['typ'] == G.T_ULCTRL and G1.feld(ng2[2 * 64 + 32])['typ'] == G.T_ULCTRL
    # alte Pilotsymbole DL 18/33/48 bleiben bis C3 (Plan §1.1), DL 63 LEER
    for sym in (18, 33, 48):
        assert G1.feld(ng2[sym])['typ'] == G.T_NUR_PILOT, sym
    assert G1.feld(ng2[63])['typ'] == G.T_LEER
    # je DL-Unterrahmen genau ein Steuerbereich: eine SREF (Typ 11, Art 1), drei SE mit slot 0, 1, 2
    for t in (0, 1):
        e = [feld(ng2[t * 64 + s]) for s in range(64)]
        art1 = [s for s in range(64) if e[s]['art'] == ART_STEUER]
        assert art1 == [0, 1, 2, 3], art1
        assert sorted(e[s]['slot'] for s in art1 if e[s]['typ'] == T_NG_DATA) == [0, 1, 2]
        assert [s for s in art1 if e[s]['first']] == [0] and [s for s in art1 if e[s]['last']] == [3]


def schreibe(outdir, words):
    os.makedirs(outdir, exist_ok=True)
    pfad = os.path.join(outdir, NAME)
    with open(pfad, 'w', newline='\n') as f:
        f.write('// %s - erzeugt von tools/gen_symtab_ng2.py (HNAP-NG Stufe C, C1); nicht von Hand aendern\n' % NAME)
        f.write('// %s\n' % DESC)
        f.write('// WIDTH=12 DEPTH=%d\n' % len(words))
        for w in words:
            f.write('%03x\n' % w)
    return pfad


def lies(pfad):
    with open(pfad) as f:
        return [int(z.split('//')[0].strip(), 16) for z in f if z.split('//')[0].strip()]


def kopfdatei(hexpfad, hpfad):
    """C-Tafel über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (Name hnap_symtab_ng2 aus dem Dateinamen)"""
    werkzeug = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sw', 'tools',
                                             'gen_symtab_h.py'))
    subprocess.check_call([sys.executable, werkzeug, hexpfad, hpfad, 'tools/gen_symtab_ng2.py (symtab_ng2.hex)'])


def main():
    ap = argparse.ArgumentParser(description='Symboltafel symtab_ng2 (HNAP-NG Stufe C, C1)')
    ap.add_argument('-o', '--outdir')
    ap.add_argument('--pruefe', metavar='HEXDATEI')
    ap.add_argument('--h', metavar='DATEI.h', help='C-Tafel (sw/gen/symtab_ng2.h) schreiben bzw. mit --pruefe vergleichen')
    a = ap.parse_args()
    w = gen_symtab_ng2()
    if a.pruefe:
        ok = lies(a.pruefe) == w
        print('gen_symtab_ng2: %s %s' % (a.pruefe, 'gleich dem Generator' if ok else 'WEICHT AB'))
        if a.h:
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                hx = schreibe(d, w)
                hh = os.path.join(d, 'symtab_ng2.h')
                kopfdatei(hx, hh)
                g = open(hh).read() == open(a.h).read()
            print('gen_symtab_ng2: %s %s' % (a.h, 'gleich dem Generator' if g else 'WEICHT AB'))
            ok &= g
        return 0 if ok else 1
    if not a.outdir:
        ap.error('-o AUSGABEVERZEICHNIS oder --pruefe HEXDATEI angeben')
    pfad = schreibe(os.path.normpath(a.outdir), w)
    print('gen_symtab_ng2: %s' % pfad)
    if a.h:
        kopfdatei(pfad, a.h)
        print('gen_symtab_ng2: %s' % a.h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
