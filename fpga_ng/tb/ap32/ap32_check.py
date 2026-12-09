#!/usr/bin/env python3
"""
ap32_check.py - Auswertung der Mitschriften von tb/ap32 gegen die Solldateien aus ap32_prep.py bzw.
die Vektoren (Ebene A) und das Golden-Model (Ebene B). Jede Prüfung schreibt eine Zeile
"<PASS|FAIL> <name> <messwert>" auf stdout; Exit-Code = Zahl der FAIL-Zeilen.

  fec    <exp> <out> <meta> [<out2>]        Bytes + crc_ok je Auftrag (out2: zweiter Lauf, gleich?)
  inj    <inj.hex> <n> <rxrec> [<rxrec2> ...] Strom Index -> Wert = Vektor (und Läufe gleich)
  ring   <inj.hex> <n> <ringdump>            RXRING-Adresse = t_abs mod 8192 (Ebene A)
  ringant <rxrec> <ringdump>                 dito Antennenbetrieb, Bezug = mitgeschriebener Strom
  antseq <rxrec>                             Antennenstrom lückenlos (Wert = f(k + c))
  loop   <exp> <txsrc.txt> <rxrec> <txrec> <n> [delay]   Ebene B + reine Verzögerung
  play   <play.hex> <txrec> <rxrec>          Abspielen, Nullen, Nachschreiben, Schleife D = 1
  trig   <log> <rxrec> <ringdump> <post>     Trigger, Einfrieren
  trace  <exp> <out> <ulog>                  RXQ-Worte
  same   <datei1> <datei2> ...               Dateien identisch
"""
import os
import sys

FAILS = 0


def rep(ok, name, val):
    global FAILS
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, val))
    if not ok:
        FAILS += 1


def read_hex(fn):
    with open(fn) as f:
        return [int(l.split()[0], 16) for l in f if l.strip() and not l.startswith('//')]


def read_rec(fn):
    """'t wort' -> Liste (t, wort)"""
    out = []
    with open(fn) as f:
        for l in f:
            p = l.split()
            if len(p) >= 2:
                out.append((int(p[0]), int(p[1], 16)))
    return out


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


# ============================================================================================ FEC
def chk_fec(exp_fn, out_fn, meta_fn, out2=None):
    exp = {}
    with open(exp_fn) as f:
        for l in f:
            p = l.split()
            exp[int(p[0])] = (int(p[1]), [int(x, 16) for x in p[2:]])
    meta = {}
    with open(meta_fn) as f:
        for l in f:
            p = l.split(None, 1)
            meta[int(p[0])] = p[1].strip()
    got = {}
    extra = {}
    with open(out_fn) as f:
        for l in f:
            if l.startswith('#'):
                p = l[1:].split(None, 1)
                extra[p[0]] = p[1].strip()
                continue
            p = l.split()
            got[int(p[0])] = (int(p[1]), int(p[2]), int(p[3]), [int(x, 16) for x in p[4:]])
    tag = os.path.basename(out_fn)
    n_job = len(exp)
    n_miss = sum(1 for k in exp if k not in got)
    nb_bad = nb_all = crc_bad = done_bad = 0
    bad = []
    cyc = {}
    kinds = {'basis': 0, 'descramble': 0, 'deintlv': 0}
    mcs_seen = set()
    for k, (eok, eb) in exp.items():
        if k not in got:
            continue
        ok, done, c, b = got[k]
        nb_all += len(eb)
        nbad = sum(1 for x, y in zip(b, eb) if x != y) + abs(len(b) - len(eb))
        nb_bad += nbad
        crc_bad += int(ok != eok)
        done_bad += int(done != 1)
        if nbad or ok != eok or done != 1:
            bad.append('%d(%s)' % (k, meta.get(k, '?')))
        m = meta.get(k, '')
        for kk in kinds:
            if ' %s ' % kk in m:
                kinds[kk] += 1
        cfg = int(m.split('cfg=')[1].split()[0], 16) if 'cfg=' in m else 0
        key = ('ctrl%d' % len(eb)) if cfg & 8 else 'mcs%d' % (cfg & 7)
        mcs_seen.add(key)
        cyc[key] = max(cyc.get(key, 0), c)
    rep(n_miss == 0 and len(got) == n_job, 'fec_%s_vollstaendig' % tag,
        'auftraege=%d,ergebnisse=%d,fehlend=%d' % (n_job, len(got), n_miss))
    rep(nb_bad == 0, 'fec_%s_bytes' % tag, 'bytes=%d,abweichend=%d,auftraege_mit_fehler=%d%s' %
        (nb_all, nb_bad, len(bad), (',erste=' + ';'.join(bad[:3]).replace(' ', '_')) if bad else ''))
    rep(crc_bad == 0 and done_bad == 0, 'fec_%s_crc_done' % tag, 'crc_abw=%d,done_fehlt=%d' % (crc_bad, done_bad))
    print('INFO fec_%s_arten %s kanaele=%s' % (tag, ','.join('%s=%d' % kv for kv in kinds.items()),
                                              ','.join(sorted(mcs_seen))))
    print('INFO fec_%s_takte_max %s' % (tag, ','.join('%s=%d' % (k, cyc[k]) for k in sorted(cyc))))
    if 'fec_out_w128' in extra:
        rep(int(extra['fec_out_w128'], 16) == 0, 'fec_out_wort128_liest_0', extra['fec_out_w128'])
        a, b = extra['fec_out_ro'].split()
        rep(a == b, 'fec_out_schreiben_wirkungslos', '%s->%s' % (a, b))
        rep(int(extra['fec_in_wstrb'], 16) == 0xAA22CC44, 'fec_in_wstrb', extra['fec_in_wstrb'] + '(soll:aa22cc44)')
        p = dict(x.split('=') for x in extra['start_ohne_wstrb2'].split())
        rep(p['busy'] == '0' and int(p['jobs']) == n_job, 'fec_start_nur_mit_wstrb2',
            'busy=%s,dekoderauftraege=%s(soll:%d)' % (p['busy'], p['jobs'], n_job))
        u = extra['unzulaessig'].split()
        a, b = int(u[0], 16), int(u[1], 16)
        jobs = int(u[2].split('=')[1])
        rep(a == 0x40000007 and b == 0x4000000A and jobs == n_job, 'fec_unzulaessig_done_ohne_auftrag',
            'fec_job=%08x,%08x,dekoderauftraege=%d' % (a, b, jobs))
    if out2:
        g2 = {}
        with open(out2) as f:
            for l in f:
                if not l.startswith('#'):
                    p = l.split()
                    g2[int(p[0])] = (int(p[1]), p[4:])
        same = sum(1 for k in got if k in g2 and g2[k][0] == got[k][0] and
                   [int(x, 16) for x in g2[k][1]] == got[k][3])
        rep(same == len(got) and len(g2) == len(got), 'fec_%s_gleich_bei_wartezeiten' % tag,
            'gleich=%d/%d' % (same, len(got)))


# ============================================================================================ Einspeisung
def chk_inj(inj_fn, n, recs):
    inj = read_hex(inj_fn)[:n]
    first = None
    for fn in recs:
        r = read_rec(fn)
        t_ok = len(r) >= n and all(r[i][0] == i for i in range(n))
        nbad = sum(1 for i in range(min(n, len(r))) if r[i][1] != inj[i])
        rep(t_ok and nbad == 0, 'inj_%s' % os.path.basename(fn),
            'abtastwerte=%d(soll:%d),index_lueckenlos=%d,abweichend=%d' % (min(len(r), n), n, int(t_ok), nbad))
        stream = r[:n]
        if first is None:
            first = (fn, stream)
        else:
            rep(stream == first[1], 'inj_gleich_%s_%s' % (os.path.basename(first[0]), os.path.basename(fn)),
                'abtastwerte=%d' % len(stream))


def read_ring(fn):
    with open(fn) as f:
        lines = f.read().split()
    assert lines[0] == 'wptr'
    wptr = int(lines[1], 16)
    words = [int(x, 16) for x in lines[2:]]
    assert len(words) == 8192
    return wptr, words


def ext_tw(tw16, approx):
    c = (approx & ~0xFFFF) | tw16
    if c > approx + 32768:
        c -= 65536
    elif c + 32768 < approx:
        c += 65536
    return c


def chk_ring_stream(tag, wptr, words, stream_at, approx):
    tw16 = wptr >> 16
    rep((wptr & 0x1FFF) == (tw16 & 0x1FFF) and (wptr >> 13) & 7 == 0, 'ring_%s_wptr_format' % tag, '%08x' % wptr)
    tw = ext_tw(tw16, approx)
    nbad = 0
    nchk = 0
    for a in range(8192):
        t = tw - 1 - ((tw - 1 - a) % 8192)
        if t < 0:
            continue
        v = stream_at(t)
        if v is None:
            continue
        nchk += 1
        nbad += int(words[a] != v)
    rep(nchk == 8192 and nbad == 0, 'ring_%s_adresse_t_abs_mod_8192' % tag,
        'tw=%d,geprueft=%d,abweichend=%d' % (tw, nchk, nbad))


def chk_ring(inj_fn, n, ring_fn):
    inj = read_hex(inj_fn)[:n]
    wptr, words = read_ring(ring_fn)
    chk_ring_stream(os.path.basename(ring_fn), wptr, words, lambda t: inj[t] if t < n else None, n)


def chk_ringant(rec_fn, ring_fn):
    r = dict(read_rec(rec_fn))
    wptr, words = read_ring(ring_fn)
    chk_ring_stream(os.path.basename(ring_fn), wptr, words, lambda t: r.get(t), max(r) + 1)


def ant_val(k):
    return (((k * 40503 + 11) & 0xFFFF) << 16) | ((k * 12345 + 777) & 0xFFFF)


def chk_antseq(rec_fn):
    r = read_rec(rec_fn)
    t_ok = all(r[i][0] == r[0][0] + i for i in range(len(r)))
    # Strobe-Nummer k des ersten aufgezeichneten Werts suchen
    k0 = None
    for k in range(0, 4096):
        if ant_val(k) == r[0][1]:
            k0 = k
            break
    nbad = len(r) if k0 is None else sum(1 for i, (t, w) in enumerate(r) if w != ant_val(k0 + i))
    rep(t_ok and k0 is not None and nbad == 0, 'antenne_%s_lueckenlos' % os.path.basename(rec_fn),
        'abtastwerte=%d,erster_strobe=%s,abweichend=%d' % (len(r), k0, nbad))


# ============================================================================================ Schleife
def chk_loop(exp_fn, tx_fn, rx_fn, txrec_fn, n, delay=None):
    exp = read_rec(exp_fn)[:n]
    tx = read_rec(tx_fn)[:n]
    rx = read_rec(rx_fn)
    txr = read_rec(txrec_fn)
    tag = os.path.basename(exp_fn).replace('.exp', '')
    # TX-Strom wie eingespeist (Bezug: Quelle)
    t_ok = len(txr) >= n and all(txr[i][0] == i for i in range(n))
    nbad_tx = sum(1 for i in range(min(n, len(txr))) if txr[i][1] != tx[i][1])
    rep(t_ok and nbad_tx == 0, '%s_tx_strom' % tag, 'abtastwerte=%d,abweichend=%d' % (min(n, len(txr)), nbad_tx))
    r_ok = len(rx) >= n and all(rx[i][0] == i for i in range(n))
    nbad = sum(1 for i in range(min(n, len(rx))) if rx[i][1] != exp[i][1])
    first = next((i for i in range(min(n, len(rx))) if rx[i][1] != exp[i][1]), -1)
    rep(r_ok and nbad == 0, '%s_ebene_b' % tag,
        'abtastwerte=%d,abweichend=%d,erste_abweichung=%d' % (min(n, len(rx)), nbad, first))
    if delay is not None:
        d = max(delay, 1)
        nb = 0
        nz = 0
        for i in range(min(n, len(rx))):
            want = tx[i - d][1] if i >= d else 0
            nb += int(rx[i][1] != want)
            nz += int(i >= d)
        rep(nb == 0 and r_ok, '%s_verzoegerung_exakt' % tag,
            'D=%d(register=%d),rx[t]=tx[t-D]_fuer=%d_werte,davor_0,abweichend=%d' % (d, delay, nz, nb))


def chk_cfo(exp_fn, tx_fn, rx_fn, n, delay, cfo):
    """Ebene C: Drehrichtung und Frequenz des Drehers aus dem Strom (unabhängig vom Model)."""
    import cmath
    import math
    tx = read_rec(tx_fn)[:n]
    rx = read_rec(rx_fn)[:n]
    d = max(delay, 1)
    z = {}
    for i in range(d, n):
        x = complex(s16(tx[i - d][1] >> 16), s16(tx[i - d][1]))
        y = complex(s16(rx[i][1] >> 16), s16(rx[i][1]))
        if abs(x) > 2000:
            z[i] = y * x.conjugate()
    # Phasenzuwachs je Abtastwert aus benachbarten Paaren
    incs = [cmath.phase(z[i + 1] * z[i].conjugate()) for i in z if i + 1 in z]
    c = cfo - (1 << 32) if cfo & (1 << 31) else cfo
    want = 2 * math.pi * c / (1 << 32)
    got = sum(incs) / max(len(incs), 1)
    rep(abs(got - want) < 1e-4, 'cfo_dreher_frequenz', 'soll=%.6f,ist=%.6f_rad_je_abtastwert,paare=%d' %
        (want, got, len(incs)))


# ============================================================================================ Abspielen
def chk_play(play_fn, txrec_fn, rxrec_fn):
    pat = read_hex(play_fn)
    tx = read_rec(txrec_fn)
    rx = read_rec(rxrec_fn)
    n = len(tx)
    t_ok = all(tx[i][0] == i for i in range(n))
    nb1 = sum(1 for t, w in tx if t < 8192 and w != pat[t])
    nb2 = 0
    n2 = 0
    for t, w in tx:
        if t >= 8192:
            a = t - 8192
            want = pat[8192 + a] if a < 100 else 0
            nb2 += int(w != want)
            n2 += 1
    rep(t_ok and n > 8192 + 900 and nb1 == 0, 'play_erster_umlauf', 'abtastwerte=%d,abweichend=%d' % (min(n, 8192), nb1))
    rep(n2 > 900 and nb2 == 0, 'play_nullen_und_nachschreiben', 'abtastwerte=%d,abweichend=%d' % (n2, nb2))
    txd = dict(tx)
    nb3 = sum(1 for t, w in rx if t >= 1 and w != txd.get(t - 1, -1))
    rep(len(rx) > 9000 and nb3 == 0, 'play_schleife_d1', 'abtastwerte=%d,abweichend=%d' % (len(rx), nb3))


# ============================================================================================ Trigger
def chk_trig(log_fn, rec_fn, ring_fn, post):
    lg = {}
    with open(log_fn) as f:
        for l in f:
            p = l.split()
            if p and p[0] in ('trig1', 'trig2', 'freeze'):
                for kv in p[1:]:
                    k, v = kv.split('=')
                    lg[p[0] + '.' + k] = v
    t_trig = int(lg['trig1.t_trig'])
    w1 = int(lg['trig1.wptr'], 16)
    w1b = int(lg['trig1.wptr_spaeter'], 16)
    tw = ext_tw(w1 >> 16, t_trig)
    rep(tw == t_trig + post + 1 and w1b == w1, 'trig_quelle_nachlauf_einfrieren',
        'tw=%d(soll:t_trig+POST+1=%d),spaeter_unveraendert=%d' % (tw, t_trig + post + 1, int(w1b == w1)))
    r = dict(read_rec(rec_fn))
    wptr, words = read_ring(ring_fn)
    chk_ring_stream('trig', wptr, words, lambda t: r.get(t), tw)
    t_set = int(lg['trig2.t_set'])
    w2 = int(lg['trig2.wptr'], 16)
    w2v = int(lg['trig2.wptr_vorher'], 16)
    tw2 = ext_tw(w2 >> 16, t_set)
    twv = ext_tw(w2v >> 16, t_set)
    # sofort-Trigger: Ereignis im Takt nach dem Schreiben, danach POST Abtastwerte
    rep(twv > tw and abs(tw2 - (t_set + post + 1)) <= 1, 'trig_sofort_neu_scharf',
        'tw_nach_freigabe=%d(>%d),tw=%d(soll:%d+-1)' % (twv, tw, tw2, t_set + post + 1))
    t0 = int(lg['freeze.t'])
    wf = int(lg['freeze.wptr'], 16)
    wf2 = int(lg['freeze.wptr_spaeter'], 16)
    twf = ext_tw(wf >> 16, t0)
    rep(wf == wf2 and abs(twf - (t0 + 1)) <= 1, 'freeze_bit', 'tw=%d,t=%d,spaeter_unveraendert=%d' % (twf, t0, int(wf == wf2)))


# ============================================================================================ TRACE
def chk_trace(exp_fn, out_fn, ulog_fn):
    ul = []
    with open(ulog_fn) as f:
        for l in f:
            k, t, fr, sf = (int(x) for x in l.split())
            ul.append((k, t, fr, sf))
    exp = []
    with open(exp_fn) as f:
        for l in f:
            p = l.split()
            if p[0] == 'W1':
                w1, o = int(p[1], 16), int(p[2])
                k, t, fr, sf = ul[o]
                exp.append(w1 | (fr << 16) | (sf << 13) | ((sf & 1) << 7))
            elif p[0] == 'W2':
                exp.append(ul[int(p[1])][1])
            else:
                exp.append(int(p[0], 16))
    got = read_hex(out_fn)
    nbad = sum(1 for a, b in zip(got, exp) if a != b) + abs(len(got) - len(exp))
    first = next((i for i, (a, b) in enumerate(zip(got, exp)) if a != b), -1)
    npk = sum(1 for w in exp if isinstance(w, int) and (w >> 24) == 0xA5 and ((w >> 20) & 0xF) == 14)
    rep(nbad == 0, 'trace_rxq_worte', 'worte=%d(soll:%d),abweichend=%d,erste=%d,pakete~%d' %
        (len(got), len(exp), nbad, first, npk))


def chk_same(fns):
    data = [open(f, 'rb').read() for f in fns]
    ok = all(d == data[0] for d in data[1:])
    rep(ok, 'gleich_' + '_'.join(os.path.basename(f) for f in fns), 'dateien=%d,bytes=%d' % (len(fns), len(data[0])))


def main(argv):
    cmd = argv[1]
    a = argv[2:]
    if cmd == 'fec':
        chk_fec(a[0], a[1], a[2], a[3] if len(a) > 3 else None)
    elif cmd == 'inj':
        chk_inj(a[0], int(a[1]), a[2:])
    elif cmd == 'ring':
        chk_ring(a[0], int(a[1]), a[2])
    elif cmd == 'ringant':
        chk_ringant(a[0], a[1])
    elif cmd == 'antseq':
        chk_antseq(a[0])
    elif cmd == 'loop':
        chk_loop(a[0], a[1], a[2], a[3], int(a[4]), int(a[5]) if len(a) > 5 else None)
    elif cmd == 'cfo':
        chk_cfo(a[0], a[1], a[2], int(a[3]), int(a[4]), int(a[5], 0))
    elif cmd == 'play':
        chk_play(a[0], a[1], a[2])
    elif cmd == 'trig':
        chk_trig(a[0], a[1], a[2], int(a[3]))
    elif cmd == 'trace':
        chk_trace(a[0], a[1], a[2])
    elif cmd == 'same':
        chk_same(a)
    else:
        print(__doc__)
        return 99
    return FAILS


if __name__ == '__main__':
    sys.exit(main(sys.argv))
