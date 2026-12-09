#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4i_ab_gain.sh RUNDEN SEK BST G1 G2 ... : Wechselversuch RX-Gain der BS. Betrieb läuft mit --rx-agc 0 (fester Gain).
# BS-TX1 auf BST dB (höchstens -10, in 10-dB-Schritten), dann RUNDEN-mal je Gain G: von Hand stellen, 10 s für die
# Leistungsregelung, SEK s UL-Last (iperf3 UDP 800k), UL gut/falsch/verloren und UL-SNR dieser Sekunden an der BS zählen.
# Am Ende Gain 22 und BS-TX1 -10.
S=$HNAP_ROOT/ng/funk/werkzeug; BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
T=/sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain; G=/sys/bus/iio/devices/iio:device1/in_voltage0_hardwaregain
R=$1; SEK=$2; D=$3; shift 3
case "$D" in -2[5-9]|-[3-8][0-9]) ;; *) echo "BST abgewiesen (BS höchstens -25 dB): $D"; exit 1;; esac
for Z in 20 30 40 50; do [ "${D#-}" -gt $Z ] && { $S/b.sh $BS "echo -$Z > $T"; sleep 4; }; done
echo "=== BS TX1 $($S/b.sh $BS "echo $D > $T; cat $T")"; sleep 5
r=0
while [ $r -lt $R ]; do r=$((r+1))
  for g in "$@"; do
    $S/b.sh $BS "echo $g > $G" ; sleep 10
    $S/b.sh $UE "iperf3 -c 10.123.0.1 -u -b 800k -t $SEK -l 1200 >/dev/null 2>&1"
    printf "Runde %d Gain %s: " $r $g
    $S/b.sh $BS "journalctl -u hnap-ng-pl --no-pager -o cat --since -$((SEK - 2))s | grep -a 'BS\] NG ' | grep -ao 'UL gut/falsch/verloren je Stufe [^(]*\|UL SNR [-0-9.]* dB'" | awk '
      /UL gut/ { for (i = 5; i <= NF; i++) { split($i, a, ":"); split(a[2], b, "/"); gut += b[1]; falsch += b[2]; verl += b[3] } }
      /UL SNR/ { snr += $3; n++ }
      END { printf "UL gut %d falsch %d verloren %d (%.3f %%), UL-SNR %.1f dB, %d s\n", gut, falsch, verl, 100 * falsch / (gut + falsch + verl + 1e-9), snr / (n + 1e-9), n }'
    $S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o cat --since -3s | grep -a 'UE\] C4 ' | tail -1 | grep -ao 'NG_PEGEL soll [0-9]* ist [0-9]* (0,25 dB), grob [0-9]* dB'; journalctl -u hnap-ng-pl --no-pager -o cat --since -3s | grep -a 'UE\] NG ' | tail -1 | grep -ao 'SREF SNR [-0-9.]* dB'" | tr '\n' ' '; echo
  done
done
$S/b.sh $BS "echo 22 > $G; echo ${BST0:--25} > $T; echo BS Gain \$(cat $G) TX1 \$(cat $T)"
exit 0
