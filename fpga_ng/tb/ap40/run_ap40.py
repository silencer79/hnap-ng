#!/usr/bin/env python3
"""run_ap40.py - Abnahme AP-40 (hnap_core/hnap_top, Systemschleifen), Aufruf ueber `make -C tb/ap40 all`.

Ablauf:
  K0   Vektorbestand (sha256sum -c) und HNAP-Quellbaum unveraendert (PLAN §1 Regel 1, 7)
  K11  drei Werkzeugstufen fuer rtl/hnap_core.v, rtl/hnap_top.v, tb/ap40/tb_ap40_{core,top}.v (Regel 4)
  Kompilate: Kern (tb_ap40_core, zwei hnap_core, 256 kS/s) und Plattform (tb_ap40_top, zwei hnap_top, l_clk)
  Laeufe (parallel, AP40_JOBS): Systemschleifen, gekreuzte Rollen, Ratenwandler-Schleife, Rasterpaare
  Auswertung je Lauf: ap40_check.analyze (Sollwerte unabhaengig neu erzeugt), dann Kriterien PLAN AP-40 Nr. 1-5
  K12  Gegenproben: verfaelschte Sollwerte/Mitschriften und RTL-Mutanten von hnap_core/hnap_top werden erkannt
  RESULT.md (ap40_report.py) mit allen Messwerten; Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
RTL = os.path.join(FPGA, 'rtl')
ROM = os.path.join(RTL, 'rom')
REF = os.path.join(FPGA, 'ref')
HNAP = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
B = os.path.join(HERE, 'build')
RUN = os.path.join(B, 'run')
JOBS = int(os.environ.get('AP40_JOBS', '20'))
QUICK = '--quick' in sys.argv

sys.path.insert(0, HERE)
import ap40_check as A          # noqa: E402

CHECKS = []                     # (kriterium, name, ok, detail)
T0 = time.time()


def chk(crit, name, ok, detail=''):
    CHECKS.append((crit, name, bool(ok), str(detail)))
    print('%s %s %-40s %s' % ('PASS' if ok else 'FAIL', crit, name, detail), flush=True)


def sh(cmd, cwd=None, timeout=None, env=None):
    p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, env=env)
    return p.returncode, p.stdout.decode(errors='replace')


# ================================================================================================ K0, K11
def k0():
    rc1, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors'))
    rc2, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors_ext'))
    n1 = len(open(os.path.join(REF, 'vectors', 'SHA256SUMS')).read().split('\n')) - 1
    n2 = len(open(os.path.join(REF, 'vectors_ext', 'SHA256SUMS')).read().split('\n')) - 1
    chk('K0', 'vektorbestand', rc1 == 0 and rc2 == 0, 'vectors %d Dateien rc=%d, vectors_ext %d Dateien rc=%d' %
        (n1, rc1, n2, rc2))
    rc, out = sh(['git', '-C', HNAP, 'status', '--short'])
    chk('K0', 'hnap_quellbaum_unveraendert', rc == 0 and out.strip() == '', 'rc=%d, Zeilen=%d' % (rc, len(out.split())))


def k11():
    lint = os.path.join(FPGA, 'tools', 'lint.sh')
    jobs = [('hnap_core', [lint, '-t', 'hnap_core', '-y', RTL, os.path.join(RTL, 'hnap_core.v')]),
            ('hnap_top', [lint, '-t', 'hnap_top', '-y', RTL, os.path.join(RTL, 'hnap_top.v'),
                          os.path.join(RTL, 'hnap_core.v')]),
            ('tb_ap40_core', [lint, '--tb', '-t', 'tb_ap40_core', '-y', RTL, os.path.join(HERE, 'tb_ap40_core.v')]),
            ('tb_ap40_top', [lint, '--tb', '-t', 'tb_ap40_top', '-y', RTL, os.path.join(HERE, 'tb_ap40_top.v')])]

    def one(j):
        rc, out = sh(j[1], timeout=1800)
        last = [ln for ln in out.splitlines() if ln.startswith('HNAP_LINT_RESULT')]
        return j[0], rc, last[-1] if last else out[-300:]
    with ThreadPoolExecutor(4) as ex:
        for name, rc, last in ex.map(one, jobs):
            chk('K11', 'lint_' + name, rc == 0 and 'PASS' in last, last)


# ================================================================================================ Kompilate
def build(mode, objdir, rtl=RTL, extra=()):
    env = dict(os.environ)
    env['AP40_RTL'] = rtl
    if os.path.exists(objdir):
        shutil.rmtree(objdir)
    rc, out = sh([os.path.join(HERE, 'build.sh'), mode, objdir] + list(extra), env=env, timeout=3600)
    ok = rc == 0 and os.path.exists(os.path.join(objdir, 'Vtb'))
    return ok, rc


# ================================================================================================ Laeufe
RUNS = []


def addrun(rid, binm, **kw):
    RUNS.append(dict(id=rid, bin=binm, args=kw))


def run_one(r):
    pre = os.path.join(RUN, r['id'])
    args = ['%s=%s' % (k, v) for k, v in r['args'].items()]
    exe = r.get('exe') or os.path.join(B, 'obj_' + r['bin'], 'Vtb')
    t0 = time.time()
    try:
        rc, out = sh([exe] + args + ['romdir=' + ROM, 'out=' + pre], timeout=r.get('timeout', 5400))
    except subprocess.TimeoutExpired:
        rc, out = -9, 'Zeitueberschreitung'
    dt = time.time() - t0
    res = dict(id=r['id'], rc=rc, secs=round(dt, 1), out=out[-400:])
    if os.path.exists(pre + '.log'):
        try:
            a = A.analyze(pre)
            res['metrics'] = a['metrics']
            res['checks'] = a['checks']
        except Exception as e:      # Auswertung gescheitert = Lauf nicht bestanden
            res['checks'] = [('auswertung', False, 'Ausnahme %r' % e)]
            res['metrics'] = {}
    else:
        res['checks'] = [('mitschrift', False, 'keine Mitschrift, rc=%d %s' % (rc, out[-200:]))]
        res['metrics'] = {}
    print('RUN %-28s rc=%d %6.1fs %s' % (r['id'], rc, dt, 'ok' if all(c[1] for c in res['checks']) else
                                         'FEHLER ' + str([c[0] for c in res['checks'] if not c[1]][:4])),
          flush=True)
    return res


def run_all(runs):
    out = {}
    with ThreadPoolExecutor(JOBS) as ex:
        for res in ex.map(run_one, runs):
            out[res['id']] = res
    return out


# Parameter der Systemlaeufe je MCS: Verzoegerung D je Richtung (256 kS/s), CFO (rad/Abtastwert), Pegel
SYSP = {0: (3, 0.020, 0.90), 1: (5, -0.020, 0.50), 2: (2, 0.012, 0.80), 3: (7, -0.012, 0.60),
        4: (10, 0.008, 0.70), 5: (13, -0.008, 0.55), 6: (20, 0.005, 0.65)}
XBU_LD = {0: 1, 1: 5, 2: 68, 3: 37, 4: 300, 5: 1000, 6: 4095}      # LOOP_DELAY je MCS (gekreuzt BS -> UE)
XUB_LD = [1, 7, 68, 136, 300]                                          # LOOP_DELAY (gekreuzt UE -> BS)
NDATA = 70


def plan_main():
    mcs_list = range(7)
    for m in mcs_list:
        D, cfo, g = SYSP[m]
        base = dict(scen='sys', mcs=m, delay=D, cfo=cfo, gain=g, snr=35, seed=100 + m, ndata=NDATA, max_frames=24)
        addrun('k1_c128_m%d' % m, 'core', cps=128, **base)
        addrun('k5_c390_m%d' % m, 'core', cps=390, **base)
    D, cfo, g = SYSP[2]
    addrun('k1_ta0_m2', 'core', scen='sys', mcs=2, delay=D, cfo=cfo, gain=g, snr=35, seed=102, ndata=20,
           max_frames=10, cps=128, ta_mode=0)
    # Zusatz (informativ): Bruchteil-Verzoegerung und 18-Abgriff-Mehrwegekanal (H/platform/platform_simulation.c)
    addrun('kx_frac_m3', 'core', scen='sys', mcs=3, delay=17.25, cfo=0.01, gain=0.7, snr=35, seed=7, ndata=24,
           max_frames=12, cps=128)
    addrun('kx_mp_m1', 'core', scen='sys', mcs=1, delay=4, cfo=0.0, gain=0.8, snr=35, seed=8, ndata=24, max_frames=12,
           cps=128, mp=1)
    # K3: Ereignisfolge wie loop_mcs0/6 (idealer Kanal, Verzoegerung 1 je Richtung, UL_OFFSET_SMP = 2 -> TA 0)
    for m in (0, 6):
        addrun('k3_loop_m%d' % m, 'core', scen='sys', mcs=m, delay=1, cfo=0.0, gain=1.0, snr=300, seed=1, ndata=8,
               max_frames=8, cps=128, ul_off=2)
    # K2: gekreuzte Rollen in einer Instanz ueber hnap_loop
    for m in mcs_list:
        kw = dict(scen='xbu', mcs=m, loop_delay=XBU_LD[m], loop_cfo=[0, 0x00C49BA6, -0x00C49BA6 & 0xFFFFFFFF,
                  0x00200000, 0, 0x01000000, 0xFF000000][m], loop_gain=[0, 0x0001, 0x0502, 0x0000, 0x0301,
                  0x0000, 0x0100][m], ndata=30, max_frames=12)
        addrun('k2_xbu_c128_m%d' % m, 'core', cps=128, **kw)
        if m in (0, 3, 6):
            addrun('k5_xbu_c390_m%d' % m, 'core', cps=390, **kw)
    for ld in XUB_LD:
        addrun('k2_xub_c128_d%d' % ld, 'core', scen='xub', loop_delay=ld, rx_off=-2312, n_ra=3, max_frames=10,
               cps=128)
    # Fenster, SYMTAB an beide Instanzen (W2), SYNC_THR (W3)
    addrun('kw_window_symtab', 'core', scen='xbu', mcs=4, loop_delay=9, ndata=16, max_frames=10, cps=128,
           winprobe=1, stpatch=1)
    addrun('kw_sync_thr', 'core', scen='xbu', mcs=1, loop_delay=5, ndata=8, max_frames=8, cps=128,
           sync_thr=0x5C297D71)
    # HNAP_DBG = 0: Kern ohne Debug-Module, Fenster FEC/RING werden wie Luecken beantwortet (ap32.md §1)
    addrun('kd_nodbg_sys', 'core_nodbg', scen='sys', mcs=3, delay=4, cfo=0.01, gain=0.7, snr=35, seed=9, ndata=12,
           max_frames=8, cps=128, winprobe=1, dbg=0)
    # K4: Ratenwandler-Schleife (hnap_top, DAC -> ADC), beide Raster
    for m in mcs_list:
        kw = dict(scen='xbu', mcs=m, loop_delay=0, ndata=20, max_frames=10)
        addrun('k4_lb2_t160_m%d' % m, 'top', cps=160, **kw)
        if m in (0, 3, 6):
            addrun('k5_lb2_t390_m%d' % m, 'top', cps=390, **kw)
    addrun('k4_lbub_t160', 'top', scen='xub', loop_delay=0, rx_off=-2312, n_ra=2, max_frames=8, cps=160)


def plan_top_sys(L):
    runs = []
    for m in range(7):
        D, cfo, g = SYSP[m]
        base = dict(scen='sys', mcs=m, delay=D, cfo=cfo, gain=g, snr=35, seed=200 + m, ndata=NDATA, max_frames=24,
                    ul_off=L, rx_off=L, lref=L)
        runs.append(dict(id='k4_t160_m%d' % m, bin='top', args=dict(cps=160, **base)))
        runs.append(dict(id='k5_t390_m%d' % m, bin='top', args=dict(cps=390, **base), timeout=7200))
    return runs


# ================================================================================================ Mutanten
MUTANTS = [
    # (id, Datei, alt, neu, Lauf-Art, Beschreibung)
    ('M1', 'hnap_core.v', 'wire        tb_epoch_stb = tb_set_epoch_stb | rxc_epoch_stb;',
     'wire        tb_epoch_stb = tb_set_epoch_stb;', 'sys', 'Epoche des PL-Sync nicht an die Zeitbasis'),
    ('M2', 'hnap_core.v', '.rx_smp(rx_smp), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),',
     '.rx_smp(rx_smp), .lat_assign0(lat_assign1), .lat_assign1(lat_assign0),', 'sys',
     'gelatchte Zuweisungen an die Empfangskette mit vertauschter Paritaet'),
    ('M3', 'hnap_core.v', "wire [3:0]  ue_userid_eff = ue_id[4] ? ue_id[3:0] : 4'd1;",
     "wire [3:0]  ue_userid_eff = ue_id[3:0];", 'sys', 'DLCTRL ohne UE_ID.associated (userid 0 = unbelegt)'),
    ('M4', 'hnap_core.v', '.xb_sel(st_xb_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), '
     '.xb_wstrb(xb_wstrb),\n        .xb_ack(st_tx_ack)',
     ".xb_sel(1'b0), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),\n"
     "        .xb_ack(st_tx_ack)", 'symtab', 'SYMTAB nur an die Empfangs-Instanz geschrieben'),
    ('M5', 'hnap_core.v', 'gap_ack_r <= xb_req && sel_gap && !gap_ack_r;', "gap_ack_r <= 1'b0;", 'symtab',
     'Luecken des Adressraums nicht beantwortet'),
    ('M6', 'hnap_core.v', 'lat_loop_r <= rxc_epoch_t[31:0] - t_s62_r;',
     "lat_loop_r <= rxc_epoch_t[31:0] - t_s62_r + 32'd1;", 'symtab', 'LAT_LOOP um 1 verschoben'),
    ('M7', 'hnap_core.v', "thr_det_r  <= (thr_in_r[15:0]  == THR2_DET_R)  ? THR_DET_M  : {res_d_r[19:0], ge_d};",
     "thr_det_r  <= {res_d_r[19:0], ge_d};", 'thr', 'SYNC_THR-Vorgabecode nicht auf die Model-Konstante'),
    ('M8', 'hnap_core.v', ".epoch_valid(role[1] ? epoch_valid : 1'b1),", '.epoch_valid(epoch_valid),', 'xub',
     'gekreuzt UE-TX/BS-RX: Sendefreigabe wartet auf eine Epoche'),
    ('M9', 'hnap_core.v', '.ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),\n        .txm_en',
     ".ue_dlctrl_stb(1'b0), .ue_dlctrl(ue_dlctrl),\n        .txm_en", 'sys', 'DLCTRL nicht an die Sendekette'),
    ('M10', 'hnap_top.v', ".wr_data({adc_data_i[11:0], adc_data_q[11:0]})",
     ".wr_data({adc_data_i[15:4], adc_data_q[15:4]})", 'lb2', 'ADC-Daten nicht aus den 12 Datenbits'),
    ('M11', 'hnap_top.v', "assign dac_data_i = l_on_r ? {l_dac_r[23:12], 4'd0} : 16'd0;",
     "assign dac_data_i = l_on_r ? {l_dac_r[11:0], 4'd0} : 16'd0;",
     'lb2', 'DAC: I aus dem Q-Feld'),
    ('M12', 'hnap_top.v', "if (gate_r == 20'hFFFFF) begin", "if (gate_r[18:0] == 19'h7FFFF) begin", 'lb2',
     'STAT_LCLK_HZ mit halber Torzeit'),
    ('M13', 'hnap_top.v', "l_phase_r <= l_cnt_a_r[1:0];", "l_phase_r <= l_cnt_d_r[1:0];", 'lb2',
     'STAT_STROBE: Phase aus dem falschen Zaehler'),
]
MUT_RUN = {
    'sys': ('core', dict(scen='sys', mcs=1, delay=3, cfo=0.01, gain=0.7, snr=35, seed=5, ndata=6, max_frames=7,
                         cps=128)),
    'symtab': ('core', dict(scen='xbu', mcs=4, loop_delay=9, ndata=8, max_frames=6, cps=128, winprobe=1, stpatch=1)),
    'thr': ('core', dict(scen='xbu', mcs=1, loop_delay=5, ndata=4, max_frames=5, cps=128, sync_thr=0x5C297D71)),
    'xub': ('core', dict(scen='xub', loop_delay=7, rx_off=-2312, n_ra=1, max_frames=5, cps=128)),
    'lb2': ('top', dict(scen='xbu', mcs=2, loop_delay=0, ndata=4, max_frames=5, cps=160)),
}


def run_mutants(lat_ref):
    res = []
    os.makedirs(os.path.join(B, 'mut'), exist_ok=True)

    def one(mu):
        mid, fn, old, new, kind, desc = mu
        d = os.path.join(B, 'mut', mid)
        if os.path.exists(d):
            shutil.rmtree(d)
        rd = os.path.join(d, 'rtl')
        shutil.copytree(RTL, rd, ignore=shutil.ignore_patterns('rom'))
        src = open(os.path.join(rd, fn)).read()
        n = src.count(old)
        if n != 1:
            return mid, desc, False, 'Fundstellen %d' % n, None
        open(os.path.join(rd, fn), 'w').write(src.replace(old, new))
        binm, kw = MUT_RUN[kind]
        ok, rc = build(binm, os.path.join(d, 'obj'), rtl=rd)
        if not ok:
            return mid, desc, False, 'Kompilat rc=%d' % rc, None
        r = run_one(dict(id='mut_' + mid, bin=binm, args=kw, exe=os.path.join(d, 'obj', 'Vtb'), timeout=1800))
        fails = [c[0] for c in r['checks'] if not c[1]]
        shutil.rmtree(os.path.join(d, 'obj'), ignore_errors=True)
        return mid, desc, bool(fails), ', '.join(fails[:5]) if fails else 'nichts erkannt', r
    with ThreadPoolExecutor(min(JOBS, 4)) as ex:  # max. 4 Mutanten x -j 4; 12 x -j 16 hat am 2026-11-26 die VM abgeschossen
        for mid, desc, det, why, r in ex.map(one, MUTANTS):
            res.append((mid, desc, det, why))
            chk('K12', 'mutant_%s' % mid, det, '%s: %s' % (desc, why))
    return res


# ================================================================================================ Kriterien
def runs_ok(R, ids):
    bad = []
    for i in ids:
        r = R.get(i)
        if r is None:
            bad.append((i, 'fehlt'))
            continue
        f = [c for c in r['checks'] if not c[1]]
        if r['rc'] != 0 or f:
            bad.append((i, 'rc=%d %s' % (r['rc'], [(c[0], c[2][:60]) for c in f[:3]])))
    return bad


def eval_criteria(R, Rt, L, lb2_lat):
    allr = dict(R)
    allr.update(Rt)
    # ---- K1
    ids = ['k1_c128_m%d' % m for m in range(7)]
    bad = runs_ok(R, ids)
    chk('K1', 'k1_laeufe_fehlerfrei', not bad, 'Laeufe %d, fehlerhaft %s' % (len(ids), bad))
    rows = []
    for m in range(7):
        mm = R.get('k1_c128_m%d' % m, {}).get('metrics', {})
        rows.append((m, mm.get('dl_sf'), mm.get('ul_sf'), mm.get('dl_ok'), mm.get('dl_sent'), mm.get('ul_ok'),
                     mm.get('ul_sent'), mm.get('rach_timing'), mm.get('rach_timing_soll'), mm.get('p1_max_rad')))
    ok_sf = all(r[1] is not None and r[1] >= 64 and r[2] is not None and r[2] >= 64 for r in rows)
    chk('K1', 'k1_64_subframes_je_mcs_richtung', ok_sf,
        'MCS: (DL-Subframes, UL-Subframes) %s' % [(r[0], r[1], r[2]) for r in rows])
    ok_crc = all(r[3] == r[4] and r[5] == r[6] and r[4] and r[6] for r in rows)
    chk('K1', 'k1_ohne_crc_fehler_35db', ok_crc, 'MCS: DL richtig/gesendet, UL richtig/gesendet %s' %
        [(r[0], r[3], r[4], r[5], r[6]) for r in rows])
    ok_rt = all(r[7] is not None and r[7] == r[8] for r in rows)
    chk('K1', 'k1_rach_timing_gleich_verzoegerung', ok_rt,
        'MCS: (rach_timing, 2*D) %s' % [(r[0], r[7], r[8]) for r in rows])
    ok_p1 = all(r[9] is not None and r[9] < 0.02 for r in rows)
    chk('K1', 'k1_ta_ul_im_bs_raster', ok_p1, 'max |p1| [rad/Traeger] mit TA = rach_timing: %s' %
        [(r[0], round(r[9], 5) if r[9] is not None else None) for r in rows])
    mt = R.get('k1_ta0_m2', {}).get('metrics', {})
    m2 = R.get('k1_c128_m2', {}).get('metrics', {})
    bad = runs_ok(R, ['k1_ta0_m2'])
    ok_neg = (not bad and mt.get('p1_min_rad') is not None and mt['p1_min_rad'] >= 0.02 and
              mt.get('rach_timing') == m2.get('rach_timing') and mt.get('ta_used') == 0 and
              m2.get('ta_used', 0) != 0)
    exp_slope = -2 * math.pi * (mt.get('rach_timing') or 0) / 64
    chk('K1', 'k1_ta0_nicht_im_raster_vorzeichen', ok_neg,
        'gleiche Verzoegerung D=%s: TA=%s -> p1 max %.5f rad; TA=0 -> p1 min/mittel %s/%s rad (Soll fuer %s Abtastwerte '
        'zu spaet: %.4f); Laeufe ok: %s' % (SYSP[2][0], m2.get('ta_used'), m2.get('p1_max_rad') or -1,
                                           None if mt.get('p1_min_rad') is None else round(mt['p1_min_rad'], 4),
                                           None if mt.get('p1_mean_rad') is None else round(mt['p1_mean_rad'], 4),
                                           mt.get('rach_timing'), exp_slope, not bad))
    # ---- K2
    ids = ['k2_xbu_c128_m%d' % m for m in range(7)]
    bad = runs_ok(R, ids)
    lat = [(m, XBU_LD[m], R.get('k2_xbu_c128_m%d' % m, {}).get('metrics', {}).get('lat_loop')) for m in range(7)]
    chk('K2', 'k2_bs_tx_ue_rx', not bad and all(x[2] == x[1] for x in lat),
        'MCS 0..6 ueber hnap_loop alle DL-Kanaele bytegleich: %s; (MCS, LOOP_DELAY, LAT_LOOP) %s' % (not bad, lat))
    ids = ['k2_xub_c128_d%d' % d for d in XUB_LD]
    bad = runs_ok(R, ids)
    rt = [(d, [x[0] for x in R.get('k2_xub_c128_d%d' % d, {}).get('metrics', {}).get('assoc_req', [])])
          for d in XUB_LD]
    chk('K2', 'k2_ue_tx_bs_rx', not bad and all(x[1] and all(v == x[0] for v in x[1]) for x in rt),
        'RA ueber hnap_loop (RX_OFFSET_SMP = -2312): (LOOP_DELAY, rach_timing je Burst) %s; Laeufe ok: %s' %
        (rt, not bad))
    # ---- K3
    for m in (0, 6):
        ref = parse_events(os.path.join(REF, 'vectors', 'loop_mcs%d' % m, 'events.txt'))
        mm = R.get('k3_loop_m%d' % m, {}).get('metrics', {})
        bad = runs_ok(R, ['k3_loop_m%d' % m])
        f0 = mm.get('ev_sync', (None,))[0] if mm.get('ev_sync') else None
        got = {}
        for k in ('sync', 'rach', 'bind', 'assoc'):
            e = mm.get('ev_' + k)
            got[k] = None if e is None else (e[0] - f0, e[1])
        exp = {'sync': (0, ref.get('sync')), 'rach': (0, ref.get('rach')), 'bind': (0, ref.get('added')),
               'assoc': (0, ref.get('assoc'))}
        vals_ok = (mm.get('rach_timing') == ref.get('rach_timing') and mm.get('ta_used') == ref.get('ta') and
                   ref.get('userid') == 2)
        chk('K3', 'k3_ereignisfolge_loop_mcs%d' % m, not bad and got == exp and vals_ok,
            '(Frame rel., Subframe) PL %s, events.txt %s; rach_timing PL %s / Ref %s, TA PL %s / Ref %s, userid 2' %
            (got, exp, mm.get('rach_timing'), ref.get('rach_timing'), mm.get('ta_used'), ref.get('ta')))
    # ---- K4
    ids = ['k4_lb2_t160_m%d' % m for m in range(7)]
    bad = runs_ok(R, ids)
    xs = []
    for m in range(7):
        mm = R.get('k4_lb2_t160_m%d' % m, {}).get('metrics', {})
        xc = [int(x.split()[3]) for x in mm.get('xc', [])]
        xs.append((m, mm.get('lat_loop'), xc[0] if xc else None))
    chk('K4', 'k4_ratenwandler_gleiche_bytes', not bad,
        'hnap_top (x8 -> DAC -> ADC -> /8), MCS 0..6: alle DL-Kanaele bytegleich zu den gesendeten (wie ueber '
        'hnap_loop, K2); fehlerhaft %s' % bad)
    chk('K4', 'k4_lat_loop_gleich_gemessener_laufzeit', all(x[1] is not None and x[1] == x[2] for x in xs),
        '(MCS, LAT_LOOP, Kreuzkorrelation TX->RX 256 kS/s) %s' % xs)
    ids = ['k4_t160_m%d' % m for m in range(7)]
    bad = runs_ok(Rt, ids)
    rows = []
    for m in range(7):
        mm = Rt.get('k4_t160_m%d' % m, {}).get('metrics', {})
        rows.append((m, mm.get('dl_sf'), mm.get('ul_sf'), mm.get('rach_timing'), mm.get('rach_timing_soll'),
                     None if mm.get('p1_max_rad') is None else round(mm['p1_max_rad'], 5)))
    chk('K4', 'k4_bs_ue_mit_ratenwandlern', not bad and all(r[3] == r[4] for r in rows),
        'zwei hnap_top, UL/RX_OFFSET_SMP = LAT_LOOP = %s: (MCS, DL-Sf, UL-Sf, rach_timing, 2*D, max|p1|) %s; '
        'fehlerhaft %s' % (L, rows, bad))
    rb = runs_ok(R, ['k4_lbub_t160'])
    mm = R.get('k4_lbub_t160', {}).get('metrics', {})
    rtl_ = [x[0] for x in mm.get('assoc_req', [])]
    chk('K4', 'k4_ue_tx_bs_rx_mit_ratenwandlern', not rb and rtl_ and all(v == lb2_lat for v in rtl_),
        'RA ueber DAC -> ADC (RX_OFFSET_SMP = -2312): rach_timing %s = LAT_LOOP der Gegenrichtung %s' %
        (rtl_, lb2_lat))
    # ---- K5
    pairs = [('k1_c128_m%d' % m, 'k5_c390_m%d' % m) for m in range(7)]
    pairs += [('k2_xbu_c128_m%d' % m, 'k5_xbu_c390_m%d' % m) for m in (0, 3, 6)]
    rows5 = []
    for a, b in pairs:
        sa = allr.get(a, {}).get('metrics', {}).get('rxq_sig')
        sb = allr.get(b, {}).get('metrics', {}).get('rxq_sig')
        rows5.append((a, b, sa == sb and sa is not None, sa))
    bad = runs_ok(R, [p[1] for p in pairs])
    chk('K5', 'k5_128_390_gleiche_rxq', not bad and all(r[2] for r in rows5),
        'ohne Ratenwandler: %d Paare, RXQ (alle Worte beider Instanzen) gleich: %s; 390-Laeufe fehlerhaft %s' %
        (len(rows5), [r[2] for r in rows5], bad))
    pairs = [('k4_t160_m%d' % m, 'k5_t390_m%d' % m) for m in range(7)]
    pairs += [('k4_lb2_t160_m%d' % m, 'k5_lb2_t390_m%d' % m) for m in (0, 3, 6)]
    rows6 = []
    for a, b in pairs:
        sa = allr.get(a, {}).get('metrics', {}).get('rxq_sig')
        sb = allr.get(b, {}).get('metrics', {}).get('rxq_sig')
        rows6.append((a, b, sa == sb and sa is not None, sa))
    bad = runs_ok(allr, [p[1] for p in pairs])
    chk('K5', 'k5_160_390_gleiche_rxq_mit_ratenwandlern', not bad and all(r[2] for r in rows6),
        'mit Ratenwandler: %d Paare, RXQ gleich: %s; 390-Laeufe fehlerhaft %s' % (len(rows6), [r[2] for r in rows6],
                                                                                 bad))
    # ---- Zusatz W2/W3/Fenster
    bad = runs_ok(R, ['kw_window_symtab'])
    chk('KW', 'w2_symtab_beide_instanzen_fenster', not bad, 'Lauf kw_window_symtab: %s' % (bad or 'ok'))
    bad = runs_ok(R, ['kw_sync_thr'])
    chk('KW', 'w3_sync_thr', not bad, 'Lauf kw_sync_thr: %s' % (bad or 'ok'))
    bad = runs_ok(R, ['kd_nodbg_sys'])
    mm = R.get('kd_nodbg_sys', {}).get('metrics', {})
    chk('KW', 'hnap_dbg_0_kern', not bad, 'HNAP_DBG = 0: BS <-> UE MCS 3 DL %s/%s, UL %s/%s, Fenster FEC/RING als Luecke '
        'beantwortet, FEATURES 0x03: %s' % (mm.get('dl_ok'), mm.get('dl_sent'), mm.get('ul_ok'), mm.get('ul_sent'),
                                            bad or 'ok'))
    # ---- Regel 6: Budget in allen Laeufen (schon je Lauf geprueft: err_budget, rxq_ovf, errvec, FIFO-Fehler)
    bud = []
    for i, r in allr.items():
        s = r.get('metrics', {}).get('sum', {})
        for k in range(2):
            if 'i%d_err7' % k in s and int(s['i%d_err7' % k]) != 0:
                bud.append((i, k, 'budget'))
            for e in (2, 3):
                if 'i%d_err%d' % (k, e) in s and int(s['i%d_err%d' % (k, e)]) != 0:
                    bud.append((i, k, 'afifo%d' % e))
    chk('R6', 'budget_alle_laeufe', not bud, 'Laeufe %d, ERR_STATUS.budget/FIFO-Fehler: %s' % (len(allr), bud[:5]))
    # Informativ
    for i in ('kx_frac_m3', 'kx_mp_m1'):
        bad = runs_ok(R, [i])
        mm = R.get(i, {}).get('metrics', {})
        print('INFO %s fehlerfrei=%s DL %s/%s UL %s/%s rach %s' % (i, not bad, mm.get('dl_ok'), mm.get('dl_sent'),
                                                                   mm.get('ul_ok'), mm.get('ul_sent'),
                                                                   mm.get('rach_timing')))


def parse_events(fn):
    r = {}
    for line in open(fn):
        mo = re.match(r'sf=(\d+) sym=(\d+) (.*)', line.strip())
        if not mo:
            continue
        sf, txt = int(mo.group(1)), mo.group(3)
        if 'UE initial sync' in txt and 'sync' not in r:
            r['sync'] = sf
        elif 'RACH preamble detected' in txt:
            r['rach'] = sf
            r['rach_timing'] = int(re.search(r'rach_timing=(-?\d+)', txt).group(1))
        elif 'added user' in txt:
            r['added'] = sf
        elif 'UE associated' in txt:
            r['assoc'] = sf
            r['userid'] = int(re.search(r'userid=(\d+)', txt).group(1))
            r['ta'] = int(re.search(r'timing_advance=(-?\d+)', txt).group(1))
    return r


# ================================================================================================ Gegenproben Pruefer
def checker_negatives(R):
    src = None
    for i in ('k1_c128_m3', 'k3_loop_m0'):
        if R.get(i, {}).get('rc') == 0:
            src = i
            break
    if src is None:
        chk('K12', 'pruefer_gegenproben', False, 'kein Ausgangslauf')
        return
    pre = os.path.join(RUN, src)
    lines = open(pre + '.log').read().splitlines(True)
    neg = os.path.join(B, 'neg')
    os.makedirs(neg, exist_ok=True)

    def probe(name, mutate, want):
        p = os.path.join(neg, name)
        L2 = mutate(list(lines))
        open(p + '.log', 'w').write(''.join(L2))
        shutil.copy(pre + '.sum', p + '.sum')
        a = A.analyze(p)
        f = [c[0] for c in a['checks'] if not c[1]]
        chk('K12', 'pruefer_' + name, want in f, 'erkannt in %s' % f)

    def flip_byte(L2):                 # ein Nutzbyte eines empfangenen UL-Pakets verfaelschen
        for i, ln in enumerate(L2):
            t = ln.split()
            if t and t[0] == 'P' and t[1] == '0' and t[2][2] == '4':
                h = t[6]
                t[6] = h[:40] + ('%02x' % (int(h[40:42], 16) ^ 1)) + h[42:]
                L2[i] = ' '.join(t) + '\n'
                break
        return L2

    def drop_dl(L2):                   # ein empfangenes DL-Paket fehlt
        for i, ln in enumerate(L2):
            t = ln.split()
            if t and t[0] == 'P' and t[1] == '1' and t[2][2] == '0':
                del L2[i]
                break
        return L2

    def rach_off(L2):                  # andere eingestellte Verzoegerung als gemessen
        return [ln.replace(' delay=', ' delay=1') if ln.startswith('CFG') else ln for ln in L2]

    def p1_big(L2):                    # Pilot-Fit-Steigung ausserhalb der Schranke
        out = []
        for ln in L2:
            if ln.startswith('P1 '):
                t = ln.split()
                ln = 'P1 %s %s %d\n' % (t[1], t[2], 60000)
            out.append(ln)
        return out

    def budget(L2):
        return L2
    probe('nutzbyte', flip_byte, 'ul_alle_bytegleich')
    probe('paket_fehlt', drop_dl, 'dl_alle_bytegleich')
    probe('rach_soll', rach_off, 'rach_timing')
    # Budgetzaehler: Zusammenfassung mit einem Budget-Puls
    p = os.path.join(neg, 'budget')
    open(p + '.log', 'w').write(''.join(lines))
    s = open(pre + '.sum').read().replace('i0_err7=0', 'i0_err7=1')
    open(p + '.sum', 'w').write(s)
    f = [c[0] for c in A.analyze(p)['checks'] if not c[1]]
    chk('K12', 'pruefer_budget', 'i0_err_budget' in f, 'erkannt in %s' % f)
    # Erzeuger der Sollwerte: ein verfaelschtes Byte der Vorschrift muss alle Pakete abweisen
    orig = A.gen_payload

    def bad_gen(d, seq, mcs):
        b = bytearray(orig(d, seq, mcs))
        b[7] ^= 0x80
        return bytes(b)
    A.gen_payload = bad_gen
    f = [c[0] for c in A.analyze(pre)['checks'] if not c[1]]
    A.gen_payload = orig
    chk('K12', 'pruefer_sollwerte_verfaelscht', 'dl_alle_bytegleich' in f and 'ul_alle_bytegleich' in f,
        'erkannt in %s' % f)
    # P1-Schranke
    p = os.path.join(neg, 'p1')
    open(p + '.log', 'w').write(''.join(p1_big(list(lines))))
    shutil.copy(pre + '.sum', p + '.sum')
    a = A.analyze(p)
    chk('K12', 'pruefer_p1_schranke', a['metrics'].get('p1_max_rad', 0) >= 0.02,
        'p1_max %.4f rad (Schranke 0,02)' % a['metrics'].get('p1_max_rad', 0))


# ================================================================================================ Hauptablauf
def main():
    os.makedirs(RUN, exist_ok=True)
    k0()
    k11()
    ok_c, rc_c = build('core', os.path.join(B, 'obj_core'))
    ok_t, rc_t = build('top', os.path.join(B, 'obj_top'))
    ok_n, rc_n = build('core', os.path.join(B, 'obj_core_nodbg'), extra=['-GHNAP_DBG=0'])
    chk('K11', 'kompilat_kern', ok_c, 'rc=%d' % rc_c)
    chk('K11', 'kompilat_top', ok_t, 'rc=%d' % rc_t)
    chk('K11', 'kompilat_kern_hnap_dbg_0', ok_n, 'rc=%d' % rc_n)
    if not (ok_c and ok_t and ok_n):
        finish({}, {}, None, None, [])
        return
    plan_main()
    R = run_all(RUNS)
    # Bezugswert der Ratenwandler-Laufzeit aus der Schleife (LB2, 160 Takte, MCS 0)
    L = R.get('k4_lb2_t160_m0', {}).get('metrics', {}).get('lat_loop')
    chk('K4', 'lat_loop_bezug', isinstance(L, int) and 0 < L < 100, 'LAT_LOOP (DAC -> ADC, 160 Takte) = %s -> '
        'UL_OFFSET_SMP = RX_OFFSET_SMP = %s fuer die Laeufe mit zwei hnap_top' % (L, L))
    Rt = {}
    if isinstance(L, int):
        Rt = run_all(plan_top_sys(L))
    mut = run_mutants(L)
    checker_negatives(R)
    eval_criteria(R, Rt, L, L)
    finish(R, Rt, L, mut, MUTANTS)


def finish(R, Rt, L, mut, mutants):
    summ = dict(checks=CHECKS, secs=round(time.time() - T0), runs={k: {kk: vv for kk, vv in v.items() if kk != 'out'}
                                                                    for k, v in list(R.items()) + list(Rt.items())},
                lat_loop=L, mutants=mut)
    with open(os.path.join(B, 'summary.json'), 'w') as f:
        json.dump(summ, f, indent=1, default=str)
    nf = len([c for c in CHECKS if not c[2]])
    rc, out = sh([sys.executable, os.path.join(HERE, 'ap40_report.py'), os.path.join(B, 'summary.json'),
                  os.path.join(HERE, 'RESULT.md')])
    if rc != 0:
        print(out)
        nf += 1
    print('HNAP_TB_RESULT ap40 %s checks=%d failed=%d secs=%d' % ('PASS' if nf == 0 else 'FAIL', len(CHECKS), nf,
                                                                  time.time() - T0))
    sys.exit(0 if nf == 0 else 1)


if __name__ == '__main__':
    main()
