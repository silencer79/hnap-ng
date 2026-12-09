"""
rx_backend.py - Festkomma-Golden-Model des Empfangs-Backends (AP-M2): entzerrte Zellen -> Softbits ->
Deinterleaver -> Depunktierung/Viterbi -> Descrambler -> CRC-Prüfung -> DLCTRL-Auswertung.
Normativ für hnap_demap_soft (AP-18), hnap_viterbi27 (AP-17) und hnap_rx_backend (AP-23), ARCH §6.6.

Stufen (Bezeichnung wie D09 §8.4/§8.5; "m" = Model):
  m1  Zellen eines Kanals in Demapper-Reihenfolge, je Komponente s16.13 (aus r1_rxfreq / b1_bs_rxfreq
      quantisiert: floor(x * 8192 + 0,5), sättigend)
  m2  Softbuf-Inhalt: Softbit p an Adresse p (= r2_llr / b2_bs_llr; bei Steuerkanälen ohne Gegenstück)
  m3  Eingang des Dekoders in Codebit-Reihenfolge (= r3_fecin_soft / b3_bs_fecin_soft):
      Datenslot  m3[i] = m2[tab[i]]  (Interleaver-Vorwärtstabelle, ARCH §1.3 Nr. 1)
      Steuerkanal m3[i] = m2[i]
  m4  dekodierte Bytes (= r4_dec_bytes / b4_bs_dec_bytes; DLCTRL/Sync-Info noch gescrambelt)
  m5  Ergebnis: Klartext (nach Descrambler), crc_ok, DLCTRL-Zuweisungen

Zellenfolge (phy_demod_soft, H/phy/phy_common.c:170-190): OFDM-Symbole des Kanals aufsteigend, darin Bins
0..63 aufsteigend; eine Zelle zählt, wenn "(Symbol ohne Pilot und Träger != NULL) oder Träger == DATA".
Sync-Info und RACH: nur DATA-Träger eines Symbols (H/phy/phy_ue.c:330-336, H/phy/phy_bs.c:418-424).

Kanäle:
  kind      Symbole                       Pilot-Tabelle  Modulation/Code        Softbuf  Dekoder liest
  dlslot    4+15s .. 17+15s               DL             MCS                    8*enc    alle (r=3/4: punktiert)
  dlctrl    0, 1                          DL             QPSK r=1/2, 6 Byte     128      die ersten 108
  syncinfo  62 (nur Subframe 0)           -              QPSK r=1/2, 3 Byte     64       die ersten 60
  ulslot    15s (+4 ab s=2) .. +13        UL             MCS                    8*enc    alle
  ulctrl    30 + 2s                       UL             QPSK r=1/2, 3 Byte     64       die ersten 60
  rach      ein Symbol (RA-Empfänger)     -              QPSK r=1/2, 3 Byte     64       die ersten 60

Demapper-Modi (ARCH §11 Nr. 9, §6.6):
  compat = False (Vorgabe der PL)  alle ceil(Softbuf/bps) Zellen werden demoduliert; überzählige Softbits der
                                   letzten Zelle (nur MCS 5: 2 von 6) entfallen.
  compat = True  (COMPAT.last_cell_erasure, Vergleichsmodus)  wie die Referenz bricht der Demapper ab, sobald
                                   written + bps >= Softbuf (phy_common.c:184); die Positionen ab
                                   W = bps * ceil((Softbuf - bps) / bps) tragen 127 (D09 §7.3: in den Vektoren
                                   uninitialisierter Speicher, per M_PERTURB = 127). Sync-Info und RACH haben
                                   diesen Abbruch nicht (eigene Schleife der Referenz).

Aufruf als Programm (schreibt die Erwartungsdateien der Ebene B für HDL-Testbenches):
    python3 rx_backend.py <vektorsatz-verzeichnis> <ausgabe-verzeichnis> [--no-compat] [--userid N]
        Satz mit r1_rxfreq.txt (UE-Empfang) oder b1_bs_rxfreq.txt (BS-Empfang).
    python3 rx_backend.py tables <ausgabe-verzeichnis>         (Demapper-Konstanten als .hex)
"""
import os
import sys

try:
    from . import vecio, demap, deint, viterbi, crc
except ImportError:                       # direkter Aufruf als Skript
    import vecio, demap, deint, viterbi, crc

# ---------------------------------------------------------------------------------------------- Konstanten
NFFT = 64
SUBFRAME_LEN = 64
SLOT_LEN = 14
NUM_SLOT = 4
DLCTRL_LEN = 2

SC_NULL, SC_PILOT, SC_DATA = 0, 1, 2
# subcarrier_alloc (H/phy/phy_config.c:101-121): Daten/Piloten auf 0..19 und 44..63, Piloten 2,7,12,17,46,51,56,61
ALLOC = [SC_NULL] * NFFT
for _i in range(20):
    ALLOC[_i] = SC_DATA
    ALLOC[NFFT - 1 - _i] = SC_DATA
for _i in range(2, 20, 5):
    ALLOC[_i] = SC_PILOT
    ALLOC[NFFT - 1 - _i] = SC_PILOT
del _i

SLOT_PILOT_PATTERN = [1, 0] * 7


def gen_pilot_symbols():
    """gen_pilot_symbols (H/phy/phy_common.c:193-233) -> (pilot_dl[64], pilot_ul[64]); 1 = Pilot-Symbol."""
    dl = [0] * SUBFRAME_LEN
    ul = [0] * SUBFRAME_LEN
    dl[0:DLCTRL_LEN] = [1] * DLCTRL_LEN
    for s in range(NUM_SLOT):
        st = DLCTRL_LEN + 1 + s * (SLOT_LEN + 1)
        dl[st:st + SLOT_LEN] = SLOT_PILOT_PATTERN
    for st in (0, SLOT_LEN + 1, 2 * (SLOT_LEN + 1) + 4, 3 * (SLOT_LEN + 1) + 4):
        ul[st:st + SLOT_LEN] = SLOT_PILOT_PATTERN
    ul[2 * (SLOT_LEN + 1)] = 1
    ul[2 * (SLOT_LEN + 1) + 2] = 1
    return dl, ul


PILOT_DL, PILOT_UL = gen_pilot_symbols()

# MCS-Tabelle (D09 §8.7): bps, punktiert r=3/4, Transportblock in Bytes
MCS = [
    dict(bps=2, r34=False, tbs=62),
    dict(bps=2, r34=True, tbs=93),
    dict(bps=4, r34=False, tbs=125),
    dict(bps=4, r34=True, tbs=187),
    dict(bps=6, r34=False, tbs=188),
    dict(bps=6, r34=True, tbs=282),
    dict(bps=8, r34=False, tbs=251),
]
CTRL_LEN = {'dlctrl': 6, 'syncinfo': 3, 'ulctrl': 3, 'rach': 3}
DATA_KINDS = ('dlslot', 'ulslot')
SCRAMBLED = ('dlctrl', 'syncinfo')


def chan_params(kind, mcs=0):
    """-> dict(bps, r34, n (Nutzbytes), enc (codierte Bytes), nsoft (Softbuf-Länge), nfec (Länge von m3))."""
    if kind in DATA_KINDS:
        p = MCS[mcs]
        bps, r34, n = p['bps'], p['r34'], p['tbs']
    else:
        bps, r34, n = 2, False, CTRL_LEN[kind]
    enc = viterbi.enc_len_bytes(n, r34)
    nsoft = 2 * DLCTRL_LEN * 32 if kind == 'dlctrl' else 8 * enc        # H/phy/phy_ue.c:191
    return dict(bps=bps, r34=r34, n=n, enc=enc, nsoft=nsoft, nfec=8 * enc)


def channel_symbols(kind, slot=0):
    """OFDM-Symbole eines Kanals im Subframe des Empfängers."""
    if kind == 'dlslot':                                    # H/phy/phy_ue.c:272-273
        return list(range(DLCTRL_LEN + 2 + (SLOT_LEN + 1) * slot, DLCTRL_LEN + 2 + (SLOT_LEN + 1) * (slot + 1) - 1))
    if kind == 'dlctrl':
        return [0, 1]
    if kind == 'syncinfo':
        return [SUBFRAME_LEN - 2]                           # H/phy/phy_ue.c:328
    if kind == 'ulslot':                                    # H/phy/phy_bs.c:329-335
        first = (SLOT_LEN + 1) * slot + (4 if slot >= 2 else 0)
        return list(range(first, first + SLOT_LEN))
    if kind == 'ulctrl':                                    # H/phy/phy_bs.c:377-378
        return [(SLOT_LEN + 1) * 2 + 2 * slot]
    raise ValueError(kind)


def channel_cells(kind, slot=0, mcs=0):
    """Zellen (sym, bin) eines Kanals in Demapper-Reihenfolge, begrenzt auf ceil(nsoft / bps) Stück.
    Für 'rach' ist sym = 0 (ein einzelnes Symbol des RA-Empfängers)."""
    p = chan_params(kind, mcs)
    need = -(-p['nsoft'] // p['bps'])
    out = []
    if kind in ('syncinfo', 'rach'):
        sym = channel_symbols('syncinfo')[0] if kind == 'syncinfo' else 0
        out = [(sym, k) for k in range(NFFT) if ALLOC[k] == SC_DATA]
    else:
        pil = PILOT_DL if kind in ('dlslot', 'dlctrl') else PILOT_UL
        for sym in channel_symbols(kind, slot):
            for k in range(NFFT):
                if (pil[sym] == 0 and ALLOC[k] != SC_NULL) or ALLOC[k] == SC_DATA:
                    out.append((sym, k))
    if len(out) < need:
        raise ValueError('%s: nur %d Zellen für %d Softbits' % (kind, len(out), p['nsoft']))
    return out[:need]


def compat_written(kind, mcs=0):
    """Zahl der Softbits, die die Referenz schreibt (Rest uninitialisiert = 127 in den Vektoren)."""
    p = chan_params(kind, mcs)
    if kind in ('syncinfo', 'rach'):
        return p['nsoft']
    return p['bps'] * (-(-(p['nsoft'] - p['bps']) // p['bps']))


# ---------------------------------------------------------------------------------------------- Stufen
def demap_channel(cells, kind, mcs=0, compat=False):
    """cells: Liste (I, Q) s16.13 in Demapper-Reihenfolge (channel_cells) -> Softbuf (nsoft Werte u8)."""
    p = chan_params(kind, mcs)
    bps = p['bps']
    soft = []
    for i, q in cells:
        soft += demap.demap(bps, i, q)[1]
    soft = soft[:p['nsoft']]
    if len(soft) != p['nsoft']:
        raise ValueError('%s: %d Softbits statt %d' % (kind, len(soft), p['nsoft']))
    if compat:
        w = compat_written(kind, mcs)
        soft[w:] = [demap.SOFT_ERASURE] * (p['nsoft'] - w)
    return soft


def fec_input(soft, kind, mcs=0):
    """Softbuf -> Dekodereingang in Codebit-Reihenfolge (m3)."""
    p = chan_params(kind, mcs)
    if kind in DATA_KINDS:
        return deint.deinterleave(soft, p['enc'])
    return list(soft[:p['nfec']])


def decode_channel(fecin, kind, mcs=0, userid=None):
    """m3 -> dict(dec, plain, crc_ok[, assign]) ."""
    p = chan_params(kind, mcs)
    dec = viterbi.fec_decode_soft(fecin, p['n'], p['r34'])
    plain = crc.descramble(dec) if kind in SCRAMBLED else list(dec)
    ok = crc.check_data(plain) if kind in DATA_KINDS else crc.check_ctrl(plain)
    res = dict(dec=dec, plain=plain, crc_ok=bool(ok))
    if kind == 'dlctrl' and userid is not None:
        res['assign'] = crc.parse_dlctrl(plain, ok, userid)
    return res


def rx_channel(grid, kind, slot=0, mcs=0, compat=False, userid=None, sym_override=None):
    """Ein Kanal vollständig. grid[sym][bin] = (I, Q) s16.13. -> dict mit allen Stufen."""
    pos = channel_cells(kind, slot, mcs)
    if sym_override is not None:
        pos = [(sym_override, k) for _, k in pos]
    cells = [grid[s][k] for s, k in pos]
    soft = demap_channel(cells, kind, mcs, compat)
    fecin = fec_input(soft, kind, mcs)
    res = decode_channel(fecin, kind, mcs, userid)
    res.update(kind=kind, slot=slot, mcs=mcs, cells=cells, llr=soft, fecin=fecin)
    return res


# ---------------------------------------------------------------------------------------------- Vektorsätze
def quantize_symbol(rec):
    return [demap.quantize_cell(c) for c in rec]


def run_ue_set(setdir, compat=True, userid=2, assign=None, default_mcs=0):
    """UE-Empfang eines Satzes mit r1_rxfreq.txt: Ablauf wie _ue_rx_symbol_cb (H/phy/phy_ue.c:355-410).
    DLCTRL wird dekodiert und ausgewertet; Slots werden nur dekodiert, wenn das DLCTRL sie dem Nutzer oder
    dem Broadcast zuweist. Die MCS ist in HNAP nicht signalisiert: sie kommt wie in der Software aus der
    Konfiguration (assign = Inhalt von dl_assign.txt, Schlüssel fed_sf; Broadcast immer MCS 0).
    -> Liste der Kanäle in Verarbeitungsreihenfolge, jeder mit key = (fed_sf, fed_sym)."""
    if assign is None:
        fn = os.path.join(setdir, 'dl_assign.txt')
        assign = vecio.load_dl_assign(fn) if os.path.exists(fn) else {}
    grid = [[(0, 0)] * NFFT for _ in range(SUBFRAME_LEN)]
    dl_asg = [0] * NUM_SLOT
    out = []
    for h, d in vecio.read_records(os.path.join(setdir, 'r1_rxfreq.txt'), vecio.FLTS):
        sym = int(h['rx_symbol'])
        rsf = int(h['rx_subframe'])
        fsf = int(h['fed_sf'])
        key = (fsf, int(h['fed_sym']))
        grid[sym] = quantize_symbol(d)
        res = None
        if sym == DLCTRL_LEN - 1:
            res = rx_channel(grid, 'dlctrl', compat=compat, userid=userid)
            dl_asg = res['assign'][0]
        elif sym in (17, 32, 47, 62):
            slot = (sym - 17) // 15
            if slot == 3 and rsf == 0:
                res = rx_channel(grid, 'syncinfo', compat=compat)
            elif dl_asg[slot] != crc.NOT_ASSIGNED:
                if dl_asg[slot] == crc.UE_ASSIGNED:
                    a = assign.get(fsf)
                    mcs = a['mcs'][slot] if a is not None and a['mcs'][slot] >= 0 else default_mcs
                else:
                    mcs = 0
                res = rx_channel(grid, 'dlslot', slot, mcs, compat)
        if res is not None:
            res.update(key=key, sf=key[0], sym=key[1], rx_subframe=rsf, rx_symbol=sym)
            out.append(res)
    return out


def run_bs_set(setdir, compat=True, ul_mcs=0):
    """BS-Empfang eines Satzes mit b1_bs_rxfreq.txt: Ablauf wie _bs_rx_symbol_cb (H/phy/phy_bs.c:455-512).
    Ein UL-Slot wird dekodiert, wenn er zugewiesen ist (alloc_user != 0 am letzten Slot-Symbol); ULCTRL bei
    jedem gelieferten Symbol 30/32. Die UL-MCS kommt aus der Nutzertabelle (hier: ul_mcs).
    Der RACH-Kanal läuft über einen eigenen Puffer und steht nicht in b1 - er fehlt in der Rückgabe."""
    grid = [[(0, 0)] * NFFT for _ in range(SUBFRAME_LEN)]
    out = []
    last = {13: 0, 28: 1, 47: 2, 62: 3}
    for h, d in vecio.read_records(os.path.join(setdir, 'b1_bs_rxfreq.txt'), vecio.FLTS):
        sym = int(h['bs_rx_symbol'])
        key = (int(h['sf']), int(h['sym']))
        grid[sym] = quantize_symbol(d)
        res = None
        if sym in last:
            if int(h['alloc_user']) != 0:
                res = rx_channel(grid, 'ulslot', last[sym], ul_mcs, compat)
                res['user'] = int(h['alloc_user'])
        elif sym in (30, 32):
            res = rx_channel(grid, 'ulctrl', (sym - 30) // 2, compat=compat)
            res['user'] = int(h['alloc_user'])
        if res is not None:
            res.update(key=key, sf=key[0], sym=key[1], rx_subframe=int(h['bs_rx_subframe']), rx_symbol=sym)
            out.append(res)
    return out


def loop_ul_mcs(setdir):
    """UL-MCS eines loop-Satzes aus cfg.txt (Zeile 'mcs <N>'); 0, wenn nicht vorhanden."""
    for line in open(os.path.join(setdir, 'cfg.txt')):
        t = line.split()
        if len(t) == 2 and t[0] == 'mcs' and t[1].isdigit():
            return int(t[1])
    return 0


def write_expect(chans, outdir):
    """Erwartungsdateien der Ebene B (Format D09 §8.2, lesbar mit tools/vec2hex.py)."""
    os.makedirs(outdir, exist_ok=True)

    def head(c, extra=()):
        h = [('sf', c['sf']), ('sym', c['sym']), ('kind', c['kind']), ('slot', c['slot']), ('mcs', c['mcs'])]
        if 'user' in c:
            h.append(('user', c['user']))
        return h + list(extra)

    vecio.write_records(os.path.join(outdir, 'm1_cells_q.txt'), [(head(c), c['cells']) for c in chans])
    vecio.write_records(os.path.join(outdir, 'm2_llr.txt'), [(head(c), c['llr']) for c in chans])
    vecio.write_records(os.path.join(outdir, 'm3_fecin_soft.txt'),
                        [(head(c, [('dec_len', len(c['dec']))]), c['fecin']) for c in chans])
    vecio.write_records(os.path.join(outdir, 'm4_dec_bytes.txt'), [(head(c), c['dec']) for c in chans],
                        fmt=vecio.hexbyte)
    with open(os.path.join(outdir, 'm5_result.txt'), 'w') as f:
        for c in chans:
            line = 'sf=%d sym=%d kind=%s slot=%d mcs=%d len=%d crc_ok=%d plain=%s' % (
                c['sf'], c['sym'], c['kind'], c['slot'], c['mcs'], len(c['dec']), int(c['crc_ok']),
                ''.join('%02x' % b for b in c['plain']))
            if 'assign' in c:
                dl, ul, uc = c['assign']
                line += ' dl=%s ul=%s ulctrl=%s' % (''.join(map(str, dl)), ''.join(map(str, ul)),
                                                    ''.join(map(str, uc)))
            f.write(line + '\n')


def main(argv):
    userid = 2
    skip = -1
    if '--userid' in argv:
        skip = argv.index('--userid') + 1
        userid = int(argv[skip])
    args = [a for j, a in enumerate(argv) if j >= 1 and j != skip and not a.startswith('--')]
    if len(args) == 2 and args[0] == 'tables':
        demap.write_tables(args[1])
        return 0
    if len(args) != 2:
        sys.stderr.write(__doc__)
        return 2
    compat = '--no-compat' not in argv
    setdir, outdir = args[0], args[1]
    if os.path.exists(os.path.join(setdir, 'r1_rxfreq.txt')):
        chans = run_ue_set(setdir, compat=compat, userid=userid)
    elif os.path.exists(os.path.join(setdir, 'b1_bs_rxfreq.txt')):
        chans = run_bs_set(setdir, compat=compat, ul_mcs=loop_ul_mcs(setdir))
    else:
        sys.stderr.write('rx_backend: weder r1_rxfreq.txt noch b1_bs_rxfreq.txt in %s\n' % setdir)
        return 2
    write_expect(chans, outdir)
    print('rx_backend: %d Kanäle, %d mit CRC-Fehler -> %s' % (len(chans), sum(not c['crc_ok'] for c in chans), outdir))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
