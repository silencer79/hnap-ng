#!/usr/bin/env python3
"""
ap23_check.py - Auswertung eines Laufs von tb_ap23 (AP-23) gegen die Sollwerte aus ap23_prep.py.

Die Protokolldatei enthaelt nur, was an den Ports von hnap_rx_backend und hnap_rxq erschienen ist;
die Sollwerte kommen aus den C-Vektoren (Ebene A), dem Golden-Model (Ebene B) bzw. der Konstruktion
(ap23_prep.py). Hier wird nichts nachgerechnet, ausser dem Packen des Paketformats ARCH §8.3 aus
den Sollfeldern (die PL-Seite dieses Formats steht allein in hnap_rxq_pack.v) und der Regel
"Gains bleiben bei CRC-Fehler stehen" (phy_ue.c:341-346) fuer UE_SYNCINFO.

check_run(suite, logfile, mode) -> dict mit Zaehlern je Kriterium, Fehlerliste, Inhaltsdigest.
"""
import hashlib
import json
import sys

SYMBOL_CPS_MIN = 68 * 128          # Takte je Symbol bei 128 Takten je Abtastwert
DATA_TYPES = (0, 1, 4)
CNT_BASE = {0: 0, 1: 0, 4: 0, 3: 1, 5: 1, 2: 2, 6: 3}


def parse_log(fn):
    L = dict(K=[], J=[], M=[], C=[], S=[], H=[], E=[], F=[], B=[], D=[], I=[], N=[], Q=[], X=[], Y=[], R=[],
             Z=None, seq=[])
    with open(fn) as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            k = t[0]
            if k == 'Z':
                L['Z'] = dict(x.split('=', 1) for x in t[2:] if '=' in x)
                L['Z']['status'] = t[1]
                continue
            L['seq'].append((k, t[1:]))
    return L


def packets_from_words(words):
    """RXQ-Worte -> Pakete (Liste von Wortlisten). Fehlerhafte Rahmung -> Ausnahme."""
    pk = []
    i = 0
    while i < len(words):
        w0 = words[i]
        if (w0 >> 24) != 0xA5:
            raise ValueError('Wort %d: kein Paketanfang (%08x)' % (i, w0))
        ln = w0 & 0xFFF
        n = 4 + (ln + 3) // 4
        if i + n > len(words):
            raise ValueError('Paket ab Wort %d unvollstaendig' % i)
        pk.append(words[i:i + n])
        i += n
    return pk


def expect_words(ch, payload):
    """Paket nach ARCH §8.3 aus den Sollfeldern."""
    n = len(payload)
    flags = ((1 if ch.get('short') else 0) << 6) | ch['flags']
    w0 = 0xA5 << 24 | (ch['type'] & 15) << 20 | (ch['userid'] & 15) << 16 | (ch['hdr_mcs'] & 7) << 13 | \
        (1 if ch['crc_ok'] else 0) << 12 | (n & 0xFFF)
    w1 = (ch['id'] & 0xFFFF) << 16 | ch['sf3'] << 13 | ch['slot'] << 11 | 0 << 8 | ch['parity'] << 7 | flags
    w = [w0, w1, ch['cfo'] & 0xFFFFFFFF, (ch['timing'] & 0xFFFF) << 16 | (ch['rssi'] & 0xFFFF)]
    for i in range(0, n, 4):
        v = 0
        for j in range(4):
            if i + j < n:
                v |= payload[i + j] << (8 * j)
        w.append(v)
    return w


class Res:
    def __init__(self):
        self.cnt = {}
        self.fail = []
        self.info = {}

    def ok(self, crit, n=1):
        c = self.cnt.setdefault(crit, [0, 0])
        c[0] += n

    def bad(self, crit, msg):
        c = self.cnt.setdefault(crit, [0, 0])
        c[1] += 1
        if len(self.fail) < 200:
            self.fail.append('%s: %s' % (crit, msg))

    def test(self, crit, cond, msg):
        if cond:
            self.ok(crit)
        else:
            self.bad(crit, msg)
        return cond


def check_run(suite, logfn, mode):
    R = Res()
    L = parse_log(logfn)
    Z = L['Z']
    if Z is None or Z.get('status') != 'OK':
        R.bad('LAUF', 'keine Summenzeile Z OK (Simulation abgebrochen?)')
        return dict(cnt=R.cnt, fail=R.fail, info=R.info, digest='')
    raster = mode >= 2
    R.info['cyc'] = int(Z['cyc'])
    R.info['maxlvl'] = int(Z['maxlvl'])
    R.info['maxq'] = int(Z['maxq'])
    R.info['ovl'] = int(Z['ovl'])
    R.test('K5_kollision', int(Z['coll']) == 0, 'Demapper schrieb %s-mal in den gelesenen Bereich' % Z['coll'])
    R.test('K12_xport', int(Z['xerr']) == 0, 'x-Port-Protokollfehler %s' % Z['xerr'])
    R.test('K10_budget', int(Z['ndrop']) == 0, 'RXQ verwarf %s Pakete' % Z['ndrop'])

    chans = suite['chans']
    live = [c for c in chans if not c['drop'] and not c['bad']]
    by_id = {c['id']: c for c in chans}

    # ------------------------------------------------------------ Protokoll zerlegen
    dm_segs = []            # je Demapper-Auftrag: dict(C, S, H, t0, t1)
    dec_segs = []           # je Dekoderauftrag (eigener Bereich): dict(F, B, sel, t0, t1)
    pk_done_t = []
    end_t = []              # Annahme der Endemarken (tag 2), Eingangsreihenfolge
    ch_ready_t = []
    xsegs = []
    cur_dm = None
    cur_dec = None
    cur_x = None
    words = []
    errs = [0, 0, 0, 0, 0]
    for k, a in L['seq']:
        if k == 'E':
            cyc, ev, sel = int(a[0]), int(a[1], 16), int(a[4])
            if ev & 1:
                cur_dm = dict(C=[], S=[], H=[], t0=cyc, t1=None)
                dm_segs.append(cur_dm)
            if ev & 2 and cur_dm is not None:
                cur_dm['t1'] = cyc
            if ev & 4:
                ch_ready_t.append(cyc)
            if ev & 8:
                cur_dec = dict(F=[], B=[], sel=sel, t0=cyc, t1=None)
                dec_segs.append(cur_dec)
            if ev & 16 and cur_dec is not None:
                cur_dec['t1'] = cyc
            if ev & 32:
                pk_done_t.append(cyc)
        elif k == 'C':
            cur_dm['C'].append([int(a[0], 16), int(a[1], 16)])
        elif k == 'S':
            cur_dm['S'].append((int(a[0]), int(a[1], 16), int(a[2], 16)))
        elif k == 'H':
            cur_dm['H'].append(int(a[0], 16))
        elif k == 'F':
            cur_dec['F'].append(int(a[0], 16))
        elif k == 'B':
            cur_dec['B'].append((int(a[0], 16), int(a[1])))
        elif k == 'Q':
            words.append(int(a[0], 16))
        elif k == 'M':
            if int(a[1]) == 2:
                end_t.append(int(a[0]))
        elif k == 'Y':
            if a[1] == '1':
                cur_x = dict(X=[], t0=int(a[0]))
                xsegs.append(cur_x)
        elif k == 'X':
            cur_x['X'].append((int(a[0], 16), int(a[1])))
        elif k == 'R':
            v = int(a[1], 16)
            for b in range(5):
                if v >> b & 1:
                    errs[b] += 1
    D = [(int(a[0]), int(a[1], 16), int(a[2], 16), int(a[3], 16)) for k, a in L['seq'] if k == 'D']
    I = [(int(a[0]), int(a[1], 16)) for k, a in L['seq'] if k == 'I']
    N = [(int(a[0]), int(a[1], 16)) for k, a in L['seq'] if k == 'N']

    # ------------------------------------------------------------ Fehlerereignisse
    n_short = sum(1 for c in live if c.get('short'))
    n_bad = sum(1 for c in chans if c['bad'] and not c['drop'])
    R.info['cell_ovf_pulses'] = errs[0]
    if raster:
        R.test('K10_budget', errs[0] == 0, 'Zellen-FIFO-Ueberlauf im V-Strom: %d' % errs[0])
    R.test('K8_ebene_b', errs[1] == n_short, 'err_cell_short %d statt %d' % (errs[1], n_short))
    R.test('K8_ebene_b', errs[2] == n_bad, 'err_job %d statt %d' % (errs[2], n_bad))
    R.test('K7_rxq_format', errs[3] == 0, 'err_len %d' % errs[3])
    R.test('K10_budget', errs[4] == 0, 'rxq_ovf %d' % errs[4])

    # ------------------------------------------------------------ Pakete
    try:
        pks = packets_from_words(words)
    except ValueError as e:
        R.bad('K7_rxq_format', str(e))
        return dict(cnt=R.cnt, fail=R.fail, info=R.info, digest='')
    R.test('K7_rxq_format', len(pks) == len(live), '%d Pakete statt %d' % (len(pks), len(live)))
    R.test('LAUF', len(dec_segs) == len(pks), '%d Dekoderlaeufe, %d Pakete' % (len(dec_segs), len(pks)))
    R.test('LAUF', len(dm_segs) == len(live), '%d Demapper-Auftraege statt %d' % (len(dm_segs), len(live)))
    R.test('LAUF', len(pk_done_t) == len(pks), 'Paket-Ereignisse %d / %d' % (len(pk_done_t), len(pks)))
    pk_by_id = {}
    order = []
    for i, w in enumerate(pks):
        fid = w[1] >> 16
        if fid in pk_by_id or fid not in by_id:
            R.bad('K7_rxq_format', 'Paket %d mit unerwarteter Kennung %d' % (i, fid))
            continue
        pk_by_id[fid] = (i, w)
        order.append(fid)
    R.info['order'] = order

    canon = {}
    # Zuordnung Demapper-Auftrag -> Kanal: Eingangsreihenfolge ohne verworfene
    for j, c in enumerate(live):
        cid = c['id']
        seg = dm_segs[j] if j < len(dm_segs) else dict(C=[], S=[], H=[])
        is_data = c['type'] in DATA_TYPES
        # --- Ebene B: Zellen, Softbits, harte Symbole
        R.test('K8_ebene_b', seg['C'] == c['cells'], '%s: Zellen am Demapper verschieden (%d/%d)' %
               (c['name'], len(seg['C']), len(c['cells'])))
        sels = set(s for s, _, _ in seg['S'])
        R.test('K8_ebene_b', sels == ({0, 1} & sels if is_data else {2}) and len(sels) == 1,
               '%s: Softbuf-Bereiche %s' % (c['name'], sorted(sels)))
        addrs = [a for _, a, _ in seg['S']]
        soft = [d for _, _, d in seg['S']]
        R.test('K8_ebene_b', addrs == list(range(c['nsoft'])), '%s: Softbit-Adressen nicht 0..%d' %
               (c['name'], c['nsoft'] - 1))
        nd = sum(1 for x, y in zip(soft, c['soft']) if x != y) + abs(len(soft) - len(c['soft']))
        R.test('K8_ebene_b', nd == 0, '%s: %d Softbits verschieden vom Model' % (c['name'], nd))
        R.test('K8_ebene_b', seg['H'] == c['hard'], '%s: harte Symbole verschieden' % c['name'])
        A = c['A']
        if 'soft_exact' in A:
            nd = sum(1 for x, y in zip(soft, A['soft_exact']) if x != y) + abs(len(soft) - len(A['soft_exact']))
            R.test('K13_rach_b3', nd == 0, '%s: %d Softbits verschieden von b3' % (c['name'], nd))
        # Ebene C (informativ, eigene Zaehler): Softbits gegen r2/b2 bzw. r3/b3 (Steuerkanaele)
        ref = A.get('llr') if is_data else A.get('fec')
        if ref is not None and 'soft_exact' not in A:
            w = A.get('written', len(ref))
            qpsk = c['bps'] == 2
            mx = 0
            ne = 0
            for p in range(min(len(ref), len(soft))):
                if p >= w and not (c['compat'] and suite['name'].startswith('ext_inj')):
                    continue
                d = abs(soft[p] - ref[p])
                mx = max(mx, d)
                ne += d != 0
            key = ('C_qpsk' if qpsk else 'C_qam') + ('_kanal' if A.get('noisy') else '')
            st = R.info.setdefault(key, [0, 0, 0])
            st[0] += min(len(ref), len(soft))
            st[1] = max(st[1], mx)
            st[2] += ne
        canon[cid] = dict(C=seg['C'], S=[(a, d) for _, a, d in seg['S']], H=seg['H'])   # Bank ist zeitabhaengig

        # --- Paket
        if cid not in pk_by_id:
            R.bad('K7_rxq_format', '%s: kein Paket' % c['name'])
            continue
        pi, w = pk_by_id[cid]
        dseg = dec_segs[pi] if pi < len(dec_segs) else dict(F=[], B=[], sel=-1)
        R.test('K8_ebene_b', dseg['F'] == c['fecin'], '%s: Dekodereingang verschieden vom Model (%d/%d)' %
               (c['name'], len(dseg['F']), len(c['fecin'])))
        decb = [b for b, _ in dseg['B']]
        lastf = [l for _, l in dseg['B']]
        R.test('K8_ebene_b', decb == c['dec'], '%s: dekodierte Bytes verschieden vom Model' % c['name'])
        R.test('K8_ebene_b', lastf == [0] * (len(decb) - 1) + [1], '%s: out_last falsch' % c['name'])
        R.test('K5_kollision', (dseg['sel'] in (0, 1)) if is_data else (dseg['sel'] == 2),
               '%s: Dekoder las Bereich %d' % (c['name'], dseg['sel']))
        if is_data and seg['S']:
            R.test('K5_kollision', dseg['sel'] == seg['S'][0][0], '%s: Demapper schrieb Bank %d, Dekoder las %d' %
                   (c['name'], seg['S'][0][0], dseg['sel']))
        payload = []
        for v in w[4:]:
            payload += [(v >> (8 * j)) & 0xFF for j in range(4)]
        n = w[0] & 0xFFF
        payload = payload[:n]
        R.test('K7_rxq_format', w == expect_words(c, c['plain']), '%s: Paket weicht von ARCH §8.3 ab: %s' %
               (c['name'], ' '.join('%08x' % x for x in w[:4])))
        R.test('K8_ebene_b', payload == c['plain'] and ((w[0] >> 12) & 1) == int(c['crc_ok']),
               '%s: Klartext/crc_ok verschieden vom Model' % c['name'])
        crc_pk = (w[0] >> 12) & 1
        # --- Ebene A / Konstruktion
        if 'dec' in A:
            R.test('K1_bytes', decb == A['dec'], '%s: Bytes != %s' % (c['name'], A.get('src')))
        if 'plain' in A:
            R.test('K2_klartext', payload == A['plain'], '%s: Klartext != Sollwert (%s)' % (c['name'], A.get('src')))
        if 'payload' in A:
            R.test('K2_klartext', payload == A['payload'], '%s: Nutzbytes != s1 (%s)' % (c['name'], A.get('src')))
        if 'crc' in A:
            ok = R.test('K3_crc', crc_pk == A['crc'], '%s: crc_ok %d statt %d (%s)' % (c['name'], crc_pk, A['crc'],
                                                                                    A.get('src')))
            if ok:
                R.ok('K3_quelle_%s_crc%d' % (A.get('crc_src', '?'), A['crc']))
        if 'crc_i5' in A:
            ok = R.test('K3_crc', crc_pk == A['crc_i5'], '%s: crc_ok %d statt i5 %d' % (c['name'], crc_pk,
                                                                                     A['crc_i5']))
            if ok:
                R.ok('K3_quelle_i5_crc%d' % A['crc_i5'])
        canon[cid].update(F=dseg['F'], B=dseg['B'], W=w)

    # ------------------------------------------------------------ DLCTRL, Sync-Info, Zaehler (Dekodierreihenfolge)
    pk_order = [by_id[f] for f in order]
    dlc = [c for c in pk_order if c['type'] == 3]
    R.test('K4_dlctrl', len(D) == len(dlc), '%d ue_dlctrl_stb statt %d' % (len(D), len(dlc)))
    for (t, v, r0, r1), c in zip(D, dlc):
        dl, ul, uc = c['assign']
        exp = (c['sf3'] << 24 | (1 if c['crc_ok'] else 0) << 16 | (uc[1] << 1 | uc[0]) << 12 |
               sum(ul[i] << i for i in range(4)) << 8 | sum(dl[i] << (2 * i) for i in range(4)))
        p = c['plain']
        R.test('K4_dlctrl', v == exp, '%s: ue_dlctrl %08x statt %08x (Model)' % (c['name'], v, exp))
        R.test('K4_dlctrl', r0 == (p[0] | p[1] << 8 | p[2] << 16 | p[3] << 24) and r1 == (p[4] | p[5] << 8),
               '%s: Rohbytes %08x %04x' % (c['name'], r0, r1))
        A = c['A']
        if 'assign' in A:
            dl, ul, uc = A['assign']
            expa = (sum(dl[i] << (2 * i) for i in range(4)) | sum(ul[i] << i for i in range(4)) << 8 |
                    (uc[1] << 1 | uc[0]) << 12)
            R.test('K4_dlctrl', (v & 0x3FFF) == expa and (v >> 16 & 1) == 1,
                   '%s: Zuweisungen %04x statt %04x (dl_assign, userid %d)' % (c['name'], v & 0x3FFF, expa,
                                                                             c['ue_userid']))
            canon_key = 'A_assign'
            R.ok('K4_' + canon_key)
        if 'crc' in A and A['crc'] == 0:
            R.test('K4_dlctrl', (v & 0x3FFF) == 0 and (v >> 16 & 1) == 0,
                   '%s: verfaelschter CRC, aber Zuweisungen %04x' % (c['name'], v & 0x3FFF))
            if 'nib' in A:
                R.ok('K4_dlctrl_crc_falsch')
        canon.setdefault(c['id'], {})['D'] = (v, r0, r1)
    sinfo = [c for c in pk_order if c['type'] == 2]
    R.test('K4_syncinfo', len(I) == len(sinfo), '%d ue_syncinfo_stb statt %d' % (len(I), len(sinfo)))
    gains = 0
    for (t, v), c in zip(I, sinfo):
        if c['crc_ok']:
            gains = c['plain'][0] | c['plain'][1] << 8
        exp = (c['id'] & 0xFF) << 24 | (1 if c['crc_ok'] else 0) << 16 | gains
        R.test('K4_syncinfo', v == exp, '%s: ue_syncinfo %08x statt %08x' % (c['name'], v, exp))
        canon.setdefault(c['id'], {})['I'] = v
    R.test('K7_rxq_format', len(N) == len(pk_order), '%d Zaehlerpulse statt %d' % (len(N), len(pk_order)))
    for (t, v), c in zip(N, pk_order):
        exp = 1 << (2 * CNT_BASE[c['type']] + (0 if c['crc_ok'] else 1))
        R.test('K7_rxq_format', v == exp, '%s: cnt_crc %02x statt %02x' % (c['name'], v, exp))

    # ------------------------------------------------------------ x-Auftraege
    xj = suite['xjobs']
    R.test('K12_xport', len(xsegs) == len(xj), '%d x-Auftraege statt %d' % (len(xsegs), len(xj)))
    for s, x in zip(xsegs, xj):
        b = [v for v, _ in s['X']]
        R.test('K12_xport', b == x['ref_dec'], '%s: x-Bytes != r4' % x['name'])
        R.test('K12_xport', [l for _, l in s['X']] == [0] * (len(b) - 1) + [1], '%s: x_out_last' % x['name'])
        canon['x%d' % x['id']] = b

    # ------------------------------------------------------------ Budget (realistischer Zeitablauf)
    lat = []
    if suite['group'] in ('base', 'ext') and len(end_t) == len(chans):
        endmap = {c['id']: end_t[i] for i, c in enumerate(chans)}
        dl_i = 0
        dmap = {}
        for (t, v, r0, r1), c in zip(D, dlc):
            dmap[c['id']] = t
        for i, fid in enumerate(order):
            c = by_id[fid]
            t_end = endmap[fid]
            t_pk = pk_done_t[i] if i < len(pk_done_t) else None
            if t_pk is None:
                continue
            if c['type'] == 3:
                d = dmap.get(fid, t_pk) - t_end
                lim = 2
            elif c['type'] in DATA_TYPES:
                d = t_pk - t_end
                lim = 15
            else:
                d = t_pk - t_end
                lim = 2
            lat.append((c['type'], d))
            if mode == 2:
                R.test('K10_budget', d <= lim * SYMBOL_CPS_MIN, '%s: %d Takte vom Kanalende bis fertig (Grenze %d '
                       'Symbole = %d Takte)' % (c['name'], d, lim, lim * SYMBOL_CPS_MIN))
        dl_i += 0
    R.info['lat'] = lat

    # ------------------------------------------------------------ Szenarien
    sc = suite.get('scen') or {}
    if sc.get('kind') == 'pingpong':
        if mode in sc.get('need_ovl_modes', []):
            R.test('K5_pingpong', int(Z['ovl']) > 0, 'keine Ueberlappung Demapper/Dekoder (ovl=0)')
        else:
            R.ok('K5_pingpong')
    if sc.get('kind') == 'prio' and mode in sc.get('order_modes', []):
        for seq, exp in zip(sc['seqs'], sc['expect']):
            got = [f for f in order if f in seq]
            R.test('K6_vorrang', got == exp, 'Dekodierreihenfolge %s statt %s' % (got, exp))

    dig = hashlib.sha256(json.dumps(sorted((str(k), v) for k, v in canon.items())).encode()).hexdigest()
    return dict(cnt=R.cnt, fail=R.fail, info=R.info, digest=dig)


if __name__ == '__main__':
    s = json.load(open(sys.argv[1]))
    r = check_run(s, sys.argv[2], int(sys.argv[3]))
    for k, v in sorted(r['cnt'].items()):
        print('%-24s ok=%d bad=%d' % (k, v[0], v[1]))
    for f in r['fail'][:40]:
        print('FAIL', f)
    print({k: v for k, v in r['info'].items() if k not in ('lat', 'order')})
