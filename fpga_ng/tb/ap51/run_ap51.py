#!/usr/bin/env python3
"""run_ap51.py - Abnahme AP-51 (hnapctl: ADI-Kernregister, adi-dump, Gesundheitsgatter, rf mit Ruecklesen,
fpga0-/ID-Gatter, SLVERR-Schutz), aufgerufen von `make -C tb/ap51 all`.

Pruefgruppen nach KORREKTURPLAN.md "## AP-51" (Kriterien K1-K12):
  T1-T3  t_adi.c gegen ein Registermodell (Sollfolge aus TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979)
  T4     t_gesund.c an der Stub-pl_io mit virtueller Uhr
  T5     Kommandozeile: natives hnapctl (sw/Makefile:64) mit HNAP_MEM = duenn besetzte 2-GiB-Datei, HNAP_WURZEL;
         dazu (Nacharbeit nach der Abnahme) die Fehlerpfade von adi-setup im Programm: hnap_adi_open scheitert
         (UIO-Weg -d <Registerdatei>, HNAP_MEM fehlt) und Ruecklese-Abweichung (hnapctl mit -Wl,--wrap=
         hnap_adi_open, wrap_adi.c), die Vorgaben von gesund (hnapctl an der Stub-pl_io mit virtueller Uhr, Sollwerte
         aus TV2 tetra_bringup.c:54-55 und Basis sw/hnap_up.sh:128), --force bei state != operating, Wert von wr;
         Nachschaerfung 2026-11-25: leere/nur-Zeilenende/nicht lesbare state-Datei (Abnahme N2) und die
         Oeffnungsflags O_RDWR|O_SYNC samt Abbildungen am Systemaufruf (strace -X raw; Abnahme N13)
  T6     hnapctl gegen die Stub-pl_io, die CTRL-Schreiben ignoriert
  T7     Mutanten M1-M11 an Kopien der Quellen (build/mut/<id>/), dazu M12-M19 (Nacharbeit) und M20-M24
         (Nachschaerfung)
  T8     Uebersetzen: nativ, ARM (Schalter wie tb/ap50/run_ap50.py:93-95, Binden wie :111-113), -Wextra -Werror
  T9     Ruempfe der unveraenderten Werkzeugfunktionen bytegleich zur Basiskopie
  T10    rtl/ sha256-gleich scratch/abnahme_konsol/sha_quellen_nach.txt
Geprueft wird der Baum, in dem dieses Verzeichnis liegt (Hauptbaum oder Baumkopie des Gesamtlaufs); Bezuege
(Basiskopie, Pruefsummenliste, TETRA-Quelle) ueber absolute Pfade. Kein /dev/mem, kein Geraet, kein Netz.
Ergebnis: build/summary.json, build/protokoll.md, letzte Zeile HNAP_TB_RESULT. Exit 0 nur, wenn alle Pruefungen
erfuellt sind. Der AP-50-Neulauf (K11) gehoert nicht hierher (scratch/korrektur/ap50_lauf.sh).
"""
import concurrent.futures as cf
import hashlib
import json
import mmap
import os
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))          # Baum unter Pruefung
SW = os.path.join(FPGA, 'sw')
HNAP = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
B = os.path.join(HERE, 'build')
F_HAUPT = '/home/kevin/claude-ralph/hnap/fpga'
BASIS_TOOLS = F_HAUPT + '/scratch/korrektur/basis/tree/sw/tools/hnap_tools.c'
SHA_BEZUG = F_HAUPT + '/scratch/abnahme_konsol/sha_quellen_nach.txt'
TV2_07 = '/home/kevin/claude-ralph/tetra-v2/docs/spec/07_PS_PL_CONTRACT.md'
TV2_VON, TV2_BIS = 1967, 1979
TV2_BRINGUP = '/home/kevin/claude-ralph/tetra-v2/sw/werkzeug/tetra_bringup.c'     # :54-55 Frist/Raster B11
BASIS_UP = F_HAUPT + '/scratch/korrektur/basis/tree/sw/hnap_up.sh'               # :128 check-clk 85899 9
ARM_CC = '/opt/Xilinx/Vitis/2022.2/gnu/aarch32/lin/gcc-arm-linux-gnueabi/bin/arm-linux-gnueabihf-gcc'
STRACE = shutil.which('strace')                                 # Nachschaerfung: Oeffnungsflags am Systemaufruf
ADI_BASE, ADI_SIZE = 0x79020000, 0x10000                       # TV2 07:1955
# Messpunkt M2/M2b: die 16 Adressen von adi-dump (KORREKTURPLAN AP-51 Aufgabe 6; docs/11:882, :186-187)
DUMP_LISTE = [0x0040, 0x0044, 0x005C, 0x0400, 0x0414, 0x0440, 0x0454, 0x0480, 0x04C0,
              0x4040, 0x4044, 0x4048, 0x404C, 0x405C, 0x4418, 0x4458]
DAC_SYNC = 0x4044                                               # ARCHITEKTUR.md:312 (0x79024044 Bit 0)
UNVERAENDERT = ('hnap_check_clk', 'hnap_iqcap', 'hnap_iqplay', 'hnap_fec_job', 'hnap_status', 'hnap_reg_lookup',
                'hnap_reg_name')
ABW_RE = re.compile(r'^0x([0-9a-f]{8}) soll 0x([0-9a-f]{8}) ist 0x([0-9a-f]{8})$', re.M)   # Zeile in msg
T0 = time.time()
CHECKS = []          # (kriterium, gruppe, name, ok, wert)
VORG = None          # Vorgaben von gesund aus den Primaerquellen (gesund_vorgaben), in main() gesetzt


def sh(cmd, cwd=None, timeout=300, env=None):
    p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, env=env, text=True, errors='replace')
    return p.returncode, p.stdout


def add(k, gruppe, name, ok, wert):
    CHECKS.append((k, gruppe, name, bool(ok), wert))
    print('%-4s %-4s %-4s %-50s %s' % (k, gruppe, 'PASS' if ok else 'FAIL', name, json.dumps(wert, ensure_ascii=False)[:220]),
          flush=True)


# ------------------------------------------------------------------------------------------------ Quellen lesen
def regs_aus_header(pfad):
    """Offsets aus sw/hnap_regs.h (HNAP_BASE, HNAP_REG_*)"""
    txt = open(pfad).read()
    r = {m.group(1): int(m.group(2), 16) for m in re.finditer(r'#define HNAP_REG_(\w+)\s+0x([0-9A-Fa-f]+)u', txt)}
    base = int(re.search(r'#define HNAP_BASE\s+0x([0-9A-Fa-f]+)u', txt).group(1), 16)
    size = int(re.search(r'#define HNAP_SIZE\s+0x([0-9A-Fa-f]+)u', txt).group(1), 16)
    return base, size, r


def sollfolge_py():
    """Unabhaengige Python-Lesung von TV2 07:1967-1979 (Zeilen mit Schreibwert != '—', Unterstriche entfernt)"""
    zeilen = open(TV2_07, encoding='utf-8').read().split('\n')[TV2_VON - 1:TV2_BIS]
    out, n = [], 0
    for z in zeilen:
        if not z.startswith('| `0x'):
            raise ValueError('keine Registerzeile: ' + z[:40])
        n += 1
        c = [x.strip() for x in z.split('|')]
        off, wert = c[1].strip('`'), c[4]
        if wert == '—':
            continue
        out.append((int(off.replace('_', ''), 16), int(wert.strip('`').replace('_', ''), 16)))
    return n, out


def gesund_vorgaben():
    """Vorgaben von 'hnapctl gesund' (KORREKTURPLAN AP-51 Aufgabe 9) aus den Primaerquellen, nicht aus dem
    Pruefling: Frist und Raster aus TV2 tetra_bringup.c:54-55 (GESUND_FRIST_MS, GESUND_SCHRITT_MS), Soll und
    Toleranz aus dem check-clk-Aufruf der Basis sw/hnap_up.sh:128. Weicht eine Zeile ab, scheitert die Lesung."""
    t = open(TV2_BRINGUP, encoding='utf-8').read().split('\n')
    mf = re.fullmatch(r'#define GESUND_FRIST_MS\s+(\d+)u\s*', t[53])
    mr = re.fullmatch(r'#define GESUND_SCHRITT_MS\s+(\d+)u\s*', t[54])
    u = open(BASIS_UP, encoding='utf-8').read().split('\n')
    mc = re.search(r'hnapctl -d "\$DEV" check-clk (\d+) (\d+) ', u[127])
    if not (mf and mr and mc):
        raise ValueError('Vorgaben nicht lesbar: %r %r %r' % (t[53], t[54], u[127]))
    return {'soll': int(mc.group(1)), 'tol': int(mc.group(2)), 'frist_ms': int(mf.group(1)),
            'raster_ms': int(mr.group(1)), 'quelle': 'tetra_bringup.c:54-55, Basis sw/hnap_up.sh:128'}


def sha_datei(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]


# ------------------------------------------------------------------------------------------------ Bauen
TEST_CF = ['-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror']


def baue(swd, od):
    """Pruefprogramme und hnapctl aus den Quellen in swd (sw/-Verzeichnis oder Mutantenkopie) nach od"""
    os.makedirs(od, exist_ok=True)
    inc = ['-I' + swd, '-I' + os.path.join(swd, 'tools'), '-I' + HERE]
    tools = [os.path.join(swd, 'tools', 'hnap_tools.c')]
    stub = [os.path.join(HERE, 'stub_pl_io.c')]
    res, bins = {}, {}
    plan = {
        't_adi': ['gcc'] + TEST_CF + inc + ['-o', os.path.join(od, 't_adi'), os.path.join(HERE, 't_adi.c')] + tools + stub,
        't_gesund': ['gcc'] + TEST_CF + inc + ['-o', os.path.join(od, 't_gesund'), os.path.join(HERE, 't_gesund.c')] +
        tools + stub,
        'hnapctl_stub': ['gcc'] + TEST_CF + inc + ['-o', os.path.join(od, 'hnapctl_stub'),
                                                    os.path.join(swd, 'tools', 'hnapctl.c')] + tools + stub,
        # Ersatz beim Binden: echtes hnapctl (Quellen wie sw/Makefile:64), nur hnap_adi_open umhuellt (wrap_adi.c)
        'hnapctl_wrap': ['gcc'] + TEST_CF + inc + ['-o', os.path.join(od, 'hnapctl_wrap'),
                                                    os.path.join(swd, 'tools', 'hnapctl.c')] + tools +
        [os.path.join(swd, 'pl_io_uio.c'), os.path.join(HERE, 'wrap_adi.c'), '-Wl,--wrap=hnap_adi_open'],
        # wie sw/Makefile:64: $(CC) -std=gnu11 -O2 -Wall -I$(HERE) -I$(HERE)/tools -o $@ $< hnap_tools.c pl_io_uio.c
        'hnapctl': ['gcc', '-std=gnu11', '-O2', '-Wall', '-I' + swd, '-I' + os.path.join(swd, 'tools'), '-o',
                    os.path.join(od, 'hnapctl'), os.path.join(swd, 'tools', 'hnapctl.c')] + tools +
        [os.path.join(swd, 'pl_io_uio.c')],
    }
    for name, cmd in plan.items():
        rc, o = sh(cmd)
        res[name] = (rc, o.strip())
        bins[name] = os.path.join(od, name)
    return res, bins


# ------------------------------------------------------------------------------------------------ T1-T4
def lauf_json(cmd, timeout=60):
    rc, o = sh(cmd, timeout=timeout)
    zeilen = [z for z in o.splitlines() if z.startswith('{')]
    try:
        w = json.loads(zeilen[-1]) if zeilen else o.strip()[:300]
    except ValueError:
        w = o.strip()[:300]
    return rc, w


def gruppe_t1_t3(bins, soll_py):
    out = []
    ta = [bins['t_adi'], TV2_07, str(TV2_VON), str(TV2_BIS)]
    rc, w = lauf_json(ta + ['soll'])
    c_soll = [tuple(x) for x in w.get('soll', [])] if isinstance(w, dict) else None
    out.append(('K1', 'T1', 't1_sollfolge_c_gleich_python', rc == 0 and c_soll == soll_py[1] and len(soll_py[1]) == 11
                and isinstance(w, dict) and w.get('zeilen') == 13 and soll_py[0] == 13,
                {'tabellenzeilen': soll_py[0], 'mit_schreibwert': len(soll_py[1]),
                 'soll': ['0x%04x<-0x%x' % x for x in soll_py[1]], 'c_gleich_python': c_soll == soll_py[1]}))
    rc, w = lauf_json(ta + ['T1basis'])
    out.append(('K1', 'T1', 't1_hnap_adi_base_size_wie_tv2', rc == 0, w))
    rc, w = lauf_json(ta + ['T1'])
    out.append(('K1', 'T1', 't1_22_zugriffe_11w_dann_11r_sollfolge_rueckgabe0', rc == 0, w))
    rc, w = lauf_json(ta + ['T1dump'])
    out.append(('K1', 'T1', 't1_adi_dump_16_adressen_nur_lesen', rc == 0, w))
    einzeln = {}
    for k in range(1, 12):
        rc, w = lauf_json(ta + ['T2:%d' % k])
        einzeln[k] = {'rc': rc, 'rueckgabe': w.get('rueckgabe') if isinstance(w, dict) else w,
                      'adresse': w.get('adresse') if isinstance(w, dict) else None,
                      'msg': w.get('msg') if isinstance(w, dict) else None}
    out.append(('K2', 'T2', 't2_je_position_k1_bis_k11_rueckgabe1_alle_schreiben_msg',
                all(v['rc'] == 0 for v in einzeln.values()), einzeln))
    rc, w = lauf_json(ta + ['T2paare'])
    out.append(('K2', 'T2', 't2_zwei_falsche_positionen_alle_paare_rueckgabe2', rc == 0, w))
    for fall, name in (('T3a', 't3_ohne_dac_sync_0x4044_nie_geschrieben'),
                       ('T3b', 't3_dac_sync_gutfall_letzter_schreibzugriff_0x4044_1'),
                       ('T3c', 't3_dac_sync_mit_abweichung_0x4044_nicht_geschrieben')):
        rc, w = lauf_json(ta + [fall])
        if isinstance(w, dict):
            w.pop('folge', None)
        out.append(('K3', 'T3', name, rc == 0, w))
    return out


def gruppe_t4(bins):
    out = []
    faelle = [('a', 't4a_gutlage_rueckgabe0_1_runde_ohne_schlaf'),
              ('b', 't4b_adc_status_dauerhaft_0_rueckgabe4_31_runden_bis_3000ms'),
              ('c', 't4c_adc_status_ab_1250ms_rueckgabe0_bei_1300ms'),
              ('d', 't4d_toleranz_85890_85908_erfuellt_85889_85909_bit1'),
              ('e', 't4e_strobe_adc4_dac5_bit1'), ('f', 't4f_status_lclk_alive_0_bit2'),
              ('g', 't4g_dac_status_0x405c_bit0_0_bit8'), ('h', 't4h_falsche_id_bit1')]
    for f, name in faelle:
        if f == 'd':
            w, ok = {}, True
            for sub in ('d1', 'd2', 'd3', 'd4'):
                rc, x = lauf_json([bins['t_gesund'], sub])
                w[sub] = {'rc': rc, 'rueckgabe': x.get('rueckgabe') if isinstance(x, dict) else x,
                          'runden': x.get('runden') if isinstance(x, dict) else None}
                ok = ok and rc == 0
            out.append(('K4', 'T4', name, ok, w))
        else:
            rc, x = lauf_json([bins['t_gesund'], f])
            if isinstance(x, dict) and f not in ('b',):
                x.pop('msg', None)
            out.append(('K4', 'T4', name, rc == 0, x))
    return out


# ------------------------------------------------------------------------------------------------ T5 Kommandozeile
class Platz:
    """Nachgebildetes Board: duenn besetzte 2-GiB-Datei (truncate -s 2G) und Wurzel mit fpga0/state"""

    def __init__(self, d, regs, zustand='operating\n'):
        self.d = d
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        self.mem = os.path.join(d, 'mem.bin')
        rc, o = sh(['truncate', '-s', '2G', self.mem])
        if rc:
            raise RuntimeError('truncate: ' + o)
        self.wurzel = os.path.join(d, 'w')
        self.state = os.path.join(self.wurzel, 'sys', 'class', 'fpga_manager', 'fpga0', 'state')
        os.makedirs(os.path.dirname(self.state))
        if zustand is not None:
            open(self.state, 'w').write(zustand)
        self.hb, self.hs, self.r = regs
        self.wh('ID', 0x484E4150)
        self.wh('STAT_LCLK_HZ', 85899)
        self.wh('STAT_STROBE', 0x0404)
        self.wh('STATUS', 0x21)
        self.wa(0x005C, 0x5)
        self.wa(0x405C, 0x1)

    def _w(self, adr, v):
        fd = os.open(self.mem, os.O_RDWR)
        os.pwrite(fd, struct.pack('<I', v), adr)
        os.fsync(fd)
        os.close(fd)

    def _r(self, adr):
        fd = os.open(self.mem, os.O_RDONLY)
        v = struct.unpack('<I', os.pread(fd, 4, adr))[0]
        os.close(fd)
        return v

    def wh(self, name, v):
        self._w(self.hb + self.r[name], v)

    def rh(self, name):
        return self._r(self.hb + self.r[name])

    def wa(self, off, v):
        self._w(ADI_BASE + off, v)

    def ra(self, off):
        return self._r(ADI_BASE + off)

    def fenster(self, base, size):
        fd = os.open(self.mem, os.O_RDONLY)
        b = os.pread(fd, size, base)
        os.close(fd)
        return b

    def adi(self):
        return self.fenster(ADI_BASE, ADI_SIZE)

    def hnap(self):
        return self.fenster(self.hb, self.hs)

    def uio(self, name='uio.bin'):
        """Registerdatei in der Lage der UIO-Abbildung (HNAP-Fenster ab Offset 0, HNAP_SIZE Bytes) fuer -d DATEI"""
        pfad = os.path.join(self.d, name)
        with open(pfad, 'wb') as f:
            f.write(self.hnap())
        return pfad

    def digest(self):
        """Inhalt der ganzen Datei (Loecher = Nullen): je 4-KiB-Block ungleich 0 Offset + Inhalt, ueber SEEK_DATA"""
        h = hashlib.sha256()
        fd = os.open(self.mem, os.O_RDONLY)
        os.fsync(fd)                     # Seiten aus mmap-Schreibvorgaengen sicher als Daten sichtbar
        size = os.fstat(fd).st_size
        h.update(str(size).encode())
        pos, gesehen, nblock = 0, set(), 0
        while pos < size:
            try:
                d = os.lseek(fd, pos, os.SEEK_DATA)
            except OSError:
                break
            e = os.lseek(fd, d, os.SEEK_HOLE)
            blk = d - d % 4096
            while blk < e:
                if blk not in gesehen:
                    gesehen.add(blk)
                    b = os.pread(fd, 4096, blk)
                    if b.strip(b'\0'):
                        h.update(struct.pack('<Q', blk))
                        h.update(b)
                        nblock += 1
                blk += 4096
            pos = e
        os.close(fd)
        return h.hexdigest()[:16], nblock

    def hnapctl(self, binary, args, mem=None, wurzel=None, extra_env=None, timeout=30):
        env = dict(os.environ)
        for k in ('HNAP_MEM', 'HNAP_WURZEL', 'STUB_CTRL_IGNORIEREN', 'STUB_REGDATEI', 'STUB_BERICHT', 'T_ADI_FALSCH'):
            env.pop(k, None)
        env['HNAP_MEM'] = self.mem if mem is None else mem
        env['HNAP_WURZEL'] = self.wurzel if wurzel is None else wurzel
        env.update(extra_env or {})
        t = time.time()
        p = subprocess.run([binary] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=timeout,
                           text=True, errors='replace')
        return p.returncode, p.stdout, p.stderr, round(time.time() - t, 3)

    def weg(self):
        try:
            os.remove(self.mem)
        except OSError:
            pass


# ------------------------------------------------------------------------------------------------ strace (Nachschaerfung)
# strace -X raw gibt Flags und Schutzbits als Zahlen aus; verglichen wird mit den Konstanten der Plattform aus os und
# mmap (x86_64: O_RDWR 2, O_SYNC 0o4010000, PROT_READ|PROT_WRITE 3, MAP_SHARED 1), nicht mit Namen aus strace.
# strace richtet " = Ergebnis" bei kurzen Zeilen mit Leerzeichen aus, daher \s+ vor "="
STRACE_OPEN_RE = re.compile(r'^(?:open\(|openat\(-?\d+, )"((?:[^"\\]|\\.)*)", (0x[0-9a-f]+|\d+)(?:, [^)]*)?\)\s+= (-?\d+)')
STRACE_MMAP_RE = re.compile(r'^mmap\((?:NULL|0x[0-9a-f]+|0), (\d+), (0x[0-9a-f]+|\d+), (0x[0-9a-f]+|\d+), (-?\d+), '
                            r'(0x[0-9a-f]+|\d+)\)\s+= ')
ZUGRIFF = {os.O_RDONLY: 'O_RDONLY', os.O_WRONLY: 'O_WRONLY', os.O_RDWR: 'O_RDWR'}


def strace_ereignisse(log):
    """open/openat und mmap aus einem Protokoll von strace -X raw -o LOG (ohne -f: keine PID-Spalte), in Folge"""
    ev = []
    try:
        zeilen = open(log, errors='replace').read().splitlines()
    except OSError:
        return ev
    for z in zeilen:
        m = STRACE_OPEN_RE.match(z)
        if m:
            ev.append(('open', m.group(1), int(m.group(2), 0), int(m.group(3))))
            continue
        m = STRACE_MMAP_RE.match(z)
        if m:
            ev.append(('mmap', int(m.group(1)), int(m.group(2), 0), int(m.group(3), 0), int(m.group(4)),
                       int(m.group(5), 0)))
    return ev


def oeffnungen(ev, name):
    """Je Oeffnen einer Datei mit Basisname name: Zugriffsart, O_SYNC und die erste folgende Abbildung dieses fd,
    bevor ein spaeteres Oeffnen denselben fd wieder vergibt (die state-Datei wird geschlossen, ihr fd 3 geht danach
    an die Speicherdatei), als Tupel (zugriff, o_sync, laenge, offset, prot_rw, shared); ohne Abbildung None"""
    out = []
    for i, e in enumerate(ev):
        if e[0] != 'open' or os.path.basename(e[1]) != name:
            continue
        fl, fd = e[2], e[3]
        ab = None
        for x in ev[i + 1:] if fd >= 0 else []:
            if x[0] == 'open' and x[3] == fd:
                break
            if x[0] == 'mmap' and x[4] == fd:
                ab = x
                break
        z = ZUGRIFF.get(fl & (os.O_RDONLY | os.O_WRONLY | os.O_RDWR), hex(fl))
        if ab is None:
            out.append((z, (fl & os.O_SYNC) == os.O_SYNC, None, None, None, None))
        else:
            out.append((z, (fl & os.O_SYNC) == os.O_SYNC, ab[1], ab[5], ab[2] == (mmap.PROT_READ | mmap.PROT_WRITE),
                        (ab[3] & (mmap.MAP_SHARED | mmap.MAP_PRIVATE)) == mmap.MAP_SHARED))
    return out


def gruppe_t5(bins, wd, regs, soll_py):
    soll = soll_py[1]
    out = []
    hc = bins['hnapctl']
    os.makedirs(wd, exist_ok=True)

    def neu(name, zustand='operating\n'):
        return Platz(os.path.join(wd, name), regs, zustand)

    # rd ID
    p = neu('rd_id')
    rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])
    out.append(('K5', 'T5', 't5_rd_id_0x484e4150', rc == 0 and o.strip() == '0x484e4150', {'rc': rc, 'aus': o.strip()}))
    p.weg()

    # adi-setup: 11 Sollwerte in der Datei, sonst nichts veraendert
    p = neu('adi_setup')
    a0, h0 = p.adi(), p.hnap()
    rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem', 'adi-setup'])
    a1, h1 = p.adi(), p.hnap()
    werte = {'0x%04x' % off: '0x%x' % struct.unpack_from('<I', a1, off)[0] for off, _ in soll}
    alle = all(struct.unpack_from('<I', a1, off)[0] == v for off, v in soll)
    geaendert = sorted({i - i % 4 for i in range(ADI_SIZE) if a0[i] != a1[i]})
    erlaubt = sorted(off for off, v in soll if struct.unpack_from('<I', a0, off)[0] != v)
    out.append(('K5', 'T5', 't5_adi_setup_exit0_datei_hat_11_sollwerte',
                rc == 0 and alle and geaendert == erlaubt and h0 == h1 and len(soll) == 11,
                {'rc': rc, 'werte': werte, 'geaenderte_worte': ['0x%04x' % x for x in geaendert],
                 'hnap_fenster_unveraendert': h0 == h1, 'aus': (o + e).strip()[:160]}))
    # adi-setup --dac-sync: zusaetzlich 0x4044 = 1
    rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem', 'adi-setup', '--dac-sync'])
    out.append(('K5', 'T5', 't5_adi_setup_dac_sync_0x4044_1', rc == 0 and p.ra(DAC_SYNC) == 1,
                {'rc': rc, '0x4044': hex(p.ra(DAC_SYNC)), 'aus': o.strip()[-120:]}))
    p.weg()

    # adi-dump: 16 Adressen, Werte = Datei, nur lesen
    p = neu('adi_dump')
    for i, off in enumerate(DUMP_LISTE):
        if off not in (0x005C, 0x405C):
            p.wa(off, 0x1000 + i)
    d0 = p.digest()
    rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem', 'adi-dump'])
    d1 = p.digest()
    zeilen = [z for z in o.splitlines() if z.strip()]
    gelesen = {}
    form_ok = True
    for z in zeilen:
        m = re.fullmatch(r'0x([0-9a-f]{4}) = 0x([0-9a-f]{8})', z)
        if not m:
            form_ok = False
            continue
        gelesen[int(m.group(1), 16)] = int(m.group(2), 16)
    werte_ok = all(gelesen.get(off) == p.ra(off) for off in DUMP_LISTE)
    out.append(('K5', 'T5', 't5_adi_dump_listet_16_adressen',
                rc == 0 and form_ok and len(zeilen) == 16 and sorted(gelesen) == sorted(DUMP_LISTE) and werte_ok and
                d0 == d1, {'rc': rc, 'zeilen': len(zeilen), 'adressen': ['0x%04x' % x for x in sorted(gelesen)],
                           'werte_gleich_datei': werte_ok, 'datei_unveraendert': d0 == d1}))
    p.weg()

    # gesund 85899 9 300 100: Gutlage Exit 0, 0x005C = 0x4 Exit 1
    p = neu('gesund')
    rc0, o0, e0, t0 = p.hnapctl(hc, ['-d', 'mem', 'gesund', '85899', '9', '300', '100'])
    p.wa(0x005C, 0x4)
    rc1, o1, e1, t1 = p.hnapctl(hc, ['-d', 'mem', 'gesund', '85899', '9', '300', '100'])
    out.append(('K5', 'T5', 't5_gesund_gut_exit0_adc_status_0x4_exit1', rc0 == 0 and rc1 == 1,
                {'gut': {'rc': rc0, 's': t0}, 'adc_0x4': {'rc': rc1, 's': t1, 'aus': o1.strip()[:200]}}))
    p.weg()

    # rf on/off: CTRL[0] setzen/loeschen, Rest bleibt
    p = neu('rf')
    p.wh('CTRL', 0x0A)
    rc1, _, e1, _ = p.hnapctl(hc, ['-d', 'mem', 'rf', 'on'])
    c1 = p.rh('CTRL')
    rc2, _, e2, _ = p.hnapctl(hc, ['-d', 'mem', 'rf', 'off'])
    c2 = p.rh('CTRL')
    out.append(('K5', 'T5', 't5_rf_on_setzt_off_loescht_ctrl0_exit0', rc1 == 0 and rc2 == 0 and c1 == 0x0B and c2 == 0x0A,
                {'start': '0x0a', 'rf_on': {'rc': rc1, 'ctrl': hex(c1)}, 'rf_off': {'rc': rc2, 'ctrl': hex(c2)}}))
    p.weg()

    # SLVERR-Schutz SYMTAB / CTX
    p = neu('fenster')
    p.wh('CTRL', 0x100)
    h0 = p.hnap()
    r = {}
    r['ctrl100_rd_0x1000'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x1000'])[0]
    r['ctrl100_force_rd_0x1000'] = p.hnapctl(hc, ['-d', 'mem', '--force', 'rd', '0x1000'])[0]
    r['ctrl100_force_vor_d_rd_0x1000'] = p.hnapctl(hc, ['--force', '-d', 'mem', 'rd', '0x1000'])[0]
    r['ctrl100_rd_0x1ffc'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x1ffc'])[0]
    r['ctrl100_wr_0x1000'] = p.hnapctl(hc, ['-d', 'mem', 'wr', '0x1000', '5'])[0]
    wr_wirkungslos = p.hnap() == h0
    r['ctrl100_rd_0x4000'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x4000'])[0]
    out.append(('K5', 'T5', 't5_ctrl_0x100_rd_0x1000_exit3_mit_force_exit0',
                r['ctrl100_rd_0x1000'] == 3 and r['ctrl100_force_rd_0x1000'] == 0, r))
    out.append(('K5', 'T5', 't5_symtab_schutz_rand_schreiben_und_ctx_frei',
                r['ctrl100_force_vor_d_rd_0x1000'] == 0 and r['ctrl100_rd_0x1ffc'] == 3 and r['ctrl100_wr_0x1000'] == 3
                and wr_wirkungslos and r['ctrl100_rd_0x4000'] == 0, {'wr_ohne_wirkung': wr_wirkungslos}))
    q = {}
    p.wh('CTRL', 0x200)
    q['ctrl200_rd_0x4000'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x4000'])[0]
    q['ctrl200_rd_0x5ffc'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x5ffc'])[0]
    q['ctrl200_rd_0x1000'] = p.hnapctl(hc, ['-d', 'mem', 'rd', '0x1000'])[0]
    p.wh('CTRL', 0x300)
    for off in ('0x0ffc', '0x2000', '0x3ffc', '0x6000', '0x10'):
        q['ctrl300_rd_' + off] = p.hnapctl(hc, ['-d', 'mem', 'rd', off])[0]
    out.append(('K5', 'T5', 't5_ctrl_0x200_rd_0x4000_exit3', q['ctrl200_rd_0x4000'] == 3, q))
    out.append(('K5', 'T5', 't5_ctx_schutz_rand_und_nachbarfenster_frei',
                q['ctrl200_rd_0x5ffc'] == 3 and q['ctrl200_rd_0x1000'] == 0 and
                all(v == 0 for k, v in q.items() if k.startswith('ctrl300_')), {}))
    p.weg()

    # fpga0-Gatter: state 'unknown' -> rd, adi-setup Exit 3, Datei unveraendert
    p = neu('state_unknown', 'unknown\n')
    d0 = p.digest()
    a = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])
    b = p.hnapctl(hc, ['-d', 'mem', 'adi-setup'])
    c = p.hnapctl(hc, ['-d', 'mem', 'wr', 'CTRL', '1'])
    d1 = p.digest()
    out.append(('K5', 'T5', 't5_state_unknown_rd_adi_setup_exit3_datei_unveraendert',
                a[0] == 3 and b[0] == 3 and d0 == d1,
                {'rd': a[0], 'adi_setup': b[0], 'wr_ctrl': c[0], 'digest_vorher': d0, 'digest_nachher': d1,
                 'meldung': b[2].strip()[:140]}))
    os.remove(p.state)
    g = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])
    open(p.state, 'w').write('operating')            # ohne Zeilenende ebenfalls 'operating'
    h = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])
    open(p.state, 'w').write('operating\n\n')
    i = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])
    out.append(('K5', 'T5', 't5_state_fehlt_exit3_ohne_zeilenende_ok_doppelt_exit3', g[0] == 3 and h[0] == 0 and i[0] == 3,
                {'state_fehlt': g[0], 'operating_ohne_nl': h[0], 'operating_nl_nl': i[0]}))
    p.weg()

    # Nachschaerfung 2026-11-25 (Abnahme N2): leere state-Datei (read liefert 0 Byte), nur ein Zeilenende, und eine
    # nicht lesbare state-Datei (Verzeichnis: open(O_RDONLY) gelingt, read scheitert mit EISDIR) -> Exit 3 ohne
    # Zugriff, auch mit --force (Aufgabe 3: "Eine nicht lesbare Datei gilt ebenfalls als -1"; Muster
    # TV2/sw/hal/tetra_hal.c:198-201 "if (n <= 0) return TETRA_HAL_EGATTER")
    p = neu('state_leer', '')
    p.wh('CTRL', 0x0A)
    d0 = p.digest()
    r = {}
    for fall, inhalt in (('leer', ''), ('nur_nl', '\n')):
        open(p.state, 'w').write(inhalt)
        for c in (['rd', 'ID'], ['adi-setup'], ['wr', 'CTRL', '1'], ['rf', 'off'], ['--force', 'rd', 'CTRL']):
            rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem'] + c)
            r['%s: %s' % (fall, ' '.join(c))] = {'rc': rc, 'stdout': o.strip()[:40]}
    os.remove(p.state)
    os.makedirs(p.state)
    for c in (['rd', 'ID'], ['adi-setup'], ['wr', 'CTRL', '1'], ['rf', 'off']):
        rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem'] + c)
        r['verzeichnis: ' + ' '.join(c)] = {'rc': rc, 'stdout': o.strip()[:40]}
    d1 = p.digest()
    os.rmdir(p.state)
    open(p.state, 'w').write('operating\n')
    gp = p.hnapctl(hc, ['-d', 'mem', 'rd', 'ID'])                         # Gegenprobe: operating -> Exit 0
    out.append(('K5', 'T5', 't5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert',
                len(r) == 14 and all(v['rc'] == 3 and v['stdout'] == '' for v in r.values()) and d0 == d1 and
                gp[0] == 0 and gp[1].strip() == '0x484e4150',
                {'faelle': r, 'datei_unveraendert': d0 == d1,
                 'gegenprobe_operating_rd_id': {'rc': gp[0], 'aus': gp[1].strip()}}))
    p.weg()

    # Nachschaerfung 2026-11-25 (Abnahme N13): Oeffnungsflags und Abbildungen am Systemaufruf (strace -X raw), weil
    # O_SYNC gegen eine regulaere HNAP_MEM-Datei nichts bewirkt. Aufgabe 4: hnap_adi_open oeffnet O_RDWR|O_SYNC und
    # bildet HNAP_ADI_SIZE ab HNAP_ADI_BASE ab (TV2 07:1955). Aufgabe 10: pl_open("mem") nimmt nur den Pfad aus
    # HNAP_MEM, "sonst keine Aenderung" (Basis: O_RDWR|O_SYNC, HNAP_SIZE ab HNAP_BASE; UIO-Weg O_RDWR|O_SYNC, HNAP_SIZE
    # ab 0). Aufgabe 3: state nur lesen. HNAP_BASE/HNAP_SIZE aus sw/hnap_regs.h.
    p = neu('strace')
    uio = p.uio()
    hb, hs = regs[0], regs[1]
    w = {'strace': STRACE}
    ok_s = False
    if STRACE:
        def unter_strace(args, name):
            log = os.path.join(p.d, name + '.strace')
            rc_, _, e_, _ = p.hnapctl(STRACE, ['-X', 'raw', '-qq', '-e', 'trace=open,openat,mmap', '-o', log, hc] + args)
            return rc_, strace_ereignisse(log), e_.strip()[:120]
        rc1, ev1, e1 = unter_strace(['-d', 'mem', 'adi-setup'], 'd_mem_adi_setup')
        rc2, ev2, e2 = unter_strace(['-d', uio, 'adi-dump'], 'd_uio_adi_dump')
        pl_mem = ('O_RDWR', True, hs, hb, True, True)                  # pl_open("mem")
        pl_uio = ('O_RDWR', True, hs, 0, True, True)                   # pl_open(UIO), Abbildung 0
        adi = ('O_RDWR', True, ADI_SIZE, ADI_BASE, True, True)        # hnap_adi_open
        st = ('O_RDONLY', False, None, None, None, None)              # hnap_pl_bereit
        ist = {'d_mem': {'rc': rc1, 'mem.bin': oeffnungen(ev1, 'mem.bin'), 'state': oeffnungen(ev1, 'state')},
               'd_uio': {'rc': rc2, 'uio.bin': oeffnungen(ev2, 'uio.bin'), 'mem.bin': oeffnungen(ev2, 'mem.bin'),
                         'state': oeffnungen(ev2, 'state')}}
        ok_s = (rc1 == 0 and ist['d_mem']['mem.bin'] == [pl_mem, adi] and ist['d_mem']['state'] == [st] and
                rc2 == 0 and ist['d_uio']['uio.bin'] == [pl_uio] and ist['d_uio']['mem.bin'] == [adi] and
                ist['d_uio']['state'] == [st])
        # Gegenprobe: dieselbe Auswertung unterscheidet O_RDWR und O_RDWR|O_SYNC an einem Python-Einzeiler
        glog = os.path.join(p.d, 'gegenprobe.strace')
        sh([STRACE, '-X', 'raw', '-qq', '-e', 'trace=open,openat', '-o', glog, sys.executable, '-I', '-c',
            'import os,sys; os.close(os.open(sys.argv[1], os.O_RDWR)); '
            'os.close(os.open(sys.argv[1], os.O_RDWR | os.O_SYNC))', p.mem])
        g = [x[1] for x in oeffnungen(strace_ereignisse(glog), 'mem.bin')]
        ok_s = ok_s and g == [False, True]

        def zeig(t):            # nur Anzeige: Laenge und Offset hexadezimal
            return '%s%s mmap %s @ %s%s' % (t[0], '|O_SYNC' if t[1] else '', hex(t[2]) if t[2] is not None else '-',
                                           hex(t[3]) if t[3] is not None else '-',
                                           ' RW SHARED' if (t[4], t[5]) == (True, True) else
                                           '' if t[4] is None else ' prot_rw=%s shared=%s' % (t[4], t[5]))
        w.update({'soll': {'pl_open_mem': zeig(pl_mem), 'pl_open_uio': zeig(pl_uio), 'hnap_adi_open': zeig(adi),
                           'state': zeig(st)},
                  'ist': {k: {f: ([zeig(t) for t in v] if isinstance(v, list) else v) for f, v in d_.items()}
                          for k, d_ in ist.items()},
                  'gegenprobe_o_sync_ohne_mit': g, 'stderr': [e1, e2]})
    out.append(('K5', 'T5', 't5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10', ok_s, w))
    p.weg()

    # ID-Gatter: ID = 0 -> adi-setup, adi-dump, gesund Exit 3, kein ADI-Wert aendert sich
    p = neu('id0')
    p.wh('ID', 0)
    a0, d0 = p.adi(), p.digest()
    r = {c: p.hnapctl(hc, ['-d', 'mem'] + c.split())[0] for c in ('adi-setup', 'adi-setup --dac-sync', 'adi-dump', 'gesund')}
    a1, d1 = p.adi(), p.digest()
    out.append(('K5', 'T5', 't5_id_0_adi_setup_dump_gesund_exit3_adi_unveraendert',
                all(v == 3 for v in r.values()) and a0 == a1 and d0 == d1,
                {'rc': r, 'adi_unveraendert': a0 == a1, 'datei_unveraendert': d0 == d1}))
    p.weg()

    # HNAP_MEM fehlt, Weg -d mem: schon pl_open("mem") scheitert -> adi-setup, rd Exit 1 (Meldung "pl_open")
    p = neu('mem_fehlt')
    fehlt = os.path.join(p.d, 'gibt_es_nicht', 'mem.bin')
    r = {}
    for c in ('adi-setup', 'rd ID'):
        rc, o, e, _ = p.hnapctl(hc, ['-d', 'mem'] + c.split(), mem=fehlt)
        r[c] = {'rc': rc, 'meldung': e.strip()[:80]}
    out.append(('K5', 'T5', 't5_hnap_mem_fehlt_d_mem_pl_open_scheitert_adi_setup_rd_exit1',
                all(v['rc'] == 1 and v['meldung'].startswith('pl_open:') for v in r.values()), r))
    p.weg()

    # HNAP_MEM fehlt, UIO-Weg -d <Registerdatei>: pl_open gelingt, ID-Gatter bestanden, erst hnap_adi_open scheitert
    # (Aufgabe 9 "hnap_adi_open scheitert -> Exit 1"; Mangel der Abnahme: vorher nie erreicht)
    p = neu('adi_open_fehlt')
    uio = p.uio()
    s0 = sha_datei(uio)
    r = {}
    for c in (['adi-setup'], ['adi-setup', '--dac-sync'], ['adi-dump'], ['gesund'], ['gesund', '85899', '9', '300', '100']):
        rc, o, e, _ = p.hnapctl(hc, ['-d', uio] + c, mem=fehlt)
        r[' '.join(c)] = {'rc': rc, 'stdout_zeilen': len(o.splitlines()), 'meldung': e.strip()[:90]}
    ok_pfad = all(v['rc'] == 1 and v['stdout_zeilen'] == 0 and v['meldung'].startswith('hnapctl: ADI-Kerne abbilden:')
                  for v in r.values()) and sha_datei(uio) == s0
    # Gegenprobe 1: dieselbe Registerdatei mit ID 0 -> Exit 3 (ID-Gatter vor hnap_adi_open, kein Oeffnen)
    uio0 = os.path.join(p.d, 'uio_id0.bin')
    shutil.copyfile(uio, uio0)
    with open(uio0, 'r+b') as f:
        f.write(struct.pack('<I', 0))
    g1 = p.hnapctl(hc, ['-d', uio0, 'adi-setup'], mem=fehlt)
    # Gegenprobe 2: dieselbe Registerdatei, HNAP_MEM vorhanden -> Exit 0 und die 11 Sollwerte in der HNAP_MEM-Datei
    g2 = p.hnapctl(hc, ['-d', uio, 'adi-setup'])
    g2_werte = all(p.ra(off) == v for off, v in soll)
    out.append(('K5', 'T5', 't5_hnap_mem_fehlt_d_uio_adi_open_scheitert_adi_setup_dump_gesund_exit1',
                ok_pfad and g1[0] == 3 and g2[0] == 0 and g2_werte and sha_datei(uio) == s0,
                {'faelle': r, 'registerdatei_unveraendert': sha_datei(uio) == s0,
                 'gegenprobe_id0_rc': g1[0], 'gegenprobe_hnap_mem_da': {'rc': g2[0], '11_sollwerte': g2_werte}}))
    p.weg()

    # Ruecklese-Abweichung im Programm (Aufgabe 9 "Abweichungen -> msg ausgeben, Exit 1"; AP-54 H7 verlaesst sich
    # darauf): hnapctl_wrap = echtes hnapctl, hnap_adi_open beim Binden umhuellt; T_ADI_FALSCH = Offset, dessen
    # Lesen falsch ist (gespeichert XOR 0x5A000000). Je Position k = 1..11, ohne und mit --dac-sync.
    p = neu('abweichung')
    hw = bins['hnapctl_wrap']
    einzeln, ok_e = {}, True
    for k, (off, v) in enumerate(soll, 1):
        for x, _ in soll:
            p.wa(x, 0)
        p.wa(DAC_SYNC, 0)
        env = {'T_ADI_FALSCH': '0x%04x' % off}
        rc1, o1, e1, _ = p.hnapctl(hw, ['-d', 'mem', 'adi-setup'], extra_env=env)
        alle_geschrieben = all(p.ra(x) == y for x, y in soll)
        rc2, o2, e2, _ = p.hnapctl(hw, ['-d', 'mem', 'adi-setup', '--dac-sync'], extra_env=env)
        erwartet = [('%08x' % (ADI_BASE + off), '%08x' % v, '%08x' % (v ^ 0x5A000000))]
        ok_k = (rc1 == 1 and ABW_RE.findall(e1) == erwartet and alle_geschrieben and
                rc2 == 1 and ABW_RE.findall(e2) == erwartet and p.ra(DAC_SYNC) == 0)
        einzeln[k] = {'off': '0x%04x' % off, 'rc': rc1, 'rc_dac_sync': rc2, 'zeilen': ABW_RE.findall(e1),
                      'alle_11_geschrieben': alle_geschrieben, '0x4044': p.ra(DAC_SYNC)}
        ok_e = ok_e and ok_k
    # Gegenproben: ohne T_ADI_FALSCH ist der Ersatz durchsichtig; ein falscher Lesewert nur an 0x4044 (DAC-Sync,
    # nur gemeldet) aendert den Exit nicht
    for x, _ in soll:
        p.wa(x, 0)
    p.wa(DAC_SYNC, 0)
    g1 = p.hnapctl(hw, ['-d', 'mem', 'adi-setup', '--dac-sync'])
    g1_ok = g1[0] == 0 and p.ra(DAC_SYNC) == 1 and all(p.ra(x) == y for x, y in soll) and not ABW_RE.findall(g1[2])
    p.wa(DAC_SYNC, 0)
    g2 = p.hnapctl(hw, ['-d', 'mem', 'adi-setup', '--dac-sync'], extra_env={'T_ADI_FALSCH': '0x%04x' % DAC_SYNC})
    g2_ok = g2[0] == 0 and p.ra(DAC_SYNC) == 1 and 'gelesen 0x5a000001' in g2[1]
    out.append(('K5', 'T5', 't5_adi_setup_ruecklese_abweichung_je_position_exit1_msg_alle_geschrieben',
                ok_e and g1_ok and g2_ok and len(soll) == 11,
                {'je_k': einzeln, 'gegenprobe_durchsichtig': {'rc': g1[0], 'ok': g1_ok},
                 'gegenprobe_falsch_nur_0x4044': {'rc': g2[0], 'ok': g2_ok}}))
    p.weg()

    # Vorgaben von gesund (Aufgabe 9: 85899 9 3000 100), Sollwerte aus den Primaerquellen (gesund_vorgaben):
    # hnapctl an der Stub-pl_io (virtuelle Uhr, Register aus STUB_REGDATEI, Zaehler in STUB_BERICHT), ADI ueber
    # HNAP_MEM. Eine Runde = ein Lesen von STAT_LCLK_HZ.
    vg = VORG
    hs = bins['hnapctl_stub']
    p = neu('gesund_vorgaben')
    bericht = os.path.join(p.d, 'bericht.jsonl')

    def stub_gesund(args, hz, adc):
        p.wh('STAT_LCLK_HZ', hz)
        p.wa(0x005C, adc)
        regd = p.uio('regs.bin')
        if os.path.exists(bericht):
            os.remove(bericht)
        rc, o, e, _ = p.hnapctl(hs, ['-d', 'mem', 'gesund'] + [str(x) for x in args],
                                extra_env={'STUB_REGDATEI': regd, 'STUB_BERICHT': bericht})
        try:
            b = json.loads(open(bericht).read().strip().split('\n')[-1])
        except (OSError, ValueError, IndexError):
            b = {}
        return dict(b, rc=rc)

    n_frist = vg['frist_ms'] // vg['raster_ms'] + 1            # Runden bei t = 0, raster, ..., frist
    fehl = {'rc': 1, 'stat_lesen': n_frist, 'schlaf': n_frist - 1, 'schlaf_min_us': vg['raster_ms'] * 1000,
            'schlaf_max_us': vg['raster_ms'] * 1000, 't_us': (n_frist - 1) * vg['raster_ms'] * 1000,
            'stat_t_letzt_us': (n_frist - 1) * vg['raster_ms'] * 1000}
    gut = {'rc': 0, 'stat_lesen': 1, 'schlaf': 0, 't_us': 0}
    s, t = vg['soll'], vg['tol']
    faelle = [('gut', [], s, 0x5, gut), ('adc_0x4', [], s, 0x4, fehl),
              ('hz_%d' % (s - t), [], s - t, 0x5, gut), ('hz_%d' % (s + t), [], s + t, 0x5, gut),
              ('hz_%d' % (s - t - 1), [], s - t - 1, 0x5, fehl), ('hz_%d' % (s + t + 1), [], s + t + 1, 0x5, fehl)]
    # Gegenproben: ausdrueckliche Argumente aendern die Zaehler wie erwartet (Frist 300 -> 4 Runden; Raster 1000 ->
    # 4 Runden mit 1-s-Schlaf), die Messung folgt also dem Aufruf
    faelle += [('gegenprobe_frist_300', [s, t, 300, vg['raster_ms']], s, 0x4,
                {'rc': 1, 'stat_lesen': 300 // vg['raster_ms'] + 1, 'schlaf': 300 // vg['raster_ms']}),
               ('gegenprobe_raster_1000', [s, t, vg['frist_ms'], 1000], s, 0x4,
                {'rc': 1, 'stat_lesen': vg['frist_ms'] // 1000 + 1, 'schlaf_min_us': 1000000, 'schlaf_max_us': 1000000})]
    w, ok_v = {}, True
    for name, args, hz, adc, soll_b in faelle:
        b = stub_gesund(args, hz, adc)
        ok_f = all(b.get(k_) == v_ for k_, v_ in soll_b.items())
        w[name] = {k_: b.get(k_) for k_ in ('rc', 'stat_lesen', 'schlaf', 'schlaf_max_us', 't_us')}
        w[name]['ok'] = ok_f
        ok_v = ok_v and ok_f
    # natives hnapctl ohne Argumente in der Gutlage
    p.wh('STAT_LCLK_HZ', s)
    p.wa(0x005C, 0x5)
    nat = p.hnapctl(hc, ['-d', 'mem', 'gesund'])
    w['nativ_gut'] = {'rc': nat[0], 's': nat[3]}
    out.append(('K5', 'T5', 't5_gesund_ohne_argumente_vorgaben_85899_9_3000_100',
                ok_v and nat[0] == 0, {'vorgaben_aus_quelle': vg, 'faelle': w}))
    p.weg()

    # --force hebt nie das fpga0-Gatter auf (R-01-17): state 'unknown' bzw. fehlend -> Exit 3, Datei unveraendert
    p = neu('force_state', 'unknown\n')
    p.wh('CTRL', 0x100)
    d0 = p.digest()
    r = {}
    for c in (['--force', '-d', 'mem', 'rd', 'CTRL'], ['-d', 'mem', '--force', 'rd', '0x1000'],
              ['-d', 'mem', '--force', 'wr', 'CTRL', '0'], ['-d', 'mem', '--force', 'wr', 'SCRATCH', '5'],
              ['-d', 'mem', '--force', 'rf', 'off'], ['-d', 'mem', '--force', 'adi-setup', '--dac-sync'],
              ['-d', 'mem', '--force', 'adi-dump'], ['-d', 'mem', '--force', 'gesund', '85899', '9', '300', '100'],
              ['-d', 'mem', '--force', 'status'], ['-d', 'mem', '--force', 'check-clk']):
        rc, o, e, _ = p.hnapctl(hc, c)
        r[' '.join(c[c.index('--force') + 1:]).replace('-d mem ', '')] = {'rc': rc, 'stdout': o.strip()[:40]}
    d1 = p.digest()
    os.remove(p.state)
    rf_ = p.hnapctl(hc, ['-d', 'mem', '--force', 'rd', 'ID'])
    open(p.state, 'w').write('operating\n')
    gp = p.hnapctl(hc, ['-d', 'mem', '--force', 'rd', 'CTRL'])              # Gegenprobe: operating -> Exit 0
    out.append(('K5', 'T5', 't5_force_umgeht_fpga0_gatter_nicht_exit3_datei_unveraendert',
                all(v['rc'] == 3 and v['stdout'] == '' for v in r.values()) and d0 == d1 and rf_[0] == 3 and
                gp[0] == 0 and gp[1].strip() == '0x00000100',
                {'state_unknown': r, 'datei_unveraendert': d0 == d1, 'state_fehlt_force_rd_id': rf_[0],
                 'gegenprobe_operating_force_rd_ctrl': {'rc': gp[0], 'aus': gp[1].strip()}}))
    p.weg()

    # Wert von wr: nur Dezimal- oder 0x-Zahl 0 ... 0xFFFFFFFF, sonst Exit 2 ohne Zugriff (vorher strtoul: "xyz" = 0)
    p = neu('wr_wert')
    p.wh('CTRL', 0x0B)
    p.wh('SCRATCH', 0x12345678)
    d0 = p.digest()
    r = {}
    for reg_, v in (('CTRL', 'xyz'), ('CTRL', ''), ('CTRL', '-1'), ('CTRL', '1x'), ('CTRL', '+5'), ('CTRL', ' 5'),
                    ('CTRL', '0x100000000'), ('SCRATCH', '4294967296'), ('SCRATCH', '0x')):
        r['wr %s %r' % (reg_, v)] = p.hnapctl(hc, ['-d', 'mem', 'wr', reg_, v])[0]
    unveraendert = p.digest() == d0 and p.rh('CTRL') == 0x0B and p.rh('SCRATCH') == 0x12345678
    gg = {}
    for reg_, v, soll_w in (('SCRATCH', '4294967295', 0xFFFFFFFF), ('CTRL', '10', 0x0A), ('CTRL', '0x0B', 0x0B),
                            ('CTRL', '0', 0)):
        rc = p.hnapctl(hc, ['-d', 'mem', 'wr', reg_, v])[0]
        gg['wr %s %s' % (reg_, v)] = {'rc': rc, 'wert': hex(p.rh(reg_)), 'ok': rc == 0 and p.rh(reg_) == soll_w}
    out.append(('K5', 'T5', 't5_wr_wert_ungueltig_exit2_ohne_zugriff_gueltig_wirkt',
                all(v == 2 for v in r.values()) and unveraendert and all(v['ok'] for v in gg.values()),
                {'ungueltig': r, 'datei_unveraendert': unveraendert, 'gueltig': gg}))
    p.weg()

    # Aufruf (Exit 2) ohne Zugriff, auch bei state 'unknown'; Usage nennt alle Befehle
    p = neu('aufruf', 'unknown\n')
    d0 = p.digest()
    r = {}
    for c in ('', 'rf', 'rf an', 'rf on x', 'gesund 1 2 3 0', 'gesund 1 2 3 4294968', 'gesund a', 'gesund 1 2 3 4 5',
              'adi-setup --x', 'adi-dump x', 'rd NIX', 'rd 0x2', 'wr CTRL', 'wr CTRL xyz', 'wr CTRL -1',
              'wr CTRL 0x100000000', 'frage', '-d'):
        r[c or '(leer)'] = p.hnapctl(hc, (['-d', 'mem'] if c != '-d' else []) + c.split())[0]
    rc, o, e, _ = p.hnapctl(hc, [])
    befehle = sorted({m.group(1) for m in re.finditer(r'^  ([a-z][a-z-]*)', e, re.M)})
    soll_befehle = sorted(['status', 'rd', 'wr', 'check-clk', 'rf', 'fec', 'adi-setup', 'adi-dump', 'gesund'])
    out.append(('K5', 'T5', 't5_aufruffehler_exit2_ohne_zugriff_usage_nennt_alle_befehle',
                all(v == 2 for v in r.values()) and d0 == p.digest() and befehle == soll_befehle,
                {'rc': r, 'usage_befehle': befehle}))
    p.weg()
    return out


# ------------------------------------------------------------------------------------------------ T6
def gruppe_t6(bins, wd, regs):
    p = Platz(os.path.join(wd, 't6'), regs)
    hs = bins['hnapctl_stub']
    a = p.hnapctl(hs, ['-d', 'mem', 'rf', 'on'], extra_env={'STUB_CTRL_IGNORIEREN': '1'})
    b = p.hnapctl(hs, ['-d', 'mem', 'rf', 'on'])
    c = p.hnapctl(hs, ['-d', 'mem', 'rf', 'off'])
    p.weg()
    return [('K6', 'T6', 't6_stub_ignoriert_ctrl_rf_on_exit1', a[0] == 1,
             {'rf_on_ctrl_ignoriert': a[0], 'meldung': a[2].strip()[:140]}),
            ('K6', 'T6', 't6_gegenprobe_stub_ctrl_wirkt_rf_on_off_exit0', b[0] == 0 and c[0] == 0,
             {'rf_on': b[0], 'rf_off': c[0]})]


def alle_gruppen(bins, wd, regs, soll_py):
    return gruppe_t1_t3(bins, soll_py) + gruppe_t4(bins) + gruppe_t5(bins, os.path.join(wd, 't5'), regs, soll_py) + \
        gruppe_t6(bins, wd, regs)


# ------------------------------------------------------------------------------------------------ T7 Mutanten
ADC_BLOCK = ('    { 0x0040, 0x00000003u },   /* TRX_ADC_RSTN: RESETN, MMCM_RESETN (F3) */\n'
             '    { 0x0044, 0x00000000u },   /* TRX_ADC_CNTRL: R1_MODE = 0 (2R2T) */\n'
             '    { 0x0400, 0x00000051u },   /* TRX_ADC_CHAN0_CNTRL: ENABLE, DFMT_ENABLE, DFMT_SE, ohne IQ-Korrektur (R1) */\n'
             '    { 0x0440, 0x00000051u },   /* TRX_ADC_CHAN1_CNTRL */\n'
             '    { 0x0480, 0x00000051u },   /* TRX_ADC_CHAN2_CNTRL (RX2 I, wie TETRA) */\n'
             '    { 0x04C0, 0x00000051u },   /* TRX_ADC_CHAN3_CNTRL (RX2 Q, wie TETRA) */\n')
DAC_BLOCK = ('    { 0x4040, 0x00000003u },   /* TRX_DAC_RSTN (F3) */\n'
             '    { 0x4048, 0x00000000u },   /* TRX_DAC_CNTRL_2: R1_MODE = 0 (2R2T) */\n'
             '    { 0x404C, 0x00000003u },   /* TRX_DAC_RATECNTRL: RATE = 3 */\n'
             '    { 0x4418, 0x00000002u },   /* TRX_DAC_CHAN0_DATA_SEL: Daten aus der Fabric */\n'
             '    { 0x4458, 0x00000002u },   /* TRX_DAC_CHAN1_DATA_SEL */\n')
MUTANTEN = [
    ('M1', 'tools/hnap_tools.c', 'Kanalwert 0x51 -> 0x251 (IQ-Korrektur, R1)', 'T1',
     '{ 0x0400, 0x00000051u }', '{ 0x0400, 0x00000251u }'),
    ('M2', 'tools/hnap_tools.c', 'ohne ADC-RSTN-Eintrag 0x0040', 'T1',
     '    { 0x0040, 0x00000003u },   /* TRX_ADC_RSTN: RESETN, MMCM_RESETN (F3) */\n', ''),
    ('M3', 'tools/hnap_tools.c', 'DAC-Block vor dem ADC-Block', 'T1', ADC_BLOCK + DAC_BLOCK, DAC_BLOCK + ADC_BLOCK),
    ('M4', 'tools/hnap_tools.c', 'ohne Ruecklesevergleich', 'T2',
     '        if (ist != ADI_SATZ[i].soll) {', '        if (0) {'),
    ('M5', 'tools/hnap_tools.c', 'gesund ohne ADC-Status 0x005C', 'T4', '        if (!(adc & 1u)) m |= 4;\n', ''),
    ('M6', 'tools/hnap_tools.c', 'gesund ohne Frist (1 Runde)', 'T4',
     '        if (raster_ms == 0 || t >= frist_ms) return m;', '        return m;'),
    ('M7', 'tools/hnap_tools.c', 'gesund mit ausschliessender Toleranz (in hnap_check_clk)', 'T4',
     '    if (hz + tol < soll || hz > soll + tol) bad |= 2;', '    if (hz + tol <= soll || hz >= soll + tol) bad |= 2;'),
    ('M8', 'tools/hnap_tools.c', 'SYMTAB-Schutz abgeschaltet', 'T5',
     '    if (off >= HNAP_WIN_SYMTAB_OFFSET && off <= HNAP_WIN_SYMTAB_OFFSET + HNAP_WIN_SYMTAB_SIZE - 1u && '
     '(ctrl & HNAP_CTRL_RST_TX_MASK))', '    if (0)'),
    ('M9', 'tools/hnapctl.c', 'rf ohne Ruecklesevergleich', 'T6',
     '        if ((r & HNAP_CTRL_RF_ENABLE_MASK) != (c & HNAP_CTRL_RF_ENABLE_MASK)) {', '        if (0) {'),
    ('M10', 'tools/hnap_tools.c', 'verschraenkt (Lesen direkt nach jedem Schreiben)', 'T1',
     '    for (i = 0; i < N_ADI_SATZ; i++)\n'
     '        a->wr(a->ctx, ADI_SATZ[i].off, ADI_SATZ[i].soll);\n'
     '    for (i = 0; i < N_ADI_SATZ; i++) {\n'
     '        uint32_t ist = a->rd(a->ctx, ADI_SATZ[i].off);\n',
     '    for (i = 0; i < N_ADI_SATZ; i++) {\n'
     '        a->wr(a->ctx, ADI_SATZ[i].off, ADI_SATZ[i].soll);\n'
     '        uint32_t ist = a->rd(a->ctx, ADI_SATZ[i].off);\n'),
    ('M11', 'tools/hnapctl.c', 'fpga0-Gatter entfernt', 'T5',
     '    if (hnap_pl_bereit(w ? w : "") != 0) {', '    if (0) {'),
    # Nacharbeit nach der Abnahme (ueber den Plan hinaus; Abnahme-Mutanten A10, A11, A12, A15, A17 und der Wert von wr)
    ('M12', 'tools/hnapctl.c', 'adi-setup mit Ruecklese-Abweichung endet mit Exit 0 (wie Abnahme A11)', 'T5',
     'Register weichen ab\\n", abw); rc = 1; }', 'Register weichen ab\\n", abw); rc = 0; }'),
    ('M13', 'tools/hnapctl.c', 'hnap_adi_open gescheitert -> Exit 0 (wie Abnahme A17)', 'T5',
     '            perror("hnapctl: ADI-Kerne abbilden");\n            rc = 1;',
     '            perror("hnapctl: ADI-Kerne abbilden");\n            rc = 0;'),
    ('M14', 'tools/hnapctl.c', 'Vorgabe gesund Frist 3000 -> 300 ms (wie Abnahme A10)', 'T5',
     'uint32_t g[4] = { 85899u, 9u, 3000u, 100u };', 'uint32_t g[4] = { 85899u, 9u, 300u, 100u };'),
    ('M15', 'tools/hnapctl.c', 'Vorgabe gesund Toleranz 9 -> 90 (wie Abnahme A15)', 'T5',
     'uint32_t g[4] = { 85899u, 9u, 3000u, 100u };', 'uint32_t g[4] = { 85899u, 90u, 3000u, 100u };'),
    ('M16', 'tools/hnapctl.c', '--force umgeht auch das fpga0-Gatter (wie Abnahme A12)', 'T5',
     '    if (hnap_pl_bereit(w ? w : "") != 0) {', '    if (!force && hnap_pl_bereit(w ? w : "") != 0) {'),
    ('M17', 'tools/hnapctl.c', 'Wert von wr ungeprueft mit strtoul (Stand der Basis)', 'T5',
     '        if (zahl(arg[1], &wval) != 0) {\n',
     '        wval = (uint32_t)strtoul(arg[1], NULL, 0);\n        if (0) {\n'),
    ('M18', 'tools/hnapctl.c', 'Vorgabe gesund Raster 100 -> 1000 ms (gleiche Gesamtfrist)', 'T5',
     'uint32_t g[4] = { 85899u, 9u, 3000u, 100u };', 'uint32_t g[4] = { 85899u, 9u, 3000u, 1000u };'),
    ('M19', 'tools/hnapctl.c', 'Vorgabe gesund Soll 85899 -> 85898', 'T5',
     'uint32_t g[4] = { 85899u, 9u, 3000u, 100u };', 'uint32_t g[4] = { 85898u, 9u, 3000u, 100u };'),
    # Nachschaerfung 2026-11-25 (Abnahme-Mutanten N2 und N13 blieben unentdeckt; Pruefungen in T5 ergaenzt)
    ('M20', 'tools/hnap_tools.c', 'fpga0: leere state-Datei gilt als operating (wie Abnahme N2)', 'T5',
     '    if (n <= 0) return -1;\n', '    if (n < 0) return -1;\n    if (n == 0) return 0;\n'),
    ('M21', 'tools/hnap_tools.c', 'fpga0: nicht lesbare state-Datei (read scheitert) gilt als operating', 'T5',
     '    if (n <= 0) return -1;\n', '    if (n < 0) return 0;\n    if (n == 0) return -1;\n'),
    ('M22', 'tools/hnap_tools.c', 'hnap_adi_open ohne O_SYNC (wie Abnahme N13)', 'T5',
     'a->fd = open((pfad && *pfad) ? pfad : "/dev/mem", O_RDWR | O_SYNC);',
     'a->fd = open((pfad && *pfad) ? pfad : "/dev/mem", O_RDWR);'),
    ('M23', 'pl_io_uio.c', 'pl_open("mem") ohne O_SYNC', 'T5',
     'd->fd = open((mem && *mem) ? mem : "/dev/mem", O_RDWR | O_SYNC);',
     'd->fd = open((mem && *mem) ? mem : "/dev/mem", O_RDWR);'),
    ('M24', 'pl_io_uio.c', 'pl_open(UIO) ohne O_SYNC (Basisstand, Aufgabe 10 "sonst keine Aenderung")', 'T5',
     '        d->fd = open(name, O_RDWR | O_SYNC);', '        d->fd = open(name, O_RDWR);'),
]
KOPIE = ('tools/hnap_tools.c', 'tools/hnap_tools.h', 'tools/hnapctl.c', 'pl_io_uio.c', 'pl_io.h', 'hnap_regs.h')


def mutant(m, regs, soll_py):
    mid, datei, text, gruppe, alt, neu = m
    md = os.path.join(B, 'mut', mid)
    shutil.rmtree(md, ignore_errors=True)
    swd = os.path.join(md, 'sw')
    for f in KOPIE:
        os.makedirs(os.path.dirname(os.path.join(swd, f)), exist_ok=True)
        shutil.copy2(os.path.join(SW, f), os.path.join(swd, f))
    src = open(os.path.join(swd, datei)).read()
    n = src.count(alt)
    if n != 1:
        return mid, {'beschreibung': text, 'fehler': 'Textstelle %d-mal statt genau einmal' % n}, False
    open(os.path.join(swd, datei), 'w').write(src.replace(alt, neu))
    res, bins = baue(swd, os.path.join(md, 'bin'))
    if any(rc for rc, _ in res.values()):
        return mid, {'beschreibung': text, 'fehler': 'Mutant nicht uebersetzbar',
                     'bau': {k: v[1][:200] for k, v in res.items() if v[0]}}, False
    ergebnisse = alle_gruppen(bins, os.path.join(md, 'lauf'), regs, soll_py)
    gescheitert = [(g, name) for (_, g, name, ok, _) in ergebnisse if not ok]
    gruppen = sorted({g for g, _ in gescheitert})
    erkannt = bool(gescheitert) and gruppe in gruppen
    return mid, {'beschreibung': text, 'datei': datei, 'zustaendig': gruppe, 'gescheiterte_gruppen': gruppen,
                 'gescheiterte_pruefungen': [n for _, n in gescheitert]}, erkannt


# ------------------------------------------------------------------------------------------------ T8 Uebersetzen
def gruppe_t8(bau_res):
    out = []
    rc, o = bau_res['hnapctl']
    out.append(('K8', 'T8', 't8_hnapctl_nativ_wie_sw_makefile_64_ohne_warnung', rc == 0 and o == '',
                {'rc': rc, 'ausgabe': o[:300]}))
    tp = ('t_adi', 't_gesund', 'hnapctl_stub', 'hnapctl_wrap')
    out.append(('K8', 'T8', 't8_pruefprogramme_wall_wextra_werror',
                all(bau_res[k][0] == 0 and bau_res[k][1] == '' for k in tp),
                {k: {'rc': bau_res[k][0], 'ausgabe': bau_res[k][1][:120]} for k in tp}))
    # -fsyntax-only mit den Include-Pfaden aus sw/Makefile:34-36
    S = os.path.join(HNAP, 'src')
    inc = ['-I' + SW, '-I' + HNAP, '-I' + S] + ['-I' + os.path.join(S, x) for x in ('mac', 'phy', 'platform', 'util')] + \
        ['-I' + os.path.join(FPGA, 'ref', 'prefix', 'include')]
    syn = {}
    for f in ('tools/hnap_tools.c', 'tools/hnapctl.c', 'pl_io_uio.c'):
        rc, o = sh(['gcc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-fsyntax-only'] + inc + [os.path.join(SW, f)])
        syn[f] = (rc, o.strip()[:200])
    out.append(('K8', 'T8', 't8_fsyntax_only_wall_wextra_werror_ohne_meldung',
                all(rc == 0 and not o for rc, o in syn.values()), syn))
    # ARM: Schalter wie tb/ap50/run_ap50.py:93-95, Binden wie :111-113
    od = os.path.join(B, 'arm')
    shutil.rmtree(od, ignore_errors=True)
    os.makedirs(od)
    P = os.path.join(FPGA, 'ref', 'prefix')
    arm = {'compiler_vorhanden': os.path.exists(ARM_CC)}
    ok = arm['compiler_vorhanden']
    for f in ('tools/hnap_tools.c', 'tools/hnapctl.c', 'tools/iqcap.c', 'tools/iqplay.c', 'pl_io_uio.c'):
        cmd = ('%s -std=gnu11 -O2 -fcommon -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -DMAC_ENABLE_TAP_DEV '
               '-I%s -I%s/tools -I%s -I%s -I%s/mac -I%s/phy -I%s/platform -I%s/util -I%s/include -c "%s" -o "%s"' %
               (ARM_CC, SW, SW, HNAP, S, S, S, S, S, P, os.path.join(SW, f),
                os.path.join(od, os.path.basename(f) + '.o')))
        rc, o = sh(cmd)
        arm['cc ' + f] = (rc, o.strip()[:160])
        ok = ok and rc == 0
    for t in ('hnapctl', 'iqcap', 'iqplay'):
        rc, o = sh('%s -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -o %s/%s %s/%s.c.o %s/hnap_tools.c.o %s/pl_io_uio.c.o' %
                   (ARM_CC, od, t, od, t, od, od))
        arm['ld ' + t] = (rc, o.strip()[:160])
        ok = ok and rc == 0
    rc, o = sh(['file', os.path.join(od, 'hnapctl')])
    arm['file_hnapctl'] = o.split(':', 1)[-1].strip()[:90]
    ok = ok and rc == 0 and 'ARM' in o
    out.append(('K8', 'T8', 't8_arm_uebersetzt_wie_run_ap50_93_95_bindet_wie_111_113', ok, arm))
    return out


# ------------------------------------------------------------------------------------------------ T9 / T10
def rumpf(txt, name):
    """Definition (Kopfzeile bis zur schliessenden Klammer in Spalte 0) der Funktion name"""
    zeilen = txt.split('\n')
    for i, z in enumerate(zeilen):
        if re.match(r'^[A-Za-z].*\b%s\(' % re.escape(name), z) and not z.rstrip().endswith(';'):
            for j in range(i, len(zeilen)):
                if zeilen[j] == '}':
                    return '\n'.join(zeilen[i:j + 1])
    return None


def ruempfe_vergleich(neu_pfad, alt_pfad=BASIS_TOOLS):
    neu = open(neu_pfad).read()
    alt = open(alt_pfad).read()
    w, ok = {}, True
    for f in UNVERAENDERT:
        a, n = rumpf(alt, f), rumpf(neu, f)
        gleich = a is not None and n is not None and a == n
        w[f] = {'zeilen': a.count('\n') + 1 if a else None, 'sha256': hashlib.sha256(n.encode()).hexdigest()[:16] if n else None,
                'bytegleich': gleich}
        ok = ok and gleich
    return ok, w


def gruppe_t9():
    ok, w = ruempfe_vergleich(os.path.join(SW, 'tools', 'hnap_tools.c'))
    out = [('K9', 'T9', 't9_ruempfe_bytegleich_basiskopie', ok, w)]
    # Gegenprobe: die Quelle des Mutanten M7 (Toleranzzeile in hnap_check_clk geaendert) muss genau dort abweichen
    m7 = os.path.join(B, 'mut', 'M7', 'sw', 'tools', 'hnap_tools.c')
    if os.path.exists(m7):
        okm, wm = ruempfe_vergleich(m7)
        abw = sorted(f for f, v in wm.items() if not v['bytegleich'])
        out.append(('K9', 'T9', 't9_gegenprobe_mutant_m7_nur_hnap_check_clk_abweichend', not okm and abw == ['hnap_check_clk'],
                    {'abweichend': abw}))
    else:
        out.append(('K9', 'T9', 't9_gegenprobe_mutant_m7_nur_hnap_check_clk_abweichend', False, {'fehlt': m7}))
    return out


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
            ist[os.path.relpath(p, baum)] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    abw = sorted(p for p in set(bezug) | set(ist) if bezug.get(p) != ist.get(p))
    return bezug, ist, abw


def gruppe_t10():
    bezug, ist, abw = rtl_vergleich(FPGA)
    out = [('K10', 'T10', 't10_rtl_sha256_gleich_sha_quellen_nach', bool(bezug) and not abw,
            {'dateien_bezug': len(bezug), 'dateien_ist': len(ist), 'abweichend': abw[:10]})]
    # Gegenprobe an einer Kopie von rtl/: eine Datei um ein Zeilenende verlaengert, eine neue Datei
    g = os.path.join(B, 't10_gegenprobe')
    shutil.rmtree(g, ignore_errors=True)
    shutil.copytree(os.path.join(FPGA, 'rtl'), os.path.join(g, 'rtl'), ignore=shutil.ignore_patterns('build'))
    with open(os.path.join(g, 'rtl', 'hnap_core.v'), 'a') as f:
        f.write('\n')
    open(os.path.join(g, 'rtl', 'neu_gegenprobe.v'), 'w').write('// neu\n')
    _, _, abw_g = rtl_vergleich(g)
    shutil.rmtree(g, ignore_errors=True)
    out.append(('K10', 'T10', 't10_gegenprobe_geaenderte_und_neue_datei_erkannt',
                abw_g == ['rtl/hnap_core.v', 'rtl/neu_gegenprobe.v'], {'abweichend': abw_g}))
    return out


# ------------------------------------------------------------------------------------------------ Hauptablauf
def main():
    global VORG
    os.makedirs(B, exist_ok=True)
    regs = regs_aus_header(os.path.join(SW, 'hnap_regs.h'))
    soll_py = sollfolge_py()
    VORG = gesund_vorgaben()
    print('Baum %s, Sollfolge %d Zeilen / %d Schreibwerte aus %s:%d-%d' % (FPGA, soll_py[0], len(soll_py[1]), TV2_07,
                                                                         TV2_VON, TV2_BIS), flush=True)
    print('Vorgaben gesund aus %s: %d %d %d %d' % (VORG['quelle'], VORG['soll'], VORG['tol'], VORG['frist_ms'],
                                                   VORG['raster_ms']), flush=True)
    bau_res, bins = baue(SW, os.path.join(B, 'bin'))
    for (k, g, n, ok, w) in gruppe_t8(bau_res):
        add(k, g, n, ok, w)
    if all(rc == 0 for rc, _ in bau_res.values()):
        for (k, g, n, ok, w) in alle_gruppen(bins, os.path.join(B, 'lauf'), regs, soll_py):
            add(k, g, n, ok, w)
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            erg = list(ex.map(lambda m: mutant(m, regs, soll_py), MUTANTEN))
        for mid, w, erkannt in erg:
            add('K7', 'T7', 'mutant_%s_erkannt' % mid, erkannt, w)
    else:
        add('K1', 'T1', 'pruefprogramme_gebaut', False, {k: v for k, v in bau_res.items() if v[0]})
    for (k, g, n, ok, w) in gruppe_t9() + gruppe_t10():
        add(k, g, n, ok, w)
    # duenn besetzte 2-GiB-Dateien entfernen (nur Platzhalter, Inhalt steht im Protokoll)
    for wurzel, _, files in os.walk(B):
        for f in files:
            if f == 'mem.bin':
                os.remove(os.path.join(wurzel, f))
    sek = round(time.time() - T0, 1)
    nfail = sum(1 for c in CHECKS if not c[3])
    json.dump({'sekunden': sek, 'baum': FPGA,
               'checks': [{'k': k, 'gruppe': g, 'name': n, 'ok': ok, 'wert': w} for (k, g, n, ok, w) in CHECKS]},
              open(os.path.join(B, 'summary.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    with open(os.path.join(B, 'protokoll.md'), 'w') as f:
        f.write('# tb/ap51 – Lauf vom %s (%s s), Baum %s\n\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), sek, FPGA))
        f.write('| Kriterium | Gruppe | Prüfung | Ergebnis | Messwert |\n|---|---|---|---|---|\n')
        for (k, g, n, ok, w) in CHECKS:
            f.write('| %s | %s | %s | %s | `%s` |\n' % (k, g, n, 'erfüllt' if ok else 'NICHT erfüllt',
                                                       json.dumps(w, ensure_ascii=False, default=str)[:600].replace('|', '\\|')))
    print('HNAP_TB_RESULT ap51 %s checks=%d failed=%d secs=%d' % ('PASS' if nfail == 0 else 'FAIL', len(CHECKS), nfail,
                                                                  int(sek)), flush=True)
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
