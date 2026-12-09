#!/usr/bin/env python3
"""gen_readmem_tb.py - erzeugt aus roms.meta eine Testbench, die jede ROM-Datei mit $readmemh in ein
Speicherfeld der deklarierten Breite/Tiefe laedt und mit $writememh wieder ausgibt (Ladbarkeitsprobe).

  gen_readmem_tb.py <romdir> <ausgabe.v> <rueckleseverzeichnis>
  gen_readmem_tb.py --cmp <romdir> <rueckleseverzeichnis>     Wortvergleich Original gegen Ruecklesung
"""
import sys, os


def meta(romdir):
    out = []
    for l in open(os.path.join(romdir, 'roms.meta')):
        t = l.split()
        if not t:
            continue
        kv = dict(x.split('=') for x in t[1:])
        out.append((t[0], int(kv['WIDTH']), int(kv['DEPTH'])))
    return out


def words(path):
    """Datenworte einer $readmemh/$writememh-Datei; x/z-Stellen (nicht geladen) bleiben als Text erhalten."""
    out = []
    for l in open(path):
        l = l.split('//')[0].strip()
        if l:
            out.append(l.lower().lstrip('0') or '0')
    return out


def main(a):
    if len(a) == 4 and a[1] == '--cmp':
        bad = 0
        n = 0
        for name, width, depth in meta(a[2]):
            src = words(os.path.join(a[2], name))
            rb = words(os.path.join(a[3], name))
            n += len(src)
            if len(src) != depth or src != rb:
                bad += 1
                print('readmem: %s weicht ab (Original %d Worte, Ruecklesung %d, Soll %d)' % (name, len(src), len(rb), depth))
        print('readmem: %d Dateien, %d Worte, %d Dateien mit Abweichung' % (len(meta(a[2])), n, bad))
        return 1 if bad else 0
    if len(a) != 4:
        sys.stderr.write(__doc__)
        return 2
    romdir, out, rb = a[1], a[2], a[3]
    v = ['// automatisch erzeugt von gen_readmem_tb.py - Ladbarkeitsprobe der ROM-Dateien (AP-01)',
         '`timescale 1ns/1ps', 'module tb_ap01_readmem;']
    for i, (name, width, depth) in enumerate(meta(romdir)):
        v.append('    reg [%d:0] m%d [0:%d];' % (width - 1, i, depth - 1))
    v.append('    initial begin')
    for i, (name, width, depth) in enumerate(meta(romdir)):
        v.append('        $readmemh("%s", m%d);' % (os.path.join(romdir, name), i))
        v.append('        $writememh("%s", m%d);' % (os.path.join(rb, name), i))
    v += ['        $finish;', '    end', 'endmodule', '']
    open(out, 'w').write('\n'.join(v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
