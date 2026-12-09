#!/usr/bin/env python3
"""
ap28_gen.py - AP-28: Stimuli und Erwartung (Ebene B) fuer tb_ap28.v aus dem Golden-Model
(model/hnap_fxp/rx_top.py, Klasse BsRx; das Model wird nicht veraendert, nur zur Laufzeit beobachtet).

Aufruf:
    ap28_gen.py <fall> <ausgabe-praefix> [--compat 0|1] [--blind] [--files]
  <fall>:  set:<verzeichnis>   b0_bs_rxin_i12.txt eines loop-Satzes (Zuweisung = Kopfzeilen alloc_user,
                               gegengeprueft mit dem DLCTRL in d1_bs_fecin_bytes.txt; UL-MCS = cfg.txt mcs)
           ra:<D> / rad:<D>    Association Request aus ul_rach (C-TX), Verzoegerung D (rad: danach Daten)
           rac:<D>             wie rad, Model-TX mit Pegel 0,8 und CFO +0,02 rad/Abtastwert
           neg:<D>             wie rad mit D < 0
           beyond              RA-Symbol ueber das Fensterende (D = 700), naechster Frame D = 3
           two                 zwei Nutzer (Model-TX), benachbarte Slots, Slot 3 im RA-Fenster zugewiesen
           ulmix               ul_rach + ul_mix (C-TX)
  --compat 1: COMPAT 0x29 (last_cell_erasure, rach_drop_k68, nco_extra_step; Model compat = extra_step =
              True, k*68 verworfen wie die Referenz); sonst PL-Vorgabe COMPAT 0 (Model compat = extra_step =
              False, k*68 korrigiert: RA-Symbol wird empfangen, ARCH §11 Nr. 11 - Model-Hook unten).
  --blind     die Testbench bindet jeden Association Request mit richtiger CRC, auch rach_timing < 0.
  --files     zusaetzlich f0...f3, m1...m5 von rx_top.write_expect nach <p>_f/ (zur Einsicht)
Ausgabe:
  <p>.stim.hex  {I16, Q16} (s16.15 = I12 << 4) je Abtastwert
  <p>.asg.hex   je Schluessel (RX-Subframe, ap28_stim.key) 24 bit {uc1, uc0, ul3, ul2, ul1, ul0}
  <p>.mcs.hex   je Schluessel 12 bit UL-MCS (Slot s in [3s+2:3s]) = USERTAB.ul_mcs zum Slotende
  <p>.bind.hex  Nutzernummern, die die Testbench (als MAC) der Reihe nach bindet
  <p>.exp.gz    erwartete Zeilen (Format wie +out von tb_ap28.v), <p>.json.gz Zusatzangaben fuer ap28_check.py

Zeilen (Kategorie = erstes Wort; je Kategorie zaehlt die Reihenfolge):
  E kind n mr mi x phase e E acq reset try dtau timer phase_cfo dtheta   Sync-Auswertung (f0, RA-Suche)
  N start_n lim_en lim_n        Suche gestartet (RA-Fensterbeginn)
  A s cfo coarse theta e E0     Akquisition
  Q rach_timing                 rach_timing der Akquisition (s16)
  R k re im / I rexp theta dtheta nref         Kanalschaetzung (f1), Kontext 0 angelegt
  Y n sf sym ctx pilot soft pn  Symbol an den Entzerrer (Fensterende n, Kontext, Soft-/PN-Reset)
  C bin i q / H theta nref ctx / S p0 p1 g0 g1 dtheta corr   Zellen (f2), Kontext nach dem Symbol (f3)
  B type mcs userid frame sf slot parity drop  Backend-Auftrag (nach der Endemarke)
  F tag data                    Zellen-FIFO: CFO (1) und Endemarke (2)
  M1S / M1 i q / M2 addr d / M1E / M3S / M3 d / M4 d last   Demapper-/Dekoder-Laeufe (m1...m4)
  P w0 w1 ...                   RXQ-Paket (ARCH §8.3)
  K cmd                         CTX_CMD der Testbench (MAC); V ctx_valid  (bei jeder Aenderung)
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model', 'hnap_fxp'))
sys.path.insert(0, HERE)

import fixed       # noqa: E402
import vecio       # noqa: E402
import rx_top      # noqa: E402
import rx_backend  # noqa: E402
import eq_track    # noqa: E402
import viterbi     # noqa: E402
import crc         # noqa: E402
import ap28_stim as S  # noqa: E402

KIND = dict(seek=0, detect=1, s0a=2, s0b=3, s1=4)
M32 = (1 << 32) - 1
SYMLEN = 68
CHT = dict(rach=6, ulslot=4, ulctrl=5)
MAXK = 64


def s32(v):
    return fixed.wrap(v, 32)


def u32(v):
    return v & M32


# ------------------------------------------------------------------------------------------------ Strom
def loop_stream(d):
    """loop-Satz: Abtastwerte, Kopfzeilen, Zuweisung je Schluessel (aus alloc_user, gegen d1 geprueft)."""
    recs = vecio.read_records(os.path.join(d, 'b0_bs_rxin_i12.txt'), vecio.INTS)
    smp = []
    hdr = []
    for r, (h, rec) in enumerate(recs):
        assert len(rec) == SYMLEN
        smp += [(a, b) for a, b in rec]
        fr, sf, sym = S.rx_pos(r)
        assert (sf, sym) == (int(h['bs_rx_subframe']), int(h['bs_rx_symbol'])), (r, h)
        hdr.append(dict(bs_rx_subframe=sf, bs_rx_symbol=sym, alloc_user=int(h['alloc_user']), frame=fr,
                        key=(r + 30) // 64, hsf=int(h['sf']), hsym=int(h['sym'])))
    # Zuweisung je Schluessel aus den Kopfzeilen; jedes Slot-Symbol muss dieselbe Nummer tragen
    asg = {}
    for x in hdr:
        a = asg.setdefault(x['key'], [None] * 6)
        sym = x['bs_rx_symbol']
        s = S.slot_of_sym(sym)
        idx = s if s is not None else (4 + (sym - 30) // 2 if sym in (30, 32) else None)
        if idx is None:
            assert x['alloc_user'] == 0, x
            continue
        if a[idx] is None:
            a[idx] = x['alloc_user']
        assert a[idx] == x['alloc_user'], (x, a)
    asg = {k: [v or 0 for v in a] for k, a in asg.items()}
    # Gegenprobe: UL-Nibbles des DLCTRL von TX-Subframe N (d1, gescrambelt) = Zuweisung von RX-Subframe N
    d1 = vecio.read_records(os.path.join(d, 'd1_bs_fecin_bytes.txt'), vecio.HEXB)
    nchk = 0
    for h, b in d1:
        if len(b) != 6:
            continue
        plain = crc.descramble(b)
        nib = crc.dlctrl_nibbles(plain)
        k = int(h['sf']) + 1
        if k in asg and crc.check_ctrl(plain):
            assert list(nib[4:10]) == asg[k], ('d1', h, nib, asg[k])
            nchk += 1
    mcs_u = rx_backend.loop_ul_mcs(d)
    mcs = {k: [mcs_u] * 4 for k in asg}
    return smp, hdr, asg, mcs, dict(kind='set', src=d, d1_checked=nchk, ul_mcs=mcs_u)


def synth_stream(spec):
    if spec.startswith('ra:'):
        D = int(spec[3:]); st = S.ra_case(D); meta = dict(kind='ra', D=D)
    elif spec.startswith('rad:'):
        D = int(spec[4:]); st = S.ra_case(D, data=True); meta = dict(kind='rad', D=D)
    elif spec.startswith('rac:'):
        D = int(spec[4:]); st = S.rac_case(D); meta = dict(kind='rad', D=D, cfo=0.02)
    elif spec.startswith('neg:'):
        D = int(spec[4:]); st = S.neg_case(D); meta = dict(kind='neg', D=D)
    elif spec == 'beyond':
        st = S.beyond_case(); meta = dict(kind='beyond')
    elif spec == 'two':
        st = S.two_case(); meta = dict(kind='two')
    elif spec == 'ulmix':
        st = S.ulmix_case(); meta = dict(kind='ulmix')
    else:
        raise ValueError(spec)
    meta['tx_chan'] = st.tx_chan
    return st.samples(), st.headers(), dict(st.asg), dict(st.mcs), meta


# ------------------------------------------------------------------------------------------------ Model
class Obs:
    """Beobachtet BsRx: Akquisitionen, jeden Symbolaufruf (fe.symbol), Kontext-Resets, Bindungen."""

    def __init__(self, rx, compat, blind, mcs, hdr):
        self.rx = rx
        self.acq = []
        self.syms = []
        self.cur = None             # (r, rx_sf, rx_sym, alloc)
        self.pend = {}              # id(ctx) -> dict(soft, pn)
        self.order = []             # zeitliche Folge: ('acq', i) / ('bind', u, ok)
        self.next_uid = 2
        self.binds = []             # Nutzernummern fuer die Testbench
        self.blind = blind
        self.k68fix = not compat
        self.mcs = mcs
        self.hdr = hdr
        fe = rx.fe
        o_acq = fe.acquire
        o_sym = fe.symbol
        o_ev = rx._sym_event
        o_rach = rx._rach_symbol
        me = self

        def acquire(extra_step=True, dtheta=None):
            sy = fe.sync
            a = dict(sy.acq)
            e0 = sy.e0
            ctx = o_acq(extra_step, dtheta)
            me.acq.append(dict(s=a['n'], a=a, e0=e0, theta=ctx.theta, dtheta=ctx.dtheta, nref=ctx.n_ref,
                               rexp=ctx.rexp, R=list(ctx.R), rt=rx.rach_timing, r=me.cur[0]))
            me.order.append(('acq', len(me.acq) - 1))
            return ctx

        def symbol(ctx, end, pilot, n_ref=None):
            p = me.pend.pop(id(ctx), dict(soft=0, pn=0))
            cells, info = o_sym(ctx, end, pilot, n_ref)
            me.syms.append(dict(n=end, sf=me.cur[1], sym=me.cur[2], pilot=int(pilot), soft=p['soft'],
                                pn=p['pn'], cells=cells, theta=ctx.theta, nref=ctx.n_ref))
            return cells, info

        def sym_event(role, n, ctx, pilot, info):
            o_ev(role, n, ctx, pilot, info)
            s = me.syms[-1]
            s['ctx'] = 0 if role == 'rach' else int(role[4:])
            s['ev'] = rx.events[-1]

        def rach_symbol(n):
            nch = len(rx.channels)
            nus = dict(rx.users)
            o_rach(n)
            rec = rx.rach[-1]
            rt = rec['rach_timing']
            if rt < 0:
                # PL meldet auch den zu fruehen Request (dekodiert, timing < 0), bindet ihn aber nicht
                res = rx_backend.rx_channel([rec['cells']], 'rach', compat=rx.compat)
                blk = n // SYMLEN
                res.update(key=(blk // 64, blk % 64), sf=blk // 64, sym=blk % 64, abs=n, rach_timing=rt,
                           reported_only=True)
                rx.channels.append(res)
            c = rx.channels[nch] if len(rx.channels) > nch else None
            ok = c is not None and c['crc_ok']
            if ok and (rt >= 0 or me.blind):
                bound = len(rx.users) > len(nus) or any(rx.users[u] is not nus.get(u) for u in rx.users)
                uid = rx.bind_userid
                me.binds.append(uid)
                me.order.append(('bind', uid, bound))
                if bound:
                    me.next_uid += 1

        def reset_soft(ctx_self, _o=eq_track.Ctx.reset_soft):
            me.pend.setdefault(id(ctx_self), dict(soft=0, pn=0))['soft'] = 1
            return _o(ctx_self)

        def reset_pn(ctx_self, _o=eq_track.Ctx.reset_pn):
            me.pend.setdefault(id(ctx_self), dict(soft=0, pn=0))['pn'] = 1
            return _o(ctx_self)

        fe.acquire = acquire
        fe.symbol = symbol
        rx._sym_event = sym_event
        rx._rach_symbol = rach_symbol
        eq_track.Ctx.reset_soft = reset_soft
        eq_track.Ctx.reset_pn = reset_pn

    def feed(self, smp):
        rx = self.rx
        for r, h in enumerate(self.hdr):
            sf, sym, al = h['bs_rx_subframe'], h['bs_rx_symbol'], h['alloc_user']
            self.cur = (r, sf, sym, al)
            s = S.slot_of_sym(sym)
            if s is not None:
                rx.ul_mcs = self.mcs.get(h['key'], [0] * 4)[s]
            rx.bind_userid = self.next_uid
            base = r * SYMLEN
            d = [(a << 4, b << 4) for a, b in smp[base:base + SYMLEN]]
            rx.feed_symbol(sf, sym, al, d)
            # Korrektur k*68 (PL-Vorgabe, ARCH §11 Nr. 11): die Referenz speist das RA-Symbol nie ein
            # (rach_timing mod 68 = 0 Abtastwerte je Symbol); die PL empfaengt es wie bei jedem anderen
            # Versatz, sofern es im RA-Fenster endet.
            if (self.k68fix and rx.search and rx.rach_ctx is not None and sf == 0 and sym >= 48
                    and rx.rach_timing > 0 and rx.rach_timing % SYMLEN == 0 and base <= rx.rach_end < base + SYMLEN):
                rx._rach_symbol(rx.rach_end)


def run_model(smp, hdr, mcs, compat, blind):
    rx = rx_top.BsRx(0, 2, compat=compat, extra_step=compat)
    ob = Obs(rx, compat, blind, mcs, hdr)
    ob.feed(smp)
    return rx, ob


# ------------------------------------------------------------------------------------------------ Erwartung
def expect(smp, hdr, asg, mcs, meta, compat, blind, files=None):
    rx, ob = run_model(smp, hdr, mcs, compat, blind)
    if files:
        rx_top.write_expect(rx, files)
    L = []
    info = dict(nsmp=len(smp), compat=int(compat), blind=int(blind))

    # ---- Sync-Auswertungen (RA-Suche)
    for ev in rx.events:
        k = ev['ev']
        if k not in KIND:
            continue
        m = ev['Q'] if k == 's1' else ev['P']
        en = ev['E'] if k in ('seek', 'detect') else 0
        if k == 's0b':
            ph = ev['phase_tau']
            extra = (ev['dtau'], ev['timer'], ev['phase_cfo'], s32(ev['dtheta']))
        else:
            ph = ev.get('phase', 0)
            extra = (0, 0, 0, 0)
        L.append('E %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d' % (
            (KIND[k], u32(ev['abs']), m[0], m[1], m[2], ph, ev['e'], en, ev.get('acq', 0), ev.get('reset', 0),
             ev.get('try', 0)) + extra))

    # ---- RA-Fensterbeginne
    wins = []
    for r, h in enumerate(hdr):
        if h['bs_rx_subframe'] == 0 and h['bs_rx_symbol'] == 48:
            b = r * SYMLEN
            wins.append(dict(b=b, frame=h['frame']))
            L.append('N %d 1 %d' % (u32(b + 63), u32(b + 1087)))

    # ---- Akquisitionen
    acqs = []
    for q in ob.acq:
        a = q['a']
        L.append('A %d %d %d %d %d %d' % (u32(q['s']), s32(q['dtheta']), s32(a['dtheta']), u32(a['theta_next']),
                                           a['e'], q['e0']))
        L.append('Q %d' % q['rt'])
        for k, (re, im) in enumerate(q['R']):
            L.append('R %d %d %d' % (k, re, im))
        L.append('I %d %d %d %d' % (q['rexp'], u32(q['theta']), s32(q['dtheta']), u32(q['nref'])))
        blk = q['s'] // SYMLEN
        acqs.append(dict(s=q['s'], rt=q['rt'], e0=q['e0'], hsf=blk // 64, hsym=blk % 64,
                         frame=S.rx_pos(blk)[0], rx_sym=S.rx_pos(blk)[2]))

    # ---- Symbole
    for s in ob.syms:
        ev = s['ev']
        L.append('Y %d %d %d %d %d %d %d' % (u32(s['n']), s['sf'], s['sym'], s['ctx'], s['pilot'], s['soft'], s['pn']))
        for b, (ci, cq) in enumerate(s['cells']):
            L.append('C %d %d %d' % (b, ci, cq))
        L.append('H %d %d %d' % (u32(s['theta']), u32(s['nref']), s['ctx']))
        corr = ev.get('corr', 0) if ev['pilot'] else 0
        L.append('S %d %d %d %d %d %d' % (ev['p0'], ev['p1'], ev['g0'], ev['g1'], s32(ev['dtheta']), corr))

    # ---- Kanaele (Reihenfolge der Kanalenden): Auftrag, CFO, Endemarke, Paket, Backend-Stufen
    sev = {id(s['ev']): s for s in ob.syms}
    sym_by_n = {}
    for s in ob.syms:
        sym_by_n[(s['n'], s['ctx'])] = s
    clist = []
    acq_by_n = {}
    for q in acqs:
        acq_by_n[q['s'] + SYMLEN] = q
    for i, c in enumerate(rx.channels):
        kind = c['kind']
        typ = CHT[kind]
        n = c['abs']
        r = n // SYMLEN
        fr, sf, sym = S.rx_pos(r)
        if kind == 'rach':
            q = acq_by_n[n]
            ctx = 0
            uid = 0
            slot = 0
            mcs_c = 0
            fr = q['frame']
            sf = 0
            endw = ((q['rt'] & 0xFFFF) << 16) | ((q['e0'] >> 22) & 0xFFFF)
        else:
            ctx = c['user']
            uid = c['user']
            slot = c['slot']
            mcs_c = c['mcs'] if kind == 'ulslot' else 0
            endw = 0
        s = sym_by_n[(n, ctx)]
        cfo = u32(s['ev']['dtheta'])
        plain = list(c['plain'])
        cp = rx_backend.chan_params(kind, c['mcs'])
        nused = viterbi.n_soft_used(cp['n'], cp['r34'])
        w0 = (0xA5 << 24) | (typ << 20) | (uid << 16) | (mcs_c << 13) | (int(c['crc_ok']) << 12) | len(plain)
        w1 = ((fr & 0xFFFF) << 16) | (sf << 13) | (slot << 11) | ((sf & 1) << 7)
        words = [w0, w1, cfo, endw]
        for p in range(0, len(plain), 4):
            w = 0
            for b, v in enumerate(plain[p:p + 4]):
                w |= v << (8 * b)
            words.append(w)
        L.append('B %d %d %d %d %d %d %d 0' % (typ, mcs_c, uid, fr & 0xFFFF, sf, slot, sf & 1))
        L.append('F 1 %d' % cfo)
        L.append('F 2 %d' % endw)
        L.append('P ' + ' '.join('%08x' % w for w in words))
        clist.append(dict(idx=i, kind=kind, typ=typ, slot=slot, mcs=mcs_c, user=uid, n=n, hsf=r // 64, hsym=r % 64,
                          frame=fr, sf=sf, crc_ok=int(c['crc_ok']), plain=plain, dec=list(c['dec']),
                          cells=[list(x) for x in c['cells']], llr=list(c['llr']), fecin=list(c['fecin'][:nused]),
                          words=words, rt=c.get('rach_timing'), reported_only=bool(c.get('reported_only'))))

    # ---- CTX_CMD der Testbench und ctx_valid
    v = 0
    vl = []
    for ev in ob.order:
        if ev[0] == 'acq':
            nv = v | 1
        else:
            uid, bound = ev[1], ev[2]
            L.append('K %d' % (16 + uid))
            nv = ((v & ~1) | (1 << uid)) if bound else v
        if nv != v:
            vl.append(nv)
            v = nv
    for x in vl:
        L.append('V %d' % x)

    info.update(acqs=acqs, wins=wins, chans=clist, binds=ob.binds, nsym=len(ob.syms), meta=meta,
                users=sorted(rx.users.keys()), order=[list(x) for x in ob.order],
                ra_user_syms=sum(1 for s in ob.syms if s['ctx'] != 0 and s['sf'] == 0 and s['sym'] >= 48))
    return L, info


def main(argv):
    if len(argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    compat = '--compat' in argv and argv[argv.index('--compat') + 1] == '1'
    blind = '--blind' in argv
    spec, pre = argv[1], argv[2]
    if spec.startswith('set:'):
        smp, hdr, asg, mcs, meta = loop_stream(spec[4:])
    else:
        smp, hdr, asg, mcs, meta = synth_stream(spec)
    os.makedirs(os.path.dirname(os.path.abspath(pre)), exist_ok=True)
    with open(pre + '.stim.hex', 'w') as f:
        for i, q in smp:
            f.write('%08x\n' % ((((i << 4) & 0xFFFF) << 16) | ((q << 4) & 0xFFFF)))
    with open(pre + '.asg.hex', 'w') as f:
        for k in range(MAXK):
            a = asg.get(k, [0] * 6)
            w = 0
            for j, u in enumerate(a):
                w |= (u & 0xF) << (4 * j)
            f.write('%06x\n' % w)
    with open(pre + '.mcs.hex', 'w') as f:
        for k in range(MAXK):
            m = mcs.get(k, [0] * 4)
            w = 0
            for j, x in enumerate(m):
                w |= (x & 7) << (3 * j)
            f.write('%03x\n' % w)
    L, info = expect(smp, hdr, asg, mcs, meta, compat, blind, pre + '_f' if '--files' in argv else None)
    with open(pre + '.bind.hex', 'w') as f:
        for u in info['binds'] + [0] * (16 - len(info['binds'])):
            f.write('%x\n' % u)
    info['spec'] = spec
    with gzip.open(pre + '.exp.gz', 'wt', compresslevel=3) as f:
        f.write('\n'.join(L) + '\n')
    with gzip.open(pre + '.json.gz', 'wt', compresslevel=3) as f:
        json.dump(info, f)
    print('ap28_gen %s: %d Abtastwerte, %d Akquisitionen %s, %d Symbole, %d Kanaele, Bindungen %s, compat=%d' % (
        spec, len(smp), len(info['acqs']), [a['rt'] for a in info['acqs']], info['nsym'], len(info['chans']),
        info['binds'], int(compat)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
