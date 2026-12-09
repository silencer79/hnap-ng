#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# m2_mess.sh NAME RATE_DL RATE_UL [DAUER] : Zähler vorher/nachher, Ping, iperf3 UDP DL (BS->UE) und UL (UE->BS)
S=$HNAP_ROOT/ng/funk/werkzeug
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; N=$1; RD=$2; RU=$3; T=${4:-10}
Z='for r in CNT_CRC_OK_DATA CNT_CRC_BAD_DATA CNT_CRC_OK_DLCTRL CNT_CRC_BAD_DLCTRL CNT_CRC_OK_ULCTRL CNT_CRC_BAD_ULCTRL CNT_LATE CNT_COMMIT_DROP CNT_RXQ_OVF; do printf "%s " $r; /root/hnap_ng/hnapctl -d mem rd $r 2>&1 | tail -1; done'
{
echo "### $N  DL $RD  UL $RU  je $T s"
echo "--- vorher BS"; $S/b.sh $BS "$Z"; echo "--- vorher UE"; $S/b.sh $UE "$Z"
echo "--- ping UE->BS"; $S/b.sh $UE "ping -c 50 -i 0.2 -W 2 10.123.0.1 | tail -3"
echo "--- iperf3 DL"; $S/b.sh $BS "iperf3 -c 10.123.0.2 -u -b $RD -l 1200 -t $T --connect-timeout 5000 2>&1 | tail -5"
sleep 2
echo "--- iperf3 UL"; $S/b.sh $UE "iperf3 -c 10.123.0.1 -u -b $RU -l 1200 -t $T --connect-timeout 5000 2>&1 | tail -5"
sleep 2
echo "--- nachher BS"; $S/b.sh $BS "$Z; journalctl -u hnap-ng-pl --no-pager -o cat --since -45s | grep 'NG:\|RUECKFALL\|zurück\|Stufe' | cut -c1-330 | tail -5"
echo "--- nachher UE"; $S/b.sh $UE "$Z; journalctl -u hnap-ng-pl --no-pager -o cat --since -45s | grep 'NG:\|zurück\|DL-Stufe' | cut -c1-330 | tail -5"
} > $S/m2_funk/$N.txt 2>&1
python3 - $S/m2_funk/$N.txt <<'PY'
import sys,re
t=open(sys.argv[1]).read()
def z(ab):
    m=re.search(r'--- '+ab+r'\n((?:CNT_\S+ .*\n)+)',t); d={}
    if m:
        for l in m.group(1).splitlines():
            p=l.split(); 
            try: d[p[0]]=int(p[-1],0)
            except: pass
    return d
for w in ('BS','UE'):
    a,b=z('vorher '+w),z('nachher '+w)
    print(w,' '.join('%s +%d'%(k.replace('CNT_',''),b.get(k,0)-a.get(k,0)) for k in a))
for l in t.splitlines():
    if 'packet loss' in l or 'rtt' in l or 'receiver' in l or 'sender' in l or 'error' in l.lower() or ' NG: ' in l: print(l[:300])
PY
