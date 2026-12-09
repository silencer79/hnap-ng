#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c3_hoch6.sh PRAEFIX N : UE läuft mit MAC; N-mal BS frisch hochfahren (Bitstrom neu, Funk neu), MAC starten und
# am UE die ersten 14 s mitschreiben: Zeit bis wieder angemeldet, Zustand und Zähler der Synchronisation je Sekunde
S=$HNAP_ROOT/ng/funk/werkzeug
F=$HNAP_ROOT/ng/funk/c3_2026-11-29
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; P=$1; N=$2
for k in $(seq 1 $N); do
  H=$($S/c3_hoch.sh bs 2>&1 | grep -a "^rc=\|FEATURES" | tr '\n' ' ')
  T0=$($S/b.sh $UE "date +%s.%N")
  $S/b.sh $BS "systemd-run --quiet --unit=hnap-ng-pl /root/hnap_ng/hnap_ng_mac -r bs -d mem --no-rf-enable -g 22 -t -10; sleep 5; ip addr add 10.123.0.1/24 dev tap0 2>/dev/null; ip link set tap0 up"
  sleep 10
  $S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o short-unix --since @${T0%.*}" > $F/${P}_${k}_ue.txt
  echo "=== Hochlauf $k ($H)"
  grep -a "angemeldet:" $F/${P}_${k}_ue.txt | head -1 | awk -v a=$T0 '{printf "%.2f s nach dem Start der BS angemeldet; ", $1 - a; sub(/^.*angemeldet:/, ""); print}' | cut -c1-200
  grep -a -c "angemeldet:" $F/${P}_${k}_ue.txt | sed 's/^/   Anmeldungen: /'
  grep -a "\[UE\] C3 [0-9]* s" $F/${P}_${k}_ue.txt | grep -o "zustand [0-9]" | cut -d' ' -f2 | paste -sd' ' | sed 's/^/   zustand je s: /'
  grep -a "\[UE\] C3 [0-9]* s" $F/${P}_${k}_ue.txt | grep -o "CNT_SYNC +[0-9]*, CNT_SYNC_FREI/ABGEL/VERLUST/DET/S1FEHL [+0-9/]*" | sed 's/CNT_SYNC +//; s/, CNT_SYNC_FREI.*FEHL /:/; s/+//g' | paste -sd' ' | sed 's/^/   SYNC:FREI\/ABGEL\/VERLUST\/DET\/S1FEHL je s: /'
  grep -a "\[UE\] C3 [0-9]* s" $F/${P}_${k}_ue.txt | grep -o "SYNC_CFO_ROH [-+0-9]* Hz" | cut -d' ' -f2 | paste -sd' ' | sed 's/^/   SYNC_CFO_ROH je s: /'
  grep -a "\[UE\] NG [0-9]* s" $F/${P}_${k}_ue.txt | grep -o "NG_KTX n [0-9]* [-+0-9.]* Hz" | sed 's/NG_KTX n //; s/ Hz//; s/ /:/' | paste -sd' ' | sed 's/^/   NG_KTX n:Hz je s: /'
  grep -a "Neusuche erzwungen:\|LO nachgestimmt\|verloren\b.*Synchron" $F/${P}_${k}_ue.txt | sed 's/^[0-9.]* [^ ]* [^ ]* /   /' | cut -c1-150 | head -3
done
