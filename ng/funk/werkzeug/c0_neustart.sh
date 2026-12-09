#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c0_neustart.sh ue|bs N [PAUSE] : hnap_pl auf einer Seite N-mal beenden und OHNE hnap_up.sh neu starten (Bitstrom und Funk bleiben),
# danach je Runde Anmeldung, CNT_SYNC, ping in beide Richtungen ablesen.
S=$HNAP_ROOT/ng/funk/werkzeug
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; WER=$1; N=$2; P=${3:-1}
for i in $(seq 1 $N); do
  echo "=== Runde $i ($WER, Pause $P s) $(date +%T)"
  if [ "$WER" = ue ]; then
    $S/b.sh $UE "pkill iperf3; systemctl stop hnap-ng-pl; sleep $P; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_pl -r ue -d mem --no-rf-enable -g 40 -t -10 --lo-correct --ta-korr 0 && sleep 5; ip addr add 10.123.0.2/24 dev tap0 && ip link set tap0 up; sleep 4; a=\$(/root/hnap_ng/hnapctl -d mem rd CNT_SYNC); sleep 2; b=\$(/root/hnap_ng/hnapctl -d mem rd CNT_SYNC); echo \"CNT_SYNC \$a -> \$b  AFIFO \$(/root/hnap_ng/hnapctl -d mem rd CNT_AFIFO_ERR)\"; journalctl -u hnap-ng-pl --no-pager -o cat --since -12s | grep 'angemeldet\|verloren\|beendet\|associated' | cut -c1-150 | tail -3; ping -c 5 -i 0.2 -W 1 10.123.0.1 | tail -2 | tr '\n' ' '; echo"
  else
    $S/b.sh $BS "systemctl stop hnap-ng-pl; sleep $P; systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_pl -r bs -d mem --no-rf-enable -g 22 -t -10 && sleep 5; ip addr add 10.123.0.1/24 dev tap0 && ip link set tap0 up; sleep 6; journalctl -u hnap-ng-pl --no-pager -o cat --since -12s | grep 'RA:\|add new user\|NG:' | cut -c1-200 | tail -3; ping -c 5 -i 0.2 -W 1 10.123.0.2 | tail -2 | tr '\n' ' '; echo"
    $S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o cat --since -14s | grep 'angemeldet\|verloren\|beendet\|associated' | cut -c1-200 | tail -4; a=\$(/root/hnap_ng/hnapctl -d mem rd CNT_SYNC); echo \"CNT_SYNC \$a\""
  fi
done
