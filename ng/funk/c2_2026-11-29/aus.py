#!/usr/bin/env python3
# aus.py UE.txt BS.txt [--ab N] : Sekundenzeilen des Musterbetriebs mit Tönen (hnap_ng, Stand C2) über ein Fenster summieren.
# --ab N verwirft die ersten N Zeilen jeder Datei (Einschwingen des Rauschbezugs).
import re, sys

def zahlen(s):
    return [float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?', s)]

def lies(pfad, kopf, ab):
    z = [l for l in open(pfad, errors='replace') if l.startswith(kopf)]
    return z[ab:]

def pegel(txt):
    # "mittel/min/max a/b/c dB (n)" oder "-"
    m = re.match(r'\s*mittel/min/max ([-\d.]+)/([-\d.]+)/([-\d.]+) dB \((\d+)\)', txt)
    return (float(m.group(1)), float(m.group(2)), float(m.group(3)), int(m.group(4))) if m else None

class Mittel:
    def __init__(self): self.s = 0.0; self.n = 0; self.lo = None; self.hi = None
    def dazu(self, p):
        if not p: return
        m, lo, hi, n = p
        self.s += m * n; self.n += n
        self.lo = lo if self.lo is None else min(self.lo, lo)
        self.hi = hi if self.hi is None else max(self.hi, hi)
    def __str__(self):
        return '-' if not self.n else '%.1f (%.1f … %.1f) dB, n %d' % (self.s / self.n, self.lo, self.hi, self.n)

def main():
    a = sys.argv[1:]
    ab = 0
    if '--ab' in a:
        i = a.index('--ab'); ab = int(a[i + 1]); del a[i:i + 2]
    ue = lies(a[0], '[UE]', ab); bs = lies(a[1], '[BS]', ab)
    # ---------------- BS
    T = {}
    for t in ('T1', 'T2'):
        T[t] = dict(pak=0, verl=0, ohne_rb=0, ohne_plan=0, soll=0, erk=0, verp=0, f07=0, f843=0, sr=0, peg=Mittel(), fpeg=Mittel())
    srp = Mittel(); ulsnr = []; ulpak = 0; rb = []; ul = [0, 0, 0]; cnt_bs = 0; sat_bs = None; late = 0; verl4 = [0, 0, 0, 0]
    for l in bs:
        for t in ('T1', 'T2'):
            m = re.search(t + r' Pakete \+(\d+) \(verloren \+(\d+), ohne Rauschbezug \+(\d+), ohne Plan \+(\d+)\) Soll \+(\d+) erkannt \+(\d+) verpasst \+(\d+) falsch \+(\d+)/\+(\d+) SR \+(\d+) Pegel (.*?), falsche (.*?);', l)
            if not m: continue
            d = T[t]
            for k, g in zip(('pak', 'verl', 'ohne_rb', 'ohne_plan', 'soll', 'erk', 'verp', 'f07', 'f843', 'sr'), m.groups()[:10]):
                d[k] += int(g)
            d['peg'].dazu(pegel(m.group(11))); d['fpeg'].dazu(pegel(m.group(12)))
        m = re.search(r'SR-Pegel (mittel/min/max [-\d./]+ dB \(\d+\))', l)
        if m: srp.dazu(pegel(m.group(1)))
        m = re.search(r'UL \((\d+) Pakete mit richtiger Prüfsumme\) SNR ([-\d.]+) dB', l)
        if m: ulpak += int(m.group(1)); ulsnr.append((float(m.group(2)), int(m.group(1))))
        m = re.search(r'Rauschbezug RB (\d+) \(10·lg σ² = ([-\d.]+) dB\)', l)
        if m: rb.append(float(m.group(2)))
        m = re.search(r'UL Stufe:richtig/falsch/verloren ((?:\d+:\d+/\d+/\d+ ?)+)', l)
        if m:
            for x in m.group(1).split():
                r = x.split(':')[1].split('/')
                for i in range(3): ul[i] += int(r[i])
        m = re.search(r'CNT_TON \+(\d+)', l)
        if m: cnt_bs += int(m.group(1))
        m = re.search(r'CNT_TX_SAT (\d+)', l)
        if m: sat_bs = int(m.group(1))
        m = re.search(r'CNT_VERLOREN F/S/A/D \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+), CNT_LATE \+(\d+)', l)
        if m:
            for i in range(4): verl4[i] += int(m.group(i + 1))
            late += int(m.group(5))
    # ---------------- UE
    t2 = [0] * 8; t1 = [0] * 4; sr2 = 0; sr1 = 0; dl = [0, 0]; regel = [0, 0, 0]; srg = 0; cnt_ue = 0; sat_ue = None
    sref = []; dls = [0, 0, 0]; kt = [0, 0]; typ10 = [0, 0, 0, 0]
    for l in ue:
        m = re.search(r'Töne gesendet T2 ((?:\+\d+/?)+) \(Ton 0 … 7\) SR-Ton \+(\d+), T1 ((?:\+\d+/?)+) \(Ton 0 … 3\) SR-Ton \+(\d+)', l)
        if m:
            for i, x in enumerate(m.group(1).split('/')): t2[i] += int(x)
            for i, x in enumerate(m.group(3).split('/')): t1[i] += int(x)
            sr2 += int(m.group(2)); sr1 += int(m.group(4))
        m = re.search(r'DL nach Prüfsumme richtig/falsch \+(\d+)/\+(\d+)', l)
        if m: dl[0] += int(m.group(1)); dl[1] += int(m.group(2))
        m = re.search(r'Tonregel gleich/abweichend/offen \+(\d+)/\+(\d+)/\+(\d+)', l)
        if m:
            for i in range(3): regel[i] += int(m.group(i + 1))
        m = re.search(r'SR gesetzt \+(\d+)', l)
        if m: srg += int(m.group(1))
        m = re.search(r'CNT_TON \+(\d+)', l)
        if m: cnt_ue += int(m.group(1))
        m = re.search(r'CNT_TX_SAT (\d+)', l)
        if m: sat_ue = int(m.group(1))
        m = re.search(r'SREF SNR ([-\d.]+) dB', l)
        if m: sref.append(float(m.group(1)))
        m = re.search(r'Klasse KT \+(\d+) KTU \+(\d+)', l)
        if m: kt[0] += int(m.group(1)); kt[1] += int(m.group(2))
        m = re.search(r'Typ 10 \+(\d+) \(mit Treffer \+(\d+), verloren \+(\d+), fehlend \+(\d+)', l)
        if m:
            for i in range(4): typ10[i] += int(m.group(i + 1))
        m = re.search(r'DL Stufe:richtig/falsch/verloren ((?:\d+:\d+/\d+/\d+ ?)+)', l)
        if m:
            for x in m.group(1).split():
                r = x.split(':')[1].split('/')
                for i in range(3): dls[i] += int(r[i])
    snr = sum(s * n for s, n in ulsnr) / max(1, sum(n for s, n in ulsnr)) if ulsnr else None
    print('Zeilen UE %d, BS %d (erste %d verworfen)' % (len(ue), len(bs), ab))
    print('UE: SREF-SNR %s dB; Typ 10 %d (Treffer %d, verloren %d, fehlend %d); DL richtig/falsch/verloren %d/%d/%d; nach Prüfsumme %d/%d; Klasse KT %d KTU %d' % (
        ('%.1f' % (sum(sref) / len(sref))) if sref else '-', typ10[0], typ10[1], typ10[2], typ10[3], dls[0], dls[1], dls[2], dl[0], dl[1], kt[0], kt[1]))
    print('UE: Töne gesendet T2 %s = %d, SR-Ton %d; T1 %s = %d, SR-Ton %d; Tonregel gleich/abweichend/offen %d/%d/%d; SR gesetzt %d; CNT_TON +%d; CNT_TX_SAT %s' % (
        '/'.join(map(str, t2)), sum(t2), sr2, '/'.join(map(str, t1)), sum(t1), sr1, regel[0], regel[1], regel[2], srg, cnt_ue, sat_ue))
    print('BS: UL richtig/falsch/verloren %d/%d/%d, UL-SNR %s dB (%d Pakete); Rauschbezug 10·lg σ² %s dB; CNT_TON +%d; CNT_VERLOREN F/S/A/D %s, CNT_LATE %d; CNT_TX_SAT %s' % (
        ul[0], ul[1], ul[2], ('%.1f' % snr) if snr is not None else '-', ulpak, ('%.1f' % (sum(rb) / len(rb))) if rb else '-', cnt_bs, '/'.join(map(str, verl4)), late, sat_bs))
    for t in ('T1', 'T2'):
        d = T[t]
        q = (100.0 * d['verp'] / d['soll']) if d['soll'] else 0.0
        print('BS %s: Pakete %d (verloren %d, ohne Rauschbezug %d, ohne Plan %d); Soll %d erkannt %d verpasst %d (%.2f %%); falsch Ton 0–7 %d, Ton 8–43 %d (je Paket %.4f); SR %d; Pegel %s; falsche %s' % (
            t, d['pak'], d['verl'], d['ohne_rb'], d['ohne_plan'], d['soll'], d['erk'], d['verp'], q, d['f07'], d['f843'],
            (d['f07'] + d['f843']) / max(1, d['pak']), d['sr'], d['peg'], d['fpeg']))
    print('BS: SR-Pegel %s' % srp)
    for t in ('T1', 'T2'):
        d = T[t]
        if d['peg'].n and snr is not None:
            print('BS %s: Tonpegel − UL-SNR = %.1f dB' % (t, d['peg'].s / d['peg'].n - snr))
    if srp.n and snr is not None:
        print('BS: SR-Pegel − UL-SNR = %.1f dB' % (srp.s / srp.n - snr))
    ges = sum(t2) + sum(t1) + sr2 + sr1
    erk = T['T1']['erk'] + T['T2']['erk'] + T['T1']['sr'] + T['T2']['sr']
    print('Bilanz: UE gesendet (Quittung + SR) %d, BS erkannt (Quittung + SR) %d, Differenz %d (Fenster beider Seiten sind um bis zu 1 s versetzt)' % (ges, erk, ges - erk))

main()
