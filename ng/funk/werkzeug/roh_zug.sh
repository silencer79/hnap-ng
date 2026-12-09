#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# roh_zug.sh NAME [ANZAHL] : Rohaufnahmen am UE (Programm muss laufen), holen und Bandlage/Ablage ausgeben
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c1_2026-11-28
$S/b.sh ${HNAP_UE:-192.168.2.36} "cd /tmp && rm -f z.txt z.txt.gz; k=0; while [ \$k -lt ${2:-4} ]; do k=\$((k+1)); sleep 0.2; /root/hnap_ng/iqcap -d mem -t 0 -n 8192 c.txt && cat c.txt >> z.txt; done; gzip -f z.txt; cat /sys/bus/iio/devices/iio:device1/out_altvoltage0_RX_LO_frequency" | tr '\n' ' '
$S/b.sh -g ${HNAP_UE:-192.168.2.36} /tmp/z.txt.gz $F/$1.txt.gz && echo "$(date +%T)" && OMP_NUM_THREADS=1 python3 $S/roh.py $F/$1.txt.gz | cut -d: -f2- 
