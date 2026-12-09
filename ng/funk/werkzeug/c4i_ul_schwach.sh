#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4i_ul_schwach.sh NAME SEK FALL1 FALL2 ... : schwacher UL. Je FALL = UET[:fest] beide Seiten neu starten (c2_pl.sh mit dem
# Stand unter dem normalen Namen); UET ist die Sendeleistungsgrenze des UE in dB (höchstens -10) – darüber regelt die BS das
# UE nicht hinauf, das UL-SNR fällt unter das Soll. ":fest" = BS mit --rx-agc 0 (fester RX-Gain 22 wie bis C4h), sonst
# geregelt (C4i). Danach c4_verkehr.sh NAME_u<UET>[f] SEK. Mitschriften in FDIR. Ohne Anmeldung wird der Fall übersprungen.
S=$HNAP_ROOT/ng/funk/werkzeug
N=$1; T=$2; shift 2
for F in "$@"; do
  U=${F%%:*}; A="--fein --ul-snr-soll 26"; K=""; W=geregelt
  case "$F" in *:fest) A="$A --rx-agc 0"; K=f; W="fest 22 dB";; esac
  echo "=== UE TX-Grenze $U dB, RX-Gain der BS $W"
  P=$(UET=$U BSARGS="$A" $S/c2_pl.sh hnap_ng_mac --fein 2>&1 | tail -1 | cut -c1-120)
  echo "Start: $P"
  case "$P" in *" 0 received"*|*received*) ;; *) echo "kein Ping-Ergebnis, übersprungen"; continue;; esac
  case "$P" in *" 0 received"*) echo "nicht angemeldet, übersprungen"; continue;; esac
  sleep 20
  $S/c4_verkehr.sh ${N}_u${U#-}$K $T | grep -a -v '^BS: Sekunde\|^[0-9]*:[0-9]*|'
  echo "BS: $($S/b.sh ${HNAP_BS:-192.168.2.156} "journalctl -u hnap-ng-pl --no-pager -o cat --since -3s | grep -a 'BS\] C4 ' | tail -1 | grep -ao 'RX-Gain.*' | cut -c1-120; cat /sys/bus/iio/devices/iio:device1/in_voltage0_hardwaregain")"
  echo "UE TX1: $($S/b.sh ${HNAP_UE:-192.168.2.36} "cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain")"
done
exit 0
