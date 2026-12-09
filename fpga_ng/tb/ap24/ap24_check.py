#!/usr/bin/env python3
"""
ap24_check.py - Strukturprüfungen der Ebene-B-Erwartungen (tb/ap24). Das RTL ist in run_ap24.sh per cmp gleich
diesen Erwartungen; was hier für die Erwartung gilt, gilt damit für das RTL. Geprüft wird gegen die Regeln aus
ARCH §5.4/§6.5 und PLAN AP-24 (nicht gegen das RTL und nicht durch erneuten Aufruf des Models).

  ap24_check.py raster   <exp>...            16. S1-Fehlversuch: nächste Auswertung +32, danach 64er-Raster
  ap24_check.py silence  <exp>               nur SEEK-Auswertungen mit E = 0, keine Detektion
  ap24_check.py ue       <stim> <exp>        Re-Sync-Fenster UE und CFO-Filter
  ap24_check.py bs       <stim> <exp>        RA-Fenster BS
Ausgabe: KEY=VALUE-Zeilen auf stdout; Exit-Code 0 nur, wenn keine Verletzung gefunden wurde (BAD=0) und die
geforderte Mindestabdeckung (Aufrufer) vorliegt.
"""
import sys

M32 = (1 << 32) - 1
SYMLEN = 68
RESYNC_D = SYMLEN * 498 + 1      # (sf 0, sym 62) ... (sf 0, sym 47) des nächsten Rahmens: 498 Symbole, +1
RA_LEN = 16 * SYMLEN


def s32(v):
    v &= M32
    return v - (1 << 32) if v >> 31 else v


def read_exp(fn):
    """-> Liste von ('E', dict) / ('A', dict); X-Zeilen werden übersprungen."""
    out = []
    for l in open(fn):
        f = l.split()
        if not f:
            continue
        if f[0] == 'E':
            v = list(map(int, f[1:]))
            out.append(('E', dict(kind=v[0], n=v[1], mr=v[2], mi=v[3], x=v[4], phase=v[5], e=v[6], E=v[7],
                                  acq=v[8], reset=v[9], tr=v[10], dtau=v[11], timer=v[12], ph_cfo=v[13],
                                  dtheta=v[14], state=v[15])))
        elif f[0] == 'A':
            v = list(map(int, f[1:]))
            out.append(('A', dict(n=v[0], cfo=v[1], coarse=v[2], rssi=v[3], theta=v[4], e=v[5])))
    return out


def read_stim_starts(fn):
    """-> Liste der start-Befehle mit dem Abtastindex, nach dem sie gegeben wurden (Index des letzten
    geschriebenen Abtastwerts, -1 vor dem ersten)."""
    starts = []
    t = 0
    last = None
    for l in open(fn):
        f = list(map(int, l.split()))
        op = f[0]
        if op == 0:
            last = t
            t = (t + 1) & M32
        elif op == 3:
            t = f[1]
            last = None
        elif op == 1:
            starts.append(dict(start_n=f[1], lim_en=f[2], lim_n=f[3], filt=f[4], prev=f[5], after=last))
    return starts


def kv(d):
    for k in sorted(d):
        print('%s=%d' % (k, d[k]))


def chk_raster(files):
    r = dict(RESETS=0, NEXT32=0, THEN64=0, BAD=0)
    for fn in files:
        ev = [d for t, d in read_exp(fn) if t == 'E']
        for j, d in enumerate(ev):
            if d['kind'] != 4 or not d['reset']:
                continue
            r['RESETS'] += 1
            if d['tr'] != 16 or d['state'] != 0:
                r['BAD'] += 1
            if j + 1 >= len(ev):
                continue
            a = ev[j + 1]
            if a['kind'] in (0, 1) and a['n'] == ((d['n'] + 32) & M32):
                r['NEXT32'] += 1
            else:
                r['BAD'] += 1
                continue
            if a['kind'] == 0 and j + 2 < len(ev):
                b = ev[j + 2]
                if b['kind'] in (0, 1) and b['n'] == ((a['n'] + 64) & M32):
                    r['THEN64'] += 1
                else:
                    r['BAD'] += 1
    kv(r)
    return r['BAD'] == 0


def chk_silence(fn):
    ev = [d for t, d in read_exp(fn) if t == 'E']
    r = dict(EVENTS=len(ev), SEEK_E0=sum(d['kind'] == 0 and d['E'] == 0 for d in ev),
             DETECT=sum(d['kind'] != 0 for d in ev), ACQ=sum(t == 'A' for t, _ in read_exp(fn)))
    r['RASTER64_BAD'] = sum(ev[j + 1]['n'] != ev[j]['n'] + 64 for j in range(len(ev) - 1))
    r['BAD'] = int(r['DETECT'] != 0 or r['SEEK_E0'] != r['EVENTS'] or r['ACQ'] != 0 or r['RASTER64_BAD'] != 0)
    kv(r)
    return r['BAD'] == 0


def cfo_filter(prev, new):
    """ARCH §6.5: Δθ = alt + (((neu − alt)·13107 + 2^13) >> 14), modulo 2^32."""
    return s32(prev + (((new - prev) * 13107 + (1 << 13)) >> 14))


def chk_ue(stim, exp):
    starts = read_stim_starts(stim)
    rec = read_exp(exp)
    r = dict(STARTS=len(starts), RESYNC=0, RESYNC_FIRST_OK=0, FILT_OK=0, FIRST_OK=0, ACQ=0, BAD=0)
    acqs = [d for t, d in rec if t == 'A']
    evs = [d for t, d in rec if t == 'E']
    r['ACQ'] = len(acqs)
    # erste Auswertung nach jedem start = start_n
    pos = 0
    for k, st in enumerate(starts):
        nxt = [d for d in evs[pos:] if s32(d['n'] - st['start_n']) >= 0]
        if not nxt:
            continue
        first = nxt[0]
        pos = evs.index(first)
        if first['n'] == st['start_n'] and first['kind'] in (0, 1):
            r['FIRST_OK'] += 1
        else:
            r['BAD'] += 1
        if st['filt']:
            r['RESYNC'] += 1
            # Re-Sync: start nach dem Fensterende n von (sf 0, sym 47), start_n = n + 1 = s + 68·498 + 1
            prev_acq = [a for a in acqs if s32(st['start_n'] - a['n']) > 0]
            s = prev_acq[-1]['n'] if prev_acq else None
            if s is not None and st['start_n'] == ((s + RESYNC_D) & M32) and st['after'] == ((st['start_n'] - 1) & M32):
                r['RESYNC_FIRST_OK'] += 1
            else:
                r['BAD'] += 1
    # CFO-Filter ab der zweiten Akquisition
    for k, a in enumerate(acqs):
        st = [x for x in starts if s32(a['n'] - x['start_n']) >= 0][-1]
        want = cfo_filter(s32(st['prev']), a['coarse']) if st['filt'] else a['coarse']
        if a['cfo'] == want:
            r['FILT_OK'] += int(bool(st['filt']))
        else:
            r['BAD'] += 1
        if (st['filt'] != 0) != (k > 0):
            r['BAD'] += 1
    kv(r)
    return r['BAD'] == 0


def chk_bs(stim, exp):
    starts = read_stim_starts(stim)
    rec = read_exp(exp)
    r = dict(WINDOWS=len(starts), WIN_ACQ=0, WIN_NOACQ=0, WIN_LAST_AT_LIM=0, EV_OUTSIDE=0, FIRST_OK=0, BAD=0)
    evs = []
    for t, d in rec:
        if t == 'E':
            evs.append(d)
    acq_n = [d['n'] for t, d in rec if t == 'A']
    for st in starts:
        if not st['lim_en'] or st['lim_n'] != ((st['start_n'] + RA_LEN - 64) & M32):
            r['BAD'] += 1                                # Fenster = sym 48…63: start b + 63, Grenze b + 1087
        lo, hi = st['start_n'], st['lim_n']
        inside = [d for d in evs if 0 <= s32(d['n'] - lo) and s32(hi - d['n']) >= 0]
        if inside and inside[0]['n'] == lo and inside[0]['kind'] in (0, 1):
            r['FIRST_OK'] += 1
        else:
            r['BAD'] += 1
        a = [n for n in acq_n if 0 <= s32(n - lo) and s32(hi - n) >= 0]
        if a:
            r['WIN_ACQ'] += 1
            if any(s32(d['n'] - a[0]) > 0 for d in inside):
                r['BAD'] += 1                            # nach der Akquisition keine Auswertung im Fenster
        else:
            r['WIN_NOACQ'] += 1
            if inside[-1]['n'] == hi:
                r['WIN_LAST_AT_LIM'] += 1
    for d in evs:
        if not any(0 <= s32(d['n'] - st['start_n']) and s32(st['lim_n'] - d['n']) >= 0 for st in starts):
            r['EV_OUTSIDE'] += 1
    r['BAD'] += r['EV_OUTSIDE']
    kv(r)
    return r['BAD'] == 0


def main(argv):
    if len(argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    m = argv[1]
    if m == 'raster':
        ok = chk_raster(argv[2:])
    elif m == 'silence':
        ok = chk_silence(argv[2])
    elif m == 'ue':
        ok = chk_ue(argv[2], argv[3])
    elif m == 'bs':
        ok = chk_bs(argv[2], argv[3])
    else:
        sys.stderr.write(__doc__)
        return 2
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
