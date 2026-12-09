#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap22_prep.py - Szenarien, Software-Befehle und Sollwerte fuer tb/ap22 (Sendekette komplett).

    ap22_prep.py <szenario> <zielverzeichnis> [--neg nocommit|nibble|noassign]

Szenarien (K = Subframe-Nummer der Sendezeitbasis seit dem Start = frame * 8 + sf):
  dl:<satz>   BS, <satz> = dl_mix | dl_mcs0 ... dl_mcs6. K = 0...7 Anlauf mit CTRL.tx_enable = 0 (nichts
              gesendet, keine Latch-Pflicht); Vektor-Subframe i = K0 + i (K0 = 8). Die Software (SF_TICK-Interrupt,
              Ziel K = SCHED_SNAP + 1) schreibt TXMEM, ASSIGNp, TX_DESCp, COMMIT[p]; beim ersten Ziel auch
              CTRL.tx_enable = 1. Nur dl_mix: danach
                X1 = K0 + 16 (sf 0): kein COMMIT                    -> Null-DLCTRL, Piloten, Sync-Block, late_commit
                X2 = K0 + 17 (sf 1): Inhalt von Vektor-Subframe 1   -> normal gesendet, late geloescht
                X3 = K0 + 18 (sf 2): COMMIT nach dem Latch-Punkt    -> verworfen: CNT_COMMIT_DROP, valid geloescht,
                                                                       late_commit, Null-DLCTRL und Piloten
              und ein Subframe mit leerem COMMIT (Ende). Registerwerte werden protokolliert (LOG).
  ul:ul_mix   UE. DLCTRL-Dekoder der Testbench bei DL-Symbol 2 jedes Subframes. K = 1: DLCTRL weist Slots zu,
              Software schreibt und committet - aber die Epoche fehlt noch (epoch_valid = 0): nichts gesendet.
              K = 2: nur Slot 0 zugewiesen und committet; die Software setzt TB_SET_EPOCH in TX-Symbol 60 von K = 1
              (RX-Zeitbasis um -13 Abtastwerte), der Latch-Punkt von Slot 0 liegt danach, aber vor der Uebernahme in
              den Sendezaehler (tx_pend = 1): nichts gesendet. Vektor-Subframe i = K0 + i. Danach (K0 + 16 ...):
                K0+16 (p0): DLCTRL ohne Zuweisung, gueltige Deskriptoren + COMMIT  -> nicht gesendet, kein late
                K0+17 (p1): DLCTRL mit CRC-Fehler (Zuweisungsbits gesetzt), Deskriptor + COMMIT -> nicht gesendet
                K0+18 (p0): DLCTRL weist Slots 0, 2 zu, nur COMMIT (Deskriptoren beim Latch verbraucht)
                            -> nicht gesendet (kein zweites Senden ohne neues COMMIT/Deskriptor), kein late
                K0+19 (p1): DLCTRL weist Slot 1 zu, kein COMMIT -> nicht gesendet, late_commit
  rach:ul_rach UE. Epoche wie ul; K = 16 (frame 2, sf 0): Software setzt UE_RACH (send_ra) beim DLCTRL-Interrupt
              -> RA-Burst auf UL-Symbolen 50...53 von K = 16; K = 8 und K = 24 (ohne send_ra) ohne Burst.

Dateien: ops.hex (Befehle der Testbench-Software), dl.hex (DLCTRL-Liste, UE), exp.json (Sollwerte je Symbol K < kend:
Ebene B = model/hnap_fxp/tx.py fuer den ganzen Strom; Ebene A = C-Vektoren im Vektorfenster), inject/ (dl_assign und
Soll-Nutzdaten fuer den C-Empfaenger, nur DL).
Kein Sollwert wird aus dem RTL oder einer Simulation abgeleitet.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import tx, vecio          # noqa: E402  (nur gelesen)

REF = os.path.join(FPGA, 'ref', 'vectors')
SCALE = 8196 * 256
K0_DL = 8
K0_UL = 8
K0_RA = 16

# Registeradressen (ARCH §8.1/§8.2, rtl/hnap_regs.yaml)
A_CTRL, A_ROLE, A_COMPAT, A_SCHED = 0x010, 0x014, 0x01C, 0x074
A_IRQ_STATUS, A_IRQ_ENABLE, A_ERR_STATUS = 0x040, 0x044, 0x048
A_EPOCH_LO, A_EPOCH_HI = 0x060, 0x064
A_PTT, A_UE_RACH, A_BS_SYNCINFO = 0x078, 0x084, 0x088
A_ASSIGN_LO = (0x090, 0x098)
A_ASSIGN_HI = (0x094, 0x09C)
A_TX_DESC = (0x0A0, 0x0A4)
A_UE_ULCTRL, A_COMMIT, A_COMMIT_STATUS = 0x0A8, 0x0AC, 0x0B0
A_CNT_LATE, A_CNT_COMMIT_DROP, A_CNT_TX_SAT = 0x128, 0x12C, 0x138
A_TXMEM = 0x02000

OP_AXW, OP_WAIT, OP_LOG, OP_BLK, OP_ENDINIT, OP_ENDB = 1, 2, 3, 11, 12, 14


# ------------------------------------------------------------------------------------- Vektorsatz
def load_set(name):
    d = os.path.join(REF, name)
    cfg = vecio.load_cfg(os.path.join(d, 'cfg.txt'))
    mode = cfg['mode']
    nsf = int(cfg['nsf'])
    assign = vecio.load_dl_assign(os.path.join(d, 'dl_assign.txt')) if mode == 'dl' else {}
    s0 = {tx.chan_key(h): dd for h, dd in vecio.read_records(os.path.join(d, 's0_prescramble_bytes.txt'), vecio.HEXB)}
    sfs = {}
    for h, data in vecio.read_records(os.path.join(d, 's1_fecin_bytes.txt'), vecio.HEXB):
        sf = int(h['sf'])
        e = sfs.setdefault(sf, dict(slots={}, ulctrl=None, rach=None, syncinfo=None))
        kind = h['kind']
        if kind in ('dlslot', 'ulslot'):
            e['slots'][int(h['slot'])] = (int(h['mcs']), list(data))
            assert len(data) == tx.MCS[int(h['mcs'])]['tbs']
        elif kind == 'ulctrl':
            assert e['ulctrl'] is None
            e['ulctrl'] = (int(h['slot']), list(data))
        elif kind == 'rach':
            e['rach'] = (int(h['rachuserid']), int(h['try']))
        elif kind == 'syncinfo':
            b = s0[tx.chan_key(h)]
            e['syncinfo'] = b[0] | (b[1] << 8)
    for sf, a in assign.items():
        sfs.setdefault(sf, dict(slots={}, ulctrl=None, rach=None, syncinfo=None))['assign'] = a
    return dict(name=name, dir=d, mode=mode, nsf=nsf, sfs=sfs, cfg=cfg)


# ------------------------------------------------------------------------------------- Befehle
class Ops:
    def __init__(self):
        self.w = []

    def axw(self, a, d):
        self.w += [(OP_AXW << 28) | a, d & 0xFFFFFFFF]

    def wait(self, sym):
        self.w.append((OP_WAIT << 28) | sym)

    def log(self, tag, a):
        self.w.append((OP_LOG << 28) | (tag << 20) | a)

    def blk(self, k):
        self.w.append((OP_BLK << 28) | k)

    def endb(self):
        self.w.append(OP_ENDB << 28)

    def endinit(self):
        self.w.append(OP_ENDINIT << 28)

    def write(self, fn):
        self.w.append(0)
        assert len(self.w) < 65536
        with open(fn, 'w') as f:
            f.write(''.join('%08x\n' % v for v in self.w))


def txmem(ops, p, slot, data):
    for w in range(0, len(data), 4):
        ops.axw(A_TXMEM + p * 0x800 + slot * 0x200 + w, sum(b << (8 * i) for i, b in enumerate(data[w:w + 4])))


def nib_word(a):
    nib = list(a['dd']) + list(a['ud']) + list(a['uc'])
    v = sum(x << (4 * i) for i, x in enumerate(nib))
    return v & 0xFFFFFFFF, v >> 32


def dl_content(ops, p, e, commit=True):
    """Software der BS fuer einen Subframe: TXMEM, ASSIGNp, TX_DESCp, (COMMIT)."""
    desc = 0
    for slot, (mcs, data) in sorted(e['slots'].items()):
        txmem(ops, p, slot, data)
        desc |= (0x80 | (mcs << 4)) << (8 * slot)
    lo, hi = nib_word(e['assign'])
    ops.axw(A_ASSIGN_LO[p], lo)
    ops.axw(A_ASSIGN_HI[p], hi)
    ops.axw(A_TX_DESC[p], desc)
    if commit:
        ops.axw(A_COMMIT, 1 << p)


def ul_content(ops, p, e, commit=True, desc_only=False):
    desc = 0
    for slot, (mcs, data) in sorted(e['slots'].items()):
        if not desc_only:
            txmem(ops, p, slot, data)
        desc |= (0x80 | (mcs << 4)) << (8 * slot)
    ops.axw(A_TX_DESC[p], desc)
    if e.get('ulctrl') is not None:
        u, b = e['ulctrl']
        ops.axw(A_UE_ULCTRL, b[0] | (b[1] << 8) | (b[2] << 16) | (1 << 24) | (u << 25) | (p << 26))
    if commit:
        ops.axw(A_COMMIT, 1 << p)


def dlctrl_word(k, ul=0, uc=0, crc=1):
    return ((k % 8) << 24) | (crc << 16) | (uc << 12) | (ul << 8)


def ul_bits(e):
    ul = 0
    for s in e['slots']:
        ul |= 1 << s
    uc = (1 << e['ulctrl'][0]) if e.get('ulctrl') is not None else 0
    return ul, uc


# ------------------------------------------------------------------------------------- Sollwerte
def zero_sym():
    return dict(type='zero', pn_reset=0, X=[(0, 0)] * 64, i16=[(0, 0)] * 68, raw=None, tags=[('n',)] * 64)


def dl_subframe(otx, sfi, assign, slots, syncinfo=0x8080, chans=True):
    """Ein DL-Subframe nach dem Model (Logik wie tx.run_set, mode dl), fortgesetzt auf otx (PN-Zustand).
    chans = False: Symbole ohne Kanalzellen (DLCTRL, Datenslots, Sync-Info nicht codiert; Piloten und Praeambeln)."""
    grid = {}
    local = {}
    if chans:
        pre = tx.dlctrl_bytes(assign['dd'], assign['ud'], assign['uc'])
        st = tx.encode_channel('dlctrl', tx.scramble(pre), pre=pre)
        tx.place(grid, tx.slot_symbols('dlctrl', 0), tx.PILOT_DL, st['s4'], st['bps'])
        for slot, (mcs, data) in sorted(slots.items()):
            st = tx.encode_channel('dlslot', data, mcs)
            tx.place(grid, tx.slot_symbols('dlslot', slot), tx.PILOT_DL, st['s4'], st['bps'])
    sync0 = tx.SUBFRAME_LEN - 1 - tx.SYNC_SYMBOLS
    if sfi == 0 and not chans:
        local[sync0 + 3] = {}
    if sfi == 0 and chans:
        pre = tx.syncinfo_bytes(syncinfo & 0xFF, syncinfo >> 8)
        st = tx.encode_channel('syncinfo', tx.scramble(pre), pre=pre)
        g = {}
        tx.place(g, [sync0 + 3], tx.PILOT_DL, st['s4'], st['bps'], force_pilot=True)
        local[sync0 + 3] = {k: v for (_s, k), v in g.items()}
    out = []
    for sym in range(64):
        cells = {k: v for (s, k), v in grid.items() if s == sym}
        pn_reset = False
        if sfi == 0 and sync0 <= sym < sync0 + 3:
            typ = ('S0a', 'S0b', 'S1')[sym - sync0]
            pn_reset = typ == 'S0a'
        elif sfi == 0 and sym == sync0 + 3:
            typ = 'pilot'
            cells = local[sym]
        else:
            typ = 'pilot' if tx.PILOT_DL[sym] else 'nopilot'
        out.append(otx.symbol(typ, pn_reset, cells))
    return out


ZERO_ASSIGN = dict(dd=[0] * 4, ud=[0] * 4, uc=[0] * 2, mcs=[-1] * 4)


def load_c(st):
    """C-Vektoren des Satzes je Symbol (Ebene A): s5 (Text), s6 (float), s7 (int)."""
    d = st['dir']
    r = lambda f, conv: vecio.read_records(os.path.join(d, f), conv)
    return r('s5_map_freq.txt', vecio.FLTS), r('s6_ifft_in.txt', vecio.FLTS), r('s7_time_i16.txt', vecio.INTS)


def level_a(st, res):
    """Je Vektorsymbol: xc, cmask (UE-Altzellen), s7c, smask, ctype. Altzelle = Wert der C-Datei s5 an einem Bin,
    den das Model (ohne ue_no_clear) nicht belegt (ARCH §6.4, §17 W12; wie tb/ap21)."""
    s5, s6, s7 = load_c(st)
    assert len(s5) == len(s6) == len(s7) == len(res['syms'])
    out = []
    nstale = 0
    nstale_syms = 0
    for idx, (sf, sym, m) in enumerate(res['syms']):
        h5, d5 = s5[idx]
        h6, d6 = s6[idx]
        h7, d7 = s7[idx]
        assert int(h6['sf']) == sf and int(h6['sym']) == sym and int(h7['sf']) == sf and int(h7['sym']) == sym
        ctype = h6['type']
        cmask = [0] * 64
        if m['type'] in ('pilot', 'nopilot'):
            for k in range(64):
                if d5[k] != (0.0, 0.0) and m['tags'][k][0] != 'd' and m['tags'][k][0] != 'p':
                    assert st['mode'] != 'dl', (st['name'], sf, sym, k)
                    cmask[k] = 1
        ns = sum(cmask)
        nstale += ns
        nstale_syms += 1 if ns else 0
        out.append(dict(ctype=ctype,
                        xc=[[int(math.floor(v[0] * SCALE + 0.5)), int(math.floor(v[1] * SCALE + 0.5))] for v in d6],
                        cmask=cmask, s7c=[[x[0], x[1]] for x in d7],
                        smask=1 if (ctype == 'unwritten' or ns) else 0))
    return out, nstale, nstale_syms


def sym_entry(k, s, m, a=None):
    kind = 2 if m['type'] in ('S0a', 'S0b', 'S1') else (0 if m['type'] == 'zero' else 1)
    f = lambda v: tx.fixed.fits(tx.fixed.trunc0(v, 8), 16)
    satm = [0] * 68 if m['raw'] is None else [0 if (f(x) and f(y)) else 1 for x, y in m['raw']]
    e = dict(k=k, s=s, mtype=m['type'], kind=kind, m=[list(x) for x in m['i16']], xm=[list(x) for x in m['X']],
             satm=satm)
    if a is not None:
        e['a'] = a
    return e


# ------------------------------------------------------------------------------------- Szenarien
def scen_dl(name, outdir):
    st = load_set(name)
    assert st['mode'] == 'dl'
    nsf = st['nsf']
    res = tx.run_set(st['dir'])
    lvl, _, _ = level_a(st, res)
    extras = name == 'dl_mix'
    ops = Ops()
    ops.axw(A_ROLE, 0)
    syncinfo = st['sfs'][0]['syncinfo']
    assert syncinfo is not None
    ops.axw(A_BS_SYNCINFO, syncinfo)
    ops.axw(A_COMPAT, 0)
    ops.axw(A_PTT, 0)
    ops.axw(A_IRQ_ENABLE, 0xC1)                  # SF_TICK, LATE, ERR
    ops.axw(A_CTRL, 0x002)                       # tb_run, tx_enable = 0
    ops.endinit()
    for i in range(nsf):
        k = K0_DL + i
        ops.blk(k)
        if i == 0:
            ops.axw(A_CTRL, 0x006)               # tx_enable = 1 vor dem ersten COMMIT
        dl_content(ops, k % 2, st['sfs'][i])
        ops.endb()
    syms = []
    for k in range(K0_DL):
        for s in range(64):
            syms.append(sym_entry(k, s, zero_sym()))
    for idx, (sf, sym, m) in enumerate(res['syms']):
        syms.append(sym_entry(K0_DL + sf, sym, m, lvl[idx]))
    otx = res['tx']
    logs = []
    kx = K0_DL + nsf
    if extras:
        x1, x2, x3 = kx, kx + 1, kx + 2
        assert x1 % 8 == 0
        # X1: kein COMMIT
        ops.blk(x1)
        ops.log(1, A_CNT_LATE)
        ops.log(2, A_ERR_STATUS)
        ops.log(3, A_COMMIT_STATUS)
        ops.endb()
        logs += [(1, A_CNT_LATE, 0, 0xFFFFFFFF), (2, A_ERR_STATUS, 0, 0xFF), (3, A_COMMIT_STATUS, 0, 0xFF04)]
        for m in dl_subframe(otx, 0, ZERO_ASSIGN, {}, syncinfo):
            syms.append(sym_entry(x1, len(syms) % 64, m))
        # X2: normal, Inhalt von Vektor-Subframe 1; vorher late-Rueckmeldung pruefen und quittieren
        ops.blk(x2)
        ops.log(4, A_ERR_STATUS)
        ops.log(5, A_CNT_LATE)
        ops.log(6, A_COMMIT_STATUS)
        ops.axw(A_ERR_STATUS, 0xFF)
        dl_content(ops, x2 % 2, st['sfs'][1])
        ops.endb()
        logs += [(4, A_ERR_STATUS, 0x01, 0xFF), (5, A_CNT_LATE, 1, 0xFFFFFFFF), (6, A_COMMIT_STATUS, 0x0104, 0xFF04)]
        for m in dl_subframe(otx, 1, st['sfs'][1]['assign'], st['sfs'][1]['slots']):
            syms.append(sym_entry(x2, len(syms) % 64, m))
        # X3: COMMIT erst nach dem Latch-Punkt (Symbol 62 des Vor-Subframes) -> verworfen
        ops.blk(x3)
        ops.log(7, A_COMMIT_STATUS)
        dl_content(ops, x3 % 2, st['sfs'][2], commit=False)
        ops.wait(63)                              # Latch-Punkt (Symbol 62) ist vorbei
        desc3 = sum((0x80 | (mcs << 4)) << (8 * slot) for slot, (mcs, _d) in st['sfs'][2]['slots'].items())
        ops.axw(A_TX_DESC[x3 % 2], desc3)         # Deskriptor neu (der Latch hat valid geloescht)
        ops.log(14, A_TX_DESC[x3 % 2])
        ops.axw(A_COMMIT, 1 << (x3 % 2))          # zu spaet: verworfen
        ops.log(8, A_TX_DESC[x3 % 2])
        ops.log(9, A_ERR_STATUS)
        ops.log(10, A_CNT_COMMIT_DROP)
        ops.endb()
        logs += [(7, A_COMMIT_STATUS, 0x0100, 0xFF04), (14, A_TX_DESC[x3 % 2], desc3 & 0x80808080, 0x80808080),
                 (8, A_TX_DESC[x3 % 2], 0, 0x80808080), (9, A_ERR_STATUS, 0x01, 0xFF),
                 (10, A_CNT_COMMIT_DROP, 1, 0xFFFFFFFF)]
        for m in dl_subframe(otx, 2, ZERO_ASSIGN, {}):
            syms.append(sym_entry(x3, len(syms) % 64, m))
        kx = x3 + 1
        ops.blk(kx)
        ops.log(11, A_CNT_LATE)
        ops.log(12, A_COMMIT_STATUS)
        ops.log(13, A_CNT_TX_SAT)
        ops.axw(A_ASSIGN_LO[kx % 2], 0)
        ops.axw(A_ASSIGN_HI[kx % 2], 0)
        ops.axw(A_COMMIT, 1 << (kx % 2))
        ops.endb()
        logs += [(11, A_CNT_LATE, 2, 0xFFFFFFFF), (12, A_COMMIT_STATUS, 0x0204, 0xFF04), (13, A_CNT_TX_SAT, 0, 0xFFFFFFFF)]
        kend = kx
    else:
        # Abschluss: leerer COMMIT (keine late-Meldung am Ende), nicht mehr verglichen
        ops.blk(kx)
        ops.log(11, A_CNT_LATE)
        ops.log(13, A_CNT_TX_SAT)
        ops.axw(A_ASSIGN_LO[kx % 2], 0)
        ops.axw(A_ASSIGN_HI[kx % 2], 0)
        ops.axw(A_COMMIT, 1 << (kx % 2))
        ops.endb()
        logs += [(11, A_CNT_LATE, 0, 0xFFFFFFFF), (13, A_CNT_TX_SAT, 0, 0xFFFFFFFF)]
        kend = kx
    assert len(syms) == kend * 64
    os.makedirs(outdir, exist_ok=True)
    ops.write(os.path.join(outdir, 'ops.hex'))
    # C-Empfaenger: Vektorfenster (dl_assign/s1 des Satzes) und - dl_mix - verlaengert um X1...X3
    inj = os.path.join(outdir, 'inject')
    os.makedirs(inj, exist_ok=True)
    rows = [l for l in open(os.path.join(st['dir'], 'dl_assign.txt'))]
    with open(os.path.join(inj, 'assign_ext.txt'), 'w') as f:
        f.write(''.join(rows))
        if extras:
            z = '  '.join(['%d', '0 0 0 0', '0 0 0 0', '0 0', '-1 -1 -1 -1']) + '\n'
            a1 = st['sfs'][1]['assign']
            f.write(z % (nsf))
            f.write('%d  %s  %s  %s   %s\n' % (nsf + 1, ' '.join(map(str, a1['dd'])), ' '.join(map(str, a1['ud'])),
                                              ' '.join(map(str, a1['uc'])), ' '.join(map(str, a1['mcs']))))
            f.write(z % (nsf + 2))
    with open(os.path.join(inj, 'expect_ext.txt'), 'w') as f:
        for h, d in vecio.read_records(os.path.join(st['dir'], 's1_fecin_bytes.txt'), vecio.HEXB):
            if h['kind'] == 'dlslot':
                f.write('# sf=%s kind=dlslot slot=%s mcs=%s len=%d\n' % (h['sf'], h['slot'], h['mcs'], len(d)))
                f.write(''.join('%02x\n' % b for b in d))
        if extras:
            for slot, (mcs, d) in sorted(st['sfs'][1]['slots'].items()):
                f.write('# sf=%d kind=dlslot slot=%d mcs=%d len=%d\n' % (nsf + 1, slot, mcs, len(d)))
                f.write(''.join('%02x\n' % b for b in d))
    meta = dict(scen='dl:' + name, mode='dl', k0=K0_DL, nsf=nsf, kend=kend, extras=int(extras),
                x=[K0_DL + nsf, K0_DL + nsf + 1, K0_DL + nsf + 2] if extras else [],
                late_events=3 if extras else 0, ra_done=0, model_sat=res['tx'].sat_count,
                logs=logs, n_dlslot=sum(len(e['slots']) for sf, e in st['sfs'].items() if sf < nsf),
                inj_slots=sum(1 for sf in range(1, nsf) for m in st['sfs'][sf]['assign']['mcs'] if m >= 0),
                inj_slots_ext=(sum(1 for sf in range(1, nsf) for m in st['sfs'][sf]['assign']['mcs'] if m >= 0) +
                               (sum(1 for m in st['sfs'][1]['assign']['mcs'] if m >= 0) if extras else 0)))
    return meta, syms


def epoch_ops(ops):
    """Epoche: RX (sf 0, sym 62, smp 0) bei t_abs = 34816 + 62*68 + 13 (die frei laufende RX-Zeitbasis steht dort auf
    smp 13 -> Korrektur um -13 Abtastwerte; Bereich +-65 535 um den aktuellen t_abs, gesetzt bei K = 4)."""
    e = 34816 + 62 * 68 + 13
    ops.axw(A_EPOCH_LO, e)
    ops.axw(A_EPOCH_HI, 0)
    return e


def ue_init(ops, rach=False):
    ops.axw(A_ROLE, 3)                           # role_tx = role_rx = UE
    ops.axw(A_COMPAT, 0)
    ops.axw(A_PTT, 68)                           # lead = 68, tail = 0 (ARCH §5.2.2 Empfehlung)
    ops.axw(A_IRQ_ENABLE, 0xC4)                  # DLCTRL, LATE, ERR
    ops.axw(A_CTRL, 0x006)                       # tb_run, tx_enable
    ops.endinit()


def scen_ul(name, outdir):
    st = load_set(name)
    assert st['mode'] == 'ul'
    nsf = st['nsf']
    res = tx.run_set(st['dir'])
    lvl, nstale, nstale_syms = level_a(st, res)
    ops = Ops()
    ue_init(ops)
    dl = []
    # K = 1: vor der Epoche - Zuweisung, Inhalt, COMMIT; darf nicht gesendet werden (epoch_valid = 0)
    e = st['sfs'][1]
    ul, uc = ul_bits(e)
    dl.append((1, dlctrl_word(1, ul, uc)))
    ops.blk(1)
    ul_content(ops, 1, e)
    ops.endb()
    # K = 2: nur Slot 0 zugewiesen und committet; die Software setzt die Epoche in TX-Symbol 60 von K = 1, also kurz
    # vor dem Latch-Punkt von Slot 0 (lt = tx + 205 Abtastwerte -> tx (1, 60, 67)): dort gilt epoch_valid = 1, aber
    # tx_pend = 1 (Uebernahme erst an der naechsten Symbolgrenze) -> nicht gesendet (ARCH §6.8 N11)
    e2 = dict(slots={0: st['sfs'][2]['slots'][0]}, ulctrl=None)
    dl.append((2, dlctrl_word(2, 0x1, 0)))
    ops.blk(2)
    ul_content(ops, 0, e2)
    ops.wait(60)
    epoch_ops(ops)
    ops.endb()
    for k in range(3, K0_UL):
        dl.append((k, dlctrl_word(k)))
    for i in range(nsf):
        k = K0_UL + i
        e = st['sfs'][i]
        ul, uc = ul_bits(e)
        dl.append((k, dlctrl_word(k, ul, uc)))
        ops.blk(k)
        ul_content(ops, k % 2, e)
        ops.endb()
    logs = []
    ka = K0_UL + nsf
    e16 = st['sfs'][nsf]                          # Kanaele von Subframe 16 des Satzes (ohne s5...s7)
    assert set(e16['slots']) == {0, 2}
    # ka (p0): keine Zuweisung, gueltige Deskriptoren + COMMIT
    dl.append((ka, dlctrl_word(ka)))
    ops.blk(ka)
    ops.log(1, A_CNT_LATE)
    ul_content(ops, ka % 2, e16)
    ops.endb()
    logs.append((1, A_CNT_LATE, 0, 0xFFFFFFFF))
    # ka+1 (p1): CRC-Fehler mit gesetzten Zuweisungsbits, Deskriptor + COMMIT
    e17 = dict(slots={1: e16['slots'][0]}, ulctrl=None)
    dl.append((ka + 1, dlctrl_word(ka + 1, 0xF, 0x3, crc=0)))
    ops.blk(ka + 1)
    ul_content(ops, (ka + 1) % 2, e17)
    ops.endb()
    # ka+2 (p0): Zuweisung Slots 0, 2; nur COMMIT
    dl.append((ka + 2, dlctrl_word(ka + 2, 0x5, 0)))
    ops.blk(ka + 2)
    ops.log(2, A_TX_DESC[ka % 2])
    ops.axw(A_COMMIT, 1 << (ka % 2))
    ops.endb()
    logs.append((2, A_TX_DESC[ka % 2], 0, 0x80808080))
    # ka+3 (p1): Zuweisung Slot 1, kein COMMIT
    dl.append((ka + 3, dlctrl_word(ka + 3, 0x2, 0)))
    ops.blk(ka + 3)
    ops.log(3, A_CNT_LATE)
    ops.endb()
    logs.append((3, A_CNT_LATE, 0, 0xFFFFFFFF))
    dl.append((ka + 4, dlctrl_word(ka + 4)))
    ops.blk(ka + 4)
    ops.log(4, A_CNT_LATE)
    ops.log(5, A_ERR_STATUS)
    ops.log(6, A_CNT_COMMIT_DROP)
    ops.log(7, A_CNT_TX_SAT)
    ops.endb()
    logs += [(4, A_CNT_LATE, 1, 0xFFFFFFFF), (5, A_ERR_STATUS, 0x01, 0xFF), (6, A_CNT_COMMIT_DROP, 0, 0xFFFFFFFF),
             (7, A_CNT_TX_SAT, 0, 0xFFFFFFFF)]
    kend = ka + 5
    syms = []
    for k in range(K0_UL):
        for s in range(64):
            syms.append(sym_entry(k, s, zero_sym()))
    for idx, (sf, sym, m) in enumerate(res['syms']):
        syms.append(sym_entry(K0_UL + sf, sym, m, lvl[idx]))
    for k in range(ka, kend):
        for s in range(64):
            syms.append(sym_entry(k, s, zero_sym()))
    assert len(syms) == kend * 64
    os.makedirs(outdir, exist_ok=True)
    ops.write(os.path.join(outdir, 'ops.hex'))
    write_dl(outdir, dl)
    meta = dict(scen='ul:' + name, mode='ul', k0=K0_UL, nsf=nsf, kend=kend, extras=1, x=list(range(ka, kend)),
                late_events=1, ra_done=0, model_sat=res['tx'].sat_count, logs=logs, stale=nstale,
                stale_syms=nstale_syms, pre_epoch=[1, 2], epoch_k=2,
                n_ulslot=sum(len(st['sfs'][i]['slots']) for i in range(nsf)),
                n_ulctrl=sum(1 for i in range(nsf) if st['sfs'][i]['ulctrl'] is not None))
    return meta, syms


def scen_rach(name, outdir):
    st = load_set(name)
    assert st['mode'] == 'rach' and st['nsf'] == 1
    res = tx.run_set(st['dir'])
    lvl, nstale, nstale_syms = level_a(st, res)
    ruid, rtry = st['sfs'][0]['rach']
    ops = Ops()
    ue_init(ops, rach=True)
    dl = []
    kend = 25
    for k in range(1, kend):
        dl.append((k, dlctrl_word(k)))
    ops.blk(4)
    epoch_ops(ops)
    ops.endb()
    ops.blk(K0_RA)
    ops.log(1, A_UE_RACH)
    ops.axw(A_UE_RACH, ruid | (rtry << 8) | (1 << 16))
    ops.endb()
    ops.blk(K0_RA + 4)
    ops.log(2, A_UE_RACH)
    ops.log(3, A_CNT_LATE)
    ops.endb()
    logs = [(1, A_UE_RACH, 0, 0x10000), (2, A_UE_RACH, ruid | (rtry << 8), 0x1FFFF), (3, A_CNT_LATE, 0, 0xFFFFFFFF)]
    syms = []
    for k in range(kend):
        for s in range(64):
            if k == K0_RA:
                sf, sym, m = res['syms'][s]
                syms.append(sym_entry(k, s, m, lvl[s]))
            else:
                syms.append(sym_entry(k, s, zero_sym()))
    os.makedirs(outdir, exist_ok=True)
    ops.write(os.path.join(outdir, 'ops.hex'))
    write_dl(outdir, dl)
    meta = dict(scen='rach:' + name, mode='rach', k0=K0_RA, nsf=1, kend=kend, extras=0, x=[], late_events=0,
                ra_done=1, model_sat=res['tx'].sat_count, logs=logs, stale=nstale, stale_syms=nstale_syms,
                ra_k=K0_RA, ra_syms=[50, 51, 52, 53], rach=[ruid, rtry])
    return meta, syms


def dl_init(ops, syncinfo=0x8080, sched=None):
    ops.axw(A_ROLE, 0)
    ops.axw(A_BS_SYNCINFO, syncinfo)
    ops.axw(A_COMPAT, 0)
    ops.axw(A_PTT, 0)
    if sched is not None:
        ops.axw(A_SCHED, sched)
    ops.axw(A_IRQ_ENABLE, 0xC1)
    ops.axw(A_CTRL, 0x002)
    ops.endinit()


def sat_samples(m):
    if m['raw'] is None:
        return 0
    f = lambda v: tx.fixed.fits(tx.fixed.trunc0(v, 8), 16)
    return sum(1 for a, b in m['raw'] if not (f(a) and f(b)))


def scen_sat(_name, outdir):
    """Uebersteuerung durch die ganze Kette: Datenslot 0 mit MCS 6 und Nutzdaten 0x00 (alle Codebits 0 -> 256-QAM-Ecke
    in allen 40 Zellen, Summe am Abtastwert x[0] = 40 x 381 660 / 256 > 32 767). K = 8 mit Saettigung, K = 9 mit
    COMPAT.tx_wrap = 1 (Umlauf wie der C-Cast); Rueckmeldung ERR_STATUS.tx_sat und CNT_TX_SAT."""
    k0 = K0_DL
    a = dict(dd=[2, 0, 0, 0], ud=[0] * 4, uc=[0, 0], mcs=[6, -1, -1, -1])
    e = dict(slots={0: (6, [0] * tx.MCS[6]['tbs'])}, assign=a)
    ops = Ops()
    dl_init(ops)
    ops.blk(k0)
    ops.axw(A_CTRL, 0x006)
    dl_content(ops, k0 % 2, e)
    ops.endb()
    ops.blk(k0 + 1)
    ops.log(1, A_CNT_TX_SAT)
    ops.log(2, A_ERR_STATUS)
    ops.axw(A_ERR_STATUS, 0xFF)
    ops.axw(A_COMPAT, 0x002)                     # tx_wrap ab jetzt (K = 8 sendet ab Symbol 40 nichts Uebersteuertes)
    dl_content(ops, (k0 + 1) % 2, e)
    ops.endb()
    ops.blk(k0 + 2)
    ops.log(3, A_CNT_TX_SAT)
    ops.log(4, A_ERR_STATUS)
    ops.axw(A_COMPAT, 0)
    ops.axw(A_ASSIGN_LO[(k0 + 2) % 2], 0)
    ops.axw(A_ASSIGN_HI[(k0 + 2) % 2], 0)
    ops.axw(A_COMMIT, 1 << ((k0 + 2) % 2))
    ops.endb()
    kend = k0 + 2
    otx = tx.OfdmTx()
    syms = [sym_entry(k, s, zero_sym()) for k in range(k0) for s in range(64)]
    m8 = dl_subframe(otx, 0, a, e['slots'])
    otx.tx_wrap = True
    m9 = dl_subframe(otx, 1, a, e['slots'])
    n8 = sum(sat_samples(m) for m in m8)
    n9 = sum(sat_samples(m) for m in m9)
    for k, ms in ((k0, m8), (k0 + 1, m9)):
        for s, m in enumerate(ms):
            syms.append(sym_entry(k, s, m))
    logs = [(1, A_CNT_TX_SAT, n8, 0xFFFFFFFF), (2, A_ERR_STATUS, 0x10, 0xFF), (3, A_CNT_TX_SAT, n8 + n9, 0xFFFFFFFF),
            (4, A_ERR_STATUS, 0x10, 0xFF)]
    os.makedirs(outdir, exist_ok=True)
    ops.write(os.path.join(outdir, 'ops.hex'))
    meta = dict(scen='sat:dl', mode='dl', k0=k0, nsf=2, kend=kend, extras=0, x=[], late_events=0, ra_done=0,
                model_sat=otx.sat_count, logs=logs, sat_samples=[n8, n9], level_a=0)
    return meta, syms


def scen_fault(name, outdir):
    """Fehlkonfiguration LATCH_LEAD = 1 (ARCH verlangt >= 2): jeder Kanal ist bei seinem ersten Symbol noch nicht
    codiert -> gesendet ohne Zellen (Piloten, Praeambeln), Budgetfehler je Kanalsymbol, kein Haengenbleiben.
    Danach tx_enable = 0 (K = 10, 11), LATCH_LEAD = 2 bei ruhendem Sender, tx_enable = 1: ab K = 12 wieder exakt,
    die Pilot-PN beginnt mit dem ersten gesendeten Symbol frisch. K = 14: Latch-Punkt durch eine LATCH_LEAD-Aenderung
    waehrend des Sendens uebersprungen -> nicht gesendet; K = 15 wieder normal (PN frisch)."""
    st = load_set(name)
    k0 = K0_DL
    e0, e1 = st['sfs'][0], st['sfs'][1]
    sched = lambda ll: 40 | (ll << 8) | (136 << 16)
    ops = Ops()
    dl_init(ops, st['sfs'][0]['syncinfo'], sched(1))
    ops.blk(k0)
    ops.axw(A_CTRL, 0x006)
    dl_content(ops, k0 % 2, e0)
    ops.endb()
    ops.blk(k0 + 1)
    dl_content(ops, (k0 + 1) % 2, e1)
    ops.endb()
    ops.blk(k0 + 2)
    ops.log(1, A_ERR_STATUS)
    ops.axw(A_CTRL, 0x002)                       # Sender ab K = 10 aus
    ops.endb()
    ops.blk(k0 + 3)
    ops.axw(A_ERR_STATUS, 0xFF)                  # K = 9 ist vorbei, K = 10 wird nicht gesendet
    ops.axw(A_SCHED, sched(2))                   # bei ruhendem Sender
    ops.endb()
    ops.blk(k0 + 4)
    ops.axw(A_CTRL, 0x006)
    dl_content(ops, (k0 + 4) % 2, e1)
    ops.endb()
    ops.blk(k0 + 5)
    dl_content(ops, (k0 + 5) % 2, e0)
    ops.endb()
    # K = 14: Inhalt + COMMIT, dann (Missbrauch, waehrend gesendet wird) LATCH_LEAD 2 -> 3 in Symbol 61 von K = 13:
    # die Latch-Vorschau springt ueber (14, 0) - der Latch-Punkt von K = 14 faellt aus -> K = 14 wird nicht gesendet
    # (nicht etwa mit dem alten Latch-Inhalt von K = 12); K = 15 wieder normal, PN frisch
    ops.blk(k0 + 6)
    dl_content(ops, (k0 + 6) % 2, e1)
    ops.wait(61)
    ops.axw(A_SCHED, sched(3))
    ops.endb()
    ops.blk(k0 + 7)
    dl_content(ops, (k0 + 7) % 2, e1)
    ops.endb()
    ops.blk(k0 + 8)
    ops.log(2, A_ERR_STATUS)
    ops.log(3, A_CNT_LATE)
    ops.axw(A_ASSIGN_LO[(k0 + 8) % 2], 0)
    ops.axw(A_ASSIGN_HI[(k0 + 8) % 2], 0)
    ops.axw(A_COMMIT, 1 << ((k0 + 8) % 2))
    ops.endb()
    kend = k0 + 8
    otx = tx.OfdmTx()
    syms = [sym_entry(k, s, zero_sym()) for k in range(k0) for s in range(64)]
    plan = [(k0, dl_subframe(otx, 0, None, {}, chans=False)), (k0 + 1, dl_subframe(otx, 1, None, {}, chans=False)),
            (k0 + 2, [zero_sym()] * 64), (k0 + 3, [zero_sym()] * 64)]
    otx.pn.reset()                               # erstes gesendetes Symbol nach der Abschaltung: PN frisch
    plan += [(k0 + 4, dl_subframe(otx, 4, e1['assign'], e1['slots'])),
             (k0 + 5, dl_subframe(otx, 5, e0['assign'], e0['slots'])),
             (k0 + 6, [zero_sym()] * 64)]
    otx.pn.reset()
    plan += [(k0 + 7, dl_subframe(otx, 7, e1['assign'], e1['slots']))]
    for k, ms in plan:
        for s, m in enumerate(ms):
            syms.append(sym_entry(k, s, m))
    # Kanalsymbole, die ohne Zellen gesendet werden (je eines ein Budgetfehler)
    nerr = 2 + 14 * len(e0['slots']) + 1 + 2 + 14 * len(e1['slots'])
    logs = [(1, A_ERR_STATUS, 0x80, 0xFF), (2, A_ERR_STATUS, 0x00, 0xFF), (3, A_CNT_LATE, 0, 0xFFFFFFFF)]
    os.makedirs(outdir, exist_ok=True)
    ops.write(os.path.join(outdir, 'ops.hex'))
    meta = dict(scen='fault:' + name, mode='dl', k0=k0, nsf=0, kend=kend, extras=0, x=[], late_events=0, ra_done=0,
                model_sat=otx.sat_count, logs=logs, budget_err=nerr, level_a=0)
    return meta, syms


def write_dl(outdir, dl):
    with open(os.path.join(outdir, 'dl.hex'), 'w') as f:
        for k, v in dl:
            f.write('%08x\n%08x\n' % (k, v))
        f.write('ffffffff\n00000000\n')


def apply_neg(outdir, neg, meta):
    """Gegenprobe: Stimulus veraendern, Sollwerte unveraendert lassen (muss im Vergleich scheitern).
      nocommit  BS: das COMMIT des zweiten Vektor-Subframes entfaellt
      nibble    BS: ASSIGN_LO des zweiten Vektor-Subframes, unterstes Nibble + 1
      noassign  UE: das DLCTRL des zweiten Vektor-Subframes weist keinen UL-Slot zu"""
    k1 = meta['k0'] + 1
    fn = os.path.join(outdir, 'ops.hex')
    w = [int(l, 16) for l in open(fn) if l.strip()]
    hit = 0
    if neg in ('nocommit', 'nibble'):
        i = w.index((OP_BLK << 28) | k1)
        while w[i] != OP_ENDB << 28:
            op = w[i] >> 28
            a = w[i] & 0x3FFFF
            if op == OP_AXW and neg == 'nocommit' and a == A_COMMIT:
                del w[i:i + 2]
                hit += 1
                continue
            if op == OP_AXW and neg == 'nibble' and a in A_ASSIGN_LO:
                w[i + 1] = (w[i + 1] & ~0xF) | ((w[i + 1] + 1) & 0xF)
                hit += 1
            i += 2 if op == OP_AXW else 1
        with open(fn, 'w') as f:
            f.write(''.join('%08x\n' % v for v in w))
    elif neg == 'noassign':
        fd = os.path.join(outdir, 'dl.hex')
        d = [int(l, 16) for l in open(fd) if l.strip()]
        for i in range(0, len(d), 2):
            if d[i] == k1:
                d[i + 1] &= ~0x3F00
                hit += 1
        with open(fd, 'w') as f:
            f.write(''.join('%08x\n' % v for v in d))
    assert hit == 1, (neg, hit)


def main(argv):
    if len(argv) not in (3, 5) or ':' not in argv[1]:
        print(__doc__)
        return 2
    kind, name = argv[1].split(':', 1)
    outdir = argv[2]
    neg = argv[4] if len(argv) == 5 and argv[3] == '--neg' else None
    if kind == 'dl':
        meta, syms = scen_dl(name, outdir)
    elif kind == 'ul':
        meta, syms = scen_ul(name, outdir)
    elif kind == 'rach':
        meta, syms = scen_rach(name, outdir)
    elif kind == 'sat':
        meta, syms = scen_sat(name, outdir)
    elif kind == 'fault':
        meta, syms = scen_fault(name, outdir)
    else:
        print(__doc__)
        return 2
    if neg:
        apply_neg(outdir, neg, meta)
        meta['neg'] = neg
    json.dump(dict(meta=meta, syms=syms), open(os.path.join(outdir, 'exp.json'), 'w'))
    print('%s -> %s: kend %d, %d Symbole, Vektorfenster K %d...%d' % (argv[1], outdir, meta['kend'], len(syms),
                                                                    meta['k0'], meta['k0'] + meta['nsf'] - 1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
