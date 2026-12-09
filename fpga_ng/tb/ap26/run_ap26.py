#!/usr/bin/env python3
"""
run_ap26.py - Abnahme AP-26 (rtl/hnap_eq_track.v, rtl/hnap_ctx_ram.v). Aufruf: make -C tb/ap26 all

Ablauf:
  K0  Pruefsummen ref/vectors und ref/vectors_ext
  K9  drei Werkzeugstufen (tools/lint.sh) fuer beide RTL-Dateien und die Testbench
      Stimuli und Sollwerte: ap26_prep.py (Golden-Model, Ebene B) -> build/stim
      Kompilate: Verilator DIV_FRAC = 17 (gemeinsamer Dividierer) und 14, iverilog, Mutanten
      Simulationen parallel (Saetze x Betriebsarten), Auswertung je Kriterium, RESULT.md
Die Testbench vergleicht jedes Ergebnis mit den eingebetteten Sollworten; zusaetzlich wird jede Ausgabedatei
mit der Solldatei des Models verglichen (cmp). Diese Datei rechnet keinen Sollwert.
Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.
"""
import concurrent.futures as cf
import filecmp
import os
import re
import resource
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
B = os.path.join(HERE, 'build')
STIM = os.path.join(B, 'stim')
RTLD = os.path.join(FPGA, 'rtl')
ROM = os.path.join(RTLD, 'rom')
EQ = os.path.join(RTLD, 'hnap_eq_track.v')
CTX = os.path.join(RTLD, 'hnap_ctx_ram.v')
COR = os.path.join(RTLD, 'hnap_cordic.v')
DIV = os.path.join(RTLD, 'hnap_divu.v')
STB = os.path.join(FPGA, 'tb', 'common', 'hnap_tb_strobe.v')
TB = os.path.join(HERE, 'tb_ap26.v')
LINT = os.path.join(FPGA, 'tools', 'lint.sh')
NJOBS = max(2, min(20, (os.cpu_count() or 4) - 2))
BUDGET = 3000

SETS = ('dlmix_pl', 'loop6_pl', 'two_a', 'two_b', 'two_ab', 'func', 'zero', 'rand')
checks = []          # (K, name, ok, messwert)


def record(k, name, ok, val=''):
    checks.append((k, name, bool(ok), str(val)))
    print('%-4s %-58s %s %s' % (k, name, 'OK  ' if ok else 'FAIL', val), flush=True)


def _nocore():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run(cmd, log=None, cwd=None, timeout=3600, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           preexec_fn=_nocore, env=env)
        rc, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, out = 124, (e.stdout or b'') + b'\nTIMEOUT\n'
    if log:
        with open(log, 'wb') as f:
            f.write(out)
    return rc, out.decode('utf-8', 'replace')


def meta(name):
    d = {}
    for line in open(os.path.join(STIM, name + '.meta')):
        k, _, v = line.strip().partition('=')
        d[k] = v
    return d


def rom_params(prefix):
    return ['%sPN_FILE="%s"' % (prefix, os.path.join(ROM, 'pilot_pn.hex')),
            '%sFITW_FILE="%s"' % (prefix, os.path.join(ROM, 'pilot_fit_w.hex'))]


# ---------------------------------------------------------------------------------------------- Kompilate
def build_vl(name, frac, rtl_eq=EQ, rtl_ctx=CTX):
    d = os.path.join(B, name)
    shutil.rmtree(d, ignore_errors=True)
    cmd = ['verilator', '--binary', '--timing', '-Wno-fatal', '-O2', '-GDIV_FRAC=%d' % frac] + \
          ['-G' + p for p in rom_params('')] + \
          ['--top-module', 'tb_ap26', '--Mdir', d, '-o', 'tb', TB, rtl_eq, rtl_ctx, COR, DIV, STB]
    rc, _ = run(cmd, log=os.path.join(B, name + '.build.log'), cwd=B)
    return rc, os.path.join(d, 'tb')


def build_iv(name, frac):
    out = os.path.join(B, name + '.vvp')
    cmd = ['iverilog', '-g2001', '-o', out, '-s', 'tb_ap26', '-P', 'tb_ap26.DIV_FRAC=%d' % frac] + \
          sum([['-P', 'tb_ap26.' + p] for p in rom_params('')], []) + [TB, EQ, CTX, COR, DIV, STB]
    rc, _ = run(cmd, log=os.path.join(B, name + '.build.log'), cwd=B)
    return rc, out


MUTANTS = (
    # Name, Datei, alter Text, neuer Text, Bedeutung
    ('m_alpha', 'eq', "ALPHA_NEW = 18'sd19661", "ALPHA_NEW = 18'sd19662", 'p1-Filter 0,3 um 1 LSB falsch'),
    ('m_softfp', 'eq', "fp_r <= jsoft_r ? 1'b0 : ctx_rdata[8];", "fp_r <= ctx_rdata[8];",
     'Soft-Reset laesst first_pilots stehen'),
    ('m_bindnref', 'ctx', "b_wdata = (cnt_r == W_NREF) ? 36'd0 : b_rdata;", "b_wdata = b_rdata;",
     'Binden uebernimmt die Fensterlage (NREF)'),
    ('m_srword', 'ctx', "b_addr  = {sr_ctx, W_PILOT};", "b_addr  = {sr_ctx, 6'd43};",
     'Soft-Reset ueber sr_* loescht P0 statt PILOT'),
    ('m_cellrnd', 'eq', "44'sd1048576", "44'sd524288", 'Rundung der Zelle 2^19 statt 2^20'),
    ('m_pnwrap', 'eq', "(pn_r == 8'd254) ? 8'd0", "(pn_r == 8'd255) ? 8'd0", 'PN-Index ohne Umlauf bei 255'),
    ('m_dcnt', 'eq', "((dcnt_r == 16'hFFFF) ? 16'hFFFF : (dcnt_r + 16'd1))", "(dcnt_r + 16'd1)",
     'Symbolabstand ohne Saettigung'),
    ('m_shoff', 'eq', "wire signed [8:0]  sha_w   = sh_w + 9'sd23;", "wire signed [8:0]  sha_w   = sh_w + 9'sd22;",
     'Schiebung der Z-Bildung um 1 falsch'),
    ('m_shrnd', 'eq', "shr_r     <= (sh_w > 9'sd44) ? 6'd44 : sh_w[5:0];", "shr_r     <= sh_w[5:0] + 6'd1;",
     'Rundungskonstante der Z-Bildung falsch'),
    ('m_g0init', 'ctx', "G0_ONE  = 36'd1048576", "G0_ONE  = 36'd1048575", 'Startwert g0 um 1 LSB falsch'),
    ('m_gclamp_lo', 'eq', "(gpre_r < 35'sd1) ? 24'd1 :", "1'b0 ? 24'd1 :", 'ohne untere g-Grenze (g < 1)'),
    ('m_gclamp_hi', 'eq', "(gpre_r > 35'sd16777215) ? 24'hFFFFFF :", "1'b0 ? 24'hFFFFFF :",
     'ohne obere g-Grenze (g >= 2^24)'),
    ('m_claim', 'ctx', "wire sel_in  = lo_free && !eq_claim && init_valid;", "wire sel_in  = lo_free && init_valid;",
     'Anlegen wartet nicht auf den Entzerrer (eq_claim)'),
    ('m_hold', 'eq', [("assign job_ready     = (ph_r == S_IDLE) && !hold;", "assign job_ready     = (ph_r == S_IDLE);"),
                      ("if (job_valid && !hold) begin", "if (job_valid) begin")],
     'Entzerrer nimmt Auftraege trotz lock an (hold)'),
)


def make_mutant(name, which, old, new=None):
    src = EQ if which == 'eq' else CTX
    txt = open(src).read()
    pairs = old if isinstance(old, list) else [(old, new)]
    for o, n in pairs:
        if txt.count(o) != 1:
            return None
        txt = txt.replace(o, n)
    d = os.path.join(B, 'mut')
    os.makedirs(d, exist_ok=True)
    fn = os.path.join(d, name + '_' + os.path.basename(src))
    with open(fn, 'w') as f:
        f.write(txt)
    return fn


# ---------------------------------------------------------------------------------------------- Simulation
def sim(job):
    """job = (tag, exe, kind, set, mode, sr_port, seed, strobe_mode[, dist])"""
    tag, exe, kind, sname, mode, srp, seed, smode = job[:8]
    dist = job[8] if len(job) > 8 else 0
    m = meta(sname)
    out = os.path.join(B, 'run', tag + '.out')
    rpt = os.path.join(B, 'run', tag + '.rpt')
    args = ['+ops=' + os.path.join(STIM, sname + '.ops'), '+nwords=' + m['nwords'], '+out=' + out, '+rpt=' + rpt,
            '+mode=%d' % mode, '+sr_port=%d' % srp, '+seed=%d' % seed, '+hnap_strobe_mode=%d' % smode,
            '+dist=%d' % dist]
    cmd = (['vvp', '-n', exe] if kind == 'iv' else [exe]) + args
    t0 = time.time()
    rc, txt = run(cmd, log=os.path.join(B, 'run', tag + '.log'), cwd=os.path.join(B, 'run'), timeout=7200)
    res = dict(tag=tag, set=sname, mode=mode, sr_port=srp, seed=seed, kind=kind, dist=dist, rc=rc,
               secs=time.time() - t0,
               passed=('HNAP_TB_RESULT ap26 PASS' in txt) and rc == 0, out=out, rpt=rpt)
    res['cmp'] = os.path.exists(out) and filecmp.cmp(out, os.path.join(STIM, sname + '.exp'), shallow=False)
    res['summary'] = {}
    res['ys'] = []
    if os.path.exists(rpt):
        for line in open(rpt):
            t = line.split()
            if t and t[0] == 'summary':
                res['summary'] = dict(x.split('=', 1) for x in t[1:])
            elif t and t[0] == 'y':
                res['ys'].append(dict(k=int(t[1]), tag=t[2], ctx=int(t[3], 16), pilot=int(t[4]), cyc=int(t[5]),
                                      stb=int(t[6]), ovf=int(t[7]), nsat=int(t[8])))
    m2 = re.search(r'HNAP_TB_RESULT ap26 FAIL fehler=(\d+)', txt)
    res['nerr'] = int(m2.group(1)) if m2 else (0 if res['passed'] else -1)
    return res


def sym_positions(words):
    """Wortindizes der Symbolauftraege (gleiche Zerlegung wie die Testbench)."""
    pos = []
    pc = 0
    while words[pc] >> 56 != 0xFF:
        op = words[pc] >> 56
        if op == 0x01:
            pc += 43
        elif op == 0x02:
            pos.append(pc)
            pc += 149
        elif op in (0x04, 0x05, 0x07):
            pc += 1
        elif op == 0x06:
            pc += 2 + ((words[pc] >> 24) & 63) - ((words[pc] >> 16) & 63)
        elif op == 0x08:
            pc += 2
        else:
            raise ValueError('Befehl %x bei Wort %d' % (op, pc))
    return pos


def sym_blocks(fn):
    """Ausgabedatei -> Liste (ctx, [77 Zeilen]) der Symbolbloecke in Dateifolge."""
    lines = open(fn).read().split('\n')
    out = []
    i = 0
    while i < len(lines):
        if lines[i].startswith('S '):
            out.append((int(lines[i].split()[2], 16), lines[i:i + 77]))
            i += 77
        else:
            i += 1
    return out


def ctx_dumps(lines, i):
    """64 Zeilen 'd c idx wert' ab Zeile i -> (ctx, [64 Werte])."""
    vals = []
    c = None
    for l in lines[i:i + 64]:
        t = l.split()
        assert t[0] == 'd'
        c = int(t[1], 16)
        assert int(t[2], 16) == len(vals)
        vals.append(int(t[3], 16))
    return c, vals


def main():
    t_start = time.time()
    os.makedirs(os.path.join(B, 'run'), exist_ok=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')

    # ---------------------------------------------------------------- K0
    for d in ('vectors', 'vectors_ext'):
        rc, txt = run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], cwd=os.path.join(FPGA, 'ref', d))
        n = sum(1 for l in open(os.path.join(FPGA, 'ref', d, 'SHA256SUMS')) if l.strip())
        record('K0', 'sha256_' + d, rc == 0, 'rc=%d eintraege=%d' % (rc, n))

    # ---------------------------------------------------------------- K9 Lint
    for name, args in (('hnap_eq_track', [EQ]), ('hnap_ctx_ram', [CTX]),
                       ('tb_ap26', ['--tb', '-t', 'tb_ap26', TB, EQ, CTX, COR, DIV, STB])):
        rc, txt = run([LINT] + args, log=os.path.join(B, 'lint_%s.log' % name))
        last = [l for l in txt.splitlines() if l.startswith('HNAP_LINT_RESULT')]
        record('K9', 'lint_' + name, rc == 0, last[-1] if last else 'rc=%d' % rc)

    # ---------------------------------------------------------------- Stimuli
    rc, txt = run([sys.executable, os.path.join(HERE, 'ap26_prep.py'), STIM], log=os.path.join(B, 'prep.log'),
                  env=env)
    record('K1', 'stimuli_golden_model', rc == 0, 'rc=%d' % rc)
    if rc != 0:
        print(txt)
        return finish(t_start)
    # PL-Vorgabe (COMPAT = 0) und Model-Vorgabe (compat, extra_step) ergeben hier dieselben Entzerrer-Eingaenge
    same = {}
    for a, b in (('dlmix_pl', 'dlmix_cm'), ('loop6_pl', 'loop6_cm')):
        la = open(os.path.join(STIM, a + '.ops')).read().split('\n', 1)[1]
        lb = open(os.path.join(STIM, b + '.ops')).read().split('\n', 1)[1]
        same[a] = la == lb
    record('Z0', 'stimuli_pl_gleich_model_vorgabe', all(same.values()),
           ' '.join('%s=%s' % (k, 'gleich' if v else 'verschieden') for k, v in same.items()))

    # ---------------------------------------------------------------- Kompilate
    builds = {}
    with cf.ThreadPoolExecutor(max_workers=NJOBS) as ex:
        fut = {ex.submit(build_vl, 'vl17', 17): 'vl17', ex.submit(build_vl, 'vl14', 14): 'vl14',
               ex.submit(build_iv, 'iv17', 17): 'iv17'}
        muts = {}
        for mu in MUTANTS:
            name, which, what = mu[0], mu[1], mu[-1]
            fn = make_mutant(name, which, *mu[2:-1])
            if fn is None:
                record('K10', 'mutant_' + name + '_anwendbar', False, 'Textstelle nicht eindeutig')
                continue
            muts[name] = what
            if which == 'eq':
                fut[ex.submit(build_vl, name, 17, fn, CTX)] = name
            else:
                fut[ex.submit(build_vl, name, 17, EQ, fn)] = name
        for f in cf.as_completed(fut):
            builds[fut[f]] = f.result()
    for n in ('vl17', 'vl14', 'iv17'):
        record('K9', 'kompilat_' + n, builds[n][0] == 0, 'rc=%d' % builds[n][0])

    # ---------------------------------------------------------------- Simulationen
    jobs = []
    vl17, vl14, iv17 = builds['vl17'][1], builds['vl14'][1], builds['iv17'][1]
    for s in SETS:
        for mode in (0, 1, 2, 3):
            jobs.append(('%s_f17_m%d' % (s, mode), vl17, 'vl', s, mode, 0, 1, 1 if mode == 3 else 0))
        jobs.append(('%s_f17_m1_s2' % s, vl17, 'vl', s, 1, 0, 2, 0))
        jobs.append(('%s_f14_m0' % s, vl14, 'vl', s, 0, 0, 1, 0))
        jobs.append(('%s_f14_m1' % s, vl14, 'vl', s, 1, 0, 3, 0))
    for s in ('loop6_pl', 'two_ab', 'rand', 'func'):
        jobs.append(('%s_f17_m0_srp' % s, vl17, 'vl', s, 0, 1, 1, 0))
        jobs.append(('%s_f17_m1_srp' % s, vl17, 'vl', s, 1, 1, 4, 0))
    for s, mode in (('func', 0), ('zero', 0), ('func', 1), ('rand', 0)):
        jobs.append(('%s_iv_m%d' % (s, mode), iv17, 'iv', s, mode, 0, 1, 0))
    # nebenlaeufige Befehle (Stoerer auf Kontext 15; nicht im Satz rand, der alle 16 Kontexte benutzt)
    for s in SETS:
        if s != 'rand':
            jobs.append(('%s_f17_m1_dist' % s, vl17, 'vl', s, 1, 0, 5, 0, 1))
    # Mutanten: muessen in mindestens einem Satz scheitern
    for name in muts:
        if builds.get(name, (1,))[0] == 0:
            for s in ('func', 'rand', 'zero', 'loop6_pl'):
                jobs.append(('%s_%s' % (name, s), builds[name][1], 'vl', s, 0, 0, 1, 0))
            jobs.append(('%s_loop6_pl_dist' % name, builds[name][1], 'vl', 'loop6_pl', 1, 0, 5, 0, 1))
    # Negativprobe: ein Sollwort (Zelle) im Auftragsstrom gekippt
    neg = os.path.join(STIM, 'neg_func.ops')
    w = open(os.path.join(STIM, 'func.ops')).read().split('\n')
    hdrs = [1 + p for p in sym_positions([int(l, 16) for l in w[1:] if l.strip()])]
    i = hdrs[2] + 68 + 17                      # Sollwert Zelle 17 des dritten Symbolauftrags
    w[i] = '%016x' % (int(w[i], 16) ^ 1)
    open(neg, 'w').write('\n'.join(w))
    shutil.copy(os.path.join(STIM, 'func.meta'), os.path.join(STIM, 'neg_func.meta'))
    shutil.copy(os.path.join(STIM, 'func.exp'), os.path.join(STIM, 'neg_func.exp'))
    jobs.append(('neg_func', vl17, 'vl', 'neg_func', 0, 0, 1, 0))

    results = {}
    with cf.ThreadPoolExecutor(max_workers=NJOBS) as ex:
        for r in ex.map(sim, jobs):
            results[r['tag']] = r
            print('  sim %-28s rc=%-3d pass=%d cmp=%d %.1fs' % (r['tag'], r['rc'], r['passed'], r['cmp'], r['secs']),
                  flush=True)

    regular = {t: r for t, r in results.items() if not t.startswith('m_') and t != 'neg_func'}
    try:
        evaluate(regular, results, muts)
        write_result(regular, results, muts, t_start)
    except Exception as e:                       # Auswertung selbst gescheitert (fehlende Datei o. ae.)
        import traceback
        traceback.print_exc()
        record('K99', 'auswertung', False, repr(e))
    return finish(t_start)


# ---------------------------------------------------------------------------------------------- Auswertung
EV = {}


def evaluate(reg, allr, muts):
    def ok_runs(sname):
        rs = [r for r in reg.values() if r['set'] == sname]
        return rs, sum(r['passed'] and r['cmp'] for r in rs)

    # K1 dl_mix, K2 loop_mcs6: Ebene B exakt in allen Laeufen
    for k, s, what in (('K1', 'dlmix_pl', 'dl_mix'), ('K2', 'loop6_pl', 'loop_mcs6')):
        rs, n = ok_runs(s)
        m = meta(s)
        EV[k] = dict(set=s, runs=len(rs), ok=n, nsym=int(m['nsym']), npilot=int(m['npilot']),
                     subframes=m.get('subframes'), sf=(m.get('sf_first'), m.get('sf_last')),
                     nsoft=int(m['nsoft']), npn=int(m['npn']), nlines=int(m['nlines']),
                     errs=sum(max(r['nerr'], 0) for r in rs))
        record(k, 'ebene_b_%s_alle_laeufe' % what, n == len(rs) and len(rs) > 0,
               'laeufe=%d/%d symbole=%s zeilen=%s' % (n, len(rs), m['nsym'], m['nlines']))

    # K3 Kontextwechsel
    rs, n = ok_runs('two_ab')
    ra, na = ok_runs('two_a')
    rb, nb = ok_runs('two_b')
    record('K3', 'two_ab_two_a_two_b_ebene_b', n == len(rs) and na == len(ra) and nb == len(rb),
           'two_ab %d/%d, two_a %d/%d, two_b %d/%d' % (n, len(rs), na, len(ra), nb, len(rb)))
    ab = sym_blocks(reg['two_ab_f17_m0']['out'])
    a = sym_blocks(reg['two_a_f17_m0']['out'])
    b = sym_blocks(reg['two_b_f17_m0']['out'])
    by = lambda bl, c: [x[1] for x in bl if x[0] == c]
    eq2 = by(ab, 2) == by(a, 2)
    eq5 = by(ab, 5) == by(b, 5)
    eq0 = by(ab, 0) == by(a, 0) + by(b, 0)
    seq = [x[0] for x in ab]
    switches = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1] and seq[i] in (2, 5) and seq[i - 1] in (2, 5))
    EV['K3'] = dict(n2=len(by(ab, 2)), n5=len(by(ab, 5)), n0=len(by(ab, 0)), switches=switches, eq2=eq2, eq5=eq5,
                    eq0=eq0, runs=len(rs))
    record('K3', 'kontextwechsel_gleich_getrennten_laeufen', eq2 and eq5 and eq0 and switches >= 900,
           'ctx2 %d Symbole %s, ctx5 %d Symbole %s, ctx0 %s, Wechsel 2<->5: %d' % (
               len(by(ab, 2)), 'gleich' if eq2 else 'VERSCHIEDEN', len(by(ab, 5)), 'gleich' if eq5 else 'VERSCHIEDEN',
               'gleich' if eq0 else 'VERSCHIEDEN', switches))

    # K4 Soft-Reset: func, Abzug vor/nach dem Soft-Reset ueber sr_*
    lines = open(reg['func_f17_m0']['out']).read().split('\n')
    i = lines.index('s 7')
    c0, before = ctx_dumps(lines, i - 64)
    c1, after = ctx_dumps(lines, i + 1)
    diff = [j for j in range(64) if before[j] != after[j]]
    sr_ok = c0 == 7 and c1 == 7 and diff == [48] and after[48] == 0 and (before[48] & 0x100) and (before[48] & 0xFF)
    EV['K4'] = dict(diff=diff, before48=before[48], after48=after[48])
    record('K4', 'soft_reset_nur_pn_und_first_pilots', sr_ok,
           'geaenderte Worte %s, PILOT vorher %03x (pn=%d fp=%d) nachher %03x' % (
               diff, before[48], before[48] & 0xFF, before[48] >> 8, after[48]))
    srp = [r for t, r in reg.items() if t.endswith('_srp')]
    record('K4', 'soft_reset_tor_gleich_auftragsbit', all(r['passed'] and r['cmp'] for r in srp) and len(srp) == 8,
           '%d/%d Laeufe mit sr_port=1 gleich der Solldatei (loop6_pl: %s Soft-Resets)' % (
               sum(r['passed'] and r['cmp'] for r in srp), len(srp), meta('loop6_pl')['nsoft']))

    # K5 Budget
    cyc = []
    for r in reg.values():
        if r['mode'] != 1:
            cyc += [(y['cyc'], r['tag'], y['pilot']) for y in r['ys']]
    mx = max(c[0] for c in cyc)
    viol = sum(1 for c in cyc if c[0] > BUDGET)
    f17 = [c[0] for c in cyc if '_f17_' in c[1] or '_iv_' in c[1]]
    f14 = [c[0] for c in cyc if '_f14_' in c[1]]
    pil17 = [c[0] for c in cyc if ('_f17_' in c[1]) and c[2] == 1]
    dat17 = [c[0] for c in cyc if ('_f17_' in c[1]) and c[2] == 0]
    pil14 = [c[0] for c in cyc if ('_f14_' in c[1]) and c[2] == 1]
    dat14 = [c[0] for c in cyc if ('_f14_' in c[1]) and c[2] == 0]
    stb = [(r['tag'], max([y['stb'] for y in r['ys']] or [0])) for r in reg.values() if r['mode'] >= 2]
    m1 = [y['cyc'] for r in reg.values() if r['mode'] == 1 for y in r['ys']]
    EV['K5'] = dict(n=len(cyc), mx=mx, viol=viol, f17=(min(f17), max(f17)), f14=(min(f14), max(f14)),
                    pil17=(min(pil17), max(pil17)), dat17=(min(dat17), max(dat17)), pil14=(min(pil14), max(pil14)),
                    dat14=(min(dat14), max(dat14)), stb=stb, m1=(min(m1), max(m1)),
                    stb128=max(s for t, s in stb if '_m2' in t), stb390=max(s for t, s in stb if '_m3' in t))
    record('K5', 'takte_je_symbol_le_3000', viol == 0 and mx <= BUDGET,
           'max %d Takte ueber %d Auftraege (FRAC 17: Pilot %d..%d, Daten %d..%d; FRAC 14: Pilot %d..%d, Daten %d..%d)'
           % ((mx, len(cyc)) + EV['K5']['pil17'] + EV['K5']['dat17'] + EV['K5']['pil14'] + EV['K5']['dat14']))
    record('K5', 'strobe_raster_vor_naechstem_symbol', all(s < 68 for t, s in stb),
           'max %d Strobes (128 Takte) bzw. %d Strobes (390/391) von 68' % (EV['K5']['stb128'], EV['K5']['stb390']))

    # K6 Nullsignal
    rs, n = ok_runs('zero')
    r0 = reg['zero_f17_m0']
    m = meta('zero')
    cases = m['cases'].split('|')
    first = int(m['first_case'])
    ys = r0['ys']
    rows = []
    for j, cname in enumerate(cases):
        y = ys[first + j]
        rows.append((cname, y['pilot'], y['cyc'], y['ovf'], y['nsat']))
    blocks = sym_blocks(r0['out'])
    zero_cells = []
    for j, cname in enumerate(cases):
        if cname.startswith('Z1'):
            cl = [l for l in blocks[first + j][1] if l.startswith('c ')]
            zero_cells.append(all(l.split()[2] == '0000' and l.split()[3] == '0000' for l in cl))
    z1 = [r for r in rows if r[0].startswith('Z1')]
    sat_cases = [r for r in rows if r[0][:2] in ('Z2', 'Z5')]
    hang_free = len(ys) == int(m['nsym']) and r0['passed']
    EV['K6'] = dict(rows=rows, runs=len(rs), ok=n, zero_cells=zero_cells)
    record('K6', 'nullsignal_ebene_b_kein_haengen', n == len(rs) and hang_free and all(r[2] <= BUDGET for r in rows),
           'laeufe %d/%d, %d Auftraege mit done, max %d Takte' % (n, len(rs), len(ys), max(r[2] for r in rows)))
    record('K6', 'nullsignal_kehrwert_gesaettigt_zellen_gesaettigt',
           all(r[3] == 40 for r in z1) and all(zero_cells) and all(r[4] > 0 for r in sat_cases),
           'Z1: Dividierer-Ueberlauf %s/40, Zellen = 0: %s; gesaettigte Zellen Z2/Z5: %s' % (
               ','.join(str(r[3]) for r in z1), all(zero_cells), ','.join(str(r[4]) for r in sat_cases)))

    # K7 Binden
    def bind_check(out, cmdline, uid):
        lines = open(out).read().split('\n')
        i = lines.index(cmdline)
        c0, ctx0_before = ctx_dumps(lines, i - 64)
        v = lines[i + 1]
        c1, user = ctx_dumps(lines, i + 2)
        c2, ctx0_after = ctx_dumps(lines, i + 66)
        diff = [j for j in range(64) if user[j] != ctx0_before[j]]
        return dict(ok=(c0 == 0 and c1 == uid and c2 == 0 and diff == [42] and user[42] == 0 and ctx0_before[42] != 0
                        and ctx0_after == ctx0_before), diff=diff, nref0=ctx0_before[42], valid=v)
    b1 = bind_check(reg['func_f17_m0']['out'], 'k 17', 7)
    b2 = bind_check(reg['loop6_pl_f17_m0']['out'], 'k 12', 2)
    EV['K7'] = dict(func=b1, loop=b2)
    record('K7', 'binden_uebernimmt_alles_ausser_fensterlage', b1['ok'] and b2['ok'],
           'func: abweichende Worte %s (NREF Quelle %08x -> 0), %s; loop6: %s (NREF %08x -> 0), %s' % (
               b1['diff'], b1['nref0'], b1['valid'], b2['diff'], b2['nref0'], b2['valid']))
    rs, n = ok_runs('func')
    record('K7', 'binden_loeschen_verwerfen_ebene_b', n == len(rs), 'laeufe %d/%d' % (n, len(rs)))

    # K8 Strobe-Vertrag (VR): alle Betriebsarten identisch
    groups = {}
    for r in reg.values():
        groups.setdefault(r['set'], []).append(r)
    bad = []
    for s, rs in groups.items():
        ref = rs[0]['out']
        for r in rs:
            if not (os.path.exists(r['out']) and filecmp.cmp(ref, r['out'], shallow=False)):
                bad.append(r['tag'])
    EV['K8'] = dict(n=len(reg), bad=bad)
    record('K8', 'ausgaben_identisch_dicht_zufall_strobe128_strobe390', not bad and all(r['passed'] for r in reg.values()),
           '%d Laeufe (8 Saetze x Betriebsarten 0/1/2/3, Zufall 2 Saaten, FRAC 14, sr_port, Stoerer, iverilog), abweichend: %s' % (
               len(reg), bad or 'keiner'))

    # K12 Verriegelung Entzerrer <-> Kontext-RAM unter nebenlaeufigen Befehlen
    dr = [r for r in reg.values() if r['dist']]
    gs = lambda key: sum(int(r['summary'].get(key, 0)) for r in dr)
    EV['K12'] = dict(runs=len(dr), ok=sum(r['passed'] and r['cmp'] for r in dr), ops=gs('stoerer'),
                     hold=gs('hold_warten'), claim=gs('claim_warten'), viol=gs('verriegelung_verletzt'))
    e = EV['K12']
    record('K12', 'zusatz_verriegelung_nebenlaeufige_befehle',
           e['runs'] == len(SETS) - 1 and e['ok'] == e['runs'] and e['hold'] > 0 and e['claim'] > 0 and e['viol'] == 0,
           'laeufe %d/%d, Stoerbefehle %d, Takte Auftrag wartet auf lock %d, Takte Befehl wartet auf Entzerrer %d, '
           'Verletzungen %d' % (e['ok'], e['runs'], e['ops'], e['hold'], e['claim'], e['viol']))

    # Z1 Zufall/Extremwerte (Zusatz)
    rs, n = ok_runs('rand')
    m = meta('rand')
    record('K11', 'zusatz_zufall_extremwerte_ebene_b', n == len(rs), 'laeufe %d/%d, %s Symbole in %s+4 Kontextbelegungen' % (
        n, len(rs), m['nsym'], m['contexts']))

    # K10 Negativproben und Mutanten
    ng = allr['neg_func']
    record('K10', 'negativprobe_sollwort_gekippt', (not ng['passed']) and ng['rc'] != 0 and ng['nerr'] == 1,
           'rc=%d fehler=%d' % (ng['rc'], ng['nerr']))
    exp = os.path.join(STIM, 'func.exp')
    alt = os.path.join(B, 'neg_func_exp.txt')
    t = open(exp).read().split('\n')
    t[200] = t[200][:-1] + ('0' if t[200][-1] != '0' else '1')
    open(alt, 'w').write('\n'.join(t))
    record('K10', 'negativprobe_solldatei_gekippt', not filecmp.cmp(reg['func_f17_m0']['out'], alt, shallow=False),
           'cmp meldet Abweichung')
    det = {}
    for name, what in muts.items():
        rs = [r for tg, r in allr.items() if tg.startswith(name + '_')]
        det[name] = (what, [r['set'] + (' (Stoerer)' if r['dist'] else '') for r in rs
                            if not (r['passed'] and r['cmp'])], len(rs))
    EV['K10'] = det
    record('K10', 'mutanten_erkannt', all(len(v[1]) > 0 and v[2] == 5 for v in det.values()) and len(det) == len(MUTANTS),
           '%d/%d Mutanten scheitern' % (sum(len(v[1]) > 0 for v in det.values()), len(MUTANTS)))


# ---------------------------------------------------------------------------------------------- Protokoll
def write_result(reg, allr, muts, t_start):
    with open(os.path.join(B, 'checks.txt'), 'w') as f:
        for k, n, ok, v in checks:
            f.write('%s %s %s %s\n' % (k, 'PASS' if ok else 'FAIL', n, v))
    synth = os.path.join(HERE, 'synth_result.txt')
    synth_txt = open(synth).read() if os.path.exists(synth) else '(nicht vorhanden; make synth)'
    hard = [c for c in checks if c[0].startswith('K')]
    allok = all(c[2] for c in hard)
    L = []
    w = L.append
    w('# AP-26 – Entzerrer, Pilot-Nachführung, Kontexte: Ergebnisprotokoll')
    w('')
    w('Erzeugt von `tb/ap26/run_ap26.py` (Aufruf `make -C tb/ap26 all`) am %s, Laufzeit %.0f s. Alle Zahlen sind '
      'Messwerte dieses Laufs (`build/checks.txt`, `build/run/*.rpt`).' % (time.strftime('%Y-%m-%d %H:%M'),
                                                                            time.time() - t_start))
    w('')
    w('**Gesamtergebnis: %s** (Exit-Code von `make all` = %d).' % (
        'alle harten Kriterien erfüllt' if allok else 'NICHT alle harten Kriterien erfüllt', 0 if allok else 1))
    w('')
    w('## 1. Lieferumfang')
    w('')
    w('| Datei | Inhalt |')
    w('|---|---|')
    w('| `rtl/hnap_eq_track.v` | Entzerrer `Z = X·R`, Pilot-Fit, CFO-Regler, Korrektur `e^{−jθ}/g`; bitgleich zu `model/hnap_fxp/eq_track.py` |')
    w('| `rtl/hnap_ctx_ram.v` | 16 Kontexte × 64 × 36 bit (1 RAMB36), Tor A Entzerrer, Tor B Kanalschätzung/Lader/Anlegen/`CTX_CMD`/Soft-Reset/Fenster CTX |')
    w('| `tb/ap26/tb_ap26.v` | Testbench (Verilator und iverilog): Auftragsstrom mit eingebetteten Sollwerten, X-Strom als eigener Prozess, Bremsen, Strobe-Raster |')
    w('| `tb/ap26/ap26_prep.py` | Stimuli und Sollwerte aus dem Golden-Model (Ebene B): Mitschnitt von `rx_top.run_ue/run_bs`, synthetische Sätze |')
    w('| `tb/ap26/run_ap26.py`, `Makefile` | Abnahme (`make all`), Protokoll; `make synth` informative OOC-Synthese (`synth_ooc.tcl`) |')
    w('| `docs/abweichungen/ap26.md` | Schnittstellen, Präzisierungen, Abweichungen gegenüber ARCH |')
    w('')
    w('## 2. Abnahmekriterien (PLAN §3, AP-26)')
    w('')
    w('| Nr. | Kriterium laut Plan | Messwert | Ergebnis |')
    w('|---|---|---|---|')
    e1, e2 = EV['K1'], EV['K2']
    ok = lambda ks: all(c[2] for c in checks if c[0] in ks)
    res = lambda ks: 'erfüllt' if ok(ks) else '**nicht erfüllt**'
    w('| K1 | Ebene B exakt über 16 Subframes `dl_mix` | alle %d Entzerrer-Aufträge, die der Model-UE-Empfänger in den %s Subframes (%s…%s) ausführt (%d Pilot-Symbole, 2 Akquisitionen): Zellen (64 je Symbol), `p0`, `p1`, `g0`, `g1`, `Δθ`, Reglerkorrektur, `p1` roh, Kontextworte 40…49 und NCO-Zustand bitgleich; %d/%d Läufe (Betriebsarten 0…3, zwei Zufallssaaten, FRAC 17 und 14) ohne Abweichung, Ausgabedatei = Solldatei des Models (cmp) | %s |' % (
        e1['nsym'], e1['subframes'], e1['sf'][0], e1['sf'][1], e1['npilot'], e1['ok'], e1['runs'], res(('K1',))))
    w('| K2 | Ebene B exakt über 48 Subframes `loop_mcs6` | alle %d Aufträge des Model-BS-Empfängers über die 48 Subframes (1 RA-Symbol im Suchkontext, danach Binden an Nutzer 2 und 467 Nutzersymbole in %s Subframes; %d Soft-Resets, %d PN-Resets): bitgleich, %d/%d Läufe (Betriebsarten 0…3, zwei Zufallssaaten, FRAC 17 und 14, Soft-Reset über `sr_*`) | %s |' % (
        e2['nsym'], e2['subframes'], e2['nsoft'], e2['npn'], e2['ok'], e2['runs'], res(('K2',))))
    e3 = EV['K3']
    w('| K3 | Kontextwechsel je Symbol zwischen zwei Nutzern = zwei getrennte Läufe | Strom `two_ab`: Nutzer A (`loop_mcs6`, Kontext 2) und B (`loop_mcs6_ch`, Kanal mit CFO, Kontext 5) abwechselnd, %d Wechsel 2↔5; Symbolblöcke je Kontext gleich den getrennten Läufen `two_a`/`two_b` (Kontext 2: %d, Kontext 5: %d, Kontext 0: %d Blöcke) und gleich dem Model (Ebene B, im Paket erzeugt) | %s |' % (
        e3['switches'], e3['n2'], e3['n5'], e3['n0'], res(('K3',))))
    e4 = EV['K4']
    w('| K4 | Soft-Reset setzt nur Pilot-PN und `first_pilots_received` | Abzug aller 64 Worte vor/nach Soft-Reset über `sr_*` (Kontext 7): geändert nur Wort %s (PILOT %03x → %03x); dazu 38 Soft-Resets im `loop_mcs6`-Ablauf über `job_soft_rst` und – gleiche Ausgabe – über `sr_*` (8/8 Läufe) | %s |' % (
        e4['diff'], e4['before48'], e4['after48'], res(('K4',))))
    e5 = EV['K5']
    w('| K5 | ≤ 3 000 Takte je Symbol | Auftragsannahme → `done`, Rechenwerke direkt angeschlossen: max **%d** Takte über %d Aufträge; FRAC 17 (gemeinsamer Dividierer): Pilot-Symbol %d…%d, Datensymbol %d…%d; FRAC 14: Pilot %d…%d, Daten %d…%d. Strobe-Raster: Auftrag fertig nach ≤ %d (128 Takte) bzw. ≤ %d (390/391) von 68 Strobes | %s |' % (
        (e5['mx'], e5['n']) + e5['pil17'] + e5['dat17'] + e5['pil14'] + e5['dat14'] + (e5['stb128'], e5['stb390'], res(('K5',)))))
    e6 = EV['K6']
    z1 = [r for r in e6['rows'] if r[0].startswith('Z1')]
    w('| K6 | Pilot-Symbol ohne Signal liefert gesättigte Zellen und kein Hängen | Satz `zero` (Tabelle §4): Pilot-Symbol mit X ≡ 0 → `g0 = 0`, `g` auf 1 begrenzt, Kehrwert gesättigt (Dividierer-Überlauf %s von 40 Trägern), Zellen = 0 (Model ebenso); mit Signal auf den Datenträgern bei Piloten ≈ 0 bzw. nach einem Nullsignal-Pilot gesättigte Zellen (Z2, Z5); alle %d Aufträge mit `done`, max %d Takte; bitgleich zum Model | %s |' % (
        ','.join(str(r[3]) for r in z1), len(e6['rows']) + 20, max(r[2] for r in e6['rows']), res(('K6',))))
    e7 = EV['K7']
    w('| K7 | Binden übernimmt `R`, NCO, `φ\'`, `p1\'`, `g\'`, `g1\'`, aber nicht die Fensterlage | `CTX_CMD` binden, Abzug Quelle (Kontext 0) vorher / Ziel nachher (64 Worte): abweichend nur Wort %s (NREF %08x → 0); `R[0..39]`, THETA, DTHETA, P0, P1, G0, G1, CNT, PILOT, REXP gleich; ebenso im echten Ablauf `loop_mcs6` (Wort %s); Folge-Symbole im gebundenen Kontext bitgleich zum Model | %s |' % (
        e7['func']['diff'], e7['func']['nref0'], e7['loop']['diff'], res(('K7',))))
    w('')
    w('Regeln aus PLAN §1:')
    w('')
    w('| Regel | Prüfung | Ergebnis |')
    w('|---|---|---|')
    w('| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` und `ref/vectors_ext` | %s |' % res(('K0',)))
    w('| 4 drei Werkzeugstufen | `tools/lint.sh` auf `hnap_eq_track.v`, `hnap_ctx_ram.v` (ohne `--tb`) und die Testbench (`--tb`) | %s |' % res(('K9',)))
    w('| 5 Strobe-Vertrag (VR-Module) | %d Läufe: dichteste Folge, Zufallspausen mit Bremsblöcken an CORDIC/Dividierer (2 Saaten), ein X-Wert je Strobe im Raster 128 und 390/391, FRAC 14, Soft-Reset über `sr_*`, nebenläufige Befehle (Störer), iverilog: alle Ausgabedateien identisch | %s |' % (
        EV['K8']['n'], res(('K8',))))
    w('| 6 Budget | Taktzahlen je Auftrag (K5), Strobe-Budget, `err_x_busy` = 0, `err_cmd_ovr` = 0 in allen Läufen | %s |' % res(('K5',)))
    w('| 3 selbstprüfend | gekipptes Sollwort → Exit-Code ≠ 0; gekippte Solldatei → cmp-Abweichung; %d RTL-Mutanten (§5) | %s |' % (
        len(MUTANTS), res(('K10',))))
    e12 = EV['K12']
    w('| Zusatz | Verriegelung `ctx_claim`/`hold`/`lock`: Störer-Prozess löst während der Symbolrechnung %d Soft-Resets/Anlegen/Löschen auf dem freien Kontext 15 aus (%d Läufe, Betriebsart 1); Aufträge warteten %d Takte auf `lock`, Befehle %d Takte auf den Entzerrer; nie `busy` und `lock` zugleich (%d Verletzungen); Ausgabedateien unverändert | %s |' % (
        e12['ops'], e12['runs'], e12['hold'], e12['claim'], e12['viol'], res(('K12',))))
    w('| Zusatz | Satz `rand` (Ebene B, im Paket erzeugt): zufällige Kontextzustände und Eingänge über alle 16 Kontexte, Schiebung der Z-Bildung im ganzen Bereich von `rexp` s7, Sättigung s24/s16, g-Begrenzung, PN-Umlauf, `dcnt`-Sättigung | %s |' % res(('K11',)))
    w('')
    w('## 3. Taktzahlen (gemessen)')
    w('')
    w('Takte von der Auftragsannahme (`job_valid & job_ready`) bis zum Takt mit `done`, Rechenwerke direkt angeschlossen '
      '(Betriebsarten 0, 2, 3); datenunabhängig bis auf ±4 Takte.')
    w('')
    w('| Konfiguration | Pilot-Symbol | Datensymbol |')
    w('|---|---|---|')
    w('| `hnap_divu` FRAC = 17 (gemeinsamer Dividierer, ARCH §6.8 N3) | %d…%d | %d…%d |' % (e5['pil17'] + e5['dat17']))
    w('| `hnap_divu` FRAC = 14 | %d…%d | %d…%d |' % (e5['pil14'] + e5['dat14']))
    w('| Betriebsart 1 (Bremsen, nachgebildeter Arbiter; nur gemeldet) | %d…%d (alle Symbole) | |' % e5['m1'])
    w('')
    w('Aufteilung (FRAC 17, aus dem Ablauf): Kontext lesen 9, Z-Bildung 160 Produkte + 6 Kette, je Pilot CORDIC-Vektor '
      '24 + Handshake + 7 Produkte (8×), Geradenfit 4 × 7, p1-Filter 6, Regler 4, Korrektur 40 Träger zu je Division '
      '42 + 2 (CORDIC-Drehung 26 läuft daneben), 24 NULL-Zellen, Zurückschreiben 7. Streng seriell wären es ≈ 3 100 '
      '(ARCH §7); die parallele Division/Drehung hält die Grenze.')
    w('')
    w('## 4. Pilot-Symbol ohne Signal (Satz `zero`, Kontext 3 nach 20 echten Symbolen aus `dl_mix`)')
    w('')
    w('| Fall | Pilot | Takte | Dividierer-Überlauf (von 40) | gesättigte Zellen (I oder Q = ±Vollausschlag) |')
    w('|---|---|---:|---:|---:|')
    for r in e6['rows']:
        w('| %s | %d | %d | %d | %d |' % r)
    w('')
    w('„Gesättigt“: `g` wird auf 1 LSB (2^−20) begrenzt, der Kehrwert `ig` auf 2^17 − 1 (Dividierer-Überlauf), jede '
      'Zelle `sat16`. Bei X ≡ 0 ist die Zelle 0 (Rotation von 0), genau wie im normativen Model; sobald auf den '
      'Datenträgern Signal liegt (Z2, Z5) laufen die Zellen in die Sättigung. Kein Fall hängt (Watchdog 100 000 Takte '
      'nie ausgelöst, jede Rechnung hat datenunabhängige Latenz).')
    w('')
    w('## 5. Negativproben und Mutanten')
    w('')
    w('| Mutant | Änderung | scheitert in Satz |')
    w('|---|---|---|')
    for name, (what, sets, n) in EV['K10'].items():
        w('| `%s` | %s | %s |' % (name, what, ', '.join(sets) if sets else '**keinem**'))
    w('')
    w('## 6. Synthese (informativ, kein Abnahmekriterium)')
    w('')
    w('`make -C tb/ap26 synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns; Schätzung nach der Synthese):')
    w('')
    w('```')
    w(synth_txt.strip())
    w('```')
    w('')
    w('## 7. Abweichungen / Präzisierungen')
    w('')
    w('Vollständig in `docs/abweichungen/ap26.md`. Kurzfassung: Ports von `hnap_eq_track` und `hnap_ctx_ram` '
      'festgelegt (Client-Ports für CORDIC/Dividierer nach N3; `x_free`; Verriegelung `ctx_claim`/`hold`/`lock`); im '
      'Kontext steht statt `last_pilot` der gesättigte Abstand `dcnt`; NREF des Ziels wird beim Binden 0; Zellen-'
      'Ausgabe aller 64 Bins in aufsteigender Folge. Model und Vorgängermodule unverändert.')
    w('')
    w('## 8. OFFEN')
    w('')
    w('- Arbiter für CORDIC/Dividierer/Lader (ARCH §6.8 N3/N4) gehört zu AP-27; hier direkt angeschlossen bzw. mit '
      'Bremsen nachgebildet. Unter Last eines anderen Auftraggebers wächst die Taktzahl (Betriebsart 1: bis %d).' % e5['m1'][1])
    w('- Zeitliche Trennung, die der Zusammenbau (AP-27) einhalten muss: Fenster des nächsten Symbols eines Kontexts '
      'erst nach `done` laden (DTHETA wird erst beim Zurückschreiben aktuell); `r_*`/`nco_wr` nicht auf den Kontext '
      'eines laufenden Auftrags; X-Strom nur bei `x_free = 1`.')
    w('- Fensterlage eines gebundenen Kontexts: NREF = 0 nach dem Binden; der Lader nimmt für Nutzersymbole den '
      'Beginn des BS-Symbols (ARCH §5.4). Das prüft erst AP-28 im Verbund.')
    w('- Zeitverhalten/Ressourcen nur nach Synthese geschätzt, nicht platziert (maßgeblich AP-41). LUT-Zahl über der '
      'Gruppenschätzung von ARCH §7 (siehe §6 und `docs/abweichungen/ap26.md` A5).')
    w('- Nicht stimuliert: `err_cmd_ovr` (zweiter `CTX_CMD`-Puls, solange einer aussteht; die Testbench wartet '
      'jeweils `cmd_busy = 0` ab), Schreibzugriffe auf das Fenster CTX (werden wie Lesezugriffe beantwortet), '
      '`rst` mitten in einem Auftrag.')
    w('')
    w('## 9. Einzelprüfungen dieses Laufs')
    w('')
    w('```')
    for k, n, okk, v in checks:
        w('%s %s %s %s' % (k, 'PASS' if okk else 'FAIL', n, v))
    w('```')
    w('')
    w('Läufe (Satz, Betriebsart, Ergebnis, Sekunden):')
    w('')
    w('```')
    for t in sorted(allr):
        r = allr[t]
        s = r['summary']
        w('%-26s rc=%-3d pass=%d cmp=%d symbole=%s maxc_pilot=%s maxc_daten=%s strobe_max=%s %.1fs' % (
            t, r['rc'], r['passed'], r['cmp'], s.get('symbole', '-'), s.get('maxc_pilot', '-'),
            s.get('maxc_daten', '-'), s.get('strobe_max', '-'), r['secs']))
    w('```')
    with open(os.path.join(HERE, 'RESULT.md'), 'w') as f:
        f.write('\n'.join(L) + '\n')


def finish(t_start):
    hard = [c for c in checks if c[0].startswith('K')]
    bad = [c for c in hard if not c[2]]
    print('AP-26: %d Pruefungen, %d fehlgeschlagen, %.0f s' % (len(hard), len(bad), time.time() - t_start))
    for c in bad:
        print('  FAIL', c)
    return 0 if not bad and hard else 1


if __name__ == '__main__':
    sys.exit(main())
