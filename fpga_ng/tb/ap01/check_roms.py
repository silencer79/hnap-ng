#!/usr/bin/env python3
"""
check_roms.py - Pruefung der ROM-Dateien aus tools/gen_roms.py (AP-01, PLAN §3)

  python3 tb/ap01/check_roms.py [--rom DIR] [--ref DIR] [--coe DATEI] [--report DATEI] [--only K1,K2,...]

Liest die .hex-Dateien von der Platte (nicht die Werte aus dem Generator; tools/gen_roms.py wird
nicht importiert) und vergleicht sie
mit den C-Vektoren (REF/vectors), den liquid-Dumps (REF/liquid_dump) und der ADI-.coe-Datei.
Wo es keine Referenzdatei gibt (Sinus, Drehfaktoren, Projektor, Fit-Gewichte), wird gegen eine
unabhaengige Rechnung (float64 / numpy, anderer Rechenweg als der Generator) geprueft.
K12 (Stufe 4, ARCH §17 W1): Sendeformat FMT_M1 (const_*_s20p8.hex, twiddle64_tx_s20p18.hex) gegen die
C-Tabellen bzw. float64, bitgenau gegen das Golden-Model (model/hnap_fxp/tx.py, fft64.py: Ganzzahl-isqrt
bzw. float-round, anderer Rechenweg als gen_roms.py/mpmath), Pilotwert gegen hnap_ofdm_tx.v, und
Datenworte bitgleich zu den frueheren Vorschlagsdateien tb/apm1/rom_request/ (K12d hart; fehlt das
Verzeichnis, ist K12d nicht erfuellt - Korrektur 2026-11-25, Pruefbefund A2, docs/abweichungen/ap01.md).

Exit-Code 0 nur, wenn alle harten Kriterien erfuellt sind. Jede Zeile der Ausgabe
"KRIT <id> <PASS|FAIL> <hart|info> <text>" steht auch in --report.
"""
import sys, os, re, math, argparse
import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.normpath(os.path.join(HERE, '..', '..'))

# Ausnahmeliste des pilot-Bit-Vergleichs gegen cfg.txt (PLAN AP-01 [Review], ARCH §5.3):
# diese Stellen werden stattdessen gegen die s6-Kopfzeilen geprueft.
SYMTAB_CFG_EXCEPT_DL_SF0 = (59, 60, 61, 62)
SYMTAB_CFG_EXCEPT_UL_SF0 = (50, 51, 52, 53)
# Nutzlast-Plaetze der UL-SF0-Tabelle, die kein s4-Datensatz der Vektoren belegt (K6d); gemessen, siehe RESULT.md.
SYMTAB_UL_SF0_UNMAPPED = list(range(15, 29)) + [30, 32]     # Slot 1 und ULCTRL 0/1 in Subframe 0/8

MCS_ENC = [126, 125, 252, 251, 378, 377, 504]
T_NAMES = ['LEER', 'NUR_PILOT', 'DATA', 'DLCTRL', 'S0A', 'S0B', 'S1', 'SYNCINFO', 'ULCTRL', 'RA_REQ', 'PTT_MARK']
T = {n: i for i, n in enumerate(T_NAMES)}


# ------------------------------------------------------------------ Leser
def rd_hex(path):
    out = []
    with open(path) as f:
        for l in f:
            l = l.split('//')[0].strip()
            if l:
                out.append(int(l, 16))
    return out


def sx(v, w):
    return v - (1 << w) if v >> (w - 1) else v


def rd_lines(path):
    with open(path) as f:
        return [l.rstrip('\n') for l in f]


def rd_data(path, conv=int):
    """Datenzeilen ohne Kopfzeilen."""
    return [conv(l) for l in rd_lines(path) if l.strip() and not l.startswith('#')]


def rd_recs(path, conv):
    """[(kopf-dict, [daten])] nach D09 §8.2."""
    recs = []
    for l in rd_lines(path):
        if l.startswith('#'):
            h = {}
            for tok in l[1:].split():
                if '=' in tok:
                    k, v = tok.split('=', 1)
                    h[k] = v
            recs.append((h, []))
        elif l.strip():
            recs[-1][1].append(conv(l))
    return recs


def rd_cfg(path):
    cfg = {}
    for l in rd_lines(path):
        if l.startswith('#') or not l.strip():
            continue
        t = l.split()
        cfg[t[0]] = t[1:]
    return cfg


cpx = lambda l: tuple(float(x) for x in l.split())
ints = lambda l: tuple(int(x) for x in l.split())


class Report:
    def __init__(self):
        self.lines = []
        self.fail_hard = 0
        self.res = {}                           # kid -> True/False (letztes Ergebnis)

    def krit(self, kid, ok, hard, text):
        s = 'KRIT %-4s %s %s %s' % (kid, 'PASS' if ok else 'FAIL', 'hart' if hard else 'info', text)
        self.lines.append(s)
        self.res[kid] = bool(ok)
        print(s)
        if hard and not ok:
            self.fail_hard += 1

    def note(self, text):
        s = 'INFO      ' + text
        self.lines.append(s)
        print(s)


# ------------------------------------------------------------------ K1 Interleaver
def k1_interleaver(R, rom, ref):
    tab = rd_hex(os.path.join(rom, 'ilv_tab.hex'))
    base = rd_hex(os.path.join(rom, 'ilv_base.hex'))
    exp_base = [0]
    for n in MCS_ENC:
        exp_base.append(exp_base[-1] + 8 * n)
    nbase = sum(1 for a, b in zip(base, exp_base) if a != b) + abs(len(base) - len(exp_base))
    ncmp = nbad = 0
    nbad_len = 0 if len(tab) == 16104 else 1
    for m, n in enumerate(MCS_ENC):
        mine = tab[exp_base[m]:exp_base[m + 1]]
        for src in (os.path.join(ref, 'vectors', 'tables', 'intlv_perm_mcs%d.txt' % m),
                    os.path.join(ref, 'liquid_dump', 'il_perm_%d.txt' % n)):
            exp = rd_data(src)
            if len(exp) != len(mine):
                nbad_len += 1
            ncmp += len(exp)
            nbad += sum(1 for a, b in zip(mine, exp) if a != b)
        # Bijektion
        if sorted(mine) != list(range(8 * n)):
            nbad_len += 1
    R.krit('K1', nbad == 0 and nbad_len == 0 and nbase == 0, True,
           'Interleaver: %d Tabelleneintraege verglichen (tables/intlv_perm_mcs0..6 + liquid_dump/il_perm_*), '
           '%d Abweichungen, %d Laengen-/Bijektionsfehler, Gesamtlaenge %d (Soll 16104), ilv_base-Abweichungen %d'
           % (ncmp, nbad, nbad_len, len(tab), nbase))
    # Richtung: out[tab[i]] = in[i] auf s2 -> s3 aller dl_mcsN und der Mix-Saetze (ARCH §1.3 Nr. 1)
    nrec = nbits = nbadf = nbadr = 0
    for d in ['dl_mcs%d' % m for m in range(7)] + ['dl_mix', 'ul_mix']:
        p2 = os.path.join(ref, 'vectors', d, 's2_fecout_bits.txt')
        p3 = os.path.join(ref, 'vectors', d, 's3_intlv_bits.txt')
        if not (os.path.exists(p2) and os.path.exists(p3)):
            continue
        key = lambda h: (h.get('sf'), h.get('kind'), h.get('slot'), h.get('sym'))
        r3 = {key(h): (h, v) for h, v in rd_recs(p3, int)}
        for h, bits in rd_recs(p2, int):
            if key(h) not in r3:
                continue                      # Steuerkanaele haben keinen Interleaver
            m = int(h['mcs'])
            t = tab[exp_base[m]:exp_base[m + 1]]
            out = r3[key(h)][1]
            if len(bits) != len(t) or len(out) != len(t):
                nbadf += 1
                continue
            fw = [0] * len(t)
            for i, b in enumerate(bits):
                fw[t[i]] = b
            nrec += 1
            nbits += len(t)
            nbadf += sum(1 for a, b in zip(fw, out) if a != b)
            nbadr += sum(1 for i in range(len(t)) if out[i] != bits[t[i]])
    R.krit('K1b', nrec > 0 and nbadf == 0, True,
           'Interleaver-Richtung out[tab[i]] = in[i] auf s2->s3: %d Datensaetze, %d Bits, %d Abweichungen '
           '(Gegenprobe out[i] = in[tab[i]]: %d Abweichungen, muss > 0 sein)' % (nrec, nbits, nbadf, nbadr))


# ------------------------------------------------------------------ K2 Konstellationen
def k2_const(R, rom, ref):
    g = 1.0 / math.sqrt(40.0)
    scale = g * 8196.0 * 64.0
    tot = bad = exact = 0
    maxdev = 0.0
    badidx = 0
    for name, bps, ld in (('qpsk', 2, '4'), ('qam16', 4, '16'), ('qam64', 6, '64'), ('qam256', 8, '256')):
        words = rd_hex(os.path.join(rom, 'const_%s.hex' % name))
        exp = rd_data(os.path.join(ref, 'vectors', 'tables', 'const_%s.txt' % name), cpx)
        ld_rows = [tuple(float(x) for x in l.split()[1:]) for l in rd_lines(os.path.join(ref, 'liquid_dump', 'const_%s.txt' % ld)) if l.strip()]
        if len(words) != (1 << bps) or len(exp) != len(words) or ld_rows != exp:
            bad += 1
        alpha = {2: math.sqrt(0.5), 4: 1 / math.sqrt(10), 6: 1 / math.sqrt(42), 8: 1 / math.sqrt(170)}[bps]
        unit = alpha * scale
        for idx, (w, (re, im)) in enumerate(zip(words, exp)):
            for v, x in ((sx(w >> 18, 18), re), (sx(w & 0x3FFFF, 18), im)):
                tot += 1
                dev = abs(v - x * scale)
                maxdev = max(maxdev, dev)
                if dev > 0.5 + 0.02:            # 0,02: float32-Aufloesung der Tabellenwerte (6e-8 * 95400)
                    bad += 1
                if v == math.floor(x * scale + 0.5):
                    exact += 1
                # Konstellationsindex: ganzzahliger Pegel aus Tabelle und ROM muss derselbe sein
                if round(x / alpha) != round(v / unit):
                    badidx += 1
    R.krit('K2', bad == 0 and badidx == 0 and exact == tot and tot == 680, True,
           'Konstellationen: %d Komponenten (340 Punkte) gegen tables/const_*.txt (= liquid_dump/const_*.txt): '
           '%d Pegel-/Indexabweichungen, %d Werte ausserhalb 0,5 LSB, groesste Abweichung %.4f LSB (s18.6), '
           '%d von %d identisch mit round(float32-Tabellenwert * g * 8196 * 64)' % (tot, badidx, bad, maxdev, exact, tot))
    return maxdev


# ------------------------------------------------------------------ K3 Nachbartabellen
def k3_softtab(R, rom, ref):
    tot = bad = 0
    zero256 = 0
    for bps in (4, 6, 8):
        M = 1 << bps
        words = rd_hex(os.path.join(rom, 'softtab_%d.hex' % M))
        exp = []
        for l in rd_lines(os.path.join(ref, 'liquid_dump', 'softtab_%d.txt' % M)):
            if l.strip():
                i, rest = l.split(':')
                exp.append((int(i), [int(x) for x in rest.split()]))
        if len(words) != M or len(exp) != M:
            bad += 1
        for (i, nb), w in zip(exp, words):
            mine = [(w >> (bps * (3 - k))) & (M - 1) for k in range(4)]
            tot += 4
            bad += sum(1 for a, b in zip(mine, nb) if a != b)
            if bps == 8:
                zero256 += mine.count(0)
    R.krit('K3', bad == 0, True,
           'Nachbartabellen: %d Eintraege gegen liquid_dump/softtab_{16,64,256}.txt, %d Abweichungen; '
           'Vorkommen von Symbol 0 in der 256-QAM-Tabelle: %d (Soll 0, D04 §5.4)' % (tot, bad, zero256))


# ------------------------------------------------------------------ K4 S0/S1, K5 Pilot-PN
def k4_signs(R, rom, ref):
    tot = bad = 0
    cnt = {}
    for name, src in (('s0_sign.hex', 'S0_freq.txt'), ('s1_sign.hex', 'S1_freq.txt')):
        words = rd_hex(os.path.join(rom, name))
        exp = rd_data(os.path.join(ref, 'vectors', 'tables', src), cpx)
        if len(words) != 64 or len(exp) != 64:
            bad += 1
        for w, (re, im) in zip(words, exp):
            v = 0 if not (w & 2) else (-1 if (w & 1) else 1)
            tot += 1
            if im != 0.0 or float(v) != re or (w == 1):
                bad += 1
        cnt[name] = sum(1 for w in words if w & 2)
    # Gegenprobe mit liquid_dump/s0_s1.txt (Spalten k sctype S0 S1 ...)
    rows = [l.split() for l in rd_lines(os.path.join(ref, 'liquid_dump', 's0_s1.txt')) if l.strip() and not l.startswith('#')]
    s0 = rd_hex(os.path.join(rom, 's0_sign.hex'))
    s1 = rd_hex(os.path.join(rom, 's1_sign.hex'))
    dec = lambda w: 0 if not (w & 2) else (-1 if (w & 1) else 1)
    for r in rows:
        k = int(r[0])
        tot += 2
        bad += (dec(s0[k]) != int(r[2])) + (dec(s1[k]) != int(r[3]))
    R.krit('K4', bad == 0, True,
           'S0/S1-Vorzeichen: %d Vergleiche gegen tables/S0_freq.txt, S1_freq.txt und liquid_dump/s0_s1.txt, '
           '%d Abweichungen; belegte Bins M_S0 = %d (Soll 20), M_S1 = %d (Soll 40)'
           % (tot, bad, cnt['s0_sign.hex'], cnt['s1_sign.hex']))


def k5_pilot_pn(R, rom, ref):
    # Eigene m-Sequenz, hier gebildet (kein Import aus dem Generator): liquid msequence_default[8] =
    # {m=8, g=0x008E, a=0x0080, n=255} (L/src/sequence/src/msequence.c:51), msequence_advance (:166-177):
    # b = Paritaet(v & g); v = ((v << 1) | b) & n.
    exp = rd_data(os.path.join(ref, 'vectors', 'tables', 'pilot_pn.txt'))
    v = 0x80
    own = []
    for _ in range(len(exp)):
        x = v & 0x8E
        b = 0
        while x:
            b ^= x & 1
            x >>= 1
        v = ((v << 1) | b) & 255
        own.append(b)
    bad = sum(1 for a, b in zip(own, exp) if a != b)
    hexw = rd_hex(os.path.join(rom, 'pilot_pn.hex'))
    bad_hex = sum(1 for i, b in enumerate(exp) if hexw[i % 255] != b) if len(hexw) == 255 else len(exp)
    bad_own = sum(1 for a, b in zip(hexw, own) if a != b) + abs(255 - len(hexw))
    ld = rd_data(os.path.join(ref, 'liquid_dump', 'pilot_ms8.txt'))
    bad_ld = sum(1 for a, b in zip(hexw, ld) if a != b) + abs(len(ld) - len(hexw))
    R.krit('K5', bad == 0 and bad_hex == 0 and bad_own == 0 and bad_ld == 0 and len(exp) == 510, True,
           'Pilot-PN: m-Sequenz des Pruefskripts (m=8, g=0x8E, a=0x80; ohne Generator-Import) gegen '
           'tables/pilot_pn.txt: %d Bits, %d Abweichungen; pilot_pn.hex (255 bit, periodisch) gegen '
           'tables/pilot_pn.txt %d, gegen die m-Sequenz des Pruefskripts %d, gegen liquid_dump/pilot_ms8.txt %d'
           % (len(exp), bad, bad_hex, bad_own, bad_ld))


# ------------------------------------------------------------------ K6 Symboltabelle
def st_fields(w):
    return dict(type=(w >> 8) & 15, slot=(w >> 6) & 3, pilot=(w >> 5) & 1, pn_reset=(w >> 4) & 1,
                first=(w >> 3) & 1, last=(w >> 2) & 1, rsv=w & 3)


ST_SETS = (('dl_mix', 'dl'), ('ul_mix', 'ul'), ('ul_rach', 'ul'))
_st_cache = {}


def st_vectors(ref, d):
    """Vektoren eines Satzes fuer K6, einmal gelesen: cfg, s6-Kopfzeilen mit Traegerbelegung, s4, s5."""
    key = (ref, d)
    if key in _st_cache:
        return _st_cache[key]
    vd = os.path.join(ref, 'vectors', d)
    cfg = rd_cfg(os.path.join(vd, 'cfg.txt'))
    alloc = [int(x) for x in cfg['subcarrier_alloc']]         # 0 Null, 1 Pilot, 2 Daten (D09 §8.3)
    s6 = []
    for h, data in rd_recs(os.path.join(vd, 's6_ifft_in.txt'), cpx):
        nz = [v != (0.0, 0.0) for v in data]
        s6.append((h, len(data) == 64,
                   any(nz[k] for k in range(64) if alloc[k] == 2),
                   any(nz[k] for k in range(64) if alloc[k] == 1),
                   any(nz[k] for k in range(64) if alloc[k] == 0)))
    s4 = rd_recs(os.path.join(vd, 's4_modsym.txt'), int)
    s5 = {(int(h['sf']), int(h['sym'])): data for h, data in rd_recs(os.path.join(vd, 's5_map_freq.txt'), cpx)}
    out = dict(cfg=cfg, alloc=alloc, s6=s6, s4=s4, s5=s5,
               tx=[int(x) for x in cfg['pilot_symbols_tx']], rx=[int(x) for x in cfg['pilot_symbols_rx']])
    _st_cache[key] = out
    return out


def st_spec(pdl, pul):
    """Vollstaendige Soll-Tabelle 4 x 64 nach ARCH §5.1/§5.3 und docs/abweichungen/ap01.md §3, regelweise je Symbol
    aufgeschrieben (kein Generator-Import). pdl/pul = pilot_symbols der DL-/UL-Richtung aus cfg.txt.
    Rueckgabe: Liste von 4 Listen mit (type, slot, pilot, pn_reset, first, last)."""
    def dl(s, sf0):
        p = pdl[s]
        if sf0 and 49 <= s <= 62:                               # Slot 3 frei, Sync-Block (phy_bs.c:530-540)
            if s == 59:
                return (T['S0A'], 0, 0, 1, 0, 0)
            if s == 60:
                return (T['S0B'], 0, 0, 0, 0, 0)
            if s == 61:
                return (T['S1'], 0, 0, 0, 0, 0)
            if s == 62:
                return (T['SYNCINFO'], 0, 1, 0, 1, 1)
            return (T['NUR_PILOT'] if p else T['LEER'], 3, p, 0, 0, 0)
        if s < 2:
            return (T['DLCTRL'], 0, p, 0, int(s == 0), int(s == 1))
        if s == 2 or s == 63:
            return (T['LEER'], 0, p, 0, 0, 0)
        q, r = divmod(s - 3, 15)
        if r == 0:
            return (T['NUR_PILOT'], q, p, 0, 0, 0)
        return (T['DATA'], q, p, 0, int(r == 1), int(r == 14))

    def ul(s, sf0):
        p = pul[s]
        if sf0 and 49 <= s <= 62:                               # RA-Block statt Slot 3 (phy_ue.c:519-533)
            if s == 49:
                return (T['PTT_MARK'], 0, p, 0, 1, 0)
            if s == 50:
                return (T['S0A'], 0, 0, 1, 0, 0)
            if s == 51:
                return (T['S0B'], 0, 0, 0, 0, 0)
            if s == 52:
                return (T['S1'], 0, 0, 0, 0, 0)
            if s == 53:
                return (T['RA_REQ'], 0, 1, 0, 1, 1)
            if s == 54:
                return (T['PTT_MARK'], 0, p, 0, 0, 1)
            return (T['LEER'], 0, p, 0, 0, 0)
        if s in (30, 32):
            return (T['ULCTRL'], (s - 30) // 2, p, p, 1, 1)
        for sl in range(4):
            b = 15 * sl + (4 if sl >= 2 else 0)
            if b <= s < b + 14:
                return (T['DATA'], sl, p, p, int(s == b), int(s == b + 13))
        return (T['LEER'], 0, p, 0, 0, 0)

    return [[dl(s, False) for s in range(64)], [dl(s, True) for s in range(64)],
            [ul(s, False) for s in range(64)], [ul(s, True) for s in range(64)]]


def k6_symtab(R, rom, ref):
    words = rd_hex(os.path.join(rom, 'symtab_v1.hex'))
    ok_len = len(words) == 256
    if not ok_len:
        R.krit('K6a', False, True, 'symtab_v1.hex: %d Worte statt 256' % len(words))
        return
    tab = [[st_fields(w) for w in words[t * 64:(t + 1) * 64]] for t in range(4)]
    DL, DL0, UL, UL0 = range(4)
    TN = ('DL', 'DL-SF0', 'UL', 'UL-SF0')
    EXC = set((DL0, s) for s in SYMTAB_CFG_EXCEPT_DL_SF0) | set((UL0, s) for s in SYMTAB_CFG_EXCEPT_UL_SF0)
    BEARING = (T['DATA'], T['DLCTRL'], T['SYNCINFO'], T['ULCTRL'], T['RA_REQ'])
    CTRL = (T['DLCTRL'], T['SYNCINFO'], T['ULCTRL'], T['RA_REQ'])
    pre = {T['S0A']: 'S0a', T['S0B']: 'S0b', T['S1']: 'S1'}

    def tsel(role, sf):
        sf0 = (sf % 8) == 0
        return (DL0 if sf0 else DL) if role == 'dl' else (UL0 if sf0 else UL)

    # ---- (a) pilot-Bit gegen cfg.txt
    ncmp = nbad = nexc = 0
    for d, role in ST_SETS:
        V = st_vectors(ref, d)
        pdl, pul = (V['tx'], V['rx']) if role == 'dl' else (V['rx'], V['tx'])
        for t, plist in ((DL, pdl), (DL0, pdl), (UL, pul), (UL0, pul)):
            for s in range(64):
                if (t, s) in EXC:
                    nexc += 1
                    continue
                ncmp += 1
                nbad += tab[t][s]['pilot'] != plist[s]
    R.krit('K6a', nbad == 0, True,
           'Symboltabelle pilot-Bit gegen pilot_symbols_tx/rx in dl_mix, ul_mix, ul_rach/cfg.txt: %d Vergleiche, '
           '%d Abweichungen, %d ausgenommen (DL-SF0 %s, UL-SF0 %s)'
           % (ncmp, nbad, nexc, list(SYMTAB_CFG_EXCEPT_DL_SF0), list(SYMTAB_CFG_EXCEPT_UL_SF0)))

    # ---- (b) type/pn_reset/pilot gegen s6-Kopfzeilen, Traegerbelegung gegen die s6-Daten
    # Kopfzeilen-type (D09 §8.3): 'pilot' = ofdmframegen_writesymbol (mit Piloten), 'nopilot' = ohne,
    # 'S0a'/'S0b'/'S1' = Praeambelsymbol (ofdmframegen_write_S0a/S0b/S1: keine Piloten -> pilot-Bit muss 0 sein).
    ncmp = nbad = nskip = nleer = nocc = 0
    covered = set()
    exc_pilot = {}                                  # (t, sym) -> Zahl der pilot-Bit-Vergleiche gegen s6
    occ = {}                                        # (t, sym) -> [gesendet, davon mit belegten Datentraegern]
    first_bad = []
    for d, role in ST_SETS:
        for h, len_ok, dnz, pnz, nnz in st_vectors(ref, d)['s6']:
            sf, sym, typ, pnr = int(h['sf']), int(h['sym']), h['type'], int(h['pn_reset'])
            t = tsel(role, sf)
            e = tab[t][sym]
            if role == 'ul' and typ in ('zero', 'unwritten'):
                # nicht gesendetes Symbol: Belegung ist Sache der Zuweisung, nicht der Tabelle.
                # 'unwritten' im RA-Satz = PTT-Symbole 49/54 (phy_ue.c:520-533) -> muss PTT_MARK sein.
                if d == 'ul_rach' and typ == 'unwritten':
                    ncmp += 1
                    covered.add((t, sym))
                    if e['type'] != T['PTT_MARK']:
                        nbad += 1
                        first_bad.append((d, sf, sym, typ, T_NAMES[e['type']]))
                else:
                    nskip += 1
                continue
            ncmp += 1
            covered.add((t, sym))
            bad = not len_ok
            # Soll aus der Kopfzeile: Praeambeltyp <-> Tabellentyp, pilot-Bit <-> 'pilot'
            if typ in ('S0a', 'S0b', 'S1'):
                bad |= pre.get(e['type']) != typ
                want_pilot = 0
            elif typ in ('pilot', 'nopilot'):
                bad |= e['type'] in pre
                want_pilot = int(typ == 'pilot')
            else:
                bad = True
                want_pilot = None
            bad |= e['pilot'] != want_pilot
            if (t, sym) in EXC:
                exc_pilot[(t, sym)] = exc_pilot.get((t, sym), 0) + 1
            bad |= pnr != e['pn_reset']
            bad |= (h.get('syncinfo') == '1') != (e['type'] == T['SYNCINFO'])
            if typ == 'pilot':                      # Piloten werden nur auf sendenden Typen erzeugt
                bad |= e['type'] not in (T['DATA'], T['ULCTRL'], T['RA_REQ'], T['NUR_PILOT'], T['DLCTRL'], T['SYNCINFO'])
            # Traegerbelegung des IFFT-Eingangs
            nocc += 1
            bad |= nnz                              # Nulltraeger immer 0
            if typ in ('pilot', 'nopilot'):
                bad |= (typ == 'pilot') and not pnz # Pilot-Symbol: Pilottraeger belegt (sonst tragen sie Daten)
                bad |= pnz and not dnz and typ != 'pilot'
                bad |= dnz and e['type'] not in BEARING     # Daten nur auf DATA/Steuertypen (nie LEER/NUR_PILOT)
                bad |= (not dnz) and e['type'] in CTRL      # Steuersymbole sind immer belegt
                o = occ.setdefault((t, sym), [0, 0])
                o[0] += 1
                o[1] += dnz
            if e['type'] == T['LEER'] and not e['pilot']:
                nleer += 1                          # LEER ohne Pilot: der IFFT-Eingang der Referenz muss 0 sein
                bad |= dnz or pnz or nnz
            if bad:
                nbad += 1
                first_bad.append((d, sf, sym, typ, pnr, T_NAMES[e['type']] if e['type'] <= 10 else e['type'],
                                  e['pilot'], e['pn_reset'], dnz, pnz))
    exc_cov = all(exc_pilot.get(k, 0) > 0 for k in EXC)
    ncov = [sum(1 for (t, s) in covered if t == i) for i in range(4)]
    R.krit('K6b', nbad == 0 and exc_cov, True,
           'Symboltabelle type/pn_reset/pilot gegen s6_ifft_in.txt-Kopfzeilen und Traegerbelegung der s6-Daten '
           '(dl_mix, ul_mix, ul_rach): %d Symbole verglichen, %d Abweichungen, %d nicht gesendete UL-Symbole '
           '(zero/unwritten) uebersprungen; pilot-Bit an den 8 Ausnahmestellen gegen s6 geprueft: %s (%s); '
           'abgedeckte Tabellenplaetze DL %d, DL-SF0 %d, UL %d, UL-SF0 %d von je 64; Traegerbelegung an %d Symbolen '
           'geprueft; %d Symbole vom Typ LEER ohne Pilot mit IFFT-Eingang = 0 bestaetigt'
           % (ncmp, nbad, nskip, 'ja' if exc_cov else 'NEIN',
              ', '.join('%s %d: %dx' % (TN[t], s, exc_pilot.get((t, s), 0)) for (t, s) in sorted(EXC)),
              ncov[0], ncov[1], ncov[2], ncov[3], nocc, nleer))
    for b in first_bad[:8]:
        R.note('K6b Abweichung: %s' % (b,))

    # ---- (d) slot/first_of_slot/last_of_slot/type gegen die Abbildung s4 -> s5 der Vektoren
    # Jeder s4-Datensatz (Kanal mit Slotnummer) wird ueber genau die Symbole gelegt, die die Tabelle diesem Kanal
    # zuordnet (type + slot), beginnend im Symbol mit first_of_slot, endend im Symbol mit last_of_slot; Zellen je
    # Symbol nach dem pilot-Bit der Tabelle (Pilot-Symbol: nur Datentraeger, sonst alle Nicht-Null-Traeger,
    # Bin aufsteigend, phy_bs.c:212-216/phy_ue.c:679-689). Das Ergebnis muss gleich s5_map_freq sein.
    const = {}
    for bps, name in ((2, 'qpsk'), (4, 'qam16'), (6, 'qam64'), (8, 'qam256')):
        const[bps] = rd_data(os.path.join(ref, 'vectors', 'tables', 'const_%s.txt' % name), cpx)
    nrec = nbadrec = ncell = nrec_skip = 0
    mapped = set()                                  # (t, sym): durch mindestens einen Datensatz bestaetigt
    bad_d = []
    for d, role in ST_SETS:
        V = st_vectors(ref, d)
        alloc = V['alloc']
        used = set()                                # (sf, sym) mit abgebildeten Zellen in diesem Satz
        for h, syms4 in V['s4']:
            sf, kind, bps = int(h['sf']), h['kind'], int(h['bps'])
            t = tsel(role, sf)
            tb = tab[t]
            if kind in ('dlslot', 'ulslot'):
                sl = int(h['slot'])
                grp = [s for s in range(64) if tb[s]['type'] == T['DATA'] and tb[s]['slot'] == sl]
            elif kind == 'dlctrl':
                grp = [s for s in range(64) if tb[s]['type'] == T['DLCTRL']]
            elif kind == 'ulctrl':
                sl = int(h['slot'])
                grp = [s for s in range(64) if tb[s]['type'] == T['ULCTRL'] and tb[s]['slot'] == sl]
            elif kind == 'syncinfo':
                grp = [s for s in range(64) if tb[s]['type'] == T['SYNCINFO']]
            elif kind == 'rach':
                grp = [s for s in range(64) if tb[s]['type'] == T['RA_REQ']]
            else:
                grp = []
            if (sf, 0) not in V['s5']:              # Kanal fuer einen Subframe nach dem Ende des Satzes
                nrec_skip += 1
                continue
            nrec += 1
            why = None
            if not grp:
                why = 'kein Tabellenplatz'
            elif grp != list(range(grp[0], grp[-1] + 1)):
                why = 'Symbole nicht zusammenhaengend %s' % grp
            elif 'sym' in h and grp != [int(h['sym'])]:
                why = 'Symbol %s statt %s' % (grp, h['sym'])
            elif [s for s in grp if tb[s]['first']] != [grp[0]]:
                why = 'first_of_slot nicht genau am ersten Symbol %d' % grp[0]
            elif [s for s in grp if tb[s]['last']] != [grp[-1]]:
                why = 'last_of_slot nicht genau am letzten Symbol %d' % grp[-1]
            else:
                places = [(s, k) for s in grp for k in range(64)
                          if alloc[k] == 2 or (alloc[k] == 1 and not tb[s]['pilot'])]
                n_before_last = sum(1 for (s, k) in places if s != grp[-1])
                if len(places) < len(syms4):
                    why = '%d Plaetze fuer %d Zellen' % (len(places), len(syms4))
                elif len(grp) > 1 and n_before_last >= len(syms4):
                    why = 'letztes Symbol %d bleibt leer' % grp[-1]
                else:
                    c = const[bps]
                    for (s, k), sy in zip(places, syms4):
                        got = V['s5'][(sf, s)][k]
                        if abs(got[0] - c[sy][0]) > 1e-6 or abs(got[1] - c[sy][1]) > 1e-6:
                            why = 'Zelle sym %d bin %d: s5 %s, Soll %s' % (s, k, got, c[sy])
                            break
                        ncell += 1
                        used.add((sf, s))
            if why:
                nbadrec += 1
                bad_d.append((d, sf, kind, h.get('slot', h.get('sym', '')), why))
            else:
                for s in grp:
                    mapped.add((t, s))
        # Gegenrichtung: Symbole mit belegten Datentraegern im IFFT-Eingang muessen zu einem abgebildeten Kanal
        # gehoeren. Nur DL: der UE laesst Altdaten frueherer Subframes stehen (D09 §10 Nr. 13).
        if role == 'dl':
            for h, len_ok, dnz, pnz, nnz in V['s6']:
                if h['type'] in ('pilot', 'nopilot'):
                    key = (int(h['sf']), int(h['sym']))
                    if dnz != (key in used):
                        nbadrec += 1
                        bad_d.append((d, key[0], 's6', key[1], 'Datentraeger belegt=%d, abgebildet=%d' % (dnz, key in used)))
    # Tabellenplaetze mit Nutzlast-Typ, die kein Datensatz bestaetigt
    unm = [[s for s in range(64) if tab[t][s]['type'] in BEARING and (t, s) not in mapped] for t in range(4)]
    # DL und DL-SF0 sind von dl_mix vollstaendig belegt: dort darf kein unbestaetigter Platz bleiben.
    # UL/UL-SF0: die Saetze belegen nicht jeden Slot in jedem Subframe -> Zahl wird berichtet, Soll steht fest.
    ok_unm = not unm[DL] and not unm[DL0] and not unm[UL] and unm[UL0] == SYMTAB_UL_SF0_UNMAPPED
    nflag = [sum(tab[t][s]['first'] + tab[t][s]['last'] for s in range(64)) for t in range(4)]
    nflag_m = [sum(tab[t][s]['first'] + tab[t][s]['last'] for s in range(64) if (t, s) in mapped) for t in range(4)]
    R.krit('K6d', nbadrec == 0 and ok_unm, True,
           'Symboltabelle slot/first_of_slot/last_of_slot/type gegen die Abbildung s4_modsym -> s5_map_freq '
           '(dl_mix, ul_mix, ul_rach): %d Kanal-Datensaetze (%d ohne gesendeten Subframe uebersprungen), %d Zellen, %d Abweichungen; durch die Abbildung '
           'bestaetigte Plaetze DL %d, DL-SF0 %d, UL %d, UL-SF0 %d; Nutzlast-Plaetze ohne Datensatz: DL %s, DL-SF0 %s, '
           'UL %s, UL-SF0 %s (Soll UL-SF0: %s, nur ueber K6c geprueft); first/last-Bits auf bestaetigten Plaetzen '
           '%d von %d'
           % (nrec, nrec_skip, ncell, nbadrec, *[sum(1 for (t, s) in mapped if t == i) for i in range(4)],
              unm[DL], unm[DL0], unm[UL], unm[UL0], SYMTAB_UL_SF0_UNMAPPED, sum(nflag_m), sum(nflag)))
    for b in bad_d[:8]:
        R.note('K6d Abweichung: %s' % (b,))

    # ---- (c) vollstaendige Soll-Tabelle (ARCH §5.1/§5.3, Festlegungen docs/abweichungen/ap01.md §3):
    # alle 12 bit aller 256 Worte, damit auch "SF0-Tabelle = Normaltabelle ausserhalb 49..62" und
    # zusaetzlich gesetzte first/last/slot-Bits.
    V = st_vectors(ref, 'dl_mix')
    spec = st_spec(V['tx'], V['rx'])
    bad = 0
    perfield = dict(type=0, slot=0, pilot=0, pn_reset=0, first=0, last=0, rsv=0)
    bad_c = []
    for t in range(4):
        for s in range(64):
            e = tab[t][s]
            want = dict(zip(('type', 'slot', 'pilot', 'pn_reset', 'first', 'last'), spec[t][s]), rsv=0)
            diff = [f for f in want if e[f] != want[f]]
            for f in diff:
                perfield[f] += 1
            if diff:
                bad += 1
                bad_c.append((TN[t], s, diff))
    same_dl = sum(1 for s in range(64) if not 49 <= s <= 62 and words[64 + s] != words[s])
    same_ul = sum(1 for s in range(64) if not 49 <= s <= 62 and words[192 + s] != words[128 + s])
    # Zellenplaetze je Slot: belegt = (kein Pilot-Symbol und Traeger != NULL) oder Traeger = DATA
    cells = lambda e: 32 if e['pilot'] else 40
    dlc = [sum(cells(tab[DL][s]) for s in range(64) if tab[DL][s]['type'] == T['DATA'] and tab[DL][s]['slot'] == sl) for sl in range(4)]
    ulc = [sum(cells(tab[UL][s]) for s in range(64) if tab[UL][s]['type'] == T['DATA'] and tab[UL][s]['slot'] == sl) for sl in range(4)]
    ctl = sum(cells(tab[DL][s]) for s in range(64) if tab[DL][s]['type'] == T['DLCTRL'])
    okc = dlc == [512] * 4 and ulc == [504] * 4 and ctl == 64
    R.krit('K6c', bad == 0 and same_dl == 0 and same_ul == 0 and okc, True,
           'Symboltabelle gegen die vollstaendige Soll-Tabelle des Pruefskripts (ARCH §5.1/§5.3, abweichungen/ap01 §3; '
           'alle Felder aller 256 Worte): %d abweichende Worte (Felder: %s); DL-SF0 = DL ausserhalb 49..62: '
           '%d Abweichungen, UL-SF0 = UL ausserhalb 49..62: %d; Zellenplaetze DL-Slots %s (Soll 512), UL-Slots %s '
           '(Soll 504), DLCTRL %d (Soll 64)'
           % (bad, ', '.join('%s %d' % kv for kv in perfield.items()), same_dl, same_ul, dlc, ulc, ctl))
    for b in bad_c[:8]:
        R.note('K6c Abweichung: %s' % (b,))


# ------------------------------------------------------------------ K7 FIR
def k7_fir(R, rom, coe):
    words = [sx(w, 16) for w in rd_hex(os.path.join(rom, 'fir129.hex'))]
    if not os.path.exists(coe):
        R.krit('K7', False, True, 'FIR: Referenzdatei %s nicht lesbar' % coe)
        return
    body = open(coe).read().split('CoefData')[1]
    exp = [int(x) for x in re.findall(r'-?\d+', body)]
    bad = sum(1 for a, b in zip(words, exp) if a != b) + abs(len(words) - len(exp))
    sym = words == words[::-1]
    R.krit('K7', bad == 0 and len(words) == 129 and sum(words) == 131074 and sym, True,
           'FIR: %d Koeffizienten gegen coefile_int.coe, %d Abweichungen; Summe %d (Soll 131074), symmetrisch: %s'
           % (len(words), bad, sum(words), 'ja' if sym else 'nein'))


# ------------------------------------------------------------------ K8 Praeambel
def k8_preamble(R, rom, ref):
    words = rd_hex(os.path.join(rom, 'preamble_i16.hex'))
    romv = [(sx(w >> 16, 16), sx(w & 0xFFFF, 16)) for w in words]
    ok_len = len(romv) == 204
    tix = {'S0a': 0, 'S0b': 1, 'S1': 2}

    def cmp_set(d):
        p = os.path.join(ref, 'vectors', d, 's7_time_i16.txt')
        nrec = nval = nbad = 0
        maxd = 0
        seen = set()
        if not os.path.exists(p):
            return 0, 0, 0, 0, seen
        for h, v in rd_recs(p, ints):
            if h.get('type') not in tix:
                continue
            nrec += 1
            seen.add(h['type'])
            t = tix[h['type']]
            if len(v) != 68:
                nbad += 1
                continue
            for n, row in enumerate(v):
                for c in range(2):
                    nval += 1
                    dv = abs(romv[t * 68 + n][c] - row[c])
                    if dv:
                        nbad += 1
                        maxd = max(maxd, dv)
        return nrec, nval, nbad, maxd, seen

    tot_rec = tot_val = tot_bad = tot_max = 0
    seen_all = set()
    for d in ('dl_mix', 'ul_rach'):
        nrec, nval, nbad, maxd, seen = cmp_set(d)
        R.note('K8 %s/s7_time_i16.txt: %d Praeambel-Datensaetze, %d I16-Werte, %d Abweichungen, groesste %d LSB'
               % (d, nrec, nval, nbad, maxd))
        tot_rec += nrec
        tot_val += nval
        tot_bad += nbad
        tot_max = max(tot_max, maxd)
        seen_all |= seen
    R.krit('K8', ok_len and tot_bad == 0 and tot_rec > 0 and seen_all == set(tix), True,
           'Praeambel-ROM (3 x 68 I16-Paare) gegen type=S0a/S0b/S1 in dl_mix und ul_rach/s7_time_i16.txt: '
           '%d Datensaetze, %d I16-Werte, %d Abweichungen, groesste %d LSB' % (tot_rec, tot_val, tot_bad, tot_max))
    # alle uebrigen Saetze (nicht im PLAN verlangt)
    xrec = xval = xbad = xmax = 0
    vdir = os.path.join(ref, 'vectors')
    for d in sorted(os.listdir(vdir)):
        if d in ('dl_mix', 'ul_rach', 'tables') or not os.path.isdir(os.path.join(vdir, d)):
            continue
        nrec, nval, nbad, maxd, _ = cmp_set(d)
        xrec += nrec
        xval += nval
        xbad += nbad
        xmax = max(xmax, maxd)
    R.krit('K8x', xbad == 0, False,
           'Praeambel-ROM gegen alle uebrigen Saetze mit s7_time_i16.txt: %d Datensaetze, %d I16-Werte, '
           '%d Abweichungen, groesste %d LSB' % (xrec, xval, xbad, xmax))
    # Abstand der exakten Werte zur naechsten Ganzzahlgrenze (Empfindlichkeit gegen float32-Rundung)
    s0t = rd_data(os.path.join(ref, 'vectors', 'tables', 's0_time.txt'), cpx)
    s1t = rd_data(os.path.join(ref, 'vectors', 'tables', 's1_time.txt'), cpx)
    seqs = [[s0t[(i + 56) % 64] for i in range(68)], [s0t[(i + 60) % 64] for i in range(68)],
            [s1t[(i + 60) % 64] for i in range(68)]]
    bad = 0
    margin = 1.0
    for t in range(3):
        for n in range(68):
            for c in range(2):
                x = 8196.0 * float(np.float32(seqs[t][n][c]))
                bad += int(x) != romv[t * 68 + n][c]
                fr = abs(x) - math.floor(abs(x))
                if abs(x) >= 1e-3:              # exakte Nullen (Betrag < 1e-3 LSB) ausgenommen
                    margin = min(margin, fr, 1.0 - fr)
    R.krit('K8t', bad == 0, False,
           'Praeambel-ROM gegen (int)(8196.0 * float32) aus tables/s0_time.txt, s1_time.txt: 408 Werte, %d Abweichungen; '
           'kleinster Abstand eines Werts zur Abschneidegrenze %.4f LSB' % (bad, margin))


# ------------------------------------------------------------------ K10 Projektor
CHEST_F = (1, 7, 9, 15, 18)        # Nachkommabits der gekuerzten Koeffizienten c'_j im Pruef-Rechenweg


def rshr(v, s):
    """Rechtsschieben mit 'halb aufrunden'."""
    return (v + (1 << (s - 1))) >> s if s > 0 else v << (-s)


def k10_chest(R, rom):
    w = [sx(v, 18) for v in rd_hex(os.path.join(rom, 'chest_proj.hex'))]
    ok_len = len(w) == 405
    A = [[w[j * 40 + n] for n in range(40)] for j in range(5)]
    S = [[w[200 + n * 5 + j] for j in range(5)] for n in range(40)]
    E = w[400:405]
    # unabhaengige Referenz: H = X pinv(X) mit Vandermonde in x = fx/64 wie polyf_fit (float64, SVD)
    x = np.array([(n - 20) / 64.0 for n in range(40)])
    X = np.vander(x, 5, increasing=True)
    H = X @ np.linalg.pinv(X)
    Sf = np.array(S, dtype=np.float64)
    Af = np.array([[A[j][n] / float(1 << E[j]) for n in range(40)] for j in range(5)])
    Hq = Sf @ Af
    maxH = float(np.max(np.abs(H)))
    rowsum = float(np.max(np.sum(np.abs(H), axis=1)))
    dH = float(np.max(np.abs(Hq - H)))
    # Synthese-Spalten muessen exakt Polynome vom Grad j sein: (j+1)-te Differenz = 0, j-te != 0
    npoly = 0
    for j in range(5):
        d = [S[n][j] for n in range(40)]
        for _ in range(j):
            d = [b - a for a, b in zip(d, d[1:])]
        npoly += (len(set(d)) != 1) or d[0] == 0
    # Orthogonalitaet der ganzzahligen Spalten
    north = sum(1 for i in range(5) for j in range(i) if sum(S[n][i] * S[n][j] for n in range(40)) != 0)
    amax = [max(abs(v) for v in A[j]) for j in range(5)]
    # Analyse-Mantissen = gerundeter exakter Wert P_j(n) 2^E_j / N_j (Ganzzahlrechnung aus den Synthese-Spalten);
    # E_j groesstmoeglich mit Mantisse < 2^17
    nana = 0
    for j in range(5):
        nj = sum(S[n][j] ** 2 for n in range(40))
        for n in range(40):
            p = abs(S[n][j])
            r = (2 * (p << E[j]) + nj) // (2 * nj) if nj else -1
            nana += A[j][n] != (r if S[n][j] >= 0 else -r)
        nana += not ((1 << 16) <= amax[j] < (1 << 17))
    R.note('K10 Projektor: max|H| = %.4f (Soll ca. 0,47), groesste Zeilenbetragssumme %.3f (D04 §4.7: 2,45), '
           'max|S*A - H| = %.2e (H aus numpy-pinv), Synthese-Spalten nicht exakt polynomial: %d, nicht orthogonal: %d, '
           'Analyse-Mantissen ungleich gerundetem exaktem Wert: %d, '
           'E_j = %s, groesste Analyse-Mantissen %s, groesste Synthese-Werte %s'
           % (maxH, rowsum, dH, npoly, north, nana, E, amax, [max(abs(S[n][j]) for n in range(40)) for j in range(5)]))

    # Pruef-Rechenweg (Vorschlag; normativ wird das Golden-Model, ARCH §6):
    #   c_j   = sum_n A[j][n] * Y[n]                 exakt (Akkumulator <= 44 bit)
    #   c'_j  = rshr(c_j, E_j - F_j)                 F_j Nachkommabits
    #   Z[n]  = rshr(sum_j (S[n][j] * c'_j) << (Fmax - F_j), Fmax)
    def project(Y, F):
        c = [sum(A[j][n] * Y[n] for n in range(40)) for j in range(5)]
        if F is None:
            Em = max(E)
            return [rshr(sum((S[n][j] * c[j]) << (Em - E[j]) for j in range(5)), Em) for n in range(40)], c
        cp = [rshr(c[j], E[j] - F[j]) for j in range(5)]
        Fm = max(F)
        return [rshr(sum((S[n][j] * cp[j]) << (Fm - F[j]) for j in range(5)), Fm) for n in range(40)], cp

    # ganzzahlwertige Polynome 4. Grades: Linearkombination der Binomialpolynome C(n, k), k = 0..4
    from math import comb
    seed = 0x1234ABCD

    def lcg():
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return seed >> 8

    lim = (1 << 17) - 1
    polys = [[lim] * 40, [-lim] * 40, [(n - 20) * 6553 for n in range(40)], [comb(n, 4) for n in range(40)],
             [lim - comb(n, 4) - comb(39 - n, 4) for n in range(40)]]
    tries = 0
    while len(polys) < 2005 and tries < 200000:
        tries += 1
        cf = [(lcg() % (2 * r + 1)) - r for r in (120000, 6000, 320, 14, 1)]
        # jede zweite Darstellung um n -> 39 - n gespiegelt, damit beide Raender belegt werden
        y = [sum(cf[k] * comb(n if tries % 2 else 39 - n, k) for k in range(5)) for n in range(40)]
        if max(abs(v) for v in y) <= lim:
            polys.append(y)
    amp = max(max(abs(v) for v in y) for y in polys)
    res = {}
    for label, F, G, passes in (('volle Breite, 1 Durchlauf', None, 0, 1), ('F = %s, 1 Durchlauf' % (CHEST_F,), CHEST_F, 0, 1),
                                ('F = %s, G = 2, 2 Durchlaeufe (Rest nachprojiziert)' % (CHEST_F,), CHEST_F, 2, 2)):
        worst = 0
        cbits = [0] * 5
        for y in polys:
            Y = [v << G for v in y]
            z, c = project(Y, F)
            cbits = [max(a, abs(b).bit_length() + 1) for a, b in zip(cbits, c)]
            if passes == 2:
                z2, _ = project([a - b for a, b in zip(Y, z)], F)
                z = [a + b for a, b in zip(z, z2)]
            out = [rshr(v, G) for v in z]
            worst = max(worst, max(abs(a - b) for a, b in zip(out, y)))
        res[label] = worst
        R.note('K10 %d ganzzahlwertige Polynome 4. Grades, Amplitude bis %d: %s -> groesster Fehler %d LSB; '
               'Koeffizientenbreiten %s bit' % (len(polys), amp, label, worst, cbits))
    # beliebige (nicht polynomiale) Daten gegen round(H y), H exakt in Bruechen aus den Synthese-Spalten
    from fractions import Fraction
    Nj = [sum(S[n][j] ** 2 for n in range(40)) for j in range(5)]
    wr = 0
    for _ in range(200):
        y = [(lcg() % (2 * lim + 1)) - lim for _ in range(40)]
        z, _ = project(y, CHEST_F)
        cex = [Fraction(sum(S[n][j] * y[n] for n in range(40)), Nj[j]) for j in range(5)]
        for n in range(40):
            hx = sum(S[n][j] * cex[j] for j in range(5))
            ex = (2 * hx.numerator + hx.denominator) // (2 * hx.denominator)
            wr = max(wr, abs(z[n] - ex))
    R.note('K10 200 Zufallsvektoren (s18, nicht polynomial), F = %s, 1 Durchlauf, gegen round(H y) exakt: '
           'groesster Fehler %d LSB' % (CHEST_F, wr))
    worst = res['F = %s, 1 Durchlauf' % (CHEST_F,)]
    R.krit('K10', ok_len and worst <= 1 and wr <= 1 and abs(maxH - 0.47) < 0.01 and dH < 1e-5 and npoly == 0 and north == 0 and nana == 0, True,
           'Projektor: Polynom 4. Grades reproduziert auf %d LSB (Soll <= 1; %d Polynome, Amplitude bis %d von 131071, '
           'Festkomma-Rechenweg mit s18-Konstanten, 1 Durchlauf), max|H| = %.4f (Soll ca. 0,47), max|S*A - H| = %.1e'
           % (worst, len(polys), amp, maxH, dH))


# ------------------------------------------------------------------ K11 uebrige Tabellen (keine Referenzdatei)
def k11_misc(R, rom, ref):
    # Sinus
    s = [sx(v, 16) for v in rd_hex(os.path.join(rom, 'sin1024.hex'))]
    bad = 0 if len(s) == 1024 else 1
    maxd = 0.0
    nclip = 0
    for i, v in enumerate(s):
        x = 32768.0 * math.sin(2 * math.pi * i / 1024)
        d = abs(v - x)
        if abs(x) > 32767.5:
            nclip += 1
            bad += abs(v) != 32767
        else:
            maxd = max(maxd, d)
            bad += d > 0.5 + 1e-6
    bad += sum(1 for i in range(1024) if s[i] != -s[(i + 512) & 1023]) + sum(1 for i in range(257) if s[i] != s[512 - i])
    R.krit('K11a', bad == 0, True,
           'sin1024: 1024 Werte gegen 32768*sin(2 pi i/1024) (float64): %d Verstoesse, groesste Abweichung %.4f LSB, '
           '%d begrenzte Werte (+-32767 bei i = 256, 768), Symmetrien ok' % (bad, maxd, nclip))
    # Drehfaktoren
    tw = rd_hex(os.path.join(rom, 'twiddle64.hex'))
    bad = 0 if len(tw) == 32 else 1
    maxd = 0.0
    for k, w in enumerate(tw):
        c, sn = sx(w >> 18, 18), sx(w & 0x3FFFF, 18)
        for v, x in ((c, math.cos(2 * math.pi * k / 64)), (sn, math.sin(2 * math.pi * k / 64))):
            d = abs(v - 65536.0 * x)
            maxd = max(maxd, d)
            bad += d > 0.5 + 1e-6
    R.krit('K11b', bad == 0, True,
           'twiddle64: 64 Werte gegen 65536*cos/sin(2 pi k/64) (float64): %d Verstoesse, groesste Abweichung %.4f LSB; '
           'k=0: (%d, %d)' % (bad, maxd, sx(tw[0] >> 18, 18), sx(tw[0] & 0x3FFFF, 18)))
    # Pilot-Fit
    pf = rd_hex(os.path.join(rom, 'pilot_fit_w.hex'))
    xs = [-18, -13, -8, -3, 2, 7, 12, 17]
    w0 = [(w >> 12) & 0xFFF for w in pf[:8]]
    w1 = [sx(w & 0xFFF, 12) for w in pf[:8]]
    bad = 0 if len(pf) == 9 else 1
    bad += sum(w0) != 8400
    bad += sum(a * x for a, x in zip(w0, xs)) != 0
    bad += sum(w1) != 0
    bad += sum(b * x for b, x in zip(w1, xs)) != 8400
    bad += pf[8] != (2 ** 32 * 2 + 8400) // (2 * 8400)
    A = np.linalg.pinv(np.vander(np.array(xs, dtype=float), 2, increasing=True))    # 2 x 8
    dev = max(float(np.max(np.abs(A[0] * 8400 - np.array(w0)))), float(np.max(np.abs(A[1] * 8400 - np.array(w1)))))
    bad += dev > 1e-6
    R.krit('K11c', bad == 0, True,
           'pilot_fit_w: w0 = %s, w1 = %s, Nenner 8400; exakte Momentbedingungen und Vergleich mit numpy-Ausgleichsgerade: '
           '%d Verstoesse (groesste Abweichung %.1e); Kehrwert-Wort %d' % (w0, w1, bad, dev, pf[8] if len(pf) > 8 else -1))
    # S0-Gewichte gegen tables/s0_time.txt
    sw = rd_hex(os.path.join(rom, 's0_weight.hex'))
    s0t = rd_data(os.path.join(ref, 'vectors', 'tables', 's0_time.txt'), cpx)
    bad = 0 if len(sw) == 32 else 1
    maxd = 0.0
    maxp = 0.0
    exact_w = 0
    for i, v in enumerate(sw):
        a = complex(*s0t[i])
        b = complex(*s0t[i + 32])
        x = (a * b.conjugate()) * 16384.0
        d = abs(v - x.real)
        maxd = max(maxd, d)
        maxp = max(maxp, abs(x.imag))
        bad += d > 0.5 + 0.03                  # 0,03: float32-Aufloesung der Tabelle (5 * 16384 * 2 * 6e-8)
        exact_w += v == math.floor(x.real + 0.5)
    R.krit('K11d', bad == 0 and exact_w == 32, True,
           's0_weight: 32 Werte gegen s0[i]*conj(s0[i+32])*2^14 aus tables/s0_time.txt: %d Verstoesse, groesste Abweichung '
           '%.4f LSB, %d von 32 identisch mit round(float-Wert), groesster Imaginaerteil %.1e LSB, Summe %d (Soll 32*2^14 = 524288 +- Rundung), Maximum %d'
           % (bad, maxd, exact_w, maxp, sum(sw), max(sw)))


# ------------------------------------------------------------------ K12 Sendeformat FMT_M1 (ARCH §17 W1)
M1_CONST = (('qpsk', 2), ('qam16', 4), ('qam64', 6), ('qam256', 8))
M1_FILES = ['const_%s_s20p8.hex' % n for n, _ in M1_CONST] + ['twiddle64_tx_s20p18.hex']


def _model():
    sys.path.insert(0, os.path.join(FPGA, 'model'))
    from hnap_fxp import tx, fft64            # noqa: E402
    return tx, fft64


def rd_hex_hdr(path):
    """(Datenzeilen als Text, WIDTH/DEPTH-Kopfzeile oder None) - fuer den Textvergleich der Datenworte."""
    data, wd = [], None
    with open(path) as f:
        for l in f:
            t = l.strip()
            if t.startswith('//'):
                if 'WIDTH=' in t:
                    wd = t[2:].strip()
                continue
            if t:
                data.append(t)
    return data, wd


def k12_fmt_m1(R, rom, ref):
    tx, fft64 = _model()
    # K12a Konstellationen s20.8
    g = 1.0 / math.sqrt(40.0)
    scale = g * 8196.0 * 256.0
    tot = bad = badidx = badmod = badlen = 0
    maxdev = 0.0
    for name, bps in M1_CONST:
        words = rd_hex(os.path.join(rom, 'const_%s_s20p8.hex' % name))
        exp = rd_data(os.path.join(ref, 'vectors', 'tables', 'const_%s.txt' % name), cpx)
        mod = tx.FMT_M1.const_rom(bps)
        if len(words) != (1 << bps) or len(exp) != len(words) or len(mod) != len(words):
            badlen += 1
        if any(w >> 40 for w in words):
            badlen += 1
        alpha = {2: math.sqrt(0.5), 4: 1 / math.sqrt(10), 6: 1 / math.sqrt(42), 8: 1 / math.sqrt(170)}[bps]
        unit = alpha * scale
        for w, (xre, xim), (mi, mq) in zip(words, exp, mod):
            vi, vq = sx(w >> 20, 20), sx(w & 0xFFFFF, 20)
            badmod += (vi, vq) != (mi, mq)
            for v, x in ((vi, xre), (vq, xim)):
                tot += 1
                dev = abs(v - x * scale)
                maxdev = max(maxdev, dev)
                if dev > 0.5 + 0.08:            # 0,08: float32-Aufloesung der Tabellenwerte (6e-8 * 381 000)
                    bad += 1
                if round(x / alpha) != round(v / unit):
                    badidx += 1
    R.krit('K12a', badlen == 0 and bad == 0 and badidx == 0 and badmod == 0 and tot == 680, True,
           'FMT_M1-Konstellationen s20.8: %d Komponenten (340 Punkte) gegen tables/const_*.txt: %d Pegel-/Indexabweichungen, '
           '%d Werte ausserhalb 0,5 LSB, groesste Abweichung %.4f LSB; gegen model tx.FMT_M1.const_rom: %d Punkte verschieden; '
           'Laengen-/Breitenfehler %d' % (tot, badidx, bad, maxdev, badmod, badlen))
    # K12b Drehfaktoren der Sende-IFFT s20.18
    tw = rd_hex(os.path.join(rom, 'twiddle64_tx_s20p18.hex'))
    tw16 = rd_hex(os.path.join(rom, 'twiddle64.hex'))
    mc, ms = fft64.twiddle_table(18)
    bad = 0 if len(tw) == 32 and not any(w >> 40 for w in tw) else 1
    badmod = badrel = 0
    maxd = 0.0
    for k, w in enumerate(tw):
        c, sn = sx(w >> 20, 20), sx(w & 0xFFFFF, 20)
        for v, x in ((c, math.cos(2 * math.pi * k / 64)), (sn, math.sin(2 * math.pi * k / 64))):
            d = abs(v - 262144.0 * x)
            maxd = max(maxd, d)
            bad += d > 0.5 + 1e-6
        badmod += (c, sn) != (mc[k], ms[k])
        if k < len(tw16):                       # gleiche Groesse wie das s18.16-ROM: |v18 - 4 v16| <= 2
            c16, s16 = sx(tw16[k] >> 18, 18), sx(tw16[k] & 0x3FFFF, 18)
            badrel += abs(c - 4 * c16) > 2 or abs(sn - 4 * s16) > 2
    R.krit('K12b', bad == 0 and badmod == 0 and badrel == 0, True,
           'twiddle64_tx_s20p18: 64 Werte gegen 262144*cos/sin(2 pi k/64) (float64): %d Verstoesse, groesste Abweichung '
           '%.4f LSB; gegen model fft64.twiddle_table(18): %d Worte verschieden; gegen twiddle64.hex (x4, +-2): %d Verstoesse; '
           'k=0: (%d, %d)' % (bad, maxd, badmod, badrel, sx(tw[0] >> 20, 20) if tw else 0, sx(tw[0] & 0xFFFFF, 20) if tw else 0))
    # K12c Pilotwert (kein ROM: localparam PILOT in hnap_ofdm_tx.v)
    pm = tx.FMT_M1.pilot_value()
    pf = math.floor(8196.0 * 256.0 / math.sqrt(40.0) + 0.5)
    pr = None
    m = re.search(r"localparam\s+signed\s+\[19:0\]\s+PILOT\s*=\s*20'sd(\d+)\s*;",
                  open(os.path.join(FPGA, 'rtl', 'hnap_ofdm_tx.v'), encoding='utf-8').read())
    if m:
        pr = int(m.group(1))
    R.krit('K12c', pm == pf == pr == 331751, True,
           'Pilotwert s20.8: model tx.FMT_M1.pilot_value() = %d, round(8196*256/sqrt(40)) (float64) = %d, '
           'rtl/hnap_ofdm_tx.v localparam PILOT = %s (Soll 331751)' % (pm, pf, pr))
    # K12d bitgleich zu den frueheren Vorschlagsdateien (AP-M1, tb/apm1/rom_request/)
    req = os.path.join(FPGA, 'tb', 'apm1', 'rom_request')
    if not os.path.isdir(req):
        # Korrektur 2026-11-25 (Pruefbefund A2): fehlendes Verzeichnis ist ein hartes FAIL, kein 'PASS info'
        R.krit('K12d', False, True, 'tb/apm1/rom_request/ nicht vorhanden - Vergleich nicht moeglich')
        return
    nw = nbad = nhdr = 0
    for f in M1_FILES:
        a, wa = rd_hex_hdr(os.path.join(rom, f))
        b, wb = rd_hex_hdr(os.path.join(req, f))
        nw += len(a)
        nbad += abs(len(a) - len(b)) + sum(1 for x, y in zip(a, b) if x != y)
        nhdr += wa != wb
    R.krit('K12d', nbad == 0 and nhdr == 0 and nw == 372, True,
           'Datenworte gegen tb/apm1/rom_request/ (AP-M1, aus dem Golden-Model geschrieben): %d Dateien, %d Worte '
           '(Soll 372), %d Worte textlich verschieden, %d WIDTH/DEPTH-Kopfzeilen verschieden' % (len(M1_FILES), nw, nbad, nhdr))


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rom', default=os.path.join(FPGA, 'rtl', 'rom'))
    ap.add_argument('--ref', default=os.path.join(FPGA, 'ref'))
    ap.add_argument('--coe', default='/home/kevin/openwifi/openwifi-hw/adi-hdl/library/util_fir_int/coefile_int.coe')
    ap.add_argument('--report', default=None)
    ap.add_argument('--only', default=None)
    a = ap.parse_args()
    R = Report()
    checks = [('K1', lambda: k1_interleaver(R, a.rom, a.ref)), ('K2', lambda: k2_const(R, a.rom, a.ref)),
              ('K3', lambda: k3_softtab(R, a.rom, a.ref)), ('K4', lambda: k4_signs(R, a.rom, a.ref)),
              ('K5', lambda: k5_pilot_pn(R, a.rom, a.ref)), ('K6', lambda: k6_symtab(R, a.rom, a.ref)),
              ('K7', lambda: k7_fir(R, a.rom, a.coe)), ('K8', lambda: k8_preamble(R, a.rom, a.ref)),
              ('K10', lambda: k10_chest(R, a.rom)), ('K11', lambda: k11_misc(R, a.rom, a.ref)),
              ('K12', lambda: k12_fmt_m1(R, a.rom, a.ref))]
    only = set(a.only.split(',')) if a.only else None
    for kid, fn in checks:
        if only and kid not in only:
            continue
        try:
            fn()
        except Exception as e:                   # fehlende/defekte Datei = nicht erfuellt
            R.krit(kid, False, True, 'Pruefung abgebrochen: %s: %s' % (type(e).__name__, e))
    if a.report:
        with open(a.report, 'w') as f:
            f.write('\n'.join(R.lines) + '\n')
    print('check_roms: %d harte Kriterien nicht erfuellt' % R.fail_hard)
    return 1 if R.fail_hard else 0


if __name__ == '__main__':
    sys.exit(main())
