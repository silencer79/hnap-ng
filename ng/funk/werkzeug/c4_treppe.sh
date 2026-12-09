#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4_treppe.sh ta8|pegel WERT... : Musterbetrieb beide, UE je Stufe neu mit --ta8 N bzw. --ta8 116 --pegel P; je Stufe eine Zeile
S=$HNAP_ROOT/ng/funk/werkzeug; F=$HNAP_ROOT/ng/funk/c4_2026-11-29
A=$1; shift
for W in "$@"; do
  if [ "$A" = ta8 ]; then O="--ta8 $W"; else O="--ta8 116 --pegel $W"; fi
  $S/c2_start.sh ue --muster beide --stufe 2 --zeile 3 $O > /dev/null; sleep 8
  Z=$($S/c2_log.sh bs 4 | grep -a '\[BS\] C1' | tail -1); U=$($S/c2_log.sh ue 4 | grep -a '\[UE\] C1' | tail -1)
  echo "$Z" >> $F/treppe_${A}_bs.txt; echo "$U" >> $F/treppe_${A}_ue.txt
  echo "$A $W: $(echo "$Z" | grep -ao 'UL Stufe:richtig/falsch/verloren [^;]*') | $(echo "$Z" | grep -ao 'SNR [^,]*') | $(echo "$Z" | grep -ao 'tau [^;]*') | UE $(echo "$U" | grep -ao 'CNT_TX_SAT [0-9]* CNT_AFIFO_ERR [0-9]*')"
done
