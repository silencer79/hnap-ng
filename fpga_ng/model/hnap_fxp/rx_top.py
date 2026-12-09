"""
rx_top.py - Festkomma-Golden-Model des gesamten Empfängers (AP-M3): Abtastwerte -> dekodierte Kanäle.
Verbindet rx_frontend (Ringpuffer, Sync, Kanalschätzung, Entzerrer) mit rx_backend (AP-M2) und bildet die
Ablaufsteuerung der Referenz nach (hnap_slotctl, ARCH §6.5):

  UeRx   phy_ue_do_rx / _ue_rx_symbol_cb (H/phy/phy_ue.c:355-447, 564-594):
         Suche -> Epoche (sf 0, sym 62) -> Symbole im 68er-Raster; Pilot-Symbole laut DL-Tabelle, zusätzlich
         (sf 0, sym 62); nach (sf 0, sym 47) Reset und neue Suche (erste SEEK-Auswertung beim nächsten
         Abtastwert, weil der Timer der Referenz auf 68 steht); CFO-Filter cfo = alt + 0,8 (neu - alt) ab dem
         zweiten Sync: dtheta = alt + (((neu - alt) * 13107 + 2^13) >> 14).
         rx_offset = Lage des Abtastwerts s + 1 im 68er-Block der Einspeisung (68, wenn s der letzte ist).
  BsRx   phy_bs_rx_symbol (H/phy/phy_bs.c:548-622): je BS-Symbol 68 Abtastwerte mit (rx_subframe, rx_symbol,
         alloc_user) aus den Kopfzeilen von b0 (= Zuweisung der MAC). RA-Fenster (sf 0, sym >= 48): Suchkontext,
         rach_timing = offset + 68 (rx_symbol - 53), RA-Symbol mit dem aus S1 gewonnenen Timing; nach dem
         Association Request wird der Suchkontext an den Nutzer gebunden, sein FFT-Fenster liegt danach fest
         auf den Abtastwerten 4..67 des BS-Symbols (ARCH §5.4), die NCO-Phase läuft nur über verarbeitete Symbole.
  SyncRun  ofdmframesync allein wie der Modus `synctest` des Harness.

Aufruf als Programm (Erwartungsdateien der Ebene B für AP-24...AP-27, Format D09 §8.2):
    python3 rx_top.py ue <r0_rxin_i12.txt> <ausgabe-verz> [--assign dl_assign.txt] [--userid N] [--mcs N]
    python3 rx_top.py bs <b0_bs_rxin_i12.txt> <ausgabe-verz> [--mcs N] [--userid N]
  schreibt f0_events.txt (Sync-Ereignisse, key=value), f1_R.txt (je Akquisition 40 x 're im' s18, Kopf rexp),
  f2_cells_q.txt (je Symbol 64 x 'I Q' s16.13), f3_ctx.txt (Kontextzustand nach jedem Symbol) und über
  rx_backend.write_expect die Dateien m1...m5 der dekodierten Kanäle.
"""
import os
import sys

try:
    from . import fixed, nco, vecio, sync, chest, eq_track, rx_frontend, rx_backend, crc
except ImportError:
    import fixed, nco, vecio, sync, chest, eq_track, rx_frontend, rx_backend, crc

SYMLEN = 68
SF_SMP = 64 * SYMLEN
CFO_FILT = 13107             # 0,8 * 2^14


def cfo_filter(prev, new):
    return fixed.wrap(prev + (((new - prev) * CFO_FILT + (1 << 13)) >> 14), 32)


class _Base:
    def __init__(self, compat, extra_step, cfo_raster=False):
        self.fe = rx_frontend.Frontend(cfo_raster=cfo_raster)
        self.compat = compat
        self.extra_step = extra_step
        self.events = []         # Sync- und Symbol-Ereignisse
        self.acqs = []           # je Akquisition dict(abs, est, ...)
        self.symbols = []        # je Symbol dict(abs, cells, ...)
        self.channels = []       # dekodierte Kanäle (rx_backend-Format)
        self.n = 0

    def _sym_event(self, role, n, ctx, pilot, info):
        ev = dict(abs=n, ev='sym', role=role, pilot=int(pilot), nsym=ctx.nsym, p0=ctx.p0, p1=ctx.p1, g0=ctx.g0,
                  g1=ctx.g1, dtheta=ctx.dtheta, theta=ctx.theta, last_pilot=ctx.last_pilot)
        if info:
            ev['corr'] = info['corr']
        self.events.append(ev)


class UeRx(_Base):
    def __init__(self, userid=2, assign=None, default_mcs=0, compat=True, extra_step=True, block=SYMLEN,
                 cfo_raster=False):
        _Base.__init__(self, compat, extra_step, cfo_raster)
        self.userid = userid
        self.assign = assign or {}
        self.default_mcs = default_mcs
        self.block = block
        self.ctx = None
        self.synced = False
        self.has_synced_once = False
        self.prev_cfo = 0
        self.rx_sym = 0
        self.rx_sf = 0
        self.next_end = None
        self.grid = [[(0, 0)] * 64 for _ in range(64)]
        self.dl_asg = [0] * 4
        self.syncs = []          # dict(abs = s, rx_offset, dtheta)

    def feed(self, samples):
        """samples: Folge (i, q) s16.15."""
        fe = self.fe
        for i, q in samples:
            n = self.n
            fe.write(n, i, q)
            if not self.synced:
                ev = fe.sync.step(n)
                if ev is not None:
                    ev['role'] = 'ue'
                    self.events.append(ev)
                    if ev['ev'] == 's1' and ev['acq']:
                        self._acquired(n)
            elif n == self.next_end:
                self._symbol(n)
            self.n = n + 1

    def _acquired(self, s):
        off = (s + 1) % self.block
        extra = self.extra_step and off != 0
        coarse = self.fe.sync.acq['dtheta']
        dth = cfo_filter(self.prev_cfo, coarse) if self.has_synced_once else coarse
        self.ctx = self.fe.acquire(extra, dth)
        if not self.has_synced_once:
            self.has_synced_once = True
            self.prev_cfo = coarse
        self.synced = True
        self.rx_sym = 62
        self.rx_sf = 0
        self.next_end = s + SYMLEN
        rec = dict(abs=s, rx_offset=off if off else self.block, dtheta=dth, coarse=coarse, est=self.ctx.est)
        self.syncs.append(rec)
        self.acqs.append(rec)

    def _symbol(self, n):
        sym, sf = self.rx_sym, self.rx_sf
        pilot = bool(rx_backend.PILOT_DL[sym]) or (sf == 0 and sym == 62)
        cells, info = self.fe.symbol(self.ctx, n, pilot)
        self._sym_event('ue', n, self.ctx, pilot, info)
        blk = n // SYMLEN
        key = (blk // 64, blk % 64)
        self.symbols.append(dict(abs=n, sf=key[0], sym=key[1], rx_subframe=sf, rx_symbol=sym, cells=cells))
        self.grid[sym] = cells
        res = None
        if sym == 1:
            res = rx_backend.rx_channel(self.grid, 'dlctrl', compat=self.compat, userid=self.userid)
            self.dl_asg = res['assign'][0]
        elif sym in (17, 32, 47, 62):
            slot = (sym - 17) // 15
            if slot == 3 and sf == 0:
                res = rx_backend.rx_channel(self.grid, 'syncinfo', compat=self.compat)
            elif self.dl_asg[slot] != crc.NOT_ASSIGNED:
                mcs = 0
                if self.dl_asg[slot] == crc.UE_ASSIGNED:
                    a = self.assign.get((n - SYMLEN * sym - (SYMLEN - 1)) // SF_SMP)
                    mcs = a['mcs'][slot] if a is not None and a['mcs'][slot] >= 0 else self.default_mcs
                res = rx_backend.rx_channel(self.grid, 'dlslot', slot, mcs, self.compat)
        if res is not None:
            res.update(key=key, sf=key[0], sym=key[1], rx_subframe=sf, rx_symbol=sym, abs=n)
            self.channels.append(res)
        self.next_end = n + SYMLEN
        self.rx_sym = sym + 1
        if sf == 0 and self.rx_sym == 48:                     # Sync-Folge kommt: Reset, neue Suche
            self.prev_cfo = self.ctx.dtheta
            self.synced = False
            self.fe.sync.reset()
            self.fe.sync.timer = SYMLEN                       # ofdmframesync.c:910 nach dem Reset im Callback
        if self.rx_sym >= 64:
            self.rx_sym = 0
            self.rx_sf = (sf + 1) % 8


class BsRx(_Base):
    def __init__(self, ul_mcs=0, userid=2, compat=True, extra_step=True, cfo_raster=False):
        _Base.__init__(self, compat, extra_step, cfo_raster)
        self.ul_mcs = ul_mcs
        self.bind_userid = userid
        self.users = {}          # userid -> Ctx
        self.search = False      # Suchkontext vorhanden (fs_rach != NULL)
        self.rach_ctx = None
        self.rach_end = None
        self.rach_timing = None
        self.prev_alloc = 0
        self.grid = [[(0, 0)] * 64 for _ in range(64)]
        self.rach = []           # dict(abs, rach_timing, crc_ok, userid)

    def feed_symbol(self, rx_sf, rx_sym, alloc_user, samples):
        """Ein BS-Symbol: 68 Abtastwerte (i, q) s16.15."""
        assert len(samples) == SYMLEN
        fe = self.fe
        base = self.n
        for j, (i, q) in enumerate(samples):
            fe.write(base + j, i, q)
        self.n = base + SYMLEN
        if rx_sf == 0 and rx_sym == 48:                       # RA-Fenster beginnt: Suchkontext neu / Reset
            fe.sync.reset()
            self.search = True
            self.rach_ctx = None
        if rx_sf == 0 and rx_sym >= 48:
            if self.search and self.rach_ctx is None:
                for j in range(SYMLEN):
                    n = base + j
                    ev = fe.sync.step(n)
                    if ev is None:
                        continue
                    ev['role'] = 'rach'
                    self.events.append(ev)
                    if ev['ev'] == 's1' and ev['acq']:
                        off = j + 1
                        self.rach_timing = off + SYMLEN * (rx_sym - 53)
                        self.rach_ctx = fe.acquire(self.extra_step and off != SYMLEN)
                        self.acqs.append(dict(abs=n, est=self.rach_ctx.est, rach_timing=self.rach_timing,
                                              dtheta=self.rach_ctx.dtheta))
                        # Rest des Symbols geht an execute; das RA-Symbol endet bei s + 68
                        self.rach_end = n + SYMLEN
                        break
            elif self.search:
                # folgende BS-Symbole: rach_timing <= 0 -> 68 Abtastwerte, sonst rach_timing % 68
                nfeed = SYMLEN if self.rach_timing <= 0 else self.rach_timing % SYMLEN
                if base <= self.rach_end < base + nfeed:
                    self._rach_symbol(self.rach_end)
        else:
            ctx = self.users.get(alloc_user)
            if ctx is not None:
                if rx_sym == 0 or self.prev_alloc == 0:
                    ctx.reset_soft()
                pilot = bool(rx_backend.PILOT_UL[rx_sym])
                if pilot:
                    ctx.reset_pn()
                end = base + SYMLEN - 1
                cells, info = fe.symbol(ctx, end, pilot, n_ref=base)
                self._sym_event('user%d' % alloc_user, end, ctx, pilot, info)
                blk = base // SYMLEN
                key = (blk // 64, blk % 64)
                self.symbols.append(dict(abs=end, sf=key[0], sym=key[1], rx_subframe=rx_sf, rx_symbol=rx_sym,
                                         alloc_user=alloc_user, cells=cells))
                self.grid[rx_sym] = cells
                res = None
                last = {13: 0, 28: 1, 47: 2, 62: 3}
                if rx_sym in last:
                    res = rx_backend.rx_channel(self.grid, 'ulslot', last[rx_sym], self.ul_mcs, self.compat)
                elif rx_sym in (30, 32):
                    res = rx_backend.rx_channel(self.grid, 'ulctrl', (rx_sym - 30) // 2, compat=self.compat)
                if res is not None:
                    res.update(key=key, sf=key[0], sym=key[1], rx_subframe=rx_sf, rx_symbol=rx_sym, abs=end,
                               user=alloc_user)
                    self.channels.append(res)
        self.prev_alloc = alloc_user

    def _rach_symbol(self, n):
        ctx = self.rach_ctx
        cells, info = self.fe.symbol(ctx, n, True)
        self._sym_event('rach', n, ctx, True, info)
        self.search = False                                    # fs_rach = NULL in jedem Fall
        rec = dict(abs=n, rach_timing=self.rach_timing, crc_ok=False, userid=None, cells=cells)
        self.rach.append(rec)
        if self.rach_timing < 0:                               # zu früh gesendet: verworfen (phy_bs.c:407-412)
            return
        res = rx_backend.rx_channel([cells], 'rach', compat=self.compat)
        blk = n // SYMLEN
        res.update(key=(blk // 64, blk % 64), sf=blk // 64, sym=blk % 64, abs=n, rach_timing=self.rach_timing)
        self.channels.append(res)
        rec['crc_ok'] = res['crc_ok']
        if res['crc_ok']:
            rec['userid'] = self.bind_userid
            self.users[self.bind_userid] = ctx                 # CTX_CMD "binden": Fensterlage nicht übernommen


class SyncRun(_Base):
    """ofdmframesync allein: Suche, danach Symbole mit Piloten (wie `synctest`)."""

    def __init__(self, extra_step=True, cfo_raster=False):
        _Base.__init__(self, True, extra_step, cfo_raster)
        self.ctx = None
        self.off = -1
        self.next_end = None

    def feed(self, samples):
        fe = self.fe
        nlast = len(samples) - 1
        for i, q in samples:
            n = self.n
            fe.write(n, i, q)
            if self.ctx is None:
                ev = fe.sync.step(n)
                if ev is not None:
                    self.events.append(ev)
                    if ev['ev'] == 's1' and ev['acq']:
                        self.ctx = fe.acquire(self.extra_step and n != nlast)
                        self.off = n + 1
                        self.next_end = n + SYMLEN
                        self.acqs.append(dict(abs=n, est=self.ctx.est, dtheta=self.ctx.dtheta))
            elif n == self.next_end:
                cells, info = fe.symbol(self.ctx, n, True)
                self._sym_event('run', n, self.ctx, True, info)
                self.symbols.append(dict(abs=n, cells=cells))
                self.next_end = n + SYMLEN
            self.n = n + 1


# ---------------------------------------------------------------------------------------------- Vektorsätze
def read_i12(fn):
    """r0/a0/b0/x0-Datei -> Liste (kopf, [(i, q) s16.15])."""
    return [(h, [(a << 4, b << 4) for a, b in d]) for h, d in vecio.read_records(fn, vecio.INTS)]


def run_ue(r0, assign=None, userid=2, default_mcs=0, compat=True, extra_step=True, cfo_raster=False):
    rx = UeRx(userid, assign, default_mcs, compat, extra_step, cfo_raster=cfo_raster)
    for _, d in read_i12(r0):
        rx.feed(d)
    return rx


def run_bs(b0, ul_mcs=0, userid=2, compat=True, extra_step=True, cfo_raster=False):
    rx = BsRx(ul_mcs, userid, compat, extra_step, cfo_raster)
    for h, d in read_i12(b0):
        rx.feed_symbol(int(h['bs_rx_subframe']), int(h['bs_rx_symbol']), int(h['alloc_user']), d)
    return rx


def write_expect(rx, outdir):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'f0_events.txt'), 'w') as f:
        for ev in rx.events:
            f.write(' '.join('%s=%s' % (k, ','.join(map(str, v)) if isinstance(v, tuple) else v)
                             for k, v in ev.items()) + '\n')
    vecio.write_records(os.path.join(outdir, 'f1_R.txt'),
                        [([('abs', a['abs']), ('rexp', a['est']['rexp']), ('dtheta', a['dtheta'])], a['est']['R'])
                         for a in rx.acqs])
    vecio.write_records(os.path.join(outdir, 'f2_cells_q.txt'),
                        [([(k, s[k]) for k in ('abs', 'sf', 'sym', 'rx_subframe', 'rx_symbol') if k in s], s['cells'])
                         for s in rx.symbols])
    with open(os.path.join(outdir, 'f3_ctx.txt'), 'w') as f:
        for ev in rx.events:
            if ev['ev'] == 'sym':
                f.write(' '.join('%s=%s' % kv for kv in ev.items()) + '\n')
    rx_backend.write_expect(rx.channels, outdir)


def main(argv):
    if len(argv) < 4 or argv[1] not in ('ue', 'bs'):
        sys.stderr.write(__doc__)
        return 2
    opt = dict(userid=2, mcs=0, assign=None)
    a = argv[4:]
    while a:
        o = a.pop(0)
        if o == '--assign': opt['assign'] = vecio.load_dl_assign(a.pop(0))
        elif o == '--userid': opt['userid'] = int(a.pop(0))
        elif o == '--mcs': opt['mcs'] = int(a.pop(0))
        else:
            sys.stderr.write('unbekannte Option %s\n' % o); return 2
    if argv[1] == 'ue':
        rx = run_ue(argv[2], opt['assign'], opt['userid'], opt['mcs'])
    else:
        rx = run_bs(argv[2], opt['mcs'], opt['userid'])
    write_expect(rx, argv[3])
    print('rx_top: %d Akquisitionen, %d Symbole, %d Kanäle, %d mit CRC-Fehler -> %s' % (
        len(rx.acqs), len(rx.symbols), len(rx.channels), sum(not c['crc_ok'] for c in rx.channels), argv[3]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
