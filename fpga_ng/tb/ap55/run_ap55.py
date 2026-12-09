#!/usr/bin/env python3
"""run_ap55.py - Abnahme AP-55 (ausfuehrbare Inbetriebnahme-Checkliste fuer AP-60, systemd-Vorlagen, Uebertragung nach
installiere.sh, DT-Hinweis), aufgerufen von `make -C tb/ap55 all`.

Kriterien nach scratch/korrektur/KORREKTURPLAN.md "## AP-55" (K1-K8):
  K1  dash -n, busybox sh -n, bash -n auf alle Skripte unter sw/inbetriebnahme/
  K2  h0_inventur.sh und messpunkte.sh in dash, busybox sh, bash unter strace gegen einen nachgebildeten Baum: kein
      Oeffnen mit O_WRONLY/O_RDWR/O_CREAT ausser der Ausgabedatei und /dev/null (zusaetzlich: kein mkdir/unlink/rename/
      truncate/chmod/symlink/link), hnapctl nur mit status/check-clk/adi-dump/rd, kein execve eines Systemwerkzeugs
      zcat/uname/lsmod/fuser/systemctl/dmesg; Exit-Kodes der Befundfaelle
  K3  uebertrage.sh mit Attrappen (sshpass, ssh, scp, sha256sum, file; Board = Verzeichnis, BOARD=192.0.2.1) unter
      strace: mkdir zuerst, je Datei scp -> ZIEL.neu, sha256 lokal und entfernt, chmod MODUS && mv -f, genau ein
      daemon-reload am Schluss, alles ueber sshpass -e, Passwort in keinem argv, kein enable/start/reboot, Abweisungen
  K4  systemd-analyze verify --man=no der vier Instanzen (Kopien mit Stellvertretern), Inhalt, kein [Install]
  K5  ANLEITUNG.md: H0-H12, M1-M7, alle Abbruchkodes aus sw/hnap_up.sh (geparst) und Kode 3 von hnap_pl, Skripte
      vorhanden und ausfuehrbar, Kennwerte gleich sw/hnap_up.sh (geparst)
  K6  sw/dt/hnap_uio.dtsi mit dtc im Minimalbaum wie tb/ap50/run_ap50.py:122-127 (K12-Teilpruefung, dort zusammen mit
      sh -n sw/hnap_up.sh); Knoten 19-25 bytegleich zur Basiskopie, nur der Kopf 3-6 geaendert
  K7  Mutanten an Kopien (build/mut/<id>/), alle erkannt
  K8  rtl/ sha256-gleich scratch/abnahme_konsol/sha_quellen_nach.txt; make -C tb/ap55 all Exit 0 (= dieses Programm)
  S   Schnittstellen (Vorgriff auf Schlusspruefung 9): hnapctl-Usage, Zielpfade Einheiten/uebertrage.sh/hnap_up.sh,
      h0_inventur.sh --dateien gegen das nachgebildete Board nach der Uebertragung, Optionen der Einheiten
Nachschaerfung 2026-11-25 (Abnahme AP-55, open_issues in scratch/korrektur/wf_umsetzung_ergebnis.json):
  K2  zusaetzlich utimensat/utime(s)/futimesat, mknod(at), (l|f)chown(at), fchmod(at2), (l|f)setxattr,
      (l|f)removexattr, ftruncate, mount/umount2 als aendernde Aufrufe; h0 fragt auch tetra-web ab (Fall tetra_web_aktiv)
  K3  Abweisung (Kode 3) eines statischen AArch64-Programms und einer fremden Einheit sw/deploy/tetra-bsd.service
  K4  genau die Abschnitte und Schluessel der Plan-Aufgaben 4/5 (+ Description), sw/deploy genau die drei Plan-Dateien
  K5x ANLEITUNG gegen die Programme in beiden Richtungen: Abbruchkodes aller fuenf Programme (Tabelle == geparste
      Kodes, Schritttexte nur mit vorhandenen Kodes), hnapctl-Unterbefehle (genannt -> Usage, benutzt -> genannt),
      Messpunkt-Kennungen von hnap_up.sh/messpunkte.sh -> Tabellenzeilen (M2b); keine verbotenen systemctl-Befehle,
      H12 stop vor reboot, tetra-web angehalten und im Rueckweg, Sender nach hnap_pl-Ende 0/1/2 erst mit stopp gedaempft
  K7  dazu M28-M40 (die in der Abnahme ueberlebenden X1, X2, X19, X8, X8b, X9, X17, X5b und Mutanten der Haertung)
Kein Geraet, kein /dev/mem, kein Netz: alle Netzwerkzeuge sind Attrappen ueber absolute Pfade (build/bin), eine Falle
mit ssh/scp/sshpass steht vorn in PATH (build/falle), die einzige Adresse ist 192.0.2.1 (TEST-NET-1, RFC 5737).
Ergebnis: build/summary.json, build/protokoll.md, letzte Zeile HNAP_TB_RESULT. Exit 0 nur, wenn alle Pruefungen
erfuellt sind.
"""
import concurrent.futures as cf
import glob
import gzip
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))          # Baum unter Pruefung (Hauptbaum oder Baumkopie)
SW = os.path.join(FPGA, 'sw')
IB = os.path.join(SW, 'inbetriebnahme')
DEPLOY = os.path.join(SW, 'deploy')
DTSI = os.path.join(SW, 'dt', 'hnap_uio.dtsi')
HNAP_UP = os.path.join(SW, 'hnap_up.sh')
ANLEITUNG = os.path.join(IB, 'ANLEITUNG.md')
B = os.path.join(HERE, 'build')
BIN = os.path.join(B, 'bin')
FALLE = os.path.join(B, 'falle')
ATTRAPPE = os.path.join(HERE, 'attrappe.py')
F_HAUPT = '/home/kevin/claude-ralph/hnap/fpga'
SHA_BEZUG = F_HAUPT + '/scratch/abnahme_konsol/sha_quellen_nach.txt'
BASIS_DTSI = F_HAUPT + '/scratch/korrektur/basis/tree/sw/dt/hnap_uio.dtsi'
DTC = '/opt/Xilinx/Vitis/2022.2/bin/dtc'                                     # tb/ap50/run_ap50.py:126
ARM_CC = '/opt/Xilinx/Vitis/2022.2/gnu/aarch32/lin/gcc-arm-linux-gnueabi/bin/arm-linux-gnueabihf-gcc'  # TV2/toolchain.conf:85
# AArch64-Probe (64 bit, auf dem Cortex-A9 nicht lauffaehig): Vitis-gcc wie scratch/abnahme_ap55/probe_aarch64.py
AARCH64_CC = '/opt/Xilinx/Vitis/2022.2/gnu/aarch64/lin/aarch64-linux/bin/aarch64-linux-gnu-gcc'
STRACE = shutil.which('strace') or '/usr/bin/strace'
SHELLS = {'dash': ['dash'], 'busybox': ['busybox', 'sh'], 'bash': ['bash']}
ADRESSE = '192.0.2.1'                        # TEST-NET-1 (RFC 5737), KORREKTURPLAN AP-55 Aufgabe 9 / K15
PASSWORT = 'Pw-ap55-7f3a-nie-im-argv'        # Pruefwert fuer SSHPASS; darf in keinem argv stehen
JOBS = 8
WERKZEUGE_BOARD = ('zcat', 'uname', 'lsmod', 'fuser', 'systemctl', 'dmesg')      # K2 (Plan: execve verboten)
WERKZEUGE_NETZ = ('sshpass', 'ssh', 'scp')
ATTRAPPEN = WERKZEUGE_BOARD + ('hnapctl',) + WERKZEUGE_NETZ + ('sha256sum', 'file')
HNAPCTL_LESEND = ('status', 'check-clk', 'adi-dump', 'rd')                       # K2 (Plan Aufgabe 2)
# Nachschaerfung 2026-11-25 (Abnahme AP-55, Mutant X5b 'touch -c' = nur utimensat): dazu Zeitstempel, Geraeteknoten,
# Eigentuemer, Rechte ueber Deskriptor, erweiterte Attribute, ftruncate und mount
AENDERND = ('mkdir', 'mkdirat', 'unlink', 'unlinkat', 'rename', 'renameat', 'renameat2', 'truncate', 'chmod',
            'fchmodat', 'symlink', 'symlinkat', 'link', 'linkat',
            'utimensat', 'utime', 'utimes', 'futimesat', 'mknod', 'mknodat', 'chown', 'lchown', 'fchown', 'fchownat',
            'fchmod', 'fchmodat2', 'setxattr', 'lsetxattr', 'fsetxattr', 'removexattr', 'lremovexattr', 'fremovexattr',
            'ftruncate', 'mount', 'umount2')
TRACE_K2 = 'execve,clone,clone3,fork,vfork,open,openat,openat2,creat,' + ','.join(AENDERND)
TRACE_K3 = 'execve'
_FTR_SCHWESTER = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR', 'AD9361_256kSPS.ftr'))
FTR_QUELLE = _FTR_SCHWESTER if os.path.exists(_FTR_SCHWESTER) else \
    '/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/AD9361_256kSPS.ftr'

T0 = time.time()
CHECKS = []          # (kriterium, name, ok, wert)


def add(k, name, ok, wert):
    CHECKS.append((k, name, bool(ok), wert))
    print('%-4s %-4s %-58s %s' % (k, 'PASS' if ok else 'FAIL', name, json.dumps(wert, ensure_ascii=False)[:260]),
          flush=True)


def schreibe(pfad, inhalt, modus=None):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, 'wb' if isinstance(inhalt, bytes) else 'w') as fh:
        fh.write(inhalt)
    if modus is not None:
        os.chmod(pfad, modus)


def lies(pfad, binaer=False):
    try:
        with open(pfad, 'rb' if binaer else 'r', **({} if binaer else {'errors': 'replace'})) as fh:
            return fh.read()
    except OSError:
        return None


def sha(pfad):
    with open(pfad, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def lauf(argv, env=None, cwd=None, timeout=180, spur=None, trace=None):
    if spur:
        argv = [STRACE, '-f', '-qq', '--seccomp-bpf', '-s', '4096', '-e', 'trace=' + trace, '-o', spur] + list(argv)
    try:
        p = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, text=True, errors='replace')
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, '', 'Zeitueberschreitung'


def protokoll(pfad):
    out = []
    t = lies(pfad)
    for z in (t or '').splitlines():
        try:
            out.append(json.loads(z))
        except ValueError:
            out.append({'prog': '?', 'kaputt': z})
    return out


# ================================================================================================ strace-Auswertung
ZEILE = re.compile(r'^(\d+)\s+(.*)$')
RESUMED = re.compile(r'^<\.\.\. (\w+) resumed>(.*)$')
AUFRUF = re.compile(r'^(\w+)\((.*)$')
STR = re.compile(r'"((?:[^"\\]|\\.)*)"')
RUECKGABE = re.compile(r'\s*\)\s+= ')
CLONES = ('clone', 'clone3', 'fork', 'vfork')


def unesc(s):
    try:
        return s.encode('latin-1', 'backslashreplace').decode('unicode_escape').encode('latin-1').decode('utf-8',
                                                                                                         'replace')
    except (UnicodeError, ValueError):
        return s


def spur_lesen(pfad):
    ev, offen = [], {}
    for zeile in (lies(pfad) or '').splitlines():
        m = ZEILE.match(zeile)
        if not m:
            continue
        pid, rumpf = int(m.group(1)), m.group(2)
        r = RESUMED.match(rumpf)
        if r:
            if pid not in offen or offen[pid][0] != r.group(1):
                continue
            name, anfang = offen.pop(pid)
            text = anfang + r.group(2)
        else:
            a = AUFRUF.match(rumpf)
            if not a:
                continue
            name, text = a.group(1), a.group(2)
            if text.endswith('<unfinished ...>'):
                offen[pid] = (name, text[:-len('<unfinished ...>')])
                continue
        enden = list(RUECKGABE.finditer(text))           # nach "resumed>" stehen mehrere Leerzeichen vor "="
        args, ret = (text[:enden[-1].start()], text[enden[-1].end():]) if enden else (text, '?')
        ev.append({'i': len(ev), 'pid': pid, 'name': name, 'args': args, 'ret': ret.strip()})
    return ev


def erster_string(args):
    m = STR.search(args)
    return unesc(m.group(1)) if m else None


def execve_argv(args):
    m = STR.search(args)
    if not m:
        return []
    j = args.find('[', m.end())
    if j < 0:
        return []
    out, k = [], j + 1
    while k < len(args):
        if args[k] == ']':
            break
        s = STR.match(args, k)
        if s:
            out.append(unesc(s.group(1)))
            k = s.end()
        else:
            k += 1
    return out


def mock_zuordnung(ev, mockdirs):
    """ist_mock(pid, i): gehoert das Ereignis i des Prozesses pid zu einer Attrappe (execve einer Attrappe vorher oder
    von einer Attrappe abstammend)?"""
    eltern, clone_i, exec_i = {}, {}, {}
    for e in ev:
        if e['name'] in CLONES:
            m = re.match(r'^(\d+)', e['ret'])
            if m and int(m.group(1)) > 0:
                kind = int(m.group(1))
                eltern[kind], clone_i[kind] = e['pid'], e['i']
        elif e['name'] == 'execve' and e['ret'].startswith('0'):
            p = erster_string(e['args']) or ''
            if any(p.startswith(d + '/') for d in mockdirs):
                exec_i.setdefault(e['pid'], e['i'])

    def ist_mock(pid, i, tiefe=0):
        if pid in exec_i and exec_i[pid] <= i:
            return True
        if pid in eltern and tiefe < 64:
            return ist_mock(eltern[pid], clone_i[pid], tiefe + 1)
        return False
    return ist_mock


def k2_spur(ev, erlaubt):
    """Schreib-/Aenderungs-/Werkzeugverletzungen der Skriptprozesse (ohne Attrappen)"""
    ist_mock = mock_zuordnung(ev, (BIN, FALLE))
    schreib, aender, werkzeug, tty, zahl_offen = [], [], [], [], 0
    for e in ev:
        if ist_mock(e['pid'], e['i']):
            continue
        n = e['name']
        if n in ('open', 'openat', 'openat2', 'creat'):
            zahl_offen += 1
            pfad = erster_string(e['args']) or '?'
            rest = e['args'][STR.search(e['args']).end():] if STR.search(e['args']) else e['args']
            flags = set(re.findall(r'\bO_[A-Z]+\b', rest))
            if n == 'creat' or flags & {'O_WRONLY', 'O_RDWR', 'O_CREAT'}:
                if pfad == '/dev/tty' and e['ret'].startswith('-1'):
                    tty.append('%s %s = %s' % (pfad, '|'.join(sorted(flags)), e['ret']))   # Startprobe von bash
                elif os.path.normpath(pfad) not in erlaubt:
                    schreib.append('%s %s %s = %s' % (n, pfad, '|'.join(sorted(flags)), e['ret']))
        elif n in AENDERND:
            aender.append('%s(%s) = %s' % (n, e['args'][:160], e['ret']))
        elif n == 'execve':
            p = erster_string(e['args']) or ''
            if os.path.basename(p) in WERKZEUGE_BOARD + ('hnapctl',):
                werkzeug.append('%s = %s' % (p, e['ret']))
    return {'schreibend': schreib, 'aendernd': aender, 'werkzeug_execve': werkzeug, 'oeffnungen_geprueft': zahl_offen,
            'dev_tty_gescheitert': tty}


# ================================================================================================ Aufbau
def attrappen_anlegen():
    if not os.access(ATTRAPPE, os.X_OK):
        os.chmod(ATTRAPPE, 0o755)
    for d, namen in ((BIN, ATTRAPPEN), (FALLE, WERKZEUGE_NETZ)):
        os.makedirs(d, exist_ok=True)
        for n in namen:
            p = os.path.join(d, n)
            if os.path.lexists(p):
                os.remove(p)
            os.symlink(ATTRAPPE, p)
    os.makedirs(os.path.join(B, 'home'), exist_ok=True)


def basis_env(fall_dir, extra=None):
    env = {'PATH': FALLE + ':/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
           'HOME': os.path.join(B, 'home'), 'LC_ALL': 'C', 'LANG': 'C',
           'TB_PROTOKOLL': os.path.join(fall_dir, 'aufrufe.jsonl'), 'TB_FALL': os.path.join(fall_dir, 'fall.json'),
           'TB_FALLE': FALLE, 'TB_ADRESSE': ADRESSE, 'TB_MOCK_SSH': os.path.join(BIN, 'ssh'),
           'TB_MOCK_SCP': os.path.join(BIN, 'scp')}
    env.update(extra or {})
    return env


# Kernel-Konfiguration fuer die Attrappe: die geforderten Werte aus docs/11:452,653-654 (AD9361=m, CF_AXI_ADC=y,
# DEVMEM=y, STRICT_DEVMEM nicht gesetzt, OF_OVERLAY nicht gesetzt); UIO/TUN sind Pruefwerte (am Geraet unbekannt).
KONFIG_GUT = ('CONFIG_OF=y\n# CONFIG_OF_OVERLAY is not set\nCONFIG_UIO=y\nCONFIG_UIO_PDRV_GENIRQ=m\nCONFIG_TUN=y\n'
              'CONFIG_AD9361=m\nCONFIG_CF_AXI_ADC=y\nCONFIG_FPGA_MGR_ZYNQ_FPGA=y\nCONFIG_DEVMEM=y\n'
              '# CONFIG_STRICT_DEVMEM is not set\n')
BOOT_ID = '4f2c1d9e-0b7a-4c55-9e31-ap55ap55ap55'
UPTIME = '1234.56 2345.67'
H0_DATEIEN = (('/lib/firmware/hnap_libresdr.bit.bin', 0o644), ('/root/AD9361_256kSPS.ftr', 0o644),
              ('/root/hnap/hnap_up.sh', 0o755), ('/root/hnap/hnapctl', 0o755), ('/root/hnap/hnap_pl', 0o755),
              ('/etc/systemd/system/hnap-hochlauf@.service', 0o644), ('/etc/systemd/system/hnap-pl@.service', 0o644))


def board_proc_sys(w, state='operating', konfig=KONFIG_GUT, config_da=True, modul=True):
    schreibe(w + '/proc/sys/kernel/random/boot_id', BOOT_ID + '\n')
    schreibe(w + '/proc/uptime', UPTIME + '\n')
    schreibe(w + '/proc/device-tree/model', 'LibreSDR (Attrappe)\0')
    schreibe(w + '/proc/cmdline', 'console=ttyPS0,115200 root=/dev/mmcblk0p2 rw rootwait\n')
    if config_da:
        schreibe(w + '/proc/config.gz', gzip.compress(konfig.encode()))
    schreibe(w + '/sys/class/fpga_manager/fpga0/state', state + '\n')
    for t in ('cf_axi_adc', 'cf_axi_dds', 'uio_pdrv_genirq', 'xilinx-vdma'):
        os.makedirs(w + '/sys/bus/platform/drivers/' + t, exist_ok=True)
    schreibe(w + '/dev/mem', '')
    if modul:
        schreibe(w + '/root/kernel_modules32/ad9361_drv.ko', 'ko-Attrappe\n')


def h0_baum(d, state='operating', konfig=KONFIG_GUT, config_da=True, modul=True, dateien=False, ohne=(), modus=None):
    w = os.path.join(d, 'w')
    board_proc_sys(w, state, konfig, config_da, modul)
    if dateien:
        for p, m in H0_DATEIEN:
            if p not in ohne:
                schreibe(w + p, 'Attrappe\n', (modus or {}).get(p, m))
    return w


# SOLL der Werkzeugaufrufe von h0_inventur.sh: Befehle aus docs/11:739-743 in dieser Reihenfolge (uname -a; zcat
# /proc/config.gz; lsmod; fuser /dev/mem; systemctl is-active iiod tetra-hochlauf tetra-bsd), dazu tetra-telefon
# (KORREKTURPLAN AP-55 Aufgabe 1) und tetra-web (Nachschaerfung: TV2/deploy/services.tsv:21-25,33, am_hochlauf nein;
# ihr Endpunkt control startet tetra-bsd/tetra-hochlauf, TV2/sw/webui/tetra_webui.c:1206-1215)
def soll_h0(w):
    return [('uname', ['-a']), ('zcat', [w + '/proc/config.gz']), ('lsmod', []), ('fuser', [w + '/dev/mem']),
            ('systemctl', ['is-active', 'iiod']), ('systemctl', ['is-active', 'tetra-hochlauf']),
            ('systemctl', ['is-active', 'tetra-bsd']), ('systemctl', ['is-active', 'tetra-telefon']),
            ('systemctl', ['is-active', 'tetra-web'])]


# SOLL von messpunkte.sh (KORREKTURPLAN AP-55 Aufgabe 2): M1 status + check-clk 85899 9 (docs/11:844,848), M2 adi-dump
# + dmesg (docs/11:779,882), M6 rd CNT_LATE + rd CNT_COMMIT_DROP (docs/11:886)
SOLL_MP = [('hnapctl', ['-d', 'mem', 'status']), ('hnapctl', ['-d', 'mem', 'check-clk', '85899', '9']),
           ('hnapctl', ['-d', 'mem', 'adi-dump']), ('dmesg', []), ('hnapctl', ['-d', 'mem', 'rd', 'CNT_LATE']),
           ('hnapctl', ['-d', 'mem', 'rd', 'CNT_COMMIT_DROP'])]
MP_ATTR = {'in_voltage_sampling_frequency': '2048000', 'rx_path_rates': 'BBPLL:983040000 ADC:16384000 R2:8192000 '
           'R1:4096000 RF:2048000 RXSAMP:2048000', 'tx_path_rates': 'BBPLL:983040000 DAC:16384000 T2:8192000 '
           'T1:4096000 TF:2048000 TXSAMP:2048000', 'out_altvoltage0_RX_LO_frequency': '434899998',
           'out_altvoltage1_TX_LO_frequency': '439699998', 'xo_correction': '40000000'}


def mp_baum(d, iio=True):
    w = os.path.join(d, 'w')
    board_proc_sys(w)
    schreibe(w + '/sys/bus/iio/devices/iio:device0/name', 'cf-ad9361-lpc\n')
    if iio:
        schreibe(w + '/sys/bus/iio/devices/iio:device1/name', 'ad9361-phy\n')
        for a, v in MP_ATTR.items():
            schreibe(w + '/sys/bus/iio/devices/iio:device1/' + a, v + '\n')
    return w


def k2_env(d, w):
    return basis_env(d, {'HNAP_WURZEL': w, 'HNAP_BIN': BIN, 'HNAP_ZCAT': BIN + '/zcat', 'HNAP_UNAME': BIN + '/uname',
                         'HNAP_LSMOD': BIN + '/lsmod', 'HNAP_FUSER': BIN + '/fuser',
                         'HNAP_SYSTEMCTL': BIN + '/systemctl', 'HNAP_DMESG': BIN + '/dmesg'})


def aufrufe_board(log):
    return [(r['prog'], r['argv']) for r in log if r.get('prog') in WERKZEUGE_BOARD + ('hnapctl',)]


H0_FAELLE = [
    # id, Baum, Fall-Einstellungen, Argumente, erwarteter Exit, Pflichttext in der Ausgabe
    ('gut', {}, {}, [], 0, 'H0 erfuellt'),
    ('gut_dateien', {'dateien': True}, {}, ['--dateien'], 0, 'Dateien vollstaendig'),
    ('tetra_bsd_aktiv', {}, {'dienste': {'tetra-bsd': 'active'}}, [], 1,
     'systemctl stop tetra-bsd tetra-telefon tetra-hochlauf'),                     # Abhilfe docs/11:726
    ('dev_mem_belegt', {}, {'fuser': ' 1234'}, [], 1, None),
    ('state_unknown', {'state': 'unknown'}, {}, [], 1, None),
    ('strict_devmem_y', {'konfig': KONFIG_GUT.replace('# CONFIG_STRICT_DEVMEM is not set', 'CONFIG_STRICT_DEVMEM=y')},
     {}, [], 1, None),
    ('dateien_ohne_bitstrom', {'dateien': True, 'ohne': ('/lib/firmware/hnap_libresdr.bit.bin',)}, {}, ['--dateien'],
     1, None),
    # Zusatzfaelle
    ('iiod_aktiv', {}, {'dienste': {'iiod': 'active'}}, [], 1, 'systemctl stop iiod'),
    ('tetra_telefon_aktiv', {}, {'dienste': {'tetra-telefon': 'active'}}, [], 1,
     'systemctl stop tetra-bsd tetra-telefon tetra-hochlauf'),
    ('tetra_hochlauf_activating', {}, {'dienste': {'tetra-hochlauf': 'activating'}}, [], 1, None),
    ('tetra_bsd_failed', {}, {'dienste': {'tetra-bsd': 'failed'}}, [], 0, None),
    ('tetra_web_aktiv', {}, {'dienste': {'tetra-web': 'active'}}, [], 1, 'systemctl stop tetra-web'),
    ('ad9361_y', {'konfig': KONFIG_GUT.replace('CONFIG_AD9361=m', 'CONFIG_AD9361=y')}, {}, [], 1, None),
    ('cf_axi_adc_fehlt', {'konfig': KONFIG_GUT.replace('CONFIG_CF_AXI_ADC=y\n', '')}, {}, [], 1, None),
    ('devmem_nicht_gesetzt', {'konfig': KONFIG_GUT.replace('CONFIG_DEVMEM=y\n', '# CONFIG_DEVMEM is not set\n')}, {},
     [], 1, None),
    ('config_gz_fehlt', {'config_da': False}, {}, [], 1, None),
    ('modul_fehlt', {'modul': False}, {}, [], 1, None),
    ('dateien_hnapctl_nicht_ausfuehrbar', {'dateien': True, 'modus': {'/root/hnap/hnapctl': 0o644}}, {},
     ['--dateien'], 1, None),
    ('aufruf_falsch', {}, {}, ['--falsch'], 2, None),
]
H0_PLAN = ('gut', 'tetra_bsd_aktiv', 'dev_mem_belegt', 'state_unknown', 'strict_devmem_y', 'dateien_ohne_bitstrom')


def h0_fall(skript, shell, fall, wurzel):
    fid, baum, einst, args, soll_rc, text = fall
    d = os.path.join(wurzel, 'h0', fid, shell)
    shutil.rmtree(d, ignore_errors=True)
    w = h0_baum(d, **baum)
    schreibe(os.path.join(d, 'fall.json'), json.dumps(einst))
    spur = os.path.join(d, 'strace.txt')
    rc, out, err = lauf(SHELLS[shell] + [skript] + args, env=k2_env(d, w), spur=spur, trace=TRACE_K2)
    v = k2_spur(spur_lesen(spur), {'/dev/null'})
    log = protokoll(os.path.join(d, 'aufrufe.jsonl'))
    ist = aufrufe_board(log)
    soll = [] if soll_rc == 2 else [(p, a) for p, a in soll_h0(w)]
    befehle = [r.get('befehl') for r in log if r.get('prog') == 'hnapctl']
    fehler = []
    if rc != soll_rc:
        fehler.append('Exit %d statt %d' % (rc, soll_rc))
    if text and text not in out:
        fehler.append('Ausgabe ohne %r' % text)
    if [list(x) for x in ist] != [list(x) for x in soll]:
        fehler.append('Werkzeugaufrufe %s statt %s' % (ist, soll))
    if befehle:
        fehler.append('hnapctl aufgerufen: %s' % befehle)
    for k in ('schreibend', 'aendernd', 'werkzeug_execve'):
        if v[k]:
            fehler.append('%s: %s' % (k, v[k][:3]))
    if any(r.get('verletzung') for r in log):
        fehler.append('Verletzung: %s' % [r['verletzung'] for r in log if r.get('verletzung')])
    if re.search(r'Illegal number|arithmetic|syntax error|unbound variable|parameter not set|not found', out + err):
        fehler.append('Shellfehler: %s' % (out + err)[-200:])
    return {'fall': fid, 'shell': shell, 'rc': rc, 'fehler': fehler, 'oeffnungen': v['oeffnungen_geprueft'],
            'aufrufe': len(ist)}


MP_FAELLE = [
    # id, iio vorhanden, Fall-Einstellungen, Ausgabedatei (relativ zum Fall; None = ohne Argument), erwarteter Exit
    ('gut', True, {}, 'aus/messung.txt', 0),
    ('ohne_ad9361_phy', False, {}, 'aus/messung.txt', 1),
    ('hnapctl_kode3', True, {'hnapctl_rc': {'status': 3, 'check-clk': 3, 'adi-dump': 3, 'rd': 3}}, 'aus/messung.txt', 1),
    ('aufruf_ohne_datei', True, {}, None, 2),
    ('datei_nicht_beschreibbar', True, {}, 'fehlt/messung.txt', 2),
]


def mp_fall(skript, shell, fall, wurzel):
    fid, iio, einst, datei, soll_rc = fall
    d = os.path.join(wurzel, 'mp', fid, shell)
    shutil.rmtree(d, ignore_errors=True)
    w = mp_baum(d, iio)
    schreibe(os.path.join(d, 'fall.json'), json.dumps(einst))
    args, erlaubt = [], {'/dev/null'}
    if datei:
        ap = os.path.join(d, datei)
        if datei.startswith('aus/'):
            schreibe(ap, 'VORHER\n')
        args, erlaubt = [ap], {'/dev/null', os.path.normpath(ap)}
    spur = os.path.join(d, 'strace.txt')
    rc, out, err = lauf(SHELLS[shell] + [skript] + args, env=k2_env(d, w), spur=spur, trace=TRACE_K2)
    v = k2_spur(spur_lesen(spur), erlaubt)
    log = protokoll(os.path.join(d, 'aufrufe.jsonl'))
    ist = [list(x) for x in aufrufe_board(log)]
    befehle = [r.get('befehl') for r in log if r.get('prog') == 'hnapctl']
    fehler = []
    if rc != soll_rc:
        fehler.append('Exit %d statt %d' % (rc, soll_rc))
    soll = [] if soll_rc == 2 else [[p, a] for p, a in SOLL_MP]
    if ist != soll:
        fehler.append('Werkzeugaufrufe %s statt %s' % (ist, soll))
    if any(b not in HNAPCTL_LESEND for b in befehle):
        fehler.append('hnapctl mit schreibendem/unbekanntem Unterbefehl: %s' % befehle)
    for k in ('schreibend', 'aendernd', 'werkzeug_execve'):
        if v[k]:
            fehler.append('%s: %s' % (k, v[k][:3]))
    if datei and datei.startswith('aus/'):
        inhalt = lies(os.path.join(d, datei)) or ''
        if not inhalt.startswith('VORHER\n'):
            fehler.append('vorhandener Inhalt nicht erhalten (kein Anhaengen)')
        pflicht = ['boot_id ' + BOOT_ID, 'uptime ' + UPTIME, 'Ende messpunkte.sh, Kode %d' % soll_rc]
        if fid == 'gut':
            pflicht += ['%s = %s' % kv for kv in MP_ATTR.items()]
            pflicht += ['STAT_LCLK_HZ 85899', '0x405c = 0x00000000', 'Tuning TX FAILED!', 'LAT_LOOP']
        if fid == 'ohne_ad9361_phy':
            pflicht += ['kein ad9361-phy']
        if fid == 'hnapctl_kode3':
            pflicht += ['(Kode 3)']
        fehlt = [p for p in pflicht if p not in inhalt]
        if fehlt:
            fehler.append('Block ohne %s' % fehlt)
        if not inhalt.rstrip('\n').endswith('Kode %d ===' % soll_rc):
            fehler.append('Block endet nicht mit dem Endvermerk')
    if any(r.get('verletzung') for r in log):
        fehler.append('Verletzung')
    if re.search(r'Illegal number|arithmetic|syntax error|unbound variable|parameter not set|not found', out + err):
        fehler.append('Shellfehler: %s' % (out + err)[-200:])
    return {'fall': fid, 'shell': shell, 'rc': rc, 'fehler': fehler, 'oeffnungen': v['oeffnungen_geprueft']}


def k2_gruppe(h0_skript, mp_skript, wurzel, faelle_h0=None, faelle_mp=None):
    auftraege = []
    with cf.ThreadPoolExecutor(JOBS) as ex:
        for f in H0_FAELLE:
            if faelle_h0 is None or f[0] in faelle_h0:
                for s in SHELLS:
                    auftraege.append(('h0', ex.submit(h0_fall, h0_skript, s, f, wurzel)))
        for f in MP_FAELLE:
            if faelle_mp is None or f[0] in faelle_mp:
                for s in SHELLS:
                    auftraege.append(('mp', ex.submit(mp_fall, mp_skript, s, f, wurzel)))
        return [(art, a.result()) for art, a in auftraege]


# ================================================================================================ K3 uebertrage.sh
PROGRAMME = ('hnap_pl', 'hnapctl', 'iqcap', 'iqplay')


def lieferbaum():
    """Baum mit den echten Erzeugnissen: der Baum unter Pruefung, sonst (Baumkopie ohne build/) der Hauptbaum"""
    for kandidat in (FPGA, F_HAUPT):
        if os.path.isfile(kandidat + '/tb/ap41/build/out/hnap_libresdr.bit.bin') and \
                all(os.path.isfile(kandidat + '/sw/build/arm_static/' + p) for p in PROGRAMME):
            return kandidat
    return None


def soll_dateien(baum):
    """SOLL-Liste (Quelle, Ziel, Modus) nach KORREKTURPLAN AP-55 Aufgabe 3, unabhaengig von uebertrage.sh"""
    s = [(baum + '/tb/ap41/build/out/hnap_libresdr.bit.bin', '/lib/firmware/hnap_libresdr.bit.bin', '644')]
    s += [(baum + '/sw/build/arm_static/' + p, '/root/hnap/' + p, '755') for p in PROGRAMME]
    s += [(baum + '/sw/hnap_up.sh', '/root/hnap/hnap_up.sh', '755')]
    s += [(p, '/root/hnap/' + os.path.basename(p), '755') for p in sorted(glob.glob(baum + '/sw/inbetriebnahme/*.sh'))]
    s += [(os.path.abspath(baum + '/../HNAP4PlutoSDR/AD9361_256kSPS.ftr'), '/root/AD9361_256kSPS.ftr', '644')]
    s += [(p, '/etc/systemd/system/' + os.path.basename(p), '644') for p in sorted(glob.glob(baum + '/sw/deploy/*.service'))]
    s += [(baum + '/sw/deploy/hnap.env.beispiel', '/etc/hnap/hnap.env.beispiel', '644')]
    return s


def board_leer(d):
    board = os.path.join(d, 'board')
    shutil.rmtree(board, ignore_errors=True)
    for p in ('/lib/firmware', '/root', '/etc/systemd/system'):
        os.makedirs(board + p)
    return board


def k3_lauf(skript, shell, d, baum, extra=None, ohne=()):
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    board = board_leer(d)
    schreibe(os.path.join(d, 'fall.json'), '{}')
    env = basis_env(d, {'BOARD': ADRESSE, 'SSHPASS': PASSWORT, 'HNAP_SSHPASS': BIN + '/sshpass',
                        'HNAP_SSH': BIN + '/ssh', 'HNAP_SCP': BIN + '/scp', 'HNAP_SHA256SUM': BIN + '/sha256sum',
                        'HNAP_FILE': BIN + '/file', 'TB_BOARD': board})
    if baum and os.path.realpath(baum) != os.path.realpath(os.path.join(os.path.dirname(skript), '..', '..')):
        env['HNAP_BAUM'] = baum
    env.update(extra or {})
    for k in ohne:
        env.pop(k, None)
    spur = os.path.join(d, 'strace.txt')
    rc, out, err = lauf(SHELLS[shell] + [skript], env=env, spur=spur, trace=TRACE_K3, timeout=300)
    ev = spur_lesen(spur)
    log = protokoll(os.path.join(d, 'aufrufe.jsonl'))
    return rc, out + err, log, ev, board


def k3_netzregeln(log, ev):
    """Regeln, die fuer jeden Lauf gelten: sshpass -e, Passwort in keinem argv, keine Falle/Verletzung, kein execve
    eines echten Netzwerkzeugs, nur die Adresse 192.0.2.1 (die Attrappen weisen jede andere ab)"""
    fehler = []
    for r in log:
        if r.get('verletzung'):
            fehler.append('Verletzung: %s' % r['verletzung'])
        if any(PASSWORT in a for a in r.get('argv', [])):
            fehler.append('Passwort im argv von %s' % r.get('prog'))
        if r.get('prog') in ('ssh', 'scp') and not r.get('via_sshpass'):
            fehler.append('%s ohne sshpass -e' % r.get('prog'))
        if r.get('prog') == 'sshpass' and (r.get('argv') or [''])[0] != '-e':
            fehler.append('sshpass ohne -e')
    for e in ev:
        if e['name'] != 'execve':
            continue
        p = erster_string(e['args']) or ''
        argv = execve_argv(e['args'])
        if any(PASSWORT in a for a in argv):
            fehler.append('Passwort im execve-argv von %s' % p)
        if os.path.basename(p) in WERKZEUGE_NETZ and p != os.path.join(BIN, os.path.basename(p)):
            fehler.append('execve %s = %s' % (p, e['ret']))
    return fehler


def netz_befehle(log):
    out = []
    for r in log:
        if r.get('prog') == 'ssh' and 'befehl' in r:
            out.append(('ssh', r['befehl']))
        elif r.get('prog') == 'scp' and 'ziel' in r:
            out.append(('scp', r['quelle'], r['ziel']))
    return out


VERBOTEN_BOARD = re.compile(r'\bsystemctl\s+(?!daemon-reload\b)(enable|start|restart|reboot|reenable|link|preset|'
                            r'isolate|poweroff|halt|kexec)\b|\breboot\b|\bshutdown\b|\bpoweroff\b')


def norm(x):
    """Netzaufruf mit normierter Quelle (uebertrage.sh reicht $BAUM/../HNAP4PlutoSDR/... unnormiert weiter)"""
    return ('scp', os.path.normpath(x[1]), x[2]) if x[0] == 'scp' else tuple(x)


def k3_gutfall_bewerten(rc, log, ev, board, soll):
    fehler = k3_netzregeln(log, ev)
    if rc != 0:
        fehler.append('Exit %d' % rc)
    n = netz_befehle(log)
    if not n or n[0] != ('ssh', 'mkdir -p /root/hnap /etc/hnap'):
        fehler.append('erster Netzaufruf %s statt mkdir -p /root/hnap /etc/hnap' % (n[0] if n else None,))
    reload = [x for x in n if x == ('ssh', 'systemctl daemon-reload')]
    if len(reload) != 1 or not n or n[-1] != ('ssh', 'systemctl daemon-reload'):
        fehler.append('daemon-reload %d-mal, letzter Netzaufruf %s' % (len(reload), n[-1] if n else None))
    verboten = [x for x in n if x[0] == 'ssh' and VERBOTEN_BOARD.search(x[1])]
    if verboten:
        fehler.append('verbotene Board-Befehle %s' % verboten)
    soll_ziel = {z: (q, m) for q, z, m in soll}
    gesehen, i = [], 1
    mitte = n[1:-1] if len(n) >= 2 else []
    while i - 1 < len(mitte):
        x = mitte[i - 1]
        if x[0] != 'scp' or not x[2].endswith('.neu') or x[2][:-4] not in soll_ziel:
            fehler.append('unerwarteter Netzaufruf %s' % (x,))
            break
        ziel = x[2][:-4]
        q, m = soll_ziel[ziel]
        erwartet = [('scp', q, ziel + '.neu'), ('ssh', 'sha256sum %s.neu' % ziel),
                    ('ssh', 'chmod %s %s.neu && mv -f %s.neu %s' % (m, ziel, ziel, ziel))]
        if [norm(y) for y in mitte[i - 1:i + 2]] != erwartet:
            fehler.append('Folge fuer %s: %s statt %s' % (ziel, mitte[i - 1:i + 2], erwartet))
            break
        gesehen.append(ziel)
        i += 3
    if sorted(gesehen) != sorted(soll_ziel):
        fehler.append('uebertragen %s, Soll %s' % (sorted(gesehen), sorted(soll_ziel)))
    # sha256 lokal zwischen scp und chmod derselben Datei
    for ziel in gesehen:
        q = soll_ziel[ziel][0]
        idx_scp = next((k for k, r in enumerate(log) if r.get('prog') == 'scp' and r.get('ziel') == ziel + '.neu'), -1)
        idx_chm = next((k for k, r in enumerate(log) if r.get('prog') == 'ssh' and
                        (r.get('befehl') or '').startswith('chmod ') and (r.get('befehl') or '').endswith(' ' + ziel)), -1)
        lokal = [k for k, r in enumerate(log) if r.get('prog') == 'sha256sum' and
                 [os.path.normpath(a) for a in r.get('argv', [])] == [q]]
        if not any(idx_scp < k < idx_chm for k in lokal):
            fehler.append('sha256 lokal fuer %s fehlt zwischen scp und chmod' % ziel)
    # Endzustand am Board
    for q, z, m in soll:
        p = board + z
        if not os.path.isfile(p):
            fehler.append('%s fehlt am Board' % z)
            continue
        if stat.S_IMODE(os.stat(p).st_mode) != int(m, 8):
            fehler.append('%s Modus %o statt %s' % (z, stat.S_IMODE(os.stat(p).st_mode), m))
        if sha(p) != sha(q):
            fehler.append('%s sha256 ungleich der Quelle' % z)
    reste = [os.path.join(r, f) for r, _, fs in os.walk(board) for f in fs if f.endswith('.neu')]
    if reste:
        fehler.append('.neu-Reste %s' % reste)
    # Vorpruefungen am Host gelaufen
    if not any(r.get('prog') == 'sha256sum' and r.get('argv') == ['-c', 'tb/ap41/build/out/quellen.sha256'] for r in log):
        fehler.append('sha256sum -c quellen.sha256 nicht aufgerufen')
    for p in PROGRAMME:
        if not any(r.get('prog') == 'file' and (r.get('argv') or [''])[-1].endswith('/sw/build/arm_static/' + p)
                   for r in log):
            fehler.append('file fuer %s nicht aufgerufen' % p)
    return fehler, {'netzaufrufe': len(n), 'dateien': len(gesehen)}


def k3_abweisung_bewerten(rc, log, ev, soll_rc=None):
    """Abweisung vor jedem Netzaufruf"""
    fehler = k3_netzregeln(log, ev)
    if rc == 0 or (soll_rc is not None and rc != soll_rc):
        fehler.append('Exit %d (Soll %s)' % (rc, soll_rc if soll_rc is not None else '!= 0'))
    netz = [r for r in log if r.get('prog') in WERKZEUGE_NETZ]
    if netz:
        fehler.append('%d Netzaufrufe trotz Abweisung' % len(netz))
    return fehler


def syn_baum(d, variante):
    """Kleiner Lieferbaum fuer die Abweisungen: echte Skripte aus dem Baum unter Pruefung, eigene Bitstrom-Attrappen,
    ARM-Proben aus build/arm"""
    f = os.path.join(d, 'F')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(f + '/sw/inbetriebnahme')
    shutil.copy2(HNAP_UP, f + '/sw/hnap_up.sh')
    for p in glob.glob(IB + '/*.sh'):
        shutil.copy2(p, f + '/sw/inbetriebnahme/')
    shutil.copytree(DEPLOY, f + '/sw/deploy')
    schreibe(f + '/board/x.v', 'module x; endmodule\n')
    schreibe(f + '/rtl/hnap_x.v', 'module hnap_x; endmodule\n')
    out = f + '/tb/ap41/build/out'
    schreibe(out + '/hnap_libresdr.bit', b'BIT' * 100)
    schreibe(out + '/hnap_libresdr.bit.bin', b'BIN' * 100)
    t = time.time() - 1000
    os.utime(out + '/hnap_libresdr.bit', (t, t))
    os.utime(out + '/hnap_libresdr.bit.bin', (t + 10, t + 10))
    schreibe(out + '/reports/summary.txt', 'part=xc7z020clg400-1\nwns=0.213\nresult=bit_ok\n')
    schreibe(out + '/quellen.sha256', ''.join('%s  %s\n' % (sha(f + '/' + p), p) for p in ('board/x.v', 'rtl/hnap_x.v')))
    for p in PROGRAMME:
        os.makedirs(f + '/sw/build/arm_static', exist_ok=True)
        shutil.copy2(os.path.join(B, 'arm', 'statisch'), f + '/sw/build/arm_static/' + p)
    schreibe(d + '/HNAP4PlutoSDR/AD9361_256kSPS.ftr', lies(FTR_QUELLE))
    if variante == 'dynamisch':
        shutil.copy2(os.path.join(B, 'arm', 'dynamisch'), f + '/sw/build/arm_static/hnapctl')
    elif variante == 'x86_statisch':
        shutil.copy2(os.path.join(B, 'arm', 'x86_statisch'), f + '/sw/build/arm_static/hnap_pl')
    elif variante == 'aarch64_statisch':
        shutil.copy2(os.path.join(B, 'arm', 'aarch64_statisch'), f + '/sw/build/arm_static/hnap_pl')
    elif variante == 'fremde_einheit':
        # eine Einheit mit dem Namen einer TETRA-Einheit (TV2/deploy/services.tsv:32) in sw/deploy
        schreibe(f + '/sw/deploy/tetra-bsd.service', '[Unit]\nDescription=Attrappe tb/ap55\n\n[Service]\n'
                 'Type=oneshot\nExecStart=/bin/true\n')
    elif variante == 'quellen_veraltet':
        schreibe(f + '/board/x.v', 'module x; wire a; endmodule\n')
    elif variante == 'bitbin_aelter':
        os.utime(out + '/hnap_libresdr.bit.bin', (t - 10, t - 10))
    elif variante == 'nicht_bit_ok':
        schreibe(out + '/reports/summary.txt', 'part=xc7z020clg400-1\nwns=-0.100\nresult=timing_fail\n')
    elif variante == 'summary_fehlt':
        os.remove(out + '/reports/summary.txt')
    return f


K3_ABWEISUNG = ('dynamisch', 'x86_statisch', 'quellen_veraltet', 'bitbin_aelter', 'nicht_bit_ok', 'summary_fehlt',
                'aarch64_statisch', 'fremde_einheit')
# Nachschaerfung 2026-11-25: diese Abweisungen muessen genau mit Kode 3 enden (Vorpruefung, uebertrage.sh Kopf)
K3_KODE3 = ('aarch64_statisch', 'fremde_einheit')


def k3_fall(skript, shell, art, wurzel, baum):
    d = os.path.join(wurzel, 'k3', art, shell)
    if art == 'gut':
        rc, out, log, ev, board = k3_lauf(skript, shell, d, baum)
        fehler, wert = k3_gutfall_bewerten(rc, log, ev, board, soll_dateien(baum))
        return {'fall': art, 'shell': shell, 'rc': rc, 'fehler': fehler, 'board': board, **wert}
    if art == 'syn_gut':
        f = syn_baum(os.path.join(wurzel, 'k3syn', art, shell), 'gut')
        rc, out, log, ev, board = k3_lauf(skript, shell, d, f)
        fehler, wert = k3_gutfall_bewerten(rc, log, ev, board, soll_dateien(f))
        return {'fall': art, 'shell': shell, 'rc': rc, 'fehler': fehler, **wert}
    if art in ('ohne_board', 'ohne_sshpass', 'board_leer'):
        extra = {'BOARD': ''} if art == 'board_leer' else None
        ohne = {'ohne_board': ('BOARD',), 'ohne_sshpass': ('SSHPASS',)}.get(art, ())
        rc, out, log, ev, board = k3_lauf(skript, shell, d, baum, extra=extra, ohne=ohne)
        fehler = k3_abweisung_bewerten(rc, log, ev, soll_rc=2)
        if log:
            fehler.append('Werkzeugaufrufe trotz fehlender Umgebung: %s' % [r.get('prog') for r in log])
        return {'fall': art, 'shell': shell, 'rc': rc, 'fehler': fehler}
    if art == 'sha_abweichung':
        ziel = '/root/hnap/hnapctl'
        rc, out, log, ev, board = k3_lauf(skript, shell, d, baum, extra={'TB_SCP_VERFAELSCHE': ziel + '.neu'})
        fehler = k3_netzregeln(log, ev)
        if rc == 0:
            fehler.append('Exit 0 trotz sha256-Abweichung')
        n = netz_befehle(log)
        if any(x[0] == 'ssh' and ('chmod' in x[1] or 'mv ' in x[1]) and ziel + '.neu' in x[1] for x in n):
            fehler.append('chmod/mv fuer die abweichende Datei')
        k_sha = next((k for k, x in enumerate(n) if x == ('ssh', 'sha256sum %s.neu' % ziel)), None)
        if k_sha is None:
            fehler.append('entfernte sha256-Pruefung fuer %s fehlt' % ziel)
        elif n[k_sha + 1:]:
            fehler.append('Netzaufrufe nach der Abweichung: %s' % n[k_sha + 1:])
        if os.path.exists(board + ziel):
            fehler.append('%s am Board angelegt' % ziel)
        if ('ssh', 'systemctl daemon-reload') in n:
            fehler.append('daemon-reload nach Abweichung')
        return {'fall': art, 'shell': shell, 'rc': rc, 'fehler': fehler}
    # Abweisungen am Host (synthetischer Lieferbaum)
    f = syn_baum(os.path.join(wurzel, 'k3syn', art, shell), art)
    rc, out, log, ev, board = k3_lauf(skript, shell, d, f)
    fehler = k3_abweisung_bewerten(rc, log, ev, soll_rc=3 if art in K3_KODE3 else None)
    return {'fall': art, 'shell': shell, 'rc': rc, 'fehler': fehler, 'meldung': out.strip().splitlines()[-1:]}


K3_FAELLE = ('gut', 'syn_gut', 'ohne_board', 'ohne_sshpass', 'board_leer', 'sha_abweichung') + K3_ABWEISUNG


def k3_gruppe(skript, wurzel, baum, faelle=K3_FAELLE):
    with cf.ThreadPoolExecutor(JOBS) as ex:
        a = [ex.submit(k3_fall, skript, s, f, wurzel, baum) for f in faelle for s in SHELLS]
        return [x.result() for x in a]


def arm_proben():
    d = os.path.join(B, 'arm')
    os.makedirs(d, exist_ok=True)
    schreibe(d + '/probe.c', 'int main(void) { return 0; }\n')
    r = {}
    for name, cc, schalter in (('statisch', ARM_CC, ['-static']), ('dynamisch', ARM_CC, []),
                               ('x86_statisch', 'gcc', ['-static']), ('aarch64_statisch', AARCH64_CC, ['-static'])):
        rc, out, err = lauf([cc, '-O2'] + schalter + ['-o', d + '/' + name, d + '/probe.c'])
        r[name] = (rc, lauf(['/usr/bin/file', '-b', d + '/' + name])[1].strip() if rc == 0 else err.strip()[-200:])
    return r


# ================================================================================================ K4 Einheiten
INSTANZEN = ('hnap-hochlauf@bs.service', 'hnap-pl@bs.service', 'hnap-hochlauf@ue.service', 'hnap-pl@ue.service')


def unit_lesen(text):
    abschnitte, akt = {}, None
    for z in text.splitlines():
        s = z.strip()
        if not s or s[0] in '#;':
            continue
        m = re.match(r'^\[(.+)\]$', s)
        if m:
            akt = m.group(1)
            abschnitte.setdefault(akt, [])
            continue
        if '=' in s and akt:
            k, v = s.split('=', 1)
            abschnitte[akt].append((k.strip(), v.strip()))
    return abschnitte


def werte(ab, sek, key):
    return [v for k, v in ab.get(sek, []) if k == key]


def k4_verify(deploy_dir, tag):
    """systemd-analyze verify --man=no an Kopien, in denen /root/hnap/ auf Stellvertreter zeigt"""
    d = os.path.join(B, 'k4', tag)
    shutil.rmtree(d, ignore_errors=True)
    stub, units = d + '/stub', d + '/units'
    for p in ('hnap_up.sh', 'hnap_pl'):
        schreibe(stub + '/' + p, '#!/bin/sh\nexit 0\n', 0o755)
    os.makedirs(units)
    for p in glob.glob(deploy_dir + '/*.service'):
        schreibe(units + '/' + os.path.basename(p), lies(p).replace('/root/hnap/', stub + '/'), 0o644)
    env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': os.path.join(B, 'home'), 'LC_ALL': 'C'}
    r = {}
    for inst in INSTANZEN:
        rc, out, err = lauf(['systemd-analyze', 'verify', '--man=no', units + '/' + inst], env=env)
        r[inst] = (rc, (out + err).strip())
    return r


def k4_inhalt(deploy_dir):
    fehler = []
    h = unit_lesen(lies(deploy_dir + '/hnap-hochlauf@.service') or '')
    p = unit_lesen(lies(deploy_dir + '/hnap-pl@.service') or '')
    # hnap-hochlauf@.service (Plan Aufgabe 4)
    soll_h = {('Service', 'Type'): ['oneshot'], ('Service', 'RemainAfterExit'): ['yes'],
              ('Service', 'TimeoutStartSec'): ['180'], ('Service', 'EnvironmentFile'): ['-/etc/hnap/hnap.env'],
              ('Service', 'ExecStart'): ['/root/hnap/hnap_up.sh start -r %i $HNAP_UP_ARGS'],
              ('Service', 'ExecStop'): ['/root/hnap/hnap_up.sh stopp']}
    for (s, k), v in soll_h.items():
        if werte(h, s, k) != v:
            fehler.append('hochlauf %s.%s = %s statt %s' % (s, k, werte(h, s, k), v))
    after = ' '.join(werte(h, 'Unit', 'After')).split()
    if sorted(after) != ['local-fs.target', 'network.target']:
        fehler.append('hochlauf After = %s' % after)
    # hnap-pl@.service (Plan Aufgabe 5)
    for k in ('Requires', 'After', 'PartOf'):
        if werte(p, 'Unit', k) != ['hnap-hochlauf@%i.service']:
            fehler.append('pl Unit.%s = %s' % (k, werte(p, 'Unit', k)))
    for (s, k), v in {('Service', 'Type'): ['simple'], ('Service', 'Restart'): ['no'],
                      ('Service', 'EnvironmentFile'): ['-/etc/hnap/hnap.env']}.items():
        if werte(p, s, k) != v:
            fehler.append('pl %s.%s = %s statt %s' % (s, k, werte(p, s, k), v))
    es = werte(p, 'Service', 'ExecStart')
    t = es[0].split() if len(es) == 1 else []
    if not (t[:3] == ['/root/hnap/hnap_pl', '-r', '%i'] and '--no-rf-enable' in t and
            any(t[i:i + 2] == ['-d', 'mem'] for i in range(len(t))) and t[-1] == '$HNAP_PL_ARGS'):
        fehler.append('pl ExecStart = %s' % es)
    if werte(p, 'Service', 'ExecStop'):
        fehler.append('pl hat ExecStop')
    # kein [Install] in irgendeiner Datei von sw/deploy
    for f in sorted(glob.glob(deploy_dir + '/*')):
        if re.search(r'^\s*\[Install\]', lies(f) or '', re.M):
            fehler.append('%s hat [Install]' % os.path.basename(f))
    # Nachschaerfung 2026-11-25 (Abnahme AP-55, Mutant X17 'Restart=on-failure' im Hochlauf): genau die Abschnitte und
    # Schluessel aus Plan Aufgaben 4 und 5 (dazu Description), jeder Schluessel genau einmal - ein zusaetzlicher
    # Schluessel (Restart=, RestartSec=, Conflicts=, WantedBy= ...) faellt auf
    for name, ab in (('hnap-hochlauf@.service', h), ('hnap-pl@.service', p)):
        ist = {s: sorted(k for k, _ in v) for s, v in ab.items()}
        if ist != SOLL_SCHLUESSEL[name]:
            fehler.append('%s Schluessel %s statt %s' % (name, ist, SOLL_SCHLUESSEL[name]))
    # sw/deploy enthaelt genau die Dateien aus Plan Aufgaben 4-6 (eine fremde *.service wuerde uebertragen)
    dateien = sorted(os.listdir(deploy_dir)) if os.path.isdir(deploy_dir) else []
    if dateien != SOLL_DEPLOY:
        fehler.append('sw/deploy enthaelt %s statt %s' % (dateien, SOLL_DEPLOY))
    return fehler, {'hochlauf': {s: dict(v) for s, v in h.items()}, 'pl': {s: dict(v) for s, v in p.items()}}


SOLL_SCHLUESSEL = {
    'hnap-hochlauf@.service': {'Unit': sorted(['Description', 'After']),
                               'Service': sorted(['Type', 'RemainAfterExit', 'TimeoutStartSec', 'EnvironmentFile',
                                                  'ExecStart', 'ExecStop'])},
    'hnap-pl@.service': {'Unit': sorted(['Description', 'Requires', 'After', 'PartOf']),
                         'Service': sorted(['Type', 'EnvironmentFile', 'ExecStart', 'Restart'])},
}
SOLL_DEPLOY = sorted(['hnap-hochlauf@.service', 'hnap-pl@.service', 'hnap.env.beispiel'])


def k4_env_beispiel(deploy_dir):
    t = lies(deploy_dir + '/hnap.env.beispiel') or ''
    zuw = [z for z in t.splitlines() if z.strip() and not z.lstrip().startswith('#')]
    soll = ["HNAP_UP_ARGS='-g 40 -t -60'", "HNAP_PL_ARGS='-g 40 -t -60'"]           # Plan Aufgabe 6
    kommentar = [z for z in t.splitlines() if z.lstrip().startswith('#')]
    vcxo = any('--vcxo 141' in z for z in kommentar)
    return zuw == soll and vcxo, {'zuweisungen': zuw, 'kommentar_vcxo_141': vcxo}


def k4_gruppe(deploy_dir, tag):
    v = k4_verify(deploy_dir, tag)
    verify_ok = all(rc == 0 and not out for rc, out in v.values())
    inhalt, wert = k4_inhalt(deploy_dir)
    return verify_ok, v, inhalt, wert


# ================================================================================================ K5 ANLEITUNG
def abbruchkodes(text):
    """Abbruchkodes von hnap_up.sh: dritter Wert jedes abbruch-Aufrufs, dazu jedes 'exit ZAHL'"""
    kodes, unklar, n = set(), [], 0
    for z in text.replace('\\\n', ' ').split('\n'):
        if z.strip().startswith('#'):
            continue
        for m in re.finditer(r'(?<![\w-])abbruch\s+', z):
            n += 1
            lex = shlex.shlex(z[m.end():], posix=True, punctuation_chars=';&|()')
            lex.whitespace_split = True
            toks = []
            try:
                for t in lex:
                    if t in (';', ';;', '||', '&&', '|', ')', '(', '&'):
                        break
                    toks.append(t)
            except ValueError:
                pass
            if len(toks) >= 3 and toks[2].isdigit():
                kodes.add(int(toks[2]))
            else:
                unklar.append(z.strip())
        for m in re.finditer(r'\bexit\s+(\d+)\b', z):
            kodes.add(int(m.group(1)))
    return kodes, unklar, n


def kennwerte_hnap_up(text):
    g = re.search(r'^GESUND="(\d+) (\d+) (\d+) (\d+)"', text, re.M)
    st = re.search(r'^TX_STUMM=(-?\d+)', text, re.M)
    gp = [re.search(r'^%s=(\d+)' % n, text, re.M) for n in ('GPIO_CS', 'GPIO_CLK', 'GPIO_DIN')]
    return {'gesund': tuple(int(x) for x in g.groups()) if g else None,
            'stumm': int(st.group(1)) if st else None,
            'gpio': tuple(int(m.group(1)) for m in gp) if all(gp) else None}


def abschnitt(text, kopf_regex):
    m = re.search(kopf_regex, text, re.M)
    if not m:
        return ''
    rest = text[m.end():]
    n = re.search(r'^## ', rest, re.M)
    return rest[:n.start()] if n else rest


def k5_pruefe(anleitung, hnap_up, baum=FPGA):
    t = lies(anleitung) or ''
    tn = t.replace('−', '-').replace('±', '+-').replace('–', '-')
    up = lies(hnap_up) or ''
    r = []
    fehlt_h = [k for k in range(13) if not re.search(r'^###\s+H%d\b' % k, t, re.M)]
    mp = abschnitt(t, r'^## 4\. Messpunkte')
    fehlt_m = [k for k in range(1, 8) if not re.search(r'^\|\s*M%d\s*\|' % k, mp, re.M)]
    formular = [k for k in (4, 5, 7) if not re.search(r'^\|\s*M%d\s*\|[^\n]*___' % k, mp, re.M)]
    r.append(('k5_h0_bis_h12_m1_bis_m7', not fehlt_h and not fehlt_m and not formular,
              {'H_fehlt': fehlt_h, 'M_fehlt': fehlt_m, 'Formularzeile_fehlt_M': formular}))
    kodes, unklar, n_abbruch = abbruchkodes(up)
    tab = abschnitt(t, r'^## 3\. Abbruchkodes')
    in_tab = {int(m.group(1)) for m in re.finditer(r'^\|\s*`hnap_up\.sh`\s*\|\s*(\d+)\s*\|', tab, re.M)}
    pl3 = bool(re.search(r'^\|\s*`hnap_pl`\s*\|\s*3\s*\|', tab, re.M))
    r.append(('k5_abbruchkodes_hnap_up_und_hnap_pl_3', bool(kodes) and not unklar and kodes <= in_tab and pl3,
              {'hnap_up_kodes_geparst': sorted(kodes), 'abbruch_aufrufe': n_abbruch, 'unklar': unklar,
               'in_tabelle': sorted(in_tab), 'fehlen': sorted(kodes - in_tab), 'hnap_pl_3': pl3}))
    skripte, fehlend = set(), []
    for z in t.splitlines():
        if 'openwifi-Skripte' in z:               # fremde Skripte, die nie auszufuehren sind (docs/11:500)
            continue
        for tok in re.findall(r'[A-Za-z0-9_./*-]+\.sh\b', z):
            if 'TV2/' in tok:
                continue
            skripte.add(tok)
    for tok in sorted(skripte):
        if tok.startswith('sw/'):
            kand = [os.path.join(baum, tok)]
        else:
            b = os.path.basename(tok)
            kand = [os.path.join(baum, 'sw', b), os.path.join(baum, 'sw', 'inbetriebnahme', b)]
        if not any(os.path.isfile(k) and os.access(k, os.X_OK) for k in kand):
            fehlend.append(tok)
    r.append(('k5_genannte_skripte_vorhanden_ausfuehrbar', bool(skripte) and not fehlend,
              {'skripte': sorted(skripte), 'fehlend': fehlend}))
    kw = kennwerte_hnap_up(up)
    befunde = []
    gesund = [tuple(int(x) for x in m.groups()) for m in re.finditer(r'gesund (\d+) (\d+) (\d+) (\d+)', tn)]
    if not gesund or any(g != kw['gesund'] for g in gesund):
        befunde.append('gesund-Aufrufe %s, hnap_up.sh %s' % (gesund, kw['gesund']))
    takt = [(int(a), int(b)) for a, b in re.findall(r'\b(\d{5})\s*\+-\s*(\d+)', tn)]
    if not takt or any(x != kw['gesund'][:2] for x in takt):
        befunde.append('Takt %s' % takt)
    frist = [(int(a), int(b)) for a, b in re.findall(r'(\d+)\s*ms\s*/\s*(\d+)\s*ms', tn)]
    frist += [(int(a), int(b)) for a, b in re.findall(r'Frist (\d+) ms, Raster (\d+) ms', tn)]
    if not frist or any(x != kw['gesund'][2:] for x in frist):
        befunde.append('Frist/Raster %s' % frist)
    stumm = [int(x) for x in re.findall(r'\bauf\s+(-\d+)\s*dB', tn)]
    stumm += [int(x) for x in re.findall(r'Stummpegel[^|\n]*\|\s*(-?\d+)\s*dB', tn)]
    if not stumm or any(x != kw['stumm'] for x in stumm):
        befunde.append('Stummpegel %s, hnap_up.sh %s' % (stumm, kw['stumm']))
    gpio_tab = [tuple(int(x) for x in m) for z in tn.splitlines() if 'GPIO' in z
                for m in re.findall(r'\b(\d{4})\s*/\s*(\d{4})\s*/\s*(\d{4})\b', z)]
    gpio_ber = [(int(a), int(b)) for z in tn.splitlines() if 'GPIO' in z for a, b in re.findall(r'\b(10\d\d)-(10\d\d)\b', z)]
    gpio_alle = {int(x) for z in tn.splitlines() if 'GPIO' in z for x in re.findall(r'\b(10\d\d)\b', z)}
    if (not gpio_tab or any(g != kw['gpio'] for g in gpio_tab) or
            any(b != (min(kw['gpio']), max(kw['gpio'])) for b in gpio_ber) or not gpio_alle <= set(kw['gpio'])):
        befunde.append('GPIO Tabelle %s, Bereiche %s, alle %s, hnap_up.sh %s' % (gpio_tab, gpio_ber, sorted(gpio_alle),
                                                                                kw['gpio']))
    r.append(('k5_kennwerte_gleich_hnap_up_sh', not befunde and None not in kw.values(),
              {'hnap_up_sh': kw, 'gesund_aufrufe': len(gesund), 'takt': len(takt), 'frist': len(frist),
               'stumm': len(stumm), 'gpio_tabelle': gpio_tab, 'befunde': befunde}))
    teil1 = abschnitt(t, r'^## 1\. Was der Nutzer')
    punkte = re.findall(r'^(\d)\. ', teil1, re.M)
    regeln = abschnitt(t, r'^## 5\. Regeln')
    uio = abschnitt(t, r'^## 6\. UIO')
    r.append(('k5_nutzerpunkte_regeln_uio', punkte == ['1', '2', '3', '4', '5'] and
              all(s in regeln for s in ('openwifi', 'SSH', 'Sitzung', 'Uhr')) and '-d mem' in uio,
              {'nutzerpunkte': punkte, 'regeln_zeichen': len(regeln), 'uio_zeichen': len(uio)}))
    return r + k5x_pruefe(t, up, baum)


# ================================================================================================ K5x (Nachschaerfung)
# Nachschaerfung 2026-11-25 nach der Abnahme AP-55 (scratch/korrektur/wf_umsetzung_ergebnis.json, AP-55 open_issues):
# Schnittstellen ANLEITUNG <-> Programme in beiden Richtungen und sicherheitsrelevante Inhalte der Anleitung.
PROGRAMME_KODES = ('hnap_up.sh', 'hnap_pl', 'uebertrage.sh', 'h0_inventur.sh', 'messpunkte.sh')


def shell_kodes(text, funktionen=(), pos=1):
    """Exit-Kodes eines Shell-Skripts: 'exit ZAHL'; 'exit \"$VAR\"' mit allen Zuweisungen VAR=ZAHL; Aufrufe der
    Funktionen in funktionen mit dem Kode als Token Nummer pos nach dem Namen (wie abbruchkodes)"""
    kodes, unklar = set(), []
    for z in text.replace('\\\n', ' ').split('\n'):
        if z.strip().startswith('#'):
            continue
        for m in re.finditer(r'\bexit\s+(\d+)\b', z):
            kodes.add(int(m.group(1)))
        for m in re.finditer(r'\bexit\s+"?\$\{?([A-Za-z_]\w*)', z):
            werte = {int(x) for x in re.findall(r'(?<![\w$])%s=(\d+)\b' % m.group(1), text)}
            if werte:
                kodes |= werte
            else:
                unklar.append(z.strip())
        for f in funktionen:
            for m in re.finditer(r'(?<![\w-])%s\s+' % re.escape(f), z):
                lex = shlex.shlex(z[m.end():], posix=True, punctuation_chars=';&|()')
                lex.whitespace_split = True
                toks = []
                try:
                    for tk in lex:
                        if tk in (';', ';;', '||', '&&', '|', ')', '(', '&'):
                            break
                        toks.append(tk)
                except ValueError:
                    pass
                if len(toks) > pos and toks[pos].isdigit():
                    kodes.add(int(toks[pos]))
                else:
                    unklar.append(z.strip())
    return kodes, unklar


def c_main_kodes(text):
    """Exit-Kodes von main() eines C-Programms: return ZAHL, return BED ? ZAHL : ZAHL, return rc mit rc = ZAHL"""
    m = re.search(r'\nint main\s*\([^)]*\)\s*\{(.*?)\n\}', text, re.S)
    if not m:
        return set(), ['main() nicht gefunden']
    rumpf, kodes, unklar = m.group(1), set(), []
    for ausdruck in re.findall(r'\breturn\b([^;]*);', rumpf):
        a = ausdruck.strip()
        if a.isdigit():
            kodes.add(int(a))
        elif re.fullmatch(r'[^?]*\?\s*(\d+)\s*:\s*(\d+)', a):
            kodes |= {int(x) for x in re.fullmatch(r'[^?]*\?\s*(\d+)\s*:\s*(\d+)', a).groups()}
        elif a == 'rc':
            kodes |= {int(x) for x in re.findall(r'\brc\s*=\s*(\d+)\b', rumpf)}
        else:
            unklar.append('return ' + a)
    kodes |= {int(x) for x in re.findall(r'\bexit\s*\(\s*(\d+)\s*\)', rumpf)}
    return kodes, unklar


def programm_kodes(baum, up):
    ib = os.path.join(baum, 'sw', 'inbetriebnahme')
    k = {}
    k['hnap_up.sh'] = shell_kodes(up, ('abbruch',), 2)
    k['hnap_pl'] = c_main_kodes(lies(os.path.join(baum, 'sw', 'hnap_pl_main.c')) or '')
    k['uebertrage.sh'] = shell_kodes(lies(os.path.join(ib, 'uebertrage.sh')) or '', ('halt',), 1)
    k['h0_inventur.sh'] = shell_kodes(lies(os.path.join(ib, 'h0_inventur.sh')) or '')
    k['messpunkte.sh'] = shell_kodes(lies(os.path.join(ib, 'messpunkte.sh')) or '')
    return k


def ohne_klammern(s):
    while True:
        n = re.sub(r'\([^()]*\)', '', s)
        if n == s:
            return s
        s = n


def code_stellen(t):
    """Befehle der Anleitung: Zeilen der Codebloecke (ohne Kommentar ab ' #'), Inline-Code, Ueberschriften"""
    block = re.compile(r'^[ \t]*```[^\n]*\n(.*?)^[ \t]*```[^\n]*$', re.M | re.S)
    zeilen = [re.sub(r'\s+#.*$', '', z) for b in block.findall(t) for z in b.split('\n')]
    rest = block.sub('', t)
    return [z for z in zeilen if z.strip()] + re.findall(r'`([^`\n]+)`', rest) + re.findall(r'^#+ .*$', rest, re.M)


def hnapctl_usage(baum):
    hc = lies(os.path.join(baum, 'sw', 'tools', 'hnapctl.c')) or ''
    m = re.search(r'static int usage\(void\)\s*\{(.*?)\n\}', hc, re.S)
    out = {}
    for name, args in re.findall(r'"  ([a-z][a-z-]*)([^"\\]*)', m.group(1) if m else ''):
        a = args.strip()
        out[name] = a.split('|') if re.fullmatch(r'[a-z]+(\|[a-z]+)+', a) else None
    return out


SYSTEMCTL_VERBEN = ('stop', 'start', 'restart', 'is-active', 'status', 'reset-failed', 'daemon-reload')
HNAP_EINHEIT = re.compile(r'hnap-(hochlauf|pl)@(bs|ue)(\.service)?')


def k5x_pruefe(t, up, baum):
    r = []
    tab = abschnitt(t, r'^## 3\. Abbruchkodes')
    # --- Abbruchkodes: Tabelle == Kodes der Programme (beide Richtungen), Schritttexte nur mit vorhandenen Kodes
    kodes = programm_kodes(baum, up)
    in_tab = {}
    for prog, kode in re.findall(r'^\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|', tab, re.M):
        in_tab.setdefault(prog, set()).add(int(kode))
    befunde = []
    for prog in PROGRAMME_KODES:
        ks, unklar = kodes[prog]
        if not ks or unklar:
            befunde.append('%s: Kodes nicht sicher geparst %s, unklar %s' % (prog, sorted(ks), unklar[:3]))
        tab_k = in_tab.get(prog, set())
        if ks - tab_k:
            befunde.append('%s: Kodes %s fehlen in der Tabelle' % (prog, sorted(ks - tab_k)))
        if tab_k - ks:
            befunde.append('%s: Tabelle nennt Kodes %s, die das Programm nicht hat' % (prog, sorted(tab_k - ks)))
    fremd = sorted(set(in_tab) - set(PROGRAMME_KODES))
    if fremd:
        befunde.append('Tabelle mit unbekanntem Programm %s' % fremd)
    zeilen, schritt = t.split('\n'), []
    for i, z in enumerate(zeilen):
        if not z.lstrip().startswith('- **Abbruchkodes:**'):
            continue
        txt = z.split('**Abbruchkodes:**', 1)[1]
        for w in zeilen[i + 1:]:
            if not w.startswith('  ') or w.lstrip().startswith('- '):
                break
            txt += ' ' + w.strip()
        for teil in ohne_klammern(txt).split(';'):
            m = re.search(r'`([^`]+)`', teil)
            if not m:
                continue
            prog = m.group(1).split()[0]
            zahlen = {int(x) for x in re.findall(r'\b(\d+)\b', re.sub(r'`[^`]*`', ' ', teil))}
            schritt.append((prog, sorted(zahlen)))
            if prog not in kodes:
                befunde.append('Schritttext mit unbekanntem Programm %s' % prog)
            elif zahlen - kodes[prog][0]:
                befunde.append('Schritttext nennt fuer %s die Kodes %s, die es nicht gibt' % (prog, sorted(zahlen - kodes[prog][0])))
    r.append(('k5x_abbruchkodes_beide_richtungen_alle_programme', not befunde and bool(schritt),
              {'programme': {p: sorted(kodes[p][0]) for p in PROGRAMME_KODES},
               'tabelle': {p: sorted(v) for p, v in in_tab.items()}, 'schritttexte': len(schritt), 'befunde': befunde}))
    # --- hnapctl: jeder genannte Unterbefehl steht im Usage-Text; jeder von hnap_up.sh/messpunkte.sh benutzte ist
    #     in der Anleitung genannt und steht im Usage-Text
    usage = hnapctl_usage(baum)
    genannt, befunde = {}, []
    for s in code_stellen(t):
        for m in re.finditer(r'\bhnapctl\b(?:\s+-d\s+\S+)?(?:\s+--force)?\s+([a-z][a-z-]*)(?:\s+([^\s`)]+))?', s):
            genannt.setdefault(m.group(1), []).append(s.strip()[:60])
            if m.group(1) not in usage:
                befunde.append('Anleitung nennt hnapctl %s, das es nicht gibt: %r' % (m.group(1), s.strip()[:80]))
            elif usage[m.group(1)] and m.group(2) not in usage[m.group(1)]:
                befunde.append('hnapctl %s %s: erlaubt %s' % (m.group(1), m.group(2), usage[m.group(1)]))
    benutzt = set(re.findall(r'hnapctl"?\s+-d\s+"?\$\{?DEV\}?"?\s+([a-z][a-z-]*)', up))
    for z in (lies(os.path.join(baum, 'sw', 'inbetriebnahme', 'messpunkte.sh')) or '').splitlines():
        if z.strip().startswith('befehl '):
            tk = shlex.split(z.strip())
            if len(tk) >= 4 and tk[2] == 'hnapctl':
                benutzt.add(tk[3])
    if not benutzt or not usage:
        befunde.append('nichts geparst: benutzt %s, usage %s' % (sorted(benutzt), sorted(usage)))
    for b in sorted(benutzt - set(usage)):
        befunde.append('hnap_up.sh/messpunkte.sh rufen hnapctl %s auf, das es nicht gibt' % b)
    for b in sorted(benutzt - set(genannt)):
        befunde.append('hnapctl %s wird aufgerufen, steht aber nicht in der Anleitung' % b)
    r.append(('k5x_hnapctl_unterbefehle_beide_richtungen', not befunde,
              {'genannt': sorted(genannt), 'benutzt': sorted(benutzt), 'usage': sorted(usage), 'befunde': befunde}))
    # --- Messpunkte: jede Kennung, die hnap_up.sh und messpunkte.sh ausgeben (M2, M2b, M3 ...), hat eine Tabellenzeile
    mp = abschnitt(t, r'^## 4\. Messpunkte')
    zeilen_m = set(re.findall(r'^\|\s*(M\d+[a-z]?)\s*\|', mp, re.M))
    aus_up = set(re.findall(r'\bmeldung "(M\d+[a-z]?)\b', up))
    mp_sh = lies(os.path.join(baum, 'sw', 'inbetriebnahme', 'messpunkte.sh')) or ''
    aus_mp = set(re.findall(r'(?:befehl "|--- )(M\d+[a-z]?):', mp_sh))
    r.append(('k5x_messpunkte_aus_hnap_up_und_messpunkte_in_tabelle', bool(aus_up) and bool(aus_mp) and
              (aus_up | aus_mp) <= zeilen_m and 'M2b' in aus_up,
              {'hnap_up_sh': sorted(aus_up), 'messpunkte_sh': sorted(aus_mp), 'tabellenzeilen': sorted(zeilen_m),
               'fehlen': sorted((aus_up | aus_mp) - zeilen_m)}))
    # --- keine verbotenen Befehle: systemctl nur mit stop/start/restart/is-active/status/reset-failed/daemon-reload;
    #     start/restart nur fuer hnap-hochlauf@/hnap-pl@ (nie disable, mask, enable ... fuer TETRA, docs/11:726)
    verboten = []
    for s in code_stellen(t):
        for m in re.finditer(r'\bsystemctl((?:\s+-[^\s`]+)*)\s+([a-z][a-z-]*)((?:\s+[^\s;&|`<>]+)*)', s):
            verb, einheiten = m.group(2), []
            for e in m.group(3).split():                       # Einheitennamen bis zum ersten anderen Wort ("bzw.")
                if e.startswith('-'):
                    continue
                if not re.fullmatch(r'[\w-]+(@[\w-]*)?(\.(service|target|socket|timer))?', e):
                    break
                einheiten.append(e)
            if not einheiten and verb not in ('daemon-reload',):
                continue                                        # Erwaehnung ohne Einheit, z. B. "Nie `systemctl disable`"
            if verb not in SYSTEMCTL_VERBEN:
                verboten.append(s.strip()[:100])
            elif verb in ('start', 'restart') and not all(HNAP_EINHEIT.fullmatch(e) for e in einheiten):
                verboten.append(s.strip()[:100])
    r.append(('k5x_keine_verbotenen_systemctl_befehle', not verboten, {'verboten': verboten}))
    # --- H12: im Codeblock erst 'b systemctl stop hnap-hochlauf@bs', danach 'b reboot'
    h12 = re.search(r'^### H12\b.*?(?=^## )', t, re.M | re.S)
    h12z = code_stellen(h12.group(0)) if h12 else []
    i_stop = next((i for i, z in enumerate(h12z) if re.fullmatch(r'\s*b systemctl stop hnap-hochlauf@bs\s*', z)), None)
    i_reb = next((i for i, z in enumerate(h12z) if re.fullmatch(r'\s*b reboot\s*', z)), None)
    r.append(('k5x_h12_stop_dann_reboot', i_stop is not None and i_reb is not None and i_stop < i_reb,
              {'stop': i_stop, 'reboot': i_reb}))
    # --- TETRA anhalten inkl. tetra-web (Abschnitt 1, tetra-web zuerst), Rueckweg H12 mit allen TETRA-Diensten aus
    #     h0_inventur.sh (DIENSTE) wieder active
    h0 = lies(os.path.join(baum, 'sw', 'inbetriebnahme', 'h0_inventur.sh')) or ''
    dm = re.search(r'^DIENSTE="([^"]*)"', h0, re.M)
    tetra = sorted(d for d in (dm.group(1).split() if dm else []) if d.startswith('tetra-'))
    teil1 = abschnitt(t, r'^## 1\. Was der Nutzer')
    gestoppt = {e for s in code_stellen(teil1) for m in re.finditer(r'\bsystemctl\s+stop((?:\s+[\w@.-]+)+)', s)
                for e in m.group(1).split()}
    p_web = teil1.find('`systemctl stop tetra-web`')
    p_tetra = teil1.find('`systemctl stop tetra-bsd tetra-telefon tetra-hochlauf`')
    zurueck = {e for s in (code_stellen(h12.group(0)) if h12 else [])
               for m in re.finditer(r'\bsystemctl\s+is-active((?:\s+[\w@.-]+)+)', s) for e in m.group(1).split()}
    ok = ('tetra-web' in tetra and set(tetra) <= gestoppt and 0 <= p_web < p_tetra and set(tetra) <= zurueck and
          'nicht deaktivieren' in teil1)
    r.append(('k5x_tetra_anhalten_mit_tetra_web_und_rueckweg', ok,
              {'h0_dienste_tetra': tetra, 'abschnitt1_gestoppt': sorted(gestoppt), 'tetra_web_zuerst': 0 <= p_web < p_tetra,
               'h12_is_active': sorted(zurueck)}))
    # --- Ende von hnap_pl mit 0/1/2: Sender nicht gedaempft, erst hnap_up.sh stopp bzw. H12 (H11 und Tabelle)
    h11 = re.search(r'^### H11\b.*?(?=^### H12\b)', t, re.M | re.S)
    h11 = h11.group(0) if h11 else ''
    zeilen_pl = {int(k): z for z in tab.splitlines() for k in re.findall(r'^\|\s*`hnap_pl`\s*\|\s*(\d+)\s*\|', z)}
    pl_ok = all(k in zeilen_pl and 'H12' in zeilen_pl[k] and 'hnap_up.sh stopp' in zeilen_pl[k] for k in (0, 1, 2))
    ok = ('Kode 0, 1 oder 2' in h11 and 'NICHT gedämpft' in h11 and '`b /root/hnap/hnap_up.sh stopp`' in h11 and
          'H12' in h11 and pl_ok)
    r.append(('k5x_hnap_pl_ende_0_1_2_sender_erst_mit_stopp_gedaempft', ok,
              {'h11_zeichen': len(h11), 'tabelle_hnap_pl_0_1_2': pl_ok}))
    return r


# ================================================================================================ K6 DT
def k6_pruefe(dtsi, tag):
    d = os.path.join(B, 'k6', tag)
    os.makedirs(d, exist_ok=True)
    dts = os.path.join(d, 'dt_chk.dts')
    # wortgleich tb/ap50/run_ap50.py:124-127
    open(dts, 'w').write('/dts-v1/;\n/ { #address-cells = <1>; #size-cells = <1>;\n fpga-axi@0 { compatible = '
                         '"simple-bus"; #address-cells = <1>; #size-cells = <1>; ranges;\n/include/ "%s"\n }; };\n' % dtsi)
    rc, out, err = lauf([DTC, '-I', 'dts', '-O', 'dtb', '-o', d + '/dt_chk.dtb', dts])
    neu = (lies(dtsi, True) or b'').split(b'\n')
    alt = (lies(BASIS_DTSI, True) or b'').split(b'\n')
    knoten = len(neu) >= 25 and len(alt) >= 25 and neu[18:25] == alt[18:25]
    anders = [i + 1 for i in range(max(len(neu), len(alt))) if (neu[i:i + 1] != alt[i:i + 1])]
    kopf = b'\n'.join(neu[2:6]).decode('utf-8', 'replace')
    inhalt = all(s in kopf for s in ('LAUFENDE', '/proc/device-tree', '/boot', 'kernel.patch', 'Bootpartition',
                                     '-d mem'))
    return rc, (out + err).strip(), knoten, anders, inhalt


# ================================================================================================ K7 Mutanten
def mutiere(quelle, alt, neu, ziel):
    t = lies(quelle)
    n = t.count(alt)
    if n != 1:
        return 'Textstelle %d-mal statt einmal' % n
    schreibe(ziel, t.replace(alt, neu), stat.S_IMODE(os.stat(quelle).st_mode))
    return None


def h7_block(t):
    m = re.search(r'^### H7 .*?(?=^### H8 )', t, re.M | re.S)
    return m.group(0) if m else '\0kein H7\0'


def mutanten_liste():
    an = lies(ANLEITUNG) or ''
    U, H0, MP = 'sw/inbetriebnahme/uebertrage.sh', 'sw/inbetriebnahme/h0_inventur.sh', 'sw/inbetriebnahme/messpunkte.sh'
    HL, PL, A, DT = 'sw/deploy/hnap-hochlauf@.service', 'sw/deploy/hnap-pl@.service', 'sw/inbetriebnahme/ANLEITUNG.md', \
        'sw/dt/hnap_uio.dtsi'
    am_board = 'am_board() { $SSHPASS_PROG -e $SSH_PROG $OPT'
    return [
        # id, Datei, alt, neu, zustaendige Gruppe (Plan-Mutanten M1-M10 aus K7)
        ('M1', A, h7_block(an), '', 'K5', 'ANLEITUNG ohne H7'),
        ('M2', U, 'kopiere "$1" "$2.neu"', 'kopiere "$1" "$2"', 'K3', 'uebertrage.sh ohne .neu'),
        ('M3', U, '"chmod $3 $2.neu && mv -f $2.neu $2"', '"mv -f $2.neu $2"', 'K3', 'uebertrage.sh ohne chmod'),
        ('M4', U, 'am_board "mkdir -p /root/hnap /etc/hnap" || halt "mkdir -p /root/hnap /etc/hnap am Board" 1\n', '',
         'K3', 'uebertrage.sh ohne mkdir -p'),
        ('M5', U, 'am_board "systemctl daemon-reload" ||',
         'am_board "systemctl enable hnap-hochlauf@bs hnap-pl@bs" && am_board "systemctl daemon-reload" ||', 'K3',
         'uebertrage.sh mit systemctl enable'),
        ('M6', U, am_board, 'am_board() { $SSHPASS_PROG -p "$SSHPASS" $SSH_PROG $OPT', 'K3',
         'uebertrage.sh mit dem Passwort in argv'),
        ('M7', H0, 'echo "${STATE:-(nicht lesbar)}"', 'echo "${STATE:-(nicht lesbar)}" > "$W/h0_state.txt"', 'K2h0',
         'h0_inventur.sh mit einem Schreibzugriff'),
        ('M8', HL, 'ExecStop=/root/hnap/hnap_up.sh stopp',
         'ExecStop=/root/hnap/hnap_up.sh stopp\n\n[Install]\nWantedBy=multi-user.target', 'K4', 'Einheit mit [Install]'),
        ('M9', PL, ' --no-rf-enable $HNAP_PL_ARGS', ' $HNAP_PL_ARGS', 'K4', 'hnap-pl ohne --no-rf-enable'),
        ('M10', U, am_board, 'am_board() { $SSHPASS_PROG -e ssh $OPT', 'K3',
         'Werkzeugaufruf ohne Variable (ssh statt $HNAP_SSH)'),
        # zusaetzliche Mutanten
        ('M10b', U, am_board, 'am_board() { ssh $OPT', 'K3', 'ssh direkt ueber PATH, ohne sshpass und ohne Variable'),
        ('M11', MP, 'hnapctl rd CNT_LATE\n', 'hnapctl wr CTRL 0\n', 'K2mp', 'messpunkte.sh mit schreibendem hnapctl'),
        ('M12', H0, '    inactive|failed) ;;', '    inactive|failed|active) ;;', 'K2h0', 'h0 nimmt active hin'),
        ('M13', H0, 'if [ "$_kw" = "nicht gesetzt" ]; then', 'if true; then', 'K2h0', 'h0 ohne STRICT_DEVMEM-Pruefung'),
        ('M14', H0, '$LSMOD </dev/null', 'lsmod </dev/null', 'K2h0', 'h0 ruft lsmod ohne Werkzeugvariable'),
        ('M15', U, '[ "$_ist" = "$_soll" ] ||', 'true ||', 'K3', 'uebertrage.sh ohne sha256-Vergleich'),
        ('M16', U, '*"statically linked"*) ;;', '*) ;;', 'K3', 'uebertrage.sh ohne Statik-Pruefung'),
        ('M17', U, "grep -qx 'result=bit_ok' \"$OUT/reports/summary.txt\"", 'true', 'K3',
         'uebertrage.sh ohne result=bit_ok'),
        ('M18', U, 'if [ "$BIT" -nt "$BITBIN" ]; then', 'if false; then', 'K3', 'uebertrage.sh ohne Altersvergleich'),
        ('M19', U, '$SHA256SUM -c tb/ap41/build/out/quellen.sha256 2>&1', 'true', 'K3',
         'uebertrage.sh ohne quellen.sha256'),
        ('M20', U, 'am_board "systemctl daemon-reload" || halt "systemctl daemon-reload am Board" 1\n', '', 'K3',
         'uebertrage.sh ohne daemon-reload'),
        ('M21', HL, 'Type=oneshot', 'Type=simple', 'K4', 'Hochlauf nicht oneshot'),
        ('M22', PL, '\nRestart=no', '\nRestart=on-failure', 'K4', 'hnap-pl startet neu'),
        ('M23', PL, 'PartOf=hnap-hochlauf@%i.service\n', '', 'K4', 'hnap-pl ohne PartOf'),
        ('M24', DT, 'interrupts = <0x0 29 0x4>;', 'interrupts = <0x0 30 0x4>;', 'K6', 'DT-Knoten veraendert'),
        ('M25', A, '| `hnap_up.sh` | 10 |', '| `hnap_up.sh` | 11 |', 'K5', 'ANLEITUNG ohne Kode 10'),
        ('M26', A, '| 1011 / 1012 / 1013 |', '| 1011 / 1012 / 1014 |', 'K5', 'ANLEITUNG mit falschem GPIO'),
        ('M27', A, 'gesund 85899 9 3000 100', 'gesund 85899 9 2000 100', 'K5', 'ANLEITUNG mit falscher Frist'),
        # Nachschaerfung 2026-11-25: die in der Abnahme ueberlebenden Mutanten (scratch/abnahme_ap55/mutanten.py, X-Nummer
        # in Klammern) und Mutanten gegen die neue Haertung
        ('M28', A, '| `hnap_up.sh` | 10 | H9 |', '| `hnap_up.sh` | 11 | H9 | erfundener Kode | - |\n| `hnap_up.sh` | 10 | H9 |',
         'K5', 'ANLEITUNG mit Kode 11 den hnap_up.sh nicht kennt (X1)'),
        ('M29', A, 'läuft in H1–H10: `hnapctl -d mem adi-setup` schreibt',
         'läuft in H1–H10: `hnapctl -d mem adi-init` schreibt', 'K5', 'ANLEITUNG mit hnapctl adi-init (X2)'),
        ('M30', A, '| `hnap_pl` | 1 | H11 |', '| `hnap_pl` | 4 | H11 |', 'K5', 'ANLEITUNG hnap_pl Kode 4 statt 1 (X19)'),
        ('M31', A, "  b 'sh -s' < sw/inbetriebnahme/h0_inventur.sh\n",
         "  b systemctl disable tetra-hochlauf tetra-bsd tetra-telefon\n  b 'sh -s' < sw/inbetriebnahme/h0_inventur.sh\n",
         'K5', 'ANLEITUNG deaktiviert TETRA in H0 (X8)'),
        ('M32', A, '  b reboot                              # tetra-hochlauf ist aktiviert und lädt TETRA (docs/11:874)\n',
         '', 'K5', 'ANLEITUNG H12 ohne reboot (X8b)'),
        ('M33', A, '| M2b | ADI-Kerne nach Laden #2, vor adi-setup | Journal `hnap-hochlauf@bs` (`hnap_up: M2b: …`) |\n',
         '', 'K5', 'ANLEITUNG ohne Zeile M2b (X9)'),
        ('M34', HL, 'TimeoutStartSec=180\n', 'TimeoutStartSec=180\nRestart=on-failure\n', 'K4',
         'Hochlauf mit Restart=on-failure (X17)'),
        ('M35', H0, 'echo "${FU:-(kein Zugreifer)}"\n', 'echo "${FU:-(kein Zugreifer)}"\ntouch -c "$W/dev/mem" 2>/dev/null\n',
         'K2h0', 'h0 aendert mtime mit touch -c (X5b)'),
        ('M36', U, '"ELF 32-bit LSB "*", ARM, EABI5 "*) ;;', '*) ;;', 'K3',
         'uebertrage.sh nimmt AArch64 an (ohne 32-Bit-Pruefung)'),
        ('M37', U, 'case "${_f##*/}" in hnap-*.service) ;;', 'case "${_f##*/}" in *) ;;', 'K3',
         'uebertrage.sh ohne Namenspruefung hnap-*.service'),
        ('M38', H0, 'DIENSTE="iiod tetra-hochlauf tetra-bsd tetra-telefon tetra-web"',
         'DIENSTE="iiod tetra-hochlauf tetra-bsd tetra-telefon"', 'K2h0', 'h0 ohne tetra-web'),
        ('M39', A, 'zuerst die Bedienoberfläche `systemctl stop tetra-web`, dann\n   ', '', 'K5',
         'ANLEITUNG haelt tetra-web nicht an'),
        ('M40', A, '**Nach dem Ende von `hnap_pl` mit Kode 0, 1 oder 2 ist der Sender NICHT gedämpft.** ', '', 'K5',
         'ANLEITUNG ohne Hinweis Sender nach hnap_pl-Ende offen'),
    ]


def mutant_lauf(m, baum):
    ergebnis = _mutant_lauf(m, baum)
    d = os.path.join(B, 'mut', m[0])
    # nachgebildete Boards und Lieferbaeume abraeumen (je K3-Lauf einige MB); Protokolle und strace-Spuren bleiben
    for wurzel, dirs, _ in os.walk(d, topdown=True):
        for x in list(dirs):
            if x in ('board', 'k3syn', 'w'):
                shutil.rmtree(os.path.join(wurzel, x), ignore_errors=True)
                dirs.remove(x)
    schreibe(os.path.join(d, 'ergebnis.json'), json.dumps({'mutant': m[0], 'datei': m[1], 'gruppe': m[4],
                                                           'erkannt': ergebnis[1], 'wert': ergebnis[2]},
                                                          ensure_ascii=False, indent=1))
    return ergebnis


def _mutant_lauf(m, baum):
    mid, datei, alt, neu, gruppe, text = m
    d = os.path.join(B, 'mut', mid)
    shutil.rmtree(d, ignore_errors=True)
    quelle = os.path.join(FPGA, datei)
    if gruppe == 'K4':
        os.makedirs(d)
        shutil.copytree(DEPLOY, d + '/deploy')
        ziel = d + '/deploy/' + os.path.basename(datei)
        f = mutiere(quelle, alt, neu, ziel)
        if f:
            return mid, False, f
        ok, v, inhalt, _ = k4_gruppe(d + '/deploy', 'mut_' + mid)
        erkannt = not ok or bool(inhalt)
        return mid, erkannt, {'verify': {k: x for k, x in v.items() if x != (0, '')}, 'inhalt': inhalt[:3]}
    ziel = os.path.join(d, os.path.basename(datei))
    f = mutiere(quelle, alt, neu, ziel)
    if f:
        return mid, False, f
    if gruppe == 'K5':
        r = k5_pruefe(ziel, HNAP_UP)
        return mid, any(not ok for _, ok, _ in r), [n for n, ok, _ in r if not ok]
    if gruppe == 'K6':
        rc, out, knoten, anders, inhalt = k6_pruefe(ziel, 'mut_' + mid)
        return mid, not (rc == 0 and knoten and set(anders) <= {3, 4, 5, 6} and inhalt), {'knoten_gleich': knoten,
                                                                                           'geaenderte_zeilen': anders}
    syntax = [lauf(SHELLS[s] + ['-n', ziel])[0] for s in SHELLS]
    if any(syntax):
        return mid, False, 'Mutant syntaktisch falsch %s' % syntax
    if gruppe == 'K2h0':
        r = k2_gruppe(ziel, os.path.join(IB, 'messpunkte.sh'), d, faelle_h0=None, faelle_mp=())
        gescheitert = ['%s/%s' % (x['fall'], x['shell']) for _, x in r if x['fehler']]
        return mid, bool(gescheitert), {'zahl': len(gescheitert), 'von': len(r), 'gescheitert': gescheitert}
    if gruppe == 'K2mp':
        r = k2_gruppe(os.path.join(IB, 'h0_inventur.sh'), ziel, d, faelle_h0=(), faelle_mp=None)
        gescheitert = ['%s/%s' % (x['fall'], x['shell']) for _, x in r if x['fehler']]
        return mid, bool(gescheitert), {'zahl': len(gescheitert), 'von': len(r), 'gescheitert': gescheitert}
    if gruppe == 'K3':
        r = k3_gruppe(ziel, d, baum)
        gescheitert = ['%s/%s' % (x['fall'], x['shell']) for x in r if x['fehler']]
        # erkannt, wenn in jeder Shell mindestens ein Fall scheitert
        je_shell = {s: sum(1 for x in r if x['fehler'] and x['shell'] == s) for s in SHELLS}
        return mid, all(je_shell.values()), {'je_shell': je_shell, 'gescheitert': gescheitert}
    return mid, False, 'unbekannte Gruppe'


# ================================================================================================ Hauptablauf
def main():
    shutil.rmtree(B, ignore_errors=True)
    os.makedirs(B)
    attrappen_anlegen()
    baum = lieferbaum()
    print('ap55: Baum %s, Lieferbaum %s, FTR %s' % (FPGA, baum, FTR_QUELLE), flush=True)

    # ---------------------------------------------------------------- K1
    skripte = sorted(glob.glob(IB + '/*.sh'))
    k1 = {}
    for p in skripte:
        for s in SHELLS:
            rc, out, err = lauf(SHELLS[s] + ['-n', p])
            k1['%s %s' % (os.path.basename(p), s)] = (rc, (out + err).strip()[:120])
    erste = {os.path.basename(p): (lies(p) or '').split('\n', 1)[0] for p in skripte}
    add('K1', 'syntax_dash_busybox_bash', len(skripte) == 3 and all(v == (0, '') for v in k1.values()),
        {'skripte': [os.path.basename(p) for p in skripte], 'ergebnis': k1, 'erste_zeile': erste})

    # ---------------------------------------------------------------- K2
    r = k2_gruppe(os.path.join(IB, 'h0_inventur.sh'), os.path.join(IB, 'messpunkte.sh'), B)
    h0 = [x for a, x in r if a == 'h0']
    mp = [x for a, x in r if a == 'mp']
    for fall in H0_FAELLE:
        xs = [x for x in h0 if x['fall'] == fall[0]]
        k = 'K2' if fall[0] in H0_PLAN else 'K2x'
        add(k, 'h0_%s' % fall[0], len(xs) == 3 and all(not x['fehler'] for x in xs),
            {x['shell']: {'rc': x['rc'], 'fehler': x['fehler'][:2], 'oeffnungen': x['oeffnungen']} for x in xs})
    for fall in MP_FAELLE:
        xs = [x for x in mp if x['fall'] == fall[0]]
        add('K2', 'messpunkte_%s' % fall[0], len(xs) == 3 and all(not x['fehler'] for x in xs),
            {x['shell']: {'rc': x['rc'], 'fehler': x['fehler'][:2], 'oeffnungen': x['oeffnungen']} for x in xs})

    # ---------------------------------------------------------------- K3
    arm = arm_proben()
    add('K3', 'arm_proben_vitis_gcc', arm['statisch'][0] == 0 and 'statically linked' in arm['statisch'][1] and
        'ARM' in arm['statisch'][1] and arm['dynamisch'][0] == 0 and 'dynamically linked' in arm['dynamisch'][1] and
        arm['x86_statisch'][0] == 0 and 'x86-64' in arm['x86_statisch'][1] and arm['aarch64_statisch'][0] == 0 and
        'ARM aarch64' in arm['aarch64_statisch'][1] and 'statically linked' in arm['aarch64_statisch'][1], arm)
    if baum is None:
        add('K3', 'lieferbaum_vorhanden', False, 'weder %s noch %s hat Bitstrom und arm_static' % (FPGA, F_HAUPT))
        r3 = []
    else:
        r3 = k3_gruppe(os.path.join(IB, 'uebertrage.sh'), B, baum)
    for fall in K3_FAELLE:
        xs = [x for x in r3 if x['fall'] == fall]
        wert = {x['shell']: {'rc': x['rc'], 'fehler': x['fehler'][:3],
                             **({k: x[k] for k in ('netzaufrufe', 'dateien', 'meldung') if k in x})} for x in xs}
        if fall == 'gut':
            wert['lieferbaum'] = baum
        add('K3', 'uebertrage_%s' % fall, len(xs) == 3 and all(not x['fehler'] for x in xs), wert)

    # ---------------------------------------------------------------- K4
    ok, v, inhalt, wert = k4_gruppe(DEPLOY, 'lieferung')
    add('K4', 'systemd_analyze_verify_vier_instanzen', ok, {k: x for k, x in v.items()})
    add('K4', 'einheiten_inhalt_ohne_install', not inhalt, {'befunde': inhalt, **wert})
    ok_env, w_env = k4_env_beispiel(DEPLOY)
    add('K4x', 'hnap_env_beispiel', ok_env, w_env)
    # Gegenproben: verify erkennt einen unbekannten Schluessel und ein fehlendes Programm
    gp = os.path.join(B, 'k4_gegenprobe')
    for gid, datei, alt, neu in (('unbekannter_schluessel', 'hnap-hochlauf@.service', 'Type=oneshot', 'Typ=oneshot'),
                                 ('programm_fehlt', 'hnap-pl@.service', 'ExecStart=/root/hnap/hnap_pl',
                                  'ExecStart=/root/hnap/hnap_pl_fehlt')):
        shutil.rmtree(gp + '/' + gid, ignore_errors=True)
        shutil.copytree(DEPLOY, gp + '/' + gid)
        mutiere(DEPLOY + '/' + datei, alt, neu, gp + '/' + gid + '/' + datei)
        okg, vg, _, _ = k4_gruppe(gp + '/' + gid, 'gegen_' + gid)
        add('K4x', 'gegenprobe_verify_%s' % gid, not okg, {k: x for k, x in vg.items() if x != (0, '')})

    # ---------------------------------------------------------------- K5
    for name, ok, w in k5_pruefe(ANLEITUNG, HNAP_UP):
        add('K5x' if name.startswith('k5x_') else 'K5', name, ok, w)

    # ---------------------------------------------------------------- K6 (+ K12-Teilpruefung wie run_ap50.py:122-127)
    rc_sh = lauf(['sh', '-n', HNAP_UP])
    rc, out, knoten, anders, inhalt = k6_pruefe(DTSI, 'lieferung')
    add('K6', 'k12_teilpruefung_sh_n_und_dtc', rc_sh[0] == 0 and rc == 0,
        {'sh -n': (rc_sh[0], (rc_sh[1] + rc_sh[2]).strip()[:80]), 'dtc': (rc, out[:300])})
    add('K6', 'dt_knoten_19_25_bytegleich_basis', knoten, {'basis': BASIS_DTSI})
    add('K6', 'dt_nur_kopf_3_6_geaendert', set(anders) <= {3, 4, 5, 6} and bool(anders), {'geaenderte_zeilen': anders})
    add('K6', 'dt_kopf_inhalt_laufendes_dt', inhalt, {'kopf': (lies(DTSI) or '').split('\n')[2:6]})

    # ---------------------------------------------------------------- S Schnittstellen
    schnittstellen(r3, baum)

    # ---------------------------------------------------------------- K7
    if os.environ.get('AP55_OHNE_MUTANTEN'):
        add('K7', 'mutanten_uebersprungen_AP55_OHNE_MUTANTEN', False, 'Entwicklungslauf, zaehlt nie')
    elif baum is not None:
        erg = [(m, mutant_lauf(m, baum)) for m in mutanten_liste()]      # nacheinander, je Mutant hoechstens JOBS
        for m, (mid, erkannt, w) in erg:
            add('K7', 'mutant_%s_%s' % (mid, m[5].replace(' ', '_')[:40]), erkannt, {'gruppe': m[4], 'wert': w})

    # ---------------------------------------------------------------- K8
    bezug = {}
    for z in (lies(SHA_BEZUG) or '').splitlines():
        h, p = z.split('  ', 1)
        if p.startswith('./rtl/'):
            bezug[p[2:]] = h
    ist = {}
    for wurzel, _, dateien in os.walk(os.path.join(FPGA, 'rtl')):
        for f in dateien:
            pf = os.path.join(wurzel, f)
            ist[os.path.relpath(pf, FPGA)] = sha(pf)
    abw = sorted(p for p in bezug if ist.get(p) != bezug[p])
    neu = sorted(p for p in ist if p not in bezug)
    add('K8', 'rtl_sha256_gleich_bezug', bool(bezug) and not abw and not neu,
        {'bezug': len(bezug), 'baum': len(ist), 'abweichend': abw, 'neu': neu})

    # ---------------------------------------------------------------- Ergebnis
    sek = int(time.time() - T0)
    fehl = [c for c in CHECKS if not c[2]]
    schreibe(os.path.join(B, 'summary.json'), json.dumps(
        {'sekunden': sek, 'baum': FPGA, 'lieferbaum': baum,
         'checks': [{'k': k, 'name': n, 'ok': o, 'wert': w} for k, n, o, w in CHECKS]}, ensure_ascii=False, indent=1))
    zeilen = ['# tb/ap55 – Protokoll des letzten Laufs', '', 'Baum `%s`, Lieferbaum `%s`, Dauer %d s.' % (FPGA, baum, sek),
              '', '| K | Prüfung | Ergebnis | Wert |', '|---|---|---|---|']
    for k, n, o, w in CHECKS:
        zeilen.append('| %s | %s | %s | %s |' % (k, n, 'erfüllt' if o else '**nicht erfüllt**',
                                                 json.dumps(w, ensure_ascii=False)[:400].replace('|', '\\|')))
    schreibe(os.path.join(B, 'protokoll.md'), '\n'.join(zeilen) + '\n')
    print('HNAP_TB_RESULT ap55 %s checks=%d failed=%d secs=%d' % ('PASS' if not fehl else 'FAIL', len(CHECKS), len(fehl),
                                                                  sek), flush=True)
    return 0 if not fehl else 1


def schnittstellen(r3, baum):
    # S1 hnapctl-Unterbefehle von messpunkte.sh stehen im Usage-Text von hnapctl und sind nur lesend
    hc = lies(os.path.join(SW, 'tools', 'hnapctl.c')) or ''
    m = re.search(r'static int usage\(void\)\s*\{(.*?)\n\}', hc, re.S)
    usage = set(re.findall(r'"  ([a-z][a-z-]*)', m.group(1))) if m else set()
    benutzt = []
    for z in (lies(os.path.join(IB, 'messpunkte.sh')) or '').splitlines():
        if z.strip().startswith('befehl '):
            t = shlex.split(z.strip())
            if len(t) >= 4 and t[2] == 'hnapctl':
                benutzt.append(t[3])
    add('S', 'messpunkte_unterbefehle_in_hnapctl_usage_und_lesend', bool(benutzt) and set(benutzt) <= usage and
        set(benutzt) <= set(HNAPCTL_LESEND), {'benutzt': benutzt, 'usage': sorted(usage)})
    # S2 Zielpfade: nach der Uebertragung (Gutfall dash) liegen alle Pfade, die Einheiten und hnap_up.sh erwarten
    gut = next((x for x in r3 if x['fall'] == 'gut' and x['shell'] == 'dash' and not x['fehler']), None)
    up = lies(HNAP_UP) or ''
    bit = re.search(r'^BIT=(\S+)', up, re.M)
    ftr = re.search(r'^FTR=\$W(\S+)', up, re.M)
    erwartet = ['/root/hnap/hnap_up.sh', '/root/hnap/hnap_pl', '/root/hnap/hnapctl',
                '/lib/firmware/' + (bit.group(1) if bit else '?'), ftr.group(1) if ftr else '?']
    einheiten = {}
    for u in ('hnap-hochlauf@.service', 'hnap-pl@.service'):
        ab = unit_lesen(lies(os.path.join(DEPLOY, u)) or '')
        for k in ('ExecStart', 'ExecStop'):
            for v in werte(ab, 'Service', k):
                einheiten['%s %s' % (u, k)] = v.split()[0]
        for v in werte(ab, 'Service', 'EnvironmentFile'):
            einheiten['%s EnvironmentFile' % u] = os.path.dirname(v.lstrip('-'))
    fehlt = []
    if gut:
        b = gut['board']
        for p in erwartet + [v for k, v in einheiten.items() if 'Exec' in k]:
            if not os.path.isfile(b + p):
                fehlt.append(p)
        for k, v in einheiten.items():
            if 'EnvironmentFile' in k and not os.path.isdir(b + v):
                fehlt.append(v)
        for p in ('/root/hnap/hnap_up.sh', '/root/hnap/hnap_pl', '/root/hnap/hnapctl'):
            if os.path.isfile(b + p) and not os.access(b + p, os.X_OK):
                fehlt.append(p + ' (nicht ausfuehrbar)')
    add('S', 'zielpfade_einheiten_hnap_up_uebertrage_gleich', gut is not None and not fehlt,
        {'erwartet': erwartet, 'einheiten': einheiten, 'fehlt': fehlt})
    # S3 h0_inventur.sh --dateien gegen das nachgebildete Board nach der Uebertragung
    if gut:
        d = os.path.join(B, 's3')
        shutil.rmtree(d, ignore_errors=True)
        w = os.path.join(d, 'w')
        shutil.copytree(gut['board'], w, symlinks=True)
        board_proc_sys(w)
        schreibe(os.path.join(d, 'fall.json'), '{}')
        rc, out, err = lauf(['dash', os.path.join(IB, 'h0_inventur.sh'), '--dateien'], env=k2_env(d, w))
        add('S', 'h0_dateien_nach_uebertragung', rc == 0, {'rc': rc, 'letzte_zeile': out.strip().splitlines()[-1:]})
    else:
        add('S', 'h0_dateien_nach_uebertragung', False, 'kein bestandener Gutfall K3 (dash)')
    # S4 Optionen der Einheiten gibt es in den Programmen
    hp = lies(os.path.join(SW, 'hnap_pl_main.c')) or ''
    opts_ok = '"no-rf-enable"' in hp and re.search(r'getopt_long\(argc, argv, "r:d:', hp) is not None
    up_ok = re.search(r'^\s*start\) shift; start "\$@" ;;', up, re.M) and re.search(r'^\s*stopp\) shift; stopp "\$@" ;;',
                                                                                     up, re.M)
    rolle = re.search(r'^\s*-r\) ROLLE=\$2 ;;', up, re.M) and re.search(r'^\s*bs\|ue\) ;;', up, re.M)
    add('S', 'optionen_der_einheiten_in_hnap_pl_und_hnap_up', bool(opts_ok and up_ok and rolle),
        {'hnap_pl --no-rf-enable/-r/-d': bool(opts_ok), 'hnap_up start/stopp': bool(up_ok), 'hnap_up -r bs|ue': bool(rolle)})


if __name__ == '__main__':
    sys.exit(main())
