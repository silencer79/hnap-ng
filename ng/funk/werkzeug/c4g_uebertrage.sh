#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4g_uebertrage.sh BOARD : ARM-Programme des Stands C4g (Frequenzregel der BS) auf ein Board bringen; der Bitstrom C4b bleibt.
# Erst .neu, Prüfsumme vergleichen, Stand C4f einmalig als .c4f sichern, dann umbenennen.
S=$HNAP_ROOT/ng/funk/werkzeug
A=$HNAP_ROOT/ng/stand/c4g_sw
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
( cd $A && sha256sum $L ) > $S/c4g_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c4g_soll.txt) for f in $L; do [ -e \$f.c4f ] || cp -p \$f \$f.c4f; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; sync; ls /root/hnap_ng | wc -l; df -h / | tail -1"
