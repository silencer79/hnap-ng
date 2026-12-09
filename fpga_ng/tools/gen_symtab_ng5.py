#!/usr/bin/env python3
"""
gen_symtab_ng5.py - Symboltafel symtab_ng5 von HNAP-NG Stufe C, Meilenstein C4 (ng/fpga/einbau_plan_c.md §1.1 Zeile
UL 32, §5.4 Zeile C4.3; Naht ng/fpga/c4_naht.md §0 Nr. 9, §1 Nr. 2 und 3, §2.1, §2.2)

  python3 tools/gen_symtab_ng5.py -o AUSGABEVERZEICHNIS [--h DATEI.h]     Tafel schreiben (und die C-Kopfdatei)
  python3 tools/gen_symtab_ng5.py --pruefe HEXDATEI [--h DATEI.h]          vorhandene Dateien gegen den Generator
  python3 tools/gen_symtab_ng5.py --tabelle                                die 2 geänderten Worte als Liste

Schreibt symtab_ng5.hex im Format von symtab_ng4.hex (Kopfzeilen "//", ein 12-bit-Wort je Zeile, 3 Hexstellen). Ziel
der RTL-Fassung ist ng/rtl/rom/ (die Software lädt die Tafel beim Start ins SYMTAB-Fenster, und zwar nur mit
Sondierung, sonst symtab_ng4; c4_naht.md §9 „Start“). SYMTAB_FILE der Module bleibt symtab_ng4.hex (c4_naht.md §1 Nr.
3). Mit --h entsteht zusätzlich die C-Tafel hnap_symtab_ng5[256] über das vorhandene Werkzeug sw/tools/gen_symtab_h.py
(unverändert aufgerufen, Format wie sw/gen/symtab_ng4.h); C4.13 gibt sie mit pl_symtab_ng5() heraus (c4_naht.md §9).
Ein Ausgabeverzeichnis muss angegeben werden (kein stilles Schreiben in einen fremden Baum). Muster:
tools/gen_symtab_ng4.py.
Mit --pruefe wird zusätzlich eine symtab_ng4.hex im selben Verzeichnis wie HEXDATEI (falls vorhanden) gegen
gen_symtab_ng4 verglichen: die beiden Tafeln eines ROM-Ordners passen dann zueinander.

Herleitung aus symtab_ng4 (gen_symtab_ng4.gen_symtab_ng4, unverändert importiert; prüft sich selbst und symtab_ng3,
symtab_ng2, symtab_ng1): geändert werden genau 2 Worte (c4_naht.md §2.1, F). T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0;
Adresse T*64 + sym.
  Adr  Tafel    Symbol  alt (symtab_ng4)  neu     Bedeutung
  160  UL       32      0x000 (LEER)      0xE0C   Sondierung: Typ 14 NG_SOND, slot 0, pilot 0, pn_reset 0, first,
  224  UL-SF0   32      0x000 (LEER)      0xE0C   last, Art 0 (Plan §1.1: „Referenz allein, ein UE je Unterrahmen“)
  Wortformat (hnap_symtab.v:9): [11:8] Typ, [7:6] slot, [5] pilot, [4] pn_reset, [3] first, [2] last, [1:0] Art.
  0xE0C = (14 << 8) | (1 << 3) | (1 << 2).
Unverändert bleiben (c4_naht.md §2.1): UL 31 und 33 LEER (Umschaltzeit), T2 in UL 30 (0xD4C), die Referenz von U2 in
UL 34 (0xB88), das RA-Fenster in UL-SF0 49 … 58 (UL 32 liegt davor), alle DL-Tafeln und alle übrigen Worte.
Der Generator bricht ab (AssertionError, auch mit python3 -O), wenn symtab_ng4 an den zwei Stellen nicht 0x000 hat.
ENTSCHEIDUNG (wie gen_symtab_ng2 … ng4): Die Tafeldatei bleibt reines ASCII (Kommentare ohne Umlaute), weil
$readmemh-Leser der Werkzeuge sie lesen; die Erklärung steht hier.
ENTSCHEIDUNG (F, C4.3): symtab_ng5 ist symtab_ng4 mit Sondierung. Alles, was die Modelle und das RTL an symtab_ng4
knüpfen (Tontafel 4 und Ringregel 2 nach C3.25, sw_en = 1, Formen 2/3, Systemblock, Anfrage), gilt mit symtab_ng5
unverändert; ein Modell, das die Tafel am Namen unterscheidet (rahmen_fest: tafel = "ng4"), behandelt "ng5" wie "ng4"
und fügt nur Typ 14 hinzu (C4.5). Typ 14 ist in der BS-Sendetafel LEER (c4_naht.md §5.1) und am UE im Empfang ohne
Wirkung (§4.3); einen Unterschied zwischen BS und UE macht die Tafel nicht.
Die Prüfungen in pruefe() brechen ab, wenn symtab_ng4 nicht die Werte der Spalte "alt" hat oder die neue Tafel von
dieser Beschreibung abweicht.
Python: gen_symtab_ng5() -> 256 Worte, aenderungen() -> {(T, sym): (alt, neu)}, T_NG_SOND = 14, SOND_SYM = 32.
"""
import argparse
import os
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_symtab_ng2 as G2                              # noqa: E402  (nur gelesen, keine Änderung)
import gen_symtab_ng4 as G4                              # noqa: E402  (nur gelesen, keine Änderung)
import gen_roms as G                                     # noqa: E402

T_NG_REF, T_NG_DATA, T_NG_TON = G4.T_NG_REF, G4.T_NG_DATA, G4.T_NG_TON      # 11, 12, 13
T_NG_SOND = 14                                           # Plan §1.1 (frei waren 13 … 15, hnap_symtab.v:7-8)
ART_DATEN = G4.ART_DATEN                                 # 0
NAME = 'symtab_ng5.hex'
DESC = ('Symboltabelle ng5 (HNAP-NG Stufe C, C4): Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0; '
        '[11:8] type (11 NG_REF/SREF/Blockreferenz, 12 NG_DATA/SE/Blocksymbol, 13 NG_TON, 14 NG_SOND, sonst wie v1) '
        '[7:6] slot [5] pilot [4] pn_reset [3] first_of_slot [2] last_of_slot [1:0] art (0 Datenschlitz, '
        '1 Steuerbereich, 2 Systemblock, 3 Zugriff); gegen symtab_ng4 2 Worte: UL/UL-SF0 32 = 0xE0C '
        '(Sondierung: Typ 14, slot 0, first, last, Art 0)')
SOND_SYM = 32                                            # UL 32 (Plan §1.1, c4_naht.md §2.1)
SOND_ALT, SOND_NEU = 0x000, 0xE0C                        # c4_naht.md §2.1 Tabelle
DL_TAFELN, UL_TAFELN = G4.DL_TAFELN, G4.UL_TAFELN       # (0, 1), (2, 3)
RA_FENSTER = 48                                          # UL-SF0: das RA-Fenster beginnt bei 48 (c4_naht.md §2.1)


def _pruef(bed, text):
    """Abbruch, der auch unter python3 -O wirkt"""
    if not bed:
        raise AssertionError(text)


def aenderungen():
    """{(Tafel T, Symbol): (Wort in symtab_ng4, neues Wort)} - die 2 Worte der Naht §2.1, hier ausgeschrieben; die
    neuen Worte bildet gen_symtab_ng5() aus den Feldern, pruefe() vergleicht beides"""
    return {(t, SOND_SYM): (SOND_ALT, SOND_NEU) for t in UL_TAFELN}


def gen_symtab_ng5():
    ng4 = G4.gen_symtab_ng4()                            # prüft sich selbst (gen_symtab_ng4.pruefe)
    for t in UL_TAFELN:                                  # Ausgangslage, vor jeder Änderung (Plan §5.4 Zeile C4.3)
        _pruef(ng4[t * 64 + SOND_SYM] == SOND_ALT,
               'gen_symtab_ng5: symtab_ng4 Tafel %d Symbol %d ist 0x%03X, erwartet 0x%03X (LEER) - Abbruch'
               % (t, SOND_SYM, ng4[t * 64 + SOND_SYM], SOND_ALT))
    ng5 = list(ng4)
    for t in UL_TAFELN:                                  # Sondierung: ein Referenzsymbol, Kanal aus einem Symbol
        ng5[t * 64 + SOND_SYM] = G2.wort(T_NG_SOND, 0, 0, 0, 1, 1, ART_DATEN)
    pruefe(ng4, ng5)
    return ng5


def pruefe(ng4, ng5):
    """Gestalt der Tafel gegen c4_naht.md §2.1 (2 Worte, alte und neue Werte) und §2.2 (Lage der Sondierung)."""
    _pruef(len(ng4) == len(ng5) == 256, 'Tafellänge')
    aend = aenderungen()
    _pruef(len(aend) == 2, 'Zahl der Änderungen')
    # Ausgangslage: symtab_ng4 hat an den 2 Stellen 0x000
    for (t, sym), (alt, _) in aend.items():
        _pruef(ng4[t * 64 + sym] == alt, 'symtab_ng4 Tafel %d Symbol %d: 0x%03X statt 0x%03X'
               % (t, sym, ng4[t * 64 + sym], alt))
    geaendert = 0
    for a in range(256):
        t, sym = divmod(a, 64)
        _pruef(ng5[a] >> 12 == 0, 'Wort %d breiter als 12 bit' % a)
        if (t, sym) in aend:
            _pruef(ng5[a] == aend[(t, sym)][1] and ng5[a] != ng4[a], 'Tafel %d Symbol %d: 0x%03X' % (t, sym, ng5[a]))
            geaendert += 1
        else:
            _pruef(ng5[a] == ng4[a], 'Tafel %d Symbol %d weicht von symtab_ng4 ab' % (t, sym))
    _pruef(geaendert == 2 and sum(1 for a in range(256) if ng5[a] != ng4[a]) == 2, 'genau 2 Worte geändert')
    e = [[G2.feld(ng5[t * 64 + s]) for s in range(64)] for t in range(4)]
    # Typ 14 genau in UL 32 und UL-SF0 32, mit den Feldern der Naht §2.1: slot 0, pilot 0, pn 0, first, last, Art 0
    stellen = [(t, s) for t in range(4) for s in range(64) if e[t][s]['typ'] == T_NG_SOND]
    _pruef(stellen == [(t, SOND_SYM) for t in UL_TAFELN], 'Typ 14 an %s' % stellen)
    for t in UL_TAFELN:
        f = e[t][SOND_SYM]
        _pruef((f['typ'], f['slot'], f['pilot'], f['pn'], f['first'], f['last'], f['art']) ==
               (T_NG_SOND, 0, 0, 0, 1, 1, ART_DATEN), 'Felder Tafel %d Symbol 32: %s' % (t, f))
        _pruef(ng5[t * 64 + SOND_SYM] == ((14 << 8) | (1 << 3) | (1 << 2)) and SOND_NEU == 0xE0C, 'Wort 0xE0C')
        # Nachbarn (Naht §2.1, Plan §1.1): UL 31 und 33 LEER (Umschaltzeit), T2 in UL 30, Referenz von U2 in UL 34
        _pruef(ng5[t * 64 + 31] == 0x000 and ng5[t * 64 + 33] == 0x000, 'UL 31/33 nicht LEER (Tafel %d)' % t)
        _pruef(e[t][31]['typ'] == G.T_LEER and e[t][33]['typ'] == G.T_LEER, 'UL 31/33 Typ')
        _pruef(ng5[t * 64 + 30] == 0xD4C and e[t][30]['typ'] == T_NG_TON and e[t][30]['slot'] == 1, 'T2 in UL 30')
        _pruef(ng5[t * 64 + 34] == 0xB88 and e[t][34]['typ'] == T_NG_REF and e[t][34]['slot'] == 2
               and e[t][34]['first'] == 1, 'Referenz U2 in UL 34')
        _pruef(e[t][28]['last'] == 1 and e[t][28]['slot'] == 1, 'U1 endet in UL 28')
    # UL-SF0: die Sondierung liegt vor dem RA-Fenster (ab 48), das Fenster ist unverändert (PTT_MARK 49, Präambeln
    # 50 … 52, Anfrage 53 … 57, PTT_MARK mit last 58)
    _pruef(SOND_SYM < RA_FENSTER, 'Sondierung vor dem RA-Fenster')
    _pruef(ng5[3 * 64 + 48:3 * 64 + 59] == [0x000, 0xA28, 0x410, 0x500, 0x600, 0xB0B, 0xC03, 0xC03, 0xC03, 0xC07, 0xA04],
           'RA-Fenster UL-SF0 48 … 58')
    # DL-Tafeln unverändert und ohne Typ 14
    for t in DL_TAFELN:
        _pruef(ng5[t * 64:(t + 1) * 64] == ng4[t * 64:(t + 1) * 64], 'DL-Tafel %d geändert' % t)


def schreibe(outdir, words):
    os.makedirs(outdir, exist_ok=True)
    pfad = os.path.join(outdir, NAME)
    with open(pfad, 'w', newline='\n') as f:
        f.write('// %s - erzeugt von tools/gen_symtab_ng5.py (HNAP-NG Stufe C, C4); nicht von Hand aendern\n' % NAME)
        f.write('// %s\n' % DESC)
        f.write('// WIDTH=12 DEPTH=%d\n' % len(words))
        for w in words:
            f.write('%03x\n' % w)
    return pfad


def lies(pfad):
    with open(pfad) as f:
        return [int(z.split('//')[0].strip(), 16) for z in f if z.split('//')[0].strip()]


def kopfdatei(hexpfad, hpfad):
    """C-Tafel über das vorhandene Werkzeug sw/tools/gen_symtab_h.py (Name hnap_symtab_ng5 aus dem Dateinamen)"""
    werkzeug = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sw', 'tools',
                                             'gen_symtab_h.py'))
    subprocess.check_call([sys.executable, werkzeug, hexpfad, hpfad, 'tools/gen_symtab_ng5.py (symtab_ng5.hex)'])


def tabelle(w):
    """die 2 geänderten Worte: Adresse, Tafel, Symbol, alt, neu"""
    tn = ('DL', 'DL-SF0', 'UL', 'UL-SF0')
    aus = []
    for (t, sym), (alt, neu) in sorted(aenderungen().items()):
        _pruef(w[t * 64 + sym] == neu, 'Tabelle')
        aus.append('%3d  %-6s %2d  0x%03X -> 0x%03X' % (t * 64 + sym, tn[t], sym, alt, neu))
    return aus


def main():
    ap = argparse.ArgumentParser(description='Symboltafel symtab_ng5 (HNAP-NG Stufe C, C4)')
    ap.add_argument('-o', '--outdir')
    ap.add_argument('--pruefe', metavar='HEXDATEI')
    ap.add_argument('--h', metavar='DATEI.h', help='C-Tafel (sw/gen/symtab_ng5.h) schreiben bzw. mit --pruefe vergleichen')
    ap.add_argument('--tabelle', action='store_true', help='die 2 gegen symtab_ng4 geänderten Worte ausgeben')
    a = ap.parse_args()
    w = gen_symtab_ng5()
    if a.tabelle:
        print('Adr  Tafel  Sym  alt (symtab_ng4) -> neu (symtab_ng5)')
        print('\n'.join(tabelle(w)))
        return 0
    if a.pruefe:
        ok = os.path.exists(a.pruefe) and lies(a.pruefe) == w
        print('gen_symtab_ng5: %s %s' % (a.pruefe, 'gleich dem Generator' if ok else 'WEICHT AB'))
        ng4_pfad = os.path.join(os.path.dirname(os.path.abspath(a.pruefe)), G4.NAME)
        if os.path.exists(ng4_pfad):
            g4 = lies(ng4_pfad) == G4.gen_symtab_ng4()
            print('gen_symtab_ng5: %s %s' % (ng4_pfad, 'gleich gen_symtab_ng4' if g4 else 'WEICHT von gen_symtab_ng4 AB'))
            ok &= g4
        if a.h:
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                hx = schreibe(d, w)
                hh = os.path.join(d, 'symtab_ng5.h')
                kopfdatei(hx, hh)
                g = os.path.exists(a.h) and open(hh).read() == open(a.h).read()
            print('gen_symtab_ng5: %s %s' % (a.h, 'gleich dem Generator' if g else 'WEICHT AB'))
            ok &= g
        return 0 if ok else 1
    if not a.outdir:
        ap.error('-o AUSGABEVERZEICHNIS, --pruefe HEXDATEI oder --tabelle angeben')
    pfad = schreibe(os.path.normpath(a.outdir), w)
    print('gen_symtab_ng5: %s' % pfad)
    if a.h:
        kopfdatei(pfad, a.h)
        print('gen_symtab_ng5: %s' % a.h)
    return 0


if __name__ == '__main__':
    sys.exit(main())
