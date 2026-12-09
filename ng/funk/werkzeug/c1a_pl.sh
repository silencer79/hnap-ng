#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c1a_pl.sh PROGRAMM [UE-ARGS...] : beide Seiten mit PROGRAMM (hnap_pl.c1a | hnap_ng_mac) neu starten (Bitstrom bleibt), TAP, iperf3-Server
S=$HNAP_ROOT/ng/funk/werkzeug
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; P=$1; shift
$S/b.sh $BS "pkill iperf3; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/$P -r bs -d mem --no-rf-enable -g 22 -t -10 $BSARGS && sleep 5; ip addr add 10.123.0.1/24 dev tap0; ip link set tap0 up; iperf3 -s -D -B 10.123.0.1; systemctl is-active hnap-ng-pl"
$S/b.sh $UE "pkill iperf3; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/$P -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct $* && sleep 6; ip addr add 10.123.0.2/24 dev tap0; ip link set tap0 up; iperf3 -s -D -B 10.123.0.2; sleep 12; systemctl is-active hnap-ng-pl; ping -c 5 -i 0.2 -W 1 10.123.0.1 2>/dev/null | tail -2 | head -1"
