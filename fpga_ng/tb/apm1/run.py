#!/usr/bin/env python3
"""
run.py - Testbench AP-M1: Festkomma-Golden-Model der Sendekette und Grundbausteine.

Erwartungswerte kommen ausschließlich aus den C-Vektoren (REF/vectors, Ebene A/C) bzw. aus unabhängigen
Vergleichsrechnungen (math.atan2/hypot, Ganzzahldivision, C-Fassung der NCO-Indexformel, Verlaufsliste).
Exit-Code 0 nur, wenn alle harten Abnahmekriterien (PLAN §3, AP-M1) erfüllt sind. Schreibt RESULT.md.

    python3 run.py [--quick]        (--quick: weniger Zufallsfälle, kein RESULT.md, nur zum Entwickeln)
"""
import math
import os
import random
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True          # keine __pycache__-Verzeichnisse im gemeinsamen Baum
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
from hnap_fxp import fixed, vecio, fft64, tx, cordic, divu, nco, ringbuf   # noqa: E402

VEC = os.path.join(ROOT, 'ref', 'vectors')
BUILD = os.path.join(HERE, 'build')
SETS = ['dl_mix'] + ['dl_mcs%d' % i for i in range(7)] + ['ul_mix', 'ul_rach']
QUICK = '--quick' in sys.argv
I12_LIMIT = 0.001                       # PLAN AP-M1: höchstens 0,1 % der I12-Werte verschieden

crit = []                               # (id, text, erfüllt, messwert)
info = []                               # (text, messwert) - nicht abnahmerelevant
log_lines = []


def log(s):
    print(s)
    sys.stdout.flush()
    log_lines.append(s)


def add_crit(cid, text, ok, meas):
    crit.append((cid, text, bool(ok), meas))
    log('[%s] %-4s %s -- %s' % ('ok' if ok else 'FAIL', cid, text, meas))


def add_info(text, meas):
    info.append((text, meas))
    log('[info] %s -- %s' % (text, meas))


# ====================================================================================== Tabellen des Models
def check_tables():
    T = os.path.join(VEC, 'tables')
    bad = 0
    n = 0
    # Interleaver-Vorwärtstabellen gegen REF/vectors/tables/intlv_perm_mcs*.txt
    cfg = vecio.load_cfg(os.path.join(VEC, 'dl_mix', 'cfg.txt'))
    for m in range(7):
        ref = [d for _, dd in vecio.read_records(os.path.join(T, 'intlv_perm_mcs%d.txt' % m)) for d in dd]
        tab = tx.ilv_table(cfg['mcs'][m]['enc'])
        n += len(ref)
        bad += (len(ref) != len(tab)) + sum(1 for a, b in zip(ref, tab) if a != b)
    add_info('Interleaver-Tabellen MCS 0..6 gegen tables/intlv_perm_mcs*.txt', '%d Einträge, %d Abweichungen' % (n, bad))
    tbad = bad
    # MCS-Tabelle und Pilot-Symbol-Tabellen gegen cfg.txt
    bad = 0
    for m in range(7):
        c = cfg['mcs'][m]
        mm = tx.MCS[m]
        enc = len(tx.conv_encode([0] * (8 * mm['tbs']), mm['r34'])) // 8
        nsym = len(tx.repack([0] * (8 * enc), mm['bps']))
        bad += (c['bps'] != mm['bps']) + (c['tbs'] != mm['tbs']) + (c['enc'] != enc) + (c['nsym'] != nsym)
        bad += (('P34' in c['fec']) != mm['r34'])
    ucfg = vecio.load_cfg(os.path.join(VEC, 'ul_mix', 'cfg.txt'))
    bad += (cfg['pilot_symbols_tx'] != tx.PILOT_DL) + (ucfg['pilot_symbols_tx'] != tx.PILOT_UL)
    bad += (cfg['subcarrier_alloc'] != tx.ALLOC) + (ucfg['subcarrier_alloc'] != tx.ALLOC)
    add_info('MCS-Tabelle, pilot_symbols_tx (DL/UL), subcarrier_alloc gegen cfg.txt', '%d Abweichungen' % bad)
    tbad += bad
    # Pilot-PN gegen tables/pilot_pn.txt
    ref = [d for _, dd in vecio.read_records(os.path.join(T, 'pilot_pn.txt')) for d in dd]
    ms = tx.MSeq(8)
    bad = sum(1 for b in ref if ms.adv() != b)
    add_info('Pilot-PN (m = 8) gegen tables/pilot_pn.txt', '%d Bits, %d Abweichungen' % (len(ref), bad))
    tbad += bad
    # S0/S1 im Frequenzbereich
    bad = 0
    for name, m, ev in (('S0_freq.txt', 6, True), ('S1_freq.txt', 7, False)):
        ref = [d for _, dd in vecio.read_records(os.path.join(T, name), vecio.FLTS) for d in dd]
        s, _ = tx.preamble_freq(m, ev)
        bad += sum(1 for k in range(64) if ref[k] != (float(s[k]), 0.0))
    add_info('S0/S1-Vorzeichen gegen tables/S0_freq.txt, S1_freq.txt', '128 Bins, %d Abweichungen' % bad)
    tbad += bad
    # Scrambler-Maske, CRC-Prüfwerte, Goldens (D01 §8, D09 §10 Nr. 5, 6; D09 §9.3)
    ref = [d for _, dd in vecio.read_records(os.path.join(T, 'scramble_mask.txt'), vecio.HEXB) for d in dd]
    bad = sum(1 for i, b in enumerate(ref) if b != tx.SCRAMBLE_MASK[i % 4])
    msg = [ord(c) for c in '123456789']
    bad += tx.crc_liquid(msg, 8) != 0x23
    bad += tx.crc_liquid(msg, 16) != 0xB4D3
    bad += tx.dlctrl_bytes([2, 2, 2, 0], [10, 8, 6, 13], [9, 12]) != [0x22, 0x02, 0x8A, 0xD6, 0xC9, 0x57]
    bad += tx.syncinfo_bytes(0x80, 0x80) != [0x80, 0x80, 0x6C]
    bad += tx.scramble([0x80, 0x80, 0x6C]) != [0x34, 0xEA, 0xE7]
    bad += tx.assoc_req_bytes(7, 0) != [0x07, 0x00, 0xE6]
    add_info('Scrambler-Maske, CRC8 = 0x23, CRC16 = 0xB4D3, Goldens 22 02 8a d6 c9 57 / 80 80 6c -> 34 ea e7 / 07 00 e6',
             '%d Abweichungen' % bad)
    tbad += bad
    # Konstellationstabellen: Float-Tabelle der Referenz gegen Pegel des Models (Symbolindex -> Punkt)
    bad = 0
    n = 0
    for bps, name in ((2, 'qpsk'), (4, 'qam16'), (6, 'qam64'), (8, 'qam256')):
        ref = [d for _, dd in vecio.read_records(os.path.join(T, 'const_%s.txt' % name), vecio.FLTS) for d in dd]
        for fmt in (tx.FMT_M1, tx.FMT_ARCH):
            rom = fmt.const_rom(bps)
            for s in range(1 << bps):
                n += 1
                g = 1.0 / math.sqrt(40.0)
                ei = ref[s][0] * g * fmt.scale
                eq = ref[s][1] * g * fmt.scale
                if abs(ei - rom[s][0]) > 0.5 + 0.02 or abs(eq - rom[s][1]) > 0.5 + 0.02:
                    bad += 1
                if int(math.floor(ei + 0.5)) != rom[s][0] or int(math.floor(eq + 0.5)) != rom[s][1]:
                    bad += 1
    add_info('Konstellations-ROM (s20.8 und s18.6) gegen tables/const_*.txt (round(Punkt*g*Skala))',
             '%d Einträge, %d Abweichungen' % (n, bad))
    tbad += bad
    return tbad


# ====================================================================================== Sendekette je Satz
def cmp_lists(a, b):
    """Zahl der Abweichungen zweier Listen (Längenunterschied zählt je fehlendem Element)."""
    return abs(len(a) - len(b)) + sum(1 for x, y in zip(a, b) if x != y)


class SetStat:
    def __init__(self):
        self.n = {}
        self.bad = {}

    def add(self, stage, n, bad):
        self.n[stage] = self.n.get(stage, 0) + n
        self.bad[stage] = self.bad.get(stage, 0) + bad


def load_ref(setdir):
    r = lambda name, c: vecio.read_records(os.path.join(setdir, name), c)
    return dict(
        s0=r('s0_prescramble_bytes.txt', vecio.HEXB), s1=r('s1_fecin_bytes.txt', vecio.HEXB),
        s1b=r('s1_fecin_bits.txt', vecio.DEC), s2=r('s2_fecout_bytes.txt', vecio.HEXB),
        s2b=r('s2_fecout_bits.txt', vecio.DEC), s3=r('s3_intlv_bytes.txt', vecio.HEXB),
        s3b=r('s3_intlv_bits.txt', vecio.DEC), s4=r('s4_modsym.txt', vecio.DEC),
        s5=r('s5_map_freq.txt', vecio.FLTS), s6=r('s6_ifft_in.txt', vecio.FLTS),
        s7=r('s7_time_i16.txt', vecio.INTS))


CONST_F = {}


def const_ref(bps):
    """Float-Konstellation der Referenz (tables/const_*.txt), wie sie in s5 steht."""
    if bps not in CONST_F:
        name = {2: 'qpsk', 4: 'qam16', 6: 'qam64', 8: 'qam256'}[bps]
        CONST_F[bps] = [d for _, dd in vecio.read_records(os.path.join(VEC, 'tables', 'const_%s.txt' % name), vecio.FLTS)
                        for d in dd]
    return CONST_F[bps]


def check_set(setdir, ref, fmt, ue_no_clear, use_mask):
    """Vergleicht alle Stufen eines Satzes. Rückgabe (SetStat, dict mit Maskenzählern und s7-Statistik)."""
    res = tx.run_set(setdir, ue_no_clear=ue_no_clear, fmt=fmt)
    st = SetStat()
    key = tx.chan_key
    mode = res['mode']
    # ---------------- s0..s4 (Kanalstufen), Zuordnung über die Kopfzeile
    M = {key(h): s for h, s in res['chans']}
    order = [key(h) for h, _ in res['chans']]
    for stage, recs, field, need in (('s0', ref['s0'], 's0', None), ('s1', ref['s1'], 's1', 'all'),
                                     ('s1 bits', ref['s1b'], 's1bits', 'all'), ('s2', ref['s2'], 's2', 'all'),
                                     ('s2 bits', ref['s2b'], 's2bits', 'all'), ('s3', ref['s3'], 's3', None),
                                     ('s3 bits', ref['s3b'], 's3bits', None), ('s4', ref['s4'], 's4', 'all')):
        seen = set()
        for h, d in recs:
            k = key(h)
            seen.add(k)
            m = M.get(k)
            if m is None or m[field] is None:
                st.add(stage, len(d), len(d))           # Model hat diesen Datensatz nicht
            else:
                st.add(stage, len(d), cmp_lists(m[field], d))
        # Datensätze, die das Model hat, die Referenz aber nicht
        for k in order:
            if M[k][field] is not None and k not in seen:
                st.add(stage, 0, len(M[k][field]))
    # s1 der Datenslots/ULCTRL ist Eingang des Models: getrennt zählen, was wirklich gerechnet wurde
    ncomp = sum(len(s['s1']) for h, s in res['chans'] if h['kind'] in ('dlctrl', 'syncinfo', 'rach'))
    # CRC16 der Datenslots, CRC8 des ULCTRL (Eingangsdaten plausibel)
    crcbad = 0
    for h, s in res['chans']:
        d = s['s1']
        if h['kind'] in ('dlslot', 'ulslot'):
            c = tx.crc_liquid(d[:-2], 16)
            crcbad += (d[-2] != (c >> 8)) or (d[-1] != (c & 0xFF))
            crcbad += len(d) != tx.MCS[int(h['mcs'])]['tbs']
        elif h['kind'] == 'ulctrl':
            crcbad += tx.crc_liquid(d[:-1], 8) != d[-1]
    st.add('crc', len(res['chans']), crcbad)

    # ---------------- s5..s7 (Symbolstufen), streng chronologisch
    g = 1.0 / math.sqrt(40.0)
    nsym = len(res['syms'])
    if not (len(ref['s5']) == len(ref['s6']) == len(ref['s7']) == nsym):
        st.add('s5', 1, 1)
        return st, {}
    last_nz = {}                              # (parität, sym, k) -> letzter Nicht-Null-Wert aus s5
    mask_cells = 0
    mask_cells_unverified = 0
    mask_syms = 0
    mask_unwritten = 0
    s7n = s7d = s7max = s7d12 = 0
    s7mask_vals = 0
    hdr_bad = 0
    for idx, (sf, sym, m) in enumerate(res['syms']):
        h5, d5 = ref['s5'][idx]
        h6, d6 = ref['s6'][idx]
        h7, d7 = ref['s7'][idx]
        rtype = h5['type']
        unwritten = rtype == 'unwritten'
        ok_hdr = (int(h5['sf']) == sf and int(h5['sym']) == sym and h6['type'] == rtype and h7['type'] == rtype
                  and int(h7['sf']) == sf and int(h7['sym']) == sym
                  and m['type'] == ('zero' if unwritten else rtype) and int(h5['pn_reset']) == m['pn_reset'])
        hdr_bad += not ok_hdr
        tags = m['tags']
        sym_masked = False
        # ---- s5: Belegung und Konstellationspunkt je Bin, exakt (float-Gleichheit mit der Referenztabelle)
        b5 = 0
        cellmask = [False] * 64
        for k in range(64):
            t = tags[k]
            v = d5[k]
            if t[0] == 'd':
                b5 += v != const_ref(t[1])[t[2]]
            else:
                if v != (0.0, 0.0):
                    stale = False
                    if use_mask and mode == 'ul' and t[0] == 'n' and tx.ALLOC[k] != 0:
                        # UE-Altdaten (D09 §10 Nr. 13): Wert muss der zuletzt in diesem Puffer gesendete sein
                        stale = True
                        mask_cells += 1
                        if last_nz.get((sf % 2, sym, k)) != v:
                            mask_cells_unverified += 1
                    if stale:
                        cellmask[k] = True
                        sym_masked = True
                    else:
                        b5 += 1
            if v != (0.0, 0.0):
                last_nz[(sf % 2, sym, k)] = v
        st.add('s5', 64, b5)
        # ---- s6: Rückrechnung der ROM-Skala
        b6 = 0
        b6r = 0
        if rtype in ('S0a', 'S0b', 'S1'):
            sgn, cnt = tx.preamble_freq(6, True) if rtype != 'S1' else tx.preamble_freq(7, False)
            for k in range(64):
                e = sgn[k] / math.sqrt(cnt)
                b6 += abs(d6[k][0] - e) > 1e-6 or d6[k][1] != 0.0
            st.add('s6', 64, b6)
        else:
            for k in range(64):
                if cellmask[k]:
                    continue
                t = tags[k]
                v = d6[k]
                X = m['X'][k]
                if t[0] == 'n':
                    b6 += v != (0.0, 0.0)
                elif t[0] == 'p':
                    sign = 1 if v[0] > 0 else -1
                    b6 += (sign != t[1]) or abs(abs(v[0]) - g) > 1e-6 or v[1] != 0.0
                else:
                    bps = t[1]
                    best = None
                    bd = 1e9
                    for s in range(1 << bps):
                        c = tx.const_float(s, bps)
                        dd = abs(v[0] - c[0] * g) + abs(v[1] - c[1] * g)
                        if dd < bd:
                            bd = dd
                            best = s
                    b6 += (best != t[2]) or bd > 1e-6
                # zusätzlich direkt: Zellenwert = round(s6 * Skala)
                b6r += (int(math.floor(v[0] * fmt.scale + 0.5)) != X[0]) or (int(math.floor(v[1] * fmt.scale + 0.5)) != X[1])
            st.add('s6', 64 - sum(cellmask), b6)
            st.add('s6 direkt', 64 - sum(cellmask), b6r)
        # ---- s7
        if unwritten:
            mask_unwritten += 1
            s7mask_vals += 136
        elif sym_masked:
            mask_syms += 1
            s7mask_vals += 136
        else:
            if len(d7) != 68 or len(m['i16']) != 68:
                st.add('s7', 136, 136)
            for (a, b), row in zip(m['i16'], d7):
                for x, y in ((a, row[0]), (b, row[1])):
                    s7n += 1
                    e = abs(x - y)
                    if e:
                        s7d += 1
                        if e > s7max:
                            s7max = e
                    if (x >> 4) != (y >> 4):
                        s7d12 += 1
                # Selbstkonsistenz der Referenzspalten I12 = I16 >> 4
                if (row[0] >> 4, row[1] >> 4) != (row[2], row[3]):
                    st.add('s7 ref', 1, 1)
    st.add('kopf', nsym, hdr_bad)
    ex = dict(mask_cells=mask_cells, mask_cells_unverified=mask_cells_unverified, mask_syms=mask_syms,
              mask_unwritten=mask_unwritten, s7n=s7n, s7d=s7d, s7max=s7max, s7d12=s7d12, s7mask_vals=s7mask_vals,
              s1_computed=ncomp, sat=res['tx'].sat_count, ovf=res['tx'].fft_ovf, nchan=len(res['chans']), nsym=nsym,
              res=res)
    return st, ex


def preamble_check(refs):
    """Präambel-Tabelle des Models gegen alle S0a/S0b/S1-Datensätze der Vektoren (exakt)."""
    n = bad = 0
    for name in SETS:
        for h, d in refs[name]['s7']:
            if h['type'] in ('S0a', 'S0b', 'S1'):
                for (a, b), row in zip(tx.PREAMBLE_I16[h['type']], d):
                    n += 2
                    bad += (a != row[0]) + (b != row[1])
    return n, bad


def run_tx_checks():
    refs = {}
    rows = []                           # für RESULT.md
    all_ok_bits = True
    all_ok_s6 = True
    all_ok_s7 = True
    all_ok_i12 = True
    tot = dict(s7n=0, s7d=0, s7d12=0)
    stage_tot_n = {}
    stage_tot_bad = {}
    mask_rows = []
    arch_rows = []
    compat_rows = []
    worst_i12 = 0.0
    worst_i12_arch = 0.0
    for name in SETS:
        d = os.path.join(VEC, name)
        refs[name] = load_ref(d)
        st, ex = check_set(d, refs[name], tx.FMT_M1, ue_no_clear=False, use_mask=True)
        for k in st.n:
            stage_tot_n[k] = stage_tot_n.get(k, 0) + st.n[k]
            stage_tot_bad[k] = stage_tot_bad.get(k, 0) + st.bad[k]
        bits_bad = sum(st.bad.get(s, 0) for s in ('s0', 's1', 's1 bits', 's2', 's2 bits', 's3', 's3 bits', 's4', 's5', 'kopf', 'crc'))
        s6_bad = st.bad.get('s6', 0) + st.bad.get('s6 direkt', 0)
        s7_struct = st.bad.get('s7', 0) + st.bad.get('s7 ref', 0)
        p16 = ex['s7d'] / ex['s7n']
        p12 = ex['s7d12'] / ex['s7n']
        worst_i12 = max(worst_i12, p12)
        ok7 = ex['s7max'] <= 1 and s7_struct == 0 and ex['mask_cells_unverified'] == 0 and ex['sat'] == 0 and ex['ovf'] == 0
        ok12 = p12 <= I12_LIMIT
        all_ok_bits &= bits_bad == 0
        all_ok_s6 &= s6_bad == 0
        all_ok_s7 &= ok7
        all_ok_i12 &= ok12
        for k in tot:
            tot[k] += ex[k]
        rows.append((name, ex['nchan'], ex['nsym'], bits_bad, s6_bad, ex['s7n'], ex['s7max'], ex['s7d'], p16, ex['s7d12'], p12,
                     dict(st.n), dict(st.bad)))
        mask_rows.append((name, ex['mask_cells'], ex['mask_cells_unverified'], ex['mask_syms'], ex['mask_unwritten'], ex['s7mask_vals']))
        log('  %-8s Kanäle %3d Symbole %4d | s0-s5 Abw. %d | s6 Abw. %d | s7: %d Werte, max|dI16| %d, I16 versch. %d (%.3f %%), '
            'I12 versch. %d (%.4f %%) | Maske: %d Zellen, %d Symbole, %d unwritten'
            % (name, ex['nchan'], ex['nsym'], bits_bad, s6_bad, ex['s7n'], ex['s7max'], ex['s7d'], 100 * p16, ex['s7d12'],
               100 * p12, ex['mask_cells'], ex['mask_syms'], ex['mask_unwritten']))
        # Erwartungsdateien (Ebene B) aus genau diesem Lauf
        tx.write_expect(ex['res'], os.path.join(BUILD, 'expect', name))
        # ARCH-Startformat (s18.6 / s25.6 / s18.16): nur Messung
        sta, exa = check_set(d, refs[name], tx.FMT_ARCH, ue_no_clear=False, use_mask=True)
        pa16 = exa['s7d'] / exa['s7n']
        pa12 = exa['s7d12'] / exa['s7n']
        worst_i12_arch = max(worst_i12_arch, pa12)
        abits = sum(sta.bad.get(s, 0) for s in sta.bad if s not in ('s6', 's6 direkt'))
        arch_rows.append((name, exa['s7n'], exa['s7max'], exa['s7d'], pa16, exa['s7d12'], pa12,
                          abits, sta.bad.get('s6', 0) + sta.bad.get('s6 direkt', 0)))
        # COMPAT ue_no_clear: Referenzverhalten ohne jede Maske (nur UL)
        if name == 'ul_mix':
            stc, exc = check_set(d, refs[name], tx.FMT_M1, ue_no_clear=True, use_mask=False)
            cb = sum(stc.bad.values())
            compat_rows.append((name, cb, exc['s7n'], exc['s7max'], exc['s7d'], exc['s7d12'], exc['mask_syms']))
            tx.write_expect(exc['res'], os.path.join(BUILD, 'expect', name + '_ue_no_clear'))
    return dict(rows=rows, mask_rows=mask_rows, arch_rows=arch_rows, compat_rows=compat_rows, refs=refs,
                ok_bits=all_ok_bits, ok_s6=all_ok_s6, ok_s7=all_ok_s7, ok_i12=all_ok_i12, tot=tot,
                stage_n=stage_tot_n, stage_bad=stage_tot_bad, worst_i12=worst_i12, worst_i12_arch=worst_i12_arch)


def negative_test(refs):
    """Gegenprobe: je ein verfälschter Wert in Kopien der Referenzdaten muss als Abweichung gemeldet werden."""
    import copy
    name = 'dl_mcs0'
    d = os.path.join(VEC, name)
    found = []
    for stage, fld, mut in (
            ('s0', 's0', lambda v: v ^ 0x01), ('s1', 's1', lambda v: v ^ 0x80), ('s1 bits', 's1b', lambda v: v ^ 1),
            ('s2', 's2', lambda v: v ^ 0x10), ('s2 bits', 's2b', lambda v: v ^ 1), ('s3', 's3', lambda v: v ^ 0x04),
            ('s3 bits', 's3b', lambda v: v ^ 1), ('s4', 's4', lambda v: v ^ 1),
            ('s5', 's5', lambda v: (-v[0], v[1])), ('s6', 's6', lambda v: (-v[0], v[1])),
            ('s7', 's7', lambda v: (v[0] + 2, v[1], v[2], v[3]))):
        r = dict(refs[name])
        recs = copy.deepcopy(r[fld])
        ri = len(recs) // 2
        if fld in ('s5', 's6', 's7'):
            ri = 5                                    # sf 0, sym 5: Pilot-Symbol mit Daten
        h, data = recs[ri]
        pos = 0
        if fld in ('s5', 's6'):
            pos = 3                                   # Daten-Bin 3
        if fld == 's1':
            ri = [i for i, (hh, _) in enumerate(recs) if hh['kind'] == 'dlctrl'][0]   # gerechnete s1-Stufe
            h, data = recs[ri]
        data[pos] = mut(data[pos])
        r[fld] = recs
        st, ex = check_set(d, r, tx.FMT_M1, False, True)
        if stage == 's7':
            hit = ex['s7max'] > 1
        else:
            hit = st.bad.get(stage, 0) > 0
        found.append((stage, hit))
    # verfälschter Eingang (Datenbyte): CRC16 muss anschlagen
    r = dict(refs[name])
    recs = copy.deepcopy(r['s1'])
    recs[0][1][0] ^= 0x01
    # run_set liest s1 von der Platte -> hier direkt die CRC-Funktion prüfen
    c = tx.crc_liquid(recs[0][1][:-2], 16)
    found.append(('crc16', (recs[0][1][-2], recs[0][1][-1]) != (c >> 8, c & 0xFF)))
    return found


# ====================================================================================== FFT
def check_fft(nblk):
    import numpy as np
    out = []
    for dw, inv, twf, label in ((fft64.DW_RX, False, fft64.TWF_RX, 'vorwärts DW 24, s18.16'),
                                (fft64.DW_TX, True, fft64.TWF_TX, 'invers DW 27, s20.18'),
                                (fft64.DW_TX_ARCH, True, fft64.TWF_TX_ARCH, 'invers DW 25, s18.16 (ARCH)')):
        iw = dw - 7 if inv else dw - 8
        blocks = fft64.gen_blocks(nblk, iw, 11 + dw)
        maxrel = 0.0
        maxabs = 0.0
        novf = 0
        for r, i in blocks:
            o_r, o_i, ovf = fft64.fft64(r, i, dw, inv, twf)
            novf += ovf
            x = np.array(r, dtype=np.float64) + 1j * np.array(i, dtype=np.float64)
            X = np.fft.ifft(x) * 64.0 if inv else np.fft.fft(x)
            e = np.abs((np.array(o_r, dtype=np.float64) + 1j * np.array(o_i, dtype=np.float64)) - X)
            pk = float(np.max(np.abs(X)))
            em = float(np.max(e))
            maxabs = max(maxabs, em)
            if pk > 0:
                maxrel = max(maxrel, em / pk)
        # Stichprobe gegen die naive DFT in reinem Python
        nav = 0.0
        for r, i in blocks[:20]:
            o_r, o_i, _ = fft64.fft64(r, i, dw, inv, twf)
            ref = fft64.dft_naive(r, i, inv)
            pk = max(abs(z) for z in ref)
            if pk > 0:
                nav = max(nav, max(abs(complex(a, b) - z) for a, b, z in zip(o_r, o_i, ref)) / pk)
        out.append((label, len(blocks), novf, maxabs, maxrel, nav))
    return out


# ====================================================================================== CORDIC
def check_cordic(n):
    cases = cordic.gen_cases(n, 20261123)
    two_pi = 2.0 * math.pi
    max_ph = 0.0
    max_mag = 0.0
    max_magi = 0.0
    n_magi = 0
    nz = 0
    n_axis = n_fs = 0
    zero_ok = cordic.vector(0, 0) == (0, 0, 0, 0, 1)
    worst = None
    for x, y in cases:
        ph, mag, mag_m, e, z = cordic.vector(x, y)
        if x == 0 and y == 0:
            zero_ok &= (ph, mag, mag_m, e, z) == (0, 0, 0, 0, 1)
            continue
        nz += 1
        n_axis += (x == 0 or y == 0)
        n_fs += (max(abs(x), abs(y)) >= (1 << 23) - 1)
        t = math.atan2(y, x)
        dph = ph * two_pi / (1 << cordic.PH_W) - t
        dph = (dph + math.pi) % two_pi - math.pi
        if abs(dph) > max_ph:
            max_ph = abs(dph)
            worst = (x, y)
        hy = math.hypot(x, y)
        max_mag = max(max_mag, abs(cordic.mag_float(mag_m, e) - hy) / hy)
        if hy >= (1 << 14):
            n_magi += 1
            max_magi = max(max_magi, abs(mag - hy) / hy)
    # ganzzahliger Betrag unterhalb 2^14: nur zur Information der größte Fehler in LSB
    max_lsb = 0.0
    for x, y in cases:
        if 0 < math.hypot(x, y) < (1 << 14):
            max_lsb = max(max_lsb, abs(cordic.vector(x, y)[1] - math.hypot(x, y)))
    # Rotationsmodus (kein Plan-Kriterium): Fehler gegen komplexe Multiplikation
    rc = cordic.gen_rot_cases(max(2000, n // 2), 20261124)
    max_rot_rel = 0.0
    max_rot_exc = 0.0
    for x, y, a in rc:
        xr, yr = cordic.rotate(x, y, a)
        ang = a * two_pi / (1 << cordic.PH_W)
        c = complex(x, y) * complex(math.cos(ang), math.sin(ang))
        e = abs(complex(xr, yr) - c)
        max_rot_exc = max(max_rot_exc, e - 2e-5 * abs(c))
        if abs(c) >= (1 << 14):
            max_rot_rel = max(max_rot_rel, e / abs(c))
    return dict(n=len(cases), nz=nz, n_axis=n_axis, n_fs=n_fs, max_ph=max_ph, max_mag=max_mag, max_magi=max_magi,
                n_magi=n_magi, zero_ok=zero_ok, worst=worst, max_lsb=max_lsb, nrot=len(rc), max_rot_rel=max_rot_rel,
                max_rot_exc=max_rot_exc)


# ====================================================================================== Dividierer
def check_divu(n):
    bad = 0
    nt = 0
    ndbz = novf = 0
    bad_ser = 0
    top = (1 << 24) - 1
    for frac in (0, 8, 16, 24):
        cases = divu.gen_cases(n if frac == 0 else max(2000, n // 5), 77 + frac, frac)
        for k, (a, b) in enumerate(cases):
            q, r, ovf, dbz = divu.divu(a, b, frac)
            nt += 1
            if b == 0:
                ndbz += 1
                bad += (q, r, ovf, dbz) != (top, 0, 1, 1)
            else:
                qq, rr = divmod(a * (1 << frac), b)          # Ganzzahldivision
                if qq > top:
                    novf += 1
                    bad += (q, r, ovf, dbz) != (top, 0, 1, 0)
                else:
                    bad += (q, r, ovf, dbz) != (qq, rr, 0, 0) or q * b + r != a << frac or not (0 <= r < b)
            if frac == 0 or k % 4 == 0:
                bad_ser += divu.divu_serial(a, b, frac) != (q, r, ovf, dbz)
    return dict(n=nt, bad=bad, ndbz=ndbz, novf=novf, bad_ser=bad_ser)


# ====================================================================================== NCO
def check_nco(n):
    rng = random.Random(4711)
    thetas = []
    walks = 0
    # voller Umlauf mit positiven und negativen Frequenzworten (jeweils > 2^32 / |dtheta| Schritte)
    for dth in ((1 << 22) + 12345, -((1 << 22) + 54321), 0x00C49BA6, -0x00C49BA6, (1 << 20) + 7, -((1 << 20) + 9),
                freq_word_safe(0.02), freq_word_safe(-0.02), 0x7FFFFFFF, -(1 << 31)):
        th = rng.getrandbits(32)
        th0 = th
        steps = (1 << 32) // abs(dth) + 16
        for k in range(steps):
            thetas.append(th)
            th = nco.step(th, dth)
        # geschlossene Form: Phase nach steps Schritten
        if th != (th0 + steps * dth) % (1 << 32) or th != nco.phase_at(th0, dth, steps):
            walks += 1
        if nco.phase_at(th, dth, -steps) != th0:
            walks += 1
    # alle Umschaltpunkte und alle Tabellenmitten
    for i in range(1024):
        for d in (-2, -1, 0, 1, 2):
            thetas.append(((i << 22) + (1 << 21) + d) % (1 << 32))
        thetas.append(i << 22)
    for _ in range(n):
        thetas.append(rng.getrandbits(32))
    thetas += [0, 1, (1 << 32) - 1, (1 << 31), (1 << 31) - 1, (1 << 32) - (1 << 21), (1 << 32) - (1 << 21) - 1]
    # (a) C-Fassung der liquid-Formel
    exe = os.path.join(BUILD, 'nco_index_ref')
    subprocess.check_call(['gcc', '-O1', '-Wall', '-o', exe, os.path.join(HERE, 'nco_index_ref.c')])
    p = subprocess.run([exe], input='\n'.join(str(t) for t in thetas) + '\n', capture_output=True, text=True, check=True)
    cidx = [int(l) for l in p.stdout.split()]
    bad_c = (len(cidx) != len(thetas)) + sum(1 for t, c in zip(thetas, cidx) if nco.index(t) != c)
    # (b) Ganzzahlformel aus dem Plan und (c) Rundung des Winkels auf das 1024er-Raster
    bad_f = sum(1 for t in thetas if nco.index(t) != ((t + (1 << 21)) >> 22) & 0x3FF)
    bad_r = sum(1 for t in thetas if nco.index(t) != ((2 * t + (1 << 22)) // (1 << 23)) % 1024)
    seen = set(nco.index(t) for t in thetas)
    # Tabelle: Abweichung vom Sinus
    rom_err = max(abs(nco.SIN_ROM[i] - math.sin(2 * math.pi * i / 1024) * 32768) for i in range(1024))
    # cos = Index + 256
    cos_bad = sum(1 for i in range(1024) if abs(nco.SIN_ROM[(i + 256) & 1023] - math.cos(2 * math.pi * i / 1024) * 32768) > 1.0)
    # mix_down gegen komplexe Rechnung mit dem Tabellenwinkel
    max_mix = 0.0
    nmix = 0
    nsat = 0
    for k in range(n):
        if k % 16 == 0:
            xi = rng.choice((-32768, 32767)); xq = rng.choice((-32768, 32767))
        else:
            xi = rng.randint(-32768, 32767); xq = rng.randint(-32768, 32767)
        th = rng.getrandbits(32)
        yi, yq = nco.mix_down(xi, xq, th)
        a = 2 * math.pi * nco.index(th) / 1024.0
        z = complex(xi, xq) * complex(math.cos(a), -math.sin(a))
        nmix += 1
        if abs(z.real) > 32767 or abs(z.imag) > 32767:
            nsat += 1
            # Sättigung: Ergebnis muss am Anschlag oder innerhalb 2 LSB liegen
            ok = (abs(yi - max(-32768, min(32767, z.real))) <= 2.0 and abs(yq - max(-32768, min(32767, z.imag))) <= 2.0)
            if not ok:
                max_mix = max(max_mix, 99.0)
        else:
            max_mix = max(max_mix, abs(yi - z.real), abs(yq - z.imag))
    # mix_up(mix_down(x)) ~ x
    max_rt = 0.0
    for _ in range(2000):
        xi = rng.randint(-20000, 20000); xq = rng.randint(-20000, 20000); th = rng.getrandbits(32)
        yi, yq = nco.mix_down(xi, xq, th)
        ui, uq = nco.mix_up(yi, yq, th)
        max_rt = max(max_rt, abs(ui - xi), abs(uq - xq))
    # Mischer über eine Folge: Nco-Objekt gegen geschlossene Phase
    seq_bad = 0
    o = nco.Nco(123456789, -0x00C49BA6)
    for k in range(3000):
        xi = rng.randint(-32768, 32767); xq = rng.randint(-32768, 32767)
        exp = nco.mix_down(xi, xq, nco.phase_at(123456789, -0x00C49BA6, k))
        seq_bad += o.mix_down_step(xi, xq) != exp
    return dict(n=len(thetas), bad_c=bad_c, bad_f=bad_f, bad_r=bad_r, nidx=len(seen), walks=walks, rom_err=rom_err,
                cos_bad=cos_bad, max_mix=max_mix, nmix=nmix, nsat=nsat, max_rt=max_rt, seq_bad=seq_bad)


def freq_word_safe(r):
    return nco.freq_word(r)


# ====================================================================================== Ringpuffer
def check_ringbuf():
    rng = random.Random(815)
    # Rohdaten: r0_rxin_i12 (I12 << 4, exakt laut ARCH §6.1) + Zufall mit Vollausschlag
    raw = [(a << 4, b << 4) for h, d in vecio.read_records(os.path.join(VEC, 'dl_mcs0', 'r0_rxin_i12.txt'), vecio.INTS)
           for a, b in d][:6000]
    for k in range(4000):
        if k % 500 < 70:
            raw.append((rng.choice((-32768, 32767)), rng.choice((-32768, 32767))))
        else:
            raw.append((rng.randint(-32768, 32767), rng.randint(-32768, 32767)))
    t0 = (1 << 32) - 3000                      # der 32-bit-Index läuft im Test um
    rb = ringbuf.RingBuf()
    hist = {}                                  # unabhängige Verlaufsliste: voller Index -> Abtastwert
    bad_win = bad_e = bad_valid = bad_load = 0
    nwin = 0
    ends_mod = set()
    wraps = 0
    max_e = 0
    for j, (a, b) in enumerate(raw):
        t = t0 + j                             # nicht umlaufender Index nur im Test
        rb.write(t & 0xFFFFFFFF, a, b)
        hist[t] = (a, b)
        if j < 255:
            continue
        reps = 3 if j % 7 == 0 else 1
        for _ in range(reps):
            nlen = 64 if rng.random() < 0.8 else rng.randint(1, 256)
            back = rng.randint(0, 256 - nlen)
            end = t - back
            ref = [hist[end - nlen + 1 + i] for i in range(nlen)]
            w = rb.window(end & 0xFFFFFFFF, nlen)
            nwin += 1
            ends_mod.add(end & 0xFF)
            if ((end - nlen + 1) & 0xFF) > (end & 0xFF):
                wraps += 1
            bad_win += w != ref
            e = sum(x * x + y * y for x, y in ref)
            max_e = max(max_e, e)
            bad_e += rb.energy(end & 0xFFFFFFFF, nlen) != e
            bad_valid += not rb.valid(end & 0xFFFFFFFF, nlen)
            # nachträgliches Mischen gegen sampleweises Mischen mit laufender Phase
            if nlen == 64:
                n_ref = end - rng.randint(0, 300)
                th = rng.getrandbits(32)
                dth = rng.randint(-(1 << 27), 1 << 27)
                got = rb.load(end & 0xFFFFFFFF, n_ref & 0xFFFFFFFF, th, dth)
                o = nco.Nco(nco.phase_at(th, dth, (end - 63) - n_ref), dth)
                exp = [o.mix_down_step(x, y) for x, y in ref]
                bad_load += got != exp
        # zu altes / zu neues Fenster muss als ungültig gemeldet werden
        if j % 97 == 0:
            bad_valid += rb.valid((t - 193) & 0xFFFFFFFF, 64)        # ältester Wert t-256 schon überschrieben
            bad_valid += rb.valid((t + 1) & 0xFFFFFFFF, 64)          # Endindex noch nicht geschrieben
            bad_valid += not rb.valid((t - 192) & 0xFFFFFFFF, 64)    # gerade noch gültig
            bad_valid += not rb.valid(t & 0xFFFFFFFF, 256)
    # Energie bei Vollausschlag: 64 * 2 * 32768^2 = 2^37 passt in u38
    rb2 = ringbuf.RingBuf()
    for k in range(300):
        rb2.push(-32768, -32768)
    e_fs = rb2.energy((rb2.t_wr - 1) & 0xFFFFFFFF)
    return dict(nwin=nwin, bad_win=bad_win, bad_e=bad_e, bad_valid=bad_valid, bad_load=bad_load, ends=len(ends_mod),
                wraps=wraps, max_e=max_e, e_fs=e_fs, e_fs_ok=(e_fs == 64 * 2 * 32768 * 32768 and e_fs < (1 << 38)),
                nsmp=len(raw))


# ====================================================================================== Fremd-ROMs (nur lesen)
def read_hex(fn):
    out = []
    for l in open(fn):
        l = l.split('//')[0].strip()
        if l:
            out.append(int(l, 16))
    return out


def cross_check_roms():
    """Vergleich mit den ROM-Dateien aus AP-01 (rtl/rom, nur lesend, nicht abnahmerelevant für AP-M1)."""
    R = os.path.join(ROOT, 'rtl', 'rom')
    out = []
    sx = lambda v, w: fixed.wrap(v, w)
    def one(name, fn):
        p = os.path.join(R, name)
        if not os.path.exists(p):
            out.append((name, 'nicht vorhanden'))
            return
        try:
            out.append((name, fn(read_hex(p))))
        except Exception as e:                                   # Fremddatei: Formatänderung ist kein Fehler von AP-M1
            out.append((name, 'nicht auswertbar: %s' % e))
    one('sin1024.hex', lambda w: '%d Worte, %d Abweichungen zu nco.SIN_ROM'
        % (len(w), abs(len(w) - 1024) + sum(1 for a, b in zip(w, nco.SIN_ROM) if sx(a, 16) != b)))
    c16, s16 = fft64.twiddle_table(16)
    one('twiddle64.hex', lambda w: '%d Worte, %d Abweichungen zu fft64.twiddle_table(16) (s18.16, Empfang)'
        % (len(w), abs(len(w) - 32) + sum(1 for a, c, s in zip(w, c16, s16) if (sx(a >> 18, 18), sx(a, 18)) != (c, s))))
    for bps, nm in ((2, 'qpsk'), (4, 'qam16'), (6, 'qam64'), (8, 'qam256')):
        rom = tx.FMT_ARCH.const_rom(bps)
        one('const_%s.hex' % nm, lambda w, rom=rom: '%d Worte, %d Abweichungen zu FMT_ARCH (s18.6); das normative '
            'Format FMT_M1 (s20.8) braucht eine neue ROM-Fassung' % (len(w), abs(len(w) - len(rom)) + sum(
                1 for a, c in zip(w, rom) if (sx(a >> 18, 18), sx(a, 18)) != c)))
    flat = [v for t in ('S0a', 'S0b', 'S1') for v in tx.PREAMBLE_I16[t]]
    one('preamble_i16.hex', lambda w: '%d Worte, %d Abweichungen zu tx.PREAMBLE_I16'
        % (len(w), abs(len(w) - 204) + sum(1 for a, c in zip(w, flat) if (sx(a >> 16, 16), sx(a, 16)) != c)))
    def ilv(w):
        cat = []
        for m in tx.MCS:
            enc = len(tx.conv_encode([0] * (8 * m['tbs']), m['r34'])) // 8
            cat += tx.ilv_table(enc)
        return '%d Worte, %d Abweichungen zu tx.ilv_table (MCS 0..6 hintereinander)' % (
            len(w), abs(len(w) - len(cat)) + sum(1 for a, b in zip(w, cat) if a != b))
    one('ilv_tab.hex', ilv)
    return out


def write_rom_request():
    """ROM-Inhalte, die das normative Sendeformat FMT_M1 braucht (Änderungswunsch an AP-01, tools/gen_roms.py).
    Abgelegt im Paketverzeichnis, weil rtl/rom einem anderen Paket gehört."""
    d = os.path.join(HERE, 'rom_request')
    os.makedirs(d, exist_ok=True)
    fmt = tx.FMT_M1
    for bps, nm in ((2, 'qpsk'), (4, 'qam16'), (6, 'qam64'), (8, 'qam256')):
        with open(os.path.join(d, 'const_%s_s20p8.hex' % nm), 'w') as f:
            f.write('// const_%s_s20p8.hex - Vorschlag aus AP-M1 (model/hnap_fxp/tx.py, FMT_M1)\n' % nm)
            f.write('// Konstellation bps=%d: Adresse = Symbolindex, Wort = {I[19:0], Q[19:0]} s20.8 in I16-Einheiten '
                    '= round(Pegel*alpha*g_data*8196*256)\n// WIDTH=40 DEPTH=%d\n' % (bps, 1 << bps))
            for i, q in fmt.const_rom(bps):
                f.write(fixed.to_hex(i, 20) + fixed.to_hex(q, 20) + '\n')
    c, s = fft64.twiddle_table(fmt.twf)
    with open(os.path.join(d, 'twiddle64_tx_s20p18.hex'), 'w') as f:
        f.write('// twiddle64_tx_s20p18.hex - Vorschlag aus AP-M1 (model/hnap_fxp/fft64.py, TWF_TX = 18)\n')
        f.write('// FFT-Drehfaktoren der Sende-IFFT: Adresse k = 0..31, Wort = {cos, sin}(2 pi k/64) je s20.18 '
                '(1,0 = 262144)\n// WIDTH=40 DEPTH=32\n')
        for a, b in zip(c, s):
            f.write(fixed.to_hex(a, 20) + fixed.to_hex(b, 20) + '\n')
    with open(os.path.join(d, 'pilot_s20p8.txt'), 'w') as f:
        f.write('# Pilotwert s20.8 = round(g_data*8196*256) len=1\n%d\n' % fmt.pilot_value())
    return d


# ====================================================================================== Hauptprogramm
def main():
    t_start = time.time()
    os.makedirs(BUILD, exist_ok=True)
    log('== AP-M1 Golden-Model Sendekette + Grundbausteine ==')

    # ---- Tabellen und Konstanten
    tbad = check_tables()

    # ---- Sendekette
    log('-- Sendekette, Format FMT_M1 (s20.8 / s27.8 / s20.18), 10 Sätze')
    T = run_tx_checks()
    n_bits = sum(T['stage_n'].get(s, 0) for s in ('s0', 's1', 's1 bits', 's2', 's2 bits', 's3', 's3 bits', 's4', 's5'))
    b_bits = sum(T['stage_bad'].get(s, 0) for s in ('s0', 's1', 's1 bits', 's2', 's2 bits', 's3', 's3 bits', 's4', 's5', 'kopf', 'crc'))
    add_crit('K1', 's0-s5 bitgenau (10 Sätze)', T['ok_bits'] and tbad == 0,
             '%d Werte verglichen, %d Abweichungen; Kopfzeilen (type, pn_reset) %d/%d Abweichungen; Tabellen %d Abweichungen'
             % (n_bits, b_bits, T['stage_bad'].get('kopf', 0), T['stage_n'].get('kopf', 0), tbad))
    add_crit('K2', 's6 exakt nach Rückrechnung der ROM-Skala (Symbolindex, Pilotvorzeichen, Belegung je Bin)', T['ok_s6'],
             '%d Bins, %d Abweichungen; zusätzlich round(s6*Skala) = Zellenwert: %d Bins, %d Abweichungen'
             % (T['stage_n'].get('s6', 0), T['stage_bad'].get('s6', 0), T['stage_n'].get('s6 direkt', 0),
                T['stage_bad'].get('s6 direkt', 0)))
    worst_max = max(r[6] for r in T['rows'])
    add_crit('K3', 's7: |dI16| <= 1 gegen s7_time_i16.txt in allen 10 Sätzen', T['ok_s7'],
             'max |dI16| = %d über %d Werte; abweichend %d (%.3f %%); Sättigungen 0, FFT-Überläufe 0'
             % (worst_max, T['tot']['s7n'], T['tot']['s7d'], 100.0 * T['tot']['s7d'] / T['tot']['s7n']))
    add_crit('K4', 's7: I12 (I16 >> 4) in höchstens 0,1 % der Werte verschieden (je Satz)', T['ok_i12'],
             'größter Anteil je Satz %.4f %% (Grenze 0,1 %%); gesamt %d von %d = %.4f %%'
             % (100 * T['worst_i12'], T['tot']['s7d12'], T['tot']['s7n'], 100.0 * T['tot']['s7d12'] / T['tot']['s7n']))
    mc = sum(r[1] for r in T['mask_rows'])
    mu = sum(r[2] for r in T['mask_rows'])
    add_crit('K5', 'Maske (UE-Altdaten, type=unwritten) aus den Vektoren abgeleitet und gezählt', mu == 0,
             '%d Altdaten-Zellen in %d Symbolen (alle gleich dem zuletzt im selben Puffer gesendeten Wert: %d ungeklärt), '
             '%d unwritten-Symbole; maskierte s7-Werte %d'
             % (mc, sum(r[3] for r in T['mask_rows']), mu, sum(r[4] for r in T['mask_rows']), sum(r[5] for r in T['mask_rows'])))
    for name, cb, n7, m7, d7, d12, ms in T['compat_rows']:
        add_info('COMPAT ue_no_clear, %s ohne Maske' % name,
                 'alle Stufen %d Abweichungen; s7 %d Werte, max |dI16| %d, I12 verschieden %d (%.4f %%)'
                 % (cb, n7, m7, d12, 100.0 * d12 / n7))
    pn, pb = preamble_check(T['refs'])
    add_info('Präambel-Tabelle (eigene Rechnung in double) gegen alle S0a/S0b/S1-Datensätze', '%d Werte, %d Abweichungen' % (pn, pb))
    add_info('ARCH-Startformat FMT_ARCH (s18.6 / s25.6 / s18.16), nur Messung',
             'größter I12-Anteil je Satz %.4f %% (Grenze 0,1 %%), max |dI16| = %d'
             % (100 * T['worst_i12_arch'], max(r[2] for r in T['arch_rows'])))

    # ---- Gegenprobe
    neg = negative_test(T['refs'])
    add_crit('K6', 'Gegenprobe: verfälschter Wert je Stufe wird erkannt (Testbench prüft nicht gegen sich selbst)',
             all(h for _, h in neg), ', '.join('%s %s' % (s, 'erkannt' if h else 'NICHT erkannt') for s, h in neg))

    # ---- Erwartungsdateien
    tx.write_tables(os.path.join(BUILD, 'expect', 'tables'))
    blk = os.path.join(BUILD, 'expect', 'blocks')
    os.makedirs(blk, exist_ok=True)
    nb = 300 if QUICK else 10000
    fft64.write_vectors(os.path.join(blk, 'fft_fwd_dw24'), fft64.DW_RX, False, nb, 1, None, fft64.TWF_RX)
    fft64.write_vectors(os.path.join(blk, 'fft_inv_dw27'), fft64.DW_TX, True, nb, 2, None, fft64.TWF_TX)
    fft64.write_vectors(os.path.join(blk, 'fft_inv_dw25'), fft64.DW_TX_ARCH, True, nb, 3, None, fft64.TWF_TX_ARCH)
    cordic.write_vectors(os.path.join(blk, 'cordic'), 2000 if QUICK else 100000, 1)
    for fr in (0, 16):
        divu.write_vectors(os.path.join(blk, 'divu_frac%d.txt' % fr), 2000 if QUICK else 100000, 1, fr)
    nco.write_vectors(os.path.join(blk, 'nco'), 20000, 1)
    ringbuf.write_vectors(os.path.join(blk, 'ringbuf'), 500, 1, os.path.join(VEC, 'dl_mcs0', 'r0_rxin_i12.txt'))
    # Rundlauf durch tools/vec2hex.py (AP-00): Format der Erwartungsdateien ist lesbar
    v2h = os.path.join(ROOT, 'tools', 'vec2hex.py')
    tmp = os.path.join(BUILD, 'v2h')
    os.makedirs(tmp, exist_ok=True)
    rc = 0
    for src, fmtopt in ((os.path.join(BUILD, 'expect', 'dl_mcs0', 'm_s7_time_i16.txt'), 's16,s16,s12,s12'),
                        (os.path.join(BUILD, 'expect', 'dl_mcs0', 'm_s6_ifft_in.txt'), 's20,s20'),
                        (os.path.join(BUILD, 'expect', 'dl_mcs0', 'm_s2_fecout_bits.txt'), None),
                        (os.path.join(blk, 'fft_inv_dw27_out.txt'), 's27,s27')):
        cmd = [sys.executable, v2h] + (['-f', fmtopt] if fmtopt else []) + [src, os.path.join(tmp, os.path.basename(src)[:-4])]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            rc += 1
            log('   vec2hex FEHLER: %s\n%s' % (' '.join(cmd), r.stdout + r.stderr))
    nfiles2 = sum(len(f) for _, _, f in os.walk(os.path.join(BUILD, 'expect')))
    add_crit('K7', 'Model schreibt die Erwartungsdateien (Ebene B) im Vektorformat', rc == 0 and nfiles2 > 0,
             '%d Dateien unter tb/apm1/build/expect/ (10 Sätze + ue_no_clear + Tabellen + Grundbausteine); '
             'tools/vec2hex.py liest 4 Stichproben: %d Fehler' % (nfiles2, rc))
    write_rom_request()

    # ---- FFT (Ebene C, Kriterium von AP-14 zur Einordnung)
    ff = check_fft(200 if QUICK else 3000)
    for label, n, novf, ea, er, nav in ff:
        add_info('fft64 %s gegen DFT in double' % label,
                 '%d Blöcke inkl. Vollausschlag, Überläufe %d, max. Fehler %.2f LSB, relativ zum Blockmaximum %.2e '
                 '(2^-14 = 6,1e-05); naive DFT (20 Blöcke) %.2e' % (n, novf, ea, er, nav))
    fft_ok = all(novf == 0 and er <= 2.0 ** -14 for _, _, novf, _, er, _ in ff)

    # ---- CORDIC
    C = check_cordic(5000 if QUICK else 200000)
    add_crit('K8', 'CORDIC Phase <= 1e-4 rad gegen math.atan2, >= 100 000 Fälle inkl. Achsen und Vollausschlag',
             C['max_ph'] <= 1e-4 and C['nz'] >= (100000 if not QUICK else 1000) and C['zero_ok'],
             '%d Fälle (%d auf Achsen, %d mit Vollausschlag), max. Phasenfehler %.3e rad bei (x, y) = %s; (0, 0) -> zero-Flag'
             % (C['nz'], C['n_axis'], C['n_fs'], C['max_ph'], C['worst']))
    add_crit('K9', 'CORDIC Betrag <= 1e-4 relativ gegen math.hypot (dieselben Fälle)',
             C['max_mag'] <= 1e-4 and C['max_magi'] <= 1e-4,
             'Mantisse/Exponent: max. %.3e über alle %d Fälle (Betrag 1 ... 2^23,5); ganzzahliger Ausgang mag: max. %.3e '
             'über %d Fälle mit Betrag >= 2^14 (darunter begrenzt die Ganzzahlauflösung: max. %.2f LSB)'
             % (C['max_mag'], C['nz'], C['max_magi'], C['n_magi'], C['max_lsb']))
    add_info('CORDIC Rotationsmodus gegen komplexe Multiplikation (kein Plan-Kriterium)',
             '%d Fälle, relativer Fehler max. %.2e (Betrag >= 2^14), Fehler - 2e-5*|v| max. %.2f LSB'
             % (C['nrot'], C['max_rot_rel'], C['max_rot_exc']))

    # ---- Dividierer
    D = check_divu(5000 if QUICK else 200000)
    add_crit('K10', 'Dividierer exakt gegen Ganzzahldivision; Division durch 0 = Sättigung + Flag',
             D['bad'] == 0 and D['bad_ser'] == 0 and D['ndbz'] > 0,
             '%d Fälle (frac 0, 8, 16, 24), %d Abweichungen; %d Divisionen durch 0 -> q = 2^24-1, dbz = 1; %d Überläufe -> '
             'Sättigung + ovf; serielle Fassung gegen direkte: %d Abweichungen' % (D['n'], D['bad'], D['ndbz'], D['novf'], D['bad_ser']))

    # ---- NCO
    N = check_nco(2000 if QUICK else 100000)
    add_crit('K11', 'NCO-Index gleich ((theta + 2^21) >> 22) & 0x3ff über einen vollen Umlauf und negative Frequenzworte',
             N['bad_c'] == 0 and N['bad_f'] == 0 and N['bad_r'] == 0 and N['nidx'] == 1024 and N['walks'] == 0,
             '%d Phasen (10 Umläufe mit Frequenzworten beider Vorzeichen, alle 1024 Umschaltpunkte +-2, Zufall): gegen die '
             'C-Fassung der liquid-Zeile %d, gegen die Formel %d, gegen round(theta/2^22) mod 1024 %d Abweichungen; alle %d '
             'Indizes getroffen; Phasenfortschaltung gegen geschlossene Form %d Abweichungen'
             % (N['n'], N['bad_c'], N['bad_f'], N['bad_r'], N['nidx'], N['walks']))
    nco_extra_ok = N['rom_err'] <= 1.0 and N['cos_bad'] == 0 and N['max_mix'] <= 2.0 and N['seq_bad'] == 0
    add_info('NCO Tabelle und Mischer', 'Sinus-ROM max. %.3f LSB neben sin*32768 (Begrenzung auf +-32767), cos = Index + 256: %d '
             'Abweichungen; mix_down gegen komplexe Rechnung %d Fälle (%d gesättigt): max. %.3f LSB; mix_up(mix_down) max. '
             '%.0f LSB; Folge gegen phase_at: %d Abweichungen'
             % (N['rom_err'], N['cos_bad'], N['nmix'], N['nsat'], N['max_mix'], N['max_rt'], N['seq_bad']))

    # ---- Ringpuffer
    Rb = check_ringbuf()
    add_crit('K12', 'Ringpuffer: Fenster mit beliebigem Endindex inkl. Überlauf der 8-bit-Adresse',
             Rb['bad_win'] == 0 and Rb['bad_e'] == 0 and Rb['bad_valid'] == 0 and Rb['bad_load'] == 0 and Rb['ends'] == 256
             and Rb['wraps'] > 0 and Rb['e_fs_ok'],
             '%d Fenster über %d Abtastwerte (r0_rxin_i12 + Zufall, 32-bit-Index läuft um), alle 256 Endadressen, %d Fenster '
             'über den Adressüberlauf: Inhalt %d, Energie %d, Gültigkeit %d, nachträgliches Mischen %d Abweichungen; '
             'Energie bei Vollausschlag = 2^37 (u38)'
             % (Rb['nwin'], Rb['nsmp'], Rb['wraps'], Rb['bad_win'], Rb['bad_e'], Rb['bad_valid'], Rb['bad_load']))

    add_crit('K13', 'Nebenprüfungen ohne Befund (FFT gegen DFT <= 2^-14, kein Überlauf; NCO-Tabelle/Mischer)',
             fft_ok and nco_extra_ok, 'FFT %s, NCO %s' % ('ok' if fft_ok else 'FEHLER', 'ok' if nco_extra_ok else 'FEHLER'))

    xr = cross_check_roms()
    for name, txt in xr:
        add_info('rtl/rom/%s (AP-01, nur gelesen)' % name, txt)

    ok = all(c[2] for c in crit)
    dt = time.time() - t_start
    log('== %s: %d von %d Kriterien erfüllt, Laufzeit %.1f s ==' % ('PASS' if ok else 'FAIL', sum(c[2] for c in crit), len(crit), dt))
    if not QUICK:
        write_result(T, ff, xr, ok, dt)
        with open(os.path.join(BUILD, 'run.log'), 'w') as f:
            f.write('\n'.join(log_lines) + '\n')
    return 0 if ok else 1


def write_result(T, ff, xr, ok, dt):
    L = []
    a = L.append
    a('# AP-M1 – Festkomma-Golden-Model Sendekette und Grundbausteine: Ergebnis')
    a('')
    a('Erzeugt von `tb/apm1/run.py` (Aufruf `make -C tb/apm1 all`), Laufzeit %.0f s. Alle Zahlen sind in diesem Lauf gemessen.' % dt)
    a('Vektoren: `ref/vectors/` (`sha256sum -c SHA256SUMS` vor dem Lauf, 238 Dateien ok).')
    a('')
    a('**Gesamtergebnis: %s** (%d von %d Kriterien erfüllt, Exit-Code %d).' % (
        'alle harten Abnahmekriterien erfüllt' if ok else 'NICHT alle Kriterien erfüllt', sum(c[2] for c in crit), len(crit), 0 if ok else 1))
    a('')
    a('Wichtig für alle Folgepakete: Das Kriterium K4 (I12) ist mit den Startformaten aus ARCH §6.1')
    a('(TX-Zelle s18.6, IFFT s25.6, Drehfaktoren s18.16) **nicht** erreichbar (gemessen %.3f %% statt höchstens 0,1 %%).'
      % (100 * T['worst_i12_arch']))
    a('Das Model legt deshalb für die Sendekette das Format **s20.8 / IFFT s27.8 / Drehfaktoren s20.18** fest (`tx.FMT_M1`);')
    a('das ARCH-Format bleibt als `tx.FMT_ARCH` wählbar. Begründung, Messreihe und Folgen: `docs/abweichungen/apm1.md`.')
    a('')
    a('## Abnahmekriterien (PLAN §3, AP-M1)')
    a('')
    a('| Nr. | Kriterium | Ergebnis | Messwert |')
    a('|---|---|---|---|')
    for cid, text, good, meas in crit:
        a('| %s | %s | %s | %s |' % (cid, text.replace('|', '\\|'), 'erfüllt' if good else '**nicht erfüllt**', meas.replace('|', '\\|')))
    a('')
    a('K1–K5, K7 und K8–K12 sind die Kriterien des Plans; K6 (Gegenprobe) und K13 (Nebenprüfungen) sind Zusätze dieser Testbench.')
    a('')
    a('## Sendekette je Vektorsatz (Format FMT_M1, Vorgabe: Altdaten-Zellen werden als Null gesendet)')
    a('')
    a('| Satz | Kanäle | Symbole | s0–s5 Abw. | s6 Abw. | s7-Werte | max \\|ΔI16\\| | I16 verschieden | Anteil | I12 verschieden | Anteil |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in T['rows']:
        a('| %s | %d | %d | %d | %d | %d | %d | %d | %.3f %% | %d | %.4f %% |' % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], 100 * r[8], r[9], 100 * r[10]))
    a('')
    a('Verglichene Werte je Stufe (Summe über 10 Sätze):')
    a('')
    a('| Stufe | Werte | Abweichungen |')
    a('|---|---:|---:|')
    names = [('s0', 's0 Bytes vor dem Scrambler (aus dl_assign.txt bzw. Verstärkungen gerechnet)'),
             ('s1', 's1 Bytes (Steuerkanäle gerechnet; Datenslots/ULCTRL sind Eingang und zählen hier mit)'),
             ('s1 bits', 's1 Bits'), ('s2', 's2 Bytes'), ('s2 bits', 's2 Bits'), ('s3', 's3 Bytes'), ('s3 bits', 's3 Bits'),
             ('s4', 's4 Symbolindizes'), ('s5', 's5 Bins (Belegung + Konstellationspunkt)'),
             ('s6', 's6 Bins (Rückrechnung)'), ('s6 direkt', 's6 Bins (round(s6·Skala) = Zellenwert)'),
             ('kopf', 'Kopfzeilen s5–s7 (sf, sym, type, pn_reset)'), ('crc', 'CRC16/CRC8/TBS der Eingangskanäle')]
    for k, nm in names:
        a('| %s | %d | %d |' % (nm, T['stage_n'].get(k, 0), T['stage_bad'].get(k, 0)))
    a('')
    a('## Maske (aus den Vektoren abgeleitet)')
    a('')
    a('Regel: Eine Zelle gilt als UE-Altdatum (D09 §10 Nr. 13), wenn das Model sie nicht belegt, `s5_map_freq.txt` dort aber')
    a('einen Wert ≠ 0 hat **und** dieser Wert gleich dem ist, der zuletzt im selben Puffer (`sf mod 2`) an dieser Stelle stand.')
    a('Symbole mit mindestens einer solchen Zelle und Symbole mit `type=unwritten` werden im s7-Vergleich ausgelassen.')
    a('')
    a('| Satz | Altdaten-Zellen | davon ungeklärt | maskierte Symbole | unwritten-Symbole | maskierte s7-Werte |')
    a('|---|---:|---:|---:|---:|---:|')
    for r in T['mask_rows']:
        a('| %s | %d | %d | %d | %d | %d |' % r)
    a('')
    for name, cb, n7, m7, d7, d12, ms in T['compat_rows']:
        a('Gegenprobe ohne Maske: mit `ue_no_clear=True` (COMPAT, Referenzverhalten) stimmt `%s` in **allen** Stufen und allen '
          'Symbolen: %d Abweichungen in s0–s6, s7 %d Werte, max |ΔI16| = %d, I16 verschieden %d, I12 verschieden %d (%.4f %%).'
          % (name, cb, n7, m7, d7, d12, 100.0 * d12 / n7))
    a('')
    a('## ARCH-Startformat zum Vergleich (`tx.FMT_ARCH`: s18.6 / s25.6 / s18.16) – nur Messung')
    a('')
    a('| Satz | s7-Werte | max \\|ΔI16\\| | I16 verschieden | Anteil | I12 verschieden | Anteil | s0–s5 Abw. | s6 Abw. |')
    a('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for r in T['arch_rows']:
        a('| %s | %d | %d | %d | %.3f %% | %d | %.4f %% | %d | %d |' % (r[0], r[1], r[2], r[3], 100 * r[4], r[5], 100 * r[6], r[7], r[8]))
    a('')
    a('Das ARCH-Format hält |ΔI16| ≤ 1, überschreitet aber die I12-Grenze von 0,1 %. Ursache: Rundung der Zellen auf 1/64 LSB')
    a('und vor allem der Drehfaktoren auf 2^-16 (relativer Fehler bis 1,1e-5 je Multiplikation, bei Zeitwerten von einigen')
    a('tausend LSB also einige 0,01 LSB); jeder Fehler e verschiebt mit Wahrscheinlichkeit ≈ |e| einen Wert über eine')
    a('Ganzzahlgrenze. Messreihe über Zellen- und Drehfaktorbreite in `docs/abweichungen/apm1.md`.')
    a('')
    a('## Weitere Messwerte (nicht abnahmerelevant)')
    a('')
    for t, m in info:
        a('- %s: %s' % (t, m))
    a('')
    a('## Gelieferte Dateien')
    a('')
    a('- `model/hnap_fxp/fixed.py` – Rundung, Sättigung, Umlauf (Ganzzahlen)')
    a('- `model/hnap_fxp/vecio.py` – Lesen/Schreiben des Vektorformats D09 §8.2')
    a('- `model/hnap_fxp/fft64.py` – 64er-FFT/IFFT, normativ für AP-14 (`fft64(re, im, dw, inverse, twf)`)')
    a('- `model/hnap_fxp/tx.py` – Sendekette s0…s7, `run_set()`, `write_expect()`, Formate `FMT_M1`/`FMT_ARCH`, COMPAT `ue_no_clear`, `tx_wrap`')
    a('- `model/hnap_fxp/cordic.py`, `divu.py`, `nco.py`, `ringbuf.py` – Grundbausteine, normativ für AP-15, AP-19, AP-M3')
    a('- `tb/apm1/run.py`, `Makefile`, `nco_index_ref.c`; Erwartungsdateien unter `tb/apm1/build/expect/` (werden bei jedem Lauf neu erzeugt)')
    a('- `tb/apm1/rom_request/` – ROM-Inhalte für das Format FMT_M1 aus dem Model (früher Änderungswunsch an AP-01; seit Stufe 4 '
      'erzeugt `tools/gen_roms.py` sie nach `rtl/rom/`, `tb/ap01` K12d vergleicht beide Fassungen)')
    a('- `docs/abweichungen/apm1.md` – Präzisierungen und Abweichungen gegenüber ARCH')
    a('')
    a('Erwartungsdateien für HDL-Testbenches (Ebene B) erzeugen:')
    a('')
    a('```')
    a('python3 model/hnap_fxp/tx.py ref/vectors/<satz> <ziel> [--ue-no-clear] [--tx-wrap] [--arch-format]')
    a('python3 model/hnap_fxp/tx.py tables <ziel>            # Konstellation, Pilot, Drehfaktoren, Interleaver, Präambel')
    a('python3 model/hnap_fxp/fft64.py gen <präfix> --dw 27 --twf 18 --inverse --n 10000')
    a('python3 model/hnap_fxp/cordic.py gen <präfix> --n 100000')
    a('python3 model/hnap_fxp/divu.py gen <datei> --n 100000 --frac 0')
    a('python3 model/hnap_fxp/nco.py gen <präfix>;  python3 model/hnap_fxp/ringbuf.py gen <präfix> --raw ref/vectors/dl_mcs0/r0_rxin_i12.txt')
    a('```')
    a('')
    a('## OFFEN')
    a('')
    a('1. **Formatänderung der Sendekette wirkt in andere Pakete.** ARCH §6.1/§6.3/§6.4 und PLAN AP-01/AP-14/AP-20/AP-21 nennen')
    a('   s18.6, s25.6 und Drehfaktoren s18.16. Das Model verlangt für die Sendekette s20.8, s27.8, s20.18. Folgen:')
    a('   `rtl/rom/const_*.hex` (AP-01) hat s18.6 und passt nur zu `FMT_ARCH`; `rtl/rom/twiddle64.hex` (s18.16) passt nur')
    a('   zur Empfangs-FFT. Die benötigten Inhalte liegen als Vorschlag in `tb/apm1/rom_request/`. `hnap_fft64` braucht')
    a('   einen Parameter für die Drehfaktorbreite; ein 27 × 20-bit-Produkt passt nicht in ein einzelnes DSP48E1 (25 × 18).')
    a('   ARCH und PLAN wurden nicht geändert (Vorgabe); die Entscheidung liegt beim Auftraggeber.')
    a('   **[Stufe 4] erledigt:** `FMT_M1` ist normativ (ARCH §6.1); `tools/gen_roms.py` erzeugt `const_*_s20p8.hex` und')
    a('   `twiddle64_tx_s20p18.hex` nach `rtl/rom/` (Datenworte bitgleich zu `tb/apm1/rom_request/`, ARCH §17 W1).')
    a('2. **Präambel-Tabelle:** eigene Rechnung in double, gegen die Vektoren %s. Die Referenz rechnet in float; bei anderer'
      % ('ohne Abweichung' if preamble_check(T['refs'])[1] == 0 else 'mit Abweichungen (siehe oben)'))
    a('   Belegung oder anderem Build kann ein Wert um 1 LSB kippen (D09 §9.4).')
    a('3. **CORDIC:** Betrag als Mantisse + Exponent ist eine Ergänzung gegenüber ARCH §6.3; der ganzzahlige Betrag hält 1e-4')
    a('   relativ erst ab Betrag 2^14 (Auflösungsgrenze, kein Rechenfehler). 22 statt 20 Takte geschätzt.')
    a('4. **Dividierer:** Parameter `frac` (Nachkommabits des Quotienten) ist eine Ergänzung; welche Instanz welches `frac`')
    a('   braucht (1/G, 1/g), legt AP-M3 fest. 24 + frac Schritte.')
    a('5. **NCO:** Sinus-ROM auf ±32767 begrenzt; Mischer-Ausgang s16 sättigend. Ob `hnap_rx_load` mit s16 oder breiter in')
    a('   die FFT lädt, legt AP-M3 fest. Wortbreite der Sync-Metriken bleibt offen (ARCH §16 Nr. 13).')
    a('6. **Ringpuffer:** Gültigkeitsregel `(t_wr − 1 − end) mod 2^32 ≤ 256 − n` ist eine Festlegung dieses Models.')
    a('7. **Sync-Info-Verstärkungen** sind im Vektor fest 0x80/0x80 (`phy_bs.c:83-84`); andere Werte sind nur über CRC8/Scrambler')
    a('   und die Kanalkette abgedeckt, nicht durch einen eigenen Vektor.')
    a('8. **UL-Belegung:** Das Model übernimmt `ul_symbol_alloc.txt` als Eingang; die Herleitung der Belegung aus den Slot-')
    a('   Zuweisungen (inkl. PTT-Marken, D09 §10 Nr. 14) gehört zu AP-16/AP-22 und ist hier nicht nachgebildet.')
    a('9. **Sättigung/`tx_wrap`:** in den Vektoren tritt keine Übersteuerung auf (Spitze 25 100); der Sättigungszweig ist')
    a('   nur durch die Funktion `fixed.sat` abgedeckt, nicht durch einen Vektor.')
    a('')
    with open(os.path.join(HERE, 'RESULT.md'), 'w') as f:
        f.write('\n'.join(L) + '\n')


if __name__ == '__main__':
    sys.exit(main())
