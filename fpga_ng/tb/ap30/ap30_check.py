#!/usr/bin/env python3
"""ap30_check.py - Auswertung der RTL-Ausgaben der Ratenwandler (AP-30).

  ap30_check.py coef  <fir129.hex> <mess.txt> [coefile_int.coe]
  ap30_check.py dc    <layout.json> <rx|tx> <rtl.out> <mess.txt>
  ap30_check.py loop  <layout.json> <loop7|loop0> <stim.hex> <rtl.out> <mess.txt>
  ap30_check.py sys   <stim.hex> <dac> <adc> <rx> <mess.txt>

Gemessen wird an den von der Testbench geschriebenen Ausgangswerten des RTL (nicht am
Modell). Exit-Code 0 nur, wenn die jeweiligen Grenzen eingehalten sind; Messwerte als
KEY=VALUE in <mess.txt>.
"""
import cmath
import json
import math
import sys

import ap30_fir as fir

RIPPLE_MAX_DB = 0.5       # PLAN AP-30
GD_TOL = 0.01             # Gruppenlaufzeit gegen (128 - PHASE)/8, in 256-kHz-Abtastwerten


def s16(v):
    return v - 65536 if v & 0x8000 else v


def read_hex(path):
    out = []
    with open(path) as f:
        for line in f:
            line = line.split('//')[0].strip()
            if line:
                out.append(int(line, 16))
    return out


def read_out(path):
    return [(s16((w >> 16) & 0xffff), s16(w & 0xffff), (w >> 32) & 1) for w in read_hex(path)]


def seg(layout, key, name):
    for s in layout[key]['seg']:
        if s['name'] == name:
            return s
    raise SystemExit('Abschnitt %s fehlt' % name)


def write_meas(path, meas, ok):
    with open(path, 'w') as f:
        for k, v in meas:
            f.write('%s=%s\n' % (k, v))
        f.write('result=%s\n' % ('PASS' if ok else 'FAIL'))


# ---------------------------------------------------------------- coef
def cmd_coef(args):
    c = fir.load_coef(args[0])
    meas = [('ntap', len(c)), ('sum', sum(c)), ('sum_abs', sum(abs(v) for v in c)),
            ('symmetric', int(c == c[::-1])), ('max', max(c)),
            ('phase_sums', ','.join(str(sum(c[p::8])) for p in range(8)))]
    ok = len(c) == 129 and sum(c) == 131074 and c == c[::-1] and max(c) == 16384
    if len(args) > 2:
        try:
            txt = open(args[2]).read()
            body = txt[txt.lower().index('coefdata'):].split('=', 1)[1].replace(';', ' ')
            adi = [int(t) for t in body.replace(',', ' ').split()]
            same = int(adi == c)
            meas.append(('adi_coe_identisch', same))
            ok = ok and same == 1
        except (OSError, IndexError, ValueError):
            meas.append(('adi_coe_identisch', 'nicht_geprueft'))
    else:
        meas.append(('adi_coe_identisch', 'nicht_geprueft'))
    write_meas(args[1], meas, ok)
    return ok


# ---------------------------------------------------------------- dc (Einzelmodule)
def cmd_dc(args):
    layout = json.load(open(args[0]))
    kind = args[1]
    out = read_out(args[2])
    meas = []
    ok = len(out) == layout[kind]['nexp']
    if kind == 'rx':
        for sh in (13, 14, 17, 20):
            s = seg(layout, 'rx', 'dc_sh%d' % sh)
            yi, yq, sat = out[s['out0'] + s['nout'] - 1]
            g_i, g_q = yi / 2047.0, yq / -2048.0
            nom = 131074.0 / (1 << sh)
            e = max(abs(g_i - nom), abs(g_q - nom))
            good = e <= 1.0 / 2047.0 and sat == 0
            ok = ok and good
            meas.append(('rx_dc_sh%d' % sh, 'gain_i=%.6f gain_q=%.6f nenn=%.6f abw=%.2e sat=%d %s'
                         % (g_i, g_q, nom, e, sat, 'ok' if good else 'FEHLER')))
    else:
        for sh in (15, 16, 20):
            s = seg(layout, 'tx', 'dc_sh%d' % sh)
            last = out[s['out0'] + s['nout'] - 8: s['out0'] + s['nout']]
            g_i = sum(v[0] for v in last) / 8.0 / 32767.0
            g_q = sum(v[1] for v in last) / 8.0 / -32768.0
            nom = 131074.0 / 8.0 / (1 << sh)
            e = max(abs(g_i - nom), abs(g_q - nom))
            good = e <= 1.0 / 32767.0 and not any(v[2] for v in last)
            ok = ok and good
            meas.append(('tx_dc_sh%d' % sh, 'gain_i=%.6f gain_q=%.6f nenn=%.6f abw=%.2e %s'
                         % (g_i, g_q, nom, e, 'ok' if good else 'FEHLER')))
    write_meas(args[3], meas, ok)
    return ok


# ---------------------------------------------------------------- loop
def cmd_loop(args):
    layout = json.load(open(args[0]))
    key = args[1]
    phase = int(key[4:])
    stim = read_hex(args[2])
    out = read_out(args[3])
    meas = [('phase', phase)]
    ok = len(out) == layout[key]['nexp']
    c = fir.default_coef()

    # Impulsantwort: Schwerpunkt = Gruppenlaufzeit (symmetrische Antwort)
    s = seg(layout, key, 'impuls')
    h = [out[s['out0'] + m][0] for m in range(s['nout'])]
    cen = sum(m * v for m, v in enumerate(h)) / float(sum(h))
    peak = max(range(len(h)), key=lambda m: h[m])
    gd_nom = (128 - phase) / 8.0
    meas.append(('gd_soll_abtastwerte', '%.4f' % gd_nom))
    meas.append(('gd_impuls_schwerpunkt', '%.4f' % cen))
    meas.append(('impuls_maximum_bei', peak))
    ok = ok and abs(cen - gd_nom) <= GD_TOL

    # Toene: komplexe Uebertragungsfunktion bei k * 4 kHz
    s = seg(layout, key, 'toene')
    nt, tn = layout['ntone'], layout['tone_n']
    H = []
    for t, k in enumerate(range(-nt, nt + 1)):
        o0 = s['out0'] + t * 2 * tn + tn
        i0 = s['in0'] + t * 2 * tn + tn
        ny = nx = 0j
        for n in range(tn):
            e = cmath.exp(-2j * math.pi * k * n / tn)
            ny += complex(out[o0 + n][0], out[o0 + n][1]) * e
            w = stim[i0 + n]
            nx += complex(s16((w >> 16) & 0xffff), s16(w & 0xffff)) * e
        H.append(ny / nx)
    db = [20.0 * math.log10(abs(v)) for v in H]
    ripple = max(db) - min(db)
    fs_k = 256000.0 / tn
    meas.append(('toene', '%d (%.0f Hz Raster, +-%.0f kHz)' % (len(H), fs_k, nt * fs_k / 1000.0)))
    meas.append(('gewinn_db_min', '%.5f' % min(db)))
    meas.append(('gewinn_db_max', '%.5f' % max(db)))
    meas.append(('welligkeit_db', '%.5f' % ripple))
    meas.append(('gewinn_db_dc', '%.5f' % db[nt]))
    ok = ok and ripple <= RIPPLE_MAX_DB
    # Gruppenlaufzeit aus der Phasensteigung benachbarter Toene
    gd = []
    for t in range(len(H) - 1):
        dphi = cmath.phase(H[t + 1] / H[t])
        gd.append(-dphi / (2.0 * math.pi / tn))
    meas.append(('gd_toene_min', '%.4f' % min(gd)))
    meas.append(('gd_toene_max', '%.4f' % max(gd)))
    meas.append(('gd_toene_mittel', '%.4f' % (sum(gd) / len(gd))))
    meas.append(('gd_mikrosekunden', '%.3f' % (sum(gd) / len(gd) / 256000.0 * 1e6)))
    ok = ok and abs(min(gd) - gd_nom) <= GD_TOL and abs(max(gd) - gd_nom) <= GD_TOL
    # zum Vergleich: Betrag aus den Koeffizienten (ohne Alias und Quantisierung)
    dev = 0.0
    for t, k in enumerate(range(-nt, nt + 1)):
        f = k * fs_k / 2048000.0
        cf = abs(sum(cv * cmath.exp(-2j * math.pi * f * j) for j, cv in enumerate(c))) / 131074.0
        dev = max(dev, abs(db[t] - 40.0 * math.log10(cf)))
    meas.append(('abw_zu_koeff_db_max', '%.5f' % dev))

    # Gleichverstaerkung laut RATE_SHIFT
    for (st, sr) in layout['dc_combos']:
        s = seg(layout, key, 'dc_tx%d_rx%d' % (st, sr))
        last = out[s['out0'] + s['nout'] - 16: s['out0'] + s['nout']]
        g_i = sum(v[0] for v in last) / 16.0 / layout['dc_i']
        g_q = sum(v[1] for v in last) / 16.0 / layout['dc_q']
        nom = (131074.0 / 8.0 / (1 << st)) * (131074.0 / (1 << sr)) / 16.0
        # Grenze: 1 LSB der 12-bit-Naht (Abschneiden auf [15:4]) am Ausgang + 1 LSB
        tol = 131074.0 / (1 << sr) + 1.0
        e = max(abs(g_i - nom) * abs(layout['dc_i']), abs(g_q - nom) * abs(layout['dc_q']))
        good = e <= tol and not any(v[2] for v in last)
        ok = ok and good
        meas.append(('dc_tx%d_rx%d' % (st, sr), 'gain_i=%.6f gain_q=%.6f nenn=%.6f abw_lsb=%.2f grenze_lsb=%.2f %s'
                     % (g_i, g_q, nom, e, tol, 'ok' if good else 'FEHLER')))
    write_meas(args[4], meas, ok)
    return ok


# ---------------------------------------------------------------- sys
def cmd_sys(args):
    c = fir.default_coef()
    stim = read_hex(args[0])
    x = [(s16((w >> 16) & 0xffff), s16(w & 0xffff)) for w in stim]
    dac = read_hex(args[1])
    adc = read_hex(args[2])
    rx = read_out(args[3])
    meas = [('n_stim', len(x)), ('n_dac', len(dac)), ('n_adc', len(adc)), ('n_rx', len(rx))]
    ok = True

    # DAC-Strom = Python-Interpolator ueber die Sendewerte (danach Nullen)
    ntail = (len(dac) + 7) // 8 - len(x) + 1
    xt = x + [(0, 0)] * max(ntail, 0)
    y = fir.tx_interp(c, xt, [14] * len(xt))
    exp = [(((i >> 4) & 0xfff) << 12) | ((q >> 4) & 0xfff) for (i, q, _) in y]
    n = len(dac)
    err = sum(1 for a, b in zip(dac, exp[:n]) if a != b)
    good = n >= 8 * len(x) and err == 0
    ok = ok and good
    meas.append(('dac_gegen_python', 'verglichen=%d abweichungen=%d %s' % (n, err, 'ok' if good else 'FEHLER')))

    # ADC-Strom = gehaltene DAC-Worte: z Nullen, dann der DAC-Strom
    zs = [z for z in range(0, 64) if z < len(adc) and all(v == 0 for v in adc[:z])
          and adc[z:] == dac[:len(adc) - z]]
    good = len(zs) >= 1
    ok = ok and good
    meas.append(('adc_gleich_dac_nach_nullen', '%s %s' % (zs[0] if zs else 'kein Versatz', 'ok' if good else 'FEHLER')))

    # RX-Ausgang = Python-Dezimator ueber den tatsaechlichen ADC-Strom
    xa = [(v >> 12, v & 0xfff) for v in adc]
    xa = [(i - 4096 if i & 0x800 else i, q - 4096 if q & 0x800 else q) for (i, q) in xa]
    yr = fir.rx_decim(c, xa, [13] * len(xa), 7)
    n = min(len(rx), len(yr))
    err = sum(1 for a, b in zip(rx[:n], yr[:n]) if a != b)
    good = n >= len(x) and len(rx) <= len(yr) and err == 0
    ok = ok and good
    meas.append(('rx_gegen_python', 'verglichen=%d abweichungen=%d %s' % (n, err, 'ok' if good else 'FEHLER')))

    # Ende-zu-Ende: Verzoegerung Sendewert -> Empfangswert (groesste Korrelation, I)
    best, bl = None, 0
    for lag in range(0, 40):
        acc = sum(x[k][0] * rx[k + lag][0] for k in range(200, 1200))
        if best is None or acc > best:
            best, bl = acc, lag
    meas.append(('schleifenverzug_abtastwerte', bl))
    write_meas(args[4], meas, ok)
    return ok


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    fn = {'coef': cmd_coef, 'dc': cmd_dc, 'loop': cmd_loop, 'sys': cmd_sys}[cmd]
    sys.exit(0 if fn(args) else 1)


if __name__ == '__main__':
    main()
