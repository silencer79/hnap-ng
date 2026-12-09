#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4f_start.sh NAME T [neu|alt] [UE-ARGS...] : BS läuft (c2_pl.sh). BS-TX1 im Betrieb auf T dB (höchstens -10), dann das
# UE-Programm neu starten – mit "neu" vorher Bitstrom und Funk des UE neu laden (LO auf Nennwert, c4b_hoch.sh ue), mit "alt"
# bleibt der Funk, wie ihn der letzte Lauf verlassen hat. WARTE s (Vorgabe 14) später: Mitschrift FDIR/NAME_ue.txt und eine
# knappe Auswertung (c4f_aus.py). BS-TX1 bleibt auf T.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:?}; BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
G=/sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain
N=$1; T=$2; A=${3:-alt}; shift 3
case "$T" in -1[0-9]|-[2-8][0-9]) ;; *) echo "abgewiesen: $T"; exit 1;; esac
$S/b.sh $UE "systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; true"
[ "$A" = neu ] && $S/c4b_hoch.sh ue > /dev/null 2>&1
$S/b.sh $BS "echo $T > $G" ; sleep 2
$S/b.sh $UE "systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/${PROG:-hnap_ng_mac} -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct --fein $*; sleep ${WARTE:-14}; journalctl -u hnap-ng-pl --no-pager -o cat --since -$(( ${WARTE:-14} + 1 ))s" > $F/${N}_ue.txt
printf '%-10s BS %s %s: ' $N $T $A; python3 $S/c4f_aus.py $F/${N}_ue.txt
