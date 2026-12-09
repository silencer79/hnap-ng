#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# zug.sh NAME STUFE ANZAHL : ANZAHL Rohaufnahmen von Board 2 holen (Pause 0,15 s) und offline dekodieren
S=$HNAP_ROOT/ng/funk/werkzeug
B=${HNAP_UE:-192.168.2.36}; N=$1; ST=$2; A=${3:-30}
$S/b.sh $B "cd /tmp && rm -f z.txt z.txt.gz; n=0; k=0; while [ \$k -lt $A ]; do k=\$((k+1)); sleep 0.15; /root/hnap_ng/iqcap -d mem -t 0 -n 8192 c.txt && { cat c.txt >> z.txt; n=\$((n+1)); }; done; echo aufnahmen \$n; gzip -f z.txt" || exit 1
$S/b.sh -g $B /tmp/z.txt.gz $S/m1_funk/$N.txt.gz || exit 1
cd $HNAP_ROOT && python3 ng/sim/m1_auswertung.py --stufe $ST --tsv $S/m1_funk/$N.tsv $S/m1_funk/$N.txt.gz > $S/m1_funk/$N.aus; echo "rc=$?"
grep -c FALSCH $S/m1_funk/$N.aus; grep FALSCH $S/m1_funk/$N.aus | head -8; tail -2 $S/m1_funk/$N.aus
