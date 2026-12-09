#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap15_levelc.py - Ebene C fuer hnap_cordic und unabhaengige Pruefung von hnap_divu.

Ausgewertet werden die von der Testbench geschriebenen DUT-Ausgangsworte (nicht die Model-Dateien),
gegen Gleitkomma (math.atan2, math.hypot, komplexe Drehung in double) bzw. gegen Python-Ganzzahl-
division. Jede Messung wird als KEY=VALUE ausgegeben.

  ap15_levelc.py cordic <case.txt> <out.hex> <messdatei>
      Grenzen (PLAN AP-15): Phase <= 1e-4 rad; Betrag <= 1e-4 relativ.
      Exit 0, wenn PHASE_MAX_RAD <= 1e-4 und MAGM_REL_MAX <= 1e-4 (Betrag aus Mantisse/Exponent,
      gesamter Bereich) und MAG_REL_MAX_GE14 <= 1e-4 (ganzzahliger Betrag ab 2^14), sonst 1.
      Der ganzzahlige Betrag unterhalb 2^14 und der Rotationsausgang werden gemessen und
      ausgegeben, gehen aber nicht in den Exit-Code ein (siehe RESULT.md).
  ap15_levelc.py divu <stim.hex> <out.hex> <frac> <messdatei>
      Exit 0, wenn jedes Ergebnis floor(n*2^frac/d), Rest, Saettigung und Flags erfuellt und
      jede Division durch 0 q = 2^24-1, r = 0, ovf = 1, dbz = 1 liefert.
"""
import cmath
import math
import sys

LIM = 1e-4
TWO_PI = 2.0 * math.pi


def sx(v, w):
    return v - (1 << w) if v >> (w - 1) else v


def fields(word, widths):
    out = []
    pos = sum(widths)
    for w in widths:
        pos -= w
        out.append((word >> pos) & ((1 << w) - 1))
    return out


def do_cordic(case_fn, out_fn, meas_fn):
    cases = [tuple(int(t) for t in l.split()) for l in open(case_fn) if l.strip()]
    outs = [int(l, 16) for l in open(out_fn) if l.strip()]
    if len(cases) != len(outs):
        sys.stderr.write('ap15_levelc.py: %d Faelle, aber %d Ausgangsworte\n' % (len(cases), len(outs)))
        return 1
    ph_max = 0.0; ph_arg = None
    mm_max = 0.0; mm_arg = None
    mg_hi = 0.0; mg_hi_arg = None
    mg_lo_rel = 0.0; mg_lo_abs = 0.0
    rot_abs = 0.0; rot_rel_hi = 0.0; rot_exc = 0.0
    nv = nr = nzero = bad_zero = bad_mode = bad_unused = 0
    n_lo = n_hi = n_lo_fail = 0
    for (mode, x, y, ang), w in zip(cases, outs):
        omode, ph, mag, mag_m, ex, zero, xr, yr = fields(w, [1, 18, 25, 28, 5, 1, 25, 25])
        ph = sx(ph, 18); xr = sx(xr, 25); yr = sx(yr, 25)
        if omode != mode:
            bad_mode += 1
        if mode == 0:
            nv += 1
            if xr or yr:
                bad_unused += 1
            if x == 0 and y == 0:
                nzero += 1
                if not (zero == 1 and ph == 0 and mag == 0 and mag_m == 0 and ex == 0):
                    bad_zero += 1
                continue
            if zero:
                bad_zero += 1
            ref = math.atan2(y, x)
            d = ph * TWO_PI / (1 << 18) - ref
            d = abs((d + math.pi) % TWO_PI - math.pi)
            if d > ph_max:
                ph_max, ph_arg = d, (x, y)
            h = math.hypot(x, y)
            e = abs(mag_m / float(1 << (ex + 2)) - h) / h
            if e > mm_max:
                mm_max, mm_arg = e, (x, y)
            e = abs(mag - h) / h
            if h >= (1 << 14):
                n_hi += 1
                if e > mg_hi:
                    mg_hi, mg_hi_arg = e, (x, y)
            else:
                n_lo += 1
                if e > LIM:
                    n_lo_fail += 1
                mg_lo_rel = max(mg_lo_rel, e)
                mg_lo_abs = max(mg_lo_abs, abs(mag - h))
        else:
            nr += 1
            if ph or mag or mag_m or ex or zero:
                bad_unused += 1
            v = complex(x, y)
            r = v * cmath.exp(1j * ang * TWO_PI / (1 << 18))
            e = abs(complex(xr, yr) - r)
            rot_abs = max(rot_abs, e)
            rot_exc = max(rot_exc, e - 2e-5 * abs(v))        # Rest ueber 2e-5*|v| hinaus, in LSB
            if abs(v) >= (1 << 14):
                rot_rel_hi = max(rot_rel_hi, e / abs(v))
    ok = (bad_zero == 0 and bad_mode == 0 and bad_unused == 0)
    if nv:
        ok = ok and ph_max <= LIM and mm_max <= LIM and mg_hi <= LIM
    with open(meas_fn, 'w') as f:
        f.write('N_VEC=%d\nN_ROT=%d\nN_ZERO=%d\n' % (nv, nr, nzero))
        f.write('BAD_ZERO=%d\nBAD_MODE=%d\nBAD_UNUSED=%d\n' % (bad_zero, bad_mode, bad_unused))
        if nv:
            f.write('PHASE_MAX_RAD=%.4e\nPHASE_MAX_AT=%s\n' % (ph_max, '%d,%d' % ph_arg if ph_arg else '-'))
            f.write('MAGM_REL_MAX=%.4e\nMAGM_REL_MAX_AT=%s\n' % (mm_max, '%d,%d' % mm_arg if mm_arg else '-'))
            f.write('MAG_REL_MAX_GE14=%.4e\nMAG_N_GE14=%d\n' % (mg_hi, n_hi))
            f.write('MAG_REL_MAX_LT14=%.4e\nMAG_ABS_MAX_LT14=%.4f\nMAG_N_LT14=%d\nMAG_N_LT14_OVER=%d\n'
                    % (mg_lo_rel, mg_lo_abs, n_lo, n_lo_fail))
        if nr:
            f.write('ROT_ABS_MAX_LSB=%.4f\nROT_REL_MAX_GE14=%.4e\nROT_EXCESS_LSB=%.4f\n'
                    % (rot_abs, rot_rel_hi, rot_exc))
        f.write('RESULT=%s\n' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


def do_divu(stim_fn, out_fn, frac, meas_fn):
    stim = [int(l, 16) for l in open(stim_fn) if l.strip()]
    outs = [int(l, 16) for l in open(out_fn) if l.strip()]
    if len(stim) != len(outs):
        sys.stderr.write('ap15_levelc.py: %d Faelle, aber %d Ausgangsworte\n' % (len(stim), len(outs)))
        return 1
    qmax = (1 << 24) - 1
    n_dbz = n_ovf = n_ok = bad = bad_dbz = 0
    for s, o in zip(stim, outs):
        n, d = fields(s, [24, 24])
        q, r, ovf, dbz = fields(o, [24, 24, 1, 1])
        if d == 0:
            n_dbz += 1
            if (q, r, ovf, dbz) != (qmax, 0, 1, 1):
                bad_dbz += 1
            continue
        num = n << frac
        if num // d > qmax:
            n_ovf += 1
            if (q, r, ovf, dbz) != (qmax, 0, 1, 0):
                bad += 1
        else:
            n_ok += 1
            if (q, r, ovf, dbz) != (num // d, num % d, 0, 0):
                bad += 1
    ok = (bad == 0 and bad_dbz == 0 and n_dbz > 0)
    with open(meas_fn, 'w') as f:
        f.write('N=%d\nFRAC=%d\nN_REGULAR=%d\nN_OVF=%d\nN_DBZ=%d\nBAD=%d\nBAD_DBZ=%d\nRESULT=%s\n'
                % (len(stim), frac, n_ok, n_ovf, n_dbz, bad, bad_dbz, 'PASS' if ok else 'FAIL'))
    return 0 if ok else 1


def main(argv):
    if len(argv) == 5 and argv[1] == 'cordic':
        return do_cordic(argv[2], argv[3], argv[4])
    if len(argv) == 6 and argv[1] == 'divu':
        return do_divu(argv[2], argv[3], int(argv[4]), argv[5])
    sys.stderr.write(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
