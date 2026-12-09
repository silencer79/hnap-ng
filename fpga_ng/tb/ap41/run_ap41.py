#!/usr/bin/env python3
"""run_ap41.py - Ablauf der Abnahme AP-41 (Board-Build ohne Geraet).

    run_ap41.py [--reuse] [--nodbg]

Schritte (alle Ergebnisse unter tb/ap41/build/):
  1. HNAP-Quellbaum unveraendert (PLAN §1 Regel 1), vorher und nachher.
  2. Drei Werkzeugstufen (tools/lint.sh) fuer board/hnap_top_bd.v (mit rtl/), board/hnap_board_top.v (mit dem
     Stellvertreter der Block-Design-Huelle) und die Testbench.
  3. Stiftebene: tb_ap41_board.v mit PTT_GPIO_CTL0 = 1 und 0 (Sollwerte aus system_top.v), dazu RTL-Mutanten von
     hnap_board_top.v, die erkannt werden muessen.
  4. Zeitstempelprobe /home/kevin/openwifi vorher, Vivado-Lauf board/scripts/build_hw.tcl (frisches Projekt),
     Zeitstempelprobe nachher.
  5. ap41_check.py (PLAN-Kriterien und Bauinhalt gegen die Quellen).
  6. Gegenproben: verfaelschte Kopien der Berichte muessen die jeweilige Pruefung scheitern lassen.
  7. ap41_report.py schreibt RESULT.md.
--reuse: vorhandenen Vivado-Lauf (build/out) weiterverwenden (nur Entwicklung; im Protokoll vermerkt).
--nodbg: zusaetzlich (informativ) einen Lauf mit HNAP_DBG = 0 nach build/out_nodbg.
Exit-Code 0 nur, wenn alle harten Pruefungen bestehen.

NG (HNAP-NG Stufe A, Stand M1; ng/fpga/einbau_m1.md): board/hnap_top_bd.v instanziiert ng_top aus <hnap>/ng/rtl.
Die Lint-Stufe sucht Untermodule deshalb auch in ng/rtl, und quellen.sha256 nennt zusaetzlich die Module NG_MODULE
(dieselbe Liste wie in board/scripts/build_hw.tcl) und alle ng/rtl/rom/*.hex, Pfade relativ zu FPGA ('../ng/...';
'sha256sum -c' von FPGA aus). ap41_check.py liest ROM-Parameter und CDC-Breiten aus ng/rtl/ng_top.v; tb/ap42 kennt
die NG-Dateien (Stand 2026-11-27 16 Uhr).
NG (2026-11-27): rx_clk 16,276 ns statt 4 ns (k1_rx_clk_periode, Gegenprobe clk8); neue Pruefung d_rom_nicht_null
(Gegenprobe rom_null); Bau in Abschnitten mit --teil synth|impl|bit (siehe vivado_teil), danach --reuse.
NG (Stand M2, 2026-11-28): NG_MODULE samt NG-Empfang (29 Module); rx_clk 6,250 ns; Abschnitt place zwischen synth
und impl (--teil synth|place|impl|bit); --teil synth legt eine Kopie der gebauten ng/rtl-Dateien unter
build/ng_quellen an (fuer --ng-stand); neue Pruefung d_ng_netz (ap41_check, Gegenprobe ng_dsp).
C2 (Stufe C, Zusammenbau C2.11, 2026-11-28): NG_MODULE mit ng_ton_det (31 Module). Die Sollwerte in ap41_check.py
(VERSION_SOLL, FEATURES-Bit, NG_RAMB_SOLL u_rx/u_ngd/u_harq, Tonerkennung u_rx/u_ngt) zieht der Board-Bau C2.17 nach.
C2.17 (Board-Bau C2, 2026-11-29): Sollwerte je Stand in ap41_check (stand_c2, version_soll, ng_soll; C2 = ng_ton_det.v
neben TOP_V); Gegenprobe version beim Stand C2 mit 0x0003_0000; neue Gegenproben summen (d_summen) und ton_dsp
(d_ng_netz), beide nur beim Stand C2.
C1 (Stufe C, Board-Bau C1.12, 2026-11-28): NG_MODULE mit ng_sw_rx (30 Module); neue Prüfung d_version (VERSION der
Modulreferenz 0x0003_0000, FEATURES von ng_core mit Bit 7) mit Gegenprobe version.
C2.4 (Rückweg (a), Messbau C1b, 2026-11-28): Verzeichnis der NG-Module und ihrer Tafeln über die Umgebungsvariable
NG_RTL (Vorgabe unverändert <hnap>/ng/rtl; z. B. NG_RTL=<hnap>/ng/stand/c1b_rtl bei allen Schritten teil_synth …
recheck setzen). Es gilt für quellen.sha256 (Pfade relativ zu FPGA, also '../ng/stand/c1b_rtl/…'), die Kopie
build/ng_quellen, das Argument NG_RTL von build_hw.tcl, die Lint-Stufe und TOP_V in ap41_check; tb/ap42 liest es von
hier. Neue Gegenprobe rueckweg_a (ap41_check.rueckweg_a_befund: mit Rückweg (a) keine Zelle der entfallenen Instanzen).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
NG = os.path.abspath(os.path.join(FPGA, '..', 'ng'))        # NG: <hnap>/ng (ng/rtl, ng/rtl/rom)
# C2.4: Verzeichnis der NG-Module und Tafeln (Kopf); Vorgabe ng/rtl
NG_RTL = os.path.abspath(os.environ.get('NG_RTL') or os.path.join(NG, 'rtl'))
# NG: Module aus ng/rtl - gleiche Liste wie NG_MODULE in board/scripts/build_hw.tcl (Stand M1 13, Stand M2 dazu die 16
# Module des NG-Empfangs; C1 dazu ng_sw_rx, Steuerwort-Empfang; C2 (Zusammenbau C2.11) dazu ng_ton_det, Tonerkennung
# der BS - 31 Module. Die Tafeln ng/rtl/rom/*.hex kommen über den Glob in write_quellen/ng_quellen_kopie mit, also auch
# schlitz_ton.hex und symtab_ng3.hex; Pflichtdateien prüft build_hw.tcl.)
# C3 (Stufe 3, C3.19): ohne ng_usertab, dazu ng_tbv und ng_slotctl - 32 Module (Verilator-Abhängigkeiten von ng_top).
NG_MODULE = ['ng_top', 'ng_core', 'ng_axil_regs', 'ng_tx_top', 'ng_tx_ctl', 'ng_tx_coder',
             'ng_ldpc_enc', 'ng_ldpc_rom', 'ng_mapper', 'ng_cellmap', 'ng_ofdm_tx', 'ng_txlp',
             'ng_rx_chain', 'ng_rx_ctl', 'ng_rxq_pack', 'ng_rx_slot', 'ng_ref_est', 'ng_wiener', 'ng_eq',
             'ng_demap_ml', 'ng_softbuf', 'ng_ldpc_dec', 'ng_ldpc_dec_in', 'ng_ldpc_dec_harq', 'ng_ldpc_dec_core',
             'ng_ldpc_dec_spur', 'ng_ldpc_dec_vz', 'ng_ldpc_dec_ram', 'ng_sw_rx', 'ng_ton_det', 'ng_tbv', 'ng_slotctl',
             'ng_ctx_ram', 'ng_stell', 'ng_spitze', 'ng_vorverz']
# C4r (Vorverzerrung, 2026-12-04), dieselbe Regel wie build_hw.tcl (vor_c4r): + ng_vorverz (ng_top/u_vorverz) - 36
# Module; ein eingefrorener Stand vor C4r (NG_RTL nicht der lebende Baum und ohne ng_vorverz.v, z. B. ng/stand/c4q_rtl)
# ohne dieses Modul.
if NG_RTL != os.path.abspath(os.path.join(NG, 'rtl')) and not os.path.exists(os.path.join(NG_RTL, 'ng_vorverz.v')):
    NG_MODULE.remove('ng_vorverz')
# C4q (Spitzenbegrenzung, 2026-12-03), dieselbe Regel wie build_hw.tcl (vor_c4q): + ng_spitze (ng_top/u_spitze) - 35
# Module; ein eingefrorener Stand vor C4q (NG_RTL nicht der lebende Baum und ohne ng_spitze.v) ohne dieses Modul.
if NG_RTL != os.path.abspath(os.path.join(NG, 'rtl')) and not os.path.exists(os.path.join(NG_RTL, 'ng_spitze.v')):
    NG_MODULE.remove('ng_spitze')
# C4 (C4.14), dieselbe Regel wie build_hw.tcl (vor_c4): + ng_ctx_ram (u_rx/u_ctx) und ng_stell (u_core/u_stell) - 34
# Module; ein eingefrorener Stand vor C4 (NG_RTL nicht der lebende Baum und ohne ng_stell.v) ohne diese beiden.
# C4b (Zusammenbau Sondierung/Gruppe): keine neuen Module; die Tafeln schlitz_pegel.hex und symtab_ng5.hex (Typ 14) kommen
# über den Glob ng/rtl/rom/*.hex in write_quellen/ng_quellen_kopie mit (Pflichtdateien prüft build_hw.tcl).
if NG_RTL != os.path.abspath(os.path.join(NG, 'rtl')) and not os.path.exists(os.path.join(NG_RTL, 'ng_stell.v')):
    NG_MODULE = [m for m in NG_MODULE if m not in ('ng_ctx_ram', 'ng_stell')]
# C3.19, dieselbe Regel wie build_hw.tcl (vor_c3): ein eingefrorener Stand vor C3 (ohne ng_tbv.v) mit der Liste des Stands C2
if NG_RTL != os.path.abspath(os.path.join(NG, 'rtl')) and not os.path.exists(os.path.join(NG_RTL, 'ng_tbv.v')):
    NG_MODULE = [m for m in NG_MODULE if m not in ('ng_tbv', 'ng_slotctl')] + ['ng_usertab']
# C2 (C2.11), dieselbe Regel wie build_hw.tcl (vor_c2): ein eingefrorener Stand vor C2 (NG_RTL nicht der lebende Baum
# und ohne ng_ton_det.v, z. B. ng/stand/c1b_rtl) bleibt prüfbar - dort entfällt ng_ton_det. Im lebenden Baum ist es Pflicht.
if NG_RTL != os.path.abspath(os.path.join(NG, 'rtl')) and not os.path.exists(os.path.join(NG_RTL, 'ng_ton_det.v')):
    NG_MODULE.remove('ng_ton_det')
BUILD = os.path.join(HERE, 'build')
HNAP = '/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR'
OW = '/home/kevin/openwifi'
VIVADO = os.environ.get('VIVADO', '/opt/Xilinx/Vivado/2022.2/bin/vivado')
sys.path.insert(0, HERE)
import ap41_check  # noqa: E402

items = []   # (grp, id, kriterium, ok, gemessen, hart)


def add(grp, cid, crit, ok, meas, hard=True):
    items.append({'grp': grp, 'id': cid, 'kriterium': crit, 'ok': bool(ok), 'gemessen': meas, 'hart': hard})
    print('%s %s %s %s' % (grp, 'PASS' if ok else ('FAIL' if hard else 'INFO'), cid, meas), flush=True)


def sh(cmd, cwd=None, log=None, timeout=None):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout)
    out = p.stdout.decode(errors='replace')
    if log:
        with open(log, 'w') as f:
            f.write(out)
    return p.returncode, out, time.time() - t0


def hnap_tree():
    rc, out, _ = sh(['git', '-C', HNAP, 'status', '--short'])
    return rc, [l for l in out.splitlines() if l.strip()]


def ow_snapshot(path):
    rows = []
    for root, dirs, files in os.walk(OW):
        for n in dirs + files:
            p = os.path.join(root, n)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            rows.append('%s\t%.9f\t%.9f\t%d' % (p, st.st_mtime, st.st_ctime, st.st_size))
    st = os.lstat(OW)
    rows.append('%s\t%.9f\t%.9f\t%d' % (OW, st.st_mtime, st.st_ctime, st.st_size))
    with open(path, 'w') as f:
        f.write('\n'.join(sorted(rows)) + '\n')
    return len(rows)


# ------------------------------------------------------------------------------------------- Stiftebene, Mutanten
BOARD_TOP = os.path.join(FPGA, 'board', 'hnap_board_top.v')
STUB = os.path.join(HERE, 'stub', 'hnap_system_wrapper.v')
TB = os.path.join(HERE, 'tb_ap41_board.v')
MUTANTS = [
    ('B1', 'LEDs vertauscht (gpio_o[20] <-> [22])',
     'assign pl_led0 = gpio_o[20];', 'assign pl_led0 = gpio_o[22];'),
    ('B2', 'gpio_status nicht an EMIO 39:32', 'assign gpio_i[39:32] = gpio_status;',
     'assign gpio_i[39:32] = gpio_o[39:32];'),
    ('B3', 'up_enable aus gpio_o[48]', '.up_enable(gpio_o[47])', '.up_enable(gpio_o[48])'),
    ('B4', 'PTT an gpio_ctl[1] statt [0]',
     "assign gpio_ctl[1] = gpio_t[41] ? 1'bz : gpio_o[41];", "assign gpio_ctl[1] = ptt_o;"),
    ('B5', 'Tristate-Polaritaet gpio_resetb invertiert',
     "assign gpio_resetb = gpio_t[46] ? 1'bz : gpio_o[46];", "assign gpio_resetb = gpio_t[46] ? gpio_o[46] : 1'bz;"),
    ('B6', 'SPI: spi0_csn_i = 0 statt 1', ".spi0_csn_i(1'b1)", ".spi0_csn_i(1'b0)"),
    ('B7', 'EMIO gpio_sync und gpio_en_agc vertauscht',
     "assign gpio_i[45]    = gpio_sync;", "assign gpio_i[45]    = gpio_en_agc;"),
]


def board_tb(src, tag, ptt):
    vvp = os.path.join(BUILD, 'tb', '%s_ptt%d.vvp' % (tag, ptt))
    os.makedirs(os.path.dirname(vvp), exist_ok=True)
    rc, out, _ = sh(['iverilog', '-g2001', '-Wall', '-P', 'tb_ap41_board.PTT=%d' % ptt, '-o', vvp, TB, src, STUB])
    if rc != 0:
        return False, 'iverilog rc=%d: %s' % (rc, out.strip()[:200])
    rc, out, _ = sh(['vvp', '-n', vvp], log=vvp + '.log')
    m = re.search(r'AP41_BOARD_RESULT (\w+) .*errors=(\d+)', out)
    return rc == 0 and m is not None and m.group(1) == 'PASS', (m.group(0) if m else out.strip()[-200:]) + \
        ' rc=%d' % rc


def write_quellen(outdir):
    """Frischenachweis (AP-42, KORREKTURPLAN AP-42 Aufgabe 11): Pruefsummen der Bau-Eingaben (build_hw.tcl) im
    sha256sum-Format, Pfade relativ zu FPGA, sortiert; tb/ap42 prueft sie mit 'sha256sum -c' gegen die Quellen."""
    quellen = sorted(os.path.relpath(q, FPGA) for pat in ('board/*.v', 'board/constraints/*.xdc',
                                                           'board/scripts/*.tcl', 'rtl/hnap_*.v', 'rtl/rom/*.hex')
                     for q in glob.glob(os.path.join(FPGA, pat)))
    # NG: Bau-Eingaben aus <hnap>/ng (build_hw.tcl: NG_MODULE und ng/rtl/rom/*.hex), Pfade '../ng/...'
    quellen += sorted(os.path.relpath(q, FPGA) for q in
                      [os.path.join(NG_RTL, m + '.v') for m in NG_MODULE] +
                      glob.glob(os.path.join(NG_RTL, 'rom', '*.hex')))             # C2.4: NG_RTL statt ng/rtl
    with open(os.path.join(outdir, 'quellen.sha256'), 'w') as fq:
        for q in quellen:
            with open(os.path.join(FPGA, q), 'rb') as fb:
                fq.write('%s  %s\n' % (hashlib.sha256(fb.read()).hexdigest(), q))


# NG: Bau in Abschnitten (build_hw.tcl START_AT/STOP_AFTER), weil ein Vordergrundbefehl hoechstens 600 s laufen darf.
#   run_ap41.py --teil synth   loescht build/out, schreibt quellen.sha256 und die Zeitstempelprobe "vorher",
#                              Vivado bis zur Synthese (post_synth.dcp)
#   run_ap41.py --teil impl    Implementierung auf post_synth.dcp, Zeitpruefung (ohne Bitstrom bei negativem Slack)
#   run_ap41.py --teil bit     Bitstrom, .xsa, .bit.bin; Zeitstempelprobe "nachher"; vivado_dbg1.log = die drei
#                              Abschnittsprotokolle hintereinander (fuer ap41_check: ROM-Meldungen, XDC-Warnungen)
#   run_ap41.py --reuse        danach: Lint, Stiftebene, Pruefung, Gegenproben, RESULT.md auf diesem Bau
# Laufzeiten und Exit-Codes je Abschnitt: build/vivado_teile.json (meta 'vivado' im Protokoll).
# NG (Stand M2): run_ap41.py --teil place zwischen synth und impl (opt/place/phys_opt bis post_place.dcp); impl ist
# dann nur noch die Verdrahtung samt Berichten und Zeitpruefung (build_hw.tcl START_AT=route).
TEILE = ('synth', 'place', 'impl', 'bit')
TEIL_ARGS = {'place': ['START_AT=impl', 'STOP_AFTER=place'], 'impl': ['START_AT=route', 'STOP_AFTER=impl'],
             'bit': ['START_AT=bit']}
NG_QUELLEN = os.path.join(BUILD, 'ng_quellen')     # Kopie der gebauten ng/rtl-Dateien (Module flach, Tafeln unter rom/)


def ng_quellen_kopie():
    """NG (Stand M2): Kopie der Bau-Eingaben aus ng/rtl zum Zeitpunkt von write_quellen (fuer --ng-stand, falls die
    Arbeitskopie nach dem Bau weiterentwickelt wird)."""
    if os.path.exists(NG_QUELLEN):
        shutil.rmtree(NG_QUELLEN)
    os.makedirs(os.path.join(NG_QUELLEN, 'rom'))
    for m in NG_MODULE:
        shutil.copy2(os.path.join(NG_RTL, m + '.v'), NG_QUELLEN)                   # C2.4: NG_RTL statt ng/rtl
    for h in glob.glob(os.path.join(NG_RTL, 'rom', '*.hex')):
        shutil.copy2(h, os.path.join(NG_QUELLEN, 'rom'))


def vivado_teil(teil):
    outdir = os.path.join(BUILD, 'out')
    before = os.path.join(BUILD, 'ow_before_dbg1.txt')
    after = os.path.join(BUILD, 'ow_after_dbg1.txt')
    jf = os.path.join(BUILD, 'vivado_teile.json')
    if teil == 'synth':
        if os.path.exists(outdir):
            shutil.rmtree(outdir)
        os.makedirs(outdir)
        for p in (after, jf, os.path.join(BUILD, 'vivado_dbg1.log')):
            if os.path.exists(p):
                os.remove(p)
        write_quellen(outdir)
        ng_quellen_kopie()                          # NG (Stand M2)
        ow_snapshot(before)
        args = ['STOP_AFTER=synth', 'NG_RTL=' + NG_RTL]          # C2.4: Quellverzeichnis der NG-Module
        teile = {}
    else:
        teile = json.load(open(jf))
        vor = TEILE[TEILE.index(teil) - 1]
        if teile.get(vor, {}).get('rc') != 0:
            print('AP41_TEIL %s: Abschnitt %s fehlt oder scheiterte' % (teil, vor))
            return 2
        args = TEIL_ARGS[teil]                      # NG (Stand M2): mit Abschnitt place
    log = os.path.join(BUILD, 'vivado_dbg1_%s.log' % teil)
    start = time.strftime('%Y-%m-%d %H:%M:%S')
    rc, out, dt = sh([VIVADO, '-mode', 'batch', '-nojournal', '-log', log, '-source',
                      os.path.join(FPGA, 'board', 'scripts', 'build_hw.tcl'), '-tclargs', 'OUT=' + outdir,
                      'HNAP_DBG=1'] + args, cwd=outdir, log=os.path.join(BUILD, 'vivado_dbg1_%s.stdout' % teil))
    teile[teil] = {'rc': rc, 'sekunden': round(dt), 'start': start}
    if teil == 'bit':
        ow_snapshot(after)
        with open(os.path.join(BUILD, 'vivado_dbg1.log'), 'w') as fo:
            for t in TEILE:
                p = os.path.join(BUILD, 'vivado_dbg1_%s.log' % t)
                fo.write(open(p, errors='replace').read() if os.path.exists(p) else '')
    with open(jf, 'w') as f:
        json.dump(teile, f, indent=1)
    print('AP41_TEIL %s rc=%d %d s' % (teil, rc, round(dt)), flush=True)
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--reuse', action='store_true')
    ap.add_argument('--nodbg', action='store_true')
    ap.add_argument('--teil', choices=TEILE, help='NG: nur diesen Vivado-Abschnitt laufen lassen')
    ap.add_argument('--ng-stand', default=None, help='NG: Verzeichnis mit dem gebauten Stand der ng/rtl-Module (Lint)')
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(BUILD, exist_ok=True)
    if a.teil:
        return vivado_teil(a.teil)
    meta = {'start': time.strftime('%Y-%m-%d %H:%M'), 'reuse': a.reuse, 'nodbg': a.nodbg}

    # 1. HNAP-Baum vorher
    rc, lines = hnap_tree()
    hnap_before = (rc, lines)

    # 2. Lint
    # NG: mit --ng-stand DIR sucht die Lint-Stufe die NG-Module zuerst in DIR (Kopie der Bau-Eingaben aus ng/rtl, deren
    # Pruefsummen quellen.sha256 des Baus entsprechen), dann in ng/rtl - so wird der gebaute Stand geprueft, nicht die
    # seither weiterentwickelte Arbeitskopie (Bau Stand M1: ng/tb/m1/build/m1_quellen).
    ng_y = (['-y', os.path.abspath(a.ng_stand)] if a.ng_stand else []) + ['-y', NG_RTL]       # C2.4: NG_RTL
    meta['ng_rtl'] = NG_RTL
    if a.ng_stand:
        meta['ng_stand'] = os.path.abspath(a.ng_stand)
        # ROM-Namen und CDC-Breiten (ap41_check) ebenfalls aus dem gebauten ng_top.v
        if os.path.exists(os.path.join(a.ng_stand, 'ng_top.v')):
            ap41_check.TOP_V = os.path.abspath(os.path.join(a.ng_stand, 'ng_top.v'))
    lint = [
        ('lint_hnap_top_bd', ['-y', os.path.join(FPGA, 'rtl')] + ng_y +                            # NG: + ng/rtl
                             ['-t', 'hnap_top_bd', os.path.join(FPGA, 'board', 'hnap_top_bd.v')]),
        ('lint_hnap_board_top', ['-t', 'hnap_board_top', BOARD_TOP, STUB]),
        ('lint_tb_ap41_board', ['--tb', '-t', 'tb_ap41_board', TB, BOARD_TOP, STUB]),
    ]
    for cid, args in lint:
        rc, out, _ = sh([os.path.join(FPGA, 'tools', 'lint.sh')] + args,
                        log=os.path.join(BUILD, cid + '.log'))
        last = [l for l in out.splitlines() if l.startswith('HNAP_LINT_RESULT')]
        add('L', cid, 'drei Werkzeugstufen (iverilog -Wall, verilator -Wall, xvlog) ohne Befund (PLAN §1 Regel 4)',
            rc == 0 and last and 'PASS' in last[-1], last[-1] if last else out.strip()[-200:])

    # 3. Stiftebene + Mutanten
    for ptt in (1, 0):
        ok, meas = board_tb(BOARD_TOP, 'board', ptt)
        add('B', 'board_tb_ptt%d' % ptt, 'Stiftebene = Belegung system_top.v:118-193 (+ PTT an gpio_ctl[0] bei PTT=1)',
            ok, meas)
    src = open(BOARD_TOP).read()
    for mid, desc, old, new in MUTANTS:
        if src.count(old) != 1:
            add('B', 'mutant_' + mid, 'Mutant %s anwendbar' % mid, False, 'Textstelle %d-mal gefunden' % src.count(old))
            continue
        mp = os.path.join(BUILD, 'mut', mid, 'hnap_board_top.v')
        os.makedirs(os.path.dirname(mp), exist_ok=True)
        with open(mp, 'w') as f:
            f.write(src.replace(old, new))
        res = [board_tb(mp, 'mut_' + mid, p)[0] for p in (1, 0)]
        add('B', 'mutant_' + mid, 'RTL-Mutant der Stiftebene wird erkannt: %s' % desc, not all(res),
            'PTT=1 %s, PTT=0 %s' % tuple('besteht' if x else 'scheitert' for x in res))

    # 4. Vivado
    def vivado_run(outdir, dbg, tag):
        before = os.path.join(BUILD, 'ow_before_%s.txt' % tag)
        after = os.path.join(BUILD, 'ow_after_%s.txt' % tag)
        log = os.path.join(BUILD, 'vivado_%s.log' % tag)
        if a.reuse and os.path.exists(os.path.join(outdir, 'reports', 'summary.txt')) and os.path.exists(before) \
                and os.path.exists(after):
            return log, before, after, None
        if os.path.exists(outdir):
            shutil.rmtree(outdir)
        os.makedirs(outdir)
        # Frischenachweis erst nach makedirs, sonst loescht rmtree die Datei (NG: write_quellen, siehe oben)
        write_quellen(outdir)
        ow_snapshot(before)
        rc, out, dt = sh([VIVADO, '-mode', 'batch', '-nojournal', '-log', log, '-source',
                          os.path.join(FPGA, 'board', 'scripts', 'build_hw.tcl'), '-tclargs', 'OUT=' + outdir,
                          'HNAP_DBG=%d' % dbg, 'NG_RTL=' + NG_RTL], cwd=outdir,
                         log=os.path.join(BUILD, 'vivado_%s.stdout' % tag))
        ow_snapshot(after)
        return log, before, after, (rc, dt)

    out = os.path.join(BUILD, 'out')
    log, before, after, run = vivado_run(out, 1, 'dbg1')
    jf = os.path.join(BUILD, 'vivado_teile.json')
    if run:
        meta['vivado'] = {'rc': run[0], 'sekunden': round(run[1]), 'start': meta['start']}
    elif a.reuse and os.path.exists(jf):
        # NG: Bau in Abschnitten (--teil synth/impl/bit) - kein wiederverwendeter alter Lauf
        teile = json.load(open(jf))
        meta['vivado'] = {'rc': max([v['rc'] for v in teile.values()] + [0]) if len(teile) == len(TEILE) else -1,
                          'sekunden': sum(v['sekunden'] for v in teile.values()),
                          'start': teile.get('synth', {}).get('start'), 'teile': teile}
    else:
        old = {}
        try:
            old = json.load(open(os.path.join(BUILD, 'summary.json')))['meta'].get('vivado', {})
        except (OSError, ValueError, KeyError):
            pass
        meta['vivado'] = dict(old, wiederverwendet=True) if isinstance(old, dict) and old else 'wiederverwendet'
    vlog = open(log, errors='replace').read() if os.path.exists(log) else None
    r, data = ap41_check.check(out, before, after, '1', vlog)
    for i in r.items:
        add(i['grp'], i['id'], i['kriterium'], i['ok'], i['gemessen'], i['hart'])
    with open(os.path.join(BUILD, 'check.json'), 'w') as f:
        json.dump({'items': r.items, 'data': data}, f, indent=1, default=str)

    # 6. Gegenproben am Pruefer: verfaelschte Kopie -> erwartete Pruefung scheitert
    gp = os.path.join(BUILD, 'gegenprobe')
    probes = []

    def probe(pid, desc, expect, mutate):
        d = os.path.join(gp, pid)
        if os.path.exists(d):
            shutil.rmtree(d)
        shutil.copytree(os.path.join(out, 'reports'), os.path.join(d, 'reports'))
        for f in ('hnap_libresdr.bit', 'hnap_libresdr.bit.bin', 'hnap_libresdr.xsa'):
            if os.path.exists(os.path.join(out, f)):
                shutil.copy(os.path.join(out, f), os.path.join(d, f))
        gen = os.path.join(out, 'vivado', 'hnap_libresdr.gen', 'sources_1', 'bd', 'hnap_system', 'hdl')
        if os.path.exists(gen):
            os.makedirs(os.path.join(d, 'vivado', 'hnap_libresdr.gen', 'sources_1', 'bd', 'hnap_system'),
                        exist_ok=True)
            shutil.copytree(gen, os.path.join(d, 'vivado', 'hnap_libresdr.gen', 'sources_1', 'bd', 'hnap_system',
                                              'hdl'))
        b2, a2 = os.path.join(d, 'ow_before.txt'), os.path.join(d, 'ow_after.txt')
        shutil.copy(before, b2)
        shutil.copy(after, a2)
        lg = vlog or ''
        lg = mutate(d, lg)
        rr, _ = ap41_check.check(d, b2, a2, '1', lg)
        failed = [i['id'] for i in rr.failed()]
        ok = expect in failed
        probes.append((pid, desc, expect, failed))
        add('G', 'gegenprobe_' + pid, 'Pruefer erkennt: %s' % desc, ok, 'gescheitert: %s' % failed)

    def edit(path, fn):
        t = open(path, errors='replace').read()
        t2 = fn(t)
        with open(path, 'w') as f:
            f.write(t2)
        return t != t2

    def m_wns(d, lg):
        def f(t):
            return re.sub(r'(WNS\(ns\).*\n\s*-+.*\n\s*)(-?[0-9.]+)', lambda m: m.group(1) + '-0.123', t, count=1)
        edit(os.path.join(d, 'reports', 'impl_timing.rpt'), f)
        return lg

    def m_whs(d, lg):
        def f(t):
            return re.sub(r'(WNS\(ns\).*\n\s*-+.*\n\s*(?:\S+\s+){4})(-?[0-9.]+)', lambda m: m.group(1) + '-0.050', t,
                          count=1)
        edit(os.path.join(d, 'reports', 'impl_timing.rpt'), f)
        return lg

    def m_cdc(d, lg):
        def f(t):
            return t.replace('\nWarning   rx_clk', '\nCritical  rx_clk', 1)
        edit(os.path.join(d, 'reports', 'cdc.rpt'), f)
        return lg

    def m_cdc_none(d, lg):
        def f(t):
            return t.replace('Max Delay Datapath Only', 'None                   ', 1)
        edit(os.path.join(d, 'reports', 'cdc_details.rpt'), f)
        return lg

    def m_ps7(d, lg):
        edit(os.path.join(d, 'reports', 'ps7_config.txt'),
             lambda t: t.replace('PCW_IRQ_F2P_MODE=DIRECT', 'PCW_IRQ_F2P_MODE=REVERSE'))
        return lg

    def m_ps7_ddr(d, lg):
        edit(os.path.join(d, 'reports', 'ps7_config.txt'),
             lambda t: t.replace('PCW_UIPARAM_DDR_BOARD_DELAY0=0.241', 'PCW_UIPARAM_DDR_BOARD_DELAY0=0.250'))
        return lg

    def m_ad(d, lg):
        edit(os.path.join(d, 'reports', 'ad9361_config.txt'), lambda t: t.replace('MODE_1R1T=0', 'MODE_1R1T=1'))
        return lg

    def m_addr(d, lg):
        edit(os.path.join(d, 'reports', 'addr_map.txt'), lambda t: t.replace('0x43C00000', '0x43C10000'))
        return lg

    def m_net(d, lg):
        edit(os.path.join(d, 'reports', 'bd_nets.txt'),
             lambda t: t.replace(' /axi_ad9361_0/clk', '').replace('sys_ps7_FCLK_CLK0: ',
                                                                     'sys_ps7_FCLK_CLK0: /axi_ad9361_0/clk '))
        return lg

    def m_rom(d, lg):
        # C3 Stufe 3: Anker sw_perm3.hex (ilv_tab.hex liest ab Stufe 3 niemand mehr)
        return lg.replace("$readmem data file 'sw_perm3.hex' is read successfully",
                          "could not open $readmem data file 'sw_perm3.hex'")

    def m_ow(d, lg):
        def f(t):
            ls = t.splitlines()
            p = ls[len(ls) // 2].split('\t')
            p[1] = '%.9f' % (float(p[1]) + 1.0)
            ls[len(ls) // 2] = '\t'.join(p)
            return '\n'.join(ls) + '\n'
        edit(os.path.join(d, 'ow_after.txt'), f)
        return lg

    def m_hits(d, lg):
        def f(t):
            return re.sub(r'^(c_gray_s1_r_reg\* \d+ async_reg=)(\d+)', lambda m: m.group(1) + '0', t, flags=re.M)
        edit(os.path.join(d, 'reports', 'cdc_constraint_hits.txt'), f)
        return lg

    def m_bit(d, lg):
        os.remove(os.path.join(d, 'hnap_libresdr.bit'))
        return lg

    def m_clk(d, lg):
        # NG: Soll 6,250 ns (ab Stand M2; M1-Bau 16,276 ns); die Gegenprobe setzt im Bericht 8 ns ein
        edit(os.path.join(d, 'reports', 'impl_timing.rpt'),
             lambda t: re.sub(r'^(rx_clk\s+\{0\.000 )3\.125(\}\s+)6\.250', r'\g<1>4.000\g<2>8.000', t, flags=re.M))
        return lg

    def m_rom_null(d, lg):
        # NG: eine gelesene Tafel (schlitz_g33.hex) zeigt auf eine Datei mit lauter Nullen
        z = os.path.join(d, 'schlitz_g33.hex')
        with open(z, 'w') as f:
            f.write('00000\n' * 17)
        edit(os.path.join(d, 'reports', 'rom_files.txt'),
             lambda t: '\n'.join(z if os.path.basename(l) == 'schlitz_g33.hex' else l for l in t.splitlines()) + '\n')
        return lg

    def m_ng_dsp(d, lg):
        # NG (Stand M2): ein DSP von ng_eq ohne M-Register nach dem Routen
        edit(os.path.join(d, 'reports', 'ng_netz_impl.txt'),
             lambda t: re.sub(r'^(DSP \S+/u_ngs/u_eq/p0_reg A \d+ B \d+ M )1', r'\g<1>0', t, flags=re.M))
        return lg

    def m_ng_ffmem(d, lg):
        # NG (Stand M2): Tafel von ng_rx_ctl als Flipflops aufgeloest (nach der Synthese)
        edit(os.path.join(d, 'reports', 'ng_netz_synth.txt'),
             lambda t: t + 'FFMEM i_system_wrapper/hnap_system_i/hnap_top_0/inst/u_top/u_core/u_rx/u_ngc/'
                           'mess_mem_reg[3][17]\n')
        return lg

    def m_rueckweg_a(d, lg):
        # C2.4: ein Blockspeicher des entfallenen Ringpuffers u_rx/u_rb taucht nach dem Routen wieder auf
        edit(os.path.join(d, 'reports', 'ng_netz_impl.txt'),
             lambda t: t + 'RAMB i_system_wrapper/hnap_system_i/hnap_top_0/inst/u_top/u_core/u_rx/u_rb/mem_reg '
                           'RAMB18E1 DOA_REG 0 DOB_REG 0\n')
        return lg

    def m_version(d, lg):
        # C1: Modulreferenz mit der VERSION des Stands M2; C2.17: beim Stand C2 mit der VERSION des Stands C1
        soll = ap41_check.version_soll()[0]
        alt = '0x00030000' if soll == ap41_check.VERSION_SOLL_C2 else '0x00020000'
        edit(os.path.join(d, 'reports', 'hnap_config.txt'),
             lambda t: t.replace('VERSION=' + soll, 'VERSION=' + alt))
        return lg

    def m_summen(d, lg):
        # C2.17: ein DSP mehr nach dem Routen als die C2-Naht §12 erwartet
        edit(os.path.join(d, 'reports', 'impl_utilization.rpt'),
             lambda t: re.sub(r'^(\| DSPs\s*\|\s*)(\d+)', lambda m: m.group(1) + str(int(m.group(2)) + 1).rjust(
                 len(m.group(2))), t, count=1, flags=re.M))
        return lg

    def m_ton_dsp(d, lg):
        # C2.17: der DSP der Tonerkennung fehlt nach dem Routen (z. B. in LUT aufgelöst)
        edit(os.path.join(d, 'reports', 'ng_netz_impl.txt'),
             lambda t: re.sub(r'^DSP \S+/u_rx/u_ngt/dp_r_reg .*\n', '', t, flags=re.M))
        return lg

    def m_xdc(d, lg):
        return lg + "\nWARNING: [Vivado 12-1008] No clocks found for command 'get_clocks rx_clk'. " \
                    "[/home/kevin/claude-ralph/hnap/fpga/board/constraints/libresdr_hnap.xdc:99]\n"

    if os.path.exists(os.path.join(out, 'reports', 'summary.txt')):
        probe('wns', 'negativer Setup-Slack', 'k1_setup', m_wns)
        probe('whs', 'negativer Hold-Slack', 'k1_hold', m_whs)
        probe('cdc', 'report_cdc mit Critical-Zeile', 'k2_cdc_kritisch', m_cdc)
        probe('cdc_none', 'CDC-Endpunkt ohne Ausnahme', 'k2_cdc_jeder_uebergang_benannt', m_cdc_none)
        probe('ps7', 'PS7 IRQ_F2P_MODE = REVERSE', 'd_ps7', m_ps7)
        probe('ps7_ddr', 'PS7 DDR-Laufzeit verfaelscht', 'd_ps7', m_ps7_ddr)
        probe('ad9361', 'axi_ad9361 MODE_1R1T = 1', 'd_ad9361', m_ad)
        probe('addr', 'hnap_top an falscher Adresse', 'd_adressen', m_addr)
        probe('net', 'IP-Kerntakt an FCLK0 statt l_clk (TZP-Fehler, D07 §3.3)', 'd_netze', m_net)
        probe('rom', 'ROM-Datei nicht gelesen', 'd_rom_dateien', m_rom)
        probe('ow', 'Zeitstempel unter /home/kevin/openwifi veraendert', 'k4_openwifi_unveraendert', m_ow)
        probe('hits', 'Synchronisierstufe ohne ASYNC_REG', 'k2_ausnahmen_treffer', m_hits)
        probe('bit', 'Bitstrom fehlt', 'k1_bitstrom', m_bit)
        probe('clk8', 'rx_clk mit 8 ns statt 6,250 ns', 'k1_rx_clk_periode', m_clk)
        probe('rom_null', 'gelesene ROM-Datei nur aus Nullen', 'd_rom_nicht_null', m_rom_null)
        probe('ng_dsp', 'DSP des NG-Empfangs ohne M-Register', 'd_ng_netz', m_ng_dsp)
        probe('ng_ffmem', 'Speicher des NG-Empfangs als Flipflops', 'd_ng_netz', m_ng_ffmem)
        probe('xdc', 'XDC-Zeile ohne Objekt', 'k2_randbedingungen_treffen', m_xdc)
        probe('version', 'Modulreferenz mit der VERSION des Vorgängerstands (C2: 0x0003_0000, C1: 0x0002_0000)',
              'd_version', m_version)
        if ap41_check.stand_c2():                           # C2.17: nur beim Stand C2
            probe('summen', 'ein DSP mehr als die 53 der C2-Naht §12', 'd_summen', m_summen)
            probe('ton_dsp', 'DSP der Tonerkennung u_rx/u_ngt fehlt nach dem Routen', 'd_ng_netz', m_ton_dsp)
        if ap41_check.rueckweg_a():                         # C2.4: nur beim Stand mit geteilten Rechenwerken
            probe('rueckweg_a', 'Blockspeicher einer mit Rückweg (a) entfallenen Instanz', 'd_ng_netz', m_rueckweg_a)

    # optional: HNAP_DBG = 0
    if a.nodbg:
        out0 = os.path.join(BUILD, 'out_nodbg')
        log0, b0, a0, run0 = vivado_run(out0, 0, 'dbg0')
        meta['vivado_nodbg'] = {'rc': run0[0], 'sekunden': round(run0[1])} if run0 else 'wiederverwendet'
        vlog0 = open(log0, errors='replace').read() if os.path.exists(log0) else None
        r0, d0 = ap41_check.check(out0, b0, a0, '0', vlog0)
        with open(os.path.join(BUILD, 'check_nodbg.json'), 'w') as f:
            json.dump({'items': r0.items, 'data': d0}, f, indent=1, default=str)
        nf0 = len(r0.failed())
        add('N', 'nodbg_lauf', 'informativ: Lauf mit HNAP_DBG = 0 (ARCH §6.7, ap32 OFFEN 5)', nf0 == 0,
            '%d von %d Pruefungen bestanden%s' % (len(r0.items) - nf0, len(r0.items),
                                                  ('; nicht: ' + ', '.join(i['id'] for i in r0.failed()))
                                                  if nf0 else ''), hard=False)

    # 1. HNAP-Baum nachher
    rc, lines = hnap_tree()
    add('K0', 'hnap_quellbaum_unveraendert', 'HNAP4PlutoSDR unveraendert (git status --short leer, vorher/nachher)',
        hnap_before[0] == 0 and rc == 0 and not hnap_before[1] and not lines,
        'rc=%d/%d, Zeilen vorher %d, nachher %d' % (hnap_before[0], rc, len(hnap_before[1]), len(lines)))

    meta['sekunden'] = round(time.time() - t0)
    nf = sum(1 for i in items if i['hart'] and not i['ok'])
    meta['fehlgeschlagen'] = nf
    with open(os.path.join(BUILD, 'summary.json'), 'w') as f:
        json.dump({'meta': meta, 'items': items, 'probes': probes}, f, indent=1, default=str)
    rc, out_, _ = sh([sys.executable, os.path.join(HERE, 'ap41_report.py')])
    print(out_.strip())
    print('AP41_RESULT %s failed=%d of %d (%d s)' % ('PASS' if nf == 0 else 'FAIL', nf,
                                                     sum(1 for i in items if i['hart']), meta['sekunden']))
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
