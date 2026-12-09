#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# bs_stufe.sh STUFE : Board 1 neu hochlaufen lassen (NG-Bitstrom) und das Prüfmuster in STUFE starten, TX1 -10 dB
S=$HNAP_ROOT/ng/funk/werkzeug
B=${HNAP_BS:-192.168.2.156}
$S/b.sh $B "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start -r bs -b hnap_ng_m1.bit.bin -g 22 -t -10 --vcxo 141 > /tmp/ng_up.log 2>&1; rc=\$?; grep 'ABBRUCH\|Hochlauf fertig' /tmp/ng_up.log | cut -c1-200; [ \$rc = 0 ] || exit 1; systemd-run --quiet --unit=hnap-ng-pl --description='HNAP-NG M1 Pruefmuster' /root/hnap_ng/hnap_pl -r bs -d mem --no-rf-enable -g 22 -t -10 --ng-muster $1; sleep 8; systemctl is-active hnap-ng-pl; printf 'CNT_LATE '; /root/hnap_ng/hnapctl -d mem rd CNT_LATE; printf 'CNT_COMMIT_DROP '; /root/hnap_ng/hnapctl -d mem rd CNT_COMMIT_DROP"
