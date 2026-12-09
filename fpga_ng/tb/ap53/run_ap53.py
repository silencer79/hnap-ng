#!/usr/bin/env python3
"""run_ap53.py - Abnahme AP-53 (statischer ARM-Bau der PS-Programme), aufgerufen von `make -C tb/ap53 all|k8`.

Kriterien nach KORREKTURPLAN.md "## AP-53":
  K1  make -C sw arm-static: Exit 0, keine Warnung aus eigenen Quellen (Regel tb/ap50/run_ap50.py:70-71);
      danach make -q Exit 0, ein zweiter Aufruf fuehrt keinen Compiler aus (strace, execve)
  K2  vier Programme in sw/build/arm_static: file 'ELF 32-bit LSB executable, ARM, EABI5' + 'statically linked',
      readelf -lW ohne INTERP/DYNAMIC, readelf -dW 'There is no dynamic section in this file.',
      readelf -A 'Tag_CPU_arch: v7' und 'Tag_ABI_VFP_args: VFP registers' (alle readelf mit LC_ALL=C)
  K3  nm: hnap_pl nur 'T ofdmframesync_destroy' (wie run_ap50.py:77-79); pl_radio_worker_start, pl_clk_guard_ok
      (T) in hnap_pl, hnap_adi_setup, hnap_gesund (T) in hnapctl; kein Symbol vom Typ 'U'
  K4  Gegenproben: dynamisch gebundenes hnapctl abgelehnt; Makefile-Mutant ohne -static erkannt;
      ARM_CC=/usr/bin/gcc -> Exit != 0, bevor eine Objektdatei entsteht
  K5  statische Wirtspruefung von sw/pl_fs_shim.c (fs_shim_check.c)
  K6  natives Bauen (make -C sw -B, PATCHED=1, STATIC_LIQUID=1) in einer Overlay-Kopie (Basis + AP-51 + AP-52 +
      AP-53) unter scratch/ap53/k6 (eigene Kopie der Pruefung; die Kopie scratch/ap53/tree gehoert dem AP-50-Lauf)
  K7  rtl/ sha256-gleich scratch/abnahme_konsol/sha_quellen_nach.txt
  Ergaenzungen (hart, mit Z markiert): Makefile-Konstanten gleich TV2/toolchain.conf:85-87; bestehende Ziele von
      sw/Makefile liefern dieselben Befehle wie die Basis (make -n); Kopfdateien als Voraussetzungen (make -q -W);
      DWARF-Erzeuger der eigenen Uebersetzungseinheiten (11.2.0, -march=armv7-a, -mfloat-abi=hard); Attrappen-
      Compiler mit falscher Version / falschem Triplett / richtig; Mutanten ohne ARM_CHECK und ohne -march.
  Nachschaerfung 2026-11-25 (hart, Z; Planaufgaben 2-5, KORREKTURPLAN.md:337-340): Schaltersaetze wie Aufgabe 3/4;
      Befehle von make -n -B arm-static (ARM_CHECK zuerst, Schalter, Quellen, Bibliotheken zuletzt in Planreihenfolge);
      make -n unabhaengig von PATCHED/STATIC_LIQUID/CROSS/LIQUID_PREFIX/OUT und echter Bau mit diesen Variablen
      bytegleich; Reihenfolge ARM_CHECK -> mkdir -> Compiler im Lauf (Attrappe + mkdir-Huelle); K4c legt ARM_OUT
      nicht an; liquid-Objekte readelf -A '7-A'. Selbsttests mit den in der Abnahme ueberlebenden Mutanten B, C, D,
      E, H. Alle Makefile-Mutanten entstehen durch angehaengte Zuweisungen/Regeln (letzte Zuweisung bzw. letztes
      Rezept gilt) und muessen nachweislich wirken; sie haengen nicht am Wortlaut des Makefiles.
`--k8` (make -C tb/ap53 k8): K8 und K6 des AP-50-Laufs aus scratch/ap53/lauf_ap50.sh bewerten (kein Lauf).

Geprueft wird der Baum, in dem dieses Verzeichnis liegt (Hauptbaum oder Baumkopie des Gesamtlaufs); Bezuege
(Basiskopie, Pruefsummenliste, Overlay-Skript, TETRA-Quelle) ueber absolute Pfade. Geschrieben wird nur
tb/ap53/build/, sw/build/arm_static/ des geprueften Baums und die Overlay-Kopie scratch/ap53/k6 des Hauptbaums.
Kein Geraet, kein Netz, kein schwerer Lauf. Ergebnis: build/summary.json, build/protokoll.md, letzte Zeile
HNAP_TB_RESULT. Exit 0 nur, wenn alle harten Pruefungen erfuellt sind.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))          # Baum unter Pruefung
SW = os.path.join(FPGA, 'sw')
B = os.path.join(HERE, 'build')
ARM_OUT = os.path.join(SW, 'build', 'arm_static')
F_HAUPT = '/home/kevin/claude-ralph/hnap/fpga'
SHA_BEZUG = F_HAUPT + '/scratch/abnahme_konsol/sha_quellen_nach.txt'
BASIS = F_HAUPT + '/scratch/korrektur/basis'
OVERLAY = F_HAUPT + '/scratch/korrektur/overlay.sh'
BEWERTUNG = F_HAUPT + '/scratch/korrektur/ap50_bewertung.py'
K6_ZIEL = F_HAUPT + '/scratch/ap53/k6'
LAUF = F_HAUPT + '/scratch/ap53'
TV2_TOOLCHAIN = '/home/kevin/claude-ralph/tetra-v2/toolchain.conf'
# Overlay-Dateien (KORREKTURPLAN AP-53 Aufgabe 8): AP-51 + AP-52 + AP-53
AP53_DATEIEN = ['sw/tools/hnap_tools.c', 'sw/tools/hnap_tools.h', 'sw/tools/hnapctl.c', 'sw/pl_io_uio.c',
                'sw/pl_radio.c', 'sw/pl_radio.h', 'sw/hnap_pl_main.c', 'sw/Makefile']
PROGRAMME = ('hnap_pl', 'hnapctl', 'iqcap', 'iqplay')
ENV_C = dict(os.environ, LC_ALL='C')
MKDIR = shutil.which('mkdir') or '/bin/mkdir'
# sw/Makefile Zeile 4: Kopfkommentar zum Zielbau (Nachschaerfung 2026-11-25; docs/11:280-291 R8)
ZEILE4_BASIS = '#   make CROSS=arm-linux-gnueabihf- LIQUID_PREFIX=<arm-prefix>   Zielsystem (LibreSDR, Cortex-A9)'
ZEILE4_NEU = ('#   make arm-static           Zielsystem (LibreSDR, Cortex-A9), statisch, ab Zeile 69; '
              'CROSS=<praefix> nur dynamisch (R8)')
T0 = time.time()
CHECKS = []          # (kriterium, name, ok, wert, hart)


def sh(cmd, cwd=None, timeout=900, env=None):
    p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, env=env if env is not None else ENV_C, text=True, errors='replace')
    return p.returncode, p.stdout


def sh2(cmd, cwd=None, timeout=300, env=None):
    """wie sh, aber stdout und stderr getrennt"""
    p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, env=env if env is not None else ENV_C, text=True, errors='replace')
    return p.returncode, p.stdout, p.stderr


def add(k, name, ok, wert, hart=True):
    CHECKS.append((k, name, bool(ok), wert, hart))
    print('%-4s %-5s %-60s %s' % (k, ('PASS' if ok else 'FAIL') if hart else 'INFO', name,
                                  json.dumps(wert, ensure_ascii=False, default=str)[:240]), flush=True)


def sha_datei(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def eigene_warnungen(o):
    """Regel aus tb/ap50/run_ap50.py:70-72: Meldungen aus unveraenderten HNAP-Quellen zaehlen nicht"""
    return [l for l in o.splitlines() if ('warning' in l or 'error' in l) and '/HNAP4PlutoSDR/' not in l
            and 'mac_bs_patched.c' not in l]


def hnap_warnungen(o):
    return [l for l in o.splitlines() if 'warning' in l and '/HNAP4PlutoSDR/' in l]


def make_var(names, extra='', makefile=None):
    """Werte von Makefile-Variablen (sw/Makefile oder eine Mutanten-Kopie) ueber --eval, ohne etwas zu bauen.
    $(info) gibt jeden Wert unveraendert aus (keine Shell dazwischen, Anfuehrungszeichen bleiben erhalten)."""
    rezept = '@:' + ''.join('$(info AP53VAR %s=$(%s))' % (n, n) for n in names)
    cmd = ['make', '-s', '--no-print-directory', '-C', SW]
    if makefile:
        cmd += ['-f', makefile, 'HERE=' + SW]
    rc, o = sh(cmd + extra.split() + ['--eval', 'ap53_zeige_var: ; ' + rezept, 'ap53_zeige_var'])
    w = {}
    for z in o.splitlines():
        if z.startswith('AP53VAR '):
            k, _, v = z[len('AP53VAR '):].partition('=')
            w.setdefault(k, v)
    if rc or sorted(w) != sorted(set(names)):
        raise RuntimeError('make_var: rc %d, %s' % (rc, o[-300:]))
    return w


def norm(z):
    return re.sub(r'\s+', ' ', z).strip()


def make_n_zeilen(makefile=None, extra=(), ziel='arm-static'):
    """Befehle von make -n -B <ziel> (es wird nichts ausgefuehrt), Fortsetzungszeilen zusammengefuegt, Leerraum
    vereinheitlicht; Rueckgabe (rc, zeilen, stderr)"""
    cmd = ['make', '-n', '-B', '--no-print-directory', '-C', SW]
    if makefile:
        cmd += ['-f', makefile, 'HERE=' + SW]
    rc, so, se = sh2(cmd + [ziel] + list(extra))
    so = so.replace('\\\n', ' ')
    return rc, [norm(z) for z in so.splitlines() if z.strip()], se


# ------------------------------------------------------------------------------------------------ Planvorgaben
def plan_schalter(hnap):
    """Schaltersaetze nach KORREKTURPLAN.md "## AP-53" Aufgabe 3 (:338) und Aufgabe 4 (:339), Pfade dieses Baums:
    ARM_CFLAGS = sw/Makefile:34-36 mit festem -I$(FPGA)/ref/prefix/include plus -march=armv7-a -pthread
    (TV2/sw/Makefile:249); liquid -std=gnu11 -O2 -march=armv7-a -I$(L) -I$(L)/include; Binden -static -pthread
    -lm -lpthread -ldl (Bibliotheken in dieser Reihenfolge, sw/Makefile:38-40)"""
    s = hnap + '/src'
    lq = FPGA + '/ref/src/liquid-dsp'
    cflags = ['-std=gnu11', '-O2', '-g', '-fcommon', '-Wall', '-Wno-unused-variable', '-Wno-unused-but-set-variable',
              '-DMAC_ENABLE_TAP_DEV', '-I' + SW, '-I' + hnap, '-I' + s, '-I' + s + '/mac', '-I' + s + '/phy',
              '-I' + s + '/platform', '-I' + s + '/util', '-I' + FPGA + '/ref/prefix/include', '-march=armv7-a',
              '-pthread']
    lcflags = ['-std=gnu11', '-O2', '-march=armv7-a', '-I' + lq, '-I' + lq + '/include']
    return cflags, lcflags, ['-static', '-pthread'], ['-lm', '-lpthread', '-ldl']


def mengen_abweichung(ist, soll):
    return (sorted((Counter(soll) - Counter(ist)).elements()), sorted((Counter(ist) - Counter(soll)).elements()))


def pruefe_schalter(makefile=None):
    """Z: ARM_CFLAGS, ARM_LCFLAGS, ARM_LDFLAGS als Menge, ARM_LIBS mit Reihenfolge gleich der Planvorgabe"""
    mv = make_var(['ARM_CFLAGS', 'ARM_LCFLAGS', 'ARM_LDFLAGS', 'ARM_LIBS', 'HNAP'], makefile=makefile)
    cflags, lcflags, binden, libs = plan_schalter(mv['HNAP'])
    w = {}
    for name, soll, geordnet in (('ARM_CFLAGS', cflags, False), ('ARM_LCFLAGS', lcflags, False),
                                 ('ARM_LDFLAGS', binden, False), ('ARM_LIBS', libs, True)):
        ist = mv[name].split()
        fehlt, zuviel = mengen_abweichung(ist, soll)
        w[name] = {'ok': not fehlt and not zuviel and (ist == soll or not geordnet), 'fehlt': fehlt,
                   'zuviel': zuviel, 'ist': ist if name in ('ARM_LDFLAGS', 'ARM_LIBS') else len(ist)}
    return all(v['ok'] for v in w.values()), w


def befehls_soll(mv):
    """Soll je Ziel: (art, Eingaben in Planreihenfolge) nach Aufgabe 4/5 (KORREKTURPLAN.md:339-340)"""
    out, hnap = mv['ARM_OUT'], mv['HNAP']
    lq = FPGA + '/ref/src/liquid-dsp'
    liq = [out + '/obj/liquid_crc.o', out + '/obj/liquid_byte_utilities.o']
    soll = {liq[0]: ('liquid', [lq + '/src/fec/src/crc.c']),
            liq[1]: ('liquid', [lq + '/src/utility/src/byte_utilities.c']),
            out + '/hnap_pl': ('programm', quellen_hnap_pl(hnap) + liq)}
    for t in ('hnapctl', 'iqcap', 'iqplay'):
        soll[out + '/' + t] = ('werkzeug', quellen_tool(t))
    return soll


def pruefe_befehle(makefile=None, extra=()):
    """Z: make -n -B arm-static. Jedes Rezept mit $(ARM_CC) beginnt mit ARM_CHECK (Aufgabe 2; ARM_CHECK im Wortlaut
    der Aufgabe), jeder Compileraufruf hat genau die Schalter aus Aufgabe 3/4, die Eingaben aus Aufgabe 4/5 in
    Planreihenfolge und die Bibliotheken -lm -lpthread -ldl hinter allen Eingaben."""
    mv = make_var(['ARM_CC', 'ARM_CHECK', 'ARM_OUT', 'HNAP', 'ARM_TRIPLET', 'ARM_VERSION'], makefile=makefile)
    cc, chk = mv['ARM_CC'], norm(mv['ARM_CHECK'])
    cflags, lcflags, binden, libs = plan_schalter(mv['HNAP'])
    plan_check = ('test "$(%s -dumpmachine)" = %s && test "$(%s -dumpversion)" = %s || ' %
                  (cc, mv['ARM_TRIPLET'], cc, mv['ARM_VERSION']))
    check_wortlaut = chk.startswith(plan_check) and chk.endswith('exit 1; }')
    soll = befehls_soll(mv)
    rc, zeilen, se = make_n_zeilen(makefile, extra)
    fehler, gesehen, segment, checks = [], [], [], 0
    for z in zeilen:
        t = z.split()
        if z == chk:
            checks += 1
            segment.append('ARM_CHECK')
            continue
        if not t or t[0] != cc:
            segment.append(t[0] if t else '')
            continue
        args, ziel, opts, eing, libs_ist, i, letzte_eingabe, erste_lib = t[1:], None, [], [], [], 0, -1, None
        while i < len(args):
            a = args[i]
            if a == '-o' and i + 1 < len(args):
                ziel = args[i + 1]
                i += 2
                continue
            if a.startswith('-l'):
                libs_ist.append(a)
                erste_lib = i if erste_lib is None else erste_lib
            elif a.startswith('-'):
                opts.append(a)
            else:
                eing.append(a)
                letzte_eingabe = i
            i += 1
        kurz = os.path.relpath(ziel, mv['ARM_OUT']) if ziel else None
        gesehen.append(kurz)
        if not segment or segment[0] != 'ARM_CHECK':
            fehler.append({'ziel': kurz, 'erste_rezeptzeile': segment[:1] or ['(keine)'], 'rezept_davor': segment})
        segment = []
        if ziel not in soll:
            fehler.append({'ziel': kurz, 'unerwartet': True})
            continue
        art, eingaben = soll[ziel]
        if art == 'liquid':
            o_soll, l_soll = lcflags + ['-c'], []
        else:
            o_soll = cflags + (['-I' + SW + '/tools'] if art == 'werkzeug' else []) + binden
            l_soll = libs
        fehlt, zuviel = mengen_abweichung(opts, o_soll)
        lib_ok = libs_ist == l_soll and (not l_soll or erste_lib > letzte_eingabe)
        if fehlt or zuviel or eing != eingaben or not lib_ok:
            fehler.append({'ziel': kurz, 'schalter_fehlt': fehlt, 'schalter_zuviel': zuviel,
                           'eingaben_gleich_plan': eing == eingaben,
                           'eingaben_abweichend': [os.path.basename(x) for x in eing if x not in eingaben][:4] +
                           ['-' + os.path.basename(x) for x in eingaben if x not in eing][:4],
                           'bibliotheken': libs_ist, 'bibliotheken_zuletzt': lib_ok})
    ziele_soll = sorted(os.path.relpath(z, mv['ARM_OUT']) for z in soll)
    ok = (rc == 0 and check_wortlaut and not fehler and sorted(gesehen) == ziele_soll and len(gesehen) == len(soll)
          and checks == len(soll) and not segment)
    return ok, {'rc': rc, 'arm_check_wortlaut_aufgabe_2': check_wortlaut, 'arm_check_zeilen': checks,
                'compileraufrufe': gesehen, 'fehler': fehler[:6], 'rest': segment}


def pruefe_unabhaengig(makefile=None):
    """Z: make -n -B arm-static ist unabhaengig von PATCHED, STATIC_LIQUID, CROSS, LIQUID_PREFIX und OUT
    (Aufgabe 5, KORREKTURPLAN.md:340: "unabhaengig von PATCHED"; Ziel: "bestehende Variablen unveraendert")"""
    rc0, z0, _ = make_n_zeilen(makefile)
    lp, ko = 'LIQUID_PREFIX=' + B + '/kein_liquid_prefix', 'OUT=' + B + '/kein_out'
    varianten = (('PATCHED=1',), ('STATIC_LIQUID=1',), ('CROSS=arm-linux-gnueabihf-',), (lp,), (ko,),
                 ('PATCHED=1', 'STATIC_LIQUID=1', 'CROSS=arm-linux-gnueabihf-', lp, ko))
    res = {}
    for v in varianten:
        rc, z, _ = make_n_zeilen(makefile, v)
        name = 'alle' if len(v) > 1 else v[0].split('=')[0]
        res[name] = {'rc': rc, 'gleich': z == z0,
                     'abweichend': [x[:90] for x in z if x not in z0][:3] + ['-' + x[:90] for x in z0 if x not in z][:3]}
    return rc0 == 0 and bool(z0) and all(v['rc'] == 0 and v['gleich'] for v in res.values()), \
        {'zeilen_vorgabe': len(z0), 'varianten': res}


def pruefe_liquid_objekte(out):
    """Z: die liquid-Objekte tragen die armv7-a-Attribute (readelf -A); Tag_CPU_arch des Programms belegt das nicht,
    weil libc.a v7 mitbringt (ap53.md §6), und die liquid-Objekte haben kein DWARF"""
    w = {}
    for n in ('liquid_crc.o', 'liquid_byte_utilities.o'):
        p = os.path.join(out, 'obj', n)
        rc, a = sh(['readelf', '-A', p])
        z = [x.strip() for x in a.splitlines()]
        w[n] = {'rc': rc, 'cpu': [x for x in z if x.startswith(('Tag_CPU_name', 'Tag_CPU_arch:'))],
                'ok': rc == 0 and os.path.isfile(p) and 'Tag_CPU_name: "7-A"' in z and 'Tag_CPU_arch: v7' in z
                and 'Tag_ABI_VFP_args: VFP registers' in z}
    return all(v['ok'] for v in w.values()), w


def bewerte_folge(folge):
    """Z: Reihenfolge im Lauf (Protokoll aus Attrappe und mkdir-Huelle): vor jedem Uebersetzen kommen als Erstes
    -dumpmachine und -dumpversion (ARM_CHECK erste Befehlszeile, Aufgabe 2), erst danach mkdir"""
    fehler, seg, n = [], [], 0
    for z in folge:
        if z.startswith('cc ') and z not in ('cc -dumpmachine', 'cc -dumpversion'):
            n += 1
            if seg[:2] != ['cc -dumpmachine', 'cc -dumpversion']:
                fehler.append({'uebersetzen_nr': n, 'davor': [x[:60] for x in seg]})
            seg = []
        else:
            seg.append(z)
    return n == 6 and not fehler and not seg, {'uebersetzungen': n, 'fehler': fehler[:3], 'rest': seg,
                                                'eintraege': len(folge)}


def pruefe_variante(makefile, ziel, vergleich):
    """Z: echter Bau mit PATCHED=1 STATIC_LIQUID=1 CROSS=... LIQUID_PREFIX=<fehlt> OUT=<ziel>/kein_out nach
    <ziel>/arm_out: hnap_pl ist die ungepatchte Variante mit pl_fs_shim.c (DWARF: genau die 18 eigenen Quellen),
    nichts entsteht unter OUT, und die vier Programme sind bytegleich denen in <vergleich>"""
    shutil.rmtree(ziel, ignore_errors=True)
    os.makedirs(ziel)
    out, kein_out = os.path.join(ziel, 'arm_out'), os.path.join(ziel, 'kein_out')
    hnap = make_var(['HNAP'], makefile=makefile)['HNAP']
    rc, o = baue_arm(out, makefile=makefile, extra=['PATCHED=1', 'STATIC_LIQUID=1', 'CROSS=arm-linux-gnueabihf-',
                                                    'LIQUID_PREFIX=' + os.path.join(ziel, 'kein_liquid_prefix'),
                                                    'OUT=' + kein_out])
    open(ziel + '.log', 'w').write(o)
    okd, wd = pruefe_dwarf(os.path.join(out, 'hnap_pl'), quellen_hnap_pl(hnap)) if rc == 0 else (False, {})
    gleich = {p: os.path.isfile(os.path.join(out, p)) and os.path.isfile(os.path.join(vergleich, p)) and
              sha_datei(os.path.join(out, p)) == sha_datei(os.path.join(vergleich, p)) for p in PROGRAMME}
    ok = rc == 0 and okd and all(gleich.values()) and not os.path.exists(kein_out)
    return ok, {'rc': rc, 'dwarf_ok': okd, 'dwarf_fehlt': wd.get('fehlt'), 'bytegleich': gleich,
                'out_angelegt': os.path.exists(kein_out), 'out_dateien': objekte_unter(kein_out)[:4],
                'fehler': [z for z in o.splitlines() if 'error' in z or 'undefined reference' in z][:2]}


def wirkung(var, makefile):
    """(entfernt, hinzu) einer Makefile-Variablen im Mutanten gegenueber dem geprueften sw/Makefile"""
    a = make_var([var])[var].split()
    b = make_var([var], makefile=makefile)[var].split()
    fehlt, zuviel = mengen_abweichung(b, a)
    return fehlt, zuviel


# ------------------------------------------------------------------------------------------------ ELF-Pruefung (K2)
def pruefe_statisch(p):
    """Pruefung aus K2 fuer eine Datei; Rueckgabe (ok, Einzelwerte)"""
    w = {'datei': os.path.relpath(p, FPGA) if p.startswith(FPGA) else p}
    if not os.path.isfile(p):
        w['fehlt'] = True
        return False, w
    rc, f = sh(['file', p])
    f = f.strip()
    w['file'] = f.split(': ', 1)[-1][:160]
    w['file_elf32_arm_eabi5_exec'] = 'ELF 32-bit LSB executable, ARM, EABI5' in f
    w['file_statically_linked'] = 'statically linked' in f
    rc, l = sh(['readelf', '-lW', p])
    typen, drin = [], False
    for z in l.splitlines():
        if z.startswith('Program Headers:'):
            drin = True
            continue
        if drin:
            if not z.strip():
                break
            t = z.split()[0]
            if t != 'Type':
                typen.append(t)
    w['phdr_typen'] = typen
    w['interp'] = 'INTERP' in typen
    w['dynamic_phdr'] = 'DYNAMIC' in typen
    rc, d = sh(['readelf', '-dW', p])
    w['readelf_d'] = d.strip()[:80]
    w['keine_dynamische_sektion'] = 'There is no dynamic section in this file.' in d
    w['needed'] = re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]', d)
    rc, a = sh(['readelf', '-A', p])
    zeilen = [z.strip() for z in a.splitlines()]
    w['tag_cpu_arch_v7'] = 'Tag_CPU_arch: v7' in zeilen
    w['tag_abi_vfp_args_vfp'] = 'Tag_ABI_VFP_args: VFP registers' in zeilen
    ok = (w['file_elf32_arm_eabi5_exec'] and w['file_statically_linked'] and not w['interp'] and
          not w['dynamic_phdr'] and w['keine_dynamische_sektion'] and not w['needed'] and w['tag_cpu_arch_v7'] and
          w['tag_abi_vfp_args_vfp'])
    return ok, w


def nm_syms(p, nm='nm'):
    rc, o = sh([nm, p])
    out = []
    for z in o.splitlines():
        t = z.split()
        if len(t) == 3:
            out.append((t[1], t[2]))
        elif len(t) == 2:
            out.append((t[0], t[1]))
    return rc, out


def dwarf_cus(p):
    """Uebersetzungseinheiten (Name, Erzeuger) aus readelf --debug-dump=info --dwarf-depth=1"""
    rc, o = sh(['readelf', '--debug-dump=info', '--dwarf-depth=1', p], timeout=300)
    cus, cur = [], None
    for z in o.splitlines():
        if '(DW_TAG_compile_unit)' in z:
            cur = {'name': None, 'producer': None}
            cus.append(cur)
        elif cur is not None and 'DW_AT_producer' in z and cur['producer'] is None:
            cur['producer'] = z.split('): ', 1)[-1].strip() if '): ' in z else z.split(':', 1)[-1].strip()
        elif cur is not None and re.search(r'\bDW_AT_name\b', z) and cur['name'] is None:
            cur['name'] = z.split('): ', 1)[-1].strip() if '): ' in z else z.split(':', 1)[-1].strip()
    return cus


ERZEUGER_SOLL = ('GNU C11 11.2.0', '-march=armv7-a', '-mfloat-abi=hard', '-mfpu=neon', '-O2', '-g', '-std=gnu11',
                 '-fcommon')


def pruefe_dwarf(p, quellen):
    """jede eigene Quelle ist genau eine CU mit den Schaltern aus ARM_CFLAGS (Erzeuger-Zeichenkette von gcc 11.2)"""
    cus = dwarf_cus(p)
    eigen = {}
    for c in cus:
        n = c['name'] or ''
        if n in quellen:
            eigen.setdefault(n, []).append(c['producer'] or '')
    fehlt = sorted(set(quellen) - set(eigen))
    doppelt = sorted(n for n, v in eigen.items() if len(v) != 1)
    falsch = {}
    for n, v in eigen.items():
        prod = ' ' + v[0] + ' '
        miss = [s for s in ERZEUGER_SOLL if (' ' + s + ' ') not in prod and not (s.startswith('-march=') and
                                                                                 (' ' + s + '+') in prod)]
        if miss:
            falsch[os.path.basename(n)] = miss
    ok = bool(eigen) and not fehlt and not doppelt and not falsch
    beispiel = next(iter(eigen.values()))[0] if eigen else None
    return ok, {'cus_gesamt': len(cus), 'eigene_cus': len(eigen), 'soll': len(quellen),
                'fehlt': [os.path.basename(x) for x in fehlt], 'falsche_schalter': falsch, 'beispiel': beispiel}


def quellen_hnap_pl(hnap):
    s = os.path.join(hnap, 'src')
    q = [os.path.join(SW, f) for f in ('hnap_pl_main.c', 'phy_pl_bs.c', 'phy_pl_ue.c', 'pl_common.c', 'pl_tbs.c',
                                       'pl_event_loop.c', 'pl_radio.c', 'pl_io_uio.c', 'pl_fs_shim.c')]
    q += [os.path.join(s, 'mac', f) for f in ('mac_bs.c', 'mac_ue.c', 'mac_channels.c', 'mac_messages.c',
                                              'mac_common.c', 'mac_fragmentation.c', 'tap_dev.c')]
    q += [os.path.join(s, 'util', f) for f in ('log.c', 'ringbuf.c')]
    return q


def quellen_tool(t):
    return [os.path.join(SW, 'tools', t + '.c'), os.path.join(SW, 'tools', 'hnap_tools.c'),
            os.path.join(SW, 'pl_io_uio.c')]


def objekte_unter(d):
    out = []
    if os.path.isdir(d):
        for w, _, fs in os.walk(d):
            out += [os.path.relpath(os.path.join(w, f), d) for f in fs]
    return sorted(out)


def execve_liste(strace_datei):
    """(programm, argv) je execve aus einer strace -f -s 512 -e trace=execve Mitschrift (nur erfolgreiche)"""
    out = []
    for z in open(strace_datei, errors='replace'):
        m = re.search(r'execve\("([^"]*)", \[(.*?)\](?:, 0x[0-9a-f]+ /\* \d+ vars \*/)?\) = (-?\d+)', z)
        if m and m.group(3) == '0':
            argv = re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2))
            out.append((m.group(1), argv))
    return out


COMPILER_RE = re.compile(r'(gcc|cc1|cc1plus|collect2|as|ld|ld\.bfd|ld\.gold|cpp|g\+\+)$')


# ------------------------------------------------------------------------------------------------ Z: Konstanten
def gruppe_z(mv):
    tv2 = {}
    for i, z in enumerate(open(TV2_TOOLCHAIN, encoding='utf-8', errors='replace'), 1):
        m = re.match(r'^(CROSS_CC|CROSS_TRIPLET|CROSS_VERSION)=(.*)$', z.strip())
        if m:
            tv2[m.group(1)] = (m.group(2), i)
    gleich = (tv2.get('CROSS_CC', ('',))[0] == mv['ARM_CC'] and tv2.get('CROSS_TRIPLET', ('',))[0] == mv['ARM_TRIPLET']
              and tv2.get('CROSS_VERSION', ('',))[0] == mv['ARM_VERSION'])
    add('Z', 'z_makefile_konstanten_gleich_tv2_toolchain_conf', gleich,
        {'tv2': {k: '%s (Zeile %d)' % v for k, v in tv2.items()},
         'makefile': {k: mv[k] for k in ('ARM_CC', 'ARM_TRIPLET', 'ARM_VERSION', 'ARM_OUT')}})
    rc1, o1 = sh([mv['ARM_CC'], '-dumpmachine'])
    rc2, o2 = sh([mv['ARM_CC'], '-dumpversion'])
    add('Z', 'z_vitis_gcc_meldet_triplett_und_version', rc1 == 0 and rc2 == 0 and o1.strip() == mv['ARM_TRIPLET']
        and o2.strip() == mv['ARM_VERSION'], {'dumpmachine': o1.strip(), 'dumpversion': o2.strip()})
    # Nachschaerfung 2026-11-25: Planaufgaben 2-5 als Befehle (statisch, make -n, nichts wird gebaut)
    ok, w = pruefe_schalter()
    add('Z', 'z_schaltersaetze_wie_plan_aufgaben_3_4', ok, w)
    ok, w = pruefe_befehle()
    add('Z', 'z_befehle_make_n_arm_check_zuerst_schalter_quellen_bibliotheken_wie_plan', ok, w)
    ok, w = pruefe_unabhaengig()
    add('Z', 'z_make_n_arm_static_unabhaengig_von_patched_static_liquid_cross_liquid_prefix_out', ok, w)


# ------------------------------------------------------------------------------------------------ K1
def gruppe_k1():
    basis_mk = BASIS + '/tree/sw/Makefile'
    # Z: bestehende Zeilen 1-67 unveraendert bis auf .PHONY (Zeile 44) und den Kopfkommentar Zeile 4 (Nachschaerfung
    # 2026-11-25: Zielbau arm-static statt des dynamischen CROSS-Baus, docs/11:280-291 R8; Wortlaut fest, gleiche
    # Zeilenzahl, damit alle Zeilenangaben sw/Makefile:1-67 gueltig bleiben), Rest angehaengt
    alt = open(basis_mk).read().splitlines()
    neu = open(os.path.join(SW, 'Makefile')).read().splitlines()
    anders = [i + 1 for i in range(len(alt)) if i >= len(neu) or alt[i] != neu[i]]
    phony_ok = (anders == [4, 44] and neu[43] == '.PHONY: all gen clean arm-static' and
                alt[43] == '.PHONY: all gen clean' and alt[3] == ZEILE4_BASIS and neu[3] == ZEILE4_NEU)
    add('Z', 'z_makefile_bestehende_zeilen_unveraendert_phony_ergaenzt', phony_ok and len(neu) > len(alt),
        {'basis_zeilen': len(alt), 'neu_zeilen': len(neu), 'geaenderte_basiszeilen': anders,
         'zeile_4': neu[3] if len(neu) > 3 else None, 'zeile_44': neu[43] if len(neu) > 43 else None})
    # Z: bestehende Ziele erzeugen dieselben Befehle wie mit dem Basis-Makefile (make -n, es wird nichts gebaut)
    res = {}
    for name, args in (('nativ', []), ('patch', ['PATCHED=1']), ('statisch', ['STATIC_LIQUID=1']),
                       ('cross', ['CROSS=arm-linux-gnueabihf-']), ('gen', ['gen']), ('clean', ['clean'])):
        ra, oa = sh(['make', '-n', '-B', '--no-print-directory', '-C', SW, 'HERE=' + SW] + args)
        rb, ob = sh(['make', '-n', '-B', '--no-print-directory', '-C', SW, '-f', basis_mk, 'HERE=' + SW] + args)
        res[name] = {'rc': (ra, rb), 'gleich': oa == ob, 'zeilen': len(oa.splitlines())}
    add('Z', 'z_bestehende_ziele_befehle_gleich_basis_make_n', all(v['rc'] == (0, 0) and v['gleich'] and v['zeilen']
                                                                    for v in res.values()), res)
    # K1: Bau
    t = time.time()
    rc, o = sh(['make', '-C', SW, '-B', 'arm-static'], timeout=900)
    dt = round(time.time() - t, 1)
    open(os.path.join(B, 'k1_arm_static.log'), 'w').write(o)
    ew = eigene_warnungen(o)
    hw = hnap_warnungen(o)
    add('K1', 'k1_make_arm_static_exit0_ohne_eigene_warnung', rc == 0 and not ew,
        {'rc': rc, 'sekunden': dt, 'eigene_warnungen': len(ew), 'auszug': ew[:3],
         'ausgenommen_hnap4plutosdr': len(hw), 'hnap_auszug': [h.split('/HNAP4PlutoSDR/')[-1][:90] for h in hw[:4]],
         'protokoll': 'tb/ap53/build/k1_arm_static.log'})
    rcq, oq = sh(['make', '-q', '-C', SW, 'arm-static'])
    add('K1', 'k1_make_q_arm_static_exit0', rcq == 0, {'rc': rcq})
    st = os.path.join(B, 'k1_zweiter_aufruf.strace')
    rc2, o2 = sh(['strace', '-f', '-qq', '-s', '512', '-e', 'trace=execve', '-o', st, 'make', '-C', SW, 'arm-static'])
    ex = execve_liste(st) if os.path.exists(st) else []
    progs = [os.path.basename(p) for p, _ in ex]
    comp = [p for p, a in ex if COMPILER_RE.search(os.path.basename(p)) or '/opt/Xilinx/' in p]
    nichts = "Nothing to be done for 'arm-static'" in o2
    add('K1', 'k1_zweiter_aufruf_fuehrt_keinen_compiler_aus', rc2 == 0 and bool(ex) and not comp and nichts,
        {'rc': rc2, 'execve': progs, 'compiler_aufrufe': comp, 'make_meldung': [z for z in o2.splitlines()
                                                                               if 'Nothing' in z]})
    # Z (Nachschaerfung): echter Bau mit allen bestehenden Variablen gesetzt -> ungepatcht mit Shim, bytegleich
    ok, w = pruefe_variante(None, os.path.join(B, 'k1_variante'), ARM_OUT)
    add('Z', 'z_arm_static_mit_patched_static_liquid_cross_liquid_prefix_out_bytegleich_ungepatcht', ok, w)
    # Information (Nachschaerfung, ap53.md §3): TETRA uebersetzt mit -Wextra (TV2/sw/Makefile:249); Plan Aufgabe 3
    # nimmt die Warnschalter des nativen Baus (sw/Makefile:34). Messung: eigene Quellen mit -Wextra (nur Syntax)
    mv = make_var(['ARM_CC', 'ARM_CFLAGS'])
    eigene = [os.path.join(SW, f) for f in ('hnap_pl_main.c', 'phy_pl_bs.c', 'phy_pl_ue.c', 'pl_common.c', 'pl_tbs.c',
                                            'pl_event_loop.c', 'pl_radio.c', 'pl_io_uio.c', 'pl_fs_shim.c')]
    eigene += [os.path.join(SW, 'tools', t + '.c') for t in ('hnap_tools', 'hnapctl', 'iqcap', 'iqplay')]
    ausg, rcs = '', []
    for q in eigene:
        rcq, oq = sh([mv['ARM_CC']] + mv['ARM_CFLAGS'].split() + ['-I' + SW + '/tools', '-Wextra', '-fsyntax-only', q])
        ausg += oq
        rcs.append(rcq)
    ew = eigene_warnungen(ausg)
    add('K1', 'k1_info_eigene_quellen_mit_wextra', True, {'quellen': len(eigene), 'rc_ungleich_0': sum(1 for r in rcs if r),
                                                         'eigene_meldungen': len(ew), 'auszug': ew[:3]}, hart=False)
    # Z: Voraussetzungen (make -q/-n -W: "was waere, wenn die Datei neu waere"; nichts wird geaendert)
    voraus = {}
    alle4 = sorted(PROGRAMME)
    faelle = [('hnap_regs.h', alle4), ('pl_radio.h', alle4), ('pl_io.h', alle4), ('gen/symtab_v1.h', alle4),
              ('tools/hnap_tools.h', alle4), ('tools/hnap_tools.c', ['hnapctl', 'iqcap', 'iqplay']),
              ('tools/iqcap.c', ['iqcap']), ('pl_radio.c', ['hnap_pl']), ('pl_io_uio.c', alle4),
              ('../ref/src/liquid-dsp/src/fec/src/crc.c', ['hnap_pl', 'obj/liquid_crc.o'])]
    ok_v = True
    for f, soll in faelle:
        p = os.path.normpath(os.path.join(SW, f))
        rq, _ = sh(['make', '-q', '-C', SW, '-W', p, 'arm-static'])
        rn, on = sh(['make', '-n', '--no-print-directory', '-C', SW, '-W', p, 'arm-static'])
        ziele = sorted(set(os.path.relpath(m, ARM_OUT) for m in re.findall(r' -o (\S+)', on)))
        voraus[f] = {'make_q_rc': rq, 'neu_zu_bauen': ziele}
        ok_v = ok_v and rq == 1 and ziele == sorted(soll)
    add('Z', 'z_voraussetzungen_kopfdateien_quellen_make_q_W', ok_v, voraus)


# ------------------------------------------------------------------------------------------------ K2, K3
def gruppe_k2_k3(mv, hnap):
    namen = sorted(os.listdir(ARM_OUT)) if os.path.isdir(ARM_OUT) else []
    dateien = sorted(n for n in namen if os.path.isfile(os.path.join(ARM_OUT, n)))
    add('K2', 'k2_genau_vier_programme_in_sw_build_arm_static', dateien == sorted(PROGRAMME),
        {'dateien': dateien, 'verzeichnisse': sorted(set(namen) - set(dateien)),
         'objekte': objekte_unter(os.path.join(ARM_OUT, 'obj'))})
    kernel = {}
    for p in PROGRAMME:
        ok, w = pruefe_statisch(os.path.join(ARM_OUT, p))
        add('K2', 'k2_%s_statisch_armv7_vfp' % p, ok, w)
        m = re.search(r'for GNU/Linux ([0-9.]+)', w.get('file', ''))
        kernel[p] = m.group(1) if m else None
    add('K2', 'k2_info_elf_kernel_mindestversion', True, kernel, hart=False)
    # Z (Nachschaerfung): liquid-Objekte armv7-a (Aufgabe 4); Tag_CPU_arch des Programms und DWARF belegen das nicht
    ok, w = pruefe_liquid_objekte(ARM_OUT)
    add('Z', 'z_liquid_objekte_readelf_A_armv7a_7A', ok, w)
    # Z: DWARF-Erzeuger der eigenen Uebersetzungseinheiten
    for p in PROGRAMME:
        q = quellen_hnap_pl(hnap) if p == 'hnap_pl' else quellen_tool(p)
        ok, w = pruefe_dwarf(os.path.join(ARM_OUT, p), q)
        add('Z', 'z_dwarf_erzeuger_%s_11_2_armv7a_hard' % p, ok, w)
    # K3 nm
    nm_arm = os.path.join(os.path.dirname(mv['ARM_CC']), 'arm-linux-gnueabihf-nm')
    syms = {p: nm_syms(os.path.join(ARM_OUT, p)) for p in PROGRAMME}
    syms_arm = {p: nm_syms(os.path.join(ARM_OUT, p), nm_arm) for p in PROGRAMME}
    rc, hp = syms['hnap_pl']
    ofdm = [(t, n) for t, n in hp if 'ofdmframesync' in n]
    add('K3', 'k3_hnap_pl_ofdmframesync_nur_T_ofdmframesync_destroy', rc == 0 and ofdm == [('T', 'ofdmframesync_destroy')],
        {'nm_rc': rc, 'treffer': ['%s %s' % x for x in ofdm]})
    def typ(liste, name):
        return sorted(set(t for t, n in liste if n == name))
    w = {n: typ(hp, n) for n in ('pl_radio_worker_start', 'pl_clk_guard_ok')}
    add('K3', 'k3_hnap_pl_definiert_pl_radio_worker_start_pl_clk_guard_ok', all(v == ['T'] for v in w.values()), w)
    rc, hc = syms['hnapctl']
    w = {n: typ(hc, n) for n in ('hnap_adi_setup', 'hnap_gesund')}
    add('K3', 'k3_hnapctl_definiert_hnap_adi_setup_hnap_gesund', rc == 0 and all(v == ['T'] for v in w.values()), w)
    u = {p: {'nm': len([1 for t, n in syms[p][1] if t == 'U']), 'arm_nm': len([1 for t, n in syms_arm[p][1] if t == 'U']),
             'symbole': len(syms[p][1]), 'rc': (syms[p][0], syms_arm[p][0])} for p in PROGRAMME}
    add('K3', 'k3_kein_symbol_typ_U_in_vier_programmen', all(v['nm'] == 0 and v['arm_nm'] == 0 and v['symbole'] > 1000
                                                           and v['rc'] == (0, 0) for v in u.values()), u)
    # Beleg fuer RTLD_NEXT (docs/abweichungen/ap53.md): dlsym ist statisch aus libc.a gebunden, liquid nur CRC
    dl = ['%s %s' % (t, n) for t, n in hp if n in ('dlsym', '__libc_dlsym', 'dlopen')]
    liq = sorted(set(n for t, n in hp if t in 'TtWw' and n.startswith(('crc_', 'liquid_', 'ofdm', 'fec_', 'crc'))))
    add('K3', 'k3_info_nm_beleg_dlsym_und_liquid_teil', True, {'dlsym': dl, 'liquid_symbole': liq[:20]}, hart=False)


# ------------------------------------------------------------------------------------------------ K4
def schreibe_attrappe(pfad, triplett, version, echt, log, folge=None):
    open(pfad, 'w').write('#!/bin/sh\n# Attrappen-Compiler (tb/ap53 K4): meldet %s %s, reicht sonst an %s weiter\n'
                          'echo "$*" >> "%s"\n%scase "$1" in\n  -dumpmachine) echo %s; exit 0 ;;\n'
                          '  -dumpversion) echo %s; exit 0 ;;\nesac\nexec "%s" "$@"\n' %
                          (triplett, version, echt, log, ('echo "cc $*" >> "%s"\n' % folge) if folge else '',
                           triplett, version, echt))
    os.chmod(pfad, 0o755)


def mutant_anhang(name, text):
    """Mutanten-Kopie tb/ap53/build/k4/Makefile.<name>: das gepruefte sw/Makefile unveraendert plus angehaengter Text.
    Eine spaetere Zuweisung (:=) gilt fuer alle Rezepte (Rezepte werden erst beim Ausfuehren expandiert), eine
    spaetere Regel mit Rezept ersetzt das Rezept des Ziels. So haengt der Mutant nicht am Wortlaut des Makefiles;
    ob er wirkt, prueft jeder Selbsttest eigens (wirkung() bzw. make -n)."""
    ziel = os.path.join(B, 'k4', 'Makefile.' + name)
    s = open(os.path.join(SW, 'Makefile')).read()
    open(ziel, 'w').write(s + '\n# ---- Mutant %s (tb/ap53/run_ap53.py) ----\n%s\n' % (name, text))
    return ziel


def baue_arm(out, extra=None, makefile=None, strace=None, env=None, ziele=None):
    shutil.rmtree(out, ignore_errors=True)
    cmd = ['make', '-C', SW]
    if makefile:
        cmd += ['-f', makefile, 'HERE=' + SW]
    cmd += (ziele or ['arm-static']) + ['ARM_OUT=' + out] + (extra or [])
    if strace:
        cmd = ['strace', '-f', '-qq', '-s', '512', '-e', 'trace=execve', '-o', strace] + cmd
    return sh(cmd, timeout=900, env=env)


def attrappen_bau(name, triplett, version, echt, makefile=None, folge=False):
    """Bau mit Attrappen-Compiler nach tb/ap53/build/k4/att_<name>; mit folge=True zusaetzlich eine mkdir-Huelle im
    Suchpfad, die mit der Attrappe in eine gemeinsame Folge-Datei schreibt (Reihenfolge der Rezeptzeilen im Lauf)"""
    g = os.path.join(B, 'k4')
    cc = os.path.join(g, 'cc_' + name)
    log = cc + '.aufrufe'
    fl = cc + '.folge' if folge else None
    for f in (log, fl):
        if f and os.path.exists(f):
            os.remove(f)
    schreibe_attrappe(cc, triplett, version, echt, log, fl)
    env = None
    if folge:
        pd = os.path.join(g, 'pfad_' + name)
        os.makedirs(pd, exist_ok=True)
        md = os.path.join(pd, 'mkdir')
        open(md, 'w').write('#!/bin/sh\n# mkdir-Huelle (tb/ap53): protokolliert die Reihenfolge, reicht an %s weiter\n'
                            'echo "mkdir $*" >> "%s"\nexec "%s" "$@"\n' % (MKDIR, fl, MKDIR))
        os.chmod(md, 0o755)
        env = dict(ENV_C, PATH=pd + os.pathsep + ENV_C.get('PATH', '/usr/bin:/bin'))
    out = os.path.join(g, 'att_' + name)
    rc, o = baue_arm(out, extra=['ARM_CC=' + cc], makefile=makefile, env=env)
    aufrufe = open(log).read().splitlines() if os.path.exists(log) else []
    fz = open(fl).read().splitlines() if fl and os.path.exists(fl) else []
    return cc, out, rc, aufrufe, fz


def gruppe_k4(mv, hnap):
    g = os.path.join(B, 'k4')
    shutil.rmtree(g, ignore_errors=True)
    os.makedirs(g)
    # a) hnapctl mit demselben Compiler und denselben Schaltern, aber ohne -static
    dyn = os.path.join(g, 'dyn')
    os.makedirs(dyn)
    cmd = '%s %s -I%s/tools -pthread -o %s/hnapctl %s/tools/hnapctl.c %s/tools/hnap_tools.c %s/pl_io_uio.c %s' % (
        mv['ARM_CC'], mv['ARM_CFLAGS'], SW, dyn, SW, SW, SW, mv['ARM_LIBS'])
    rc, o = sh(cmd)
    ok, w = pruefe_statisch(os.path.join(dyn, 'hnapctl'))
    add('K4', 'k4a_dynamisch_gebundenes_hnapctl_abgelehnt', rc == 0 and not ok and (w.get('interp') or w.get('needed')),
        {'bau_rc': rc, 'pruefung_ok': ok, 'interp': w.get('interp'), 'needed': w.get('needed'),
         'dynamic_phdr': w.get('dynamic_phdr'), 'file': w.get('file', '')[:110]})
    rcn, us = nm_syms(os.path.join(dyn, 'hnapctl'))
    nu = len([1 for t, n in us if t == 'U'])
    add('K3', 'k3_gegenprobe_dynamisches_hnapctl_hat_U_symbole', rcn == 0 and nu > 0, {'U': nu})
    # b) Makefile-Mutant ohne -static (angehaengte Zuweisung, Wirkung geprueft; Nachschaerfung statt Textstelle)
    mk = mutant_anhang('ohne_static', 'ARM_LDFLAGS := $(filter-out -static,$(ARM_LDFLAGS))')
    wirk = wirkung('ARM_LDFLAGS', mk)
    out = os.path.join(g, 'mut_ohne_static')
    rc, o = baue_arm(out, makefile=mk)
    abgelehnt = {}
    for p in PROGRAMME:
        okp, wp = pruefe_statisch(os.path.join(out, p))
        abgelehnt[p] = {'abgelehnt': not okp, 'interp': wp.get('interp'), 'needed': wp.get('needed')}
    add('K4', 'k4b_makefile_mutant_ohne_static_erkannt', wirk == (['-static'], []) and rc == 0 and
        all(v['abgelehnt'] and v['interp'] for v in abgelehnt.values()),
        {'wirkung_entfernt_hinzu': wirk, 'bau_rc': rc, 'programme': abgelehnt})
    # c) ARM_CC=/usr/bin/gcc
    out = os.path.join(g, 'x')
    st = os.path.join(g, 'x.strace')
    rc, o = baue_arm(out, extra=['ARM_CC=/usr/bin/gcc'], strace=st)
    ex = [(p, a) for p, a in execve_liste(st) if p == '/usr/bin/gcc']
    nur_dump = all(a[1:] in (['-dumpmachine'], ['-dumpversion']) for p, a in ex)
    add('K4', 'k4c_arm_cc_usr_bin_gcc_exit_ungleich_0_vor_objektdatei', rc != 0 and not objekte_unter(out) and ex and nur_dump,
        {'rc': rc, 'dateien_unter_arm_out': objekte_unter(out), 'arm_out_angelegt': os.path.exists(out),
         'gcc_aufrufe': [' '.join(a) for p, a in ex], 'meldung': [z for z in o.splitlines() if 'arm-static:' in z][:1]})
    # Z (Nachschaerfung): bewertet, was K4c bisher nur ausgab - vor ARM_CHECK laeuft nichts, also kein ARM_OUT
    add('Z', 'z_k4c_arm_out_nicht_angelegt', rc != 0 and not os.path.exists(out),
        {'rc': rc, 'arm_out_angelegt': os.path.exists(out)})
    # Z: Attrappen-Compiler (Triplett richtig/Version falsch, Triplett falsch/Version richtig, beides richtig)
    echt = mv['ARM_CC']
    for name, tri, ver, soll_ok in (('falsche_version', mv['ARM_TRIPLET'], '11.3.0', False),
                                    ('falsches_triplett', 'arm-linux-gnueabihf', mv['ARM_VERSION'], False),
                                    ('richtig_positivkontrolle', mv['ARM_TRIPLET'], mv['ARM_VERSION'], True)):
        cc, out, rc, aufrufe, folge = attrappen_bau(name, tri, ver, echt, folge=soll_ok)
        andere = [a for a in aufrufe if a not in ('-dumpmachine', '-dumpversion')]
        if soll_ok:
            # Nachschaerfung: Reihenfolge im Lauf mit mkdir-Huelle (ARM_CHECK vor mkdir und vor dem Compiler)
            okf, wf = bewerte_folge(folge)
            add('Z', 'z_rezeptfolge_im_lauf_arm_check_vor_mkdir_und_compiler', rc == 0 and okf, dict(wf, rc=rc))
            stat_ok = all(pruefe_statisch(os.path.join(out, p))[0] for p in PROGRAMME)
            # ARM_CHECK ist die erste Befehlszeile jedes Rezepts: vor jedem Uebersetzen genau -dumpmachine, -dumpversion
            folge_ok = (len(aufrufe) == 18 and all(aufrufe[i:i + 2] == ['-dumpmachine', '-dumpversion'] and
                                                   aufrufe[i + 2] not in ('-dumpmachine', '-dumpversion')
                                                   for i in range(0, 18, 3)))
            add('Z', 'z_attrappe_%s_baut_statisch_pruefung_vor_jedem_aufruf' % name,
                rc == 0 and stat_ok and len(andere) == 6 and folge_ok,
                {'rc': rc, 'statisch_ok': stat_ok, 'compiler_aufrufe_ausser_dump': len(andere),
                 'folge_dump_dump_uebersetzen_6mal': folge_ok,
                 'ziele': [re.search(r' -o (\S+)', a).group(1).replace(out + '/', '') if ' -o ' in a else a[:40]
                           for a in andere]})
        else:
            add('Z', 'z_attrappe_%s_abbruch_vor_objektdatei' % name, rc != 0 and not objekte_unter(out) and aufrufe
                and not andere, {'rc': rc, 'dateien': objekte_unter(out), 'aufrufe': aufrufe})
    # Z: Mutant ohne ARM_CHECK (ARM_CHECK := :) -> die Pruefung "vor Objektdatei" muss anschlagen
    mk = mutant_anhang('ohne_arm_check', 'ARM_CHECK := :')
    chk_orig = make_var(['ARM_CHECK'])['ARM_CHECK']
    chk_mut = make_var(['ARM_CHECK'], makefile=mk)['ARM_CHECK']
    wirksam = chk_orig.startswith('test ') and chk_mut == ':'
    cc = os.path.join(g, 'cc_falsche_version')
    out = os.path.join(g, 'mut_ohne_arm_check')
    rc, o = baue_arm(out, extra=['ARM_CC=' + cc], makefile=mk)
    obj = objekte_unter(out)
    add('Z', 'z_mutant_ohne_arm_check_erkannt_objekt_entsteht', wirksam and bool(obj),
        {'wirksam': wirksam, 'arm_check_mutant': chk_mut, 'rc': rc, 'dateien': obj[:6]})
    # Z: Mutant ohne -march=armv7-a in ARM_CFLAGS -> DWARF-Pruefung schlaegt an (Tag_CPU_arch allein nicht).
    # Nachschaerfung: angehaengte Zuweisung statt fester Textstelle; erkannt nur, wenn der Mutant wirkt und DWARF ablehnt
    mk = mutant_anhang('ohne_march', 'ARM_CFLAGS := $(filter-out -march=%,$(ARM_CFLAGS))')
    wirk = wirkung('ARM_CFLAGS', mk)
    out = os.path.join(g, 'mut_ohne_march')
    rc, o = baue_arm(out, makefile=mk)
    okd, wd = pruefe_dwarf(os.path.join(out, 'hnap_pl'), quellen_hnap_pl(hnap))
    oks, ws = pruefe_statisch(os.path.join(out, 'hnap_pl'))
    add('Z', 'z_mutant_ohne_march_erkannt_dwarf', wirk == (['-march=armv7-a'], []) and rc == 0 and not okd,
        {'wirkung_entfernt_hinzu': wirk, 'rc': rc, 'dwarf_ok': okd, 'beispiel_erzeuger': wd.get('beispiel'),
         'k2_pruefung_allein': oks, 'tag_cpu_arch_v7': ws.get('tag_cpu_arch_v7')})
    gruppe_k4_selbsttests(mv, hnap)


def gruppe_k4_selbsttests(mv, hnap):
    """Nachschaerfung 2026-11-25: die in der Abnahme (scratch/abnahme_ap53/mutanten.json) ueberlebenden Mutanten
    B, C, D, E, H als Selbsttests der neuen Pruefungen. Jeder Selbsttest besteht nur, wenn der Mutant wirkt bzw.
    lebensfaehig ist (baut) und jede ihm zugeordnete Pruefung ihn ablehnt."""
    g = os.path.join(B, 'k4')
    rc0, z0, _ = make_n_zeilen()
    # B: mkdir vor ARM_CHECK in der liquid_crc.o-Regel (Aufgabe 2: ARM_CHECK erste Befehlszeile)
    mk = mutant_anhang('b_mkdir_vor_arm_check', '$(ARM_OUT)/obj/liquid_crc.o: $(ARM_L)/src/fec/src/crc.c\n'
                       '\tmkdir -p $(@D)\n\t$(ARM_CHECK)\n\t$(ARM_CC) $(ARM_LCFLAGS) -c $< -o $@')
    rcm, zm, _ = make_n_zeilen(mk)
    lebensfaehig = rc0 == 0 and rcm == 0 and sorted(zm) == sorted(z0) and zm != z0
    okb, wb = pruefe_befehle(mk)
    _, _, rca, _, folge = attrappen_bau('mut_b_richtig', mv['ARM_TRIPLET'], mv['ARM_VERSION'], mv['ARM_CC'],
                                        makefile=mk, folge=True)
    okf, wf = bewerte_folge(folge)
    outx = os.path.join(g, 'mut_b_x')
    rcx, _ = baue_arm(outx, extra=['ARM_CC=/usr/bin/gcc'], makefile=mk)
    angelegt = os.path.exists(outx)
    add('Z', 'z_mutant_b_mkdir_vor_arm_check_erkannt', lebensfaehig and not okb and rca == 0 and not okf and
        rcx != 0 and angelegt,
        {'lebensfaehig_gleiche_befehle_andere_folge': lebensfaehig, 'befehle_make_n_abgelehnt': not okb,
         'befehle_fehler': wb.get('fehler', [])[:1], 'bau_mit_attrappe_rc': rca, 'folge_im_lauf_abgelehnt': not okf,
         'folge_fehler': wf.get('fehler'), 'usr_bin_gcc_rc': rcx, 'arm_out_angelegt': angelegt})
    # C: liquid-Objekte ohne -march=armv7-a (Aufgabe 4)
    mk = mutant_anhang('c_liquid_ohne_march', 'ARM_LCFLAGS := $(filter-out -march=%,$(ARM_LCFLAGS))')
    wirk = wirkung('ARM_LCFLAGS', mk)
    oks, _ = pruefe_schalter(mk)
    okb, _ = pruefe_befehle(mk)
    outc = os.path.join(g, 'mut_c')
    rcc, _ = baue_arm(outc, makefile=mk, ziele=[outc + '/obj/liquid_crc.o', outc + '/obj/liquid_byte_utilities.o'])
    okl, wl = pruefe_liquid_objekte(outc)
    add('Z', 'z_mutant_c_liquid_ohne_march_erkannt', wirk == (['-march=armv7-a'], []) and not oks and not okb and
        rcc == 0 and not okl,
        {'wirkung_entfernt_hinzu': wirk, 'schalter_abgelehnt': not oks, 'befehle_abgelehnt': not okb, 'bau_rc': rcc,
         'objekte_abgelehnt': not okl, 'objekte': {k: v.get('cpu') for k, v in wl.items()}})
    # D: hnap_pl ueber PL_SRC/MAC_BS, also abhaengig von PATCHED (Aufgabe 5)
    mk = mutant_anhang('d_hnap_pl_nach_patched', 'ARM_PL_SRC := $(PL_SRC)\n$(ARM_OUT)/hnap_pl: $(MAC_BS)\n'
                       '\t$(ARM_CHECK)\n\tmkdir -p $(@D)\n\t$(ARM_CC) $(ARM_CFLAGS) $(ARM_LDFLAGS) -o $@ '
                       '$(HERE)/hnap_pl_main.c $(ARM_PL_SRC) $(MAC_BS) $(MAC_SRC) $(ARM_LIQ) $(ARM_LIBS)')
    rcm, zm, _ = make_n_zeilen(mk)
    lebensfaehig = rc0 == 0 and rcm == 0 and zm == z0          # ohne PATCHED gleich, Unterschied nur mit PATCHED=1
    oku, wu = pruefe_unabhaengig(mk)
    okv, wv = pruefe_variante(mk, os.path.join(g, 'mut_d'), ARM_OUT)
    add('Z', 'z_mutant_d_hnap_pl_nach_patched_erkannt', lebensfaehig and not oku and not okv,
        {'lebensfaehig_ohne_patched_gleiche_befehle': lebensfaehig, 'make_n_abgelehnt': not oku,
         'patched_make_n': wu.get('varianten', {}).get('PATCHED'), 'bau_mit_variablen_abgelehnt': not okv,
         'bau': {k: wv.get(k) for k in ('rc', 'dwarf_fehlt', 'out_dateien', 'fehler')}})
    # E: Bibliotheken ohne -ldl, Reihenfolge -lpthread -lm (Aufgabe 4)
    mk = mutant_anhang('e_bibliotheken', 'ARM_LIBS := -lpthread -lm')
    libs = (make_var(['ARM_LIBS'])['ARM_LIBS'].split(), make_var(['ARM_LIBS'], makefile=mk)['ARM_LIBS'].split())
    oks, ws = pruefe_schalter(mk)
    okb, wb = pruefe_befehle(mk)
    add('Z', 'z_mutant_e_bibliotheken_ohne_ldl_vertauscht_erkannt', libs[1] == ['-lpthread', '-lm'] and
        libs[0] != libs[1] and not oks and not okb,
        {'arm_libs_vorher_nachher': libs, 'schalter_abgelehnt': not oks, 'befehle_abgelehnt': not okb,
         'befehle_fehler': wb.get('fehler', [])[:1]})
    # H: Uebersetzen ohne -pthread in ARM_CFLAGS (Aufgabe 3); -pthread bleibt nur beim Binden
    mk = mutant_anhang('h_ohne_pthread_uebersetzen', 'ARM_CFLAGS := $(filter-out -pthread,$(ARM_CFLAGS))')
    wirk = wirkung('ARM_CFLAGS', mk)
    oks, ws = pruefe_schalter(mk)
    okb, wb = pruefe_befehle(mk)
    add('Z', 'z_mutant_h_uebersetzen_ohne_pthread_erkannt', wirk == (['-pthread'], []) and not oks and not okb,
        {'wirkung_entfernt_hinzu': wirk, 'schalter_abgelehnt': not oks, 'befehle_abgelehnt': not okb,
         'befehle_fehler': wb.get('fehler', [])[:1]})


# ------------------------------------------------------------------------------------------------ K5
def gruppe_k5():
    g = os.path.join(B, 'k5')
    shutil.rmtree(g, ignore_errors=True)
    os.makedirs(g)
    inc = os.path.join(FPGA, 'ref', 'prefix', 'include')

    def lauf(shim, tag):
        exe = os.path.join(g, 'fs_shim_check_' + tag)
        rc, o = sh(['gcc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror', '-static', '-I' + inc, '-o', exe,
                    os.path.join(HERE, 'fs_shim_check.c'), shim])
        if rc:
            return {'bau_rc': rc, 'bau': o.strip()[:300]}
        rcf, f = sh(['file', exe])
        rcr, so, se = sh2([exe], timeout=30)
        schritte = {}
        for z in so.splitlines():
            t = z.split()
            if t and t[0] == 'SCHRITT':
                schritte[t[1]] = dict(kv.split('=', 1) for kv in t[2:])
        return {'bau_rc': rc, 'bau': o.strip()[:300], 'statisch': 'statically linked' in f, 'lauf_rc': rcr,
                'ende': 'ENDE' in so.splitlines(), 'schritte': schritte,
                'meldungen': [z for z in se.splitlines() if z.strip()]}

    def bewerte(r):
        s = r.get('schritte', {})
        e, fr, nu = s.get('eigen', {}), s.get('fremd', {}), s.get('null', {})
        eigen_ok = e.get('released') == '1' and e.get('letzter') == 'eigen' and e.get('forwarded') == '0'
        meld = [m for m in r.get('meldungen', []) if 'fremdes Objekt' in m and m.endswith('ohne liquid-Definition')]
        fremd_ok = (fr.get('released') == '1' and fr.get('forwarded') == '0' and len(meld) == 2 and
                    s.get('fremd2', {}).get('released') == '1' and r.get('lauf_rc') == 0 and r.get('ende'))
        null_ok = nu.get('released') == '1' and nu.get('calls') == '4'
        return eigen_ok, fremd_ok and null_ok, meld

    shim = os.path.join(SW, 'pl_fs_shim.c')
    r = lauf(shim, 'echt')
    eigen_ok, fremd_ok, meld = bewerte(r)
    add('K5', 'k5_statisch_gebaut_wall_wextra_werror', r.get('bau_rc') == 0 and not r.get('bau') and r.get('statisch'),
        {'bau_rc': r.get('bau_rc'), 'ausgabe': r.get('bau'), 'statisch': r.get('statisch')})
    add('K5', 'k5_eigenes_handle_ruft_pl_fs_release', eigen_ok, r.get('schritte', {}).get('eigen'))
    add('K5', 'k5_fremdes_handle_meldung_kein_weiterreichen_exit0', fremd_ok,
        {'fremd': r.get('schritte', {}).get('fremd'), 'meldungen': meld, 'lauf_rc': r.get('lauf_rc'),
         'ende': r.get('ende')})
    # Gegenproben an Kopien des Shims: ohne pl_fs_release, ohne Meldung
    s = open(shim).read()
    for tag, alt, neu, soll in (('ohne_release', '        pl_fs_release(q);\n', '', 'eigen'),
                                ('ohne_meldung', '    else fprintf(stderr, "[PL] ofdmframesync_destroy: fremdes Objekt %p ohne '
                                 'liquid-Definition\\n", (void *)q);\n', '', 'fremd')):
        n = s.count(alt)
        mp = os.path.join(g, 'pl_fs_shim_%s.c' % tag)
        open(mp, 'w').write(s.replace(alt, neu))
        rm = lauf(mp, tag)
        e_ok, f_ok, _ = bewerte(rm)
        erkannt = (not e_ok) if soll == 'eigen' else (not f_ok)
        add('K5', 'k5_gegenprobe_shim_%s_erkannt' % tag, n == 1 and rm.get('bau_rc') == 0 and erkannt,
            {'textstelle_vorkommen': n, 'eigen_ok': e_ok, 'fremd_ok': f_ok, 'lauf_rc': rm.get('lauf_rc')})


# ------------------------------------------------------------------------------------------------ K6
def gruppe_k6():
    t = time.time()
    rc, o = sh([OVERLAY, K6_ZIEL] + AP53_DATEIEN, cwd=F_HAUPT, timeout=1800)
    dto = round(time.time() - t, 1)
    tree = os.path.join(K6_ZIEL, 'tree')
    frisch = {f: os.path.isfile(os.path.join(tree, f)) and sha_datei(os.path.join(tree, f)) == sha_datei(os.path.join(FPGA, f))
              for f in AP53_DATEIEN}
    soll = sorted(f for f in AP53_DATEIEN if sha_datei(os.path.join(BASIS, 'tree', f)) != sha_datei(os.path.join(FPGA, f)))
    rcd, od = sh(['diff', '-rq', '--exclude=build', BASIS + '/tree', tree], timeout=600)
    ist = []
    for z in od.splitlines():
        m = re.match(r'^Files (\S+) and (\S+) differ$', z)
        ist.append(os.path.relpath(m.group(2), tree) if m else z)
    add('K6', 'k6_overlay_basis_plus_ap51_ap52_ap53', rc == 0 and all(frisch.values()) and sorted(ist) == soll,
        {'overlay_rc': rc, 'sekunden': dto, 'ziel': K6_ZIEL, 'ausgabe': o.strip().splitlines()[-1:],
         'dateien_gleich_gepruefter_baum': all(frisch.values()), 'diff_rq_gegen_basis': sorted(ist), 'soll': soll})
    if rc:
        return
    res = {}
    for name, args in (('nativ', []), ('patch', ['PATCHED=1']), ('statisch', ['STATIC_LIQUID=1'])):
        t = time.time()
        rcb, ob = sh(['make', '-C', os.path.join(tree, 'sw'), '-B'] + args, timeout=900)
        open(os.path.join(B, 'k6_%s.log' % name), 'w').write(ob)
        ew = eigene_warnungen(ob)
        res[name] = {'rc': rcb, 'eigene_warnungen': len(ew), 'auszug': ew[:3], 'ausgenommen': len(hnap_warnungen(ob)),
                     'sekunden': round(time.time() - t, 1)}
    add('K6', 'k6_make_B_nativ_patch_statisch_exit0_ohne_eigene_warnung',
        all(v['rc'] == 0 and v['eigene_warnungen'] == 0 for v in res.values()), res)
    rcn, syms = nm_syms(os.path.join(tree, 'sw', 'build', 'native_static', 'hnap_pl'))
    ofdm = [n for t, n in syms if 'ofdmframesync' in n]
    add('Z', 'z_k6_native_static_link_reihenfolge_wie_ap50_k9', rcn == 0 and ofdm == ['ofdmframesync_destroy'], ofdm)


# ------------------------------------------------------------------------------------------------ K7
def rtl_vergleich(baum):
    bezug = {}
    for z in open(SHA_BEZUG, encoding='utf-8', errors='replace'):
        h, _, p = z.rstrip('\n').partition('  ')
        if p.startswith('./rtl/'):
            bezug[p[2:]] = h
    ist = {}
    for wurzel, dirs, files in os.walk(os.path.join(baum, 'rtl')):
        dirs[:] = [d for d in dirs if d != 'build']          # wie vergleich_nachher.sh:4 (-path '*/build' -prune)
        for f in files:
            p = os.path.join(wurzel, f)
            ist[os.path.relpath(p, baum)] = sha_datei(p)
    abw = sorted(p for p in set(bezug) | set(ist) if bezug.get(p) != ist.get(p))
    return bezug, ist, abw


def gruppe_k7():
    bezug, ist, abw = rtl_vergleich(FPGA)
    add('K7', 'k7_rtl_sha256_gleich_sha_quellen_nach', bool(bezug) and not abw,
        {'dateien_bezug': len(bezug), 'dateien_ist': len(ist), 'abweichend': abw[:10]})
    g = os.path.join(B, 'k7_gegenprobe')
    shutil.rmtree(g, ignore_errors=True)
    shutil.copytree(os.path.join(FPGA, 'rtl'), os.path.join(g, 'rtl'), ignore=shutil.ignore_patterns('build'))
    with open(os.path.join(g, 'rtl', 'hnap_core.v'), 'a') as f:
        f.write('\n')
    open(os.path.join(g, 'rtl', 'neu_gegenprobe.v'), 'w').write('// neu\n')
    _, _, abw_g = rtl_vergleich(g)
    shutil.rmtree(g, ignore_errors=True)
    add('K7', 'k7_gegenprobe_geaenderte_und_neue_datei_erkannt', abw_g == ['rtl/hnap_core.v', 'rtl/neu_gegenprobe.v'],
        {'abweichend': abw_g})


# ------------------------------------------------------------------------------------------------ K8 (Ziel k8)
def gruppe_k8():
    tree = os.path.join(LAUF, 'tree')
    shaf = os.path.join(LAUF, 'quellen_beim_lauf.sha256')
    rec = {}
    if os.path.isfile(shaf):
        for z in open(shaf):
            h, _, p = z.rstrip('\n').partition('  ')
            rec[p] = h
    w = {f: {'beim_lauf': (rec.get(f) or '')[:8],
             'gepruefter_baum': rec.get(f) == sha_datei(os.path.join(FPGA, f)),
             'overlay_tree': os.path.isfile(os.path.join(tree, f)) and rec.get(f) == sha_datei(os.path.join(tree, f))}
         for f in AP53_DATEIEN}
    add('K8', 'k8_quellen_beim_lauf_gleich_heute_und_overlay', sorted(rec) == sorted(AP53_DATEIEN) and
        all(v['gepruefter_baum'] and v['overlay_tree'] for v in w.values()), w)
    rcd, od = sh(['diff', '-rq', '--exclude=build', BASIS + '/tree', tree], timeout=600)
    ist = []
    for z in od.splitlines():
        m = re.match(r'^Files (\S+) and (\S+) differ$', z)
        ist.append(os.path.relpath(m.group(2), tree) if m else z)
    soll = sorted(f for f in AP53_DATEIEN if sha_datei(os.path.join(BASIS, 'tree', f)) != rec.get(f))
    erlaubt = soll + ['tb/ap50/RESULT.md']           # schreibt der AP-50-Lauf selbst (ap50_report.py)
    add('K8', 'k8_overlay_tree_nur_basis_plus_dateien', set(soll) <= set(ist) and set(ist) <= set(erlaubt),
        {'diff_rq_gegen_basis': sorted(ist), 'soll': soll})
    k6 = {}
    for name in ('nativ', 'patch', 'statisch'):
        lg, rcf = os.path.join(LAUF, 'k6_%s.log' % name), os.path.join(LAUF, 'k6_%s.rc' % name)
        if os.path.isfile(lg) and os.path.isfile(rcf):
            o = open(lg, errors='replace').read()
            k6[name] = {'rc': int(open(rcf).read().strip() or -1), 'eigene_warnungen': len(eigene_warnungen(o)),
                        'ausgenommen': len(hnap_warnungen(o))}
        else:
            k6[name] = {'fehlt': True}
    add('K6', 'k6_lauf_scratch_ap53_tree_make_B_exit0_ohne_eigene_warnung',
        all(v.get('rc') == 0 and v.get('eigene_warnungen') == 0 for v in k6.values()), k6)
    summ = os.path.join(tree, 'tb', 'ap50', 'build', 'summary.json')
    rcb, ob = sh(['python3', BEWERTUNG, summ])
    gespeichert = open(os.path.join(LAUF, 'ap50_bewertung.txt')).read() if os.path.isfile(
        os.path.join(LAUF, 'ap50_bewertung.txt')) else None
    add('K8', 'k8_ap50_bewertung_pass', rcb == 0 and ob.startswith('AP50_BEWERTUNG PASS'),
        {'rc': rcb, 'ausgabe': ob.strip()[:220], 'gleich_ap50_bewertung_txt': gespeichert == ob,
         'make_rc': open(os.path.join(LAUF, 'ap50_make.rc')).read().strip() if os.path.isfile(
             os.path.join(LAUF, 'ap50_make.rc')) else None})
    teil = {}
    try:
        s = json.load(open(summ))
        for c in s['checks']:
            if (c['k'], c['name']) in (('K12', 'ps_software_baut_nativ_patch_statisch'),
                                       ('K12', 'radio_rechnungen_gleich_referenzformeln'),
                                       ('K12', 'ps_software_arm_uebersetzt_und_gelinkt'),
                                       ('K9', 'link_reihenfolge_statisch_ps_programm'),
                                       ('K13', 'werkzeuge_gegen_modell')):
                teil['%s %s' % (c['k'], c['name'])] = c['ok']
        teil['sekunden'] = s.get('sekunden')
    except Exception as e:      # noqa: BLE001
        teil['fehler'] = str(e)
    add('K8', 'k8_teilpruefungen_k12_k9_k13_erfuellt', len([k for k in teil if k.startswith('K')]) == 5 and
        all(v for k, v in teil.items() if k.startswith('K')), teil)


# ------------------------------------------------------------------------------------------------ Hauptablauf
def schreibe(ziel_name):
    sek = round(time.time() - T0, 1)
    nfail = sum(1 for c in CHECKS if c[4] and not c[2])
    nhart = sum(1 for c in CHECKS if c[4])
    json.dump({'sekunden': sek, 'baum': FPGA, 'ziel': ziel_name,
               'checks': [{'k': k, 'name': n, 'ok': ok, 'hart': h, 'wert': w} for (k, n, ok, w, h) in CHECKS]},
              open(os.path.join(B, 'summary%s.json' % ('' if ziel_name == 'all' else '_' + ziel_name)), 'w'),
              indent=1, ensure_ascii=False, default=str)
    with open(os.path.join(B, 'protokoll%s.md' % ('' if ziel_name == 'all' else '_' + ziel_name)), 'w') as f:
        f.write('# tb/ap53 (%s) – Lauf vom %s (%s s), Baum %s\n\n' % (ziel_name, time.strftime('%Y-%m-%d %H:%M:%S'),
                                                                     sek, FPGA))
        f.write('| Kriterium | Prüfung | Ergebnis | Messwert |\n|---|---|---|---|\n')
        for (k, n, ok, w, h) in CHECKS:
            f.write('| %s | %s | %s | `%s` |\n' % (k, n, ('erfüllt' if ok else 'NICHT erfüllt') if h else 'Information',
                                                   json.dumps(w, ensure_ascii=False, default=str)[:700].replace('|', '\\|')))
    print('HNAP_TB_RESULT %s %s checks=%d failed=%d secs=%d' % ('ap53' if ziel_name == 'all' else 'ap53-' + ziel_name,
                                                                'PASS' if nfail == 0 else 'FAIL', nhart, nfail, int(sek)),
          flush=True)
    return 0 if nfail == 0 else 1


def main():
    os.makedirs(B, exist_ok=True)
    mv = make_var(['ARM_CC', 'ARM_TRIPLET', 'ARM_VERSION', 'ARM_OUT', 'ARM_CFLAGS', 'ARM_LIBS', 'HNAP'])
    hnap = mv['HNAP']
    print('Baum %s, HNAP %s, ARM_CC %s' % (FPGA, hnap, mv['ARM_CC']), flush=True)
    if '--k8' in sys.argv[1:]:
        gruppe_k8()
        return schreibe('k8')
    gruppe_z(mv)
    gruppe_k1()
    gruppe_k2_k3(mv, hnap)
    gruppe_k4(mv, hnap)
    gruppe_k5()
    gruppe_k7()
    gruppe_k6()
    return schreibe('all')


if __name__ == '__main__':
    sys.exit(main())
