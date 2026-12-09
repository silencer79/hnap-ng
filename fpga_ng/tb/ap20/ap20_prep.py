#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap20_prep.py - Stimulus und Sollwerte fuer tb/ap20 (hnap_tx_coder, hnap_mapper).

    ap20_prep.py cset  <REF/vectors/satz> <praefix>
        Ebene A: Sollwerte s0...s5 aus den C-Vektoren; Ebene B: Zellenwerte aus model/hnap_fxp/tx.py
    ap20_prep.py synth <dl|ul> <seed> <ap20_cref> <praefix>
        Zufallsszenario (beliebige Registerwerte und Nutzdaten). Ebene A: s0...s4 aus
        ap20_cref (liquid-Bibliothek); Ebene B: Belegung s5 und Zellenwerte aus tx.py
    ap20_prep.py badbank <dl|ul> <seed> <ap20_cref> <praefix>
        wie synth, aber .ovl.ops ohne Bankregel (Negativprobe: muss Abweichungen erzeugen)
    ap20_prep.py crefchk <REF/vectors/satz> <ap20_cref> <praefix>
        Gegenprobe des Generators: ap20_cref mit den Eingaengen eines C-Vektorsatzes muss dessen
        s0...s4 exakt liefern (schreibt <praefix>.crefchk mit Zaehlern, Exit-Code 0 nur bei 0 Abw.)

Erzeugt <praefix>.seq.ops / <praefix>.ovl.ops (32-bit-Worte fuer tb_ap20.v) und die Solldateien
<praefix>.{s0,s1,s2,s3,len,s4,cnt,s5,cell,seq}.exp, <praefix>.s5.mask, <praefix>.meta.

Ablauf "wie die Software" (ARCH §8.1, §8.2, §8.4, ap31-Naht): je Subframe
  BS: SF_TICK des Vor-Subframes (oeffnet das Commit-Fenster der Paritaet p = sf mod 2), TXMEM
      wortweise ueber AXI, ASSIGNp_LO/HI, TX_DESCp, BS_SYNCINFO, COMMIT[p], ein Latch-Punkt
      (Maske 0x1F, lat_last).
  UE: ue_dlctrl_stb mit Paritaet p (oeffnet das Fenster), TXMEM, TX_DESCp, UE_ULCTRL, UE_RACH
      (send_ra), COMMIT[p], ein Latch-Punkt je Slot/ULCTRL, zuletzt einer mit lat_last.
  Danach je Kanal ein Coder-Auftrag und je OFDM-Symbol ein Mapper-Auftrag; die Testbench nimmt
  MCS, Zuweisungs-Nibbles, ULCTRL-Bytes und Registerwerte aus den Registerausgaengen von
  hnap_axil_regs (lat_desc<p>, lat_assign<p>, lat_ulctrl, bs_syncinfo, ue_rach).
  .seq.ops: jeder Coder-Auftrag direkt vor dem ersten Symbol seines Kanals, wartet auf done.
  .ovl.ops: Coder-Auftrag c_i so frueh wie die Bankregel erlaubt (nach dem ersten Symbol von c_(i-1)
            und nach dem letzten Symbol jedes frueheren Kanals im selben Speicherbereich), ohne
            Warten - der Coder schreibt, waehrend der Mapper liest (andere Bank bzw. Bereich).

Befehlsworte (Bits [31:28] = Befehl):
  1 AXW    [17:0] Byteadresse, Folgewort = Daten (WSTRB 1111)
  2 SFTICK [2:0] Subframe vor dem Ziel (tb_tx[18:16]); Puls sf_tick
  3 DLSTB  [0] Paritaet (ue_dlctrl[24]); Puls ue_dlctrl_stb
  4 LATCH  [0] par, [6:1] mask, [7] ucslot, [8] last, [9] need; Puls lat_stb
  5 CODE   [2:0] kind, [5:4] slot, [8] par, [12] s0 mitschreiben
  6 SYM    [5:0] sym, [10:8] sf mod 8, [12] en, [15:13] kind, [17:16] slot, [18] par,
           [19] s5/cell/seq mitschreiben, [20] erstes Symbol des Kanals (nur Pruefung)
  7 CHEND  Zellenzahl des Kanals mitschreiben
  0 END

Sollwerte Ebene A (cset): s0 = s0_prescramble_bytes, s1 = s1_fecin_bytes, s2 = s2_fecout_bits
(mit Codebit-Index), s3 = s3_intlv_bits (Datenslots) bzw. s2 (Steuerkanaele liegen unverschachtelt
im Bitspeicher, D09 §8.3), s4 = s4_modsym, cnt = Laenge der s4-Datensaetze, s5 = Rueckrechnung von
s5_map_freq.txt auf (belegt, Modulation, Symbolindex) ueber REF/vectors/tables/const_*.txt
(exakter Textvergleich der Gleitkommawerte). Maske (UE-Altzellen, D09 §10 Nr. 13), unabhaengig
von AP-M1 aus den Vektoren abgeleitet: Bin ausserhalb jedes Kanals, Wert != 0 und gleich dem zuletzt
im selben Puffer (sf mod 2) an dieser Stelle stehenden Wert. Dort steht in s5.exp das Wort 7fe
(nie eine RTL-Ausgabe) und in s5.mask eine 1.
"""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import tx, vecio          # noqa: E402  (nur gelesen)

KIND = {'dlslot': 0, 'dlctrl': 1, 'syncinfo': 2, 'ulslot': 3, 'ulctrl': 4, 'rach': 5}
MODC = {2: 0, 4: 1, 6: 2, 8: 3}
CONST_NAME = {2: 'qpsk', 4: 'qam16', 6: 'qam64', 8: 'qam256'}
STALE_WORD = 0x7FE
UNKNOWN_WORD = 0x7FF
TABLES = os.path.join(FPGA, 'ref', 'vectors', 'tables')

# Registeradressen (ARCH §8.1/§8.2, rtl/hnap_regs.yaml)
A_ROLE, A_UE_RACH, A_BS_SYNCINFO = 0x014, 0x084, 0x088
A_ASSIGN_LO = (0x090, 0x098)
A_ASSIGN_HI = (0x094, 0x09C)
A_TX_DESC = (0x0A0, 0x0A4)
A_UE_ULCTRL, A_COMMIT = 0x0A8, 0x0AC
A_TXMEM = 0x02000


def is_data(c):
    return c['kind'] in ('dlslot', 'ulslot')


def chan_syms(c):
    if c['kind'] in ('syncinfo', 'rach'):
        return [c['sym']]
    if c['kind'] == 'ulctrl':
        return [30 + 2 * c['slot']]
    return tx.slot_symbols(c['kind'], c['slot'])


def chan_bps(c):
    return tx.MCS[c['mcs']]['bps'] if is_data(c) else tx.CTRL_BPS


# ------------------------------------------------------------------------------------- C-Vektorsatz
def load_cset(setdir):
    cfg = vecio.load_cfg(os.path.join(setdir, 'cfg.txt'))
    mode = cfg['mode']
    nsf = int(cfg['nsf'])
    rd = lambda n, c: vecio.read_records(os.path.join(setdir, n), c)
    key = tx.chan_key
    s0 = {key(h): d for h, d in rd('s0_prescramble_bytes.txt', vecio.HEXB)}
    s2b = {key(h): d for h, d in rd('s2_fecout_bits.txt', vecio.DEC)}
    s3b = {key(h): d for h, d in rd('s3_intlv_bits.txt', vecio.DEC)}
    s4 = {key(h): d for h, d in rd('s4_modsym.txt', vecio.DEC)}
    assign = vecio.load_dl_assign(os.path.join(setdir, 'dl_assign.txt')) if mode == 'dl' else {}
    chans = []
    for h, d in rd('s1_fecin_bytes.txt', vecio.HEXB):
        k = key(h)
        kind = h['kind']
        c = dict(sf=int(h['sf']), kind=kind, slot=int(h.get('slot', 0)), sym=int(h.get('sym', -1)),
                 mcs=int(h.get('mcs', 0)) if kind in ('dlslot', 'ulslot') else 0,
                 s0=s0.get(k), s1=list(d), s2bits=s2b[k], s3bits=s3b.get(k), s4=s4[k])
        if kind == 'dlctrl':
            a = assign[c['sf']]
            nib = list(a['dd']) + list(a['ud']) + list(a['uc'])
            c['assign'] = sum(v << (4 * i) for i, v in enumerate(nib))
        elif kind == 'syncinfo':
            # Registerwert BS_SYNCINFO = {txgain, rxgain}: die Verstaerkungen stehen im Klartext
            # (s0) vor der CRC8; aus dem Vektor gelesen, nicht gerechnet
            c['syncinfo'] = c['s0'][0] | (c['s0'][1] << 8)
        elif kind == 'rach':
            c['rach'] = int(h['rachuserid']) | (int(h['try']) << 8)
        elif kind == 'ulctrl':
            c['ulctrl'] = d[0] | (d[1] << 8) | (d[2] << 16)
        chans.append(c)
    s5 = {}
    for h, d in rd('s5_map_freq.txt', vecio.TOKS):
        s5[(int(h['sf']), int(h['sym']))] = d
    return dict(mode=mode, nsf=nsf, chans=chans, s5=s5, setdir=setdir)


def const_text(bps):
    recs = vecio.read_records(os.path.join(TABLES, 'const_%s.txt' % CONST_NAME[bps]), vecio.TOKS)
    return [d for _, dd in recs for d in dd]


def is_zero(tok):
    return float(tok[0]) == 0.0 and float(tok[1]) == 0.0


def s5_expect_c(sc):
    """Rueckrechnung s5 -> je (sf, sym) Liste von 64 (wort, maske) und Zaehler."""
    ctab = {b: {t: i for i, t in enumerate(const_text(b))} for b in (2, 4, 6, 8)}
    for b in ctab:
        assert len(ctab[b]) == 1 << b
    owner = {}
    for c in sc['chans']:
        for s in chan_syms(c):
            assert (c['sf'], s) not in owner
            owner[(c['sf'], s)] = c
    pos = {id(c): 0 for c in sc['chans']}
    back = {id(c): [] for c in sc['chans']}
    last_nz = {}
    out = {}
    st = dict(stale=0, stale_syms=0, stale_unverified=0, unknown=0)
    pil = tx.PILOT_DL if sc['mode'] == 'dl' else tx.PILOT_UL
    for sf in range(sc['nsf']):
        for sym in range(64):
            d = sc['s5'][(sf, sym)]
            assert len(d) == 64
            c = owner.get((sf, sym))
            row = []
            sym_stale = False
            for k in range(64):
                v = d[k]
                word, mask = 0, 0
                place = False
                if c is not None:
                    p = 1 if c['kind'] in ('syncinfo', 'rach') else pil[sym]
                    place = (p == 0 and tx.ALLOC[k] != 0) or tx.ALLOC[k] == 2
                if place and pos[id(c)] < len(c['s4']):
                    bps = chan_bps(c)
                    idx = ctab[bps].get(v)
                    if idx is None:
                        st['unknown'] += 1
                        word = UNKNOWN_WORD
                    else:
                        word = (1 << 10) | (MODC[bps] << 8) | idx
                        back[id(c)].append(idx)
                    pos[id(c)] += 1
                elif not is_zero(v):
                    if sc['mode'] != 'dl' and tx.ALLOC[k] != 0:
                        mask = 1
                        word = STALE_WORD
                        st['stale'] += 1
                        sym_stale = True
                        if last_nz.get((sf % 2, sym, k)) != v:
                            st['stale_unverified'] += 1
                    else:
                        st['unknown'] += 1
                        word = UNKNOWN_WORD
                if not is_zero(v):
                    last_nz[(sf % 2, sym, k)] = v
                row.append((word, mask))
            st['stale_syms'] += sym_stale
            out[(sf, sym)] = row
    # Gegenprobe der Vektoren: rueckgerechnete Indizes je Kanal = s4 (Kanaele mit s5-Datensatz)
    st['s5s4_bad'] = 0
    st['s5s4_n'] = 0
    for c in sc['chans']:
        if c['sf'] >= sc['nsf']:
            continue
        b = back[id(c)]
        st['s5s4_n'] += len(c['s4'])
        st['s5s4_bad'] += (len(b) != len(c['s4'])) + sum(1 for x, y in zip(b, c['s4']) if x != y)
    return out, st


def cell_expect_model_c(sc):
    """Ebene B: Zellenwerte des Models (FMT_M1, Vorgabe ue_no_clear = False) je (sf, sym)."""
    res = tx.run_set(sc['setdir'])
    out = {}
    for sf, sym, r in res['syms']:
        out[(sf, sym)] = [r['X'][k] if r['tags'][k][0] == 'd' else (0, 0) for k in range(64)]
    return out


# ------------------------------------------------------------------------------------- Zufallsszenario
def make_synth(mode, seed, nsf=16):
    """Kanaele und Registerwerte; die Stufen s0...s4 rechnet ap20_cref."""
    rng = random.Random(seed)
    rb = lambda n: [rng.randrange(256) for _ in range(n)]
    chans = []
    prev_mcs = None
    for sf in range(nsf):
        sf0 = sf % 8 == 0
        if mode == 'dl':
            nib = [rng.randrange(16) for _ in range(10)]
            if sf == 3:
                nib = [0] * 10
            if sf == 5:
                nib = [15] * 10
            chans.append(dict(sf=sf, kind='dlctrl', slot=0, sym=-1, mcs=0,
                              assign=sum(v << (4 * i) for i, v in enumerate(nib)),
                              cin=[nib[i] | (nib[i + 1] << 4) for i in range(0, 10, 2)]))
        ucs = None
        if mode != 'dl' and rng.random() < 0.6:
            ucs = rng.randrange(2)
        for slot in range(4):
            if sf0 and slot == 3:
                continue                                    # Sync- bzw. RA-Block
            if rng.random() < 0.2:
                continue
            if prev_mcs == 6 and rng.random() < 0.5:
                mcs = 5                                     # kuerzerer Block ueber alten Bits
            elif prev_mcs == 4 and rng.random() < 0.5:
                mcs = 5
            else:
                mcs = rng.randrange(7)
            prev_mcs = mcs
            chans.append(dict(sf=sf, kind='dlslot' if mode == 'dl' else 'ulslot', slot=slot, sym=-1,
                              mcs=mcs, cin=rb(tx.MCS[mcs]['tbs'] - 2)))
        if ucs is not None:
            b = rb(3)
            if sf == 2:
                b = [0xFF, 0xFF, 0xFF]
            chans.append(dict(sf=sf, kind='ulctrl', slot=ucs, sym=-1, mcs=0, cin=b,
                              ulctrl=b[0] | b[1] << 8 | b[2] << 16))
        if sf0 and mode == 'dl':
            g = rb(2) if sf else [0x00, 0xFF]
            chans.append(dict(sf=sf, kind='syncinfo', slot=0, sym=62, mcs=0, cin=g, syncinfo=g[0] | g[1] << 8))
        if sf0 and mode != 'dl':
            g = rb(2) if sf else [0x0F, 0xA5]
            chans.append(dict(sf=sf, kind='rach', slot=0, sym=53, mcs=0, cin=g, rach=g[0] | g[1] << 8))
    chans.sort(key=lambda c: (c['sf'], chan_syms(c)[0]))
    return dict(mode=mode, nsf=nsf, chans=chans, s5=None, setdir=None)


def write_scn(chans, fn):
    with open(fn, 'w') as f:
        for c in chans:
            f.write('%s %d %d %s\n' % (c['kind'], c['mcs'], len(c['cin']), ' '.join('%02x' % b for b in c['cin'])))


def run_cref(cref, chans, prefix):
    """ap20_cref rechnen lassen und s0...s4 je Kanal uebernehmen."""
    d = prefix + '.cref'
    os.makedirs(d, exist_ok=True)
    write_scn(chans, os.path.join(d, 'scn.txt'))
    subprocess.run([cref, os.path.join(d, 'scn.txt'), d], check=True, stdout=subprocess.DEVNULL)
    rd = lambda n, cv: {int(h['idx']): (h, dd) for h, dd in vecio.read_records(os.path.join(d, n), cv)}
    s0, s1, s2, s3, s4 = (rd('cref_s0.txt', vecio.HEXB), rd('cref_s1.txt', vecio.HEXB),
                          rd('cref_s2.txt', vecio.DEC), rd('cref_s3.txt', vecio.DEC), rd('cref_s4.txt', vecio.DEC))
    out = []
    for i, c in enumerate(chans):
        assert s1[i][0]['kind'] == c['kind']
        out.append(dict(s0=s0[i][1] if i in s0 else None, s1=s1[i][1], s2bits=s2[i][1],
                        s3bits=s3[i][1] if i in s3 else None, s4=s4[i][1]))
    return out


def expect_model_synth(sc):
    """Belegung s5 und Zellenwerte aus tx.place / TxFormat.const_rom (Ebene B)."""
    pil = tx.PILOT_DL if sc['mode'] == 'dl' else tx.PILOT_UL
    grids = {}
    for c in sc['chans']:
        g = {}
        n = tx.place(g, chan_syms(c), pil, c['s4'], chan_bps(c), force_pilot=c['kind'] in ('syncinfo', 'rach'))
        assert n == len(c['s4'])
        for (s, k), v in g.items():
            assert (c['sf'], s, k) not in grids
            grids[(c['sf'], s, k)] = v
    s5 = {}
    cell = {}
    for sf in range(sc['nsf']):
        for sym in range(64):
            row = []
            crow = []
            for k in range(64):
                v = grids.get((sf, sym, k))
                if v is None:
                    row.append((0, 0))
                    crow.append((0, 0))
                else:
                    row.append(((1 << 10) | (MODC[v[0]] << 8) | v[1], 0))
                    crow.append(tx.FMT_M1.const_rom(v[0])[v[1]])
            s5[(sf, sym)] = row
            cell[(sf, sym)] = crow
    return s5, cell


# ------------------------------------------------------------------------------------- Ablauf und Dateien
def setup_ops(sc, sf, cl):
    """Register- und Latch-Befehle vor einem Subframe (Software + Latch-Punkte von hnap_tx_ctl)."""
    ops = []
    p = sf % 2
    axw = lambda a, d: ops.extend([(1 << 28) | a, d & 0xFFFFFFFF])
    if sc['mode'] == 'dl':
        ops.append((2 << 28) | ((sf - 1) % 8))
    else:
        ops.append((3 << 28) | p)
    desc = 0
    for c in cl:
        if is_data(c):
            d = c['s1']
            assert len(d) == tx.MCS[c['mcs']]['tbs']
            for w in range(0, len(d), 4):
                axw(A_TXMEM + p * 0x800 + c['slot'] * 0x200 + w, sum(b << (8 * i) for i, b in enumerate(d[w:w + 4])))
            desc |= (0x80 | (c['mcs'] << 4)) << (8 * c['slot'])
    uc = None
    for c in cl:
        if c['kind'] == 'dlctrl':
            axw(A_ASSIGN_LO[p], c['assign'] & 0xFFFFFFFF)
            axw(A_ASSIGN_HI[p], c['assign'] >> 32)
        elif c['kind'] == 'syncinfo':
            axw(A_BS_SYNCINFO, c['syncinfo'])
        elif c['kind'] == 'rach':
            axw(A_UE_RACH, c['rach'] | (1 << 16))
        elif c['kind'] == 'ulctrl':
            assert uc is None, 'nur ein ULCTRL je Subframe (ein Register UE_ULCTRL)'
            uc = c
            axw(A_UE_ULCTRL, c['ulctrl'] | (1 << 24) | (c['slot'] << 25) | (p << 26))
    axw(A_TX_DESC[p], desc)
    axw(A_COMMIT, 1 << p)
    latch = lambda mask, ucs, last, need: ops.append((4 << 28) | p | (mask << 1) | (ucs << 7) | (last << 8) | (need << 9))
    if sc['mode'] == 'dl':
        latch(0x1F, 0, 1, 1)
    else:
        for c in cl:
            if is_data(c):
                latch(1 << c['slot'], 0, 0, 1)
        if uc is not None:
            latch(0x20, uc['slot'], 0, 1)
        latch(0, 0, 1, 0)
    return ops


def build(sc, s5exp, cellexp, prefix, stats, bad_bank=False):
    exp = dict(s0=[], s1=[], s2=[], s3=[], len=[], s4=[], cnt=[], s5=[], mask=[], cell=[], seq=[])
    ops = {'seq': [], 'ovl': []}
    by_sf = {}
    for c in sc['chans']:
        by_sf.setdefault(c['sf'], []).append(c)
    nsym_dump = 0
    symno = 0
    role = 0 if sc['mode'] == 'dl' else 3
    for v in ops.values():
        v.extend([(1 << 28) | A_ROLE, role])
    for sf in sorted(set(range(sc['nsf'])) | set(by_sf)):
        par = sf % 2
        dump = sf < sc['nsf']
        cl = sorted(by_sf.get(sf, []), key=lambda c: chan_syms(c)[0])
        pre = setup_ops(sc, sf, cl)
        for v in ops.values():
            v.extend(pre)
        owner = {}
        start = {}
        for c in cl:
            ss = chan_syms(c)
            start[ss[0]] = c
            for s in ss:
                assert s not in owner
                owner[s] = c
        code = lambda c: (5 << 28) | KIND[c['kind']] | (c['slot'] << 4) | (par << 8) | (int(c['s0'] is not None) << 12)
        # Erwartung in Coder-Reihenfolge (= Reihenfolge der ersten Symbole)
        for c in cl:
            if c['s0'] is not None:
                exp['s0'] += ['%02x' % b for b in c['s0']]
            exp['s1'] += ['%02x' % b for b in c['s1']]
            exp['s2'] += ['%04x %d' % (i, b) for i, b in enumerate(c['s2bits'])]
            exp['s3'] += ['%d' % b for b in (c['s3bits'] if c['s3bits'] is not None else c['s2bits'])]
            exp['len'] += ['%d %d %d' % (KIND[c['kind']], c['mcs'], len(c['s2bits']))]
        # ovl: c_i so frueh wie erlaubt - nach dem ersten Symbol von c_(i-1) und nach dem letzten
        # Symbol jedes frueheren Kanals desselben Speicherbereichs (Datenbank slot[0] bzw.
        # Steuerbereich), Reihenfolge der Auftraege erhalten. bad_bank = 1 (Negativprobe): ohne die
        # Bankregel (nur "nach dem ersten Symbol von c_(i-1)").
        ovl_after = {}
        pos = -1
        for i, c in enumerate(cl):
            area = ('d', c['slot'] % 2) if is_data(c) else (c['kind'], c['slot'])
            need = pos
            if i > 0:
                need = max(need, chan_syms(cl[i - 1])[0])
            if not bad_bank:
                for q in cl[:i]:
                    qa = ('d', q['slot'] % 2) if is_data(q) else (q['kind'], q['slot'])
                    if qa == area:
                        need = max(need, chan_syms(q)[-1])
            assert need < chan_syms(c)[0]
            pos = need
            if need < 0:
                ops['ovl'].append(code(c))
            else:
                ovl_after.setdefault(need, []).append(c)
        for sym in (range(64) if dump else sorted(owner)):
            c = start.get(sym)
            if c is not None:
                ops['seq'].append(code(c))
                exp['s4'] += ['%02x' % v for v in c['s4']]
            c = owner.get(sym)
            w = (6 << 28) | sym | ((sf % 8) << 8) | (par << 18) | (int(dump) << 19)
            if c is not None:
                w |= (1 << 12) | (KIND[c['kind']] << 13) | (c['slot'] << 16) | (int(chan_syms(c)[0] == sym) << 20)
            for v in ops.values():
                v.append(w)
            for q in ovl_after.get(sym, []):
                ops['ovl'].append(code(q))
            if dump:
                row = s5exp[(sf, sym)]
                exp['s5'] += ['%03x' % x[0] for x in row]
                exp['mask'] += ['%d' % x[1] for x in row]
                exp['cell'] += ['%05x %05x' % (a & 0xFFFFF, b & 0xFFFFF) for a, b in cellexp[(sf, sym)]]
                exp['seq'] += ['%d %d' % (symno, k) for k in range(64) if row[k][1] == 0 and row[k][0] >> 10 == 1]
                nsym_dump += 1
            symno += 1
            if c is not None and chan_syms(c)[-1] == sym:
                for v in ops.values():
                    v.append(7 << 28)
                exp['cnt'] += ['%d' % len(c['s4'])]
    for name, v in ops.items():
        v.append(0)
        assert len(v) <= 65536
        with open('%s.%s.ops' % (prefix, name), 'w') as f:
            f.write(''.join('%08x\n' % w for w in v))
    for name, lines in exp.items():
        fn = prefix + ('.s5.mask' if name == 'mask' else '.%s.exp' % name)
        with open(fn, 'w') as f:
            f.write(''.join(l + '\n' for l in lines))
    kinds = {}
    for c in sc['chans']:
        kinds[c['kind']] = kinds.get(c['kind'], 0) + 1
    # Zellenzahlen je (kind, mcs) - fuer die Pruefung der Anzahlen 504/500/.../56/32
    ncell = sorted(set('%s:%d:%d' % (c['kind'], c['mcs'], len(c['s4'])) for c in sc['chans']))
    meta = dict(NSEQ=len(ops['seq']), NOVL=len(ops['ovl']), NCHAN=len(sc['chans']), NSYM=nsym_dump,
                ROLE_UE=0 if sc['mode'] == 'dl' else 1,
                N_S0=len(exp['s0']), N_S1=len(exp['s1']), N_S2=len(exp['s2']), N_S3=len(exp['s3']),
                N_S4=len(exp['s4']), N_CNT=len(exp['cnt']), N_S5=len(exp['s5']), N_CELL=len(exp['cell']),
                N_SEQ=len(exp['seq']), N_MASK=sum(1 for l in exp['mask'] if l == '1'),
                N_DLCTRL=kinds.get('dlctrl', 0), N_SYNCINFO=kinds.get('syncinfo', 0), N_RACH=kinds.get('rach', 0),
                N_ULCTRL=kinds.get('ulctrl', 0),
                KINDS=','.join('%s:%d' % kv for kv in sorted(kinds.items())), NCELL=','.join(ncell),
                REGS=','.join('%s=%x' % (c['kind'], c.get('syncinfo', c.get('rach', 0)))
                              for c in sc['chans'] if c['kind'] in ('syncinfo', 'rach')))
    meta.update(stats)
    with open(prefix + '.meta', 'w') as f:
        f.write(''.join('%s=%s\n' % kv for kv in meta.items()))


def crefchk(setdir, cref, prefix):
    """ap20_cref mit den Eingaengen eines C-Satzes; Vergleich mit dessen s0...s4."""
    sc = load_cset(setdir)
    chans = []
    for c in sc['chans']:
        d = dict(c)
        if c['kind'] == 'dlctrl':
            d['cin'] = c['s0'][:5]
        elif c['kind'] in ('syncinfo', 'rach'):
            d['cin'] = [c['syncinfo'] & 0xFF, c['syncinfo'] >> 8] if c['kind'] == 'syncinfo' else \
                       [c['rach'] & 0xFF, c['rach'] >> 8]
        elif c['kind'] == 'ulctrl':
            d['cin'] = c['s1']
        else:
            d['cin'] = c['s1'][:-2]
        chans.append(d)
    got = run_cref(cref, chans, prefix)
    n = dict(chan=0, bad=0, vals=0)
    for c, g in zip(sc['chans'], got):
        n['chan'] += 1
        for k in ('s0', 's1', 's2bits', 's3bits', 's4'):
            a, b = c[k], g[k]
            if a is None and b is None:
                continue
            if a is None or b is None or list(a) != list(b):
                n['bad'] += 1
            else:
                n['vals'] += len(a)
    with open(prefix + '.crefchk', 'w') as f:
        f.write('kanaele=%d abweichende_stufen=%d werte=%d\n' % (n['chan'], n['bad'], n['vals']))
    return 0 if n['bad'] == 0 and n['chan'] > 0 else 1


def main(argv):
    if len(argv) >= 4 and argv[1] == 'cset':
        sc = load_cset(argv[2])
        s5exp, st = s5_expect_c(sc)
        cellexp = cell_expect_model_c(sc)
        stats = dict(STALE=st['stale'], STALE_SYMS=st['stale_syms'], STALE_UNVERIFIED=st['stale_unverified'],
                     S5_UNKNOWN=st['unknown'], S5S4_N=st['s5s4_n'], S5S4_BAD=st['s5s4_bad'])
        build(sc, s5exp, cellexp, argv[3], stats)
        return 0
    if len(argv) >= 6 and argv[1] == 'synth':
        sc = make_synth(argv[2], int(argv[3]))
        for c, g in zip(sc['chans'], run_cref(argv[4], sc['chans'], argv[5])):
            c.update(g)
        s5exp, cellexp = expect_model_synth(sc)
        build(sc, s5exp, cellexp, argv[5], dict(STALE=0, STALE_SYMS=0, STALE_UNVERIFIED=0, S5_UNKNOWN=0,
                                                S5S4_N=0, S5S4_BAD=0))
        return 0
    if len(argv) >= 6 and argv[1] == 'badbank':
        # Negativprobe: Zufallsszenario mit ovl-Ablauf ohne Bankregel (nur .ovl.ops ist verletzt)
        sc = make_synth(argv[2], int(argv[3]))
        for c, g in zip(sc['chans'], run_cref(argv[4], sc['chans'], argv[5])):
            c.update(g)
        s5exp, cellexp = expect_model_synth(sc)
        build(sc, s5exp, cellexp, argv[5], dict(STALE=0, STALE_SYMS=0, STALE_UNVERIFIED=0, S5_UNKNOWN=0,
                                                S5S4_N=0, S5S4_BAD=0), bad_bank=True)
        return 0
    if len(argv) >= 5 and argv[1] == 'crefchk':
        return crefchk(argv[2], argv[3], argv[4])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
