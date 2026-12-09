#!/usr/bin/env python3
"""
run_ap28.py - Abnahmelauf AP-28 (Empfangskette BS, Random Access): alle Kriterien pruefen, RESULT.md schreiben.
Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.

  python3 run_ap28.py [--quick]     --quick: kleine Auswahl, ohne UE-Regression und Mutanten (kein RESULT.md)
Umgebung: AP28_JOBS (gleichzeitige Prozesse, Vorgabe 16)

Ablauf:
  K0   Vektorbestand (sha256sum -c) von ref/vectors und ref/vectors_ext
  K1   drei Werkzeugstufen (tools/lint.sh): rtl/hnap_slotctl_bs.v, rtl/hnap_rx_chain.v (mit Untermodulen),
       tb_ap28.v und die aus tb/ap27/tb_ap27.v abgeleitete UE-Testbench build/gen/tb_ap28_ue.v
  BS   Verilator-Kompilat tb_ap28; je Fall Erwartung aus dem Model (ap28_gen.py), Lauf in beiden
       Strobe-Rastern (128 fest, 390/391), Auswertung ap28_check.py
  UE   Regression: hnap_rx_chain mit role_rx = 1 gegen die AP-27-Faelle (ap27_gen.py/ap27_check.py, nur
       gelesen; Basis-, SYNC_LOSS- und Kanal-Saetze, beide Raster)
  NEG  verfaelschte Erwartung / Budgetzaehler; RTL-Mutanten muessen erkannt werden
"""
import concurrent.futures as cf
import gzip
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(HERE, 'build')
ROM = os.path.join(ROOT, 'rtl', 'rom')
REF = os.path.join(ROOT, 'ref')
AP27 = os.path.join(ROOT, 'tb', 'ap27')
JOBS = int(os.environ.get('AP28_JOBS', '16'))
PY = sys.executable

RTL = ['hnap_rx_chain', 'hnap_slotctl', 'hnap_slotctl_bs', 'hnap_rx_ringbuf', 'hnap_rx_load', 'hnap_nco',
       'hnap_fft64', 'hnap_sync', 'hnap_chest', 'hnap_eq_track', 'hnap_ctx_ram', 'hnap_cordic', 'hnap_divu',
       'hnap_rx_backend', 'hnap_cellfifo', 'hnap_softbuf', 'hnap_descr_crc', 'hnap_demap_soft', 'hnap_viterbi27',
       'hnap_crc_liquid', 'hnap_scrambler', 'hnap_rxq_pack', 'hnap_cellmap', 'hnap_timebase', 'hnap_symtab',
       'hnap_ilv_rom']
D_SWEEP = list(range(0, 141))
D_EXTRA = [204, 272, 300, 340, 408, 476, 500, 544, 612, 680, 681, 700]
D_C1 = [0, 5, 67, 68, 69, 136, 204, 680]
D_DATA = [5, 68, 136, 300, 680]
D_NEG = [-1, -5, -30, -68, -100]
UE_BASE = ['dl_mix'] + ['dl_mcs%d' % m for m in range(7)]
UE_CH = ['dlch_mix'] + ['dlch_mcs%d_cfo%s' % (m, s) for m in range(7) for s in 'pn']

# Mutanten: (Name, Datei, alt, neu, Fall) - jede muss vom Pruefablauf erkannt werden
MUTANTS = [
    ('M1_ra_fenster_nutzer', 'hnap_slotctl_bs', "wire           h_ra    = (h_sf == 3'd0) && (h_sym >= 6'd48);",
     "wire           h_ra    = (h_sf == 3'd0) && (h_sym == 6'd48);", 't_two_p'),
    ('M2_rach_timing_off1', 'hnap_slotctl_bs', "localparam [31:0] RT_OFF   = 32'd339;",
     "localparam [31:0] RT_OFF   = 32'd340;", 'r_10'),
    ('M3_k68_compat_ignoriert', 'hnap_slotctl_bs', "wire        do_rach = in_win && !(compat_k68 && off68 && rt_pos);",
     "wire        do_rach = in_win;", 'r_68_c1'),
    ('M4_fensterende', 'hnap_slotctl_bs', "localparam [31:0] D_MAX    = 32'd1020;",
     "localparam [31:0] D_MAX    = 32'd1021;", 'r_681'),
    ('M5_nref_gebunden', 'hnap_slotctl_bs', "ld_job_nref   <= rach_r ? nco_nref : base_r;",
     "ld_job_nref   <= nco_nref;", 'd_5'),
    ('M6_kein_soft_reset', 'hnap_slotctl_bs', "eq_job_soft_rst <= !rach_r && r_first;",
     "eq_job_soft_rst <= 1'b0;", 'b_loop_mcs0_c0'),
    ('M7_binden_ungeprueft', 'hnap_rx_chain',
     "wire        cmd_pass  = ctx_cmd_stb && (!cmd_bind || (bs_c0_ok && !role_rx));",
     "wire        cmd_pass  = ctx_cmd_stb;", 'n_m5'),
    ('M8_extra_step_immer', 'hnap_slotctl_bs', "(compat_extra && !off68)", "compat_extra", 'f_0_c1'),
    ('M9_paritaet_vertauscht', 'hnap_slotctl_bs', "wire [39:0] asg_w   = sf_r[0] ? lat_assign1 : lat_assign0;",
     "wire [39:0] asg_w   = sf_r[0] ? lat_assign0 : lat_assign1;", 't_two'),
    ('M10_ulctrl_nibble', 'hnap_slotctl_bs', "wire [3:0]  u_ctrl  = asg_w[{3'b100, e_slot[0], 2'b00} +: 4];",
     "wire [3:0]  u_ctrl  = asg_w[{3'b100, 1'b0, 2'b00} +: 4];", 't_two'),
    ('M11_ul_mcs_fest', 'hnap_slotctl_bs', "bj_mcs    <= (jtype_r == J_UL) ? ut_mcs : 3'd0;",
     "bj_mcs    <= 3'd0;", 'm_ulmix'),
    ('M12_kein_pn_reset', 'hnap_slotctl_bs', "eq_job_pn_rst   <= !rach_r && r_pnr;", "eq_job_pn_rst   <= 1'b0;",
     'b_loop_mcs6_c0'),
    ('M13_rach_endemarke_ohne_timing', 'hnap_slotctl_bs',
     "cf_data   <= rach_r ? {rach_timing, sync_e[37:22]} : 32'd0;", "cf_data   <= rach_r ? {16'd0, sync_e[37:22]} : 32'd0;",
     'r_300'),
]


def sh(cmd, cwd=None, log=None, timeout=None):
    p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout)
    out = p.stdout.decode(errors='replace')
    if log:
        with open(log, 'w') as f:
            f.write(out)
    return p.returncode, out


class Crit:
    def __init__(self):
        self.rows = []

    def add(self, cid, text, ok, meas):
        self.rows.append((cid, text, bool(ok), meas))
        print('%-6s %-4s %s | %s' % (cid, 'ok' if ok else 'FAIL', text, meas))
        sys.stdout.flush()


# ------------------------------------------------------------------------------------------------ Bau
def build(top, srcs, outdir):
    os.makedirs(outdir, exist_ok=True)
    cmd = ['verilator', '--binary', '--timing', '-O3', '-Wno-fatal', '-Wno-lint', '-Wno-style', '--top-module',
           top, '-Mdir', os.path.join(outdir, 'obj'), '-o', top, '-CFLAGS', '-O2', '-j', '8'] + srcs
    rc, _ = sh(cmd, log=os.path.join(outdir, 'build.log'))
    exe = os.path.join(outdir, 'obj', top)
    return rc == 0 and os.path.exists(exe), exe


def rtl_srcs(tb, override=None):
    srcs = [tb, os.path.join(ROOT, 'tb', 'common', 'hnap_tb_strobe.v')]
    for m in RTL:
        srcs.append(override[m] if override and m in override else os.path.join(ROOT, 'rtl', m + '.v'))
    return srcs


def make_ue_tb():
    """UE-Testbench: tb/ap27/tb_ap27.v mit hnap_rx_chain (role_rx = 1) statt hnap_rx_top."""
    src = open(os.path.join(AP27, 'tb_ap27.v')).read()
    reps = [
        ('module tb_ap27;', 'module tb_ap28_ue;'),
        ('    hnap_rx_top dut (', '    hnap_rx_chain dut ('),
        (".tb_stb(tb_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),\n",
         ".tb_stb(tb_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),\n"
         "        .role_rx(1'b1), .rx_sym_start(rx_sym_start), .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym),\n"
         "        .rx_smp(rx_smp), .lat_assign0(40'd0), .lat_assign1(40'd0), .ut_user(), .ut_valid(1'b0),\n"
         "        .ut_mcs(3'd0),\n"),
        (".err_budget(err_budget),\n", ".err_budget(err_budget), .ev_rach(), .rach_timing(),\n"),
    ]
    s = src
    for a, b in reps:
        if s.count(a) != 1:
            raise RuntimeError('tb_ap27.v: Ersetzung nicht eindeutig: %r' % a[:50])
        s = s.replace(a, b)
    s = ('// tb_ap28_ue.v - ERZEUGT von tb/ap28/run_ap28.py aus tb/ap27/tb_ap27.v (AP-27, unveraendert gelesen):\n'
         '// hnap_rx_chain (AP-28) mit role_rx = 1 statt hnap_rx_top; BS-Eingaenge fest. UE-Regression.\n') + s
    d = os.path.join(BUILD, 'gen')
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, 'tb_ap28_ue.v')
    open(f, 'w').write(s)
    return f


# ------------------------------------------------------------------------------------------------ Faelle BS
def case(name, spec, compat=0, grp='ra', blind=False, patch=False):
    return dict(name=name, spec=spec, compat=compat, grp=grp, blind=blind, patch=patch)


def cases(quick):
    out = []
    V = os.path.join(REF, 'vectors')
    X = os.path.join(REF, 'vectors_ext')
    for s in ('loop_mcs0', 'loop_mcs6'):
        for c in (0, 1):
            out.append(case('b_%s_c%d' % (s, c), 'set:' + os.path.join(V, s), c, 'base'))
    if not quick:
        for s in ('loop_mcs0_ext', 'loop_mcs6_ext', 'loop_mcs0_ta', 'loop_mcs6_ch'):
            out.append(case('x_' + s, 'set:' + os.path.join(X, s), 0, 'ext'))
    ds = D_SWEEP + D_EXTRA if not quick else [0, 5, 10, 67, 68, 69, 136, 300, 680, 681, 700]
    for D in ds:
        out.append(case('r_%d' % D, 'ra:%d' % D, 0, 'ra'))
    for D in (D_C1 if not quick else [68]):
        out.append(case('r_%d_c1' % D, 'ra:%d' % D, 1, 'ra'))
    for D in (D_DATA if not quick else [5]):
        out.append(case('d_%d' % D, 'rad:%d' % D, 0, 'rad'))
    for D in ((68, 136) if not quick else ()):
        out.append(case('d_%d_c1' % D, 'rad:%d' % D, 1, 'rad'))
    for D in ((0, 5, 68) if not quick else (0,)):
        for cc in (0, 1):
            out.append(case('f_%d%s' % (D, '_c1' if cc else ''), 'rac:%d' % D, cc, 'rad'))
    for D in (D_NEG if not quick else [-5]):
        out.append(case('n_m%d' % -D, 'neg:%d' % D, 0, 'neg', blind=True))
    out.append(case('w_beyond', 'beyond', 0, 'beyond'))
    out.append(case('t_two', 'two', 0, 'two'))
    out.append(case('t_two_p', 'two', 0, 'two', patch=True))
    out.append(case('m_ulmix', 'ulmix', 0, 'ulmix'))
    return out


def case_files(c):
    pre = os.path.join(BUILD, 'cases', c['name'])
    return pre, [pre + e for e in ('.stim.hex', '.asg.hex', '.mcs.hex', '.bind.hex', '.exp.gz', '.json.gz')]


def gen(c):
    pre, fl = case_files(c)
    if all(os.path.exists(f) for f in fl):
        return 0, 'vorhanden'
    args = [PY, os.path.join(HERE, 'ap28_gen.py'), c['spec'], pre, '--compat', str(c['compat'])]
    if c['blind']:
        args.append('--blind')
    rc, out = sh(args)
    return rc, out.strip().splitlines()[-1] if out.strip() else ''


def run(c, mode, exe, tag='', keep=False):
    """Ein Lauf; die Ausgabe der Testbench geht ueber eine FIFO direkt in gzip (Plattenplatz)."""
    pre = os.path.join(BUILD, 'cases', c['name'])
    rd = os.path.join(BUILD, 'runs' + tag)
    os.makedirs(rd, exist_ok=True)
    o = os.path.join(rd, '%s_m%d' % (c['name'], mode))
    nsmp = sum(1 for _ in open(pre + '.stim.hex'))
    fifo = o + '.fifo'
    for f in (fifo, o + '.out', o + '.out.gz'):
        if os.path.exists(f):
            os.remove(f)
    os.mkfifo(fifo)
    gz = subprocess.Popen('exec gzip -1 -c < "%s" > "%s.out.gz"' % (fifo, o), shell=True)
    t0 = time.time()
    args = [exe, '+stim=' + pre + '.stim.hex', '+asg=' + pre + '.asg.hex', '+mcs=' + pre + '.mcs.hex',
            '+bind=' + pre + '.bind.hex', '+nsmp=%d' % nsmp, '+out=' + fifo, '+stat=' + o + '.stat',
            '+hnap_strobe_mode=%d' % mode, '+compat=%d' % (0x29 if c['compat'] else 0)]
    if c['blind']:
        args.append('+blind')
    if c['patch']:
        args.append('+st_patch')
    rc, out = sh(args, cwd=ROM, log=o + '.log')
    dt = time.time() - t0
    try:
        fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
    except OSError:
        pass
    gz.wait()
    os.remove(fifo)
    rc2, out2 = sh([PY, os.path.join(HERE, 'ap28_check.py'), pre, o + '.out.gz', o + '.stat', o + '.res.json'])
    ok = rc == 0 and rc2 == 0 and gz.returncode == 0
    if ok and not keep:
        os.remove(o + '.out.gz')
    res = None
    try:
        res = json.load(open(o + '.res.json'))
    except (OSError, ValueError):
        pass
    return dict(name=c['name'], grp=c['grp'], mode=mode, rc_sim=rc, rc_chk=rc2, ok=ok, res=res, sec=dt,
                msg=out2.strip().splitlines()[-1] if out2.strip() else out[-300:])


KEEP = ('b_loop_mcs0_c0', 'r_10', 'n_m5')


def case_job(c, exe):
    rc, msg = gen(c)
    if rc != 0:
        return [dict(name=c['name'], grp=c['grp'], mode=m, rc_sim=-1, rc_chk=-1, ok=False, res=None, sec=0.0,
                     msg='Erwartung: ' + msg) for m in (0, 1)]
    rs = [run(c, m, exe) for m in (0, 1)]
    if all(r['ok'] for r in rs) and c['grp'] in ('ra', 'ext') and c['name'] not in KEEP and \
            not any(m[4] == c['name'] for m in MUTANTS):
        for f in case_files(c)[1]:
            try:
                os.remove(f)
            except OSError:
                pass
    return rs


# ------------------------------------------------------------------------------------------------ UE-Regression
def ue_cases():
    out = []
    v = os.path.join(REF, 'vectors')
    x = os.path.join(REF, 'vectors_ext')
    for s in UE_BASE:
        for c in (0, 1):
            out.append(dict(name='b_%s_c%d' % (s, c), spec='set:' + os.path.join(v, s), compat=c,
                            set=os.path.join(v, s), noisy=False))
    out.append(dict(name='l_dl_mix', spec='loss:' + os.path.join(v, 'dl_mix'), compat=0, set=None, noisy=False))
    for s in UE_CH:
        out.append(dict(name='x_' + s, spec='set:' + os.path.join(x, s), compat=0, set=os.path.join(x, s),
                        noisy=True))
    return out


def ue_job(c, exe):
    cd = os.path.join(BUILD, 'ue', 'cases')
    rd = os.path.join(BUILD, 'ue', 'runs')
    os.makedirs(cd, exist_ok=True)
    os.makedirs(rd, exist_ok=True)
    pre = os.path.join(cd, c['name'])
    fl = [pre + e for e in ('.stim.hex', '.mcs.hex', '.exp.gz', '.json.gz')]
    if not all(os.path.exists(f) for f in fl):
        rc, out = sh([PY, os.path.join(AP27, 'ap27_gen.py'), c['spec'], pre, '--compat', str(c['compat'])])
        if rc != 0:
            return [dict(name=c['name'], mode=m, ok=False, res=None, msg='Erwartung: ' + out[-200:], sec=0.0)
                    for m in (0, 1)]
    nsmp = sum(1 for _ in open(pre + '.stim.hex'))
    rs = []
    for mode in (0, 1):
        o = os.path.join(rd, '%s_m%d' % (c['name'], mode))
        fifo = o + '.fifo'
        for f in (fifo, o + '.out.gz'):
            if os.path.exists(f):
                os.remove(f)
        os.mkfifo(fifo)
        gz = subprocess.Popen('exec gzip -1 -c < "%s" > "%s.out.gz"' % (fifo, o), shell=True)
        t0 = time.time()
        rc, out = sh([exe, '+stim=' + pre + '.stim.hex', '+mcs=' + pre + '.mcs.hex', '+nsmp=%d' % nsmp,
                      '+out=' + fifo, '+stat=' + o + '.stat', '+hnap_strobe_mode=%d' % mode,
                      '+compat=%d' % (33 if c['compat'] else 0)], cwd=ROM, log=o + '.log')
        dt = time.time() - t0
        try:
            fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
            os.close(fd)
        except OSError:
            pass
        gz.wait()
        os.remove(fifo)
        args = [PY, os.path.join(AP27, 'ap27_check.py'), pre, o + '.out.gz', o + '.stat', o + '.res.json']
        if c['set']:
            args += ['--set', c['set']]
        if c['noisy']:
            args += ['--noisy']
        rc2, out2 = sh(args)
        ok = rc == 0 and rc2 == 0
        if ok:
            os.remove(o + '.out.gz')
        res = None
        try:
            res = json.load(open(o + '.res.json'))
        except (OSError, ValueError):
            pass
        rs.append(dict(name=c['name'], mode=mode, ok=ok, res=res, sec=dt,
                       msg=out2.strip().splitlines()[-1] if out2.strip() else out[-200:]))
    if all(r['ok'] for r in rs) and c['name'].startswith('x_'):
        for f in fl:
            try:
                os.remove(f)
            except OSError:
                pass
    return rs


# ------------------------------------------------------------------------------------------------ Ablauf
def main(argv):
    quick = '--quick' in argv
    t_start = time.time()
    os.makedirs(os.path.join(BUILD, 'cases'), exist_ok=True)
    C = Crit()
    summ = dict(quick=quick)

    # ---- K0 Vektorbestand
    rc1, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors'))
    rc2, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors_ext'))
    nv = sum(1 for _ in open(os.path.join(REF, 'vectors', 'SHA256SUMS')))
    nx = sum(1 for _ in open(os.path.join(REF, 'vectors_ext', 'SHA256SUMS')))
    C.add('K0', 'Vektorbestand unveraendert (ref/vectors, ref/vectors_ext; PLAN §1 Regel 7)', rc1 == 0 and rc2 == 0,
          'vectors %d Dateien rc=%d, vectors_ext %d Dateien rc=%d' % (nv, rc1, nx, rc2))

    # ---- K1 Lint
    lint = os.path.join(ROOT, 'tools', 'lint.sh')
    ue_tb = make_ue_tb()
    lints = [
        ('hnap_rx_chain (+slotctl, slotctl_bs)', ['-t', 'hnap_rx_chain', '-y', os.path.join(ROOT, 'rtl'),
                                                   os.path.join(ROOT, 'rtl', 'hnap_rx_chain.v'),
                                                   os.path.join(ROOT, 'rtl', 'hnap_slotctl.v'),
                                                   os.path.join(ROOT, 'rtl', 'hnap_slotctl_bs.v')]),
        ('hnap_slotctl_bs allein', ['-t', 'hnap_slotctl_bs', os.path.join(ROOT, 'rtl', 'hnap_slotctl_bs.v'),
                                    os.path.join(ROOT, 'rtl', 'hnap_cellmap.v')]),
        ('tb_ap28 (--tb)', ['--tb', '-t', 'tb_ap28', '-y', os.path.join(ROOT, 'rtl'), '-y',
                            os.path.join(ROOT, 'tb', 'common'), os.path.join(HERE, 'tb_ap28.v')]),
        ('tb_ap28_ue (--tb)', ['--tb', '-t', 'tb_ap28_ue', '-y', os.path.join(ROOT, 'rtl'), '-y',
                               os.path.join(ROOT, 'tb', 'common'), ue_tb]),
    ]
    lr = []
    allok = True
    for i, (nm, a) in enumerate(lints):
        rc, o = sh(['bash', lint] + a, log=os.path.join(BUILD, 'lint_%d.log' % i))
        last = [l for l in o.splitlines() if l.startswith('HNAP_LINT_RESULT')][-1:] or ['?']
        lr.append('%s: %s' % (nm, last[0]))
        allok = allok and rc == 0
    C.add('K1', 'drei Werkzeugstufen (iverilog -Wall, verilator --lint-only -Wall, xvlog), PLAN §1 Regel 4', allok,
          '; '.join(lr))

    # ---- Bau
    ok_b, exe = build('tb_ap28', rtl_srcs(os.path.join(HERE, 'tb_ap28.v')), os.path.join(BUILD, 'vl_main'))
    ok_u, exe_ue = build('tb_ap28_ue', rtl_srcs(ue_tb), os.path.join(BUILD, 'vl_ue'))
    if not (ok_b and ok_u):
        C.add('BAU', 'Verilator-Kompilate', False, 'Bau fehlgeschlagen (build/vl_main, build/vl_ue)')
        return finish(C, summ, t_start, quick)

    # ---- BS-Faelle
    cl = cases(quick)
    order = sorted(cl, key=lambda c: {'base': 0, 'ext': 0, 'two': 1, 'ulmix': 1, 'beyond': 2, 'rad': 2, 'neg': 2,
                                      'ra': 3}[c['grp']])
    results = []
    gfail = []
    with cf.ThreadPoolExecutor(JOBS) as ex:
        futs = [ex.submit(case_job, c, exe) for c in order]
        if not quick:
            ucl = ue_cases()
            ufuts = [ex.submit(ue_job, c, exe_ue) for c in sorted(ucl, key=lambda c: c['name'][0] != 'x')]
        for f in cf.as_completed(futs):
            for r in f.result():
                results.append(r)
                if not r['ok']:
                    print('  LAUF FAIL %s m%d: %s' % (r['name'], r['mode'], r['msg']))
                    sys.stdout.flush()
                    if r['msg'].startswith('Erwartung'):
                        gfail.append(r['name'])
        ures = []
        if not quick:
            for f in cf.as_completed(ufuts):
                for r in f.result():
                    ures.append(r)
                    if not r['ok']:
                        print('  UE FAIL %s m%d: %s' % (r['name'], r['mode'], r['msg']))
                        sys.stdout.flush()
    C.add('GEN', 'Erwartungen aus dem Golden-Model erzeugt (ap28_gen.py, rx_top.BsRx)', not gfail,
          '%d Faelle, Fehler: %s' % (len(cl), sorted(set(gfail))[:5]))
    byk = {(r['name'], r['mode']): r for r in results}
    json.dump(results, open(os.path.join(BUILD, 'results.json'), 'w'))
    evaluate(C, summ, cl, byk)
    if not quick:
        ue_eval(C, summ, ucl, ures)
        negative(C, summ, cl, exe)
    return finish(C, summ, t_start, quick)


def agg(rs, key):
    tot, fail = 0, 0
    for r in rs:
        if r['res'] is None:
            continue
        tot += r['res']['cnt'].get(key, 0)
        fail += r['res']['fail'].get(key, 0)
    return tot, fail


def vmax(rs, key):
    v = [r['res']['val'].get(key) for r in rs if r['res'] and r['res']['val'].get(key) is not None]
    return max(v) if v else None


def val(byk, name, key, mode=0):
    r = byk.get((name, mode))
    return r['res']['val'].get(key) if r and r['res'] else None


def evaluate(C, summ, cl, byk):
    allr = list(byk.values())
    names = [c['name'] for c in cl]
    missing = [k for k in [(n, m) for n in names for m in (0, 1)] if k not in byk]
    runs_ok = [r for r in allr if r['rc_sim'] == 0 and r['res'] is not None and r['res']['cnt'].get('LAUF', 0) > 0
               and r['res']['fail'].get('LAUF', 0) == 0]
    C.add('LAUF', 'alle Laeufe regulaer beendet, Einspeisung deckungsgleich mit t_abs, kein Epochenbefehl der BS',
          not missing and len(runs_ok) == len(allr), '%d von %d Laeufen (%d Faelle x 2 Raster)' % (
              len(runs_ok), len(allr), len(cl)))
    loops = [r for r in allr if r['grp'] in ('base', 'ext')]
    # K2 RACH wie events.txt
    t, f = agg(loops, 'K_rach_ev')
    at = ['%s %s' % (n, val(byk, n, 'rach_at')) for n in names if n.startswith(('b_', 'x_')) and n.endswith(
        ('_c0', '_ext', '_ta', '_ch'))]
    C.add('K2', 'RACH erkannt im selben Subframe/Symbol wie events.txt mit rach_timing = 0 (loop_mcs0/6; dazu '
          'loop_*_ext, loop_mcs0_ta: 10, loop_mcs6_ch: 6)', t > 0 and f == 0,
          '%d Pruefungen, fehlgeschlagen %d; [sf, sym, rach_timing] je Satz: %s' % (t, f, '; '.join(at)))
    # K3 Association Request
    t, f = agg(allr, 'K_assoc')
    t2, f2 = agg([r for r in allr if r['grp'] in ('ra', 'rad', 'beyond', 'ulmix')], 'K_delay')
    C.add('K3', 'Association Request 07 00 e6 (loop-Saetze = b4; ul_rach als C-TX-Quelle)', t > 0 and f == 0,
          'loop: %d Pruefungen, fehlgeschlagen %d; RA-Faelle mit ul_rach: %d Pruefungen (timing + Bytes), '
          'fehlgeschlagen %d' % (t, f, t2, f2))
    # K4 UL-Kanaele = b4
    t, f = agg(loops, 'K_ul_b4')
    det = ['%s %s' % (n, val(byk, n, 'ul_b4')) for n in names if n.startswith(('b_', 'x_'))]
    d1 = sum(val(byk, n, 'd1_checked') or 0 for n in names if n.startswith(('b_', 'x_')))
    ok4 = t > 0 and f == 0 and val(byk, 'b_loop_mcs0_c0', 'ul_b4') == [74, 74, 74] and \
        val(byk, 'b_loop_mcs6_c0', 'ul_b4') == [38, 38, 38]
    C.add('K4', 'nach CTX_CMD alle UL-Kanaele bytegleich zu b4 (MCS 0: 74, MCS 6: 38 Kanaele)', ok4,
          '%d Pruefungen, fehlgeschlagen %d; [richtig, empfangen, b4] je Satz: %s; Zuweisung (Kopfzeilen) = UL-Nibbles '
          'des DLCTRL aus d1 in %d Subframes' % (t, f, '; '.join(det), d1))
    summ['k4'] = det
    # K5 Verzoegerungen 0...140, k*68, COMPAT.rach_drop_k68
    sw = [n for n in names if n.startswith('r_') and not n.endswith('_c1')]
    sw_ok = []
    sw_bad = []
    for n in sw:
        D = int(n[2:])
        rr = [byk.get((n, m)) for m in (0, 1)]
        good = all(r and r['res'] and r['res']['fail'].get('K_delay', 0) == 0 and r['res']['cnt'].get('K_delay', 0) > 0
                   for r in rr)
        (sw_ok if good else sw_bad).append(D)
    rng = [D for D in range(0, 141)]
    in_rng = all(D in sw_ok for D in rng)
    k68 = [(D, val(byk, 'r_%d' % D, 'rach')) for D in (68, 136)]
    k68c = [(D, val(byk, 'r_%d_c1' % D, 'rach'), val(byk, 'r_%d_c1' % D, 'acq_rt')) for D in (68, 136, 204, 680)]
    c1_ok = all(byk.get((n, m)) and byk[(n, m)]['ok'] for n in names if n.endswith('_c1') and n.startswith('r_')
                for m in (0, 1))
    C.add('K5', 'eingespeiste Verzoegerung 0...140 -> rach_timing = Verzoegerung, auch bei 68 und 136 (mit '
          'COMPAT.rach_drop_k68 verworfen wie Referenz/Model)', in_rng and c1_ok and not sw_bad,
          '%d Verzoegerungen 0...140 und %s: rach_timing = D in %d, abweichend %s; ohne COMPAT [D, RA-Paket '
          '(timing, crc, Bytes)]: %s; mit COMPAT 0x29 [D, RA-Pakete, Akquisition]: %s' % (
              len(rng), D_EXTRA, len(sw_ok), sw_bad[:8], k68, k68c))
    # K6 zwei Nutzer
    t, f = agg([r for r in allr if r['grp'] == 'two'], 'K_two')
    C.add('K6', 'zwei Nutzer in benachbarten Slots (Model-TX, Nutzer 2/3, verschiedene Verzoegerung/Pegel/CFO)',
          t > 0 and f == 0, '%d Pruefungen, fehlgeschlagen %d; UL-Kanaele richtig/gesendet %s, Slotpaare '
          'benachbart mit verschiedenen Nutzern %s; RA rach_timing %s' % (
              t, f, val(byk, 't_two', 'two_ul'), val(byk, 't_two', 'adjacent_pairs'), val(byk, 't_two', 'acq_rt')))
    # K7 RA-Fenster ohne Nutzerempfang
    t, f = agg(allr, 'K_rawin')
    t2, f2 = agg([r for r in allr if r['grp'] == 'two'], 'K_two')
    C.add('K7', 'im RA-Fenster (RX-sf 0, sym >= 48) kein Nutzerempfang, auch wenn UL-Slot 3 zugewiesen ist (auch mit '
          'Symboltabelle, die dort DATA fuehrt: t_two_p)', t > 0 and f == 0 and f2 == 0,
          '%d Pruefungen (Nutzersymbole im RA-Fenster je Lauf = 0) in %d Laeufen, fehlgeschlagen %d; Slot 3 von '
          'sf 0 (Frame 2) Nutzer 2 zugewiesen und gesendet: nicht empfangen' % (t, len(allr), f))
    # K8 ueber das Fensterende
    t, f = agg([r for r in allr if r['grp'] == 'beyond'], 'K_beyond')
    beyond = [(D, val(byk, 'r_%d' % D, 'rach')) for D in (680, 681, 700)]
    C.add('K8', 'RA-Symbol ueber das Fensterende verworfen, Suchkontext am naechsten Fensterbeginn zurueckgesetzt',
          t > 0 and f == 0 and all(byk.get(('r_%d' % D, m), {}).get('ok') for D in (680, 681, 700) for m in (0, 1)),
          'w_beyond: %d Pruefungen, fehlgeschlagen %d (Frame 0 D = 700 verworfen, Frame 1 D = 3 erkannt und gebunden, '
          'Neustart der Suche je Fenster; Frame 2 D = 690: Akquisition in Symbol 63, verworfen, danach Nutzer 2 in sf 1 '
          'empfangen); Grenze [D, RA-Pakete]: %s' % (t, f, beyond))
    # K9 zu fruehes UE
    t, f = agg([r for r in allr if r['grp'] == 'neg'], 'K_neg')
    neg = [(n, val(byk, n, 'rach'), val(byk, n, 'CMD_SUPPRESSED'), val(byk, n, 'CTX_VALID_END'))
           for n in names if n.startswith('n_')]
    C.add('K9', 'zu fruehes UE (rach_timing < 0) mit negativem timing gemeldet und nicht gebunden', t > 0 and f == 0,
          '%d Pruefungen, fehlgeschlagen %d; [Fall, RA-Paket (timing, crc, Bytes), unterdrueckte CTX_CMD, ctx_valid '
          'am Ende]: %s' % (t, f, neg))
    # K10 300
    r300 = val(byk, 'r_300', 'rach')
    C.add('K10', 'Verzoegerung 300 Abtastwerte wird als 300 gemeldet (s16 in W3)', r300 is not None and
          len(r300) == 1 and r300[0][0] == 300 and byk.get(('r_300', 0), {}).get('ok') and
          byk.get(('r_300', 1), {}).get('ok'), 'r_300: RA-Paket %s; d_300 (mit Datenslot): %s' % (
              r300, val(byk, 'd_300', 'rach')))
    # K11 BS-Symbolraster
    t, f = agg(allr, 'K_raster')
    nus = sum(r['res']['val'].get('n_user_sym', 0) for r in allr if r['res'] and r['mode'] == 0)
    C.add('K11', 'gebundener Kontext empfaengt im BS-Symbolraster (Fensterende = Symbolende smp 67 der RX-Zeitbasis, '
          'nref = Symbolbeginn)', t > 0 and f == 0 and nus > 0,
          '%d Pruefungen, fehlgeschlagen %d; %d Nutzersymbole je Raster geprueft' % (t, f, nus))
    # K12 Ebene B
    t, f = agg(allr, 'K_zwischen')
    nE = sum(r['res']['val'].get('n_E', 0) for r in allr if r['res'] and r['mode'] == 0)
    nS = sum(r['res']['val'].get('n_sym', 0) for r in allr if r['res'] and r['mode'] == 0)
    nA = sum(r['res']['val'].get('n_acq', 0) for r in allr if r['res'] and r['mode'] == 0)
    nP = sum(r['res']['val'].get('PACKETS', 0) or 0 for r in allr if r['res'] and r['mode'] == 0)
    C.add('K12', 'Zwischenwerte = Model exakt (Sync-Auswertungen, Akquisitionen, R, Kontexte, Zellen, Auftraege, '
          'Softbits, Dekoder, Pakete, CTX_CMD/ctx_valid; Schalter wie das RTL)', t > 0 and f == 0,
          '%d Vergleiche in %d Laeufen, abweichend %d; je Raster: %d Sync-Auswertungen, %d Akquisitionen, %d Symbole, '
          '%d Pakete' % (t, len(allr), f, nE, nA, nS, nP))
    summ['k12'] = dict(cmp=t, fail=f, nE=nE, nA=nA, nS=nS, nP=nP)
    # K13 Ebene A (C-/Model-TX)
    t, f = agg(allr, 'K_bytes')
    t2, f2 = agg(allr, 'K_ulmix')
    C.add('K13', 'C-TX/Model-TX -> HDL-RX: alle empfangenen Kanaele = gesendete Bytes, CRC richtig (ul_rach, ul_mix '
          'als zusaetzliche UL-Quelle, Model-TX)', t > 0 and f == 0 and t2 > 0 and f2 == 0,
          '%d Kanal-Pruefungen, fehlgeschlagen %d; ul_mix: %s UL-Kanaele richtig/gesendet' % (
              t, f, val(byk, 'm_ulmix', 'ulmix_ul')))
    # K14 Budget
    r0 = [r for r in allr if r['mode'] == 0]
    r1 = [r for r in allr if r['mode'] == 1]
    t0, f0 = agg(r0, 'K_budget')
    t1, f1 = agg(r1, 'K_budget')
    meas = dict((k, (vmax(r0, k), vmax(r1, k))) for k in ('MAX_ACQ_LAG', 'MAX_SYM_LAG', 'MAX_EQ_CLK', 'MAX_CHEST_CLK',
                                                         'MAX_DEC_LAG', 'MAX_SYM_CLK', 'MAX_LD_WAIT', 'MAX_FIFO'))
    summ['budget'] = meas
    C.add('K14', 'keine Budget-Assertion bei 128 Takten je Abtastwert (Fenster im Ring, Akquisition vor s + 68, Symbol '
          'vor dem naechsten fertig, kein FIFO-Ueberlauf, Paket vor Ende + 15 Symbole, kein FFT-Ueberlauf)',
          t0 > 0 and f0 == 0 and f1 == 0, '128: %d Pruefungen, fehlgeschlagen %d; 390/391: %d / %d; max. Rueckstand '
          'Akquisition %s, Symbol %s Abtastwerte (128/390), Entzerrer %s Takte, Kanalschaetzung %s Takte, Paket %s '
          'Abtastwerte nach Kanalende, Symbol-FIFO %s' % (t0, f0, t1, f1, meas['MAX_ACQ_LAG'], meas['MAX_SYM_LAG'],
                                                         meas['MAX_EQ_CLK'][0], meas['MAX_CHEST_CLK'][0],
                                                         meas['MAX_DEC_LAG'], meas['MAX_FIFO']))
    # K15 Strobe-Vertrag
    same, diff = 0, []
    for n in names:
        a, b = byk.get((n, 0)), byk.get((n, 1))
        if a and b and a['res'] and b['res'] and a['res']['digest'] == b['res']['digest']:
            same += 1
        else:
            diff.append(n)
    C.add('K15', 'Strobe-Vertrag: 128 fest und 390/391 im Wechsel liefern identische Ausgaben (je Kategorie)',
          not diff, '%d von %d Faellen identisch%s' % (same, len(names), (', verschieden: %s' % diff[:5]) if diff else ''))
    # Zaehler/Ereignisse
    t, f = agg(allr, 'K_zaehler')
    t2, f2 = agg(allr, 'K_bind')
    C.add('K16', 'Ereignisse/Zaehler: IRQ RACH und CNT_RACH je gemeldetem Request, CNT_SYNC je Akquisition; '
          'Bindung nur nach Meldung mit timing >= 0', t > 0 and f == 0 and f2 == 0,
          '%d + %d Pruefungen, fehlgeschlagen %d + %d' % (t, t2, f, f2))
    summ['time'] = dict(('%s_m%d' % (r['name'], r['mode']), round(r['sec'], 1)) for r in allr)
    summ['cases'] = [(r['name'], r['mode'], r['res']['val'].get('SYMBOLS') if r['res'] else None,
                      r['res']['val'].get('PACKETS') if r['res'] else None,
                      sum(r['res']['cnt'].values()) if r['res'] else None,
                      r['res']['nfail'] if r['res'] else None, round(r['sec'], 1)) for r in allr]


def ue_eval(C, summ, ucl, ures):
    byk = {(r['name'], r['mode']): r for r in ures}
    tot = sum(sum(r['res']['cnt'].values()) for r in ures if r['res'])
    fail = sum(r['res']['nfail'] for r in ures if r['res'])
    ok = [r for r in ures if r['ok']]
    same = 0
    for c in ucl:
        a, b = byk.get((c['name'], 0)), byk.get((c['name'], 1))
        if a and b and a['res'] and b['res'] and a['res']['digest'] == b['res']['digest']:
            same += 1
    slots = []
    for s in UE_BASE:
        r = byk.get(('b_%s_c0' % s, 0))
        if r and r['res']:
            slots.append('%s %s/%s' % (s, r['res']['val'].get('slots_ok'), r['res']['val'].get('slots_sent')))
    good = len(ok) == len(ures) == 2 * len(ucl) and same == len(ucl) and fail == 0
    C.add('K17', 'Regression UE: hnap_rx_chain mit role_rx = 1 erfuellt die AP-27-Pruefungen (tb_ap27.v, '
          'ap27_gen/ap27_check unveraendert; Basis-, SYNC_LOSS- und Kanal-Saetze, beide Raster)', good,
          '%d von %d Laeufen bestanden (%d Faelle), %d Einzelpruefungen, fehlgeschlagen %d, Raster identisch %d/%d; '
          'Slots %s' % (len(ok), len(ures), len(ucl), tot, fail, same, len(ucl), ', '.join(slots)))
    summ['ue'] = dict(runs=len(ures), ok=len(ok), checks=tot, fail=fail, same=same, slots=slots,
                      time=dict(('%s_m%d' % (r['name'], r['mode']), round(r['sec'], 1)) for r in ures))


# ------------------------------------------------------------------------------------------------ Negativproben
def negative(C, summ, cl, exe):
    nd = os.path.join(BUILD, 'neg')
    os.makedirs(nd, exist_ok=True)
    cm = dict((c['name'], c) for c in cl)
    rows = []
    base = cm['b_loop_mcs0_c0']
    run(base, 0, exe, tag='_neg', keep=True)
    o = os.path.join(BUILD, 'runs_neg', 'b_loop_mcs0_c0_m0')
    pre = os.path.join(BUILD, 'cases', 'b_loop_mcs0_c0')
    for nm, pat in (('Zelle', 'C '), ('Paket', 'P '), ('Akquisition', 'A '), ('Symbolfolge', 'Y '), ('ctx_valid', 'V '),
                    ('rach_timing', 'Q ')):
        lines = gzip.open(pre + '.exp.gz', 'rt').read().splitlines()
        idx = [i for i, l in enumerate(lines) if l.startswith(pat)]
        i = idx[len(idx) // 2]
        t = lines[i].split()
        if pat == 'P ':
            t[-1] = '%08x' % (int(t[-1], 16) ^ 0x01)
        else:
            t[-1] = str(int(t[-1]) + 1)
        lines[i] = ' '.join(t)
        npre = os.path.join(nd, 'exp_' + nm)
        open(npre + '.exp', 'w').write('\n'.join(lines) + '\n')
        info = json.load(gzip.open(pre + '.json.gz', 'rt'))
        if pat == 'P ':
            info['chans'][len(info['chans']) // 2]['words'][-1] ^= 1
        json.dump(info, open(npre + '.json', 'w'))
        rc, _ = sh([PY, os.path.join(HERE, 'ap28_check.py'), npre, o + '.out.gz', o + '.stat', npre + '.res.json'])
        rows.append(('verfaelschte Erwartung: %s' % nm, rc != 0))
    st = open(o + '.stat').read()
    for k in ('SYM_LATE', 'JOB_NOT_OK', 'FIFO_ERR', 'RA_USER', 'TB_MIS', 'CELL_OVF'):
        f = os.path.join(nd, 'stat_' + k)
        open(f, 'w').write(st.replace('%s=0' % k, '%s=1' % k))
        rc, _ = sh([PY, os.path.join(HERE, 'ap28_check.py'), pre, o + '.out.gz', f, f + '.res.json'])
        rows.append(('Budget-/Pruefzaehler %s = 1' % k, rc != 0))

    def mut(m):
        name, mod, old, new, case_name = m
        md = os.path.join(BUILD, 'mut', name)
        os.makedirs(md, exist_ok=True)
        src = open(os.path.join(ROOT, 'rtl', mod + '.v')).read()
        if src.count(old) != 1:
            return name, False, 'Ersetzung nicht eindeutig (%d)' % src.count(old)
        f = os.path.join(md, mod + '.v')
        open(f, 'w').write(src.replace(old, new))
        okb, mexe = build('tb_ap28', rtl_srcs(os.path.join(HERE, 'tb_ap28.v'), {mod: f}), md)
        if not okb:
            return name, False, 'Bau fehlgeschlagen'
        c = cm[case_name]
        gen(c)
        rr = run(c, 0, mexe, tag='_mut_' + name)
        for fn in os.listdir(os.path.join(BUILD, 'runs_mut_' + name)):
            if fn.endswith('.out.gz'):
                os.remove(os.path.join(BUILD, 'runs_mut_' + name, fn))
        return name, not rr['ok'], '%s: %s' % (case_name, rr['msg'])
    with cf.ThreadPoolExecutor(min(JOBS, len(MUTANTS))) as ex:
        for name, ok, msg in ex.map(mut, MUTANTS):
            rows.append(('Mutant %s erkannt (%s)' % (name, msg[:140]), ok))
    summ['neg'] = rows
    n_ok = sum(1 for _, ok in rows if ok)
    C.add('K18', 'Negativproben: verfaelschte Erwartung, Budget-/Pruefzaehler und RTL-Mutanten werden erkannt',
          n_ok == len(rows) and len(rows) >= 20, '%d von %d erkannt' % (n_ok, len(rows)))


# ------------------------------------------------------------------------------------------------ Ende
def finish(C, summ, t_start, quick):
    dt = time.time() - t_start
    nfail = sum(1 for r in C.rows if not r[2])
    summ['crit'] = C.rows
    summ['dauer_s'] = round(dt)
    json.dump(summ, open(os.path.join(BUILD, 'summary.json'), 'w'), indent=1, default=str)
    if not quick:
        sh([PY, os.path.join(HERE, 'ap28_report.py')])
    print('AP28_RESULT %s (%d Kriterien, %d nicht erfuellt, %.0f s)' % ('PASS' if nfail == 0 else 'FAIL',
                                                                        len(C.rows), nfail, dt))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
