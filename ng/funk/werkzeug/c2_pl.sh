#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c2_pl.sh PROGRAMM [UE-ARGS...] : beide Seiten mit PROGRAMM (hnap_pl.c1a | hnap_ng_mac) neu starten (Bitstrom bleibt), TAP, iperf3-Server
S=$HNAP_ROOT/ng/funk/werkzeug
# BST / UET = TX1-Dämpfung von BS / UE in dB (Vorgabe -10; nie über -10)
# 2026-12-01: am UE sitzt ein Sendeverstärker (rund 20 dB), der ab TX1 -20 dB verzerrt und bei -10 dB zusammenbricht
# (Luftprobe 16); sauber bis -25 dB. Im selben Raum kommt der erste Burst mit -25 dB aber übersteuert an der BS an und
# die Anmeldung braucht in der Hälfte der Fälle mehrere Anläufe (Luftprobe 17) – Vorgabe deshalb -30 dB. Für Versuche
# über Entfernung UET=-25, ohne Verstärker UET=-10 angeben.
# 2026-12-01 nachts: an der BS hängt eine große PA – Kevin: Ausgang der BS auf -25 dB begrenzen. BST über -25 wird
# abgewiesen (BSTMAX=-10 nur setzen, wenn die PA ab ist). UE mit seinem Verstärker -25 dB; im selben Raum UET=-30.
BST=${BST:--25}; UET=${UET:--25}
[ "${BST#-}" -ge "${BSTMAX_BETRAG:-25}" ] 2>/dev/null || { echo "BST $BST abgewiesen: an der BS hängt eine PA, höchstens -${BSTMAX_BETRAG:-25} dB"; exit 1; }
case "$BST$UET" in *-[0-9].*|*-[0-9]) [ "${BST#-}" -ge 10 ] 2>/dev/null && [ "${UET#-}" -ge 10 ] 2>/dev/null || { echo "BST/UET abgewiesen: $BST $UET"; exit 1; };; esac
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; P=$1; shift
$S/b.sh $BS "pkill iperf3; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/$P -r bs -d mem --no-rf-enable -g 22 -t $BST $BSARGS && sleep 5; ip addr add 10.123.0.1/24 dev tap0; ip link set tap0 up; iperf3 -s -D -B 10.123.0.1; systemctl is-active hnap-ng-pl"
$S/b.sh $UE "pkill iperf3; systemctl stop hnap-ng-pl 2>/dev/null; systemctl reset-failed hnap-ng-pl 2>/dev/null; sleep 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/$P -r ue -d mem --no-rf-enable -g 40 -t $UET --lo-correct $* && sleep 6; ip addr add 10.123.0.2/24 dev tap0; ip link set tap0 up; iperf3 -s -D -B 10.123.0.2; sleep 12; systemctl is-active hnap-ng-pl; ping -c 5 -i 0.2 -W 1 10.123.0.1 2>/dev/null | tail -2 | head -1"
