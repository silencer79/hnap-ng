#!/usr/bin/env python3
"""run_ap54.py - Abnahme AP-54 (Hochlaufskript sw/hnap_up.sh nach der erprobten TETRA-Folge B1-B12 / H1-H10, POSIX,
mit busybox pruefbar), aufgerufen von `make -C tb/ap54 all`.

Kriterien nach scratch/korrektur/KORREKTURPLAN.md "## AP-54" (K1-K10):
  K1  dash -n, busybox sh -n, bash -n; erste Zeile #!/bin/sh; verbotene Textstellen (Pruefer mit Gegenproben)
  K2  48 Gutlaeufe (Shell x Rolle x Treiber vorab x --vcxo 141 x --dac-sync) unter strace: aufgezeichnete
      Ereignisfolge = Sollfolge, Exit 0, Endzustand; dazu Zusatzvarianten (Modul schon geladen, alle Optionen,
      Rate liest 2047999)
  K3  Werkzeugaufrufe: Aufrufprotokoll der Attrappen = erwartete Befehle; strace zeigt kein execve eines
      Systemwerkzeugs insmod/lsmod/udevadm/fuser/dmesg/sleep und kein busybox-Applet dieser Namen
  K4  VCXO: Rahmen aus den GPIO-Schreibvorgaengen dekodiert (141 -> 0x2340)
  K5  Abbruchpfade (Kodes 2-10) in allen drei Shells: Exit-Kode, Folge bis zum Fehlerpunkt, danach nur TX1/TX2 <- -89
  K6  pruefe (und uhr) im Bibliotheksmodus in allen drei Shells
  K7  Integration mit dem echten, nativ gebauten hnapctl und einer HNAP_MEM-Datei (start, stopp, Abbruch 10)
  K8  stopp mit Attrappen
  K9  Mutanten an Kopien von hnap_up.sh (build/mut/<id>/)
  K10 rtl/ sha256-gleich scratch/abnahme_konsol/sha_quellen_nach.txt; sh -n sw/hnap_up.sh
Nachschaerfung 2026-11-25 (Abnahmebefunde X6, X7, X15, X16, X17; docs/abweichungen/ap54.md "Nachschaerfung"):
  K2T Gutlaeufe mit dem Rueckleseformat des ad9361-Treibers (treiber_attrappe.py: hardwaregain 'N.000000 dB', Rate
      -1 Hz, LO -2 Hz, belegt an den TETRA-Board-Protokollen); in den Laeufen mit Binden scheitert der Bind-
      Schreibvorgang wie am Geraet (F12)
  K2  zusaetzlich: Bind-Schreibvorgang scheitert (/dev/full: write-Fehler wie ENODEV; 0444: open-Fehler) -> weiter,
      Exit 0; K5 zusaetzlich: Bind scheitert und kein ad9361-phy -> 6
  K6  zusaetzlich: Vergleichsart je setze-Attribut (Bibliotheksmodus, setze ersetzt durch eine Aufzeichnung);
      stumm ohne Geraet unter strace: kein Schreibvorgang
  K11 Messpunkte: hnapctl adi-dump und dmesg mit Exit != 0 sind kein Abbruchgrund; Inhalt der M2-/M3-Filter
  alle Laeufe: kein Schreib-openat ausserhalb von $W (ausser /dev/null und der Terminalprobe /dev/tty von bash)
Die Sollfolge (Funktion sollfolge) ist von Hand aus TV2/deploy/tetra_hochlauf.sh:216-239 und docs/11 §5 H1-H10
hergeleitet und mit diesen Zeilen kommentiert; sie wird nicht aus hnap_up.sh abgeleitet.

Aufzeichnung: strace -f -qq -e trace=openat,write,dup2,dup3,fcntl,close,execve,clone,clone3,fork,vfork,
copy_file_range,sendfile,splice (Plan: openat,write,dup2,dup3,fcntl,close,execve). clone/clone3/fork/vfork kommen
hinzu, damit sich jedes Ereignis einem Prozess und seiner Herkunft zuordnen laesst (Dateizugriffe der Attrappen
selbst zaehlen nicht); copy_file_range/sendfile/splice, weil GNU cat 9.4 Datei->Datei ohne write kopiert (der
kopierte Inhalt wird aus der Quelldatei und dem mitgefuehrten Versatz ergaenzt). Ereignisse:
  ('W', datei, wert, ok)   Datei unter $W mit Schreibzugriff geoeffnet (+ alle write/Kopien auf diese Oeffnung)
  ('R', datei)             Datei unter $W/sys nur lesend geoeffnet (ohne Verzeichnisse und ohne iio:device*/name)
  ('B', werkzeug, arg...)  execve einer Attrappe bzw. des echten hnapctl
Datei relativ zu $W; fpga0/, IIO/ (= iio:device1) und gpio/ abgekuerzt; in Argumenten steht W fuer $W.
Getrennt davon die Liste 'aussen': jedes openat mit Schreibzugriff ausserhalb von $W durch das Skript selbst (nicht
durch Attrappen), ausser /dev/null und /dev/tty - am Board waere das ein echter Schreibvorgang als root.
Kein Geraet, kein /dev/mem, kein Netz; hoechstens 4 Faelle gleichzeitig.
Ergebnis: build/summary.json, build/protokoll.md, letzte Zeile HNAP_TB_RESULT. Exit 0 nur, wenn alle Pruefungen
erfuellt sind.
"""
import ast
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))          # Baum unter Pruefung (Hauptbaum oder Baumkopie)
SW = os.path.join(FPGA, 'sw')
SKRIPT = os.path.join(SW, 'hnap_up.sh')
B = os.path.join(HERE, 'build')
F_HAUPT = '/home/kevin/claude-ralph/hnap/fpga'
SHA_BEZUG = F_HAUPT + '/scratch/abnahme_konsol/sha_quellen_nach.txt'
_FTR_SCHWESTER = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR', 'AD9361_256kSPS.ftr'))
FTR_QUELLE = _FTR_SCHWESTER if os.path.exists(_FTR_SCHWESTER) else \
    '/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/AD9361_256kSPS.ftr'
TV2 = '/home/kevin/claude-ralph/tetra-v2'
TV2_07 = TV2 + '/docs/spec/07_PS_PL_CONTRACT.md'                  # :1967-1979 ADI-Kernregister
FIFO_HELFER = os.path.join(HERE, 'fifo_helfer.py')
TREIBER_ATTRAPPE = os.path.join(HERE, 'treiber_attrappe.py')
# Rueckleseformat je Attribut fuer K2T (Belege in treiber_attrappe.py): hardwaregain -> 'N.000000 dB', Rate -> -1 Hz,
# LO -> -2 Hz; alle anderen Attribute lesen den geschriebenen Wert zurueck (EK board_protokoll.txt:833-837)
TREIBER_ARTEN = {'out_voltage0_hardwaregain': 'dB', 'out_voltage1_hardwaregain': 'dB', 'in_voltage0_hardwaregain': 'dB',
                 'in_voltage_sampling_frequency': 'rate', 'out_altvoltage0_RX_LO_frequency': 'lo',
                 'out_altvoltage1_TX_LO_frequency': 'lo'}
# Schreib-openat ausserhalb von $W, die kein Dateischreibvorgang sind: Umleitungen nach /dev/null; bash prueft beim
# Start /dev/tty (O_RDWR|O_NONBLOCK, ohne Terminal ENXIO; beobachtet in tb/ap54/build/k2_bash_*/strace.log Zeile 8)
AUSSEN_ERLAUBT = ('/dev/null', '/dev/tty')
AUSSEN_JE_LAUF = {}  # Fallname -> Schreibzugriffe ausserhalb von $W (nur Laeufe des gelieferten Skripts)
STRACE = shutil.which('strace') or '/usr/bin/strace'
TRACE = 'openat,write,dup2,dup3,fcntl,close,execve,clone,clone3,fork,vfork,copy_file_range,sendfile,splice'
SHELLS = {'dash': ['dash'], 'busybox': ['busybox', 'sh'], 'bash': ['bash']}
PARALLEL = 4                                                     # KORREKTURPLAN AP-54 Aufgabe 15
ATTRAPPEN = ('insmod', 'lsmod', 'udevadm', 'fuser', 'dmesg', 'sleep', 'hnapctl')
VERBOTEN_NAMEN = ('insmod', 'lsmod', 'udevadm', 'fuser', 'dmesg', 'sleep')     # K3
SYSTEMVERZ = ('/usr/bin/', '/usr/sbin/', '/bin/', '/sbin/', '/usr/local/bin/', '/usr/local/sbin/')
SHELLFEHLER = ('Illegal number', 'arithmetic syntax error', 'arithmetic expression', 'syntax error',
               'unbound variable', 'parameter not set', 'integer expression expected', 'bad number',
               "can't shift", 'shift count')

# Vorgaben aus den Primaerquellen (nicht aus hnap_up.sh)
BIT_VORGABE = 'hnap_libresdr.bit.bin'             # Basis sw/hnap_up.sh:21
DL_VORGABE, UL_VORGABE = '439700000', '434900000'  # Basis sw/hnap_up.sh:23-24
RX_VORGABE = '40'                                  # Basis sw/hnap_up.sh:25
TX1_VORGABE = '-60'                                # docs/11:854 (Nutzerentscheidung -60 dB)
STUMM = '-89'                                      # tetra_hochlauf.sh:72 (hf_tx_anfang_db -89), 01_PLATFORM.md:796
RATE = '2048000'                                   # docs/11:797
BW_RX, BW_TX = '1703632', '1701126'                # docs/11:801; AD9361_256kSPS.ftr:9-10
GESUND = ('85899', '9', '3000', '100')             # KORREKTURPLAN AP-54 Aufgabe 11; 85899: ARCHITEKTUR.md:361;
#                                                    9: Basis sw/hnap_up.sh:14/:128; 3000/100: TV2 01_PLATFORM.md:804
HNAP_ID = '0x484e4150'                             # sw/hnap_regs.h:60, Ausgabe "0x%08x" (hnapctl.c)
VCXO_WERT = 141                                    # Board 1 (01_PLATFORM.md:2347); docs/11:835: 141 << 6 = 0x2340

sys.path.insert(0, HERE)
from treiber_attrappe import rueckleseform        # noqa: E402  (Rueckleseformat, Belege dort)

T0 = time.time()
CHECKS = []          # (kriterium, name, ok, wert)


def add(k, name, ok, wert):
    CHECKS.append((k, name, bool(ok), wert))
    print('%-4s %-4s %-62s %s' % (k, 'PASS' if ok else 'FAIL', name, json.dumps(wert, ensure_ascii=False)[:240]),
          flush=True)


def sh(cmd, cwd=None, timeout=300, env=None):
    p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, env=env, text=True, errors='replace')
    return p.returncode, p.stdout


def schreibe(pfad, inhalt, modus=None):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, 'wb' if isinstance(inhalt, bytes) else 'w') as fh:
        fh.write(inhalt)
    if modus is not None:
        os.chmod(pfad, modus)


def lies(pfad):
    try:
        with open(pfad, 'r', errors='replace') as fh:
            return fh.read()
    except OSError:
        return None


FTR_TEXT = open(FTR_QUELLE).read()

# ================================================================================================ strace-Auswertung
ZEILE = re.compile(r'^(\d+) (.*)$')
RESUMED = re.compile(r'^<\.\.\. (\w+) resumed>(.*)$')
CLONES = ('clone', 'clone3', 'fork', 'vfork')
ESC = {'n': 10, 't': 9, 'r': 13, 'v': 11, 'f': 12, 'a': 7, 'b': 8, '\\': 92, '"': 34, "'": 39, '?': 63}


def unescape(s):
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s):
            d = s[i + 1]
            if d in ESC:
                out.append(ESC[d])
                i += 2
                continue
            if d == 'x':
                out.append(int(s[i + 2:i + 4], 16))
                i += 4
                continue
            if d in '01234567':
                j = i + 1
                while j < len(s) and j < i + 4 and s[j] in '01234567':
                    j += 1
                out.append(int(s[i + 1:j], 8) & 0xFF)
                i = j
                continue
        out += c.encode('utf-8')
        i += 1
    return bytes(out)


def teile(s):
    """Argumentliste auf oberster Ebene an Kommas teilen (Zeichenketten und Klammern beachtet)"""
    teile_, cur, tiefe, in_str, i = [], [], 0, False, 0
    while i < len(s):
        c = s[i]
        if in_str:
            cur.append(c)
            if c == '\\' and i + 1 < len(s):
                cur.append(s[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
        elif c in '([{':
            tiefe += 1
        elif c in ')]}':
            tiefe -= 1
        elif c == ',' and tiefe == 0:
            teile_.append(''.join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(c)
        i += 1
    if ''.join(cur).strip():
        teile_.append(''.join(cur).strip())
    return teile_


def zerlege(rest):
    """'name(args) = ergebnis' -> (name, [args], ergebnis) oder None"""
    p = rest.find('(')
    if p <= 0:
        return None
    name = rest[:p]
    i, tiefe, in_str = p + 1, 1, False
    while i < len(rest):
        c = rest[i]
        if in_str:
            if c == '\\':
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c in '([{':
            tiefe += 1
        elif c in ')]}':
            tiefe -= 1
            if tiefe == 0:
                break
        i += 1
    else:
        return None
    args = teile(rest[p + 1:i])
    m = re.match(r'\s*=\s*(.*)$', rest[i + 1:])
    return name, args, (m.group(1) if m else '')


def zahl(s):
    if s is None:
        return None
    t = s.split()[0] if s.split() else ''
    try:
        return int(t, 0)
    except ValueError:
        return None


def zk(a):
    """Zeichenkettenargument -> bytes (None, wenn keine Zeichenkette)"""
    a = a.strip()
    if not a.startswith('"'):
        return None
    i, ende = 1, None
    while i < len(a):
        if a[i] == '\\':
            i += 2
            continue
        if a[i] == '"':
            ende = i
            break
        i += 1
    return unescape(a[1:ende]) if ende else None


def zk_liste(a):
    a = a.strip()
    if not (a.startswith('[') and a.endswith(']')):
        return []
    return [(zk(x) or b'').decode('utf-8', 'replace') for x in teile(a[1:-1]) if x.startswith('"')]


def lies_strace(pfad):
    """-> Liste (n_anfang, n_ende, pid, name, args, ergebnis) in Reihenfolge der Ausgabe"""
    offen, aufrufe = {}, []
    with open(pfad, errors='replace') as fh:
        for n, zeile in enumerate(fh):
            m = ZEILE.match(zeile.rstrip('\n'))
            if not m:
                continue
            pid, rest = int(m.group(1)), m.group(2)
            if rest.startswith('---') or rest.startswith('+++'):
                continue
            mr = RESUMED.match(rest)
            if mr:
                if pid not in offen:
                    continue
                anfang, n0 = offen.pop(pid)
                rest = anfang + mr.group(2)
            else:
                n0 = n
            if rest.endswith('<unfinished ...>'):
                offen[pid] = (rest[:-len('<unfinished ...>')].rstrip(), n0)
                continue
            z = zerlege(rest)
            if z:
                aufrufe.append((n0, n, pid) + z)
    return aufrufe


IIO_REL = 'sys/bus/iio/devices/iio:device1/'
KURZ = (('sys/class/fpga_manager/fpga0/', 'fpga0/'), (IIO_REL, 'IIO/'), ('sys/class/gpio/', 'gpio/'))
NAME_DATEI = re.compile(r'^sys/bus/iio/devices/[^/]+/name$')


def kurz(rel):
    for a, b in KURZ:
        if rel.startswith(a):
            return b + rel[len(a):]
    return rel


def lang(rel):
    for a, b in KURZ:
        if rel.startswith(b):
            return a + rel[len(b):]
    return rel


def ereignisse(aufrufe, W, werkzeuge):
    """Ereignisfolge aus den strace-Aufrufen. werkzeuge: {absoluter Pfad: Name}. Rueckgabe (folge, verbotene
    execve, Zahl der Aufrufe, Schreib-openat ausserhalb von $W)."""
    aussen = []
    kind = {}
    for (n0, n, pid, name, args, res) in aufrufe:
        if name in CLONES:
            r = zahl(res)
            if r is not None and r > 0:
                kind[(pid, n0)] = (r, 'CLONE_FILES' in ' '.join(args))
    aktionen = sorted(((a[0] if a[3] in CLONES else a[1]), a) for a in aufrufe)
    fds, werkzeug_pid, folge, verboten = {}, set(), [], []

    def tab(pid):
        return fds.setdefault(pid, {})

    def norm_arg(x):
        return 'W' + x[len(W):] if x.startswith(W) else x

    for _, (n0, n, pid, name, args, res) in aktionen:
        r = zahl(res)
        if name in CLONES:
            k = kind.get((pid, n0))
            if k:
                kid, files = k
                fds[kid] = tab(pid) if files else dict(tab(pid))
                if pid in werkzeug_pid:
                    werkzeug_pid.add(kid)
            continue
        if name == 'execve':
            pfad = (zk(args[0]) or b'').decode('utf-8', 'replace')
            argv = zk_liste(args[1]) if len(args) > 1 else []
            basis = os.path.basename(pfad)
            a0 = os.path.basename(argv[0]) if argv else ''
            if pfad not in werkzeuge:
                if basis in VERBOTEN_NAMEN and pfad.startswith(SYSTEMVERZ):
                    verboten.append({'pfad': pfad, 'argv': argv, 'ergebnis': res[:40]})
                elif (pfad == '/proc/self/exe' or basis == 'busybox') and a0 in VERBOTEN_NAMEN:
                    verboten.append({'pfad': pfad, 'argv': argv, 'ergebnis': res[:40], 'applet': a0})
            if r == 0:
                t = tab(pid)
                for fd in [fd for fd, (_d, ce) in t.items() if ce]:
                    del t[fd]
                if pfad in werkzeuge and pid not in werkzeug_pid:
                    werkzeug_pid.add(pid)
                    folge.append(('B', werkzeuge[pfad]) + tuple(norm_arg(x) for x in argv[1:]))
            continue
        if pid in werkzeug_pid:
            continue
        t = tab(pid)
        if name == 'openat' and len(args) >= 3:
            pfad = (zk(args[1]) or b'').decode('utf-8', 'replace')
            flags = args[2]
            schreib = 'O_WRONLY' in flags or 'O_RDWR' in flags
            if r is not None and r >= 0:
                t.pop(r, None)
                if not schreib:                       # Lesedeskriptor: Quelle fuer copy_file_range/sendfile
                    t[r] = ({'quelle': pfad, 'off': 0}, 'O_CLOEXEC' in flags)
            if not pfad.startswith(W + '/'):
                # Nachschaerfung (Abnahme X17): ein Schreibversuch ausserhalb der Attrappen-Wurzel - etwa
                # '/out_voltage0_hardwaregain' bei leerem IIO - wird festgehalten, auch wenn er scheitert
                if schreib and pfad not in AUSSEN_ERLAUBT:
                    aussen.append({'pid': pid, 'pfad': pfad, 'flags': flags, 'ergebnis': res[:48]})
                continue
            rel = pfad[len(W) + 1:]
            if schreib:
                e = ['W', kurz(rel), '', r is not None and r >= 0]
                if not e[3]:
                    e[2] = None
                folge.append(e)
                if r is not None and r >= 0:
                    t[r] = ({'ev': e}, 'O_CLOEXEC' in flags)
            elif 'O_DIRECTORY' not in flags and rel.startswith('sys/') and not NAME_DATEI.match(rel):
                folge.append(('R', kurz(rel)))
        elif name in ('copy_file_range', 'sendfile', 'splice') and len(args) >= 3:
            if name == 'sendfile':
                aus_fd, ein_fd = zahl(args[0]), zahl(args[1])
            else:
                ein_fd, aus_fd = zahl(args[0]), zahl(args[2])
            if aus_fd in t and 'ev' in t[aus_fd][0] and r is not None and r > 0:
                e = t[aus_fd][0]['ev']
                q = t[ein_fd][0] if ein_fd in t and 'quelle' in t[ein_fd][0] else None
                if q is not None:
                    with open(q['quelle'], 'rb') as fh:
                        fh.seek(q['off'])
                        e[2] += fh.read(r).decode('latin-1')
                    q['off'] += r
                else:
                    e[2] += '<%d Byte aus unbekannter Quelle>' % r
        elif name == 'write' and len(args) >= 2:
            fd = zahl(args[0])
            if fd in t and 'ev' in t[fd][0]:
                e = t[fd][0]['ev']
                e[2] += (zk(args[1]) or b'').decode('latin-1')
                if r is None or r < 0:
                    e[3] = False
        elif name in ('dup2', 'dup3') and len(args) >= 2:
            alt, neu = zahl(args[0]), zahl(args[1])
            if r is not None and r >= 0:
                if alt in t:
                    t[neu] = (t[alt][0], name == 'dup3' and len(args) > 2 and 'O_CLOEXEC' in args[2])
                else:
                    t.pop(neu, None)
        elif name == 'fcntl' and len(args) >= 2:
            fd, cmd = zahl(args[0]), args[1]
            if cmd in ('F_DUPFD', 'F_DUPFD_CLOEXEC') and r is not None and r >= 0:
                if fd in t:
                    t[r] = (t[fd][0], cmd == 'F_DUPFD_CLOEXEC')
                else:
                    t.pop(r, None)
            elif cmd == 'F_SETFD' and fd in t and len(args) > 2:
                t[fd] = (t[fd][0], 'FD_CLOEXEC' in args[2])
        elif name == 'close' and args:
            t.pop(zahl(args[0]), None)
    return [tuple(e) for e in folge], verboten, len(aufrufe), aussen


# ================================================================================================ Sollfolge
def stumm_soll():
    """stumm (tetra_hochlauf.sh:71-76): beide Sendekanaele auf -89, ohne Ruecklesen"""
    return [('W', 'IIO/out_voltage0_hardwaregain', STUMM + '\n', True),
            ('W', 'IIO/out_voltage1_hardwaregain', STUMM + '\n', True)]


def parameter(**kw):
    # bind: 'ok' (Schreiben nach ad9361/bind gelingt), 'devfull' (open gelingt, write scheitert - wie ENODEV am
    # Geraet, EK board_protokoll.txt:774-775), 'eacces' (schon open scheitert)
    p = dict(rolle='bs', vorab=True, modul_geladen=False, vcxo=None, dacsync=False, tx1=TX1_VORGABE,
             rx=RX_VORGABE, dev='mem', bit=BIT_VORGABE, dl=DL_VORGABE, ul=UL_VORGABE, gpio_da=True, bind='ok')
    p.update(kw)
    return p


def sollfolge(p):
    """Sollfolge von 'hnap_up.sh start', von Hand hergeleitet. Liste (marke, ereignis).
    Quelle: TV2/deploy/tetra_hochlauf.sh:216-239 (start) mit den Funktionen :115-214, und docs/11 §5 H1-H10
    (docs/11:749-855); HNAP-Abweichungen nach KORREKTURPLAN AP-54 Aufgaben 5, 8, 9, 11."""
    S = []
    dev = p['dev']
    rx_lo, tx_lo = (p['ul'], p['dl']) if p['rolle'] == 'bs' else (p['dl'], p['ul'])   # docs/11:799-800

    def add_(marke, e):
        S.append((marke, e))

    def lade(h):
        # tetra_hochlauf.sh:136 fuser /dev/mem; :137 flags <- 0; :138 firmware <- Name; :139 Schlaf 2; :140 state
        add_((h, 'fuser'), ('B', 'fuser', 'W/dev/mem'))
        add_((h, 'flags'), ('W', 'fpga0/flags', '0\n', True))
        add_((h, 'firmware'), ('W', 'fpga0/firmware', p['bit'] + '\n', True))
        add_((h, 'schlaf'), ('B', 'sleep', '2'))
        add_((h, 'state'), ('R', 'fpga0/state'))
        # HNAP-Zusatz: ID nach dem Laden (docs/11:759; KORREKTURPLAN Aufgabe 5)
        add_((h, 'id'), ('B', 'hnapctl', '-d', dev, 'rd', 'ID'))

    def setze(h, attr, wert):
        # tetra_hochlauf.sh:118 schreiben, :120 zuruecklesen
        add_((h, 'W', attr), ('W', 'IIO/' + attr, wert + '\n', True))
        add_((h, 'R', attr), ('R', 'IIO/' + attr))

    def daempfe(h):
        # tetra_hochlauf.sh:166-169: TX1, dann TX2 auf den Anfangswert
        setze(h, 'out_voltage0_hardwaregain', STUMM)
        setze(h, 'out_voltage1_hardwaregain', STUMM)

    def konfiguriere(h):
        # docs/11:795-796: FIR-Datei und FIR ein VOR der Rate (D07 §5.5); danach tetra_hochlauf.sh:173-182
        add_((h, 'W', 'filter_fir_config'), ('W', 'IIO/filter_fir_config', FTR_TEXT, True))
        setze(h, 'in_out_voltage_filter_fir_en', '1')
        setze(h, 'in_voltage_sampling_frequency', RATE)                 # :173
        setze(h, 'out_altvoltage0_RX_LO_frequency', rx_lo)               # :174
        setze(h, 'out_altvoltage1_TX_LO_frequency', tx_lo)               # :175
        setze(h, 'in_voltage0_gain_control_mode', 'manual')              # :176 (RX2-Regelart :178 entfaellt)
        setze(h, 'in_voltage0_hardwaregain', p['rx'])                    # docs/11:802
        setze(h, 'in_voltage_rf_bandwidth', BW_RX)                       # :179
        setze(h, 'out_voltage_rf_bandwidth', BW_TX)                      # :180
        setze(h, 'ensm_mode', 'fdd')                                     # :181
        setze(h, 'calib_mode', 'auto')                                   # :182

    def m3(h):
        # docs/11:798 rx/tx_path_rates, :804 dmesg | tail -5
        add_((h, 'M3', 'rx'), ('R', 'IIO/rx_path_rates'))
        add_((h, 'M3', 'tx'), ('R', 'IIO/tx_path_rates'))
        add_((h, 'M3', 'dmesg'), ('B', 'dmesg'))

    lade('H1')                                                          # :223 lade B1
    if not p['vorab']:                                                  # :224 treiber; :146 nur ohne ad9361-phy
        add_(('H2', 'lsmod'), ('B', 'lsmod'))                           # :149
        if not p['modul_geladen']:
            add_(('H2', 'insmod'), ('B', 'insmod', 'W/root/kernel_modules32/ad9361_drv.ko'))   # :149, :43
        add_(('H2', 'settle1'), ('B', 'udevadm', 'settle', '--timeout=5'))                     # :150
        add_(('H2', 'override'), ('W', 'sys/bus/spi/devices/spi0.0/driver_override', '\n', True))   # :151
        add_(('H2', 'unbind'), ('W', 'sys/bus/spi/drivers/spidev/unbind', 'spi0.0\n', True))     # :152
        add_(('H2', 'schlaf05'), ('B', 'sleep', '0.5'))                                          # :153
        # :157; scheitert der Schreibvorgang (F12), wird nur gemeldet (:158) - die Folge geht unveraendert weiter
        add_(('H2', 'bind'), {'ok': ('W', 'sys/bus/spi/drivers/ad9361/bind', 'spi0.0\n', True),
                              'devfull': ('W', 'sys/bus/spi/drivers/ad9361/bind', 'spi0.0\n', False),
                              'eacces': ('W', 'sys/bus/spi/drivers/ad9361/bind', None, False)}[p['bind']])
        add_(('H2', 'schlaf3'), ('B', 'sleep', '3'))                                             # :159
        add_(('H2', 'settle2'), ('B', 'udevadm', 'settle', '--timeout=5'))                     # :160
    daempfe('H3')                                                       # :225 daempfe B3
    add_(('M2', 'dmesg'), ('B', 'dmesg'))                               # docs/11:779 (M2 nach dem Daempfen, I6)
    add_(('M2', 'dump'), ('B', 'hnapctl', '-d', dev, 'adi-dump'))      # docs/11:882-883
    konfiguriere('H4')                                                  # :226 konfiguriere B4
    m3('H4')
    lade('H5')                                                          # :227 lade B5 (kein Neubinden, docs/11:810)
    daempfe('H6')                                                       # :229 daempfe B6
    konfiguriere('H6')                                                  # :230 konfiguriere B6
    m3('H6')
    add_(('M2b', 'dump'), ('B', 'hnapctl', '-d', dev, 'adi-dump'))     # docs/11:186-187 (nach Laden #2, I7)
    add_(('H7', 'adi'), ('B', 'hnapctl', '-d', dev, 'adi-setup') + (('--dac-sync',) if p['dacsync'] else ()))  # :231
    if p['vcxo'] is not None:                                           # :232 vcxo (B9), :186-214
        for g in (1011, 1012, 1013):                                    # :188-191
            if not p['gpio_da']:
                add_(('H8', 'export', g), ('W', 'gpio/export', '%d\n' % g, True))
            add_(('H8', 'dir', g), ('W', 'gpio/gpio%d/direction' % g, 'out\n', True))
        cs, clk, din = 'gpio/gpio1011/value', 'gpio/gpio1012/value', 'gpio/gpio1013/value'
        add_(('H8', 'cs1'), ('W', cs, '1\n', True))                     # :192
        add_(('H8', 'clk0'), ('W', clk, '0\n', True))                   # :193
        add_(('H8', 'din0'), ('W', din, '0\n', True))                   # :194
        add_(('H8', 'cs0'), ('W', cs, '0\n', True))                     # :197
        rahmen = p['vcxo'] << 6                                         # :187
        for bit in range(15, -1, -1):                                   # :198-202 MSB zuerst
            add_(('H8', 'bit', bit), ('W', din, '%d\n' % ((rahmen >> bit) & 1), True))
            add_(('H8', 'hoch', bit), ('W', clk, '1\n', True))
            add_(('H8', 'tief', bit), ('W', clk, '0\n', True))
        add_(('H8', 'cs_ende'), ('W', cs, '1\n', True))                 # :203
        add_(('H8', 'xo'), ('R', 'IIO/xo_correction'))                  # :208 (nur lesen, KORREKTURPLAN Aufg. 10)
    add_(('H9', 'gesund'), ('B', 'hnapctl', '-d', dev, 'gesund') + GESUND)     # :233 gesund (B11)
    setze('H10', 'out_voltage0_hardwaregain', p['tx1'])                # :236 TX1 Betriebspegel
    setze('H10', 'out_voltage1_hardwaregain', STUMM)                   # :237 TX2 Anfangswert
    add_(('H10', 'rf'), ('B', 'hnapctl', '-d', dev, 'rf', 'on'))       # docs/11:853 (rf on, KORREKTURPLAN Aufg. 11)
    return S


def abbruch_soll(p, marke, ersatz=None, geraet=True):
    """Erwartete Folge eines Abbruchs: Sollfolge bis einschliesslich Fehlerpunkt (dort ggf. ersetzt), danach nur
    stumm (tetra_hochlauf.sh:78-82), sofern ad9361-phy existiert"""
    vor = []
    if marke is not None:
        S = sollfolge(p)
        marken = [m for m, _e in S]
        i = marken.index(marke)
        vor = [e for _m, e in S[:i + 1]]
        if ersatz is not None:
            vor[-1] = ersatz
    return vor + (stumm_soll() if geraet else [])


def stopp_soll(geraet, state_ok, id_ok, dev='mem'):
    """stopp (tetra_hochlauf.sh:241-247 + KORREKTURPLAN Aufgabe 12)"""
    f = stumm_soll() if geraet else []
    f.append(('R', 'fpga0/state'))
    if state_ok:
        f.append(('B', 'hnapctl', '-d', dev, 'rd', 'ID'))
        if id_ok:
            f.append(('B', 'hnapctl', '-d', dev, 'wr', 'CTRL', '0'))
    return f


# ================================================================================================ nachgebildeter Baum
# Attribute des ad9361-phy mit Anfangswerten der Attrappe. -10 dB nach dem Binden: docs/11:138-141; Startwerte der
# Raten: docs/07:458-459 (DT-Vorgabe 30,72 MS/s); xo_correction 40 000 000: TV2 01_PLATFORM.md:2193.
IIO_ATTRIBUTE = {
    'name': 'ad9361-phy\n',
    'out_voltage0_hardwaregain': '-10.000000 dB\n',
    'out_voltage1_hardwaregain': '-10.000000 dB\n',
    'filter_fir_config': '',
    'in_out_voltage_filter_fir_en': '0\n',
    'in_voltage_sampling_frequency': '30720000\n',
    'out_altvoltage0_RX_LO_frequency': '2400000000\n',
    'out_altvoltage1_TX_LO_frequency': '2400000000\n',
    'in_voltage0_gain_control_mode': 'slow_attack\n',
    'in_voltage0_hardwaregain': '71.000000 dB\n',
    'in_voltage_rf_bandwidth': '18000000\n',
    'out_voltage_rf_bandwidth': '18000000\n',
    'ensm_mode': 'fdd\n',
    'calib_mode': 'auto\n',
    'rx_path_rates': 'BBPLL:983040000 ADC:245760000 R2:122880000 R1:61440000 RF:30720000 RXSAMP:30720000\n',
    'tx_path_rates': 'BBPLL:983040000 DAC:122880000 T2:122880000 T1:61440000 TF:30720000 TXSAMP:30720000\n',
    'xo_correction': '40000000\n',
}


def sh_zk(s):
    return "'" + s.replace("'", "'\\''") + "'"


def attrappe_kopf(C, name):
    return ('#!/bin/sh\n# Attrappe ' + name + ' (tb/ap54)\nC=' + sh_zk(C) + '\nW="$C/w"\n'
            '{ printf %s ' + name + '; for a in "$@"; do printf "\\t%s" "$a"; done; printf "\\n"; } '
            '>> "$C/aufrufe.txt"\n'
            'L=0; [ -f "$C/zustand/ladungen" ] && read -r L < "$C/zustand/ladungen"\n')


def attrappen(C):
    """Attrappen als /bin/sh-Skripte unter C/bin; jede schreibt ihre argv (Tab-getrennt) nach C/aufrufe.txt"""
    rumpf = {
        'fuser': 'N=$((L + 1))\n'
                 'if [ -f "$C/fall/fuser_$N" ]; then cat "$C/fall/fuser_$N"; exit 0; fi\nexit 1\n',
        # "verbraucht" den Inhalt von firmware (K11 der Kritik): nicht leer = ein Ladevorgang
        'sleep': 'FW="$W/sys/class/fpga_manager/fpga0/firmware"\n'
                 'if [ -f "$FW" ] && [ -s "$FW" ]; then\n'
                 '    L=$((L + 1)); echo "$L" > "$C/zustand/ladungen"\n'
                 '    : > "$FW"\n'
                 '    ST=operating; [ -f "$C/fall/state_$L" ] && read -r ST < "$C/fall/state_$L"\n'
                 '    echo "$ST" > "$W/sys/class/fpga_manager/fpga0/state"\n'
                 '    if [ -f "$C/fall/aktion_laden_$L.sh" ]; then . "$C/fall/aktion_laden_$L.sh"; fi\n'
                 'fi\nexit 0\n',
        'insmod': 'RC=0; [ -f "$C/fall/rc_insmod" ] && read -r RC < "$C/fall/rc_insmod"\n'
                  'if [ "$RC" = 0 ]; then : > "$C/zustand/insmod"; fi\nexit "$RC"\n',
        'lsmod': 'echo "Module                  Size  Used by"\n'
                 'if [ -f "$C/fall/lsmod_aus" ]; then cat "$C/fall/lsmod_aus"; fi\nexit 0\n',
        # legt nach einem insmod (bzw. bei schon geladenem Modul) bei settle iio:device1 an
        'udevadm': 'if [ "${1:-}" = settle ] && [ ! -d "$W/sys/bus/iio/devices/iio:device1" ] '
                   '&& [ ! -f "$C/fall/udev_kein_geraet" ]; then\n'
                   '    if [ -f "$C/zustand/insmod" ] || [ -f "$C/fall/lsmod_aus" ]; then . "$C/geraet_anlegen.sh"; fi\n'
                   'fi\nexit 0\n',
        # Vorgabe wie KORREKTURPLAN AP-54 Aufgabe 14; K11: eigene Ausgabe (fall/dmesg_aus), Fehlertext auf stderr
        # (fall/dmesg_fehler) und Exit-Kode (fall/rc_dmesg)
        'dmesg': 'if [ -f "$C/fall/dmesg_aus" ]; then cat "$C/fall/dmesg_aus"; '
                 "else echo 'ad9361_dig_tune: Tuning TX FAILED!'; fi\n"
                 'if [ -f "$C/fall/dmesg_fehler" ]; then cat "$C/fall/dmesg_fehler" >&2; fi\n'
                 'RC=0; [ -f "$C/fall/rc_dmesg" ] && read -r RC < "$C/fall/rc_dmesg"\nexit "$RC"\n',
        'hnapctl': 'while [ $# -gt 0 ]; do case "$1" in -d) shift 2 ;; --force) shift ;; *) break ;; esac; done\n'
                   'BEF=${1:-}; K=$BEF; [ "$BEF" = rf ] && K="rf_${2:-}"\n'
                   'ST=""; read -r ST < "$W/sys/class/fpga_manager/fpga0/state"\n'
                   'if [ "$ST" != operating ]; then echo "hnapctl-Attrappe: state $ST" >&2; exit 3; fi\n'
                   'if [ -f "$C/fall/aktion_hnapctl_$K.sh" ]; then . "$C/fall/aktion_hnapctl_$K.sh"; fi\n'
                   'case "$BEF" in\n'
                   'rd) ID=0x484e4150; [ -f "$C/fall/id_$L" ] && read -r ID < "$C/fall/id_$L"; echo "$ID" ;;\n'
                   "adi-dump) echo '0x0040 = 0x00000000 (Attrappe)' ;;\n"
                   "adi-setup) echo 'adi-setup (Attrappe)' ;;\n"
                   "gesund) echo 'gesund (Attrappe)' ;;\n"
                   'esac\n'
                   'RC=0; [ -f "$C/fall/rc_hnapctl_$K" ] && read -r RC < "$C/fall/rc_hnapctl_$K"\nexit "$RC"\n',
    }
    for n in ATTRAPPEN:
        schreibe(os.path.join(C, 'bin', n), attrappe_kopf(C, n) + rumpf[n], 0o755)
    anlegen = ['d="$W/sys/bus/iio/devices/iio:device1"', 'mkdir -p "$d"']
    for a, v in IIO_ATTRIBUTE.items():
        anlegen.append('printf %%s %s > "$d/%s"' % (sh_zk(v), a))
    anlegen.append('if [ -f "$C/fall/nach_anlegen.sh" ]; then . "$C/fall/nach_anlegen.sh"; fi')
    schreibe(os.path.join(C, 'geraet_anlegen.sh'), '\n'.join(anlegen) + '\n')


def baue_fall(name, f):
    """Fall unter build/<name>: C/w (nachgebildeter Baum, KORREKTURPLAN AP-54 Aufgabe 14), C/bin (Attrappen),
    C/fall (Fallsteuerung), C/zustand (Zaehler der Attrappen), C/aufrufe.txt (Aufrufprotokoll), C/strace.log"""
    C = os.path.join(B, name)
    if os.path.exists(C):
        shutil.rmtree(C)
    W = os.path.join(C, 'w')
    os.makedirs(os.path.join(C, 'zustand'))
    os.makedirs(os.path.join(C, 'fall'))
    schreibe(os.path.join(C, 'aufrufe.txt'), '')
    fp = os.path.join(W, 'sys/class/fpga_manager/fpga0')
    schreibe(fp + '/state', f.get('state0', 'operating') + '\n')
    schreibe(fp + '/flags', '')
    schreibe(fp + '/firmware', '')
    schreibe(os.path.join(W, 'sys/bus/iio/devices/iio:device0/name'), 'fremd\n')    # anderes IIO-Geraet
    if f.get('vorab', True):
        for a, v in IIO_ATTRIBUTE.items():
            schreibe(os.path.join(W, IIO_REL, a), v)
    schreibe(os.path.join(W, 'sys/bus/spi/devices/spi0.0/driver_override'), '')
    schreibe(os.path.join(W, 'sys/bus/spi/drivers/spidev/unbind'), '')
    schreibe(os.path.join(W, 'sys/bus/spi/drivers/ad9361/bind'), '')
    schreibe(os.path.join(W, 'sys/class/gpio/export'), '')
    if f.get('gpio_da', True):
        for g in (1011, 1012, 1013):
            schreibe(os.path.join(W, 'sys/class/gpio/gpio%d/direction' % g), 'in\n')
            schreibe(os.path.join(W, 'sys/class/gpio/gpio%d/value' % g), '0\n')
    schreibe(os.path.join(W, 'lib/firmware', f.get('bit_datei', BIT_VORGABE)), b'\x00' * 64)
    schreibe(os.path.join(W, 'root', 'AD9361_256kSPS.ftr'), open(FTR_QUELLE, 'rb').read())
    schreibe(os.path.join(W, 'root/kernel_modules32/ad9361_drv.ko'), b'')
    schreibe(os.path.join(W, 'dev/mem'), b'')
    schreibe(os.path.join(W, 'proc/uptime'), '100.00 50.00\n')
    attrappen(C)
    for n, inhalt in f.get('fall', {}).items():
        schreibe(os.path.join(C, 'fall', n), inhalt)
    vorb = list(f.get('vorbereitung', []))
    if f.get('fifo'):
        vorb.append(('fifo', f['fifo'][0]))
    if f.get('treiber'):
        # K2T: die Attribute mit eigenem Rueckleseformat sind FIFOs der Treiber-Attrappe; ist das Geraet noch nicht
        # da, ersetzt die udevadm-Attrappe sie nach dem Anlegen (geraet_anlegen.sh -> fall/nach_anlegen.sh)
        if f.get('vorab', True):
            vorb += [('fifo', 'IIO/' + a) for a in TREIBER_ARTEN]
        else:
            schreibe(os.path.join(C, 'fall', 'nach_anlegen.sh'),
                     ''.join('rm -f "$d/%s"; mkfifo "$d/%s"\n' % (a, a) for a in TREIBER_ARTEN))
    for akt in vorb:
        art, rel = akt[0], os.path.join(W, lang(akt[1]))
        if art == 'kopie':
            schreibe(os.path.join(W, akt[2]), open(rel, 'rb').read())
            continue
        if art in ('symlink', 'fifo', 'entfernen') and os.path.lexists(rel):
            os.remove(rel)
        if art == 'symlink':
            os.makedirs(os.path.dirname(rel), exist_ok=True)
            os.symlink(akt[2], rel)
        elif art == 'fifo':
            os.mkfifo(rel)
        elif art == 'chmod':
            os.chmod(rel, akt[2])
    return C


def fahre(name, f, skript=SKRIPT):
    """Einen Fall bauen und unter strace fahren; Rueckgabe dict mit rc, ausgabe, folge, protokoll, ..."""
    C = baue_fall(name, f)
    W = os.path.join(C, 'w')
    binv = os.path.join(C, 'bin')
    hnapctl_bin = f.get('hnapctl_bin') or binv
    env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'LC_ALL': 'C', 'HOME': C,
           'HNAP_WURZEL': W, 'HNAP_BIN': hnapctl_bin, 'HNAP_SCHLAF': os.path.join(binv, 'sleep'),
           'HNAP_INSMOD': os.path.join(binv, 'insmod'), 'HNAP_LSMOD': os.path.join(binv, 'lsmod'),
           'HNAP_UDEVADM': os.path.join(binv, 'udevadm'), 'HNAP_FUSER': os.path.join(binv, 'fuser'),
           'HNAP_DMESG': os.path.join(binv, 'dmesg')}
    if f.get('mem'):
        mem = os.path.join(C, 'mem.bin')
        baue_mem(mem, f['mem'])
        env['HNAP_MEM'] = mem
    env.update(f.get('env', {}))
    werkzeuge = {os.path.join(binv, n): n for n in ATTRAPPEN if n != 'hnapctl'}
    werkzeuge[os.path.join(hnapctl_bin, 'hnapctl')] = 'hnapctl'
    log = os.path.join(C, 'strace.log')
    helfer = None
    if f.get('fifo'):
        rel, antworten = f['fifo']
        helfer = subprocess.Popen([sys.executable, '-I', FIFO_HELFER, os.path.join(W, lang(rel)),
                                   os.path.join(C, 'fifo_protokoll.txt')] + antworten,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    treiber = None
    if f.get('treiber'):
        schreibe(os.path.join(C, 'treiber_protokoll.txt'), '')
        treiber = subprocess.Popen([sys.executable, '-I', TREIBER_ATTRAPPE, os.path.join(W, IIO_REL.rstrip('/')),
                                    os.path.join(C, 'treiber_protokoll.txt')] +
                                   ['%s=%s' % (a, art) for a, art in TREIBER_ARTEN.items()],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    cmd = ([STRACE, '-f', '-qq', '-e', 'trace=' + TRACE, '-s', '65536', '-o', log] +
           SHELLS[f['shell']] + [skript] + f['args'])
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=C, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, start_new_session=True)
    try:
        aus, _ = p.communicate(timeout=f.get('timeout', 120))
        rc = p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        aus, _ = p.communicate()
        rc = 'timeout'
    for h in (helfer, treiber):
        if h:
            try:
                os.killpg(h.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            h.wait()
    dauer = time.time() - t0
    aus = aus.decode('utf-8', 'replace')
    folge, verboten, naufrufe, aussen = ereignisse(lies_strace(log), W, werkzeuge) if os.path.exists(log) else \
        ([], [], 0, [])
    if skript == SKRIPT:
        AUSSEN_JE_LAUF[name] = aussen
    proto = []
    for z in (lies(os.path.join(C, 'aufrufe.txt')) or '').splitlines():
        t = z.split('\t')
        proto.append(tuple(['B'] + [('W' + x[len(W):]) if x.startswith(W) else x for x in t]))
    lad = (lies(os.path.join(C, 'zustand', 'ladungen')) or '0').strip()
    return {'name': name, 'C': C, 'W': W, 'rc': rc, 'aus': aus, 'folge': folge, 'verboten': verboten,
            'proto': proto, 'ladungen': int(lad) if lad.isdigit() else -1, 'dauer': round(dauer, 2),
            'syscalls': naufrufe, 'shell': f['shell'], 'fifo_proto': lies(os.path.join(C, 'fifo_protokoll.txt')),
            'aussen': aussen, 'treiber_proto': lies(os.path.join(C, 'treiber_protokoll.txt'))}


def fahre_sicher(name, f, skript):
    try:
        return fahre(name, f, skript)
    except Exception as ex:                                      # ein kaputter Fall darf den Lauf nicht beenden
        C = os.path.join(B, name)
        return {'name': name, 'C': C, 'W': os.path.join(C, 'w'), 'rc': 'fehler', 'aus': repr(ex), 'folge': [],
                'verboten': [], 'proto': [], 'ladungen': -1, 'dauer': 0, 'syscalls': 0, 'shell': f.get('shell'),
                'fifo_proto': None, 'aussen': [], 'treiber_proto': None}


def parallel(aufgaben):
    """aufgaben: Liste (name, fall, skript) -> Liste Ergebnisse in derselben Reihenfolge, hoechstens PARALLEL Faelle
    gleichzeitig"""
    with cf.ThreadPoolExecutor(max_workers=PARALLEL) as ex:
        futs = [ex.submit(fahre_sicher, n, f, s) for (n, f, s) in aufgaben]
        return [fu.result() for fu in futs]


def aufraeumen(erg):
    """Fallverzeichnisse der Mutantenlaeufe (build/M<n>_...) nach der Auswertung loeschen"""
    for r in erg:
        if (os.path.isdir(r['C']) and os.path.dirname(r['C']) == B and
                re.match(r'^M\d+_', os.path.basename(r['C']))):
            shutil.rmtree(r['C'])


def shellfehler(aus):
    return [m for m in SHELLFEHLER if m in aus]


def erste_abweichung(ist, soll):
    for i, (a, b) in enumerate(zip(ist, soll)):
        if a != b:
            return {'index': i, 'ist': kurzfassung(a), 'soll': kurzfassung(b)}
    if len(ist) != len(soll):
        i = min(len(ist), len(soll))
        return {'index': i, 'ist': kurzfassung(ist[i]) if i < len(ist) else None,
                'soll': kurzfassung(soll[i]) if i < len(soll) else None, 'laenge_ist': len(ist), 'laenge_soll': len(soll)}
    return None


def kurzfassung(e):
    if e and e[0] == 'W' and e[2] and len(e[2]) > 40:
        return (e[0], e[1], e[2][:20] + '...(%d Zeichen)' % len(e[2]), e[3])
    return e


def befehle(folge, mit_hnapctl=True):
    return [e for e in folge if e[0] == 'B' and (mit_hnapctl or e[1] != 'hnapctl')]


def k3_pruefung(r, soll, mit_hnapctl=True):
    """K3: Aufrufprotokoll der Attrappen = erwartete Befehle; keine verbotenen execve"""
    erw = befehle(soll, mit_hnapctl)
    return r['proto'] == erw and not r['verboten'], {'protokoll': len(r['proto']), 'erwartet': len(erw),
                                                     'verboten': r['verboten'][:3],
                                                     'abw': erste_abweichung(r['proto'], erw)}


# ================================================================================================ HNAP_MEM
def regs_aus_header(pfad):
    txt = open(pfad).read()
    r = {m.group(1): int(m.group(2), 16) for m in re.finditer(r'#define HNAP_REG_(\w+)\s+0x([0-9A-Fa-f]+)u', txt)}
    base = int(re.search(r'#define HNAP_BASE\s+0x([0-9A-Fa-f]+)u', txt).group(1), 16)
    return base, r


HNAP_BASE, REGS = regs_aus_header(os.path.join(SW, 'hnap_regs.h'))
ADI_BASE = 0x79020000                                               # TV2 07:1955


def baue_mem(pfad, werte):
    """duenn besetzte 2-GiB-Datei (wie truncate -s 2G), werte: {physische Adresse: 32-bit-Wert}"""
    with open(pfad, 'wb') as fh:
        fh.truncate(2 * 1024 ** 3)
        for adr, v in werte.items():
            fh.seek(adr)
            fh.write(struct.pack('<I', v))


def lies_mem(pfad, adr):
    with open(pfad, 'rb') as fh:
        fh.seek(adr)
        return struct.unpack('<I', fh.read(4))[0]


def mem_gut(adc_status=0x5):
    # KORREKTURPLAN AP-54 Aufgabe 17: ID, STAT_LCLK_HZ 85899, STAT_STROBE 0x0404, STATUS Bit 0,
    # 0x7902005C = 0x5, 0x7902405C = 0x1 (TV2 07:1969, :1977)
    return {HNAP_BASE + REGS['ID']: 0x484E4150, HNAP_BASE + REGS['STAT_LCLK_HZ']: 85899,
            HNAP_BASE + REGS['STAT_STROBE']: 0x0404, HNAP_BASE + REGS['STATUS']: 0x1,
            ADI_BASE + 0x005C: adc_status, ADI_BASE + 0x405C: 0x1}


def adi_soll_aus_tv2():
    """Schreibwerte der ADI-Kernregister aus TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979 (Zeilen mit Schreibwert)"""
    zeilen = open(TV2_07).read().split('\n')[1966:1979]
    soll = []
    for z in zeilen:
        sp = [s.strip() for s in z.split('|')]
        if len(sp) < 5 or not sp[1].startswith('`0x'):
            continue
        off = int(sp[1].strip('`'), 16)
        wert = sp[4].strip('`').replace('_', '')
        if wert.startswith('0x'):
            soll.append((off, int(wert, 16)))
    return soll


# ================================================================================================ Faelle
def gut_args(p):
    a = ['start', '-r', p['rolle']]
    if p['vcxo'] is not None:
        a += ['--vcxo', str(p['vcxo'])]
    if p['dacsync']:
        a += ['--dac-sync']
    if p['tx1'] != TX1_VORGABE:
        a += ['-t', p['tx1']]
    if p['rx'] != RX_VORGABE:
        a += ['-g', p['rx']]
    return a


def k2_matrix():
    """48 Gutlaeufe: Shell x Rolle x vorab x --vcxo 141 x --dac-sync. In den --dac-sync-Laeufen zusaetzlich
    -t -45 -g 30 (Endzustand TX1 = -t-Wert)."""
    faelle = []
    for sh_ in SHELLS:
        for rolle in ('bs', 'ue'):
            for vorab in (True, False):
                for vcxo in (VCXO_WERT, None):
                    for ds in (True, False):
                        p = parameter(rolle=rolle, vorab=vorab, vcxo=vcxo, dacsync=ds,
                                      tx1='-45' if ds else TX1_VORGABE, rx='30' if ds else RX_VORGABE)
                        n = 'k2_%s_%s_%s_%s_%s' % (sh_, rolle, 'vorab' if vorab else 'binden',
                                                   'vcxo' if vcxo else 'ohnevcxo', 'dacsync' if ds else 'ohnesync')
                        faelle.append((n, p, {'shell': sh_, 'vorab': vorab, 'args': gut_args(p)}))
    return faelle


def k2_zusatz():
    """Zusatzvarianten: Modul schon geladen; alle Optionen ausdruecklich; Rate liest 2047999 (FIFO, K9 M5)"""
    faelle = []
    for sh_ in SHELLS:
        p = parameter(vorab=False, modul_geladen=True)
        faelle.append(('k2z_%s_modul_geladen' % sh_, p,
                       {'shell': sh_, 'vorab': False, 'args': gut_args(p),
                        'fall': {'lsmod_aus': 'ad9361_drv            155648  0\n'}}))
        p = parameter(rolle='ue', bit='andere.bit.bin', dl='439712500', ul='434912500', rx='-1', tx1='0',
                      dev='/dev/uio0', vcxo=0)
        # -f zeigt auf eine Kopie; die Vorgabedatei fehlt, damit ein uebergangenes -f mit Abbruch 4 auffiele
        faelle.append(('k2z_%s_alle_optionen' % sh_, p,
                       {'shell': sh_, 'vorab': True, 'bit_datei': 'andere.bit.bin',
                        'vorbereitung': [('kopie', 'root/AD9361_256kSPS.ftr', 'root/x/anderes.ftr'),
                                         ('entfernen', 'root/AD9361_256kSPS.ftr')],
                        'args': ['start', '-r', 'ue', '-b', 'andere.bit.bin', '-f', None, '--dl-lo', '439712500',
                                 '--ul-lo', '434912500', '-g', '-1', '-t', '0', '--vcxo', '0', '-d', '/dev/uio0']}))
        p = parameter(rolle='bs')
        faelle.append(('k2z_%s_rate_liest_2047999' % sh_, p,
                       {'shell': sh_, 'vorab': True, 'args': gut_args(p),
                        'fifo': ('IIO/in_voltage_sampling_frequency', ['2047999', '2047999'])}))
        # Nachschaerfung (Abnahme X16): Schreiben nach ad9361/bind scheitert -> nur Meldung, weiter, Exit 0. Am Geraet
        # ist das nach insmod der Normalfall (F12: 'echo: write error: No such device', EK board_protokoll.txt:774-776;
        # g64 board_protokoll.txt:5575-5576; tetra_hochlauf.sh:154-158). /dev/full: open gelingt, write scheitert
        # (Mechanismus wie ENODEV); 0444: schon open scheitert.
        p = parameter(vorab=False, bind='devfull')
        faelle.append(('k2z_%s_bind_scheitert_write' % sh_, p,
                       {'shell': sh_, 'vorab': False, 'args': gut_args(p),
                        'vorbereitung': [('symlink', 'sys/bus/spi/drivers/ad9361/bind', '/dev/full')]}))
        p = parameter(rolle='ue', vorab=False, bind='eacces', vcxo=VCXO_WERT)
        faelle.append(('k2z_%s_bind_scheitert_open' % sh_, p,
                       {'shell': sh_, 'vorab': False, 'args': gut_args(p),
                        'vorbereitung': [('chmod', 'sys/bus/spi/drivers/ad9361/bind', 0o444)]}))
    return faelle


def setze_ftr_pfad(name, f):
    """-f im Fall 'alle_optionen' zeigt auf die FTR-Datei im nachgebildeten Baum"""
    if None in f.get('args', []):
        C = os.path.join(B, name)
        f['args'] = [os.path.join(C, 'w', 'root', 'x', 'anderes.ftr') if a is None else a for a in f['args']]
    return f


H4_ATTR = ['in_out_voltage_filter_fir_en', 'in_voltage_sampling_frequency', 'out_altvoltage0_RX_LO_frequency',
           'out_altvoltage1_TX_LO_frequency', 'in_voltage0_gain_control_mode', 'in_voltage0_hardwaregain',
           'in_voltage_rf_bandwidth', 'out_voltage_rf_bandwidth', 'ensm_mode', 'calib_mode']
TX_ATTR = ['out_voltage0_hardwaregain', 'out_voltage1_hardwaregain']


def k5_faelle():
    """Abbruchfaelle: (id, kode, fall-dict ohne shell, erwartete Folge)"""
    F = []
    gut = parameter()                      # bs, vorab, ohne vcxo
    gut_b = parameter(vorab=False)         # bs, Treiber wird gebunden

    def fall(i, kode, folge, **f):
        f.setdefault('vorab', True)
        F.append((i, kode, f, folge))

    # --- 2: Aufruf
    fall('2_unbekannte_option', 2, abbruch_soll(gut, None), args=['start', '-r', 'bs', '--twice'])
    fall('2_unbekannte_option_ohne_geraet', 2, abbruch_soll(gut, None, geraet=False), vorab=False,
         args=['start', '-r', 'bs', '--no-start'])
    fall('2_fehlendes_r', 2, abbruch_soll(gut, None), args=['start'])
    fall('2_fehlender_befehl', 2, abbruch_soll(gut, None), args=[])
    fall('2_fehlender_befehl_ohne_geraet', 2, abbruch_soll(gut, None, geraet=False), vorab=False, args=[])
    fall('2_unbekannter_befehl', 2, abbruch_soll(gut, None), args=['los', '-r', 'bs'])
    fall('2_option_ohne_wert', 2, abbruch_soll(gut, None), args=['start', '-r', 'bs', '-t'])
    # --- 3: Laden (I10: flags; firmware; state; ID), je bei Laden #1 und #2
    fall('3_flags_devfull_laden1', 3, abbruch_soll(gut_b, ('H1', 'flags'), ('W', 'fpga0/flags', '0\n', False),
                                                   geraet=False),
         vorab=False, args=['start', '-r', 'bs'], vorbereitung=[('symlink', 'fpga0/flags', '/dev/full')])
    fall('3_flags_devfull_laden2', 3, abbruch_soll(gut_b, ('H5', 'flags'), ('W', 'fpga0/flags', '0\n', False)),
         vorab=False, args=['start', '-r', 'bs'],
         fall={'aktion_laden_1.sh': 'ln -sf /dev/full "$W/sys/class/fpga_manager/fpga0/flags"\n'})
    fall('3_firmware_devfull_laden1', 3,
         abbruch_soll(gut, ('H1', 'firmware'), ('W', 'fpga0/firmware', BIT_VORGABE + '\n', False)),
         args=['start', '-r', 'bs'], vorbereitung=[('symlink', 'fpga0/firmware', '/dev/full')])
    fall('3_firmware_devfull_laden2', 3,
         abbruch_soll(gut, ('H5', 'firmware'), ('W', 'fpga0/firmware', BIT_VORGABE + '\n', False)),
         args=['start', '-r', 'bs'],
         fall={'aktion_laden_1.sh': 'ln -sf /dev/full "$W/sys/class/fpga_manager/fpga0/firmware"\n'})
    fall('3_state_nicht_operating_laden1', 3, abbruch_soll(gut_b, ('H1', 'state'), geraet=False), vorab=False,
         args=['start', '-r', 'bs'], fall={'state_1': 'unknown\n'})
    fall('3_state_nicht_operating_laden2', 3, abbruch_soll(gut_b, ('H5', 'state')), vorab=False,
         args=['start', '-r', 'bs'], fall={'state_2': 'unknown\n'})
    fall('3_falsche_id_laden1', 3, abbruch_soll(gut, ('H1', 'id')), args=['start', '-r', 'bs'],
         fall={'id_1': '0x54455432\n'})
    fall('3_falsche_id_laden2', 3, abbruch_soll(gut, ('H5', 'id')), args=['start', '-r', 'bs'],
         fall={'id_2': '0x00000000\n'})
    # --- 4: Wertebereich, Dateien
    for i, a in (('g_74', ['-g', '74']), ('t_1', ['-t', '1']), ('t_m90', ['-t', '-90']),
                 ('vcxo_256', ['--vcxo', '256']), ('vcxo_abc', ['--vcxo', 'abc']), ('g_abc', ['-g', 'abc']),
                 ('dl_lo_ziffern', ['--dl-lo', '4397e5']), ('ul_lo_fuehrende_null', ['--ul-lo', '0434900000']),
                 ('d_ungueltig', ['-d', '/dev/mem']), ('g_leer', ['-g', '']), ('vcxo_leer', ['--vcxo', ''])):
        fall('4_' + i, 4, abbruch_soll(gut, None), args=['start', '-r', 'bs'] + a)
    fall('4_bitstrom_fehlt', 4, abbruch_soll(gut, None), args=['start', '-r', 'bs', '-b', 'fehlt.bit.bin'])
    fall('4_ftr_fehlt', 4, abbruch_soll(gut, None), args=['start', '-r', 'bs'],
         vorbereitung=[('entfernen', 'root/AD9361_256kSPS.ftr')])
    fall('4_hnapctl_fehlt', 4, abbruch_soll(gut, None), args=['start', '-r', 'bs'],
         env_hnap_bin_leer=True)
    # --- 5: insmod
    fall('5_insmod_exit1', 5, abbruch_soll(gut_b, ('H2', 'insmod'), geraet=False), vorab=False,
         args=['start', '-r', 'bs'], fall={'rc_insmod': '1\n'})
    # --- 6: kein Geraet
    fall('6_kein_geraet_nach_binden', 6, abbruch_soll(gut_b, ('H2', 'settle2'), geraet=False), vorab=False,
         args=['start', '-r', 'bs'], fall={'udev_kein_geraet': ''})
    fall('6_geraet_nach_laden2_weg', 6, abbruch_soll(gut, ('H5', 'id'), geraet=False), args=['start', '-r', 'bs'],
         fall={'aktion_laden_2.sh': 'mv "$W/sys/bus/iio/devices/iio:device1" "$C/zustand/iio_entfernt"\n'})
    # Nachschaerfung (Abnahme X16): Bind scheitert UND kein Geraet -> 6; Erfolg zaehlt nur an ad9361-phy
    fall('6_bind_scheitert_kein_geraet', 6,
         abbruch_soll(parameter(vorab=False, bind='devfull'), ('H2', 'settle2'), geraet=False), vorab=False,
         args=['start', '-r', 'bs'], fall={'udev_kein_geraet': ''},
         vorbereitung=[('symlink', 'sys/bus/spi/drivers/ad9361/bind', '/dev/full')])
    # --- 7: Ruecklese-Abweichung je setze-Attribut in H3 (2), H4 (10), H6 (12), H10 (2)
    for a in TX_ATTR:
        fall('7_h3_%s' % a, 7, abbruch_soll(gut, ('H3', 'R', a)), args=['start', '-r', 'bs'],
             vorbereitung=[('symlink', 'IIO/' + a, '/dev/null')])
    for a in H4_ATTR:
        fall('7_h4_%s' % a, 7, abbruch_soll(gut, ('H4', 'R', a)), args=['start', '-r', 'bs'],
             vorbereitung=[('symlink', 'IIO/' + a, '/dev/null')])
    for a in TX_ATTR + H4_ATTR:
        fall('7_h6_%s' % a, 7, abbruch_soll(gut, ('H6', 'R', a)), args=['start', '-r', 'bs'],
             fall={'aktion_laden_2.sh': 'ln -sf /dev/null "$W/sys/bus/iio/devices/iio:device1/%s"\n' % a})
    for a in TX_ATTR:
        fall('7_h10_%s' % a, 7, abbruch_soll(gut, ('H10', 'R', a)), args=['start', '-r', 'bs'],
             fall={'aktion_hnapctl_gesund.sh': 'ln -sf /dev/null "$W/sys/bus/iio/devices/iio:device1/%s"\n' % a})
    fall('7_schreibfehler_rate', 7,
         abbruch_soll(gut, ('H4', 'W', 'in_voltage_sampling_frequency'),
                      ('W', 'IIO/in_voltage_sampling_frequency', RATE + '\n', False)),
         args=['start', '-r', 'bs'], vorbereitung=[('symlink', 'IIO/in_voltage_sampling_frequency', '/dev/full')])
    fall('7_fir_schreibfehler', 7,
         abbruch_soll(gut, ('H4', 'W', 'filter_fir_config'), ('W', 'IIO/filter_fir_config', FTR_TEXT, False)),
         args=['start', '-r', 'bs'], vorbereitung=[('symlink', 'IIO/filter_fir_config', '/dev/full')])
    fall('7_adi_setup_exit1', 7, abbruch_soll(gut, ('H7', 'adi')), args=['start', '-r', 'bs'],
         fall={'rc_hnapctl_adi-setup': '1\n'})
    fall('7_rf_on_exit1', 7, abbruch_soll(gut, ('H10', 'rf')), args=['start', '-r', 'bs'],
         fall={'rc_hnapctl_rf_on': '1\n'})
    fall('7_rate_liest_abc', 7, abbruch_soll(gut, ('H4', 'R', 'in_voltage_sampling_frequency')),
         args=['start', '-r', 'bs'], fifo=('IIO/in_voltage_sampling_frequency', ['abc']))
    # --- 8: VCXO
    pv_ohne = parameter(vcxo=VCXO_WERT, gpio_da=False)
    pv_mit = parameter(vcxo=VCXO_WERT)
    fall('8_export_schreibgeschuetzt', 8,
         abbruch_soll(pv_ohne, ('H8', 'export', 1011), ('W', 'gpio/export', None, False)), gpio_da=False,
         args=['start', '-r', 'bs', '--vcxo', '141'], vorbereitung=[('chmod', 'gpio/export', 0o444)])
    fall('8_direction_nicht_schreibbar', 8,
         abbruch_soll(pv_mit, ('H8', 'dir', 1011), ('W', 'gpio/gpio1011/direction', 'out\n', False)),
         args=['start', '-r', 'bs', '--vcxo', '141'],
         vorbereitung=[('symlink', 'gpio/gpio1011/direction', '/dev/full')])
    fall('8_export_ohne_gpio_verzeichnis', 8,
         abbruch_soll(pv_ohne, ('H8', 'dir', 1011), ('W', 'gpio/gpio1011/direction', None, False)), gpio_da=False,
         args=['start', '-r', 'bs', '--vcxo', '141'])
    # --- 9: /dev/mem belegt
    fall('9_devmem_belegt_laden1', 9, abbruch_soll(gut, ('H1', 'fuser')), args=['start', '-r', 'bs'],
         fall={'fuser_1': ' 1234\n'})
    fall('9_devmem_belegt_laden2', 9, abbruch_soll(gut, ('H5', 'fuser')), args=['start', '-r', 'bs'],
         fall={'fuser_2': ' 4321\n'})
    # --- 10: Gesundheitsgatter
    fall('10_gesund_exit1', 10, abbruch_soll(gut, ('H9', 'gesund')), args=['start', '-r', 'bs'],
         fall={'rc_hnapctl_gesund': '1\n'})
    return F


def nach_fehlerpunkt_nur_stumm(folge, n_vor):
    """K5: nach dem Fehlerpunkt (Index n_vor - 1) nur Schreibvorgaenge TX1/TX2 <- -89"""
    erlaubt = {('IIO/out_voltage0_hardwaregain', STUMM + '\n'), ('IIO/out_voltage1_hardwaregain', STUMM + '\n')}
    rest = [e for e in folge[n_vor:] if e[0] == 'W']
    return all((e[1], e[2]) in erlaubt for e in rest), rest


def k8_faelle():
    F = []

    def fall(i, folge, **f):
        f.setdefault('vorab', True)
        F.append((i, f, folge))
    fall('operating_id_gut', stopp_soll(True, True, True), args=['stopp'])
    fall('state_unknown', stopp_soll(True, False, False), args=['stopp'], state0='unknown')
    fall('state_fehlt_leer', stopp_soll(True, False, False), args=['stopp'], state0='')
    fall('id_falsch', stopp_soll(True, True, False), args=['stopp'], fall={'id_0': '0x54455432\n'})
    fall('ohne_geraet', stopp_soll(False, True, True), args=['stopp'], vorab=False)
    fall('d_uio0', stopp_soll(True, True, True, dev='/dev/uio0'), args=['stopp', '-d', '/dev/uio0'])
    fall('wr_ctrl_exit1', stopp_soll(True, True, True), args=['stopp'], fall={'rc_hnapctl_wr': '1\n'})
    return F


# ================================================================================================ Pruefgruppen
def pruefe_lauf_gut(r, p, soll):
    """K2-Bewertung eines Gutlaufs -> (ok, wert)"""
    W = r['W']
    rx_lo, tx_lo = (p['ul'], p['dl']) if p['rolle'] == 'bs' else (p['dl'], p['ul'])
    iio = os.path.join(W, IIO_REL)
    end = {'tx1': lies(iio + 'out_voltage0_hardwaregain'), 'tx2': lies(iio + 'out_voltage1_hardwaregain'),
           'rx_lo': lies(iio + 'out_altvoltage0_RX_LO_frequency'), 'tx_lo': lies(iio + 'out_altvoltage1_TX_LO_frequency'),
           'fir_gleich_ftr': lies(iio + 'filter_fir_config') == FTR_TEXT if not os.path.islink(
               iio + 'filter_fir_config') else None}
    lad_strace = sum(1 for e in r['folge'] if e[0] == 'W' and e[1] == 'fpga0/firmware' and e[2].strip() and e[3])
    abw = erste_abweichung(r['folge'], soll)
    bind_ok, bind_wert = bind_meldung_ok(r, p)
    ok = (r['rc'] == 0 and abw is None and end['tx1'] == p['tx1'] + '\n' and end['tx2'] == STUMM + '\n' and
          end['rx_lo'] == rx_lo + '\n' and end['tx_lo'] == tx_lo + '\n' and end['fir_gleich_ftr'] is True and
          r['ladungen'] == 2 and lad_strace == 2 and not shellfehler(r['aus']) and not r['aussen'] and bind_ok)
    return ok, {'rc': r['rc'], 'ereignisse': len(r['folge']), 'soll': len(soll), 'abw': abw,
                'tx1': (end['tx1'] or '').strip(), 'tx2': (end['tx2'] or '').strip(),
                'rx_lo': (end['rx_lo'] or '').strip(), 'tx_lo': (end['tx_lo'] or '').strip(),
                'fir_gleich_ftr': end['fir_gleich_ftr'], 'ladungen_attrappe': r['ladungen'],
                'ladungen_strace': lad_strace, 'shellfehler': shellfehler(r['aus']), 'aussen': r['aussen'][:2],
                'bind': bind_wert, 's': r['dauer']}


BIND_MELDUNG = 'hnap_up: H2: bind spi0.0 abgewiesen (F12: insmod bindet selbst)'   # wie tetra_hochlauf.sh:158


def bind_meldung_ok(r, p):
    """Bind gescheitert -> genau eine Meldung, danach 'gebunden'; Bind gelungen bzw. kein Binden -> keine Meldung"""
    zeilen = r['aus'].splitlines()
    n = zeilen.count(BIND_MELDUNG)
    gebunden = [z for z in zeilen if z.startswith('hnap_up: H2: gebunden, ')]
    if p['vorab']:
        return n == 0 and not gebunden, None
    if p['bind'] == 'ok':
        return n == 0 and len(gebunden) == 1, {'meldung': n, 'gebunden': len(gebunden)}
    return n == 1 and len(gebunden) == 1, {'meldung': n, 'gebunden': len(gebunden)}


def vcxo_dekodiert(folge):
    """K4: Rahmen aus den Schreibvorgaengen auf gpio1011 (CS), 1012 (CLK), 1013 (DIN) - unabhaengig von der
    Sollfolge: Pegel nachfuehren, bei jeder steigenden CLK-Flanke mit CS = 0 DIN abtasten"""
    cs = clk = din = None
    bits, rahmen, cs_vor, cs_nach, flanken_cs1 = [], [], [], [], 0
    for e in folge:
        if e[0] != 'W' or not e[1].startswith('gpio/gpio101') or not e[1].endswith('/value'):
            continue
        v = (e[2] or '').strip()
        g = e[1].split('/')[1]
        if g == 'gpio1011':
            if v == '0' and cs != '0':
                cs_vor.append(cs)
                bits = []
            if v == '1' and cs == '0':
                rahmen.append(bits)
                cs_nach.append('1')
            cs = v
        elif g == 'gpio1012':
            if v == '1' and clk == '0':
                if cs == '0':
                    bits.append(din)
                else:
                    flanken_cs1 += 1
            clk = v
        elif g == 'gpio1013':
            din = v
    werte = []
    for bl in rahmen:
        if len(bl) == 16 and all(b in ('0', '1') for b in bl):
            werte.append(int(''.join(bl), 2))       # erstes Bit = MSB
        else:
            werte.append(None)
    return {'rahmen': len(rahmen), 'flanken': [len(bl) for bl in rahmen], 'werte': werte, 'cs_vor': cs_vor,
            'cs_nach': cs_nach, 'cs_ende': cs, 'flanken_bei_cs1': flanken_cs1}


def k1_pruefer(text):
    """K1 Textpruefungen -> Liste der Befunde (leer = erfuellt). Wird an Gegenproben selbst geprueft."""
    bef = []
    for wort in ('iio_attr', 'devmem', '--twice', 'date'):
        if wort in text:
            bef.append('enthaelt %r' % wort)
    zeilen = text.replace('\\\n', ' ').split('\n')
    for n, z in enumerate(zeilen, 1):
        code = re.sub(r'(^|\s)#.*$', '', z)
        if re.search(r'cf_axi_adc', code) and re.search(r'bind', code):
            bef.append('Zeile %d: cf_axi_adc als Bind-Ziel' % n)
        if 'drivers/cf_axi_adc' in code:
            bef.append('Zeile %d: drivers/cf_axi_adc' % n)
        if 'unbind' in code and 'ad9361' in code:
            bef.append('Zeile %d: unbind auf ad9361' % n)
        if 'drivers/ad9361/unbind' in z:
            bef.append('Zeile %d: drivers/ad9361/unbind' % n)
        ohne_oder = code.replace('||', '  ')
        if '|' in ohne_oder:
            hinter = ohne_oder.split('|', 1)[1]
            for m in re.finditer(r'>>?\s*("?)([^\s;&|)]+)', hinter):
                ziel = m.group(2)
                if any(s in ziel for s in ('/sys', '$IIO', '${IIO', '$FPGA', '$GPIO', '$W', '${W')):
                    bef.append('Zeile %d: Umleitung nach %s hinter einer Pipeline' % (n, ziel))
    return bef


# ================================================================================================ Gruppen
def gruppe_k1(skript=SKRIPT, mitschreiben=True):
    text = open(skript).read()
    syn = {}
    for sh_, cmd in SHELLS.items():
        rc, o = sh(cmd + ['-n', skript])
        syn[sh_] = (rc, o.strip()[:80])
    erste = text.split('\n', 1)[0]
    bef = k1_pruefer(text)
    ok = all(v[0] == 0 for v in syn.values()) and erste == '#!/bin/sh' and not bef
    if mitschreiben:
        add('K1', 'syntax_dash_busybox_bash_erste_zeile', all(v[0] == 0 for v in syn.values()) and erste == '#!/bin/sh',
            {'-n': syn, 'erste_zeile': erste})
        add('K1', 'verbotene_textstellen', not bef, {'befunde': bef})
        # Gegenproben: der Pruefer erkennt jede Verbotsklasse und meldet nichts bei erlaubten Formen
        gp = {
            'iio_attr': 'iio_attr -c ad9361-phy x\n', 'devmem': 'busybox devmem 0x79020040 32 3\n',
            'twice': 'case $1 in --twice) ;; esac\n', 'date': 't=$(date +%s)\n',
            'cf_axi_adc_bind': 'echo 79020000.cf-ad9361-lpc > /sys/bus/platform/drivers/cf_axi_adc/bind\n',
            'unbind_ad9361': 'echo spi0.0 > /sys/bus/spi/drivers/ad9361/unbind\n',
            'pipe_iio': 'echo 1 | cat > "$IIO/ensm_mode"\n', 'pipe_sys': 'printf 0 | tee >/sys/class/x/y\n',
            'pipe_fpga': 'cat "$FTR" | cat > "$FPGA/firmware"\n',
        }
        erlaubt = {'oder_liste': 'echo 1 > "$IIO/a" || abbruch x y 7\n',
                   'pipe_ohne_umleitung': '$DMESG | grep -E x | tail -15\n',
                   'pipe_umleitung_devnull': 'a | b 2>/dev/null\n',
                   'spidev_unbind': 'echo spi0.0 > "$W/sys/bus/spi/drivers/spidev/unbind" 2>/dev/null\n',
                   'kommentar_iio': '# echo 1 | cat > "$IIO/x"\nx=1\n'}
        erkannt = {k: bool(k1_pruefer(v)) for k, v in gp.items()}
        still = {k: k1_pruefer(v) for k, v in erlaubt.items()}
        add('K1', 'gegenproben_pruefer', all(erkannt.values()) and not any(still.values()),
            {'erkannt': erkannt, 'falsch_gemeldet': {k: v for k, v in still.items() if v}})
    return ok


def gruppe_k6(skript=SKRIPT, mitschreiben=True):
    """pruefe im Bibliotheksmodus; dazu uhr (Dauer aus $W/proc/uptime)"""
    faelle = [  # (art, soll, ist, erwartete Rueckgabe)
        ('freq', '2048000', '2047999', 0), ('freq', '2048000', '2047900', 0), ('freq', '2048000', '2047899', 1),
        ('freq', '434900000', '434899998', 0), ('freq', '2048000', '', 1), ('freq', '2048000', '2048000 Hz', 1),
        ('dB', '-89', '-89.000000 dB', 0), ('dB', '-89', '-88.750000 dB', 1), ('text', 'fdd', 'fdd ', 1),
        # zusaetzlich (nicht im Plan): genaue Gleichheit, Gegenrichtung, fuehrende Null, sehr lange Zahl, zahl
        ('freq', '2048000', '2048100', 0), ('freq', '2048000', '2048101', 1), ('freq', '2048000', '02048000', 1),
        ('freq', '2048000', '99999999999999999999', 1), ('freq', '2048000', '-2048000', 1),
        ('zahl', '1703632', '1703632', 0), ('zahl', '1703632', '1703633', 1), ('text', 'fdd', 'fdd', 0),
        ('dB', '-60', '-60.000000 dB', 0), ('dB', '40', '40.000000 dB', 0), ('dB', '-89', '', 1),
    ]
    zeilen = ['. "$1"']
    for i, (a, s, ist, _e) in enumerate(faelle):
        zeilen.append('pruefe %s %s %s; echo "P%d=$?"' % (a, sh_zk(s), sh_zk(ist), i))
    # uhr: (Inhalt von uptime, erwartete Hundertstel)
    uhrfaelle = [('100.00 50.00\n', '10000'), ('0.05 1.00\n', '5'), ('12345.67 1.00\n', '1234567'),
                 ('abc\n', '?'), ('1x.00 1\n', '?'), ('100.0 50.00\n', '?'), ('', '?')]
    for i, (_u, _e) in enumerate(uhrfaelle):
        zeilen.append('W="$2/u%d"; uhr; echo "U%d=$_cs"' % (i, i))
    zeilen.append('echo WEITER')
    prog = '\n'.join(zeilen) + '\n'
    d = os.path.join(B, 'k6')
    os.makedirs(d, exist_ok=True)
    for i, (u, _e) in enumerate(uhrfaelle):
        if u:
            schreibe(os.path.join(d, 'u%d' % i, 'proc', 'uptime'), u)
    ergebnis, alles_ok = {}, True
    for sh_, cmd in SHELLS.items():
        env = {'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', 'HNAP_UP_BIBLIOTHEK': '1'}
        p = subprocess.run(cmd + ['-c', prog, 'k6', skript, d], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=60)
        werte = dict(re.findall(r'^(P\d+|U\d+)=(.*)$', p.stdout, re.M))
        falsch = []
        for i, (a, s, ist, e) in enumerate(faelle):
            if werte.get('P%d' % i) != str(e):
                falsch.append({'fall': (a, s, ist), 'soll': e, 'ist': werte.get('P%d' % i)})
        for i, (u, e) in enumerate(uhrfaelle):
            if werte.get('U%d' % i) != e:
                falsch.append({'uhr': u, 'soll': e, 'ist': werte.get('U%d' % i)})
        weiter = 'WEITER' in p.stdout
        ok = not falsch and weiter and p.returncode == 0 and not shellfehler(p.stdout)
        alles_ok = alles_ok and ok
        ergebnis[sh_] = {'ok': ok, 'falsch': falsch[:4], 'weiter': weiter, 'rc': p.returncode,
                         'shellfehler': shellfehler(p.stdout)}
        if mitschreiben:
            add('K6', 'pruefe_uhr_bibliothek_%s' % sh_, ok,
                {'faelle': len(faelle), 'uhr': len(uhrfaelle), 'falsch': falsch[:4], 'weiter': weiter,
                 'rc': p.returncode, 'shellfehler': shellfehler(p.stdout)})
    # Bibliotheksmodus fuehrt nichts aus: ohne Funktionsaufruf keine Ausgabe, kein Zugriff, Exit 0
    if mitschreiben:
        leer = {}
        for sh_, cmd in SHELLS.items():
            p = subprocess.run(cmd + ['-c', '. "$1"; echo ENDE', 'k6', skript], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=30,
                               env={'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', 'HNAP_UP_BIBLIOTHEK': '1',
                                    'HNAP_WURZEL': '/nicht/vorhanden'})
            leer[sh_] = (p.returncode, p.stdout.strip())
        add('K6', 'bibliotheksmodus_fuehrt_nichts_aus', all(v == (0, 'ENDE') for v in leer.values()), leer)
    return alles_ok, ergebnis


# ================================================================================ Nachschaerfung 2026-11-25
def vergleichsart_soll(rolle, rx, tx1):
    """Erwartete setze-Aufrufe (Schritt, Attribut, Sollwert, Vergleichsart) eines Gutlaufs. Arten nach
    tetra_hochlauf.sh:113-114 (zahl genau, freq +-100 Hz, dB ganzzahliger Anteil, text genau) und den TETRA-Aufrufen
    :167-168, :173-182, :236-237; die HNAP-Zusaetze nach KORREKTURPLAN AP-54 Aufgabe 8 (filter_fir_en 1 zahl,
    in_voltage0_hardwaregain RX dB). Der Treiber liefert hardwaregain als 'N.000000 dB' und die Frequenzen gerundet
    (EK board_protokoll.txt:777, :784, :829-832) - dort entscheidet die Art ueber Erfolg oder Abbruch 7."""
    rx_lo, tx_lo = (UL_VORGABE, DL_VORGABE) if rolle == 'bs' else (DL_VORGABE, UL_VORGABE)

    def tx(h):
        return [(h, 'out_voltage0_hardwaregain', STUMM, 'dB'), (h, 'out_voltage1_hardwaregain', STUMM, 'dB')]

    def konf(h):
        return [(h, 'in_out_voltage_filter_fir_en', '1', 'zahl'), (h, 'in_voltage_sampling_frequency', RATE, 'freq'),
                (h, 'out_altvoltage0_RX_LO_frequency', rx_lo, 'freq'),
                (h, 'out_altvoltage1_TX_LO_frequency', tx_lo, 'freq'),
                (h, 'in_voltage0_gain_control_mode', 'manual', 'text'), (h, 'in_voltage0_hardwaregain', rx, 'dB'),
                (h, 'in_voltage_rf_bandwidth', BW_RX, 'zahl'), (h, 'out_voltage_rf_bandwidth', BW_TX, 'zahl'),
                (h, 'ensm_mode', 'fdd', 'text'), (h, 'calib_mode', 'auto', 'text')]
    return (tx('H3') + konf('H4') + tx('H6') + konf('H6') +
            [('H10', 'out_voltage0_hardwaregain', tx1, 'dB'), ('H10', 'out_voltage1_hardwaregain', STUMM, 'dB')])


def gruppe_k6a(skript=SKRIPT, mitschreiben=True):
    """Vergleichsart je setze-Attribut: Bibliotheksmodus, setze durch eine Aufzeichnung ersetzt, lade/treiber/
    Messpunkte/vcxo leer, hnapctl ein Stummel mit Exit 0; dann 'start' wie am Board. Abnahme X6."""
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    d = os.path.join(B, tag + 'k6a')
    W = os.path.join(d, 'w')
    schreibe(os.path.join(W, 'lib/firmware', BIT_VORGABE), b'\x00' * 64)
    schreibe(os.path.join(W, 'root', 'AD9361_256kSPS.ftr'), FTR_TEXT)
    os.makedirs(os.path.join(W, 'iio'), exist_ok=True)
    schreibe(os.path.join(d, 'bin', 'hnapctl'), '#!/bin/sh\nexit 0\n', 0o755)
    prog = ('. "$1"; shift\n'
            'setze() { printf "SETZE|%s|%s|%s|%s\\n" "$4" "$1" "$2" "$3"; }\n'
            'lade() { :; }\ntreiber() { finde_iio; }\nfinde_iio() { IIO=$W/iio; return 0; }\n'
            'messpunkt_m2() { :; }\nmesspunkt_m3() { :; }\nmesspunkt_m2b() { :; }\nvcxo() { :; }\n'
            'start "$@"\n')
    alles_ok, fehl = True, []
    for sh_, cmd in SHELLS.items():
        for rolle, rx, tx1 in (('bs', '30', '-45'), ('ue', RX_VORGABE, TX1_VORGABE)):
            env = {'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', 'HNAP_UP_BIBLIOTHEK': '1', 'HNAP_WURZEL': W,
                   'HNAP_BIN': os.path.join(d, 'bin')}
            p = subprocess.run(cmd + ['-c', prog, 'k6a', skript, '-r', rolle, '-g', rx, '-t', tx1], env=env, cwd=d,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
            ist = [tuple(z.split('|')[1:]) for z in p.stdout.splitlines() if z.startswith('SETZE|')]
            soll = vergleichsart_soll(rolle, rx, tx1)
            abw = erste_abweichung(ist, soll)
            ok = p.returncode == 0 and abw is None and 'Hochlauf fertig' in p.stdout and not shellfehler(p.stdout)
            alles_ok = alles_ok and ok
            if not ok:
                fehl.append('%s_%s' % (rolle, sh_))       # Shell am Ende: je_shell in K9 zaehlt richtig
            if mitschreiben:
                add('K6', 'vergleichsart_je_attribut_%s_%s' % (sh_, rolle), ok,
                    {'rc': p.returncode, 'setze': len(ist), 'soll': len(soll), 'abw': abw,
                     'arten': sorted({(a, k) for _h, a, _s, k in ist})[:3]})
    return alles_ok, fehl


def gruppe_k6s(skript=SKRIPT, mitschreiben=True):
    """stumm ohne ad9361-phy unter strace: kein Schreibvorgang, weder unter $W noch sonstwo (Abnahme X17; K5 'ohne
    Geraet gibt es keinen Stumm-Schreibvorgang')"""
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    alles_ok, fehl = True, []
    for sh_, cmd in SHELLS.items():
        d = os.path.join(B, '%sk6s_%s' % (tag, sh_))
        W = os.path.join(d, 'w')
        schreibe(os.path.join(W, 'sys/bus/iio/devices/iio:device0/name'), 'fremd\n')
        log = os.path.join(d, 'strace.log')
        p = subprocess.run([STRACE, '-f', '-qq', '-e', 'trace=' + TRACE, '-s', '65536', '-o', log] + cmd +
                           ['-c', '. "$1"; stumm; echo "STUMM_RC=$?"', 'k6s', skript], cwd=d, timeout=60,
                           env={'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', 'HNAP_UP_BIBLIOTHEK': '1',
                                'HNAP_WURZEL': W}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        folge, verb, _n, aussen = ereignisse(lies_strace(log), W, {})
        ok = p.returncode == 0 and 'STUMM_RC=0' in p.stdout and not folge and not aussen and not verb
        alles_ok = alles_ok and ok
        if not ok:
            fehl.append(sh_)
        if mitschreiben:
            add('K6', 'stumm_ohne_geraet_kein_schreibvorgang_%s' % sh_, ok,
                {'rc': p.returncode, 'ausgabe': p.stdout.strip()[-120:], 'ereignisse': folge[:3], 'aussen': aussen[:2]})
    return alles_ok, fehl


def k2t_faelle():
    """K2T: 3 Shells x Rolle x (Treiber vorab | Binden mit scheiterndem Bind wie F12) x (Vorgaben | --vcxo 141
    --dac-sync -t -45 -g 30); die sechs Attribute aus TREIBER_ARTEN liefern das Treiberformat"""
    faelle = []
    for sh_ in SHELLS:
        for rolle in ('bs', 'ue'):
            for vorab in (True, False):
                for voll in (False, True):
                    p = parameter(rolle=rolle, vorab=vorab, bind='ok' if vorab else 'devfull',
                                  vcxo=VCXO_WERT if voll else None, dacsync=voll,
                                  tx1='-45' if voll else TX1_VORGABE, rx='30' if voll else RX_VORGABE)
                    f = {'shell': sh_, 'vorab': vorab, 'args': gut_args(p), 'treiber': True, 'timeout': 60}
                    if not vorab:
                        f['vorbereitung'] = [('symlink', 'sys/bus/spi/drivers/ad9361/bind', '/dev/full')]
                    n = 'k2t_%s_%s_%s_%s' % (sh_, rolle, 'vorab' if vorab else 'binden_f12',
                                             'voll' if voll else 'vorgaben')
                    faelle.append((n, p, f))
    return faelle


def pruefe_lauf_k2t(r, p, sm):
    """K2T-Bewertung. sm: Sollfolge mit Marken. Endzustand der FIFO-Attribute aus dem Protokoll der Treiber-Attrappe
    (ein FIFO laesst sich nicht nachlesen)."""
    soll = [e for _m, e in sm]
    abw = erste_abweichung(r['folge'], soll)
    w_ist = {a: [] for a in TREIBER_ARTEN}
    r_ist = {a: [] for a in TREIBER_ARTEN}
    for z in (r['treiber_proto'] or '').splitlines():
        t = z.split('\t')
        if t[0] == 'W' and len(t) == 4 and t[1] in w_ist:
            w_ist[t[1]].append(ast.literal_eval(t[2]).decode('latin-1'))
        elif t[0] == 'R' and len(t) == 3 and t[1] in r_ist:
            r_ist[t[1]].append(t[2])
    w_soll = {a: [e[2] for e in soll if e[0] == 'W' and e[1] == 'IIO/' + a] for a in TREIBER_ARTEN}
    r_soll = {a: [rueckleseform(TREIBER_ARTEN[a], v.encode()) for v in w_soll[a]] for a in TREIBER_ARTEN}
    treiber_ok = w_ist == w_soll and r_ist == r_soll and all(w_soll.values())
    # Meldung von setze: '<Schritt>: <Attribut> <- <Soll>  liest <Ist>  <Dauer> s'
    mz = re.findall(r'^hnap_up: (H\d+): (\S+) <- (\S+)  liest (.*?)  \S+ s$', r['aus'], re.M)
    gelesen = [x for x in mz if x[1] in TREIBER_ARTEN]
    gelesen_soll = [(m[0], m[2], e[2].strip(), rueckleseform(TREIBER_ARTEN[m[2]], e[2].encode()))
                    for m, e in sm if len(m) == 3 and m[1] == 'W' and m[2] in TREIBER_ARTEN]
    # wortgleich wie am Board: TX-Daempfung liest '-89.000000 dB' (EK board_protokoll.txt:777, :829; g64 :5577)
    stumm_wie_board = [x[3] for x in gelesen if x[1].startswith('out_voltage') and x[2] == STUMM]
    rx_lo, tx_lo = (p['ul'], p['dl']) if p['rolle'] == 'bs' else (p['dl'], p['ul'])
    ende = {a: (w_ist[a][-1] if w_ist[a] else None) for a in TREIBER_ARTEN}
    ende_ok = (ende['out_voltage0_hardwaregain'] == p['tx1'] + '\n' and ende['out_voltage1_hardwaregain'] == STUMM + '\n'
               and ende['out_altvoltage0_RX_LO_frequency'] == rx_lo + '\n' and
               ende['out_altvoltage1_TX_LO_frequency'] == tx_lo + '\n')
    fir = lies(os.path.join(r['W'], IIO_REL, 'filter_fir_config')) == FTR_TEXT
    lad_strace = sum(1 for e in r['folge'] if e[0] == 'W' and e[1] == 'fpga0/firmware' and e[2].strip() and e[3])
    bind_ok, bind_wert = bind_meldung_ok(r, p)
    # H3 TX1/TX2, H6 TX1/TX2, H10 TX2 -> 5 Ruecklesungen mit Soll -89
    ok = (r['rc'] == 0 and abw is None and treiber_ok and gelesen == gelesen_soll and len(stumm_wie_board) == 5 and
          set(stumm_wie_board) == {'-89.000000 dB'} and ende_ok and fir and r['ladungen'] == 2 and lad_strace == 2
          and bind_ok and not shellfehler(r['aus']) and not r['aussen'] and 'Hochlauf fertig' in r['aus'])
    return ok, {'rc': r['rc'], 'ereignisse': len(r['folge']), 'soll': len(soll), 'abw': abw,
                'treiber_w_r': {a[:14]: (len(w_ist[a]), len(r_ist[a])) for a in TREIBER_ARTEN},
                'treiber_ok': treiber_ok, 'gelesen': len(gelesen), 'gelesen_soll': len(gelesen_soll),
                'beispiele': sorted({x[3] for x in gelesen})[:6], 'ende_ok': ende_ok, 'fir_gleich_ftr': fir,
                'bind': bind_wert, 'abbruch': [z for z in r['aus'].splitlines() if 'ABBRUCH' in z][:1],
                'aussen': r['aussen'][:2], 's': r['dauer']}


def gruppe_k2t(skript=SKRIPT, mitschreiben=True):
    faelle = k2t_faelle()
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    erg = parallel([(tag + n, dict(f), skript) for n, _p, f in faelle])
    fehl = {'K2T': [], 'K3': []}
    for (n, p, _f), r in zip(faelle, erg):
        sm = sollfolge(p)
        ok, wert = pruefe_lauf_k2t(r, p, sm)
        ok3, wert3 = k3_pruefung(r, [e for _m, e in sm])
        if not ok:
            fehl['K2T'].append(n)
        if not ok3:
            fehl['K3'].append(n)
        if mitschreiben:
            add('K2T', n, ok, wert)
            add('K3', 'werkzeuge_' + n, ok3, wert3)
    if mitschreiben:
        add('K2T', 'zusammenfassung_treiberformat', not fehl['K2T'] and len(faelle) == 24,
            {'laeufe': len(faelle), 'fehlgeschlagen': fehl['K2T'][:5]})
    else:
        aufraeumen(erg)
    return fehl


# Messpunkte (K11). Filter nach docs/11:779 ('dmesg | grep -E ... | tail -15', M2) und docs/11:804 ('dmesg | tail -5',
# M3); KORREKTURPLAN AP-54 Aufgabe 9: nur lesen, nie ein Abbruchgrund.
M2_MUSTER = re.compile(r'ad9361|cf_axi|SAMPL|Tuning')
M2_ZEILEN, M3_ZEILEN = 15, 5
# dmesg nach dem Binden am Board (TV2/results/2026-10-15_erstkontakt/run_1/rohlog/board_protokoll.txt:797-810), dazu
# Pruefzeilen, die je genau ein Muster tragen, damit jedes Muster und die Zeilenzahl 15 wirksam werden
DMESG_ZEILEN = [
    '[   11.585776] macb e000b000.ethernet eth0: configuring for phy/rgmii-id link mode',
    '[   11.750665] Adding 102396k swap on /var/swap.  Priority:-2 extents:1 across:102396k SS',
    '[   15.793007] macb e000b000.ethernet eth0: Link is Up - 1Gbps/Full - flow control off',
    '[   18.404015] systemd-journald[993]: File /var/log/journal/9a314adf4f7b4c659ada5035385c9b39/user-1000.journal '
    'corrupted or uncleanly shut down, renaming and replacing.',
    '[  208.414809] fpga_manager fpga0: writing tetra_zynq_phy.bit.bin to Xilinx Zynq FPGA Manager',
    '[  532.882967] ad9361 spi0.0: ad9361_probe : enter (ad9361)',
    '[  533.123619] ad9361 spi0.0: ad9361_probe : AD936x Rev 0 successfully initialized',
    '[  533.581487] SAMPL CLK: 40000000 tuning: RX',
    '[  533.581497]   0:1:2:3:4:5:6:7:8:9:a:b:c:d:e:f:',
    '[  533.581568] 0:# # # # # # # # # # # # # # # # ',
    '[  533.581634] 1:# # # # # # # # # # # # # # # # ',
    '[  533.581706] ad9361 spi0.0: ad9361_dig_tune_delay: Tuning RX FAILED!',
    '[  533.582454] cf_axi_adc: probe of 79020000.cf-ad9361-lpc failed with error -5',
    '[  533.611433] cf_axi_dds 79024000.cf-ad9361-dds-core-lpc: Analog Devices CF_AXI_DDS_DDS MASTER (9.01.b) at '
    '0x79024000 mapped to 0xdf0461ae, probed DDS AD9361',
] + ['[  601.%06d] Pruefzeile %02d %s' % (i, i, m) for i, m in enumerate(
    ('(nur Muster ad9361)', 'ohne Muster', '(nur Muster cf_axi)', '(nur Muster SAMPL)', '(nur Muster Tuning)',
     'ohne Muster', '(nur Muster ad9361)', '(nur Muster Tuning)', '(nur Muster cf_axi)', '(nur Muster SAMPL)',
     '(nur Muster ad9361)', '(nur Muster Tuning)', 'ohne Muster', '(nur Muster cf_axi)', 'ohne Muster'), 1)]
DMESG_TEXT = '\n'.join(DMESG_ZEILEN) + '\n'
DMESG_FEHLER = 'dmesg: read kernel buffer failed: Operation not permitted'


def messpunkt_bloecke(aus):
    """{'M2': [...], 'M3_H4': [...], 'M3_H6': [...]}: je Kopfzeile die Zeilen bis zur naechsten 'hnap_up: '-Zeile"""
    zeilen = aus.splitlines()
    erg = {}
    for i, z in enumerate(zeilen):
        for kopf, key in (('hnap_up: M2: dmesg', 'M2'), ('hnap_up: M3 H4: dmesg', 'M3_H4'),
                          ('hnap_up: M3 H6: dmesg', 'M3_H6')):
            if z.startswith(kopf):
                blk = []
                for y in zeilen[i + 1:]:
                    if y.startswith('hnap_up: '):
                        break
                    blk.append(y)
                erg.setdefault(key, []).append(blk)
    return erg


def k11_faelle():
    """(name, p, fall, erwartete Bloecke, erwartete Kode-Meldungen)"""
    m2 = [z for z in DMESG_ZEILEN if M2_MUSTER.search(z)][-M2_ZEILEN:]
    m3 = DMESG_ZEILEN[-M3_ZEILEN:]
    normal = {'M2': [m2], 'M3_H4': [m3], 'M3_H6': [m3]}
    fehler = {'M2': [[DMESG_FEHLER]], 'M3_H4': [[DMESG_FEHLER]], 'M3_H6': [[DMESG_FEHLER]]}
    F = []
    for sh_ in SHELLS:
        p = parameter()
        F.append(('k11_%s_inhalt' % sh_, p, {'shell': sh_, 'vorab': True, 'args': gut_args(p),
                                             'fall': {'dmesg_aus': DMESG_TEXT}}, normal, []))
        F.append(('k11_%s_adi_dump_exit1' % sh_, p,
                  {'shell': sh_, 'vorab': True, 'args': gut_args(p),
                   'fall': {'dmesg_aus': DMESG_TEXT, 'rc_hnapctl_adi-dump': '1\n'}}, normal,
                  ['hnap_up: M2: hnapctl adi-dump Kode 1', 'hnap_up: M2b: hnapctl adi-dump Kode 1']))
        F.append(('k11_%s_dmesg_exit1' % sh_, p,
                  {'shell': sh_, 'vorab': True, 'args': gut_args(p),
                   'fall': {'dmesg_aus': '', 'dmesg_fehler': DMESG_FEHLER + '\n', 'rc_dmesg': '1\n'}}, fehler, []))
        pb = parameter(rolle='ue', vorab=False)
        F.append(('k11_%s_beide_exit_binden' % sh_, pb,
                  {'shell': sh_, 'vorab': False, 'args': gut_args(pb),
                   'fall': {'dmesg_aus': DMESG_TEXT, 'rc_dmesg': '1\n', 'rc_hnapctl_adi-dump': '3\n'}}, normal,
                  ['hnap_up: M2: hnapctl adi-dump Kode 3', 'hnap_up: M2b: hnapctl adi-dump Kode 3']))
    return F


def gruppe_k11(skript=SKRIPT, mitschreiben=True):
    faelle = k11_faelle()
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    erg = parallel([(tag + n, dict(f), skript) for n, _p, f, _b, _k in faelle])
    fehl = {'K11': [], 'K3': []}
    for (n, p, _f, bl_soll, kode), r in zip(faelle, erg):
        soll = [e for _m, e in sollfolge(p)]
        abw = erste_abweichung(r['folge'], soll)
        zeilen = r['aus'].splitlines()
        bl = messpunkt_bloecke(r['aus'])
        kode_ok = all(zeilen.count(k) == 1 for k in kode) and \
            sum(1 for z in zeilen if 'adi-dump Kode' in z) == len(kode)
        ok = (r['rc'] == 0 and abw is None and bl == bl_soll and kode_ok and
              not any('ABBRUCH' in z for z in zeilen) and 'Hochlauf fertig' in r['aus'] and
              not shellfehler(r['aus']) and not r['aussen'])
        ok3, wert3 = k3_pruefung(r, soll)
        if not ok:
            fehl['K11'].append(n)
        if not ok3:
            fehl['K3'].append(n)
        if mitschreiben:
            add('K11', n, ok, {'rc': r['rc'], 'abw': abw, 'bloecke_gleich': bl == bl_soll,
                               'm2_zeilen': [len(b) for b in bl.get('M2', [])],
                               'm3_zeilen': [len(b) for b in bl.get('M3_H4', []) + bl.get('M3_H6', [])],
                               'kode_meldungen': [z for z in zeilen if 'adi-dump Kode' in z],
                               'abbruch': [z for z in zeilen if 'ABBRUCH' in z][:1], 'aussen': r['aussen'][:2]})
            add('K3', 'werkzeuge_' + n, ok3, wert3)
    if not mitschreiben:
        aufraeumen(erg)
    return fehl


def gruppe_k2(skript=SKRIPT, mitschreiben=True, nur=None):
    """K2 (+K3, K4 auf denselben Laeufen). nur: Teilmenge 'matrix' | 'zusatz' | 'fifo' | 'bind' | 'vcxo' | 'binden'"""
    alle = []
    for n, p, f in k2_matrix():
        alle.append(('matrix', n, p, f))
    for n, p, f in k2_zusatz():
        alle.append(('fifo' if 'rate_liest' in n else 'bind' if 'bind_scheitert' in n else 'zusatz', n, p, f))
    if nur == 'vcxo':
        alle = [a for a in alle if a[0] == 'matrix' and a[2]['vcxo'] is not None]
    elif nur == 'binden':
        alle = [a for a in alle if a[0] == 'matrix' and not a[2]['vorab']]
    elif nur:
        alle = [a for a in alle if a[0] == nur]
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    aufg = []
    for art, n, p, f in alle:
        aufg.append((tag + n, setze_ftr_pfad(tag + n, dict(f)), skript))
    erg = parallel(aufg)
    fehl = {'K2': [], 'K3': [], 'K4': []}
    stat = {'laeufe': 0, 's': 0.0}
    erg = erg if erg is not None else []
    for (art, n, p, f), r in zip(alle, erg):
        soll = [e for _m, e in sollfolge(p)]
        ok, wert = pruefe_lauf_gut(r, p, soll)
        if art == 'fifo':
            fp = (r['fifo_proto'] or '').splitlines()
            wert['fifo_geschrieben'] = fp
            ok = ok and fp == [repr(b'2048000\n')] * 2
        ok3, wert3 = k3_pruefung(r, soll)
        stat['laeufe'] += 1
        stat['s'] += r['dauer']
        if not ok:
            fehl['K2'].append(n)
        if not ok3:
            fehl['K3'].append(n)
        k4 = None
        if p['vcxo'] is not None:
            k4 = vcxo_dekodiert(r['folge'])
            ok4 = (k4['rahmen'] == 1 and k4['flanken'] == [16] and k4['werte'] == [p['vcxo'] << 6] and
                   k4['cs_vor'] == ['1'] and k4['cs_nach'] == ['1'] and k4['cs_ende'] == '1')
            if not ok4:
                fehl['K4'].append(n)
        if mitschreiben:
            add('K2', n, ok, wert)
            add('K3', 'werkzeuge_' + n, ok3, wert3)
            if k4 is not None:
                add('K4', 'vcxo_' + n, ok4, dict(k4, soll=p['vcxo'] << 6))
    if not mitschreiben:
        aufraeumen(erg)
    return fehl, stat


def gruppe_k5(skript=SKRIPT, mitschreiben=True, nur=None):
    faelle = k5_faelle()
    if nur:
        faelle = [f for f in faelle if f[0] in nur]
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    aufg, meta = [], []
    for i, kode, f, folge in faelle:
        for sh_ in SHELLS:
            ff = dict(f, shell=sh_)
            if ff.pop('env_hnap_bin_leer', False):
                ff['hnapctl_bin'] = os.path.join(B, 'leer_bin')
                os.makedirs(ff['hnapctl_bin'], exist_ok=True)
            n = '%sk5_%s_%s' % (tag, i, sh_)
            aufg.append((n, ff, skript))
            meta.append((i, kode, sh_, folge))
    erg = parallel(aufg)
    fehl = {'K5': [], 'K3': []}
    for (i, kode, sh_, folge), r in zip(meta, erg):
        # Fehlerpunkt: Ende des Teils vor dem Stumm-Anhang
        stumm = stumm_soll()
        n_vor = len(folge) - (2 if folge[-2:] == stumm else 0)
        nur_stumm, rest = nach_fehlerpunkt_nur_stumm(r['folge'], n_vor)
        geraet_am_ende = folge[-2:] == stumm
        stumm_da = r['folge'][n_vor:] == stumm if geraet_am_ende else not any(e[0] == 'W' for e in r['folge'][n_vor:])
        abw = erste_abweichung(r['folge'], folge)
        # Nachschaerfung (Abnahme X17): "ohne Geraet kein Stumm-Schreibvorgang" gilt auch ausserhalb von $W
        ok = (r['rc'] == kode and abw is None and nur_stumm and stumm_da and not shellfehler(r['aus']) and
              not r['aussen'])
        ok3, wert3 = k3_pruefung(r, folge)
        if not ok:
            fehl['K5'].append('%s_%s' % (i, sh_))
        if not ok3:
            fehl['K3'].append('%s_%s' % (i, sh_))
        if mitschreiben:
            add('K5', '%s_%s' % (i, sh_), ok,
                {'rc': r['rc'], 'soll_rc': kode, 'ereignisse': len(r['folge']), 'soll': len(folge), 'abw': abw,
                 'nach_fehlerpunkt_nur_stumm': nur_stumm, 'stumm_geschrieben': stumm_da if geraet_am_ende else None,
                 'ohne_geraet_kein_stumm': (not any(e[0] == 'W' for e in r['folge'][n_vor:]) and not r['aussen'])
                 if not geraet_am_ende else None, 'aussen': r['aussen'][:2], 'shellfehler': shellfehler(r['aus']),
                 'abbruch': [z for z in r['aus'].splitlines() if 'ABBRUCH' in z][:1]})
            add('K3', 'werkzeuge_k5_%s_%s' % (i, sh_), ok3, wert3)
    if not mitschreiben:
        aufraeumen(erg)
    return fehl, len(meta)


def gruppe_k8(skript=SKRIPT, mitschreiben=True):
    tag = '' if skript == SKRIPT else os.path.basename(os.path.dirname(skript)) + '_'
    aufg, meta = [], []
    for i, f, folge in k8_faelle():
        for sh_ in SHELLS:
            aufg.append(('%sk8_%s_%s' % (tag, i, sh_), dict(f, shell=sh_), skript))
            meta.append((i, sh_, f, folge))
    erg = parallel(aufg)
    fehl = []
    for (i, sh_, f, folge), r in zip(meta, erg):
        iio = os.path.join(r['W'], IIO_REL)
        tx = (lies(iio + 'out_voltage0_hardwaregain'), lies(iio + 'out_voltage1_hardwaregain'))
        hn = [e[2:] for e in r['folge'] if e[0] == 'B' and e[1] == 'hnapctl']
        geraet = f.get('vorab', True)
        ok = (r['rc'] == 0 and r['folge'] == folge and (tx == (STUMM + '\n',) * 2 if geraet else True) and
              not shellfehler(r['aus']) and r['proto'] == befehle(folge) and not r['aussen'])
        if not ok:
            fehl.append('%s_%s' % (i, sh_))
        if mitschreiben:
            add('K8', 'stopp_%s_%s' % (i, sh_), ok,
                {'rc': r['rc'], 'hnapctl': [' '.join(x) for x in hn], 'tx1_tx2': [(x or '').strip() for x in tx],
                 'abw': erste_abweichung(r['folge'], folge), 'protokoll_gleich': r['proto'] == befehle(folge),
                 'aussen': r['aussen'][:2]})
    # stopp mit Aufruffehler: Exit 2, aber stumm
    if mitschreiben:
        for sh_ in SHELLS:
            r = fahre('%sk8_aufruffehler_%s' % (tag, sh_), {'shell': sh_, 'vorab': True,
                                                            'args': ['stopp', '-r', 'bs']}, skript)
            ok = r['rc'] == 2 and r['folge'] == stumm_soll() and not r['proto'] and not r['aussen']
            add('K8', 'stopp_aufruffehler_exit2_stumm_%s' % sh_, ok, {'rc': r['rc'], 'folge': r['folge'],
                                                                     'aussen': r['aussen'][:2]})
    return fehl


def baue_hnapctl_nativ():
    """hnapctl nativ wie sw/Makefile:64 (gcc -std=gnu11 -O2 -Wall -I sw -I sw/tools), nur in build/"""
    d = os.path.join(B, 'k7bin')
    os.makedirs(d, exist_ok=True)
    cmd = ['gcc', '-std=gnu11', '-O2', '-Wall', '-I' + SW, '-I' + os.path.join(SW, 'tools'), '-o',
           os.path.join(d, 'hnapctl'), os.path.join(SW, 'tools', 'hnapctl.c'),
           os.path.join(SW, 'tools', 'hnap_tools.c'), os.path.join(SW, 'pl_io_uio.c')]
    rc, o = sh(cmd)
    return d, rc, o


def gruppe_k7():
    d, rc, o = baue_hnapctl_nativ()
    add('K7', 'hnapctl_nativ_gebaut_wie_sw_makefile_64', rc == 0 and not o.strip(), {'rc': rc, 'ausgabe': o[:200]})
    if rc != 0:
        return
    # Schnittstelle: jeder in hnap_up.sh benutzte hnapctl-Unterbefehl steht im Usage-Text des echten Programms
    # (KORREKTURPLAN Schlusspruefung 9, hier vorweggenommen)
    u = subprocess.run([os.path.join(d, 'hnapctl')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    usage = set(re.findall(r'^  ([a-z][a-z-]*)', u.stdout, re.M))
    benutzt = set(re.findall(r'"\$BIN/hnapctl" -d "\$DEV" ([a-z][a-z-]*)', open(SKRIPT).read()))
    add('K7', 'hnapctl_unterbefehle_im_usage_text', u.returncode == 2 and benutzt and benutzt <= usage,
        {'rc_ohne_argumente': u.returncode, 'benutzt': sorted(benutzt), 'usage': sorted(usage),
         'fehlend': sorted(benutzt - usage)})
    adi_soll = adi_soll_aus_tv2()
    add('K7', 'adi_sollwerte_aus_tv2_07_1967_1979', len(adi_soll) == 11,
        {'zeilen': ['0x%04X<-0x%X' % x for x in adi_soll]})
    aufg, meta = [], []
    for sh_ in SHELLS:
        for rolle in ('bs', 'ue'):
            p = parameter(rolle=rolle, vorab=False)
            aufg.append(('k7_start_%s_%s' % (sh_, rolle),
                         {'shell': sh_, 'vorab': False, 'args': gut_args(p), 'hnapctl_bin': d, 'mem': mem_gut()},
                         SKRIPT))
            meta.append(('start', sh_, rolle, p))
        p = parameter(rolle='bs')
        aufg.append(('k7_gesund_0x4_%s' % sh_,
                     {'shell': sh_, 'vorab': True, 'args': gut_args(p), 'hnapctl_bin': d,
                      'mem': mem_gut(adc_status=0x4), 'timeout': 60}, SKRIPT))
        meta.append(('abbruch10', sh_, 'bs', p))
    erg = parallel(aufg)
    stopp_aufg, stopp_meta = [], []
    for (art, sh_, rolle, p), r in zip(meta, erg):
        mem = os.path.join(r['C'], 'mem.bin')
        iio = os.path.join(r['W'], IIO_REL)
        tx = [(lies(iio + a) or '').strip() for a in TX_ATTR]
        ctrl = lies_mem(mem, HNAP_BASE + REGS['CTRL'])
        if art == 'start':
            soll = [e for _m, e in sollfolge(p)]
            adi = {off: lies_mem(mem, ADI_BASE + off) for off, _v in adi_soll}
            adi_ok = all(adi[off] == v for off, v in adi_soll)
            ok_folge, wert = pruefe_lauf_gut(r, p, soll)
            ok3, wert3 = k3_pruefung(r, soll, mit_hnapctl=False)
            ok = r['rc'] == 0 and adi_ok and (ctrl & 1) == 1 and ok_folge and ok3
            add('K7', 'start_%s_%s_echtes_hnapctl' % (sh_, rolle), ok,
                {'rc': r['rc'], 'adi_gleich_tv2': adi_ok, 'adi': {'0x%04X' % k: '0x%X' % v for k, v in adi.items()},
                 'ctrl': '0x%08x' % ctrl, 'folge_gleich_soll': wert['abw'] is None, 'tx1_tx2': tx,
                 'ladungen': wert['ladungen_strace'], 'k3': ok3, 'adi_dump_zeilen':
                 len(re.findall(r'^0x[0-9a-f]{4} = 0x[0-9a-f]{8}$', r['aus'], re.M))})
            # stopp auf demselben Baum: Kopie des Falls weiterverwenden
            stopp_aufg.append((r, sh_, rolle))
        else:
            soll = abbruch_soll(p, ('H9', 'gesund'))
            ok = (r['rc'] == 10 and tx == [STUMM, STUMM] and r['folge'] == soll and (ctrl & 1) == 0 and
                  not shellfehler(r['aus']) and not r['aussen'])
            add('K7', 'adc_status_0x4_abbruch10_%s' % sh_, ok,
                {'rc': r['rc'], 'tx1_tx2': tx, 'ctrl': '0x%08x' % ctrl, 'folge_gleich_soll': r['folge'] == soll,
                 'gesund': [z for z in r['aus'].splitlines() if z.startswith('gesund')][:1], 's': r['dauer']})
    # stopp im selben nachgebildeten Baum mit derselben HNAP_MEM-Datei
    for r, sh_, rolle in stopp_aufg:
        C, W = r['C'], r['W']
        mem = os.path.join(C, 'mem.bin')
        ctrl_vorher = lies_mem(mem, HNAP_BASE + REGS['CTRL'])
        env = {'PATH': os.environ.get('PATH', ''), 'LC_ALL': 'C', 'HOME': C, 'HNAP_WURZEL': W, 'HNAP_BIN': d,
               'HNAP_MEM': mem}
        for n in ATTRAPPEN:
            if n != 'hnapctl':
                env['HNAP_' + {'sleep': 'SCHLAF'}.get(n, n.upper())] = os.path.join(C, 'bin', n)
        log = os.path.join(C, 'strace_stopp.log')
        p = subprocess.run([STRACE, '-f', '-qq', '-e', 'trace=' + TRACE, '-s', '65536', '-o', log] + SHELLS[sh_] +
                           [SKRIPT, 'stopp'], cwd=C, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=60)
        werkzeuge = {os.path.join(C, 'bin', n): n for n in ATTRAPPEN if n != 'hnapctl'}
        werkzeuge[os.path.join(d, 'hnapctl')] = 'hnapctl'
        folge, verb, _, aussen = ereignisse(lies_strace(log), W, werkzeuge)
        AUSSEN_JE_LAUF[os.path.basename(C) + '_stopp'] = aussen
        iio = os.path.join(W, IIO_REL)
        tx = [(lies(iio + a) or '').strip() for a in TX_ATTR]
        ctrl = lies_mem(mem, HNAP_BASE + REGS['CTRL'])
        soll = stopp_soll(True, True, True)
        ok = (p.returncode == 0 and tx == [STUMM, STUMM] and (ctrl_vorher & 1) == 1 and ctrl == 0 and folge == soll
              and not verb and not aussen)
        add('K7', 'stopp_%s_%s_echtes_hnapctl' % (sh_, rolle), ok,
            {'rc': p.returncode, 'tx1_tx2': tx, 'ctrl_vorher': '0x%08x' % ctrl_vorher, 'ctrl': '0x%08x' % ctrl,
             'folge_gleich_soll': folge == soll})


def gruppe_k10():
    bezug = {}
    for z in open(SHA_BEZUG):
        h, _, pfad = z.rstrip('\n').partition('  ')
        if pfad.startswith('./rtl/'):
            bezug[pfad[2:]] = h
    ist = {}
    for wurzel, _dirs, dateien in os.walk(os.path.join(FPGA, 'rtl')):
        for dn in dateien:
            pf = os.path.join(wurzel, dn)
            ist[os.path.relpath(pf, FPGA)] = hashlib.sha256(open(pf, 'rb').read()).hexdigest()
    abw = sorted(k for k in set(bezug) | set(ist) if bezug.get(k) != ist.get(k))
    add('K10', 'rtl_sha256_gleich_sha_quellen_nach', bool(bezug) and not abw,
        {'bezug': len(bezug), 'baum': len(ist), 'abweichend': abw[:5]})
    rc, o = sh(['sh', '-n', SKRIPT])
    add('K10', 'sh_n_hnap_up_sh_wie_run_ap50_123', rc == 0, {'rc': rc, 'ausgabe': o.strip()[:80]})


# ================================================================================================ Mutanten
MUTANTEN = [  # (id, Beschreibung, [(alt, neu)], zustaendige Pruefung)
    ('M1', 'ohne TX2-Daempfung in H3',
     [('    daempfe H3\n', '    setze out_voltage0_hardwaregain "$TX_STUMM" dB H3\n')], 'K2'),
    ('M2', 'ohne Laden #2', [('    lade H5\n', '')], 'K2'),
    ('M3', 'FIR nach der Rate',
     [('    setze in_voltage_sampling_frequency   "$RATE"      freq "$1"\n', ''),
      ('    cat "$FTR" > "$IIO/filter_fir_config" \\\n',
       '    setze in_voltage_sampling_frequency   "$RATE"      freq "$1"\n    cat "$FTR" > "$IIO/filter_fir_config" \\\n')],
     'K2'),
    ('M4', 'abbruch ohne stumm', [('    meldung "ABBRUCH $1: $2"\n    stumm\n', '    meldung "ABBRUCH $1: $2"\n')],
     'K5'),
    ('M5', 'exakte Frequenzpruefung', [('        [ "$_pr_ab" -le "$FREQ_TOLERANZ_HZ" ] ;;\n',
                                        '        [ "$3" = "$2" ] ;;\n')], 'K2-FIFO'),
    ('M6', 'pruefe ohne Ziffernpruefung',
     [('        case "$3" in ""|*[!0-9]*|0?*|????????????????*) return 1 ;; esac\n', '')], 'K6'),
    ('M7', 'Neubinden trotz vorhandenem ad9361-phy', [('    if finde_iio; then\n        meldung "H2:',
                                                       '    if false; then\n        meldung "H2:')], 'K2'),
    ('M8', 'VCXO-Bits LSB zuerst', [('for _vx_bit in 15 14 13 12 11 10 9 8 7 6 5 4 3 2 1 0; do',
                                     'for _vx_bit in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do')], 'K4'),
    ('M9', 'Rahmen ohne <<6', [('_vx_rahmen=$(( VCXO << 6 ))', '_vx_rahmen=$(( VCXO ))')], 'K4'),
    ('M10', 'Gesundheitsgatter uebersprungen',
     [('    "$BIN/hnapctl" -d "$DEV" gesund $GESUND || abbruch H9 "Gesundheitsgatter nicht erfuellt (Kode $?)" 10\n',
       '')], 'K2'),
    ('M11', 'TX1-Betriebspegel vor dem Gatter',
     [('    "$BIN/hnapctl" -d "$DEV" gesund $GESUND || abbruch H9',
       '    setze out_voltage0_hardwaregain "$TX1" dB H10\n    "$BIN/hnapctl" -d "$DEV" gesund $GESUND || abbruch H9'),
      ('    setze out_voltage0_hardwaregain "$TX1" dB H10\n    setze out_voltage1_hardwaregain "$TX_STUMM" dB H10\n',
       '    setze out_voltage1_hardwaregain "$TX_STUMM" dB H10\n')], 'K2'),
    ('M12', 'M2 vor daempfe', [('    daempfe H3\n    messpunkt_m2\n', '    messpunkt_m2\n    daempfe H3\n')], 'K2'),
    ('M13', 'ohne M2b', [('    messpunkt_m2b\n', '')], 'K2'),
    ('M14', 'lsmod ohne Werkzeugvariable', [("        $LSMOD | grep -q '^ad9361_drv '",
                                             "        lsmod | grep -q '^ad9361_drv '")], 'K3'),
    # Nachschaerfung 2026-11-25: die in der Abnahme ueberlebenden Mutanten (scratch/abnahme_ap54/mutanten.py X6, X7,
    # X15, X16, X17) und verwandte Aenderungen
    ('M15', 'daempfe mit Vergleichsart text statt dB (Abnahme X6)',
     [('    setze out_voltage0_hardwaregain "$TX_STUMM" dB "$1"\n    setze out_voltage1_hardwaregain "$TX_STUMM" dB "$1"\n',
       '    setze out_voltage0_hardwaregain "$TX_STUMM" text "$1"\n    setze out_voltage1_hardwaregain "$TX_STUMM" text "$1"\n')],
     'K2T'),
    ('M16', 'H10 TX1 mit Vergleichsart zahl statt dB',
     [('    setze out_voltage0_hardwaregain "$TX1" dB H10\n', '    setze out_voltage0_hardwaregain "$TX1" zahl H10\n')],
     'K2T'),
    ('M17', 'RX-Verstaerkung mit Vergleichsart text statt dB',
     [('    setze in_voltage0_hardwaregain        "$RXGAIN"    dB   "$1"\n',
       '    setze in_voltage0_hardwaregain        "$RXGAIN"    text "$1"\n')], 'K2T'),
    ('M18', 'Rate mit Vergleichsart zahl statt freq',
     [('    setze in_voltage_sampling_frequency   "$RATE"      freq "$1"\n',
       '    setze in_voltage_sampling_frequency   "$RATE"      zahl "$1"\n')], 'K2T'),
    ('M19', 'TX-LO mit Vergleichsart zahl statt freq',
     [('    setze out_altvoltage1_TX_LO_frequency "$TX_LO"     freq "$1"\n',
       '    setze out_altvoltage1_TX_LO_frequency "$TX_LO"     zahl "$1"\n')], 'K2T'),
    ('M20', 'bind-Fehler fuehrt zu Abbruch 6 (Abnahme X16)',
     [('            || meldung "H2: bind spi0.0 abgewiesen (F12: insmod bindet selbst)"',
       '            || abbruch H2 "bind spi0.0 abgewiesen" 6')], 'K2-BIND'),
    ('M21', 'M2 adi-dump-Fehler fuehrt zu Abbruch 7 (Abnahme X7)',
     [('|| meldung "M2: hnapctl adi-dump Kode $?"', '|| abbruch M2 "adi-dump" 7')], 'K11'),
    ('M22', 'M2b adi-dump-Fehler fuehrt zu Abbruch 7',
     [('|| meldung "M2b: hnapctl adi-dump Kode $?"', '|| abbruch M2b "adi-dump" 7')], 'K11'),
    ('M23', 'M2-grep-Muster ohne Tuning (Abnahme X15)',
     [("grep -E 'ad9361|cf_axi|SAMPL|Tuning' | tail -15", "grep -E 'ad9361|cf_axi|SAMPL' | tail -15")], 'K11'),
    ('M24', 'M2 mit tail -16 statt -15', [('| tail -15\n', '| tail -16\n')], 'K11'),
    ('M25', 'stumm ohne Pruefung auf ad9361-phy (Abnahme X17)',
     [('    finde_iio || return 0\n', '    finde_iio\n')], 'K5-AUSSEN'),
]


def baue_mutant(mid, ersetzungen):
    text = open(SKRIPT).read()
    vorkommen = []
    for alt, neu in ersetzungen:
        vorkommen.append(text.count(alt))
        if text.count(alt) == 1:
            text = text.replace(alt, neu)
    d = os.path.join(B, 'mut', mid)
    os.makedirs(d, exist_ok=True)
    pf = os.path.join(d, 'hnap_up.sh')
    schreibe(pf, text, 0o755)
    return pf, vorkommen


def gruppe_k9():
    ergebnisse = []
    for mid, besch, ers, zust in MUTANTEN:
        pf, vork = baue_mutant(mid, ers)
        syn = all(sh(cmd + ['-n', pf])[0] == 0 for cmd in SHELLS.values())
        einmal = all(v == 1 for v in vork)
        t0 = time.time()
        fehl = {}
        if einmal and syn:
            if zust == 'K2':
                f, _s = gruppe_k2(pf, mitschreiben=False, nur='matrix')
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K2-FIFO':
                f, _s = gruppe_k2(pf, mitschreiben=False, nur='fifo')
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K4':
                f, _s = gruppe_k2(pf, mitschreiben=False, nur='vcxo')
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K5':
                f, _n = gruppe_k5(pf, mitschreiben=False)
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K6':
                ok6, erg6 = gruppe_k6(pf, mitschreiben=False)
                if not ok6:
                    fehl['K6'] = [s for s, v in erg6.items() if not v['ok']]
                f, _n = gruppe_k5(pf, mitschreiben=False, nur={'7_rate_liest_abc'})
                fehl.update({k: v for k, v in f.items() if v})
            elif zust == 'K3':
                f, _s = gruppe_k2(pf, mitschreiben=False, nur='binden')
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K2T':
                # Treiberformat-Gutlaeufe und die Vergleichsart je Attribut im Bibliotheksmodus
                f = gruppe_k2t(pf, mitschreiben=False)
                fehl = {k: v for k, v in f.items() if v}
                ok6a, f6a = gruppe_k6a(pf, mitschreiben=False)
                if not ok6a:
                    fehl['K6'] = f6a
            elif zust == 'K2-BIND':
                f, _s = gruppe_k2(pf, mitschreiben=False, nur='bind')
                fehl = {k: v for k, v in f.items() if v}
                f, _n = gruppe_k5(pf, mitschreiben=False, nur={'6_bind_scheitert_kein_geraet'})
                fehl.update({('K5' if k == 'K5' else k + '_k5'): v for k, v in f.items() if v})
            elif zust == 'K11':
                f = gruppe_k11(pf, mitschreiben=False)
                fehl = {k: v for k, v in f.items() if v}
            elif zust == 'K5-AUSSEN':
                # alle Abbruchfaelle (die ohne Geraet sind zustaendig), stopp und stumm im Bibliotheksmodus
                f, _n = gruppe_k5(pf, mitschreiben=False)
                fehl = {k: v for k, v in f.items() if v}
                f8 = gruppe_k8(pf, mitschreiben=False)
                if f8:
                    fehl['K8'] = f8
                ok6s, f6s = gruppe_k6s(pf, mitschreiben=False)
                if not ok6s:
                    fehl['K6'] = f6s
        zust_key = {'K2-FIFO': 'K2', 'K2-BIND': 'K2', 'K5-AUSSEN': 'K5'}.get(zust, zust)
        erkannt = einmal and syn and bool(fehl.get(zust_key))
        if mid == 'M14':     # K3: ausdruecklich auch unter busybox sh erkannt
            bb = [n for n in fehl.get('K3', []) if '_busybox_' in n]
            erkannt = erkannt and bool(bb)
        if mid == 'M6':      # K6 und der Abbruchfall 'Rate liest abc'
            erkannt = erkannt and bool(fehl.get('K5'))
        if zust == 'K2T':    # Treiberformat und Vergleichsart je Attribut erkennen beide
            erkannt = erkannt and bool(fehl.get('K6'))
        if zust == 'K5-AUSSEN':   # ohne Geraet: K5, K8 und stumm im Bibliotheksmodus, je in allen drei Shells
            ohne = [n for n in fehl.get('K5', []) if 'ohne_geraet' in n or n.startswith(('3_flags_devfull_laden1',
                    '3_state_nicht_operating_laden1', '5_', '6_'))]
            erkannt = (erkannt and all(any(n.endswith('_' + s) for n in ohne) for s in SHELLS) and
                       bool(fehl.get('K8')) and sorted(fehl.get('K6', [])) == sorted(SHELLS))
        if zust == 'K11' or zust == 'K2-BIND':   # in allen drei Shells
            erkannt = erkannt and all(any(('_%s_' % s) in n for n in fehl.get(zust_key, [])) for s in SHELLS)
        for eintrag in os.listdir(B):            # Reste der Mutantenlaeufe (k6a, k6s) entfernen
            if eintrag.startswith(mid + '_') and os.path.isdir(os.path.join(B, eintrag)):
                shutil.rmtree(os.path.join(B, eintrag))
        ergebnisse.append((mid, erkannt))
        je_shell = {k: {sh_: sum(1 for n in v if ('_%s_' % sh_) in n or n.endswith('_' + sh_) or n == sh_)
                        for sh_ in SHELLS} for k, v in fehl.items()}
        add('K9', '%s_%s' % (mid, re.sub(r'[^a-z0-9]+', '_', besch.lower()).strip('_')), erkannt,
            {'ersetzung_einmal': vork, 'syntax_ok': syn, 'zustaendig': zust,
             'gescheitert': {k: (len(v), v[:2]) for k, v in fehl.items()}, 'je_shell': je_shell,
             's': round(time.time() - t0, 1)})
    return ergebnisse


# ================================================================================================ main
def main():
    if os.path.exists(B):
        shutil.rmtree(B)
    os.makedirs(B)
    add('K0', 'werkzeuge_vorhanden', all(shutil.which(x) for x in ('dash', 'busybox', 'bash', 'strace', 'gcc')),
        {x: shutil.which(x) for x in ('dash', 'busybox', 'bash', 'strace', 'gcc')})
    gruppe_k1()
    gruppe_k10()
    gruppe_k6()
    gruppe_k6a()
    gruppe_k6s()
    fehl2, stat2 = gruppe_k2()
    n_matrix = len(k2_matrix())
    # 48 Matrixlaeufe + 15 Zusatzlaeufe (je Shell: Modul geladen, alle Optionen, Rate 2047999, Bind scheitert beim
    # Schreiben, Bind scheitert beim Oeffnen)
    add('K2', 'zusammenfassung_48_gutlaeufe', not fehl2['K2'] and n_matrix == 48 and stat2['laeufe'] == n_matrix + 15,
        {'laeufe': stat2['laeufe'], 'davon_matrix': n_matrix, 'fehlgeschlagen': fehl2['K2'][:5],
         'mittlere_dauer_s': round(stat2['s'] / max(1, stat2['laeufe']), 2)})
    gruppe_k2t()
    fehl5, n5 = gruppe_k5()
    add('K5', 'zusammenfassung_abbruchfaelle', not fehl5['K5'],
        {'laeufe': n5, 'faelle': len(k5_faelle()), 'fehlgeschlagen': fehl5['K5'][:5]})
    fehl8 = gruppe_k8()
    gruppe_k7()
    gruppe_k11()
    # alle Laeufe des gelieferten Skripts: kein Schreib-openat ausserhalb von $W (am Board waere es ein echter
    # Schreibvorgang als root; Abnahme X17)
    mit = sorted(n for n, a in AUSSEN_JE_LAUF.items() if a)
    add('K5', 'kein_schreibzugriff_ausserhalb_w_alle_laeufe', bool(AUSSEN_JE_LAUF) and not mit,
        {'laeufe': len(AUSSEN_JE_LAUF), 'mit_zugriff': mit[:5],
         'beispiel': AUSSEN_JE_LAUF[mit[0]][:2] if mit else None})
    # K3 Mutant-Teil und K9
    erg9 = gruppe_k9()
    m14 = [e for m, e in erg9 if m == 'M14']
    add('K3', 'mutant_lsmod_ohne_variable_unter_busybox_erkannt', m14 == [True], {'M14': m14})
    nfail = sum(1 for c in CHECKS if not c[2])
    secs = int(time.time() - T0)
    proto = ['# tb/ap54 - Protokoll', '', 'Lauf: %s, Dauer %d s, Pruefungen %d, nicht erfuellt %d' %
             (time.strftime('%Y-%m-%d %H:%M:%S'), secs, len(CHECKS), nfail), '',
             '| K | Pruefung | Ergebnis | Messwert |', '|---|---|---|---|']
    for k, name, ok, wert in CHECKS:
        proto.append('| %s | %s | %s | %s |' % (k, name, 'PASS' if ok else 'FAIL',
                                               json.dumps(wert, ensure_ascii=False)[:400].replace('|', '/')))
    schreibe(os.path.join(B, 'protokoll.md'), '\n'.join(proto) + '\n')
    zus = {}
    for k, _n, ok, _w in CHECKS:
        z = zus.setdefault(k, [0, 0])
        z[0] += 1
        z[1] += 0 if ok else 1
    json.dump({'sekunden': secs, 'pruefungen': len(CHECKS), 'nicht_erfuellt': nfail,
               'je_kriterium': {k: {'pruefungen': v[0], 'nicht_erfuellt': v[1]} for k, v in sorted(zus.items())},
               'checks': [{'k': k, 'name': n, 'ok': ok, 'wert': w} for k, n, ok, w in CHECKS]},
              open(os.path.join(B, 'summary.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    for k, v in sorted(zus.items()):
        print('ZUSAMMENFASSUNG %-4s pruefungen=%d nicht_erfuellt=%d' % (k, v[0], v[1]))
    print('HNAP_TB_RESULT ap54 %s checks=%d failed=%d secs=%d' % ('PASS' if nfail == 0 else 'FAIL', len(CHECKS),
                                                                   nfail, secs))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
