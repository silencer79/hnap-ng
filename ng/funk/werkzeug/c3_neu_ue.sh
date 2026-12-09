#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c3_neu_ue.sh PRAEFIX N [UE-ARGS...] : MAC läuft an der BS; das UE-Programm N-mal neu starten, je Start die Zeit bis
# "angemeldet" und den Zeitvorhalt zeigen; am Ende Mitschriften PRAEFIX_{ue,bs}.txt und die Zeitlage an der BS
S=$HNAP_ROOT/ng/funk/werkzeug
F=${FDIR:-$HNAP_ROOT/ng/funk/c3_2026-11-29}
UE=${HNAP_UE:-192.168.2.36}; P=$1; N=$2; shift; shift
T0=$(date +%s)
for k in $(seq 1 $N); do
  $S/b.sh $UE "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; a=\$(date +%s.%N); systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t ${UET:--25} --lo-correct $*; sleep ${WARTE:-9}; ip addr add 10.123.0.2/24 dev tap0 2>/dev/null; ip link set tap0 up; journalctl -u hnap-ng-pl --no-pager -o short-unix --since -\$(( ${WARTE:-9} + 1 ))s | grep -a 'angemeldet:' | tail -1 | awk -v a=\$a '{printf \"%.2f s bis angemeldet; \", \$1 - a; sub(/^.*angemeldet:/, \"\"); print}' | cut -c1-170; journalctl -u hnap-ng-pl --no-pager -o cat --since -\$(( ${WARTE:-9} + 1 ))s | grep -a -c 'angemeldet:' | sed 's/^/   Anmeldungen in diesem Start: /'"
done
D=$(( $(date +%s) - T0 + 2 ))
$S/c2_log.sh ue $D > $F/${P}_ue.txt; $S/c2_log.sh bs $D > $F/${P}_bs.txt
echo "== BS: Anfragen je Sekunde mit Eingang (rach_timing, Referenz)"
grep -a "\[BS\] C3 [0-9]* s" $F/${P}_bs.txt | grep -v "Anfragen Typ 12 +0 " | grep -o "Anfragen Typ 12 +[0-9]* ([^)]*), rach_timing [^,]*, Referenz SNR [^,]*, Ablage [^,]*, tau [^;]*" | cut -c1-230
echo "== BS: Zeitlage des UL je Sekunde (TA und tau)"
grep -a "\[BS\] NG [0-9]* s" $F/${P}_bs.txt | grep -o "TA [0-9-]*/8\]\|tau [-+0-9.]*/8 ([^)]*)" | paste -sd' ' | fold -w 230
