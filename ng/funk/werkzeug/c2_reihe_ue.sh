#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c2_reihe_ue.sh PRAEFIX SEKUNDEN T1 T2 ... : je TX1-Dämpfung des UE (dB, höchstens -10) 6 s warten (Rauschbezug),
# dann SEKUNDEN messen und auswerten; Mitschriften PRAEFIX_t<T>_{ue,bs}.txt
S=$HNAP_ROOT/ng/funk/werkzeug
P=$1; D=$2; shift; shift
for T in "$@"; do
  case "$T" in -1[0-9]|-1[0-9].*|-[2-8][0-9]|-[2-8][0-9].*) ;; *) echo "abgewiesen: $T"; continue;; esac
  $S/b.sh ${HNAP_UE:-192.168.2.36} "echo $T > /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain; cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain" | tr '\n' ' '
  sleep $((D + 6))
  echo "=== UE TX1 $T dB"
  $S/c2_mess.sh ${P}_t${T#-} $D | grep -v '^Zeilen'
done
