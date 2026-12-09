#!/bin/bash
HNAP_ROOT=${HNAP_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}
# c4_mittel.sh WDH T1 T2 ... : Musterbetrieb DL läuft (--zeile 5); je BS-TX1 T (dB, höchstens -10) WDH-mal abwechselnd
# NG_KTX_CFG.mitteln 0/1 am UE, je 11 s, letzte 5-s-Zeile; am Ende BS wieder -10 und Summen je (T, mitteln)
S=$HNAP_ROOT/ng/funk/werkzeug; F=${FDIR:-$HNAP_ROOT/ng/funk/c4_2026-11-29}
BS=${HNAP_BS:-192.168.2.156}; UE=${HNAP_UE:-192.168.2.36}; N=$1; shift; O=$F/mittel_$(date +%H%M).txt
for T in "$@"; do
  case "$T" in -1[0-9]|-[2-8][0-9]) ;; *) echo "abgewiesen: $T"; continue;; esac
  $S/b.sh $BS "echo $T > /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain"; sleep 6
  for i in $(seq $N); do for M in ${CFGS:-0x20 0x21}; do
    $S/b.sh $UE "/root/hnap_ng/hnapctl -d mem wr NG_KTX_CFG $M >/dev/null"; sleep 11
    echo "T $T M $M $($S/c2_log.sh ue 6 | grep -a 'C1 Muster' | tail -1)" >> $O
  done; done
done
$S/b.sh $BS "echo -10 > /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain; cat /sys/bus/iio/devices/iio:device1/out_voltage0_hardwaregain"
python3 - $O <<'PY'
import re, sys
s = {}
for z in open(sys.argv[1], errors='replace'):
    m = re.match(r'T (-\d+) M (\S+) ', z)
    if not m: continue
    a = s.setdefault((int(m.group(1)), m.group(2)), [0, 0, 0, 0, 0, [], 0])
    d = re.search(r'DL Stufe:richtig/falsch/verloren 0:(\d+)/(\d+)/(\d+)', z)
    if d: a[0] += int(d.group(1)); a[1] += int(d.group(2)); a[2] += int(d.group(3))
    t = re.search(r'Typ 10 \+(\d+) \(mit Treffer \+(\d+)', z)
    if t: a[3] += int(t.group(1)); a[4] += int(t.group(2))
    r = re.search(r'SREF SNR ([-\d.]+)', z)
    if r: a[5].append(float(r.group(1)))
    a[6] += 1
for k in sorted(s, reverse=True):
    a = s[k]; g = a[0] + a[1] + a[2]
    print('BS-TX %d CFG %s: Stufe 0 richtig/falsch/verloren %d/%d/%d (richtig von %d Soll-Schlitzen %.1f %%), Steuerworte %d/%d, SREF %.1f dB, Zeilen %d' %
          (k[0], k[1], a[0], a[1], a[2], a[6] * 1140, 100.0 * a[0] / max(1, a[6] * 1140), a[4], a[3], sum(a[5]) / max(1, len(a[5])), a[6]))
PY
