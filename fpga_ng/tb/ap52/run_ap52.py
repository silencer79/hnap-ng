#!/usr/bin/env python3
"""run_ap52.py - Abnahme AP-52 (Funkfaden, gain_control_mode einmal, TX2 nie, ein ADI-Codepfad, Taktwaechter C6)

Aufruf nur als  flock /home/kevin/claude-ralph/hnap/fpga/scratch/korrektur/schwer.lock make -C tb/ap52 all
(KORREKTURPLAN.md "## AP-52" Aufgabe 10). Prueft K1-K12 (Gruppen R1a, R1b, R2-R10 des Plans) und die Ergaenzung R11
(Funktionstest von sw/hnap_pl_main.c mit Attrappen). Das C-Pruefprogramm misst nur; bewertet wird hier.
Nachschaerfung 2026-11-25 (Abnahmebefunde X1, X2, X5, X6, wf_umsetzung_ergebnis.json "AP-52"): harte E-Pruefungen
R2 Schreibreihenfolge im Auftragsblock (r2o), R3 Haken-Nullsetzung mit vorbelegtem Haken (r0), R4 Auftragssperre mit
PTHREAD_PRIO_INHERIT (r4), R7 Waechter next = now + 100 ms ohne Nachholen (r7); Mutanten M11-M14 in R8.
Exit 0 nur, wenn alle harten Pruefungen erfuellt sind. Schreibt build/summary.json, build/protokoll.md und RESULT.md.

Entwicklung (zaehlt nie als Abnahme, Exit immer 1, RESULT.md bleibt unberuehrt):
  AP52_OHNE_SPERRE=1        ohne Sperre laufen
  AP52_GRUPPEN=R1a,R4,...   nur diese Gruppen
"""
import filecmp
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
SW = os.path.join(FPGA, 'sw')
HNAP = os.path.abspath(os.path.join(FPGA, '..', 'HNAP4PlutoSDR'))
S = os.path.join(HNAP, 'src')
B = os.path.join(HERE, 'build')
F_HAUPT = '/home/kevin/claude-ralph/hnap/fpga'                   # Hauptbaum (auch aus einer Baumkopie)
K = os.path.join(F_HAUPT, 'scratch', 'korrektur')
LOCK = os.path.join(K, 'schwer.lock')
OVERLAY = os.path.join(K, 'overlay.sh')
BEZUG = os.path.join(F_HAUPT, 'scratch', 'abnahme_konsol', 'sha_quellen_nach.txt')
ZIEL = os.path.join(F_HAUPT, 'scratch', 'ap52')                  # Overlay-Kopie (Aufgabe 11)
ARM_CC = '/opt/Xilinx/Vitis/2022.2/gnu/aarch32/lin/gcc-arm-linux-gnueabi/bin/arm-linux-gnueabihf-gcc'   # run_ap50.py:81

CFO = -1234.5                    # Hz je Frame; d = (long long)(16 * CFO / 16) = -1234
DL_LO, UL_LO = 439700000, 434900000                               # Vorgaben hnap_pl_main.c
SCHED_OTHER, SCHED_BATCH = 0, 3                                   # Linux, <sched.h>
R1A_FRIST_S, R1A_MIN_CALLS, R1A_MIN_AGC = 30, 1000, 100
R1B_TICKS = 4000
R1B_MAX_MS, R1B_MEDIAN_MS, R1B_LATE_MS, R1B_MIN_AGC = 2.0, 0.05, 5.8, 20
PTHREAD_PRIO_INHERIT = 1                                          # /usr/include/pthread.h:80-85 (enum, NONE = 0)
GUARD_US = 100000                                                 # Plan-Aufgabe 7, Raster TV2 docs/spec/01_PLATFORM.md:804
R2O = {'a_rx': 439701000, 'a_tx': 434901000, 'b_rx': 439702000, 'b_tx': 434902000, 'req_rx': 25, 'req_tx': -30}
LUECKE = [1000000, 1000001, 1050000, 1099999, 1100000, 1100001, 1199999, 1200000]   # wie ap52_check.c run_r7
ATTRS = ['in_voltage0_gain_control_mode', 'in_voltage1_gain_control_mode', 'in_voltage0_hardwaregain',
         'out_voltage0_hardwaregain', 'out_voltage1_hardwaregain', 'out_altvoltage0_RX_LO_frequency',
         'out_altvoltage1_TX_LO_frequency', 'in_voltage_sampling_frequency', 'out_voltage_sampling_frequency',
         'in_voltage_rf_bandwidth', 'out_voltage_rf_bandwidth', 'in_out_voltage_filter_fir_en']
RXLO, TXLO = 'out_altvoltage0_RX_LO_frequency', 'out_altvoltage1_TX_LO_frequency'
MODE, TX1, TX2, RX1 = 'in_voltage0_gain_control_mode', 'out_voltage0_hardwaregain', 'out_voltage1_hardwaregain', \
    'in_voltage0_hardwaregain'

CHECKS = []      # dict(k, gruppe, name, ok, wert, hart)
T0 = time.time()


def sh(cmd, cwd=None, timeout=None, env=None):
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           env=env, text=True, errors='replace')
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') if isinstance(e.stdout, str) else 'Zeitueberschreitung'


def add(k, gruppe, name, ok, wert, hart=True):
    CHECKS.append({'k': k, 'gruppe': gruppe, 'name': name, 'ok': bool(ok), 'wert': wert, 'hart': hart})
    print('%-4s %-5s %-4s %-52s %s' % (k, gruppe, 'PASS' if ok else ('FAIL' if hart else 'info'), name,
                                       json.dumps(wert, ensure_ascii=False)[:220]), flush=True)


def loadavg():
    try:
        return open('/proc/loadavg').read().strip()
    except OSError as e:
        return 'nicht lesbar: %s' % e


# ------------------------------------------------------------------------------------------------ Sperre
def ahnen():
    pids, pid = [], os.getpid()
    while pid > 1:
        pids.append(pid)
        try:
            st = open('/proc/%d/stat' % pid).read()
        except OSError:
            break
        pid = int(st[st.rfind(')') + 2:].split()[1])
    return pids


def sperre_gehalten(pfad=LOCK):
    """True, wenn ein Vorfahr dieses Prozesses eine FLOCK-WRITE-Sperre auf pfad haelt (/proc/locks)."""
    try:
        st = os.stat(pfad)
    except OSError as e:
        return False, {'fehler': str(e)}
    halter = []
    for line in open('/proc/locks'):
        f = line.split()
        if len(f) < 6 or f[1] != 'FLOCK':          # '->' = wartend
            continue
        dev = f[5].split(':')
        if len(dev) != 3:
            continue
        if int(dev[2]) == st.st_ino and int(dev[0], 16) == os.major(st.st_dev) and int(dev[1], 16) == os.minor(st.st_dev):
            halter.append((int(f[4]), f[3]))
    a = ahnen()
    ok = any(p in a and m == 'WRITE' for p, m in halter)
    return ok, {'halter': halter, 'vorfahren': a[:12]}


# ------------------------------------------------------------------------------------------------ Bau
def cflags_hnap():
    """Include-Pfade wie sw/Makefile:34-36 (mit -DMAC_ENABLE_TAP_DEV aus derselben Zeile)"""
    return ('-DMAC_ENABLE_TAP_DEV -I%s -I%s -I%s -I%s/mac -I%s/phy -I%s/platform -I%s/util -I%s/ref/prefix/include' %
            (SW, HNAP, S, S, S, S, S, FPGA))


def build(odir, pl_radio_c, main_c):
    """ap52_check (pl_radio.c) und ap52_main (hnap_pl_main.c + Attrappen + pl_radio.c); Rueckgabe dict"""
    os.makedirs(odir, exist_ok=True)
    cf = '-std=gnu11 -O2 -Wall -Wextra -Werror -pthread'
    r = {}
    # -Wl,--wrap=pthread_mutex_init: Mitschnitt des Mutex-Protokolls in ap52_check.c (Nachschaerfung, Befund X6)
    rc, o = sh('gcc %s -Wl,--wrap=pthread_mutex_init -I%s -I%s -o %s/ap52_check %s/ap52_check.c %s/ap52_hook.c %s -lm' %
               (cf, SW, HERE, odir, HERE, HERE, pl_radio_c))
    r['check'] = (rc, o.strip()[:400])
    cfm = cf + ' -fcommon ' + cflags_hnap() + ' -I%s' % HERE      # -fcommon wie sw/Makefile:34 (HNAP-Kopfdateien)
    cmd = ('gcc %s -Dpl_radio_open=ap52_radio_open -Dsched_setscheduler=ap52_sched_setscheduler -c %s -o %s/main.o'
           ' && gcc %s -c %s/ap52_main_stubs.c -o %s/stubs.o && gcc %s -c %s/ap52_hook.c -o %s/hook.o'
           ' && gcc %s -c %s -o %s/pl_radio.o && gcc -pthread -o %s/ap52_main %s/main.o %s/stubs.o %s/hook.o %s/pl_radio.o -lm' %
           (cfm, main_c, odir, cfm, HERE, odir, cfm, HERE, odir, cfm, pl_radio_c, odir, odir, odir, odir, odir, odir))
    rc, o = sh(cmd)
    r['main'] = (rc, o.strip()[:400])
    r['ok'] = r['check'][0] == 0 and not r['check'][1] and r['main'][0] == 0 and not r['main'][1]
    r['bin'] = odir
    return r


# ------------------------------------------------------------------------------------------------ Attrappen-sysfs
def mk_sysfs(d):
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(os.path.join(d, 'iio:device0'))
    os.makedirs(os.path.join(d, 'iio:device1'))
    open(os.path.join(d, 'iio:device0', 'name'), 'w').write('cf-ad9361-lpc\n')     # Koeder: falscher Name
    open(os.path.join(d, 'iio:device1', 'name'), 'w').write('ad9361-phy\n')
    for a in ATTRS:
        open(os.path.join(d, 'iio:device1', a), 'w').write('INIT\n')
    return os.path.join(d, 'iio:device1')


def read_rec(path):
    recs = []
    if not os.path.exists(path):
        return recs
    for line in open(path):
        f = line.rstrip('\n').split('\t')
        if len(f) == 7:
            recs.append({'seq': int(f[0]), 'attr': f[1], 'val': f[2], 'tid': int(f[3]), 't0': int(f[4]), 't1': int(f[5]),
                         'rc': int(f[6])})
    return sorted(recs, key=lambda r: r['seq'])


def files_state(phy):
    return {fn: open(os.path.join(phy, fn)).read().strip() for fn in sorted(os.listdir(phy))}


def alles_ueber_haken(phy, recs):
    """jede Datei der Attrappe traegt den zuletzt aufgezeichneten Wert oder unveraendert INIT; keine fremde Datei"""
    st = files_state(phy)
    last = {}
    for r in recs:
        last[r['attr']] = r['val']
    abw = []
    for fn, v in st.items():
        if fn == 'name':
            continue
        soll = last.get(fn, 'INIT')
        if v != soll:
            abw.append((fn, v, soll))
    fremd = [fn for fn in st if fn != 'name' and fn not in ATTRS and fn not in last]
    return not abw and not fremd, {'abweichend': abw[:5], 'fremd': fremd}


def d_erwartet(cfo=CFO):
    acc = 0.0
    for _ in range(16):
        acc += cfo
    return int(acc / 16.0)          # (long long)(cfo_acc / 16.0): Abschneiden zur Null


# ------------------------------------------------------------------------------------------------ Laeufe
def lauf(binp, art, name, extra, timeout=180):
    d = os.path.join(os.path.dirname(binp), 'lauf_' + name)
    phy = mk_sysfs(os.path.join(d, 'sysfs'))
    aus = os.path.join(d, 'aus')
    t = time.time()
    if art == 'r7':                                               # r7 braucht keine Attrappe
        rc, o = sh('%s r7 "%s"' % (binp, aus), timeout=timeout)
    else:
        rc, o = sh('%s %s "%s" "%s" %s' % (binp, art, os.path.dirname(phy), aus, extra), timeout=timeout)
    res = {'rc': rc, 'out': o.strip()[-400:], 'sek': round(time.time() - t, 3), 'phy': phy}
    try:
        res['j'] = json.load(open(aus + '.json'))
    except (OSError, ValueError) as e:
        res['j'] = {'fehler': str(e)}
    res['rec'] = read_rec(aus + '.tsv')
    res['ticks_path'] = aus + '.ticks'
    return res


def eval_r1a(res):
    j, recs = res['j'], res['rec']
    ev = j.get('ev_tid', 0)
    im_ev = [r['attr'] for r in recs if r['tid'] == ev]
    txlo = [r for r in recs if r['attr'] == TXLO]
    ok = (res['rc'] == 0 and j.get('to_entry') == 0 and j.get('to_calls') == 0 and
          j.get('calls_after_entry', 0) >= R1A_MIN_CALLS and j.get('agc_after_entry', 0) >= R1A_MIN_AGC and ev > 0 and
          not im_ev and len(txlo) >= 1)
    return ok, {'rc': res['rc'], 'eintritt_tx_lo_nach_ms': j.get('entry_ms'), 'frist_s': j.get('frist_s'),
                'zeitueberschreitung_eintritt': j.get('to_entry'), 'zeitueberschreitung_aufrufe': j.get('to_calls'),
                'aufrufe_nach_eintritt': j.get('calls_after_entry'), 'agc_auftraege_nach_eintritt': j.get('agc_after_entry'),
                'freigabe_nach_ms': j.get('wait_ms'), 'haken_ausfuehrungen': len(recs),
                'davon_im_ereignisfaden': len(im_ev), 'ev_tid': ev,
                'tids_der_haken': sorted({r['tid'] for r in recs})}


def eval_r2(res):
    """Endzustand nach pl_radio_worker_stop: zuletzt angeforderte Werte, LO je genau einmal, RX-LO direkt vor TX-LO"""
    j, recs, st = res['j'], res['rec'], files_state(res['phy'])
    d = d_erwartet()
    rxlo = [r for r in recs if r['attr'] == RXLO]
    txlo = [r for r in recs if r['attr'] == TXLO]
    folge = bool(rxlo and txlo) and rxlo[0]['seq'] + 1 == txlo[0]['seq'] and rxlo[0]['tid'] == txlo[0]['tid']
    stats = j.get('stats', [])
    alle_fertig = len(stats) == 3 and all(s['done_seq'] == s['req_seq'] for s in stats)
    w = {'rx_datei': st.get(RX1), 'rx_zuletzt_angefordert': j.get('last_rx'), 'tx1_datei': st.get(TX1),
         'tx1_zuletzt_angefordert': j.get('last_tx'), 'rx_lo_datei': st.get(RXLO), 'rx_lo_soll': DL_LO + d,
         'tx_lo_datei': st.get(TXLO), 'tx_lo_soll': UL_LO + d, 'd': d, 'lo_d_programm': j.get('lo_d'),
         'rx_lo_schreibvorgaenge': len(rxlo), 'tx_lo_schreibvorgaenge': len(txlo), 'rx_lo_direkt_vor_tx_lo': folge,
         'auftraege_angenommen_ausgefuehrt': [(s.get('req_seq'), s.get('n')) for s in stats], 'alle_erledigt': alle_fertig}
    ok = (res['rc'] == 0 and st.get(RX1) == str(j.get('last_rx')) and st.get(TX1) == str(j.get('last_tx')) and
          st.get(RXLO) == str(DL_LO + d) and st.get(TXLO) == str(UL_LO + d) and j.get('lo_d') == d and
          len(rxlo) == 1 and len(txlo) == 1 and folge and alle_fertig)
    return ok, w


def eval_r2c(res):
    j, recs, st = res['j'], res['rec'], files_state(res['phy'])
    rx = [r['val'] for r in recs if r['attr'] == RX1]
    tx = [r['val'] for r in recs if r['attr'] == TX1]
    lo = [(r['attr'], r['val']) for r in recs if r['attr'] in (RXLO, TXLO)]
    ok = (res['rc'] == 0 and j.get('to_entry') == 0 and rx == ['30'] and tx == ['-40'] and st.get(RX1) == '30' and
          st.get(TX1) == '-40' and lo == [(RXLO, str(j.get('req_lo_rx'))), (TXLO, str(j.get('req_lo_tx')))] and
          j.get('rx_done_before_release') == 0)
    return ok, {'angefordert_rx': [10, 20, 30], 'geschrieben_rx': rx, 'angefordert_tx': [-50, -40], 'geschrieben_tx': tx,
                'lo': lo, 'rx_vor_freigabe_erledigt': j.get('rx_done_before_release'),
                'reihenfolge': [r['attr'] for r in recs]}


def eval_r2o(res):
    """Nachschaerfung (Befund X1): Plan-Aufgabe 5 'schreibt er in der Reihenfolge rxgain, txgain, RX-LO, TX-LO'.
    Block 1 = LO A (TX-LO wartet auf den Semaphor), Block 2 = LO B, txgain, rxgain (in dieser Auftragsfolge abgelegt)."""
    j, recs = res['j'], res['rec']
    soll = [(RXLO, str(R2O['a_rx'])), (TXLO, str(R2O['a_tx'])), (RX1, str(R2O['req_rx'])), (TX1, str(R2O['req_tx'])),
            (RXLO, str(R2O['b_rx'])), (TXLO, str(R2O['b_tx']))]
    ist = [(r['attr'], r['val']) for r in recs]
    tids = sorted({r['tid'] for r in recs})
    stats = j.get('stats', [])
    n_je_art = [s.get('n') for s in stats]
    werte_wie_vorgabe = all(j.get(k) == v for k, v in R2O.items())
    ok = (res['rc'] == 0 and j.get('to_entry') == 0 and werte_wie_vorgabe and ist == soll and len(tids) == 1 and
          j.get('main_tid') not in tids and j.get('lo_done_before_release') == 0 and n_je_art == [1, 1, 2] and
          len(stats) == 3 and all(s['done_seq'] == s['req_seq'] for s in stats))
    return ok, {'block2_soll': [a for a, _ in soll[2:]], 'block2_ist': [a for a, _ in ist[2:]],
                'folge_ist': ist, 'gleich_soll': ist == soll, 'tids_der_haken': tids, 'main_tid': j.get('main_tid'),
                'lo_vor_freigabe_erledigt': j.get('lo_done_before_release'), 'ausgefuehrt_je_art': n_je_art,
                'werte_wie_vorgabe': werte_wie_vorgabe}


def eval_r0(res):
    """Nachschaerfung (Befund X2): Plan-Aufgabe 2 'pl_radio_open setzt beide Felder zuerst auf NULL', mit vorbelegtem
    Haken (0xA5), im Fehlpfad (sysfs-Wurzel fehlt) und im Gutpfad"""
    j = res['j']
    ok = (res['rc'] == 0 and j.get('vorbelegt_null_felder') == 0 and j.get('rc_fehlpfad') == -1 and
          j.get('fehlpfad_wr_null') == 1 and j.get('fehlpfad_ctx_null') == 1 and j.get('rc_gutpfad') == 0 and
          j.get('gutpfad_wr_null') == 1 and j.get('gutpfad_ctx_null') == 1 and
          str(j.get('phy_dir', '')).endswith('/iio:device1'))
    return ok, {k: j.get(k) for k in ('vorbelegt_null_felder', 'rc_fehlpfad', 'fehlpfad_wr_null', 'fehlpfad_ctx_null',
                                      'rc_gutpfad', 'gutpfad_wr_null', 'gutpfad_ctx_null', 'phy_dir')}


def eval_r3(res):
    recs, st = res['rec'], files_state(res['phy'])
    mode = [r for r in recs if r['attr'] == MODE]
    tx2 = [r for r in recs if r['attr'] == TX2]
    via, wv = alles_ueber_haken(res['phy'], recs)
    ok = (len(mode) == 1 and mode[0]['val'] == 'manual' and recs and recs[0]['attr'] == MODE and not tx2 and
          st.get(TX2) == 'INIT' and via)
    return ok, {'gain_control_mode_schreibvorgaenge': len(mode), 'erster_schreibvorgang': recs[0]['attr'] if recs else None,
                'out_voltage1_schreibvorgaenge': len(tx2), 'out_voltage1_datei': st.get(TX2),
                'alle_ueber_den_haken': via, 'abweichungen': wv, 'schreibvorgaenge': len(recs)}


def eval_r4(res):
    j = res['j']
    ok = (res['rc'] == 0 and j.get('rc_batch') == 0 and j.get('creator_policy') == SCHED_BATCH and j.get('rc_get') == 0 and
          j.get('worker_policy') == SCHED_OTHER and j.get('worker_prio') == 0)
    return ok, {k: j.get(k) for k in ('rc_batch', 'creator_policy', 'rc_get', 'worker_policy', 'worker_prio')}


def eval_r4p(res):
    """Nachschaerfung (Befund X6): Plan-Aufgabe 5 'Mutex mit PTHREAD_PRIO_INHERIT (pthread_mutexattr_setprotocol)'.
    (a) Protokoll des Attributs beim pthread_mutex_init der Auftragssperre (Mitschnitt, pthread_mutexattr_getprotocol);
    (b) Laufzeit: gesperrt traegt das Futex-Wort die TID des Besitzers (futex(2) 'PI futex value policy'; Maske
    FUTEX_TID_MASK /usr/include/linux/futex.h:165), ein gewoehnlicher glibc-Mutex steht dort auf 1 oder 2."""
    j = res['j']
    tid = j.get('tid_sperrer', 0)
    ok = (res['rc'] == 0 and (j.get('mu_inits_bei_start') or 0) >= 1 and j.get('PTHREAD_PRIO_INHERIT') == PTHREAD_PRIO_INHERIT
          and j.get('mu_protokoll') == PTHREAD_PRIO_INHERIT and tid > 2 and j.get('futex_wort_tid') == tid)
    return ok, {k: j.get(k) for k in ('mu_inits_bei_start', 'mu_protokoll', 'PTHREAD_PRIO_INHERIT', 'PTHREAD_PRIO_NONE',
                                      'futex_wort', 'futex_wort_tid', 'tid_sperrer')}


def guard_modell(start_us, zeiten):
    """Plan-Aufgabe 7 woertlich: erste Pruefung bei start + 100 ms; faellig bei now >= next, dann next = now + 100 ms"""
    nxt, due = start_us + GUARD_US, []
    for t in zeiten:
        if t >= nxt:
            due.append(t)
            nxt = t + GUARD_US
    return due


def eval_r7_jetzt(res):
    """Nachschaerfung (Befund X5): Schritte von 7 ms (treffen das 100-ms-Raster nicht) und eine Luecke von 1 s;
    ein nachholender Waechter (next += 100 ms) weicht in beiden ab"""
    j = res['j']
    soll7 = guard_modell(0, range(0, 2000001, 7000))
    ist7 = j.get('due_7ms_0_2s')
    due_l = set(guard_modell(0, LUECKE))
    soll_l = [1 if t in due_l else 0 for t in LUECKE]
    ok = (res['rc'] == 0 and ist7 == soll7 and j.get('luecke_zeiten') == LUECKE and j.get('luecke_faellig') == soll_l)
    return ok, {'schritt_7ms_ist': (ist7 or [])[:5] + ['…'], 'schritt_7ms_soll': soll7[:5] + ['…'],
                'schritt_7ms_anzahl_ist_soll': [len(ist7 or []), len(soll7)], 'schritt_7ms_gleich': ist7 == soll7,
                'luecke_zeiten_us': j.get('luecke_zeiten'), 'luecke_faellig_ist': j.get('luecke_faellig'),
                'luecke_faellig_soll': soll_l}


def eval_r7_unit(res):
    j = res['j']
    soll_a = [100000 * k for k in range(1, 21)]
    soll_b = [5000000 + 100000 * k for k in range(1, 21)]
    probe = j.get('ok_probe', {})
    p_ok = (probe.get('85890') == 1 and probe.get('85908') == 1 and probe.get('85889') == 0 and probe.get('85909') == 0 and
            probe.get('0') == 0)
    scan_ok = j.get('ok_scan_85000_87000') == list(range(85890, 85909))
    ok = res['rc'] == 0 and j.get('due_1us_0_2s') == soll_a and j.get('due_1ms_5s_7s') == soll_b and p_ok and scan_ok
    return ok, {'faellig_ab_0_schritt_1us': (j.get('due_1us_0_2s') or [])[:3] + ['…'],
                'anzahl_0_2s': len(j.get('due_1us_0_2s') or []), 'gleich_100ms_raster': j.get('due_1us_0_2s') == soll_a,
                'faellig_ab_5s_schritt_1ms_gleich_raster': j.get('due_1ms_5s_7s') == soll_b, 'ok_probe': probe,
                'gutbereich': [min(j.get('ok_scan_85000_87000') or [0]), max(j.get('ok_scan_85000_87000') or [0])],
                'gutbereich_gleich_85890_85908': scan_ok}


# ------------------------------------------------------------------------------------------------ Quelltext
def strip_c(src):
    """Kommentare und Zeichenketten-/Zeicheninhalte durch Leerzeichen ersetzen, Zeilen bleiben erhalten"""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(''.join(ch if ch == '\n' else ' ' for ch in src[i:j]))
            i = j
        elif c in '"\'':
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            out.append(c + ''.join(ch if ch == '\n' else ' ' for ch in src[i + 1:j]) + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


VERBOTEN_NACH_SCHED = re.compile(r'\bpl_radio_(set_rxgain|set_txgain|set_lo|set_manual|set_bw|set_rate|load_fir)\s*\(')


def eval_r5_src(path):
    lines = strip_c(open(path).read()).split('\n')
    idx = [i for i, l in enumerate(lines) if re.search(r'\bsched_setscheduler\s*\(', l)]
    if not idx:
        return False, {'fehler': 'keine Zeile mit sched_setscheduler'}
    nach = [(i + 1, m.group(0)) for i, l in enumerate(lines) if i > idx[0] for m in VERBOTEN_NACH_SCHED.finditer(l)]
    vor = [(i + 1, m.group(0)) for i, l in enumerate(lines) if i < idx[0] for m in VERBOTEN_NACH_SCHED.finditer(l)]
    return not nach, {'zeile_sched_setscheduler': idx[0] + 1, 'aufrufe_danach': nach, 'aufrufe_davor': vor}


def while_body(code):
    m = re.search(r'\bwhile\s*\(\s*!\s*g_stop\s*\)\s*\{', code)
    if not m:
        return None, None
    i, depth = m.end(), 1
    while i < len(code) and depth:
        depth += {'{': 1, '}': -1}.get(code[i], 0)
        i += 1
    return code[m.end():i - 1], code[:m.start()].count('\n') + 1


R7_MUSTER = [
    ('pl_clk_guard_due', r'\bpl_clk_guard_due\s*\('),
    ('lesen HNAP_REG_STAT_LCLK_HZ', r'\bpl_rd\s*\(\s*dev\s*,\s*HNAP_REG_STAT_LCLK_HZ\s*\)'),
    ('schreiben HNAP_REG_CTRL & ~HNAP_CTRL_RF_ENABLE_MASK',
     r'\bpl_wr\s*\(\s*dev\s*,\s*HNAP_REG_CTRL\s*,[^;]*&\s*~\s*HNAP_CTRL_RF_ENABLE_MASK\s*\)\s*;'),
    ('pl_radio_req_txgain(…, PL_TXGAIN_MIN)', r'\bpl_radio_req_txgain\s*\([^;]*,\s*PL_TXGAIN_MIN\s*\)'),
    ('rc = 3', r'\brc\s*=\s*3\s*;'),
]


def eval_r7_src(path):
    body, zeile = while_body(strip_c(open(path).read()))
    if body is None:
        return False, {'fehler': 'while (!g_stop) nicht gefunden'}
    gef = {name: bool(re.search(rx, body)) for name, rx in R7_MUSTER}
    return all(gef.values()), {'while_ab_zeile': zeile, 'gefunden': gef}


# ------------------------------------------------------------------------------------------------ R11 (Ergaenzung)
R11_FAELLE = {
    'A_ue_funk_takt_weg': ('-r ue -d mem -g 40 -t -10 --agc --lo-correct --no-tap', True,
                           {'AP52_LCLK_FAIL_MS': '2500', 'AP52_LCLK_BAD': '85909'}),
    'B_bs_funk_takt_0': ('-r bs -d mem -g 40 -t -10 --no-tap', True, {'AP52_LCLK_FAIL_MS': '300', 'AP52_LCLK_BAD': '0'}),
    'C_ue_funk_raender_sigterm': ('-r ue -d mem -g 40 -t -10 --agc --lo-correct --no-tap', True,
                                  {'AP52_LCLK_ALT': '1', 'AP52_TERM_MS': '2500'}),
    'D_ue_ohne_funk_takt_weg': ('-r ue -d mem -g 40 -t -10 --agc --lo-correct --no-tap', False,
                                {'AP52_LCLK_FAIL_MS': '500', 'AP52_LCLK_BAD': '85909'}),
}
CTRL_START = 0x0F                # rf_enable | tb_run | tx_enable | rx_enable (Attrappe nach dem Start)


def r11_lauf(binp, fall):
    args, funk, env_extra = R11_FAELLE[fall]
    d = os.path.join(os.path.dirname(binp), 'r11_' + fall)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    phy = mk_sysfs(os.path.join(d, 'sysfs')) if funk else None
    env = dict(os.environ, AP52_EV=os.path.join(d, 'ev.tsv'), AP52_REC=os.path.join(d, 'rec.tsv'), AP52_CFO_HZ=str(CFO),
               AP52_SYSFS=os.path.dirname(phy) if phy else '')
    env.update(env_extra)
    if 'AP52_TERM_MS' not in env_extra:            # Notbremse: loest der Waechter nicht aus, endet der Lauf mit SIGTERM
        env['AP52_TERM_MS'] = str(int(env_extra['AP52_LCLK_FAIL_MS']) + 3000)
    t = time.time()
    try:
        p = subprocess.run('%s %s' % (binp, args), shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                           text=True, errors='replace', timeout=120)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = 124, '', 'Zeitueberschreitung 120 s'
    evs = [l.rstrip('\n').split('\t') for l in open(env['AP52_EV'])] if os.path.exists(env['AP52_EV']) else []
    return {'rc': rc, 'stdout': out, 'stderr': err, 'ev': evs, 'rec': read_rec(env['AP52_REC']),
            'phy': phy, 'sek': round(time.time() - t, 2), 'fall': fall}


def eval_r11(r):
    fall, recs, evs, out = r['fall'], r['rec'], r['ev'], r['stdout'].splitlines()
    start = [e for e in evs if e[0] == 'start']
    main_tid = int(start[0][2]) if start else -1
    sched = [e for e in evs if e[0] == 'sched']
    t_sched = int(sched[0][4]) if sched else None
    ctrl = [(int(e[1]), int(e[3])) for e in evs if e[0] == 'ctrl']
    lclk = [(int(e[1]), int(e[2])) for e in evs if e[0] == 'lclk']
    abst = [(b[1] - a[1]) / 1e6 for a, b in zip(lclk, lclk[1:])]
    waechter = [l for l in out if l.startswith('[WAECHTER]')]
    w = {'rc': r['rc'], 'sek': r['sek'], 'ctrl_schreibvorgaenge': [hex(v) for v, _ in ctrl],
         'stat_lclk_lesungen': len(lclk), 'abstand_ms_min_max': [round(min(abst), 3), round(max(abst), 3)] if abst else None,
         'waechter_meldung': waechter, 'haken': len(recs)}
    # dynamisch zu K6: nach sched_setscheduler kein Haken im Hauptfaden (= Ereignisfaden)
    nach_sched_im_haupt = [x['attr'] for x in recs if t_sched is not None and x['tid'] == main_tid and x['t0'] >= t_sched]
    w['haken_im_ereignisfaden_nach_sched'] = {'anzahl': len(nach_sched_im_haupt), 'erste': nach_sched_im_haupt[:3]}
    ok = bool(sched) and not nach_sched_im_haupt and (not abst or min(abst) >= 99.5)
    if fall == 'D_ue_ohne_funk_takt_weg':
        ok = ok and not recs
    else:
        mode = [x for x in recs if x['attr'] == MODE]
        vor_sched = [x['attr'] for x in recs if x['t0'] < (t_sched or 0)]
        tx1 = [x for x in recs if x['attr'] == TX1]
        tx2 = [x for x in recs if x['attr'] == TX2]
        via, _ = alles_ueber_haken(r['phy'], recs)
        w.update({'vor_sched_synchron': vor_sched, 'gain_control_mode': len(mode), 'tx2': len(tx2),
                  'tx1_zuletzt': tx1[-1]['val'] if tx1 else None, 'alle_ueber_den_haken': via})
        ok = (ok and len(mode) == 1 and mode[0]['tid'] == main_tid and vor_sched == [MODE, RX1, TX1] and not tx2 and via)
    if fall.startswith(('A_', 'B_', 'D_')):
        bad = R11_FAELLE[fall][2]['AP52_LCLK_BAD']
        soll_w = '[WAECHTER] STAT_LCLK_HZ %s ausserhalb 85899 +- 9: rf_enable geloescht' % bad
        ok = ok and r['rc'] == 3 and [v for v, _ in ctrl] == [CTRL_START & ~1, 0] and waechter == [soll_w]
        if fall != 'D_ue_ohne_funk_takt_weg':
            t_guard = ctrl[0][1] if ctrl else 0
            tx1 = [x for x in recs if x['attr'] == TX1]
            ok = ok and bool(tx1) and tx1[-1]['val'] == '-89' and tx1[-1]['t0'] >= t_guard
            w['tx1_minus89_nach_ctrl_schreiben'] = bool(tx1) and tx1[-1]['val'] == '-89' and tx1[-1]['t0'] >= t_guard
    if fall.startswith('C_'):
        ok = ok and r['rc'] == 0 and [v for v, _ in ctrl] == [CTRL_START & 1] and not waechter and \
            all(85890 <= v <= 85908 for v, _ in lclk) and len(lclk) >= 20
    if fall.startswith(('A_', 'C_')):
        d = d_erwartet()
        rxlo = [x['val'] for x in recs if x['attr'] == RXLO]
        txlo = [x['val'] for x in recs if x['attr'] == TXLO]
        beauf = [l for l in out if l.startswith('[CLIENT] LO-Nachstimmung um %d Hz beauftragt, CNT_LATE ' % d)]
        fertig = [l for l in out if re.match(r'\[CLIENT\] LO nachgestimmt um %d Hz nach (\d+) ms, CNT_LATE \d+$' % d, l)]
        ms = int(re.search(r'nach (\d+) ms', fertig[0]).group(1)) if fertig else None
        w.update({'lo_beauftragt': beauf, 'lo_fertig': fertig, 'rx_lo': rxlo, 'tx_lo': txlo})
        ok = (ok and rxlo == [str(DL_LO + d)] and txlo == [str(UL_LO + d)] and len(beauf) == 1 and len(fertig) == 1 and
              ms is not None and ms >= 1400)
    return ok, w


# ------------------------------------------------------------------------------------------------ Mutanten (R8)
MUTANTEN = [
    ('M1', 'synchrones Schreiben im req-Aufruf', 'R1a', 'pl_radio.c', [
        ('void pl_radio_req_rxgain(pl_radio_worker *w, int db)\n{\n    if (!w || !w->running) return;\n',
         'void pl_radio_req_rxgain(pl_radio_worker *w, int db)\n{\n    if (!w || !w->running) return;\n'
         '    pl_radio_set_rxgain(w->r, db);\n    return;\n'),
        ('void pl_radio_req_txgain(pl_radio_worker *w, int db)\n{\n    if (!w || !w->running) return;\n',
         'void pl_radio_req_txgain(pl_radio_worker *w, int db)\n{\n    if (!w || !w->running) return;\n'
         '    pl_radio_set_txgain(w->r, db);\n    return;\n'),
        ('void pl_radio_req_lo(pl_radio_worker *w, long long rx_hz, long long tx_hz)\n{\n    if (!w || !w->running) return;\n',
         'void pl_radio_req_lo(pl_radio_worker *w, long long rx_hz, long long tx_hz)\n{\n    if (!w || !w->running) return;\n'
         '    pl_radio_set_lo(w->r, rx_hz, tx_hz);\n    return;\n')]),
    ('M2', 'Modus wieder in set_rxgain', 'R3', 'pl_radio.c', [
        ('    return wr_ll(r, "in_voltage0_hardwaregain", db);',
         '    return wr_attr(r, "in_voltage0_gain_control_mode", "manual") | wr_ll(r, "in_voltage0_hardwaregain", db);')]),
    ('M3', 'txgain schreibt out_voltage1', 'R3', 'pl_radio.c', [
        ('    return wr_ll(r, "out_voltage0_hardwaregain", db);',
         '    return wr_ll(r, "out_voltage0_hardwaregain", db) | wr_ll(r, "out_voltage1_hardwaregain", db);')]),
    ('M4', 'Sperre waehrend des Schreibens gehalten', 'R1a', 'pl_radio.c', [
        ('        pthread_mutex_unlock(&w->mu);                                    /* sysfs nur ohne Sperre */\n', ''),
        ('        pthread_mutex_lock(&w->mu);                                      /* Ergebnis unter der Sperre eintragen */\n',
         '')]),
    ('M5', 'der aeltere Auftrag gewinnt', 'R2', 'pl_radio.c', [
        ('    w->rx_db = db;\n', '    if (!w->rx_valid) w->rx_db = db;\n'),
        ('    w->tx_db = db;\n', '    if (!w->tx_valid) w->tx_db = db;\n'),
        ('    w->lo_rx_hz = rx_hz;\n    w->lo_tx_hz = tx_hz;\n',
         '    if (!w->lo_valid) {\n        w->lo_rx_hz = rx_hz;\n        w->lo_tx_hz = tx_hz;\n    }\n')]),
    ('M6', 'Faden ohne PTHREAD_EXPLICIT_SCHED', 'R4', 'pl_radio.c', [
        ('        e = pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);   /* nie den Vorrang des Erzeugers erben */\n',
         '        e = 0;\n')]),
    ('M7', 'Waechter mit ausschliessender Toleranz', 'R7', 'pl_radio.c', [
        ('return hz >= PL_LCLK_HZ_SOLL - PL_LCLK_HZ_TOL && hz <= PL_LCLK_HZ_SOLL + PL_LCLK_HZ_TOL;',
         'return hz > PL_LCLK_HZ_SOLL - PL_LCLK_HZ_TOL && hz < PL_LCLK_HZ_SOLL + PL_LCLK_HZ_TOL;')]),
    ('M8', 'Waechter nie faellig', 'R7', 'pl_radio.c', [
        ('    if (now_us < g->next_us) return 0;\n', '    if (now_us < g->next_us || 1) return 0;\n')]),
    ('M9', 'Waechter ohne Loeschen von rf_enable', 'R7', 'hnap_pl_main.c', [
        ('                pl_wr(dev, HNAP_REG_CTRL, pl_rd(dev, HNAP_REG_CTRL) & ~HNAP_CTRL_RF_ENABLE_MASK);\n', '')]),
    ('M10', 'Ergaenzung: synchroner rxgain-Schreibvorgang im Ereignisfaden', 'R5', 'hnap_pl_main.c', [
        ('                    int k = pl_radio_frame_ctl(&fc, &w, r, cfo, ue->phy.bs_txgain, ue->phy.bs_rxgain);\n',
         '                    int k = pl_radio_frame_ctl(&fc, &w, r, cfo, ue->phy.bs_txgain, ue->phy.bs_rxgain);\n'
         '                    if (k & 1) pl_radio_set_rxgain(&radio, fc.agc.rxgain);\n')]),
    # Nachschaerfung 2026-11-25: die in der Abnahme ueberlebenden bzw. nur zufaellig erkannten Mutanten X1, X6, X2, X5
    # (scratch/abnahme_ap52/mutanten.py, gleiche Ersetzungen)
    ('M11', 'LO vor den Verstaerkungen im Funkfaden (Abnahme X1)', 'R2', 'pl_radio.c', [
        ('        if (v[PL_RW_RXGAIN]) { t0 = mono_ns(); rc[PL_RW_RXGAIN] = pl_radio_set_rxgain(w->r, rx); dt[PL_RW_RXGAIN] = mono_ns() - t0; }\n'
         '        if (v[PL_RW_TXGAIN]) { t0 = mono_ns(); rc[PL_RW_TXGAIN] = pl_radio_set_txgain(w->r, tx); dt[PL_RW_TXGAIN] = mono_ns() - t0; }\n'
         '        if (v[PL_RW_LO])     { t0 = mono_ns(); rc[PL_RW_LO] = pl_radio_set_lo(w->r, lrx, ltx);   dt[PL_RW_LO] = mono_ns() - t0; }\n',
         '        if (v[PL_RW_LO])     { t0 = mono_ns(); rc[PL_RW_LO] = pl_radio_set_lo(w->r, lrx, ltx);   dt[PL_RW_LO] = mono_ns() - t0; }\n'
         '        if (v[PL_RW_RXGAIN]) { t0 = mono_ns(); rc[PL_RW_RXGAIN] = pl_radio_set_rxgain(w->r, rx); dt[PL_RW_RXGAIN] = mono_ns() - t0; }\n'
         '        if (v[PL_RW_TXGAIN]) { t0 = mono_ns(); rc[PL_RW_TXGAIN] = pl_radio_set_txgain(w->r, tx); dt[PL_RW_TXGAIN] = mono_ns() - t0; }\n')]),
    ('M12', 'Auftragssperre ohne PTHREAD_PRIO_INHERIT (Abnahme X6)', 'R4', 'pl_radio.c', [
        ('    e = pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);\n', '')]),
    ('M13', 'pl_radio_open setzt den Haken nicht auf NULL (Abnahme X2)', 'R3', 'pl_radio.c', [
        ('    r->wr = NULL;\n    r->wr_ctx = NULL;\n', '')]),
    ('M14', 'Waechter nachholend, next += 100 ms (Abnahme X5)', 'R7', 'pl_radio.c', [
        ('    if (now_us < g->next_us) return 0;\n    g->next_us = now_us + PL_CLK_GUARD_US;\n',
         '    if (now_us < g->next_us) return 0;\n    g->next_us += PL_CLK_GUARD_US;\n')]),
]


def mutant_bauen(mid, datei, ersetz):
    d = os.path.join(B, 'mut', mid)
    if os.path.isdir(d):
        shutil.rmtree(d)
    os.makedirs(d)
    src = open(os.path.join(SW, datei)).read()
    for alt, neu in ersetz:
        n = src.count(alt)
        if n != 1:
            return None, 'Ersetzung nicht eindeutig (%d Treffer): %r' % (n, alt[:60])
        src = src.replace(alt, neu)
    pr = os.path.join(SW, 'pl_radio.c')
    mn = os.path.join(SW, 'hnap_pl_main.c')
    ziel = os.path.join(d, datei)
    open(ziel, 'w').write(src)
    if datei == 'pl_radio.c':
        pr = ziel
    else:
        mn = ziel
    b = build(os.path.join(d, 'bin'), pr, mn)
    return b, ziel


def gruppe_pruefen(gruppe, b, ziel_src=None):
    """eine Gruppe mit den Programmen aus b ausfuehren; Rueckgabe (ok, wert)"""
    chk = os.path.join(b['bin'], 'ap52_check')
    mainb = os.path.join(b['bin'], 'ap52_main')
    if gruppe == 'R1a':
        return eval_r1a(lauf(chk, 'r1a', 'r1a', '%r %d %d' % (CFO, R1A_FRIST_S, R1A_MIN_CALLS), timeout=300))
    if gruppe == 'R2':
        o1, w1 = eval_r2c(lauf(chk, 'r2c', 'r2c', ''))
        o2, w2 = eval_r2(lauf(chk, 'r1a', 'r1a_r2', '%r %d %d' % (CFO, R1A_FRIST_S, R1A_MIN_CALLS), timeout=300))
        o3, w3 = eval_r2o(lauf(chk, 'r2o', 'r2o', ''))                 # Nachschaerfung (X1)
        return o1 and o2 and o3, {'r2c': w1, 'r1a_endzustand': w2, 'r2o_reihenfolge': o3, 'r2o': w3}
    if gruppe == 'R3':
        o1, w1 = eval_r3(lauf(chk, 'r1a', 'r1a_r3', '%r %d %d' % (CFO, R1A_FRIST_S, R1A_MIN_CALLS), timeout=300))
        o2, w2 = eval_r0(lauf(chk, 'r0', 'r0', ''))                    # Nachschaerfung (X2)
        return o1 and o2, {'r1a_r3': o1, 'r1a_r3_wert': w1, 'r0_haken_null': o2, 'r0': w2}
    if gruppe == 'R4':
        r4 = lauf(chk, 'r4', 'r4', '')
        o1, w1 = eval_r4(r4)
        o2, w2 = eval_r4p(r4)                                          # Nachschaerfung (X6)
        return o1 and o2, {'sched_other': o1, 'sched_wert': w1, 'prio_inherit': o2, 'prio_wert': w2}
    if gruppe == 'R7':
        r7 = lauf(chk, 'r7', 'r7', '')
        o1, w1 = eval_r7_unit(r7)
        o4, w4 = eval_r7_jetzt(r7)                                     # Nachschaerfung (X5)
        o2, w2 = eval_r7_src(ziel_src or os.path.join(SW, 'hnap_pl_main.c'))
        o3, w3 = eval_r11(r11_lauf(mainb, 'A_ue_funk_takt_weg'))
        return o1 and o4 and o2, {'einheit': o1, 'nicht_nachholend': o4, 'quelltext': o2, 'quelltext_wert': w2,
                                  'r11_A_info': o3}
    if gruppe == 'R5':
        o1, w1 = eval_r5_src(ziel_src or os.path.join(SW, 'hnap_pl_main.c'))
        o2, w2 = eval_r11(r11_lauf(mainb, 'A_ue_funk_takt_weg'))
        return o1 and o2, {'quelltext': o1, 'quelltext_wert': w1, 'r11_A': o2,
                           'haken_im_ereignisfaden_nach_sched': w2.get('haken_im_ereignisfaden_nach_sched')}
    raise ValueError(gruppe)


# ------------------------------------------------------------------------------------------------ R10: K12-Teilpruefung
def k12_teil():
    w = {}
    t = time.time()
    rc, o = sh('sh "%s" "%s" sw/pl_radio.c sw/pl_radio.h sw/hnap_pl_main.c' % (OVERLAY, ZIEL), cwd=F_HAUPT, timeout=3600)
    last = (o.strip().splitlines() or [''])[-1]
    w['overlay'] = {'rc': rc, 'letzte_zeile': last[:200], 'sek': round(time.time() - t, 1)}
    ok_ov = rc == 0 and last.startswith('OVERLAY OK')
    T = os.path.join(ZIEL, 'tree')
    TS = os.path.join(T, 'sw')
    HN = os.path.join(ZIEL, 'HNAP4PlutoSDR')
    S2 = os.path.join(HN, 'src')
    gleich = ok_ov and all(filecmp.cmp(os.path.join(SW, f), os.path.join(TS, f), shallow=False)
                           for f in ('pl_radio.c', 'pl_radio.h', 'hnap_pl_main.c'))
    w['drei_dateien_gleich_dem_geprueften_baum'] = gleich
    if not ok_ov:
        return False, w
    # (a) drei Bauarten, Warnungsfilter wie run_ap50.py:70-72
    res = {}
    for name, args in (('nativ', ''), ('patch', 'PATCHED=1'), ('statisch', 'STATIC_LIQUID=1')):
        rc, o = sh('make -C "%s" -B %s' % (TS, args), timeout=1200)
        own = [l for l in o.splitlines() if ('warning' in l or 'error' in l) and '/HNAP4PlutoSDR/' not in l
               and 'mac_bs_patched.c' not in l]
        res[name] = (rc, len(own), own[:3])
    ok_a = all(rc == 0 and nw == 0 for rc, nw, _ in res.values())
    w['bau'] = res
    # (b) nm wie run_ap50.py:76-79
    rc, o = sh('nm "%s"' % os.path.join(TS, 'build', 'native_static', 'hnap_pl'))
    syms = [l.split()[-1] for l in o.splitlines() if 'ofdmframesync' in l]
    ok_b = rc == 0 and syms == ['ofdmframesync_destroy']
    w['nm_ofdmframesync'] = syms
    # (c) ARM wie run_ap50.py:80-115
    srcs = [os.path.join(TS, f) for f in ('phy_pl_bs.c', 'phy_pl_ue.c', 'pl_common.c', 'pl_tbs.c', 'pl_fs_shim.c',
                                          'pl_event_loop.c', 'pl_radio.c', 'pl_io_uio.c', 'hnap_pl_main.c',
                                          'tools/hnap_tools.c', 'tools/hnapctl.c', 'tools/iqcap.c', 'tools/iqplay.c')]
    srcs += [os.path.join(S2, 'mac', f) for f in ('mac_bs.c', 'mac_ue.c', 'mac_channels.c', 'mac_messages.c',
                                                  'mac_common.c', 'mac_fragmentation.c', 'tap_dev.c')]
    srcs += [os.path.join(S2, 'util', f) for f in ('log.c', 'ringbuf.c')]
    od = os.path.join(ZIEL, 'k12', 'arm')
    if os.path.isdir(od):
        shutil.rmtree(od)
    os.makedirs(od)
    prefix = os.path.join(T, 'ref', 'prefix')
    fails = []
    for f in srcs:
        rc, o = sh('%s -std=gnu11 -O2 -fcommon -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -DMAC_ENABLE_TAP_DEV '
                   '-I%s -I%s/tools -I%s -I%s -I%s/mac -I%s/phy -I%s/platform -I%s/util -I%s/include -c "%s" -o "%s"' %
                   (ARM_CC, TS, TS, HN, S2, S2, S2, S2, S2, prefix, f, os.path.join(od, os.path.basename(f) + '.o')))
        if rc:
            fails.append((os.path.basename(f), o.splitlines()[:2]))
    L = os.path.join(T, 'ref', 'src', 'liquid-dsp')
    for f in ('src/fec/src/crc.c', 'src/utility/src/byte_utilities.c'):
        rc, o = sh('%s -std=gnu11 -O2 -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -I%s -I%s/include -c %s/%s -o %s/liquid_%s.o' %
                   (ARM_CC, L, L, L, f, od, os.path.basename(f)[:-2]))
        if rc:
            fails.append((f, o.splitlines()[:2]))
    objs = ' '.join(os.path.join(od, x) for x in sorted(os.listdir(od)) if x.endswith('.o') and
                    not x.startswith(('hnapctl', 'iqcap', 'iqplay', 'hnap_tools')))
    rc, o = sh('%s -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -o %s/hnap_pl %s -lm -lpthread -ldl && file %s/hnap_pl' %
               (ARM_CC, od, objs, od))
    linked = {'hnap_pl': rc == 0 and 'ARM' in o}
    for tl in ('hnapctl', 'iqcap', 'iqplay'):
        rc2, o2 = sh('%s -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -o %s/%s %s/%s.c.o %s/hnap_tools.c.o %s/pl_io_uio.c.o' %
                     (ARM_CC, od, tl, od, tl, od, od))
        linked[tl] = rc2 == 0
    ok_c = os.path.exists(ARM_CC) and len(srcs) == 22 and not fails and all(linked.values())
    w['arm'] = {'quellen': len(srcs), 'fehler': fails, 'gebunden': linked}
    # (d) radio_check wie run_ap50.py:196-198
    rc, o = sh('gcc -std=gnu11 -O2 -I%s -o %s/radio_check %s/tb/ap50/unit/radio_check.c %s/pl_radio.c -lm && %s/radio_check' %
               (TS, od, T, TS, od))
    ok_d = rc == 0 and 'RESULT PASS' in o
    w['radio_check'] = o.strip().splitlines()[-1:]
    w['sek'] = round(time.time() - t, 1)
    return ok_ov and gleich and ok_a and ok_b and ok_c and ok_d, w


# ------------------------------------------------------------------------------------------------ K12: rtl/
def sha_datei(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def rtl_bezug():
    ref = {}
    for line in open(BEZUG, encoding='utf-8', errors='surrogateescape'):
        line = line.rstrip('\n')
        if '  ' not in line:
            continue
        h, p = line.split('  ', 1)
        if p.startswith('./rtl/'):
            ref[p] = h
    return ref


def rtl_ist():
    ist = {}
    root = os.path.join(FPGA, 'rtl')
    for dp, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ('build', '.run_all'))     # find -path '*/build' -prune
        for fn in files:
            p = os.path.join(dp, fn)
            if os.path.islink(p) or not os.path.isfile(p) or fn in ('build', '.run_all'):
                continue
            ist['./' + os.path.relpath(p, FPGA)] = sha_datei(p)
    return ist


def rtl_vergleich(ref, ist):
    neu = sorted(set(ist) - set(ref))
    fehlt = sorted(set(ref) - set(ist))
    anders = sorted(p for p in set(ref) & set(ist) if ref[p] != ist[p])
    return not neu and not fehlt and not anders and len(ref) > 0, {'dateien_bezug': len(ref), 'dateien_ist': len(ist),
                                                                    'neu': neu[:5], 'fehlt': fehlt[:5], 'anders': anders[:5]}


# ------------------------------------------------------------------------------------------------ Hauptablauf
def main():
    os.makedirs(B, exist_ok=True)
    gruppen_env = os.environ.get('AP52_GRUPPEN', '').strip()
    ohne_sperre = os.environ.get('AP52_OHNE_SPERRE', '') == '1'
    entwicklung = bool(gruppen_env) or ohne_sperre
    gruppen = set(g.strip() for g in gruppen_env.split(',') if g.strip()) or None

    def an(g):
        return gruppen is None or g in gruppen

    gehalten, sw_ = sperre_gehalten()
    if not gehalten and not ohne_sperre:
        print('run_ap52.py: nicht unter der Sperre %s gestartet (%s). Aufruf: flock %s make -C tb/ap52 all' %
              (LOCK, sw_, LOCK), flush=True)
        return 2
    add('K12', 'S', 'lauf_unter_der_sperre_schwer_lock', gehalten, sw_, hart=not ohne_sperre)
    meta = {'beginn': time.strftime('%Y-%m-%d %H:%M:%S'), 'baum': FPGA, 'cwd': os.getcwd(), 'entwicklung': entwicklung,
            'gcc': sh('gcc --version')[1].splitlines()[0], 'glibc': sh('ldd --version')[1].splitlines()[0],
            'nproc': os.cpu_count(), 'ulimit_r': sh('ulimit -r')[1].strip()}

    # ---------------------------------------------------------------- Bau
    b = build(os.path.join(B, 'bin'), os.path.join(SW, 'pl_radio.c'), os.path.join(SW, 'hnap_pl_main.c'))
    add('B', 'B', 'pruefprogramme_uebersetzt_ohne_meldung', b['ok'], {'ap52_check': b['check'], 'ap52_main': b['main']})
    chk = os.path.join(b['bin'], 'ap52_check')
    mainb = os.path.join(b['bin'], 'ap52_main')
    res = {}

    # ---------------------------------------------------------------- R1a, R2, R3 (deterministisch)
    if an('R1a') or an('R2') or an('R3'):
        res['r1a'] = lauf(chk, 'r1a', 'r1a', '%r %d %d' % (CFO, R1A_FRIST_S, R1A_MIN_CALLS), timeout=300)
        add('K1', 'R1a', 'tx_lo_blockiert_1000_aufrufe_samt_agc_kein_haken_im_ereignisfaden', *eval_r1a(res['r1a']))
    if an('R2'):
        res['r2c'] = lauf(chk, 'r2c', 'r2c', '')
        add('K3', 'R2', 'zusammenfassung_neuer_auftrag_ueberschreibt_alten', *eval_r2c(res['r2c']))
        add('K3', 'R2', 'endzustand_nach_stop_r1a', *eval_r2(res['r1a']))
        res['r2o'] = lauf(chk, 'r2o', 'r2o', '')
        add('E', 'R2', 'reihenfolge_im_auftragsblock_rxgain_txgain_rxlo_txlo', *eval_r2o(res['r2o']))
    if an('R3'):
        add('K4', 'R3', 'modus_einmal_tx2_nie_alles_ueber_haken_r1a', *eval_r3(res['r1a']))
        res['r0'] = lauf(chk, 'r0', 'r0', '')
        add('E', 'R3', 'pl_radio_open_setzt_haken_auf_null_vorbelegt', *eval_r0(res['r0']))
    if an('R4'):
        res['r4'] = lauf(chk, 'r4', 'r4', '')
        add('K5', 'R4', 'funkfaden_sched_other_bei_sched_batch_erzeuger', *eval_r4(res['r4']))
        add('E', 'R4', 'auftragssperre_pthread_prio_inherit', *eval_r4p(res['r4']))

    # ---------------------------------------------------------------- R1b (Wanduhr)
    if an('R1b'):
        la_vor = loadavg()
        res['r1b'] = lauf(chk, 'r1b', 'r1b', '%r %d' % (CFO, R1B_TICKS), timeout=300)
        la_nach = loadavg()
        r = res['r1b']
        ticks = []
        if os.path.exists(r['ticks_path']):
            ticks = [tuple(int(x) for x in l.split()) for l in open(r['ticks_path']) if l.strip()]
        late = [t[1] / 1e6 for t in ticks]
        dur = [t[2] / 1e6 for t in ticks]
        agc_frames = sum(1 for t in ticks if t[3] & 1)
        lo_idx = [t[0] for t in ticks if t[3] & 2]
        recs = r['rec']
        ev = r['j'].get('ev_tid', 0)

        def mind(attr):
            v = [(x['t1'] - x['t0']) / 1e6 for x in recs if x['attr'] == attr]
            return round(min(v), 3) if v else None
        verz = {'gain_control_mode_ms': mind(MODE), 'rx_hardwaregain_ms': mind(RX1), 'tx1_hardwaregain_ms': mind(TX1),
                'rx_lo_ms': mind(RXLO), 'tx_lo_ms': mind(TXLO)}
        verz_ok = (verz['gain_control_mode_ms'] or 0) >= 7 and (verz['rx_hardwaregain_ms'] or 0) >= 7 and \
            (verz['tx1_hardwaregain_ms'] or 0) >= 7 and (verz['rx_lo_ms'] or 0) >= 21 and (verz['tx_lo_ms'] or 0) >= 1400
        im_ev = [x['attr'] for x in recs if x['tid'] == ev]
        w = {'aufrufe': len(ticks), 'groesste_dauer_ms': round(max(dur), 4) if dur else None,
             'median_dauer_ms': round(statistics.median(dur), 5) if dur else None,
             'groesste_verspaetung_ms': round(max(late), 4) if late else None,
             'median_verspaetung_ms': round(statistics.median(late), 4) if late else None,
             'frames_mit_agc_auftrag': agc_frames, 'lo_auftrag_bei_aufruf': lo_idx,
             'verzoegerungen_eingespeist_min': verz, 'haken_im_ereignisfaden': len(im_ev),
             'sched_fifo_rc': r['j'].get('fifo_rc'), 'ereignisfaden_policy': r['j'].get('ev_policy'),
             'loadavg_vor': la_vor, 'loadavg_nach': la_nach, 'lauf_ms': r['j'].get('lauf_ms'), 'stop_ms': r['j'].get('stop_ms')}
        ok = (r['rc'] == 0 and len(ticks) >= R1B_TICKS and dur and max(dur) <= R1B_MAX_MS and
              statistics.median(dur) <= R1B_MEDIAN_MS and max(late) <= R1B_LATE_MS and agc_frames >= R1B_MIN_AGC and
              lo_idx == [15] and verz_ok and not im_ev)
        add('K2', 'R1b', 'wanduhr_1ms_raster_dauer_median_verspaetung', ok, w)
        if an('R2'):
            add('K3', 'R2', 'endzustand_nach_stop_r1b', *eval_r2(r))
        if an('R3'):
            add('K4', 'R3', 'modus_einmal_tx2_nie_alles_ueber_haken_r1b', *eval_r3(r))
        meta['loadavg_vor_r1b'], meta['loadavg_nach_r1b'] = la_vor, la_nach

    # ---------------------------------------------------------------- R5 Quelltext
    if an('R5'):
        add('K6', 'R5', 'nach_sched_setscheduler_kein_synchroner_radio_aufruf',
            *eval_r5_src(os.path.join(SW, 'hnap_pl_main.c')))

    # ---------------------------------------------------------------- R6 radio_check wie run_ap50.py:196
    if an('R6'):
        rc, o = sh('gcc -std=gnu11 -O2 -I%s -o %s/radio_check %s/tb/ap50/unit/radio_check.c %s/pl_radio.c -lm && %s/radio_check' %
                   (SW, B, FPGA, SW, B))
        add('K7', 'R6', 'radio_check_mit_neuem_pl_radio_c', rc == 0 and 'RESULT PASS' in o, o.strip().splitlines()[-1:])

    # ---------------------------------------------------------------- R7 Taktwaechter
    if an('R7'):
        res['r7'] = lauf(chk, 'r7', 'r7', '')
        add('K8', 'R7', 'waechter_faellig_100ms_und_fenster_85890_85908', *eval_r7_unit(res['r7']))
        add('E', 'R7', 'waechter_next_gleich_now_plus_100ms_nicht_nachholend', *eval_r7_jetzt(res['r7']))
        add('K8', 'R7', 'waechter_in_der_while_schleife_quelltext', *eval_r7_src(os.path.join(SW, 'hnap_pl_main.c')))

    # ---------------------------------------------------------------- R11 Ergaenzung: hnap_pl_main.c mit Attrappen
    if an('R11'):
        for fall in R11_FAELLE:
            add('E', 'R11', 'hnap_pl_main_' + fall, *eval_r11(r11_lauf(mainb, fall)))

    # ---------------------------------------------------------------- R9 Syntax und Entfall
    if an('R9'):
        rs = {}
        for f in ('pl_radio.c', 'hnap_pl_main.c'):
            rc, o = sh('gcc -std=gnu11 -Wall -Wextra -Werror -fsyntax-only %s %s' % (cflags_hnap(), os.path.join(SW, f)))
            rs[f] = (rc, o.strip()[:300])
        add('K10', 'R9', 'syntax_wall_wextra_werror_ohne_meldung', all(rc == 0 and not o for rc, o in rs.values()), rs)
        treffer = {}
        for f in ('pl_radio.c', 'pl_radio.h'):
            txt = open(os.path.join(SW, f)).read()
            treffer[f] = [m for m in ('pl_adi_setup', 'PL_ADI_') if m in txt] + (['0x251'] if '0x251' in txt.lower() else [])
        add('K10', 'R9', 'pl_adi_setup_PL_ADI_0x251_entfallen', not any(treffer.values()), treffer)

    # ---------------------------------------------------------------- R8 Mutanten
    if an('R8'):
        nur = set(x for x in os.environ.get('AP52_MUTANTEN', '').split(',') if x) if entwicklung else set()
        for mid, titel, gruppe, datei, ersetz in MUTANTEN:
            if nur and mid not in nur:
                continue
            bm, ziel = mutant_bauen(mid, datei, ersetz)
            if bm is None or not bm['ok']:
                add('K9', 'R8', '%s_%s' % (mid, titel), False, {'bau': ziel if bm is None else (bm['check'], bm['main'])})
                continue
            t = time.time()
            ok, w = gruppe_pruefen(gruppe, bm, ziel_src=ziel if datei == 'hnap_pl_main.c' else None)
            add('K9', 'R8', '%s_%s' % (mid, titel), not ok, {'gruppe': gruppe, 'gruppe_meldet': 'PASS' if ok else 'FAIL',
                                                             'sek': round(time.time() - t, 1), 'wert': w})

    # ---------------------------------------------------------------- Gegenproben der Pruefer (G)
    if an('G'):
        src = open(os.path.join(SW, 'hnap_pl_main.c')).read()
        g1 = os.path.join(B, 'g1_hnap_pl_main.c')
        alt = '    int rc = 0, lo_reported = 0;\n'
        open(g1, 'w').write(src.replace(alt, alt + '    pl_radio_set_lo(&radio, 1, 2);\n', 1))
        ok1, w1 = eval_r5_src(g1)
        g2 = os.path.join(B, 'g2_hnap_pl_main.c')
        open(g2, 'w').write(src.replace(alt, alt + '    /* pl_radio_set_lo(&radio, 1, 2); */ printf("pl_radio_set_rxgain(");\n', 1))
        ok2, w2 = eval_r5_src(g2)
        add('G', 'G', 'G1_r5_erkennt_set_lo_nach_sched', src.count(alt) == 1 and not ok1, w1)
        add('G', 'G', 'G2_r5_ignoriert_kommentar_und_zeichenkette', src.count(alt) == 1 and ok2, w2)
        ref = rtl_bezug()
        ist = dict(ref)
        if ist:
            p0 = sorted(ist)[0]
            ist[p0] = '0' * 64
        okg, wg = rtl_vergleich(ref, ist)
        add('G', 'G', 'G3_rtl_vergleich_erkennt_geaenderte_pruefsumme', bool(ref) and not okg, wg)
        if 'r1a' in res:
            d = os.path.join(B, 'g4')
            if os.path.isdir(d):
                shutil.rmtree(d)
            shutil.copytree(os.path.dirname(res['r1a']['phy']), d)
            open(os.path.join(d, 'iio:device1', TX2), 'w').write('-10')
            ok4, w4 = alles_ueber_haken(os.path.join(d, 'iio:device1'), res['r1a']['rec'])
            add('G', 'G', 'G4_schreiben_am_haken_vorbei_erkannt', not ok4, w4)
        probe = os.path.join(B, 'g5.lock')
        open(probe, 'w').close()
        rc, o = sh('flock -n "%s" env PYTHONDONTWRITEBYTECODE=1 python3 -c "import sys; sys.path.insert(0, %r); import run_ap52 as m; '
                   'print(m.sperre_gehalten(%r)[0])"' % (probe, HERE, probe))
        frei, _ = sperre_gehalten(probe)
        add('G', 'G', 'G5_sperrpruefung_gehalten_und_nicht_gehalten', rc == 0 and o.strip() == 'True' and not frei,
            {'unter_flock': o.strip(), 'ohne_flock': frei})

    # ---------------------------------------------------------------- R10 K12-Teilpruefung (Overlay)
    if an('R10'):
        add('K11', 'R10', 'k12_teilpruefung_overlay_scratch_ap52', *k12_teil())

    # ---------------------------------------------------------------- K12 rtl/
    if an('K12'):
        add('K12', 'S', 'rtl_sha256_gleich_sha_quellen_nach', *rtl_vergleich(rtl_bezug(), rtl_ist()))

    # ---------------------------------------------------------------- Ergebnis
    hart = [c for c in CHECKS if c['hart']]
    failed = [c for c in hart if not c['ok']]
    secs = int(time.time() - T0)
    meta['ende'] = time.strftime('%Y-%m-%d %H:%M:%S')
    summary = {'sekunden': secs, 'meta': meta, 'checks': CHECKS}
    json.dump(summary, open(os.path.join(B, 'summary.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    import ap52_report
    txt = ap52_report.protokoll(summary, voll=not entwicklung)
    open(os.path.join(B, 'protokoll.md'), 'w').write(txt)
    if not entwicklung:
        open(os.path.join(HERE, 'RESULT.md'), 'w').write(txt)
    print('HNAP_TB_RESULT ap52 %s checks=%d failed=%d secs=%d%s' %
          ('PASS' if not failed and not entwicklung else 'FAIL', len(hart), len(failed), secs,
           ' (Entwicklungslauf, zaehlt nicht)' if entwicklung else ''), flush=True)
    return 0 if not failed and not entwicklung else 1


if __name__ == '__main__':
    sys.exit(main())
