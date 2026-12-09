#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4e_uebertrage.sh BOARD : ARM-Programme des Stands C4e (Sprungregel der BS, Vorgabe der Schalter) auf ein Board bringen; der Bitstrom C4b bleibt.
# Erst .neu, Prüfsumme vergleichen, Stand C4d einmalig als .c4d sichern, dann umbenennen.
S=$HNAP_ROOT/ng/funk/werkzeug
A=$HNAP_ROOT/ng/stand/c4e_sw
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
( cd $A && sha256sum $L ) > $S/c4e_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c4e_soll.txt) for f in $L; do [ -e \$f.c4d ] || cp -p \$f \$f.c4d; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; sync; ls /root/hnap_ng | wc -l; df -h / | tail -1"
