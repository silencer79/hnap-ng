#!/usr/bin/env python3
# c4_aus.py UE.txt BS.txt : knappe Auswertung der Journale von hnap_ng_mac (Stand C4)
import re, sys
def lies(p):
    return open(p, errors='replace').read().split('\n')
def stufen(zeilen, kopf, marke):
    s = {}
    for z in zeilen:
        if kopf not in z: continue
        m = re.search(marke + r' je Stufe ((?:\d+:\d+/\d+/\d+ ?)+)', z)
        if not m: continue
        for t in m.group(1).split():
            k, w = t.split(':'); g, f, v = map(int, w.split('/'))
            a = s.setdefault(int(k), [0, 0, 0]); a[0] += g; a[1] += f; a[2] += v
    return ' '.join('%d:%d/%d/%d' % (k, *s[k]) for k in sorted(s)) or '-'
def mmm(zeilen, kopf, muster):
    w = [(float(m.group(1)), float(m.group(2)), float(m.group(3))) for z in zeilen if kopf in z
         for m in [re.search(muster + r' ([-+]?[\d.]+)[^(]*\(([-+]?[\d.]+) … ([-+]?[\d.]+)\)', z)] if m]
    if not w: return '-'
    return '%.1f (%.1f … %.1f) n=%d' % (sum(x[0] for x in w) / len(w), min(x[1] for x in w), max(x[2] for x in w), len(w))
def summe(zeilen, kopf, muster):
    return sum(int(m.group(1)) for z in zeilen if kopf in z for m in [re.search(muster + r' \+(\d+)', z)] if m)
def letzte(zeilen, kopf, a=0, n=330):
    w = [z for z in zeilen if kopf in z]
    return w[-1][a:a + n] if w else '-'
ue, bs = lies(sys.argv[1]), lies(sys.argv[2])
print('UL gut/falsch/verl:', stufen(bs, '[BS] NG', 'UL gut/falsch/verloren'), '| UL-SNR', mmm(bs, '[BS] NG', 'UL SNR'),
      '| tau/8', mmm(bs, '[BS] NG', 'tau'), '| TA-Befehle', summe(bs, '[BS] NG', 'TA-Befehle'))
print('DL gut/falsch/verl:', stufen(ue, '[UE] NG', 'DL gut/falsch/verloren'), '| SREF', mmm(ue, '[UE] NG', 'SREF SNR'),
      '| tau/8', mmm(ue, '[UE] NG', 'tau'))
ta = [m.group(1) for z in bs if '[BS] NG' in z for m in [re.search(r'TA (\d+)/8', z)] if m]
print('BS TA/8:', ' '.join(sorted(set(ta), key=int)) or '-', '| verloren/spät BS',
      summe(bs, '[BS] NG', r'CNT_LATE'), 'UE', summe(ue, '[UE] NG', r'CNT_LATE'))
print(letzte(ue, '[UE] C4', 0, 400)); print(letzte(bs, '[BS] C4', 0, 300))
tm = [float(m.group(1)) for z in bs if '[BS] NG' in z for m in [re.search(r'tau ([-+]?[\d.]+)/8', z)] if m]
sm = [float(m.group(1)) for z in bs if '[BS] NG' in z for m in [re.search(r'UL SNR ([-+]?[\d.]+)', z)] if m]
if tm:
    print('tau-Sekundenmittel BS: im Soll -4 ± 2: %d von %d; Bereich %.1f … %.1f | UL-SNR-Sekundenmittel %.1f … %.1f' %
          (sum(1 for t in tm if -6.0 <= t <= -2.0), len(tm), min(tm), max(tm), min(sm), max(sm)))
gp = summe(bs, '[BS] C4', 'geplant'); pk = summe(bs, '[BS] C4', 'Pakete'); ms = summe(bs, '[BS] C4', 'mit Signal')
vl = sum(int(m.group(1)) for z in bs if '[BS] C4' in z for m in [re.search(r'mit Signal \+\d+ verloren \+(\d+)', z)] if m)
st = [(float(m.group(1)), float(m.group(2))) for z in bs if '[BS] C4' in z
      for m in [re.search(r'\(τ ([-+]?[\d.]+)/8, SNR ([-+]?[\d.]+) dB\)', z)] if m]
if gp or pk:
    print('Sondierung BS: geplant %d, Pakete %d, mit Signal %d, verloren %d; gehört %d, stumm %d | UE gesetzt %d, gesendet %d' %
          (gp, pk, ms, vl, summe(bs, '[BS] C4', 'sond_gehoert'), summe(bs, '[BS] C4', 'sond_stumm'),
           summe(ue, '[UE] C4', 'Sondierungen gesetzt'), summe(ue, '[UE] C4', 'gesendet')))
    if st:
        t = [x[0] for x in st]; s = [x[1] for x in st]
        print('  aus der Sondierung: τ/8 Mittel %.1f (%.1f … %.1f), im Soll -4 ± 2: %d von %d; SNR Mittel %.1f (%.1f … %.1f)' %
              (sum(t) / len(t), min(t), max(t), sum(1 for x in t if -6 <= x <= -2), len(t), sum(s) / len(s), min(s), max(s)))
gw = summe(bs, '[BS] C4', 'Gruppenworte gesendet')
if gw or summe(ue, '[UE] C4', 'Gruppenworte getroffen'):
    print('Gruppenworte: BS gesendet %d (gw_ta %d, gw_tpc %d) | UE getroffen %d' %
          (gw, summe(bs, '[BS] C4', 'gw_ta'), summe(bs, '[BS] C4', 'gw_tpc'), summe(ue, '[UE] C4', 'Gruppenworte getroffen')))
td = [m.group(0) for z in ue if '[UE] C4' in z for m in [re.search(r'ta_dl .*$', z)] if m]
if td:
    print('UE %s | Summe Sprünge %d, Ausreißer %d' % (td[-1][:90], summe(ue, '[UE] C4', 'Sprünge'), summe(ue, '[UE] C4', 'Ausreißer')))
