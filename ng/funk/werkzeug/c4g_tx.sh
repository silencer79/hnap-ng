#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4g_tx.sh NAME DRX N DTX : UE läuft OHNE --lo-correct mit vorgestimmtem LO (angemeldet). RX-LO um DRX Hz verstellen, 6 s
# warten; dann N Sekunden lang den TX-LO des UE jede Sekunde abwechselnd um +DTX / -DTX neben seinen Ausgangswert stellen
# (wie die Frequenzschritte der BS); danach 6 s Ruhe; am Ende beide LO zurück. Ausgabe: je Sekunde Kontextablage und SREF
# am UE sowie UL-Ablage an der BS, mit Marken für die Abschnitte.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:?}; UE=${HNAP_UE:-192.168.2.36}; BS=${HNAP_BS:-192.168.2.156}
P=/sys/bus/iio/devices/iio:device1
N=$1; DRX=$2; SEK=$3; DTX=$4
$S/b.sh $UE "R=\$(cat $P/out_altvoltage0_RX_LO_frequency); T=\$(cat $P/out_altvoltage1_TX_LO_frequency); echo \"\$(date +%T) Anfang RX \$R TX \$T\"; sleep 4; echo \$((R + $DRX)) > $P/out_altvoltage0_RX_LO_frequency; echo \"\$(date +%T) RX um $DRX\"; sleep 6; echo \"\$(date +%T) TX-Wechsel an\"; for i in \$(seq 1 $SEK); do if [ \$((i % 2)) = 1 ]; then echo \$((T + $DTX)) > $P/out_altvoltage1_TX_LO_frequency; else echo \$((T - $DTX)) > $P/out_altvoltage1_TX_LO_frequency; fi; sleep 1; done; echo \$T > $P/out_altvoltage1_TX_LO_frequency; echo \"\$(date +%T) TX-Wechsel aus\"; sleep 6; echo \$R > $P/out_altvoltage0_RX_LO_frequency; echo \"\$(date +%T) RX zurueck\"; sleep 3" > $F/${N}_marken.txt
W=$((SEK + 24))
$S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o short --since -${W}s" > $F/${N}_ue.txt
$S/b.sh $BS "journalctl -u hnap-ng-pl --no-pager -o short --since -${W}s" > $F/${N}_bs.txt
python3 - $F/${N}_marken.txt $F/${N}_ue.txt $F/${N}_bs.txt <<'PY'
import re, sys
mk = [(z[:8], z[9:].strip()) for z in open(sys.argv[1]) if z[2:3] == ':']
print('Marken (Zeit des UE):', '; '.join('%s %s' % m for m in mk))
ue = []
for z in open(sys.argv[2], errors='replace'):
    if '[UE] NG ' in z:
        m = re.search(r'NG_KTX n (\d+)(?: ([-+\d.]+) Hz)?', z); s = re.search(r'SREF SNR ([-\d.]+)', z)
        f = re.search(r'DL gut/falsch/verloren je Stufe ([^;]*)', z)
        fa = sum(int(x) for x in re.findall(r'\d+:\d+/(\d+)/\d+', f.group(1))) if f else 0
        ue.append('%s %s:%s/%s%s' % (z[10:15], m.group(1), ('%.0f' % float(m.group(2))) if m and m.group(2) else '-', ('%.0f' % float(s.group(1))) if s else '-', (' f%d' % fa) if fa else ''))
print('UE  mm:ss n:Kontextablage/SREF [fN = falsche DL-Blöcke]:'); print('  ' + '  '.join(ue))
bs = []
for z in open(sys.argv[3], errors='replace'):
    if '[BS] NG ' in z:
        a = re.search(r'Ablage ([-+\d]+) Hz \(([-+\d]+) … ([-+\d]+)\)', z); f = re.search(r'UL gut/falsch/verloren je Stufe ([^;(]*)', z)
        fa = sum(int(x) for x in re.findall(r'\d+:\d+/(\d+)/\d+', f.group(1))) if f else 0
        bs.append('%s %s(%s…%s)%s' % (z[10:15], a.group(1) if a else '-', a.group(2) if a else '-', a.group(3) if a else '-', (' f%d' % fa) if fa else ''))
print('BS  mm:ss UL-Ablage Mittel(min…max) [fN = falsche UL-Schlitze] (Zeit der BS):'); print('  ' + '  '.join(bs))
PY
