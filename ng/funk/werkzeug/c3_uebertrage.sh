#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c3_uebertrage.sh BOARD : C3-Bitstrom und ARM-Programme auf ein Board bringen (erst .neu, Prüfsumme vergleichen,
# Stand C2 einmalig als .c2 sichern, dann umbenennen)
S=$HNAP_ROOT/ng/funk/werkzeug
P=$HNAP_ROOT
A=$P/fpga_ng/sw/build/arm_static_c3
BIT=$P/ng/stand/c3_bau/hnap_libresdr.bit.bin
L="hnap_ng hnap_ng_mac hnapctl iqcap iqplay"
B=$1
$S/b.sh -c $B $BIT /lib/firmware/hnap_ng_c3.bit.bin.neu || exit 1
for f in $L; do $S/b.sh -c $B $A/$f /root/hnap_ng/$f.neu || exit 1; done
SOLL_BIT=$(sha256sum $BIT | cut -d' ' -f1)
( cd $A && sha256sum $L ) > $S/c3_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; echo '$SOLL_BIT  /lib/firmware/hnap_ng_c3.bit.bin.neu' | sha256sum -c -; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/c3_soll.txt) for f in $L; do [ -e \$f.c2 ] || cp -p \$f \$f.c2; done; for f in $L; do chmod 755 \$f.neu; mv \$f.neu \$f; done; mv /lib/firmware/hnap_ng_c3.bit.bin.neu /lib/firmware/hnap_ng_c3.bit.bin; sync; ls /root/hnap_ng | tr '\n' ' '; ls -la /lib/firmware/hnap_ng_c3.bit.bin; df -h / | tail -1"
