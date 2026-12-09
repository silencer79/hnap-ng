#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4e_wechsel.sh NAME T BLOCK : Wechselversuch im laufenden Betrieb. UE mit --sync-eng 1 gestartet (c2_pl.sh, -10).
# BS-TX1 auf T dB (über -20), dann je Richtung (UL, DL) viermal BLOCK s: A = Fenster fest 4 (NG_SYNC 0x00010410 von Hand),
# B = sync_eng (0x00010110, die Wache arbeitet). Je Block Mitschrift NAME_<ul|dl><1..4><A|B>_{ue,bs}.txt in FDIR.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:?}; BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}
G=/sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain
N=$1; T=$2; B=${3:-45}
case "$T" in -1[0-9]|-[2-8][0-9]) ;; *) echo "abgewiesen: $T"; exit 1;; esac
for Z in 20 30 40; do [ "${T#-}" -gt $Z ] && { $S/b.sh $BS "echo -$Z > $G"; sleep 5; }; done
echo "BS TX1 $($S/b.sh $BS "echo $T > $G; cat $G")"; sleep 12
D=$((4 * (B + 5) + 5))
for R in ul dl; do
  if [ $R = ul ]; then $S/b.sh $UE "nohup iperf3 -c 10.123.0.1 -u -b 800k -t $D -l 1200 > /tmp/ip_$R.txt 2>&1 &"
  else $S/b.sh $BS "nohup iperf3 -c 10.123.0.2 -u -b 800k -t $D -l 1200 > /tmp/ip_$R.txt 2>&1 &"; fi
  sleep 3
  for i in 1 2 3 4; do
    if [ $((i % 2)) = 1 ]; then A=A; W=0x00010410; else A=B; W=0x00010110; fi
    $S/b.sh $UE "/root/hnap_ng/hnapctl -d mem wr NG_SYNC $W" > /dev/null
    sleep $B
    echo "$R$i$A NG_SYNC am Ende $($S/b.sh $UE "/root/hnap_ng/hnapctl -d mem rd NG_SYNC")"
    $S/c2_log.sh ue $((B - 2)) > $F/${N}_$R$i${A}_ue.txt; $S/c2_log.sh bs $((B - 2)) > $F/${N}_$R$i${A}_bs.txt
  done
  sleep 8
done
$S/b.sh $UE "/root/hnap_ng/hnapctl -d mem wr NG_SYNC 0x00010110" > /dev/null
$S/b.sh $BS "echo -10 > $G; echo BS TX1 \$(cat $G)"
