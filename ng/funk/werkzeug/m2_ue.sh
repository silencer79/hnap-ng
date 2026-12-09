#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# m2_ue.sh TAKORR [STUFE_DL STUFE_UL] : Endgerät ganz neu hochfahren (ohne Hochlauf bleibt der Empfang nach einem Neustart der
# Software stehen), auf Anmeldung warten, TAP-Adresse und iperf3-Server neu setzen
S=$HNAP_ROOT/ng/funk/werkzeug
UE=${HNAP_UE:-192.168.2.36}; TK=$1; A=""
[ -n "$2" ] && A="-m $2 -u $3"
$S/b.sh $UE "pkill iperf3; systemctl stop hnap-ng-pl; systemctl reset-failed hnap-ng-pl 2>/dev/null; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start -r ue -b hnap_ng_m2.bit.bin -g 40 -t -10 > /tmp/ng_up.log 2>&1; rc=\$?; grep 'ABBRUCH\|Hochlauf fertig' /tmp/ng_up.log | cut -c1-160; [ \$rc = 0 ] || exit 1; systemd-run --quiet --unit=hnap-ng-pl --description='HNAP-NG M2 Endgeraet' /root/hnap_ng/hnap_pl -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct --ta-korr $TK $A && sleep 6; ip addr add 10.123.0.2/24 dev tap0 && ip link set tap0 up; iperf3 -s -D -B 10.123.0.2; sleep 14; systemctl is-active hnap-ng-pl; journalctl -u hnap-ng-pl --no-pager -o cat --since -21s | grep -v 'received dataframe' | cut -c1-330 | tail -9; /root/hnap_ng/hnapctl -d mem status | tail -1" || exit 1
$S/b.sh ${HNAP_BS:-192.168.2.156} "journalctl -u hnap-ng-pl --no-pager -o cat --since -22s | grep 'RA:\|NG:\|mcs\|MCS\|Stufe' | cut -c1-330 | tail -6; /root/hnap_ng/hnapctl -d mem status | tail -1"
