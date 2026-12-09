#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4g_folge.sh NAME D : RX-LO des UE um D Hz verstellen, 4 s warten, NG_KTX und NG_KTX_ST 400-mal lesen, zurückstellen;
# Ausgabe: Folge der Kontextwerte je Wechsel (ein Wert je Auftrag, der den Kontext schreibt) in Hz.
S=$HNAP_ROOT/ng/funk/werkzeug; UE=${HNAP_UE:-192.168.2.36}
L=/sys/bus/iio/devices/iio:device1/out_altvoltage0_RX_LO_frequency
$S/b.sh $UE "B=\$(cat $L); echo \$((B + $2)) > $L; sleep 4; cd /root/hnap_ng; i=0; while [ \$i -lt 400 ]; do ./hnapctl -d mem rd NG_KTX; i=\$((i+1)); done > /tmp/ktx.txt; echo \$B > $L; cat /tmp/ktx.txt" | python3 -c "
import sys
v = []
for h in sys.stdin:
    h = h.strip()
    if not h: continue
    x = int(h, 16); x -= (1 << 32) if x & 0x80000000 else 0
    v.append(round(x * 256000.0 / 4294967296.0))
u = [[v[0], 1]]
for b in v[1:]:
    if b != u[-1][0]: u.append([b, 1])
    else: u[-1][1] += 1
print('$1 (RX-LO %+d Hz): %d Lesungen, %d Wechsel; Mittel %.0f; Folge Wert(Lesungen): ' % ($2, len(v), len(u), sum(v) / len(v)) + ' '.join('%d(%d)' % (a, n) for a, n in u[:44]))"
