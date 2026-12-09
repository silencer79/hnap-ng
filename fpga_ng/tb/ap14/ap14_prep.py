#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap14_prep.py - Stimulus- und Sollwertdateien fuer tb/ap14 aus den Dateien des Golden-Models.

  ap14_prep.py blocks <praefix> --dw DW --src <in.txt> <out.txt> [--src <in2.txt> <out2.txt>]
                      [--first A] [--limit N] [--iw IW]
      --iw: Eingangsformat s(IW) fuer die Vollausschlag-Zaehlung in .meta (Vorgabe DW)
      Model-Dateien von 'fft64.py gen' ('re im' je Zeile, 64 Zeilen je Block, Kopf mit ovf=).
      Mehrere --src werden blockweise verschraenkt (a0, b0, a1, b1, ...).
  ap14_prep.py tx <praefix> --dw DW --twf TWF --dir <tx.py-Ausgabe> [--dir ...]
      Paare m_s6_ifft_in.txt (64 Zellen) -> m_s7_ifft_raw.txt (68 Werte, 4 CP + 64) von tx.py.
      Sollwert = raw[4:68]; geprueft wird raw[0:4] == raw[64:68]. Das Ueberlauf-Soll kommt aus
      fft64.fft64 (das Model der Sendekette meldet Ueberlaeufe nur als Summe).

Ausgabe: <praefix>.stim.hex (64 Worte {re, im} je Block, Folge in_idx), <praefix>.exp.hex
(64 Worte je Block, Bin-Folge), <praefix>.ovf.hex (1 Wort je Block), <praefix>.meta (KEY=VALUE).
Die Sollwerte stammen ausschliesslich aus den Model-Dateien; dieses Skript rechnet keine FFT
(Ausnahme: Ueberlauf-Flag im Modus tx, s. o.).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model'))
from hnap_fxp import vecio, fft64   # noqa: E402


def word(re, im, dw):
    m = (1 << dw) - 1
    lo, hi = -(1 << (dw - 1)), (1 << (dw - 1)) - 1
    if not (lo <= re <= hi and lo <= im <= hi):
        raise ValueError('Wert passt nicht in s%d: %d %d' % (dw, re, im))
    return ((re & m) << dw) | (im & m)


def write(prefix, dw, iw, blocks, extra):
    """blocks: Liste (in[64 x (re, im)], out[64 x (re, im)], ovf)."""
    nd = (2 * dw + 3) // 4
    f = '%0' + str(nd) + 'x\n'
    with open(prefix + '.stim.hex', 'w') as fs, open(prefix + '.exp.hex', 'w') as fe, \
            open(prefix + '.ovf.hex', 'w') as fo:
        for bi, bo, ovf in blocks:
            assert len(bi) == 64 and len(bo) == 64
            for re, im in bi:
                fs.write(f % word(re, im, dw))
            for re, im in bo:
                fe.write(f % word(re, im, dw))
            fo.write('%x\n' % ovf)
    mx = max((max(abs(v) for c in bi for v in c) for bi, _, _ in blocks), default=0)
    lo, hi = -(1 << (iw - 1)), (1 << (iw - 1)) - 1
    meta = [('NBLK', len(blocks)), ('DW', dw),
            ('N_OVF', sum(o for _, _, o in blocks)),
            ('N_ZERO', sum(1 for bi, _, _ in blocks if all(c == (0, 0) for c in bi))),
            ('IN_MAXABS', mx),
            ('IW', iw),
            # Bloecke, in denen jeder Eingangswert +/- Vollausschlag des Eingangsformats s(IW) ist
            ('N_FULLSCALE', sum(1 for bi, _, _ in blocks if all(v in (lo, hi) for c in bi for v in c))),
            # Bloecke mit mindestens einem Wert auf Vollausschlag
            ('N_ANY_FULLSCALE', sum(1 for bi, _, _ in blocks if any(v in (lo, hi) for c in bi for v in c))),
            ('OUT_MAXABS', max((max(abs(v) for c in bo for v in c) for _, bo, _ in blocks), default=0))]
    meta += extra
    with open(prefix + '.meta', 'w') as fm:
        for k, v in meta:
            fm.write('%s=%s\n' % (k, v))


def main(a):
    mode = a[1]
    prefix = a[2]
    dw = None; iw = None; twf = 16; srcs = []; dirs = []; first = 0; limit = None
    r = a[3:]
    while r:
        o = r.pop(0)
        if o == '--dw': dw = int(r.pop(0))
        elif o == '--twf': twf = int(r.pop(0))
        elif o == '--iw': iw = int(r.pop(0))
        elif o == '--src': srcs.append((r.pop(0), r.pop(0)))
        elif o == '--dir': dirs.append(r.pop(0))
        elif o == '--first': first = int(r.pop(0))
        elif o == '--limit': limit = int(r.pop(0))
        else:
            raise SystemExit('unbekannte Option ' + o)
    if dw is None:
        raise SystemExit('--dw fehlt')
    blocks = []
    extra = []
    if mode == 'blocks':
        per = []
        for fi, fo in srcs:
            ri = vecio.read_records(fi, vecio.INTS)
            ro = vecio.read_records(fo, vecio.INTS)
            if len(ri) != len(ro):
                raise SystemExit('Blockzahl verschieden: %s' % fi)
            lst = []
            for (hi_, di), (ho, do) in zip(ri, ro):
                if hi_['blk'] != ho['blk'] or int(ho['dw']) != dw:
                    raise SystemExit('Kopfzeilen passen nicht: %s' % fi)
                lst.append((di, do, int(ho['ovf'])))
            lst = lst[first:]
            if limit is not None:
                lst = lst[:limit]
            per.append(lst)
        n = min(len(p) for p in per)
        for i in range(n):
            for p in per:
                blocks.append(p[i])
    elif mode == 'tx':
        nsym = 0
        for d in dirs:
            ri = vecio.read_records(os.path.join(d, 'm_s6_ifft_in.txt'), vecio.INTS)
            ro = vecio.read_records(os.path.join(d, 'm_s7_ifft_raw.txt'), vecio.INTS)
            key = lambda h: (h['sf'], h['sym'], h['type'])
            j = 0
            for h, x in ri:
                nsym += 1
                if j < len(ro) and key(ro[j][0]) == key(h):
                    raw = ro[j][1]
                    j += 1
                    if len(raw) != 68 or raw[0:4] != raw[64:68]:
                        raise SystemExit('%s: CP-Eigenschaft verletzt' % d)
                    _, _, ovf = fft64.fft64([c[0] for c in x], [c[1] for c in x], dw, True, twf)
                    blocks.append((x, raw[4:68], int(ovf)))
            if j != len(ro):
                raise SystemExit('%s: %d von %d s7-Datensaetzen nicht zugeordnet' % (d, len(ro) - j, len(ro)))
        extra.append(('N_SETS', len(dirs)))
        extra.append(('N_SYM_S6', nsym))
    else:
        raise SystemExit('Modus blocks|tx')
    if not blocks:
        raise SystemExit('keine Bloecke')
    write(prefix, dw, iw if iw is not None else dw, blocks, extra)
    print('%s: %d Bloecke' % (prefix, len(blocks)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
