#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4f_spur.sh NAME SEK [D] : UE läuft mit --lo-correct. SEK Sekunden lang je Sekunde RX- und TX-LO des UE aus sysfs lesen (mit
# Journalzeit); mit D wird nach 6 s der RX-LO einmal von außen um D Hz verstellt. Danach Journal dieser Zeit holen und beides
# als Zeitreihe ausgeben: LO ist/soll, Kontextablage, Meldungen der Nachstimmung.
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:?}; UE=${HNAP_UE:-192.168.2.36}
P=/sys/bus/iio/devices/iio:device1
N=$1; T=$2; D=$3
$S/b.sh $UE "for i in \$(seq 1 $T); do echo \"\$(date +%T) \$(cat $P/out_altvoltage0_RX_LO_frequency) \$(cat $P/out_altvoltage1_TX_LO_frequency)\"; if [ -n \"$D\" ] && [ \$i = 6 ]; then echo \$(( \$(cat $P/${WAS:-out_altvoltage0_RX_LO_frequency}) + $D )) > $P/${WAS:-out_altvoltage0_RX_LO_frequency}; echo \"\$(date +%T) von aussen $D\"; fi; sleep 1; done" > $F/${N}_lo.txt
$S/b.sh $UE "journalctl -u hnap-ng-pl --no-pager -o short --since -$((T + 2))s" > $F/${N}_ue.txt
python3 - $F/${N}_lo.txt $F/${N}_ue.txt <<'PY'
import re, sys
lo = {}
aus = {}
for z in open(sys.argv[1]):
    a = z.split()
    if len(a) == 3 and a[1].isdigit(): lo[a[0]] = (int(a[1]) - 439700000, int(a[2]) - 432100000)
    elif 'aussen' in z: aus[a[0]] = z.strip()[9:]
ktx = {}; meld = {}
for z in open(sys.argv[2], errors='replace'):
    t = z[7:15]
    if '[UE] NG ' in z:
        m = re.search(r'NG_KTX n (\d+)(?: ([-+\d.]+) Hz)?', z); s = re.search(r'SREF SNR ([-\d.]+)', z)
        ktx[t] = '%s:%s Hz, SREF %s' % (m.group(1), m.group(2), s.group(1) if s else '-')
    elif 'LO-Nachstimmung' in z:
        meld.setdefault(t, []).append(re.sub(r', RX-Gain.*', '', z[z.find('LO-Nachstimmung'):].strip())[:95])
for t in sorted(set(lo) | set(ktx)):
    print(t, 'RX %+5d TX %+5d' % lo.get(t, (0, 0)) if t in lo else ' ' * 20, '| KTX', ktx.get(t, '-'), '|', '; '.join(meld.get(t, [])), aus.get(t, ''))
PY
