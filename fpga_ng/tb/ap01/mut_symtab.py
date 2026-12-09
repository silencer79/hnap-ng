#!/usr/bin/env python3
"""
mut_symtab.py - erschoepfender Einzelbit-Mutationstest der Symboltabelle (AP-01, Nacharbeit)

  python3 tb/ap01/mut_symtab.py [--rom DIR] [--ref DIR] [--report DATEI]

Kippt nacheinander jedes der 256 x 12 = 3072 Bits von symtab_v1.hex und ruft k6_symtab aus check_roms.py
unveraendert auf. Jede Verfaelschung muss mindestens ein hartes K6-Kriterium FAIL setzen.
Zusaetzlich wird je Feld gezaehlt, wie viele Verfaelschungen schon die Vektor-Vergleiche allein
(K6a cfg.txt, K6b s6, K6d s4->s5) erkennen und wie viele nur die Soll-Tabelle K6c.
Exit-Code 0 nur, wenn 0 Verfaelschungen unerkannt bleiben und die unverfaelschte Tabelle besteht.
"""
import sys, os, io, contextlib, collections, argparse

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_roms as C

FLD = {11: 'type', 10: 'type', 9: 'type', 8: 'type', 7: 'slot', 6: 'slot', 5: 'pilot', 4: 'pn_reset',
       3: 'first', 2: 'last', 1: 'rsv', 0: 'rsv'}
TN = ('DL', 'DL-SF0', 'UL', 'UL-SF0')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', default=os.path.join(C.FPGA, 'rtl', 'rom'))
    ap.add_argument('--ref', default=os.path.join(C.FPGA, 'ref'))
    ap.add_argument('--report', default=None)
    a = ap.parse_args()
    orig_rd = C.rd_hex
    base = orig_rd(os.path.join(a.rom, 'symtab_v1.hex'))
    cur = [list(base)]
    C.rd_hex = lambda p: list(cur[0]) if p.endswith('symtab_v1.hex') else orig_rd(p)

    def run():
        R = C.Report()
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                C.k6_symtab(R, a.rom, a.ref)
            except Exception:
                return True, True
        vec = not all(R.res.get(k, False) for k in ('K6a', 'K6b', 'K6d'))
        return R.fail_hard > 0, vec

    out = []
    f0, _ = run()
    out.append('Grundlauf (unverfaelscht): %s' % ('FAIL' if f0 else 'PASS'))
    tot = collections.Counter()
    und = collections.Counter()
    onlyc = collections.Counter()
    pos = collections.defaultdict(list)
    if len(base) == 256:
        for i in range(256):
            for b in range(12):
                m = list(base)
                m[i] ^= 1 << b
                cur[0] = m
                k = (i // 64, FLD[b])
                tot[k] += 1
                det, vec = run()
                if not det:
                    und[k] += 1
                    pos[k].append(i % 64)
                elif not vec:
                    onlyc[k] += 1
    for k in sorted(tot):
        out.append('MUT %-6s %-8s %3d Flips, unerkannt %3d, nur ueber Soll-Tabelle K6c erkannt %3d%s'
                   % (TN[k[0]], k[1], tot[k], und[k], onlyc[k], (' ' + str(sorted(set(pos[k])))) if und[k] else ''))
    nt, nu, nc = sum(tot.values()), sum(und.values()), sum(onlyc.values())
    out.append('MUT gesamt: %d Einzelbit-Verfaelschungen, %d unerkannt, %d durch Vektor-Vergleiche (K6a/K6b/K6d) erkannt, '
               '%d nur durch die Soll-Tabelle K6c' % (nt, nu, nt - nu - nc, nc))
    print('\n'.join(out))
    if a.report:
        with open(a.report, 'w') as f:
            f.write('\n'.join(out) + '\n')
    return 0 if (not f0 and nt == 3072 and nu == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
