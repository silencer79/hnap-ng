#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c2_mess.sh NAME SEKUNDEN [AB] : die letzten SEKUNDEN beider Journale nach ng/funk/c2_2026-11-29/NAME_{bs,ue}.txt, dann auswerten
# (AB = so viele Zeilen am Anfang verwerfen)
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c2_2026-11-29
$S/c2_log.sh ue $2 > $F/$1_ue.txt; $S/c2_log.sh bs $2 > $F/$1_bs.txt
echo "== $1 ($(date +%T), $2 s)"; python3 $F/aus.py $F/$1_ue.txt $F/$1_bs.txt --ab ${3:-0}
