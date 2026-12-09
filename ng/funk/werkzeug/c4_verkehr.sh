#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4_verkehr.sh NAME [SEK] [nurlog] : Ping 50, iperf3 UDP 800k UL und DL je SEK s, Journale sichern, auswerten
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:-$HNAP_ROOT/ng/funk/c4_2026-11-29}
N=$1; T=${2:-20}; BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; mkdir -p $F
if [ "$3" != nurlog ]; then
  echo "Ping: $($S/b.sh $UE "ping -c 50 -i 0.1 -W 1 10.123.0.1 | tail -2 | tr '\n' ' '")"
  echo "UL: $($S/b.sh $UE "iperf3 -c 10.123.0.1 -u -b 800k -t $T -l 1200 2>&1 | grep receiver")"
  echo "DL: $($S/b.sh $BS "iperf3 -c 10.123.0.2 -u -b 800k -t $T -l 1200 2>&1 | grep receiver")"
  W=$((2 * T + 12))
else W=$T; fi
$S/c2_log.sh ue $W > $F/${N}_ue.txt; $S/c2_log.sh bs $W > $F/${N}_bs.txt
python3 $S/c4_aus.py $F/${N}_ue.txt $F/${N}_bs.txt
