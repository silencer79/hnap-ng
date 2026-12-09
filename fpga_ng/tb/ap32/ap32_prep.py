#!/usr/bin/env python3
"""
ap32_prep.py - Stimuli und Sollwerte für tb/ap32 (AP-32). Kennt das RTL nicht.

Sollwerte:
  fec    Ebene A: Bytes = r4_dec_bytes / b4_bs_dec_bytes / a4_ue_dec_bytes / vit_*_out_bytes der
         C-Referenz (bei descramble = 1: dieselben Bytes nach crc.descramble, AP-M2);
         crc_ok nach model/hnap_fxp/crc.py (Ebene B, normativ für hnap_descr_crc).
  inj    Ebene A: r0_rxin_i12 (I12 << 4 = s16.15, ARCH §6.1).
  loop   Ebene B: model/hnap_fxp/loop.py (Dreher = nco.mix_up, AP-M1).
  play   Muster (Zufall, Seed fest).
  trace  Paketformat ARCH §8.3 und Regeln aus docs/abweichungen/ap32.md §5, unabhängig vom RTL
         nachgebildet.

Aufruf: python3 ap32_prep.py <ziel> <ausgabeverzeichnis>   (ziel: fec | inj | loop | play | trace | all)
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(FPGA, 'model', 'hnap_fxp'))
import vecio   # noqa: E402
import crc     # noqa: E402
import deint   # noqa: E402
import loop    # noqa: E402

VEC = os.path.join(FPGA, 'ref', 'vectors')
EXT = os.path.join(FPGA, 'ref', 'vectors_ext')
TBS = [62, 93, 125, 187, 188, 282, 251]


def wr_hex(fn, words):
    with open(fn, 'w') as f:
        for w in words:
            f.write('%08x\n' % (w & 0xFFFFFFFF))


def pack_soft(soft):
    words = []
    for i in range(0, len(soft), 4):
        w = 0
        for j, b in enumerate(soft[i:i + 4]):
            assert 0 <= b <= 255
            w |= b << (8 * j)
        words.append(w)
    return words


# ============================================================================================ FEC
# (satz, verzeichnis, softbit-datei, byte-datei, seite) - seite 'ue': 3/6-Byte-Kanäle gescrambelt
FEC_SETS = [('dl_mcs%d' % m, VEC, 'r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'ue') for m in range(7)] + [
    ('dl_mix', VEC, 'r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'ue'),
    ('loop_mcs0', VEC, 'b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'bs'),
    ('loop_mcs6', VEC, 'b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'bs'),
]
FEC_SETS_EXT = [('inj_dl_mcs%d' % m, EXT, 'r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'ue') for m in range(7)] + [
    ('inj_dl_mix', EXT, 'r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'ue'),
    ('inj_bs_loop_mcs0', EXT, 'b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'bs'),
    ('inj_bs_loop_mcs6', EXT, 'b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'bs'),
    ('dlch_mix', EXT, 'r3_fecin_soft.txt', 'r4_dec_bytes.txt', 'ue'),
]
for _s in ('loop_mcs0_ext', 'loop_mcs0_ta', 'loop_mcs6_ext', 'loop_mcs6_ch'):
    FEC_SETS_EXT.append((_s + ':a', EXT, 'a3_ue_fecin_soft.txt', 'a4_ue_dec_bytes.txt', 'ue'))
    FEC_SETS_EXT.append((_s + ':b', EXT, 'b3_bs_fecin_soft.txt', 'b4_bs_dec_bytes.txt', 'bs'))
VITSTRESS = ['ctrl3', 'ctrl6'] + ['mcs%d' % m for m in range(7)]


def chan_of(n):
    """-> (ctrl, mcs) aus der Bytezahl."""
    if n == 3:
        return 1, 0
    if n == 6:
        return 1, 1
    return 0, TBS.index(n)


class FecList:
    def __init__(self):
        self.words = []
        self.exp = []           # (idx, crc_ok, bytes)
        self.meta = []          # (idx, text)

    def add(self, soft, ctrl, mcs, descr, dint, dec, text):
        idx = len(self.exp)
        cfg = mcs | (ctrl << 3) | (descr << 4) | (dint << 5)
        n = len(dec)
        ws = pack_soft(soft)
        assert len(ws) <= 1024 and n <= 512
        self.words += [(0xA5 << 24) | (cfg << 16) | len(ws), (n << 16) | idx] + ws
        plain = crc.descramble(dec) if descr else list(dec)
        ok = crc.check_ctrl(plain) if ctrl else crc.check_data(plain)
        self.exp.append((idx, int(bool(ok)), plain))
        self.meta.append((idx, '%s cfg=%02x n=%d' % (text, cfg, n)))

    def write(self, prefix):
        wr_hex(prefix + '.hex', self.words + [0, 0])
        with open(prefix + '.exp', 'w') as f:
            for idx, ok, b in self.exp:
                f.write('%d %d %s\n' % (idx, ok, ' '.join('%02x' % x for x in b)))
        with open(prefix + '.meta', 'w') as f:
            for idx, t in self.meta:
                f.write('%d %s\n' % (idx, t))


def fec_set(fl, name, base, fsoft, fbytes, side, with_r2):
    d = os.path.join(base, name.split(':')[0])
    soft = vecio.read_records(os.path.join(d, fsoft))
    byts = vecio.read_records(os.path.join(d, fbytes), vecio.HEXB)
    assert len(soft) == len(byts), name
    r2 = []
    if with_r2 and fsoft.startswith('r3') and os.path.exists(os.path.join(d, 'r2_llr.txt')):
        r2 = vecio.read_records(os.path.join(d, 'r2_llr.txt'))
    r2i = 0
    for k, ((hs, s), (hb, b)) in enumerate(zip(soft, byts)):
        n = len(b)
        assert int(hs['dec_len']) == n
        ctrl, mcs = chan_of(n)
        fl.add(s, ctrl, mcs, 0, 0, b, '%s rec=%d basis' % (name, k))
        if ctrl and side == 'ue':
            fl.add(s, ctrl, mcs, 1, 0, b, '%s rec=%d descramble' % (name, k))
        if not ctrl and r2:
            h2, s2 = r2[r2i]
            r2i += 1
            assert len(s2) == len(s), (name, k)
            # Plausibilität der Zuordnung (nur Python): r3[i] = r2[tab[i]]
            assert deint.deinterleave(s2, len(s2) // 8) == list(s), (name, k)
            fl.add(s2, ctrl, mcs, 0, 1, b, '%s rec=%d deintlv' % (name, k))
    if r2:
        assert r2i == len(r2), name


def prep_fec(out):
    fl = FecList()
    for st in FEC_SETS:
        fec_set(fl, *st, with_r2=True)
    fl.write(os.path.join(out, 'fec_base'))
    nb = len(fl.exp)
    fl = FecList()
    for st in FEC_SETS_EXT:
        fec_set(fl, *st, with_r2=True)
    fl.write(os.path.join(out, 'fec_ext'))
    ne = len(fl.exp)
    fl = FecList()
    for v in VITSTRESS:
        soft = vecio.read_records(os.path.join(EXT, 'vitstress', 'vit_%s_in_soft.txt' % v))
        byts = vecio.read_records(os.path.join(EXT, 'vitstress', 'vit_%s_out_bytes.txt' % v), vecio.HEXB)
        for k in range(0, 2000, 20):            # 100 gestörte Blöcke je Größe
            (hs, s), (hb, b) = soft[k], byts[k]
            ctrl, mcs = chan_of(len(b))
            fl.add(s, ctrl, mcs, 0, 0, b, 'vitstress_%s blk=%s' % (v, hs['blk']))
    fl.write(os.path.join(out, 'fec_stress'))
    print('fec: basis=%d ext=%d stress=%d Aufträge' % (nb, ne, len(fl.exp)))


# ============================================================================================ Einspeisung
def prep_inj(out):
    for name in ('dl_mix', 'dl_mcs3'):
        recs = vecio.read_records(os.path.join(VEC, name, 'r0_rxin_i12.txt'), vecio.INTS)
        smp = [s for _, d in recs for s in d]
        words = [(((i << 4) & 0xFFFF) << 16) | ((q << 4) & 0xFFFF) for i, q in smp]
        wr_hex(os.path.join(out, 'inj_%s.hex' % name), words)
        with open(os.path.join(out, 'inj_%s.n' % name), 'w') as f:
            f.write('%d\n' % len(words))
    print('inj: dl_mix, dl_mcs3')


# ============================================================================================ Schleife
REG = {'delay': 0x024, 'cfo': 0x028, 'gain': 0x02C}
LOOP_RUNS = {
    # name: (N, [(t, reg, wert)])  - t = 0: vor dem Start; sonst nach tb_stb von t (wirkt ab x[t+1])
    'd1':    (1500, [(0, 'delay', 1)]),
    'd0':    (1500, [(0, 'delay', 0)]),
    'd2':    (1500, [(0, 'delay', 2)]),
    'd68':   (1600, [(0, 'delay', 68)]),
    'd1000': (2600, [(0, 'delay', 1000)]),
    'd4095': (5600, [(0, 'delay', 4095)]),
    'cfo':   (3000, [(0, 'delay', 17), (0, 'cfo', 0x00C49BA6), (0, 'gain', 0)]),
    'all':   (6000, [(0, 'delay', 300), (0, 'cfo', -0x0123_4567 & 0xFFFFFFFF), (0, 'gain', 0x1402),
                     (700, 'delay', 37), (900, 'cfo', 0x0765_4321), (1300, 'gain', 0xFF05),
                     (1800, 'cfo', 0), (2000, 'delay', 2048), (2100, 'gain', 0x000F),
                     (3000, 'cfo', 0x7FFF_FFFF), (3500, 'gain', 0x0700), (4200, 'delay', 1),
                     (4300, 'cfo', 0x8000_0000), (5000, 'gain', 0x0000), (5100, 'cfo', 0)]),
}


def tx_stimulus(n, noise_from=None):
    """Sendestrom: I16/Q16 aus s7_time_i16 von dl_mix (realistischer Pegel); ab noise_from
    Zufallswerte über den ganzen s16-Bereich, jeder dritte mit Vollausschlag-Ecken, damit Rundung
    und Sättigung im Pegel, im Dreher und beim Rauschen vorkommen."""
    recs = vecio.read_records(os.path.join(VEC, 'dl_mix', 's7_time_i16.txt'), vecio.INTS)
    smp = [(r[0], r[1]) for _, d in recs for r in d]
    if noise_from is None:
        noise_from = len(smp)
    rng = random.Random(32)
    out = smp[:min(n, noise_from)]
    k = 0
    while len(out) < n:
        if k % 3 == 0:
            out.append((rng.choice((-32768, 32767)), rng.choice((-32768, 32767))))
        else:
            out.append((rng.randint(-32768, 32767), rng.randint(-32768, 32767)))
        k += 1
    return out[:n]


def prep_loop(out):
    for name, (n, sched) in LOOP_RUNS.items():
        tx = tx_stimulus(n, 2500 if name == 'all' else None)
        wr_hex(os.path.join(out, 'loop_%s_tx.hex' % name), [((i & 0xFFFF) << 16) | (q & 0xFFFF) for i, q in tx])
        words = []
        msched = []
        for t, reg, val in sched:
            words += [t, REG[reg], val & 0xFFFFFFFF]
            msched.append((t if t == 0 else t + 1, reg, val & 0xFFFFFFFF))
        words.append(0xFFFFFFFF)
        wr_hex(os.path.join(out, 'loop_%s_sched.hex' % name), words)
        y = loop.run(tx, msched, n)
        with open(os.path.join(out, 'loop_%s.exp' % name), 'w') as f:
            for t, (i, q) in enumerate(y):
                f.write('%d %04x%04x\n' % (t, i & 0xFFFF, q & 0xFFFF))
        with open(os.path.join(out, 'loop_%s.n' % name), 'w') as f:
            f.write('%d\n' % n)
        with open(os.path.join(out, 'loop_%s_tx.txt' % name), 'w') as f:
            for t, (i, q) in enumerate(tx):
                f.write('%d %04x%04x\n' % (t, i & 0xFFFF, q & 0xFFFF))
    print('loop: %d Läufe' % len(LOOP_RUNS))


# ============================================================================================ Abspielen
def prep_play(out):
    rng = random.Random(77)
    words = [rng.getrandbits(32) for _ in range(8192 + 100)]
    words[5] = 0x7FFF8000
    words[6] = 0x80007FFF
    wr_hex(os.path.join(out, 'play.hex'), words)


# ============================================================================================ TRACE
OP_SEL, OP_PAUSE, OP_EL, OP_READ = 1, 2, 3, 4


class TraceGen:
    """Erzeugt den Abgriff-Fahrplan und die Sollpakete nach ap32.md §5 (unabhängig vom RTL)."""

    def __init__(self):
        self.w = []
        self.exp = []           # Sollworte der RXQ in Lesereihenfolge
        self.sel = 0
        self.seq = 0
        self.lost = 0
        self.rng = random.Random(5)
        self.nfirst = 0         # Zahl der bisher angelegten Elemente mit first = 1 (alle Abgriffe)

    def set_sel(self, s):
        self.w.append((OP_SEL << 28) | s)
        self.sel = s
        self.seq = 0
        self.lost = 0

    def pause(self, n):
        self.w.append((OP_PAUSE << 28) | n)

    def read(self):
        self.w.append(OP_READ << 28)

    def elems(self, k, meta, data, first=True, last=True):
        for j, d in enumerate(data):
            f = first and j == 0
            l = last and j == len(data) - 1
            if f:
                self.nfirst += 1
            self.w += [(OP_EL << 28) | (k << 24) | (int(f) << 23) | (int(l) << 22), meta, d & 0xFFFFFFFF]

    def unit(self, k, meta, data, frame, sf, t_abs, deliver=True):
        """Einheit auf Abgriff k; erwartet ein Paket, falls k gewählt ist und deliver."""
        self.elems(k, meta, data)
        ordn = self.nfirst - 1
        if k != self.sel:
            return
        seq = self.seq
        self.seq += 1
        if not deliver:
            self.lost += 1
            return
        bpe = 1 if k == 1 else 4
        cap = 4095 if k == 1 else 4092
        raw = []
        for d in data:
            raw += [d & 0xFF] if k == 1 else [(d >> (8 * b)) & 0xFF for b in range(4)]
        trunc = len(raw) > cap
        raw = raw[:cap - (cap % bpe)] if trunc else raw
        userid, mcs, slot = (meta >> 5) & 0xF, (meta >> 2) & 7, meta & 3
        flags = (int(trunc) << 1) | int(self.lost != 0)
        w0 = (0xA5 << 24) | (14 << 20) | (userid << 16) | (mcs << 13) | (0 << 12) | len(raw)
        w1 = (slot << 11) | (k << 8) | flags         # frame, sf, parity = sf[0] aus der Mitschrift
        w2 = t_abs
        w3 = (min(self.lost, 0xFFFF) << 16) | (seq & 0xFFFF)
        # W1[31:13] (frame, sf) und W2 (t_abs) liefert die Zeitbasis zur Laufzeit: Platzhalter mit der
        # Ordnungszahl des ersten Elements; ap32_check.py setzt die Werte aus der Mitschrift ein.
        self.exp += ['%08x' % w0, 'W1 %08x %d' % (w1, ordn), 'W2 %d' % ordn, '%08x' % w3]
        for i in range(0, len(raw), 4):
            w = 0
            for j, b in enumerate(raw[i:i + 4]):
                w |= b << (8 * j)
            self.exp.append('%08x' % w)
        self.lost = 0


def prep_trace(out):
    g = TraceGen()
    r = g.rng
    # Platzhalter für frame/sf/t_abs: werden vom TB zur Laufzeit geliefert -> die Sollwerte dieser
    # Felder ergänzt ap32_check.py aus der Mitschrift (siehe dort); hier None-frei: 0
    # (Felder W1[31:13] und W2 werden in ap32_check.py gesondert geprüft).
    units = []
    # 1) jede Art, verschiedene Größen, ohne Verlust
    g.set_sel(1)
    g.pause(200)
    for n in (1, 2, 3, 4, 5, 64, 1008, 4032, 4095, 4100):
        meta = r.getrandbits(9)
        data = [r.getrandbits(8) for _ in range(n)]
        g.unit(1, meta, data, 0, 0, 0)
        g.elems(2, r.getrandbits(9), [r.getrandbits(32) for _ in range(5)])    # nicht gewählt
        g.pause(9000)
    g.read()
    for k in (2, 3, 4):
        g.set_sel(k)
        g.pause(200)
        for n in (1, 7, 64, 504, 1023, 1030):
            meta = r.getrandbits(9)
            data = [r.getrandbits(32) for _ in range(n)]
            g.unit(k, meta, data, 0, 0, 0)
            g.elems(1, r.getrandbits(9), [r.getrandbits(8) for _ in range(9)])
            g.pause(9000)
        g.read()
    # 2) Verlust: Einheit während der Ausgabe, angefangene Einheit, Neustart mitten in der Einheit
    g.set_sel(1)
    g.pause(200)
    g.unit(1, 0x0A5, [r.getrandbits(8) for _ in range(2000)], 0, 0, 0)
    g.pause(10)
    g.unit(1, 0x111, [r.getrandbits(8) for _ in range(30)], 0, 0, 0, deliver=False)    # während Ausgabe
    g.pause(10)
    g.unit(1, 0x122, [r.getrandbits(8) for _ in range(30)], 0, 0, 0, deliver=False)
    g.pause(9000)
    g.unit(1, 0x133, [r.getrandbits(8) for _ in range(40)], 0, 0, 0)                   # lost = 2
    g.pause(3000)
    # angefangene Einheit (ohne last), dann neue Einheit
    g.elems(1, 0x144, [r.getrandbits(8) for _ in range(50)], first=True, last=False)
    g.seq += 1
    g.lost += 1
    g.unit(1, 0x155, [r.getrandbits(8) for _ in range(60)], 0, 0, 0)                   # lost = 1
    g.pause(3000)
    g.unit(1, 0x166, [r.getrandbits(8) for _ in range(17)], 0, 0, 0)                   # lost = 0
    g.pause(3000)
    g.read()
    # 3) Wechsel der Auswahl mitten in einer Einheit: Aufzeichnung abgebrochen, Nummern ab 0
    g.elems(1, 0x177, [r.getrandbits(8) for _ in range(20)], first=True, last=False)
    g.set_sel(3)
    g.elems(1, 0x177, [r.getrandbits(8) for _ in range(20)], first=False, last=True)
    g.pause(100)
    g.unit(3, 0x188, [r.getrandbits(32) for _ in range(12)], 0, 0, 0)
    g.pause(3000)
    g.set_sel(0)
    g.unit(2, 0x199, [r.getrandbits(32) for _ in range(12)], 0, 0, 0)                  # aus
    g.pause(3000)
    g.read()
    g.w.append(0)
    wr_hex(os.path.join(out, 'trace_taps.hex'), g.w)
    with open(os.path.join(out, 'trace.exp'), 'w') as f:
        for e in g.exp:
            f.write(e + '\n')
    print('trace: %d Fahrplanworte, %d Sollworte' % (len(g.w), len(g.exp)))


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    tgt, out = argv[1], argv[2]
    os.makedirs(out, exist_ok=True)
    fns = {'fec': prep_fec, 'inj': prep_inj, 'loop': prep_loop, 'play': prep_play, 'trace': prep_trace}
    for k in (fns if tgt == 'all' else [tgt]):
        fns[k](out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
