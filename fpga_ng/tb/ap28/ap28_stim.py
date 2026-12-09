#!/usr/bin/env python3
"""
ap28_stim.py - AP-28: Empfangsstroeme der BS (I12 je Abtastwert + Kopf je BS-Symbol) fuer tb_ap28.v und
das Golden-Model (rx_top.BsRx).

Zeitachse (wie die loop-Saetze, D09 §8): Abtastwert t = 0 ist der erste Wert von BS-RX (Frame -1, sf 7,
sym 30) - so steht die Zeitbasis mit RX_OFFSET_SMP = 0 (rx = tx - 34*68). BS-Symbol r umfasst
t = 68 r ... 68 r + 67; globaler Symbolindex G = 478 + r, Frame F = G // 512 - 1, sf = (G // 64) % 8,
sym = G % 64. Schluessel eines RX-Subframes: key = (r + 30) // 64 = 8 (F + 1) + sf - 7.

Quellen:
  C-TX   ref/vectors/ul_rach/s7_time_i16.txt (Association Request rachuserid 7, try 0) und
         ref/vectors/ul_mix/s7_time_i16.txt (assoziiertes UE, 16 Subframes): Spalten I12 Q12.
  Model-TX  model/hnap_fxp/tx.py (AP-M1; reproduziert ul_rach exakt): Association Request beliebiger
         rachuserid, UL-Slots mit Zufallsdaten (+ CRC16), ULCTRL (2 Bytes + CRC8).
Ein UE-Signal liegt mit Verzoegerung D (Abtastwerte, ganzzahlig), Verstaerkung g und CFO w
(rad/Abtastwert, Phase = w * t ueber die absolute Zeit) an; g = 1, w = 0: I12 = I16 >> 4 wie die
Referenz, sonst round(g * rot(I16) / 16). Summe, auf 12 bit begrenzt.
"""
import cmath
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'model', 'hnap_fxp'))

import vecio     # noqa: E402
import tx        # noqa: E402
import crc       # noqa: E402

SYMLEN = 68
G0 = 478                      # G des ersten Abtastwerts (sf 7, sym 30 von Frame -1)
VEC = os.path.join(ROOT, 'ref', 'vectors')


def g_of(frame, sf, sym):
    return 512 * (frame + 1) + 64 * sf + sym


def t_of(frame, sf, sym):
    return (g_of(frame, sf, sym) - G0) * SYMLEN


def key_of(frame, sf):
    return 8 * (frame + 1) + sf - 7


def rx_pos(r):
    """BS-Symbol r -> (frame, sf, sym)."""
    g = G0 + r
    return g // 512 - 1, (g // 64) % 8, g % 64


def slot_syms(slot):
    first = 15 * slot + (4 if slot >= 2 else 0)
    return list(range(first, first + 14))


def sym_alloc(asg, sym):
    """Zuweisung des Symbols sym aus asg = [ul0..ul3, uc0, uc1] (ul_symbol_alloc der Referenz)."""
    for s in range(4):
        if sym in slot_syms(s):
            return asg[s]
    if sym in (30, 32):
        return asg[4 + (sym - 30) // 2]
    return 0


def slot_of_sym(sym):
    for s in range(4):
        if sym in slot_syms(s):
            return s
    return None


# ------------------------------------------------------------------------------------------------ C-TX
def load_s7_i12(setdir):
    """-> {(sf, sym): [(i12, q12) * 68]} aus s7_time_i16.txt (Spalten 3/4)."""
    out = {}
    for h, d in vecio.read_records(os.path.join(setdir, 's7_time_i16.txt'), vecio.INTS):
        out[(int(h['sf']), int(h['sym']))] = [(r[2], r[3]) for r in d]
    return out


# ------------------------------------------------------------------------------------------------ Model-TX
def ra_symbols(uid, try_cnt=0):
    """Association Request (UL-Subframe 0, Symbole 50...53) -> {sym: [(i16, q16) * 68]}."""
    otx = tx.OfdmTx()
    st = tx.encode_channel('rach', tx.assoc_req_bytes(uid, try_cnt))
    g = {}
    tx.place(g, [53], tx.PILOT_UL, st['s4'], st['bps'], force_pilot=True)
    cells = {k: v for (_s, k), v in g.items()}
    out = {50: otx.symbol('S0a', True, {})['i16'], 51: otx.symbol('S0b', False, {})['i16'],
           52: otx.symbol('S1', False, {})['i16'], 53: otx.symbol('pilot', False, cells)['i16']}
    return out, tx.assoc_req_bytes(uid, try_cnt)


def data_bytes(rng, n):
    b = [rng.randrange(256) for _ in range(n - 2)]
    c = crc.crc16(b)
    return b + [(c >> 8) & 0xFF, c & 0xFF]


def ctrl_bytes(rng):
    b = [rng.randrange(256) for _ in range(2)]
    return b + [crc.crc8(b)]


def slot_symbols(slot, mcs, data):
    """UL-Datenslot -> {sym: [(i16, q16) * 68]} (PN-Reset je Pilot-Symbol, H/phy/phy_ue.c:541)."""
    otx = tx.OfdmTx()
    st = tx.encode_channel('ulslot', data, mcs)
    grid = {}
    syms = tx.slot_symbols('ulslot', slot)
    tx.place(grid, syms, tx.PILOT_UL, st['s4'], st['bps'])
    out = {}
    for sym in syms:
        pil = tx.PILOT_UL[sym] == 1
        cells = {k: v for (s, k), v in grid.items() if s == sym}
        out[sym] = otx.symbol('pilot' if pil else 'nopilot', pil, cells)['i16']
    return out


def ulctrl_symbols(c, data):
    otx = tx.OfdmTx()
    st = tx.encode_channel('ulctrl', data)
    grid = {}
    sym = 30 + 2 * c
    tx.place(grid, [sym], tx.PILOT_UL, st['s4'], st['bps'])
    cells = {k: v for (s, k), v in grid.items() if s == sym}
    return {sym: otx.symbol('pilot', True, cells)['i16']}


# ------------------------------------------------------------------------------------------------ Strom
class Stream:
    """BS-Empfangsstrom ab t = 0 (sf 7, sym 30 von Frame -1) mit nsym BS-Symbolen."""

    def __init__(self, nsym):
        self.nsym = nsym
        self.acc = [[0, 0] for _ in range(nsym * SYMLEN)]
        self.asg = {}             # key -> [ul0..ul3, uc0, uc1]
        self.mcs = {}             # key -> [m0..m3] (USERTAB.ul_mcs zum Slotende)
        self.tx_chan = []         # gesendete Kanaele: dict(kind, frame, sf, slot, user, mcs, bytes)

    def add_i12(self, t0, sym68):
        for j, (i, q) in enumerate(sym68):
            t = t0 + j
            if 0 <= t < len(self.acc):
                self.acc[t][0] += i
                self.acc[t][1] += q

    def add_i16(self, t0, sym68, gain=1.0, cfo=0.0):
        for j, (i, q) in enumerate(sym68):
            t = t0 + j
            if not (0 <= t < len(self.acc)):
                continue
            if gain == 1.0 and cfo == 0.0:
                a, b = i >> 4, q >> 4
            else:
                z = complex(i, q) * gain * cmath.exp(1j * cfo * t) / 16.0
                a, b = int(round(z.real)), int(round(z.imag))
            self.acc[t][0] += a
            self.acc[t][1] += b

    def ue_syms(self, frame, sf, syms, delay, gain=1.0, cfo=0.0, i12=False):
        """syms = {UL-Symbol: 68 Werte}; UL-Symbol u von (frame, sf) liegt bei BS-RX (frame, sf, u)."""
        for u, d in syms.items():
            t0 = t_of(frame, sf, u) + delay
            if i12:
                self.add_i12(t0, d)
            else:
                self.add_i16(t0, d, gain, cfo)

    def set_asg(self, frame, sf, asg, mcs=None):
        k = key_of(frame, sf)
        self.asg[k] = list(asg)
        if mcs is not None:
            self.mcs[k] = list(mcs)

    def samples(self):
        out = []
        for a, b in self.acc:
            out.append((max(-2048, min(2047, a)), max(-2048, min(2047, b))))
        return out

    def headers(self):
        h = []
        for r in range(self.nsym):
            fr, sf, sym = rx_pos(r)
            k = (r + 30) // 64
            a = self.asg.get(k, [0] * 6)
            h.append(dict(bs_rx_subframe=sf, bs_rx_symbol=sym, alloc_user=sym_alloc(a, sym), frame=fr, key=k))
        return h


def nsym_until(frame, sf, sym):
    return g_of(frame, sf, sym) - G0 + 1


# ------------------------------------------------------------------------------------------------ Faelle
def ra_case(D, data=False, tail=None):
    """Association Request aus ul_rach (C-TX) in Frame 0 mit Verzoegerung D; optional danach ein
    UL-Datenslot (sf 2, Slot 0, MCS 3) und ULCTRL 0 (sf 2) des gebundenen Nutzers 2 mit Restverzoegerung
    0 (UE hat TA = D uebernommen)."""
    end = tail or ((0, 3, 4) if data else (0, 1, 8))
    st = Stream(nsym_until(*end))
    ra = load_s7_i12(os.path.join(VEC, 'ul_rach'))
    st.ue_syms(0, 0, {u: ra[(0, u)] for u in range(64)}, D, i12=True)
    st.tx_chan.append(dict(kind='rach', frame=0, sf=0, slot=0, user=0, mcs=0, bytes=[0x07, 0x00, 0xE6]))
    if data:
        rng = random.Random(1000 + D)
        b = data_bytes(rng, tx.MCS[3]['tbs'])
        st.ue_syms(0, 2, slot_symbols(0, 3, b), 0)
        st.tx_chan.append(dict(kind='ulslot', frame=0, sf=2, slot=0, user=2, mcs=3, bytes=b))
        c = ctrl_bytes(rng)
        st.ue_syms(0, 2, ulctrl_symbols(0, c), 0)
        st.tx_chan.append(dict(kind='ulctrl', frame=0, sf=2, slot=0, user=2, mcs=0, bytes=c))
        st.set_asg(0, 2, [2, 0, 0, 0, 2, 0], [3, 0, 0, 0])
    return st


def rac_case(D):
    """Association Request (Model-TX, rachuserid 7 -> 07 00 e6) mit Verzoegerung D, Pegel 0,8 und CFO
    +0,02 rad/Abtastwert; danach Datenslot (sf 2, Slot 0, MCS 2) und ULCTRL 0 desselben UE mit
    Restverzoegerung 0 und demselben CFO (Phase laeuft durch). Prueft COMPAT.nco_extra_step bei
    Akquisition am Symbolende (D = 0, 68) mit von 0 verschiedener Grobschaetzung."""
    st = Stream(nsym_until(0, 3, 4))
    g, w = 0.8, 0.02
    syms, b = ra_symbols(7)
    st.ue_syms(0, 0, syms, D, g, w)
    st.tx_chan.append(dict(kind='rach', frame=0, sf=0, slot=0, user=0, mcs=0, bytes=b))
    rng = random.Random(500 + D)
    d = data_bytes(rng, tx.MCS[2]['tbs'])
    st.ue_syms(0, 2, slot_symbols(0, 2, d), 0, g, w)
    st.tx_chan.append(dict(kind='ulslot', frame=0, sf=2, slot=0, user=2, mcs=2, bytes=d))
    c = ctrl_bytes(rng)
    st.ue_syms(0, 2, ulctrl_symbols(0, c), 0, g, w)
    st.tx_chan.append(dict(kind='ulctrl', frame=0, sf=2, slot=0, user=2, mcs=0, bytes=c))
    st.set_asg(0, 2, [2, 0, 0, 0, 2, 0], [2, 0, 0, 0])
    return st


def beyond_case():
    """Frame 0: Association Request mit D = 700 (RA-Symbol endet nach dem RA-Fenster -> verworfen);
    Frame 1: D = 3 (wird erkannt, Suchkontext am Fensterbeginn zurueckgesetzt, gebunden); danach Datenslot.
    Frame 2: Association Request eines zweiten UE (Model-TX, rachuserid 11) mit D = 690 - Akquisition in
    Symbol 63, RA-Symbol verworfen; unmittelbar danach (sf 1, Slot 0 und ULCTRL 0) sendet der gebundene Nutzer 2:
    Reihenfolge spaete Akquisition -> Kanalschaetzung -> Nutzersymbole."""
    st = Stream(nsym_until(2, 3, 4))
    ra = load_s7_i12(os.path.join(VEC, 'ul_rach'))
    st.ue_syms(0, 0, {u: ra[(0, u)] for u in range(64)}, 700, i12=True)
    st.ue_syms(1, 0, {u: ra[(0, u)] for u in range(64)}, 3, i12=True)
    st.tx_chan.append(dict(kind='rach', frame=1, sf=0, slot=0, user=0, mcs=0, bytes=[0x07, 0x00, 0xE6]))
    rng = random.Random(77)
    b = data_bytes(rng, tx.MCS[1]['tbs'])
    st.ue_syms(1, 2, slot_symbols(1, 1, b), 0)
    st.tx_chan.append(dict(kind='ulslot', frame=1, sf=2, slot=1, user=2, mcs=1, bytes=b))
    st.set_asg(1, 2, [0, 2, 0, 0, 0, 0], [0, 1, 0, 0])
    syms, _ = ra_symbols(11)
    st.ue_syms(2, 0, syms, 690, 0.7, 0.003)
    b = data_bytes(rng, tx.MCS[2]['tbs'])
    st.ue_syms(2, 1, slot_symbols(0, 2, b), 0)
    st.tx_chan.append(dict(kind='ulslot', frame=2, sf=1, slot=0, user=2, mcs=2, bytes=b))
    c = ctrl_bytes(rng)
    st.ue_syms(2, 1, ulctrl_symbols(0, c), 0)
    st.tx_chan.append(dict(kind='ulctrl', frame=2, sf=1, slot=0, user=2, mcs=0, bytes=c))
    st.set_asg(2, 1, [2, 0, 0, 0, 2, 0], [2, 0, 0, 0])
    return st


def neg_case(D):
    """zu fruehes UE: Association Request mit D < 0 (rach_timing < 0); die Testbench bindet blind, die PL
    darf nicht binden. Danach sendet das UE trotzdem einen Datenslot und ULCTRL (sf 2), die der BS
    zugewiesen sind -> kein Empfang."""
    st = ra_case(D, data=True)
    return st


def two_case():
    """Zwei Nutzer (Model-TX): Frame 0 RA von UE A (rachuserid 5, D = 2, g = 1), Frame 1 RA von UE B
    (rachuserid 9, D = 7, g = 0,5, CFO +0,01 rad/Abtastwert) -> Nutzer 2 und 3. Frame 2: UL-Daten in
    benachbarten Slots (Slot 0 / 1 / 2 / 3 abwechselnd A/B), ULCTRL 0/1, Restverzoegerung 0 (TA
    uebernommen). In sf 0 von Frame 2 ist Slot 3 (im RA-Fenster) Nutzer 2 zugewiesen und UE A sendet
    dort - kein Empfang."""
    st = Stream(nsym_until(2, 7, 63) + 40)
    ue = {2: dict(rid=5, D=2, g=1.0, w=0.0, mcs=2), 3: dict(rid=9, D=7, g=0.5, w=0.01, mcs=5)}
    for f, u in ((0, 2), (1, 3)):
        p = ue[u]
        syms, b = ra_symbols(p['rid'])
        st.ue_syms(f, 0, syms, p['D'], p['g'], p['w'])
        st.tx_chan.append(dict(kind='rach', frame=f, sf=0, slot=0, user=0, mcs=0, bytes=b))
    rng = random.Random(4242)
    plan = {0: [2, 0, 0, 2, 0, 0], 1: [2, 3, 3, 2, 2, 3], 2: [3, 2, 2, 3, 3, 2], 3: [2, 3, 0, 0, 0, 0],
            4: [0, 0, 2, 3, 2, 0], 5: [3, 2, 3, 2, 0, 3], 6: [2, 3, 2, 3, 3, 0], 7: [3, 3, 2, 2, 2, 2]}
    for sf in range(8):
        a = plan[sf]
        mcs = [ue[u]['mcs'] if u else 0 for u in a[:4]]
        st.set_asg(2, sf, a, mcs)
        for s in range(4):
            u = a[s]
            if not u:
                continue
            p = ue[u]
            b = data_bytes(rng, tx.MCS[p['mcs']]['tbs'])
            st.ue_syms(2, sf, slot_symbols(s, p['mcs'], b), 0, p['g'], p['w'])
            st.tx_chan.append(dict(kind='ulslot', frame=2, sf=sf, slot=s, user=u, mcs=p['mcs'], bytes=b,
                                   ra_window=(sf == 0 and s == 3)))
        for c in range(2):
            u = a[4 + c]
            if not u:
                continue
            p = ue[u]
            b = ctrl_bytes(rng)
            st.ue_syms(2, sf, ulctrl_symbols(c, b), 0, p['g'], p['w'])
            st.tx_chan.append(dict(kind='ulctrl', frame=2, sf=sf, slot=c, user=u, mcs=0, bytes=b))
    return st


def ulmix_case():
    """C-TX: Frame 0 Association Request aus ul_rach (D = 0), Frames 1 und 2 das assoziierte UE aus ul_mix
    (16 Subframes, MCS je Slot aus s1_fecin_bytes, ULCTRL in sf 1/5/9/13)."""
    st = Stream(nsym_until(2, 7, 63) + 40)
    ra = load_s7_i12(os.path.join(VEC, 'ul_rach'))
    st.ue_syms(0, 0, {u: ra[(0, u)] for u in range(64)}, 0, i12=True)
    st.tx_chan.append(dict(kind='rach', frame=0, sf=0, slot=0, user=0, mcs=0, bytes=[0x07, 0x00, 0xE6]))
    d = os.path.join(VEC, 'ul_mix')
    mx = load_s7_i12(d)
    for j in range(16):
        st.ue_syms(1 + j // 8, j % 8, {u: mx[(j, u)] for u in range(64)}, 0, i12=True)
    asg = {}
    for h, b in vecio.read_records(os.path.join(d, 's1_fecin_bytes.txt'), vecio.HEXB):
        j = int(h['sf'])
        if j >= 16:                     # Kanal fuer Subframe 16 steht in s1, gesendet (s7) sind nur 0...15
            continue
        a = asg.setdefault(j, ([0] * 6, [0] * 4))
        if h['kind'] == 'ulslot':
            s = int(h['slot'])
            a[0][s] = 2
            a[1][s] = int(h['mcs'])
            st.tx_chan.append(dict(kind='ulslot', frame=1 + j // 8, sf=j % 8, slot=s, user=2, mcs=int(h['mcs']),
                                   bytes=b))
        elif h['kind'] == 'ulctrl':
            c = int(h['slot'])
            a[0][4 + c] = 2
            st.tx_chan.append(dict(kind='ulctrl', frame=1 + j // 8, sf=j % 8, slot=c, user=2, mcs=0, bytes=b))
    for j, (a, m) in asg.items():
        st.set_asg(1 + j // 8, j % 8, a, m)
    return st
