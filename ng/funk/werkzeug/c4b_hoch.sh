#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4b_hoch.sh bs|ue : TETRA anhalten (nur stop), NG-Einheit beenden, Hochlauf mit dem C4-Bitstrom, TX1 -10 dB
S=$HNAP_ROOT/ng/funk/werkzeug
# C4h: DL 439,7 MHz, UL 432,1 MHz (Ablage -7,6 MHz, passend zum Duplexfilter der BS). hnap_up.sh setzt die LOs und hat als
# Vorgabe noch UL 434,9 MHz – deshalb hier ausdrücklich; das Programm ab Stand C4h hat 432,1 MHz als Vorgabe.
F="--dl-lo ${DL_LO:-439700000} --ul-lo ${UL_LO:-432100000}"
# TX1=<dB> (höchstens -10): TX1-Dämpfung beim Hochlauf. Vorgabe -30, seit beide Boards einen Sendeverstärker haben, der bei
# -10 dB zusammenbricht; die Programme stellen danach ihre eigene Grenze (-t).
T=${TX1:--30}; case "$T" in -1[0-9]|-[2-8][0-9]) ;; *) echo "TX1 abgewiesen: $T"; exit 1;; esac
if [ "$1" = bs ]; then B=${HNAP_BS:-192.168.2.156}; A="-r bs -b hnap_ng_c4b.bit.bin -g 22 -t $T --vcxo 141 $F"; else B=${HNAP_UE:-192.168.2.36}; A="-r ue -b hnap_ng_c4b.bit.bin -g 40 -t $T $F"; fi
$S/b.sh $B "systemctl stop tetra-web 2>/dev/null; systemctl stop tetra-bsd tetra-telefon tetra-hochlauf 2>/dev/null; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemctl is-active tetra-web tetra-bsd tetra-telefon tetra-hochlauf | tr '\n' ' '; echo; fuser /dev/mem 2>&1 | head -2; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start $A > /tmp/ng_up.log 2>&1; rc=\$?; grep 'ABBRUCH\|Hochlauf fertig\|H9\|gesund' /tmp/ng_up.log | cut -c1-220; echo rc=\$rc; printf 'VERSION '; /root/hnap_ng/hnapctl -d mem rd VERSION; printf 'FEATURES '; /root/hnap_ng/hnapctl -d mem rd FEATURES; dmesg | grep -i 'ad9361\|tune\|cf_axi' | tail -6"
