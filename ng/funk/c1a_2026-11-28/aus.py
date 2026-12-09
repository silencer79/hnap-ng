#!/usr/bin/env python3
"""Auswertung der Sekundenzeilen von hnap_ng im Musterbetrieb (Luftprobe 1, C1.13).

Aufruf: aus.py UE-MITSCHRIFT [BS-MITSCHRIFT] [--je-stufe] [--ab N] [--bis M]
Die Mitschriften sind die Ausgabe von journalctl -o cat der Einheit hnap-ng-pl. Alle Zahlen der Zeilen sind Zuwachs
seit der vorigen Zeile; summiert wird über die Zeilen ab N bis M (0-basiert, Vorgabe alle).
"""
import re
import sys


def zahl(m, i=1):
    return int(m.group(i)) if m else 0


def ue_zeilen(pfad):
    z = []
    for l in open(pfad, errors='replace'):
        if not l.startswith('[UE] C1 Muster'):
            continue
        d = {}
        m = re.search(r'Typ 10 \+(\d+) \(mit Treffer \+(\d+), verloren \+(\d+), fehlend \+(\d+), Klasse KU \+(\d+)\)', l)
        d['typ10'], d['mit'], d['t10_verl'], d['fehlend'], d['ku'] = [int(x) for x in m.groups()] if m else [0] * 5
        m = re.search(r'Treffer \+(\d+) \(CNT_SW_TREFFER \+(\d+), CNT_SW_LEER \+(\d+)\)', l)
        d['treffer'], d['cnt_treffer'], d['cnt_leer'] = [int(x) for x in m.groups()] if m else [0] * 3
        for al in (1, 2, 3):
            m = re.search(r'AL%d (\d+)/(\d+)' % al, l)
            d['t%d' % al], d['s%d' % al] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        m = re.search(r'unerwartet \+(\d+), nicht lesbar \+(\d+)', l)
        d['unerw'], d['nlesbar'] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        d['dl'] = {}
        m = re.search(r'DL Stufe:richtig/falsch/verloren ([^;]*);', l)
        if m:
            for s, a, b, c in re.findall(r'(\d+):(\d+)/(\d+)/(\d+)', m.group(1)):
                d['dl'][int(s)] = (int(a), int(b), int(c))
        m = re.search(r'Muster falsch \+(\d+), fremd \+(\d+)', l)
        d['mfalsch'], d['fremd'] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        m = re.search(r'SREF SNR ([-\d.]+) dB \(([-\d.]+) … ([-\d.]+)\), Ablage ([-+\d]+) Hz', l)
        d['snr'], d['snr_min'], d['snr_max'], d['abl'] = (float(m.group(1)), float(m.group(2)), float(m.group(3)), int(m.group(4))) if m else (None, None, None, None)
        m = re.search(r'NG_KTX n (\d+) ([-+\d.]+) Hz', l)
        d['ktx_n'], d['ktx_hz'] = (int(m.group(1)), float(m.group(2))) if m else (None, None)
        m = re.search(r'UL-Schlitze \+(\d+), zu spät \+(\d+)', l)
        d['ul'], d['ul_spaet'] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        m = re.search(r'CNT_VERLOREN F/S/A/D \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+), CNT_LATE \+(\d+)', l)
        d['verl'] = [int(x) for x in m.groups()] if m else [0] * 5
        z.append(d)
    return z


def bs_zeilen(pfad):
    z = []
    for l in open(pfad, errors='replace'):
        if not l.startswith('[BS] C1 Muster'):
            continue
        d = {}
        m = re.search(r'Muster \w+ Stufe (\d+)', l)
        d['stufe'] = int(m.group(1)) if m else None
        m = re.search(r'Pläne \+(\d+) \(zu spät \+(\d+)\); Worte AL1 \+(\d+) AL2 \+(\d+) AL3 \+(\d+) \(DL \+(\d+), UL \+(\d+)\); DL-Schlitze \+(\d+)', l)
        (d['plaene'], d['spaet'], d['w1'], d['w2'], d['w3'], d['wdl'], d['wul'], d['dls']) = [int(x) for x in m.groups()] if m else [0] * 8
        d['ul'] = {}
        m = re.search(r'UL Stufe:richtig/falsch/verloren ([^;]*);', l)
        if m:
            for s, a, b, c in re.findall(r'(\d+):(\d+)/(\d+)/(\d+)', m.group(1)):
                d['ul'][int(s)] = (int(a), int(b), int(c))
        m = re.search(r'UL \((\d+) Pakete mit richtiger Prüfsumme\) SNR ([-\d.]+) dB \(([-\d.]+) … ([-\d.]+)\), Ablage ([-+\d]+) Hz \(([-+\d]+) … ([-+\d]+)\), tau ([-+\d.]+)/8 \(([-+\d]+) … ([-+\d]+)\)', l)
        if m:
            d['n'] = int(m.group(1)); d['snr'] = float(m.group(2)); d['snr_min'] = float(m.group(3)); d['snr_max'] = float(m.group(4))
            d['abl'] = int(m.group(5)); d['abl_min'] = int(m.group(6)); d['abl_max'] = int(m.group(7))
            d['tau'] = float(m.group(8)); d['tau_min'] = int(m.group(9)); d['tau_max'] = int(m.group(10))
        else:
            d['n'] = 0
        m = re.search(r'CNT_VERLOREN F/S/A/D \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+), CNT_LATE \+(\d+), CNT_COMMIT_DROP \+(\d+)', l)
        d['verl'] = [int(x) for x in m.groups()] if m else [0] * 6
        z.append(d)
    return z


def quote(t, s):
    return '%d/%d = %s' % (t, s, ('%.2f %%' % (100.0 * t / s)) if s else '–')


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    ab = int(sys.argv[sys.argv.index('--ab') + 1]) if '--ab' in sys.argv else 0
    bis = int(sys.argv[sys.argv.index('--bis') + 1]) if '--bis' in sys.argv else None
    a = [x for x in a if not x.lstrip('-').isdigit()]
    ue = ue_zeilen(a[0])[ab:bis]
    print('UE: %d Zeilen' % len(ue))
    if ue:
        S = lambda k: sum(d[k] for d in ue)
        print('  Typ 10 %d (verloren %d, fehlend %d), Klasse KU %d; Treffer %d, CNT_SW_TREFFER %d, CNT_SW_LEER %d; unerwartet %d, nicht lesbar %d'
              % (S('typ10'), S('t10_verl'), S('fehlend'), S('ku'), S('treffer'), S('cnt_treffer'), S('cnt_leer'), S('unerw'), S('nlesbar')))
        print('  Trefferquote AL1 %s | AL2 %s | AL3 %s' % (quote(S('t1'), S('s1')), quote(S('t2'), S('s2')), quote(S('t3'), S('s3'))))
        dl = {}
        for d in ue:
            for s, (r, f, v) in d['dl'].items():
                x = dl.setdefault(s, [0, 0, 0]); x[0] += r; x[1] += f; x[2] += v
        for s in sorted(dl):
            r, f, v = dl[s]
            print('  DL Stufe %2d: richtig %d, falsch %d, verloren %d -> Erfolg %s' % (s, r, f, v, quote(r, r + f + v)))
        print('  Muster falsch %d, fremd %d; UL-Schlitze %d, zu spät %d; CNT_VERLOREN F/S/A/D %s, CNT_LATE %d'
              % (S('mfalsch'), S('fremd'), S('ul'), S('ul_spaet'), '/'.join(str(sum(d['verl'][i] for d in ue)) for i in range(4)), sum(d['verl'][4] for d in ue)))
        sn = [d['snr'] for d in ue if d['snr'] is not None]
        if sn:
            print('  SREF SNR Mittel der Zeilen %.1f dB (Zeilen %.1f … %.1f; Einzelwerte %.1f … %.1f); Ablage %+d … %+d Hz'
                  % (sum(sn) / len(sn), min(sn), max(sn), min(d['snr_min'] for d in ue if d['snr'] is not None),
                     max(d['snr_max'] for d in ue if d['snr'] is not None), min(d['abl'] for d in ue if d['snr'] is not None),
                     max(d['abl'] for d in ue if d['snr'] is not None)))
        kt = [d['ktx_hz'] for d in ue if d['ktx_hz'] is not None]
        if kt:
            print('  NG_KTX %+.1f … %+.1f Hz, n %d … %d' % (min(kt), max(kt), min(d['ktx_n'] for d in ue if d['ktx_n'] is not None),
                                                         max(d['ktx_n'] for d in ue if d['ktx_n'] is not None)))
    if len(a) > 1:
        bs = bs_zeilen(a[1])[ab:bis]
        print('BS: %d Zeilen' % len(bs))
        if bs:
            S = lambda k: sum(d[k] for d in bs)
            print('  Pläne %d (zu spät %d); Worte AL1 %d, AL2 %d, AL3 %d (DL %d, UL %d); DL-Schlitze %d'
                  % (S('plaene'), S('spaet'), S('w1'), S('w2'), S('w3'), S('wdl'), S('wul'), S('dls')))
            ul = {}
            for d in bs:
                for s, (r, f, v) in d['ul'].items():
                    x = ul.setdefault(s, [0, 0, 0]); x[0] += r; x[1] += f; x[2] += v
            for s in sorted(ul):
                r, f, v = ul[s]
                print('  UL Stufe %2d: richtig %d, falsch %d, verloren %d -> Erfolg %s' % (s, r, f, v, quote(r, r + f + v)))
            m = [d for d in bs if d['n']]
            if m:
                n = sum(d['n'] for d in m)
                print('  UL-Messwerte aus %d Paketen: SNR %.1f dB (%.1f … %.1f), Ablage Mittel %+.1f Hz (%+d … %+d), tau Mittel %+.2f/8 (%+d … %+d)'
                      % (n, sum(d['snr'] * d['n'] for d in m) / n, min(d['snr_min'] for d in m), max(d['snr_max'] for d in m),
                         sum(d['abl'] * d['n'] for d in m) / n, min(d['abl_min'] for d in m), max(d['abl_max'] for d in m),
                         sum(d['tau'] * d['n'] for d in m) / n, min(d['tau_min'] for d in m), max(d['tau_max'] for d in m)))
            print('  CNT_VERLOREN F/S/A/D %s, CNT_LATE %d, CNT_COMMIT_DROP %d'
                  % ('/'.join(str(sum(d['verl'][i] for d in bs)) for i in range(4)), sum(d['verl'][4] for d in bs), sum(d['verl'][5] for d in bs)))


if __name__ == '__main__':
    main()
