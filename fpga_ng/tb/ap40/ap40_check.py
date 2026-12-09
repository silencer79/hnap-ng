#!/usr/bin/env python3
"""ap40_check.py - Auswertung eines AP-40-Laufs (Mitschrift <prefix>.log, Zusammenfassung <prefix>.sum).

Sollwerte entstehen hier unabhaengig von der Testbench: Nutzdaten nach der Vorschrift (Richtung, Folgenummer, MCS)
neu erzeugt, CRC16/CRC8 aus model/hnap_fxp/crc.py (Golden-Model der liquid-CRC), Association Request
{rachuserid, rach_try_cnt, CRC8} (D09 §9.3), Sync-Info {0x80, 0x80, CRC8} (BS_SYNCINFO der Software).
Kein Sollwert kommt aus dem RTL.

Aufruf als Modul: analyze(prefix) -> dict(metrics=..., checks=[(name, ok, detail), ...], rxq_sig=...)
Aufruf als Programm: ap40_check.py <prefix> [...]  (gibt die Pruefungen aus, Exit 0 nur ohne Fehler)
"""
import hashlib
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'model', 'hnap_fxp'))
import crc as mcrc          # noqa: E402

TBS = [62, 93, 125, 187, 188, 282, 251]
P1_LIM = 0.02 * 2 ** 24 / (2 * math.pi)       # 0,02 rad je Traeger in s24-Einheiten (2^24 = 2 pi)
M32 = 0xFFFFFFFF


def symtab_default():
    with open(os.path.join(HERE, '..', '..', 'rtl', 'rom', 'symtab_v1.hex')) as f:
        return [int(ln.strip(), 16) for ln in f if ln.strip() and not ln.lstrip().startswith('//')]


def gen_payload(direction, seq, mcs):
    n = TBS[mcs]
    b = [0] * n
    b[0] = 0xD0 | direction
    b[1] = mcs
    b[2], b[3], b[4], b[5] = seq & 255, (seq >> 8) & 255, (seq >> 16) & 255, (seq >> 24) & 255
    s = ((seq * 2654435761) & M32) ^ (0xA5A5A5A5 if direction else 0x5A5A5A5A) ^ 0x00012345
    if s == 0:
        s = 1
    for i in range(6, n - 2):
        s ^= (s << 13) & M32
        s ^= s >> 17
        s ^= (s << 5) & M32
        b[i] = s & 255
    c = mcrc.crc16(b[:n - 2])
    b[n - 2], b[n - 1] = c >> 8, c & 255
    return bytes(b)


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def s32(v):
    v &= M32
    return v - (1 << 32) if v & 0x80000000 else v


class Pkt:
    __slots__ = ('inst', 'w', 'b', 'line')

    def __init__(self, inst, w, b, line):
        self.inst, self.w, self.b, self.line = inst, w, b, line

    @property
    def type(self):
        return (self.w[0] >> 20) & 15

    @property
    def userid(self):
        return (self.w[0] >> 16) & 15

    @property
    def mcs(self):
        return (self.w[0] >> 13) & 7

    @property
    def crc_ok(self):
        return (self.w[0] >> 12) & 1

    @property
    def frame(self):
        return self.w[1] >> 16

    @property
    def sf(self):
        return (self.w[1] >> 13) & 7

    @property
    def slot(self):
        return (self.w[1] >> 11) & 3

    @property
    def timing(self):
        return s16(self.w[3] >> 16)


def parse(prefix):
    d = dict(cfg={}, pk=[], tx=[], asg=[], ev=[], reg={}, p1=[], sched=[], dlc=[], other=[], badw0=0, rg=[], st=[], thr=[])
    with open(prefix + '.log') as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            k = t[0]
            if k == 'P':
                w = [int(x, 16) for x in t[2:6]]
                b = bytes.fromhex(t[6]) if len(t) > 6 else b''
                d['pk'].append(Pkt(int(t[1]), w, b, line.strip()))
            elif k == 'T':
                d['tx'].append(t[1:])
            elif k == 'A':
                d['asg'].append(t[1:])
            elif k == 'E':
                d['ev'].append(t[1:])
            elif k == 'REG':
                d['reg'][(int(t[1]), int(t[2], 16))] = int(t[3], 16)
            elif k == 'P1':
                d['p1'].append((int(t[2]), int(t[3])))
            elif k == 'S':
                d['sched'].append(t[1:])
            elif k == 'DLC':
                d['dlc'].append((int(t[1]), int(t[2], 16)))
            elif k == 'CFG':
                for kv in t[1:]:
                    a, _, v = kv.partition('=')
                    d['cfg'][a] = v
            elif k == 'BADW0':
                d['badw0'] += 1
            elif k == 'RG':
                d['rg'].append((t[2], int(t[3], 16), int(t[4]), int(t[5]), int(t[6], 16)))
            elif k == 'ST':
                d['st'].append((int(t[2], 16), int(t[3], 16), int(t[4], 16)))
            elif k == 'THR':
                d['thr'].append((int(t[2], 16), int(t[3]), int(t[4])))
            else:
                d['other'].append(line.strip())
    d['sum'] = {}
    if os.path.exists(prefix + '.sum'):
        with open(prefix + '.sum') as f:
            for line in f:
                a, _, v = line.strip().partition('=')
                d['sum'][a] = v
    return d


def rxq_signature(d, inst):
    """Inhalt der RXQ einer Instanz in Lesereihenfolge (alle Worte, ohne Zeitbezug)."""
    h = hashlib.sha256()
    n = 0
    for p in d['pk']:
        if p.inst == inst:
            h.update(('%08x%08x%08x%08x' % tuple(p.w) + p.b.hex() + '\n').encode())
            n += 1
    return h.hexdigest()[:16], n


def common_checks(d, ninst, ch, allow_late=False):
    s = d['sum']
    ch.append(('lauf_beendet', s.get('finish') == 'ok', 'finish=%s' % s.get('finish')))
    for k in range(ninst):
        errs = {b: int(s.get('i%d_err%d' % (k, b), '-1')) for b in range(2, 8)}
        names = {2: 'afifo_rx_ovf', 3: 'afifo_tx_unf', 4: 'tx_sat', 5: 'ring_ovr', 6: 'lclk_stopped', 7: 'budget'}
        for b in range(2, 8):
            ch.append(('i%d_err_%s' % (k, names[b]), errs[b] == 0, 'Pulse=%d' % errs[b]))
        for key in ('rxq_ovf', 'errvec', 'tb_lost', 'axi_slverr'):
            v = int(s.get('i%d_%s' % (k, key), '-1'))
            ch.append(('i%d_%s' % (k, key), v == 0, '%s=%d' % (key, v)))
        late = d['reg'].get((k, 0x128), -1)
        drop = d['reg'].get((k, 0x12C), -1)
        rxo = d['reg'].get((k, 0x130), -1)
        if not allow_late:
            ch.append(('i%d_cnt_late' % k, late == 0, 'CNT_LATE=%d' % late))
        ch.append(('i%d_cnt_commit_drop' % k, drop == 0, 'CNT_COMMIT_DROP=%d' % drop))
        ch.append(('i%d_cnt_rxq_ovf' % k, rxo == 0, 'CNT_RXQ_OVF=%d' % rxo))
        ch.append(('i%d_id' % k, d['reg'].get((k, 0x000)) == 0x484E4150, 'ID=%s' % hex(d['reg'].get((k, 0), 0))))
        feat = d['reg'].get((k, 0x008))
        fsoll = 0x1F if int(d['cfg'].get('dbg', 1)) else 0x03
        ch.append(('i%d_version_features' % k, feat == fsoll and d['reg'].get((k, 0x004)) == 0x00010040,
                   'VERSION=%s FEATURES=%s (Soll 0x10040, %s)' % (hex(d['reg'].get((k, 4), 0)), hex(feat or 0),
                                                                hex(fsoll))))
    ch.append(('rxq_w0_format', d['badw0'] == 0, 'W0 ohne 0xA5: %d' % d['badw0']))


def window_checks(d, m, ch):
    if d['rg']:
        st = symtab_default()
        okg = all(w == 0 and r == 0 and v == 0 for kind, a, w, r, v in d['rg'] if kind == 'gap')
        n_g = len([1 for x in d['rg'] if x[0] == 'gap'])
        exp_win = {0x01000 + 4 * 4: st[4], 0x01000 + 4 * (2 * 64 + 30): st[2 * 64 + 30], 0x01000 + 4 * 256: 0}
        okw = all(r == 0 for kind, a, w, r, v in d['rg'] if kind == 'win')
        oks = all(v == exp_win[a] for kind, a, w, r, v in d['rg'] if kind == 'win' and a in exp_win)
        m['winprobe'] = [(k_, '%05x' % a, w, r, '%08x' % v) for k_, a, w, r, v in d['rg']]
        ch.append(('fenster_luecken', okg and n_g == 6,
                   'Luecken %d: Schreiben/Lesen OKAY, lesen 0: %s' % (n_g, okg)))
        ch.append(('fenster_symtab_ctx_ring', okw and oks,
                   'Fenster OKAY %s, SYMTAB-Inhalt = symtab_v1.hex (Wort 4, 158) und Wort 256 = 0: %s' % (okw, oks)))


def analyze_sys(d):
    cfg = d['cfg']
    mcs = int(cfg['mcs'])
    delay = float(cfg['delay'])
    ta_mode = int(cfg['ta_mode'])
    mode = cfg.get('mode', 'core')
    ch = []
    m = dict(mode=mode, mcs=mcs, delay=delay, ta_mode=ta_mode, snr=float(cfg['snr']), cfo=float(cfg['cfo']),
             gain=float(cfg['gain']), cps=int(cfg['cps']), mp=int(cfg.get('mp', 0)))
    common_checks(d, 2, ch)
    ev = d['ev']

    def evs(inst, name):
        return [e for e in ev if int(e[0]) == inst and e[1] == name]

    # ---- Ablauf: Sync -> RA -> Bindung -> Assoziation
    sg = evs(1, 'SYNC_GAIN')
    sl = evs(1, 'SYNC_LOSS')
    areq = evs(0, 'ASSOC_REQ')
    bind = evs(0, 'BIND')
    assoc = evs(1, 'ASSOC')
    ch.append(('ue_sync', len(sg) == 1 and not sl, 'SYNC_GAIN %d, SYNC_LOSS %d' % (len(sg), len(sl))))
    ok_req = []
    for e in areq:
        timing, crc_ok, hx = int(e[8]), int(e[9]), e[10] if len(e) > 10 else ''
        b = bytes.fromhex(hx)
        ok = (crc_ok == 1 and len(b) == 3 and mcrc.crc8(list(b[:2])) == b[2] and b[0] == 7)
        ok_req.append((timing, crc_ok, hx, ok))
    m['assoc_req'] = [(t, c, h) for t, c, h, _ in ok_req]
    ch.append(('assoc_request', len(ok_req) >= 1 and all(o for *_, o in ok_req),
               'Pakete Typ 6 (timing, crc, Bytes): %s' % [(t, c, h) for t, c, h, _ in ok_req]))
    # rach_timing = 2 * (D + Bezugslaufzeit) - UL_OFFSET_SMP - RX_OFFSET_SMP (ARCH §5.2; Kern: Bezugslaufzeit 0,
    # die Verzoegerung D enthaelt den einen Abtastwert des Strobe-Rasters; top: lref = LAT_LOOP der Schleife)
    exp_rt = 2 * (delay + int(cfg.get('lref', 0))) - int(cfg.get('ul_off', 0)) - int(cfg.get('rx_off', 0))
    if ok_req:
        rt = ok_req[0][0]
        m['rach_timing'] = rt
        m['rach_timing_soll'] = exp_rt
        # Mehrwegekanal: die Laufzeit des Kanals ist nicht D (Hauptpfade bei Abgriff 7/8) -> keine Sollvorgabe
        if abs(exp_rt - round(exp_rt)) < 1e-9 and not m['mp']:
            ch.append(('rach_timing', rt == round(exp_rt), 'rach_timing %d, Soll 2*(D+lref)-Offsets = %g' % (rt, exp_rt)))
    ch.append(('bind', len(bind) >= 1, 'BIND %s' % [e[8:] for e in bind]))
    ch.append(('ue_assoc', len(assoc) == 1 and int(assoc[0][8]) == 2, 'ASSOC %s' % [e[8:] for e in assoc]))
    # Ereigniszeiten (Sendezeitbasis der BS: Frame, Subframe, Symbol)
    def when(e):
        return (int(e[3]), int(e[4]), int(e[5]))
    m['ev_sync'] = when(sg[0]) if sg else None
    m['ev_rach'] = when(evs(0, 'RACH')[0]) if evs(0, 'RACH') else None
    m['ev_bind'] = when(bind[0]) if bind else None
    m['ev_assoc'] = when(assoc[0]) if assoc else None
    if assoc:
        ta_used = int(assoc[0][10])
        m['ta_used'] = ta_used
        ch.append(('ta_uebernommen', ta_used == (ok_req[0][0] if (ok_req and ta_mode) else 0),
                   'TIMING_ADVANCE = %d (ta_mode %d)' % (ta_used, ta_mode)))

    # ---- Daten DL (BS -> UE) und UL (UE -> BS)
    dl_tx = {}      # seq -> (K, slot)
    for t in d['tx']:
        if t[0] == '0' and t[1] == 'D':
            dl_tx[int(t[6])] = (int(t[2]), int(t[3]))
    ul_tx = {}
    for t in d['tx']:
        if t[0] == '1' and t[1] == 'U':
            ul_tx[int(t[6])] = (int(t[2]), int(t[3]))
    uc_tx = [t for t in d['tx'] if t[0] == '1' and t[1] == 'C']
    ul_asg = [a for a in d['asg'] if a[0] == '0' and a[1] == 'U']
    uc_asg = [a for a in d['asg'] if a[0] == '0' and a[1] == 'C']

    dl_rx, ul_rx, bad = {}, {}, []
    dl_sf_ok, ul_sf_ok = set(), set()
    n_dlc = n_dlc_bad = n_si = n_si_bad = n_bc = n_bc_bad = n_uc = n_uc_bad = 0
    uc_rx = []
    assoc_seen = False
    for p in d['pk']:
        t = p.type
        if p.inst == 1:
            if t == 3:
                n_dlc += 1
                if not p.crc_ok:
                    n_dlc_bad += 1
            elif t == 2:
                n_si += 1
                if not (p.crc_ok and list(p.b) == [0x80, 0x80, mcrc.crc8([0x80, 0x80])]):
                    n_si_bad += 1
            elif t == 1:
                n_bc += 1
                ok = p.crc_ok and len(p.b) == 62 and mcrc.crc16(list(p.b[:60])) == (p.b[60] << 8 | p.b[61])
                if not ok:
                    n_bc_bad += 1
                if ok and p.b[0] == 0xA5:
                    assoc_seen = True
            elif t == 0:
                seq = int.from_bytes(p.b[2:6], 'little') if len(p.b) >= 6 else -1
                ok = (p.crc_ok == 1 and seq in dl_tx and p.b == gen_payload(0, seq, mcs) and p.mcs == mcs and
                      p.userid == 2 and p.slot == dl_tx[seq][1])
                if ok and seq not in dl_rx:
                    dl_rx[seq] = p
                    dl_sf_ok.add(dl_tx[seq][0])
                else:
                    bad.append(('DL', p.line[:80]))
        else:
            if t == 4:
                seq = int.from_bytes(p.b[2:6], 'little') if len(p.b) >= 6 else -1
                ok = (p.crc_ok == 1 and seq in ul_tx and p.b == gen_payload(1, seq, mcs) and p.mcs == mcs and
                      p.userid == 2 and p.slot == ul_tx[seq][1])
                if ok and seq not in ul_rx:
                    ul_rx[seq] = p
                    ul_sf_ok.add((p.frame, p.sf))
                else:
                    bad.append(('UL', p.line[:80]))
            elif t == 5:
                n_uc += 1
                ok = p.crc_ok and len(p.b) == 3 and mcrc.crc8(list(p.b[:2])) == p.b[2] and (p.b[0] & 0xF0) == 0xC0
                uc_rx.append(p.b.hex())
                if not ok:
                    n_uc_bad += 1
            elif t == 6:
                pass
            else:
                bad.append(('BS-Typ%d' % t, p.line[:80]))
    miss_dl = sorted(set(dl_tx) - set(dl_rx))
    miss_ul = sorted(set(ul_tx) - set(ul_rx))
    m.update(dl_sent=len(dl_tx), dl_ok=len(dl_rx), ul_sent=len(ul_tx), ul_ok=len(ul_rx), dl_sf=len(dl_sf_ok),
             ul_sf=len(ul_sf_ok), bad=len(bad), dlctrl=n_dlc, dlctrl_bad=n_dlc_bad, syncinfo=n_si,
             syncinfo_bad=n_si_bad, ulctrl=n_uc, ulctrl_bad=n_uc_bad, ul_asg=len(ul_asg), uc_asg=len(uc_asg))
    ch.append(('dl_alle_bytegleich', not miss_dl and not [b for b in bad if b[0] == 'DL'],
               'DL gesendet %d, richtig %d, fehlend %d, falsch %d' % (len(dl_tx), len(dl_rx), len(miss_dl),
                                                                       len([b for b in bad if b[0] == 'DL']))))
    ch.append(('ul_alle_bytegleich', not miss_ul and not [b for b in bad if b[0] == 'UL'],
               'UL gesendet %d, richtig %d, fehlend %d, falsch %d' % (len(ul_tx), len(ul_rx), len(miss_ul),
                                                                       len([b for b in bad if b[0] == 'UL']))))
    ch.append(('ul_zuweisung_gesendet', len(ul_asg) == len(ul_tx),
               'UL-Zuweisungen der BS %d, vom UE gesendet %d' % (len(ul_asg), len(ul_tx))))
    ch.append(('ulctrl', n_uc == len(uc_tx) == len(uc_asg) and n_uc_bad == 0 and
               sorted(uc_rx) == sorted(t[5] for t in uc_tx),
               'ULCTRL zugewiesen %d, gesendet %d, empfangen %d, CRC-Fehler %d' % (len(uc_asg), len(uc_tx), n_uc,
                                                                                 n_uc_bad)))
    ch.append(('dlctrl_syncinfo', n_dlc > 0 and n_dlc_bad == 0 and n_si > 0 and n_si_bad == 0,
               'DLCTRL %d (Fehler %d), Sync-Info %d (Fehler %d)' % (n_dlc, n_dlc_bad, n_si, n_si_bad)))
    ch.append(('broadcast', n_bc >= 1 and n_bc_bad == 0 and assoc_seen,
               'Broadcast %d (Fehler %d), Associate-Response empfangen %d' % (n_bc, n_bc_bad, assoc_seen)))
    ch.append(('sonstige_pakete', not [b for b in bad if b[0] not in ('DL', 'UL')],
               'unerwartet: %s' % [b for b in bad if b[0] not in ('DL', 'UL')][:3]))
    window_checks(d, m, ch)
    if ta_mode == 0:
        # Gegenprobe Timing Advance: TA = 0 bei derselben Verzoegerung. Bewertet werden nur Ablauf, rach_timing und
        # die Pilot-Fit-Steigung; Daten des UL duerfen fehlen (Ankunft 2*D Abtastwerte zu spaet).
        ch = [c for c in ch if c[0] not in ('ul_alle_bytegleich',)]
    m['p1'] = [v for _, v in d['p1']]
    if d['p1']:
        p1max = max(abs(v) for _, v in d['p1'])
        p1min = min(abs(v) for _, v in d['p1'])
        m['p1_max_rad'] = p1max * 2 * math.pi / 2 ** 24
        m['p1_min_rad'] = p1min * 2 * math.pi / 2 ** 24
        m['p1_mean_rad'] = sum(v for _, v in d['p1']) / len(d['p1']) * 2 * math.pi / 2 ** 24
    sig0 = rxq_signature(d, 0)
    sig1 = rxq_signature(d, 1)
    m['rxq_sig'] = (sig0, sig1)
    return m, ch


def analyze_xbu(d):
    cfg = d['cfg']
    mcs = int(cfg['mcs'])
    ch = []
    m = dict(mode=cfg.get('mode', 'core'), mcs=mcs, cps=int(cfg['cps']), loop_delay=int(cfg['loop_delay']))
    common_checks(d, 1, ch)
    dl_tx = {}
    for t in d['tx']:
        if t[0] == '0' and t[1] in ('D', 'X'):
            dl_tx[int(t[6])] = (int(t[2]), int(t[3]), int(t[5]), t[1])
    dl_rx, bad = {}, []
    n_dlc = n_dlc_bad = n_si = n_si_bad = 0
    for p in d['pk']:
        t = p.type
        if t == 3:
            n_dlc += 1
            n_dlc_bad += 0 if p.crc_ok else 1
        elif t == 2:
            n_si += 1
            if not (p.crc_ok and list(p.b) == [0x80, 0x80, mcrc.crc8([0x80, 0x80])]):
                n_si_bad += 1
        elif t in (0, 1):
            seq = int.from_bytes(p.b[2:6], 'little') if len(p.b) >= 6 else -1
            e = dl_tx.get(seq)
            ok = (e is not None and p.crc_ok == 1 and p.b == gen_payload(0, seq, e[2]) and p.mcs == e[2] and
                  p.slot == e[1] and ((t == 0 and e[3] == 'D' and p.userid == 2) or (t == 1 and e[3] == 'X')))
            if ok and seq not in dl_rx:
                dl_rx[seq] = p
            else:
                bad.append(p.line[:80])
        else:
            bad.append(p.line[:80])
    miss = sorted(set(dl_tx) - set(dl_rx))
    m.update(dl_sent=len(dl_tx), dl_ok=len(dl_rx), dl_bcast=len([s for s in dl_tx if dl_tx[s][3] == 'X']),
             dlctrl=n_dlc, syncinfo=n_si)
    ch.append(('dl_alle_bytegleich', dl_tx and not miss and not bad,
               'DL gesendet %d (davon Broadcast %d), richtig %d, fehlend %d, falsch %d' %
               (len(dl_tx), m['dl_bcast'], len(dl_rx), len(miss), len(bad))))
    ch.append(('dlctrl_syncinfo', n_dlc > 0 and n_dlc_bad == 0 and n_si > 0 and n_si_bad == 0,
               'DLCTRL %d (Fehler %d), Sync-Info %d (Fehler %d)' % (n_dlc, n_dlc_bad, n_si, n_si_bad)))
    window_checks(d, m, ch)
    if d['st']:
        st = symtab_default()
        ok = all(v == st[(a - 0x01000) // 4] and v2 == (v | 0x20) for a, v, v2 in d['st']) and len(d['st']) == 2
        m['stpatch'] = ['%05x %03x->%03x' % (a, v, v2) for a, v, v2 in d['st']]
        ch.append(('symtab_schreiben_beide_instanzen', ok,
                   'SYMTAB DL/DL-SF0 Symbol 4 pilot = 1 geschrieben und zurueckgelesen: %s; Dekodierung siehe '
                   'dl_alle_bytegleich (Sende- und Empfangsinstanz muessen die neue Tabelle benutzen)' % m['stpatch']))
    if d['thr']:
        # SYNC_THR (u16.6, quadriert) -> lineare Schwelle u21.16 = floor(sqrt(v * 2^26)); Resetcodes 32 113 / 23 593
        # stehen fuer die Model-Konstanten (model/hnap_fxp/sync.py THR_DET/THR_SYNC). ARCH §17 W3, ap40.md.
        sys.path.insert(0, os.path.join(HERE, '..', '..', 'model', 'hnap_fxp'))
        import sync as msync
        bad_thr = []
        for v, td, ts in d['thr']:
            fd, fs = v & 0xFFFF, v >> 16
            ed = msync.THR_DET if fd == 32113 else math.isqrt(fd << 26)
            es = msync.THR_SYNC if fs == 23593 else math.isqrt(fs << 26)
            if (td, ts) != (ed, es):
                bad_thr.append((hex(v), td, ts, ed, es))
        m['thr'] = [(hex(v), td, ts) for v, td, ts in d['thr']]
        ch.append(('sync_thr_umrechnung', not bad_thr and len(d['thr']) >= 7,
                   '%d Registerwerte, abweichend %s' % (len(d['thr']), bad_thr)))
    if m['mode'] == 'top':
        # Messregister des Plattformrands: l_clk-Flanken je 2^20 clk-Takte, adc/dac_valid-Periode und Phase
        cps = m['cps']
        f_l = 8.192e6 if cps == 390 else 20e6
        exp_hz = f_l * 2 ** 20 / 100e6
        hz = d['reg'].get((0, 0x140))
        stb = d['reg'].get((0, 0x144))
        m['stat_lclk_hz'] = hz
        m['stat_strobe'] = stb
        ch.append(('stat_lclk_hz', hz is not None and abs(hz - exp_hz) <= 1.5,
                   'STAT_LCLK_HZ %s, Soll %.1f (l_clk %.3f MHz)' % (hz, exp_hz, f_l / 1e6)))
        ch.append(('stat_strobe', stb == 0x20404, 'STAT_STROBE %s, Soll 0x20404 (Perioden 4/4, Phase 2)' %
                   (hex(stb) if stb is not None else None)))
    ll = [int(e[8]) for e in d['ev'] if e[1] == 'LAT_LOOP']
    m['lat_loop'] = ll[0] if ll else None
    m['lat_loop_end'] = d['reg'].get((0, 0x0EC))
    m['xc'] = [o for o in d['other'] if o.startswith('XC')]
    # LAT_LOOP gegen die unabhaengig bekannte bzw. gemessene Laufzeit: Kern = LOOP_DELAY (hnap_loop exakt, ap32.md
    # §6), top = ganzzahlige Verschiebung der Kreuzkorrelation TX -> RX (256 kS/s) aus dem Mitschnitt
    if m['mode'] == 'core':
        soll = max(1, m['loop_delay'])
        quelle = 'LOOP_DELAY'
    else:
        xcl = [int(x.split()[3]) for x in m['xc']]
        soll = xcl[0] if xcl else None
        quelle = 'Kreuzkorrelation'
    ch.append(('lat_loop', m['lat_loop'] is not None and m['lat_loop'] == soll and m['lat_loop_end'] == soll,
               'LAT_LOOP %s (Registerwert am Ende %s), Soll %s (%s)' % (m['lat_loop'], m['lat_loop_end'], soll,
                                                                        quelle)))
    m['rxq_sig'] = (rxq_signature(d, 0),)
    return m, ch


def analyze_xub(d):
    cfg = d['cfg']
    ch = []
    m = dict(mode=cfg.get('mode', 'core'), cps=int(cfg['cps']), loop_delay=int(cfg['loop_delay']))
    common_checks(d, 1, ch)
    areq = [e for e in d['ev'] if e[1] == 'ASSOC_REQ']
    sent = [e for e in d['ev'] if e[1] == 'SEND_RA']
    bind = [e for e in d['ev'] if e[1] == 'BIND']
    res = []
    for i, e in enumerate(areq):
        timing, crc_ok, hx = int(e[8]), int(e[9]), e[10]
        b = bytes.fromhex(hx)
        ok = crc_ok == 1 and len(b) == 3 and b[0] == 7 and b[1] == i and mcrc.crc8(list(b[:2])) == b[2]
        res.append((timing, crc_ok, hx, ok))
    m['assoc_req'] = [(t, c, h) for t, c, h, _ in res]
    m['n_sent'] = len(sent)
    ch.append(('ra_alle_erkannt', len(res) == len(sent) and len(res) >= 1 and all(r[3] for r in res),
               'RA gesendet %d, Association Requests %s' % (len(sent), m['assoc_req'])))
    ut = int(bind[0][10], 16) if bind else 0
    m['usertab_after_bind'] = ut
    ch.append(('bind_ctx_valid', bool(bind) and (ut >> 4) & 1 == 1, 'USERTAB[2] nach CTX_CMD = %08x' % ut))
    m['rxq_sig'] = (rxq_signature(d, 0),)
    return m, ch


def analyze(prefix):
    d = parse(prefix)
    scen = d['cfg'].get('scen', '?')
    if scen == 'sys':
        m, ch = analyze_sys(d)
    elif scen == 'xbu':
        m, ch = analyze_xbu(d)
    elif scen == 'xub':
        m, ch = analyze_xub(d)
    else:
        m, ch = {}, [('scen', False, 'unbekanntes Szenario %s' % scen)]
    m['scen'] = scen
    m['sum'] = d['sum']
    return dict(metrics=m, checks=ch)


if __name__ == '__main__':
    rc = 0
    for pre in sys.argv[1:]:
        r = analyze(pre)
        for name, ok, det in r['checks']:
            print('%s %-28s %s' % ('PASS' if ok else 'FAIL', name, det))
            if not ok:
                rc = 1
        mm = {k: v for k, v in r['metrics'].items() if k not in ('sum', 'p1')}
        print('METRICS', mm)
    sys.exit(rc)
