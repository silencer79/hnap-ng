#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4e_pegel.sh NAME SEK T1 T2 ... : Betrieb mit MAC läuft und ist angemeldet (c2_pl.sh mit -10); je TX1-Dämpfung der BS
# (dB, höchstens -10) im laufenden Betrieb c4_verkehr.sh NAME_t<T> SEK; am Ende BS wieder -10. Mitschriften in FDIR.
# UET=<dB> (höchstens -10) stellt vorher auch TX1 des UE im laufenden Betrieb, am Ende wieder -10.
S=$HNAP_ROOT/ng/funk/werkzeug
G=/sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain
N=$1; T=$2; shift 2
if [ -n "$UET" ]; then
  case "$UET" in -1[0-9]|-[2-8][0-9]) $S/b.sh ${HNAP_UE:-192.168.2.36} "echo $UET > $G; echo UE TX1 \$(cat $G)";; *) echo "UET abgewiesen: $UET"; exit 1;; esac
fi
for D in "$@"; do
  case "$D" in -2[5-9]|-[3-8][0-9]) ;; *) echo "abgewiesen (BS höchstens -25 dB): $D"; continue;; esac
  for Z in 30 40 50; do [ "${D#-}" -gt $Z ] && { $S/b.sh ${HNAP_BS:-192.168.2.156} "echo -$Z > $G"; sleep 5; }; done
  echo "=== BS TX1 $($S/b.sh ${HNAP_BS:-192.168.2.156} "echo $D > $G; cat $G")"
  sleep 5
  $S/c4_verkehr.sh ${N}_t${D#-} $T | grep -a -v '^BS: Sekunde\|^[0-9]*:[0-9]*|'
done
# Ausgangswerte am Ende: BST0/UET0 (Vorgabe BS -25: große PA an der BS, nie darüber; UE -25 mit Verstärker)
$S/b.sh ${HNAP_BS:-192.168.2.156} "echo ${BST0:--25} > $G; echo BS TX1 \$(cat $G)"
[ -n "$UET" ] && $S/b.sh ${HNAP_UE:-192.168.2.36} "echo ${UET0:--25} > $G; echo UE TX1 \$(cat $G)"
exit 0
