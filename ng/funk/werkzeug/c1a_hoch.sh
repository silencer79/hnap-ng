#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# m2_hoch.sh bs|ue : TETRA anhalten (nur stop), NG-Einheit beenden, Hochlauf mit dem C1a-Bitstrom, TX1 -10 dB
S=$HNAP_ROOT/ng/funk/werkzeug
if [ "$1" = bs ]; then B=${HNAP_BS:-192.168.2.156}; A="-r bs -b hnap_ng_c1a.bit.bin -g 22 -t -10 --vcxo 141"; else B=${HNAP_UE:-192.168.2.36}; A="-r ue -b hnap_ng_c1a.bit.bin -g 40 -t -10"; fi
$S/b.sh $B "systemctl stop tetra-web 2>/dev/null; systemctl stop tetra-bsd tetra-telefon tetra-hochlauf 2>/dev/null; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemctl is-active tetra-web tetra-bsd tetra-telefon tetra-hochlauf | tr '\n' ' '; echo; fuser /dev/mem 2>&1 | head -2; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start $A > /tmp/ng_up.log 2>&1; rc=\$?; grep 'ABBRUCH\|Hochlauf fertig\|H9\|gesund' /tmp/ng_up.log | cut -c1-220; echo rc=\$rc; printf 'VERSION '; /root/hnap_ng/hnapctl -d mem rd VERSION; printf 'FEATURES '; /root/hnap_ng/hnapctl -d mem rd FEATURES; dmesg | grep -i 'ad9361\|tune\|cf_axi' | tail -6"
