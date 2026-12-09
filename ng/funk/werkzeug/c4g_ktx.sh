#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4g_ktx.sh NAME D1 D2 ... : je D (Hz) den RX-LO des UE um D neben den Ausgangswert stellen, 4 s warten, NG_KTX 200-mal
# lesen (rund 1 s) und mitteln; danach zurück. Ausgabe: Anzeige, Änderung gegen D = 0 (erster Wert muss 0 sein), Verhältnis.
S=$HNAP_ROOT/ng/funk/werkzeug; UE=${HNAP_UE:-192.168.2.36}
L=/sys/bus/iio/devices/iio:device1/out_altvoltage0_RX_LO_frequency
N=$1; shift; printf '%s:' "$N"; B0=
for D in "$@"; do
  M=$($S/b.sh $UE "B=\$(cat $L); echo \$((B + $D)) > $L; sleep 4; cd /root/hnap_ng; i=0; while [ \$i -lt 200 ]; do ./hnapctl -d mem rd NG_KTX; i=\$((i+1)); done > /tmp/ktx.txt; echo \$B > $L; cat /tmp/ktx.txt" | python3 -c "
import sys
v = []
for h in sys.stdin:
    h = h.strip()
    if not h: continue
    x = int(h, 16); x -= (1 << 32) if x & 0x80000000 else 0
    v.append(x * 256000.0 / 4294967296.0)
print('%.1f' % (sum(v) / max(1, len(v))))")
  if [ -z "$B0" ]; then B0=$M; printf ' ohne %s Hz;' "$M"; else python3 -c "print(' %+d Hz -> %+.0f (Verhältnis %.2f);' % ($D, $M - $B0, ($M - $B0) / -$D), end='')"; fi
  sleep 2
done; echo
