#!/usr/bin/env python3
"""
run_ap23.py - Abnahme AP-23 (Empfangs-Backend: hnap_cellfifo, hnap_softbuf, hnap_descr_crc,
hnap_rx_backend). Aufruf: make -C tb/ap23 all

Ablauf:
  K0   Pruefsummen ref/vectors, ref/vectors_ext; HNAP-Arbeitsbaum unveraendert
  K11  drei Werkzeugstufen (tools/lint.sh) fuer jede RTL-Datei und die Testbench
  -    ap23_prep.py: Befehlsdateien und Sollwerte (Ebene A aus den C-Vektoren, Ebene B aus dem
       Golden-Model, Konstruktion), Verilator-Kompilat von tb_ap23.v
  K1…K10, K12, K13  alle Laeufe (Satz x Modus 0..3) parallel, Auswertung ap23_check.py
  K9   Strobe-Vertrag: Inhalt (Zellen, Softbits, Dekodereingang, Bytes, Pakete, Register) je Satz in
       allen Modi gleich (Inhaltsdigest)
  K15  Querprobe mit Icarus Verilog (Teilmenge): gleiche Pruefergebnisse und gleicher Digest
  K14  Negativproben: RTL-Mutanten muessen auffallen; verfaelschte Sollwerte muessen auffallen
Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind. Messwerte: build/checks.txt,
build/criteria.txt, build/runs.txt, build/latency.txt.
"""
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
B = os.path.join(HERE, 'build')
ROM = os.path.join(FPGA, 'rtl', 'rom')
LINT = os.path.join(FPGA, 'tools', 'lint.sh')
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import ap23_check                                  # noqa: E402

NJOBS = max(2, min(20, (os.cpu_count() or 4) - 2))
RTL_OWN = ['hnap_rx_backend', 'hnap_cellfifo', 'hnap_softbuf', 'hnap_descr_crc']
RTL_DEP = ['hnap_scrambler', 'hnap_crc_liquid', 'hnap_rxq_pack', 'hnap_demap_soft', 'hnap_viterbi27']
RTL_TB = ['hnap_ilv_rom', 'hnap_rxq']
DEPS = {
    'hnap_cellfifo': [],
    'hnap_softbuf': [],
    'hnap_descr_crc': ['hnap_scrambler', 'hnap_crc_liquid', 'hnap_rxq_pack'],
    'hnap_rx_backend': ['hnap_cellfifo', 'hnap_softbuf', 'hnap_descr_crc'] + RTL_DEP,
}
TB = os.path.join(HERE, 'tb_ap23.v')

checks = []          # (K, name, ok, messwert)


def record(k, name, ok, val=''):
    checks.append((k, name, bool(ok), str(val)))
    print('%-4s %-58s %s %s' % (k, name, 'OK  ' if ok else 'FAIL', val), flush=True)


def run(cmd, log=None, cwd=None, timeout=7200):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        rc, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, out = 124, (e.stdout or b'') + b'\nTIMEOUT\n'
    if log:
        with open(log, 'wb') as f:
            f.write(out)
    return rc, out.decode(errors='replace')


def rtl(name, root=None):
    return os.path.join(root or os.path.join(FPGA, 'rtl'), name + '.v')


def build_verilator(mdir, rtl_root=None):
    srcs = [TB] + [rtl(n, rtl_root) for n in RTL_OWN + RTL_DEP + RTL_TB]
    os.makedirs(mdir, exist_ok=True)
    rc, _ = run(['verilator', '--binary', '--timing', '-Wno-fatal', '-O2', '--Mdir', mdir, '--top-module', 'tb_ap23',
                 '-o', 'tb_ap23', '-j', '4'] + srcs, os.path.join(mdir, 'build.log'))
    return rc, os.path.join(mdir, 'tb_ap23')


def build_iverilog(out):
    srcs = [TB] + [rtl(n) for n in RTL_OWN + RTL_DEP + RTL_TB]
    rc, _ = run(['iverilog', '-g2001', '-o', out] + srcs, out + '.log')
    return rc


def sim(binary, suite, mode, log, seed, vvp=False, timeout=7200):
    s = os.path.join(B, 'suite', suite['name'])
    args = ['+cmd=%s.cmd.hex' % s, '+ncmd=%d' % suite['ncmd'], '+log=' + log, '+mode=%d' % mode, '+seed=%d' % seed]
    if suite['nxs']:
        args += ['+xs=%s.xs.hex' % s, '+nxs=%d' % suite['nxs']]
    cmd = (['vvp', '-n', binary] if vvp else [binary]) + args
    t0 = time.time()
    rc, out = run(cmd, log + '.out', cwd=ROM, timeout=timeout)
    return rc, time.time() - t0


def load_suite(name):
    with open(os.path.join(B, 'suite', name + '.json')) as f:
        return json.load(f)


def do_run(args):
    binary, sname, mode, tag, vvp = args
    suite = load_suite(sname)
    log = os.path.join(B, 'sim', '%s%s_m%d.log' % (tag, sname, mode))
    rc, secs = sim(binary, suite, mode, log, 7 + mode, vvp=vvp)
    r = ap23_check.check_run(suite, log, mode)
    r['rc'] = rc
    r['secs'] = secs
    return sname, mode, r


# ------------------------------------------------------------------------------------- Mutanten
MUTANTS = [
    ('lce_syncinfo', 'hnap_rx_backend', "(fj_type != 4'd2) && ", '',
     'Vergleichsmodus auch fuer Sync-Info'),
    ('lce_rach', 'hnap_rx_backend', " && (fj_type != 4'd6)", '',
     'Vergleichsmodus auch fuer RACH'),
    ('vorrang_daten', 'hnap_rx_backend', "wire [1:0]  pick_sel  = pick_ctrl ? 2'd2 : {1'b0, pick_bank};",
     "wire [1:0]  pick_sel  = pick_data ? {1'b0, pick_bank} : 2'd2;", 'Datenslot vor Steuerkanal'),
    ('frei_bei_start', 'hnap_rx_backend', '.free_stb(vit_fin && !v_x_r), .free_sel(v_sel_r)',
     '.free_stb(go_int), .free_sel(pick_sel)', 'Bank schon bei Dekoderstart frei (kein Ping-Pong-Schutz)'),
    ('ohne_rom', 'hnap_rx_backend', 'wire [11:0] s1_addr = v_deint_r ? ilv_tab : s1_idx_r;',
     'wire [11:0] s1_addr = s1_idx_r;', 'Deinterleaving ueber ROM fehlt'),
    ('sinfo_ohne_descr', 'hnap_rx_backend', ".j_descr((pd_type == 4'd2) || (pd_type == 4'd3))",
     ".j_descr(pd_type == 4'd3)", 'Sync-Info nicht entscrambelt'),
    ('x_vorrang', 'hnap_rx_backend', "wire        x_rdy     = can_go && !(pick_ctrl || pick_data);",
     "wire        x_rdy     = can_go;", 'FEC-Auftrag ohne Nachrang'),
    ('cfo_ignoriert', 'hnap_rx_backend', "                f_cfo_r <= fo_data;\n", "                f_cfo_r <= 32'd0;\n",
     'CFO-Marke ohne Wirkung'),
    ('short_flag', 'hnap_rx_backend', ".j_flags(pd[39:33])", ".j_flags({1'b0, pd[38:33]})",
     'Unterlauf-Flag fehlt im Paket'),
    ('crc16_bytefolge', 'hnap_descr_crc', 'crc16_r ? (crc16 == rxcrc_r)', 'crc16_r ? (crc16 == {rxcrc_r[7:0], rxcrc_r[15:8]})',
     'CRC16 Little-Endian verglichen'),
    ('dlctrl_ohne_nullung', 'hnap_descr_crc', "wire [39:0] nib      = crc_good ? pb_r[39:0] : 40'd0;",
     "wire [39:0] nib      = pb_r[39:0];", 'Zuweisungen bei CRC-Fehler nicht 0'),
    ('broadcast_fehlt', 'hnap_descr_crc', "f_dl = (nv == 4'd1) ? 2'd2", "f_dl = (nv == 4'd15) ? 2'd2",
     'Broadcast-Nibble nicht erkannt'),
    ('nibbel_tausch', 'hnap_descr_crc', "f_dl(nib[7:4], ue_userid),   f_dl(nib[3:0], ue_userid)",
     "f_dl(nib[3:0], ue_userid),   f_dl(nib[7:4], ue_userid)", 'Nibble-Lage DL-Slot 0/1 vertauscht'),
    ('gain_nicht_halten', 'hnap_descr_crc', "wire [15:0] gain_n = crc_good ? pb_r[15:0] : gain_r;",
     "wire [15:0] gain_n = pb_r[15:0];", 'Sync-Info-Gains bei CRC-Fehler ueberschrieben'),
    ('zaehler_rach', 'hnap_descr_crc', "(type_r == 4'd6) ? 2'd3 :", "(type_r == 4'd6) ? 2'd1 :",
     'RACH als Steuerkanal gezaehlt'),
    ('fifo_lesen_vorzeitig', 'hnap_cellfifo', 'vld_r <= (wp_r != rp_nx);', 'vld_r <= (wp_r != rp_r);',
     'FIFO zeigt nach dem Entnehmen veralteten Eintrag'),
    ('softbuf_eine_bank', 'hnap_softbuf', "wire       bank    = (used_r[1:0] == 2'b00) ? nxt_r : used_r[0];",
     "wire       bank    = 1'b0;", 'Datenbank 1 nie benutzt, Bank 0 doppelt vergeben'),
]
MUT_SUITES = [('base_dl_mix_c1', 0), ('base_loop_mcs0_c1', 0), ('syn', 0), ('prio', 0), ('pingpong', 0),
              ('pingpong', 2), ('xjob', 0)]


def make_mutant(name, fname, old, new):
    root = os.path.join(B, 'mut', name, 'rtl')
    os.makedirs(root, exist_ok=True)
    for n in RTL_OWN + RTL_DEP + RTL_TB:
        shutil.copy(rtl(n), os.path.join(root, n + '.v'))
    p = os.path.join(root, fname + '.v')
    s = open(p).read()
    if s.count(old) != 1:
        return None
    open(p, 'w').write(s.replace(old, new))
    return root


def run_mutant(m):
    name, fname, old, new, desc = m
    root = make_mutant(name, fname, old, new)
    if root is None:
        return name, desc, None, 'Mutationsstelle nicht eindeutig gefunden'
    rc, binary = build_verilator(os.path.join(B, 'mut', name, 'vl'), root)
    if rc != 0:
        return name, desc, True, 'Kompilat schlaegt fehl (zaehlt als erkannt)'
    found = []
    for sname, mode in MUT_SUITES:
        suite = load_suite(sname)
        log = os.path.join(B, 'mut', name, '%s_m%d.log' % (sname, mode))
        rc, _ = sim(binary, suite, mode, log, 7 + mode, timeout=900)
        r = ap23_check.check_run(suite, log, mode)
        nbad = sum(v[1] for v in r['cnt'].values())
        if rc != 0 or nbad:
            crit = sorted(k for k, v in r['cnt'].items() if v[1])
            found.append('%s/m%d: rc=%d, %d Fehler %s' % (sname, mode, rc, nbad, ','.join(crit)))
    return name, desc, bool(found), '; '.join(found[:3]) if found else 'NICHT erkannt'


# ------------------------------------------------------------------------------------- Hauptablauf
def main():
    t_start = time.time()
    if os.path.isdir(B):
        shutil.rmtree(B)
    for d in ('log', 'sim', 'suite', 'mut'):
        os.makedirs(os.path.join(B, d), exist_ok=True)

    # ---------------------------------------------------------------- K0
    for nm, root in (('vectors', os.path.join(FPGA, 'ref', 'vectors')),
                     ('vectors_ext', os.path.join(FPGA, 'ref', 'vectors_ext'))):
        rc, _ = run(['sha256sum', '-c', '--quiet', 'SHA256SUMS'], os.path.join(B, 'log', 'sha_%s.log' % nm), cwd=root)
        record('K0', 'sha256_' + nm, rc == 0, 'rc=%d' % rc)
    rc, out = run(['git', '-C', os.path.join(FPGA, '..', 'HNAP4PlutoSDR'), 'status', '--short'])
    record('K0', 'hnap_arbeitsbaum_unveraendert', rc == 0 and out.strip() == '',
           'rc=%d, %d Zeilen' % (rc, len(out.strip().splitlines())))

    # ---------------------------------------------------------------- K11
    for n in RTL_OWN:
        files = [rtl(n)] + [rtl(d) for d in DEPS[n]]
        rc, out = run([LINT, '-t', n] + files, os.path.join(B, 'log', 'lint_%s.log' % n))
        last = out.strip().splitlines()[-1] if out.strip() else ''
        record('K11', 'lint_' + n, rc == 0, last.replace('HNAP_LINT_RESULT ', ''))
    rc, out = run([LINT, '--tb', '-t', 'tb_ap23', TB] + [rtl(n) for n in RTL_OWN + RTL_DEP + RTL_TB],
                  os.path.join(B, 'log', 'lint_tb_ap23.log'))
    last = out.strip().splitlines()[-1] if out.strip() else ''
    record('K11', 'lint_tb_ap23', rc == 0, last.replace('HNAP_LINT_RESULT ', ''))

    # ---------------------------------------------------------------- Vorbereitung, Kompilat
    rc, out = run([sys.executable, os.path.join(HERE, 'ap23_prep.py'), B], os.path.join(B, 'log', 'prep.log'))
    record('LAUF', 'stimulus_und_sollwerte', rc == 0, 'rc=%d' % rc)
    if rc != 0:
        return finish(t_start)
    man = json.load(open(os.path.join(B, 'suite', 'manifest.json')))
    rc, binary = build_verilator(os.path.join(B, 'vl'))
    record('LAUF', 'verilator_kompilat', rc == 0, 'rc=%d' % rc)
    if rc != 0:
        return finish(t_start)

    # ---------------------------------------------------------------- alle Laeufe
    jobs = [(binary, m['name'], md, '', False) for m in man for md in m['modes']]
    jobs.sort(key=lambda j: -(load_suite(j[1])['ncmd'] * (4 if j[2] == 3 else 1)))
    results = {}
    tot = {}
    with cf.ThreadPoolExecutor(NJOBS) as ex:
        for sname, mode, r in ex.map(do_run, jobs):
            results[(sname, mode)] = r
    runs_txt = []
    lat = {}
    for (sname, mode), r in sorted(results.items()):
        bad = {k: v[1] for k, v in r['cnt'].items() if v[1]}
        for k, v in r['cnt'].items():
            t = tot.setdefault(k, [0, 0])
            t[0] += v[0]
            t[1] += v[1]
        if r['rc'] != 0:
            t = tot.setdefault('LAUF', [0, 0])
            t[1] += 1
        runs_txt.append('%-26s m%d rc=%d %6.1fs cyc=%s maxlvl=%s maxq=%s ovl=%s cell_ovf=%s %s' % (
            sname, mode, r['rc'], r['secs'], r['info'].get('cyc'), r['info'].get('maxlvl'), r['info'].get('maxq'),
            r['info'].get('ovl'), r['info'].get('cell_ovf_pulses'), ('FEHLER ' + str(bad)) if bad else 'ok'))
        for f in r['fail'][:10]:
            runs_txt.append('      ' + f)
        grp = load_suite(sname)['group']
        for typ, d in r['info'].get('lat', []):
            lk = (grp, mode, typ)
            lat[lk] = max(lat.get(lk, 0), d)
    with open(os.path.join(B, 'runs.txt'), 'w') as f:
        f.write('\n'.join(runs_txt) + '\n')
    with open(os.path.join(B, 'latency.txt'), 'w') as f:
        f.write('# groesster Abstand Endemarke -> fertig (DLCTRL: -> ue_dlctrl_stb), Takte; gruppe modus typ\n')
        for k in sorted(lat):
            f.write('%s m%d type=%d %d Takte = %.2f Symbole (128 Takte/Abtastwert)\n' % (
                k[0], k[1], k[2], lat[k], lat[k] / ap23_check.SYMBOL_CPS_MIN))
    nruns = len(results)
    nrc = sum(1 for r in results.values() if r['rc'] != 0)
    record('LAUF', 'simulationen', nrc == 0, '%d Laeufe, %d mit rc != 0' % (nruns, nrc))

    def crit(k, name, keys, extra=''):
        ok = sum(tot.get(x, [0, 0])[0] for x in keys)
        bad = sum(tot.get(x, [0, 0])[1] for x in keys)
        record(k, name, bad == 0 and ok > 0, 'Einzelpruefungen %d, Fehler %d%s' % (ok, bad, extra))

    def sub(group_pred, keys):
        ok = bad = 0
        for (sname, mode), r in results.items():
            if group_pred(sname):
                for x in keys:
                    v = r['cnt'].get(x, [0, 0])
                    ok += v[0]
                    bad += v[1]
        return ok, bad

    for k, nm, keys, pred in (
            ('K1', 'bytes_basis_r4_b4', ['K1_bytes'], lambda s: s.startswith('base_')),
            ('K1', 'bytes_ext_inject_kanal', ['K1_bytes'], lambda s: s.startswith('ext_')),
            ('K1', 'bytes_konstruiert_szenarien', ['K1_bytes'], lambda s: not s.startswith(('base_', 'ext_'))),
            ('K2', 'klartext_s0_s1', ['K2_klartext'], lambda s: True),
            ('K3', 'crc_ok_r5_i5_u1_konstruktion', ['K3_crc'], lambda s: True),
            ('K4', 'dlctrl_zuweisungen_dl_assign', ['K4_A_assign'], lambda s: True),
            ('K4', 'dlctrl_crc_falsch_alles_0', ['K4_dlctrl_crc_falsch'], lambda s: True),
            ('K4', 'dlctrl_register_rohbytes', ['K4_dlctrl'], lambda s: True),
            ('K4', 'syncinfo_register', ['K4_syncinfo'], lambda s: True),
            ('K5', 'keine_kollision_softbuf', ['K5_kollision'], lambda s: True),
            ('K5', 'pingpong_ueberlappung', ['K5_pingpong'], lambda s: True),
            ('K6', 'vorrang_steuerkanal', ['K6_vorrang'], lambda s: True),
            ('K7', 'rxq_paketformat', ['K7_rxq_format'], lambda s: True),
            ('K8', 'ebene_b_model', ['K8_ebene_b'], lambda s: True),
            ('K10', 'budget', ['K10_budget'], lambda s: True),
            ('K12', 'x_port_fec_auftrag', ['K12_xport'], lambda s: True),
            ('K13', 'rach_b3_b4', ['K13_rach_b3'], lambda s: True),
            ('LAUF', 'protokoll_zuordnung', ['LAUF'], lambda s: True)):
        ok, bad = sub(pred, keys)
        record(k, nm, bad == 0 and ok > 0, 'Einzelpruefungen %d, Fehler %d' % (ok, bad))

    # Zahlen fuer das Protokoll
    q = {k[10:]: v[0] for k, v in sorted(tot.items()) if k.startswith('K3_quelle_')}
    record('INFO', 'crc_ok_bestaetigt_je_quelle', True, json.dumps(q, sort_keys=True))
    nch = {}
    for (sname, mode), r in results.items():
        s = load_suite(sname)
        nch[s['group']] = nch.get(s['group'], 0) + sum(1 for c in s['chans'] if not c['drop'] and not c['bad'])
    record('INFO', 'kanaele_je_gruppe_ueber_alle_laeufe', True, json.dumps(nch, sort_keys=True))
    # Softbits gegen die C-Vektoren (r2/b2 Datenslots, r3/b3 Steuerkanaele; geschriebene Positionen,
    # inject-Saetze im Vergleichsmodus volle Laenge): Toleranz wie AP-18/AP-M2 (QPSK exakt, QAM |d| <= 1)
    agg = {}
    for r in results.values():
        for key in ('C_qpsk', 'C_qam', 'C_qpsk_kanal', 'C_qam_kanal'):
            a = r['info'].get(key)
            if a:
                t = agg.setdefault(key, [0, 0, 0])
                t[0] += a[0]
                t[1] = max(t[1], a[1])
                t[2] += a[2]
    a = agg.get('C_qpsk', [0, 9, 0])
    record('K8', 'softbits_qpsk_gegen_r2_b2_r3_exakt', a[0] > 0 and a[1] == 0,
           'verglichen %d, max |d| %d, verschieden %d' % tuple(a))
    a = agg.get('C_qam', [0, 9, 0])
    record('K8', 'softbits_qam_gegen_r2_b2_max1', a[0] > 0 and a[1] <= 1,
           'verglichen %d, max |d| %d, verschieden %d' % tuple(a))
    for key, nm in (('C_qpsk_kanal', 'qpsk'), ('C_qam_kanal', 'qam')):
        a = agg.get(key, [0, 0, 0])
        record('INFO', 'softbits_%s_saetze_mit_kanal_dlch_mix_loop_mcs6_ch' % nm, a[1] <= 1,
               'verglichen %d, max |d| %d, verschieden %d (Float-Eingang der Referenz)' % tuple(a))

    # ---------------------------------------------------------------- K9 Strobe-Vertrag
    digs = {}
    for (sname, mode), r in results.items():
        digs.setdefault(sname, {})[mode] = r['digest']
    nsame = sum(1 for s, d in digs.items() if len(d) > 1 and len(set(d.values())) == 1 and '' not in d.values())
    nmulti = sum(1 for s, d in digs.items() if len(d) > 1)
    diff = [s for s, d in digs.items() if len(d) > 1 and len(set(d.values())) != 1]
    record('K9', 'gleiche_ausgaben_alle_modi', nsame == nmulti and nmulti > 0,
           '%d von %d Saetzen in allen Modi gleich%s' % (nsame, nmulti, (' – verschieden: ' + ','.join(diff[:5]))
                                                         if diff else ''))
    pp = {m: results[('pingpong', m)]['info'].get('ovl') for m in (0, 1, 2, 3) if ('pingpong', m) in results}
    record('INFO', 'pingpong_ueberlappungstakte_je_modus', True, json.dumps(pp))
    pr = results.get(('prio', 0))
    if pr:
        record('INFO', 'vorrang_reihenfolge_modus0', True, str(pr['info'].get('order')))
    lv = {}
    for (sname, mode), r in results.items():
        g = load_suite(sname)['group']
        if mode >= 2:
            lv[(g, mode)] = max(lv.get((g, mode), 0), r['info'].get('maxlvl', 0))
    record('INFO', 'zellen_fifo_max_fuellstand_raster', True,
           ', '.join('%s m%d: %d' % (g, m, v) for (g, m), v in sorted(lv.items())))

    # ---------------------------------------------------------------- K15 Icarus-Querprobe
    ivb = os.path.join(B, 'iv', 'tb_ap23.vvp')
    os.makedirs(os.path.dirname(ivb), exist_ok=True)
    rc = build_iverilog(ivb)
    record('K15', 'iverilog_kompilat', rc == 0, 'rc=%d' % rc)
    if rc == 0:
        ivsets = [('base_dl_mcs5_c1', 0), ('base_dl_mcs6_c0', 3), ('base_loop_mcs6_c0', 1), ('prio', 0),
                  ('pingpong', 2), ('xjob', 1), ('uid_dl_mix_u5', 0)]
        ivjobs = [(ivb, s, m, 'iv_', True) for s, m in ivsets]
        same = ok = 0
        with cf.ThreadPoolExecutor(NJOBS) as ex:
            for sname, mode, r in ex.map(do_run, ivjobs):
                nb = sum(v[1] for v in r['cnt'].values())
                ok += (r['rc'] == 0 and nb == 0)
                same += r['digest'] == results[(sname, mode)]['digest']
        record('K15', 'iverilog_gleich_verilator', ok == len(ivsets) and same == len(ivsets),
               '%d Laeufe, bestanden %d, Digest gleich %d' % (len(ivsets), ok, same))

    # ---------------------------------------------------------------- K14 Negativproben
    with cf.ThreadPoolExecutor(min(NJOBS, 8)) as ex:
        mres = list(ex.map(run_mutant, MUTANTS))
    with open(os.path.join(B, 'mutants.txt'), 'w') as f:
        for name, desc, det, msg in mres:
            f.write('%-22s %-55s %s %s\n' % (name, desc, 'erkannt' if det else 'NICHT ERKANNT', msg))
    ndet = sum(1 for _, _, d, _ in mres if d)
    record('K14', 'rtl_mutanten_erkannt', ndet == len(MUTANTS), '%d von %d (build/mutants.txt)' % (ndet, len(MUTANTS)))
    # verfaelschte Sollwerte: je eine Probe Ebene A, Ebene B, Register, Paketformat
    neg = 0
    s = load_suite('base_dl_mix_c0')
    log = os.path.join(B, 'sim', 'base_dl_mix_c0_m0.log')
    probes = []
    for c in s['chans']:
        if c['type'] == 0 and 'dec' in c['A']:
            probes.append(('A_dec', c, lambda c: c['A']['dec'].__setitem__(5, c['A']['dec'][5] ^ 1)))
            probes.append(('B_soft', c, lambda c: c['soft'].__setitem__(17, (c['soft'][17] + 1) & 255)))
            probes.append(('B_fec', c, lambda c: c['fecin'].__setitem__(3, (c['fecin'][3] + 1) & 255)))
            probes.append(('cfo', c, lambda c: c.__setitem__('cfo', c['cfo'] ^ 4)))
            break
    for c in s['chans']:
        if c['type'] == 3 and 'assign' in c['A']:
            probes.append(('A_assign', c, lambda c: c['A']['assign'][1].__setitem__(0, 1 - c['A']['assign'][1][0])))
            probes.append(('A_plain', c, lambda c: c['A']['plain'].__setitem__(5, c['A']['plain'][5] ^ 0x80)))
            break
    for nm, c0, f in probes:
        s2 = json.loads(json.dumps(s))
        c = [x for x in s2['chans'] if x['id'] == c0['id']][0]
        f(c)
        r = ap23_check.check_run(s2, log, 0)
        nb = sum(v[1] for v in r['cnt'].values())
        neg += nb > 0
        print('     Sollwert-Probe %-10s -> %d Fehler' % (nm, nb))
    record('K14', 'verfaelschte_sollwerte_erkannt', neg == len(probes) and len(probes) == 6,
           '%d von %d' % (neg, len(probes)))
    return finish(t_start)


def finish(t_start):
    hard = [c for c in checks if c[0] not in ('INFO',)]
    nfail = sum(1 for c in hard if not c[2])
    with open(os.path.join(B, 'checks.txt'), 'w') as f:
        for k, n, ok, v in checks:
            f.write('%-4s %-58s %s %s\n' % (k, n, 'OK' if ok else 'FAIL', v))
    crits = {}
    for k, n, ok, v in hard:
        crits.setdefault(k, []).append(ok)
    with open(os.path.join(B, 'criteria.txt'), 'w') as f:
        for k in sorted(crits):
            f.write('%-4s %s\n' % (k, 'erfuellt' if all(crits[k]) else 'NICHT erfuellt'))
    print('HNAP_TB_RESULT ap23 %s checks=%d failed=%d (%.1f min)' % ('PASS' if nfail == 0 else 'FAIL', len(hard),
                                                                    nfail, (time.time() - t_start) / 60))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
