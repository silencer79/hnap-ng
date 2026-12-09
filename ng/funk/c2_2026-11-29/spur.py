#!/usr/bin/env python3
# spur.py BS.txt : Meldungen je Tonplatz aus den Zeilen "TON BS …" (hnap_ng --ton-spur)
import re, sys, collections
z = [l for l in open(sys.argv[1], errors='replace') if 'TON BS' in l]
for T in ('T1', 'T2'):
    c = collections.Counter(); n = 0; soll = collections.Counter(); rb = []; peg = collections.defaultdict(list)
    for l in z:
        m = re.search(r'TON BS (\d+) (T\d) verloren (\d+) RB (\d+) maske 0x([0-9a-f]+) soll 0x([0-9a-f]+) plan (\d) pegel(.*)', l)
        if not m or m.group(2) != T: continue
        n += 1; mk = int(m.group(5), 16); s = int(m.group(6), 16); rb.append(int(m.group(4)))
        for t in range(44):
            if mk >> t & 1: c[t] += 1
        for t in range(8):
            if s >> t & 1: soll[t] += 1
        for t, b in re.findall(r'(\d+)=(\d+)', m.group(8)): peg[int(t)].append(int(b) / 2.0)
    print('%s: %d Tonsymbole, RB %s … %s; Soll je Ton %s' % (T, n, min(rb) if rb else '-', max(rb) if rb else '-', dict(sorted(soll.items()))))
    print('  Meldungen je Ton t (Träger-Index i = 13t mod 44, FFT-Platz k = i-22 bzw. i-21 ab i 22): ' +
          ' '.join('t%d/i%d/k%+d:%d' % (t, (13 * t) % 44, ((13 * t) % 44) - 22 + (1 if (13 * t) % 44 >= 22 else 0), c[t]) for t in range(44) if c[t]))
    if peg:
        print('  Pegel dB je Ton (Mittel, n): ' + ' '.join('t%d:%.1f(%d)' % (t, sum(v) / len(v), len(v)) for t, v in sorted(peg.items())))
