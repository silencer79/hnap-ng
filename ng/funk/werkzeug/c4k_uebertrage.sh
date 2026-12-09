#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4k_uebertrage.sh BOARD : ARM-Programme des Stands C4k (Stellbereich der Leistungsregelung 60 dB) auf ein Board bringen; der
# Bitstrom C4b bleibt. Erst .neu, Prüfsumme vergleichen, dann umbenennen. Rückweg bleibt Stand C4i (.c4i); ist er noch nicht
# gesichert, wird der vorhandene Stand als .c4i gesichert. (Ein Zwischenstand C4j mit langsamerer Regel wurde verworfen.)
S=$HNAP_ROOT/ng/funk/werkzeug
A=$HNAP_ROOT/ng/stand/c4k_sw
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
( cd $A && sha256sum $L ) > $S/c4k_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c4k_soll.txt) for f in $L; do [ -e \$f.c4i ] || cp -p \$f \$f.c4i; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; sync; ls /root/hnap_ng | wc -l; df -h / | tail -1"
