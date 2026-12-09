#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap19_check.py - vom Golden-Model unabhaengige Nachrechnung an den DUT-Ausgaben (tb/ap19).

Importiert model/hnap_fxp NICHT. Geprueft wird nur, was im Abnahmekriterium woertlich als Formel steht.

  ap19_check.py nco_idx <nco.out.hex> <sin1024.hex> <messdatei>
        je DUT-Ausgangswort {theta, idx, sin, cos, yi, yq}:
          idx == ((theta + 2^21) >> 22) & 0x3ff  (u32)
          sin == ROM[idx], cos == ROM[(idx + 256) & 0x3ff]
  ap19_check.py energy <satz.smp.hex> <satz.job.hex> <dut.rs.hex> <t0-hex> <messdatei>
        je Auftrag: E == Summe i^2 + q^2 ueber die Abtastwerte end-63 ... end, wie sie zum Zeitpunkt
        jw im Ring stehen (Adresse = Index mod 256; die letzten 256 geschriebenen Werte, davor 0).
        Nur fuer angehaltene Laeufe (Fenster wird bei t_wr = t0 + jw gelesen).
Exit-Code 0 nur ohne Abweichung; Messwerte als KEY=VALUE.
"""
import sys


def rd(fn):
    out = []
    with open(fn) as f:
        for l in f:
            l = l.split('//')[0].strip()
            if l:
                out.append(int(l, 16))
    return out


def nco_idx(argv):
    out, romf, meas = argv
    rom = rd(romf)
    assert len(rom) == 1024
    words = rd(out)
    bad_idx = bad_sin = bad_cos = 0
    seen = set()
    for w in words:
        theta = (w >> 76) & 0xFFFFFFFF
        idx = (w >> 64) & 0x3FF
        s = (w >> 48) & 0xFFFF
        c = (w >> 32) & 0xFFFF
        want = (((theta + (1 << 21)) & 0xFFFFFFFF) >> 22) & 0x3FF
        bad_idx += int(idx != want)
        bad_sin += int(s != rom[want])
        bad_cos += int(c != rom[(want + 256) & 0x3FF])
        seen.add(idx)
    with open(meas, 'w') as f:
        f.write('N=%d\nBAD_IDX=%d\nBAD_SIN=%d\nBAD_COS=%d\nIDX_DISTINCT=%d\n' % (len(words), bad_idx, bad_sin, bad_cos, len(seen)))
    return 0 if words and bad_idx == 0 and bad_sin == 0 and bad_cos == 0 else 1


def s16(v):
    return v - 65536 if v & 0x8000 else v


def energy(argv):
    smpf, jobf, rsf, t0h, meas = argv
    smp = rd(smpf)
    jobs = rd(jobf)
    rs = rd(rsf)
    t0 = int(t0h, 16)
    bad = 0
    emax = 0
    nzero = nfull = 0
    for k, j in enumerate(jobs):
        jw = (j >> 160) & 0xFFFFFFFF
        end = (j >> 128) & 0xFFFFFFFF
        # Ringinhalt nach jw geschriebenen Werten: Adresse a haelt den juengsten Index t0+n (n < jw) mit (t0+n)%256 == a
        e = 0
        for d in range(64):
            a = (end - 63 + d) & 0xFF
            n = jw - 1 - ((t0 + jw - 1 - a) & 0xFF)       # juengstes n < jw mit (t0 + n) & 0xff == a
            if n >= 0:
                i = s16((smp[n] >> 16) & 0xFFFF)
                q = s16(smp[n] & 0xFFFF)
                e += i * i + q * q
        got = (rs[k] >> 32) & ((1 << 38) - 1) if k < len(rs) else -1
        bad += int(got != e)
        emax = max(emax, e)
        nzero += int(e == 0)
        nfull += int(e == 1 << 37)
    with open(meas, 'w') as f:
        f.write('N=%d\nN_RS=%d\nBAD_E=%d\nE_MAX=%d\nN_E_ZERO=%d\nN_E_FULL=%d\n' % (len(jobs), len(rs), bad, emax, nzero, nfull))
    return 0 if jobs and len(rs) == len(jobs) and bad == 0 else 1


def main(argv):
    if len(argv) == 5 and argv[1] == 'nco_idx':
        return nco_idx(argv[2:])
    if len(argv) == 7 and argv[1] == 'energy':
        return energy(argv[2:])
    sys.stderr.write(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
