#!/usr/bin/env python3
"""
run.py - Testbench AP-M2: Festkomma-Golden-Model des Empfangs-Backends
(model/hnap_fxp/{demap,deint,viterbi,crc,rx_backend}.py, model/c/vit_ref.c).

Erwartungswerte kommen ausschließlich aus der C-Referenz:
  - REF/vectors (r1..r5, b1..b4, s0, dl_assign, tables), REF/vectors_ext (vitstress, demap, inj_*, dlch_mix,
    loop_mcs6_ch), REF/liquid_dump, rtl/rom (AP-01, dort gegen die Referenz geprüft);
  - build/demap_ref: der unveränderte Soft-Demapper der liquid-Bibliothek aus ref/prefix, aufgerufen mit bereits
    auf s16.13 quantisierten Zellen (Vergleich bei identischem Eingang).
Das Model wird nie gegen sich selbst geprüft; wo zwei Rechenwege des Models verglichen werden (Tabelle gegen
Tauschdurchgänge, Python gegen C, skalar gegen numpy), werden beide zusätzlich gegen die Referenz geprüft.

Exit-Code 0 nur, wenn alle harten Abnahmekriterien (PLAN §3, AP-M2) erfüllt sind. Schreibt RESULT.md.

    python3 run.py [--quick]     (--quick: Teilmenge der Stress-/Demapper-Vektoren, kein RESULT.md)
"""
import math
import os
import random
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True          # keine __pycache__-Verzeichnisse im gemeinsamen Baum
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model'))
import numpy as np                                                      # noqa: E402
from hnap_fxp import vecio, demap, deint, viterbi, crc, rx_backend as rb   # noqa: E402

VEC = os.path.join(ROOT, 'ref', 'vectors')
EXT = os.path.join(ROOT, 'ref', 'vectors_ext')
BUILD = os.path.join(HERE, 'build')
DEMAP_REF = os.path.join(BUILD, 'demap_ref')
VIT_REF = os.path.join(BUILD, 'vit_ref')
QUICK = '--quick' in sys.argv
DL_SETS = ['dl_mix'] + ['dl_mcs%d' % i for i in range(7)]
LOOP_SETS = ['loop_mcs0', 'loop_mcs6']
MODNAME = {2: 'qpsk', 4: 'qam16', 6: 'qam64', 8: 'qam256'}

crit = []                               # (id, text, erfüllt, messwert)
info = []
log_lines = []
T0 = time.time()


def log(s):
    print(s)
    sys.stdout.flush()
    log_lines.append(s)


def add_crit(cid, text, ok, meas):
    crit.append((cid, text, bool(ok), meas))
    log('[%s] %-4s %s -- %s   (t = %.0f s)' % ('ok' if ok else 'FAIL', cid, text, meas, time.time() - T0))


def add_info(text, meas):
    info.append((text, meas))
    log('[info] %s -- %s' % (text, meas))


def de(x, nd=3):
    """Zahl mit Dezimalkomma."""
    return (('%.' + str(nd) + 'f') % x).replace('.', ',')


# ====================================================================================== Hilfen
def r34_of(n, nsoft):
    if nsoft == 8 * viterbi.enc_len_bytes(n, False):
        return False
    if nsoft == 8 * viterbi.enc_len_bytes(n, True):
        return True
    raise ValueError('len=%d passt nicht zu dec_len=%d' % (nsoft, n))


def key_ue(h):
    return (int(h['fed_sf']), int(h['fed_sym']))


def key_bs(h):
    return (int(h['sf']), int(h['sym']))


class SetData:
    """Dateien eines RX-Satzes: side 'ue' (r1..r4) oder 'bs' (b1..b4)."""

    def __init__(self, base, name, side, assign_dir=None):
        self.name = name
        self.assign_dir = assign_dir            # Satz, dessen dl_assign.txt gilt (inject-Sätze haben keine eigene)
        self.dir = os.path.join(base, name)
        self.side = side
        p = {'ue': ('r2_llr', 'r3_fecin_soft', 'r4_dec_bytes'), 'bs': ('b2_bs_llr', 'b3_bs_fecin_soft', 'b4_bs_dec_bytes')}[side]
        self.kf = key_ue if side == 'ue' else key_bs
        self.f3 = os.path.join(self.dir, p[1] + '.txt')
        self.r2 = vecio.read_records(os.path.join(self.dir, p[0] + '.txt'))
        self.r3 = vecio.read_records(self.f3)
        self.r4 = vecio.read_records(os.path.join(self.dir, p[2] + '.txt'), vecio.HEXB)
        self.d2 = {self.kf(h): d for h, d in self.r2}
        self.d3 = {self.kf(h): d for h, d in self.r3}
        self.d4 = {self.kf(h): d for h, d in self.r4}
        self.unique = (len(self.d2) == len(self.r2) and len(self.d3) == len(self.r3) and len(self.d4) == len(self.r4))

    def model(self, compat):
        if self.side == 'ue':
            asg = vecio.load_dl_assign(os.path.join(self.assign_dir, 'dl_assign.txt')) if self.assign_dir else None
            return rb.run_ue_set(self.dir, compat=compat, userid=2, assign=asg)
        return rb.run_bs_set(self.dir, compat=compat, ul_mcs=rb.loop_ul_mcs(self.dir))


def base_sets():
    return [SetData(VEC, s, 'ue') for s in DL_SETS] + [SetData(VEC, s, 'bs') for s in LOOP_SETS]


# ====================================================================================== T: Tabellen/Konstanten
def check_tables():
    bad = 0
    n = 0
    # Interleaver-Vorwärtstabelle: Model (aus interleaver_encode hergeleitet) gegen REF-Tabellen und AP-01-ROM
    rom = [int(l.split('//')[0], 16) for l in open(os.path.join(ROOT, 'rtl', 'rom', 'ilv_tab.hex')) if l.split('//')[0].strip()]
    base = [int(l.split('//')[0], 16) for l in open(os.path.join(ROOT, 'rtl', 'rom', 'ilv_base.hex')) if l.split('//')[0].strip()]
    for m in range(7):
        enc = rb.chan_params('dlslot', m)['enc']
        tab = deint.forward_table(enc)
        ref = [d for _, dd in vecio.read_records(os.path.join(VEC, 'tables', 'intlv_perm_mcs%d.txt' % m)) for d in dd]
        dump = [int(l.split()[-1]) for l in open(os.path.join(ROOT, 'ref', 'liquid_dump', 'il_perm_%d.txt' % enc)) if l.strip() and not l.startswith('#')]
        romm = rom[base[m]:base[m + 1]]
        n += len(tab)
        bad += (tab != ref) + (tab != romm) + (tab != dump) + (sorted(tab) != list(range(8 * enc)))
    add_info('T1 Interleaver-Vorwärtstabelle des Models (MCS 0…6) gegen `tables/intlv_perm_mcs*.txt`, '
             '`liquid_dump/il_perm_*.txt` und `rtl/rom/ilv_tab.hex`', '%d Einträge, %d abweichende Tabellen' % (n, bad))
    tb = bad
    # Nachbar-ROM gegen liquid_dump
    bad = 0
    n = 0
    for bps in (4, 6, 8):
        tab = demap.load_softtab(bps)
        ref = []
        for l in open(os.path.join(ROOT, 'ref', 'liquid_dump', 'softtab_%d.txt' % (1 << bps))):
            if l.strip():
                ref.append([int(x) for x in l.split(':')[1].split()])
        n += 4 * len(tab)
        bad += sum(1 for a, b in zip(tab, ref) if a != b) + (len(tab) != len(ref))
    zero256 = sum(row.count(0) for row in demap.load_softtab(8))
    add_info('T2 Nachbar-ROM `rtl/rom/softtab_{16,64,256}.hex` (vom Model gelesen) gegen `liquid_dump/softtab_*.txt`',
             '%d Einträge, %d abweichende Zeilen; Symbol 0 in der 256-QAM-Tabelle %d-mal' % (n, bad, zero256))
    tb += bad + (zero256 != 0)
    # MCS-Tabelle, Pilot-Tabellen, Belegung gegen cfg.txt
    cfg = vecio.load_cfg(os.path.join(VEC, 'dl_mix', 'cfg.txt'))
    bad = 0
    for m in range(7):
        c = cfg['mcs'][m]
        p = rb.chan_params('dlslot', m)
        bad += (c['bps'] != p['bps']) + (c['tbs'] != p['n']) + (c['enc'] != p['enc']) + (('P34' in c['fec']) != p['r34'])
        bad += (len(rb.channel_cells('dlslot', 0, m)) != c['nsym']) + (len(rb.channel_cells('ulslot', 2, m)) != c['nsym'])
    bad += (cfg['pilot_symbols_tx'] != rb.PILOT_DL) + (cfg['pilot_symbols_rx'] != rb.PILOT_UL) + (cfg['subcarrier_alloc'] != rb.ALLOC)
    add_info('T3 MCS-Tabelle, Zellenzahl je Slot, Pilot-Tabellen (DL/UL), Trägerbelegung gegen `dl_mix/cfg.txt`', '%d Abweichungen' % bad)
    tb += bad
    # CRC-Prüfwerte (D04 §6.7, gemessen an der Bibliothek) und Scrambler (D04 §6.8)
    msg = [ord(c) for c in '123456789']
    bad = (crc.crc8(msg) != 0x23) + (crc.crc16(msg) != 0xB4D3) + (crc.crc8([0]) != 0xCF) + (crc.crc16([0]) != 0x4040)
    bad += crc.descramble([0x80, 0x01, 0xa5, 0x5a, 0xff, 0x00, 0x12, 0x34]) != [0x34, 0x6b, 0x2e, 0x9f, 0x4b, 0x6a, 0x99, 0xf1]
    mask = [int(l, 16) for l in open(os.path.join(VEC, 'tables', 'scramble_mask.txt')) if l.strip() and not l.startswith('#')]
    bad += list(crc.SCRAMBLE_MASK) != mask[:4]
    add_info('T4 CRC8/CRC16-Prüfwerte (0x23, 0xB4D3, 0xCF, 0x4040), Scrambler-Testvektor und `tables/scramble_mask.txt`', '%d Abweichungen' % bad)
    tb += bad
    # Positionen des Vergleichsmodus (PLAN AP-18 / D09 §7.3)
    exp = {0: (1006, 1007), 4: (3018, 3023), 5: (3012, 3015), 6: (4024, 4031)}
    bad = 0
    for m, (a, b) in exp.items():
        p = rb.chan_params('dlslot', m)
        bad += (rb.compat_written('dlslot', m) != a) + (p['nsoft'] - 1 != b)
    add_info('T5 Positionen des Vergleichsmodus: MCS 0: 1006–1007, MCS 4: 3018–3023, MCS 5: 3012–3015, MCS 6: 4024–4031 (D09 §7.3)',
             '%d Abweichungen; außerdem MCS 1: %d–999, MCS 2: %d–2015, MCS 3: %d–2007, DLCTRL: %d–127, ULCTRL: %d–63'
             % (bad, rb.compat_written('dlslot', 1), rb.compat_written('dlslot', 2), rb.compat_written('dlslot', 3),
                rb.compat_written('dlctrl'), rb.compat_written('ulctrl')))
    tb += bad
    add_crit('T', 'Tabellen und Konstanten des Models gleich der Referenz (T1–T5)', tb == 0, '%d Abweichungen' % tb)


# ====================================================================================== K1: r3 -> r4, b3 -> b4
def check_viterbi(sets):
    nrec = 0
    nbytes = 0
    bad = 0
    per = []
    for s in sets:
        b = 0
        if len(s.r3) != len(s.r4):
            b += 1
        for (h3, d3), (h4, d4) in zip(s.r3, s.r4):
            n = int(h3['dec_len'])
            out = viterbi.fec_decode_soft(d3, n, r34_of(n, len(d3)))
            nrec += 1
            nbytes += n
            if out != d4 or s.kf(h3) != s.kf(h4):
                b += 1
        per.append('%s %d' % (s.name, len(s.r3)))
        bad += b
    add_crit('K1', '`r3 → r4` und `b3 → b4` bytegleich, alle Datensätze (`viterbi.py`, skalare Fassung)', bad == 0,
             '%d Datensätze, %d Bytes, **%d** abweichende Datensätze (%s)' % (nrec, nbytes, bad, ', '.join(per)))
    # dasselbe mit model/c/vit_ref.c
    bad = 0
    nrec = 0
    for s in sets:
        out = os.path.join(BUILD, 'vit_%s.txt' % s.name)
        rc = subprocess.run([VIT_REF, 'decode', s.f3, out], capture_output=True, text=True)
        if rc.returncode != 0:
            bad += 1
            log(rc.stderr)
            continue
        got = vecio.read_records(out, vecio.HEXB)
        nrec += len(got)
        bad += (len(got) != len(s.r4)) + sum(1 for (_, a), (_, b) in zip(got, s.r4) if a != b)
        os.remove(out)
    add_crit('K1c', '`r3 → r4` und `b3 → b4` bytegleich mit `model/c/vit_ref.c`', bad == 0,
             '%d Datensätze, **%d** abweichend; `vit_ref selftest` Exit %d'
             % (nrec, bad, subprocess.run([VIT_REF, 'selftest'], capture_output=True).returncode))


# ====================================================================================== K2: r2 -> r3
def check_deint(sets):
    nrec = 0
    nsoft = 0
    bad_tab = 0
    bad_ref = 0
    missing = 0
    for s in sets:
        for h, d in s.r2:
            k = s.kf(h)
            if k not in s.d3:
                missing += 1
                continue
            n = len(d) // 8
            nrec += 1
            nsoft += len(d)
            bad_tab += sum(1 for a, b in zip(deint.deinterleave(d, n), s.d3[k]) if a != b) + (len(d) != len(s.d3[k]))
            bad_ref += sum(1 for a, b in zip(deint.deinterleave_ref(d, n), s.d3[k]) if a != b)
    add_crit('K2', '`r2 → r3` (Deinterleaver) exakt; ebenso `b2 → b3`', bad_tab == 0 and bad_ref == 0 and missing == 0 and nrec > 0,
             '%d Datensätze, %d Softbits; Tabellenweg `dec[i] = soft[tab[i]]`: **%d** Abweichungen; Nachbildung der vier '
             'Tauschdurchgänge: **%d** Abweichungen; %d Datensätze ohne Gegenstück' % (nrec, nsoft, bad_tab, bad_ref, missing))


# ====================================================================================== K3/K4/K5: r1 -> r2 -> r4
def float_qpsk(x):
    """Formel der Referenz in float-Arithmetik (modem_qpsk.c:86-98) für einen unquantisierten Eingang."""
    f = np.float32
    v = (f(-2.0) * f(x)) * f(5.8)
    v = float(v * f(16) + f(127))
    v = int(v)                              # C-Cast: Abschneiden zur Null
    return 0 if v < 0 else 255 if v > 255 else v


def cmp_demap(s, chans, hist, st, masked):
    """Model-Softbits (compat) gegen r2/b2 (Datenslots) bzw. r3/b3 (Steuerkanäle).
    hist[bps][delta] an geschriebenen Positionen; st: Zähler; masked: Positionen ab W zählen getrennt."""
    for c in chans:
        k = c['key']
        kind = c['kind']
        p = rb.chan_params(kind, c['mcs'])
        w = rb.compat_written(kind, c['mcs'])
        if kind in rb.DATA_KINDS:
            ref = s.d2.get(k)
            mod = c['llr']
        else:
            ref = s.d3.get(k)
            mod = c['fecin']
        if ref is None or len(ref) != len(mod):
            st['missing'] += 1
            continue
        st['chan'] += 1
        lim = min(w, len(mod))
        hb = hist.setdefault(p['bps'], {})
        for i in range(lim):
            dlt = mod[i] - ref[i]
            hb[dlt] = hb.get(dlt, 0) + 1
            if dlt and p['bps'] == 2:
                st['qpsk_dev'].append((s.name, k, i, mod[i], ref[i], c['cells'][i // 2][1 - (i % 2)]))
        if lim < len(mod):
            st['tail_rec'] += 1
            st['tail_pos'] += len(mod) - lim
            st['tail_model_not127'] += sum(1 for i in range(lim, len(mod)) if mod[i] != 127)
            n127 = sum(1 for i in range(lim, len(mod)) if ref[i] == 127)
            st['tail_ref_127'] += n127
            if n127 != len(mod) - lim:
                st['tail_ref_rec_bad'] += 1
                masked.setdefault(s.name, [0, 0])[0] += 1
            masked.setdefault(s.name, [0, 0])[1] += 1


def new_stat():
    return dict(chan=0, missing=0, qpsk_dev=[], tail_rec=0, tail_pos=0, tail_model_not127=0, tail_ref_127=0, tail_ref_rec_bad=0)


def hist_text(hist):
    out = []
    for bps in sorted(hist):
        h = hist[bps]
        tot = sum(h.values())
        mx = max(abs(d) for d in h) if h else 0
        ne = tot - h.get(0, 0)
        out.append('%s: %d Softbits, max \\|Δ\\| = %d, %d ≠ 0 (%s %%)' % (MODNAME[bps].upper(), tot, mx, ne, de(100.0 * ne / tot if tot else 0, 2)))
    return '; '.join(out)


def check_chain(sets):
    hist = {}
    st = new_stat()
    masked = {}
    dec_bad = {True: 0, False: 0}
    dec_n = {True: 0, False: 0}
    cover_bad = 0
    crc_bad = 0
    nrach = 0
    nc_diff = 0
    nc_tail = 0
    models = {}
    for s in sets:
        for compat in (True, False):
            ch = s.model(compat)
            models[(s.name, compat)] = ch
            keys = set()
            for c in ch:
                keys.add(c['key'])
                dec_n[compat] += 1
                if s.d4.get(c['key']) != c['dec']:
                    dec_bad[compat] += 1
                if not c['crc_ok']:
                    crc_bad += 1
            # jede Referenz-Dekodierung muss einen Model-Kanal haben (außer RACH: nicht in b1 enthalten)
            for h, d in s.r3:
                if s.kf(h) not in keys:
                    if s.side == 'bs' and len(d) == 64 and int(h['dec_len']) == 3 and s.kf(h) not in s.d1keys:
                        nrach += compat
                    else:
                        cover_bad += 1
            cover_bad += len(ch) - len(keys)
        cmp_demap(s, models[(s.name, True)], hist, st, masked)
        # ohne Vergleichsmodus: nur die Positionen ab W dürfen sich vom Vergleichsmodus unterscheiden
        for a, b in zip(models[(s.name, True)], models[(s.name, False)]):
            w = rb.compat_written(a['kind'], a['mcs'])
            nc_diff += sum(1 for i in range(min(w, len(a['llr']))) if a['llr'][i] != b['llr'][i])
            nc_tail += len(a['llr']) - min(w, len(a['llr']))
    qam_ok = all(abs(d) <= 1 for bps in hist if bps > 2 for d in hist[bps])
    qpsk_ok = all(d == 0 for d in hist.get(2, {}))
    add_crit('K3', '`r1 → r2` (und `b1 → b2`, Steuerkanäle `r1 → r3`): QPSK exakt, QAM `|Δ| ≤ 1 LSB`, Eingang auf s16.13 quantisiert, '
             'Vergleichsmodus; verglichen an allen von der Referenz geschriebenen Positionen', qam_ok and qpsk_ok and st['missing'] == 0 and st['chan'] > 0,
             '%d Kanäle; %s; %d Kanäle ohne Gegenstück' % (st['chan'], hist_text(hist), st['missing']))
    add_crit('K4', 'letzte Positionen je Kanal (ab `W`, von der Referenz nicht geschrieben) = 127 im Vergleichsmodus', st['tail_model_not127'] == 0 and st['tail_rec'] > 0,
             'Model: %d Kanäle mit zusammen %d solchen Positionen, davon **%d** ≠ 127. Basisvektoren an denselben Positionen: %d von %d Werten = 127, '
             '%d Kanäle tragen dort andere Werte (%s) – uninitialisierter Speicher der Referenz, siehe Befund B1'
             % (st['tail_rec'], st['tail_pos'], st['tail_model_not127'], st['tail_ref_127'], st['tail_pos'], st['tail_ref_rec_bad'],
                ', '.join('%s %d/%d' % (k, v[0], v[1]) for k, v in sorted(masked.items()) if v[0]) or 'keine'))
    add_crit('K5', 'dekodierte Bytes der ganzen Kette `r1 → r4` / `b1 → b4` gleich der Referenz – mit und **ohne** Vergleichsmodus',
             dec_bad[True] == 0 and dec_bad[False] == 0 and cover_bad == 0 and dec_n[False] > 0,
             'mit Vergleichsmodus %d Kanäle, **%d** abweichend; ohne Vergleichsmodus %d Kanäle, **%d** abweichend; %d Kanäle ohne Zuordnung; '
             '%d RACH-Datensätze nur über `b3 → b4` geprüft (Zellen stehen nicht in `b1`); ohne Vergleichsmodus ändern sich %d von %d Softbits '
             'an geschriebenen Positionen (Soll 0) und %d Positionen ab `W` werden echt demoduliert'
             % (dec_n[True], dec_bad[True], dec_n[False], dec_bad[False], cover_bad, nrach, nc_diff,
                sum(sum(h.values()) for h in hist.values()), nc_tail))
    return models, crc_bad


def check_inj(sets_inj):
    """Erweiterte Sätze mit r1/b1 bytegleich zur Basis, aber definiert 127 an den ungeschriebenen Positionen:
    Vergleich OHNE Maske über die volle Länge."""
    nrec = 0
    nsoft = 0
    hist = {}
    same_r1 = 0
    tail = 0
    tail_bad = 0
    for s, base in sets_inj:
        f = 'r1_rxfreq.txt' if s.side == 'ue' else 'b1_bs_rxfreq.txt'
        same_r1 += open(os.path.join(s.dir, f), 'rb').read() == open(os.path.join(VEC, base, f), 'rb').read()
        for c in s.model(True):
            ref = s.d2.get(c['key']) if c['kind'] in rb.DATA_KINDS else s.d3.get(c['key'])
            mod = c['llr'] if c['kind'] in rb.DATA_KINDS else c['fecin']
            if ref is None or len(ref) != len(mod):
                tail_bad += 1
                continue
            nrec += 1
            nsoft += len(mod)
            bps = rb.chan_params(c['kind'], c['mcs'])['bps']
            hb = hist.setdefault(bps, {})
            for a, b in zip(mod, ref):
                hb[a - b] = hb.get(a - b, 0) + 1
            w = rb.compat_written(c['kind'], c['mcs'])
            for i in range(min(w, len(mod)), len(mod)):
                tail += 1
                tail_bad += (mod[i] != 127) + (ref[i] != 127)
    ok = (same_r1 == len(sets_inj) and tail_bad == 0 and all(d == 0 for d in hist.get(2, {}))
          and all(abs(d) <= 1 for b in hist if b > 2 for d in hist[b]) and nrec > 0)
    add_crit('K4b', 'Vergleichsmodus gegen die `inject`-Sätze aus AP-H1 (`inj_dl_*`, `inj_bs_loop_*`: Zellen bytegleich zur Basis, '
             'ungeschriebene Positionen dort definiert 127) **ohne Maske über die volle Länge**: QPSK exakt, QAM `|Δ| ≤ 1`', ok,
             '%d von %d Sätzen mit bytegleichem `r1`/`b1`; %d Kanäle, %d Softbits; %s; %d Positionen ab `W`, davon **%d** nicht 127 (Model oder Referenz)'
             % (same_r1, len(sets_inj), nrec, nsoft, hist_text(hist), tail, tail_bad))


# ====================================================================================== K6: CRC, Descrambler, DLCTRL
def check_crc(sets, models, crc_bad):
    n_slot = 0
    bad_slot = 0
    n_ctl = 0
    bad_ctl = 0
    n_asg = 0
    bad_asg = 0
    n_ul = 0
    bad_ul = 0
    for s in sets:
        ch = models[(s.name, True)]
        if s.side == 'ue':
            r5 = {}
            for l in open(os.path.join(s.dir, 'r5_result.txt')):
                kv = dict(t.split('=', 1) for t in l.split() if '=' in t)
                if 'slot' in kv and 'crc_ok' in kv:
                    r5[(int(kv['sf']), int(kv['slot']))] = (int(kv['crc_ok']), int(kv['brcst']), int(kv['len']))
            s0 = {}
            for h, d in vecio.read_records(os.path.join(s.dir, 's0_prescramble_bytes.txt'), vecio.HEXB):
                s0[(int(h['sf']), h['kind'])] = d
            asg = vecio.load_dl_assign(os.path.join(s.dir, 'dl_assign.txt'))
            seen = set()
            for c in ch:
                if c['kind'] == 'dlslot':
                    n_slot += 1
                    e = r5.get((c['sf'], c['slot']))
                    seen.add((c['sf'], c['slot']))
                    if e is None or e[0] != int(c['crc_ok']) or e[2] != len(c['dec']):
                        bad_slot += 1
                else:
                    n_ctl += 1
                    if s0.get((c['sf'], c['kind'])) != c['plain'] or not c['crc_ok']:
                        bad_ctl += 1
                    if c['kind'] == 'dlctrl':
                        a = asg[c['sf']]
                        exp = ([crc.UE_ASSIGNED if v == 2 else crc.BRCST_ASSIGNED if v == 1 else 0 for v in a['dd']],
                               [int(v == 2) for v in a['ud']], [int(v == 2) for v in a['uc']])
                        n_asg += 1
                        bad_asg += (tuple(exp) != tuple(c['assign']))
                        bad_asg += crc.dlctrl_nibbles(c['plain']) != a['dd'] + a['ud'] + a['uc']
                        # verfälschter CRC -> alle Zuweisungen 0
                        z = crc.parse_dlctrl(c['plain'], False, 2)
                        bad_asg += z != ([0] * 4, [0] * 4, [0] * 2)
            bad_slot += len(set(r5) - seen) + len(seen - set(r5))
        else:
            u1 = vecio.read_records(os.path.join(s.dir, 'u1_ue_fecin_bytes.txt'), vecio.HEXB)
            sent = [d for _, d in u1]
            for c in ch:
                n_ul += 1
                if c['plain'] not in sent or not c['crc_ok']:
                    bad_ul += 1
    add_crit('K6', 'CRC-Prüfung, Descrambler und DLCTRL-Auswertung gegen die Referenz', bad_slot + bad_ctl + bad_asg + bad_ul + crc_bad == 0 and n_slot > 0,
             'DL-Slots: `crc_ok` und Länge gleich `r5_result.txt` in %d von %d; DLCTRL/Sync-Info: Klartext nach Descrambler gleich '
             '`s0_prescramble_bytes` und CRC8 richtig in %d von %d; DLCTRL-Zuweisungen (Nutzer 2, Broadcast) gleich `dl_assign.txt` und bei '
             'verfälschtem CRC alle 0 in %d von %d; UL-Kanäle der BS: Bytes gleich einem gesendeten Kanal aus `u1_ue_fecin_bytes` und CRC richtig in '
             '%d von %d; Kanäle mit `crc_ok = 0` insgesamt: %d'
             % (n_slot - bad_slot, n_slot, n_ctl - bad_ctl, n_ctl, n_asg - min(bad_asg, n_asg), n_asg, n_ul - bad_ul, n_ul, crc_bad))


# ====================================================================================== K7: Stressvektoren
def read_soft_blocks(fn):
    """Vektordatei mit gleich langen Datensätzen -> (Kopfzeilen, Feld [B, len] uint8)."""
    txt = open(fn).read()
    heads = re.findall(r'^#.*$', txt, flags=re.M)
    parts = re.split(r'^#.*$', txt, flags=re.M)[1:]
    arr = np.array([np.array(p.split(), dtype=np.uint8) for p in parts])
    return heads, arr


def read_byte_blocks(fn):
    txt = open(fn).read()
    parts = re.split(r'^#.*$', txt, flags=re.M)[1:]
    return np.array([[int(x, 16) for x in p.split()] for p in parts], dtype=np.uint8)


def check_stress():
    d = os.path.join(EXT, 'vitstress')
    sets = ['mcs%d' % i for i in range(7)] + ['ctrl3', 'ctrl6']
    tot = 0
    bad_c = 0
    bad_np = 0
    bad_sc = 0
    n_sc = 0
    errblk = 0
    per = []
    for name in sets:
        fin = os.path.join(d, 'vit_%s_in_soft.txt' % name)
        exp = read_byte_blocks(os.path.join(d, 'vit_%s_out_bytes.txt' % name))
        msg = read_byte_blocks(os.path.join(d, 'vit_%s_msg_bytes.txt' % name))
        nblk, n = exp.shape
        # (a) model/c/vit_ref.c über die ganze Datei, Dateivergleich Byte für Byte
        out = os.path.join(BUILD, 'stress_%s_out.txt' % name)
        rc = subprocess.run([VIT_REF, 'decode', fin, out], capture_output=True, text=True)
        same = rc.returncode == 0 and open(out, 'rb').read() == open(os.path.join(d, 'vit_%s_out_bytes.txt' % name), 'rb').read()
        if not same:
            got = read_byte_blocks(out) if rc.returncode == 0 else np.zeros_like(exp)
            bad_c += int((got != exp).any(axis=1).sum()) if got.shape == exp.shape else nblk
        if os.path.exists(out):
            os.remove(out)
        # (b) viterbi.py, numpy-Fassung, alle Blöcke
        heads, soft = read_soft_blocks(fin)
        r34 = r34_of(n, soft.shape[1])
        sel = slice(0, 200) if QUICK else slice(None)
        got = viterbi.decode_batch(viterbi.depuncture_batch(soft[sel], n, r34), n)
        bad_np += int((got != exp[sel]).any(axis=1).sum())
        # (c) viterbi.py, skalare (normative) Fassung, Stichprobe: Blöcke 0..9 (alle sigma), 3 (Auslöschungen), 49 (Rauschen), letzter
        for b in sorted(set(list(range(10)) + [49, nblk - 1])):
            o = viterbi.fec_decode_soft([int(x) for x in soft[b]], n, r34)
            n_sc += 1
            bad_sc += (o != [int(x) for x in exp[b]])
        eb = int((exp != msg).any(axis=1).sum())
        errblk += eb
        tot += nblk
        per.append('%s %d (%d mit Restfehlern)' % (name, nblk, eb))
    add_crit('K7', 'Viterbi-Stressvektoren aus AP-H1 (`vectors_ext/vitstress`, ≥ 2000 stark gestörte Blöcke je Blockgröße): Ausgang bytegleich zu '
             '`fec_decode_soft`', bad_c == 0 and bad_np == 0 and bad_sc == 0 and tot >= (18000 if not QUICK else 1),
             '%d Blöcke in 9 Blockgrößen (%s); `vit_ref.c`: **%d** abweichend (Ausgabedatei bytegleich zur Referenzdatei); `viterbi.py` numpy-Fassung%s: '
             '**%d** abweichend; `viterbi.py` skalare Fassung, Stichprobe %d Blöcke: **%d** abweichend; nicht trivial: %d Blöcke enthalten Restbitfehler'
             % (tot, '; '.join(per), bad_c, ' (--quick: je 200 Blöcke)' if QUICK else ', alle Blöcke', bad_np, n_sc, bad_sc, errblk))


# ====================================================================================== K8/K9: Demapper-Vektoren
def liquid_demap(bps, pts):
    """Referenz bei identischem Eingang: modem_demodulate_soft der Bibliothek für s16.13-Zellen."""
    inp = ''.join('%d %d\n' % p for p in pts)
    out = subprocess.run([DEMAP_REF, str(bps)], input=inp, capture_output=True, text=True, check=True).stdout
    arr = np.array(out.split(), dtype=np.int64).reshape(len(pts), bps + 1)
    return arr


def float_axis_index(x, bps):
    """Achsenindex der harten Entscheidung für einen UNquantisierten Eingang (Schwellen 2k*alpha)."""
    half = (1 << (bps // 2)) // 2
    alpha = 1.0 / math.sqrt(demap.A2[bps])
    return sum(1 for k in range(-(half - 1), half) if x > 2 * k * alpha)


def check_demap_vectors():
    d = os.path.join(EXT, 'demap')
    rnd = random.Random(0xA9B2)
    res_id = []         # identischer Eingang (liquid auf quantisierten Zellen)
    res_fl = []         # AP-H1-Vektoren (Float-Eingang unquantisiert)
    ok_id = True
    ok_fl = True
    n_exh = 0
    for bps in (2, 4, 6, 8):
        name = MODNAME[bps]
        pts_f = vecio.read_records(os.path.join(d, 'dem_%s_in.txt' % name), vecio.FLTS)[0][1]
        llr = np.array(vecio.read_records(os.path.join(d, 'dem_%s_llr.txt' % name))[0][1], dtype=np.int64)
        sym = vecio.read_records(os.path.join(d, 'dem_%s_sym.txt' % name))[0][1]
        if QUICK:
            pts_f = pts_f[:20000] + pts_f[200000:220000]
            llr = np.concatenate([llr[:20000 * bps], llr[200000 * bps:220000 * bps]])
            sym = sym[:20000] + sym[200000:220000]
        npt = len(pts_f)
        llr = llr.reshape(npt, bps)
        pts_q = [demap.quantize_cell(c) for c in pts_f]
        # Zusatzpunkte nur für den Vergleich bei identischem Eingang: voller s16-Bereich, Achsen vollständig
        extra = [(rnd.randrange(-32768, 32768), rnd.randrange(-32768, 32768)) for _ in range(20000 if QUICK else 100000)]
        exh = [(n, -n - 1) for n in range(-32768, 32768)]            # jede Komponente nimmt jeden der 65 536 Werte an
        n_exh = len(exh)
        allq = pts_q + extra + exh
        mod = [demap.demap(bps, i, q) for i, q in allq]
        ref = liquid_demap(bps, allq)
        # ---- identischer Eingang
        hard_bad = 0
        hist = {}
        for (ms, msoft), rr in zip(mod, ref):
            if ms != int(rr[0]):
                hard_bad += 1
            for k in range(bps):
                dlt = msoft[k] - int(rr[1 + k])
                if dlt:
                    hist[dlt] = hist.get(dlt, 0) + 1
        nsb = len(allq) * bps
        mx = max([abs(x) for x in hist] or [0])
        ne = sum(hist.values())
        good = hard_bad == 0 and (mx == 0 if bps == 2 else mx <= 1)
        ok_id &= good
        res_id.append('%s: %d Zellen (%d aus AP-H1 quantisiert + %d über den vollen s16-Bereich + %d Achsen-Durchlauf), harte Entscheidung %d '
                      'abweichend, max \\|Δ\\| = %d, %d von %d Softbits ≠ (%s %%)' % (name.upper(), len(allq), npt, len(extra), n_exh, hard_bad, mx, ne, nsb, de(100.0 * ne / nsb, 4)))
        # ---- AP-H1-Vektoren: Referenz hat den unquantisierten Float gesehen
        hist = {}
        flips = 0
        flips_unexpl = 0
        flip_max = 0
        same_bad = 0
        qpsk_unexpl = 0
        for j in range(npt):
            ms, msoft = mod[j]
            rs = sym[j]
            if ms != rs:
                flips += 1
                # erklärt, wenn die Referenz-Entscheidung die des unquantisierten Punkts ist (Schwelle liegt zwischen Float und s16.13-Wert)
                if bps == 2:
                    fs = (0 if pts_f[j][0] > 0 else 1) + (0 if pts_f[j][1] > 0 else 2)
                else:
                    bi = float_axis_index(pts_f[j][0], bps)
                    bq = float_axis_index(pts_f[j][1], bps)
                    fs = ((bi ^ (bi >> 1)) << (bps // 2)) | (bq ^ (bq >> 1))
                if fs != rs:
                    flips_unexpl += 1
                if bps > 2:
                    flip_max = max(flip_max, max(abs(msoft[k] - int(llr[j][k])) for k in range(bps)))
                    continue
            for k in range(bps):
                dlt = msoft[k] - int(llr[j][k])
                hist[dlt] = hist.get(dlt, 0) + 1
                if abs(dlt) > 1:
                    same_bad += 1
                if dlt and bps == 2:
                    # QPSK: Abweichung nur durch die Eingangsquantisierung erklärbar?
                    x = pts_f[j][1 - k]
                    if float_qpsk(x) != int(llr[j][k]) or abs(dlt) > 1:
                        qpsk_unexpl += 1
        tot = sum(hist.values())
        ne = tot - hist.get(0, 0)
        good = same_bad == 0 and flips_unexpl == 0 and qpsk_unexpl == 0
        ok_fl &= good
        res_fl.append('%s: %d Punkte; bei gleicher harter Entscheidung %d Softbits, max \\|Δ\\| = %d, %d ≠ (%s %%)%s; %d Punkte mit anderer harter '
                      'Entscheidung, weil die Quantisierung den Punkt über eine Entscheidungsschwelle schiebt (%d davon nicht so erklärbar%s)'
                      % (name.upper(), npt, tot, max([abs(x) for x in hist] or [0]), ne, de(100.0 * ne / tot, 3),
                         ', davon %d nicht durch die Eingangsquantisierung erklärt' % qpsk_unexpl if bps == 2 else '',
                         flips, flips_unexpl, '; größtes \\|Δ\\| dort %d' % flip_max if bps > 2 else ''))
    add_crit('K8', 'Demapper bei **identischem** Eingang: `modem_demodulate_soft` der Bibliothek auf dieselben s16.13-Zellen (`build/demap_ref`): '
             'harte Entscheidung gleich, QPSK exakt, QAM `|Δ| ≤ 1`', ok_id, '; '.join(res_id))
    add_crit('K9', 'Demapper-Vektoren aus AP-H1 (`vectors_ext/demap`, Referenz mit unquantisiertem Float-Eingang, Model mit s16.13): bei gleicher '
             'harter Entscheidung `|Δ| ≤ 1`; jede andere harte Entscheidung durch die Quantisierung erklärt', ok_fl, '; '.join(res_fl))


# ====================================================================================== K10: Sätze mit Kanal (Rauschen)
def check_channel_sets():
    hist = {}
    st = new_stat()
    masked = {}
    dec_bad = 0
    dec_n = 0
    crc_bad = 0
    names = []
    for name, side in (('dlch_mix', 'ue'), ('loop_mcs6_ch', 'bs')):
        s = SetData(EXT, name, side)
        names.append(name)
        for compat in (True, False):
            ch = s.model(compat)
            for c in ch:
                dec_n += 1
                dec_bad += s.d4.get(c['key']) != c['dec']
                crc_bad += not c['crc_ok']
            if compat:
                cmp_demap(s, ch, hist, st, masked)
    unexpl = 0
    for (_, _, _, m, r, n) in st['qpsk_dev']:
        unexpl += abs(m - r) > 1
    ok = (dec_bad == 0 and st['missing'] == 0 and unexpl == 0 and st['tail_model_not127'] == 0 and st['tail_ref_rec_bad'] == 0
          and all(abs(d) <= 1 for b in hist for d in hist[b]))
    add_crit('K10', 'Sätze mit Kanal aus AP-H1 (`dlch_mix`: Verzögerung 23, CFO 0,02, Pegel 0,5, SNR 35 dB; `loop_mcs6_ch`: SNR 35 dB): '
             'Softbits `|Δ| ≤ 1`, dekodierte Bytes gleich (mit und ohne Vergleichsmodus)', ok,
             '%d Kanäle; %s; QPSK-Softbits mit \\|Δ\\| = 1: %d (nicht gesättigte Softbits; die Eingangsquantisierung verschiebt den Wert um bis zu '
             '185,6 · 2⁻¹⁴ = 0,011 LSB und damit gelegentlich über eine Ganzzahlgrenze – bei identischem Eingang ist QPSK exakt, K8); dekodierte Kanäle %d, **%d** abweichend, %d mit CRC-Fehler; Positionen ab `W`: %d, Referenz dort überall 127: %s'
             % (st['chan'], hist_text(hist), len(st['qpsk_dev']), dec_n, dec_bad, crc_bad, st['tail_pos'], 'ja' if st['tail_ref_rec_bad'] == 0 else 'nein'))


# ====================================================================================== N: Negativproben
def check_negative(sets):
    """Verfälschte Modelle müssen an den Vektoren auffallen (die Prüfungen sind scharf)."""
    found = []
    s_mix = [s for s in sets if s.name == 'dl_mix'][0]
    hs, soft = read_soft_blocks(os.path.join(EXT, 'vitstress', 'vit_mcs0_in_soft.txt'))
    exp = read_byte_blocks(os.path.join(EXT, 'vitstress', 'vit_mcs0_out_bytes.txt'))

    def stress_bad():
        return sum(viterbi.fec_decode_soft([int(x) for x in soft[b]], 62, False) != [int(x) for x in exp[b]] for b in range(10))

    def chain_bad():
        return sum(s_mix.d4.get(c['key']) != c['dec'] for c in s_mix.model(True))

    def llr_bad():
        hist = {}
        st = new_stat()
        cmp_demap(s_mix, s_mix.model(True), hist, st, {})
        return sum(v for b in hist for d, v in hist[b].items() if (d != 0 if b == 2 else abs(d) > 1))

    # N1: Viterbi-Startmetrik 0 statt 63
    old = viterbi.METRIC_INIT
    viterbi.METRIC_INIT = 0
    found.append(('N1 Viterbi-Startmetrik 0 statt 63', stress_bad(), 'Stressblöcke 0…9 (MCS 0)'))
    viterbi.METRIC_INIT = old
    # N2: Entscheidung ">= 0" statt "> 0"
    src = open(os.path.join(ROOT, 'model', 'hnap_fxp', 'viterbi.py')).read()
    ns = {}
    exec(compile(src.replace('if 0 < x < 128:', 'if x < 128:'), 'viterbi_mut', 'exec'), ns)
    found.append(('N2 Viterbi-Entscheidung `>= 0` statt `> 0`',
                  sum(ns['fec_decode_soft']([int(x) for x in soft[b]], 62, False) != [int(x) for x in exp[b]] for b in range(10)), 'Stressblöcke 0…9 (MCS 0)'))
    # N3: Zweigmetrik ohne Rundung
    ns = {}
    exec(compile(src.replace('+ (b1t[s] ^ s1) + 1) >> 1) >> 4', '+ (b1t[s] ^ s1)) >> 1) >> 4'), 'viterbi_mut', 'exec'), ns)
    found.append(('N3 Zweigmetrik ohne `+ 1` (kein rundender Mittelwert)',
                  sum(ns['fec_decode_soft']([int(x) for x in soft[b]], 62, False) != [int(x) for x in exp[b]] for b in range(10)), 'Stressblöcke 0…9 (MCS 0)'))
    # N4: Deinterleaver in falscher Richtung
    h, d = s_mix.r2[0]
    n = len(d) // 8
    tab = deint.forward_table(n)
    wrong = [0] * (8 * n)
    for i in range(8 * n):
        wrong[tab[i]] = d[i]
    found.append(('N4 Deinterleaver schreibt statt zu lesen (`dec[tab[i]] = soft[i]`)', sum(a != b for a, b in zip(wrong, s_mix.d3[s_mix.kf(h)])), 'Softbits im ersten `r2`-Datensatz von `dl_mix`'))
    # N5: Softbit-Reihenfolge QPSK vertauscht (erstes Softbit aus I)
    old = demap.demap_qpsk
    demap.demap_qpsk = lambda i, q: (old(i, q)[0], old(i, q)[1][::-1])
    found.append(('N5 QPSK: erstes Softbit aus I statt aus Q', llr_bad(), 'Softbits in `dl_mix` (`r1 → r2`)'))
    demap.demap_qpsk = old
    # N6: 256-QAM-Nachbartabelle neu hergeleitet "mit Symbol 0" (Zeile 1 mit Nachbar 0 statt 17)
    q = demap._CACHE.get(8) or demap.QamDemap(8)
    demap._CACHE[8] = q
    row = list(q.softtab[1])
    q.softtab[1] = [0] + row[1:]
    pts = [(-9000 + k, -8200 + 7 * k) for k in range(0, 400, 3)]
    ref = liquid_demap(8, pts)
    found.append(('N6 256-QAM-Nachbartabelle, Zeile 1 mit Symbol 0 statt 17', sum(any(abs(a - int(b)) > 1 for a, b in zip(demap.demap(8, i, qq)[1], r[1:])) for (i, qq), r in zip(pts, ref)), 'Zellen um Symbol 1 gegen `demap_ref`'))
    q.softtab[1] = row
    # N7: dmin-Startwert 4,0 statt 8,0
    old = demap.DMIN_START
    demap.DMIN_START = 4
    q4 = demap.QamDemap(4)
    demap.DMIN_START = old
    pts = [(rr, -rr // 3) for rr in range(-32768, 32768, 37)]
    ref = liquid_demap(4, pts)
    found.append(('N7 dmin-Startwert 4,0 statt 8,0 (16-QAM)', sum(any(abs(a - int(b)) > 1 for a, b in zip(q4.demap(i, qq)[1], r[1:])) for (i, qq), r in zip(pts, ref)), 'Zellen gegen `demap_ref`'))
    # N8: CRC als Standard-CRC16 (16-bit-Register) statt liquid
    def crc16_std(msg):
        key = 0xFFFF
        for b in msg:
            key ^= b
            for _ in range(8):
                key = (key >> 1) ^ (0xA001 if key & 1 else 0)
        return (~key) & 0xFFFF
    old = crc.crc16
    crc.crc16 = crc16_std
    found.append(('N8 Standard-CRC16 (16-bit-Register) statt liquid-CRC', sum(not c['crc_ok'] for c in s_mix.model(True) if c['kind'] == 'dlslot'), 'DL-Slots von `dl_mix` mit `crc_ok = 0`'))
    crc.crc16 = old
    # N9: Schutzbits G = 0 (Stufenwerte auf s16.13 gerundet) - muss bei 256-QAM die 1-LSB-Schranke reißen oder mindestens viele Abweichungen zeigen
    q0 = demap.QamDemap(8, guard=0)
    pts = [(rnd, (rnd * 7919) % 20001 - 10000) for rnd in range(-10000, 10000, 3)]
    ref = liquid_demap(8, pts)
    n_gt1 = 0
    n_ne = 0
    for (i, qq), r in zip(pts, ref):
        sft = q0.demap(i, qq)[1]
        n_gt1 += any(abs(a - int(b)) > 1 for a, b in zip(sft, r[1:]))
        n_ne += sum(a != int(b) for a, b in zip(sft, r[1:]))
    found.append(('N9 Schutzbits G = 0 statt 7 (256-QAM)', n_ne, 'Softbits ≠ gegen `demap_ref` (davon Zellen mit \\|Δ\\| > 1: %d)' % n_gt1))
    # Rückprobe: unverfälschtes Model wieder fehlerfrei
    clean = stress_bad() + chain_bad() + llr_bad()
    ok = all(f[1] > 0 for f in found) and clean == 0
    add_crit('N', 'Negativproben: 9 gezielt verfälschte Modelle fallen an den Referenzdaten auf; unverfälscht danach wieder 0', ok,
             '; '.join('%s → %d %s' % f for f in found) + '; Rückprobe unverfälscht: %d Abweichungen' % clean)


# ====================================================================================== E: Erwartungsdateien
def check_expect():
    out = os.path.join(BUILD, 'expect')
    n = 0
    bad = 0
    for base, name in ((VEC, 'dl_mix'), (VEC, 'loop_mcs6')):
        o = os.path.join(out, name)
        rc = subprocess.run([sys.executable, os.path.join(ROOT, 'model', 'hnap_fxp', 'rx_backend.py'), os.path.join(base, name), o],
                            capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        bad += rc.returncode != 0
        for f, fmt in (('m1_cells_q.txt', 's16,s16'), ('m2_llr.txt', 'u8'), ('m3_fecin_soft.txt', 'u8'), ('m4_dec_bytes.txt', 'h8')):
            rc = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'vec2hex.py'), '-f', fmt, os.path.join(o, f), os.path.join(o, f[:-4])],
                                capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
            n += 1
            if rc.returncode != 0:
                bad += 1
                log(rc.stdout + rc.stderr)
        # m4 des Models muss r4/b4 gleichen (Dateiinhalt, nicht nur Speicherinhalt)
        ref = vecio.read_records(os.path.join(base, name, 'r4_dec_bytes.txt' if name.startswith('dl') else 'b4_bs_dec_bytes.txt'), vecio.HEXB)
        got = vecio.read_records(os.path.join(o, 'm4_dec_bytes.txt'), vecio.HEXB)
        refd = [d for _, d in ref]
        bad += sum(1 for _, d in got if d not in refd)
    rc = subprocess.run([sys.executable, os.path.join(ROOT, 'model', 'hnap_fxp', 'rx_backend.py'), 'tables', os.path.join(HERE, 'rom_request')],
                        capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    bad += rc.returncode != 0
    add_crit('E', 'Model schreibt die Erwartungsdateien der Ebene B (`rx_backend.py <satz> <ziel>`: `m1`…`m5`), lesbar mit `tools/vec2hex.py`', bad == 0,
             '%d Dateien für `dl_mix` und `loop_mcs6` nach `tb/apm2/build/expect/` geschrieben und umgewandelt, %d Fehler; Demapper-Konstanten nach '
             '`tb/apm2/rom_request/` (Exit %d)' % (n, bad, rc.returncode))


# ====================================================================================== Hauptprogramm
def git_clean():
    r = subprocess.run(['git', 'status', '--short'], cwd=os.path.join(ROOT, '..', 'HNAP4PlutoSDR'), capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip() == ''


def main():
    log('AP-M2 Testbench, %s' % ('--quick' if QUICK else 'vollständig'))
    check_tables()
    sets = base_sets()
    for s in sets:                                          # Schlüssel der b1/r1-Datensätze (für die RACH-Erkennung)
        f = 'r1_rxfreq.txt' if s.side == 'ue' else 'b1_bs_rxfreq.txt'
        s.d1keys = set()
        for l in open(os.path.join(s.dir, f)):
            if l.startswith('#'):
                kv = dict(t.split('=', 1) for t in l[1:].split() if '=' in t)
                s.d1keys.add(s.kf(kv))
    uniq = all(s.unique for s in sets)
    add_info('Basis-Sätze', '%s; Schlüssel (sf, sym) je Datei eindeutig: %s' % (', '.join(s.name for s in sets), 'ja' if uniq else 'NEIN'))
    check_viterbi(sets)
    check_deint(sets)
    models, crc_bad = check_chain(sets)
    inj = [(SetData(EXT, 'inj_' + n, 'ue', os.path.join(VEC, n)), n) for n in DL_SETS] + [(SetData(EXT, 'inj_bs_' + n, 'bs'), n) for n in LOOP_SETS]
    check_inj(inj)
    check_crc(sets, models, crc_bad)
    check_stress()
    check_demap_vectors()
    check_channel_sets()
    check_negative(sets)
    check_expect()
    add_info('HNAP-Arbeitsbaum unverändert (`git status --short` in `HNAP4PlutoSDR`)', 'leer' if git_clean() else 'NICHT leer')
    nfail = sum(1 for c in crit if not c[2])
    dt = time.time() - T0
    log('AP-M2: %d Kriterien, %d nicht erfüllt, Laufzeit %.0f s' % (len(crit), nfail, dt))
    os.makedirs(BUILD, exist_ok=True)
    with open(os.path.join(BUILD, 'criteria.txt'), 'w') as f:
        for cid, text, ok, meas in crit:
            f.write('%s\t%s\t%s\t%s\n' % (cid, 'erfuellt' if ok else 'NICHT erfuellt', text, meas))
        for text, meas in info:
            f.write('info\t-\t%s\t%s\n' % (text, meas))
    with open(os.path.join(BUILD, 'run.log'), 'w') as f:
        f.write('\n'.join(log_lines) + '\n')
    if not QUICK:
        import result_md
        result_md.write(os.path.join(HERE, 'RESULT.md'), crit, info, dt)
    return 1 if nfail else 0


if __name__ == '__main__':
    sys.exit(main())
