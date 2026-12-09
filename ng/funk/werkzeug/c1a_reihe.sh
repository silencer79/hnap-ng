#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c1a_reihe.sh T1 T2 ... : je TX1-Dämpfung der BS (dB, höchstens -10) 43 s messen, die letzten 40 s auswerten
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c1a_2026-11-28
for T in "$@"; do
  case "$T" in -1[0-9]|-1[0-9].*|-[2-8][0-9]|-[2-8][0-9].*) ;; *) echo "abgewiesen: $T"; continue;; esac
  $S/b.sh ${HNAP_BS:-192.168.2.156} "echo $T > /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain; cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain" | tr '\n' ' '
  sleep 43
  N=b_t${T#-}; $S/c1a_log.sh ue 40 > $F/${N}_ue.txt; $S/c1a_log.sh bs 40 > $F/${N}_bs.txt
  echo "== TX1 $T dB ($(date +%T))"; python3 $F/aus.py $F/${N}_ue.txt $F/${N}_bs.txt | grep -v 'CNT_VERLOREN\|^BS\|^UE\|NG_KTX\|Muster falsch'
done
