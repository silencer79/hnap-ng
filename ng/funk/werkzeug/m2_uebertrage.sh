#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# m2_uebertrage.sh BOARD : M2-Bitstrom und ARM-Programme auf ein Board bringen (erst .neu, Prüfsumme vergleichen, dann umbenennen)
S=$HNAP_ROOT/ng/funk/werkzeug
P=$HNAP_ROOT
B=$1
$S/b.sh -c $B $P/fpga_ng/tb/ap41/build/out/hnap_libresdr.bit.bin /lib/firmware/hnap_ng_m2.bit.bin.neu || exit 1
for f in hnap_pl hnapctl iqcap iqplay; do $S/b.sh -c $B $P/fpga_ng/sw/build/arm_static/$f /root/hnap_ng/$f.neu || exit 1; done
SOLL_BIT=$(sha256sum $P/fpga_ng/tb/ap41/build/out/hnap_libresdr.bit.bin | cut -d' ' -f1)
( cd $P/fpga_ng/sw/build/arm_static && sha256sum hnap_pl hnapctl iqcap iqplay ) > $S/m2_soll.txt
$S/b.sh $B "set -e; cd /root/hnap_ng; echo '$SOLL_BIT  /lib/firmware/hnap_ng_m2.bit.bin.neu' | sha256sum -c -; $(while read h f; do echo "echo '$h  $f.neu' | sha256sum -c -;"; done < $S/m2_soll.txt) for f in hnap_pl hnapctl iqcap; do [ -e \$f.m1 ] || cp -p \$f \$f.m1; done; for f in hnap_pl hnapctl iqcap iqplay; do chmod 755 \$f.neu; mv \$f.neu \$f; done; mv /lib/firmware/hnap_ng_m2.bit.bin.neu /lib/firmware/hnap_ng_m2.bit.bin; sync; ls -la /root/hnap_ng /lib/firmware/hnap_ng_m2.bit.bin; df -h / | tail -1"
