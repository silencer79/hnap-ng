#!/usr/bin/env python3
"""run_ap50.py - Abnahme AP-50 (PS-Software und Kosimulation), aufgerufen von `make -C tb/ap50 all`

Ablauf: Vorpruefungen (Vektor-Pruefsummen, HNAP-Baum), Bau der PS-Software (nativ, Rueckfall mit MAC-Patch,
libliquid statisch, ARM-Uebersetzung), Aktualitaet der erzeugten Kopfdateien, Einzelpruefungen (get_tbs_size,
Radio-Rechnungen), Bezugslaeufe der unveraenderten C-Referenz (refloop), Kosimulation (Verilator-Modell von hnap_top
als Geraet; Gegenstelle zweites Modell bzw. unveraenderte C-Referenz), Software-Mutanten, Gegenproben des Pruefers,
Protokoll RESULT.md. Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind.
Umgebung: AP50_JOBS (gleichzeitige Simulationen, Vorgabe 20).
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
REF = os.path.join(FPGA, 'ref')
HNAP = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
SW = os.path.join(FPGA, 'sw')
B = os.path.join(HERE, 'build')
RUN = os.path.join(B, 'run')
JOBS = int(os.environ.get('AP50_JOBS', '20'))
ROMDIR = os.path.join(FPGA, 'rtl', 'rom')
PREFIX = os.path.join(REF, 'prefix')
T0 = time.time()
CHECKS = []     # (kriterium, name, ok, wert)


ENV_REF = dict(os.environ, GLIBC_TUNABLES='glibc.malloc.tcache_count=0')   # M_PERTURB wirkt dann immer (AP-H1)


def sh(cmd, cwd=None, timeout=None, env=None):
    p = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                       env=env, text=True, errors='replace')
    return p.returncode, p.stdout


def add(k, name, ok, wert):
    CHECKS.append((k, name, bool(ok), wert))
    print('%-5s %-4s %-46s %s' % (k, 'PASS' if ok else 'FAIL', name, str(wert)[:200]), flush=True)


def hnap_tree_status():
    out = {}
    for sub in ('', 'liquid-dsp', 'libfec'):
        rc, o = sh('git -C "%s" status --short' % os.path.join(HNAP, sub))
        out[sub or '.'] = (rc, o.strip())
    return out


# ------------------------------------------------------------------------------------------------ Vorpruefungen
def prechecks():
    rc1, o1 = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors'))
    rc2, o2 = sh('sha256sum -c --quiet SHA256SUMS', cwd=os.path.join(REF, 'vectors_ext'))
    add('K0', 'vektorbestand', rc1 == 0 and rc2 == 0, 'vectors rc=%d, vectors_ext rc=%d' % (rc1, rc2))
    st = hnap_tree_status()
    add('K0', 'hnap_baum_vorher_unveraendert', all(rc == 0 and not o for rc, o in st.values()),
        {k: (rc, len(o.splitlines())) for k, (rc, o) in st.items()})


# ------------------------------------------------------------------------------------------------ PS-Software bauen
def sw_build():
    res = {}
    for name, args in (('nativ', ''), ('patch', 'PATCHED=1'), ('statisch', 'STATIC_LIQUID=1')):
        rc, o = sh('make -C "%s" -B %s' % (SW, args), timeout=600)
        # Meldungen aus unveraenderten HNAP-Quellen (auch der gepatchten Kopie von mac_bs.c) zaehlen nicht
        own_warn = [l for l in o.splitlines() if ('warning' in l or 'error' in l) and '/HNAP4PlutoSDR/' not in l
                    and 'mac_bs_patched.c' not in l]
        res[name] = (rc, len(own_warn), own_warn[:3])
    ok = all(rc == 0 and nw == 0 for rc, nw, _ in res.values())
    add('K12', 'ps_software_baut_nativ_patch_statisch', ok, res)
    # statisch gelinktes Programm: nur das eigene ofdmframesync_destroy, kein ofdmframesync.o aus libliquid.a
    rc, o = sh('nm "%s"' % os.path.join(SW, 'build', 'native_static', 'hnap_pl'))
    syms = [l.split()[-1] for l in o.splitlines() if 'ofdmframesync' in l]
    add('K9', 'link_reihenfolge_statisch_ps_programm', rc == 0 and syms == ['ofdmframesync_destroy'], syms)
    # ARM (Zielsystem): jede Quelle der PS-Software und der MAC mit dem Linaro/Xilinx-Kreuzcompiler uebersetzen
    cc = '/opt/Xilinx/Vitis/2022.2/gnu/aarch32/lin/gcc-arm-linux-gnueabi/bin/arm-linux-gnueabihf-gcc'
    S = os.path.join(HNAP, 'src')
    srcs = [os.path.join(SW, f) for f in ('phy_pl_bs.c', 'phy_pl_ue.c', 'pl_common.c', 'pl_tbs.c', 'pl_fs_shim.c',
                                          'pl_event_loop.c', 'pl_radio.c', 'pl_io_uio.c', 'hnap_pl_main.c',
                                          'tools/hnap_tools.c', 'tools/hnapctl.c', 'tools/iqcap.c', 'tools/iqplay.c')]
    srcs += [os.path.join(S, 'mac', f) for f in ('mac_bs.c', 'mac_ue.c', 'mac_channels.c', 'mac_messages.c',
                                                 'mac_common.c', 'mac_fragmentation.c', 'tap_dev.c')]
    srcs += [os.path.join(S, 'util', f) for f in ('log.c', 'ringbuf.c')]
    od = os.path.join(B, 'arm')
    os.makedirs(od, exist_ok=True)
    fails = []
    for f in srcs:
        rc, o = sh('%s -std=gnu11 -O2 -fcommon -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -DMAC_ENABLE_TAP_DEV '
                   '-I%s -I%s/tools -I%s -I%s -I%s/mac -I%s/phy -I%s/platform -I%s/util -I%s/include -c "%s" -o "%s"' %
                   (cc, SW, SW, HNAP, S, S, S, S, S, PREFIX, f, os.path.join(od, os.path.basename(f) + '.o')))
        if rc:
            fails.append((os.path.basename(f), o.splitlines()[:2]))
    # Linken fuer das Ziel: die MAC braucht aus liquid nur die CRC (crc.c + byte_utilities.c, aus der Kopie des
    # Referenz-Builds ref/src, nicht aus dem HNAP-Baum); sonst nichts aus liquid (pl_fs_shim.c ersetzt ofdmframesync_destroy)
    L = os.path.join(REF, 'src', 'liquid-dsp')
    for f in ('src/fec/src/crc.c', 'src/utility/src/byte_utilities.c'):
        rc, o = sh('%s -std=gnu11 -O2 -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -I%s -I%s/include -c %s/%s -o %s/liquid_%s.o' %
                   (cc, L, L, L, f, od, os.path.basename(f)[:-2]))
        if rc:
            fails.append((f, o.splitlines()[:2]))
    objs = ' '.join(os.path.join(od, x) for x in sorted(os.listdir(od)) if x.endswith('.o') and
                    not x.startswith(('hnapctl', 'iqcap', 'iqplay', 'hnap_tools')))
    rc, o = sh('%s -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -o %s/hnap_pl %s -lm -lpthread -ldl && file %s/hnap_pl' %
               (cc, od, objs, od))
    linked = rc == 0 and 'ARM' in o
    for t in ('hnapctl', 'iqcap', 'iqplay'):
        rc2, o2 = sh('%s -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -o %s/%s %s/%s.c.o %s/hnap_tools.c.o %s/pl_io_uio.c.o' %
                     (cc, od, t, od, t, od, od))
        linked = linked and rc2 == 0
    add('K12', 'ps_software_arm_uebersetzt_und_gelinkt', os.path.exists(cc) and not fails and linked,
        {'compiler': os.path.basename(cc), 'quellen': len(srcs), 'fehler': fails, 'hnap_pl_arm': o.strip()[-60:]})
    # Kopfdateien aktuell (aus rtl/hnap_regs.yaml bzw. rtl/rom/symtab_v1.hex erzeugt)
    t1, t2 = os.path.join(B, 'regs_chk.h'), os.path.join(B, 'symtab_chk.h')
    rc1, _ = sh('python3 %s/tools/gen_regs_h.py %s/rtl/hnap_regs.yaml %s && cmp %s %s/hnap_regs.h' % (SW, FPGA, t1, t1, SW))
    rc2, _ = sh('python3 %s/tools/gen_symtab_h.py %s/rtl/rom/symtab_v1.hex %s && cmp %s %s/gen/symtab_v1.h' % (SW, FPGA, t2, t2, SW))
    add('K12', 'kopfdateien_aktuell', rc1 == 0 and rc2 == 0, 'hnap_regs.h rc=%d, symtab_v1.h rc=%d' % (rc1, rc2))
    # hnap_up.sh (POSIX-Shell, am Geraet busybox) und DT-Fragment (in einen minimalen Baum eingebettet) syntaktisch
    rc1, o1 = sh('sh -n %s/hnap_up.sh' % SW)
    dts = os.path.join(B, 'dt_chk.dts')
    open(dts, 'w').write('/dts-v1/;\n/ { #address-cells = <1>; #size-cells = <1>;\n fpga-axi@0 { compatible = "simple-bus"; '
                         '#address-cells = <1>; #size-cells = <1>; ranges;\n/include/ "%s/dt/hnap_uio.dtsi"\n }; };\n' % SW)
    rc2, o2 = sh('/opt/Xilinx/Vitis/2022.2/bin/dtc -I dts -O dtb -o %s/dt_chk.dtb %s' % (B, dts))
    add('K12', 'hnap_up_sh_und_dt_fragment_syntax', rc1 == 0 and rc2 == 0, {'sh -n': (rc1, o1.strip()[:80]), 'dtc': (rc2, o2.strip()[:160])})


# ------------------------------------------------------------------------------------------------ Einzelpruefungen, Bezug
def units_and_reference():
    S = os.path.join(HNAP, 'src')
    inc = '-I%s -I%s -I%s/mac -I%s/phy -I%s/platform -I%s/runtime -I%s/util -I%s/include' % (HNAP, S, S, S, S, S, S, PREFIX)
    refsrc = ' '.join(os.path.join(S, f) for f in (
        'phy/phy_common.c', 'phy/phy_config.c', 'phy/phy_bs.c', 'phy/phy_ue.c', 'mac/mac_channels.c', 'mac/mac_messages.c',
        'mac/mac_common.c', 'mac/mac_fragmentation.c', 'mac/tap_dev.c', 'mac/mac_ue.c', 'mac/mac_bs.c',
        'platform/platform_simulation.c', 'util/log.c', 'util/ringbuf.c'))
    libs = '-L%s/lib -Wl,-rpath,%s/lib -lliquid -lfec -lconfig -lm -lpthread' % (PREFIX, PREFIX)
    ud = os.path.join(B, 'unit')
    os.makedirs(ud, exist_ok=True)
    rl = os.path.join(ud, 'refloop')
    rc, o = sh('gcc -std=gnu11 -O2 -fcommon -DUSE_SIM %s -I%s/ref -o %s %s/ref/refloop.c %s/ref/ref_side.c %s %s' %
               (inc, HERE, rl, HERE, HERE, refsrc, libs))
    if rc:
        add('K2', 'refloop_gebaut', False, o[-500:])
        return False
    exp = {}
    selfok = {}
    for m in range(7):
        for s, k0 in ((0, 0), (40, 1)):
            fn = os.path.join(ud, 'ref_m%d_s%d.txt' % (m, s))
            sh('%s %d 48 %d %s %d' % (rl, m, s, fn, k0), env=ENV_REF)
            exp[(m, s)] = fn
        if m in (0, 6):
            rc, _ = sh("grep -v '^#' %s | diff - %s/vectors/loop_mcs%d/summary.txt" % (exp[(m, 0)], REF, m))
            # ausserdem ohne die Umgebungsvariable (so entstand summary.txt)
            fn0 = os.path.join(ud, 'ref_m%d_s0_plain.txt' % m)
            sh('%s %d 48 0 %s 0' % (rl, m, fn0))
            rc0, _ = sh("grep -v '^#' %s | diff - %s/vectors/loop_mcs%d/summary.txt" % (fn0, REF, m))
            rc = rc | rc0
            selfok[m] = rc == 0
    add('K2', 'refloop_s0_gleich_summary_txt', all(selfok.values()), selfok)
    for m in range(7):
        for s in (0, 40):
            fn = exp[(m, s)]
            clean = fn.replace('.txt', '.exp')
            with open(fn) as f, open(clean, 'w') as g:
                for line in f:
                    if not line.startswith('#'):
                        g.write(line)
    # Beleg zu K2b: kann eine BS, deren Scheduler vor dem Subframe laeuft, summary.txt erreichen? Abtastung aller
    # Scheduler-Symbole 30..61 (Ziel = naechster Subframe, (K, 0) gezeigt) mit den unveraenderten Quellen
    scan = {}
    for sy in range(30, 62):
        same = []
        for m in (0, 6):
            fn = os.path.join(ud, 'scan_m%d_s%d.txt' % (m, sy))
            sh('%s %d 48 %d %s 1' % (rl, m, sy, fn), env=ENV_REF)
            rc, _ = sh("grep -v '^#' %s | diff -q - %s/vectors/loop_mcs%d/summary.txt" % (fn, REF, m))
            same.append(rc == 0)
        scan[sy] = same
    both = [sy for sy, v in scan.items() if all(v)]
    json.dump({str(k): v for k, v in scan.items()}, open(os.path.join(ud, 'scan.json'), 'w'))
    add('K2b', 'beleg_scheduler_symbol_abtastung_info', True,
        {'symbole_30_61_mit_summary_fuer_mcs0_und_6': both,
         'nur_mcs6': [sy for sy, v in scan.items() if v[1] and not v[0]], 'nur_mcs0': [sy for sy, v in scan.items() if v[0] and not v[1]]})
    # get_tbs_size (ARCH §9 Zeile 6): pl_tbs.c umbenannt gegen phy_common.c
    rc, o = sh('gcc -std=gnu11 -O2 -fcommon -DUSE_SIM -I%s %s -Dget_tbs_size=pl_get_tbs_size '
               '-Dget_ulctrl_slot_size=pl_get_ulctrl_slot_size -Dpl_common_alloc=pl_common_alloc_unused -c %s/pl_tbs.c -o %s/pl_tbs_r.o'
               ' && gcc -std=gnu11 -O2 -fcommon -DUSE_SIM -I%s %s -o %s/tbs_check %s/unit/tbs_check.c %s/pl_tbs_r.o %s/phy/phy_common.c '
               '%s/phy/phy_config.c %s/util/log.c %s && %s/tbs_check' %
               (SW, inc, SW, ud, SW, inc, ud, HERE, ud, S, S, S, libs, ud))
    add('Z6', 'z6_get_tbs_size_gleich_phy_common', rc == 0 and 'RESULT PASS' in o,
        ' '.join(l for l in o.splitlines() if l.startswith(('TBS', 'ULCTRL'))))
    rc, o = sh('gcc -std=gnu11 -O2 -I%s -o %s/radio_check %s/unit/radio_check.c %s/pl_radio.c -lm && %s/radio_check' %
               (SW, ud, HERE, SW, ud))
    add('K12', 'radio_rechnungen_gleich_referenzformeln', rc == 0 and 'RESULT PASS' in o, o.strip().splitlines()[-1:])
    return exp


# ------------------------------------------------------------------------------------------------ Kosimulation
MUTANTS = {
    'M1': ('BS: SCHED_SNAP 1:1 statt (K, 0) an die MAC gespiegelt', 'phy_pl_bs.c',
           [('    b->phy.common->tx_subframe = k_sf;\n    b->phy.common->tx_symbol = 0;',
             '    b->phy.common->tx_subframe = pl_tb_sf(snap);\n    b->phy.common->tx_symbol = pl_tb_sym(snap);')], 'loop_m0'),
    'M2': ('BS: USERTAB nach Scheduler-Lauf und mac_bs_rx_channel nicht nachgefuehrt', 'phy_pl_bs.c',
           [('    b->st.sched_runs++;\n    pl_bs_sync_usertab(b);', '    b->st.sched_runs++;'),
            ('    mac_bs_rx_channel(b->mac, chan, uid);               /* gibt chan frei */\n    pl_bs_sync_usertab(b);',
             '    mac_bs_rx_channel(b->mac, chan, uid);')], 'ulmcs'),
    'M3': ('BS: keine Zeitlage-Pruefung (Schnappschuss/TB_TX)', 'phy_pl_bs.c',
           [('    if (!pl_tx_before(now, snap, bs_last_sym(b))) {', '    if (0) {'),
            ('    if (!pl_tx_before(now, b->run_snap, bs_last_sym(b))) {', '    if (0) {'),
            ('    if (pl_rd(b->dev, HNAP_REG_SCHED_SNAP) != b->run_snap || !bs_run_check(b)) {', '    if (0) {')], 'late_a'),
    'M4': ('UE: RA nur im ersten Frame', 'phy_pl_ue.c',
           [('    if (sf == 1 && !mac_ue_is_associated(u->mac)) {',
             '    if (sf == 1 && !mac_ue_is_associated(u->mac) && u->phy.rach_try_cnt == 0) {')], 'raretry'),
    'M5': ('BS: Entfernen ohne CTX_CMD loeschen', 'phy_pl_bs.c',
           [('        ctx_cmd(b, uid, 2);                       /* Kontext loeschen */\n        wait_ctx_valid(b, uid, 0);\n',
             '')], 'remove'),
    'M6': ('UE: TIMING_ADVANCE nicht gespiegelt', 'phy_pl_ue.c',
           [('    uint32_t ta = assoc ? ((uint32_t)mac_ue_get_timing_advance(u->mac) & 0x1FFFu) : 0u;',
             '    uint32_t ta = 0u;')], 'assoc'),
    'M7': ('UE: mac_ue_set_assignments erst nach dem Scheduler', 'phy_pl_ue.c',
           [('        mac_ue_set_assignments(u->mac, dl, ul, uc);\n        if (u->hook_pre_sched) u->hook_pre_sched(u->hook_arg, u, sf);\n        mac_ue_run_scheduler(u->mac);',
             '        if (u->hook_pre_sched) u->hook_pre_sched(u->hook_arg, u, sf);\n        mac_ue_run_scheduler(u->mac);\n        mac_ue_set_assignments(u->mac, dl, ul, uc);')], 'loop_m0'),
    'M8': ('UE: UE_ID.associated nicht gespiegelt', 'phy_pl_ue.c',
           [('    int assoc = mac_ue_is_associated(u->mac) ? 1 : 0;', '    int assoc = 0;')], 'raretry'),
    'M9': ('BS: kein erneutes Lesen von SCHED_SNAP/TB_TX vor Schreiben und COMMIT', 'phy_pl_bs.c',
           [('    if (!bs_run_check(b)) return 0;                 /* zu spaet: nichts schreiben (Slot bleibt leer) */', ''),
            ('    if (!bs_run_check(b)) return;\n    uint32_t lo = 0, hi;', '    uint32_t lo = 0, hi;'),
            ('    if (pl_rd(b->dev, HNAP_REG_SCHED_SNAP) != b->run_snap || !bs_run_check(b)) {', '    if (0) {')], 'late_b'),
}

SCEN = {   # name -> (binary, args, check-scen)
    'ulmcs': ('pp', 'mode=pp scen=ulmcs mcs=0 par1=16 par2=4 par3=1 max_sf=80', 'ulmcs'),
    'assoc': ('pp', 'mode=pp scen=assoc mcs=2 delay=5 max_sf=24', 'assoc'),
    'raretry': ('pp', 'mode=pp scen=raretry mcs=1 par1=24 max_sf=48', 'raretry'),
    'late_a': ('pp', 'mode=pp scen=late_a mcs=3 par1=10 max_sf=24', 'late_a'),
    'late_b': ('pp', 'mode=pp scen=late_b mcs=3 par1=10 max_sf=24', 'late_b'),
    'late_ue': ('pp', 'mode=pp scen=late_ue mcs=3 par1=10 par2=5 max_sf=24', 'late_ue'),
    'tools': ('pp', 'mode=pp scen=tools mcs=0 par1=209715 par2=30 par3=6 max_sf=12', 'tools'),
    'remove': ('pp', 'mode=pp scen=remove mcs=0 delay=3 par1=8 max_sf=260', 'remove'),
    'remove_static': ('pp_static', 'mode=pp scen=remove mcs=0 delay=3 par1=8 max_sf=260', 'remove_static'),
    'remove_patched': ('pp_patched', 'mode=pp scen=remove mcs=0 delay=3 par1=8 max_sf=260', 'remove_patched'),
}
# Taktraster wie am Geraet (390,625 Takte je Abtastwert, l_clk 8,192 MHz): Ergebnis darf nicht vom Raster abhaengen
SCEN['loop_pp_m0_c390'] = ('pp', 'mode=pp scen=loop mcs=0 nsf=48 max_sf=52 cps=390', 'loop')
for m in range(7):
    SCEN['loop_pp_m%d' % m] = ('pp', 'mode=pp scen=loop mcs=%d nsf=48 max_sf=52' % m, 'loop')
    SCEN['loop_pr_m%d' % m] = ('pr', 'mode=pr scen=loop mcs=%d nsf=48 max_sf=52 rx_off=183' % m, 'loop')
    SCEN['loop_rp_m%d' % m] = ('rp', 'mode=rp scen=loop mcs=%d nsf=48 max_sf=52 ul_off=183' % m, 'loop')


def expect_for(name, exp):
    if not name.startswith('loop_'):
        return None
    name = name.replace('_c390', '')
    mode, m = name.split('_')[1], int(name[-1])
    if mode == 'rp':     # Referenz-BS wie test_mac: summary.txt (MCS 0/6) bzw. refloop S=0
        return os.path.join(REF, 'vectors', 'loop_mcs%d' % m, 'summary.txt') if m in (0, 6) else \
            exp[(m, 0)].replace('.txt', '.exp')
    return exp[(m, 40)].replace('.txt', '.exp')


def one_run(name, binary, args, scen, expect):
    log = os.path.join(RUN, name)
    t = time.time()
    rc, o = sh('%s/Vtb_%s %s romdir=%s out=%s' % (B, binary, args, ROMDIR, log), timeout=7200, env=ENV_REF)
    dt = time.time() - t
    cmd = 'python3 %s/ap50_check.py %s.log %s --json %s.json' % (HERE, log, scen, log)
    if expect:
        cmd += ' --expect %s' % expect
    rc2, o2 = sh(cmd)
    try:
        rep = json.load(open(log + '.json'))
    except Exception:
        rep = {'ok': False, 'checks': [{'name': 'auswertung', 'ok': False, 'wert': o2[-300:]}]}
    rep['sekunden'] = round(dt, 1)
    rep['rc'] = rc
    return name, rep


def mutant_builds():
    out = {}
    for mid, (desc, fn, reps, _) in MUTANTS.items():
        d = os.path.join(B, 'mut', mid, 'sw')
        if os.path.exists(d):
            shutil.rmtree(d)
        shutil.copytree(SW, d, ignore=shutil.ignore_patterns('build'))
        p = os.path.join(d, fn)
        s = open(p).read()
        applied = True
        for a, b in reps:
            if a not in s:
                applied = False
            s = s.replace(a, b)
        open(p, 'w').write(s)
        rc, o = sh('%s/build.sh %s mut %s %s' % (HERE, B, mid, d), timeout=900)
        out[mid] = applied and rc == 0
    return out


def lint():
    rc, o = sh('%s/tools/lint.sh --tb -t tb_ap50 -y %s/rtl %s/tb_ap50.v' % (FPGA, FPGA, HERE), timeout=900)
    add('K12', 'lint_tb_ap50', rc == 0 and 'HNAP_LINT_RESULT PASS' in o, o.strip().splitlines()[-1:])


def main():
    os.makedirs(RUN, exist_ok=True)
    prechecks()
    lint()
    sw_build()
    exp = units_and_reference()
    if not exp:
        finish()
        return
    rc, o = sh('%s/build.sh %s' % (HERE, B), timeout=3600)
    add('K12', 'kosimulation_gebaut', rc == 0 and 'build ok' in o, o.strip().splitlines()[-1:] if o else rc)
    if rc:
        finish()
        return
    mb = mutant_builds()
    add('K11', 'mutanten_gebaut', all(mb.values()), mb)
    jobs = []
    for name, (binary, args, scen) in SCEN.items():
        jobs.append((name, binary, args, scen, expect_for(name, exp)))
    for mid, (desc, fn, reps, base) in MUTANTS.items():
        bname = base if base in SCEN else 'loop_pp_m0'
        binary, args, scen = SCEN[bname]
        jobs.append(('mut_' + mid, 'mut_' + mid, args, scen, expect_for(bname, exp)))
    # lange Laeufe zuerst
    jobs.sort(key=lambda j: 0 if ('remove' in j[2] or 'cps=390' in j[2]) else 1)
    reps = {}
    with cf.ThreadPoolExecutor(max_workers=JOBS) as ex:
        futs = [ex.submit(one_run, *j) for j in jobs]
        for f in cf.as_completed(futs):
            name, rep = f.result()
            reps[name] = rep
            print('[run] %-18s %s %6.1fs' % (name, 'ok ' if rep.get('ok') else 'FAIL', rep.get('sekunden', 0)), flush=True)
    json.dump(reps, open(os.path.join(B, 'runs.json'), 'w'), indent=1, default=str)
    evaluate(reps, exp)
    finish(reps)


def cval(rep, name):
    for c in rep.get('checks', []):
        if c['name'] == name:
            return c['ok'], c['wert']
    return False, None


def evaluate(reps, exp):
    loops = sorted(n for n in reps if n.startswith('loop_') and not n.endswith('_c390'))
    # Raster 390,625 Takte je Abtastwert: gleiche MAC-Statistik wie mit 160
    a, b = reps.get('loop_pp_m0_c390', {}), reps.get('loop_pp_m0', {})
    add('K14', 'raster_390_gleiche_mac_statistik', a.get('ok') and a.get('stat') == b.get('stat') and a.get('stat'),
        {'c390': a.get('stat'), 'c160_gleich': a.get('stat') == b.get('stat'), 'sekunden': a.get('sekunden')})
    # K1 Assoziation und Datenverkehr in beiden Rollen ohne CRC-Fehler
    rows = []
    allok = True
    for n in loops:
        r = reps[n]
        ok_a, _ = cval(r, 'assoziiert')
        ok_c, v = cval(r, 'ohne_crc_fehler')
        ok_l, _ = cval(r, 'lauf_beendet')
        st = r.get('stat') or {}
        data = st.get('ue_bytes_rx', 0) > 0 and st.get('bs_user2_bytes_rx', 0) > 0
        rows.append((n, ok_a, ok_c, data, st.get('ue_chan_rx_succ'), st.get('bs_user2_chan_rx_succ')))
        allok = allok and ok_a and ok_c and ok_l and data
    add('K1', 'assoziation_und_daten_beide_rollen_ohne_crc', allok and len(loops) == 21,
        [(n, a, c, d, su, sb) for n, a, c, d, su, sb in rows if not (a and c and d)] or '%d Laeufe (pp/pr/rp x MCS 0..6)' % len(loops))
    # K2 MAC-Statistik
    rp = [n for n in loops if '_rp_' in n]
    ok_rp = all(cval(reps[n], 'mac_statistik_gleich_bezug')[0] for n in rp)
    add('K2a', 'mac_statistik_pl_ue_gleich_summary_txt', ok_rp and len(rp) == 7,
        {n: (cval(reps[n], 'mac_statistik_gleich_bezug')[1] or {}).get('abweichungen') for n in rp})
    bsr = [n for n in loops if '_rp_' not in n]
    ok_bs = all(cval(reps[n], 'mac_statistik_gleich_bezug')[0] for n in bsr)
    add('K2c', 'mac_statistik_pl_bs_gleich_referenz_mac_s40', ok_bs and len(bsr) == 14,
        {n: (cval(reps[n], 'mac_statistik_gleich_bezug')[1] or {}).get('abweichungen') for n in bsr})
    # K2b: PL als BS gegen summary.txt (MCS 0/6) - woertlich
    diffs = {}
    for n in bsr:
        m = int(n[-1])
        if m not in (0, 6):
            continue
        summ = dict((l.split()[0], int(l.split()[1])) for l in open(os.path.join(REF, 'vectors', 'loop_mcs%d' % m, 'summary.txt')))
        st = reps[n].get('stat') or {}
        d = {k: (st.get(k), v) for k, v in summ.items() if k != 'ue_rx_offset' and st.get(k) != v}
        diffs[n] = d
    add('K2b', 'mac_statistik_pl_bs_gleich_summary_txt', all(not d for d in diffs.values()), diffs)
    # K3 CNT_LATE = 0 in allen regulaeren Laeufen
    reg = [n for n in reps if not n.startswith(('late', 'mut_', 'remove'))]
    bad = [n for n in reg if not cval(reps[n], 'cnt_late_0')[0]]
    add('K3', 'cnt_late_0_alle_regulaeren_laeufe', not bad, {'laeufe': len(reg), 'fehlerhaft': bad})
    # Zeilen der Tabelle ARCH §9
    add('Z1', 'z1_ul_mcs_wechsel', reps['ulmcs']['ok'], cval(reps['ulmcs'], 'z1_ulmcs_usertab_vor_slot_und_dekodiert')[1])
    for v in ('remove', 'remove_static', 'remove_patched'):
        add('Z2', 'z2_nutzer_entfernen_%s' % v, reps[v]['ok'], cval(reps[v], 'z2_kontext_und_usertab_geloescht')[1])
    add('Z3', 'z3_userid_assoc_ta_vor_erstem_ul_latch', reps['assoc']['ok'], cval(reps['assoc'], 'z3_register_vor_erstem_ul_latch')[1])
    add('Z4', 'z4_ra_je_frame_bis_assoziiert', reps['raretry']['ok'], cval(reps['raretry'], 'z4_ra_je_frame_bis_assoziiert')[1])
    add('Z5', 'z5_ta_gespiegelt_und_0_bei_verbindungsende',
        cval(reps['assoc'], 'z5_ta_ungleich_0_wirkt')[0] and cval(reps['remove'], 'z5_ta_bei_verbindungsende_0')[0],
        {'assoc': cval(reps['assoc'], 'z5_ta_ungleich_0_wirkt')[1], 'remove': cval(reps['remove'], 'z5_ta_bei_verbindungsende_0')[1]})
    z7 = [n for n in reps if not n.startswith('mut_') and '_pr_' not in n]
    bad = [n for n in z7 if not cval(reps[n], 'z7_ue_scheduler_je_dlctrl')[0]]
    add('Z7', 'z7_ue_scheduler_nach_dlctrl_einmal_je_subframe', not bad, {'laeufe': len(z7), 'fehlerhaft': bad})
    for v in ('late_a', 'late_b', 'late_ue'):
        add('Z8', 'z8_30ms_verzoegert_%s' % v, reps[v]['ok'],
            {c['name']: c['wert'] for c in reps[v]['checks'] if c['name'].startswith(('z8', 'kein_schreiben'))})
    # Pflichten der Software, Paritaet, Budget in allen Laeufen (ohne Mutanten)
    nm = [n for n in reps if not n.startswith('mut_')]
    bad = [n for n in nm if not cval(reps[n], 'pflichten_software')[0]]
    add('K10', 'pflichten_software_alle_laeufe', not bad, {'laeufe': len(nm), 'fehlerhaft': bad})
    bad = [n for n in nm if not cval(reps[n], 'kein_schreiben_in_laufende_paritaet')[0]]
    add('K10', 'nie_in_laufende_paritaet_geschrieben', not bad, {'laeufe': len(nm), 'fehlerhaft': bad})
    bad = [n for n in nm if not (cval(reps[n], 'kein_budget_oder_fifo_fehler')[0] and cval(reps[n], 'axi_ohne_slverr')[0])]
    add('K10', 'budget_fifo_axi_alle_laeufe', not bad, {'laeufe': len(nm), 'fehlerhaft': bad})
    add('K13', 'werkzeuge_gegen_modell', reps['tools']['ok'],
        {c['name']: c['wert'] for c in reps['tools']['checks'] if c['name'].startswith('werkzeug')})
    # Mutanten: muessen erkannt werden
    for mid, (desc, fn, rp_, base) in MUTANTS.items():
        r = reps.get('mut_' + mid, {})
        failed = [c['name'] for c in r.get('checks', []) if not c['ok']]
        add('K11', 'mutant_%s' % mid, not r.get('ok', True) and bool(failed), '%s: %s' % (desc, failed[:4]))
    # Gegenproben des Pruefers (verfaelschte Sollwerte/Mitschriften)
    neg(reps, exp)


def neg(reps, exp):
    nd = os.path.join(B, 'neg')
    os.makedirs(nd, exist_ok=True)

    def check(log, scen, expect=None):
        cmd = 'python3 %s/ap50_check.py %s %s' % (HERE, log, scen)
        if expect:
            cmd += ' --expect %s' % expect
        rc, o = sh(cmd)
        return rc != 0, [l.split()[1] for l in o.splitlines() if l.startswith('FAIL')]

    src = os.path.join(RUN, 'loop_pp_m0.log')
    # G1: Sollwerte einer anderen MCS
    det, w = check(src, 'loop', exp[(6, 40)].replace('.txt', '.exp'))
    add('K11', 'gegenprobe_falscher_bezug', det, w)
    # G2: ein UE-Kanal mit CRC-Fehler (MAC-Statistik ab Bezugszeit 1000 fail = 1, ein Paket mit crc_ok = 0)
    lines = open(src).read().split('\n')
    out = []
    done = False
    for l in lines:
        p = l.split()
        if len(p) > 6 and p[1] == 'STATEV' and p[2] == 'ue' and int(p[3]) > 1000:
            p[5] = str(int(p[5]) + 1)
            l = ' '.join(p)
        if not done and len(p) > 7 and p[1] == 'PKT' and p[2] == '1' and p[3] == '0':
            p[6] = '0'
            l = ' '.join(p)
            done = True
        out.append(l)
    fn = os.path.join(nd, 'crc.log')
    open(fn, 'w').write('\n'.join(out))
    det, w = check(fn, 'loop', exp[(0, 40)].replace('.txt', '.exp'))
    add('K11', 'gegenprobe_crc_fehler_eingefuegt', det and 'ohne_crc_fehler' in w and 'mac_statistik_gleich_bezug' in w, w)
    # G3: Schreibzugriff in die laufende Paritaet
    out = []
    done = False
    for l in lines:
        p = l.split()
        if not done and len(p) > 8 and p[1] == 'W' and p[2] == '0' and p[3] == '000ac':
            sf = int(p[6])
            p[4] = '%08x' % (1 << (sf & 1))
            l = ' '.join(p)
            done = True
        out.append(l)
    fn = os.path.join(nd, 'par.log')
    open(fn, 'w').write('\n'.join(out))
    det, w = check(fn, 'loop', exp[(0, 40)].replace('.txt', '.exp'))
    add('K11', 'gegenprobe_paritaet', det, w)
    # G4: USERTAB-Loeschen beim Entfernen fehlt
    rl = open(os.path.join(RUN, 'remove.log')).read().split('\n')
    out = [l for l in rl if not (len(l.split()) > 4 and l.split()[1] == 'W' and l.split()[2] == '0' and l.split()[3] == '03008'
                                 and l.split()[4] == '00000000')]
    fn = os.path.join(nd, 'rem.log')
    open(fn, 'w').write('\n'.join(out))
    det, w = check(fn, 'remove')
    add('K11', 'gegenprobe_usertab_nicht_geloescht', det, w)


def finish(reps=None):
    st = hnap_tree_status()
    add('K4', 'hnap_baum_nachher_unveraendert', all(rc == 0 and not o for rc, o in st.values()),
        {k: (rc, len(o.splitlines())) for k, (rc, o) in st.items()})
    summ = {'sekunden': round(time.time() - T0), 'checks': [{'k': k, 'name': n, 'ok': ok, 'wert': v} for k, n, ok, v in CHECKS]}
    json.dump(summ, open(os.path.join(B, 'summary.json'), 'w'), indent=1, default=str)
    rc, o = sh('python3 %s/ap50_report.py' % HERE)
    print(o)
    hard_fail = [(k, n) for k, n, ok, v in CHECKS if not ok]
    print('AP50 Laufzeit %ds, Pruefungen %d, nicht erfuellt %d: %s' % (time.time() - T0, len(CHECKS), len(hard_fail), hard_fail))
    sys.exit(0 if not hard_fail else 1)


if __name__ == '__main__':
    main()
