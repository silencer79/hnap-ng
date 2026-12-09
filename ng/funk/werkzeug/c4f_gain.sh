#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4f_gain.sh ZUSTAND D1 D2 ... : UE läuft OHNE --lo-correct mit vorgestimmtem LO (angemeldet). Je D (Hz) den RX-LO des UE um D
# neben den Ausgangswert stellen, 5 s warten, die letzten 3 Sekundenwerte von NG_KTX und der SREF-Ablage mitteln; danach zurück.
# Ausgabe je D: Soll der Anzeige (-D), Anzeige, Verhältnis. ZUSTAND ist nur der Name in der Ausgabe.
S=$HNAP_ROOT/ng/funk/werkzeug; UE=${HNAP_UE:-192.168.2.36}
L=/sys/bus/iio/devices/iio:device1/out_altvoltage0_RX_LO_frequency
Z=$1; shift
B=$($S/b.sh $UE "cat $L")
lies() { $S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o cat --since -4s | grep -a '^\[UE\] NG ' | tail -3" | python3 -c "
import re, sys
k = []; a = []; s = []
for z in sys.stdin:
    m = re.search(r'NG_KTX n (\d+) ([-+\d.]+) Hz', z); r = re.search(r'SREF SNR ([-\d.]+) dB[^,]*, Ablage ([-+\d]+) Hz', z)
    if m: k.append(float(m.group(2)))
    if r: a.append(float(r.group(2))); s.append(float(r.group(1)))
print('%.0f %.0f %.1f' % (sum(k) / max(1, len(k)), sum(a) / max(1, len(a)), sum(s) / max(1, len(s))))"; }
sleep 3; read k0 a0 s0 <<< "$(lies)"
echo "$Z: RX-LO $B, Anzeige ohne Verstimmung KTX $k0 Hz, SREF-Ablage $a0 Hz, SREF $s0 dB"
for D in "$@"; do
  $S/b.sh $UE "echo $((B + D)) > $L"; sleep 5
  read k a s <<< "$(lies)"
  python3 -c "print('  RX-LO %+5d Hz: KTX %+6.0f (Änderung %+6.0f, Verhältnis %.2f) | SREF-Ablage %+6.0f (Verhältnis %.2f) | SREF %.1f dB' % ($D, $k, $k - $k0, ($k - $k0) / -$D, $a, ($a - $a0) / -$D, $s))"
  $S/b.sh $UE "echo $B > $L"; sleep 3
done
