#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c0_ab.sh PROGRAMM [ARGS...] : UE ganz neu hochfahren, PROGRAMM (hnap_pl oder hnap_pl.m2) ohne -m/-u starten,
# 16 s später: Zahl der RA-Bursts an der BS, erste NG-Zeile am UE, DLCTRL-/Sync-Fehler, Ping.
S=$HNAP_ROOT/ng/funk/werkzeug
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; P=$1; shift
echo "=== $P $* $(date +%T)"
$S/b.sh $UE "systemctl stop hnap-ng-pl; /root/hnap_ng/hnap_up.sh stopp >/dev/null 2>&1; /root/hnap_ng/hnap_up.sh start -r ue -b hnap_ng_m2.bit.bin -g 40 -t -10 > /tmp/ng_up.log 2>&1 || exit 1; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/$P -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct --ta-korr 0 $* && sleep 6; ip addr add 10.123.0.2/24 dev tap0 && ip link set tap0 up; sleep 10; journalctl -u hnap-ng-pl --no-pager -o cat --since -18s | grep -c 'lchan CRC invalid' | sed 's/^/UE lchan-CRC-Fehler /'; journalctl -u hnap-ng-pl --no-pager -o cat --since -18s | grep 'NG: +' | cut -c1-175 | head -1; /root/hnap_ng/hnapctl -d mem status | grep 'CNT_CRC_BAD_CTRL\|CNT_CRC_OK_CTRL\|CNT_SYNC ' | tr -s ' ' | tr '\n' ' '; echo; ping -c 5 -i 0.2 -W 1 10.123.0.1 2>/dev/null | tail -2 | head -1"
$S/b.sh $BS "journalctl -u hnap-ng-pl --no-pager -o cat --since -19s | grep -c 'RA: ' | sed 's/^/BS RA-Bursts /'"
