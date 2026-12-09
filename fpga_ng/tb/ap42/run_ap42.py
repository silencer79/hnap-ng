#!/usr/bin/env python3
"""run_ap42.py - Abnahme AP-42 (scratch/korrektur/KORREKTURPLAN.md "## AP-42"): Stiftebene nach dem TETRA-Stand.

    run_ap42.py [--vorab] [--abnahme]

Startet nie Vivado. Prüfungen (Ergebnisse unter tb/ap42/build/):
  S0  Lint: vier Parameterkopien von board/hnap_board_top.v (build/lint/k<PTT><EXT>/hnap_board_top.v, der Dateiname
      bleibt wegen DECLFILENAME) mit tools/lint.sh -t hnap_board_top <kopie> tb/ap41/stub/hnap_system_wrapper.v,
      dazu tools/lint.sh --tb für tb_ap42_board.v und tb_ap42_defaults.v.
  S1  XDC: board/constraints/libresdr_hnap.xdc gegen TV2/constraints/libresdr_tetra.xdc (nur gelesen).
  S2  Stiftebene: tb_ap42_defaults.v (Vorgaben, ohne Parameterüberschreibung), tb_ap42_board.v in allen vier
      (PTT, PTT_EXT)-Kombinationen, Mutanten B8–B11 (erkannt = nicht alle vier Kombinationen bestehen).
  S3  Bau aktuell: tb/ap41/build/out/quellen.sha256 ('sha256sum -c' von F aus; Dateiliste = aktueller Glob);
      reports/io.rpt über die Spaltenköpfe; reports/summary.txt und impl_utilization.rpt (K2).
      Nachschärfung 2026-11-25: die festen Texte im erzeugten tb/ap41/RESULT.md (Kopf, Lieferumfang, Einordnung
      TIMING-18/HPDR-1/RPBF-3, OFFEN „Zeitreserve“) stimmen mit build/summary.json und den Berichten des Baus.
  S4  Gegenproben: verfälschte Kopien (XDC, io.rpt, hnap_board_top.v, quellen.sha256, tb/ap41/RESULT.md) und eine
      untergeschobene W1-Datei außerhalb der strengen Bereiche lassen die Prüfung scheitern.
  S5  jede Datei unter rtl/ sha256-gleich ihrem Eintrag in scratch/abnahme_konsol/sha_quellen_nach.txt.
  S6  Diff gegen scratch/korrektur/basis/tree: nur die erlaubten Änderungen (Plan AP-42 K10, für ap41_report.py
      ausdrücklich erweitert um die Zeilen der Nachschärfung 2026-11-25, siehe s6_regel).
  S7  find F -path '*/scratch' -prune -o -newer scratch/korrektur/beginn.merker -type f -print.
      s7_streng_w1 (Nachschärfung, immer hart): jede dieser Dateien mit mtime bis zum Ende von W1 für AP-42 (W1_BIS)
      liegt in den Schreibbereichen von AP-42, AP-51, AP-52 oder des Vorgängers AP-56 (Plan K11 im Zeitfenster W1).
      Nachtrag 2026-11-25 (Schlusskonsolidierung): s7_nur_erlaubte lässt zusätzlich den Schreibbereich der
      Schlusskonsolidierung zu (korrekturplan.json, Schlüssel final_writes, Liste files_write, id SCHLUSS) und nennt
      dessen Dateien im Messwert getrennt. Fehlt der Schlüssel, verhält sich S7 wie vorher (Messwert wortgleich).
      s7_streng und s7_streng_w1 sind unverändert und benutzen den Schlussbereich nie. s7_schluss_schutz (hart): kein
      Eintrag liegt unter rtl/ oder board/ oder umfasst sie (leer, "/", ".", absolut, Teil "" / "." / "..", "rtl",
      "b", "RTL/" …); sonst FAIL, und der ganze Schlussbereich wird nicht angewandt. Acht Gegenproben dazu in S4
      (gegenprobe_s7_schluss_*, gegenprobe_s7_ohne_schluss, gegenprobe_s7_selbst_*), rein rechnend auf
      untergeschobenen Listen und Plänen; die zwei „selbst“-Proben laufen durch s7_auswerten (Bedingung und „hart“).
--vorab    vor dem Vivado-Bau: S3 und die Gegenproben, die einen Bau brauchen, nur informativ (AP42_VORAB).
--abnahme  S7 streng nach dem Plan: nur Schreibbereiche von AP-42, AP-51, AP-52 und des Vorgängers AP-56.
           Ohne --abnahme lässt S7 die Schreibbereiche aller Pakete des Korrekturplans zu (Schlussprüfung 3 läuft
           nach W2/W3, dann gibt es auch Dateien von AP-53/AP-54/AP-55); die strenge Liste steht dann als Information.
           Der Schlussbereich final_writes gilt in beiden Modi nur für s7_nur_erlaubte (Nachtrag 2026-11-25).
Fehlt quellen.sha256 oder schlägt 'sha256sum -c' fehl: Meldung 'make -C tb/ap41 all zuerst', Exit != 0.
Exit 0 nur, wenn alle harten Prüfungen bestehen. Letzte Zeile: 'HNAP_TB_RESULT ap42 PASS|FAIL checks=N failed=M secs=S'.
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
F = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(HERE, 'build')
HAUPT = '/home/kevin/claude-ralph/hnap/fpga'              # Steuerdateien des Korrekturplans liegen nur hier
KORR = os.path.join(HAUPT, 'scratch', 'korrektur')
BASIS = os.path.join(KORR, 'basis', 'tree')
MERKER = os.path.join(KORR, 'beginn.merker')
PLANJSON = os.path.join(KORR, 'korrekturplan.json')
SHA_REF = os.path.join(HAUPT, 'scratch', 'abnahme_konsol', 'sha_quellen_nach.txt')
BERICHT4 = os.path.join(HAUPT, 'scratch', 'stufe4', 'bericht_konsolidierung.md')
TV2_CONSTR = '/home/kevin/claude-ralph/tetra-v2/constraints'
TV2_XDC = os.path.join(TV2_CONSTR, 'libresdr_tetra.xdc')
OW_XDC = '/home/kevin/claude-ralph/hnap/refs/openwifi-hw/boards/libresdr/src/system.xdc'

BOARD_TOP = os.path.join(F, 'board', 'hnap_board_top.v')
HNAP_XDC = os.path.join(F, 'board', 'constraints', 'libresdr_hnap.xdc')
STUB = os.path.join(F, 'tb', 'ap41', 'stub', 'hnap_system_wrapper.v')
TB_BOARD = os.path.join(HERE, 'tb_ap42_board.v')
TB_DEF = os.path.join(HERE, 'tb_ap42_defaults.v')
LINT = os.path.join(F, 'tools', 'lint.sh')
AP41_OUT = os.path.join(F, 'tb', 'ap41', 'build', 'out')
AP41_RESULT = os.path.join(F, 'tb', 'ap41', 'RESULT.md')
AP41_SUMMARY = os.path.join(F, 'tb', 'ap41', 'build', 'summary.json')
# Ende von W1 für AP-42 (KORREKTURPLAN „Zusammenfassung“: W1 = AP-42 ∥ AP-51 ∥ AP-52, danach W2 AP-53 ∥ AP-54, W3
# AP-55): letzte Aufzeichnung der unabhängigen Abnahme von AP-42, mtime von
# scratch/abnahme_ap42/logs/mutant_m17.log = 2026-11-25 03:55:46.297 +0100 (Epoche 1795575346.297), aufgerundet.
# Die erste Datei von AP-53/AP-54/AP-55 nach dem Merker hat mtime 04:37:48 (find am 2026-11-25, ap42.md Nachschärfung).
W1_BIS = 1795575347
W1_BELEG = os.path.join(HAUPT, 'scratch', 'abnahme_ap42', 'logs', 'mutant_m17.log')
STRENG_IDS = ['AP-42', 'AP-51', 'AP-52', 'AP-56']
QUELLEN_GLOB = ('board/*.v', 'board/constraints/*.xdc', 'board/scripts/*.tcl', 'rtl/hnap_*.v', 'rtl/rom/*.hex')
LUT_LIMIT_PCT = 70.0                                         # tb/ap41/ap41_check.py (LUT_LIMIT_PCT); bis C4q 60 %, 2026-12-04 von Kevin gelockert
# NG (HNAP-NG, Stand M1, 2026-11-27): Bau-Eingaben aus <hnap>/ng (Liste NG_MODULE wie tb/ap41/run_ap41.py und
# board/scripts/build_hw.tcl). S6 (Diff gegen scratch/korrektur/basis/tree) und S7 (find -newer beginn.merker) sind
# Prozesspruefungen des Korrekturplans AP-42 im eingefrorenen Baum fpga/; sie pruefen den Bau nicht und koennen im
# NG-Baum (board/, tb/ap41/ fuer NG geaendert) nicht bestehen. Im NG-Baum laufen sie deshalb nur als Information
# (hart=False), ebenso die Gegenproben, die nur den S7-Pruefer pruefen (gegenprobe_s7_*). Alles andere bleibt hart.
NG_BAUM = os.path.isdir(os.path.abspath(os.path.join(F, '..', 'ng', 'rtl')))
NG_STAND = None                                              # --ng-stand DIR (s3_quellen), in main gesetzt
sys.path.insert(0, os.path.join(F, 'tb', 'ap41'))
from run_ap41 import NG_MODULE, NG_RTL                       # noqa: E402
# C2.4 (Messbau C1b): NG_RTL = Verzeichnis der NG-Module und Tafeln des Baus (Umgebungsvariable NG_RTL, Vorgabe
# <hnap>/ng/rtl; tb/ap41/run_ap41.py). quellen_glob und die Regel für --ng-stand benutzen es statt des festen ng/rtl.

# Parameterzeilen in board/hnap_board_top.v (Aufgabe 2)
P_CTL0 = 'parameter PTT_GPIO_CTL0 = 0,'
P_EXT = 'parameter PTT_EXT_G15   = 0'

# Mutanten B8–B11 (Aufgabe 15): (id, Beschreibung, alt, neu); alt muss genau einmal vorkommen (wie run_ap41.py:146)
MUTANTS = [
    ('B8', 'dac_sync und dac_sclk vertauscht',
     'assign dac_sync = gpio_o[51];\n    assign dac_sclk = gpio_o[52];',
     'assign dac_sync = gpio_o[52];\n    assign dac_sclk = gpio_o[51];'),
    ('B9', 'dac_din an gpio_o[51] statt [53]', 'assign dac_din  = gpio_o[53];', 'assign dac_din  = gpio_o[51];'),
    ('B10', 'ptt_ext im Zweig "aus" an ptt_o', "assign ptt_ext = 1'b0;", "assign ptt_ext = ptt_o;"),
    ('B11', 'ptt_ext-Zweig an PTT_GPIO_CTL0 statt PTT_EXT_G15', 'if (PTT_EXT_G15 != 0)', 'if (PTT_GPIO_CTL0 != 0)'),
]

# Soll der Stifte (Quellen: TV2/constraints/libresdr_tetra.xdc:139-141, system.xdc:123-125, hz12.md:51,122;
# KORREKTURPLAN AP-42 Aufgabe 6)
SOLL_NEU = {'dac_sync': 'H18', 'dac_sclk': 'F19', 'dac_din': 'F20', 'ptt_ext': 'G15'}
G15_PIN_NAME = 'IO_L19N_T3_VREF_35'                           # scratch/abgleich/hz12.md:122
XDC_KEYS = ('PACKAGE_PIN', 'IOSTANDARD', 'DIFF_TERM', 'PULLTYPE')

items = []


def add(grp, cid, crit, ok, meas, hard=True):
    items.append({'grp': grp, 'id': cid, 'kriterium': crit, 'ok': bool(ok), 'gemessen': meas, 'hart': hard})
    print('%s %s %s %s' % (grp, 'PASS' if ok else ('FAIL' if hard else 'INFO'), cid, meas), flush=True)


def sh(cmd, cwd=None, log=None, timeout=600):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    out = p.stdout.decode(errors='replace')
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, 'w') as f:
            f.write(out)
    return p.returncode, out


def rd(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        return f.read()


def wr(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


# ============================================================================================ S0 Lint
def param_copy(src_text, ptt, ext):
    """Kopie von hnap_board_top.v mit geänderten Parameter-Vorgaben; None, wenn die Zeilen nicht genau einmal stehen."""
    if src_text.count(P_CTL0) != 1 or src_text.count(P_EXT) != 1:
        return None
    return src_text.replace(P_CTL0, 'parameter PTT_GPIO_CTL0 = %d,' % ptt).replace(
        P_EXT, 'parameter PTT_EXT_G15   = %d' % ext)


def lint(cid, args):
    rc, out = sh([LINT] + args, log=os.path.join(BUILD, 'lint', cid + '.log'))
    last = [l for l in out.splitlines() if l.startswith('HNAP_LINT_RESULT')]
    return rc == 0 and bool(last) and last[-1].startswith('HNAP_LINT_RESULT PASS'), \
        (last[-1] if last else out.strip()[-200:]) + ' rc=%d' % rc


def s0():
    src = rd(BOARD_TOP)
    for ptt in (0, 1):
        for ext in (0, 1):
            tag = 'k%d%d' % (ptt, ext)
            t = param_copy(src, ptt, ext)
            if t is None:
                add('S0', 'lint_' + tag, 'Parameterkopie anlegbar', False, 'Parameterzeilen nicht genau einmal')
                continue
            cp = os.path.join(BUILD, 'lint', tag, 'hnap_board_top.v')
            wr(cp, t)
            ok, meas = lint(tag, ['-t', 'hnap_board_top', cp, STUB])
            add('S0', 'lint_' + tag, 'tools/lint.sh für hnap_board_top.v mit PTT_GPIO_CTL0 = %d, PTT_EXT_G15 = %d '
                '(drei Werkzeugstufen)' % (ptt, ext), ok, meas)
    for cid, tb, top in (('lint_tb_ap42_board', TB_BOARD, 'tb_ap42_board'),
                         ('lint_tb_ap42_defaults', TB_DEF, 'tb_ap42_defaults')):
        ok, meas = lint(cid, ['--tb', '-t', top, tb, BOARD_TOP, STUB])
        add('S0', cid, 'tools/lint.sh --tb für %s' % os.path.basename(tb), ok, meas)


# ============================================================================================ S1 XDC
RE_DICT = re.compile(r'^set_property\s+-dict\s+\{([^}]*)\}\s+\[get_ports\s+(\{[^}]*\}|[^\]\s]+)\s*\]')
RE_ONE = re.compile(r'^set_property\s+(\w+)\s+(\S+)\s+\[get_ports\s+(\{[^}]*\}|[^\]\s]+)\s*\]')


def norm(k, v):
    if k == 'DIFF_TERM':
        return {'1': 'TRUE', 'TRUE': 'TRUE', 'true': 'TRUE', '0': 'FALSE', 'FALSE': 'FALSE'}.get(v, v)
    return v


def parse_xdc(path):
    """Je Port die Eigenschaften (alle Schlüssel der -dict-Form bzw. der Einzelform) und die Quellzeilen."""
    ports = {}
    for ln, l in enumerate(rd(path).splitlines(), 1):
        s = l.strip()
        if not s or s.startswith('#'):
            continue
        m = RE_DICT.match(s)
        if m:
            toks = m.group(1).split()
            port = m.group(2).strip('{}').strip()
            d = ports.setdefault(port, {'_lines': []})
            for k, v in zip(toks[0::2], toks[1::2]):
                d[k] = norm(k, v)
            d['_lines'].append(ln)
            continue
        m = RE_ONE.match(s)
        if m:
            port = m.group(3).strip('{}').strip()
            d = ports.setdefault(port, {'_lines': []})
            d[m.group(1)] = norm(m.group(1), m.group(2))
            d['_lines'].append(ln)
    return ports


def board_ports(path):
    """Ports von hnap_board_top ohne PS-Stifte (ddr_*, fixed_io_*), Busse in Einzelbits aufgelöst."""
    t = re.sub(r'//.*', '', rd(path))
    hdr = t.split(');', 1)[0]
    out = set()
    for m in re.finditer(r'\b(input|output|inout)\s+wire\s*(?:\[(\d+):(\d+)\])?\s*(\w+)', hdr):
        name = m.group(4)
        if name.startswith('ddr_') or name.startswith('fixed_io_'):
            continue
        if m.group(2) is None:
            out.add(name)
        else:
            hi, lo = int(m.group(2)), int(m.group(3))
            for i in range(min(hi, lo), max(hi, lo) + 1):
                out.add('%s[%d]' % (name, i))
    return out


def s1(xdc_path, top_path=BOARD_TOP, grp='S1', record=True):
    """Gibt die Liste (id, ok, gemessen) zurück; mit record=True auch als Prüfpunkte."""
    res = []
    h = parse_xdc(xdc_path)
    t = parse_xdc(TV2_XDC)
    common = sorted(set(h) & set(t))
    bad = []
    for p in common:
        for k in XDC_KEYS:
            if h[p].get(k) != t[p].get(k):
                bad.append('%s.%s HNAP %s TV2 %s' % (p, k, h[p].get(k), t[p].get(k)))
    res.append(('s1_gleich_tetra', 'für jeden Port in beiden XDC: PACKAGE_PIN, IOSTANDARD, DIFF_TERM, PULLTYPE gleich',
                bool(common) and not bad, '%d gemeinsame Ports, %d Abweichungen%s' % (
                    len(common), len(bad), (': ' + '; '.join(bad[:6])) if bad else '')))
    only_t = sorted(set(t) - set(h))
    only_h = sorted(set(h) - set(t))
    res.append(('s1_portmengen', 'nur in TETRA: genau iic_scl/iic_sda (dac_* jetzt übernommen); nur in HNAP: genau '
                'ptt_ext', only_t == ['iic_scl', 'iic_sda'] and only_h == ['ptt_ext'],
                'HNAP %d Ports, TV2 %d; nur TV2 %s; nur HNAP %s' % (len(h), len(t), only_t, only_h)))
    meas = []
    ok = True
    for p in ('dac_sync', 'dac_sclk', 'dac_din'):
        d = h.get(p)
        keys = sorted(k for k in (d or {}) if k != '_lines')
        good = d is not None and d.get('PACKAGE_PIN') == SOLL_NEU[p] and d.get('IOSTANDARD') == 'LVCMOS33' \
            and keys == ['IOSTANDARD', 'PACKAGE_PIN']
        ok = ok and good
        meas.append('%s %s %s%s' % (p, d.get('PACKAGE_PIN') if d else '-', d.get('IOSTANDARD') if d else '-',
                                    '' if good else ' (Schlüssel %s)' % keys))
    res.append(('s1_dac', 'dac_sync/dac_sclk/dac_din auf H18/F19/F20, LVCMOS33, ohne DRIVE/SLEW', ok, ', '.join(meas)))
    d = h.get('ptt_ext')
    keys = sorted(k for k in (d or {}) if k != '_lines')
    res.append(('s1_ptt_ext', 'ptt_ext auf G15, LVCMOS33, ohne DRIVE/SLEW',
                d is not None and d.get('PACKAGE_PIN') == 'G15' and d.get('IOSTANDARD') == 'LVCMOS33'
                and keys == ['IOSTANDARD', 'PACKAGE_PIN'],
                'ptt_ext %s %s, Schlüssel %s, Zeilen %s' % (d.get('PACKAGE_PIN') if d else '-',
                                                          d.get('IOSTANDARD') if d else '-', keys,
                                                          d['_lines'] if d else '-')))
    pins = {}
    for p, d in h.items():
        if 'PACKAGE_PIN' in d:
            pins.setdefault(d['PACKAGE_PIN'], []).append(p)
    dup = {k: v for k, v in pins.items() if len(v) > 1}
    multi = [p for p, d in h.items() if len(d['_lines']) > 1]
    res.append(('s1_kein_stift_doppelt', 'kein Stift doppelt belegt, kein Port mit mehreren Zeilen',
                not dup and not multi, '%d Stifte für %d Ports; doppelt %s; Ports mit mehreren Zeilen %s' % (
                    len(pins), len(h), dup or '-', multi or '-')))
    hits = []
    nfiles = 0
    for fn in sorted(os.listdir(TV2_CONSTR)) + [None]:
        path = OW_XDC if fn is None else os.path.join(TV2_CONSTR, fn)
        if not os.path.isfile(path):
            continue
        nfiles += 1
        for ln, l in enumerate(rd(path).splitlines(), 1):
            if re.search(r'\bG15\b', l):
                hits.append('%s:%d' % (path, ln))
    res.append(('s1_g15_frei', 'G15 in keiner Datei unter TV2/constraints/ und nicht in openwifi system.xdc',
                nfiles >= 2 and not hits, '%d Dateien durchsucht, Treffer %s' % (nfiles, hits or 'keine')))
    bp = board_ports(top_path)
    xp = set(p for p, d in h.items() if 'PACKAGE_PIN' in d)
    res.append(('s1_ports_vollstaendig', 'jeder Port von hnap_board_top (ohne ddr_*/fixed_io_*) hat genau eine '
                'XDC-Zeile mit Stift und umgekehrt', bp == xp and bool(bp),
                '%d Port-Bits im Verilog, %d in der XDC; nur Verilog %s; nur XDC %s' % (
                    len(bp), len(xp), sorted(bp - xp) or '-', sorted(xp - bp) or '-')))
    if record:
        for cid, crit, ok_, m in res:
            add(grp, cid, crit, ok_, m)
    return res


# ============================================================================================ S2 Stiftebene
def sim(tb, top, srcs, tag, params=()):
    d = os.path.join(BUILD, 'sim')
    os.makedirs(d, exist_ok=True)
    vvp = os.path.join(d, tag + '.vvp')
    cmd = ['iverilog', '-g2001', '-Wall']
    for k, v in params:
        cmd += ['-P', '%s.%s=%d' % (top, k, v)]
    rc, out = sh(cmd + ['-o', vvp, tb] + list(srcs), log=vvp + '.iverilog.log')
    if rc != 0:
        return False, 'iverilog rc=%d: %s' % (rc, out.strip()[:200])
    rc, out = sh(['vvp', '-n', vvp], log=vvp + '.log')
    m = re.search(r'(AP42_(?:BOARD|DEFAULTS)_RESULT (\w+) .*)', out)
    return rc == 0 and m is not None and m.group(2) == 'PASS', (m.group(1).strip() if m else out.strip()[-200:]) + \
        ' rc=%d' % rc


def board_all(top_path, tag):
    res = []
    for ptt in (0, 1):
        for ext in (0, 1):
            res.append(sim(TB_BOARD, 'tb_ap42_board', [top_path, STUB], '%s_p%d%d' % (tag, ptt, ext),
                           (('PTT', ptt), ('PTT_EXT', ext))))
    return res


def s2():
    ok, meas = sim(TB_DEF, 'tb_ap42_defaults', [BOARD_TOP, STUB], 'defaults')
    add('S2', 's2_defaults', 'tb_ap42_defaults.v ohne Parameterüberschreibung, >= 4000 Durchläufe: gpio_ctl[0] wie '
        'EMIO 40 (Tristate, Regel tb_ap41_board.v:130-138), ptt_ext = 0 bei ptt_o 0 und 1, dac_* = gpio_o[53:51]',
        ok and re.search(r'it=(\d+)', meas) is not None and int(re.search(r'it=(\d+)', meas).group(1)) >= 4000,
        meas)
    for (ptt, ext), (ok, meas) in zip(((0, 0), (0, 1), (1, 0), (1, 1)), board_all(BOARD_TOP, 'board')):
        add('S2', 's2_board_p%d%d' % (ptt, ext), 'tb_ap42_board.v mit PTT = %d, PTT_EXT = %d' % (ptt, ext), ok, meas)
    src = rd(BOARD_TOP)
    for mid, desc, old, new in MUTANTS:
        n = src.count(old)
        if n != 1:
            add('S2', 'mutant_' + mid, 'Mutant %s anwendbar' % mid, False, 'Textstelle %d-mal gefunden' % n)
            continue
        mp = os.path.join(BUILD, 'mut', mid, 'hnap_board_top.v')
        wr(mp, src.replace(old, new))
        res = [x[0] for x in board_all(mp, 'mut_' + mid)]
        add('S2', 'mutant_' + mid, 'Mutant %s wird erkannt (nicht alle vier Kombinationen bestehen): %s' % (mid, desc),
            not all(res), ', '.join('p%d%d %s' % (c[0], c[1], 'besteht' if r else 'scheitert')
                                    for c, r in zip(((0, 0), (0, 1), (1, 0), (1, 1)), res)))


# ============================================================================================ S3 Bau
def parse_io(path):
    """report_io, Tabelle 'IO Assignments by Package Pin': Spalten über die Kopfzeile."""
    hdr = None
    rows = []
    for l in rd(path).splitlines():
        s = l.strip()
        if not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if 'Pin Number' in cells and 'Signal Name' in cells:
            hdr = cells
            continue
        if hdr and len(cells) == len(hdr):
            rows.append(dict(zip(hdr, cells)))
    return hdr, rows


def quellen_glob(root=F):
    # NG: dieselbe Liste wie tb/ap41/run_ap41.py write_quellen: Glob des Bestands sortiert, danach die Module NG_MODULE
    # aus <hnap>/ng/rtl und alle ng/rtl/rom/*.hex (Pfade '../ng/...'), ebenfalls sortiert
    ngr = NG_RTL if root == F else os.path.abspath(os.path.join(root, '..', 'ng', 'rtl'))     # C2.4: NG_RTL
    return sorted(os.path.relpath(q, root) for pat in QUELLEN_GLOB for q in glob.glob(os.path.join(root, pat))) + \
        sorted(os.path.relpath(q, root) for q in [os.path.join(ngr, m + '.v') for m in NG_MODULE] +
               glob.glob(os.path.join(ngr, 'rom', '*.hex')))


def s3_quellen(qpath):
    """(vorhanden_und_aktuell, gemessen), (liste_gleich, gemessen)"""
    if not os.path.exists(qpath):
        return (False, '%s fehlt' % os.path.relpath(qpath, F)), (False, 'Datei fehlt')
    rc, out = sh(['sha256sum', '-c', qpath], cwd=F)
    lines = [l for l in out.splitlines() if l.strip()]
    okl = [l for l in lines if l.endswith(': OK')]
    bad = [l for l in lines if not l.endswith(': OK')]
    # NG: mit --ng-stand DIR (Kopie der gebauten ng/rtl-Module, z. B. Bau Stand M1 ng/tb/m1/build/m1_quellen) gilt
    # eine NG-Datei, deren Arbeitskopie seit dem Bau geaendert wurde, als gebaut, wenn ihre Kopie in DIR (Modul flach,
    # Tafel unter rom/) genau die Pruefsumme aus quellen.sha256 hat. Diese Dateien stehen im Messwert.
    kopie = []
    if NG_STAND and bad:
        soll = {}
        for l in rd(qpath).splitlines():
            if '  ' in l:
                h, p = l.split('  ', 1)
                soll[p] = h
        rest = []
        for l in bad:
            if l.startswith('sha256sum: '):          # Sammelwarnung, keine Datei
                continue
            p = l.rsplit(': ', 1)[0]
            k = os.path.join(NG_STAND, 'rom' if '/rom/' in p else '', os.path.basename(p))
            if p.startswith(os.path.relpath(NG_RTL, F) + '/') and p in soll and os.path.exists(k) \
                    and sha256(k) == soll[p]:                                   # C2.4: war '../ng/rtl/'
                kopie.append(os.path.basename(p))
            else:
                rest.append(l)
        if not rest:
            rc = 0
        bad = rest
    names = []
    for l in rd(qpath).splitlines():
        if l.strip():
            names.append(l.split('  ', 1)[1] if '  ' in l else l)
    g = quellen_glob()
    return (rc == 0 and len(okl) > 0 and not bad,
            'sha256sum -c rc=%d, %d OK, %d nicht OK%s%s' % (rc, len(okl), len(bad),
                                                          (': ' + '; '.join(bad[:3])) if bad else '',
                                                          ('; Arbeitskopie seit dem Bau geändert, gebauter Stand = Kopie '
                                                           'in %s mit der Prüfsumme des Baus: %s' % (NG_STAND,
                                                                                                    ', '.join(kopie)))
                                                          if kopie else '')), \
           (names == g, '%d Einträge, Glob %d; nur Datei %s; nur Glob %s; sortiert %s' % (
               len(names), len(g), sorted(set(names) - set(g)) or '-', sorted(set(g) - set(names)) or '-',
               names == sorted(names)))


def s3_io(io_path, xdc_path=HNAP_XDC):
    """Liste (id, ok, gemessen) aus io.rpt."""
    res = []
    if not os.path.exists(io_path):
        return [('s3_io_spalten', False, 'io.rpt fehlt')]
    hdr, rows = parse_io(io_path)
    need = ('Signal Name', 'Pin Number', 'Pin Name', 'Use', 'IO Standard')
    miss = [c for c in need if not hdr or c not in hdr]
    res.append(('s3_io_spalten', not miss and len(rows) > 0, 'Spalten fehlen %s; %d Zeilen' % (miss or '-',
                                                                                              len(rows))))
    if miss:
        return res
    sig = {}
    for r in rows:
        if r['Signal Name']:
            sig.setdefault(r['Signal Name'], []).append(r)

    def one(name):
        v = sig.get(name, [])
        return v[0] if len(v) == 1 else None

    def fmt(name):
        v = sig.get(name, [])
        return '%s: %s' % (name, '; '.join('%s %s %s %s' % (r['Pin Number'], r['IO Standard'], r['Use'],
                                                              r['Pin Name']) for r in v) or 'fehlt')
    ok = True
    for p in ('dac_sync', 'dac_sclk', 'dac_din'):
        r = one(p)
        ok = ok and r is not None and r['Pin Number'] == SOLL_NEU[p] and r['IO Standard'] == 'LVCMOS33' \
            and r['Use'] == 'OUTPUT'
    res.append(('s3_io_dac', ok, ', '.join(fmt(p) for p in ('dac_sync', 'dac_sclk', 'dac_din'))))
    r = one('ptt_ext')
    res.append(('s3_io_ptt_ext', r is not None and r['Pin Number'] == 'G15' and r['IO Standard'] == 'LVCMOS33'
                and r['Use'] == 'OUTPUT', fmt('ptt_ext')))
    g15 = [x for x in rows if x['Pin Number'] == 'G15']
    res.append(('s3_io_g15_pin_name', len(g15) == 1 and g15[0]['Pin Name'] == G15_PIN_NAME,
                'G15: %s' % ('; '.join('Pin Name %s, Signal %s' % (x['Pin Name'], x['Signal Name'] or '-')
                                       for x in g15) or 'keine Zeile')))
    r = one('gpio_ctl[0]')
    res.append(('s3_io_gpio_ctl0', r is not None and r['Pin Number'] == 'T10' and r['IO Standard'] == 'LVCMOS25'
                and r['Use'] == 'BIDIR', fmt('gpio_ctl[0]')))
    x = parse_xdc(xdc_path)
    bad = []
    n = 0
    for p, d in sorted(x.items()):
        if 'PACKAGE_PIN' not in d:
            continue
        n += 1
        r = one(p)
        if r is None or r['Pin Number'] != d['PACKAGE_PIN'] or r['IO Standard'] != d.get('IOSTANDARD'):
            bad.append('%s soll %s %s ist %s' % (p, d['PACKAGE_PIN'], d.get('IOSTANDARD'), fmt(p)))
    res.append(('s3_io_alle_xdc_ports', n > 0 and not bad, '%d Ports der XDC, auf ihrem Stift mit ihrer IO-Norm %d%s' % (
        n, n - len(bad), ('; abweichend: ' + '; '.join(bad[:4])) if bad else '')))
    return res


RE_T18 = re.compile(r'^TIMING-18#\d+ .*\n.*\nAn? (?:input|output) delay is missing on (\S+) relative to', re.M)
AP41_RES_IDS = ('s3_ap41_kopf', 's3_ap41_lieferumfang', 's3_ap41_methodik', 's3_ap41_zeitreserve')


def de_ns(v):
    return ('%+.3f ns' % float(v)).replace('.', ',')


def ap41_result(res_path, rep=None, sj=AP41_SUMMARY):
    """Nachschärfung 2026-11-25 (Abnahmebefund 3): feste Texte im erzeugten tb/ap41/RESULT.md gegen den Lauf
    (build/summary.json) und die Berichte des Baus. Liste (id, ok, gemessen)."""
    rep = rep or os.path.join(AP41_OUT, 'reports')
    if not os.path.exists(res_path):
        return [(c, False, 'tb/ap41/RESULT.md fehlt') for c in AP41_RES_IDS]
    t = rd(res_path)
    res = []
    # Kopf: Make-Ziel des Laufs wie tb/ap41/Makefile (nodbg = --reuse --nodbg, recheck = --reuse, all = Bau)
    try:
        meta = json.load(open(sj))['meta']
        soll = 'nodbg' if meta.get('nodbg') else ('recheck' if meta.get('reuse') else 'all')
    except (OSError, ValueError, KeyError):
        meta, soll = {}, None
    m = re.search(r'aus dem Lauf `make -C tb/ap41 (\w+)` vom (\d{4}-\d\d-\d\d \d\d:\d\d)', t)
    wdh = re.findall(r'`make -C tb/ap41 (\w+)` auf diesem Bau wiederholt', t)
    wv = isinstance(meta.get('vivado'), dict) and bool(meta['vivado'].get('wiederverwendet'))
    ok = soll is not None and m is not None and m.group(1) == soll and m.group(2) == meta.get('start') and \
        wdh == ([soll] if wv else [])
    res.append(('s3_ap41_kopf', ok, 'Kopf: Lauf %s vom %s, „wiederholt mit“ %s; build/summary.json: Ziel %s, Start %s, '
                'Vivado wiederverwendet %s' % (m.group(1) if m else '-', m.group(2) if m else '-', wdh or '-', soll,
                                               meta.get('start'), wv)))
    # Lieferumfang: nach AP-42 nicht mehr „Keine Datei eines anderen Pakets geändert“; jede von AP-42 geänderte
    # Datei unter board/ und tb/ap41/ (S6_DATEIEN, verschieden von der Basis) ist genannt, dazu ap42.md
    lief = next((l for l in t.splitlines() if l.startswith('Lieferumfang:')), '')
    geaendert = [r for r in S6_DATEIEN if os.path.exists(os.path.join(BASIS, r)) and os.path.exists(os.path.join(F, r))
                 and sha256(os.path.join(BASIS, r)) != sha256(os.path.join(F, r))]
    alt = 'Keine Datei eines anderen Pakets geändert' in lief
    fehlt = [os.path.basename(r) for r in geaendert if os.path.basename(r) not in lief]
    ok = bool(lief) and not alt and (not geaendert or ('AP-42' in lief and 'docs/abweichungen/ap42.md' in lief
                                                       and not fehlt))
    res.append(('s3_ap41_lieferumfang', ok, 'Lieferumfang-Absatz %s; „Keine Datei eines anderen Pakets geändert“ %s; '
                'von AP-42 geändert %d Dateien, im Absatz fehlen %s; AP-42/ap42.md genannt %s' % (
                    'vorhanden' if lief else 'fehlt', 'steht' if alt else 'steht nicht', len(geaendert), fehlt or '-',
                    'AP-42' in lief and 'docs/abweichungen/ap42.md' in lief)))
    # Methodik: TIMING-18-Stifte und -Zahl wie methodology.rpt; „ohne diese Regeln“ nur, wenn HPDR-1/RPBF-3 fehlen
    mp, dp = os.path.join(rep, 'methodology.rpt'), os.path.join(rep, 'drc.rpt')
    meth = rd(mp) if os.path.exists(mp) else ''
    drc = rd(dp) if os.path.exists(dp) else ''
    bits = RE_T18.findall(meth)
    n_tab = re.search(r'^\|\s*TIMING-18\s*\|[^|]*\|[^|]*\|\s*(\d+)\s*\|', meth, re.M)
    st_ist = sorted(set(re.sub(r'\[\d+\]$', '', b) for b in bits))
    ein = next((l for l in t.splitlines() if l.startswith('Einordnung:')), '')
    mt = re.search(r'TIMING-18 (.*?) ohne Ein-/Ausgangsverzögerung', ein)
    st_txt = sorted(set(re.sub(r'\[[^\]]*\]$', '', x) for x in re.findall(r'`([^`]+)`', mt.group(1))) -
                    {'methodology.rpt'}) if mt else []
    zahl = re.search(r'× (\d+)', mt.group(1)) if mt else None
    regeln = sorted(r for r in ('HPDR-1', 'RPBF-3') if re.search(r'^\|\s*%s\s*\|' % r, meth + '\n' + drc, re.M))
    ohne = 'ohne diese Regeln' in ein
    ok = bool(meth) and bool(bits) and n_tab is not None and int(n_tab.group(1)) == len(bits) and \
        zahl is not None and int(zahl.group(1)) == len(bits) and st_txt == st_ist and not (ohne and regeln)
    res.append(('s3_ap41_methodik', ok, 'TIMING-18 im Bericht %d (Tabelle %s) an %s; im RESULT × %s an %s; '
                '„ohne diese Regeln“ %s, HPDR-1/RPBF-3 im Bericht %s' % (
                    len(bits), n_tab.group(1) if n_tab else '-', st_ist, zahl.group(1) if zahl else '-', st_txt,
                    ohne, regeln or 'keine')))
    # OFFEN „Zeitreserve klein“: genau WNS clk_fpga_0, WNS rx_clk und WHS aus summary.txt; §2 „Gesamt“ = wns/whs
    sp = os.path.join(rep, 'summary.txt')
    s = parse_summary(sp) if os.path.exists(sp) else {}
    try:
        soll_z = [de_ns(s['wns_clk_fpga_0']), de_ns(s['wns_rx_clk']), de_ns(s['whs'])]
    except (KeyError, ValueError):
        soll_z = None
    mz = re.search(r'\*\*Zeitreserve klein:\*\* (.*?) \(§2[,)]', t)
    ist_z = re.findall(r'[+−-]\d+,\d+ ns', mz.group(1)) if mz else None
    mg = re.search(r'^Gesamt: WNS (-?[0-9.]+) ns .*?WHS (-?[0-9.]+) ns', t, re.M)
    g_ok = mg is not None and fnum(s.get('wns')) == float(mg.group(1)) and fnum(s.get('whs')) == float(mg.group(2))
    ok = soll_z is not None and ist_z == soll_z and g_ok
    res.append(('s3_ap41_zeitreserve', ok, 'OFFEN „Zeitreserve“ %s, soll aus summary.txt %s; §2 Gesamt WNS/WHS %s, '
                'summary.txt %s/%s' % (ist_z if ist_z is not None else 'fehlt', soll_z,
                                       '%s/%s' % mg.groups() if mg else 'fehlt', s.get('wns'), s.get('whs'))))
    return res


def parse_summary(path):
    d = {}
    for l in rd(path).splitlines():
        if '=' in l:
            k, v = l.split('=', 1)
            d[k.strip()] = v.strip()
    return d


def parse_util(path):
    out = {}
    for l in rd(path).splitlines():
        m = re.match(r'^\|\s*(Slice LUTs\*?|Slice Registers\*?|DSPs|Block RAM Tile|Bonded IOB)\s*\|\s*([0-9.]+)\s*\|'
                     r'\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([<0-9.]+)\s*\|', l)
        if m:
            name = m.group(1).rstrip('*')
            if name not in out:
                out[name] = {'used': float(m.group(2)), 'avail': float(m.group(5)), 'pct': float(m.group(6).lstrip('<'))}
    return out


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def s3(hard):
    q = os.path.join(AP41_OUT, 'quellen.sha256')
    (ok1, m1), (ok2, m2) = s3_quellen(q)
    add('S3', 's3_quellen_aktuell', "'sha256sum -c tb/ap41/build/out/quellen.sha256' von F aus besteht (Bau aktuell)",
        ok1, m1, hard)
    add('S3', 's3_quellen_liste', 'Dateiliste in quellen.sha256 = aktueller Glob (%s)' % ', '.join(QUELLEN_GLOB),
        ok2, m2, hard)
    for cid, ok, meas in s3_io(os.path.join(AP41_OUT, 'reports', 'io.rpt')):
        add('S3', cid, {'s3_io_spalten': 'io.rpt mit den Spalten Signal Name, Pin Number, Pin Name, Use, IO Standard',
                        's3_io_dac': 'dac_sync/dac_sclk/dac_din auf H18/F19/F20, LVCMOS33, OUTPUT',
                        's3_io_ptt_ext': 'ptt_ext auf G15, LVCMOS33, OUTPUT',
                        's3_io_g15_pin_name': 'Pin Name von G15 = IO_L19N_T3_VREF_35 (hz12.md:122)',
                        's3_io_gpio_ctl0': 'gpio_ctl[0] auf T10, LVCMOS25, BIDIR',
                        's3_io_alle_xdc_ports': 'jeder Port aus libresdr_hnap.xdc auf seinem Stift (und mit seiner '
                                                'IO-Norm)'}[cid], ok, meas, hard)
    sp = os.path.join(AP41_OUT, 'reports', 'summary.txt')
    s = parse_summary(sp) if os.path.exists(sp) else {}
    wns, whs = fnum(s.get('wns')), fnum(s.get('whs'))
    add('S3', 'k2_summary', 'summary.txt: result=bit_ok, wns >= 0, whs >= 0, fail_setup=0, fail_hold=0, '
        'part=xc7z020clg400-1', s.get('result') == 'bit_ok' and wns is not None and wns >= 0 and whs is not None
        and whs >= 0 and s.get('fail_setup') == '0' and s.get('fail_hold') == '0'
        and s.get('part') == 'xc7z020clg400-1',
        ' '.join('%s=%s' % (k, s.get(k)) for k in ('result', 'wns', 'whs', 'fail_setup', 'fail_hold', 'part'))
        if s else 'summary.txt fehlt', hard)
    up = os.path.join(AP41_OUT, 'reports', 'impl_utilization.rpt')
    u = parse_util(up) if os.path.exists(up) else {}
    lut = u.get('Slice LUTs')
    add('S3', 'k2_lut_anteil', 'LUT-Anteil <= %.0f %% (LUT_LIMIT_PCT, tb/ap41/ap41_check.py:35)' % LUT_LIMIT_PCT,
        lut is not None and lut['pct'] <= LUT_LIMIT_PCT,
        'Slice LUTs %d von %d = %.2f %%' % (lut['used'], lut['avail'], lut['pct']) if lut else 'impl_utilization.rpt '
        'fehlt', hard)
    for cid, ok, meas in ap41_result(AP41_RESULT):
        add('S3', cid, {'s3_ap41_kopf': 'tb/ap41/RESULT.md, Kopf: Make-Ziel und Start wie tb/ap41/build/summary.json '
                                        '(nodbg / recheck = --reuse / all)',
                        's3_ap41_lieferumfang': 'tb/ap41/RESULT.md, Lieferumfang: nicht „Keine Datei eines anderen '
                                                'Pakets geändert“; die von AP-42 geänderten Dateien und ap42.md genannt',
                        's3_ap41_methodik': 'tb/ap41/RESULT.md, Einordnung: TIMING-18-Zahl und -Stifte = '
                                            'methodology.rpt; „ohne diese Regeln“ nur ohne HPDR-1/RPBF-3',
                        's3_ap41_zeitreserve': 'tb/ap41/RESULT.md, OFFEN „Zeitreserve“ = WNS clk_fpga_0/rx_clk und WHS '
                                               'aus summary.txt; §2 Gesamt = wns/whs'}[cid], ok, meas, hard)
    return ok1, s, u


# ============================================================================================ S5 rtl/
def s5():
    ref = {}
    for l in rd(SHA_REF).splitlines():
        if '  ' in l:
            h, p = l.split('  ', 1)
            ref[p] = h
    rref = {p: h for p, h in ref.items() if p.startswith('./rtl/')}
    if NG_BAUM:
        # NG: die Bezugsliste (aufgenommen im Baum fpga/) enthaelt 36 Vivado-Zwischendateien unter rtl/rom/.Xil/; der
        # NG-Baum wurde ohne sie kopiert. .Xil ist keine Quelle - auf beiden Seiten ausgenommen.
        rref = {p: h for p, h in rref.items() if '/.Xil/' not in p}
    cur = {}
    for root, dirs, files in os.walk(os.path.join(F, 'rtl')):
        dirs[:] = sorted(d for d in dirs if d != 'build' and not (NG_BAUM and d == '.Xil'))
        for n in files:
            p = os.path.join(root, n)
            cur['./' + os.path.relpath(p, F)] = sha256(p)
    diff = sorted(p for p in set(rref) | set(cur) if rref.get(p) != cur.get(p))
    add('S5', 's5_rtl_unveraendert', 'jede Datei unter rtl/ sha256-gleich ihrem Eintrag in '
        'scratch/abnahme_konsol/sha_quellen_nach.txt (und keine neue/entfernte)', len(rref) > 0 and not diff,
        '%d Einträge in der Bezugsliste, %d Dateien unter rtl/, abweichend %d%s' % (
            len(rref), len(cur), len(diff), (': ' + ', '.join(diff[:5])) if diff else ''))


# ============================================================================================ S6 Diff
def diff_lines(old, new):
    """(entfernt: [(nr_alt, text)], hinzu: [(nr_neu, text)]) nach GNU diff (minimale Differenz)."""
    rc, out = sh(['diff', '--unchanged-line-format=', '--old-line-format=-%dn %L', '--new-line-format=+%dn %L',
                  old, new])
    if rc not in (0, 1):
        raise RuntimeError('diff rc=%d: %s' % (rc, out[:200]))
    rem, add_ = [], []
    for l in out.splitlines():
        m = re.match(r'^([-+])(\d+) (.*)$', l)
        if m:
            (rem if m.group(1) == '-' else add_).append((int(m.group(2)), m.group(3)))
    return rem, add_


S6_DATEIEN = ['board/hnap_board_top.v', 'board/constraints/libresdr_hnap.xdc', 'board/hnap_top_bd.v',
              'board/scripts/create_bd.tcl', 'board/scripts/build_hw.tcl', 'tb/ap41/tb_ap41_board.v',
              'tb/ap41/run_ap41.py', 'tb/ap41/ap41_report.py']
XDC_NEU = ['set_property -dict {PACKAGE_PIN H18 IOSTANDARD LVCMOS33} [get_ports dac_sync]',
           'set_property -dict {PACKAGE_PIN F19 IOSTANDARD LVCMOS33} [get_ports dac_sclk]',
           'set_property -dict {PACKAGE_PIN F20 IOSTANDARD LVCMOS33} [get_ports dac_din]',
           'set_property -dict {PACKAGE_PIN G15 IOSTANDARD LVCMOS33} [get_ports ptt_ext]']


def s6_regel(rel, rem, add_, old_lines, new_text):
    """(ok, gemessen) je Datei nach KORREKTURPLAN AP-42 K10 (S6)."""
    rn = [n for n, _ in rem]
    an = [n for n, _ in add_]

    def com(lines, mark):
        return all(t.lstrip().startswith(mark) for _, t in lines)
    if rel == 'board/hnap_board_top.v':
        erlaubt = {26, 80, 121} | set(range(10, 22)) | {119, 120}
        kom = [(n, t) for n, t in rem if n in set(range(10, 22)) | {119, 120}]
        ok = set(rn) <= erlaubt and com(kom, '//') and 26 in rn and 80 in rn and 121 in rn
        return ok, 'entfernt %s (erlaubt 26, 80, 121, Kommentare 10-21, 119-120); hinzu %d Zeilen' % (rn, len(an))
    if rel == 'board/constraints/libresdr_hnap.xdc':
        neu_sp = [t for _, t in add_ if not t.lstrip().startswith('#')]
        ok = set(rn) <= {5, 6, 7, 41} and com(rem, '#') and sorted(neu_sp) == sorted(XDC_NEU)
        return ok, 'entfernt %s (erlaubt Kommentare 5-7, 41); hinzu %d Kommentarzeilen und %d andere: %s' % (
            rn, len(add_) - len(neu_sp), len(neu_sp), 'genau die vier set_property-Zeilen' if sorted(neu_sp) ==
            sorted(XDC_NEU) else neu_sp)
    if rel == 'board/hnap_top_bd.v':
        ok = rn == [14] and len(add_) == 1 and com(rem, '//') and com(add_, '//')
        return ok, 'entfernt %s, hinzu %s; alt/neu Kommentar: %s/%s' % (rn, an, com(rem, '//'), com(add_, '//'))
    if rel == 'board/scripts/create_bd.tcl':
        ziel = old_lines.index('set ps7_cfg {\n') + 1 if 'set ps7_cfg {\n' in old_lines else None
        lage = bool(an) and an == list(range(an[0], an[0] + len(an))) and ziel is not None and an[0] == ziel
        ok = not rem and bool(add_) and com(add_, '#') and lage
        return ok, 'entfernt %s; hinzu %d Zeilen (neue Nr. %s), alle mit #: %s; direkt vor "set ps7_cfg {" ' \
                   '(alte Zeile %s): %s' % (rn, len(an), an, com(add_, '#'), ziel, lage)
    if rel == 'board/scripts/build_hw.tcl':
        rest = [t for _, t in add_ if t != 'report_io -file $RPT_DIR/io.rpt']
        ok = rn == [9] and len(add_) == 2 and len(rest) == 1 and rest[0].startswith('#') and \
            'report_io -file $RPT_DIR/io.rpt' in [t for _, t in add_]
        return ok, 'entfernt %s; hinzu %d: Ersatz von Zeile 9 (%s) und report_io: %s' % (
            rn, len(add_), 'Kommentar' if rest and rest[0].startswith('#') else rest,
            'report_io -file $RPT_DIR/io.rpt' in [t for _, t in add_])
    if rel == 'tb/ap41/tb_ap41_board.v':
        block = ''.join(old_lines[128:164])
        ok = set(rn) <= {56, 12, 13} and com([(n, t) for n, t in rem if n in (12, 13)], '//') and block in new_text
        return ok, 'entfernt %s (erlaubt 56, Kommentare 12-13); hinzu %s; Prüfbedingungen 129-164 (%d Zeilen) ' \
                   'unverändert im neuen Text: %s' % (rn, an, len(old_lines[128:164]), block in new_text)
    if rel == 'tb/ap41/run_ap41.py':
        return not rem, 'entfernt %s; hinzu %d Zeilen (%s)' % (rn, len(an), an)
    if rel == 'tb/ap41/ap41_report.py':
        # Plan K10: 330-334 und 378-384. Ausdrücklich erweitert in der Nachschärfung 2026-11-25 (Abnahmebefund 3,
        # docs/abweichungen/ap42.md „Nachschärfung 2026-11-25“), je Zeile der Basis mit Grund:
        #   87, 88  Kopf: bei --reuse stand „wiederholt mit make -C tb/ap41 nodbg“ auch ohne --nodbg
        #   94      Kopf: Make-Ziel recheck (= run_ap41.py --reuse, tb/ap41/Makefile) statt „all“
        #   105     Lieferumfang: „Keine Datei eines anderen Pakets geändert.“ ist nach AP-42 falsch
        #   394     OFFEN 6: feste Zeitreserve des Baus vor AP-42 (+0,25/+0,014 ns) statt summary.txt
        # Die alten Texte dürfen nicht mehr im neuen Text stehen.
        plan_z = set(range(330, 335)) | set(range(378, 385))
        nach_z = {87, 88, 94, 105, 394}
        alt = [s for s in ('Keine Datei eines anderen Pakets geändert', 'je rund +0,25 ns, WHS +0,014 ns',
                           "`gpio_ctl`-Stifte ohne Ein-/Ausgangsverzögerung",
                           'die Prüfung wurde danach mit `make -C tb/ap41 nodbg` auf diesem Bau')
               if s in new_text]
        ok = set(rn) <= plan_z | nach_z and not alt
        return ok, 'entfernt %s (erlaubt 330-334, 378-384; Nachschärfung 87, 88, 94, 105, 394); hinzu %d Zeilen; ' \
                   'alte feste Texte noch vorhanden: %s' % (rn, len(an), alt or 'keine')
    return False, 'keine Regel'


def tree_files(root, sub):
    out = set()
    for r, dirs, files in os.walk(os.path.join(root, sub)):
        dirs[:] = [d for d in dirs if d not in ('build', '__pycache__')]
        for n in files:
            out.add(os.path.relpath(os.path.join(r, n), root))
    return out


def s6():
    for rel in S6_DATEIEN:
        old, new = os.path.join(BASIS, rel), os.path.join(F, rel)
        if not os.path.exists(old) or not os.path.exists(new):
            add('S6', 's6_' + os.path.basename(rel), 'Diff gegen basis/tree: %s' % rel, False, 'Datei fehlt')
            continue
        rem, add_ = diff_lines(old, new)
        with open(old, encoding='utf-8', errors='replace') as f:
            old_lines = f.readlines()
        ok, meas = s6_regel(rel, rem, add_, old_lines, rd(new))
        add('S6', 's6_' + os.path.basename(rel), 'Diff gegen basis/tree nur mit erlaubten Änderungen: %s' % rel,
            ok and bool(rem or add_), meas)
    # alle anderen Dateien unter board/ und tb/ap41/ (ohne build/, __pycache__/, RESULT.md) bytegleich der Basis
    andere = []
    menge = set()
    for sub in ('board', os.path.join('tb', 'ap41')):
        a, b = tree_files(BASIS, sub), tree_files(F, sub)
        menge |= a | b
        for rel in sorted(a ^ b):
            andere.append('%s nur in %s' % (rel, 'Basis' if rel in a else 'F'))
        for rel in sorted(a & b):
            if rel in S6_DATEIEN or rel == os.path.join('tb', 'ap41', 'RESULT.md'):
                continue
            if sha256(os.path.join(BASIS, rel)) != sha256(os.path.join(F, rel)):
                andere.append('%s verschieden' % rel)
    add('S6', 's6_sonst_unveraendert', 'übrige Dateien unter board/ und tb/ap41/ (ohne build/, __pycache__/, '
        'RESULT.md) bytegleich basis/tree', not andere, '%d Dateien verglichen; abweichend %s' % (
            len(menge), andere or 'keine'))


# ============================================================================================ S7 find -newer
def bereich(rel, entries):
    for e in entries:
        if (e.endswith('/') and rel.startswith(e)) or rel == e:
            return True
    return False


# Nachtrag 2026-11-25 (Schlusskonsolidierung): Schreibbereich final_writes aus korrekturplan.json (id SCHLUSS,
# KORREKTURPLAN.md „Nachtrag 2026-11-25“). Er gilt nur für s7_nur_erlaubte; s7_streng und s7_streng_w1 benutzen ihn
# nie. Kein Eintrag darf unter diesen Wurzeln liegen oder sie umfassen (s7_schluss_schutz), sonst gilt er gar nicht.
SCHLUSS_VERBOTEN = ('rtl', 'board')
# Schlussbereich der Gegenproben, nur falls der Plan keinen gültigen hat (Wortlaut des Nachtrags); sonst prüfen die
# Gegenproben genau den Schlussbereich, den s7 angewandt hat.
SCHLUSS_GP = ['docs/ARCHITEKTUR.md', 'docs/IMPLEMENTIERUNGSPLAN.md', 'docs/07_libresdr_plattform.md',
              'docs/11_abgleich_tetrav2_libresdr.md', 'UEBERGABE.md', 'BERICHT.md', 'tb/ap01/check_roms.py',
              'tb/ap01/RESULT.md', 'tb/ap01/build/', 'docs/abweichungen/ap01.md', 'tb/ap31/build/']
# Gegenprobe (a) und gegenprobe_s7_selbst_fremd: außerhalb aller Bereiche, auch knapp daneben (Präfix ohne „/“:
# tb/ap010/, tb/ap01/buildx/, *.bak, *.orig; tb/ap31/ außerhalb von tb/ap31/build/; tb/ap01/ außerhalb der drei
# Einträge), andere Schreibweise (Docs/, uebergabe.md, BERICHT.MD, tb/AP01/, TB/, result.md) und weitere Wurzeln (sw/,
# tools/, model/). Eine Erweiterung des angewandten Bereichs um einen Pfad, der keine dieser Dateien trifft, erkennt
# erst gegenprobe_s7_selbst_fremd (angewandter Bereich = final_writes des Plans).
SCHLUSS_AUSSEN = ['rtl/hnap_core.v', 'board/neu.v', 'model/x.py', 'tb/ap99/x.txt', 'docs/abweichungen/ap02.md',
                  'tb/ap31/x.txt', 'tb/ap010/x.txt', 'docs/ARCHITEKTUR.md.bak', 'UEBERGABE.md.orig', 'sw/x.c',
                  'tools/x.sh', 'Docs/ARCHITEKTUR.md', 'docs/architektur.md', 'uebergabe.md', 'BERICHT.MD',
                  'tb/AP01/build/x.txt', 'TB/ap31/build/x.txt', 'tb/ap01/result.md', 'tb/ap01/x.txt',
                  'tb/ap01/check_roms.py.bak', 'tb/ap01/buildx/y.txt']
# Gegenprobe (c): je ein unzulässiger Eintrag zusätzlich zu einem gültigen Schlussbereich
SCHLUSS_SCHLECHT = ['', '/', '.', './', 'rtl', 'rtl/', 'rtl/hnap_core.v', 'RTL/', 'r', 'board', 'board/',
                    'board/constraints/', 'boa', '/home/kevin/claude-ralph/hnap/fpga/rtl/', '../fpga/board/',
                    'docs/../rtl/', 'tb/ap01/../../board/', './rtl/', 'docs//', 'tb//ap01/', None]


def schluss_eintrag_fehler(e):
    """Grund, aus dem ein Eintrag von final_writes.files_write unzulässig ist, sonst None. Unzulässig: kein Text, leer,
    absolut, nicht in Normalform (ein Teil leer, "." oder ".."), unter rtl/ oder board/ (Groß-/Kleinschreibung egal)
    oder ein Anfang von "rtl/" bzw. "board/" ("r", "rtl", "boa" …: umfasst sie bei jeder Präfixdeutung)."""
    if not isinstance(e, str):
        return 'kein Text'
    if e == '':
        return 'leer (umfasst F)'
    if e.startswith('/') or os.path.isabs(e) or '\\' in e or '\0' in e:
        return 'absolut oder unzulässiges Zeichen'
    teile = (e[:-1] if e.endswith('/') else e).split('/')
    if any(t in ('', '.', '..') for t in teile):
        return 'nicht in Normalform (Teil leer, "." oder "..")'
    for v in SCHLUSS_VERBOTEN:
        if teile[0].lower() == v:
            return 'unter %s/' % v
        if (v + '/').startswith(e.lower()):
            return 'umfasst %s/' % v
    return None


def s7_bereiche(plan):
    """korrekturplan.json -> (fw: files_write je Paket, schluss: angewandter Schlussbereich oder [], schutz_ok,
    gemessen). Ohne Schlüssel final_writes: schluss = [] und S7 wie vor dem Nachtrag. Ist ein Eintrag unzulässig oder
    final_writes ohne Liste files_write: schutz_ok = False und schluss = [] (der ganze Bereich gilt nicht)."""
    fw = {p['id']: p['files_write'] for p in plan['packages']}
    if 'final_writes' not in plan:
        return fw, [], True, 'Schlüssel final_writes fehlt im Plan: kein Schlussbereich, S7 wie vor dem Nachtrag'
    fwr = plan['final_writes']
    liste = fwr.get('files_write') if isinstance(fwr, dict) else None
    if not isinstance(liste, list):
        return fw, [], False, 'final_writes ohne Liste files_write (%s): Schlussbereich nicht angewandt' % \
            type(liste).__name__
    schlecht = [(e, g) for e, g in ((e, schluss_eintrag_fehler(e)) for e in liste) if g]
    if schlecht:
        return fw, [], False, 'final_writes %s: %d von %d Einträgen unzulässig: %s; Schlussbereich nicht angewandt' % (
            fwr.get('id'), len(schlecht), len(liste), '; '.join('%r %s' % x for x in schlecht))
    return fw, list(liste), True, 'final_writes %s: %d Einträge [%s], keiner unter rtl/ oder board/, keiner umfasst ' \
        'sie' % (fwr.get('id'), len(liste), ', '.join('%s' % e for e in liste))


def s7_teile(files, fw, schluss):
    """[rel] -> (eigen, je, fremd_streng, fremd_alle, im_schluss). Der Schlussbereich nimmt Dateien nur aus fremd_alle
    (s7_nur_erlaubte), nie aus fremd_streng (s7_streng); bis zum Nachtrag stand diese Schleife wörtlich in s7."""
    strict_ids = ['AP-42', 'AP-51', 'AP-52', 'AP-56']
    eigen = [f for f in files if bereich(f, fw['AP-42'])]
    je = {}
    fremd_streng, fremd_alle, im_schluss = [], [], []
    for f in files:
        if bereich(f, fw['AP-42']):
            continue
        ids = [i for i in fw if i != 'AP-42' and bereich(f, fw[i])]
        for i in ids:
            je[i] = je.get(i, 0) + 1
        if not any(i in strict_ids for i in ids):
            fremd_streng.append(f)
        if not ids:
            if bereich(f, schluss):
                im_schluss.append(f)
            else:
                fremd_alle.append(f)
    return eigen, je, fremd_streng, fremd_alle, im_schluss


def s7(streng):
    plan = json.load(open(PLANJSON))
    if NG_BAUM:
        # NG: kein find ueber den ganzen Baum (Rechnerregeln: kein find ueber fpga_ng/tb mit seinen Bauordnern); S7 ist
        # im NG-Baum ohnehin nur Information, die Pruefung laeuft auf einer leeren Liste
        rc, out = 0, ''
    else:
        rc, out = sh(['find', F, '-path', '*/scratch', '-prune', '-o', '-newer', MERKER, '-type', 'f', '-print'])
    return s7_auswerten(streng, plan, rc, out)


def s7_auswerten(streng, plan, rc, out):
    """S7 auf einem Plan und einer find-Ausgabe (rc, out): trägt s7_schluss_schutz, s7_nur_erlaubte, s7_streng und
    s7_streng_w1 ein. Seit der Nacharbeit zum Nachtrag 2026-11-25 von s7 getrennt (Zeilen wortgleich), damit
    s4_s7_selbst genau diese Bedingungen und „hart“ auf untergeschobenen Eingaben prüft."""
    fw, schluss, schutz_ok, schutz_meas = s7_bereiche(plan)
    files = sorted(os.path.relpath(l, F) for l in out.splitlines() if l.strip())
    eigen, je, fremd_streng, fremd_alle, im_schluss = s7_teile(files, fw, schluss)
    erzeugt = [f for f in eigen if f.startswith('tb/ap42/build/') or f.startswith('tb/ap41/build/')]
    quellen = [f for f in eigen if f not in erzeugt]
    if 'final_writes' not in plan:
        schl = ''                                  # Messwert wortgleich wie vor dem Nachtrag
    elif not schutz_ok:
        schl = '; Schlussbereich final_writes abgelehnt (s7_schluss_schutz), nicht angewandt'
    else:
        s_erz = [f for f in im_schluss if '/build/' in '/' + f]
        schl = '; Schlussbereich %s (final_writes, Nachtrag 2026-11-25): %d Dateien, davon Quellen/Dokumente [%s] ' \
               'und %d Erzeugnisse unter build/; je Eintrag %s' % (
                   plan['final_writes'].get('id'), len(im_schluss), ', '.join(f for f in im_schluss if f not in s_erz),
                   len(s_erz), ', '.join('%s %d' % (e, sum(1 for f in im_schluss if bereich(f, [e]))) for e in schluss))
    meas = 'find rc=%d, %d Dateien; AP-42 (gefiltert): %d, davon Quellen/Skripte/Protokolle [%s] und %d Erzeugnisse ' \
           'unter tb/ap41/build/ bzw. tb/ap42/build/; andere Pakete %s%s; außerhalb aller Bereiche %s; außerhalb ' \
           'AP-42/51/52/56 %s' % (rc, len(files), len(eigen), ', '.join(quellen), len(erzeugt),
                                  ', '.join('%s %d' % kv for kv in sorted(je.items())) or '-', schl,
                                  fremd_alle or '-', fremd_streng or '-')
    add('S7', 's7_schluss_schutz', 'Schlussbereich final_writes (falls im Plan): kein Eintrag unter rtl/ oder board/, '
        'keiner umfasst sie (leer, "/", ".", absolut, "..", Anfang von "rtl/" bzw. "board/"); sonst nicht angewandt',
        schutz_ok, schutz_meas)
    add('S7', 's7_nur_erlaubte', 'find F -path */scratch -prune -o -newer beginn.merker: nur Schreibbereiche des '
        'Korrekturplans (alle Pakete und, falls im Plan und zulässig, Schlussbereich final_writes)',
        rc == 0 and not fremd_alle, meas)
    add('S7', 's7_streng', 'streng: nur AP-42, gleichzeitig AP-51/AP-52 und Vorgänger AP-56 (Plan K11)',
        rc == 0 and not fremd_streng, 'außerhalb: %s' % (fremd_streng or 'keine'), hard=streng)
    # Nachschärfung 2026-11-25 (Abnahmebefund 1): K11 auch in „make all“ hart, beschränkt auf das Zeitfenster W1
    eintraege = []
    for f in files:
        try:
            eintraege.append((f, os.stat(os.path.join(F, f)).st_mtime))
        except OSError:
            eintraege.append((f, None))          # inzwischen entfernt: nicht im Fenster auswertbar
    fenster, fremd_w1 = s7_w1(eintraege, fw)
    try:
        beleg = time.strftime('%H:%M:%S', time.localtime(os.stat(W1_BELEG).st_mtime))
    except OSError:
        beleg = 'fehlt'
    add('S7', 's7_streng_w1', 'streng im Zeitfenster W1 (mtime bis %s, Ende der Abnahme von AP-42): nur AP-42, '
        'AP-51, AP-52 und Vorgänger AP-56 (Plan K11, auch in make all hart)' % time.strftime(
            '%Y-%m-%d %H:%M:%S', time.localtime(W1_BIS)),
        rc == 0 and not fremd_w1, 'find rc=%d; %d Dateien im Fenster (%s); außerhalb AP-42/51/52/56: %s; Beleg '
        'mutant_m17.log mtime %s' % (rc, len(fenster), ', '.join('%s %d' % kv for kv in sorted(_je(fenster, fw).items()))
                                     or '-', fremd_w1 or 'keine', beleg))
    return files, eintraege, fw, plan, schluss


def s7_w1(eintraege, fw):
    """[(rel, mtime)] -> (im Fenster W1, davon außerhalb der Bereiche von AP-42/51/52/56)."""
    fenster = [(f, m) for f, m in eintraege if m is not None and m <= W1_BIS]
    fremd = [f for f, _ in fenster if not any(bereich(f, fw[i]) for i in STRENG_IDS)]
    return fenster, fremd


def _je(fenster, fw):
    je = {}
    for f, _ in fenster:
        for i in [i for i in STRENG_IDS if bereich(f, fw[i])] or ['fremd']:
            je[i] = je.get(i, 0) + 1
    return je


def s4_w1(eintraege, fw):
    """Gegenprobe zu s7_streng_w1: eine untergeschobene Datei im Bereich von AP-53 mit mtime in W1 wird erkannt."""
    fake = ('tb/ap53/gegenprobe_w1.txt', W1_BIS - 1800)
    _, fremd = s7_w1(list(eintraege) + [fake], fw)
    erkannt = fake[0] in fremd
    add('S4', 'gegenprobe_s7_w1_fremd', 'erkannt: Datei im Bereich von AP-53 mit mtime 30 min vor Ende W1 '
        '(s7_streng_w1 scheitert)', erkannt and bereich(fake[0], fw['AP-53']), 'außerhalb: %s' % (fremd or 'nichts'))
    return ('s7_w1_fremd', 'untergeschobene W1-Datei tb/ap53/gegenprobe_w1.txt', 's7_streng_w1',
            ['s7_streng_w1'] if erkannt else [])


def s4_schluss(plan, eintraege, fw, schluss_s7):
    """Gegenproben zum Schlussbereich (Nachtrag 2026-11-25), rein rechnend: untergeschobene Dateilisten und Pläne durch
    dieselben Funktionen wie s7 (s7_bereiche, s7_teile, s7_w1), mit fw aus s7. Legt nichts im Baum an.
    Bereich der Gegenproben = der von s7 angewandte Schlussbereich, sonst SCHLUSS_GP; er geht erneut durch s7_bereiche."""
    liste = list(schluss_s7) if schluss_s7 else list(SCHLUSS_GP)
    herkunft = 'Schlussbereich aus s7' if schluss_s7 else 'SCHLUSS_GP (Plan ohne gültigen Schlussbereich)'
    _, schluss, ok, _ = s7_bereiche({'packages': plan['packages'],
                                     'final_writes': {'id': 'GEGENPROBE', 'files_write': liste}})
    innen = [e + 'gegenprobe/x.txt' if e.endswith('/') else e for e in liste]
    probes = []

    def probe(pid, crit, expect, ok_, meas, positiv=False):
        # 4. Feld wie in s4/s4_w1: gescheiterte Prüfungen auf der untergeschobenen Eingabe (Positivprobe (b): keine)
        probes.append((pid, crit, expect, ([] if ok_ else [expect]) if positiv else ([expect] if ok_ else [])))
        add('S4', 'gegenprobe_' + pid, crit, ok_, meas)
    # (a) außerhalb aller Bereiche einschließlich Schlussbereich: weiter beanstandet
    _, _, _, fa, ims = s7_teile(SCHLUSS_AUSSEN, fw, schluss)
    probe('s7_schluss_fremd', 'erkannt: Dateien außerhalb aller Bereiche einschließlich Schlussbereich (%s) bleiben in '
          's7_nur_erlaubte beanstandet' % ', '.join(SCHLUSS_AUSSEN), 's7_nur_erlaubte',
          ok and bool(schluss) and set(fa) == set(SCHLUSS_AUSSEN) and not ims,
          '%s, angewandt %s; beanstandet %d von %d, nicht beanstandet %s, dem Schlussbereich zugeordnet %s' % (
              herkunft, ok and bool(schluss), len(set(fa) & set(SCHLUSS_AUSSEN)), len(SCHLUSS_AUSSEN),
              sorted(set(SCHLUSS_AUSSEN) - set(fa)) or 'nichts', ims or 'nichts'))
    # (b) im Schlussbereich: zugelassen (nur über den Schlussbereich, keinem Paket zugeordnet)
    _, _, _, fa, ims = s7_teile(innen, fw, schluss)
    probe('s7_schluss_innen', 'zugelassen: je eine Datei in jedem Eintrag des Schlussbereichs (s7_nur_erlaubte ohne '
          'Beanstandung, dem Schlussbereich zugeordnet)', 's7_nur_erlaubte',
          ok and bool(schluss) and set(ims) == set(innen) and not fa,
          '%s, %d Dateien; zugeordnet %d, beanstandet %s' % (herkunft, len(innen), len(set(ims) & set(innen)),
                                                             fa or 'nichts'), positiv=True)
    # (c) Schlussbereich mit einem Eintrag unter oder über rtl/ bzw. board/ oder kaputter Form: abgelehnt, nicht angewandt;
    # der unzulässige Eintrag steht vorn, mittig, hinten und allein (Nacharbeit: sonst fiele ein Schutz, der nur einen
    # Teil der Liste prüft, nicht auf)
    k = len(liste) // 2
    varianten = [('Eintrag %r %s' % (b, lage), {'id': 'GEGENPROBE', 'files_write': fl}) for b in SCHLUSS_SCHLECHT
                 for lage, fl in (('vorn', [b] + liste), ('mittig', liste[:k] + [b] + liste[k:]),
                                  ('hinten', liste + [b]), ('allein', [b]))] + [
        ('final_writes = None', None), ('final_writes ohne files_write', {'id': 'GEGENPROBE'}),
        ('files_write als Text', {'id': 'GEGENPROBE', 'files_write': 'tb/ap01/'})]
    nicht = []
    for name, fwr in varianten:
        _, s2, ok2, _ = s7_bereiche({'packages': plan['packages'], 'final_writes': fwr})
        if ok2 or s2:                            # nicht abgelehnt oder (teilweise) angewandt
            nicht.append(name)
            continue
        _, _, _, fa2, ims2 = s7_teile(innen, fw, s2)
        if ims2 or set(fa2) != set(innen):
            nicht.append(name)
    probe('s7_schluss_schutz', 'erkannt: Schlussbereich mit Eintrag unter/über rtl/ oder board/ (oder ohne Liste) '
          'wird abgelehnt (s7_schluss_schutz) und gar nicht angewandt', 's7_schluss_schutz', not nicht,
          '%d Varianten (%d unzulässige Einträge je vorn/mittig/hinten/allein, 3 Formfehler); abgelehnt und nicht '
          'angewandt %d; nicht erkannt: %s' %
          (len(varianten), len(SCHLUSS_SCHLECHT), len(varianten) - len(nicht), nicht or 'keine'))
    # (d) Datei im Schlussbereich mit mtime in W1: s7_streng_w1 scheitert weiter
    fakes = [(f, W1_BIS - 1800) for f in innen]
    _, fremd = s7_w1(list(eintraege) + fakes, fw)
    _, _, _, _, ims = s7_teile(innen, fw, schluss)
    probe('s7_schluss_w1', 'erkannt: Dateien im Schlussbereich mit mtime 30 min vor Ende W1 (s7_streng_w1 scheitert, '
          'obwohl s7_nur_erlaubte sie zulässt)', 's7_streng_w1',
          bool(innen) and all(f in fremd for f in innen) and set(ims) == set(innen),
          'in s7_streng_w1 beanstandet %d von %d, nicht beanstandet %s; in s7_nur_erlaubte zugelassen %d' % (
              sum(1 for f in innen if f in fremd), len(innen), [f for f in innen if f not in fremd] or 'nichts',
              len(set(ims) & set(innen))))
    # (e) s7_streng (ohne Zeitfenster) lässt den Schlussbereich ebenso wenig zu
    _, _, fs, _, _ = s7_teile(innen, fw, schluss)
    probe('s7_schluss_streng', 'erkannt: Dateien im Schlussbereich stehen in s7_streng außerhalb von AP-42/51/52/56',
          's7_streng', bool(innen) and all(f in fs for f in innen),
          'beanstandet %d von %d, nicht beanstandet %s' % (sum(1 for f in innen if f in fs), len(innen),
                                                           [f for f in innen if f not in fs] or 'nichts'))
    # (f) Plan ohne final_writes: S7 wie vor dem Nachtrag (dieselben Dateien beanstandet, nichts zugelassen)
    _, s3_, ok3, _ = s7_bereiche({'packages': plan['packages']})
    _, _, _, fa3, ims3 = s7_teile(innen, fw, s3_)
    probe('s7_ohne_schluss', 'erkannt: Plan ohne Schlüssel final_writes – Schutz besteht, kein Schlussbereich, die '
          'Dateien aus (b) bleiben in s7_nur_erlaubte beanstandet (wie vor dem Nachtrag)', 's7_nur_erlaubte',
          ok3 and s3_ == [] and set(fa3) == set(innen) and not ims3,
          'Schutz %s, Schlussbereich %s; beanstandet %d von %d, zugelassen %s' % (
              ok3, s3_ or 'leer', len(set(fa3) & set(innen)), len(innen), ims3 or 'nichts'))
    return probes


def s4_s7_selbst(plan, schluss_s7):
    """Gegenproben durch s7_auswerten selbst (Nacharbeit nach der Gegenprüfung, 2026-11-25): Plan und find-Ausgabe
    untergeschoben, in make-all- und abnahme-Modus. Die Einträge von add landen in einer eigenen Liste, ihre Ausgabe
    wird verworfen; nichts wird im Baum angelegt. Geprüft werden Ergebnis UND „hart“ von s7_nur_erlaubte und
    s7_schluss_schutz sowie, dass s7 genau final_writes des Plans anwendet."""
    import contextlib
    import io
    import os as os_echt
    import types
    liste = list(schluss_s7) if schluss_s7 else list(SCHLUSS_GP)
    gp = {'packages': plan['packages'], 'final_writes': {'id': 'GEGENPROBE', 'files_write': liste}}
    innen = [e + 'gegenprobe/x.txt' if e.endswith('/') else e for e in liste]

    class OsMitZeiten:
        """Nur während eines Probelaufs von s7_auswerten an Stelle des Modulnamens os: untergeschobene mtime für die
        genannten Pfade (W1-Proben, nichts im Baum angelegt), sonst das echte os."""
        def __init__(self, zeiten):
            self.zeiten = zeiten

        def __getattr__(self, name):
            return getattr(os_echt, name)

        def stat(self, p, *a, **k):
            rel = os_echt.path.relpath(p, F)
            if rel in self.zeiten:
                return types.SimpleNamespace(st_mtime=self.zeiten[rel])
            return os_echt.stat(p, *a, **k)

    def lauf(plan_x, rel, streng, zeiten=None):
        global items, os
        gesichert = items
        items = []
        if zeiten is not None:
            os = OsMitZeiten(zeiten)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                erg = s7_auswerten(streng, plan_x, 0, ''.join(os_echt.path.join(F, r) + '\n' for r in rel))
            return {i['id']: i for i in items}, erg[4]
        finally:
            items = gesichert
            os = os_echt

    def zustand(it, cid):
        i = it.get(cid)
        return (i['ok'], i['hart']) if i else (None, None)
    probes = []
    # angewandter Bereich des echten Laufs = was s7_bereiche aus dem Plan macht (erkennt jede Erweiterung in s7)
    soll = s7_bereiche(plan)[1]
    fehler = [] if list(schluss_s7) == list(soll) else ['echter Lauf wendet %s an, Plan ergibt %s' % (
        [e for e in schluss_s7 if e not in soll] or schluss_s7, soll)]
    n_fremd = 0
    for streng in (False, True):
        modus = 'abnahme' if streng else 'all'
        it, sch = lauf(gp, innen, streng)
        if zustand(it, 's7_nur_erlaubte') != (True, True):
            fehler.append('%s: nur Schlussdateien -> s7_nur_erlaubte (ok, hart) = %s' % (
                modus, zustand(it, 's7_nur_erlaubte')))
        if sch != liste:
            fehler.append('%s: angewandt %s statt %s' % (modus, sch, liste))
        for f in SCHLUSS_AUSSEN:
            it, _ = lauf(gp, innen + [f], streng)
            if zustand(it, 's7_nur_erlaubte') == (False, True):
                n_fremd += 1
            else:
                fehler.append('%s: + %s -> s7_nur_erlaubte (ok, hart) = %s' % (modus, f, zustand(it, 's7_nur_erlaubte')))
    ok_f = not fehler
    probes.append(('s7_selbst_fremd', 's7_auswerten mit untergeschobener find-Ausgabe', 's7_nur_erlaubte',
                   ['s7_nur_erlaubte'] if ok_f else []))
    add('S4', 'gegenprobe_s7_selbst_fremd', 'erkannt (durch s7 selbst, make all und abnahme): je eine Datei aus '
        'SCHLUSS_AUSSEN neben den Schlussdateien -> s7_nur_erlaubte FAIL und hart; nur Schlussdateien -> PASS und '
        'hart; angewandter Bereich = final_writes des Plans', ok_f,
        'angewandt im echten Lauf = Plan: %s; fremde Datei beanstandet und hart %d von %d; Abweichungen: %s' % (
            list(schluss_s7) == list(soll), n_fremd, 2 * len(SCHLUSS_AUSSEN), '; '.join(fehler[:6]) or 'keine'))
    # Schutz durch s7 selbst: Plan mit rtl/ bzw. board/ vorn und hinten -> s7_schluss_schutz FAIL und hart, Bereich
    # nicht angewandt; gültiger Plan und Plan ohne final_writes -> s7_schluss_schutz PASS und hart
    fehler = []
    n_schlecht = 0
    for streng in (False, True):
        modus = 'abnahme' if streng else 'all'
        it, _ = lauf(gp, innen, streng)
        if zustand(it, 's7_schluss_schutz') != (True, True):
            fehler.append('%s: gültiger Plan -> (ok, hart) = %s' % (modus, zustand(it, 's7_schluss_schutz')))
        it, _ = lauf({'packages': plan['packages']}, innen, streng)
        if zustand(it, 's7_schluss_schutz') != (True, True) or zustand(it, 's7_nur_erlaubte') != (False, True):
            fehler.append('%s: ohne final_writes -> Schutz %s, nur_erlaubte %s' % (
                modus, zustand(it, 's7_schluss_schutz'), zustand(it, 's7_nur_erlaubte')))
        for b in ('rtl/', 'board/'):
            for lage, fl in (('vorn', [b] + liste), ('hinten', liste + [b])):
                it, sch = lauf({'packages': plan['packages'], 'final_writes': {'id': 'GEGENPROBE', 'files_write': fl}},
                               innen, streng)
                if zustand(it, 's7_schluss_schutz') == (False, True) and \
                        zustand(it, 's7_nur_erlaubte') == (False, True) and sch == []:
                    n_schlecht += 1
                else:
                    fehler.append('%s: %s %s -> Schutz %s, nur_erlaubte %s, angewandt %s' % (
                        modus, b, lage, zustand(it, 's7_schluss_schutz'), zustand(it, 's7_nur_erlaubte'), sch))
    ok_s = not fehler
    probes.append(('s7_selbst_schutz', 's7_auswerten mit untergeschobenem Plan', 's7_schluss_schutz',
                   ['s7_schluss_schutz'] if ok_s else []))
    add('S4', 'gegenprobe_s7_selbst_schutz', 'erkannt (durch s7 selbst, make all und abnahme): Plan mit rtl/ bzw. '
        'board/ vorn oder hinten -> s7_schluss_schutz FAIL und hart, Bereich nicht angewandt (Schlussdateien in '
        's7_nur_erlaubte beanstandet); gültiger Plan und Plan ohne final_writes -> s7_schluss_schutz PASS und hart', ok_s,
        'Plan mit rtl/ bzw. board/ abgelehnt, hart, nicht angewandt %d von 8; Abweichungen: %s' % (
            n_schlecht, '; '.join(fehler[:6]) or 'keine'))
    # Strenge Prüfungen durch s7 selbst (zweite Nachprüfung, Hinweis 2): eine Datei im Bereich von AP-53 (nicht streng)
    # bzw. im Schlussbereich lässt s7_streng scheitern (hart nur mit --abnahme), s7_nur_erlaubte besteht; mit mtime in
    # W1 scheitert s7_streng_w1 (in beiden Modi hart), mit mtime nach W1 nicht. Gegenkontrolle: Datei von AP-42.
    fehler = []
    n_ok = 0
    ap53, eigen_ = 'tb/ap53/gegenprobe_w1.txt', 'tb/ap42/gegenprobe/x.txt'
    fw_p = s7_bereiche(plan)[0]
    if not (bereich(ap53, fw_p['AP-53']) and bereich(eigen_, fw_p['AP-42']) and innen):
        fehler.append('Probedateien nicht in den erwarteten Bereichen')
    for streng in (False, True):
        modus = 'abnahme' if streng else 'all'
        for f, art in ((eigen_, 'eigen'), (ap53, 'AP-53'), (innen[0] if innen else '-', 'Schluss')):
            for zeit, w1 in ((W1_BIS - 1800, True), (W1_BIS + 3600, False)):
                it, _ = lauf(gp, [f], streng, {f: zeit})
                soll = {'s7_nur_erlaubte': (True, True),
                        's7_streng': (art == 'eigen', streng),
                        's7_streng_w1': (not (w1 and art != 'eigen'), True)}
                ist = {c: zustand(it, c) for c in soll}
                if ist == soll:
                    n_ok += 1
                else:
                    fehler.append('%s: %s (%s), mtime %s W1 -> %s, soll %s' % (
                        modus, f, art, 'in' if w1 else 'nach', ist, soll))
    ok_st = not fehler
    probes.append(('s7_selbst_streng', 's7_auswerten mit untergeschobener find-Ausgabe und mtime', 's7_streng_w1',
                   ['s7_streng', 's7_streng_w1'] if ok_st else []))
    add('S4', 'gegenprobe_s7_selbst_streng', 'erkannt (durch s7 selbst, make all und abnahme): Datei von AP-53 bzw. im '
        'Schlussbereich -> s7_streng FAIL (hart nur mit --abnahme), s7_nur_erlaubte PASS; mit mtime in W1 '
        's7_streng_w1 FAIL und hart, mit mtime nach W1 PASS; Datei von AP-42 besteht alle drei', ok_st,
        'Fälle wie erwartet %d von 12 (2 Modi x 3 Dateien x mtime in/nach W1); Abweichungen: %s' % (
            n_ok, '; '.join(fehler[:6]) or 'keine'))
    return probes


# ============================================================================================ S4 Gegenproben
def s4(mit_bau):
    gp = os.path.join(BUILD, 'gegenprobe')
    if os.path.exists(gp):
        shutil.rmtree(gp)
    os.makedirs(gp)
    xdc = rd(HNAP_XDC)
    probes = []

    def xprobe(pid, desc, expect, fn):
        t2 = fn(xdc)
        path = os.path.join(gp, pid, 'libresdr_hnap.xdc')
        wr(path, t2)
        failed = [cid for cid, _, ok, _ in s1(path, record=False) if not ok]
        probes.append((pid, desc, expect, failed))
        add('S4', 'gegenprobe_' + pid, 'erkannt: %s' % desc, t2 != xdc and expect in failed,
            'gescheitert: %s' % (failed or 'nichts'))
    xprobe('xdc_h18_f19', 'XDC-Kopie mit H18/F19 vertauscht', 's1_dac',
           lambda t: t.replace('PACKAGE_PIN H18 IOSTANDARD LVCMOS33} [get_ports dac_sync]', '@@').replace(
               'PACKAGE_PIN F19 IOSTANDARD LVCMOS33} [get_ports dac_sclk]',
               'PACKAGE_PIN H18 IOSTANDARD LVCMOS33} [get_ports dac_sclk]').replace(
               '@@', 'PACKAGE_PIN F19 IOSTANDARD LVCMOS33} [get_ports dac_sync]'))
    xprobe('xdc_g15_k14', 'XDC-Kopie mit ptt_ext auf K14 statt G15', 's1_ptt_ext',
           lambda t: t.replace('PACKAGE_PIN G15 IOSTANDARD LVCMOS33} [get_ports ptt_ext]',
                               'PACKAGE_PIN K14 IOSTANDARD LVCMOS33} [get_ports ptt_ext]'))
    xprobe('xdc_din_lvcmos25', 'XDC-Kopie mit dac_din LVCMOS25', 's1_dac',
           lambda t: t.replace('PACKAGE_PIN F20 IOSTANDARD LVCMOS33} [get_ports dac_din]',
                               'PACKAGE_PIN F20 IOSTANDARD LVCMOS25} [get_ports dac_din]'))
    xprobe('xdc_ohne_ptt_ext', 'XDC-Kopie ohne ptt_ext-Zeile', 's1_ptt_ext',
           lambda t: t.replace('set_property -dict {PACKAGE_PIN G15 IOSTANDARD LVCMOS33} [get_ports ptt_ext]\n', ''))

    src = rd(BOARD_TOP)
    for pid, desc, old, new in (('top_ctl0_1', 'hnap_board_top.v mit Vorgabe PTT_GPIO_CTL0 = 1', P_CTL0,
                                 'parameter PTT_GPIO_CTL0 = 1,'),
                                ('top_ext_1', 'hnap_board_top.v mit Vorgabe PTT_EXT_G15 = 1', P_EXT,
                                 'parameter PTT_EXT_G15   = 1')):
        mp = os.path.join(gp, pid, 'hnap_board_top.v')
        wr(mp, src.replace(old, new))
        ok, meas = sim(TB_DEF, 'tb_ap42_defaults', [mp, STUB], 'gegenprobe_' + pid)
        probes.append((pid, desc, 's2_defaults', ['s2_defaults'] if not ok else []))
        add('S4', 'gegenprobe_' + pid, 'erkannt: %s (S2 tb_ap42_defaults scheitert)' % desc,
            src.count(old) == 1 and not ok, meas)

    io = os.path.join(AP41_OUT, 'reports', 'io.rpt')
    if mit_bau and os.path.exists(io):
        t = rd(io)
        lines = t.splitlines(True)
        n = 0
        for i, l in enumerate(lines):
            c = [x.strip() for x in l.strip().strip('|').split('|')]
            if l.lstrip().startswith('|') and len(c) > 1 and 'ptt_ext' in c and 'G15' in c:
                lines[i] = l.replace('| G15 ', '| K14 ', 1)
                n += 1
        path = os.path.join(gp, 'io_ptt_k14', 'io.rpt')
        wr(path, ''.join(lines))
        failed = [cid for cid, ok, _ in s3_io(path) if not ok]
        probes.append(('io_ptt_k14', 'io.rpt-Kopie mit ptt_ext auf K14', 's3_io_ptt_ext', failed))
        add('S4', 'gegenprobe_io_ptt_k14', 'erkannt: io.rpt-Kopie mit ptt_ext auf K14', n == 1 and
            's3_io_ptt_ext' in failed, '%d Zeile geändert; gescheitert: %s' % (n, failed or 'nichts'))
    else:
        add('S4', 'gegenprobe_io_ptt_k14', 'erkannt: io.rpt-Kopie mit ptt_ext auf K14', False, 'kein io.rpt (kein Bau)',
            hard=mit_bau)
    q = os.path.join(AP41_OUT, 'quellen.sha256')
    if mit_bau and os.path.exists(q):
        lines = rd(q).splitlines(True)
        h = lines[0][:64]
        lines[0] = ('0' if h[0] != '0' else '1') + lines[0][1:]
        path = os.path.join(gp, 'quellen_falsch', 'quellen.sha256')
        wr(path, ''.join(lines))
        (ok1, m1), _ = s3_quellen(path)
        probes.append(('quellen_falsch', 'quellen.sha256 mit geänderter Prüfsumme', 's3_quellen_aktuell',
                       [] if ok1 else ['s3_quellen_aktuell']))
        add('S4', 'gegenprobe_quellen_falsch', 'erkannt: quellen.sha256 mit einer geänderten Prüfsumme (%s)' %
            lines[0].split('  ', 1)[1].strip(), not ok1, m1)
    else:
        add('S4', 'gegenprobe_quellen_falsch', 'erkannt: quellen.sha256 mit einer geänderten Prüfsumme', False,
            'keine quellen.sha256 (kein Bau)', hard=mit_bau)

    # Nachschärfung 2026-11-25: verfälschte Kopien von tb/ap41/RESULT.md (die alten festen Texte vor der Nachschärfung)
    def t_zeit(t):
        return re.sub(r'(\*\*Zeitreserve klein:\*\* ).*?( \(§2[,)])',
                      lambda m: m.group(1) + 'WNS `clk_fpga_0` und `rx_clk` je rund +0,25 ns, WHS +0,014 ns' +
                      m.group(2), t, count=1)

    def t_t18(t):
        return re.sub(r'^(Einordnung:.*?TIMING-18 .*?)( ohne Ein-/Ausgangsverzögerung)',
                      lambda m: m.group(1) + ', `gpio_ctl[3:0]`' + m.group(2), t, count=1, flags=re.M)

    def t_lief(t):
        return re.sub(r'^(Lieferumfang:.*?`docs/abweichungen/ap41.md`\.).*$',
                      lambda m: m.group(1) + ' Keine Datei eines anderen Pakets geändert.', t, count=1, flags=re.M)

    def t_kopf(t):
        return re.sub(r'(aus dem Lauf `make -C tb/ap41 )(\w+)(`)',
                      lambda m: m.group(1) + ('all' if m.group(2) != 'all' else 'recheck') + m.group(3), t, count=1)
    for pid, desc, expect, fn in (
            ('ap41_result_zeitreserve_alt', 'tb/ap41/RESULT.md mit OFFEN 6 „je rund +0,25 ns, WHS +0,014 ns“',
             's3_ap41_zeitreserve', t_zeit),
            ('ap41_result_timing18_gpio_ctl', 'tb/ap41/RESULT.md nennt bei TIMING-18 zusätzlich `gpio_ctl[3:0]`',
             's3_ap41_methodik', t_t18),
            ('ap41_result_lieferumfang_alt', 'tb/ap41/RESULT.md mit „Keine Datei eines anderen Pakets geändert.“',
             's3_ap41_lieferumfang', t_lief),
            ('ap41_result_kopf_falsch', 'tb/ap41/RESULT.md mit falschem Make-Ziel im Kopf', 's3_ap41_kopf', t_kopf)):
        if mit_bau and os.path.exists(AP41_RESULT):
            t = rd(AP41_RESULT)
            t2 = fn(t)
            path = os.path.join(gp, pid, 'RESULT.md')
            wr(path, t2)
            failed = [cid for cid, ok, _ in ap41_result(path) if not ok]
            probes.append((pid, desc, expect, failed))
            add('S4', 'gegenprobe_' + pid, 'erkannt: %s' % desc, t2 != t and expect in failed,
                'verändert %s; gescheitert: %s' % (t2 != t, failed or 'nichts'))
        else:
            add('S4', 'gegenprobe_' + pid, 'erkannt: %s' % desc, False, 'kein tb/ap41/RESULT.md oder kein Bau',
                hard=mit_bau)
    return probes


# ============================================================================================ Vergleich
VORHER = {'wns': 0.247, 'whs': 0.014, 'lut': 21193, 'lut_pct': 39.84}   # bericht_konsolidierung.md:69,71,73


def vergleich(summ, util):
    v = {'vorher': dict(VORHER), 'nachher': {}}
    try:
        b = rd(BERICHT4).splitlines()
        v['vorher_beleg'] = {'69': b[68], '71': b[70], '73': b[72]}
        v['vorher_beleg_ok'] = '+0,247 ns' in b[68] and '+0,014 ns' in b[70] and '21 193 (39,84 %)' in b[72]
    except (OSError, IndexError):
        v['vorher_beleg_ok'] = False
    n = v['nachher']
    for k in ('wns', 'whs', 'wns_clk_fpga_0', 'wns_rx_clk', 'whs_clk_fpga_0', 'whs_rx_clk', 'ff', 'dsp', 'ramb36',
              'ramb18', 'seconds', 'result'):
        n[k] = summ.get(k)
    lut = util.get('Slice LUTs')
    if lut:
        n['lut'] = int(lut['used'])
        n['lut_pct'] = lut['pct']
    reg = util.get('Slice Registers')
    if reg:
        n['slice_registers'] = int(reg['used'])
    iob = util.get('Bonded IOB')
    if iob:
        n['bonded_iob'] = int(iob['used'])
    hp = os.path.join(AP41_OUT, 'reports', 'impl_utilization_hier.rpt')
    if os.path.exists(hp):
        hdr = None
        for l in rd(hp).splitlines():
            if l.startswith('|') and 'Instance' in l and 'Module' in l:
                hdr = [c.strip() for c in l.strip('|').split('|')]
                continue
            if hdr and l.startswith('|'):
                c = [x.strip() for x in l.strip().strip('|').split('|')]
                if len(c) == len(hdr) and c[0] == 'u_ptt':
                    v['u_ptt'] = dict(zip(hdr, c))
    for fn, key in (('methodology.rpt', 'methodik'), ('drc.rpt', 'drc')):
        p = os.path.join(AP41_OUT, 'reports', fn)
        if os.path.exists(p):
            v[key] = {r[0]: int(r[3]) for r in re.findall(r'^\|\s*([A-Z]+-\d+)\s*\|\s*(\w+)\s*\|\s*(.*?)\s*\|\s*(\d+)\s*\|',
                                                          rd(p), re.M)}
    return v


# ============================================================================================ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vorab', action='store_true')
    ap.add_argument('--abnahme', action='store_true')
    ap.add_argument('--ng-stand', default=None, help='NG: Kopie der gebauten ng/rtl-Module (s3_quellen_aktuell)')
    a = ap.parse_args()
    global NG_STAND
    NG_STAND = os.path.abspath(a.ng_stand) if a.ng_stand else None
    t0 = time.time()
    os.makedirs(BUILD, exist_ok=True)
    mit_bau = not a.vorab
    print('run_ap42: F=%s, Modus %s%s' % (F, 'vorab' if a.vorab else 'all', ' + abnahme' if a.abnahme else ''),
          flush=True)
    s0()
    s1(HNAP_XDC)
    s2()
    frisch, summ, util = s3(hard=mit_bau)
    if not frisch:
        print('run_ap42: make -C tb/ap41 all zuerst (quellen.sha256 fehlt oder passt nicht zu den Quellen)', flush=True)
    probes = s4(mit_bau)
    s5()
    s6()
    files, eintraege, fw, plan, schluss = s7(a.abnahme)
    probes.append(s4_w1(eintraege, fw))
    probes += s4_schluss(plan, eintraege, fw, schluss)
    probes += s4_s7_selbst(plan, schluss)
    if NG_BAUM:
        # NG: Prozesspruefungen des Korrekturplans nur als Information (siehe NG_BAUM oben)
        for i in items:
            if i['grp'] in ('S6', 'S7') or (i['grp'] == 'S4' and i['id'].startswith('gegenprobe_s7_')):
                if i['hart']:
                    i['hart'] = False
                    i['gemessen'] = 'NG-Baum, nur Information (Prozesspruefung AP-42 im Baum fpga/%s): %s' % (
                        '; find nicht ausgefuehrt, leere Liste' if i['grp'] == 'S7' else '', i['gemessen'])
    ver = vergleich(summ, util) if summ else {}
    secs = round(time.time() - t0)
    hard = [i for i in items if i['hart']]
    nf = sum(1 for i in hard if not i['ok'])
    meta = {'start': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t0)), 'sekunden': secs,
            'modus': 'vorab' if a.vorab else 'all', 'abnahme': a.abnahme, 'F': F, 'frisch': frisch}
    with open(os.path.join(BUILD, 'summary.json'), 'w') as f:
        json.dump({'meta': meta, 'items': items, 'probes': probes, 'vergleich': ver, 'find_newer': files}, f,
                  indent=1, ensure_ascii=False, default=str)
    L = ['# AP-42 – Protokoll des letzten Laufs von run_ap42.py', '',
         'Lauf %s, Modus %s%s, %d s. Harte Prüfungen %d, nicht erfüllt %d.' % (
             meta['start'], meta['modus'], ' + abnahme' if a.abnahme else '', secs, len(hard), nf), '',
         '| Gruppe | Prüfung | Ergebnis | gemessen |', '|---|---|---|---|']
    for i in items:
        L.append('| %s | `%s` %s | %s | %s |' % (i['grp'], i['id'], i['kriterium'].replace('|', '/'),
                                                'erfüllt' if i['ok'] else ('nicht erfüllt' if i['hart'] else 'Info'),
                                                str(i['gemessen']).replace('|', '/')))
    if ver:
        L += ['', '## Vergleich mit dem Bau vor AP-42 (scratch/stufe4/bericht_konsolidierung.md:69,71,73)', '',
              '```', json.dumps(ver, indent=1, ensure_ascii=False, default=str), '```']
    wr(os.path.join(BUILD, 'protokoll.md'), '\n'.join(L) + '\n')
    if not frisch:
        print('run_ap42: make -C tb/ap41 all zuerst', flush=True)
    tag = 'AP42_VORAB' if a.vorab else 'HNAP_TB_RESULT ap42'
    print('%s %s checks=%d failed=%d secs=%d' % (tag, 'PASS' if nf == 0 else 'FAIL', len(hard), nf, secs))
    if a.vorab:
        return 0 if nf == 0 else 1
    return 0 if nf == 0 and frisch else 1


if __name__ == '__main__':
    sys.exit(main())
