#!/usr/bin/env python3
"""
ap26_prep.py - Stimuli und Sollwerte (Ebene B) fuer tb/ap26 (hnap_eq_track + hnap_ctx_ram).

Aufruf:  python3 ap26_prep.py <ausgabeverzeichnis>

Quelle aller Sollwerte ist das normative Golden-Model model/hnap_fxp (eq_track.py, AP-M3). Fuer die Saetze
aus den C-Vektoren laeuft der vollstaendige Model-Empfaenger (rx_top.run_ue / run_bs); jeder Aufruf von
eq_track.process wird mit seinen Eingaengen (FFT-Ausgang X, Blockexponent e_s, Pilot-Flag, vorher
angewandte Resets) und seinen Ergebnissen (64 Zellen, Kontextzustand danach) mitgeschrieben. Dazu werden
Funktionen des Models zur Laufzeit umhuellt (nur beobachtet, Ergebnisse unveraendert durchgereicht; geprueft
ueber f2_cells_q.txt). Synthetische Saetze (Nullsignal, Zufall/Extremwerte, Binden/Soft-Reset) rechnet
ebenfalls das Model (eq_track.process auf eigenen Ctx-Objekten); diese Saetze sind Ebene B "im Paket erzeugt"
(PLAN §6, Zeile "Vektoren mit zwei Nutzern ...").

Ausgabe je Satz <name>:
  <name>.ops   $readmemh-Datei, 64-bit-Worte: Auftragsstrom fuer tb_ap26.v mit eingebetteten Sollwerten
  <name>.exp   erwartete Ausgabedatei der Testbench (Textzeilen, gleiches Format wie +out=)
  <name>.meta  key=value: nwords, nsym, npilot, ...
Wortformat der .ops-Datei (Kopfwort [63:56] = Befehl):
  0x01 INIT   [3:0] ctx, [10:4] rexp     | {theta, dtheta} | nref | 40 x R {re18, im18}
  0x02 SYM    [3:0] ctx, [4] pilot, [8:5] e_s, [9] soft_rst, [10] pn_rst, [31:16] tag
              | {theta, dtheta} vorher (nco_rd) | nref vorher | {theta_next, nref_next} (nco_wr)
              | 64 x X {re24, im24} (Bin 0..63) | 64 x Zelle {i16, q16} | 7 x res (p0, p1, g0, g1, dtheta,
              corr, p1raw) | 10 x Kontextwort 40..49 nach dem Symbol (36 bit)
  0x04 CMD    [5:0] ctx_cmd (CTX_CMD-Puls)
  0x05 SR     [3:0] ctx (Soft-Reset ueber hnap_ctx_ram.sr_*)
  0x06 DUMP   [3:0] ctx, [21:16] erstes Wort, [29:24] letztes Wort | Sollworte (36 bit)
  0x07 VALID  [15:0] ctx_valid (Sollwert)
  0x08 WRW    [3:0] ctx, [9:4] idx | Wort (36 bit), Schreiben ueber r_* (Testzugang, idx >= 40)
  0xFF END
"""
import os
import random
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model'))
from hnap_fxp import fixed, nco, vecio, eq_track, rx_frontend, rx_top, rx_backend   # noqa: E402

VEC = os.path.join(FPGA, 'ref', 'vectors')
EXT = os.path.join(FPGA, 'ref', 'vectors_ext')

OP_INIT, OP_SYM, OP_CMD, OP_SR, OP_DUMP, OP_VALID, OP_WRW, OP_END = 0x01, 0x02, 0x04, 0x05, 0x06, 0x07, 0x08, 0xFF
W_THETA, W_DTHETA, W_NREF, W_P0, W_P1, W_G0, W_G1, W_CNT, W_PILOT, W_REXP = range(40, 50)


def u(v, w):
    return v & ((1 << w) - 1)


def chk(cond, msg):
    if not cond:
        raise AssertionError(msg)


def state_words(ctx):
    """Kontextworte 41, 43..48 aus dem Model-Zustand (Format hnap_ctx_ram). Prueft die Wortbreiten."""
    chk(fixed.fits(ctx.p0, 24), 'p0 passt nicht in s24: %d' % ctx.p0)
    chk(fixed.fits(ctx.p1, 24), 'p1 passt nicht in s24: %d' % ctx.p1)
    chk(0 <= ctx.g0 < (1 << 24), 'g0 passt nicht in u24: %d' % ctx.g0)
    chk(fixed.fits(ctx.g1, 28), 'g1 passt nicht in s28: %d' % ctx.g1)
    chk(0 <= ctx.pn < 255 and ctx.first_pilots in (0, 1), 'pn/first_pilots')
    d = ctx.nsym - ctx.last_pilot
    chk(d >= 0, 'nsym < last_pilot')
    return {W_DTHETA: u(ctx.dtheta, 32), W_P0: u(ctx.p0, 36), W_P1: u(ctx.p1, 36), W_G0: ctx.g0,
            W_G1: u(ctx.g1, 36), W_CNT: (min(d, 65535) << 16) | (ctx.nsym & 0xFFFF),
            W_PILOT: (ctx.first_pilots << 8) | ctx.pn}


class Flow:
    """Auftragsstrom + Spiegel des erwarteten RAM-Inhalts von hnap_ctx_ram (je Kontext 64 Worte)."""

    def __init__(self, name, remap=None):
        self.name = name
        self.remap = remap or {}          # Nutzernummer des Models -> Kontextnummer im RTL
        self.w = []                       # 64-bit-Worte
        self.exp = []                     # erwartete Ausgabezeilen
        self.mirror = [[0] * 64 for _ in range(16)]
        self.valid = 0
        self.objs = {}                    # Kontextnummer -> Model-Ctx
        self.cmap = {}                    # id(Model-Ctx) -> Kontextnummer
        self.pend = {}                    # id(Model-Ctx) -> {'soft': , 'pn': }
        self.nsym = 0
        self.npilot = 0
        self.nsoft = 0
        self.npn = 0
        self.sym_idx = {}                 # Kontext -> laufende Symbolnummer (fuer die Kennung)
        self.symlog = []                  # (ctx, tag, pilot)

    # ------------------------------------------------------------------ Grundbefehle
    def op_init(self, c, R, rexp, theta, dtheta, nref):
        chk(len(R) == 40 and -64 <= rexp < 64, 'R/rexp')
        self.w.append((OP_INIT << 56) | (u(rexp, 7) << 4) | c)
        self.w.append((u(theta, 32) << 32) | u(dtheta, 32))
        self.w.append(u(nref, 32))
        m = self.mirror[c]
        for n, (re, im) in enumerate(R):
            chk(fixed.fits(re, 18) and fixed.fits(im, 18), 'R s18')
            m[n] = (u(re, 18) << 18) | u(im, 18)
            self.w.append(m[n])
        m[W_THETA] = u(theta, 32)
        m[W_DTHETA] = u(dtheta, 32)
        m[W_NREF] = u(nref, 32)
        m[W_P0] = m[W_P1] = m[W_G1] = m[W_CNT] = m[W_PILOT] = 0
        m[W_G0] = 1 << 20
        m[W_REXP] = u(rexp, 36)
        self.valid |= 1 << c
        self.exp.append('i %x' % c)

    def op_wrw(self, c, idx, val):
        self.w.append((OP_WRW << 56) | (idx << 4) | c)
        self.w.append(u(val, 36))
        self.mirror[c][idx] = u(val, 36)
        self.exp.append('w %x %02x %09x' % (c, idx, u(val, 36)))

    def op_cmd(self, cmd):
        self.w.append((OP_CMD << 56) | cmd)
        op, uid = cmd >> 4, cmd & 15
        if op == 1 and uid != 0:
            self.mirror[uid] = list(self.mirror[0])
            self.mirror[uid][W_NREF] = 0
            v0 = self.valid & 1
            self.valid = (self.valid & ~(1 << uid) & ~1) | (v0 << uid)
        elif op == 2:
            self.valid &= ~(1 << uid)
        elif op == 3:
            self.valid &= ~1
        self.exp.append('k %02x' % cmd)

    def op_sr(self, c):
        self.w.append((OP_SR << 56) | c)
        self.mirror[c][W_PILOT] = 0
        self.exp.append('s %x' % c)

    def op_dump(self, c, lo=0, hi=63):
        self.w.append((OP_DUMP << 56) | (hi << 24) | (lo << 16) | c)
        for i in range(lo, hi + 1):
            self.w.append(self.mirror[c][i])
            self.exp.append('d %x %02x %09x' % (c, i, self.mirror[c][i]))

    def op_valid(self):
        self.w.append((OP_VALID << 56) | self.valid)
        self.exp.append('v %04x' % self.valid)

    def op_sym(self, c, xr, xi, es, pilot, soft, pnrst, cells, res, theta_next, nref_next, ctx_after):
        """res = (p0, p1, g0, g1, dtheta, corr, p1raw); ctx_after = Model-Ctx nach dem Symbol."""
        m = self.mirror[c]
        k = self.sym_idx.get(c, 0)
        self.sym_idx[c] = k + 1
        tag = ((k & 0xFFF) << 4) | c
        chk(0 <= es <= 15, 'e_s')
        self.w.append((OP_SYM << 56) | (tag << 16) | (int(pnrst) << 10) | (int(soft) << 9) | (es << 5)
                      | (int(pilot) << 4) | c)
        self.w.append((m[W_THETA] << 32) | m[W_DTHETA])
        self.w.append(m[W_NREF])
        self.w.append((u(theta_next, 32) << 32) | u(nref_next, 32))
        for b in range(64):
            chk(fixed.fits(xr[b], 24) and fixed.fits(xi[b], 24), 'X s24')
            self.w.append((u(xr[b], 24) << 24) | u(xi[b], 24))
        self.exp.append('S %04x %x' % (tag, c))
        self.exp.append('n %08x %08x %08x' % (m[W_THETA], m[W_DTHETA], m[W_NREF]))
        for b in range(64):
            i, q = cells[b]
            chk(fixed.fits(i, 16) and fixed.fits(q, 16), 'Zelle s16')
            self.w.append((u(i, 16) << 16) | u(q, 16))
            self.exp.append('c %02x %04x %04x' % (b, u(i, 16), u(q, 16)))
        p0, p1, g0, g1, dth, corr, p1r = res
        chk(fixed.fits(corr, 27) and fixed.fits(p1r, 28), 'corr/p1raw')
        rw = (u(p0, 24), u(p1, 24), u(g0, 24), u(g1, 28), u(dth, 32), u(corr, 27), u(p1r, 28))
        self.w.extend(rw)
        self.exp.append('r %06x %06x %06x %07x %08x %07x %07x' % rw)
        sw = state_words(ctx_after)
        for idx, val in sw.items():
            m[idx] = val
        m[W_THETA] = u(theta_next, 32)
        m[W_NREF] = u(nref_next, 32)
        for i in range(40, 50):
            self.w.append(m[i])
            self.exp.append('d %x %02x %09x' % (c, i, m[i]))
        self.nsym += 1
        self.npilot += int(bool(pilot))
        self.nsoft += int(bool(soft))
        self.npn += int(bool(pnrst))
        self.symlog.append((c, tag, int(bool(pilot))))

    def end(self):
        self.w.append(OP_END << 56)

    # ------------------------------------------------------------------ Model-gestuetzte Befehle
    def model_init(self, c, est, theta, dtheta, nref):
        ctx = eq_track.Ctx(est, theta, dtheta, nref)
        self.objs[c] = ctx
        self.cmap[id(ctx)] = c
        self.op_init(c, est['R'], est['rexp'], theta, dtheta, nref)
        self._check_mirror(c, ctx)
        return ctx

    def model_sym(self, c, xr, xi, es, pilot, soft=False, pnrst=False, dn=68):
        """Ein Symbol auf dem Model-Kontext c rechnen (synthetische Saetze)."""
        ctx = self.objs[c]
        if soft:
            ctx.reset_soft()
        if pnrst:
            ctx.reset_pn()
        theta_next = nco.phase_at(ctx.theta, ctx.dtheta, dn)
        cells, info = eq_track.process(ctx, xr, xi, es, pilot)
        ctx.theta = theta_next
        ctx.n_ref = u(ctx.n_ref + dn, 32)
        res = (ctx.p0, ctx.p1, ctx.g0, ctx.g1, ctx.dtheta, info['corr'] if info else 0,
               info['p1_raw'] if info else 0)
        self.op_sym(c, xr, xi, es, pilot, soft, pnrst, cells, res, ctx.theta, ctx.n_ref, ctx)
        self._check_mirror(c, ctx)
        return cells, info

    def model_bind(self, uid):
        """CTX_CMD binden: Model-Objekt von Kontext 0 wird Nutzer uid (rx_top.BsRx: users[uid] = ctx)."""
        ctx = self.objs[0]
        self.op_cmd(0x10 | uid)
        self.objs[uid] = ctx
        self.cmap[id(ctx)] = uid
        self._check_mirror(uid, ctx, nref=0)

    def model_sr(self, c):
        ctx = self.objs[c]
        ctx.reset_soft()
        self.op_sr(c)
        self._check_mirror(c, ctx)

    def _check_mirror(self, c, ctx, nref=None):
        """Spiegel muss mit dem Zustand des Model-Objekts uebereinstimmen (Herkunft der Sollwerte = Model)."""
        m = self.mirror[c]
        for idx, val in state_words(ctx).items():
            chk(m[idx] == val, '%s: Spiegel Kontext %d Wort %d = %x, Model %x' % (self.name, c, idx, m[idx], val))
        chk(m[W_THETA] == u(ctx.theta, 32), '%s: THETA Kontext %d' % (self.name, c))
        chk(m[W_NREF] == (u(ctx.n_ref, 32) if nref is None else nref), '%s: NREF Kontext %d' % (self.name, c))
        chk(m[W_REXP] == u(ctx.rexp, 36), 'REXP')
        for n in range(40):
            re, im = ctx.R[n]
            chk(m[n] == (u(re, 18) << 18) | u(im, 18), 'R')

    # ------------------------------------------------------------------ Ausgabe
    def write(self, outdir, extra=None):
        base = os.path.join(outdir, self.name)
        with open(base + '.ops', 'w') as f:
            f.write('// ap26 Auftragsstrom %s, %d Worte\n' % (self.name, len(self.w)))
            for v in self.w:
                f.write('%016x\n' % v)
        with open(base + '.exp', 'w') as f:
            f.write('\n'.join(self.exp) + '\n')
        meta = dict(nwords=len(self.w), nsym=self.nsym, npilot=self.npilot, nsoft=self.nsoft, npn=self.npn,
                    nlines=len(self.exp))
        meta.update(extra or {})
        with open(base + '.meta', 'w') as f:
            for k, v in meta.items():
                f.write('%s=%s\n' % (k, v))
        with open(base + '.syms', 'w') as f:
            for c, tag, p in self.symlog:
                f.write('%x %04x %d\n' % (c, tag, p))
        return meta


# ---------------------------------------------------------------------------------------------- Mitschnitt
class Capture:
    """Huellt Frontend.acquire/symbol, eq_track.process, Ctx.reset_* und BsRx._rach_symbol des Models ein
    und schreibt jeden Entzerrer-Auftrag in einen Flow. Rechnet selbst nichts."""

    def __init__(self, flow, bind_dump=True):
        self.flow = flow
        self.proc = None
        self.symbols = []                 # (ctx, xr, xi, es, pilot) fuer die synthetischen Saetze
        self.acqs = []                    # est, theta, dtheta, nref
        self.bind_dump = bind_dump

    def __enter__(self):
        F = rx_frontend.Frontend
        self.o = (F.acquire, F.symbol, eq_track.process, eq_track.Ctx.reset_soft, eq_track.Ctx.reset_pn,
                  rx_top.BsRx._rach_symbol)
        o_acq, o_sym, o_proc, o_rs, o_rp, o_rach = self.o
        cap = self
        fl = self.flow

        def acquire(fe, *a, **k):
            ctx = o_acq(fe, *a, **k)
            fl.objs[0] = ctx
            fl.cmap[id(ctx)] = 0
            fl.op_init(0, ctx.R, ctx.rexp, ctx.theta, ctx.dtheta, ctx.n_ref)
            fl._check_mirror(0, ctx)
            fl.op_valid()
            cap.acqs.append(dict(est=dict(R=list(ctx.R), rexp=ctx.rexp), theta=ctx.theta, dtheta=ctx.dtheta,
                                 nref=ctx.n_ref))
            return ctx

        def process(ctx, xr, xi, e_s, pilot):
            cap.proc = dict(xr=list(xr), xi=list(xi), es=e_s, pilot=pilot)
            return o_proc(ctx, xr, xi, e_s, pilot)

        def symbol(fe, ctx, end, pilot, n_ref=None):
            c = fl.cmap[id(ctx)]
            chk(fl.mirror[c][W_THETA] == u(ctx.theta, 32) and fl.mirror[c][W_DTHETA] == u(ctx.dtheta, 32),
                'NCO-Zustand vor dem Symbol')
            cap.proc = None
            cells, info = o_sym(fe, ctx, end, pilot, n_ref)
            p = cap.proc
            chk(p is not None and p['pilot'] == pilot, 'process nicht gerufen')
            pend = fl.pend.pop(id(ctx), {})
            res = (ctx.p0, ctx.p1, ctx.g0, ctx.g1, ctx.dtheta, info['corr'] if info else 0,
                   info['p1_raw'] if info else 0)
            fl.op_sym(c, p['xr'], p['xi'], p['es'], pilot, pend.get('soft', 0), pend.get('pn', 0), cells, res,
                      ctx.theta, ctx.n_ref, ctx)
            fl._check_mirror(c, ctx)
            cap.symbols.append(dict(c=c, xr=p['xr'], xi=p['xi'], es=p['es'], pilot=pilot, cells=cells))
            return cells, info

        def reset_soft(ctx):
            fl.pend.setdefault(id(ctx), {})['soft'] = 1
            o_rs(ctx)

        def reset_pn(ctx):
            fl.pend.setdefault(id(ctx), {})['pn'] = 1
            o_rp(ctx)

        def rach(bs, n):
            ctx = bs.rach_ctx
            before = bs.users.get(bs.bind_userid)
            o_rach(bs, n)
            if bs.users.get(bs.bind_userid) is ctx and before is not ctx:
                uid = fl.remap.get(bs.bind_userid, bs.bind_userid)
                if cap.bind_dump:
                    fl.op_dump(0)
                fl.op_cmd(0x10 | uid)
                fl.objs[uid] = ctx
                fl.cmap[id(ctx)] = uid
                fl._check_mirror(uid, ctx, nref=0)
                fl.op_valid()
                if cap.bind_dump:
                    fl.op_dump(uid)
                    fl.op_dump(0)

        F.acquire = acquire
        F.symbol = symbol
        eq_track.process = process
        eq_track.Ctx.reset_soft = reset_soft
        eq_track.Ctx.reset_pn = reset_pn
        rx_top.BsRx._rach_symbol = rach
        return self

    def __exit__(self, *a):
        F = rx_frontend.Frontend
        (F.acquire, F.symbol, eq_track.process, eq_track.Ctx.reset_soft, eq_track.Ctx.reset_pn,
         rx_top.BsRx._rach_symbol) = self.o
        return False


def check_f2(rx, flow_syms, tag):
    """Gegenprobe: mitgeschriebene Zellen = Zellen, die rx_top.write_expect als f2_cells_q.txt schreibt."""
    chk(len(rx.symbols) == len(flow_syms), '%s: %d Symbole im Model, %d mitgeschrieben' % (tag, len(rx.symbols),
                                                                                           len(flow_syms)))
    for a, b in zip(rx.symbols, flow_syms):
        chk(a['cells'] == b['cells'], '%s: Zellen weichen von rx.symbols ab' % tag)


def capture_ue(name, setdir, compat, extra_step, outdir):
    fl = Flow(name)
    fl.op_valid()
    asg = os.path.join(setdir, 'dl_assign.txt')
    with Capture(fl) as cap:
        rx = rx_top.run_ue(os.path.join(setdir, 'r0_rxin_i12.txt'), vecio.load_dl_assign(asg), compat=compat,
                           extra_step=extra_step)
    check_f2(rx, cap.symbols, name)
    # Gegenprobe gegen die Datei, die das Model selbst schreibt (Ebene-B-Erwartungsdatei f2_cells_q.txt)
    xd = os.path.join(outdir, 'model_' + name)
    rx_top.write_expect(rx, xd)
    f2 = vecio.read_records(os.path.join(xd, 'f2_cells_q.txt'), vecio.INTS)
    chk([list(d) for _, d in f2] == [[tuple(c) for c in s['cells']] for s in cap.symbols], name + ': f2')
    for c in sorted(set(s['c'] for s in cap.symbols)):
        fl.op_dump(c)
    fl.op_valid()
    fl.end()
    sfs = sorted(set(sy['sf'] for sy in rx.symbols))
    meta = fl.write(outdir, dict(src=setdir, compat=int(compat), extra_step=int(extra_step), nacq=len(rx.acqs),
                                 f2_records=len(f2), subframes=len(sfs), sf_first=sfs[0], sf_last=sfs[-1]))
    return fl, cap, rx, meta


def capture_bs(name, setdir, compat, extra_step, outdir, ctxnum=2):
    """BS-Satz; die Nutzernummer im Model ist 2 (alloc_user der Kopfzeilen), im RTL Kontext ctxnum."""
    fl = Flow(name, remap={2: ctxnum})
    fl.op_valid()
    with Capture(fl) as cap:
        rx = rx_top.run_bs(os.path.join(setdir, 'b0_bs_rxin_i12.txt'), rx_backend.loop_ul_mcs(setdir), userid=2,
                           compat=compat, extra_step=extra_step)
    # RACH-Symbol steht in rx.rach, Nutzersymbole in rx.symbols
    chk(len(rx.symbols) + len(rx.rach) == len(cap.symbols), name + ': Symbolzahl')
    usr = [s for s in cap.symbols if s['c'] != 0]
    check_f2(rx, usr, name)
    xd = os.path.join(outdir, 'model_' + name)
    rx_top.write_expect(rx, xd)
    f2 = vecio.read_records(os.path.join(xd, 'f2_cells_q.txt'), vecio.INTS)
    chk([list(d) for _, d in f2] == [[tuple(c) for c in s['cells']] for s in usr], name + ': f2')
    for c in sorted(set(s['c'] for s in cap.symbols)):
        fl.op_dump(c)
    fl.op_valid()
    fl.end()
    sfs = sorted(set(sy['sf'] for sy in rx.symbols) | set(r['abs'] // 4352 for r in rx.rach))
    meta = fl.write(outdir, dict(src=setdir, compat=int(compat), extra_step=int(extra_step), nacq=len(rx.acqs),
                                 nrach=len(rx.rach), users=','.join(map(str, sorted(rx.users))), ctxnum=ctxnum,
                                 f2_records=len(f2), subframes=len(sfs), sf_first=sfs[0], sf_last=sfs[-1]))
    return fl, cap, rx, meta


# ---------------------------------------------------------------------------------------------- Zwei Nutzer
def interleave(name, fa, fb, outdir):
    """Auftragsstroeme zweier BS-Laeufe (Nutzer A, Nutzer B) zu einem Strom mit Kontextwechsel je Symbol.
    Bis einschliesslich des Bindens laufen die Stroeme nacheinander (beide benutzen Kontext 0), danach
    abwechselnd je ein Nutzersymbol. Die eingebetteten Sollwerte bleiben die der getrennten Model-Laeufe."""
    def split(fl):
        ops = []
        i = 0
        w = fl.w
        while True:
            op = w[i] >> 56
            if op == OP_END:
                break
            n = 1
            if op == OP_INIT:
                n = 43
            elif op == OP_SYM:
                n = 1 + 3 + 64 + 64 + 7 + 10
            elif op == OP_DUMP:
                n = 1 + ((w[i] >> 24) & 63) - ((w[i] >> 16) & 63) + 1
            elif op == OP_WRW:
                n = 2
            ops.append((op, w[i:i + n]))
            i += n
        return ops

    oa, ob = split(fa), split(fb)
    ea, eb = group_exp(fa, oa), group_exp(fb, ob)

    def head(ops):
        """Index nach dem Bindebefehl und den direkt folgenden Pruefbefehlen."""
        for i, (op, w) in enumerate(ops):
            if op == OP_CMD and (w[0] >> 4) & 3 == 1:
                j = i + 1
                while j < len(ops) and ops[j][0] != OP_SYM:
                    j += 1
                return j
        raise AssertionError('kein Binden')

    ha, hb = head(oa), head(ob)
    # Kopf A unveraendert; Kopf B ohne VALID-Pruefungen (dort ist Nutzer A schon gebunden)
    seq = list(zip(oa[:ha], ea[:ha])) + [x for x in zip(ob[:hb], eb[:hb]) if x[0][0] != OP_VALID]
    ta = list(zip(oa[ha:], ea[ha:]))
    tb = list(zip(ob[hb:], eb[hb:]))
    chk(all(x[0][0] in (OP_SYM, OP_DUMP, OP_VALID) for x in ta + tb), 'unerwarteter Befehl nach dem Binden')
    sa = [x for x in ta if x[0][0] == OP_SYM]
    sb = [x for x in tb if x[0][0] == OP_SYM]
    for k in range(max(len(sa), len(sb))):          # Kontextwechsel je Symbol
        if k < len(sa):
            seq.append(sa[k])
        if k < len(sb):
            seq.append(sb[k])
    # Schlussabzuege: Nutzerkontexte beider Stroeme, Kontext 0 nur aus B (B hat ihn zuletzt angelegt)
    seq += [x for x in ta if x[0][0] == OP_DUMP and (x[0][1][0] & 15) != 0]
    seq += [x for x in tb if x[0][0] == OP_DUMP]
    w = []
    exp = []
    nsym = 0
    for (op, ws), el in seq:
        w.extend(ws)
        exp.extend(el)
        nsym += op == OP_SYM
    # ctx_valid am Ende: Nutzer A und B gebunden, Kontext 0 frei
    va = int(fa.exp[-1].split()[1], 16)
    vb = int(fb.exp[-1].split()[1], 16)
    w.append((OP_VALID << 56) | (va | vb))
    exp.append('v %04x' % (va | vb))
    w.append(OP_END << 56)
    base = os.path.join(outdir, name)
    with open(base + '.ops', 'w') as f:
        f.write('// ap26 Auftragsstrom %s (Kontextwechsel je Symbol), %d Worte\n' % (name, len(w)))
        for v in w:
            f.write('%016x\n' % v)
    with open(base + '.exp', 'w') as f:
        f.write('\n'.join(exp) + '\n')
    meta = dict(nwords=len(w), nsym=nsym, nlines=len(exp), sym_a=len(sa), sym_b=len(sb))
    with open(base + '.meta', 'w') as f:
        for k, v in meta.items():
            f.write('%s=%s\n' % (k, v))
    return meta


def group_exp(fl, ops):
    """Ordnet die erwarteten Zeilen eines Flows den Befehlen zu (gleiche Reihenfolge wie split)."""
    out = []
    i = 0
    e = fl.exp
    for op, w in ops:
        if op == OP_INIT:
            out.append(e[i:i + 1]); i += 1
        elif op == OP_SYM:
            out.append(e[i:i + 2 + 64 + 1 + 10]); i += 2 + 64 + 1 + 10
        elif op == OP_DUMP:
            n = ((w[0] >> 24) & 63) - ((w[0] >> 16) & 63) + 1
            out.append(e[i:i + n]); i += n
        else:
            out.append(e[i:i + 1]); i += 1
    chk(i == len(e), 'Zuordnung der Sollzeilen (%d von %d)' % (i, len(e)))
    return out


# ---------------------------------------------------------------------------------------------- Nullsignal
def make_zero(outdir, ue):
    """Pilot-Symbol ohne Signal (Betrag ~ 0, Referenz teilt durch ~ 0) und Saettigung; Kontext 3."""
    fl = Flow('zero')
    rng = random.Random(26001)
    fl.op_valid()
    a = ue['acqs'][0]
    fl.model_init(3, a['est'], a['theta'], a['dtheta'], a['nref'])
    syms = [s for s in ue['symbols'] if s['c'] == 0]
    # 20 echte Symbole (darunter Pilot-Symbole), damit first_pilots = 1 und der Regler aktiv ist
    for s in syms[:20]:
        fl.model_sym(3, s['xr'], s['xi'], s['es'], s['pilot'])
    piv = [s for s in syms[20:] if s['pilot']]
    dat = [s for s in syms[20:] if not s['pilot']]
    z = [0] * 64
    cases = []
    # Z1: Pilot-Symbol, X = 0 auf allen Bins
    for es in (0, 7, 14):
        fl.model_sym(3, z, z, es, True); cases.append('Z1 X=0 e_s=%d' % es)
    # Z2: Datensymbol mit Signal nach dem Nullsignal-Pilot (gespeichertes g ~ 0)
    fl.model_sym(3, dat[0]['xr'], dat[0]['xi'], dat[0]['es'], False); cases.append('Z2 Daten nach Nullpilot')
    # Z3: Pilot-Symbol mit Rauschen +-1..3 LSB (Betrag ~ 0, nicht 0)
    for es in (14, 0):
        xr = [rng.choice((-3, -2, -1, 1, 2, 3)) for _ in range(64)]
        xi = [rng.choice((-3, -2, -1, 1, 2, 3)) for _ in range(64)]
        fl.model_sym(3, xr, xi, es, True); cases.append('Z3 Rauschen e_s=%d' % es)
    fl.model_sym(3, dat[1]['xr'], dat[1]['xi'], dat[1]['es'], False); cases.append('Z4 Daten nach Rauschpilot')
    # Z5: Pilot-Symbol mit Signal auf den Datentraegern, Piloten = 0 (ein Pilot-Symbol mit Datentraegern, kein
    #     reines Pilot-Symbol 3 + 15 s)
    def e_dat(sy):
        return sum(abs(sy['xr'][k]) + abs(sy['xi'][k]) for k in eq_track.BINS if k not in eq_track.PILOT_BINS)

    def e_pil(sy):
        return sum(abs(sy['xr'][k]) + abs(sy['xi'][k]) for k in eq_track.PILOT_BINS)
    s = [sy for sy in piv if e_dat(sy) > 2 * e_pil(sy)][0]
    xr, xi = list(s['xr']), list(s['xi'])
    for k in eq_track.PILOT_BINS:
        xr[k] = xi[k] = 0
    fl.model_sym(3, xr, xi, s['es'], True); cases.append('Z5 Piloten 0, Daten mit Signal')
    # Z6: Rueckkehr zu normalen Symbolen (ein Pilot-Symbol, zwei Datensymbole)
    for s in (piv[1], dat[2], dat[3]):
        fl.model_sym(3, s['xr'], s['xi'], s['es'], s['pilot']); cases.append('Z6 normal')
    # Z7: Vollausschlag (Z saettigt s24), beide Vorzeichen, Pilot und Daten
    big = (1 << 23) - 1
    for sg in (1, -1):
        hi, lo = (big, -(1 << 23)) if sg > 0 else (-(1 << 23), big)
        xr = [hi if (b % 3) else lo for b in range(64)]
        xi = [lo if (b % 2) else hi for b in range(64)]
        fl.model_sym(3, xr, xi, 0, True); cases.append('Z7 Vollausschlag Pilot %+d' % sg)
        fl.model_sym(3, xr, xi, 0, False); cases.append('Z7 Vollausschlag Daten %+d' % sg)
    s = piv[2]
    fl.model_sym(3, s['xr'], s['xi'], s['es'], True); cases.append('Z8 normal')
    fl.op_dump(3)
    fl.op_valid()
    fl.end()
    meta = fl.write(outdir, dict(cases='|'.join(cases), first_case=20))
    return fl, meta


# ---------------------------------------------------------------------------------------------- Zufall
def make_rand(outdir, ue, n_ctx=48, seed=26002):
    """Zufaellige Kontextzustaende und Eingaenge (Ebene B, Zusatz): ganze Schiebebereiche von Z, Saettigung,
    g-Begrenzung an beiden Enden, PN-Umlauf, dcnt-Saettigung, alle 16 Kontexte."""
    fl = Flow('rand')
    rng = random.Random(seed)
    fl.op_valid()
    real = [s for s in ue['symbols']]
    data = [s for s in real if not s['pilot']]
    pil = [s for s in real if s['pilot']]
    est0 = ue['acqs'][0]['est']
    # feste Randfaelle: dcnt-Saettigung (d = 65535/65534 mit Regler), PN-Umlauf, d = 1 (groesstes K)
    edge = ((1, dict(nsym=70000, d=65535, fp=1, pn=17), (data[0], pil[0])),
            (2, dict(nsym=65534, d=65534, fp=1, pn=3), (data[1], data[2], pil[1])),
            (3, dict(nsym=900, d=2, fp=1, pn=254), (pil[2], pil[3], pil[4])),
            (4, dict(nsym=50, d=1, fp=1, pn=100), (pil[5], data[3])))
    for c, st, seq in edge:
        ctx = fl.model_init(c, est0, rng.getrandbits(32), fixed.wrap(rng.getrandbits(32), 32), rng.getrandbits(32))
        ctx.p0 = rng.randint(-(1 << 23), (1 << 23) - 1)
        ctx.p1 = rng.randint(-(1 << 16), 1 << 16)
        ctx.g0 = rng.randint(1 << 19, 1 << 21)
        ctx.g1 = rng.randint(-(1 << 14), 1 << 14)
        ctx.nsym = st['nsym']
        ctx.last_pilot = st['nsym'] - st['d']
        ctx.first_pilots = st['fp']
        ctx.pn = st['pn']
        for idx, val in state_words(ctx).items():
            fl.op_wrw(c, idx, val)
        fl._check_mirror(c, ctx)
        for sy in seq:
            fl.model_sym(c, sy['xr'], sy['xi'], sy['es'], sy['pilot'])
        fl.op_dump(c, 40, 49)
    for t in range(n_ctx):
        c = t % 16
        R = [(rng.randint(-(1 << 17), (1 << 17) - 1), rng.randint(-(1 << 17), (1 << 17) - 1)) for _ in range(40)]
        if t % 4 == 0:
            rexp = rng.randint(-64, 63)                    # ganzer Bereich s7 (Schiebung -43..98)
        else:
            rexp = rng.randint(-1, 37)                     # rechnerischer Bereich
        est = dict(R=R, rexp=rexp)
        theta, dtheta, nref = rng.getrandbits(32), fixed.wrap(rng.getrandbits(32), 32), rng.getrandbits(32)
        ctx = fl.model_init(c, est, theta, dtheta, nref)
        # zufaelliger Zustand ueber den Testzugang (r_* mit idx >= 40)
        ctx.p0 = rng.randint(-(1 << 23), (1 << 23) - 1)
        ctx.p1 = rng.randint(-(1 << 23), (1 << 23) - 1) >> rng.randint(0, 12)
        ctx.g0 = rng.choice((0, 1, (1 << 24) - 1, rng.randint(0, (1 << 24) - 1), rng.randint(0, 1 << 12)))
        ctx.g1 = rng.randint(-(1 << 27), (1 << 27) - 1) >> rng.randint(0, 20)
        ctx.dtheta = fixed.wrap(rng.getrandbits(32), 32)
        ctx.nsym = rng.randint(0, 200000)
        d = rng.choice((1, 2, 3, 14, 15, rng.randint(1, 70000), 52428, 52429, 65535, 65536, 100000))
        d = min(d, ctx.nsym) if ctx.nsym > 0 else 0
        ctx.last_pilot = ctx.nsym - d
        ctx.first_pilots = 1 if (d > 0 and rng.random() < 0.8) else 0
        ctx.pn = rng.choice((0, 1, 247, 248, 250, 254, rng.randint(0, 254)))
        for idx, val in state_words(ctx).items():
            fl.op_wrw(c, idx, val)
        fl._check_mirror(c, ctx)
        for k in range(rng.randint(2, 6)):
            kind = rng.random()
            es = rng.randint(0, 14)
            if kind < 0.3:
                s = rng.choice(real)
                xr, xi, es = s['xr'], s['xi'], s['es']
            elif kind < 0.6:
                sc = rng.randint(0, 23)
                xr = [fixed.sat(int(rng.gauss(0, 1) * (1 << sc)), 24) for _ in range(64)]
                xi = [fixed.sat(int(rng.gauss(0, 1) * (1 << sc)), 24) for _ in range(64)]
            elif kind < 0.8:
                xr = [rng.randint(-(1 << 23), (1 << 23) - 1) for _ in range(64)]
                xi = [rng.randint(-(1 << 23), (1 << 23) - 1) for _ in range(64)]
            else:
                xr = [rng.choice((-(1 << 23), (1 << 23) - 1, 0, 1, -1)) for _ in range(64)]
                xi = [rng.choice((-(1 << 23), (1 << 23) - 1, 0, 1, -1)) for _ in range(64)]
            pilot = rng.random() < 0.6
            fl.model_sym(c, xr, xi, es, pilot, soft=rng.random() < 0.15, pnrst=rng.random() < 0.15,
                         dn=rng.randint(1, 5000))
        fl.op_dump(c, 40, 49)
    for c in range(16):
        fl.op_dump(c)
    fl.op_valid()
    fl.end()
    return fl, fl.write(outdir, dict(seed=seed, contexts=n_ctx))


# ---------------------------------------------------------------------------------------------- Binden, Soft-Reset
def make_func(outdir, bs, ue):
    """Binden (Uebernahme R, NCO, phi', p1', g', g1', nicht die Fensterlage), Soft-Reset (nur PN-Index und
    first_pilots), Loeschen, Suchkontext verwerfen, Binden ohne Suchkontext."""
    fl = Flow('func')
    fl.op_valid()
    a = bs['acqs'][0]
    syms0 = [s for s in bs['symbols'] if s['c'] == 0]          # RACH-Symbol
    usr = [s for s in bs['symbols'] if s['c'] != 0]
    # F1: Suchkontext anlegen, RACH-Symbol, binden an 7, Vergleich vorher/nachher
    fl.model_init(0, a['est'], a['theta'], a['dtheta'], a['nref'])
    fl.op_valid()
    for s in syms0:
        fl.model_sym(0, s['xr'], s['xi'], s['es'], s['pilot'])
    # einige Nutzersymbole noch im Suchkontext, damit p0, p1, g', g1', dtheta, PN, first_pilots != Startwert
    for s in usr[:9]:
        fl.model_sym(0, s['xr'], s['xi'], s['es'], s['pilot'])
    fl.op_dump(0)
    fl.model_bind(7)
    fl.op_valid()
    fl.op_dump(7)
    fl.op_dump(0)
    for s in usr[9:13]:
        fl.model_sym(7, s['xr'], s['xi'], s['es'], s['pilot'])
    # F2: Soft-Reset ueber das Tor sr_* auf einen Kontext mit first_pilots = 1 und PN != 0
    ctx7 = fl.objs[7]
    chk(ctx7.first_pilots == 1 and ctx7.pn != 0, 'F2 braucht first_pilots = 1, PN != 0 (pn=%d)' % ctx7.pn)
    fl.op_dump(7)
    fl.model_sr(7)
    fl.op_dump(7)
    for s in usr[13:20]:
        fl.model_sym(7, s['xr'], s['xi'], s['es'], s['pilot'])
    # F3: zweiter Suchkontext aus dem UE-Satz, binden an 12; Loeschen 7; Suchkontext verwerfen; Binden ohne
    #     gueltigen Suchkontext; Binden an 0 (wirkungslos)
    b = ue['acqs'][0]
    fl.model_init(0, b['est'], b['theta'], b['dtheta'], b['nref'])
    for s in [s for s in ue['symbols'] if s['c'] == 0][:6]:
        fl.model_sym(0, s['xr'], s['xi'], s['es'], s['pilot'])
    fl.model_bind(12)
    fl.op_valid()
    fl.op_cmd(0x20 | 7)
    fl.op_valid()
    fl.model_init(0, a['est'], a['theta'] ^ 0x5A5A5A5A, a['dtheta'], 123456)
    fl.op_valid()
    fl.op_cmd(0x30)
    fl.op_valid()
    fl.op_cmd(0x10 | 9)          # Suchkontext ungueltig: Worte werden kopiert, ctx_valid[9] = 0
    fl.op_valid()
    fl.op_dump(9)
    fl.op_cmd(0x10)              # userid 0: wirkungslos
    fl.op_valid()
    for s in usr[20:24]:
        fl.model_sym(12, s['xr'], s['xi'], s['es'], s['pilot'])
    for c in (0, 7, 9, 12):
        fl.op_dump(c)
    fl.op_valid()
    fl.end()
    return fl, fl.write(outdir)


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    metas = {}
    keep = {}
    for name, sd, cm in (('dlmix_pl', os.path.join(VEC, 'dl_mix'), False),
                         ('dlmix_cm', os.path.join(VEC, 'dl_mix'), True)):
        fl, cap, rx, m = capture_ue(name, sd, cm, cm, out)
        metas[name] = m
        keep[name] = dict(acqs=cap.acqs, symbols=cap.symbols)
    for name, sd, cm, uid in (('loop6_pl', os.path.join(VEC, 'loop_mcs6'), False, 2),
                              ('loop6_cm', os.path.join(VEC, 'loop_mcs6'), True, 2),
                              ('two_a', os.path.join(VEC, 'loop_mcs6'), False, 2),
                              ('two_b', os.path.join(EXT, 'loop_mcs6_ch'), False, 5)):
        fl, cap, rx, m = capture_bs(name, sd, cm, cm, out, ctxnum=uid)
        metas[name] = m
        keep[name] = dict(acqs=cap.acqs, symbols=cap.symbols, flow=fl)
        chk(m['nacq'] == 1, name + ': genau eine Akquisition erwartet')
    metas['two_ab'] = interleave('two_ab', keep['two_a']['flow'], keep['two_b']['flow'], out)
    metas['zero'] = make_zero(out, keep['dlmix_pl'])[1]
    metas['rand'] = make_rand(out, keep['dlmix_pl'])[1]
    metas['func'] = make_func(out, keep['loop6_pl'], keep['dlmix_pl'])[1]
    with open(os.path.join(out, 'sets.txt'), 'w') as f:
        for k, m in metas.items():
            f.write('%s %s\n' % (k, ' '.join('%s=%s' % kv for kv in m.items())))
    for k, m in metas.items():
        print('%-10s %s' % (k, ' '.join('%s=%s' % kv for kv in m.items() if k != 'zero' or kv[0] != 'cases')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
