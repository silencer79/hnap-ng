#!/usr/bin/env python3
"""ap16_model.py - Sollwerte und Stimuli fuer tb/ap16 (hnap_timebase, hnap_ptt).

Aufruf:  ap16_model.py <fpga-wurzel> <build-verzeichnis> [szenario ...]

Zwei unabhaengige Quellen fuer die Sollwerte:

Ebene A (C-Vektoren): die PTT-Folge wird direkt aus REF/vectors/ul_mix/ul_symbol_alloc.txt
  (Marken NOT_USED/DATA/PTT_UP/PTT_DOWN, phy_config.h:74) bzw. aus den Kopfzeilen von
  ul_rach/s7_time_i16.txt und der Spalte "written" abgeleitet (Funktion level_a) - ohne das
  Modell des Moduls. Das Raster (68/64/8, DL_UL_SHIFT 34) stammt aus cfg.txt der Vektoren.

Ebene B (Modell): Timebase rechnet hier in ganzen Abtastwerten (Position = Grundzaehler +
  Versatz, divmod), nicht in der gemischten Darstellung des RTL. Daraus entstehen die
  Zaehlerstaende, Ereignisse, Spruenge und (ueber Ptt) die PTT-Folge je Abtastwert.

Dateien je Szenario <s>: <s>.prog.hex (Stimulus), <s>.plan.hex (Belegung je Symbol),
<s>.a/b/c/d.hex (Sollstroeme je Abtastwert), <s>.pa.hex (Ebene-A-PTT im Fenster), <s>.meta.
"""
import os
import sys

# ---------------------------------------------------------------- Stimulus-Befehle
(OP_ROLE, OP_RUN, OP_RXOFF, OP_ULOFF, OP_TA, OP_PTT, OP_COMPAT, OP_EPOCH, OP_SCHED, OP_PLAN, OP_PAUSE,
 OP_QUIET) = range(1, 13)
INIT = 0xFFFFFFFF
LOST_CLKS = 4096

NOT_USED, DATA, PTT_UP, PTT_DOWN = 0, 1, 2, 3
# Symboltypen (docs/abweichungen/ap01.md §3), die ein Sendesymbol sind
TX_TYPES = (2, 4, 5, 6, 8, 9)
T_ULCTRL = 8


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def read_cfg(path):
    cfg = {}
    for line in open(path):
        p = line.split()
        if len(p) == 2 and not line.startswith('#'):
            cfg[p[0]] = p[1]
    return cfg


class Raster:
    def __init__(self, cfg):
        self.sym_len = int(cfg['nfft']) + int(cfg['cp_len'])          # 68
        self.sf_len = int(cfg['SUBFRAME_LEN'])                        # 64
        self.fr_len = int(cfg['FRAME_LEN'])                           # 8
        self.shift = int(cfg['DL_UL_SHIFT'])                          # 34
        self.nsym = self.sf_len * self.fr_len                         # 512
        self.F = self.nsym * self.sym_len                             # 34816
        self.MOD = 65536 * self.F

    def split(self, tot):
        tot %= self.MOD
        frame, lin = divmod(tot, self.F)
        sf, r = divmod(lin, self.sf_len * self.sym_len)
        sym, smp = divmod(r, self.sym_len)
        return frame, sf, sym, smp


# ---------------------------------------------------------------- Ebene A: PTT aus dem Vektor
def level_a(marks, lead, tail, compat, sym_len):
    """marks: zyklische Liste der Marken je Symbol. Liefert (on[t], S[k], R[k], uncovered)."""
    K = len(marks)
    R = [0] * K
    r = 0
    for _ in range(2):                       # zweiter Durchlauf = eingeschwungen
        for k in range(K):
            if marks[k] == PTT_UP:
                r = 1
            elif marks[k] == PTT_DOWN:
                r = 0
            R[k] = r
    if compat:
        S = [R[k - 1] & R[k] for k in range(K)]
    else:
        S = [1 if (marks[k] == DATA or (marks[k - 1] == DATA and marks[(k + 1) % K] == DATA)) else 0
             for k in range(K)]
    T = K * sym_len
    on = bytearray(T)
    for k in range(K):
        if S[k]:
            for t in range(k * sym_len - lead, k * sym_len + sym_len + tail):
                on[t % T] = 1
    # Referenzfolge: ein ab PTT_UP-Symbol, aus ab PTT_DOWN-Symbol
    ref = bytearray(T)
    for k in range(K):
        if R[k]:
            for t in range(k * sym_len, (k + 1) * sym_len):
                ref[t] = 1
    return on, S, R, ref


def coverage(marks, on, lead, tail, sym_len):
    """Zahl der DATA-Symbole, davon mit Vor-/Nachlauf vollstaendig gedeckt."""
    K = len(marks)
    T = K * sym_len
    n = cov = 0
    unc = []
    for k in range(K):
        if marks[k] != DATA:
            continue
        n += 1
        if all(on[t % T] for t in range(k * sym_len - lead, k * sym_len + sym_len + tail)):
            cov += 1
        else:
            unc.append(k)
    return n, cov, unc


# ---------------------------------------------------------------- Ebene B: Modell
class Ptt:
    def __init__(self):
        self.ev = None
        self.a = self.b = self.r = self.s = 0
        self.cnt = self.gcnt = 0
        self.auto = 0

    def tick(self, role_tx, lead, tail, compat):
        if not role_tx:
            self.__init__()
            return
        s_n = self.s
        if self.ev is not None:
            on, ulc = self.ev
            prv, cur, nxt = self.b, self.a, on
            m_up = (not cur) and nxt and not (compat and ulc and prv)
            m_down = (not cur) and ((nxt and compat and ulc and prv) or ((not nxt) and prv))
            r_n = 1 if m_up else (0 if m_down else self.r)
            s_n = (self.r & r_n) if compat else (1 if (cur or (prv and nxt)) else 0)
            self.b, self.a, self.r, self.s = self.a, on, r_n, s_n
            self.ev = None
        self.auto = 1 if (s_n or self.cnt) else 0
        if s_n:
            self.cnt = lead + tail
        elif self.cnt:
            self.cnt -= 1
        if s_n or self.b:
            self.gcnt = lead + tail + 68
        elif self.gcnt:
            self.gcnt -= 1

    def idle(self):
        return not (self.a or self.b or self.s or self.auto or self.cnt or self.gcnt or (self.ev and self.ev[0]))


class Line:
    """Sprung- und Symbolerkennung einer Zeitlinie."""

    def __init__(self, ra):
        self.ra = ra
        self.prev = None
        self.ann = 0

    def step(self, new, first, big_in=None):
        """big_in: fuer pt/lt vorgegeben (Sprung von tx oder geaenderter Abstand)."""
        ra = self.ra
        re_init = first or self.prev is None
        jmp = big = False
        if big_in is not None:
            big = bool(big_in) and not re_init
        elif not re_init:
            exp = (self.prev + 1) % ra.MOD
            if new != exp:
                jmp = True
                d = (new - exp) % ra.MOD
                if d >= ra.MOD // 2:
                    d -= ra.MOD
                big = abs(d) > ra.sym_len - 1
        idx = (new // ra.sym_len) % ra.nsym
        if re_init or big:
            fire = (new % ra.sym_len == 0)
            self.ann = idx
        else:
            dd = (idx - self.ann) % ra.nsym
            fire = dd != 0 and dd < ra.nsym // 2
            if fire:
                self.ann = idx
        self.prev = new
        return jmp, big, fire


class Model:
    def __init__(self, ra, symtab, plan):
        self.ra = ra
        self.symtab = symtab          # 256 Eintraege
        self.plan = plan              # 1024 Bits {frame[0], sf, sym}
        self.role_tx = self.role_rx = 0
        self.rx_off = self.ul_off = self.ta = 0
        self.lead = self.tail = 0
        self.pol = self.force = self.src = 0
        self.compat = 0
        self.sched_sym, self.latch_lead, self.tick_n = 40, 2, 136
        self.plan_en = 0
        self.d_pt = self.d_lt = 0
        self.quiet = 0
        self.E = 0
        self.act = 0
        self.epoch_valid = 0
        self.err = 0
        self.m = None                 # Grundzaehler; None = noch kein Abtastwert
        self.t = 0
        self.restart = False
        self.tick = 0
        self.ptt = Ptt()
        self.lines = [Line(ra) for _ in range(4)]
        self.sent = {}
        # Auswertung
        self.n_jump = self.n_big = self.n_rxjump = 0
        self.jump_log = []
        self.onsym = 0
        self.cur_sym = None           # (idx, on, cnt, ok)

    def tgt(self):
        if not self.role_tx:
            return 0
        base = self.E if self.role_rx else 0
        return (base - self.ra.shift * self.ra.sym_len + s16(self.ul_off) + self.ta) % self.ra.MOD

    def op(self, code, arg):
        ra = self.ra
        if code == OP_ROLE:
            self.role_tx, self.role_rx = arg & 1, (arg >> 1) & 1
        elif code == OP_RXOFF:
            self.rx_off = arg & 0xFFFF
        elif code == OP_ULOFF:
            self.ul_off = arg & 0xFFFF
        elif code == OP_TA:
            self.ta = arg & 0x1FFF
        elif code == OP_PTT:
            self.lead, self.tail = arg & 0xFFF, (arg >> 12) & 0xFFF
            self.pol, self.force, self.src = (arg >> 24) & 1, (arg >> 25) & 1, (arg >> 26) & 1
        elif code == OP_COMPAT:
            self.compat = arg & 1
        elif code == OP_SCHED:
            self.sched_sym, self.latch_lead, self.tick_n = arg & 0x3F, (arg >> 8) & 0xF, (arg >> 16) & 0x1FFF
        elif code == OP_PLAN:
            self.plan_en = arg & 1
        elif code == OP_QUIET:
            self.quiet = arg & 1
        elif code == OP_PAUSE:
            assert arg > LOST_CLKS + 16
            self.restart = True
        elif code == OP_EPOCH:
            m = 0 if self.m is None else self.m
            d = self.t - arg
            if not self.role_rx or not (-65536 <= d <= 65535):
                self.err = 1
                return
            lin = (62 * ra.sym_len + d - m) % ra.F
            f, old = divmod(self.E, ra.F)
            dq = lin // ra.sym_len - old // ra.sym_len
            if dq > 256:
                f -= 1
            elif dq < -256:
                f += 1
            self.E = (f % 65536) * ra.F + lin
            self.epoch_valid = 1
        elif code in (OP_RUN,):
            pass
        else:
            raise ValueError(code)

    def start(self):
        self.act = self.tgt()

    def sample(self):
        """Ein Abtastwert; liefert die vier Stromworte."""
        ra = self.ra
        first = self.m is None or self.restart
        rest = self.restart and self.m is not None
        self.restart = False
        if first:
            self.m, self.t = 0, 0
        else:
            self.m = (self.m + 1) % ra.MOD
            self.t += 1
        tgt = self.tgt()
        idle_before = self.ptt.idle()
        if tgt != self.act and idle_before and (self.m + self.act) % ra.sym_len == 0:
            d = (tgt - self.act + ra.MOD // 2) % ra.MOD - ra.MOD // 2
            if not self.quiet and abs(d) > ra.sym_len - 1:
                d = (ra.sym_len - 1) if d > 0 else -(ra.sym_len - 1)
            self.jump_log.append((self.t, d))
            self.act = (self.act + d) % ra.MOD
        tx = (self.m + self.act) % ra.MOD
        if self.role_rx:
            rx = (self.m + self.E) % ra.MOD
        else:
            rx = (tx - ra.shift * ra.sym_len - s16(self.rx_off)) % ra.MOD
        v = (self.lead + 1) if self.role_tx else 0
        pt = (tx + ra.sym_len + v) % ra.MOD
        lt = (tx + self.latch_lead * ra.sym_len + v) % ra.MOD
        self.pos = (tx, rx, pt, lt)

        txj, txb, txf = self.lines[0].step(tx, first)
        rxj, rxb, rxf = self.lines[1].step(rx, first)
        d_pt, d_lt = ra.sym_len + v, self.latch_lead * ra.sym_len + v
        _, ptb, ptf = self.lines[2].step(pt, first, txb or d_pt != self.d_pt)
        _, ltb, ltf = self.lines[3].step(lt, first, txb or d_lt != self.d_lt)
        self.d_pt, self.d_lt = d_pt, d_lt
        self.n_jump += txj
        self.n_big += txb
        self.n_rxjump += rxj

        tfr, tsf, tsy, tsm = ra.split(tx)
        rfr, rsf, rsy, rsm = ra.split(rx)
        pfr, psf, psy, psm = ra.split(pt)
        lfr, lsf, lsy, lsm = ra.split(lt)

        tick_cur = 0 if first else self.tick
        if self.tick_n != 0 and tick_cur >= self.tick_n - 1:
            smp_tick, self.tick = 1, 0
        else:
            smp_tick, self.tick = 0, tick_cur + 1

        # Sendesymbol-Pruefung (jedes gesendete Symbol genau 68 Abtastwerte in Folge)
        idx = ((tfr & 1) << 9) | (tsf << 6) | tsy
        if rest:
            self.cur_sym = None           # Neustart nach Strobe-Ausfall: das laufende Symbol ist verloren
        if self.cur_sym is None or self.cur_sym[0] != idx:
            if self.cur_sym is not None:
                pi, on, cnt, ok = self.cur_sym
                if on:
                    assert cnt == ra.sym_len and ok, ('Sendesymbol != 68', self.t, pi, cnt, ok)
                    self.onsym += 1
                self.sent.pop(pi, None)
            self.cur_sym = [idx, self.sent.get(idx, 0), 1, tsm == 0]
        else:
            self.cur_sym[3] = self.cur_sym[3] and (tsm == self.cur_sym[2])
            self.cur_sym[2] += 1
        if txj:
            assert idle_before
            assert not self.cur_sym[1], 'Sprung in ein Sendesymbol'

        # hnap_ptt uebernimmt mit tb_stb
        self.ptt.tick(self.role_tx, self.lead, self.tail, self.compat)
        auto = self.ptt.auto
        state = self.force if self.src else (auto | self.force)
        ptt_o = state ^ self.pol
        self.ptt_state = state
        idle = 1 if self.ptt.idle() else 0

        ev = (int(txf) | int(rxf) << 1 | int(rsm == ra.sym_len - 1) << 2 | int(ptf) << 3 | int(ltf) << 4
              | int(txf and tsy == self.sched_sym) << 5
              | int(bool(self.role_rx) and rxf and rsf == 0 and rsy == 48) << 6
              | int((not self.role_rx) and rsf == 0 and rsy >= 48) << 7
              | smp_tick << 8 | int(txj) << 9 | int(txb) << 10 | int(rxj) << 11 | int(rxb) << 12
              | self.epoch_valid << 13 | ptt_o << 14 | idle << 15)

        def tbw(fr, sf, sy, sm):
            return ((fr & 0xFFF) << 20) | (sf << 16) | (sy << 8) | sm

        def p16(sf, sy, sm):
            return (sf << 13) | (sy << 7) | sm

        wa = (tbw(tfr, tsf, tsy, tsm) << 32) | tbw(rfr, rsf, rsy, rsm)
        wb = (self.t << 16) | tfr
        wc = (rfr << 48) | (p16(psf, psy, psm) << 32) | (p16(lsf, lsy, lsm) << 16) | ev
        wd = ((pfr << 48) | (lfr << 32) | 1 | int(tgt != self.act) << 1 | self.err << 2 | int(rest) << 3
              | int(ptb) << 4 | int(ltb) << 5)
        self.err = 0
        self.tx_word = (state << 17) | (idx << 7) | tsm
        self.pt_fire = ptf
        self.pt_idx = ((pfr & 1) << 9) | (psf << 6) | psy
        self.pt_sf = psf
        self.pt_sym = psy
        return wa, wb, wc, wd

    def answer(self):
        """Antwort der (in der Testbench nachgebildeten) Sendesteuerung auf pt_sym_start."""
        if not self.pt_fire:
            return
        ent = self.symtab[128 + (64 if self.pt_sf == 0 else 0) + self.pt_sym]
        typ = ent >> 8
        on = 1 if (self.plan_en and self.plan[self.pt_idx] and typ in TX_TYPES) else 0
        if self.role_tx:
            self.ptt.ev = (on, 1 if typ == T_ULCTRL else 0)
        self.sent[self.pt_idx] = on


# ---------------------------------------------------------------- Szenarien
class Scn:
    def __init__(self, name, nsamp, role, init, ops=(), plan=None, pa=None, note=''):
        self.name, self.nsamp, self.role, self.init = name, nsamp, role, list(init)
        self.ops, self.plan, self.pa, self.note = list(ops), plan, pa, note


def ptt_arg(lead=0, tail=0, pol=0, force=0, src=0):
    return lead | (tail << 12) | (pol << 24) | (force << 25) | (src << 26)


def sched_arg(sym=40, ll=2, n=136):
    return sym | (ll << 8) | (n << 16)


def load_marks(vec, ra):
    """Marken je Symbol, 1024 Symbole zyklisch, und Belegungsbits."""
    um = [l.split() for l in open(os.path.join(vec, 'ul_mix', 'ul_symbol_alloc.txt')) if not l.startswith('#')]
    assert len(um) == 1024
    mix = [0] * 1024
    for sf, sym, alloc, written in um:
        assert written == '1'
        mix[int(sf) * 64 + int(sym)] = int(alloc)
    # ul_rach: Sendesymbole aus den Kopfzeilen von s7, PTT-Marken = nicht beschriebene Symbole
    ur = [l.split() for l in open(os.path.join(vec, 'ul_rach', 'ul_symbol_alloc.txt')) if not l.startswith('#')]
    assert len(ur) == 64
    types = {}
    for l in open(os.path.join(vec, 'ul_rach', 's7_time_i16.txt')):
        if l.startswith('#'):
            kv = dict(x.split('=') for x in l[1:].split())
            types[int(kv['sym'])] = kv['type']
    one = [0] * 64
    unw = [int(r[1]) for r in ur if r[3] == '0']
    assert len(unw) == 2 and unw[0] < unw[1]
    one[unw[0]], one[unw[1]] = PTT_UP, PTT_DOWN       # phy_ue.c:519-521, 532-533
    for sym in range(64):
        if types[sym] in ('S0a', 'S0b', 'S1', 'pilot', 'nopilot'):
            assert one[sym] == 0
            one[sym] = DATA
    rach = [0] * 1024
    for fr in range(2):
        rach[fr * 512: fr * 512 + 64] = one          # Subframe 0 jedes Frames
    return {'ul_mix': mix, 'ul_rach': rach}


def scenarios(ra):
    F, SYM = ra.F, ra.sym_len
    L = []
    UE, BS = 3, 0
    # --- K1/K2: BS, drei Frames
    L.append(Scn('bs3f', 3 * F + 2 * SYM, BS, [(OP_RXOFF, 0), (OP_SCHED, sched_arg())],
                 note='BS, 3 Frames, RX_OFFSET 0'))
    L.append(Scn('bs3f9', 3 * F + 2 * SYM, BS, [(OP_RXOFF, 9 * SYM), (OP_SCHED, sched_arg())],
                 note='BS, 3 Frames, RX_OFFSET 612 (9 Symbole)'))
    # --- K2: RX-Versatz, SCHED, Fehlbedienung
    offs = [1, 67, 68, 69, 612, 0xFFFF, (-2311) & 0xFFFF, (-2312) & 0xFFFF, (-2313) & 0xFFFF, 5000, 32767, 0x8000,
            (-30000) & 0xFFFF, 34, 0,
            68, 0, 5000, 5068, 4999, 5067, 0]      # Spruenge um genau -68, +68 (gross) und -67, +67 (klein)
    ops, n = [], 150
    for o in offs:
        ops.append((n, OP_RXOFF, o))
        n += 211
    # jede SCHED-Einstellung bleibt laenger als ein Subframe stehen (sf_tick muss darin fallen)
    ops += [(n, OP_SCHED, sched_arg(5, 3, 7)), (n + 100, OP_EPOCH, n), (n + 4500, OP_SCHED, sched_arg(63, 15, 1)),
            (n + 9000, OP_SCHED, sched_arg(0, 0, 0)), (n + 13500, OP_SCHED, sched_arg(40, 2, 8191)),
            (n + 13600, OP_PTT, ptt_arg(100, 50, 1, 0, 0)), (n + 13700, OP_PTT, ptt_arg(0, 0, 0, 1, 0)),
            (n + 13800, OP_PTT, ptt_arg(0, 0, 1, 1, 1)), (n + 13900, OP_PTT, ptt_arg(0, 0, 0, 0, 1))]
    L.append(Scn('bsoff', n + 13500 + 9000, BS, [(OP_RXOFF, 0), (OP_SCHED, sched_arg())], ops,
                 note='BS, RX_OFFSET-Wechsel, SCHED, Epochenbefehl in BS-Rolle'))
    # --- K3: UE, Epoche, TA 0...255
    ops = [(20, OP_EPOCH, 5)]
    n = 400
    rel = []
    for uo in (37,):
        ops.append((n, OP_ULOFF, uo))
        n += 150
        for ta in range(256):
            ops.append((n, OP_TA, ta))
            n += 150
            rel.append((n - 1, uo, ta))
    for uo, ta in ((0, 0), (0xFFFF, 255), (100, 8191), (32767, 8191), (0x8000, 0), (0xFFEC, 17), (612, 3), (0, 1)):
        ops += [(n, OP_ULOFF, uo), (n + 1, OP_TA, ta)]
        n += 200
        rel.append((n - 1, s16(uo), ta))
    # weitere Epochen: +3, -3, weit, in der Zukunft, ausserhalb
    ep = [(n, n - 4211 + 5 + 3), (n + 300, n + 300 - 4211 + 5), (n + 600, n + 600 - 20000),
          (n + 900, n + 900 + 500), (n + 1200, n + 1200 - 65536), (n + 1500, n + 1500 + 65537),
          (n + 1800, n + 1800 - 65535), (n + 2100, n + 2100 + 65536)]
    ops += [(a, OP_EPOCH, b) for a, b in ep]
    # E = (62*68 - t_e) mod F: Symbolindex von E erst klein, dann gross, dann wieder klein
    k = (n + 2200) // F
    ops += [(n + 2200, OP_EPOCH, (62 - 10) * SYM + k * F), (n + 2230, OP_EPOCH, (62 - 400) * SYM + (k + 1) * F),
            (n + 2260, OP_EPOCH, (62 - 12) * SYM + k * F)]
    ops += [(n + 2300, OP_QUIET, 0), (n + 2310, OP_TA, 4000), (n + 2320, OP_ULOFF, 0xF000),
            (n + 2400 + 12000, OP_TA, 4068), (n + 2400 + 12300, OP_TA, 4000), (n + 2400 + 12600, OP_TA, 4067),
            (n + 2400 + 12900, OP_TA, 4000)]
    L.append(Scn('ueta', n + 2400 + 13300 + F + 700, UE, [(OP_ULOFF, 0), (OP_TA, 0), (OP_SCHED, sched_arg()), (OP_QUIET, 1)], ops,
                 note='UE, Epoche, TA 0...255, UL_OFFSET, freier Lauf'))
    L[-1].rel = rel
    # --- K4/K5: UE mit ul_mix, Epochenkorrektur und TA-Wechsel im laufenden Slot
    # Epoche so, dass tx(n) = n + 16*68 (Abtastwert 0 liegt im freien Bereich von Subframe 0)
    te0 = 62 * SYM - (16 * SYM + ra.shift * SYM)
    def mixops(lead):
        o = [(10, OP_EPOCH, te0), (95, OP_QUIET, 0), (100, OP_PLAN, 1)]
        # tx(n) = n + 1088. Subframe 1 Symbol 5: n = 4352 + 5*68 - 1088 + 20
        base = -16 * SYM
        o.append((base + 1 * 4352 + 5 * SYM + 20, OP_EPOCH, te0 + 3))              # Epoche +3 im Slot
        o.append((base + 4 * 4352 + 40 * SYM + 7, OP_EPOCH, te0))                  # Epoche -3 im Slot
        o.append((base + 7 * 4352 + 3 * SYM, OP_TA, 5))                            # TA im Slot
        o.append((base + 9 * 4352 + 20 * SYM, OP_TA, 200))                         # grosser TA-Schritt
        o.append((base + 12 * 4352 + 50 * SYM, OP_EPOCH, te0 - 2))
        o.append((base + 13 * 4352 + 10 * SYM, OP_TA, 198))
        o.append((base + 17 * 4352 + 31 * SYM, OP_ULOFF, (-40) & 0xFFFF))
        return o
    for nm, lead, tail, cp in (('uemix', 68, 0, 0), ('uemixc', 100, 40, 1)):
        L.append(Scn(nm, 40 * 4352, UE, [(OP_ULOFF, 0), (OP_TA, 0), (OP_PTT, ptt_arg(lead, tail)), (OP_COMPAT, cp),
                                          (OP_SCHED, sched_arg()), (OP_QUIET, 1)], mixops(lead), plan='ul_mix',
                     note='UE, ul_mix, Epoche +-3 und TA im laufenden Slot, lead=%d tail=%d ptt_gap=%d' % (lead, tail, cp)))
    # --- K6: PTT gegen den Vektor (Ebene A), ohne Sprung im Fenster
    for nm, lead, tail, cp, plan in (('pttd', 68, 0, 0, 'ul_mix'), ('pttc', 68, 0, 1, 'ul_mix'),
                                     ('pttd0', 0, 0, 0, 'ul_mix'), ('pttc0', 0, 0, 1, 'ul_mix'),
                                     ('pttdx', 150, 31, 0, 'ul_mix'), ('pttcx', 150, 31, 1, 'ul_mix'),
                                     ('rachd', 68, 0, 0, 'ul_rach'), ('rachc', 68, 0, 1, 'ul_rach')):
        n0 = 110
        L.append(Scn(nm, n0 + 16 * 4352 + 300, UE,
                     [(OP_ULOFF, 0), (OP_TA, 0), (OP_PTT, ptt_arg(lead, tail)), (OP_COMPAT, cp),
                      (OP_SCHED, sched_arg()), (OP_QUIET, 1)],
                     [(10, OP_EPOCH, te0), (95, OP_QUIET, 0), (100, OP_PLAN, 1)], plan=plan,
                     pa=(lead, tail, cp, n0, n0 + 16 * 4352, 16 * SYM),
                     note='UE, %s, PTT gegen Vektor, lead=%d tail=%d ptt_gap=%d' % (plan, lead, tail, cp)))
    # --- Ausfall der Strobes
    L.append(Scn('lost', 3000, BS, [(OP_RXOFF, 9), (OP_SCHED, sched_arg())],
                 [(1000, OP_PAUSE, 6000), (2000, OP_PAUSE, 9000)], note='BS, Strobe-Ausfall, Neustart'))
    L.append(Scn('lostue', 12000, UE, [(OP_ULOFF, 11), (OP_TA, 3), (OP_PTT, ptt_arg(68, 0)), (OP_SCHED, sched_arg()),
                                       (OP_QUIET, 1)],
                 [(10, OP_EPOCH, te0), (95, OP_QUIET, 0), (100, OP_PLAN, 1), (5000, OP_PAUSE, 6000)], plan='ul_mix',
                 note='UE, Strobe-Ausfall im Slot'))
    # --- kurzer UE-Lauf fuer die 4-wertige Gegenprobe mit iverilog
    L.append(Scn('ivue', 6000, UE, [(OP_ULOFF, 0), (OP_TA, 0), (OP_PTT, ptt_arg(20, 10)), (OP_COMPAT, 1),
                                    (OP_SCHED, sched_arg()), (OP_QUIET, 1)],
                 [(10, OP_EPOCH, te0), (95, OP_QUIET, 0), (100, OP_PLAN, 1), (1500, OP_EPOCH, te0 + 3),
                  (2000, OP_TA, 5), (3600, OP_PTT, ptt_arg(20, 10, src=1)),
                  (3800, OP_PTT, ptt_arg(20, 10, pol=1, force=1)), (4000, OP_PTT, ptt_arg(20, 10)),
                  (4500, OP_EPOCH, te0 + 1)], plan='ul_mix',
                 note='UE, ul_mix, kurz (iverilog)'))
    # --- gekreuzte Rollen (AP-40 Nr. 2)
    L.append(Scn('x01', 9000, 2, [(OP_RXOFF, 77), (OP_ULOFF, 5), (OP_TA, 9), (OP_SCHED, sched_arg())],
                 [(50, OP_EPOCH, 40), (3000, OP_EPOCH, 2990), (6000, OP_TA, 100), (6500, OP_QUIET, 1)],
                 note='role_tx=BS, role_rx=UE'))
    L.append(Scn('x10', 9000, 1, [(OP_RXOFF, 77), (OP_ULOFF, 5), (OP_TA, 9), (OP_PTT, ptt_arg(20, 10)),
                                  (OP_SCHED, sched_arg())],
                 [(50, OP_EPOCH, 40), (3000, OP_RXOFF, 0xFFF0), (6000, OP_TA, 100), (7000, OP_ULOFF, 0xFF00)],
                 note='role_tx=UE, role_rx=BS'))
    return L


def run(sc, ra, symtab, marks, out):
    plan = [0] * 1024
    mk = None
    if sc.plan:
        mk = marks[sc.plan]
        plan = [1 if m == DATA else 0 for m in mk]
    mo = Model(ra, symtab, plan)
    prog = [(INIT, OP_ROLE, sc.role)] + [(INIT, c, a) for c, a in sc.init] + [(INIT, OP_RUN, 1)]
    mo.op(OP_ROLE, sc.role)
    for c, a in sc.init:
        mo.op(c, a)
    mo.start()
    byn = {}
    for when, c, a in sc.ops:
        assert 0 <= when < sc.nsamp
        byn.setdefault(when, []).append((c, a))
        prog.append((when, c, a))
    assert all(len(v) <= 8 for v in byn.values())
    streams = [[], [], [], []]
    pa = []
    rel_at = {n: (uo, ta) for n, uo, ta in getattr(sc, 'rel', [])}
    rel_ok = 0
    tas = set()
    n_restart = n_err = 0
    ep_te = None            # zuletzt uebernommene Epoche (t_abs von sf 0, sym 62, smp 0)
    ep_ok = ep_hit = ep_n = 0
    in_tx = 0               # Epochen-/TA-/Offset-Befehle waehrend eines laufenden Sendesymbols
    free_len = 0            # Abtastwerte seit der letzten Aenderung von E/Versatz
    max_free = 0
    last_cfg = None
    for n in range(sc.nsamp):
        w = mo.sample()
        for i in range(4):
            streams[i].append(w[i])
        n_restart += (w[3] >> 3) & 1
        n_err += (w[3] >> 2) & 1
        tx, rx, pt, lt = mo.pos
        # Beziehungen (ARCH §5.2), unabhaengig von der Schrittfolge nachgerechnet
        if not mo.role_rx:
            assert (tx - rx) % ra.MOD == (ra.shift * ra.sym_len + s16(mo.rx_off)) % ra.MOD
        if mo.role_rx and ep_te is not None:
            # "Epoche setzt (0, 62, 0)": Position = 62 Symbole + Abstand zur Epoche, modulo Frame
            assert rx % ra.F == (62 * ra.sym_len + mo.t - ep_te) % ra.F, (n, ep_te)
            ep_ok += 1
            if mo.t == ep_te:
                assert ra.split(rx)[1:] == (0, 62, 0)
                ep_hit += 1
        if n in rel_at:
            uo, ta = rel_at[n]
            assert mo.role_tx and mo.role_rx
            assert (tx - rx) % ra.MOD == (-ra.shift * ra.sym_len + uo + ta) % ra.MOD, (n, uo, ta)
            rel_ok += 1
            if uo == 37:
                tas.add(ta)
        cfgk = (mo.E, mo.act)
        if cfgk == last_cfg and not ((w[3] >> 3) & 1):
            free_len += 1
            max_free = max(max_free, free_len)
        else:
            free_len = 0
            last_cfg = cfgk
        if sc.pa and sc.pa[3] <= n < sc.pa[4]:
            assert (tx - n) % ra.MOD == sc.pa[5], 'Sendezeitbasis im PTT-Fenster nicht wie berechnet'
            pa.append(mo.tx_word)
        for c, a in byn.get(n, ()):
            if c == OP_PAUSE:
                ep_te = None                      # Neustart des Grundzaehlers: Epoche verloren
            if c in (OP_EPOCH, OP_TA, OP_ULOFF) and mo.cur_sym[1]:
                in_tx += 1
            mo.op(c, a)
            if c == OP_EPOCH and not mo.err:
                ep_te = a
                ep_n += 1
        mo.answer()             # die Testbench antwortet nach den Befehlen des Abtastwerts
    meta = {'NSAMP': sc.nsamp, 'NPROG': len(prog), 'NRESTART': n_restart, 'NERR': n_err,
            'NTXJUMP': mo.n_jump, 'NTXBIG': mo.n_big, 'NRXJUMP': mo.n_rxjump, 'ONSYM': mo.onsym,
            'EPN': ep_n, 'EPOK': ep_ok, 'EPHIT': ep_hit, 'INTX': in_tx, 'RELOK': rel_ok, 'NTA': len(tas), 'MAXFREE': max_free, 'PA_N0': 0, 'PA_N1': 0, 'NPA': 0,
            'JUMPS': ','.join('%d:%+d' % j for j in mo.jump_log) or '-'}
    # ---- Ebene A
    if sc.pa:
        lead, tail, cp, n0, n1, off = sc.pa
        on, S, R, ref = level_a(mk, lead, tail, cp, ra.sym_len)
        T = 1024 * ra.sym_len
        exp = []
        for n in range(n0, n1):
            tt = (n + off) % T
            exp.append((on[tt] << 17) | ((tt // ra.sym_len) << 7) | (tt % ra.sym_len))
        nd, cov, unc = coverage(mk, on, lead, tail, ra.sym_len)
        mism = sum(1 for x, y in zip(exp, pa) if x != y)
        meta.update({'PA_N0': n0, 'PA_N1': n1, 'NPA': len(exp), 'NDATA': nd, 'NCOV': cov,
                     'UNCOV': ','.join('%d/%d' % divmod(k, 64) for k in unc) or '-',
                     'MODEL_VS_A': mism})
        if cp and lead == ra.sym_len and tail == 0:
            # Kompatibilitaetsmodus mit lead = 68: genau die Schaltfolge der Referenz
            meta['REF_EQ'] = int(bytes(on) == bytes(ref))
        with open(out + '.pa.hex', 'w') as f:
            f.write(''.join('%05x\n' % x for x in exp))
    for i, nm in enumerate('abcd'):
        with open('%s.%s.hex' % (out, nm), 'w') as f:
            f.write(''.join('%016x\n' % x for x in streams[i]))
    if not sc.pa:
        with open(out + '.pa.hex', 'w') as f:
            f.write('00000\n')       # kein Fenster: die Testbench liefert genau ein Nullwort
    prog.sort(key=lambda p: -1 if p[0] == INIT else p[0])
    with open(out + '.prog.hex', 'w') as f:
        f.write(''.join('%08x%02x%012x\n' % (w, c, a & 0xFFFFFFFFFFFF) for w, c, a in prog))
    with open(out + '.plan.hex', 'w') as f:
        f.write(''.join('%x\n' % b for b in plan))
    with open(out + '.meta', 'w') as f:
        f.write(''.join('%s=%s\n' % kv for kv in meta.items()))
    return meta


def main():
    root, bdir = sys.argv[1], sys.argv[2]
    only = sys.argv[3:]
    vec = os.path.join(root, 'ref', 'vectors')
    cfg = read_cfg(os.path.join(vec, 'ul_mix', 'cfg.txt'))
    ra = Raster(cfg)
    # Raster gegen phy_config.h (PLAN: "Raster aus H/phy/phy_config.h:36-49")
    hdr = open(os.path.join(root, '..', 'HNAP4PlutoSDR', 'src', 'phy', 'phy_config.h')).read().split('\n')
    defs = {}
    for l in hdr:
        p = l.split()
        if len(p) >= 3 and p[0] == '#define' and p[2].lstrip('-').isdigit():
            defs[p[1]] = int(p[2])
    assert defs['DEFAULT_NFFT'] + defs['DEFAULT_CP_LEN'] == ra.sym_len == 68
    assert defs['SUBFRAME_LEN'] == ra.sf_len == 64 and defs['FRAME_LEN'] == ra.fr_len == 8
    assert defs['DL_UL_SHIFT'] == ra.shift == 34
    symtab = [int(l, 16) for l in open(os.path.join(root, 'rtl', 'rom', 'symtab_v1.hex')) if not l.startswith('//')]
    assert len(symtab) == 256
    marks = load_marks(vec, ra)
    names = []
    for sc in scenarios(ra):
        if only and sc.name not in only:
            continue
        m = run(sc, ra, symtab, marks, os.path.join(bdir, sc.name))
        names.append(sc.name)
        print(sc.name, ' '.join('%s=%s' % kv for kv in m.items()))
    with open(os.path.join(bdir, 'scenarios.txt'), 'w') as f:
        f.write('\n'.join(names) + '\n')


if __name__ == '__main__':
    main()
