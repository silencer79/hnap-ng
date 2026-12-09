#!/usr/bin/env python3
"""
run_ap27.py - Abnahmelauf AP-27 (Empfangskette UE): alle Kriterien pruefen, RESULT.md schreiben.
Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.

  python3 run_ap27.py [--quick]        --quick: ohne PER-Saetze und Mutanten (Entwicklung, kein RESULT.md)
Umgebung: AP27_JOBS (gleichzeitige Prozesse, Vorgabe 16)

Ablauf:
  K0  Vektorbestand (sha256sum -c) von ref/vectors, ref/vectors_ext; PER-Saetze ueber
      ref/gen_vectors_ext.sh per nach build/per (5 Seeds, 1205 Slots je MCS und CFO-Vorzeichen)
  K1  drei Werkzeugstufen (tools/lint.sh) fuer rtl/hnap_slotctl.v, rtl/hnap_rx_top.v und tb_ap27.v
  Laeufe   Verilator-Kompilat tb_ap27; je Fall Erwartung aus dem Model (ap27_gen.py), Lauf in beiden
           Strobe-Rastern (128 fest, 390/391), Auswertung ap27_check.py
  Negativproben  verfaelschte Erwartung / Budgetzaehler; RTL-Mutanten muessen erkannt werden
  PER      je Kanalpunkt (MCS x CFO-Vorzeichen): PER(HDL) = PER(Model), PER(Model) <= PER(C) + 0,005
"""
import concurrent.futures as cf
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(HERE, 'build')
ROM = os.path.join(ROOT, 'rtl', 'rom')
REF = os.path.join(ROOT, 'ref')
JOBS = int(os.environ.get('AP27_JOBS', '16'))
PY = sys.executable

RTL = ['hnap_rx_top', 'hnap_slotctl', 'hnap_rx_ringbuf', 'hnap_rx_load', 'hnap_nco', 'hnap_fft64', 'hnap_sync',
       'hnap_chest', 'hnap_eq_track', 'hnap_ctx_ram', 'hnap_cordic', 'hnap_divu', 'hnap_rx_backend',
       'hnap_cellfifo', 'hnap_softbuf', 'hnap_descr_crc', 'hnap_demap_soft', 'hnap_viterbi27', 'hnap_crc_liquid',
       'hnap_scrambler', 'hnap_rxq_pack', 'hnap_cellmap', 'hnap_timebase', 'hnap_symtab', 'hnap_ilv_rom']
BASE_SETS = ['dl_mix'] + ['dl_mcs%d' % m for m in range(7)]
CH_SETS = ['dlch_mix'] + ['dlch_mcs%d_cfo%s' % (m, s) for m in range(7) for s in 'pn']
PER_SETS = ['per_mcs%d_cfo%s_s%d' % (m, s, k) for m in range(7) for s in 'pn' for k in range(1, 6)]

# Mutanten: (Name, Datei, alt, neu, Fall) - jede muss vom Pruefablauf erkannt werden
MUTANTS = [
    ('M1_kein_cfo_filter', 'hnap_slotctl', "sy_cfo_filt_en <= 1'b1;", "sy_cfo_filt_en <= 1'b0;", 'x_dlch_mcs0_cfop'),
    ('M2_pilot_aus', 'hnap_slotctl', 'eq_job_pilot <= r_pilot;', "eq_job_pilot <= 1'b0;", 'b_dl_mcs0_c0'),
    ('M3_kein_sync_loss', 'hnap_slotctl', "                        loss_r  <= 1'b1;\n                        ev_loss <= 1'b1;",
     "                        loss_r  <= 1'b1;\n                        ev_loss <= 1'b0;", 'l_dl_mix'),
    ('M4_extra_step_immer', 'hnap_slotctl', '(compat_extra && (mr_r != 8\'d0))', "(mr_r != 8'd0)", 'x_dlch_mcs0_cfop'),
    ('M5_pilotzellen_im_kanal', 'hnap_slotctl', '(cm_cls == C_DATA)', "(cm_cls != 2'd0)", 'b_dl_mcs0_c0'),
    ('M6_divu_n_nur_chest', 'hnap_rx_top', '.in_n(dg_c ? c_din_n : e_din_n)', '.in_n(c_din_n)', 'b_dl_mcs0_c0'),
    ('M7_resync_start_n', 'hnap_slotctl', "sy_start_n     <= n_r + 32'd1;", "sy_start_n     <= n_r + 32'd2;",
     'b_dl_mix_c0'),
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
        self.rows = []      # (id, text, ok, measured)

    def add(self, cid, text, ok, meas):
        self.rows.append((cid, text, bool(ok), meas))
        print('%-6s %-4s %s | %s' % (cid, 'ok' if ok else 'FAIL', text, meas))
        sys.stdout.flush()


# ------------------------------------------------------------------------------------------------ Bau
def build(name, srcs, outdir):
    os.makedirs(outdir, exist_ok=True)
    cmd = ['verilator', '--binary', '--timing', '-O3', '-Wno-fatal', '-Wno-lint', '-Wno-style', '--top-module',
           'tb_ap27', '-Mdir', os.path.join(outdir, 'obj'), '-o', 'tb_ap27', '-CFLAGS', '-O2', '-j', '8'] + srcs
    rc, out = sh(cmd, log=os.path.join(outdir, 'build.log'))
    exe = os.path.join(outdir, 'obj', 'tb_ap27')
    return rc == 0 and os.path.exists(exe), exe


def rtl_srcs(override=None):
    srcs = [os.path.join(HERE, 'tb_ap27.v'), os.path.join(ROOT, 'tb', 'common', 'hnap_tb_strobe.v')]
    for m in RTL:
        if override and m in override:
            srcs.append(override[m])
        else:
            srcs.append(os.path.join(ROOT, 'rtl', m + '.v'))
    return srcs


# ------------------------------------------------------------------------------------------------ Faelle
def cases(quick):
    """-> Liste dict(name, spec, compat, set, noisy)."""
    out = []
    v = os.path.join(REF, 'vectors')
    x = os.path.join(REF, 'vectors_ext')
    for s in BASE_SETS:
        for c in (0, 1):
            out.append(dict(name='b_%s_c%d' % (s, c), spec='set:' + os.path.join(v, s), compat=c,
                            set=os.path.join(v, s), noisy=False, grp='base'))
    out.append(dict(name='l_dl_mix', spec='loss:' + os.path.join(v, 'dl_mix'), compat=0, set=None, noisy=False,
                    grp='loss'))
    for s in CH_SETS:
        out.append(dict(name='x_' + s, spec='set:' + os.path.join(x, s), compat=0, set=os.path.join(x, s),
                        noisy=True, grp='dlch'))
    if not quick:
        for s in PER_SETS:
            d = os.path.join(BUILD, 'per', s)
            out.append(dict(name='p_' + s, spec='set:' + d, compat=0, set=d, noisy=True, grp='per'))
    return out


def case_files(c):
    pre = os.path.join(BUILD, 'cases', c['name'])
    return pre, [pre + e for e in ('.stim.hex', '.mcs.hex', '.exp.gz', '.json.gz')]


def gen(c):
    pre, fl = case_files(c)
    if all(os.path.exists(f) for f in fl):
        return c['name'], 0, 'vorhanden'
    args = [PY, os.path.join(HERE, 'ap27_gen.py'), c['spec'], pre, '--compat', str(c['compat'])]
    if c['grp'] in ('base', 'loss'):
        args.append('--files')
    rc, out = sh(args)
    return c['name'], rc, out.strip().splitlines()[-1] if out.strip() else ''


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
    rc, out = sh([exe, '+stim=' + pre + '.stim.hex', '+mcs=' + pre + '.mcs.hex', '+nsmp=%d' % nsmp,
                  '+out=' + fifo, '+stat=' + o + '.stat', '+hnap_strobe_mode=%d' % mode,
                  '+compat=%d' % (33 if c['compat'] else 0)], cwd=ROM, log=o + '.log')
    dt = time.time() - t0
    try:                                    # gzip wartet noch auf einen Schreiber (Abbruch vor $fopen)
        fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
    except OSError:
        pass
    gz.wait()
    os.remove(fifo)
    args = [PY, os.path.join(HERE, 'ap27_check.py'), pre, o + '.out.gz', o + '.stat', o + '.res.json']
    if c['set']:
        args += ['--set', c['set']]
    if c['noisy']:
        args += ['--noisy']
    rc2, out2 = sh(args)
    ok = rc == 0 and rc2 == 0 and gz.returncode == 0
    if ok and not keep:
        os.remove(o + '.out.gz')
    res = None
    try:
        res = json.load(open(o + '.res.json'))
    except (OSError, ValueError):
        pass
    return dict(name=c['name'], mode=mode, rc_sim=rc, rc_chk=rc2, ok=ok, res=res, sec=dt,
                msg=out2.strip().splitlines()[-1] if out2.strip() else out[-300:])


KEEP_CASES = ('b_dl_mcs0_c0', 'b_dl_mix_c0', 'l_dl_mix', 'x_dlch_mcs0_cfop')     # Negativproben/Mutanten


def case_job(c, exe):
    """Erwartung erzeugen, beide Raster laufen lassen, Falldateien danach loeschen (ausser Basissaetze,
    Faelle der Negativproben und fehlgeschlagene)."""
    name, rc, msg = gen(c)
    if rc != 0:
        return [dict(name=c['name'], mode=m, rc_sim=-1, rc_chk=-1, ok=False, res=None, sec=0.0,
                     msg='Erwartung: ' + msg) for m in (0, 1)]
    rs = [run(c, m, exe) for m in (0, 1)]
    if all(r['ok'] for r in rs) and c['grp'] in ('per', 'dlch') and c['name'] not in KEEP_CASES:
        for f in case_files(c)[1]:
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
    summ = {}

    # ---- K0 Vektorbestand
    rc1, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors'))
    rc2, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors_ext'))
    nv = sum(1 for _ in open(os.path.join(REF, 'vectors', 'SHA256SUMS')))
    nx = sum(1 for _ in open(os.path.join(REF, 'vectors_ext', 'SHA256SUMS')))
    rc3 = 0
    if not quick:
        per = os.path.join(BUILD, 'per')
        if not os.path.exists(os.path.join(per, 'SHA256SUMS')):
            sh(['bash', os.path.join(REF, 'gen_vectors_ext.sh'), 'per', per, '5'],
               log=os.path.join(BUILD, 'per_gen.log'))
        rc3, _ = sh('sha256sum -c --quiet SHA256SUMS', cwd=per)
    C.add('K0', 'Vektorbestand unveraendert (ref/vectors, ref/vectors_ext), PER-Saetze erzeugt und geprueft',
          rc1 == 0 and rc2 == 0 and rc3 == 0, 'vectors %d Dateien rc=%d, vectors_ext %d Dateien rc=%d, per rc=%d'
          % (nv, rc1, nx, rc2, rc3))

    # ---- K1 Lint
    lint = os.path.join(ROOT, 'tools', 'lint.sh')
    rl1, o1 = sh(['bash', lint, '-t', 'hnap_rx_top', '-y', os.path.join(ROOT, 'rtl'),
                  os.path.join(ROOT, 'rtl', 'hnap_rx_top.v'), os.path.join(ROOT, 'rtl', 'hnap_slotctl.v')],
                 log=os.path.join(BUILD, 'lint_rtl.log'))
    rl2, o2 = sh(['bash', lint, '-t', 'hnap_slotctl', os.path.join(ROOT, 'rtl', 'hnap_slotctl.v'),
                  os.path.join(ROOT, 'rtl', 'hnap_cellmap.v')], log=os.path.join(BUILD, 'lint_slotctl.log'))
    rl3, o3 = sh(['bash', lint, '--tb', '-t', 'tb_ap27', '-y', os.path.join(ROOT, 'rtl'), '-y',
                  os.path.join(ROOT, 'tb', 'common'), os.path.join(HERE, 'tb_ap27.v')],
                 log=os.path.join(BUILD, 'lint_tb.log'))
    last = lambda o: [l for l in o.splitlines() if l.startswith('HNAP_LINT_RESULT')][-1:] or ['?']
    C.add('K1', 'drei Werkzeugstufen (iverilog -Wall, verilator --lint-only -Wall, xvlog)', rl1 == 0 and rl2 == 0
          and rl3 == 0, 'hnap_rx_top+slotctl: %s; slotctl allein: %s; tb_ap27 (--tb): %s' % (
              last(o1)[0], last(o2)[0], last(o3)[0]))

    # ---- Bau
    ok_b, exe = build('main', rtl_srcs(), os.path.join(BUILD, 'vl_main'))
    if not ok_b:
        C.add('K2', 'Verilator-Kompilat', False, 'Bau fehlgeschlagen (build/vl_main/build.log)')
        return finish(C, summ, t_start, quick)

    # ---- je Fall: Erwartung (Model), beide Raster, Auswertung
    cl = cases(quick)
    order = sorted(cl, key=lambda c: {'per': 0, 'dlch': 1, 'loss': 2, 'base': 3}[c['grp']])
    results = []
    gfail = []
    with cf.ThreadPoolExecutor(JOBS) as ex:
        futs = [ex.submit(case_job, c, exe) for c in order]
        for f in cf.as_completed(futs):
            for r in f.result():
                results.append(r)
                if not r['ok']:
                    print('  LAUF FAIL %s m%d: %s' % (r['name'], r['mode'], r['msg']))
                    sys.stdout.flush()
                    if r['msg'].startswith('Erwartung'):
                        gfail.append(r['name'])
    C.add('GEN', 'Erwartungen aus dem Golden-Model erzeugt (ap27_gen.py)', not gfail,
          '%d Faelle, Fehler: %s' % (len(cl), sorted(set(gfail))[:5]))
    byk = {(r['name'], r['mode']): r for r in results}
    json.dump([dict((k, v) for k, v in r.items()) for r in results], open(os.path.join(BUILD, 'results.json'), 'w'))
    evaluate(C, summ, cl, byk)

    # ---- Negativproben
    negative(C, summ, cl, exe, quick)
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


def evaluate(C, summ, cl, byk):
    allr = list(byk.values())
    missing = [k for k in [(c['name'], m) for c in cl for m in (0, 1)] if k not in byk]
    runs_ok = [r for r in allr if r['rc_sim'] == 0 and r['res'] is not None and r['res']['cnt'].get('LAUF', 0) > 0
               and r['res']['fail'].get('LAUF', 0) == 0]
    C.add('LAUF', 'alle Laeufe regulaer beendet, Einspeisung deckungsgleich mit t_abs', not missing and
          len(runs_ok) == len(allr), '%d von %d Laeufen (%d Faelle x 2 Raster)' % (len(runs_ok), len(allr), len(cl)))
    base = [r for r in allr if r['name'].startswith('b_')]
    base0 = [r for r in base if r['name'].endswith('_c0')]
    # K2 C-TX -> HDL-RX
    t, f = agg(base, 'K_bytes')
    t4, f4 = agg(base, 'K_bytes_r4')
    det = []
    for s in BASE_SETS:
        r = byk.get(('b_%s_c0' % s, 0))
        if r and r['res']:
            det.append('%s %s/%s' % (s, r['res']['val'].get('slots_ok'), r['res']['val'].get('slots_sent')))
    allok = t > 0 and f == 0 and f4 == 0 and all(
        r['res'] and r['res']['val'].get('slots_ok') == r['res']['val'].get('slots_sent') for r in base)
    C.add('K2', 'C-TX -> HDL-RX: alle Slots CRC-richtig und bytegleich (dl_mix 59/59, dl_mcs* je 4/4), beide '
          'Raster, COMPAT 0 und 1', allok, '%s; Slot-Pruefungen %d (fehlgeschlagen %d), Dekoderbytes = r4: %d Kanaele '
          '(abweichend %d)' % (', '.join(det), t, f, t4, f4))
    summ['k2_detail'] = det
    # K3 Sync-Lage
    t, f = agg(base, 'K_sync_idx')
    at = []
    for s in BASE_SETS:
        r = byk.get(('b_%s_c0' % s, 0))
        if r and r['res']:
            at.append('%s %s' % (s, r['res']['val'].get('sync_at')))
    lag0 = vmax([r for r in base if r['mode'] == 0], 'MAX_ACQ_LAG')
    lag1 = vmax([r for r in base if r['mode'] == 1], 'MAX_ACQ_LAG')
    C.add('K3', 'Sync beim Einspeisen von Subframe 0/Symbol 61 gemeldet (Akzeptanzindex und rx_offset wie '
          'r5_result.txt)', t > 0 and f == 0, '%d Akquisitionen geprueft, abweichend %d; Lage [sf, sym, rx_offset]: %s; '
          'Meldung %s (128) bzw. %s (390/391) Abtastwerte nach s' % (t, f, '; '.join(at[:2]) + ' ...', lag0, lag1))
    # K4 DLCTRL, Sync-Info, Broadcast
    t, f = agg(base, 'K_dlctrl')
    brc = []
    r = byk.get(('b_dl_mix_c0', 0))
    if r and r['res']:
        brc = r['res']['val'].get('broadcast', [])
    C.add('K4', 'DLCTRL, Sync-Info (80 80 6c), Broadcast-Slot (Subframe 4, Slot 2, MCS 0) richtig',
          t > 0 and f == 0 and [4, 2, 1] in brc, '%d Pruefungen (DLCTRL-Klartext = s0, Zuweisungen = dl_assign, '
          'UE_DLCTRL/RAW = Model, Sync-Info = 80 80 6c, UE_SYNCINFO, Broadcast), fehlgeschlagen %d; '
          'Broadcast in dl_mix [sf, slot, ok]: %s' % (t, f, brc))
    # K5 Zwischenwerte = Model exakt
    t, f = agg(allr, 'K_zwischen')
    nE = sum(r['res']['val'].get('n_E', 0) for r in allr if r['res'] and r['mode'] == 0)
    nS = sum(r['res']['val'].get('n_sym', 0) for r in allr if r['res'] and r['mode'] == 0)
    nA = sum(r['res']['val'].get('n_acq', 0) for r in allr if r['res'] and r['mode'] == 0)
    nP = sum(r['res']['val'].get('PACKETS', 0) or 0 for r in allr if r['res'] and r['mode'] == 0)
    C.add('K5', 'Zwischenwerte = Model exakt (f0 Sync, f1 R, f2 Zellen, f3 Kontext, m1...m5 Kanaele), '
          'Schalter wie das RTL', t > 0 and f == 0, '%d Vergleiche in %d Laeufen, abweichend %d; je Raster: %d '
          'Sync-Auswertungen, %d Akquisitionen, %d Symbole, %d Kanaele/Pakete' % (t, len(allr), f, nE, nA, nS, nP))
    summ['k5'] = dict(cmp=t, fail=f, nE=nE, nA=nA, nS=nS, nP=nP)
    # K6 PER
    per_eval(C, summ, byk)
    # K7 Re-Sync: keine Symbolverarbeitung, kein DLCTRL-Interrupt zwischen resync_arm und Akquisition
    t, f = agg(allr, 'K_resync')
    C.add('K7', 'keine Symbolverarbeitung und kein DLCTRL-Interrupt zwischen resync_arm und Akquisition',
          t > 0 and f == 0, '%d Pruefungen in %d Laeufen (Re-Sync-Start = resync_arm der Zeitbasis, Zaehler '
          'RESYNC_SYM/RESYNC_DLC), fehlgeschlagen %d' % (t, len(allr), f))
    # K8 SYNC_LOSS
    rl = [byk.get(('l_dl_mix', m)) for m in (0, 1)]
    t, f = agg([r for r in rl if r], 'K_sync_loss')
    t2, f2 = agg([r for r in allr if not r['name'].startswith('l_')], 'K_sync_loss')
    vals = [(r['res']['val'].get('LOSS'), r['res']['val'].get('GAIN'), r['res']['val'].get('slots_ok'))
            for r in rl if r and r['res']]
    lo_ok = all(v[0] == 1 and v[1] == 2 for v in vals) and len(vals) == 2
    C.add('K8', 'ausbleibende Praeambel -> SYNC_LOSS, Suche laeuft weiter (Satz dl_mix x 2, Praeambel von '
          'Frame 1 genullt)', t > 0 and f == 0 and f2 == 0 and lo_ok,
          'SYNC_LOSS/SYNC_GAIN je Raster %s (Soll 1/2: Verlust in Frame 1, Wiedergewinn in Frame 2); G/L-Folge = '
          'Regel auf Model-Daten: %d Vergleiche, abweichend %d; uebrige Laeufe ohne SYNC_LOSS: %d/%d' % (
              [(v[0], v[1]) for v in vals], t, f, t2 - f2, t2))
    # K9 Budget bei 128 Takten je Abtastwert (und 390/391)
    r0 = [r for r in allr if r['mode'] == 0]
    r1 = [r for r in allr if r['mode'] == 1]
    t0, f0 = agg(r0, 'K_budget')
    t1, f1 = agg(r1, 'K_budget')
    meas = dict((k, (vmax(r0, k), vmax(r1, k))) for k in ('MAX_ACQ_LAG', 'MAX_SYM_LAG', 'MAX_EQ_CLK',
                                                         'MAX_CHEST_CLK', 'MAX_DEC_LAG', 'MAX_SYM_CLK', 'MAX_LD_WAIT'))
    summ['budget'] = meas
    C.add('K9', 'keine Budget-Assertion bei 128 Takten je Abtastwert (Fenster im Ring, Akquisition vor s + 68, '
          'Symbol vor dem naechsten fertig, kein FIFO-Ueberlauf, DLCTRL vor Slotbeginn, Paket vor Ende des '
          'uebernaechsten Kanals, kein FFT-Ueberlauf)', t0 > 0 and f0 == 0 and f1 == 0,
          '128: %d Pruefungen, fehlgeschlagen %d; 390/391: %d / %d; max. Rueckstand Akquisition %s, Symbol %s '
          'Abtastwerte (128/390), Entzerrer %s Takte, Kanalschaetzung %s Takte, Paket %s Abtastwerte nach Kanalende'
          % (t0, f0, t1, f1, meas['MAX_ACQ_LAG'], meas['MAX_SYM_LAG'], meas['MAX_EQ_CLK'][0],
             meas['MAX_CHEST_CLK'][0], meas['MAX_DEC_LAG']))
    # K10 Strobe-Vertrag
    same, diff = 0, []
    for c in cl:
        a, b = byk.get((c['name'], 0)), byk.get((c['name'], 1))
        if a and b and a['res'] and b['res'] and a['res']['digest'] == b['res']['digest']:
            same += 1
        else:
            diff.append(c['name'])
    C.add('K10', 'Strobe-Vertrag: 128 fest und 390/391 im Wechsel liefern identische Ausgaben (je Kategorie)',
          not diff, '%d von %d Faellen identisch%s' % (same, len(cl), (', verschieden: %s' % diff[:5]) if diff else ''))
    # K11 Epoche / Zeitbasis
    t, f = agg(allr, 'K_epoch')
    C.add('K11', 'Epochenbefehl (48 bit, Akzeptanzindex + 1): RX-Zeitbasis steht an jedem Fensterende auf '
          '(sf, sym, 67)', t > 0 and f == 0, '%d Pruefungen, fehlgeschlagen %d' % (t, f))
    summ['time'] = dict((r['name'] + '_m%d' % r['mode'], round(r['sec'], 1)) for r in allr)


def per_eval(C, summ, byk):
    pts = {}
    for m in range(7):
        for s in 'pn':
            rows = []
            for k in range(1, 6):
                r = byk.get(('p_per_mcs%d_cfo%s_s%d' % (m, s, k), 0))
                if r and r['res'] and r['res']['val'].get('per'):
                    rows.append(r['res']['val']['per'])
            if rows:
                pts[(m, s)] = dict(sets=len(rows), sent=sum(x['sent'] for x in rows),
                                   err_hdl=sum(x['sent'] - x['ok_hdl'] for x in rows),
                                   err_model=sum(x['sent'] - x['ok_model'] for x in rows),
                                   err_c=sum(x['sent'] - x['ok_c'] for x in rows))
    summ['per'] = dict(('%d%s' % k, v) for k, v in pts.items())
    if not pts:
        C.add('K6', 'Paketfehlerrate CFO +-0,04, SNR 30 dB (>= 1000 Slots je MCS, PER(HDL) = PER(Model), '
              'PER(Model) <= PER(C) + 0,005)', False, 'keine PER-Laeufe (--quick)')
        return
    ok = len(pts) == 14
    worst = 0.0
    for (m, s), p in pts.items():
        ph = p['err_hdl'] / p['sent']
        pm = p['err_model'] / p['sent']
        pc = p['err_c'] / p['sent']
        worst = max(worst, pm - pc)
        ok = ok and p['sets'] == 5 and p['sent'] >= 1000 and p['err_hdl'] == p['err_model'] and pm <= pc + 0.005
    # zusaetzlich: alle Zwischenwerte der PER-Laeufe = Model (in K5 enthalten)
    nsent = sum(p['sent'] for p in pts.values())
    C.add('K6', 'Paketfehlerrate CFO +-0,04, SNR 30 dB (>= 1000 Slots je MCS, PER(HDL) = PER(Model), '
          'PER(Model) <= PER(C) + 0,005)', ok, '14 Kanalpunkte (MCS x CFO-Vorzeichen), %d Slots, kleinste Zahl je '
          'Punkt %d; Fehler HDL %d, Model %d, C %d; groesstes PER(Model) - PER(C) = %.4f' % (
              nsent, min(p['sent'] for p in pts.values()), sum(p['err_hdl'] for p in pts.values()),
              sum(p['err_model'] for p in pts.values()), sum(p['err_c'] for p in pts.values()), worst))


# ------------------------------------------------------------------------------------------------ Negativproben
def negative(C, summ, cl, exe, quick):
    nd = os.path.join(BUILD, 'neg')
    os.makedirs(nd, exist_ok=True)
    cm = dict((c['name'], c) for c in cl)
    rows = []
    # (a) verfaelschte Erwartung: eine Zelle, ein Paketbyte, ein Sync-Ereignis
    base = cm['b_dl_mcs0_c0']
    r = run(base, 0, exe, tag='_neg', keep=True)
    o = os.path.join(BUILD, 'runs_neg', 'b_dl_mcs0_c0_m0')
    pre = os.path.join(BUILD, 'cases', 'b_dl_mcs0_c0')
    for nm, pat in (('Zelle', 'C '), ('Paket', 'P '), ('Sync', 'E '), ('Auftrag', 'B ')):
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
        rc, _ = sh([PY, os.path.join(HERE, 'ap27_check.py'), npre, o + '.out.gz', o + '.stat', npre + '.res.json',
                    '--set', base['set']])
        rows.append(('verfaelschte Erwartung: %s' % nm, rc != 0))
    # (b) verfaelschte Budget-Zaehler
    st = open(o + '.stat').read()
    for k in ('SYM_LATE', 'JOB_NOT_OK', 'CELL_OVF', 'RESYNC_DLC'):
        f = os.path.join(nd, 'stat_' + k)
        open(f, 'w').write(st.replace('%s=0' % k, '%s=1' % k))
        rc, _ = sh([PY, os.path.join(HERE, 'ap27_check.py'), pre, o + '.out.gz', f, f + '.res.json', '--set',
                    base['set']])
        rows.append(('Budget-Zaehler %s = 1' % k, rc != 0))
    # (c) Mutanten des RTL
    if not quick:
        def mut(m):
            name, mod, old, new, case = m
            md = os.path.join(BUILD, 'mut', name)
            os.makedirs(md, exist_ok=True)
            src = open(os.path.join(ROOT, 'rtl', mod + '.v')).read()
            if src.count(old) != 1:
                return name, False, 'Ersetzung nicht eindeutig (%d)' % src.count(old)
            f = os.path.join(md, mod + '.v')
            open(f, 'w').write(src.replace(old, new))
            okb, mexe = build(name, rtl_srcs({mod: f}), md)
            if not okb:
                return name, False, 'Bau fehlgeschlagen'
            rr = run(cm[case], 0, mexe, tag='_mut_' + name)
            for f in os.listdir(os.path.join(BUILD, 'runs_mut_' + name)):
                if f.endswith('.out.gz'):
                    os.remove(os.path.join(BUILD, 'runs_mut_' + name, f))
            return name, not rr['ok'], '%s: %s' % (case, rr['msg'])
        with cf.ThreadPoolExecutor(min(JOBS, len(MUTANTS))) as ex:
            for name, ok, msg in ex.map(mut, MUTANTS):
                rows.append(('Mutant %s erkannt (%s)' % (name, msg[:120]), ok))
    summ['neg'] = rows
    n_ok = sum(1 for _, ok in rows if ok)
    C.add('K12', 'Negativproben: verfaelschte Erwartung, Budget-Zaehler und RTL-Mutanten werden erkannt',
          n_ok == len(rows) and len(rows) >= 8, '%d von %d erkannt' % (n_ok, len(rows)))


# ------------------------------------------------------------------------------------------------ Ende
def finish(C, summ, t_start, quick):
    dt = time.time() - t_start
    nfail = sum(1 for r in C.rows if not r[2])
    summ['crit'] = C.rows
    summ['dauer_s'] = round(dt)
    summ['quick'] = quick
    json.dump(summ, open(os.path.join(BUILD, 'summary.json'), 'w'), indent=1, default=str)
    if not quick:
        sh([PY, os.path.join(HERE, 'ap27_report.py')])
    print('AP27_RESULT %s (%d Kriterien, %d nicht erfuellt, %.0f s)' % ('PASS' if nfail == 0 else 'FAIL',
                                                                        len(C.rows), nfail, dt))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
