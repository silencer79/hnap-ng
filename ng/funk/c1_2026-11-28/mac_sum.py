#!/usr/bin/env python3
"""Summen aus den Sekundenzeilen "[UE] NG ..." / "[BS] NG ..." von hnap_ng mit MAC (Luftprobe 2).
Aufruf: mac_sum.py UE-MITSCHRIFT BS-MITSCHRIFT [SEKUNDEN]  (nur die letzten SEKUNDEN Zeilen je Seite)"""
import re, sys
def zeilen(p, w):
    return [l for l in open(p, errors='replace') if re.match(r'\[%s\] NG \d+ s' % w, l)]
def stufen(l, kopf):
    d = {}
    m = re.search(kopf + r' ([^;(]*)', l)
    if m:
        for s, a, b, c in re.findall(r'(\d+):(\d+)/(\d+)/(\d+)', m.group(1)):
            x = d.setdefault(int(s), [0, 0, 0]); x[0] += int(a); x[1] += int(b); x[2] += int(c)
    return d
def summe(L, kopf):
    t = {}
    for l in L:
        for s, v in stufen(l, kopf).items():
            x = t.setdefault(s, [0, 0, 0])
            for i in range(3): x[i] += v[i]
    return t
def zs(L, muster):
    return sum(int(m.group(1)) for l in L for m in [re.search(muster, l)] if m)
n = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
ue = zeilen(sys.argv[1], 'UE')[-n:]; bs = zeilen(sys.argv[2], 'BS')[-n:]
def zeige(name, t):
    g = sum(v[0] for v in t.values()); f = sum(v[1] for v in t.values()); v_ = sum(v[2] for v in t.values())
    print('  %s: gut %d, falsch %d, verloren %d (%s)' % (name, g, f, v_, ' '.join('%d:%d/%d/%d' % (s, *t[s]) for s in sorted(t))))
print('UE %d Zeilen: Typ 10 %d (verloren %d, fehlend %d); Worte DL %d, UL %d; zu spät %d, ohne COMMIT %d, verworfen %d; CNT_LATE %d, CNT_COMMIT_DROP %d; nicht angemeldet in %d Zeilen; Rahmen DL→TAP %d (verworfen %d), TAP→UL %d' % (
    len(ue), zs(ue, r'Typ 10 \+(\d+)'), zs(ue, r'Typ 10 \+\d+ \(verloren \+(\d+)'), zs(ue, r'fehlend \+(\d+)'), zs(ue, r'Worte DL \+(\d+)'), zs(ue, r', UL \+(\d+) \(AL'),
    zs(ue, r'zu spät \+(\d+)'), zs(ue, r'ohne COMMIT \+(\d+)'), zs(ue, r'verworfen \+(\d+); CNT'), zs(ue, r'CNT_LATE \+(\d+)'), zs(ue, r'CNT_COMMIT_DROP \+(\d+)'),
    sum('nicht angemeldet' in l for l in ue), zs(ue, r'DL→TAP \+(\d+)'), zs(ue, r'DL→TAP \+\d+ \(rund \+\d+, verworfen \+(\d+)'), zs(ue, r'TAP→UL \+(\d+)')))
zeige('DL am UE je Stufe', summe(ue, 'DL gut/falsch/verloren je Stufe'))
sn = [float(m.group(1)) for l in ue for m in [re.search(r'SREF SNR ([-\d.]+) dB', l)] if m]
if sn: print('  SREF SNR %.1f dB im Mittel (Zeilen %.1f … %.1f)' % (sum(sn) / len(sn), min(sn), max(sn)))
print('BS %d Zeilen: Worte DL %d, UL %d; CNT_LATE %d, CNT_COMMIT_DROP %d; Pläne ohne COMMIT %d, verworfen %d; ohne Signal %d; RA %d, Anmeldungen %d, entfernt %d' % (
    len(bs), zs(bs, r'Worte DL \+(\d+)'), zs(bs, r', UL \+(\d+) \(AL'), zs(bs, r'CNT_LATE \+(\d+)'), zs(bs, r'CNT_COMMIT_DROP \+(\d+)'),
    zs(bs, r'Pläne ohne COMMIT \+(\d+)'), zs(bs, r'Pläne ohne COMMIT \+\d+, verworfen \+(\d+)'), zs(bs, r'ohne Signal \+(\d+)'), zs(bs, r'RA \+(\d+)'), zs(bs, r'Anmeldungen \+(\d+)'), zs(bs, r'entfernt \+(\d+)')))
zeige('UL an der BS je Stufe', summe(bs, 'UL gut/falsch/verloren je Stufe'))
t = {}
for l in bs:
    m = re.search(r'DL-Blöcke je Stufe ([^;]*)', l)
    if m:
        for s, a in re.findall(r'(\d+):(\d+)', m.group(1)): t[int(s)] = t.get(int(s), 0) + int(a)
print('  DL-Blöcke gesendet je Stufe: ' + ' '.join('%d:%d' % (s, t[s]) for s in sorted(t)))
ta = [(float(m.group(1)), int(m.group(2)), int(m.group(3))) for l in bs for m in [re.search(r'tau ([-+\d.]+)/8 \(([-+\d]+) … ([-+\d]+)\)', l)] if m]
ab = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for l in bs for m in [re.search(r'Ablage ([-+\d]+) Hz \(([-+\d]+) … ([-+\d]+)\)', l)] if m]
if ta: print('  tau Sekundenmittel %+.1f … %+.1f /8, Einzelwerte %+d … %+d; UL-Ablage Sekundenmittel %+d … %+d Hz, Einzelwerte %+d … %+d Hz' % (
    min(x[0] for x in ta), max(x[0] for x in ta), min(x[1] for x in ta), max(x[2] for x in ta), min(x[0] for x in ab), max(x[0] for x in ab), min(x[1] for x in ab), max(x[2] for x in ab)))
