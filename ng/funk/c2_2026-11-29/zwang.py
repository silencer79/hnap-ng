#!/usr/bin/env python3
# zwang.py EMPFAENGER.txt KOPF RICHTUNG : Durchsatz am Empfänger je Phase (Zwang ein = eine Stufe trägt ≥ 80 % der Blöcke einer Sekunde)
# KOPF "[UE] NG" mit RICHTUNG dl (Felder "DL gut/falsch/verloren je Stufe", "Rahmen DL→TAP") oder "[BS] NG" mit ul
import re, sys
z = [l for l in open(sys.argv[1], errors='replace') if l.startswith(sys.argv[2])]
dl = sys.argv[3] == 'dl'
kopf = 'DL gut/falsch/verloren je Stufe' if dl else 'UL gut/falsch/verloren je Stufe'
rm = r'Rahmen DL→TAP \+(\d+)' if dl else r'Rahmen UL→Netz \+(\d+)'
ph = []
for l in z:
    m = re.search(kopf + r' ([^;(]*)', l)
    st = {}
    if m:
        for s, a, b, c in re.findall(r'(\d+):(\d+)/(\d+)/(\d+)', m.group(1)): st[int(s)] = (int(a), int(b))
    n = sum(a + b for a, b in st.values())
    if n < 30: continue
    top = max(st, key=lambda s: sum(st[s]))
    zw = sum(st[top]) >= 0.8 * n
    r = re.search(rm, l); r = int(r.group(1)) if r else 0
    if not ph or ph[-1][0] != zw: ph.append([zw, 0, 0, 0, 0, {}])
    p = ph[-1]; p[1] += 1; p[2] += r; p[3] += sum(a for a, b in st.values()); p[4] += sum(b for a, b in st.values())
    for s, (a, b) in st.items():
        x = p[5].setdefault(s, [0, 0]); x[0] += a; x[1] += b
for zw, sek, r, gut, falsch, st in ph:
    print('Phase %s, %2d s: Rahmen am Empfänger %5d = %4.0f kbit/s; Blocksendungen richtig/falsch %d/%d (%.1f %% falsch); Stufen %s' % (
        'Zwang ein' if zw else 'Planer   ', sek, r, r * 1200 * 8 / 1000.0 / sek, gut, falsch, 100.0 * falsch / max(1, gut + falsch),
        ' '.join('%d:%d/%d' % (s, st[s][0], st[s][1]) for s in sorted(st))))
