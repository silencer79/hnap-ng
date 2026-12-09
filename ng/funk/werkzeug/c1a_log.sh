#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c1a_log.sh bs|ue SEKUNDEN [MUSTER] : Journal der letzten SEKUNDEN der Einheit hnap-ng-pl
S=$HNAP_ROOT/ng/funk/werkzeug
if [ "$1" = bs ]; then B=${HNAP_BS:-192.168.2.156}; else B=${HNAP_UE:-192.168.2.36}; fi
$S/b.sh $B "journalctl -u hnap-ng-pl --no-pager -o cat --since -${2}s" | grep -a "${3:-.}"
