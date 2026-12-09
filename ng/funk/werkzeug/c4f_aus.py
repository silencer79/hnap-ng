#!/usr/bin/env python3
# c4f_aus.py UE.txt : Start des UE knapp auswerten – Anmeldung, LO-Nachstimmung, Verlauf von Kontext (n:Ablage/SNR) und SYNC_CFO_ROH
import re, sys
t = open(sys.argv[1], errors='replace').read().split('\n')
an = [z for z in t if z.startswith('[NG UE] angemeldet')]
ber = [z for z in t if 'bereit zur Anmeldung' in z]
lo = [m.group(1) for z in t for m in [re.search(r'LO-Nachstimmung Runde \d+: Rest [-\d.]+ Hz \(aus \w+\), gesamt ([-\d]+) Hz', z)] if m]
vw = sum(1 for z in t if 'LO-Nachstimmung verworfen' in z)
r = []
for z in t:
    if z.startswith('[UE] NG '):
        m = re.search(r'NG_KTX n (\d+)(?: ([-+\d.]+) Hz)?', z); s = re.search(r'(?:REF|SREF) SNR ([-\d.]+)', z)
        r.append('%s:%s/%s' % (m.group(1) if m else '?', ('%.0f' % float(m.group(2))) if m and m.group(2) else '-', ('%.0f' % float(s.group(1))) if s else '-'))
c = [m.group(1) for z in t for m in [re.search(r'SYNC_CFO_ROH ([-+\d]+)', z)] if m]
print('%s; bereit %s; LO-Runden %s verworfen %d | n:Ablage/SNR %s | CFO_ROH %s' % (
    (re.search(r'([\d.]+) s bis angemeldet', an[0]).group(0) if an and re.search(r'([\d.]+) s bis angemeldet', an[0]) else ('angemeldet' if an else 'NICHT angemeldet')),
    'ja' if ber else 'nein', ','.join(lo) or '-', vw, ' '.join(r[:14]), ' '.join(c[:14])))
