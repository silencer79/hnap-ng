#!/usr/bin/python3 -I
"""attrappe.py - Attrappen fuer tb/ap55 (KORREKTURPLAN AP-55 Aufgabe 9). Kein Netzzugriff, kein Geraet.

Aufgerufen ueber Verweise unter tb/ap55/build/bin/<name> (bzw. build/falle/<name>); das Verhalten folgt dem Namen:
  zcat uname lsmod fuser systemctl dmesg hnapctl   Board-Werkzeuge fuer h0_inventur.sh / messpunkte.sh (nur lesen)
  sshpass ssh scp                                   Netz-Werkzeuge fuer uebertrage.sh; das Board ist das Verzeichnis
                                                    $TB_BOARD, die einzige zulaessige Adresse $TB_ADRESSE (192.0.2.1)
  sha256sum file                                    zeichnen auf und fuehren /usr/bin/sha256sum bzw. /usr/bin/file aus
Liegt der Verweis im Fallenverzeichnis $TB_FALLE (vorn in PATH), wurde ein Werkzeug ohne Werkzeugvariable ueber PATH
gefunden: Verletzung aufzeichnen, Exit 99, nichts weiter.

Jeder Aufruf haengt eine JSON-Zeile an $TB_PROTOKOLL an: prog, argv, pid und je nach Werkzeug befehl/quelle/ziel/
via_sshpass/verletzung. Einstellungen des Falls stehen in der JSON-Datei $TB_FALL.
"""
import gzip
import hashlib
import json
import os
import re
import shlex
import shutil
import sys

PFAD = os.path.abspath(sys.argv[0])
NAME = os.path.basename(PFAD)
ARGS = sys.argv[1:]


def fall():
    try:
        with open(os.environ['TB_FALL']) as fh:
            return json.load(fh)
    except (KeyError, OSError, ValueError):
        return {}


def log(**kw):
    rec = {'prog': NAME, 'argv': ARGS, 'pid': os.getpid()}
    rec.update(kw)
    p = os.environ.get('TB_PROTOKOLL')
    if p:
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, (json.dumps(rec, ensure_ascii=False) + '\n').encode())
        finally:
            os.close(fd)


def raus(rc, text=None, fehler=None):
    if text is not None:
        sys.stdout.write(text)
    if fehler is not None:
        sys.stderr.write(fehler)
    sys.stdout.flush()
    sys.exit(rc)


# ------------------------------------------------------------------------------------------------- Falle (PATH)
if os.environ.get('TB_FALLE') and os.path.dirname(PFAD) == os.path.abspath(os.environ['TB_FALLE']):
    log(verletzung='Falle: %s ueber PATH statt ueber die Werkzeugvariable aufgerufen' % NAME)
    raus(99, fehler='attrappe: Falle %s\n' % NAME)

# ------------------------------------------------------------------------------------------------- Board-Werkzeuge
if NAME == 'zcat':
    log()
    rc = 0
    for p in ARGS:
        try:
            with gzip.open(p) as fh:
                sys.stdout.buffer.write(fh.read())
        except (OSError, EOFError) as e:
            sys.stderr.write('zcat: %s: %s\n' % (p, e))
            rc = 1
    raus(rc)

if NAME == 'uname':
    log()
    raus(0, fall().get('uname', 'Linux libresdr 5.10.0-98248-g1bbe32fa5182-dirty #1 SMP PREEMPT armv7l GNU/Linux') + '\n')

if NAME == 'lsmod':
    log()
    raus(0, fall().get('lsmod', 'Module                  Size  Used by\nad9361_drv            98304  0\n'))

if NAME == 'fuser':
    log()
    belegt = fall().get('fuser', '')
    if belegt:
        raus(0, belegt + '\n', ' '.join(ARGS) + ':\n')
    raus(1)

if NAME == 'systemctl':
    log()
    if len(ARGS) == 2 and ARGS[0] == 'is-active':
        z = fall().get('dienste', {}).get(ARGS[1], 'inactive')
        raus(0 if z == 'active' else 3, z + '\n')
    raus(0)

if NAME == 'dmesg':
    log()
    raus(0, fall().get('dmesg', '[   12.000000] ad9361 spi0.0: ad9361_probe : enter\n'
                                '[   14.000000] ad9361 spi0.0: ad9361_dig_tune: Tuning TX FAILED!\n'
                                '[   14.100000] cf_axi_adc 79020000.cf-ad9361-lpc: ADI AIM (10.03.) at 0x79020000\n'
                                '[   15.000000] usb 1-1: new high-speed USB device\n'))

if NAME == 'hnapctl':
    a = list(ARGS)
    dev, force = None, False
    while a and a[0] in ('-d', '--force'):
        if a[0] == '-d' and len(a) >= 2:
            dev = a[1]
            a = a[2:]
        elif a[0] == '--force':
            force = True
            a = a[1:]
        else:
            break
    befehl = a[0] if a else ''
    log(befehl=befehl, dev=dev, force=force)
    rc = int(fall().get('hnapctl_rc', {}).get(befehl, 0))
    ausgabe = {
        'status': 'ID               0x000 = 0x484e4150\nLAT_LOOP         0x13c = 0x00000000\n',
        'check-clk': 'ID 0x484e4150, STAT_LCLK_HZ 85899 (Soll 85899 +- 9), STAT_STROBE adc 4 dac 4 phase 0\n',
        'adi-dump': ''.join('0x%04x = 0x%08x\n' % (o, 0) for o in (0x40, 0x44, 0x5C, 0x400, 0x414, 0x440, 0x454, 0x480,
                                                                    0x4C0, 0x4040, 0x4044, 0x4048, 0x404C, 0x405C,
                                                                    0x4418, 0x4458)),
        'rd': '0x00000000\n',
    }.get(befehl, '')
    if rc == 3:
        raus(3, fehler='hnapctl: /sys/class/fpga_manager/fpga0/state ist nicht \'operating\' - kein Zugriff auf die PL\n')
    raus(rc, ausgabe)

# ------------------------------------------------------------------------------------------------- Netz-Werkzeuge
ADRESSE = os.environ.get('TB_ADRESSE', '192.0.2.1')


def via_sshpass():
    return os.environ.get('TB_SSHPASS_PID') == str(os.getpid())


def ssh_optionen(a):
    """-o WERT-Paare ueberspringen; liefert den Rest"""
    i = 0
    while i < len(a) and a[i] == '-o':
        i += 2
    return a[i:]


def board_pfad(p):
    if not p.startswith('/') or '..' in p.split('/'):
        raise ValueError('Pfad am Board nicht absolut oder mit ..: %r' % p)
    return os.environ['TB_BOARD'] + p


if NAME == 'sshpass':
    if not ARGS or ARGS[0] != '-e':
        log(verletzung='sshpass ohne -e')
        raus(99, fehler='attrappe sshpass: nur -e erlaubt\n')
    if not os.environ.get('SSHPASS'):
        log(verletzung='sshpass -e ohne SSHPASS in der Umgebung')
        raus(99, fehler='attrappe sshpass: SSHPASS leer\n')
    prog = ARGS[1] if len(ARGS) > 1 else ''
    erlaubt = (os.environ.get('TB_MOCK_SSH'), os.environ.get('TB_MOCK_SCP'))
    if prog not in erlaubt:
        log(verletzung='sshpass sollte %r ausfuehren, keine Attrappe (Werkzeug ohne Variable)' % prog)
        raus(99, fehler='attrappe sshpass: %r ist keine Attrappe\n' % prog)
    log()
    os.environ['TB_SSHPASS_PID'] = str(os.getpid())
    os.execv(prog, [prog] + ARGS[2:])

if NAME == 'ssh':
    rest = ssh_optionen(ARGS)
    if not rest or rest[0] != 'root@' + ADRESSE:
        log(verletzung='ssh an %r statt root@%s' % (rest[0] if rest else '', ADRESSE), via_sshpass=via_sshpass())
        raus(255, fehler='attrappe ssh: Adresse nicht zulaessig\n')
    befehl = ' '.join(rest[1:])
    log(befehl=befehl, via_sshpass=via_sshpass())
    try:
        if '&&' in befehl:
            teile = [shlex.split(t) for t in befehl.split('&&')]
        else:
            teile = [shlex.split(befehl)]
        for t in teile:
            if len(t) >= 3 and t[:2] == ['mkdir', '-p']:
                for p in t[2:]:
                    os.makedirs(board_pfad(p), exist_ok=True)
            elif len(t) == 2 and t[0] == 'sha256sum':
                try:
                    with open(board_pfad(t[1]), 'rb') as fh:
                        h = hashlib.sha256(fh.read()).hexdigest()
                except OSError as e:
                    raus(1, fehler='sha256sum: %s: %s\n' % (t[1], e.strerror))
                sys.stdout.write('%s  %s\n' % (h, t[1]))
            elif len(t) == 3 and t[0] == 'chmod' and re.fullmatch(r'[0-7]{3,4}', t[1]):
                try:
                    os.chmod(board_pfad(t[2]), int(t[1], 8))
                except OSError as e:
                    raus(1, fehler='chmod: %s: %s\n' % (t[2], e.strerror))
            elif len(t) == 4 and t[:2] == ['mv', '-f']:
                try:
                    os.replace(board_pfad(t[2]), board_pfad(t[3]))
                except OSError as e:
                    raus(1, fehler='mv: %s: %s\n' % (t[2], e.strerror))
            elif len(t) == 3 and t[0] == 'mv':
                try:
                    os.replace(board_pfad(t[1]), board_pfad(t[2]))
                except OSError as e:
                    raus(1, fehler='mv: %s: %s\n' % (t[1], e.strerror))
            elif t and t[0] in ('systemctl', 'reboot', 'true'):
                pass                                   # nur aufgezeichnet; die Pruefung bewertet den Befehl
            else:
                raus(127, fehler='attrappe ssh: unbekannter Befehl %r\n' % befehl)
    except ValueError as e:
        log(verletzung=str(e))
        raus(126, fehler='attrappe ssh: %s\n' % e)
    raus(0)

if NAME == 'scp':
    rest = ssh_optionen(ARGS)
    if len(rest) != 2 or not rest[1].startswith('root@' + ADRESSE + ':'):
        log(verletzung='scp mit %r' % rest, via_sshpass=via_sshpass())
        raus(255, fehler='attrappe scp: Aufruf/Adresse nicht zulaessig\n')
    quelle, ziel = rest[0], rest[1].split(':', 1)[1]
    log(quelle=quelle, ziel=ziel, via_sshpass=via_sshpass())
    try:
        z = board_pfad(ziel)
    except ValueError as e:
        log(verletzung=str(e))
        raus(126, fehler='attrappe scp: %s\n' % e)
    if not os.path.isdir(os.path.dirname(z)):
        raus(1, fehler='scp: %s: No such file or directory\n' % ziel)
    try:
        shutil.copyfile(quelle, z)
    except OSError as e:
        raus(1, fehler='scp: %s: %s\n' % (quelle, e.strerror))
    os.chmod(z, 0o600)                                 # weder 644 noch 755: der Modus kommt nur aus chmod
    if os.environ.get('TB_SCP_VERFAELSCHE') == ziel:
        with open(z, 'ab') as fh:
            fh.write(b'X')
    raus(0)

if NAME in ('sha256sum', 'file'):
    log()
    os.execv('/usr/bin/' + NAME, [NAME] + ARGS)

log(verletzung='unbekannte Attrappe %s' % NAME)
raus(98, fehler='attrappe: unbekannter Name %s\n' % NAME)
