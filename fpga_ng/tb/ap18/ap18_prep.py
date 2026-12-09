#!/usr/bin/env python3
"""ap18_prep.py - AP-18: Stimulus und Sollwerte (Ebene B, Golden-Model) fuer tb_ap18.v.

    ap18_prep.py chan <prefix> <compat 0|1> <satz-verzeichnis>[:<verzeichnis mit dl_assign.txt>] ...
        Kanaele eines oder mehrerer RX-Saetze (r1_rxfreq / b1_bs_rxfreq) ueber rx_backend.run_ue_set /
        run_bs_set: Zellen (auf s16.13 quantisiert, demap.quantize_cell) und Softbuf-Inhalt des Models.
        job_lce = 1 genau dann, wenn compat = 1 und rx_backend.compat_written() < Softbuf-Laenge.
    ap18_prep.py dem <prefix> <qpsk|qam16|qam64|qam256> <vectors_ext/demap>
        die 400 000 Zellen der Demapper-Vektoren aus AP-H1, quantisiert.
    ap18_prep.py rand <prefix> <qpsk|qam16|qam64|qam256>
        100 000 Zufallszellen ueber den vollen s16-Bereich, Durchlauf aller 65 536 Werte je Achse,
        Zellen um jede Entscheidungsschwelle (Model-Tabellen).
    ap18_prep.py edge <prefix>          (edge_small: kuerzere Laengenliste fuer den iverilog-Lauf)
        Auftraege mit beliebigen Softbuf-Laengen (1 ... 4096, auch nicht durch bps teilbar), mit und ohne
        job_lce; Sollwert: demap.demap() je Zelle, auf nsoft gekuerzt, bei job_lce ab
        W = bps*ceil((nsoft - bps)/bps) (Formel aus rx_backend.compat_written) 127.

Ausgabe: <prefix>.job.hex (4 Worte je Auftrag: mod, nsoft, lce, ncells), <prefix>.cell.hex ({I, Q} je
Zelle), <prefix>.soft.hex (Soll-Softbits in Schreibreihenfolge), <prefix>.hard.hex (Soll-Symbol je Zelle),
<prefix>.meta (NJOB/NCELL/NSOFT), <prefix>.man (je Auftrag: Herkunft, fuer ap18_check.py),
<prefix>.cells.txt ("I Q" je Zeile, Eingang fuer demap_ref).
Sollwerte kommen ausschliesslich aus model/hnap_fxp (demap.py, rx_backend.py).
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import demap, vecio          # noqa: E402
from hnap_fxp import rx_backend as rb      # noqa: E402

MODS = {'qpsk': 2, 'qam16': 4, 'qam64': 6, 'qam256': 8}


class Out:
    def __init__(self, prefix):
        self.prefix = prefix
        self.jobs = []
        self.cells = []
        self.soft = []
        self.hard = []
        self.man = []

    def job(self, bps, nsoft, lce, cells, soft, info, hard=None):
        ncell = -(-nsoft // bps)
        assert len(cells) == ncell and len(soft) == nsoft and 1 <= nsoft <= 4096
        if hard is None:
            hard = [demap.demap(bps, i, q)[0] for i, q in cells]
        self.man.append('%d %s bps=%d nsoft=%d lce=%d ncells=%d soft_off=%d cell_off=%d'
                        % (len(self.jobs), info, bps, nsoft, lce, ncell, len(self.soft), len(self.cells)))
        self.jobs.append((bps // 2 - 1, nsoft, lce, ncell))
        self.cells += cells
        self.soft += soft
        self.hard += hard

    def write(self):
        p = self.prefix
        with open(p + '.job.hex', 'w') as f:
            for j in self.jobs:
                for w in j:
                    f.write('%08x\n' % w)
        with open(p + '.cell.hex', 'w') as f:
            for i, q in self.cells:
                f.write('%04x%04x\n' % (i & 0xffff, q & 0xffff))
        with open(p + '.cells.txt', 'w') as f:
            for i, q in self.cells:
                f.write('%d %d\n' % (i, q))
        with open(p + '.soft.hex', 'w') as f:
            f.write(''.join('%02x\n' % s for s in self.soft))
        with open(p + '.hard.hex', 'w') as f:
            f.write(''.join('%02x\n' % s for s in self.hard))
        with open(p + '.man', 'w') as f:
            f.write('\n'.join(self.man) + '\n')
        with open(p + '.meta', 'w') as f:
            f.write('NJOB=%d\nNCELL=%d\nNSOFT=%d\n' % (len(self.jobs), len(self.cells), len(self.soft)))


def cmd_chan(prefix, compat, sets):
    out = Out(prefix)
    for spec in sets:
        d, _, adir = spec.partition(':')
        name = os.path.basename(os.path.normpath(d))
        if os.path.exists(os.path.join(d, 'r1_rxfreq.txt')):
            asg = vecio.load_dl_assign(os.path.join(adir or d, 'dl_assign.txt'))
            chans = rb.run_ue_set(d, compat=compat, userid=2, assign=asg)
            side = 'ue'
        else:
            chans = rb.run_bs_set(d, compat=compat, ul_mcs=rb.loop_ul_mcs(d))
            side = 'bs'
        for c in chans:
            p = rb.chan_params(c['kind'], c['mcs'])
            w = rb.compat_written(c['kind'], c['mcs'])
            lce = int(bool(compat) and w < p['nsoft'])
            out.job(p['bps'], p['nsoft'], lce, list(c['cells']), list(c['llr']),
                    'set=%s side=%s kind=%s sf=%d sym=%d slot=%d mcs=%d w=%d'
                    % (name, side, c['kind'], c['sf'], c['sym'], c['slot'], c['mcs'], w))
    out.write()


def chunk_jobs(out, bps, cells, info):
    """Zellen in Auftraege zu je bps*floor(4096/bps) Softbits (ohne lce) packen."""
    per = 4096 // bps
    for a in range(0, len(cells), per):
        blk = cells[a:a + per]
        soft = []
        hard = []
        for i, q in blk:
            s, sb = demap.demap(bps, i, q)
            hard.append(s)
            soft += sb
        out.job(bps, len(soft), 0, blk, soft, '%s first=%d' % (info, a), hard)


def cmd_dem(prefix, mod, demdir):
    bps = MODS[mod]
    cells = []
    with open(os.path.join(demdir, 'dem_%s_in.txt' % mod)) as f:
        for l in f:
            if l.startswith('#'):
                continue
            t = l.split()
            cells.append(demap.quantize_cell((float(t[0]), float(t[1]))))
    out = Out(prefix)
    chunk_jobs(out, bps, cells, 'dem=%s' % mod)
    out.write()


def cmd_rand(prefix, mod):
    bps = MODS[mod]
    rnd = random.Random(0x18000 + bps)
    cells = [(rnd.randint(-32768, 32767), rnd.randint(-32768, 32767)) for _ in range(100000)]
    near = lambda: rnd.randint(-11000, 11000)          # Bereich der Konstellation (+-1,34)
    sweep = list(range(-32768, 32768))
    rnd.shuffle(sweep)
    cells += [(v, near()) for v in sweep]
    rnd.shuffle(sweep)
    cells += [(near(), v) for v in sweep]
    if bps == 2:
        th = [0, 5605, -5650]                           # Entscheidung, soft = 0, soft = 255
    else:
        th = demap.thresholds(bps)
    ax = sorted(set(max(-32768, min(32767, t + dlt)) for t in th for dlt in (-2, -1, 0, 1, 2)))
    other = sorted(set([-32768, 32767, -1, 0, 1] + [t + dlt for t in th for dlt in (0, 1)]))
    for a in ax:
        for o in other:
            cells.append((a, o))
            cells.append((o, a))
    out = Out(prefix)
    chunk_jobs(out, bps, cells, 'rand=%s' % mod)
    out.write()


def cmd_edge(prefix, small=False):
    out = Out(prefix)
    rnd = random.Random(0x18ED6E)
    lens = [1, 2, 3, 5, 6, 7, 8, 9, 13, 16, 17, 62, 64, 126, 128, 1008, 3016, 4096] if small else [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 23, 24, 25, 31, 32, 33, 62, 63, 64, 65, 126, 127, 128,
            1000, 1006, 1007, 1008, 2008, 2016, 3016, 3024, 4031, 4032, 4090, 4091, 4092, 4093, 4094, 4095, 4096]
    for bps in (2, 4, 6, 8):
        amp = 12000
        for nsoft in lens:
            for lce in (0, 1):
                ncell = -(-nsoft // bps)
                cells = [(rnd.randint(-amp, amp), rnd.randint(-amp, amp)) for _ in range(ncell)]
                soft = []
                for i, q in cells:
                    soft += demap.demap(bps, i, q)[1]
                soft = soft[:nsoft]
                if lce:
                    w = max(0, bps * (-(-(nsoft - bps) // bps)))
                    soft[w:] = [demap.SOFT_ERASURE] * (nsoft - w)
                out.job(bps, nsoft, lce, cells, soft, 'edge bps=%d w=%d' % (bps, w if lce else nsoft))
    out.write()


if __name__ == '__main__':
    a = sys.argv
    if len(a) >= 5 and a[1] == 'chan':
        cmd_chan(a[2], int(a[3]), a[4:])
    elif len(a) == 5 and a[1] == 'dem':
        cmd_dem(a[2], a[3], a[4])
    elif len(a) == 4 and a[1] == 'rand':
        cmd_rand(a[2], a[3])
    elif len(a) == 3 and a[1] in ('edge', 'edge_small'):
        cmd_edge(a[2], a[1] == 'edge_small')
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
