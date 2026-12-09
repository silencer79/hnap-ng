#!/usr/bin/env python3
"""
ap28_check.py - AP-28: Auswertung eines Laufs von tb_ap28.v gegen die Erwartung aus ap28_gen.py.

Dateien duerfen gzip-komprimiert sein (<name>.gz).
Aufruf:  ap28_check.py <praefix-erwartung> <tb-out> <tb-stat> <ergebnis.json>
  <praefix-erwartung>.exp / .json  von ap28_gen.py (Golden-Model, Ebene B; Fallbeschreibung)
Ebene A: loop-Saetze gegen events.txt und b4_bs_dec_bytes.txt; C-/Model-TX-Faelle gegen die gesendeten
Bytes (ap28_stim.py). Exit-Code 0 nur, wenn alle Pruefungen des Laufs bestanden sind. Das Ergebnis (Zaehler
je Kriterium, Messwerte, Fehlermeldungen, Pruefsumme je Kategorie fuer den Rastervergleich) steht in
<ergebnis.json>.
"""
import gzip
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model', 'hnap_fxp'))
import vecio  # noqa: E402

SIMPLE = 'E N A Q R I Y C H S B F P K V'.split()
SYMLEN = 68


class Res:
    def __init__(self):
        self.cnt = {}
        self.fail = {}
        self.msg = []
        self.val = {}

    def test(self, k, ok, msg=''):
        self.cnt[k] = self.cnt.get(k, 0) + 1
        if not ok:
            self.fail[k] = self.fail.get(k, 0) + 1
            if len(self.msg) < 60:
                self.msg.append('%s: %s' % (k, msg))
        return ok


def opn(fn):
    if not os.path.exists(fn) and os.path.exists(fn + '.gz'):
        fn = fn + '.gz'
    return gzip.open(fn, 'rt') if fn.endswith('.gz') else open(fn)


def parse(fn):
    cat = {k: [] for k in SIMPLE}
    m1, m3 = [], []
    cur1 = cur3 = None
    for l in opn(fn):
        t = l.split()
        if not t:
            continue
        k = t[0]
        if k in cat:
            cat[k].append(' '.join(t[1:]))
        elif k == 'M1S':
            cur1 = dict(cells=[], soft=[], done=False)
            m1.append(cur1)
        elif k == 'M1':
            cur1['cells'].append((int(t[1]), int(t[2])))
        elif k == 'M2':
            cur1['soft'].append((int(t[1]), int(t[2])))
        elif k == 'M1E':
            cur1['done'] = True
        elif k == 'M3S':
            cur3 = dict(fec=[], dec=[], last=[], done=False)
            m3.append(cur3)
        elif k == 'M3':
            cur3['fec'].append(int(t[1]))
        elif k == 'M4':
            cur3['dec'].append(int(t[1]))
            cur3['last'].append(int(t[2]))
            if int(t[2]):
                cur3['done'] = True
        else:
            raise ValueError('unbekannte Zeile: %s' % l)
    return cat, m1, m3


def stat(fn):
    d = {}
    for l in open(fn):
        if '=' in l:
            k, v = l.strip().split('=', 1)
            d[k] = int(v)
    return d


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return 'Eintrag %d: ist "%s" soll "%s"' % (i, x, y)
    return 'Laenge ist %d soll %d' % (len(a), len(b))


def pk_key(words):
    w0, w1 = words[0], words[1]
    return ((w1 >> 16) & 0xFFFF, (w1 >> 13) & 7, (w0 >> 20) & 0xF, (w1 >> 11) & 3)


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def payload(w):
    n = w[0] & 0xFFF
    pay = []
    for v in w[4:]:
        pay += [(v >> (8 * j)) & 0xFF for j in range(4)]
    return pay[:n]


def main(argv):
    if len(argv) < 5:
        sys.stderr.write(__doc__)
        return 2
    pre, f_out, f_stat, f_res = argv[1:5]
    R = Res()
    info = json.load(opn(pre + '.json'))
    exp, _, _ = parse(pre + '.exp')
    try:
        got, m1, m3 = parse(f_out)
        st = stat(f_stat)
    except (OSError, ValueError, KeyError, IndexError) as e:
        R.test('LAUF', False, 'Ausgabe nicht lesbar: %s' % e)
        json.dump(dict(cnt=R.cnt, fail=R.fail, msg=R.msg, val=R.val, digest='', nfail=1), open(f_res, 'w'))
        return 1
    R.test('LAUF', st.get('DONE') == 1, 'Lauf nicht regulaer beendet')
    R.test('LAUF', st.get('SAMPLES') == info['nsmp'], 'eingespeist %s statt %d' % (st.get('SAMPLES'), info['nsmp']))
    R.test('LAUF', st.get('ALIGN_ERR', 1) == 0, 'Einspeisung nicht deckungsgleich mit t_abs')
    chans = info['chans']
    meta = info['meta']

    # ------------------------------------------------------------ Ebene B: Kategorien exakt
    names = dict(E='Sync-Auswertungen RA-Suche (f0)', N='Suchstarts (RA-Fenster)', A='Akquisitionen',
                 Q='rach_timing', R='Kanalschaetzung R (f1)', I='Kontext-0-Anlage', Y='Symbolfolge (Kontext, Resets)',
                 C='Zellen (f2)', H='NCO-Zustand (f3)', S='Kontext p0/p1/g0/g1/dtheta/corr (f3)',
                 B='Backend-Auftraege', F='CFO/Endemarke', K='CTX_CMD der MAC', V='ctx_valid')
    for k, nm in names.items():
        R.test('K_zwischen', got[k] == exp[k], '%s: %s' % (nm, first_diff(got[k], exp[k])))
    R.val['n_E'] = len(got['E'])
    R.val['n_sym'] = len(got['Y'])
    R.val['n_acq'] = len(got['A'])
    R.val['n_user_sym'] = sum(1 for y in got['Y'] if y.split()[3] != '0')

    # ------------------------------------------------------------ Demapper/Dekoder, Pakete (m1...m5)
    done1 = [s for s in m1 if s['done']]
    R.test('K_zwischen', len(done1) == len(chans), 'Demapper-Laeufe %d statt %d' % (len(done1), len(chans)))
    for s, c in zip(done1, chans):
        R.test('K_zwischen', s['cells'] == [tuple(x) for x in c['cells']],
               'm1 Kanal %d (%s): Zellen verschieden' % (c['idx'], c['kind']))
        R.test('K_zwischen', s['soft'] == list(enumerate(c['llr'])),
               'm2 Kanal %d (%s): Softbits verschieden' % (c['idx'], c['kind']))
    pks = [[int(w, 16) for w in p.split()] for p in got['P']]
    expk = {}
    for c in chans:
        expk[pk_key(c['words'])] = c
    R.test('K_zwischen', len(expk) == len(chans), 'Paketschluessel nicht eindeutig')
    R.test('K_zwischen', len(pks) == len(chans), 'Pakete %d statt %d' % (len(pks), len(chans)))
    done3 = [s for s in m3 if s['done']]
    R.test('K_zwischen', len(done3) == len(pks), 'Dekoder-Laeufe %d, Pakete %d' % (len(done3), len(pks)))
    seen = set()
    got_by_idx = {}
    dec_by_idx = {}
    for i, w in enumerate(pks):
        k = pk_key(w)
        c = expk.get(k)
        if c is None or k in seen:
            R.test('K_zwischen', False, 'Paket %d mit unerwartetem Schluessel %s' % (i, k))
            continue
        seen.add(k)
        got_by_idx[c['idx']] = w
        R.test('K_zwischen', w == c['words'], 'm5/Paket Kanal %d (%s): %s statt %s' % (
            c['idx'], c['kind'], ' '.join('%08x' % x for x in w[:5]), ' '.join('%08x' % x for x in c['words'][:5])))
        if i < len(done3):
            s = done3[i]
            dec_by_idx[c['idx']] = s['dec']
            R.test('K_zwischen', s['fec'] == c['fecin'], 'm3 Kanal %d: Dekodereingang verschieden' % c['idx'])
            R.test('K_zwischen', s['dec'] == c['dec'], 'm4 Kanal %d: Dekoderbytes verschieden' % c['idx'])

    # ------------------------------------------------------------ Budget, Raster, RA-Fenster
    for k in ('JOB_NOT_OK', 'ACQ_LATE', 'SYM_LATE', 'CELL_OVF', 'FIFO_ERR', 'DEC_LATE', 'FFT_OVF', 'WIN_ERR',
              'X_BUSY', 'ERR_JOB', 'ERR_SHORT', 'ERR_LEN', 'ERR_BUDGET'):
        R.test('K_budget', st.get(k, 1) == 0, '%s = %s' % (k, st.get(k)))
    R.test('K_raster', st.get('TB_MIS', 1) == 0, 'gebundener Kontext nicht im BS-Symbolraster: %s von %s' % (
        st.get('TB_MIS'), st.get('TB_CHK')))
    R.test('K_raster', st.get('TB_CHK', -1) == R.val['n_user_sym'], 'Rasterpruefungen %s, Nutzersymbole %d' % (
        st.get('TB_CHK'), R.val['n_user_sym']))
    R.test('K_rawin', st.get('RA_USER', 1) == 0, 'Nutzersymbole im RA-Fenster: %s' % st.get('RA_USER'))
    R.test('K_rawin', info['ra_user_syms'] == 0, 'Model: Nutzersymbole im RA-Fenster')
    R.test('LAUF', st.get('EPOCH_STB', 1) == 0, 'BS darf keinen Epochenbefehl geben')
    nra = sum(1 for c in chans if c['kind'] == 'rach')
    R.test('K_zaehler', st.get('RACH_EV') == nra and st.get('CNT_RACH') == nra, 'RACH-Ereignisse %s/%s statt %d' % (
        st.get('RACH_EV'), st.get('CNT_RACH'), nra))
    R.test('K_zaehler', st.get('CNT_SYNC') == len(info['acqs']), 'CNT_SYNC %s statt %d' % (
        st.get('CNT_SYNC'), len(info['acqs'])))
    for k in ('MAX_ACQ_LAG', 'MAX_SYM_LAG', 'MAX_EQ_CLK', 'MAX_CHEST_CLK', 'MAX_DEC_LAG', 'MAX_SYM_CLK',
              'MAX_LD_WAIT', 'MAX_FIFO', 'CYCLES', 'SYMBOLS', 'PACKETS', 'MODE', 'BINDS', 'CMD_SUPPRESSED',
              'CTX_VALID_END'):
        R.val[k] = st.get(k)

    # ------------------------------------------------------------ Ebene A / Kriterien je Fall
    racks = [w for w in pks if ((w[0] >> 20) & 0xF) == 6]
    R.val['rach'] = [[s16(w[3] >> 16), (w[0] >> 12) & 1, ''.join('%02x' % b for b in payload(w))] for w in racks]
    R.val['acq_rt'] = [int(q) for q in got['Q']]
    kind = meta['kind']
    if kind == 'set':
        ebene_a_loop(R, meta['src'], info, chans, got, pks, got_by_idx, dec_by_idx)
    else:
        ebene_a_synth(R, info, chans, got, pks, got_by_idx)

    h = hashlib.sha256()
    for k in SIMPLE:
        if k == 'P':
            for w in sorted(got['P']):
                h.update((k + w + '\n').encode())
        else:
            for x in got[k]:
                h.update((k + x + '\n').encode())
    for s in done1:
        h.update(repr((s['cells'], s['soft'])).encode())
    for s in sorted(done3, key=lambda s: repr(s)):
        h.update(repr((s['fec'], s['dec'])).encode())
    nfail = sum(v for k, v in R.fail.items())
    res = dict(cnt=R.cnt, fail=R.fail, msg=R.msg, val=R.val, digest=h.hexdigest(), nfail=nfail)
    json.dump(res, open(f_res, 'w'), indent=1)
    print('ap28_check %s: %d Pruefungen, %d fehlgeschlagen%s' % (
        os.path.basename(pre), sum(R.cnt.values()), nfail, ('; ' + R.msg[0]) if R.msg else ''))
    return 0 if nfail == 0 else 1


def ebene_a_loop(R, setdir, info, chans, got, pks, got_by_idx, dec_by_idx):
    """loop-Satz: RACH wie events.txt, Association Request 07 00 e6, UL-Kanaele bytegleich b4."""
    ev = None
    for l in open(os.path.join(setdir, 'events.txt')):
        m = re.match(r'sf=(\d+) sym=(\d+) BS RACH preamble detected: rach_timing=(-?\d+)', l)
        if m:
            ev = tuple(int(x) for x in m.groups())
    b4 = {}
    for h, d in vecio.read_records(os.path.join(setdir, 'b4_bs_dec_bytes.txt'), vecio.HEXB):
        b4[(int(h['sf']), int(h['sym']))] = d
    R.test('K_rach_ev', ev is not None and len(got['A']) == 1, 'Akquisitionen %d, events.txt %s' % (len(got['A']), ev))
    if ev is not None and got['A']:
        s = int(got['A'][0].split()[0])
        blk = s // SYMLEN
        at = (blk // 64, blk % 64)
        racks = [w for w in pks if ((w[0] >> 20) & 0xF) == 6]
        rt = s16(racks[0][3] >> 16) if racks else None
        R.val['rach_at'] = [at[0], at[1], rt]
        R.val['rach_ref'] = list(ev)
        R.test('K_rach_ev', at == ev[:2] and rt == ev[2] and int(got['Q'][0]) == ev[2],
               'RACH erkannt bei %s timing %s, events.txt %s' % (at, rt, ev))
        R.test('K_assoc', len(racks) == 1 and payload(racks[0]) == [0x07, 0x00, 0xE6] and (racks[0][0] >> 12) & 1,
               'Association Request %s' % (payload(racks[0]) if racks else None))
    nul = 0
    nok = 0
    for c in chans:
        w = got_by_idx.get(c['idx'])
        key = (c['hsf'], c['hsym'])
        ref = b4.get(key)
        dec = dec_by_idx.get(c['idx'])
        if c['kind'] == 'rach':
            R.test('K_assoc', ref is not None and dec == ref, 'RACH-Dekoderbytes != b4 bei %s' % (key,))
            continue
        nul += 1
        ok = w is not None and ref is not None and dec == ref and ((w[0] >> 12) & 1) == 1
        nok += int(ok)
        R.test('K_ul_b4', ok, 'UL-Kanal %d (%s, %s): Bytes/CRC != b4' % (c['idx'], c['kind'], key))
    nb4 = len(b4) - 1
    R.val['ul_b4'] = [nok, nul, nb4]
    R.val['d1_checked'] = info['meta'].get('d1_checked')
    R.test('K_ul_b4', nul == nb4 and nok == nb4, 'UL-Kanaele %d/%d bytegleich, b4 hat %d' % (nok, nul, nb4))


def ebene_a_synth(R, info, chans, got, pks, got_by_idx):
    """C-/Model-TX: empfangene Kanaele = gesendete Bytes mit richtiger CRC; Fallkriterien."""
    meta = info['meta']
    kind = meta['kind']
    compat = info['compat']
    txb = {}
    for t in meta['tx_chan']:
        txb[(t['frame'], t['sf'], t['kind'], t['slot'])] = t
    racks = [w for w in pks if ((w[0] >> 20) & 0xF) == 6]
    for c in chans:
        w = got_by_idx.get(c['idx'])
        if w is None:
            continue
        t = txb.get((c['frame'], c['sf'], c['kind'], c['slot']))
        ok = t is not None and payload(w) == t['bytes'] and ((w[0] >> 12) & 1) == 1 and \
            (c['kind'] == 'rach' or ((w[0] >> 16) & 0xF) == t['user'])
        R.test('K_bytes', ok, 'Kanal %d (%s f%d sf%d slot %d): Bytes/CRC/Nutzer != gesendet' % (
            c['idx'], c['kind'], c['frame'], c['sf'], c['slot']))
    acq_rt = [int(q) for q in got['Q']]
    vls = [int(v) for v in got['V']]
    if kind in ('ra', 'rad', 'neg'):
        D = meta['D']
        R.test('K_delay', acq_rt == [D], 'rach_timing der Akquisition %s, Verzoegerung %d' % (acq_rt, D))
        k68 = D > 0 and D % 68 == 0
        expect_rach = D < 681 and not (compat and k68)
        if expect_rach:
            ok = len(racks) == 1 and s16(racks[0][3] >> 16) == D and payload(racks[0]) == [0x07, 0x00, 0xE6] \
                and (racks[0][0] >> 12) & 1
            R.test('K_delay', ok, 'RA-Paket fehlt oder timing/Bytes falsch: %s' % [
                (s16(w[3] >> 16), payload(w)) for w in racks])
        else:
            R.test('K_delay', not racks and not any(y.split()[3] == '0' for y in got['Y']),
                   'RA-Symbol haette verworfen werden muessen (D %d, compat %d)' % (D, compat))
        bound = expect_rach and D >= 0
        R.test('K_bind', (any(v & 4 for v in vls)) == bound, 'Bindung an Nutzer 2: %s, erwartet %s (V %s)' % (
            any(v & 4 for v in vls), bound, vls))
        if D < 0:
            nk = 1 if info['blind'] else 0
            R.test('K_neg', len(got['K']) == nk and (nk == 0 or int(st_or(got, 'K', 0)) == 18)
                   and not any(v & 4 for v in vls), 'zu fruehes UE: CTX_CMD %s, ctx_valid %s' % (got['K'], vls))
            R.test('K_neg', not [w for w in pks if ((w[0] >> 20) & 0xF) in (4, 5)],
                   'zu fruehes UE: UL-Kanaele empfangen')
        if kind == 'rad' and bound:
            nul = sum(1 for w in pks if ((w[0] >> 20) & 0xF) in (4, 5) and ((w[0] >> 12) & 1))
            R.test('K_bind', nul == 2, 'nach der Bindung %d von 2 UL-Kanaelen richtig' % nul)
    elif kind == 'beyond':
        R.test('K_beyond', acq_rt == [700, 3, 690], 'Akquisitionen %s statt [700, 3, 690]' % acq_rt)
        R.test('K_beyond', len(racks) == 1 and ((racks[0][1] >> 16) & 0xFFFF) == 1 and s16(racks[0][3] >> 16) == 3,
               'RA-Pakete %s (soll: nur Frame 1, timing 3)' % [(((w[1] >> 16) & 0xFFFF), s16(w[3] >> 16)) for w in racks])
        ns = [int(n.split()[0]) for n in got['N']]
        acqs = [int(a.split()[0]) for a in got['A']]
        R.test('K_beyond', len(ns) >= 3 and len(acqs) == 3 and ns[0] < acqs[0] < ns[1] < acqs[1] < ns[2] < acqs[2],
               'Suchkontext nicht am naechsten Fensterbeginn neu gestartet: N %s A %s' % (ns, acqs))
        R.test('K_beyond', sum(1 for y in got['Y'] if y.split()[3] == '0') == 1, 'RA-Symbole %d statt 1' % sum(
            1 for y in got['Y'] if y.split()[3] == '0'))
        nul = sum(1 for w in pks if ((w[0] >> 20) & 0xF) in (4, 5) and ((w[0] >> 12) & 1))
        R.test('K_beyond', nul == 3, 'UL-Kanaele des gebundenen Nutzers (Frame 1 sf 2, Frame 2 sf 1 nach spaeter '
               'Akquisition): %d von 3' % nul)
    elif kind == 'two':
        R.test('K_two', acq_rt == [2, 7] and len(racks) == 2, 'Akquisitionen %s, RA-Pakete %d' % (acq_rt, len(racks)))
        R.test('K_two', [payload(w)[0] for w in racks] == [5, 9], 'rachuserid %s' % [payload(w) for w in racks])
        R.test('K_two', vls and (vls[-1] & 0xC) == 0xC, 'Nutzer 2 und 3 nicht gebunden: %s' % vls)
        ul = {}
        for w in pks:
            if ((w[0] >> 20) & 0xF) == 4 and ((w[0] >> 12) & 1):
                ul[(((w[1] >> 16) & 0xFFFF), (w[1] >> 13) & 7, (w[1] >> 11) & 3)] = (w[0] >> 16) & 0xF
        adj = 0
        for (f, sf, s), u in ul.items():
            v = ul.get((f, sf, s + 1))
            if v is not None and v != u:
                adj += 1
        R.val['adjacent_pairs'] = adj
        R.test('K_two', adj >= 4, 'benachbarte Slots verschiedener Nutzer richtig: %d' % adj)
        R.test('K_two', (2, 0, 3) not in ul, 'Slot 3 im RA-Fenster wurde empfangen')
        nexp = sum(1 for t in meta['tx_chan'] if t['kind'] != 'rach' and not t.get('ra_window'))
        nrx = sum(1 for w in pks if ((w[0] >> 20) & 0xF) in (4, 5) and ((w[0] >> 12) & 1))
        R.val['two_ul'] = [nrx, nexp]
        R.test('K_two', nrx == nexp, 'UL-Kanaele %d von %d richtig' % (nrx, nexp))
    elif kind == 'ulmix':
        nexp = sum(1 for t in meta['tx_chan'] if t['kind'] != 'rach')
        nrx = sum(1 for w in pks if ((w[0] >> 20) & 0xF) in (4, 5) and ((w[0] >> 12) & 1))
        R.val['ulmix_ul'] = [nrx, nexp]
        R.test('K_ulmix', nrx == nexp and len(racks) == 1 and payload(racks[0]) == [0x07, 0x00, 0xE6],
               'ul_mix: %d von %d UL-Kanaelen, RA %s' % (nrx, nexp, [payload(w) for w in racks]))


def st_or(got, k, i):
    return got[k][i] if len(got[k]) > i else -1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
