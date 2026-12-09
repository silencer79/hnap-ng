#!/usr/bin/env python3
"""
ap21_prep.py - Stimulus und Erwartungswerte fuer tb_ap21.v (AP-21).

    ap21_prep.py set   <satz> <ziel> [--ue-no-clear] [--fault]   Vektorsatz aus REF/vectors
    ap21_prep.py ovd   <ziel> [--tx-wrap] [--n N]               kuenstlicher Uebersteuerungssatz

Stimulus (was hnap_tx_ctl und der Mapper liefern wuerden):
  * Symbol-Auftrag: Eintrag aus rtl/rom/symtab_v1.hex (Tabelle {ul, sf mod 8 == 0}), job_send aus dem Modus
    (DL: immer; UL: ul_symbol_alloc.txt = DATA; RA: S0A/S0B/S1/RA_REQ in Subframe 0).
  * Zellen: aus der C-Datei s5_map_freq.txt - jeder Wert != 0 wird ueber die C-Tabellen
    REF/vectors/tables/const_*.txt einem Symbolindex zugeordnet; der Zellenwert s20.8 kommt aus
    rtl/rom/const_*_s20p8.hex (das ROM des Mappers, tools/gen_roms.py, ARCH §17 W1). Zellen in Bin-Folge.
    UE-Altzellen (ARCH §11 Nr. 8, D09 §10 Nr. 13): Zellen der C-Datei, die das Model (tx.run_set ohne
    ue_no_clear) nicht belegt, sendet die PL nicht - sie fehlen im Stimulus und bilden die Maske der
    Ebene A. Mit --ue-no-clear bleiben sie im Stimulus (Nachbildung von COMPAT.ue_no_clear im Mapper).
Erwartung (exp.json):
  * Ebene A: xc = round(s6_ifft_in * 8196 * 256) je Bin, s7c = s7_time_i16.txt (Spalten I16, Q16),
             Kopfzeilen type/pn_reset
  * Ebene B: xm = X des Models, s7m = i16 des Models (tx.OfdmTx, FMT_M1), satm = Saettigungsmarke je
             Abtastwert aus den IFFT-Rohwerten des Models
Kein Wert der Erwartung wird aus dem RTL oder aus einer Simulation abgeleitet.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import tx, vecio, fixed, fft64     # noqa: E402

REF = os.path.join(FPGA, 'ref', 'vectors')
ROMREQ = os.path.join(FPGA, 'rtl', 'rom')                  # FMT_M1-ROMs, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)
BPS_NAME = {2: 'qpsk', 4: 'qam16', 6: 'qam64', 8: 'qam256'}
T_PRE = {4: 'S0a', 5: 'S0b', 6: 'S1'}
CHAN_TYPES = (2, 3, 7, 8, 9)              # DATA, DLCTRL, SYNCINFO, ULCTRL, RA_REQ
IFFT_TYPES = CHAN_TYPES + (1,)            # + NUR_PILOT
SCALE = 8196 * 256


def read_hex(fn):
    return [int(l, 16) for l in open(fn) if l.strip() and not l.startswith('//')]


def s20(v):
    return v - (1 << 20) if v & (1 << 19) else v


def load_roms():
    """Mapper-ROM s20.8 und C-Tabelle -> {(re, im) float: (bps, idx)}, rom[bps][idx] = (I, Q)."""
    rom = {}
    look = {}
    for bps, name in BPS_NAME.items():
        words = read_hex(os.path.join(ROMREQ, 'const_%s_s20p8.hex' % name))
        assert len(words) == 1 << bps
        rom[bps] = [(s20(w >> 20), s20(w & 0xFFFFF)) for w in words]
        fn = os.path.join(REF, 'tables', 'const_%s.txt' % name)
        recs = vecio.read_records(fn, vecio.FLTS)
        pts = [r for _h, d in recs for r in d]
        if len(pts) != 1 << bps:                                   # Datei ohne Kopfzeile
            pts = [tuple(float(x) for x in l.split()) for l in open(fn) if l.strip() and not l.startswith('#')]
        assert len(pts) == 1 << bps
        for i, p in enumerate(pts):
            assert p not in look, 'Konstellationspunkt nicht eindeutig'
            look[p] = (bps, i)
    return rom, look


def kind_of(ent, send):
    """Art des Symbols laut Schnittstellenbeschreibung (Kopf von rtl/hnap_ofdm_tx.v):
    0 NULL, 1 IFFT, 2 PRAEAMBEL; dazu Praeambel-Nummer 0 S0a, 1 S0b, 2 S1."""
    t = ent >> 8
    if not send:
        return 0, 0
    if t in T_PRE:
        return 2, t - 4
    if t in IFFT_TYPES:
        return 1, 0
    return 0, 0


def write_stim(outdir, jobs):
    """jobs: Liste dict(ent, send, cells=[(bin, i, q)], jc, late, nojob)."""
    os.makedirs(outdir, exist_ok=True)
    ncell = 0
    with open(os.path.join(outdir, 'sym.hex'), 'w') as fs, open(os.path.join(outdir, 'cell.hex'), 'w') as fc:
        for j in jobs:
            assert len(j['cells']) < 256
            w = (j.get('late', 0) << 31) | (j['jc'] << 30) | (j['send'] << 29) | (j.get('nojob', 0) << 28) \
                | (j['ent'] << 16) | (len(j['cells']) << 8)
            fs.write('%08x\n' % w)
            for b, i, q in j['cells']:
                fc.write('%012x\n' % ((b << 40) | ((i & 0xFFFFF) << 20) | (q & 0xFFFFF)))
                ncell += 1
        if ncell == 0:
            fc.write('%012x\n' % 0)
    return ncell


def sat_marks(raw, frac=8):
    """Je Abtastwert (68, raw = IFFT-Rohwerte des Models): 1, wenn I oder Q nach trunc0 nicht in s16 passt."""
    if raw is None:
        return [0] * 68
    return [0 if (fixed.fits(fixed.trunc0(a, frac), 16) and fixed.fits(fixed.trunc0(b, frac), 16)) else 1
            for a, b in raw]


def prep_set(name, outdir, nc=False, fault=False):
    setdir = os.path.join(REF, name)
    rom, look = load_roms()
    symtab = read_hex(os.path.join(FPGA, 'rtl', 'rom', 'symtab_v1.hex'))
    assert len(symtab) == 256
    res = tx.run_set(setdir, ue_no_clear=nc)                     # Ebene B (Model, gleiche COMPAT-Stellung)
    res_pl = res if not nc else tx.run_set(setdir)               # nur Statistik: Maske ohne ue_no_clear
    mode = res['mode']
    r = lambda f, conv: vecio.read_records(os.path.join(setdir, f), conv)
    s5 = r('s5_map_freq.txt', vecio.FLTS)
    s6 = r('s6_ifft_in.txt', vecio.FLTS)
    s7 = r('s7_time_i16.txt', vecio.INTS)
    ulalloc = vecio.load_ul_symbol_alloc(os.path.join(setdir, 'ul_symbol_alloc.txt')) if mode != 'dl' else {}
    nsym = len(res['syms'])
    assert len(s5) == len(s6) == len(s7) == nsym
    jobs = []
    exp = []
    stat = dict(stale_cells=0, stale_syms=0, unwritten=0, ignored_s5=0, cells=0, nfault_cell=0, nfault_late=0,
                nfault_nojob=0, pn_hdr_bad=0, pn_resets=0)
    nifft = 0
    for idx, (sf, sym, m) in enumerate(res['syms']):
        h5, d5 = s5[idx]
        h6, d6 = s6[idx]
        h7, d7 = s7[idx]
        for h in (h5, h6, h7):
            assert int(h['sf']) == sf and int(h['sym']) == sym
        assert h5['type'] == h6['type'] == h7['type']
        ctype = h5['type']
        T = (2 if mode != 'dl' else 0) + (1 if sf % 8 == 0 else 0)
        ent = symtab[T * 64 + sym]
        et = ent >> 8
        if mode == 'dl':
            send = 1
        elif mode == 'ul':
            send = 1 if ulalloc[(sf, sym)][0] == 1 else 0
        else:
            send = 1 if (sf % 8 == 0 and et in (4, 5, 6, 9)) else 0
        kind, pre = kind_of(ent, send)
        # PN-Reset, den der Auftrag ausloest, gegen die Kopfzeile der C-Vektoren (nur gesendete Symbole)
        pn_job = 1 if (send and (ent >> 4) & 1) else 0
        stat['pn_resets'] += pn_job
        if ctype not in ('zero', 'unwritten') and pn_job != int(h6['pn_reset']):
            stat['pn_hdr_bad'] += 1
        cells = []
        cmask = [0] * 64
        if m['type'] in ('pilot', 'nopilot'):
            for k in range(64):
                v = d5[k]
                if v == (0.0, 0.0):
                    continue
                bps, si = look[v]                      # KeyError = unbekannter Punkt in der C-Datei
                t = m['tags'][k]
                if t[0] == 'd':
                    assert (t[1], t[2]) == (bps, si), (name, sf, sym, k)
                    cells.append((k, rom[bps][si][0], rom[bps][si][1]))
                else:
                    assert mode == 'ul' and not nc and t[0] == 'n', (name, sf, sym, k, t)
                    cmask[k] = 1                       # UE-Altzelle: die PL sendet hier Null
            # jede Zelle des Models muss aus der C-Datei kommen
            assert sum(1 for t in m['tags'] if t[0] == 'd') == len(cells), (name, sf, sym)
        else:
            stat['ignored_s5'] += sum(1 for v in d5 if v != (0.0, 0.0))
            assert all(t[0] == 'n' for t in m['tags'])
        if nc:                                          # Maske, die ohne ue_no_clear gelten wuerde (Statistik)
            tp = res_pl['syms'][idx][2]['tags']
            stale = sum(1 for k in range(64) if m['tags'][k][0] == 'd' and tp[k][0] != 'd')
        else:
            stale = sum(cmask)
        stat['stale_cells'] += stale
        stat['stale_syms'] += 1 if stale else 0
        stat['unwritten'] += ctype == 'unwritten'
        stat['cells'] += len(cells)
        job = dict(ent=ent, send=send, cells=cells, jc=1 if (send and et in CHAN_TYPES) else 0)
        e = dict(sf=sf, sym=sym, ctype=ctype, kind=kind, pre=pre,
                 xc=[[int(math.floor(v[0] * SCALE + 0.5)), int(math.floor(v[1] * SCALE + 0.5))] for v in d6],
                 cmask=cmask, xm=[list(x) for x in m['X']], s7m=[list(x) for x in m['i16']],
                 satm=sat_marks(m['raw']), s7c=[[x[0], x[1]] for x in d7],
                 smask=1 if (ctype == 'unwritten' or sum(cmask)) else 0, taken=1, zero_exp=0)
        if fault:
            if kind == 1:
                nifft += 1
                if nifft % 7 == 3:                      # ungueltige Zellen einstreuen
                    bad = [(30, 1000, -1000), (43, -5, 7)]                     # Nulltraeger
                    if ent & 0x20:
                        bad.append((2, 12345, 54321))                          # Pilot-Platz
                        bad.append((61, -1, -1))
                    c2 = list(cells)
                    nbad = len(bad)
                    if c2:                                                     # zweite Zelle auf demselben Platz
                        c2.insert(len(c2) // 2 + 1, (c2[len(c2) // 2][0], 77, -77))
                        nbad += 1
                    c2 = bad[:1] + c2 + bad[1:]
                    job['cells'] = c2
                    job['jc'] = 1
                    stat['nfault_cell'] += nbad
                elif nifft % 11 == 5:                   # Auftrag zu spaet: Symbol entfaellt (Nullsymbol)
                    job['late'] = 1
                    e['taken'] = 0
                    e['zero_exp'] = 1
                    stat['nfault_late'] += 1
            elif kind == 0 and et == 0 and not cells and idx % 3 == 0:
                job['nojob'] = 1                        # kein Auftrag -> Nullsymbol
                e['taken'] = -1
                stat['nfault_nojob'] += 1
        jobs.append(job)
        exp.append(e)
    ncw = write_stim(outdir, jobs)
    meta = dict(ncells=max(ncw, 1), name=name, mode=mode, nsym=nsym, nc=int(nc), fault=int(fault), wrap=0,
                level_a=1, stat=stat, model_sat=res['tx'].sat_count, model_fft_ovf=res['tx'].fft_ovf)
    json.dump(dict(meta=meta, syms=exp), open(os.path.join(outdir, 'exp.json'), 'w'))
    print('%s -> %s: %d Symbole, %d Zellen, Altzellen %d in %d Symbolen, unwritten %d, s5-Werte in '
          'Nicht-IFFT-Symbolen %d, PN-Resets %d (Kopfzeile abweichend %d)'
          % (name, outdir, nsym, stat['cells'], stat['stale_cells'], stat['stale_syms'], stat['unwritten'],
             stat['ignored_s5'], stat['pn_resets'], stat['pn_hdr_bad']))
    return 0


class _Ident:
    def __getitem__(self, s):
        return s


def prep_ovd(outdir, wrap=False, n=600, seed=20261123):
    """Uebersteuerung: Zellen ueber den ganzen s20-Bereich. Erwartung aus tx.OfdmTx.symbol() (unveraendert),
    dessen Konstellations-ROM durch die Identitaet ersetzt ist (cells = {bin: (0, (I, Q))})."""
    import random
    rnd = random.Random(seed)
    symtab = read_hex(os.path.join(FPGA, 'rtl', 'rom', 'symtab_v1.hex'))
    fmt = tx.TxFormat('ovd', 8, 20, fft64.DW_TX, fft64.TWF_TX)
    fmt.const_rom = lambda bps: _Ident()
    otx = tx.OfdmTx(tx_wrap=wrap, fmt=fmt)
    # Eintraege: DL DATA ohne/mit Pilot, UL DATA mit Pilot und pn_reset, UL DATA ohne Pilot
    ents = [symtab[0 * 64 + 4], symtab[0 * 64 + 5], symtab[2 * 64 + 0], symtab[2 * 64 + 1]]
    assert [e >> 8 for e in ents] == [2, 2, 2, 2] and [(e >> 5) & 1 for e in ents] == [0, 1, 1, 0] \
        and [(e >> 4) & 1 for e in ents] == [0, 0, 1, 0]
    HI = (1 << 19) - 1
    LO = -(1 << 19)
    jobs = []
    exp = []
    for j in range(n):
        ent = ents[rnd.randrange(4)] if j >= 4 else ents[j]
        pil = (ent >> 5) & 1
        bins = [k for k in range(64) if tx.ALLOC[k] == 2 or (tx.ALLOC[k] == 1 and not pil)]
        cat = j % 6
        if cat == 0:
            vals = [(rnd.randint(LO, HI), rnd.randint(LO, HI)) for _ in bins]
        elif cat == 1:
            vals = [(HI, HI)] * len(bins)
        elif cat == 2:
            vals = [(LO, LO)] * len(bins)
        elif cat == 3:
            vals = [(rnd.choice((LO, HI)), rnd.choice((LO, HI))) for _ in bins]
        elif cat == 4:                                # Spitzen nahe der s16-Grenze
            a = rnd.randint(150000, 260000)
            vals = [(rnd.randint(-a, a), rnd.randint(-a, a)) for _ in bins]
        else:                                         # 17 Traeger gleichphasig, Summe knapp um die s16-Grenze
            m_ = 17
            a = rnd.randint(32760 * 256, 32775 * 256) // m_
            sg = rnd.choice((-1, 1))
            vals = [(sg * a, -sg * a) if i < m_ else (0, 0) for i in range(len(bins))]
        cells = [(k, v[0], v[1]) for k, v in zip(bins, vals) if v != (0, 0)]
        m = otx.symbol('pilot' if pil else 'nopilot', (ent >> 4) & 1, {k: (0, (i, q)) for k, i, q in cells})
        jobs.append(dict(ent=ent, send=1, cells=cells, jc=1))
        exp.append(dict(sf=j // 64, sym=j % 64, ctype='pilot' if pil else 'nopilot', kind=1, pre=0, xc=None,
                        cmask=[0] * 64, xm=[list(x) for x in m['X']], s7m=[list(x) for x in m['i16']],
                        satm=sat_marks(m['raw']), s7c=None, smask=0, taken=1, zero_exp=0,
                        raw=[list(x) for x in m['raw']]))
    ncw = write_stim(outdir, jobs)
    meta = dict(ncells=max(ncw, 1), name='ovd', mode='ovd', nsym=n, nc=0, fault=0, wrap=int(wrap), level_a=0,
                stat=dict(stale_cells=0, stale_syms=0, unwritten=0, ignored_s5=0,
                          cells=sum(len(j['cells']) for j in jobs), nfault_cell=0, nfault_late=0, nfault_nojob=0,
                          pn_hdr_bad=0, pn_resets=0),
                model_sat=otx.sat_count, model_fft_ovf=otx.fft_ovf)
    json.dump(dict(meta=meta, syms=exp), open(os.path.join(outdir, 'exp.json'), 'w'))
    print('ovd -> %s: %d Symbole, tx_wrap %d, Model: %d Komponenten ausserhalb s16 (ueber 68 Abtastwerte), '
          'FFT-Ueberlaeufe %d' % (outdir, n, wrap, otx.sat_count, otx.fft_ovf))
    return 0


def main(argv):
    if len(argv) >= 4 and argv[1] == 'set':
        return prep_set(argv[2], argv[3], nc='--ue-no-clear' in argv[4:], fault='--fault' in argv[4:])
    if len(argv) >= 3 and argv[1] == 'ovd':
        n = int(argv[argv.index('--n') + 1]) if '--n' in argv else 600
        return prep_ovd(argv[2], wrap='--tx-wrap' in argv[3:], n=n)
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
