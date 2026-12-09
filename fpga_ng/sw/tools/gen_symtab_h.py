#!/usr/bin/env python3
"""gen_symtab_h.py - erzeugt sw/gen/<name>.h aus einer Symboltabelle <name>.hex (AP-50; HNAP-NG: symtab_ng1)

Aufruf: gen_symtab_h.py <name.hex> <ausgabe.h> [quelle]
Name der Tafel = Dateiname der EINGABE ohne .hex (symtab_v1 -> hnap_symtab_v1, symtab_ng1 -> hnap_symtab_ng1), damit
der Inhalt nicht vom Namen der Ausgabedatei abhängt (tb/ap50 erzeugt nach build/symtab_chk.h und vergleicht);
quelle steht im Kopfkommentar (Vorgabe rtl/rom/<name>.hex, damit symtab_v1.h bytegleich bleibt).
Die Software schreibt diese Tabelle beim Start ins SYMTAB-Fenster (ARCH §5.3, §8.1; PLAN AP-50 [Stufe 1]:
"SYMTAB nur bei tb_run = 0 schreiben und nach einem Soft-Reset nicht als Vorgabe voraussetzen").
"""
import os
import re
import sys


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit('Aufruf: gen_symtab_h.py <name.hex> <name.h> [quelle]')
    src, dst = sys.argv[1:3]
    name = os.path.basename(src)
    if not name.endswith('.hex') or not re.fullmatch(r'[a-z][a-z0-9_]*', name[:-4]):
        sys.exit('%s: Name <bezeichner>.hex erwartet' % src)
    name = name[:-4]
    quelle = sys.argv[3] if len(sys.argv) == 4 else 'rtl/rom/%s.hex' % name
    vals = []
    with open(src) as f:
        for line in f:
            s = line.split('//')[0].strip()
            if s:
                vals.append(int(s, 16))
    if len(vals) != 256 or any(v >> 12 for v in vals):
        sys.exit('%s: 256 Eintraege zu 12 bit erwartet, gelesen %d' % (src, len(vals)))
    guard = 'HNAP_%s_H' % name.upper()
    o = ['/* %s.h - ERZEUGT von sw/tools/gen_symtab_h.py aus %s - nicht von Hand aendern' % (name, quelle),
         ' * Adresse = T*64 + sym, T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0 (ARCH §5.3) */',
         '#ifndef %s' % guard, '#define %s' % guard, '#include <stdint.h>',
         'static const uint16_t hnap_%s[256] = {' % name]
    for i in range(0, 256, 16):
        o.append('    ' + ', '.join('0x%03X' % v for v in vals[i:i + 16]) + ',')
    o += ['};', '#endif', '']
    with open(dst, 'w') as f:
        f.write('\n'.join(o))


if __name__ == '__main__':
    main()
