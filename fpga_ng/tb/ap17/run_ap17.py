#!/usr/bin/env python3
"""
run_ap17.py - Abnahme AP-17 (rtl/hnap_viterbi27.v). Aufruf: make -C tb/ap17 all

Ablauf:
  K0  Pruefsummen ref/vectors und ref/vectors_ext
  K8  drei Werkzeugstufen (tools/lint.sh) fuer RTL und Testbench, RTL zusaetzlich fuer jedes P
  Vektoren mit tools/vec2hex.py umsetzen, Verilator-Kompilate der Testbench fuer P = 4, 8, 32
  (und 1, 2, 16 als Zusatz), Simulationen parallel, Auswertung, RESULT.md.

Diese Datei rechnet keinen Sollwert: alle Sollbytes kommen aus den Vektordateien der C-Referenz
(r4_dec_bytes, b4_bs_dec_bytes, vit_*_out_bytes). Verglichen wird in der Testbench Byte fuer Byte
und zusaetzlich ueber Dateien: Ausgang der Simulation -> vec2hex.py --reverse -> cmp mit der
Vektordatei. Aus dem Golden-Model (model/hnap_fxp/viterbi.py) kommt nur die Zahl der gelesenen
Softbits je Block (Ebene B) und die Sollbytes der Zusatzbloecke aus model/c/vit_ref (K9).
Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.
"""
import concurrent.futures as cf
import filecmp
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
B = os.path.join(HERE, 'build')
RTL = os.path.join(FPGA, 'rtl', 'hnap_viterbi27.v')
TB = os.path.join(HERE, 'tb_ap17.v')
V2H = os.path.join(FPGA, 'tools', 'vec2hex.py')
LINT = os.path.join(FPGA, 'tools', 'lint.sh')
VEC = os.path.join(FPGA, 'ref', 'vectors')
EXT = os.path.join(FPGA, 'ref', 'vectors_ext')
sys.path.insert(0, os.path.join(FPGA, 'model'))
sys.dont_write_bytecode = True
from hnap_fxp import viterbi as vmodel          # noqa: E402

P_HARD = (4, 8, 32)
P_EXTRA = (1, 2, 16)
STRESS = ('mcs0', 'mcs1', 'mcs2', 'mcs3', 'mcs4', 'mcs5', 'mcs6', 'ctrl3', 'ctrl6')
BUDGET = 12000
NJOBS = max(2, min(16, (os.cpu_count() or 4) - 2))

checks = []          # (K, name, ok, messwert)


def record(k, name, ok, val=''):
    checks.append((k, name, bool(ok), str(val)))
    print('%-4s %-52s %s %s' % (k, name, 'OK  ' if ok else 'FAIL', val), flush=True)


def run(cmd, log=None, cwd=None, timeout=3000):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        rc, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, out = 124, (e.stdout or b'') + b'\nTIMEOUT\n'
    if log:
        with open(log, 'wb') as f:
            f.write(out)
    return rc


def meta(prefix):
    d = {}
    with open(prefix + '.meta') as f:
        for line in f:
            k, _, v = line.strip().partition('=')
            d[k] = v
    return d


def read_idx(prefix):
    """-> Liste (offset, len, dec_len) aus der .idx-Datei (3 Worte je Datensatz)."""
    w = []
    with open(prefix + '.idx') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('//'):
                w.append(int(line, 16))
    return [tuple(w[i:i + 3]) for i in range(0, len(w), 3)]


# ---------------------------------------------------------------------------- Vektorsaetze
def find_sets():
    """Alle Saetze mit Viterbi-Eingang und -Ausgang: (name, in.txt, out.txt, gruppe)."""
    sets = []
    for root, grp in ((VEC, 'base'), (EXT, 'ext')):
        for d in sorted(os.listdir(root)):
            p = os.path.join(root, d)
            if not os.path.isdir(p):
                continue
            for a, b, tag in (('r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'r'),
                              ('b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'b')):
                if os.path.isfile(os.path.join(p, a)) and os.path.isfile(os.path.join(p, b)):
                    sets.append(('%s_%s_%s' % (grp, d, tag), os.path.join(p, a), os.path.join(p, b), grp))
    for s in STRESS:
        sets.append(('stress_' + s, os.path.join(EXT, 'vitstress', 'vit_%s_in_soft.txt' % s),
                     os.path.join(EXT, 'vitstress', 'vit_%s_out_bytes.txt' % s), 'stress'))
    return sets


def convert(item):
    name, fin, fout, grp = item
    pin = os.path.join(B, 'vec', name + '.in')
    pex = os.path.join(B, 'vec', name + '.exp')
    rc1 = run([sys.executable, V2H, '-f', 'u8', '-k', 'dec_len', fin, pin], pin + '.log')
    rc2 = run([sys.executable, V2H, fout, pex], pex + '.log')
    return name, rc1, rc2


class Sim:
    def __init__(self, tag, binary, vset, lat=2, bp=0, gap=0, seed=1, vvp=False):
        self.tag, self.binary, self.vset = tag, binary, vset
        self.lat, self.bp, self.gap, self.seed, self.vvp = lat, bp, gap, seed, vvp
        self.pre = os.path.join(B, 'sim', tag)
        self.rc = None

    def go(self):
        m_in = meta(os.path.join(B, 'vec', self.vset + '.in'))
        m_ex = meta(os.path.join(B, 'vec', self.vset + '.exp'))
        args = ['+in_hex=%s.hex' % os.path.join(B, 'vec', self.vset + '.in'),
                '+in_idx=%s.idx' % os.path.join(B, 'vec', self.vset + '.in'),
                '+exp_hex=%s.hex' % os.path.join(B, 'vec', self.vset + '.exp'),
                '+nrec=' + m_in['NREC'], '+nexp=' + m_ex['NWORDS'],
                '+out_hex=' + self.pre + '.out.hex', '+rpt=' + self.pre + '.rpt', '+sum=' + self.pre + '.sum',
                '+lat=%d' % self.lat, '+bp=%d' % self.bp, '+gap=%d' % self.gap, '+seed=%d' % self.seed]
        cmd = (['vvp', '-n', self.binary] if self.vvp else [self.binary]) + args
        t0 = time.time()
        self.rc = run(cmd, self.pre + '.log')
        self.secs = time.time() - t0
        return self

    def summary(self):
        try:
            with open(self.pre + '.sum') as f:
                line = f.read().strip()
        except OSError:
            return None
        d = {'verdict': line.split(' ')[0]}
        for kv in line.split(' ')[1:]:
            k, _, v = kv.partition('=')
            d[k] = int(v)
        return d

    def rpt(self):
        """-> Liste (rec, dec_len, len, punct, takte, softbits)."""
        rows = []
        with open(self.pre + '.rpt') as f:
            for line in f:
                rows.append(tuple(int(x) for x in line.split()))
        return rows

    def passed(self):
        s = self.summary()
        return self.rc == 0 and s is not None and s['verdict'] == 'PASS' and s['err'] == 0 \
            and s['nout'] == s['nexp'] and s['rec'] == s['nrec']

    def roundtrip(self, orig):
        """Ausgang -> Textformat -> bytegleich zur Vektordatei?"""
        txt = self.pre + '.out.txt'
        rc = run([sys.executable, V2H, '--reverse', '--hex', self.pre + '.out.hex',
                  os.path.join(B, 'vec', self.vset + '.exp'), txt], self.pre + '.rev.log')
        return rc == 0 and filecmp.cmp(txt, orig, shallow=False)


def verilate(name, p, rtl=RTL):
    d = os.path.join(B, 'vl_' + name)
    rc = run(['verilator', '--binary', '--timing', '-Wno-fatal', '-O2', '-GP=%d' % p, '--Mdir', d,
              '--top-module', 'tb_ap17', '-o', 'tb', TB, rtl], os.path.join(B, 'log', 'vl_%s.log' % name))
    return name, rc, os.path.join(d, 'tb')


MUTANTS = (
    # name, alt, neu, Satz
    ('erasure128', "localparam [7:0] ERASURE     = 8'd127;", "localparam [7:0] ERASURE     = 8'd128;", 'stress_mcs1'),
    ('init0', "localparam [7:0] METRIC_INIT = 8'd63;", "localparam [7:0] METRIC_INIT = 8'd0;", 'stress_mcs0'),
    ('cmp_unsigned', "wire       d0  = ~x0[7] & (|x0[6:0]);", "wire       d0  = (m0 > m1);", 'stress_mcs0'),
    ('cmp_ge', "wire       d1  = ~x1[7] & (|x1[6:0]);", "wire       d1  = ~x1[7];", 'stress_mcs0'),
    ('no_round', "wire [8:0]  sum01 = {1'b0, ~h_s0} + {1'b0,  h_s1} + 9'd1;",
     "wire [8:0]  sum01 = {1'b0, ~h_s0} + {1'b0,  h_s1} + 9'd0;", 'stress_mcs0'),
    ('punct_col', "wire [7:0]  pair_s0 = rx_two ? rx_s0 : ((rx_p == 2'd1) ? sb_data : ERASURE);",
     "wire [7:0]  pair_s0 = rx_two ? rx_s0 : ((rx_p == 2'd2) ? sb_data : ERASURE);", 'stress_mcs1'),
    ('poly_swap', "assign b0_tab[gs] = ^(S2 & POLY0);", "assign b0_tab[gs] = ^(S2 & POLY1);", 'stress_ctrl3'),
    ('cb_index', "wire        cb_k    = dec_q[es[6:1]];", "wire        cb_k    = dec_q[es[5:0]];", 'stress_ctrl6'),
    ('mm_16', "wire [3:0] mm  = ~met;", "wire [3:0] mm  = 4'd0 - met;", 'stress_mcs0'),
)


def make_mutant(m):
    name, old, new, _ = m
    d = os.path.join(B, 'mut', name)
    os.makedirs(d, exist_ok=True)
    src = open(RTL).read()
    if src.count(old) != 1:
        return None
    dst = os.path.join(d, 'hnap_viterbi27.v')
    with open(dst, 'w') as f:
        f.write(src.replace(old, new))
    return dst


def main():
    t_begin = time.time()
    shutil.rmtree(B, ignore_errors=True)
    for sub in ('vec', 'sim', 'log', 'mut', 'gen'):
        os.makedirs(os.path.join(B, sub))

    # ------------------------------------------------------------------ K0 Pruefsummen
    for root, nm in ((VEC, 'vectors'), (EXT, 'vectors_ext')):
        rc = run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], os.path.join(B, 'log', 'sha_%s.log' % nm), cwd=root)
        record('K0', 'sha256_' + nm, rc == 0, 'rc=%d' % rc)

    # ------------------------------------------------------------------ K8 Lint
    rc = run([LINT, '-t', 'hnap_viterbi27', RTL], os.path.join(B, 'log', 'lint_rtl.log'))
    record('K8', 'lint_rtl_P8', rc == 0, 'rc=%d' % rc)
    for p in (1, 2, 4, 16, 32):
        rc1 = run(['iverilog', '-g2001', '-Wall', '-Phnap_viterbi27.P=%d' % p, '-o', os.devnull, RTL],
                  os.path.join(B, 'log', 'lint_iv_P%d.log' % p))
        n1 = os.path.getsize(os.path.join(B, 'log', 'lint_iv_P%d.log' % p))
        rc2 = run(['verilator', '--lint-only', '-Wall', '-GP=%d' % p, '--top-module', 'hnap_viterbi27', RTL],
                  os.path.join(B, 'log', 'lint_vl_P%d.log' % p))
        record('K8', 'lint_rtl_P%d_iverilog_verilator' % p, rc1 == 0 and n1 == 0 and rc2 == 0,
               'iverilog rc=%d meldungen=%dB, verilator rc=%d' % (rc1, n1, rc2))
    rc = run([LINT, '--tb', '-t', 'tb_ap17', TB, RTL], os.path.join(B, 'log', 'lint_tb.log'))
    record('K8', 'lint_tb', rc == 0, 'rc=%d' % rc)

    # ------------------------------------------------------------------ Zusatzbloecke (Ebene B, K9)
    vit_ref = os.path.join(B, 'vit_ref')
    rc = run(['cc', '-std=gnu11', '-O2', '-Wall', '-o', vit_ref, os.path.join(FPGA, 'model', 'c', 'vit_ref.c'), '-lm'],
             os.path.join(B, 'log', 'cc_vit_ref.log'))
    gen_ok = rc == 0
    if gen_ok:
        gen_ok = run([vit_ref, 'gen', '500', '20261123', os.path.join(B, 'gen')],
                     os.path.join(B, 'log', 'vit_gen.log')) == 0
    record('K9', 'vit_ref_gen_500_bloecke_seed_20261123', gen_ok, 'rc=%d' % rc)

    # ------------------------------------------------------------------ Vektoren umsetzen
    sets = find_sets()
    if gen_ok:
        for s in STRESS:
            sets.append(('gen_' + s, os.path.join(B, 'gen', 'vit_%s_in_soft.txt' % s),
                         os.path.join(B, 'gen', 'vit_%s_out_bytes.txt' % s), 'gen'))
    orig = {s[0]: s[2] for s in sets}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        res = list(ex.map(convert, sets))
    bad = [n for n, a, b in res if a or b]
    record('K1', 'vec2hex_%d_saetze' % len(sets), not bad, 'fehlgeschlagen=%d' % len(bad))
    # Konsistenz der Kopfdaten: Summe dec_len = Zahl der Sollbytes, gleiche Datensatzzahl
    info = {}
    bad = 0
    for name, fin, fout, grp in sets:
        idx = read_idx(os.path.join(B, 'vec', name + '.in'))
        mi, me = meta(os.path.join(B, 'vec', name + '.in')), meta(os.path.join(B, 'vec', name + '.exp'))
        if not (len(idx) == int(mi['NREC']) == int(me['NREC']) and sum(r[2] for r in idx) == int(me['NWORDS'])):
            bad += 1
        info[name] = idx
    record('K1', 'kopfdaten_konsistent', bad == 0, 'saetze_mit_widerspruch=%d' % bad)

    # ------------------------------------------------------------------ Kompilate
    builds = [('p%d' % p, p, RTL) for p in P_HARD + P_EXTRA]
    muts = []
    for m in MUTANTS:
        dst = make_mutant(m)
        if dst is None:
            record('K7', 'mutant_%s_anlegen' % m[0], False, 'Textstelle nicht eindeutig')
        else:
            muts.append(m)
            builds.append(('mut_' + m[0], 8, dst))
    binary = {}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        for name, rc, path in ex.map(lambda b: verilate(*b), builds):
            binary[name] = path if rc == 0 else None
            record('K8' if not name.startswith('mut_') else 'K7', 'verilator_kompilat_' + name, rc == 0, 'rc=%d' % rc)
    vvp = {}
    for p in P_HARD:
        out = os.path.join(B, 'tb_p%d.vvp' % p)
        rc = run(['iverilog', '-g2001', '-Wall', '-Ptb_ap17.P=%d' % p, '-Ptb_ap17.SOFT_DEPTH=262144',
                  '-Ptb_ap17.OUT_DEPTH=16384', '-Ptb_ap17.REC_DEPTH=128', '-o', out, TB, RTL],
                 os.path.join(B, 'log', 'iv_p%d.log' % p))
        vvp[p] = out if rc == 0 else None
        record('K8', 'iverilog_kompilat_p%d' % p, rc == 0, 'rc=%d' % rc)

    # ------------------------------------------------------------------ Simulationen
    sims = []
    for name, fin, fout, grp in sets:
        if grp == 'gen':
            sims.append(Sim('gen.%s.p8' % name, binary['p8'], name))
            continue
        for p in P_HARD:
            if binary['p%d' % p]:
                sims.append(Sim('a.%s.p%d' % (name, p), binary['p%d' % p], name))                    # Regelfall
                sims.append(Sim('z.%s.p%d' % (name, p), binary['p%d' % p], name, lat=0, bp=1, gap=1,
                                seed=17 + p))                                                          # Zufall
        if grp == 'stress' and name == 'stress_mcs5' and binary['p8']:
            for lat in (1, 3, 4):
                sims.append(Sim('l%d.%s.p8' % (lat, name), binary['p8'], name, lat=lat))
        if name in ('base_dl_mix_r', 'stress_ctrl3', 'stress_ctrl6', 'stress_mcs1'):
            for p in P_EXTRA:
                if binary['p%d' % p]:
                    sims.append(Sim('x.%s.p%d' % (name, p), binary['p%d' % p], name))
    iv_sets = [s[0] for s in sets if s[3] == 'base']
    for name in iv_sets:
        if vvp[8]:
            sims.append(Sim('iv.%s.p8' % name, vvp[8], name, vvp=True))
    for p in (4, 32):
        if vvp[p]:
            sims.append(Sim('iv.base_dl_mix_r.p%d' % p, vvp[p], 'base_dl_mix_r', vvp=True))
            sims.append(Sim('ivz.base_dl_mcs5_r.p%d' % p, vvp[p], 'base_dl_mcs5_r', lat=0, bp=1, gap=1, vvp=True))
    mut_sims = []
    for m in muts:
        if binary['mut_' + m[0]]:
            mut_sims.append(Sim('mut.%s' % m[0], binary['mut_' + m[0]], m[3]))
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        list(ex.map(lambda s: s.go(), sims + mut_sims))

    by_tag = {s.tag: s for s in sims}

    # ------------------------------------------------------------------ K2 / K3 Ebene A
    def tally(sel):
        ok = bad = recs = nbytes = 0
        rt_bad = 0
        failed = []
        for s in sel:
            sm = s.summary()
            if s.passed():
                ok += 1
                recs += sm['rec']
                nbytes += sm['nout']
            else:
                bad += 1
                failed.append(s.tag)
            if not s.roundtrip(orig[s.vset]):
                rt_bad += 1
                failed.append(s.tag + ':cmp')
        return ok, bad, recs, nbytes, rt_bad, failed

    n_rb = {g: len([1 for s in sets if s[3] == g]) for g in ('base', 'ext', 'stress', 'gen')}
    n_rb_rec = sum(len(info[s[0]]) for s in sets if s[3] in ('base', 'ext'))
    for p in P_HARD:
        sel = [s for s in sims if s.tag.startswith('a.') and s.tag.endswith('.p%d' % p)
               and not s.vset.startswith('stress_')]
        ok, bad, recs, nbytes, rt_bad, failed = tally(sel)
        record('K2', 'r3_b3_alle_datensaetze_P%d' % p,
               bad == 0 and rt_bad == 0 and ok == n_rb['base'] + n_rb['ext'] and recs == n_rb_rec,
               'saetze=%d/%d datensaetze=%d/%d bytes=%d abweichende_saetze=%d cmp_ungleich=%d %s'
               % (ok, n_rb['base'] + n_rb['ext'], recs, n_rb_rec, nbytes, bad, rt_bad, ' '.join(failed[:4])))
        for st in STRESS:
            s = by_tag.get('a.stress_%s.p%d' % (st, p))
            good = s is not None and s.passed() and s.roundtrip(orig[s.vset])
            sm = s.summary() if s else None
            record('K3', 'stress_%s_P%d' % (st, p), good and sm['rec'] >= 2000,
                   'bloecke=%s bytes=%s abweichungen=%s cmp=%s'
                   % ((sm['rec'], sm['nout'], sm['err'], 'gleich' if good else 'UNGLEICH') if sm else ('-',) * 4))

    # ------------------------------------------------------------------ K4 Taktbudget MCS 5, P = 8
    def mcs5_cycles(tags):
        cyc = []
        for t in tags:
            s = by_tag.get(t)
            if s is None or not s.passed():
                return None
            cyc += [r[4] for r in s.rpt() if r[1] == 282 and r[3] == 1]
        return cyc

    tags = [s.tag for s in sims if s.tag.startswith('a.') and s.tag.endswith('.p8')]
    cyc = mcs5_cycles(tags)
    record('K4', 'mcs5_P8_takte_latenz2', bool(cyc) and max(cyc) <= BUDGET and len(cyc) >= 2000,
           'max=%s min=%s bloecke=%s grenze=%d' % (((max(cyc), min(cyc), len(cyc)) if cyc else ('-', '-', 0)) + (BUDGET,)))
    for lat in (1, 3, 4):
        cyc = mcs5_cycles(['l%d.stress_mcs5.p8' % lat])
        record('K4', 'mcs5_P8_takte_latenz%d' % lat, bool(cyc) and max(cyc) <= BUDGET,
               'max=%s min=%s bloecke=%s' % ((max(cyc), min(cyc), len(cyc)) if cyc else ('-', '-', 0)))

    # ------------------------------------------------------------------ K5 Zufallslatenz / Gegendruck / Pausen
    for p in P_HARD:
        sel = [s for s in sims if s.tag.startswith('z.') and s.tag.endswith('.p%d' % p)]
        ok, bad, recs, nbytes, rt_bad, failed = tally(sel)
        same = 0
        for s in sel:
            a = by_tag.get('a.' + s.tag[2:])
            if a and os.path.isfile(a.pre + '.out.hex') and filecmp.cmp(a.pre + '.out.hex', s.pre + '.out.hex', shallow=False):
                same += 1
        record('K5', 'zufall_latenz_gegendruck_pausen_P%d' % p,
               bad == 0 and rt_bad == 0 and same == len(sel) and ok == len(sets) - n_rb['gen'],
               'saetze=%d/%d datensaetze=%d bytes=%d cmp_ungleich=%d ausgabe_gleich_regelfall=%d/%d %s'
               % (ok, len(sets) - n_rb['gen'], recs, nbytes, rt_bad, same, len(sel), ' '.join(failed[:4])))

    # ------------------------------------------------------------------ K6 Softbit-Zugriffe gegen das Model (Ebene B)
    nrec = nbad = 0
    for s in sims:
        if not s.tag.startswith(('a.', 'z.')) or not s.passed():
            continue
        for rec, dec, ln, punct, cycles, reads in s.rpt():
            nrec += 1
            r34 = ln != 8 * vmodel.enc_len_bytes(dec, False)
            if not (r34 == bool(punct) and ln == 8 * vmodel.enc_len_bytes(dec, r34)
                    and reads == vmodel.n_soft_used(dec, r34)):
                nbad += 1
    record('K6', 'softbit_zugriffe_gleich_model', nrec > 0 and nbad == 0, 'bloecke=%d abweichend=%d' % (nrec, nbad))

    # ------------------------------------------------------------------ K9 Zusatz: weitere P, iverilog, Zusatzbloecke
    sel = [s for s in sims if s.tag.startswith('x.')]
    ok, bad, recs, nbytes, rt_bad, failed = tally(sel)
    record('K9', 'P_1_2_16_dl_mix_ctrl3_ctrl6_mcs1', bad == 0 and rt_bad == 0 and ok == 4 * len(P_EXTRA),
           'laeufe=%d/%d datensaetze=%d bytes=%d %s' % (ok, 4 * len(P_EXTRA), recs, nbytes, ' '.join(failed[:4])))
    sel = [s for s in sims if s.tag.startswith('iv')]
    ok, bad, recs, nbytes, rt_bad, failed = tally(sel)
    record('K9', 'iverilog_basisvektoren', bad == 0 and rt_bad == 0 and ok == len(iv_sets) + 4,
           'laeufe=%d/%d datensaetze=%d bytes=%d %s' % (ok, len(iv_sets) + 4, recs, nbytes, ' '.join(failed[:4])))
    same = 0
    for name in iv_sets:
        a, i = by_tag.get('a.%s.p8' % name), by_tag.get('iv.%s.p8' % name)
        if a and i and os.path.isfile(a.pre + '.rpt') and os.path.isfile(i.pre + '.rpt') \
                and filecmp.cmp(a.pre + '.rpt', i.pre + '.rpt', shallow=False):
            same += 1
    record('K9', 'iverilog_verilator_gleiche_taktzahlen', same == len(iv_sets), 'saetze=%d/%d' % (same, len(iv_sets)))
    sel = [s for s in sims if s.tag.startswith('gen.')]
    ok, bad, recs, nbytes, rt_bad, failed = tally(sel)
    record('K9', 'zusatzbloecke_vit_ref_P8_ebene_B', gen_ok and bad == 0 and rt_bad == 0 and ok == len(STRESS),
           'saetze=%d/%d bloecke=%d bytes=%d %s' % (ok, len(STRESS), recs, nbytes, ' '.join(failed[:4])))

    # ------------------------------------------------------------------ K7 Negativproben
    for s in mut_sims:
        sm = s.summary()
        detected = s.rc not in (0, None, 124) and sm is not None and sm['verdict'] == 'FAIL' and sm['err'] > 0
        record('K7', 'mutant_%s_erkannt' % s.tag[4:], detected,
               'rc=%s abweichende_bytes=%s von %s (%s)' % (s.rc, sm['err'] if sm else '-', sm['nexp'] if sm else '-', s.vset))
    # verfaelschte Sollwertdatei (1 Byte) und verfaelschter Stimulus muessen scheitern
    if binary['p8']:
        src = os.path.join(B, 'vec', 'base_dl_mcs1_r')
        for kind in ('exp', 'in'):
            neg = os.path.join(B, 'vec', 'neg_%s' % kind)
            for e in ('hex', 'idx', 'meta', 'hdr'):
                for part in ('in', 'exp'):
                    if os.path.isfile('%s.%s.%s' % (src, part, e)):
                        shutil.copy('%s.%s.%s' % (src, part, e), '%s.%s.%s' % (neg, part, e))
            fn = '%s.%s.hex' % (neg, kind)
            lines = open(fn).read().split('\n')
            data = [i for i, l in enumerate(lines) if l and not l.startswith('//')]
            if kind == 'exp':
                i = data[len(data) // 2]
                lines[i] = '%02x' % (int(lines[i], 16) ^ 0x10)
            else:
                for i in data[1500:1560]:           # 60 Softbits im dritten Datensatz invertieren
                    lines[i] = '%02x' % (int(lines[i], 16) ^ 0xff)
            open(fn, 'w').write('\n'.join(lines))
            s = Sim('neg.%s' % kind, binary['p8'], 'neg_%s' % kind).go()
            sm = s.summary()
            record('K7', 'negativprobe_%s_verfaelscht' % ('sollbyte' if kind == 'exp' else 'softbits'),
                   s.rc not in (0, 124) and sm is not None and sm['verdict'] == 'FAIL' and sm['err'] >= 1,
                   'rc=%s abweichende_bytes=%s' % (s.rc, sm['err'] if sm else '-'))
        # zu kurze Sollwertdatei: Bytezahl stimmt nicht
        s = Sim('neg.len', binary['p8'], 'base_dl_mcs1_r')
        m_in = meta(os.path.join(B, 'vec', 'base_dl_mcs1_r.in'))
        m_ex = meta(os.path.join(B, 'vec', 'base_dl_mcs1_r.exp'))
        rc = run([binary['p8'], '+in_hex=%s' % os.path.join(B, 'vec', 'base_dl_mcs1_r.in.hex'),
                  '+in_idx=%s' % os.path.join(B, 'vec', 'base_dl_mcs1_r.in.idx'),
                  '+exp_hex=%s' % os.path.join(B, 'vec', 'base_dl_mcs1_r.exp.hex'),
                  '+nrec=%d' % (int(m_in['NREC']) - 1), '+nexp=' + m_ex['NWORDS'], '+sum=' + s.pre + '.sum'],
                 s.pre + '.log')
        sm = s.summary()
        record('K7', 'negativprobe_datensatz_fehlt', rc not in (0, 124) and sm is not None and sm['verdict'] == 'FAIL',
               'rc=%s bytes=%s/%s' % (rc, sm['nout'] if sm else '-', sm['nexp'] if sm else '-'))

    # ------------------------------------------------------------------ Messwerte fuer das Protokoll
    with open(os.path.join(B, 'cycles.txt'), 'w') as f:
        f.write('# P dec_len punct latenz takte_min takte_max bloecke\n')
        agg = {}
        for s in sims:
            if not s.tag.startswith(('a.', 'l', 'x.')) or not s.passed():
                continue
            p = int(s.tag.rsplit('.p', 1)[1])
            for rec, dec, ln, punct, cycles, reads in s.rpt():
                k = (p, dec, punct, s.lat)
                a = agg.setdefault(k, [cycles, cycles, 0])
                a[0], a[1], a[2] = min(a[0], cycles), max(a[1], cycles), a[2] + 1
        for k in sorted(agg):
            f.write('%d %d %d %d %d %d %d\n' % (k + tuple(agg[k])))

    nfail = len([c for c in checks if not c[2]])
    with open(os.path.join(B, 'checks.txt'), 'w') as f:
        for k, name, ok, val in checks:
            f.write('%s %s %s %s\n' % (k, name, 'OK' if ok else 'FAIL', val))
    with open(os.path.join(B, 'criteria.txt'), 'w') as f:
        for k in sorted(set(c[0] for c in checks), key=lambda x: int(x[1:])):
            sub = [c for c in checks if c[0] == k]
            f.write('%s %s %d/%d\n' % (k, 'erfuellt' if all(c[2] for c in sub) else 'NICHT_ERFUELLT',
                                       len([c for c in sub if c[2]]), len(sub)))
        f.write('laufzeit_s %d\n' % (time.time() - t_begin))
    print('HNAP_TB_RESULT ap17 %s checks=%d failed=%d laufzeit=%ds'
          % ('PASS' if nfail == 0 else 'FAIL', len(checks), nfail, time.time() - t_begin), flush=True)
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
