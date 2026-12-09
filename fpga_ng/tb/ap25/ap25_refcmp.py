#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap25_refcmp.py - R und G des DUT gegen die C-Referenz (q3_sync_R, q2_sync_G; AP-H1). Nur Protokoll
(PLAN AP-25: "G/R der Referenz ... fuer das Protokoll"); die Schwelle 1e-3 wird ausgewertet, aber nicht
in den Exit-Code von make all uebernommen.

  ap25_refcmp.py <events.json> <dut.out.hex> <meas.txt>

<dut.out.hex>: die von der Testbench geschriebenen DUT-Worte aller Ereignisse in Ereignisfolge (je
Ereignis 40 Worte {rexp, n, bin, re, im}, danach 64 Worte nach Bin). Je Ereignis mit Referenz:
    R: max_n |R_dut[n] * 2^(rexp - 25) - R_ref[n]| / |R_ref[n]|     (Skala wie chest.r_float)
    G: max_n |1 / (R_dut[n] * 2^(rexp - 25)) - G_ref[n]| / |G_ref[n]|
    X: max_n |X/2^(e+15) - X_ref[n]| / |X_ref[n]| des Eingangsfensters (aus ap25_prep.py, Herkunft der
       Stimuli; DUT-unabhaengig)
Klassen: synctest; uebrige Saetze ohne negatives CFO; Saetze *_cfon im Vorgabemodus; dieselben Fenster
im Model-Vergleichsmodus cfo_raster (Ersatz laut PLAN AP-25 [Stufe 1]). Zusaetzlich: NULL-Traeger im
64-Bin-Speicher des DUT, Wertebereich von rexp. Schreibt KEY=VALUE. Exit-Code 0, wenn auswertbar.
"""
import json
import sys

KEYS = ('synctest', 'other', 'cfon', 'cfon_raster', 'other_raster')


def s(v, w):
    return v - (1 << w) if v >> (w - 1) else v


def main(argv):
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    evs = json.load(open(argv[1]))
    lines = [l.strip() for l in open(argv[2]) if l.strip()]
    if len(lines) != 104 * len(evs):
        sys.stderr.write('ap25_refcmp: %d Zeilen, erwartet %d\n' % (len(lines), 104 * len(evs)))
        return 1
    mr = dict.fromkeys(KEYS, 0.0)
    mg = dict.fromkeys(KEYS, 0.0)
    mx = dict.fromkeys(KEYS, 0.0)
    cnt = dict.fromkeys(KEYS, 0)
    worst = dict.fromkeys(KEYS, '')
    null_nonzero = 0
    null_n = 0
    rexp_lo, rexp_hi = 99, -99
    for i, ev in enumerate(evs):
        blk = lines[104 * i:104 * i + 104]
        r = []
        for l in blk[:40]:
            w = int(l, 16)
            rexp = s((w >> 48) & 0x7f, 7)
            r.append(complex(s((w >> 18) & 0x3ffff, 18), s(w & 0x3ffff, 18)) * 2.0 ** (rexp - 25))
        rexp_lo = min(rexp_lo, rexp)
        rexp_hi = max(rexp_hi, rexp)
        for k in range(20, 44):
            null_n += 1
            null_nonzero += int(blk[40 + k], 16) != 0
        if ev['ref'] is None:
            continue
        neg = '_cfon' in ev['set']
        if ev['cat'] == 'raster':
            key = 'cfon_raster' if neg else 'other_raster'
        elif ev['set'].startswith('synctest'):
            key = 'synctest'
        else:
            key = 'cfon' if neg else 'other'
        dr = max(abs(r[n] - complex(*ev['ref'][n])) / abs(complex(*ev['ref'][n])) for n in range(40))
        dg = max(abs(1.0 / r[n] - complex(*ev['gref'][n])) / abs(complex(*ev['gref'][n])) for n in range(40))
        if dr > mr[key]:
            worst[key] = '%s@%d' % (ev['set'], ev['abs'])
        mr[key] = max(mr[key], dr)
        mg[key] = max(mg[key], dg)
        mx[key] = max(mx[key], ev['xrel'])
        cnt[key] += 1
    with open(argv[3], 'w') as f:
        for k in KEYS:
            f.write('R_REL_MAX_%s=%.4e\nG_REL_MAX_%s=%.4e\nX_REL_MAX_%s=%.4e\nN_%s=%d\nWORST_%s=%s\n'
                    % (k.upper(), mr[k], k.upper(), mg[k], k.upper(), mx[k], k.upper(), cnt[k], k.upper(), worst[k]))
        f.write('NULL_BINS=%d\nNULL_NONZERO=%d\nREXP_MIN=%d\nREXP_MAX=%d\n' % (null_n, null_nonzero, rexp_lo, rexp_hi))
        ok = all(mr[k] <= 1e-3 for k in ('synctest', 'other', 'cfon_raster', 'other_raster'))
        f.write('REF_1E3_OHNE_CFON=%d\nREF_1E3_CFON_VORGABE=%d\n' % (int(ok), int(mr['cfon'] <= 1e-3)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
