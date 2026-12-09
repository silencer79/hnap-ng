#!/usr/bin/env python3
"""
ap27_check.py - AP-27: Auswertung eines Laufs von tb_ap27.v gegen die Erwartung aus ap27_gen.py.

Dateien duerfen gzip-komprimiert sein (<name>.gz).
Aufruf:  ap27_check.py <praefix-erwartung> <tb-out> <tb-stat> <ergebnis.json> [--set <vektorsatz>] [--noisy]
  <praefix-erwartung>.exp / .json  von ap27_gen.py (Golden-Model, Ebene B)
  --set <dir>   zusaetzlich Ebene A gegen die C-Vektoren des Satzes (r4, r5, s0, s1, dl_assign)
  --noisy       Kanal-Satz: die Ebene-A-Pruefungen sind nur informativ (Praefix i_); dort gilt die PER
Exit-Code 0 nur, wenn alle Pruefungen des Laufs bestanden sind. Das Ergebnis (Zaehler je Kriterium,
Messwerte, Fehlermeldungen, Pruefsumme je Kategorie fuer den Rastervergleich) steht in <ergebnis.json>.
"""
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model', 'hnap_fxp'))
import vecio  # noqa: E402

SIMPLE = 'E N A T R I Y C H S B F P D Z G L W'.split()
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
    """Datei oder deren .gz-Fassung lesen."""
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


def main(argv):
    if len(argv) < 5:
        sys.stderr.write(__doc__)
        return 2
    pre, f_out, f_stat, f_res = argv[1:5]
    setdir = argv[argv.index('--set') + 1] if '--set' in argv else None
    noisy = '--noisy' in argv           # Kanal-Saetze: Ebene A nur informativ (Kriterium dort: PER)
    R = Res()
    info = json.load(opn(pre + '.json'))
    exp, _, _ = parse(pre + '.exp')
    try:
        got, m1, m3 = parse(f_out)
        st = stat(f_stat)
    except (OSError, ValueError, KeyError, IndexError) as e:
        R.test('LAUF', False, 'Ausgabe nicht lesbar: %s' % e)
        json.dump(dict(cnt=R.cnt, fail=R.fail, msg=R.msg, val=R.val, digest=''), open(f_res, 'w'))
        return 1
    R.test('LAUF', st.get('DONE') == 1, 'Lauf nicht regulaer beendet')
    R.test('LAUF', st.get('SAMPLES') == info['nsmp'], 'eingespeist %s statt %d' % (st.get('SAMPLES'), info['nsmp']))
    chans = info['chans']

    # ------------------------------------------------------------ Ebene B: Kategorien exakt
    names = dict(E='Sync-Auswertungen (f0)', N='Suchstarts', A='Akquisitionen', T='Epochenbefehle',
                 R='Kanalschaetzung R (f1)', I='Kontext-Anlage', Y='Symbolfolge', C='Zellen (f2)',
                 H='NCO-Zustand (f3)', S='Kontext p0/p1/g0/g1/dtheta/corr (f3)', B='Backend-Auftraege',
                 F='CFO/Endemarke', D='DLCTRL-Register', Z='Sync-Info-Register', G='SYNC_GAIN', L='SYNC_LOSS')
    for k, nm in names.items():
        crit = 'K_sync_loss' if k in ('G', 'L') else ('K_zwischen' if k not in ('D', 'Z') else 'K_dlctrl')
        R.test(crit, got[k] == exp[k], '%s: %s' % (nm, first_diff(got[k], exp[k])))
    R.val['n_E'] = len(got['E'])
    R.val['n_sym'] = len(got['Y'])
    R.val['n_acq'] = len(got['A'])

    # ------------------------------------------------------------ Demapper-Laeufe (m1, m2)
    done1 = [s for s in m1 if s['done']]
    open1 = [s for s in m1 if not s['done']]
    R.test('K_zwischen', len(open1) <= 1 and (not open1 or m1[-1] is open1[0]),
           'unvollstaendige Demapper-Laeufe: %d' % len(open1))
    R.test('K_zwischen', len(done1) == len(chans), 'Demapper-Laeufe %d statt %d' % (len(done1), len(chans)))
    for s, c in zip(done1, chans):
        cells = [tuple(x) for x in c['cells']]
        R.test('K_zwischen', s['cells'] == cells, 'm1 Kanal %d (%s sf %d): Zellen verschieden' % (
            c['idx'], c['kind'], c['sf_abs']))
        R.test('K_zwischen', s['soft'] == list(enumerate(c['llr'])), 'm2 Kanal %d (%s sf %d): Softbits verschieden' % (
            c['idx'], c['kind'], c['sf_abs']))

    # ------------------------------------------------------------ Pakete, Dekoder-Laeufe (m3, m4, m5)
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
    order = []
    for i, w in enumerate(pks):
        k = pk_key(w)
        c = expk.get(k)
        if c is None or k in seen:
            R.test('K_zwischen', False, 'Paket %d mit unerwartetem Schluessel %s' % (i, k))
            continue
        seen.add(k)
        order.append(c['idx'])
        got_by_idx[c['idx']] = w
        R.test('K_zwischen', w == c['words'], 'm5/Paket Kanal %d (%s sf %d): %s statt %s' % (
            c['idx'], c['kind'], c['sf_abs'], ' '.join('%08x' % x for x in w[:5]),
            ' '.join('%08x' % x for x in c['words'][:5])))
        if i < len(done3):
            s = done3[i]
            R.test('K_zwischen', s['fec'] == c['fecin'], 'm3 Kanal %d: Dekodereingang verschieden' % c['idx'])
            R.test('K_zwischen', s['dec'] == c['dec'], 'm4 Kanal %d: Dekoderbytes verschieden' % c['idx'])
            R.test('K_zwischen', s['last'] == [0] * (len(s['last']) - 1) + [1], 'm4 Kanal %d: last' % c['idx'])
    R.val['pk_order_eq_chan_order'] = int(order == sorted(order))

    # ------------------------------------------------------------ Zeitbasis / resync_arm / Budget
    starts = [int(x.split()[0]) for x in got['N'] if x.split()[1] == '1']
    arms = set(int(x) for x in got['W'])
    for s0 in starts:
        R.test('K_resync', s0 in arms, 'Re-Sync-Start %d ohne resync_arm der Zeitbasis an derselben Stelle' % s0)
    R.test('K_resync', st.get('RESYNC_SYM', 1) == 0, 'Symbolverarbeitung zwischen resync_arm und Akquisition: %s'
           % st.get('RESYNC_SYM'))
    R.test('K_resync', st.get('RESYNC_DLC', 1) == 0, 'DLCTRL-Interrupt zwischen resync_arm und Akquisition: %s'
           % st.get('RESYNC_DLC'))
    R.test('K_epoch', st.get('TB_MIS', 1) == 0 and st.get('TB_CHK', 0) == len(got['Y']),
           'RX-Zeitbasis am Fensterende != (sf, sym, 67): %s von %s' % (st.get('TB_MIS'), st.get('TB_CHK')))
    R.test('K_epoch', st.get('EPOCH_ERR', 1) == 0, 'epoch_err %s' % st.get('EPOCH_ERR'))
    R.test('K_epoch', all(int(t) == int(a.split()[0]) + 1 for t, a in zip(got['T'], got['A']))
           and len(got['T']) == len(got['A']), 'Epoche != Akzeptanzindex + 1')
    R.test('LAUF', st.get('ALIGN_ERR', 1) == 0, 'Einspeisung nicht deckungsgleich mit t_abs')
    for k in ('JOB_NOT_OK', 'ACQ_LATE', 'SYM_LATE', 'CELL_OVF', 'DLC_WAIT', 'DEC_LATE', 'FFT_OVF', 'WIN_ERR',
              'X_BUSY', 'ERR_JOB', 'ERR_SHORT', 'ERR_LEN', 'ERR_BUDGET'):
        R.test('K_budget', st.get(k, 1) == 0, '%s = %s' % (k, st.get(k)))
    for k in ('MAX_ACQ_LAG', 'MAX_SYM_LAG', 'MAX_EQ_CLK', 'MAX_CHEST_CLK', 'MAX_DEC_LAG', 'MAX_SYM_CLK',
              'MAX_LD_WAIT', 'CYCLES', 'SYMBOLS', 'PACKETS', 'GAIN', 'LOSS', 'ARM', 'MODE'):
        R.val[k] = st.get(k)

    # ------------------------------------------------------------ Ebene A gegen die C-Vektoren
    if setdir is not None:
        ebene_a(R, setdir, info, chans, got_by_idx, done3, pks, got, 'i_' if noisy else '')

    # Pruefsumme je Kategorie (Rastervergleich: identische Ausgaben)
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
    nfail = sum(v for k, v in R.fail.items() if not k.startswith('i_'))
    res = dict(cnt=R.cnt, fail=R.fail, msg=R.msg, val=R.val, digest=h.hexdigest(), nfail=nfail)
    json.dump(res, open(f_res, 'w'), indent=1)
    print('ap27_check %s: %d Pruefungen, %d fehlgeschlagen%s' % (
        os.path.basename(pre), sum(R.cnt.values()), nfail, ('; ' + R.msg[0]) if R.msg else ''))
    return 0 if nfail == 0 else 1


def ebene_a(R, setdir, info, chans, got_by_idx, done3, pks, got, pf):
    """C-TX -> HDL-RX: Slots CRC-richtig und bytegleich; Sync-Lage; DLCTRL, Sync-Info, Broadcast."""
    s1 = {}
    for h, d in vecio.read_records(os.path.join(setdir, 's1_fecin_bytes.txt'), vecio.HEXB):
        if h.get('kind') == 'dlslot':
            s1[(int(h['sf']), int(h['slot']))] = d
    s0 = {}
    fn = os.path.join(setdir, 's0_prescramble_bytes.txt')
    if os.path.exists(fn):
        for h, d in vecio.read_records(fn, vecio.HEXB):
            s0[(int(h['sf']), h['kind'])] = d
    r4 = {}
    for h, d in vecio.read_records(os.path.join(setdir, 'r4_dec_bytes.txt'), vecio.HEXB):
        r4[(int(h['fed_sf']), int(h['fed_sym']))] = d
    r5 = []
    sync_lines = []
    for l in open(os.path.join(setdir, 'r5_result.txt')):
        t = dict(x.split('=', 1) for x in l.split() if '=' in x)
        if l.startswith('sync acquired'):
            sync_lines.append(t)
        elif 'slot' in t and 'crc_ok' in t:
            r5.append(dict(sf=int(t['sf']), slot=int(t['slot']), brcst=int(t['brcst']), crc=int(t['crc_ok']),
                           match=int(t.get('payload_match', 0))))
    asg = {}
    fn = os.path.join(setdir, 'dl_assign.txt')
    if os.path.exists(fn):
        asg = vecio.load_dl_assign(fn)
    # Kanaele des Laufs mit Paket (Reihenfolge der Kanaele)
    seg_of = {}
    for i, w in enumerate(pks):
        k = pk_key(w)
        for c in chans:
            if pk_key(c['words']) == k:
                seg_of[c['idx']] = done3[i] if i < len(done3) else None
    slots_ok = slots_bad = 0
    per = dict(sent=0, ok_hdl=0, ok_model=0, ok_c=0)
    hdl_slot = {}
    for c in chans:
        w = got_by_idx.get(c['idx'])
        if w is None:
            continue
        n = w[0] & 0xFFF
        pay = []
        for v in w[4:]:
            pay += [(v >> (8 * j)) & 0xFF for j in range(4)]
        pay = pay[:n]
        crc = (w[0] >> 12) & 1
        seg = seg_of.get(c['idx'])
        dec = seg['dec'] if seg else None
        key = tuple(c['key'])
        if key in r4:
            R.test(pf + 'K_bytes_r4', dec == r4[key], 'Kanal %d (%s, fed %s): Dekoderbytes != r4' % (c['idx'], c['kind'], key))
        if c['kind'] == 'dlslot':
            ref = s1.get((c['sf_abs'], c['slot']))
            ok = crc == 1 and ref is not None and pay == ref
            hdl_slot[(c['sf_abs'], c['slot'])] = dict(ok=ok, crc=crc, brc=c['typ'] == 1, mcs=c['mcs'])
            if c['typ'] == 1:
                R.test(pf + 'K_dlctrl', c['mcs'] == 0 and ((w[0] >> 13) & 7) == 0 and ok,
                       'Broadcast-Slot sf %d slot %d: MCS/CRC/Bytes' % (c['sf_abs'], c['slot']))
                R.val.setdefault('broadcast', []).append([c['sf_abs'], c['slot'], int(ok)])
        elif c['kind'] == 'dlctrl':
            ref = s0.get((c['sf_abs'], 'dlctrl'))
            if ref is not None:
                R.test(pf + 'K_dlctrl', pay == ref and crc == 1, 'DLCTRL sf %d: Klartext != s0' % c['sf_abs'])
            a = asg.get(c['sf_abs'])
            if a is not None:
                dl = [1 if u == 2 else 2 if u == 1 else 0 for u in a['dd']]
                ul = [1 if u == 2 else 0 for u in a['ud']]
                uc = [1 if u == 2 else 0 for u in a['uc']]
                R.test(pf + 'K_dlctrl', c['assign'] == [dl, ul, uc], 'DLCTRL sf %d: Zuweisung %s statt dl_assign %s' % (
                    c['sf_abs'], c['assign'], [dl, ul, uc]))
        elif c['kind'] == 'syncinfo':
            ref = s0.get((c['sf_abs'], 'syncinfo'))
            R.test(pf + 'K_dlctrl', pay == [0x80, 0x80, 0x6C] and crc == 1 and (ref is None or ref == pay),
                   'Sync-Info sf %d: %s' % (c['sf_abs'], pay))
    # Register UE_SYNCINFO: Gains 0x80/0x80, crc_ok
    for z in got['Z']:
        v = int(z)
        R.test(pf + 'K_dlctrl', (v & 0x1FFFF) == 0x18080, 'UE_SYNCINFO %08x' % v)
    # gesendete Slots nach Subframe 0 (s1) und Ergebnis der C-Referenz (r5)
    c_ok = set((r['sf'], r['slot']) for r in r5 if r['crc'] == 1 and r['match'] == 1)
    for k in sorted(x for x in s1 if x[0] >= 1):
        hs = hdl_slot.get(k)
        per['sent'] += 1
        per['ok_c'] += int(k in c_ok)
        if hs is not None and hs['ok']:
            per['ok_hdl'] += 1
            slots_ok += 1
        else:
            slots_bad += 1
        ch = [c for c in chans if c['kind'] == 'dlslot' and (c['sf_abs'], c['slot']) == k]
        if ch and ch[0]['crc_ok'] == 1 and ch[0]['plain'] == s1.get(k):
            per['ok_model'] += 1
    R.val['slots_sent'] = per['sent']
    R.val['slots_ok'] = slots_ok
    R.val['per'] = per
    R.val['c_ok'] = per['ok_c']
    if info['src']['kind'] == 'set' and per['ok_c'] == per['sent']:
        # fehlerfreie C-Referenz: HDL muss alle Slots CRC-richtig und bytegleich liefern
        R.test(pf + 'K_bytes', slots_ok == per['sent'] and per['sent'] > 0, '%d von %d Slots richtig' % (
            slots_ok, per['sent']))
    # Sync-Lage wie r5 ("sync acquired while feeding sf=.. sym=.. rx_offset=..", je Akquisition)
    if sync_lines:
        R.test(pf + 'K_sync_idx', len(sync_lines) == len(got['A']), '%d Akquisitionen, C: %d' % (len(got['A']),
                                                                                         len(sync_lines)))
        at = []
        for a, sl in zip(got['A'], sync_lines):
            s = int(a.split()[0])
            blk = s // SYMLEN
            off = s + 1 - blk * SYMLEN
            at.append([blk // 64, blk % 64, off])
            R.test(pf + 'K_sync_idx', (blk // 64, blk % 64, off) == (int(sl['sf']), int(sl['sym']), int(sl['rx_offset'])),
                   'Akquisition bei sf %d sym %d rx_offset %d, C: %s' % (blk // 64, blk % 64, off, sl))
        R.val['sync_at'] = at

if __name__ == '__main__':
    sys.exit(main(sys.argv))
