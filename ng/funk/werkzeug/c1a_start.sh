#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c1a_start.sh bs|ue ARGS... : hnap_ng (Musterbetrieb) als Einheit hnap-ng-pl starten (vorher stoppen)
S=$HNAP_ROOT/ng/funk/werkzeug
R=$1; shift
if [ "$R" = bs ]; then B=${HNAP_BS:-192.168.2.156}; A="-r bs -d mem --no-rf-enable -g 22"; else B=${HNAP_UE:-192.168.2.36}; A="-r ue -d mem --no-rf-enable -g 40 --lo-correct"; fi
$S/b.sh $B "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng $A $* && sleep 2; systemctl is-active hnap-ng-pl"
