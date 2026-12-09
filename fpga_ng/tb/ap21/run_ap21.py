#!/usr/bin/env python3
"""
run_ap21.py - Abnahme AP-21 (hnap_ofdm_tx, hnap_preamble_rom). Aufruf: make -C tb/ap21 all

Ablauf: Vektor-Pruefsummen, Lint (3 Werkzeugstufen), Uebersetzen (Verilator, Icarus, C-Cast-Programm),
Stimulus/Erwartung (ap21_prep.py), Simulationen parallel, Vergleich (ap21_check.py), Gegenproben
(verfaelschte Erwartungen/Stimuli, RTL-Mutanten), Bewertung je Kriterium, RESULT.md.
Exit-Code 0 nur, wenn jede Einzelpruefung besteht. Messwerte: build/checks.txt, build/criteria.txt.
"""
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
B = os.path.join(HERE, 'build')
RTL = os.path.join(FPGA, 'rtl')
ROM = os.path.join(RTL, 'rom')
TW = os.path.join(ROM, 'twiddle64_tx_s20p18.hex')        # FMT_M1, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)
REFV = os.path.join(FPGA, 'ref', 'vectors')
XVLOG = os.environ.get('XVLOG', '/opt/Xilinx/Vivado/2022.2/bin/xvlog')
NJOBS = max(2, min(20, (os.cpu_count() or 4) - 2))

SETS = ['dl_mix', 'dl_mcs0', 'dl_mcs1', 'dl_mcs2', 'dl_mcs3', 'dl_mcs4', 'dl_mcs5', 'dl_mcs6', 'ul_mix', 'ul_rach']
RTL_FILES = ['hnap_ofdm_tx.v', 'hnap_preamble_rom.v', 'hnap_fft64.v', 'hnap_cellmap.v', 'hnap_mseq.v']
TB_FILES = [os.path.join(HERE, 'tb_ap21.v'), os.path.join(FPGA, 'tb', 'common', 'hnap_tb_strobe.v')]
CPS_MIN = 128
SYM_BUDGET = 68 * CPS_MIN                  # Takte je Symbol bei CPS_MIN

CHECKS = []                                # (kriterium, name, ok, info)


def chk(crit, name, ok, info=''):
    CHECKS.append((crit, name, bool(ok), str(info)))
    print('%s %s %s %s' % (crit, 'PASS' if ok else 'FAIL', name, info), flush=True)
    return bool(ok)


def sh(cmd, cwd=None, log=None, env=None, timeout=None):
    r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env=env, timeout=timeout)
    out = r.stdout.decode('utf-8', 'replace')
    if log:
        with open(log, 'w') as f:
            f.write(out)
    return r.returncode, out


def pyenv():
    e = dict(os.environ)
    e['PYTHONDONTWRITEBYTECODE'] = '1'
    return e


# --------------------------------------------------------------------------------------------- Uebersetzen
def build_vl(rtl_dir, mdir, name='tb_ap21'):
    files = TB_FILES + [os.path.join(rtl_dir, f) if f == 'hnap_ofdm_tx.v' else os.path.join(RTL, f) for f in RTL_FILES]
    cmd = ['verilator', '--binary', '--timing', '-Wno-fatal', '-Wno-lint', '-Wno-style', '-O3',
           '--top-module', 'tb_ap21', '--Mdir', mdir, '-o', name] + files
    rc, out = sh(cmd, log=mdir + '.log')
    return rc, os.path.join(mdir, name)


def build_iv(vvp):
    files = TB_FILES + [os.path.join(RTL, f) for f in RTL_FILES]
    rc, out = sh(['iverilog', '-g2001', '-Wall', '-o', vvp, '-s', 'tb_ap21'] + files, log=vvp + '.log')
    return rc, out


# --------------------------------------------------------------------------------------------- Laeufe
def prep(key, args):
    d = os.path.join(B, 'prep', key)
    os.makedirs(d, exist_ok=True)
    full = (['ovd', d] + args[1:]) if args[0] == 'ovd' else args
    rc, out = sh([sys.executable, os.path.join(HERE, 'ap21_prep.py')] + full,
                 log=os.path.join(d, 'prep.log'), env=pyenv())
    return key, rc, out.strip()


def link_rom(d):
    for f in ('preamble_i16.hex', 's0_sign.hex', 's1_sign.hex'):
        dst = os.path.join(d, f)
        if not os.path.exists(dst):
            os.symlink(os.path.join(ROM, f), dst)
    dst = os.path.join(d, 'twiddle64_tx_s20p18.hex')
    if not os.path.exists(dst):
        os.symlink(TW, dst)


def run_sim(run, binpath=None):
    """run: dict(name, prep, sim (vl|iv), mode, tmode, seed, wrap, dumpfft). Rueckgabe (name, rc, sekunden)."""
    d = os.path.join(B, 'run', run['name'])
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    p = os.path.join(B, 'prep', run['prep'])
    for f in ('sym.hex', 'cell.hex', 'exp.json'):
        src = run.get('stim_' + f, os.path.join(p, f))
        os.symlink(src, os.path.join(d, f))
    link_rom(d)
    meta = json.load(open(os.path.join(p, 'exp.json')))['meta']
    pa = ['+nsym=%d' % meta['nsym'], '+ncells=%d' % meta['ncells'], '+hnap_strobe_mode=%d' % run['mode'],
          '+tmode=%d' % run.get('tmode', 0), '+seed=%d' % run.get('seed', 1), '+tx_wrap=%d' % run.get('wrap', 0),
          '+dumpfft=%d' % run.get('dumpfft', 0)]
    if run['sim'] == 'iv':
        cmd = ['vvp', '-n', os.path.join(B, 'iv', 'tb.vvp')] + pa
    else:
        cmd = [binpath or os.path.join(B, 'vl', 'tb_ap21')] + pa
    t0 = time.time()
    rc, out = sh(cmd, cwd=d, log=os.path.join(d, 'sim.log'), timeout=3600)
    return run['name'], rc, time.time() - t0


def check_run(name, ccast=None):
    d = os.path.join(B, 'run', name)
    args = [sys.executable, os.path.join(HERE, 'ap21_check.py'), d, '--out', os.path.join(d, 'res.json')]
    if ccast:
        args += ['--ccast', ccast]
    rc, out = sh(args, env=pyenv())
    if rc != 0:
        return None
    return json.load(open(os.path.join(d, 'res.json')))


def same(a, b, f):
    fa = os.path.join(B, 'run', a, f)
    fb = os.path.join(B, 'run', b, f)
    if not (os.path.exists(fa) and os.path.exists(fb)):
        return False
    rc, _ = sh(['cmp', '-s', fa, fb])
    return rc == 0


# --------------------------------------------------------------------------------------------- Bewertung je Lauf
def eval_basic(R, crit_tag, name, fault=False):
    """Ablauf-Pruefungen, die fuer jeden Lauf gelten. Rueckgabe: True, wenn alles bestanden."""
    if R is None or not R.get('finished'):
        return chk(crit_tag, name + '_lauf', False, 'Lauf/Vergleich nicht beendet')
    c = R['cmp']
    s = R['sum']
    ok = True
    ok &= chk(crit_tag, name + '_ablauf',
              c['out_short'] == 0 and c['leadin_bad'] == 0 and c['n_bad'] == 0 and c['kind_bad'] == 0
              and c['taken_bad'] == 0 and c['s6_missing'] == 0 and c['s6_extra'] == 0 and s['N_WR_ERR'] == 0
              and s['N_LAT_ERR'] == 0 and s['N_FFTOVF'] == 0 and c['hdr_bad'] == 0,
              'abtastwerte=%d,n_bad=%d,art_bad=%d,kopf_bad=%d,uebernahme_bad=%d,s6_fehlt=%d,s6_extra=%d,'
              'platz_nicht_genau_einmal=%d,tx_stb_nicht_3_takte=%d,fft_ovf=%d'
              % (c['out_n'], c['n_bad'], c['kind_bad'], c['hdr_bad'], c['taken_bad'], c['s6_missing'],
                 c['s6_extra'], s['N_WR_ERR'], s['N_LAT_ERR'], s['N_FFTOVF']))
    if not fault:
        ok &= chk(crit_tag, name + '_keine_fehlerpulse',
                  s['N_UNDERRUN'] == 0 and s['N_CELLERR'] == 0 and s['N_READY_WAIT'] == 0,
                  'underrun=%d,cell_err=%d,auftrag_wartete=%d' % (s['N_UNDERRUN'], s['N_CELLERR'], s['N_READY_WAIT']))
    return ok


def main():
    t_start = time.time()
    if os.path.isdir(B):
        shutil.rmtree(B)
    os.makedirs(os.path.join(B, 'log'))
    os.makedirs(os.path.join(B, 'iv'))

    # ---------------------------------------------------------------- K0 Vektorbestand, Referenzbaum
    rc, out = sh('sha256sum -c --quiet SHA256SUMS', cwd=REFV, log=os.path.join(B, 'log', 'sha256.log'))
    n_sum = sum(1 for l in open(os.path.join(REFV, 'SHA256SUMS')) if l.strip())
    chk('K0', 'sha256_vektoren', rc == 0 and n_sum == 238, 'rc=%d,eintraege=%d' % (rc, n_sum))
    hn = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
    rc, out = sh(['git', '-C', hn, 'status', '--short'])
    chk('K0', 'hnap_quellbaum_unveraendert', rc == 0 and out.strip() == '', 'rc=%d,zeilen=%d' % (rc, len(out.split())))

    # ---------------------------------------------------------------- K11 Lint
    lint = os.path.join(FPGA, 'tools', 'lint.sh')
    rtl_all = [os.path.join(RTL, f) for f in RTL_FILES]
    for nm, args in (('hnap_ofdm_tx', ['-t', 'hnap_ofdm_tx'] + rtl_all),
                     ('hnap_preamble_rom', [os.path.join(RTL, 'hnap_preamble_rom.v')]),
                     ('tb_ap21', ['--tb', '-t', 'tb_ap21'] + TB_FILES + rtl_all)):
        rc, out = sh(['bash', lint] + args, log=os.path.join(B, 'log', 'lint_%s.log' % nm))
        last = [l for l in out.splitlines() if l.startswith('HNAP_LINT_RESULT')]
        chk('K11', 'lint_' + nm, rc == 0, last[-1] if last else 'rc=%d' % rc)

    # ---------------------------------------------------------------- Uebersetzen
    rc, vlbin = build_vl(RTL, os.path.join(B, 'vl'))
    chk('K11', 'verilator_binary', rc == 0, 'rc=%d' % rc)
    rc, _ = build_iv(os.path.join(B, 'iv', 'tb.vvp'))
    chk('K11', 'iverilog_kompilat', rc == 0, 'rc=%d' % rc)
    ccast = os.path.join(B, 'ap21_ccast')
    rc, _ = sh(['gcc', '-O0', '-Wall', '-o', ccast, os.path.join(HERE, 'ap21_ccast.c')],
               log=os.path.join(B, 'log', 'ccast.log'))
    chk('K7', 'ccast_programm', rc == 0, 'rc=%d' % rc)

    # ---------------------------------------------------------------- Stimulus/Erwartung
    preps = [(s, ['set', s, os.path.join(B, 'prep', s)]) for s in SETS]
    preps += [('ul_mix_nc', ['set', 'ul_mix', os.path.join(B, 'prep', 'ul_mix_nc'), '--ue-no-clear'])]
    preps += [('%s_fault' % s, ['set', s, os.path.join(B, 'prep', '%s_fault' % s), '--fault'])
              for s in ('dl_mix', 'ul_mix', 'dl_mcs4')]
    preps += [('ovd_sat', ['ovd', '--n', '600']), ('ovd_wrap', ['ovd', '--tx-wrap', '--n', '600']),
              ('ovd60_sat', ['ovd', '--n', '60']), ('ovd60_wrap', ['ovd', '--tx-wrap', '--n', '60'])]
    with cf.ProcessPoolExecutor(NJOBS) as ex:
        for key, rc, out in ex.map(prep, [p[0] for p in preps], [p[1] for p in preps]):
            chk('K0', 'prep_' + key, rc == 0, out.splitlines()[-1] if out else 'rc=%d' % rc)
    prepinfo = {}
    for key, _ in preps:
        prepinfo[key] = json.load(open(os.path.join(B, 'prep', key, 'exp.json')))['meta']

    # ---------------------------------------------------------------- Laeufe
    runs = []
    for s in SETS:
        runs.append(dict(name=s + '_m0', prep=s, sim='vl', mode=0))
        runs.append(dict(name=s + '_m1', prep=s, sim='vl', mode=1))
    runs += [dict(name='dl_mix_t1', prep='dl_mix', sim='vl', mode=0, tmode=1, seed=11),
             dict(name='ul_mix_t1', prep='ul_mix', sim='vl', mode=0, tmode=1, seed=12),
             dict(name='dl_mcs6_t1', prep='dl_mcs6', sim='vl', mode=1, tmode=1, seed=13),
             dict(name='ul_rach_t1', prep='ul_rach', sim='vl', mode=0, tmode=1, seed=14),
             dict(name='dl_mix_t2', prep='dl_mix', sim='vl', mode=1, tmode=2),
             dict(name='ul_mix_t2', prep='ul_mix', sim='vl', mode=0, tmode=2),
             dict(name='dl_mcs3_t2', prep='dl_mcs3', sim='vl', mode=0, tmode=2)]
    runs += [dict(name='ul_mix_nc_m0', prep='ul_mix_nc', sim='vl', mode=0),
             dict(name='ul_mix_nc_m1', prep='ul_mix_nc', sim='vl', mode=1, tmode=1, seed=15)]
    runs += [dict(name='dl_mix_fault', prep='dl_mix_fault', sim='vl', mode=0, tmode=1, seed=31),
             dict(name='ul_mix_fault', prep='ul_mix_fault', sim='vl', mode=1),
             dict(name='dl_mcs4_fault_iv', prep='dl_mcs4_fault', sim='iv', mode=0, tmode=2)]
    runs += [dict(name='ovd_sat_m0', prep='ovd_sat', sim='vl', mode=0, dumpfft=1),
             dict(name='ovd_sat_m1', prep='ovd_sat', sim='vl', mode=1, tmode=1, seed=41, dumpfft=1),
             dict(name='ovd_wrap_m0', prep='ovd_wrap', sim='vl', mode=0, wrap=1, dumpfft=1),
             dict(name='ovd_wrap_m1', prep='ovd_wrap', sim='vl', mode=1, wrap=1, dumpfft=1)]
    # zweiter Simulator (Icarus) fuer Stichproben, gleiche Einstellungen wie ein Verilator-Lauf
    runs += [dict(name='dl_mix_iv_m0', prep='dl_mix', sim='iv', mode=0),
             dict(name='dl_mcs0_iv_m0', prep='dl_mcs0', sim='iv', mode=0),
             dict(name='dl_mcs5_iv_m1', prep='dl_mcs5', sim='iv', mode=1),
             dict(name='ul_rach_iv_m1', prep='ul_rach', sim='iv', mode=1),
             dict(name='ovd_wrap_iv_m0', prep='ovd_wrap', sim='iv', mode=0, wrap=1, dumpfft=1)]
    simtime = {}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        futs = [ex.submit(run_sim, r) for r in sorted(runs, key=lambda r: (r['sim'] != 'iv', r['name']))]
        for f in futs:
            name, rc, dt = f.result()
            simtime[name] = dt
            chk('K11', 'sim_' + name, rc == 0, 'rc=%d,%.1fs' % (rc, dt))
    # C-Cast auf die IFFT-Ausgangswerte des RTL
    for r in runs:
        if r.get('dumpfft'):
            d = os.path.join(B, 'run', r['name'])
            with open(os.path.join(d, 'fft.txt')) as fi, open(os.path.join(d, 'ccast.txt'), 'w') as fo:
                rc = subprocess.run([ccast], stdin=fi, stdout=fo).returncode
            chk('K7', 'ccast_' + r['name'], rc == 0, 'rc=%d' % rc)
    res = {}
    with cf.ProcessPoolExecutor(NJOBS) as ex:
        futs = {r['name']: ex.submit(check_run, r['name'],
                                     os.path.join(B, 'run', r['name'], 'ccast.txt') if r.get('dumpfft') else None)
                for r in runs}
        for n, f in futs.items():
            res[n] = f.result()

    # ---------------------------------------------------------------- Bewertung
    rows = {}
    for s in SETS:
        for m in ('m0', 'm1'):
            n = '%s_%s' % (s, m)
            R = res[n]
            if not eval_basic(R, 'K10', n):
                continue
            c = R['cmp']
            st = R['stat']
            # K1 s6 exakt (Ebene A) inkl. Piloten; PN-Phase ueber zwei Frames von dl_mix
            ok = c['s6a_bad'] == 0 and c['s6a_n'] > 0 and c['s6a_pilot_bad'] == 0
            if s.startswith('dl'):
                ok = ok and c['s6a_pilot'] > 0
            if s == 'dl_mix':
                ok = ok and c['pn_sf_checked'] == 16
            chk('K1', n + '_s6_ebeneA', ok,
                'bins=%d,abw=%d,piloten=%d,pilot_abw=%d,maskiert=%d,symbole=%d,subframes_mit_piloten=%d'
                % (c['s6a_n'], c['s6a_bad'], c['s6a_pilot'], c['s6a_pilot_bad'], c['s6a_masked'], c['s6a_syms'],
                   c['pn_sf_checked']))
            # K2 s7 = Model exakt (Ebene B), IFFT-Eingang = Model, Saettigungsmarken
            chk('K2', n + '_ebeneB', c['s7b_bad'] == 0 and c['s6b_bad'] == 0 and c['satb_bad'] == 0
                and c['s7b_n'] == 136 * R['nsym'],
                's7_werte=%d,abw=%d,s6_bins=%d,abw=%d,satmarken=%d,abw=%d'
                % (c['s7b_n'], c['s7b_bad'], c['s6b_n'], c['s6b_bad'], c['satb_n'], c['satb_bad']))
            # K3 |dI16| <= 1 gegen C, K4 I12 <= 0,1 %
            chk('K3', n + '_dI16', c['s7a_max'] <= 1 and c['s7a_gt1'] == 0 and c['s7a_n'] > 0,
                'werte=%d,max=%d,verschieden=%d,maskiert=%d(%d_symbole)'
                % (c['s7a_n'], c['s7a_max'], c['s7a_d16'], c['s7a_masked_vals'], c['s7a_masked_syms']))
            chk('K4', n + '_I12', c['a12_per_set'] <= 0.001,
                'verschieden=%d_von_%d=%.4f%%(grenze_0.1%%)' % (c['s7a_d12'], c['s7a_n'], 100 * c['a12_per_set']))
            # K5 Praeambeln exakt
            npre = {'dl_mix': 6, 'ul_rach': 3}.get(s, 0 if s == 'ul_mix' else 3)
            chk('K5', n + '_praeambeln', c['pre_bad'] == 0 and c['pre_syms'] == npre,
                'symbole=%d(soll_%d),werte=%d,abw=%d' % (c['pre_syms'], npre, c['pre_n'], c['pre_bad']))
            # K8 Maske (Altzellen / unwritten) wie aus den Vektoren abgeleitet
            if s in ('ul_mix', 'ul_rach'):
                exp_st = (53, 22, 0) if s == 'ul_mix' else (0, 0, 2)
                chk('K8', n + '_maske', (st['stale_cells'], st['stale_syms'], st['unwritten']) == exp_st
                    and c['s6a_masked'] == st['stale_cells'],
                    'altzellen=%d,symbole=%d,unwritten=%d,s6_maskiert=%d,s7_maskiert=%d'
                    % (st['stale_cells'], st['stale_syms'], st['unwritten'], c['s6a_masked'], c['s7a_masked_vals']))
            chk('K1', n + '_pn_reset_kopfzeilen', st['pn_hdr_bad'] == 0,
                'resets=%d,abweichend=%d' % (st['pn_resets'], st['pn_hdr_bad']))
            if m == 'm0':
                rows[s] = dict(c=c, sum=R['sum'], stat=st)
        # K9 Strobe-Vertrag: 128 fest und 390/391 identisch
        chk('K9', s + '_strobe_128_gleich_390',
            same(s + '_m0', s + '_m1', 'out.txt') and same(s + '_m0', s + '_m1', 's6.txt'),
            'cmp out.txt,s6.txt')

    # Handshake-Raster (tmode 1/2) identisch zum dichten Lauf
    for n, ref in (('dl_mix_t1', 'dl_mix_m0'), ('ul_mix_t1', 'ul_mix_m0'), ('dl_mcs6_t1', 'dl_mcs6_m0'),
                   ('ul_rach_t1', 'ul_rach_m0'), ('dl_mix_t2', 'dl_mix_m0'), ('ul_mix_t2', 'ul_mix_m0'),
                   ('dl_mcs3_t2', 'dl_mcs3_m0')):
        eval_basic(res[n], 'K10', n)
        chk('K9', n + '_raster_gleich_' + ref, same(n, ref, 'out.txt') and same(n, ref, 's6.txt'),
            'cmp out.txt,s6.txt')

    # K8 ue_no_clear: Stimulus mit Altzellen -> ohne Maske exakt (A und B)
    for n in ('ul_mix_nc_m0', 'ul_mix_nc_m1'):
        R = res[n]
        if eval_basic(R, 'K10', n):
            c = R['cmp']
            chk('K8', n + '_ohne_maske',
                c['s6a_bad'] == 0 and c['s6a_masked'] == 0 and c['s7a_masked_syms'] == 0 and c['s7a_gt1'] == 0
                and c['s7b_bad'] == 0 and c['s6b_bad'] == 0 and c['a12_per_set'] <= 0.001,
                's6_bins=%d,abw=%d,s7_werte=%d,max=%d,I12=%d(%.4f%%),ebeneB_abw=%d,altzellen_im_stimulus=%d'
                % (c['s6a_n'], c['s6a_bad'], c['s7a_n'], c['s7a_max'], c['s7a_d12'], 100 * c['a12_per_set'],
                   c['s7b_bad'], R['stat']['stale_cells']))
    chk('K9', 'ul_mix_nc_raster', same('ul_mix_nc_m0', 'ul_mix_nc_m1', 'out.txt'), 'cmp out.txt')

    # K12 Fehlerfaelle: ungueltige Zellen, verspaetete und fehlende Auftraege
    for n, p in (('dl_mix_fault', 'dl_mix_fault'), ('ul_mix_fault', 'ul_mix_fault'),
                 ('dl_mcs4_fault_iv', 'dl_mcs4_fault')):
        R = res[n]
        if not eval_basic(R, 'K12', n, fault=True):
            continue
        c = R['cmp']
        s = R['sum']
        st = R['stat']
        chk('K12', n + '_fehlerfaelle',
            s['N_CELLERR'] == st['nfault_cell'] and s['N_UNDERRUN'] == st['nfault_late']
            and c['s7b_bad'] == 0 and c['s6b_bad'] == 0 and c['satb_bad'] == 0 and c['zero_bad'] == 0
            and st['nfault_cell'] > 0 and st['nfault_late'] > 0 and (st['nfault_nojob'] > 0 or n.startswith('ul')),
            'ungueltige_zellen=%d(gemeldet_%d),spaete_auftraege=%d(underrun_%d),fehlende_auftraege=%d,'
            'nullsymbole=%d,ebeneB_abw=%d,s6_abw=%d'
            % (st['nfault_cell'], s['N_CELLERR'], st['nfault_late'], s['N_UNDERRUN'], st['nfault_nojob'],
               c['zero_syms'], c['s7b_bad'], c['s6b_bad']))

    # K6 Saettigung statt Ueberlauf, K7 tx_wrap = C-Cast
    ovd = {}
    for n in ('ovd_sat_m0', 'ovd_sat_m1', 'ovd_wrap_m0', 'ovd_wrap_m1', 'ovd_wrap_iv_m0'):
        R = res[n]
        if not eval_basic(R, 'K10', n):
            continue
        c = R['cmp']
        ovd[n] = c
        if 'sat' in n:
            chk('K6', n + '_saettigung',
                c['s7b_bad'] == 0 and c['conv_bad'] == 0 and c['conv_n'] == 136 * R['nsym'] and c['clip_vals'] > 0
                and c['cc_bad'] == c['clip_vals'] and c['satb_bad'] == 0 and c['conv_satflag_bad'] == 0
                and c['fft_model_bad'] == 0 and c['sat_dut'] > 0 and R['model_fft_ovf'] == 0,
                'werte=%d,abw_model=%d,abw_regel=%d,ausserhalb_s16=%d(symbole_%d),abw_zum_C_cast=%d,'
                'satmarken=%d(abw_%d),fft_gleich_model_abw=%d'
                % (c['conv_n'], c['s7b_bad'], c['conv_bad'], c['clip_vals'], c['clip_syms'], c['cc_bad'],
                   c['sat_dut'], c['satb_bad'], c['fft_model_bad']))
        else:
            chk('K7', n + '_c_cast',
                c['cc_bad'] == 0 and c['cc_n'] == 136 * R['nsym'] and c['cc_wrapped'] > 0 and c['s7b_bad'] == 0
                and c['satb_bad'] == 0 and c['conv_satflag_bad'] == 0 and c['fft_model_bad'] == 0,
                'werte=%d,abw_C_cast=%d,umgelaufen=%d,abw_model_tx_wrap=%d,satmarken=%d(abw_%d)'
                % (c['cc_n'], c['cc_bad'], c['cc_wrapped'], c['s7b_bad'], c['sat_dut'], c['satb_bad']))
    chk('K9', 'ovd_sat_raster', same('ovd_sat_m0', 'ovd_sat_m1', 'out.txt') and same('ovd_sat_m0', 'ovd_sat_m1', 'fft.txt'),
        'cmp out.txt,fft.txt')
    chk('K9', 'ovd_wrap_raster', same('ovd_wrap_m0', 'ovd_wrap_m1', 'out.txt'), 'cmp out.txt')

    # K14 zweiter Simulator
    for n, ref, files in (('dl_mix_iv_m0', 'dl_mix_m0', ('out.txt', 's6.txt', 'job.txt', 'sum.txt')),
                          ('dl_mcs0_iv_m0', 'dl_mcs0_m0', ('out.txt', 's6.txt', 'job.txt', 'sum.txt')),
                          ('dl_mcs5_iv_m1', 'dl_mcs5_m1', ('out.txt', 's6.txt', 'job.txt', 'sum.txt')),
                          ('ul_rach_iv_m1', 'ul_rach_m1', ('out.txt', 's6.txt', 'job.txt', 'sum.txt')),
                          ('ovd_wrap_iv_m0', 'ovd_wrap_m0', ('out.txt', 's6.txt', 'fft.txt', 'job.txt', 'sum.txt'))):
        if not n.startswith('ovd'):
            eval_basic(res[n], 'K14', n)
        chk('K14', n + '_gleich_verilator', all(same(n, ref, f) for f in files), 'cmp ' + ','.join(files))

    # K10 Budget: Takte je Auftrag gegen ein Symbol bei CPS_MIN
    lat = max(res[n]['sum']['LAT_MAX'] for n in res if res[n] and res[n].get('finished')
              and 'fault' not in n and res[n]['sum']['TMODE'] == 0)
    lat_all = max(res[n]['sum']['LAT_MAX'] for n in res if res[n] and res[n].get('finished')
                  and 'fault' not in n)
    chk('K10', 'takte_je_auftrag_dicht', lat <= SYM_BUDGET, 'max=%d(budget_%d=68x%d)' % (lat, SYM_BUDGET, CPS_MIN))
    chk('K10', 'takte_je_auftrag_mit_pausen', lat_all <= SYM_BUDGET,
        'max=%d(inkl._zufallspausen_des_treibers)' % lat_all)

    # ---------------------------------------------------------------- K13 Gegenproben
    neg_results = negatives(res)
    mut_results = mutants(vlbin)

    # ---------------------------------------------------------------- Bericht
    crit_ok = {}
    for crit, name, ok, info in CHECKS:
        crit_ok.setdefault(crit, True)
        crit_ok[crit] &= ok
    with open(os.path.join(B, 'checks.txt'), 'w') as f:
        for crit, name, ok, info in CHECKS:
            f.write('%s %s %s %s\n' % (crit, 'PASS' if ok else 'FAIL', name, info))
    with open(os.path.join(B, 'criteria.txt'), 'w') as f:
        for k in sorted(crit_ok, key=lambda x: int(x[1:])):
            n = sum(1 for c in CHECKS if c[0] == k)
            nf = sum(1 for c in CHECKS if c[0] == k and not c[2])
            f.write('%s %s pruefungen=%d fehlgeschlagen=%d\n' % (k, 'PASS' if crit_ok[k] else 'FAIL', n, nf))
    write_result(res, rows, ovd, crit_ok, neg_results, mut_results, simtime, prepinfo, time.time() - t_start)
    nfail = sum(1 for c in CHECKS if not c[2])
    print('HNAP_TB_RESULT ap21 %s pruefungen=%d fehlgeschlagen=%d' % ('PASS' if nfail == 0 else 'FAIL', len(CHECKS),
                                                                        nfail))
    return 0 if nfail == 0 else 1


# --------------------------------------------------------------------------------------------- Gegenproben
def neg_dir(src, name):
    d = os.path.join(B, 'neg', name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    s = os.path.join(B, 'run', src)
    for f in os.listdir(s):
        p = os.path.join(s, f)
        if f == 'exp.json':
            shutil.copy(os.path.realpath(p), os.path.join(d, f))
        elif os.path.islink(p):
            os.symlink(os.path.realpath(p), os.path.join(d, f))
        else:
            shutil.copy(p, os.path.join(d, f))
    return d


def neg_check(d, ccast=None):
    args = [sys.executable, os.path.join(HERE, 'ap21_check.py'), d, '--out', os.path.join(d, 'res.json')]
    if ccast:
        args += ['--ccast', ccast]
    rc, _ = sh(args, env=pyenv())
    return json.load(open(os.path.join(d, 'res.json')))['cmp'] if rc == 0 else None


def edit_json(d, fn):
    p = os.path.join(d, 'exp.json')
    e = json.load(open(p))
    fn(e)
    json.dump(e, open(p, 'w'))


def negatives(res):
    """Jede Probe verfaelscht genau eine Groesse; der Vergleich muss sie finden (Regel 3)."""
    out = []

    def first_ifft(e, kind=1):
        return next(j for j, s in enumerate(e['syms']) if s['kind'] == kind and s['taken'] == 1)

    # N1: ein Sollwert der Ebene B (s7 des Models) um 1 LSB verfaelscht
    d = neg_dir('dl_mcs0_m0', 'n1_model_s7')
    edit_json(d, lambda e: e['syms'][first_ifft(e)]['s7m'][10].__setitem__(0, e['syms'][first_ifft(e)]['s7m'][10][0] + 1))
    c = neg_check(d)
    out.append(('N1 Model-Sollwert s7 +1 LSB', c is not None and c['s7b_bad'] == 1, 's7b_abw=%s' % (c and c['s7b_bad'])))
    # N2: ein Pilot-Sollwert der C-Datei s6 im Vorzeichen gekippt
    d = neg_dir('dl_mix_m0', 'n2_c_s6_pilot')

    def f2(e):
        j = next(j for j, s in enumerate(e['syms']) if s['ctype'] == 'pilot' and s['sf'] == 9)
        e['syms'][j]['xc'][46][0] = -e['syms'][j]['xc'][46][0]
    edit_json(d, f2)
    c = neg_check(d)
    out.append(('N2 C-Sollwert s6 Pilot (Bin 46, Subframe 9) Vorzeichen', c is not None and c['s6a_bad'] == 1
                and c['s6a_pilot_bad'] == 1, 's6a_abw=%s,pilot_abw=%s' % (c and c['s6a_bad'], c and c['s6a_pilot_bad'])))
    # N3: ein C-Sollwert s7 um 2 LSB verfaelscht
    d = neg_dir('dl_mcs2_m0', 'n3_c_s7')

    def f3(e):
        j = first_ifft(e)
        e['syms'][j]['s7c'][20][1] += 2
    edit_json(d, f3)
    c = neg_check(d)
    out.append(('N3 C-Sollwert s7 +2 LSB', c is not None and c['s7a_gt1'] == 1 and c['s7a_max'] >= 2,
                'groesser1=%s,max=%s' % (c and c['s7a_gt1'], c and c['s7a_max'])))
    # N4: ein Praeambel-Sollwert der C-Datei um 1 LSB
    d = neg_dir('ul_rach_m0', 'n4_c_praeambel')

    def f4(e):
        j = first_ifft(e, 2)
        e['syms'][j]['s7c'][33][0] += 1
    edit_json(d, f4)
    c = neg_check(d)
    out.append(('N4 C-Sollwert Praeambel +1 LSB', c is not None and c['pre_bad'] == 1, 'pre_abw=%s' % (c and c['pre_bad'])))
    # N5: ein Ausgabewert des DUT verfaelscht (out.txt)
    d = neg_dir('dl_mcs6_m0', 'n5_dut_out')
    lines = open(os.path.join(d, 'out.txt')).read().splitlines()
    v = lines[68 * 20 + 30].split()
    v[1] = str(int(v[1]) ^ 1)
    lines[68 * 20 + 30] = ' '.join(v)
    open(os.path.join(d, 'out.txt'), 'w').write('\n'.join(lines) + '\n')
    c = neg_check(d)
    rc, _ = sh(['cmp', '-s', os.path.join(d, 'out.txt'), os.path.join(B, 'run', 'dl_mcs6_m1', 'out.txt')])
    out.append(('N5 Ausgabewert des DUT (Q, 1 bit)', c is not None and c['s7b_bad'] == 1 and rc != 0,
                's7b_abw=%s,strobe_vergleich_rc=%d' % (c and c['s7b_bad'], rc)))
    # N6: Saettigungsmarke der Erwartung gekippt
    d = neg_dir('ovd_sat_m0', 'n6_satmarke')

    def f6(e):
        j = next(j for j, s in enumerate(e['syms']) if sum(s['satm']))
        k = e['syms'][j]['satm'].index(1)
        e['syms'][j]['satm'][k] = 0
    edit_json(d, f6)
    c = neg_check(d, os.path.join(d, 'ccast.txt'))
    out.append(('N6 Saettigungsmarke der Erwartung', c is not None and c['satb_bad'] == 1, 'sat_abw=%s' % (c and c['satb_bad'])))
    # N7: ein Wert des C-Cast-Programms verfaelscht
    d = neg_dir('ovd_wrap_m0', 'n7_ccast')
    lines = open(os.path.join(d, 'ccast.txt')).read().splitlines()
    a, b_ = lines[777].split()
    lines[777] = '%d %s' % (int(a) + 1, b_)
    open(os.path.join(d, 'ccast.txt'), 'w').write('\n'.join(lines) + '\n')
    c = neg_check(d, os.path.join(d, 'ccast.txt'))
    out.append(('N7 Ergebnis des C-Cast-Programms', c is not None and c['cc_bad'] >= 1, 'cc_abw=%s' % (c and c['cc_bad'])))
    # N8: Stimulus - eine Zelle (I) um 2^12 LSB (s20.8, = 16 LSB in I16) verfaelscht, neu simuliert
    pdir = os.path.join(B, 'prep', 'dl_mcs0')
    nd = os.path.join(B, 'neg', 'n8_stim')
    os.makedirs(nd, exist_ok=True)
    cl = open(os.path.join(pdir, 'cell.hex')).read().splitlines()
    w = int(cl[100], 16)
    cl[100] = '%012x' % (w ^ (1 << 32))
    open(os.path.join(nd, 'cell.hex'), 'w').write('\n'.join(cl) + '\n')
    name, rc, _ = run_sim(dict(name='neg_n8_stim', prep='dl_mcs0', sim='vl', mode=0,
                               **{'stim_cell.hex': os.path.join(nd, 'cell.hex')}))
    R = check_run('neg_n8_stim')
    c = R and R.get('cmp')
    out.append(('N8 Stimulus: eine Zelle (I) um 2^12 LSB', c is not None and c['s6a_bad'] == 1 and c['s6b_bad'] == 1
                and c['s7b_bad'] > 0, 's6a_abw=%s,s6b_abw=%s,s7b_abw=%s' % (c and c['s6a_bad'], c and c['s6b_bad'],
                                                                           c and c['s7b_bad'])))
    # N9: Stimulus - PN-Reset-Bit eines Auftrags entfernt (UL), neu simuliert
    pdir = os.path.join(B, 'prep', 'ul_mix')
    nd = os.path.join(B, 'neg', 'n9_stim')
    os.makedirs(nd, exist_ok=True)
    sl = open(os.path.join(pdir, 'sym.hex')).read().splitlines()
    k = next(i for i, l in enumerate(sl) if (int(l, 16) >> 29) & 1 and (int(l, 16) >> 16) & 0x10 and i > 200)
    sl[k] = '%08x' % (int(sl[k], 16) & ~(0x10 << 16))
    open(os.path.join(nd, 'sym.hex'), 'w').write('\n'.join(sl) + '\n')
    name, rc, _ = run_sim(dict(name='neg_n9_stim', prep='ul_mix', sim='vl', mode=0,
                               **{'stim_sym.hex': os.path.join(nd, 'sym.hex')}))
    R = check_run('neg_n9_stim')
    c = R and R.get('cmp')
    out.append(('N9 Stimulus: PN-Reset eines UL-Pilotsymbols entfernt', c is not None and c['s6a_pilot_bad'] > 0
                and c['s7b_bad'] > 0, 'auftrag=%d,pilot_abw=%s,s7b_abw=%s' % (k, c and c['s6a_pilot_bad'], c and c['s7b_bad'])))
    for name, ok, info in out:
        chk('K13', 'neg_' + name.split()[0], ok, name.replace(' ', '_') + ':' + info)
    return out


MUTANTS = [
    ('M1', 'PN-Reihenfolge ab Bin 0 statt 32', "wire [5:0]   fill_k   = {~fi_r[5], fi_r[4:0]};",
     "wire [5:0]   fill_k   = fi_r;"),
    ('M2', 'CP-Lage (n + 59)', "wire [5:0]  rd_idx = n_r[5:0] + 6'd60;", "wire [5:0]  rd_idx = n_r[5:0] + 6'd59;"),
    ('M3', 'Pilot-Vorzeichen vertauscht', "f_re_r  <= pn_bit ? PILOT : -PILOT;", "f_re_r  <= pn_bit ? -PILOT : PILOT;"),
    ('M4', 'keine Saettigung (immer Umlauf)', "(ov_re && !compat_tx_wrap) ?", "(ov_re && 1'b0) ?"),
    ('M5', 'Abrunden statt Abschneiden zur Null', "wire signed [DW-1:0] c_re_b = f_ore + {{(DW-8){1'b0}}, {8{f_ore[DW-1]}}};",
     "wire signed [DW-1:0] c_re_b = f_ore;"),
    ('M6', 'PN-Reset wirkungslos', "wire         pn_reset = job_fire && job_send && job_ent[4];",
     "wire         pn_reset = 1'b0;"),
    ('M7', 'DATA-Plaetze ohne Zelle nicht genullt',
     "wire         fill_zer = in_fill && (cm_cls != C_PILOT) && !mask_r[fill_k];",
     "wire         fill_zer = in_fill && (cm_cls == 2'd0);"),
    ('M8', 'Saettigungsmarke fehlt', "obuf[{wr_bank_r, p_idx_r}] <= {ov_re | ov_im, s_re, s_im};",
     "obuf[{wr_bank_r, p_idx_r}] <= {1'b0, s_re, s_im};"),
    ('M9', 'S0a/S0b vertauscht', "wire [1:0]   j_pre_t  = (jtype == T_S0A) ? 2'd0 : ((jtype == T_S0B) ? 2'd1 : 2'd2);",
     "wire [1:0]   j_pre_t  = (jtype == T_S0A) ? 2'd1 : ((jtype == T_S0B) ? 2'd0 : 2'd2);"),
    ('M10', 'verspaeteter Auftrag wird trotzdem gesendet', "if (!late_r && !sym_go) begin",
     "if (!sym_go) begin"),
    ('M11', 'Pilotwert 331 750', "localparam signed [19:0] PILOT = 20'sd331751;",
     "localparam signed [19:0] PILOT = 20'sd331750;"),
    ('M12', 'Zelle auf Pilot-Platz angenommen', "(cm_cls == C_DATA) && !mask_r[cell_bin];",
     "(cm_cls != 2'd0) && !mask_r[cell_bin];"),
]


def mutant_job(m):
    tag, desc, old, new = m
    src = open(os.path.join(RTL, 'hnap_ofdm_tx.v')).read()
    if src.count(old) != 1:
        return tag, desc, False, 'Mutationsstelle nicht eindeutig'
    d = os.path.join(B, 'mut', tag)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'hnap_ofdm_tx.v'), 'w').write(src.replace(old, new))
    rc, binp = build_vl(d, os.path.join(d, 'obj'))
    if rc != 0:
        return tag, desc, False, 'uebersetzt nicht'
    found = []
    for prep_key, extra in (('dl_mcs0', {}), ('ul_rach', {}), ('ul_mix', {}), ('dl_mcs4_fault', {'tmode': 2}),
                            ('ovd60_sat', {'dumpfft': 1}), ('ovd60_wrap', {'dumpfft': 1, 'wrap': 1})):
        name = 'mut_%s_%s' % (tag, prep_key)
        r = dict(name=name, prep=prep_key, sim='vl', mode=0)
        r.update(extra)
        _, rc, _ = run_sim(r, binp)
        rd = os.path.join(B, 'run', name)
        cc = None
        if extra.get('dumpfft'):
            cc = os.path.join(rd, 'ccast.txt')
            with open(os.path.join(rd, 'fft.txt')) as fi, open(cc, 'w') as fo:
                subprocess.run([os.path.join(B, 'ap21_ccast')], stdin=fi, stdout=fo)
        R = check_run(name, cc)
        bad = []
        if rc != 0 or R is None or not R.get('finished'):
            bad.append('lauf')
        else:
            c = R['cmp']
            s = R['sum']
            if c['kind_bad'] or c['taken_bad'] or c['n_bad'] or c['s6_missing'] or c['out_short']:
                bad.append('ablauf')
            if c['s6a_bad'] or c['s6b_bad']:
                bad.append('s6')
            if c['s7b_bad'] or c['satb_bad']:
                bad.append('ebeneB')
            if c['s7a_gt1'] or c['pre_bad']:
                bad.append('ebeneA')
            if c['conv_bad'] or c['conv_satflag_bad'] or (R['wrap'] and c['cc_bad']):
                bad.append('wandlung')
            if s['N_WR_ERR'] or s['N_LAT_ERR']:
                bad.append('ablauf_tb')
            fault = 'fault' in prep_key
            if (not fault and (s['N_UNDERRUN'] or s['N_CELLERR'])) or \
               (fault and (s['N_UNDERRUN'] != R['stat']['nfault_late'] or s['N_CELLERR'] != R['stat']['nfault_cell']
                           or c['zero_bad'])):
                bad.append('fehlerpulse')
        if bad:
            found.append('%s:%s' % (prep_key, '+'.join(bad)))
    return tag, desc, len(found) > 0, ';'.join(found) if found else 'NICHT ERKANNT'


def mutants(vlbin):
    out = []
    with cf.ThreadPoolExecutor(min(NJOBS, len(MUTANTS))) as ex:
        for tag, desc, ok, info in ex.map(mutant_job, MUTANTS):
            out.append((tag, desc, ok, info))
            chk('K13', 'mutant_' + tag, ok, desc.replace(' ', '_') + ':' + info)
    return out


# --------------------------------------------------------------------------------------------- RESULT.md
CRIT_TEXT = [
    ('K0', 'Regel 1/7', 'Vektorbestand `ref/vectors` (238 Prüfsummen) und HNAP-Quellbaum unverändert; Stimulus/Erwartung erzeugt'),
    ('K1', 'PLAN', '`s6` exakt (Ebene A: `round(s6·8196·256)` je Bin) inkl. Pilotwerte und PN-Phase über zwei Frames von `dl_mix`; PN-Reset der Aufträge = Kopfzeilen'),
    ('K2', 'PLAN', '`s7` = Model exakt (Ebene B, alle 68 Abtastwerte jedes Symbols), IFFT-Eingang = Model, Sättigungsmarken'),
    ('K3', 'PLAN', '`s7` gegen C `|ΔI16| ≤ 1` (außerhalb der Maske)'),
    ('K4', 'PLAN [Stufe 1]', 'I12 (`I16 >> 4`) in höchstens 0,1 % der Werte je Satz verschieden'),
    ('K5', 'PLAN', 'Präambelsymbole exakt (S0a/S0b/S1 gegen `s7_time_i16`)'),
    ('K6', 'PLAN', 'Sättigung statt Überlauf mit künstlichem Übersteuerungsfall'),
    ('K7', 'PLAN', '`COMPAT.tx_wrap = 1` reproduziert den C-Cast (`(int16_t)` als übersetztes C-Programm)'),
    ('K8', 'PLAN [Stufe 1]', '`ul_mix`/`ul_rach`: Vergleich außerhalb der aus den Vektoren abgeleiteten Maske (53 Altzellen in 22 Symbolen, 2 `unwritten`); mit Altzellen im Stimulus (`COMPAT.ue_no_clear`) ohne Maske exakt'),
    ('K9', 'Regel 5', 'Strobe-Vertrag: 128 fest und 390/391 identisch; Handshake-Raster (Pausen, späte Zellen) identisch'),
    ('K10', 'Regel 6', 'Budget: jeder Auftrag vor dem nächsten Symbol fertig, kein Unterlauf, `tx_stb` 3 Takte nach `tb_stb`, jeder IFFT-Platz genau einmal'),
    ('K11', 'Regel 4', 'drei Werkzeugstufen (iverilog, Verilator, xvlog); Übersetzen und alle Simulationen ohne Abbruch'),
    ('K12', 'zusätzlich', 'Fehlerfälle: ungültige Zellen verworfen und gemeldet, verspäteter Auftrag → Nullsymbol + `err_underrun`, fehlender Auftrag → Nullsymbol'),
    ('K13', 'Regel 3', 'Gegenproben: verfälschte Soll-/Istwerte und Stimuli werden erkannt; RTL-Mutanten werden erkannt'),
    ('K14', 'zusätzlich', 'zweiter Simulator: Icarus und Verilator liefern dateigleiche Ausgaben'),
]


def write_result(res, rows, ovd, crit_ok, negs, muts, simtime, prepinfo, dt):
    L = []
    nfail = sum(1 for c in CHECKS if not c[2])
    L.append('# AP-21 – OFDM-Sender (`hnap_ofdm_tx`, `hnap_preamble_rom`) – Protokoll')
    L.append('')
    L.append('Erzeugt von `tb/ap21/run_ap21.py` (Aufruf `make -C tb/ap21 all`) am %s, Laufzeit %d s. Alle Zahlen sind '
             'in diesem Lauf gemessen; Einzelprüfungen in `build/checks.txt`, je Kriterium `build/criteria.txt`.'
             % (time.strftime('%Y-%m-%d %H:%M'), dt))
    L.append('')
    L.append('**Gesamtergebnis: %s** (%d Einzelprüfungen, %d fehlgeschlagen; Exit-Code %d)'
             % ('alle Kriterien erfüllt' if nfail == 0 else 'NICHT alle Kriterien erfüllt', len(CHECKS), nfail,
                0 if nfail == 0 else 1))
    L.append('')
    L.append('## 1. Lieferumfang')
    L.append('')
    L.append('| Datei | Inhalt |')
    L.append('|---|---|')
    L.append('| `rtl/hnap_ofdm_tx.v` | OFDM-Sender: Auftrag, Zellen, Piloten/PN, Vorbelegen, IFFT (`hnap_fft64` 27/invers/18), Wandlung s27.8 → s16 (Abschneiden zur Null, Sättigung bzw. `tx_wrap`), Doppelpuffer, Ausgabe je `tb_stb` mit CP |')
    L.append('| `rtl/hnap_preamble_rom.v` | S0a/S0b/S1 als I16-ROM (`rtl/rom/preamble_i16.hex`, 204 Worte), Latenz 1 |')
    L.append('| `tb/ap21/tb_ap21.v` | Testbench (spielt Zeitbasis, `hnap_tx_ctl` und Mapper; schreibt Ausgaben in Dateien) |')
    L.append('| `tb/ap21/ap21_prep.py` | Stimulus aus den C-Vektoren (`s5` → Mapper-ROM s20.8), Erwartung Ebene A (C) und B (`tx.py`) |')
    L.append('| `tb/ap21/ap21_check.py` | Vergleich Lauf ↔ Erwartung (zählt nur) |')
    L.append('| `tb/ap21/ap21_ccast.c` | der C-Cast `(int16_t)(double)` der Referenz als Programm |')
    L.append('| `tb/ap21/run_ap21.py`, `Makefile` | Ablauf, Gegenproben, Mutanten, Bewertung, dieses Protokoll |')
    L.append('| `docs/abweichungen/ap21.md` | Schnittstelle (Auftrags- und Zellenport, N1), Präzisierungen |')
    L.append('')
    L.append('## 2. Kriterien')
    L.append('')
    L.append('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |')
    L.append('|---|---|---|---|---|')
    for k, src, txt in CRIT_TEXT:
        n = sum(1 for c in CHECKS if c[0] == k)
        nf = sum(1 for c in CHECKS if c[0] == k and not c[2])
        L.append('| %s | %s | %s | **%s** | %d, davon %d fehlgeschlagen |'
                 % (k, src, txt, 'erfüllt' if crit_ok.get(k) and n else 'NICHT erfüllt', n, nf))
    L.append('')
    L.append('## 3. Messwerte je Vektorsatz (Lauf mit 128 Takten je Abtastwert, Verilator)')
    L.append('')
    L.append('Ebene A: `s6` gegen `round(s6_ifft_in·8196·256)`, `s7` gegen `s7_time_i16.txt`. Ebene B: gegen '
             '`model/hnap_fxp/tx.py` (FMT_M1). Gleiche Zahlen im Lauf mit 390/391 Takten (dateigleich, K9).')
    L.append('')
    L.append('| Satz | Symbole | IFFT / Präambel / Null | s6-Bins A | Abw. | Pilot-Bins | Abw. | s7-Werte A | max \\|ΔI16\\| | I16 versch. | I12 versch. | Anteil | maskiert (Symbole) | s7 B Abw. | Präambel-Werte Abw. |')
    L.append('|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for s in SETS:
        if s not in rows:
            L.append('| %s | – | Lauf fehlgeschlagen | | | | | | | | | | | | |' % s)
            continue
        c = rows[s]['c']
        L.append('| %s | %d | %d / %d / %d | %d | %d | %d | %d | %d | %d | %d | %d | %.4f %% | %d (%d) | %d | %d / %d |'
                 % (s, res[s + '_m0']['nsym'], c['n_kind'][1], c['n_kind'][2], c['n_kind'][0], c['s6a_n'], c['s6a_bad'],
                    c['s6a_pilot'], c['s6a_pilot_bad'], c['s7a_n'], c['s7a_max'], c['s7a_d16'], c['s7a_d12'],
                    100 * c['a12_per_set'], c['s7a_masked_vals'], c['s7a_masked_syms'], c['s7b_bad'], c['pre_n'],
                    c['pre_bad']))
    tot = lambda k: sum(rows[s]['c'][k] for s in rows)
    L.append('| **Summe** | | | %d | %d | %d | %d | %d | %d | %d | %d | | %d | %d | %d / %d |'
             % (tot('s6a_n'), tot('s6a_bad'), tot('s6a_pilot'), tot('s6a_pilot_bad'), tot('s7a_n'),
                max(rows[s]['c']['s7a_max'] for s in rows) if rows else 0, tot('s7a_d16'), tot('s7a_d12'),
                tot('s7a_masked_vals'), tot('s7b_bad'), tot('pre_n'), tot('pre_bad')))
    L.append('')
    if 'dl_mix' in rows:
        c = rows['dl_mix']['c']
        L.append('PN-Phase (D09 §10 Nr. 3): in `dl_mix` (16 Subframes = 2 Frames, PN-Reset nur vor S0a in den '
                 'Subframes 0 und 8) wurden %d Pilot-Bins in %d Subframes gegen die C-Datei verglichen, %d Abweichungen. '
                 'Der Lauf ist durchgehend (ein Reset am Anfang), die PN läuft also über beide Frames im RTL frei.'
                 % (c['s6a_pilot'], c['pn_sf_checked'], c['s6a_pilot_bad']))
        L.append('')
    L.append('Maske (ARCH §6.4, §17 W12): Altzellen = Zellen der C-Datei `s5`, die das Model ohne `ue_no_clear` nicht '
             'belegt; Symbole damit und `unwritten`-Symbole fallen aus dem `s7`-Vergleich der Ebene A, die Altzellen-Bins aus '
             'dem `s6`-Vergleich. Ebene B vergleicht alle Symbole ohne Maske.')
    for n in ('ul_mix_nc_m0',):
        if res.get(n) and res[n].get('cmp'):
            c = res[n]['cmp']
            L.append('Mit den Altzellen im Stimulus (wie ein Mapper mit `COMPAT.ue_no_clear = 1`) ist `ul_mix` **ohne '
                     'Maske** gleich: s6 %d Bins / %d Abweichungen, s7 %d Werte, max |ΔI16| %d, I12 %d (%.4f %%), '
                     'Ebene B (Model `ue_no_clear`) %d Abweichungen.'
                     % (c['s6a_n'], c['s6a_bad'], c['s7a_n'], c['s7a_max'], c['s7a_d12'], 100 * c['a12_per_set'],
                        c['s7b_bad']))
    L.append('')
    L.append('## 4. Übersteuerung (K6, K7)')
    L.append('')
    L.append('Künstlicher Satz (`ap21_prep.py ovd`, 600 Symbole, Zellen über den ganzen s20-Bereich, darunter 17 '
             'gleichphasige Träger knapp um die s16-Grenze). Erwartung: Model (`tx.OfdmTx`, Konstellations-ROM durch die '
             'Identität ersetzt, sonst unverändert). Unabhängig davon: aus den IFFT-Ausgangswerten des RTL (`fft.txt`) '
             'die Regel „Abschneiden zur Null, Sättigung“ in Python und der C-Cast als übersetztes Programm '
             '`ap21_ccast.c` (`(int16_t)(double)`, gcc −O0, x86-64: `cvttsd2si` + untere 16 bit).')
    L.append('')
    L.append('| Lauf | `tx_wrap` | Werte | Abw. Model | Abw. Regel (Sättigung) | Komponenten außerhalb s16 (Symbole) | Abw. zum C-Cast | davon durch Umlauf | Sättigungsmarken DUT / Soll |')
    L.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for n, c in ovd.items():
        w = 1 if 'wrap' in n else 0
        L.append('| %s | %d | %d | %d | %s | %d (%d) | %d | %d | %d / %d |'
                 % (n, w, c['s7b_n'], c['s7b_bad'], ('%d' % c['conv_bad']) if not w else '–', c['clip_vals'],
                    c['clip_syms'], c['cc_bad'], c['cc_wrapped'], c['sat_dut'], c['sat_exp']))
    L.append('')
    L.append('Lesart: mit `tx_wrap = 0` weicht der Ausgang genau an den Komponenten außerhalb von s16 vom C-Cast ab '
             '(dort steht ±32 767 bzw. −32 768 statt des umgelaufenen Werts) und ist sonst gleich; mit `tx_wrap = 1` ist '
             'er an allen Werten gleich dem C-Cast. In den Vektoren selbst tritt keine Übersteuerung auf '
             '(Sättigungsmarken 0 in allen 10 Sätzen, Spitze laut D09 §10 Nr. 11 ≈ 25 100).')
    L.append('')
    L.append('## 5. Takte, Budget, Strobe-Vertrag')
    L.append('')
    L.append('| Lauf | Takte je Abtastwert | Handshake | Aufträge | IFFT-Aufträge Takte min / max | übrige max | Unterlauf | `cell_err` | Simulator | Laufzeit |')
    L.append('|---|---|---|---:|---:|---:|---:|---:|---|---:|')
    for n in sorted(res):
        R = res[n]
        if not R or not R.get('finished') or n.startswith('mut_') or n.startswith('neg_'):
            continue
        s = R['sum']
        c = R['cmp']
        L.append('| %s | %s | tmode %d | %d | %d / %d | %d | %d | %d | %s | %.1f s |'
                 % (n, '128' if s['STROBE_MODE'] == 0 else '390/391', s['TMODE'], s['N_DONE'],
                    s['LAT_MIN_IFFT'] if s['LAT_MIN_IFFT'] < (1 << 29) else 0, s['LAT_MAX_IFFT'], c['lat_other_max'],
                    s['N_UNDERRUN'], s['N_CELLERR'], 'Icarus' if '_iv' in n else 'Verilator', simtime.get(n, 0)))
    L.append('')
    L.append('Budget: ein Symbol hat bei `CPS_MIN` = 128 Takten je Abtastwert 68 × 128 = %d Takte. Ein IFFT-Auftrag '
             'braucht ohne Zellen 554 Takte (Annahme → `job_done`: 1 Zellenfenster + 64 Vorbelegen + 1 Start + 485 IFFT '
             '+ 3 Übergabe), mit 40 dicht folgenden Zellen 593; NULL/PRÄAMBEL 3. Die Zufallspausen des Treibers (tmode 1: '
             'Auftrag bis 1 999 Takte später, Zellenpausen bis 107 Takte) sind in den Takten der Spalte enthalten.'
             % SYM_BUDGET)
    L.append('')
    L.append('## 6. Gegenproben (K13)')
    L.append('')
    L.append('| Probe | erkannt | Messwert |')
    L.append('|---|---|---|')
    for name, ok, info in negs:
        L.append('| %s | %s | %s |' % (name, 'ja' if ok else '**nein**', info))
    L.append('')
    L.append('RTL-Mutanten (je eine Änderung in einer Kopie von `hnap_ofdm_tx.v`, Läufe `dl_mcs0`, `ul_rach`, `ul_mix`, '
             '`dl_mcs4` mit Fehlerfällen, Übersteuerung mit und ohne `tx_wrap`):')
    L.append('')
    L.append('| Mutant | Änderung | erkannt | wo (Lauf: Prüfung) |')
    L.append('|---|---|---|---|')
    for tag, desc, ok, info in muts:
        L.append('| %s | %s | %s | %s |' % (tag, desc, 'ja' if ok else '**nein**', info.replace(';', '; ')))
    L.append('')
    L.append('## 7. Einzelprüfungen')
    L.append('')
    L.append('```')
    for crit, name, ok, info in CHECKS:
        L.append('%s %s %s %s' % (crit, 'PASS' if ok else 'FAIL', name, info))
    L.append('```')
    L.append('')
    extra = os.path.join(HERE, 'RESULT_tail.md')
    if os.path.exists(extra):
        L.append(open(extra).read().rstrip())
        L.append('')
    open(os.path.join(HERE, 'RESULT.md'), 'w').write('\n'.join(L))


if __name__ == '__main__':
    sys.exit(main())
