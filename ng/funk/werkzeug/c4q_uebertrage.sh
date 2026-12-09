#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4q_uebertrage.sh BOARD : Bitstrom und ARM-Programme des Stands C4q (Spitzenbegrenzung im Sender, ng_spitze) auf ein
# Board bringen. Der Bitstrom kommt als neue Datei hnap_ng_c4q.bit.bin dazu, hnap_ng_c4b.bit.bin bleibt als Rückweg
# liegen. Programme: erst .neu, Prüfsumme vergleichen, Stand C4p einmalig als .c4p sichern, dann umbenennen.
# Das Skript startet und stoppt nichts; welcher Bitstrom geladen wird, steht in /etc/hnap_ng/hnap.conf (BITSTROM) bzw.
# in der Vorgabe von hnap_modus.sh.
S=$HNAP_ROOT/ng/funk/werkzeug
P=$HNAP_ROOT
A=$P/ng/stand/c4q_sw
BIT=$P/ng/stand/c4q_bau/hnap_libresdr.bit.bin
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
[ -n "$B" ] && [ -f "$BIT" ] || { echo "Aufruf: c4q_uebertrage.sh BOARD (Bitstrom $BIT muss da sein)"; exit 2; }
$S/b.sh -c $B $BIT /lib/firmware/hnap_ng_c4q.bit.bin.neu || exit 1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
SOLL_BIT=$(sha256sum $BIT | cut -d' ' -f1)
( cd $A && sha256sum $L ) > $S/c4q_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; echo '$SOLL_BIT  /lib/firmware/hnap_ng_c4q.bit.bin.neu' | sha256sum -c -; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c4q_soll.txt) for f in $L; do [ -e \$f.c4p ] || cp -p \$f \$f.c4p; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; mv /lib/firmware/hnap_ng_c4q.bit.bin.neu /lib/firmware/hnap_ng_c4q.bit.bin; sync; ls /root/hnap_ng | tr '\n' ' '; ls -la /lib/firmware/hnap_ng_c4q.bit.bin /lib/firmware/hnap_ng_c4b.bit.bin; df -h / | tail -1"
