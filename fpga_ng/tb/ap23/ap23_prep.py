#!/usr/bin/env python3
"""
ap23_prep.py - Stimulus (Befehlsdateien fuer tb_ap23.v) und Sollwerte fuer AP-23 (hnap_rx_backend).

Aufruf: python3 ap23_prep.py <build-verzeichnis>
Schreibt je Prueflauf ("Suite") <build>/suite/<name>.cmd.hex (+ .xs.hex) und <name>.json.

Quellen der Sollwerte (PLAN §1 Regel 8; nichts davon kommt aus dem RTL):
  Ebene A  C-Vektoren: r4_dec_bytes / b4_bs_dec_bytes (dekodierte Bytes), s0_prescramble_bytes
           (Klartext DLCTRL/Sync-Info), s1_fecin_bytes / u1_ue_fecin_bytes (gesendete Kanalbytes),
           r5_result (crc_ok der DL-Slots), i5_channels (crc_ok aller Kanaele der inject-Saetze),
           dl_assign (DLCTRL-Zuweisungen), r2/b2/b3 (Softbits, Ebene C bzw. RACH exakt).
  Ebene B  Golden-Model model/hnap_fxp/rx_backend.py (Zellen m1, Softbits m2, Dekodereingang m3,
           Bytes m4, Klartext/crc_ok/Zuweisungen m5) mit derselben Stellung von last_cell_erasure
           wie der Lauf (ARCH §6.8 N10).
  Konstruktion  synthetische Kanaele aus Bytes mit bekanntem (richtigem oder absichtlich falschem)
           CRC, codiert mit dem Sende-Model tx.py (AP-M1, gegen s2/s3/s4 der Vektoren geprueft):
           Sollbytes und crc_ok sind durch die Konstruktion festgelegt.
Die RACH-Kanaele der BS-Saetze haben keine Referenzzellen (b1 enthaelt das RA-Symbol nicht,
apm2.md B5): ihre Zellen werden aus den Softbits b3 zurueckgerechnet (QPSK-Demapper ist fuer jeden
Softbit-Wert invertierbar, Probe mit demap.qpsk_soft1); geprueft wird b3 -> Softbits exakt und
b3 -> b4 bytegleich ("ab den Softbits ueber den Weg der Sync-Info", PLAN AP-23).
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
VEC = os.path.join(FPGA, 'ref', 'vectors')
EXT = os.path.join(FPGA, 'ref', 'vectors_ext')
sys.path.insert(0, os.path.join(FPGA, 'model'))
sys.dont_write_bytecode = True
from hnap_fxp import rx_backend as rb          # noqa: E402
from hnap_fxp import vecio, demap, viterbi, tx  # noqa: E402
from hnap_fxp import crc as mcrc               # noqa: E402

# ------------------------------------------------------------------------------- Befehle
OP_CELL, OP_CFO, OP_END, OP_JOB, OP_TIME, OP_IDLE, OP_CFG, OP_XJOB, OP_WAIT, OP_MARK = range(1, 11)
OP_FIN = 15

T_DL_UC, T_DL_BC, T_SINFO, T_DLCTRL, T_UL, T_ULCTRL, T_RACH = 0, 1, 2, 3, 4, 5, 6
KIND_OF_TYPE = {0: 'dlslot', 1: 'dlslot', 2: 'syncinfo', 3: 'dlctrl', 4: 'ulslot', 5: 'ulctrl', 6: 'rach'}
SPS = 68                                        # Abtastwerte je Symbol
# Saetze mit Kanal (Verzoegerung, CFO, Rauschen): die Referenz sah unquantisierte Float-Zellen, QPSK-Softbits
# koennen dort um 1 abweichen (apm2.md §4, AP-18 B1) - eigene Zaehler der Ebene C
NOISY = ('dlch_mix', 'loop_mcs6_ch')


def cmd(op, v=0):
    return (op << 60) | v


def job_word(typ, mcs, userid, frame, sf3, slot, parity, flags, drop=0):
    return ((typ & 15) | (mcs & 7) << 4 | (userid & 15) << 7 | (frame & 0xFFFF) << 11 | (sf3 & 7) << 27 |
            (slot & 3) << 30 | (parity & 1) << 32 | (flags & 0x3F) << 33 | (drop & 1) << 39)


def s16(v):
    return v & 0xFFFF


# ------------------------------------------------------------------------------- Model-Kette
def chain(typ, mcs, cells_in, compat, ue_userid):
    """Ebene B: Zellen -> Softbits -> Dekodereingang -> Bytes -> Klartext/crc_ok/Zuweisungen.
    cells_in: gelieferte Zellen; fehlende werden wie im RTL als (0, 0) demoduliert, ueberzaehlige
    verworfen."""
    kind = KIND_OF_TYPE[typ]
    p = rb.chan_params(kind, mcs)
    need = -(-p['nsoft'] // p['bps'])
    cells = list(cells_in[:need]) + [(0, 0)] * max(0, need - len(cells_in))
    soft = rb.demap_channel(cells, kind, mcs, bool(compat))
    fecin = rb.fec_input(soft, kind, mcs)
    res = rb.decode_channel(fecin, kind, mcs, ue_userid if kind == 'dlctrl' else None)
    nused = viterbi.n_soft_used(p['n'], p['r34'])
    hard = [demap.demap(p['bps'], i, q)[0] for i, q in cells]
    out = dict(kind=kind, nsoft=p['nsoft'], bps=p['bps'], n=p['n'], r34=p['r34'], need=need,
               cells=[[s16(i), s16(q)] for i, q in cells], soft=soft, hard=hard, fecin=fecin[:nused],
               dec=list(res['dec']), plain=list(res['plain']), crc_ok=bool(res['crc_ok']),
               short=len(cells_in) < need)
    if 'assign' in res:
        dl, ul, uc = res['assign']
        out['assign'] = [list(dl), list(ul), list(uc)]
    return out


def qpsk_inv(s):
    """Komponente n (s16.13) mit qpsk_soft1(n) = s (Rueckrechnung der RACH-Zellen aus b3)."""
    if s == 0:
        n = 5606
    elif s == 255:
        n = -5650
    else:
        n = (162560 - 1280 * s) // 29
    assert demap.qpsk_soft1(n) == s, (s, n)
    return n


def cells_from_soft(soft):
    """QPSK: soft[2k] aus Q, soft[2k+1] aus I."""
    return [(qpsk_inv(soft[2 * k + 1]), qpsk_inv(soft[2 * k])) for k in range(len(soft) // 2)]


def cells_from_bits(bits, bps, rng=None, pad_to=0):
    """Codebits -> Zellen s16.13 (Sendeseite tx.py: repack, Konstellation, Quantisierung)."""
    cells = [demap.quantize_cell(tx.const_float(s, bps)) for s in tx.repack(bits, bps)]
    while len(cells) < pad_to:
        cells.append((0, 0) if rng is None else (rng.randint(-6000, 6000), rng.randint(-6000, 6000)))
    return cells


# ------------------------------------------------------------------------------- Suite-Bauer
class Suite:
    def __init__(self, name, modes, ue_userid=2, compat=0, group='base', desc=''):
        self.name, self.modes, self.group, self.desc = name, list(modes), group, desc
        self.cmds = []
        self.chans = []
        self.xjobs = []
        self.xs = []
        self.ue_userid, self.compat = ue_userid, compat
        self.scen = {}
        self.cmds.append(cmd(OP_CFG, (ue_userid & 15) | (compat & 1) << 4))

    def cfg(self, ue_userid, compat):
        self.ue_userid, self.compat = ue_userid, compat
        self.cmds.append(cmd(OP_CFG, (ue_userid & 15) | (compat & 1) << 4))

    def time(self, t):
        self.cmds.append(cmd(OP_TIME, int(t)))

    def idle(self):
        self.cmds.append(cmd(OP_IDLE))

    def wait(self, n):
        self.cmds.append(cmd(OP_WAIT, int(n)))

    def mark(self, k):
        self.cmds.append(cmd(OP_MARK, int(k)))

    def channel(self, typ, mcs, cells, *, sf=0, slot=0, userid=0, groups=None, job_pos='first',
                cfo=True, cfo2=None, end=True, drop=0, bad=False, A=None, name='', tag3=()):
        """Ein Kanal. groups: Liste (strobe_zeitpunkt oder None, anzahl_zellen) fuer das Raster;
        job_pos: 'first' (vor den Zellen), 'end' (nach der Endemarke), 'mid' (nach der Haelfte)."""
        cid = len(self.chans)
        flags = (cid * 5 + 3) & 0x3F
        cfo_v = (cid * 0x9E3779B1 + 0x01234567) & 0xFFFFFFFF if cfo else 0
        timing = (cid * 37 - 1000) & 0xFFFF
        rssi = (cid * 0x2B1 + 0x51) & 0xFFFF
        jw = job_word(typ, mcs, userid, cid, sf & 7, slot, sf & 1, flags, drop)
        if groups is None:
            groups = [(None, len(cells))]
        # Kopf der Beschreibung (Sollwerte)
        ch = dict(id=cid, name=name, type=typ, job_mcs=mcs, userid=userid, sf3=sf & 7, slot=slot,
                  parity=sf & 1, flags=flags, timing=timing, rssi=rssi, drop=bool(drop), bad=bool(bad),
                  compat=self.compat, ue_userid=self.ue_userid, ncells_in=len(cells))
        if cfo and cfo2 is not None:
            ch['cfo'] = cfo2
        else:
            ch['cfo'] = cfo_v
        if not drop and not bad:
            ch.update(chain(typ, mcs, cells, self.compat, self.ue_userid))
            ch['hdr_mcs'] = mcs if ch['kind'] in ('dlslot', 'ulslot') else 0
        ch['A'] = A or {}
        self.chans.append(ch)
        # Befehle (Auftrag 'first': mit dem ersten Symbol des Kanals, nach dessen TIME)
        k = 0
        half = len(cells) // 2
        for gi, (t, n) in enumerate(groups):
            if t is not None:
                self.time(t)
            if gi == 0 and job_pos == 'first':
                self.cmds.append(cmd(OP_JOB, jw))
            for _ in range(n):
                i, q = cells[k]
                self.cmds.append(cmd(OP_CELL, s16(i) << 16 | s16(q)))
                k += 1
                if job_pos == 'mid' and k == half:
                    self.cmds.append(cmd(OP_JOB, jw))
                if k in tag3:
                    self.cmds.append(cmd(11, (3 << 32) | (0xDEAD0000 + k)))
            if gi == 0 and cfo:
                self.cmds.append(cmd(OP_CFO, cfo_v))
                if cfo2 is not None:
                    self.cmds.append(cmd(OP_CFO, cfo2))
        assert k == len(cells)
        if job_pos == 'mid' and half == 0:
            self.cmds.append(cmd(OP_JOB, jw))
        if end:
            self.cmds.append(cmd(OP_END, timing << 16 | rssi))
        if job_pos == 'end':
            self.cmds.append(cmd(OP_JOB, jw))
        return ch

    def xjob(self, soft, n, r34, deint, mcs, ref, name=''):
        off = len(self.xs)
        self.xs.extend(soft)
        nsteps = 8 * n + 6
        self.cmds.append(cmd(OP_XJOB, nsteps | (1 if r34 else 0) << 12 | (deint & 1) << 13 | (mcs & 7) << 14 |
                             off << 32))
        self.xjobs.append(dict(id=len(self.xjobs), name=name, n=n, r34=r34, deint=deint, mcs=mcs, off=off,
                               ref_dec=list(ref)))

    def write(self, outdir):
        self.cmds.append(cmd(OP_FIN))
        os.makedirs(outdir, exist_ok=True)
        p = os.path.join(outdir, self.name)
        with open(p + '.cmd.hex', 'w') as f:
            for c in self.cmds:
                f.write('%016x\n' % c)
        if self.xs:
            with open(p + '.xs.hex', 'w') as f:
                for v in self.xs:
                    f.write('%02x\n' % v)
        with open(p + '.json', 'w') as f:
            json.dump(dict(name=self.name, modes=self.modes, group=self.group, desc=self.desc,
                           ncmd=len(self.cmds), nxs=len(self.xs), chans=self.chans, xjobs=self.xjobs,
                           scen=self.scen), f)
        return dict(name=self.name, modes=self.modes, ncmd=len(self.cmds), nxs=len(self.xs),
                    nchan=len(self.chans), group=self.group)


# ------------------------------------------------------------------------------- Vektorsaetze
def rec_map(fn, conv, keyf):
    out = {}
    if not os.path.exists(fn):
        return out
    for h, d in vecio.read_records(fn, conv):
        out.setdefault(keyf(h), []).append(d)
    return out


def load_i5(d):
    """i5_channels.txt -> {(sf, sym): dict} (UE: fed_sf/fed_sym, BS: sf/sym)."""
    fn = os.path.join(d, 'i5_channels.txt')
    out = {}
    if not os.path.exists(fn):
        return out
    for line in open(fn):
        kv = dict(t.split('=', 1) for t in line.split() if '=' in t)
        if 'fed_sf' in kv:
            key = (int(kv['fed_sf']), int(kv['fed_sym']))
        else:
            key = (int(kv['sf']), int(kv['sym']))
        out[key] = kv
    return out


def chan_cells_syms(kind, slot, mcs):
    """Symbol je Zelle in Demapper-Reihenfolge (rx_backend.channel_cells)."""
    pos = rb.channel_cells(kind, slot, mcs)
    return [s for s, _ in pos]


def groups_for(cell_syms, abs_last, base, raster):
    """Zellen nach Symbol gruppieren; Strobe-Zeitpunkt = Ende des Symbols (Raster 68 je Symbol)."""
    s_last = cell_syms[-1] if cell_syms else 0
    groups = []
    for s in cell_syms:
        if groups and groups[-1][2] == s:
            groups[-1][1] += 1
        else:
            groups.append([None, 1, s])
    out = []
    for g in groups:
        a = abs_last - (s_last - g[2])
        out.append((((a - base + 1) * SPS + 4) if raster else None, g[1]))
    return out


class Timeline:
    """Raster-Zeitachse eines Satzes: Symbolabstaende bleiben erhalten, Luecken ueber MAXGAP Symbole
    (in denen nichts geschieht) werden auf MAXGAP gekuerzt, damit lange Saetze nicht leer laufen."""
    MAXGAP = 128

    def __init__(self):
        self.base = None
        self.shift = 0
        self.last = None

    def place(self, abs_first, abs_last):
        if self.base is None:
            self.base = abs_first
        if self.last is not None and abs_first - self.last > self.MAXGAP:
            self.shift += abs_first - self.last - self.MAXGAP
        self.last = abs_last if self.last is None else max(self.last, abs_last)
        return self.base + self.shift


def ue_suite(setdir, name, compat, modes, group, assign_dir=None, ue_userid=2):
    """UE-Empfang: Ablauf wie rx_backend.run_ue_set; Auftrag vor den Zellen (MCS aus dem DLCTRL)."""
    asg_fn = os.path.join(assign_dir or setdir, 'dl_assign.txt')
    assign = vecio.load_dl_assign(asg_fn) if os.path.exists(asg_fn) else {}
    chans = rb.run_ue_set(setdir, compat=bool(compat), userid=ue_userid, assign=assign)
    r4 = rec_map(os.path.join(setdir, 'r4_dec_bytes.txt'), vecio.HEXB,
                 lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    r2 = rec_map(os.path.join(setdir, 'r2_llr.txt'), vecio.DEC, lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    r3 = rec_map(os.path.join(setdir, 'r3_fecin_soft.txt'), vecio.DEC,
                 lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    base_dir = assign_dir or setdir
    s0 = rec_map(os.path.join(base_dir, 's0_prescramble_bytes.txt'), vecio.HEXB,
                 lambda h: (int(h['sf']), h['kind']))
    s1 = rec_map(os.path.join(base_dir, 's1_fecin_bytes.txt'), vecio.HEXB,
                 lambda h: (int(h['sf']), h['kind'], int(h.get('slot', -1))))
    r5 = {}
    r5fn = os.path.join(setdir, 'r5_result.txt')
    if os.path.exists(r5fn):
        for line in open(r5fn):
            kv = dict(t.split('=', 1) for t in line.split() if '=' in t)
            if 'slot' in kv and 'crc_ok' in kv:
                r5[(int(kv['sf']), int(kv['slot']))] = int(kv['crc_ok'])
    i5 = load_i5(setdir)
    st = Suite(name, modes, ue_userid=ue_userid, compat=compat, group=group,
               desc='UE-Empfang %s, last_cell_erasure=%d, userid=%d' % (os.path.basename(setdir), compat, ue_userid))
    tl = Timeline()
    dl_asg = [0, 0, 0, 0]
    for c in chans:
        kind, slot, mcs = c['kind'], c['slot'], c['mcs']
        sf, sym = c['key']
        syms = chan_cells_syms(kind, slot, mcs)
        abs_last = sf * 64 + sym
        base = tl.place(abs_last - (syms[-1] - syms[0]), abs_last)
        if kind == 'dlctrl':
            typ, uid = T_DLCTRL, 0
        elif kind == 'syncinfo':
            typ, uid = T_SINFO, 0
        else:
            bc = dl_asg[slot] == mcrc.BRCST_ASSIGNED
            typ, uid = (T_DL_BC, 1) if bc else (T_DL_UC, ue_userid)
        A = dict(src='%s fed_sf=%d fed_sym=%d' % (os.path.basename(setdir), sf, sym))
        if os.path.basename(setdir) in NOISY:
            A['noisy'] = 1
        if c['key'] in r4:
            A['dec'] = r4[c['key']][0]
        if c['key'] in r2:
            A['llr'] = r2[c['key']][0]
        if c['key'] in r3:
            A['fec'] = r3[c['key']][0]
        if kind in ('dlctrl', 'syncinfo') and (sf, kind) in s0:
            A['plain'] = s0[(sf, kind)][0]
            A['crc'] = 1                                        # gesendeter Klartext hat gueltigen CRC
            A['crc_src'] = 's0'
        if kind == 'dlslot':
            if (sf, slot) in r5:
                A['crc'] = r5[(sf, slot)]
                A['crc_src'] = 'r5'
            if (sf, 'dlslot', slot) in s1:
                A['payload'] = s1[(sf, 'dlslot', slot)][0]
        if c['key'] in i5 and 'crc_ok' in i5[c['key']]:
            A['crc_i5'] = int(i5[c['key']]['crc_ok'])
        if kind == 'dlctrl' and sf in assign:
            a = assign[sf]
            A['assign'] = [[2 if v == mcrc.USER_BROADCAST else (1 if v == ue_userid else 0) for v in a['dd']],
                           [1 if v == ue_userid else 0 for v in a['ud']],
                           [1 if v == ue_userid else 0 for v in a['uc']]]
        A['written'] = rb.compat_written(kind, mcs)
        groups = groups_for(syms, abs_last, base, True)
        ch = st.channel(typ, mcs, c['cells'], sf=sf, slot=slot, userid=uid, groups=groups, job_pos='first',
                        A=A, name='%s/%s sf=%d sym=%d' % (os.path.basename(setdir), kind, sf, sym))
        if kind == 'dlctrl':
            dl_asg = ch['assign'][0]
    return st


def bs_suite(setdir, name, compat, modes, group):
    """BS-Empfang: Ablauf wie rx_backend.run_bs_set; Auftrag nach der Endemarke (UL-MCS zum
    Slotende). Dazu die RACH-Kanaele aus b3 (Zellen aus den Softbits zurueckgerechnet)."""
    ul_mcs = rb.loop_ul_mcs(setdir)
    chans = rb.run_bs_set(setdir, compat=bool(compat), ul_mcs=ul_mcs)
    keyf = lambda h: (int(h['sf']), int(h['sym']))                          # noqa: E731
    b4 = rec_map(os.path.join(setdir, 'b4_bs_dec_bytes.txt'), vecio.HEXB, keyf)
    b3 = rec_map(os.path.join(setdir, 'b3_bs_fecin_soft.txt'), vecio.DEC, keyf)
    b2 = rec_map(os.path.join(setdir, 'b2_bs_llr.txt'), vecio.DEC, keyf)
    u1 = set()
    for h, d in vecio.read_records(os.path.join(setdir, 'u1_ue_fecin_bytes.txt'), vecio.HEXB):
        u1.add(tuple(d))
    i5 = load_i5(setdir)
    items = []
    for c in chans:
        items.append((c['key'], 'm', c))
    known = set(c['key'] for c in chans)
    for key, recs in b4.items():
        if key in known:
            continue
        assert len(recs) == 1 and len(recs[0]) == 3 and key in b3 and len(b3[key][0]) == 64, key
        items.append((key, 'r', dict(key=key, dec=recs[0], soft=b3[key][0])))
    items.sort(key=lambda t: (t[0][0] * 64 + t[0][1], t[1]))
    st = Suite(name, modes, compat=compat, group=group,
               desc='BS-Empfang %s, UL-MCS %d, last_cell_erasure=%d' % (os.path.basename(setdir), ul_mcs, compat))
    tl = Timeline()
    nrach = 0
    for key, src, c in items:
        sf, sym = key
        A = dict(src='%s sf=%d sym=%d' % (os.path.basename(setdir), sf, sym))
        if os.path.basename(setdir) in NOISY:
            A['noisy'] = 1
        if key in b4:
            A['dec'] = b4[key][0]
            if u1:                                              # inject-Saetze haben kein u1
                A['crc'] = 1 if tuple(b4[key][0]) in u1 else 0  # = ein gesendeter Kanal
                A['crc_src'] = 'u1'
        if key in i5 and 'crc_ok' in i5[key]:
            A['crc_i5'] = int(i5[key]['crc_ok'])
        if src == 'r':                                          # RACH aus b3
            nrach += 1
            cells = cells_from_soft(c['soft'])
            A['soft_exact'] = c['soft']
            syms = [0] * len(cells)
            abs_last = sf * 64 + sym
            base = tl.place(abs_last, abs_last)
            groups = groups_for(syms, abs_last, base, True)
            st.channel(T_RACH, 0, cells, sf=sf, slot=0, userid=0, groups=groups, job_pos='end', A=A,
                       name='%s/rach sf=%d sym=%d (b3)' % (os.path.basename(setdir), sf, sym))
            continue
        kind, slot, mcs = c['kind'], c['slot'], c['mcs']
        if key in b2 and kind == 'ulslot':
            A['llr'] = b2[key][0]
        if key in b3:
            A['fec'] = b3[key][0]
        A['written'] = rb.compat_written(kind, mcs)
        syms = chan_cells_syms(kind, slot, mcs)
        abs_last = sf * 64 + sym
        base = tl.place(abs_last - (syms[-1] - syms[0]), abs_last)
        typ = T_UL if kind == 'ulslot' else T_ULCTRL
        groups = groups_for(syms, abs_last, base, True)
        st.channel(typ, mcs, c['cells'], sf=sf, slot=slot, userid=c.get('user', 0), groups=groups,
                   job_pos='end', A=A, name='%s/%s sf=%d sym=%d' % (os.path.basename(setdir), kind, sf, sym))
    st.scen['nrach'] = nrach
    return st


# ------------------------------------------------------------------------------- Synthetische Kanaele
def ctrl_bits(kind, plain_with_crc):
    """Steuerkanal: Klartext (inkl. CRC) -> ggf. Scrambler -> Faltungscode -> Codebits."""
    data = tx.scramble(plain_with_crc) if kind in ('dlctrl', 'syncinfo') else list(plain_with_crc)
    return tx.encode_channel(kind, data)['s2bits']


def syn_dlctrl(st, rng, uid, nib, crc_mode, sf):
    """crc_mode: 'ok', 'crc' (CRC-Byte verfaelscht), 'data' (Nutzbyte nach der CRC-Bildung verfaelscht)."""
    plain = tx.dlctrl_bytes(nib[0:4], nib[4:8], nib[8:10])
    if crc_mode == 'crc':
        plain[5] ^= 0x01
    elif crc_mode == 'data':
        plain[2] ^= 0x10
    bits = ctrl_bits('dlctrl', plain)
    cells = cells_from_bits(bits, 2, rng if sf % 2 else None, pad_to=64)
    A = dict(src='konstruiert DLCTRL %s' % crc_mode, dec=tx.scramble(plain), plain=plain,
             crc=1 if crc_mode == 'ok' else 0, crc_src='konstruktion', nib=nib)
    return st.channel(T_DLCTRL, 0, cells, sf=sf, A=A, name='syn dlctrl uid=%d %s nib=%s' % (uid, crc_mode, nib))


def syn_ctrl3(st, rng, kind, b0, b1, crc_ok, sf, typ, compat_note=''):
    plain = [b0, b1, tx.crc_liquid([b0, b1], 8)]
    if not crc_ok:
        plain[2] ^= 0x80
    bits = ctrl_bits(kind, plain)
    cells = cells_from_bits(bits, 2)
    dec = tx.scramble(plain) if kind == 'syncinfo' else list(plain)
    A = dict(src='konstruiert %s' % kind, dec=dec, plain=plain, crc=1 if crc_ok else 0, crc_src='konstruktion')
    return st.channel(typ, 0, cells, sf=sf, A=A, name='syn %s %02x %02x crc_ok=%d%s' % (kind, b0, b1, crc_ok,
                                                                                        compat_note))


def syn_data(st, rng, typ, mcs, mode, sf, slot, userid, ncells=None, extra=0, job_pos='first', cfo=True,
             cfo2=None, tag3=()):
    """mode: 'ok', 'crc' (CRC16-Byte verfaelscht), 'data' (Nutzbyte nach der CRC-Bildung verfaelscht)."""
    kind = 'dlslot' if typ in (T_DL_UC, T_DL_BC) else 'ulslot'
    n = tx.MCS[mcs]['tbs']
    payload = [rng.randrange(256) for _ in range(n - 2)]
    c16 = tx.crc_liquid(payload, 16)
    data = payload + [c16 >> 8, c16 & 0xFF]
    if mode == 'crc':
        data[-1] ^= 0x5A
    elif mode == 'data':
        data[rng.randrange(n - 2)] ^= 0x01
    enc = tx.encode_channel(kind, data, mcs)
    cells = cells_from_bits(enc['s3bits'], tx.MCS[mcs]['bps'])
    need = len(cells)
    if ncells is not None:
        cells = cells[:ncells]
    for _ in range(extra):
        cells.append((rng.randint(-9000, 9000), rng.randint(-9000, 9000)))
    A = dict(src='konstruiert MCS %d %s' % (mcs, mode))
    if ncells is None or ncells >= need:
        A.update(dec=data, plain=data, crc=1 if mode == 'ok' else 0, crc_src='konstruktion')
    return st.channel(typ, mcs, cells, sf=sf, slot=slot, userid=userid, job_pos=job_pos, cfo=cfo, cfo2=cfo2,
                      tag3=tag3, A=A, name='syn %s MCS %d %s%s%s' % (kind, mcs, mode,
                                                                     ' ncells=%d' % ncells if ncells else '',
                                                                     ' extra=%d' % extra if extra else ''))


def syn_suite(name, modes, seed):
    rng = random.Random(seed)
    st = Suite(name, modes, ue_userid=2, compat=0, group='syn',
               desc='konstruierte Kanaele: DLCTRL/Sync-Info/ULCTRL/RACH mit richtigem und falschem CRC, '
                    'Datenslots MCS 0..6, verworfene/ungueltige Auftraege, Unter-/Ueberlauf der Zellen, '
                    'CFO-Marken, Auftrag vor/mitten/nach den Zellen')
    sf = 1
    # DLCTRL fuer mehrere Nutzernummern, jeweils richtig und mit verfaelschtem CRC
    for uid in (2, 5, 13):
        st.cfg(uid, sf & 1)
        pats = [[uid, 1, 0, uid, uid, 0, uid, 3, uid, 4], [1, 1, 1, 1, 0, 0, 0, 0, 0, 0],
                [uid, uid, uid, uid, uid, uid, uid, uid, uid, uid], [0] * 10,
                [1, uid, 1, uid, 1, uid, 1, uid, 1, uid]]
        for _ in range(3):
            pats.append([rng.choice((0, 1, uid, uid, rng.randrange(16))) for _ in range(10)])
        for nib in pats:
            for mode in ('ok', 'crc', 'data'):
                syn_dlctrl(st, rng, uid, nib, mode, sf)
                sf += 1
        st.idle()
    st.cfg(2, 0)
    # Sync-Info: Gains bleiben bei CRC-Fehler stehen
    for b0, b1, ok in ((0x80, 0x40, 1), (0x11, 0x22, 0), (0x33, 0x44, 0), (0x5a, 0xa5, 1), (0x00, 0xff, 0),
                       (0xfe, 0x01, 1)):
        syn_ctrl3(st, rng, 'syncinfo', b0, b1, ok, sf, T_SINFO)
        sf += 1
    # ULCTRL und RACH (beide Vergleichsmodi: RACH/Sync-Info ohne Abbruch, ULCTRL mit)
    for compat in (0, 1):
        st.cfg(2, compat)
        for ok in (1, 0):
            syn_ctrl3(st, rng, 'ulctrl', rng.randrange(256), rng.randrange(256), ok, sf, T_ULCTRL,
                      ' lce=%d' % compat)
            sf += 1
            syn_ctrl3(st, rng, 'rach', rng.randrange(16), rng.randrange(8), ok, sf, T_RACH, ' lce=%d' % compat)
            sf += 1
            syn_ctrl3(st, rng, 'syncinfo', rng.randrange(256), rng.randrange(256), ok, sf, T_SINFO,
                      ' lce=%d' % compat)
            sf += 1
        st.idle()
    # Datenslots MCS 0..6, richtig und verfaelscht, beide Vergleichsmodi, Auftrag vor/mitten/nach
    for compat in (0, 1):
        st.cfg(2, compat)
        for mcs in range(7):
            for mode, typ, pos in (('ok', T_DL_UC, 'first'), ('crc', T_DL_BC, 'mid'), ('data', T_UL, 'end')):
                syn_data(st, rng, typ, mcs, mode, sf, (sf + mcs) & 3, 2 if typ != T_DL_BC else 1, job_pos=pos)
                sf += 1
        st.idle()
    st.cfg(2, 0)
    # verworfene und ungueltige Auftraege (Zellen werden bis zur Endemarke entnommen, kein Paket)
    junk = [(rng.randint(-8000, 8000), rng.randint(-8000, 8000)) for _ in range(300)]
    st.channel(T_DL_UC, 3, junk, sf=sf, drop=1, A=dict(src='verworfen (job_drop)'), name='drop MCS 3')
    syn_data(st, rng, T_DL_UC, 0, 'ok', sf, 0, 2)
    st.channel(7, 0, junk[:40], sf=sf, bad=True, A=dict(src='ungueltiger Typ 7'), name='typ 7')
    st.channel(15, 2, junk[:10], sf=sf, bad=True, A=dict(src='ungueltiger Typ 15'), name='typ 15')
    st.channel(T_UL, 7, junk[:100], sf=sf, bad=True, A=dict(src='MCS 7'), name='UL MCS 7')
    st.channel(T_DLCTRL, 0, junk[:64], sf=sf, drop=1, A=dict(src='verworfen (job_drop)'), name='drop DLCTRL')
    syn_data(st, rng, T_UL, 5, 'ok', sf, 1, 7)
    st.idle()
    # Zellen-Unterlauf (Endemarke zu frueh) und -Ueberlauf (ueberzaehlige Zellen)
    for compat in (0, 1):
        st.cfg(2, compat)
        syn_data(st, rng, T_DL_UC, 0, 'ok', sf, 0, 2, ncells=300)
        syn_data(st, rng, T_UL, 6, 'ok', sf, 2, 3, ncells=1)
        syn_data(st, rng, T_DL_UC, 2, 'ok', sf, 1, 2, extra=7)
        syn_data(st, rng, T_UL, 5, 'ok', sf, 3, 4, extra=1)
        st.idle()
    # CFO-Marke fehlt / zweimal / reservierte Eintraege (tag 3) mitten im Kanal
    st.cfg(2, 0)
    syn_data(st, rng, T_DL_UC, 1, 'ok', sf, 0, 2, cfo=False)
    syn_data(st, rng, T_DL_UC, 4, 'ok', sf, 1, 2, cfo2=0x80000001)
    syn_data(st, rng, T_UL, 3, 'ok', sf, 2, 9, tag3=(1, 100, 250))
    st.idle()
    return st


# ------------------------------------------------------------------------------- Szenarien
def pick_dl_mix_channels(compat):
    d = os.path.join(VEC, 'dl_mix')
    chans = rb.run_ue_set(d, compat=bool(compat), userid=2)
    r4 = rec_map(os.path.join(d, 'r4_dec_bytes.txt'), vecio.HEXB, lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    r3 = rec_map(os.path.join(d, 'r3_fecin_soft.txt'), vecio.DEC, lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    r2 = rec_map(os.path.join(d, 'r2_llr.txt'), vecio.DEC, lambda h: (int(h['fed_sf']), int(h['fed_sym'])))
    for c in chans:
        c['ref'] = r4[c['key']][0]
        c['r3'] = r3[c['key']][0]
        c['r2'] = r2.get(c['key'], [None])[0]
    return chans


def slot_groups(kind, slot, mcs, first_sym_abs, raster=True):
    syms = chan_cells_syms(kind, slot, mcs)
    return [(((first_sym_abs + (s - syms[0]) + 1) * SPS + 4) if raster else None, n)
            for s, n in _runs(syms)]


def _runs(seq):
    out = []
    for s in seq:
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return out


def pingpong_suite(name, modes):
    """Zwei (drei) Datenslots im Slotraster mit einem Lueckensymbol (DL 4..17 / 19..32 / 34..47);
    der Dekoder von Slot A wird durch einen FEC-Auftrag verzoegert, so dass Slot B bei 128 Takten je
    Abtastwert in die andere Bank demoduliert wird, waehrend A noch dekodiert."""
    chans = pick_dl_mix_channels(0)
    bymcs = {}
    for c in chans:
        if c['kind'] == 'dlslot':
            bymcs.setdefault(c['mcs'], c)
    st = Suite(name, modes, group='scen', desc='Ping-Pong: Datenslots im Abstand eines Symbols')
    seq = [bymcs[5], bymcs[6], bymcs[4], bymcs[5]]
    sym0 = 0
    for k, c in enumerate(seq):
        first = sym0 + 15 * k
        groups = slot_groups('dlslot', c['slot'], c['mcs'], first)
        A = dict(src='dl_mix fed_sf=%d fed_sym=%d' % c['key'], dec=c['ref'])
        if k == 0:
            # FEC-Auftrag (MCS 5 aus r3) waehrend des letzten Symbols von A: belegt den Dekoder
            gl = groups[-1]
            st.channel(T_DL_UC, c['mcs'], c['cells'][:sum(n for _, n in groups[:-1])], sf=1, slot=c['slot'],
                       userid=2, groups=groups[:-1], job_pos='first', end=False, A=A,
                       name='A dl_mix %s' % (c['key'],))
            st.time(gl[0] - 2)
            st.xjob(bymcs[5]['r3'], 282, True, 0, 5, bymcs[5]['ref'], name='FEC MCS 5 (r3) verzoegert A')
            ch = st.chans[-1]
            # Rest von A ohne neuen Auftrag: Zellen + Endemarke direkt
            rest = c['cells'][sum(n for _, n in groups[:-1]):]
            st.time(gl[0])
            for i, q in rest:
                st.cmds.append(cmd(OP_CELL, s16(i) << 16 | s16(q)))
            st.cmds.append(cmd(OP_END, ch['timing'] << 16 | ch['rssi']))
            # Sollwerte von A beziehen sich auf alle Zellen
            ch.update(chain(T_DL_UC, c['mcs'], c['cells'], 0, 2))
            ch['ncells_in'] = len(c['cells'])
        else:
            st.channel(T_DL_UC, c['mcs'], c['cells'], sf=1 + k, slot=c['slot'], userid=2, groups=groups,
                       job_pos='first', A=A, name='%s dl_mix %s' % ('ABCD'[k], c['key'],))
    st.scen = dict(kind='pingpong', need_ovl_modes=[0, 2])
    return st


def prio_suite(name, modes):
    """Vorrang: A (MCS 5) wird dekodiert, B (Datenslot) und C (DLCTRL) werden waehrenddessen
    bereit -> Reihenfolge A, C, B. Danach dasselbe ohne Steuerkanal (A, B) und mit zwei bereiten
    Datenbaenken + Steuerkanal + wartendem Datenslot (A, C, B, D)."""
    chans = pick_dl_mix_channels(0)
    by = {}
    for c in chans:
        k = (c['kind'], c['mcs'] if c['kind'] == 'dlslot' else 0)
        by.setdefault(k, []).append(c)
    st = Suite(name, modes, group='scen', desc='Vorrang Steuerkanal vor Datenslot')
    A_ = by[('dlslot', 5)][0]
    B_ = by[('dlslot', 0)][0]
    C_ = by[('dlctrl', 0)][0]
    D_ = by[('dlslot', 1)][0]
    E_ = by[('dlslot', 6)][0]

    def put(c, sf, tag):
        typ = T_DLCTRL if c['kind'] == 'dlctrl' else T_DL_UC
        return st.channel(typ, c['mcs'], c['cells'], sf=sf, slot=c['slot'], userid=0 if typ == T_DLCTRL else 2,
                          job_pos='first', A=dict(src='dl_mix fed_sf=%d fed_sym=%d' % c['key'], dec=c['ref']),
                          name='%s %s' % (tag, c['kind']))
    seqs = []
    st.mark(1)
    seqs.append([put(A_, 1, 'A')['id'], put(B_, 2, 'B')['id'], put(C_, 3, 'C')['id']])
    st.idle()
    st.mark(2)
    seqs.append([put(A_, 4, 'A')['id'], put(B_, 5, 'B')['id']])
    st.idle()
    st.mark(3)
    seqs.append([put(E_, 6, 'A')['id'], put(B_, 7, 'B')['id'], put(C_, 8, 'C')['id'], put(D_, 9, 'D')['id']])
    st.idle()
    # Erwartete Dekodierreihenfolge im Modus 0 (dichteste Folge)
    st.scen = dict(kind='prio', seqs=seqs, expect=[[seqs[0][0], seqs[0][2], seqs[0][1]],
                                                    [seqs[1][0], seqs[1][1]],
                                                    [seqs[2][0], seqs[2][2], seqs[2][1], seqs[2][3]]],
                   order_modes=[0])
    return st


def xjob_suite(name, modes):
    """Zweiter Auftraggeber: Softbits aus r3 (ohne ROM) und r2 (Deinterleaving ueber ROM-Port b),
    allein und zwischen eigenen Kanaelen."""
    chans = pick_dl_mix_channels(0)
    st = Suite(name, modes, group='scen', desc='FEC-Auftraege ueber die x-Ports, gemischt mit eigenen Kanaelen')
    seen = set()
    own = []
    for c in chans:
        p = rb.chan_params(c['kind'], c['mcs'])
        tagk = (c['kind'], c['mcs'])
        if tagk in seen:
            continue
        seen.add(tagk)
        st.xjob(c['r3'], p['n'], p['r34'], 0, c['mcs'], c['ref'], name='x %s MCS %d r3' % (c['kind'], c['mcs']))
        if c['kind'] == 'dlslot' and c['r2'] is not None:
            st.xjob(c['r2'], p['n'], p['r34'], 1, c['mcs'], c['ref'], name='x dlslot MCS %d r2+ROM' % c['mcs'])
        own.append(c)
    st.idle()
    # gemischt: eigene Kanaele und FEC-Auftraege abwechselnd, ohne Warten
    for k, c in enumerate(own):
        typ = T_DLCTRL if c['kind'] == 'dlctrl' else (T_SINFO if c['kind'] == 'syncinfo' else T_DL_UC)
        st.channel(typ, c['mcs'], c['cells'], sf=k, slot=c['slot'], userid=2 if typ == T_DL_UC else 0,
                   A=dict(src='dl_mix fed_sf=%d fed_sym=%d' % c['key'], dec=c['ref']),
                   name='eigen %s MCS %d' % (c['kind'], c['mcs']))
        o = own[(k + 3) % len(own)]
        p = rb.chan_params(o['kind'], o['mcs'])
        deint = 1 if (o['kind'] == 'dlslot' and k % 2) else 0
        st.xjob(o['r2'] if deint else o['r3'], p['n'], p['r34'], deint, o['mcs'], o['ref'],
                name='x gemischt %s MCS %d %s' % (o['kind'], o['mcs'], 'r2+ROM' if deint else 'r3'))
    st.idle()
    return st


# ------------------------------------------------------------------------------- Hauptprogramm
BASE_UE = ['dl_mcs0', 'dl_mcs1', 'dl_mcs2', 'dl_mcs3', 'dl_mcs4', 'dl_mcs5', 'dl_mcs6', 'dl_mix']
BASE_BS = ['loop_mcs0', 'loop_mcs6']
EXT_UE = ['inj_dl_mcs0', 'inj_dl_mcs1', 'inj_dl_mcs2', 'inj_dl_mcs3', 'inj_dl_mcs4', 'inj_dl_mcs5', 'inj_dl_mcs6',
          'inj_dl_mix', 'dlch_mix']
EXT_BS = ['inj_bs_loop_mcs0', 'inj_bs_loop_mcs6', 'loop_mcs0_ext', 'loop_mcs0_ta', 'loop_mcs6_ch', 'loop_mcs6_ext']
ALL_MODES = [0, 1, 2, 3]


def build_all(outdir):
    suites = []
    for s in BASE_UE:
        for c in (0, 1):
            suites.append(ue_suite(os.path.join(VEC, s), 'base_%s_c%d' % (s, c), c, ALL_MODES, 'base'))
    for s in BASE_BS:
        for c in (0, 1):
            suites.append(bs_suite(os.path.join(VEC, s), 'base_%s_c%d' % (s, c), c, ALL_MODES, 'base'))
    for s in EXT_UE:
        adir = os.path.join(VEC, s[4:]) if s.startswith('inj_dl_') else None
        for c in (0, 1):
            suites.append(ue_suite(os.path.join(EXT, s), 'ext_%s_c%d' % (s, c), c, [0, 2], 'ext', assign_dir=adir))
    for s in EXT_BS:
        for c in (0, 1):
            suites.append(bs_suite(os.path.join(EXT, s), 'ext_%s_c%d' % (s, c), c, [0, 2], 'ext'))
    for uid in (5, 12):
        suites.append(ue_suite(os.path.join(VEC, 'dl_mix'), 'uid_dl_mix_u%d' % uid, 0, [0], 'uid', ue_userid=uid))
    suites.append(syn_suite('syn', ALL_MODES, 20261124))
    suites.append(pingpong_suite('pingpong', ALL_MODES))
    suites.append(prio_suite('prio', ALL_MODES))
    suites.append(xjob_suite('xjob', ALL_MODES))
    manifest = [s.write(os.path.join(outdir, 'suite')) for s in suites]
    with open(os.path.join(outdir, 'suite', 'manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=1)
    return manifest


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    man = build_all(argv[1])
    for m in man:
        print('%-28s Kanaele %4d  Befehle %7d  x-Softbits %6d  Modi %s' % (m['name'], m['nchan'], m['ncmd'],
                                                                         m['nxs'], m['modes']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
