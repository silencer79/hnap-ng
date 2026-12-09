#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c0_stufe.sh bsneu|bsbleibt : optional hnap_pl der BS ohne Hochlauf neu starten, dann UE ganz neu hochfahren mit -m 14 -u 14;
# 25 s nach dem UE-Start Zustand beider Seiten und Ping ausgeben.
S=$HNAP_ROOT/ng/funk/werkzeug
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
echo "=== $1 $(date +%T)"
if [ "$1" = bsneu ]; then
  $S/b.sh $BS "systemctl stop hnap-ng-pl; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_pl -r bs -d mem --no-rf-enable -g 22 -t -10 && sleep 5; ip addr add 10.123.0.1/24 dev tap0 && ip link set tap0 up; systemctl is-active hnap-ng-pl"
fi
$S/b.sh $UE "pkill iperf3; systemctl stop hnap-ng-pl; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start -r ue -b hnap_ng_m2.bit.bin -g 40 -t -10 > /tmp/ng_up.log 2>&1 || exit 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_pl -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct --ta-korr 0 -m 14 -u 14 && sleep 6; ip addr add 10.123.0.2/24 dev tap0 && ip link set tap0 up; sleep 19; journalctl -u hnap-ng-pl --no-pager -o cat --since -27s | grep -c 'RACH\|rach' | sed 's/^/UE rach-Zeilen /'; journalctl -u hnap-ng-pl --no-pager -o cat --since -27s | grep 'zurück auf\|switching\|NG:' | cut -c1-150 | tail -6; /root/hnap_ng/hnapctl -d mem status | tail -1 | cut -c1-80; ping -c 5 -i 0.2 -W 1 10.123.0.1 2>/dev/null | tail -2 | head -1"
$S/b.sh $BS "journalctl -u hnap-ng-pl --no-pager -o cat --since -29s | grep -c 'RA: ' | sed 's/^/BS RA-Zeilen /'; journalctl -u hnap-ng-pl --no-pager -o cat --since -29s | grep -c 'ctrl ack for ul' | sed 's/^/BS ul-Quittungen /'; journalctl -u hnap-ng-pl --no-pager -o cat --since -29s | grep 'NG:' | cut -c1-140 | tail -2; /root/hnap_ng/hnapctl -d mem status | tail -1 | cut -c1-100"
