#!/usr/bin/env python3
"""Summen aus den Sekundenzeilen "[UE] NG ..." / "[BS] NG ..." von hnap_ng_mac im Stand C2 (Luftprobe 3).
Aufruf: mac_c2.py UE-MITSCHRIFT BS-MITSCHRIFT [SEKUNDEN]  – zuerst die Summen von Luftprobe 2 (mac_sum.py), dann die
Felder von C2 (Wiederholung, Töne)."""
import re, subprocess, sys, os

def zeilen(p, w):
    return [l for l in open(p, errors='replace') if re.match(r'\[%s\] NG \d+ s' % w, l)]

def zs(L, muster, g=1):
    return sum(int(m.group(g)) for l in L for m in [re.search(muster, l)] if m)

def zv(L, muster, n):
    v = [0] * n
    for l in L:
        m = re.search(muster, l)
        if m:
            for i in range(n): v[i] += int(m.group(i + 1))
    return v

def proz(a, b):
    return ('%.2f %%' % (100.0 * a / b)) if b else '-'

n = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'c1_2026-11-28', 'mac_sum.py')
subprocess.run([sys.executable, alt] + sys.argv[1:4])
ue = zeilen(sys.argv[1], 'UE')[-n:]; bs = zeilen(sys.argv[2], 'BS')[-n:]

# ------------------------------------------------------------------ BS
dl = zv(bs, r'DL-Blöcke neu \+(\d+) Wdh \+(\d+) quittiert \+(\d+) abgebrochen \+(\d+), ohne Nachweis \+(\d+), Worte ganz ohne Ton \+(\d+)', 6)
dle = zv(bs, r'DL-Erstsendung richtig/falsch \+(\d+)/\+(\d+)', 2)
ul = zv(bs, r'UL-Blöcke neu \+(\d+) Wdh \+(\d+) zugestellt \+(\d+) abgebrochen \+(\d+), Neuanfang \+(\d+), kein Paket \+(\d+)', 6)
ule = zv(bs, r'UL-Erstsendung richtig/falsch \+(\d+)/\+(\d+)', 2)
uls = zv(bs, r'UL-Sendungen je richtigem Block 1/2/3/4 \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+)', 4)
qt = zv(bs, r'Quittungstöne T1/T2 erkannt \+(\d+)/\+(\d+), widersprüchlich \+(\d+)/\+(\d+), unter der Pegelprobe \+(\d+)', 5)
tp = zv(bs, r'Tonpakete T1/T2 \+(\d+)/\+(\d+) \(verloren \+(\d+), ohne Rauschbezug \+(\d+); MAC: ungültig \+(\d+), einen Tick später \+(\d+)\)', 6)
sr = zv(bs, r'Töne 8–43 \+(\d+) \(Pegel .*?\), SR erkannt \+(\d+), SR-Zuteilungen \+(\d+)', 3)
rv = zv(bs, r'Worte je RV-Index \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+), nur Wiederholung \+(\d+), an KT \+(\d+)', 6)
art = zv(bs, r'Quittungsart E/B/F/aus (\d+)/(\d+)/(\d+)/(\d+), Wechsel \+(\d+)', 5)
um = zv(bs, r'Umordnung UL doppelt \+(\d+) abgelegt \+(\d+) Frist \+(\d+)', 3)
pp = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for l in bs for m in [re.search(r'Pufferplätze (\d+) \(max (\d+), voll \+(\d+)\)', l)] if m]
pl = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for l in bs for m in [re.search(r'Plan µs mittel/max (\d+)/(\d+) \(\d+ COMMIT, spätestens in Symbol (\d+)\)', l)] if m]
dd = [m.group(1) for l in bs for m in [re.search(r'C2 harq_en \d ton_en \d: (\[[^\]]*\])', l)] if m]
du = [m.group(1) for l in bs for m in [re.search(r'Nutzer \d+ (\[[^\]]*\])', l)] if m]
rb = [float(m.group(1)) for l in bs for m in [re.search(r'10·lg σ² = ([-\d.]+) dB', l)] if m]
rahm = zv(bs, r'Rahmen UL→Netz \+(\d+) \(verworfen \+(\d+)\), Netz→DL \+(\d+) \(rund \+(\d+), abgewiesen \+(\d+)\)', 5)
print('C2 BS: DL-Blöcke neu %d, Wdh %d, quittiert %d, abgebrochen %d (Restfehler %s), ohne Nachweis %d, Worte ganz ohne Ton %d; DL-Erstsendung richtig/falsch %d/%d (Erstfehler %s)' % (
    dl[0], dl[1], dl[2], dl[3], proz(dl[3], dl[0]), dl[4], dl[5], dle[0], dle[1], proz(dle[1], dle[0] + dle[1])))
print('C2 BS: UL-Blöcke neu %d, Wdh %d, zugestellt %d, abgebrochen %d (Restfehler %s), Neuanfang %d, kein Paket %d; UL-Erstsendung richtig/falsch %d/%d (Erstfehler %s); Sendungen je richtigem Block 1/2/3/4 %d/%d/%d/%d' % (
    ul[0], ul[1], ul[2], ul[3], proz(ul[3], ul[0]), ul[4], ul[5], ule[0], ule[1], proz(ule[1], ule[0] + ule[1]), *uls))
print('C2 BS: Quittungstöne T1/T2 erkannt %d/%d, widersprüchlich %d/%d, unter der Pegelprobe %d; Tonpakete T1/T2 %d/%d (verloren %d, ohne Rauschbezug %d, ungültig %d, einen Tick später %d); Töne 8–43 %d, SR erkannt %d, SR-Zuteilungen %d' % (
    qt[0], qt[1], qt[2], qt[3], qt[4], tp[0], tp[1], tp[2], tp[3], tp[4], tp[5], sr[0], sr[1], sr[2]))
print('C2 BS: Worte je RV-Index %d/%d/%d/%d, nur Wiederholung %d, an KT %d; Zeilen mit Quittungsart E/B/F/aus %d/%d/%d/%d, Wechsel %d; Umordnung UL doppelt %d abgelegt %d Frist %d; CNT_TON +%d, CNT_HARQ_KOMB +%d' % (
    rv[0], rv[1], rv[2], rv[3], rv[4], rv[5], art[0], art[1], art[2], art[3], art[4], um[0], um[1], um[2], zs(bs, r'CNT_TON \+(\d+)'), zs(bs, r'CNT_HARQ_KOMB \+(\d+)')))
if pp: print('C2 BS: Pufferplätze belegt höchstens %d, voll %d; Rahmen UL→Netz %d (verworfen %d), Netz→DL %d (rund %d, abgewiesen %d)' % (max(x[1] for x in pp), sum(x[2] for x in pp), *rahm))
if pl: print('C2 BS: Plan µs Mittel %.0f, größter Wert %d, spätestens in Symbol %d; Rauschbezug %s dB' % (sum(x[0] for x in pl) / len(pl), max(x[1] for x in pl), max(x[2] for x in pl), ('%.1f … %.1f' % (min(rb), max(rb))) if rb else '-'))
if dd: print('C2 BS: äußere Schleife zuerst %s %s, zuletzt %s %s' % (du[0] if du else '', dd[0], du[-1] if du else '', dd[-1]))

# ------------------------------------------------------------------ UE
de = zv(ue, r'DL-Erstsendung richtig/falsch \+(\d+)/\+(\d+) \(Erstfehler [^)]*\), Wiederholung richtig/falsch \+(\d+)/\+(\d+), Sendungen je richtigem Block 1/2/3/4 \+(\d+)/\+(\d+)/\+(\d+)/\+(\d+)', 8)
dx = zv(ue, r'DL doppelt \+(\d+), nie richtig \+(\d+), ohne Wort \+(\d+), W5 abweichend \+(\d+)', 4)
uu = zv(ue, r'UL-Blöcke neu \+(\d+) Wdh \+(\d+), Stufe abweichend \+(\d+), Wort überdeckt \+(\d+)', 4)
t2 = [0] * 8; t1 = [0] * 4; s2 = 0; s1 = 0
for l in ue:
    m = re.search(r'Töne gesendet T2 ((?:\+\d+/?)+) \(Ton 0 … 7\) SR-Ton \+(\d+), T1 ((?:\+\d+/?)+) \(Ton 0 … 3\) SR-Ton \+(\d+)', l)
    if m:
        for i, x in enumerate(m.group(1).split('/')): t2[i] += int(x)
        for i, x in enumerate(m.group(3).split('/')): t1[i] += int(x)
        s2 += int(m.group(2)); s1 += int(m.group(4))
tr = zv(ue, r'Tonregel gleich/abweichend/offen \+(\d+)/\+(\d+)/\+(\d+)', 3)
srg = zv(ue, r'SR gesetzt \+(\d+) \(beim Lesen noch offen \+(\d+)\) \(MAC \+(\d+)\)', 3)
umd = zv(ue, r'Umordnung DL doppelt \+(\d+) abgelegt \+(\d+) Frist \+(\d+)', 3)
kt = zv(ue, r'Klasse KT \+(\d+) KTU \+(\d+)', 2)
an = [(int(m.group(1)), int(m.group(2)), int(m.group(3))) for l in ue for m in [re.search(r'Antwort µs mittel/max (\d+)/(\d+) \(\d+ COMMIT, spätestens in Symbol (\d+)\)', l)] if m]
print('C2 UE: DL-Erstsendung richtig/falsch %d/%d (Erstfehler %s), Wiederholung richtig/falsch %d/%d; Sendungen je richtigem Block 1/2/3/4 %d/%d/%d/%d; DL doppelt %d, nie richtig %d, ohne Wort %d, W5 abweichend %d' % (
    de[0], de[1], proz(de[1], de[0] + de[1]), de[2], de[3], de[4], de[5], de[6], de[7], *dx))
print('C2 UE: UL-Blöcke neu %d, Wdh %d, Stufe abweichend %d, Wort überdeckt %d; Töne gesendet T2 %s = %d + SR-Ton %d, T1 %s = %d + SR-Ton %d; Tonregel gleich/abweichend/offen %d/%d/%d; SR gesetzt %d (offen %d, MAC %d)' % (
    uu[0], uu[1], uu[2], uu[3], '/'.join(map(str, t2)), sum(t2), s2, '/'.join(map(str, t1)), sum(t1), s1, tr[0], tr[1], tr[2], srg[0], srg[1], srg[2]))
print('C2 UE: Klasse KT %d, KTU %d; Umordnung DL doppelt %d abgelegt %d Frist %d; CNT_TON +%d, CNT_HARQ_KOMB +%d%s' % (
    kt[0], kt[1], umd[0], umd[1], umd[2], zs(ue, r'CNT_TON \+(\d+)'), zs(ue, r'CNT_HARQ_KOMB \+(\d+)'),
    ('; Antwort µs Mittel %.0f, größter Wert %d, spätestens in Symbol %d' % (sum(x[0] for x in an) / len(an), max(x[1] for x in an), max(x[2] for x in an))) if an else ''))
