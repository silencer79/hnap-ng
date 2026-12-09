#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4n_uebertrage.sh BOARD : ARM-Programme des Stands C4n (C4m und Suche der Empfangsverstärkung des UE ohne Synchronisation; BS und UE brauchen
# beide C4m, weil die Anmeldeantwort die Dämpfung jetzt mit 7 bit trägt) auf ein Board bringen; der Bitstrom C4b bleibt. Erst
# .neu, Prüfsumme vergleichen, dann umbenennen. Rückweg ist Stand C4m (.c4m); ist er noch nicht gesichert, wird der vorhandene
# Stand als .c4m gesichert.
S=$HNAP_ROOT/ng/funk/werkzeug
A=$HNAP_ROOT/ng/stand/c4n_sw
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
( cd $A && sha256sum $L ) > $S/c4n_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c4n_soll.txt) for f in $L; do [ -e \$f.c4m ] || cp -p \$f \$f.c4m; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; sync; ls /root/hnap_ng | wc -l; df -h / | tail -1"
