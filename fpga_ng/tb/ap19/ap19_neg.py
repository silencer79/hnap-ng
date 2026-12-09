#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap19_neg.py - Dateien fuer die Negativproben von tb/ap19.

  ap19_neg.py <vec-verzeichnis> <zielverzeichnis>

Aus dem Kurzsatz "sbasic" (Lader) und den ersten 3000 Faellen von "nco" entstehen verfaelschte Kopien;
jede aendert genau ein Bit bzw. kuerzt um ein Wort:
  nco.{stim,exp}.hex            unveraendert (Kontrollprobe)
  nco_exp_y.exp.hex             Sollwort 1000: LSB von yq gekippt
  nco_exp_idx.exp.hex           Sollwort 1500: LSB des Index gekippt
  nco_stim_dth.stim.hex         Stimulus 21: LSB von dtheta gekippt (Akkumulatorlauf)
  nco_short.exp.hex             Sollwertdatei um ein Wort gekuerzt
  ld_bit.ld.exp.hex             Laderausgabe: Wort 777, LSB von im gekippt
  fo_bit.fo.exp.hex             FFT-Ausgang: Wort 4321, LSB von re gekippt
  rs_energy.rs.exp.hex          Ergebnis 5: LSB der Energie gekippt
  rs_ok.rs.exp.hex              Ergebnis des ersten ungueltigen Fensters: ok-Flag gesetzt
  rs_theta.rs.exp.hex           Ergebnis 9: LSB von theta_next gekippt
  smp_bit.smp.hex               Abtastwert im ersten gueltigen Fenster: LSB von i gekippt
  job_end.job.hex               Auftrag 3: LSB von end gekippt
  job_nref.job.hex              erster Auftrag mit mix_en und ungeradem dtheta: Bit 31 von n_ref gekippt
"""
import os
import sys


def rd(fn, n=None):
    with open(fn) as f:
        lines = [l.strip() for l in f if l.strip()]
    return lines if n is None else lines[:n]


def wr(fn, lines):
    with open(fn, 'w') as f:
        f.write('\n'.join(lines) + '\n')


def flip(lines, idx, bit):
    out = list(lines)
    out[idx] = '%0*x' % (len(lines[idx]), int(lines[idx], 16) ^ (1 << bit))
    return out


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    src, dst = argv[1], argv[2]
    os.makedirs(dst, exist_ok=True)
    p = lambda n: os.path.join(dst, n)
    ns = rd(os.path.join(src, 'nco.stim.hex'), 3000)
    ne = rd(os.path.join(src, 'nco.exp.hex'), 3000)
    wr(p('nco.stim.hex'), ns)
    wr(p('nco.exp.hex'), ne)
    wr(p('nco_exp_y.exp.hex'), flip(ne, 1000, 0))
    wr(p('nco_exp_idx.exp.hex'), flip(ne, 1500, 64))
    wr(p('nco_stim_dth.stim.hex'), flip(ns, 21, 32))
    wr(p('nco_short.exp.hex'), ne[:-1])
    b = os.path.join(src, 'sbasic')
    ld = rd(b + '.ld.exp.hex'); fo = rd(b + '.fo.exp.hex'); rs = rd(b + '.rs.exp.hex')
    smp = rd(b + '.smp.hex'); job = rd(b + '.job.hex')
    wr(p('ld_bit.ld.exp.hex'), flip(ld, 777, 0))
    wr(p('fo_bit.fo.exp.hex'), flip(fo, 4321, 24))
    wr(p('rs_energy.rs.exp.hex'), flip(rs, 5, 32))
    inval = [k for k, w in enumerate(rs) if not (int(w, 16) >> 76) & 1]
    wr(p('rs_ok.rs.exp.hex'), flip(rs, inval[0], 76))
    wr(p('rs_theta.rs.exp.hex'), flip(rs, 9, 0))
    t0 = None
    for l in open(b + '.meta'):
        if l.startswith('T0_HEX='):
            t0 = int(l.split('=')[1], 16)
    k0 = [k for k, w in enumerate(rs) if (int(w, 16) >> 76) & 1][0]          # erstes gueltiges Fenster
    end = (int(job[k0], 16) >> 128) & 0xFFFFFFFF
    wr(p('smp_bit.smp.hex'), flip(smp, ((end - t0) & 0xFFFFFFFF) - 5, 16))
    wr(p('job_end.job.hex'), flip(job, 3, 128))
    # n_ref um 2^31 verschoben: aendert die Phase nur bei ungeradem dtheta -> ersten solchen Auftrag nehmen
    mixj = [k for k, w in enumerate(job) if (int(w, 16) >> 194) & 1 and (int(w, 16) >> 32) & 1]
    wr(p('job_nref.job.hex'), flip(job, mixj[0], 127))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
