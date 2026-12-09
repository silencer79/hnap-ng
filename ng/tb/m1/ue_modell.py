#!/usr/bin/env python3
"""ue_modell.py – der alte Empfang des Endgeräts (fpga/model/hnap_fxp, bitgenaues Modell des Bestands-RTL) mit der
Symboltafel symtab_ng1: Sollwerte für den Empfangsteil der Generalprobe M1 und Rechnungen zu einbau_m1.md §7 Nr. 9/10.

Das Bestandsmodell rx_top.UeRx kennt nur die alte Tafel (Piloten nach rx_backend.PILOT_DL, Datenschlitze bei Symbol
17/32/47/62). Hier wird nur die Ablaufsteuerung je Symbol ersetzt (wie hnap_slotctl mit der geladenen Tafel,
fpga_ng/rtl/hnap_slotctl.v:249, 511, 559-565): jedes Symbol läuft durch Lader und Entzerrer, pilot = Tafelbit des
Symbols (DL bzw. DL-SF0), DLCTRL nach Symbol 1, Sync-Info nach (Unterrahmen 0, Symbol 62); die Typen 11/12 (NG_REF,
NG_DATA) haben pilot = 0 und lösen keinen Kanal aus. Sync, Kanalschätzung, Entzerrer, Dekodierung: unverändert aus
fpga/model/hnap_fxp (nur gelesen).

  lauf(i, q)          Abtastwerte s16 (Index 0 = erster Wert nach rx_enable = t_abs 0) -> dict mit
                      sync     Ereignisse von hnap_sync außer 'seek': (kind, n, try, acq, reset)   kind 1 detect … 4 s1
                      n_seek   Zahl der SEEK-Auswertungen ohne Detektion
                      acq      je Akquisition (n, dtheta gefiltert)
                      sym      je verarbeitetem Symbol (rx_sf, rx_sym, pilot, dtheta nach dem Symbol)
                      kan      je Kanal (art 'dlctrl'|'syncinfo', rx_sf, crc_ok, Bytes nach dem Viterbi-Dekoder)
  s0_suche(i, q, …)   Güte der S0-Suche an jeder Abtaststelle (nicht nur im 64er-Raster) – Fehlauslösungen (Nr. 10)
"""
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.normpath(os.path.join(HIER, "..", "..", ".."))
for _p in (os.path.join(WURZEL, "fpga", "model"), os.path.join(WURZEL, "fpga_ng", "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from hnap_fxp import rx_top, rx_backend, sync, crc      # noqa: E402
import gen_symtab_ng                                     # noqa: E402

SYMTAB = gen_symtab_ng.gen_symtab_ng1()
SYMLEN = 68
KIND = {"detect": 1, "s0a": 2, "s0b": 3, "s1": 4}


def tafel_dl(sf, sym):
    w = SYMTAB[(1 if sf == 0 else 0) * 64 + sym]
    return dict(typ=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn=(w >> 4) & 1, first=(w >> 3) & 1,
                last=(w >> 2) & 1)


class UeRxNG(rx_top.UeRx):
    """UeRx mit der Tafel symtab_ng1 (nur _symbol ersetzt)"""

    def __init__(self, userid=1, compat=False, extra_step=False):
        rx_top.UeRx.__init__(self, userid=userid, compat=compat, extra_step=extra_step)
        self.sym_log = []
        self.kan = []

    def _symbol(self, n):
        sym, sf = self.rx_sym, self.rx_sf
        e = tafel_dl(sf, sym)
        pilot = bool(e["pilot"])
        cells, info = self.fe.symbol(self.ctx, n, pilot)
        self.grid[sym] = cells
        self.sym_log.append((sf, sym, int(pilot), self.ctx.dtheta, n))
        res = None
        if e["typ"] == 3 and e["last"]:                       # DLCTRL, letztes Symbol
            res = rx_backend.rx_channel(self.grid, "dlctrl", compat=self.compat, userid=self.userid)
            self.kan.append(("dlctrl", sf, bool(res["crc_ok"]), list(res["dec"]), n))
        elif e["typ"] == 7 and e["last"]:                     # SYNCINFO
            res = rx_backend.rx_channel(self.grid, "syncinfo", compat=self.compat)
            self.kan.append(("syncinfo", sf, bool(res["crc_ok"]), list(res["dec"]), n))
        self.next_end = n + SYMLEN
        self.rx_sym = sym + 1
        if sf == 0 and self.rx_sym == 48:                     # Sync-Folge kommt: Reset, neue Suche
            self.prev_cfo = self.ctx.dtheta
            self.synced = False
            self.fe.sync.reset()
            self.fe.sync.timer = SYMLEN
        if self.rx_sym >= 64:
            self.rx_sym = 0
            self.rx_sf = (sf + 1) % 8


def lauf(i, q, compat=False, extra_step=False):
    u = UeRxNG(compat=compat, extra_step=extra_step)
    u.feed(zip([int(v) for v in i], [int(v) for v in q]))
    ev, n_seek = [], 0
    for e in u.events:
        if e.get("ev") == "seek":
            n_seek += 1
        elif e.get("ev") in KIND:
            ev.append((KIND[e["ev"]], e["abs"], e.get("try", 0), int(e.get("acq", 0)), int(e.get("reset", 0))))
    return dict(sync=ev, n_seek=n_seek, acq=[(a["abs"], a["dtheta"]) for a in u.syncs], sym=u.sym_log, kan=u.kan)


def s0_suche(i, q, von, bis, thr=sync.THR_DET):
    """SEEK-Auswertung des Bestands (sync.py: P über die geraden Träger, Schwelle |P| > 22,4·E) an jeder Abtaststelle
    n in [von, bis) (Fensterende n) – unabhängig vom 64er-Raster der Suche, dessen Lage im Rahmen beliebig ist.
    -> Liste (n, detektiert, |P|/(22,4·E)) ; das Verhältnis > 1 heißt Detektion (aus Mantisse und Exponent gerechnet)."""
    from hnap_fxp import ringbuf, rx_frontend, cordic
    aus = []
    rb = ringbuf.RingBuf()
    for n in range(max(0, von - 64), bis):
        rb.write(n, int(i[n]), int(q[n]))
        if n < von or n < 63:
            continue
        xr, xi, e, en = rx_frontend.load_window(rb, n, None)
        pr, pi = sync.corr_metric(xr, xi, sync.S0_SIGN, 2)
        mr, mi, sh = sync.mant(pr, pi)
        if en == 0:
            aus.append((n, False, 0.0))
            continue
        det, _ = sync.mag_exceeds(mr, mi, sh - 2 * e, thr, en)
        verh = (mr * mr + mi * mi) ** 0.5 * 2.0 ** (sh - 2 * e) * 65536.0 / (thr * en)
        aus.append((n, bool(det), verh))
    return aus
