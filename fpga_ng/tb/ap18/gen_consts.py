#!/usr/bin/env python3
"""gen_consts.py - AP-18: Konstanten des Soft-Demappers aus dem Golden-Model (model/hnap_fxp/demap.py).

    gen_consts.py verilog          gibt die drei Funktionen f_th / f_lvl / f_lsq als Verilog-2001-Text aus
                                   (so in rtl/hnap_demap_soft.v eingefuegt; Kontrolle: tb_ap18_const.v)
    gen_consts.py expect <prefix>  schreibt <prefix>_th.hex (3 x 15 Worte s16), <prefix>_lvl.hex (3 x 16 Worte
                                   s22) und <prefix>_lsq.hex (3 x 16 Worte u41) als Sollwerte fuer tb_ap18_const.v;
                                   th und lvl kommen aus tb/apm2/rom_request/*.hex (AP-M2), nur lsq = lvl^2 wird
                                   hier gerechnet (und th/lvl zusaetzlich gegen demap.py verglichen).
Unbenutzte Plaetze: th = 0x7fff (n > 32767 ist nie wahr), lvl = lsq = 0.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import demap, fixed   # noqa: E402

REQ = os.path.join(FPGA, 'tb', 'apm2', 'rom_request')


def read_hex(fn, width):
    out = []
    for line in open(fn):
        line = line.split('//')[0].strip()
        if line:
            v = int(line, 16)
            out.append(v - (1 << width) if v >> (width - 1) else v)
    return out


def tables():
    th, lvl = {}, {}
    for mod, bps in ((1, 4), (2, 6), (3, 8)):
        q = demap.QamDemap(bps, softtab=[[0] * 4] * (1 << bps))
        th[mod] = list(q.th)
        lvl[mod] = list(q.c_of_gray)
    return th, lvl


def cmd_verilog():
    th, lvl = tables()
    o = []
    o.append('    // Schwelle k der Achse (aufsteigend), s16.13: floor(2*(k - (L/2-1))*alpha*8192); unbenutzt = 0x7fff')
    o.append('    function signed [15:0] f_th;')
    o.append('        input [1:0] mod;')
    o.append('        input [3:0] k;')
    o.append('        begin')
    o.append('            case ({mod, k})')
    for mod in (1, 2, 3):
        for k, t in enumerate(th[mod]):
            o.append("                6'h%02x: f_th = 16'sh%s;" % ((mod << 4) | k, fixed.to_hex(t, 16)))
    o.append("                default: f_th = 16'sh7fff;")
    o.append('            endcase')
    o.append('        end')
    o.append('    endfunction')
    o.append('')
    o.append('    // Stufenwert je Gray-Index g der Achse, s22.20: sign*round(|Stufe|*alpha*2^20)')
    o.append('    function signed [21:0] f_lvl;')
    o.append('        input [1:0] mod;')
    o.append('        input [3:0] g;')
    o.append('        begin')
    o.append('            case ({mod, g})')
    for mod in (1, 2, 3):
        for g, c in enumerate(lvl[mod]):
            o.append("                6'h%02x: f_lvl = 22'sh%s;" % ((mod << 4) | g, fixed.to_hex(c, 22)))
    o.append("                default: f_lvl = 22'sh000000;")
    o.append('            endcase')
    o.append('        end')
    o.append('    endfunction')
    o.append('')
    o.append('    // Quadrat des Stufenwerts, u41 (Einheit 2^-40): f_lsq = f_lvl^2')
    o.append('    function [40:0] f_lsq;')
    o.append('        input [1:0] mod;')
    o.append('        input [3:0] g;')
    o.append('        begin')
    o.append('            case ({mod, g})')
    for mod in (1, 2, 3):
        for g, c in enumerate(lvl[mod]):
            assert c * c < 1 << 41
            o.append("                6'h%02x: f_lsq = 41'h%011x;" % ((mod << 4) | g, c * c))
    o.append("                default: f_lsq = 41'h00000000000;")
    o.append('            endcase')
    o.append('        end')
    o.append('    endfunction')
    print('\n'.join(o))


def cmd_expect(prefix):
    th, lvl = tables()
    bad = 0
    f_th = open(prefix + '_th.hex', 'w')
    f_lvl = open(prefix + '_lvl.hex', 'w')
    f_lsq = open(prefix + '_lsq.hex', 'w')
    for mod, m in ((1, 16), (2, 64), (3, 256)):
        rth = read_hex(os.path.join(REQ, 'demap_th_%d.hex' % m), 16)
        rlv = read_hex(os.path.join(REQ, 'demap_lvl_%d.hex' % m), 22)
        if rth != th[mod] or rlv != lvl[mod]:
            sys.stderr.write('gen_consts: rom_request und demap.py verschieden (M=%d)\n' % m)
            bad = 1
        for k in range(15):
            f_th.write(fixed.to_hex(rth[k] if k < len(rth) else 0x7fff, 16) + '\n')
        for g in range(16):
            c = rlv[g] if g < len(rlv) else 0
            f_lvl.write(fixed.to_hex(c, 22) + '\n')
            f_lsq.write('%011x\n' % (c * c))
    return bad


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == 'verilog':
        cmd_verilog()
    elif len(sys.argv) == 3 and sys.argv[1] == 'expect':
        sys.exit(cmd_expect(sys.argv[2]))
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
