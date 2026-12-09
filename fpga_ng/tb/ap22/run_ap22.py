#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_ap22.py - Abnahme AP-22 (Sendekette komplett: hnap_tx_ctl, hnap_tx_top). Aufruf: make -C tb/ap22 all.

Ablauf: Pruefsummen/Quellbaum, drei Werkzeugstufen, Stimulus/Sollwerte (ap22_prep.py), Uebersetzen (Verilator, Icarus),
Laeufe (parallel), Vergleich (ap22_check.py, C-Empfaenger hnap_vecdump inject), Gegenproben, RTL-Mutanten, Bewertung je
Kriterium, Protokoll RESULT.md. Exit-Code 0 nur, wenn alle Einzelpruefungen bestehen.
Umgebung: AP22_QUICK=1 laesst Icarus-Laeufe und Mutanten aus (nur fuer die Entwicklung; make all setzt es nicht).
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
ROMREQ = os.path.join(RTL, 'rom')                          # FMT_M1-ROMs, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)
REFV = os.path.join(FPGA, 'ref', 'vectors')
HNAP = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
VECDUMP = os.path.join(FPGA, 'ref', 'build', 'harness', 'hnap_vecdump')
XVLOG = os.environ.get('XVLOG', '/opt/Xilinx/Vivado/2022.2/bin/xvlog')
NJOBS = max(2, min(12, (os.cpu_count() or 4) // 2))
QUICK = os.environ.get('AP22_QUICK') == '1'
CPS_MIN = 128
SYM_BUDGET = 68 * CPS_MIN

RTL_DUT = ['hnap_tx_ctl.v', 'hnap_tx_top.v']
RTL_DEP = ['hnap_symtab.v', 'hnap_tx_coder.v', 'hnap_mapper.v', 'hnap_ofdm_tx.v', 'hnap_ptt.v', 'hnap_cellmap.v',
           'hnap_conv_enc.v', 'hnap_crc_liquid.v', 'hnap_scrambler.v', 'hnap_fft64.v', 'hnap_mseq.v',
           'hnap_preamble_rom.v']
RTL_TB = ['hnap_axil_regs.v', 'hnap_txmem.v', 'hnap_usertab.v', 'hnap_irq.v', 'hnap_timebase.v', 'hnap_ilv_rom.v']
TB_FILES = [os.path.join(HERE, 'tb_ap22.v'), os.path.join(FPGA, 'tb', 'common', 'axil_bfm.v'),
            os.path.join(FPGA, 'tb', 'common', 'hnap_tb_strobe.v')]

# Szenario -> Aufruf von ap22_prep.py
SCEN = {
    'dl_mix': 'dl:dl_mix', 'dl_mcs0': 'dl:dl_mcs0', 'dl_mcs1': 'dl:dl_mcs1', 'dl_mcs2': 'dl:dl_mcs2',
    'dl_mcs3': 'dl:dl_mcs3', 'dl_mcs4': 'dl:dl_mcs4', 'dl_mcs5': 'dl:dl_mcs5', 'dl_mcs6': 'dl:dl_mcs6',
    'ul_mix': 'ul:ul_mix', 'ul_rach': 'rach:ul_rach', 'sat': 'sat:dl', 'fault': 'fault:dl_mcs6',
}
VEC_SCEN = ['dl_mix', 'dl_mcs0', 'dl_mcs1', 'dl_mcs2', 'dl_mcs3', 'dl_mcs4', 'dl_mcs5', 'dl_mcs6', 'ul_mix', 'ul_rach']
DL_VEC = [s for s in VEC_SCEN if s.startswith('dl_')]
NEG_PREP = {'neg_nocommit': ('dl:dl_mcs1', 'nocommit'), 'neg_nibble': ('dl:dl_mix', 'nibble'),
            'neg_noassign': ('ul:ul_mix', 'noassign')}

# RTL-Mutanten von hnap_tx_ctl.v: (Name, Beschreibung, alter Text, neuer Text)
MUTANTS = [
    ('M1', 'PN-Neubeginn nach Sendepause fehlt', "((pn_fresh_r && e_send) ? 12'h010 : 12'h000)", "12'h000"),
    ('M2', 'BS: lat_need immer 1', "lat_need    <= tx_enable;", "lat_need    <= 1'b1;"),
    ('M3', 'UE: Zuweisung aus dem DLCTRL ignoriert', "wire       asg_dat = asg_hit && asg_ul_r[{e_par, e_slot}];",
     "wire       asg_dat = 1'b1;"),
    ('M4', 'UE: Freigabe ohne tx_pend = 0', "else if (tb_stb && ev_seen_r && !tx_pend)", "else if (tb_stb && ev_seen_r)"),
    ('M16', 'UE: Freigabe sofort mit epoch_valid (Wettlauf mit der Sollversatz-Berechnung)',
     "else if (tb_stb && ev_seen_r && !tx_pend)", "else if (!tx_pend)"),
    ('M5', 'Auftrag fuer Symbol p statt p + 1', "ev_q_sym_r   <= q_sym_n;", "ev_q_sym_r   <= tx_sym;"),
    ('M6', 'Mapper: sym_first nie gesetzt', "mj_first    <= e_first;", "mj_first    <= 1'b0;"),
    ('M7', 'MCS aus der falschen Paritaet', "wire [7:0] e_desc    = desc_of(lat_desc0, lat_desc1, e_par, e_slot);",
     "wire [7:0] e_desc    = desc_of(lat_desc0, lat_desc1, !e_par, e_slot);"),
    ('M8', 'RA-Burst ohne send_ra', "cq_push = c_ue_ok && send_ra;", "cq_push = c_ue_ok;"),
    ('M9', 'ue_ra_done fehlt', "ue_ra_done <= 1'b1;", "ue_ra_done <= 1'b0;"),
    ('M10', 'DLCTRL-Nibbles aus der falschen Paritaet', "assign cj_assign = cq_h_par ? lat_assign1 : lat_assign0;",
     "assign cj_assign = cq_h_par ? lat_assign0 : lat_assign1;"),
    ('M11', 'BS: Subframe-Freigabe nicht verbraucht', "en_r[e_par] <= 1'b0;", "en_r[e_par] <= en_r[e_par];"),
    ('M12', 'verspaeteter Kanal wird nicht aufgegeben', "wire       tx_kill   = tx_late && e_first;",
     "wire       tx_kill   = 1'b0;"),
    ('M13', 'PTT-Vorschau: la_on immer 0', "la_on     <= e_send && e_txtype;", "la_on     <= 1'b0;"),
    ('M14', 'UE: Latch-Maske immer Slot 0', "lat_mask  <= 6'd1 << e_slot;", "lat_mask  <= 6'd1;"),
    ('M15', 'Ergebnis eines aufgegebenen Coder-Auftrags wird uebernommen',
     "ast_r[2 * c_area_r +: 2] <= (c_stale_r || c_err) ? AS_FREE : AS_CODED;",
     "ast_r[2 * c_area_r +: 2] <= AS_CODED;"),
]
MUT_SCEN = ['dl_mcs0', 'fault', 'ul_rach', 'ul_mix']

CHECKS = []


def chk(crit, name, ok, info=''):
    CHECKS.append((crit, name, bool(ok), str(info)))
    print('%s %s %s %s' % (crit, 'PASS' if ok else 'FAIL', name, info), flush=True)
    return bool(ok)


def sh(cmd, cwd=None, log=None, timeout=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        out = r.stdout.decode('utf-8', 'replace')
        rc = r.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b'').decode('utf-8', 'replace') + '\nTIMEOUT'
        rc = 124
    if log:
        with open(log, 'w') as f:
            f.write(out)
    return rc, out


def rtl_files(ctl=None):
    out = []
    for f in RTL_DUT + RTL_DEP + RTL_TB:
        out.append(ctl if (ctl and f == 'hnap_tx_ctl.v') else os.path.join(RTL, f))
    return out


def build_vl(mdir, ctl=None):
    cmd = ['verilator', '--binary', '--timing', '-Wno-fatal', '-Wno-lint', '-Wno-style', '-O3',
           '--top-module', 'tb_ap22', '--Mdir', mdir, '-o', 'tb_ap22',
           '-GROM_DIR="%s/rom/"' % RTL, '-GCROM_DIR="%s/"' % ROMREQ] + TB_FILES + rtl_files(ctl)
    rc, _ = sh(cmd, log=mdir + '.log', timeout=3600)
    return rc, os.path.join(mdir, 'tb_ap22')


def build_iv(vvp):
    cmd = ['iverilog', '-g2001', '-Wall', '-o', vvp, '-s', 'tb_ap22',
           '-Ptb_ap22.ROM_DIR="%s/rom/"' % RTL, '-Ptb_ap22.CROM_DIR="%s/"' % ROMREQ] + TB_FILES + rtl_files()
    rc, _ = sh(cmd, log=vvp + '.log', timeout=1800)
    return rc


def prep(name, spec, neg=None):
    d = os.path.join(B, 'prep', name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    cmd = [sys.executable, os.path.join(HERE, 'ap22_prep.py'), spec, d] + (['--neg', neg] if neg else [])
    rc, out = sh(cmd, log=os.path.join(B, 'log', 'prep_%s.log' % name))
    return name, rc, out.strip().splitlines()[-1] if out.strip() else ''


def run_sim(run):
    """run: dict(name, prep, sim ('vl'|'iv'), mode, pace, bin). Rueckgabe (name, rc, sekunden)."""
    d = os.path.join(B, 'run', run['name'])
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    p = os.path.join(B, 'prep', run['prep'])
    meta = json.load(open(os.path.join(p, 'exp.json')))['meta']
    pa = ['+ops=%s' % os.path.join(p, 'ops.hex'), '+out=o', '+kend=%d' % meta['kend'],
          '+hnap_strobe_mode=%d' % run['mode'], '+pace=%d' % run.get('pace', 0), '+seed=%d' % run.get('seed', 7)]
    if os.path.exists(os.path.join(p, 'dl.hex')):
        pa.append('+dl=%s' % os.path.join(p, 'dl.hex'))
    if run['sim'] == 'iv':
        cmd = ['vvp', '-n', os.path.join(B, 'iv', 'tb.vvp')] + pa
    else:
        cmd = [run.get('bin') or os.path.join(B, 'vl', 'tb_ap22')] + pa
    t0 = time.time()
    rc, _ = sh(cmd, cwd=d, log=os.path.join(d, 'sim.log'), timeout=5400)
    return run['name'], rc, time.time() - t0


def check_run(name, prepname, inject=True):
    d = os.path.join(B, 'run', name)
    cmd = [sys.executable, os.path.join(HERE, 'ap22_check.py'), d, os.path.join(B, 'prep', prepname)]
    if inject:
        cmd += ['--inject', VECDUMP]
    rc, out = sh(cmd, log=os.path.join(d, 'check.log'))
    try:
        return json.load(open(os.path.join(d, 'res.json')))
    except Exception:
        return dict(finished=0, err=out[-2000:])


def same_files(a, b, files=('o.smp', 'o.s6', 'o.lat')):
    for f in files:
        fa, fb = os.path.join(B, 'run', a, f), os.path.join(B, 'run', b, f)
        if not (os.path.exists(fa) and os.path.exists(fb)):
            return False
        if open(fa, 'rb').read() != open(fb, 'rb').read():
            return False
    oa = [l.split()[:5] for l in open(os.path.join(B, 'run', a, 'o.ord'))]
    ob = [l.split()[:5] for l in open(os.path.join(B, 'run', b, 'o.ord'))]
    return oa == ob


def sumv(res, k):
    return res.get('sum', {}).get(k, -1)


# --------------------------------------------------------------------------------------------- Bewertung
def ok_core(res, scen):
    """Ablauf-Fehlerfrei (alle Szenarien ausser den Fehlerfaellen)."""
    s = res.get('sum', {})
    ev = [s.get('N_ERRVEC%d' % i, -1) for i in range(8)]
    return res.get('finished') == 1 and all(v == 0 for v in ev) and s.get('N_SW_ERR') == 0 and \
        s.get('N_MISS_BLOCK') == 0 and s.get('N_EPOCH_ERR') == 0


def main():
    t_start = time.time()
    os.makedirs(os.path.join(B, 'log'), exist_ok=True)
    for sub in ('run', 'prep'):
        if os.path.isdir(os.path.join(B, sub)):
            shutil.rmtree(os.path.join(B, sub))
        os.makedirs(os.path.join(B, sub))

    # ---------------- K0: Pruefsummen, Quellbaum
    rc, out = sh('cd %s && sha256sum -c --quiet SHA256SUMS' % REFV)
    chk('K0', 'sha256_vektoren', rc == 0, 'rc=%d' % rc)
    rc, out = sh(['git', '-C', HNAP, 'status', '--short'])
    chk('K0', 'hnap_quellbaum_unveraendert', rc == 0 and out.strip() == '', 'rc=%d,zeilen=%d' % (rc, len(out.split())))
    chk('K0', 'c_empfaenger_vorhanden', os.access(VECDUMP, os.X_OK), VECDUMP)

    # ---------------- K11: drei Werkzeugstufen
    lint = os.path.join(FPGA, 'tools', 'lint.sh')
    for nm, args in (('hnap_tx_ctl', ['-t', 'hnap_tx_ctl', os.path.join(RTL, 'hnap_tx_ctl.v')]),
                     ('hnap_tx_top', ['-t', 'hnap_tx_top'] + [os.path.join(RTL, f) for f in RTL_DUT[::-1] + RTL_DEP]),
                     ('tb_ap22', ['--tb', '-t', 'tb_ap22', '-y', RTL, '-y', os.path.join(FPGA, 'tb', 'common'),
                                  os.path.join(HERE, 'tb_ap22.v')])):
        rc, out = sh(['bash', lint] + args, log=os.path.join(B, 'log', 'lint_%s.log' % nm))
        last = [l for l in out.splitlines() if l.startswith('HNAP_LINT_RESULT')]
        chk('K11', 'lint_' + nm, rc == 0, last[-1] if last else 'rc=%d' % rc)

    # ---------------- Stimulus und Sollwerte
    jobs = [(n, s, None) for n, s in SCEN.items()] + [(n, s, g) for n, (s, g) in NEG_PREP.items()]
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        for name, rc, info in ex.map(lambda a: prep(*a), jobs):
            chk('K0', 'prep_' + name, rc == 0, info)

    # ---------------- Uebersetzen
    t0 = time.time()
    rc, vlbin = build_vl(os.path.join(B, 'vl'))
    chk('K11', 'verilator_binary', rc == 0, 'rc=%d,%.0fs' % (rc, time.time() - t0))
    os.makedirs(os.path.join(B, 'iv'), exist_ok=True)
    rc = build_iv(os.path.join(B, 'iv', 'tb.vvp'))
    chk('K11', 'iverilog_kompilat', rc == 0, 'rc=%d' % rc)

    # ---------------- Laeufe
    runs = []
    for n in SCEN:
        runs.append(dict(name=n + '_m0', prep=n, sim='vl', mode=0))
        runs.append(dict(name=n + '_m1', prep=n, sim='vl', mode=1))
    for n, m in (('dl_mix', 0), ('ul_mix', 1), ('ul_rach', 0), ('fault', 1)):
        runs.append(dict(name='%s_p1m%d' % (n, m), prep=n, sim='vl', mode=m, pace=1, seed=11))
    for n in NEG_PREP:
        runs.append(dict(name=n, prep=n, sim='vl', mode=0))
    iv_runs = [] if QUICK else [dict(name='iv_' + n + '_m0', prep=n, sim='iv', mode=0) for n in ('dl_mcs0', 'sat', 'fault')]
    mut_runs = []
    mut_bins = {}
    if not QUICK:
        os.makedirs(os.path.join(B, 'mut'), exist_ok=True)
        src = open(os.path.join(RTL, 'hnap_tx_ctl.v')).read()
        for mid, desc, old, new in MUTANTS:
            n = src.count(old)
            chk('K12', 'mutant_%s_anwendbar' % mid, n == 1, 'Fundstellen=%d' % n)
            md = os.path.join(B, 'mut', mid)
            os.makedirs(md, exist_ok=True)
            with open(os.path.join(md, 'hnap_tx_ctl.v'), 'w') as f:
                f.write(src.replace(old, new, 1))
    sims = {}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        futs = [ex.submit(run_sim, r) for r in iv_runs]
        mfuts = {}
        if not QUICK:
            mfuts = {ex.submit(build_vl, os.path.join(B, 'mut', mid, 'vl'),
                               os.path.join(B, 'mut', mid, 'hnap_tx_ctl.v')): mid for mid, _d, _o, _n in MUTANTS}
        futs += [ex.submit(run_sim, r) for r in runs]
        for f in cf.as_completed(mfuts):
            mid = mfuts[f]
            rc, b = f.result()
            chk('K12', 'mutant_%s_uebersetzt' % mid, rc == 0, 'rc=%d' % rc)
            mut_bins[mid] = b
            for s in MUT_SCEN:
                r = dict(name='mut_%s_%s' % (mid, s), prep=s, sim='vl', mode=0, bin=b)
                mut_runs.append(r)
                futs.append(ex.submit(run_sim, r))
        for f in cf.as_completed(futs):
            name, rc, dt = f.result()
            sims[name] = (rc, dt)
    allruns = runs + iv_runs
    for r in allruns:
        rc, dt = sims[r['name']]
        chk('K11', 'sim_' + r['name'], rc == 0, 'rc=%d,%.1fs' % (rc, dt))

    # ---------------- Vergleich
    res = {}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        fut = {ex.submit(check_run, r['name'], r['prep'], r['name'].endswith('_m0') and not r['name'].startswith('iv_')
                         and r['prep'] in DL_VEC): r['name'] for r in allruns}
        for f in cf.as_completed(fut):
            res[fut[f]] = f.result()
    mres = {}
    if mut_runs:
        with cf.ThreadPoolExecutor(NJOBS) as ex:
            fut = {ex.submit(check_run, r['name'], r['prep'], False): r['name'] for r in mut_runs}
            for f in cf.as_completed(fut):
                mres[fut[f]] = f.result()

    measure = {}
    # K1 s6 exakt (Ebene A), K3 gegen C, K7 UE ausserhalb der Maske
    for n in VEC_SCEN:
        r = res[n + '_m0']
        c = r.get('cmp', {})
        meta = r.get('meta', {})
        measure[n] = dict(c=c, sum=r.get('sum', {}), meta=meta, inject=r.get('inject'), inject_ext=r.get('inject_ext'),
                          logs=r.get('logs'), lat=r.get('lat'), cod=r.get('cod'))
        chk('K1', n + '_s6_ebeneA', r.get('finished') == 1 and c.get('s6a_n', 0) > 0 and c.get('s6a_bad') == 0 and
            c.get('pilot_bad') == 0, 'bins=%s,abw=%s,pilot=%s/%s,pn_subframes=%s,maskiert=%s' %
            (c.get('s6a_n'), c.get('s6a_bad'), c.get('pilot_n'), c.get('pilot_bad'), c.get('pn_sf'), c.get('s6a_masked')))
        chk('K3', n + '_s7_gegen_C', c.get('s7a_n', 0) > 0 and c.get('s7a_gt1') == 0 and c.get('s7a_max', 9) <= 1,
            'werte=%s,max=%s,dI16!=0:%s,>1:%s' % (c.get('s7a_n'), c.get('s7a_max'), c.get('s7a_d16'), c.get('s7a_gt1')))
        chk('K3', n + '_i12_anteil', c.get('a12_frac', 1) <= 0.001, 'I12 versch.=%s (%.4f %%)' %
            (c.get('s7a_d12'), 100 * c.get('a12_frac', 1)))
        if c.get('pre_syms', 0):
            chk('K3', n + '_praeambel_exakt', c.get('pre_bad') == 0, 'symbole=%s,werte=%s,abw=%s' %
                (c.get('pre_syms'), c.get('pre_n'), c.get('pre_bad')))
    chk('K1', 'dl_mix_pn_zwei_frames', measure['dl_mix']['c'].get('pn_sf') == 16,
        'Subframes mit geprueften Piloten=%s' % measure['dl_mix']['c'].get('pn_sf'))
    cu = measure['ul_mix']['c']
    chk('K7', 'ul_mix_maske', cu.get('s6a_masked') == 53 and cu.get('s7a_masked_syms') == 22,
        'Altzellen-Bins=%s (Soll 53), maskierte Symbole=%s (Soll 22)' % (cu.get('s6a_masked'), cu.get('s7a_masked_syms')))
    chk('K7', 'ul_mix_ausserhalb_maske', cu.get('s6a_bad') == 0 and cu.get('s7a_gt1') == 0,
        's6 %s Bins 0 Abw., s7 %s Werte max |dI16| %s' % (cu.get('s6a_n'), cu.get('s7a_n'), cu.get('s7a_max')))
    cr = measure['ul_rach']['c']
    chk('K7', 'ul_rach_ausserhalb_maske', cr.get('s7a_masked_syms') == 2 and cr.get('s7a_gt1') == 0 and
        cr.get('pre_bad') == 0, 'unwritten-Symbole maskiert=%s, Praeambel %s Werte 0 Abw.' %
        (cr.get('s7a_masked_syms'), cr.get('pre_n')))

    # K2 s7 = Model exakt, K4 lueckenlos, K10 Budget, PTT - alle Laeufe
    for r in allruns:
        n = r['name']
        x = res[n]
        c = x.get('cmp', {})
        s = x.get('sum', {})
        scen = r['prep']
        if scen.startswith('neg_'):
            continue
        chk('K2', n + '_model_exakt', x.get('finished') == 1 and c.get('s7b_bad') == 0 and c.get('s6b_bad') == 0 and
            c.get('satb_bad') == 0 and c.get('missing_syms') == 0 and c.get('kind_bad') == 0,
            'symbole=%s,s7 werte=%s abw=%s,s6 bins=%s abw=%s,saettigungsmarken abw=%s' %
            (c.get('syms'), c.get('s7b_n'), c.get('s7b_bad'), c.get('s6b_n'), c.get('s6b_bad'), c.get('satb_bad')))
        ue = scen in ('ul_mix', 'ul_rach')
        # Strom: BS jedes Symbol 68; UE genau ein Symbol an der Uebernahme der Epoche (vor dem ersten Senden, Null)
        lb = c.get('len_bad', -1)
        lbl = c.get('len_bad_list', [])
        ok_len = (lb == 0) if not ue else (lb == 1 and c.get('len_bad_nonzero') == 0 and c.get('len_bad_win') == 0 and
                                          s.get('N_TX_JUMP') == 1 and lbl and lbl[0][0] < 8)
        chk('K4', n + '_lueckenlos', ok_len and c.get('ord_missing') == 0 and s.get('N_TXSTB_BAD') == 0 and
            s.get('N_ORDSEQ_BAD') == 0 and s.get('N_ERRVEC0') == 0 and s.get('N_ERRVEC1') == 0,
            'symbole=%s,nicht 68=%s %s,ohne Auftrag=%s,tx_stb!=tb_stb+3:%s,Auftragsfolge falsch=%s,underrun=%s,'
            'Auftrag verworfen=%s' % (c.get('syms'), lb, lbl[:2], c.get('ord_missing'), s.get('N_TXSTB_BAD'),
                                      s.get('N_ORDSEQ_BAD'), s.get('N_ERRVEC0'), s.get('N_ERRVEC1')))
        budget_ok = s.get('MAX_ORD', 1 << 30) + s.get('MAX_ACC_DLY', 1 << 30) < SYM_BUDGET and \
            s.get('MAX_LA_DLY', 999) < CPS_MIN and s.get('N_LA_LATE') == 0 and s.get('N_MAP_EARLY') == 0 and \
            s.get('N_ERRVEC3') == 0 and (s.get('N_ERRVEC2') == 0 or scen == 'fault')
        chk('K10', n + '_budget', budget_ok,
            'Auftrag->fertig max %s + Annahme nach sym_start max %s < %d; Coder max %s; Mapper max %s; la nach tb_stb max %s;'
            ' FIFO max %s; Mapper vor Annahme %s' % (s.get('MAX_ORD'), s.get('MAX_ACC_DLY'), SYM_BUDGET, s.get('MAX_COD'),
                                                     s.get('MAX_MAP'), s.get('MAX_LA_DLY'), s.get('MAX_CQ'),
                                                     s.get('N_MAP_EARLY')))
        chk('K10', n + '_ptt', c.get('ptt_on_bad') == 0 and c.get('ptt_off_bad') == 0,
            'PTT fehlt in gesendeten Abtastwerten=%s, PTT ohne Sendung=%s, PTT-Abtastwerte=%s' %
            (c.get('ptt_on_bad'), c.get('ptt_off_bad'), c.get('ptt_on_samples')))
        chk('K10', n + '_ablauf', ok_core(x, scen) or (scen == 'fault' and s.get('N_ERRVEC2') ==
                                                        x['meta'].get('budget_err') and
                                                        all(s.get('N_ERRVEC%d' % i) == 0 for i in (0, 1, 3, 4, 5, 6, 7))),
            'err_vec=%s,sw_err=%s,block_verpasst=%s' % ([s.get('N_ERRVEC%d' % i) for i in range(8)], s.get('N_SW_ERR'),
                                                        s.get('N_MISS_BLOCK')))
        lg = x.get('logs', {})
        chk('K5' if scen in ('dl_mix',) else ('K8' if ue else 'K14'), n + '_register', lg.get('bad') == 0 and
            lg.get('missing') == 0, 'LOG %s geprueft, %s falsch, %s fehlen' % (lg.get('n'), lg.get('bad'), lg.get('missing')))

    # K5 fehlendes / verworfenes COMMIT (dl_mix, X1...X3)
    m = measure['dl_mix']
    s, lat, ie = m['sum'], m['lat'], m['inject_ext'] or {}
    chk('K5', 'late_ereignisse', s.get('N_EV_LATE') == 3 and s.get('N_EV_ERR') == 3 and lat.get('miss') == 2,
        'IRQ-Quelle LATE=%s, ERR=%s (Soll je 3: 2 verpasste Latch-Punkte + 1 verworfenes COMMIT), Latch ohne COMMIT=%s' %
        (s.get('N_EV_LATE'), s.get('N_EV_ERR'), lat.get('miss')))
    chk('K5', 'null_dlctrl_c_empfaenger', ie.get('inject_dlctrl_crc_ok') == 18 and ie.get('inject_dlctrl_crc_fail') == 0
        and ie.get('inject_slots_crc_ok') == ie.get('inject_slots_expected_after_sf0') == 63 and
        ie.get('inject_slots_crc_fail') == 0 and ie.get('inject_slots_payload_mismatch') == 0,
        'Strom K 8...26 (+X1...X3): DLCTRL CRC ok %s/fail %s, Slots ok %s von %s erwartet, Nutzdaten abw. %s' %
        (ie.get('inject_dlctrl_crc_ok'), ie.get('inject_dlctrl_crc_fail'), ie.get('inject_slots_crc_ok'),
         ie.get('inject_slots_expected_after_sf0'), ie.get('inject_slots_payload_mismatch')))
    for k in measure['dl_mix']['meta'].get('x', []):
        chk('K5', 'x_%d_gesendet' % k, str(k) in m['c'].get('sent_by_k', {}),
            'gesendete Symbole=%s' % m['c'].get('sent_by_k', {}).get(str(k)))

    # K6 HDL-TX -> C-RX
    for n in DL_VEC:
        ij = measure[n]['inject'] or {}
        crit_n = 59 if n == 'dl_mix' else ij.get('inject_slots_expected_after_sf0')
        chk('K6', n + '_c_empfaenger', ij.get('rc') == 0 and ij.get('inject_slots_crc_ok') == crit_n and
            ij.get('inject_slots_expected_after_sf0') == crit_n and ij.get('inject_slots_crc_fail') == 0 and
            ij.get('inject_slots_payload_mismatch') == 0 and ij.get('inject_dlctrl_crc_fail') == 0 and
            ij.get('inject_syncinfo_crc_fail') == 0,
            'Slots CRC ok %s/%s, fail %s, Nutzdaten abw. %s, DLCTRL ok %s fail %s, Sync-Info ok %s, Syncs %s' %
            (ij.get('inject_slots_crc_ok'), ij.get('inject_slots_expected_after_sf0'), ij.get('inject_slots_crc_fail'),
             ij.get('inject_slots_payload_mismatch'), ij.get('inject_dlctrl_crc_ok'), ij.get('inject_dlctrl_crc_fail'),
             ij.get('inject_syncinfo_crc_ok'), ij.get('inject_sync_count')))

    # K8 UE-Regeln
    mu = measure['ul_mix']
    sb = mu['c'].get('sent_by_k', {})
    chk('K8', 'ue_vor_epoche_nichts', all(str(k) not in sb for k in range(0, 8)),
        'K 1, 2 zugewiesen + COMMIT vor der Epoche; gesendet in K < 8: %s' % {k: v for k, v in sb.items() if int(k) < 8})
    xk = mu['meta'].get('x', [])
    chk('K8', 'ue_ohne_zuweisung_ohne_commit_nichts', all(str(k) not in sb for k in xk) and len(xk) == 5,
        'K %s: ohne Zuweisung / CRC-Fehler / nur COMMIT ohne Deskriptor / ohne COMMIT; gesendet: %s' %
        (xk, {k: v for k, v in sb.items() if int(k) in xk}))
    chk('K8', 'ue_late_genau_einmal', mu['sum'].get('N_EV_LATE') == 1 and mu['lat'].get('miss') == 1,
        'LATE-Ereignisse=%s, Latch ohne COMMIT=%s (Soll 1: K %s)' % (mu['sum'].get('N_EV_LATE'), mu['lat'].get('miss'),
                                                                     xk[3] if len(xk) > 3 else '?'))
    chk('K8', 'ue_kanaele_gesendet', mu['cod'].get('kinds', {}).get('3') == mu['meta'].get('n_ulslot') and
        mu['cod'].get('kinds', {}).get('4') == mu['meta'].get('n_ulctrl'),
        'Coder: UL-Slots %s (Soll %s), ULCTRL %s (Soll %s)' % (mu['cod'].get('kinds', {}).get('3'), mu['meta'].get('n_ulslot'),
                                                             mu['cod'].get('kinds', {}).get('4'), mu['meta'].get('n_ulctrl')))
    mr = measure['ul_rach']
    sl = mr['c'].get('sent_list', [])
    chk('K8', 'ra_genau_einmal_50_53', sl == [[16, 50], [16, 51], [16, 52], [16, 53]] and mr['sum'].get('N_RA_DONE') == 1,
        'gesendete Symbole (K, sym)=%s, ue_ra_done=%s; K 8 (ohne send_ra) und K 24 (send_ra geloescht) ohne Burst' %
        (sl, mr['sum'].get('N_RA_DONE')))

    # K9 Strobe-Vertrag und Handshake-Raster: Ausgaben identisch
    for n in SCEN:
        chk('K9', n + '_128_gleich_390', same_files(n + '_m0', n + '_m1'), 'smp, s6, lat, ord dateigleich')
    for n, mo in (('dl_mix', 0), ('ul_mix', 1), ('ul_rach', 0), ('fault', 1)):
        chk('K9', '%s_softwarepausen_gleich' % n, same_files('%s_p1m%d' % (n, mo), '%s_m%d' % (n, mo)),
            'Zufallspausen der Software + zufaellige AXI-Reihenfolge')
    # K13 zweiter Simulator
    for r in iv_runs:
        ref = r['name'][3:]
        chk('K13', r['name'] + '_gleich_verilator', same_files(r['name'], ref, ('o.smp', 'o.s6', 'o.lat', 'o.cod', 'o.log')),
            'smp, s6, lat, cod, log, ord dateigleich')

    # K14 Uebersteuerung, Fehlkonfiguration
    xs = res['sat_m0']
    chk('K14', 'saettigung_cnt_tx_sat', xs.get('sum', {}).get('N_TXSAT') == sum(xs['meta'].get('sat_samples', [-1])) and
        xs['cmp'].get('sat_dut') == xs.get('sum', {}).get('N_TXSAT') and xs['cmp'].get('satb_bad') == 0,
        'tx_stb & tx_sat=%s (Model: %s Abtastwerte gesaettigt, %s umgelaufen)' %
        (xs.get('sum', {}).get('N_TXSAT'), xs['meta'].get('sat_samples', [0])[0], xs['meta'].get('sat_samples', [0, 0])[1]))
    xf = res['fault_m0']
    chk('K14', 'fehlkonfiguration_budget', xf.get('sum', {}).get('N_ERRVEC2') == xf['meta'].get('budget_err') and
        xf['cmp'].get('s7b_bad') == 0, 'Budgetfehler (Kanalsymbole ohne Zellen)=%s (Soll %s), Ausgang = Model' %
        (xf.get('sum', {}).get('N_ERRVEC2'), xf['meta'].get('budget_err')))
    chk('K14', 'uebersprungener_latch_nicht_gesendet', '14' not in xf['cmp'].get('sent_by_k', {}) and
        '15' in xf['cmp'].get('sent_by_k', {}), 'gesendet je K=%s' % xf['cmp'].get('sent_by_k'))

    # K12 Gegenproben: Sollwert/Istwert verfaelscht, Stimulus verfaelscht, C-Empfaenger, Mutanten
    negs = []
    negs += gegenproben_soll(res)
    for n, crit in (('neg_nocommit', 's7b'), ('neg_nibble', 's6a'), ('neg_noassign', 's7b')):
        c = res[n].get('cmp', {})
        bad = c.get('s7b_bad', 0) + c.get('s6a_bad', 0) + c.get('s6b_bad', 0)
        negs.append((n, bad > 0, 's7b=%s,s6b=%s,s6a=%s' % (c.get('s7b_bad'), c.get('s6b_bad'), c.get('s6a_bad'))))
    negs.append(gegenprobe_cempf())
    for nm, ok, info in negs:
        chk('K12', 'gegenprobe_' + nm, ok, info)
    mut_tab = []
    if not QUICK:
        orig = {s: res[s + '_m0'] for s in MUT_SCEN}
        for mid, desc, _o, _n in MUTANTS:
            where = []
            for s in MUT_SCEN:
                x = mres.get('mut_%s_%s' % (mid, s), {})
                w = differs(x, orig[s])
                if w:
                    where.append('%s:%s' % (s, '+'.join(w)))
            mut_tab.append((mid, desc, where))
            chk('K12', 'mutant_' + mid, bool(where), '; '.join(where) if where else 'NICHT erkannt')

    dt = time.time() - t_start
    write_result(measure, res, mut_tab, negs, dt, sims)
    nfail = sum(1 for c in CHECKS if not c[2])
    print('HNAP_TB_RESULT ap22 %s pruefungen=%d fehlgeschlagen=%d (%.0f s)' %
          ('PASS' if nfail == 0 else 'FAIL', len(CHECKS), nfail, dt))
    return 0 if nfail == 0 else 1


def differs(x, ref):
    """Woran ein Mutantenlauf scheitert (Liste leer = nicht erkannt)."""
    w = []
    if x.get('finished') != 1:
        return ['kein_ende']
    c, rc = x.get('cmp', {}), ref.get('cmp', {})
    for k in ('s7b_bad', 's6b_bad', 's6a_bad', 's7a_gt1', 'pre_bad', 'len_bad', 'ord_missing', 'ptt_on_bad',
              'ptt_off_bad', 'zero_bad'):
        if c.get(k) != rc.get(k):
            w.append(k)
    if x.get('logs', {}).get('bad') != ref.get('logs', {}).get('bad'):
        w.append('register')
    s, rs = x.get('sum', {}), ref.get('sum', {})
    for k in ['N_ERRVEC%d' % i for i in range(8)] + ['N_EV_LATE', 'N_RA_DONE', 'N_ORDSEQ_BAD', 'N_SW_ERR']:
        if s.get(k) != rs.get(k):
            w.append(k)
    return w


def gegenproben_soll(res):
    """Verfaelschte Soll-/Istwerte muessen mit genau der erwarteten Zahl Abweichungen gemeldet werden."""
    out = []
    src = os.path.join(B, 'run', 'dl_mcs0_m0')
    pdir = os.path.join(B, 'prep', 'dl_mcs0')
    exp = json.load(open(os.path.join(pdir, 'exp.json')))

    def run_with(modfn, name, modrun=None):
        d = os.path.join(B, 'neg', name)
        if os.path.isdir(d):
            shutil.rmtree(d)
        shutil.copytree(src, os.path.join(d, 'run'), ignore=shutil.ignore_patterns('inject*', 'res.json'))
        os.makedirs(os.path.join(d, 'prep'))
        e = json.loads(json.dumps(exp))
        if modfn:
            modfn(e)
        json.dump(e, open(os.path.join(d, 'prep', 'exp.json'), 'w'))
        if modrun:
            modrun(os.path.join(d, 'run'))
        rc, _ = sh([sys.executable, os.path.join(HERE, 'ap22_check.py'), os.path.join(d, 'run'), os.path.join(d, 'prep')])
        return json.load(open(os.path.join(d, 'run', 'res.json')))

    sel = [i for i, e in enumerate(exp['syms']) if e.get('a') and e['mtype'] == 'pilot'][5]

    def m1(e):
        e['syms'][sel]['m'][10][0] += 1

    def m2(e):
        e['syms'][sel]['a']['xc'][46][0] = -e['syms'][sel]['a']['xc'][46][0]

    def m3(e):
        e['syms'][sel]['a']['s7c'][20][1] += 2

    pre = [i for i, e in enumerate(exp['syms']) if e.get('a') and e['mtype'] == 'S1'][0]

    def m4(e):
        e['syms'][pre]['a']['s7c'][3][0] += 1

    def m5(e):
        e['meta']['logs'][0][2] += 1

    def m6run(d):
        fn = os.path.join(d, 'o.smp')
        ls = open(fn).read().splitlines()
        tgt = '%d %d 10 ' % (exp['syms'][sel]['k'], exp['syms'][sel]['s'])
        for i, l in enumerate(ls):
            if l.startswith(tgt):
                t = l.split()
                t[4] = str(int(t[4]) ^ 1)
                ls[i] = ' '.join(t)
                break
        open(fn, 'w').write('\n'.join(ls) + '\n')

    r = run_with(m1, 'soll_model_s7')
    out.append(('soll_model_s7_plus1', r['cmp']['s7b_bad'] == 1, 's7b_abw=%s' % r['cmp']['s7b_bad']))
    r = run_with(m2, 'soll_c_s6_pilot')
    out.append(('soll_c_s6_pilotvorzeichen', r['cmp']['s6a_bad'] == 1 and r['cmp']['pilot_bad'] == 1,
                's6a_abw=%s,pilot_abw=%s' % (r['cmp']['s6a_bad'], r['cmp']['pilot_bad'])))
    r = run_with(m3, 'soll_c_s7')
    out.append(('soll_c_s7_plus2', r['cmp']['s7a_gt1'] == 1, 'groesser1=%s,max=%s' % (r['cmp']['s7a_gt1'], r['cmp']['s7a_max'])))
    r = run_with(m4, 'soll_c_praeambel')
    out.append(('soll_c_praeambel_plus1', r['cmp']['pre_bad'] == 1, 'pre_abw=%s' % r['cmp']['pre_bad']))
    r = run_with(m5, 'soll_register')
    out.append(('soll_registerwert', r['logs']['bad'] == 1, 'register_falsch=%s' % r['logs']['bad']))
    r = run_with(None, 'ist_abtastwert', m6run)
    out.append(('ist_abtastwert_bit', r['cmp']['s7b_bad'] == 1, 's7b_abw=%s,s7a d16=%s' % (r['cmp']['s7b_bad'],
                                                                                         r['cmp']['s7a_d16'])))
    return out


def gegenprobe_cempf():
    """C-Empfaenger: HDL-Strom von dl_mcs0 mit verfaelschtem Slot (Symbole 5...8 von K = 9 genullt) muss scheitern."""
    sys.path.insert(0, HERE)
    import ap22_check as ck
    d = os.path.join(B, 'neg', 'cempf')
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    smp, _ = ck.read_smp(os.path.join(B, 'run', 'dl_mcs0_m0', 'o.smp'))
    for s in range(5, 9):
        smp[(9, s)] = [(v[0], 0, 0, v[3], v[4]) for v in smp[(9, s)]]
    keys = [(k, s) for k in (8, 9) for s in range(64)]
    r = ck.run_inject(VECDUMP, smp, keys, d, os.path.join(REFV, 'dl_mcs0', 'dl_assign.txt'),
                      os.path.join(REFV, 'dl_mcs0', 's1_fecin_bytes.txt'))
    bad = r.get('inject_slots_crc_fail', 0) + r.get('inject_slots_payload_mismatch', 0)
    return ('c_empfaenger_verfaelschter_slot', bad > 0, 'Slots CRC ok %s, fail %s, Nutzdaten abw. %s' %
            (r.get('inject_slots_crc_ok'), r.get('inject_slots_crc_fail'), r.get('inject_slots_payload_mismatch')))


# --------------------------------------------------------------------------------------------- Protokoll
CRIT = [
    ('K0', 'Regel 1/7', 'Vektorbestand (Prüfsummen) und HNAP-Quellbaum unverändert; C-Empfänger vorhanden; Stimulus/Sollwerte erzeugt'),
    ('K1', 'PLAN', 'Abtaststrom über alle Subframes: `s6` exakt (Ebene A, alle 10 Vektorsätze; inkl. Pilotwerte und PN-Phase über zwei Frames von `dl_mix`)'),
    ('K2', 'PLAN', '`s7` = Model exakt (Ebene B, `tx.py`, ganzer Strom inkl. Anlauf, Zusatz-Subframes, Sättigungsmarken; alle Läufe)'),
    ('K3', 'PLAN', '`s7` gegen C ±1 LSB (Vektorfenster), I12 ≤ 0,1 % je Satz, Präambeln exakt'),
    ('K4', 'PLAN', 'Symbol für Symbol lückenlos: jedes Symbol 68 Abtastwerte (auch `zero`), je Symbol ein Auftrag, kein Unterlauf, `tx_stb` 3 Takte nach `tb_stb`'),
    ('K5', 'PLAN [Stufe 1]', 'fehlendes COMMIT → nur Piloten/Null-DLCTRL und `late_commit`, IRQ `LATE` und `ERR`, `CNT_LATE`; verworfenes COMMIT → `CNT_COMMIT_DROP`, `valid` gelöscht'),
    ('K6', 'PLAN', 'HDL-TX → C-RX: der unveränderte C-Empfänger (`inject`) dekodiert die HDL-Abtastwerte von `dl_mix` mit 59/59 Slots CRC-richtig und bytegleich (zusätzlich `dl_mcs0…6`)'),
    ('K7', 'PLAN', 'UE-Abtastwerte von `ul_mix`/`ul_rach` gleich den Vektoren außerhalb der dokumentierten Maske'),
    ('K8', 'PLAN [Review]', 'UE: kein zweites Senden ohne erneutes COMMIT; ohne zuweisendes DLCTRL trotz gültigem Deskriptor kein Senden; vor Epoche nichts; RA-Burst nur nach `send_ra`, genau einmal, auf UL-Symbolen 50…53 von Subframe 0'),
    ('K9', 'Regel 5', 'Strobe-Vertrag: 128 fest und 390/391 dateigleich; Software-Pausen/AXI-Reihenfolge ohne Einfluss'),
    ('K10', 'Regel 6', 'Budget: jeder Auftrag vor dem nächsten Symbol fertig, Antwort auf die PTT-Vorschau vor dem nächsten `tb_stb`, kein FIFO-Überlauf, Mapper nicht vor der OFDM-Annahme; PTT deckt jedes gesendete Symbol'),
    ('K11', 'Regel 4', 'drei Werkzeugstufen (iverilog, Verilator, xvlog); Übersetzen und alle Simulationen ohne Abbruch'),
    ('K12', 'Regel 3', 'Gegenproben: verfälschte Soll-/Istwerte, verfälschter Stimulus, verfälschter HDL-Strom am C-Empfänger und RTL-Mutanten werden erkannt'),
    ('K13', 'zusätzlich', 'zweiter Simulator: Icarus und Verilator dateigleich'),
    ('K14', 'zusätzlich', 'Übersteuerung (`CNT_TX_SAT`, `ERR_STATUS.tx_sat`, `COMPAT.tx_wrap`), Fehlkonfiguration `LATCH_LEAD = 1` (Budgetfehler ohne Hängenbleiben), übersprungener Latch-Punkt'),
]


def write_result(measure, res, mut_tab, negs, dt, sims):
    crit_ok = {}
    for c in CHECKS:
        crit_ok.setdefault(c[0], [0, 0])
        crit_ok[c[0]][0] += 1
        crit_ok[c[0]][1] += (not c[2])
    nfail = sum(1 for c in CHECKS if not c[2])
    L = []
    L.append('# AP-22 – Sendekette komplett (`hnap_tx_ctl`, `hnap_tx_top`) – Protokoll\n')
    L.append('Erzeugt von `tb/ap22/run_ap22.py` (Aufruf `make -C tb/ap22 all`) am %s, Laufzeit %.0f s. Alle Zahlen sind in '
             'diesem Lauf gemessen; Einzelprüfungen in `build/checks.txt`.\n' % (time.strftime('%Y-%m-%d %H:%M'), dt))
    L.append('**Gesamtergebnis: %s** (%d Einzelprüfungen, %d fehlgeschlagen; Exit-Code %d)%s\n' %
             ('alle Kriterien erfüllt' if nfail == 0 else 'NICHT alle Kriterien erfüllt', len(CHECKS), nfail,
              0 if nfail == 0 else 1, ' – **Schnelllauf ohne Icarus/Mutanten**' if QUICK else ''))
    L.append('## 1. Kriterien\n')
    L.append('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |')
    L.append('|---|---|---|---|---|')
    for k, h, t in CRIT:
        n, f = crit_ok.get(k, [0, 0])
        L.append('| %s | %s | %s | **%s** | %d, davon %d fehlgeschlagen |' % (k, h, t, 'erfüllt' if (n and not f) else
                                                                           'NICHT erfüllt', n, f))
    L.append('')
    L.append('## 2. Messwerte je Vektorsatz (Lauf 128 Takte je Abtastwert, Verilator; 390/391 dateigleich)\n')
    L.append('Ebene A: `s6` gegen `round(s6_ifft_in·8196·256)` je Bin (IFFT-Eingang des RTL), `s7` gegen `s7_time_i16.txt`; '
             'Ebene B gegen `model/hnap_fxp/tx.py` über den ganzen Strom (Anlauf K < 8, Vektorfenster, Zusatz-Subframes).\n')
    L.append('| Satz | Symbole (Strom) | Vektorfenster K | s6-Bins A | Abw. | Pilot-Bins | Abw. | PN-Subframes | s7-Werte A | max \\|ΔI16\\| | ΔI16≠0 | I12 versch. | Anteil | maskiert Bins/Symbole | s7 B Werte | Abw. | C-RX Slots ok/erwartet |')
    L.append('|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|')
    for n in VEC_SCEN:
        m = measure[n]
        c = m['c']
        ij = m['inject'] or {}
        L.append('| %s | %s | %s…%s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %.4f %% | %s / %s | %s | %s | %s |' % (
            n, c.get('syms'), m['meta'].get('k0'), m['meta'].get('k0', 0) + m['meta'].get('nsf', 0) - 1, c.get('s6a_n'),
            c.get('s6a_bad'), c.get('pilot_n'), c.get('pilot_bad'), c.get('pn_sf'), c.get('s7a_n'), c.get('s7a_max'),
            c.get('s7a_d16'), c.get('s7a_d12'), 100 * c.get('a12_frac', 0), c.get('s6a_masked'), c.get('s7a_masked_syms'),
            c.get('s7b_n'), c.get('s7b_bad'), ('%s/%s' % (ij.get('inject_slots_crc_ok'), ij.get('inject_slots_expected_after_sf0')))
            if ij else '–'))
    L.append('')
    ij = measure['dl_mix']['inject'] or {}
    ie = measure['dl_mix']['inject_ext'] or {}
    L.append('**HDL-TX → C-RX (`dl_mix`):** Strom K = 8…23 (69 632 Abtastwerte, I12 = I16 >> 4) → `hnap_vecdump inject '
             '--assign dl_assign.txt --expect s1_fecin_bytes.txt`: Slots CRC ok **%s** von %s erwartet, CRC-Fehler %s, '
             'Nutzdaten abweichend %s; DLCTRL %s/%s, Sync-Info %s/%s, Synchronisationen %s. Verlängert um X1…X3 (K = 24…26): '
             'DLCTRL %s ok/%s Fehler, Slots %s/%s.\n' % (
                 ij.get('inject_slots_crc_ok'), ij.get('inject_slots_expected_after_sf0'), ij.get('inject_slots_crc_fail'),
                 ij.get('inject_slots_payload_mismatch'), ij.get('inject_dlctrl_crc_ok'), ij.get('inject_dlctrl_crc_fail'),
                 ij.get('inject_syncinfo_crc_ok'), ij.get('inject_syncinfo_crc_fail'), ij.get('inject_sync_count'),
                 ie.get('inject_dlctrl_crc_ok'), ie.get('inject_dlctrl_crc_fail'), ie.get('inject_slots_crc_ok'),
                 ie.get('inject_slots_expected_after_sf0')))
    L.append('## 3. Registerprotokoll der Software (LOG-Befehle, je Szenario)\n')
    L.append('| Lauf | Kennung | Adresse | gelesen | Soll (Maske) |')
    L.append('|---|---:|---|---|---|')
    for n in ('dl_mix_m0', 'ul_mix_m0', 'ul_rach_m0', 'sat_m0', 'fault_m0'):
        for row in res[n].get('logs', {}).get('rows', []):
            tag, addr, got, val, mask = row
            L.append('| %s | %s | 0x%03X | %s | 0x%X (0x%X) |' % (n, tag, addr, ('0x%08X' % got) if got is not None else
                                                                 'fehlt', val, mask))
    L.append('')
    L.append('## 4. Takte, Budget, Strobe-Vertrag\n')
    L.append('| Lauf | Takte je Abtastwert | Software | Takte | Symbole | IFFT | Coder | Latch | max Coder | max Mapper | max Auftrag→fertig | max Annahme nach sym_start | max la nach tb_stb | FIFO max | Laufzeit |')
    L.append('|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in sorted(res):
        if r.startswith('neg_'):
            continue
        s = res[r].get('sum', {})
        L.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %.1f s |' % (
            r, '390/391' if s.get('STROBE_MODE') == 1 else '128', 'Pausen' if s.get('PACE') == 1 else 'dicht',
            s.get('CYCLES'), s.get('N_SYMSTART'), s.get('N_IFFT'), s.get('N_COD'), s.get('N_LAT'), s.get('MAX_COD'),
            s.get('MAX_MAP'), s.get('MAX_ORD'), s.get('MAX_ACC_DLY'), s.get('MAX_LA_DLY'), s.get('MAX_CQ'),
            sims.get(r, (0, 0))[1]))
    L.append('')
    cod = measure['dl_mix']['cod'].get('max', {})
    L.append('Coder je Auftrag (Annahme → `done`, `dl_mix`): %s. Budget je Symbol bei `CPS_MIN`: 68 × 128 = %d Takte; '
             'Symbol-Auftrag (Annahme → `job_done`) höchstens %s Takte, angenommen höchstens %s Takte nach `tx_sym_start`.\n'
             % (', '.join('%s: %s' % kv for kv in sorted(cod.items())), SYM_BUDGET, measure['dl_mix']['sum'].get('MAX_ORD'),
                measure['dl_mix']['sum'].get('MAX_ACC_DLY')))
    L.append('## 5. Gegenproben und Mutanten (K12)\n')
    L.append('| Probe | erkannt | Messwert |')
    L.append('|---|---|---|')
    for nm, ok, info in negs:
        L.append('| %s | %s | %s |' % (nm, 'ja' if ok else 'NEIN', info))
    L.append('')
    if mut_tab:
        L.append('RTL-Mutanten (je eine Änderung in einer Kopie von `hnap_tx_ctl.v`; Läufe %s, 128 Takte):\n' % ', '.join(MUT_SCEN))
        L.append('| Mutant | Änderung | erkannt | wo (Lauf: Prüfung) |')
        L.append('|---|---|---|---|')
        for mid, desc, where in mut_tab:
            L.append('| %s | %s | %s | %s |' % (mid, desc, 'ja' if where else 'NEIN', '; '.join(where)))
        L.append('')
    L.append('## 6. Einzelprüfungen\n')
    L.append('```')
    for c in CHECKS:
        L.append('%s %s %s %s' % (c[0], 'PASS' if c[2] else 'FAIL', c[1], c[3]))
    L.append('```\n')
    tail = os.path.join(HERE, 'RESULT_tail.md')
    if os.path.exists(tail):
        L.append(open(tail).read())
    with open(os.path.join(HERE, 'RESULT.md'), 'w') as f:
        f.write('\n'.join(L) + '\n')
    with open(os.path.join(B, 'checks.txt'), 'w') as f:
        for c in CHECKS:
            f.write('%s %s %s %s\n' % (c[0], 'PASS' if c[2] else 'FAIL', c[1], c[3]))


if __name__ == '__main__':
    sys.exit(main())
